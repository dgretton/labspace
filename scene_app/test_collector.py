"""Actual collector archive -> HTTP ingress -> independent app/real authority.

Only new synthetic packets, explicitly artificial noise/time and owned databases.
"""

import base64
import hashlib
import http.client
import importlib.util
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from copy import deepcopy
from pathlib import Path
from urllib.parse import urlparse

import numpy as np
import pytest
from nestbox.correspondence import CorrespondenceClient
from nestbox.geometry import SE3
from nestbox.net.substrate import Capabilities
from nestbox.schema import correspondence as validation
from nestbox.schema import model_pb2 as pb
from nestbox.solver.spatial import SpatialGraph
from nestbox_substrate_reference import ContributionStore, TrustedLabAuthentication
from nestbox_substrate_reference.channels import ReferenceChannels
from nestbox_substrate_reference.remote import RemoteResearchService

from observation_ingest import ObservationOutbox
from observation_ingest.receipts import canonical, decode_packet, observation
from observation_ingest.test_delivery import authority, noise, packet, row, setup
from scene_app.collector import MAX_REPLY, MAX_REQUEST, pack, submit_packet, unpack
from scene_app.runtime import SceneRuntime
from scene_app.server import Handler, Server
from scene_app.test_runtime import request, tick


def archive(tmp_path):
    root = Path(__file__).resolve().parents[1] / "demo/lab-transfer"
    sys.path.insert(0, str(root))
    spec = importlib.util.spec_from_file_location(
        "collector167_archive", root / "server.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    writer = module.Session(tmp_path / "new-collector", clock=lambda: 0)
    writer.start({"session": writer.id, "owner": "browser", "configuration": {}})
    rows = [row(i, session=writer.id) for i in (0, 1, 2)]
    # Use a nonzero original reference generation; it must survive projection.
    for r in rows:
        r["reference"]["generation"] = 3
    for joint in rows[0]["joints"]:
        joint["position_m"][0] += 0.2
    for r in rows[1:]:
        for joint in r["joints"]:
            joint["position_m"][0] += 1
    event = {"kind": "event", "type": "sources-changed", "monotonic_ms": 1}
    raw = canonical(
        {
            "session": writer.id,
            "owner": "browser",
            "seq": 0,
            "records": [event, *rows[1:]],
        }
    )
    writer.ingest(raw)
    receipt = (writer.output / "packets/000000.receipt.json").read_bytes()
    return rows, raw, receipt


def configured(tmp_path, service, rows):
    owner, client = setup(service)
    owner.set_role_grant(client.scope, "reconciler", client.origin, allowed=True)
    owner.set_register_grant(
        client.scope, "claim-selection", client.origin, "write", allowed=True
    )
    declarations = {r["id"]: noise() for r in rows}
    for joint in declarations[rows[0]["id"]]["joints"].values():
        joint["covariance_m2"] = np.eye(3).tolist()
    raw = observation(
        rows[0], declarations[rows[0]["id"]], origin=client.origin, scope=client.scope
    )[1]
    initial = pb.Observation.FromString(raw)
    initial.acquired_ns = (
        2000  # Explicit artificial mapped time on this test anchor only.
    )
    initial.time_uncertainty_ns = 0
    frame = lambda name: pb.Frame(
        id=name, owner="owner", motion=pb.Frame.STATIC, visibility=pb.ENVIRONMENT
    )
    graph = SpatialGraph(
        client.scope,
        pb.Epoch(id="test167", start_ns=1000, end_ns=9000),
        "synthetic144",
        frame("lab/world"),
    )
    graph.add_frame(frame(initial.native_frame), SE3())
    features, conditions = {}, {}
    for label, offset in [("a", 0), ("b", 1)]:
        bindings = {}
        for j, joint in enumerate(rows[0]["joints"]):
            feature = f"feature/{label}/{j}"
            point = (np.array(joint["position_m"]) + [offset - 0.2, 0, 0]).tolist()
            features[feature] = {"point": point, "motion": None}
            bindings[joint["name"]] = feature
            graph.add_landmark(
                pb.Landmark(
                    id=feature,
                    parent_frame="lab/world",
                    kind=pb.Landmark.POINT,
                    parameters=point,
                    visibility=pb.ENVIRONMENT,
                ),
                estimated=False,
            )
        conditions[label] = {
            "prior": 0.5,
            "bindings": {initial.group: bindings},
            "frames": {
                initial.native_frame: {
                    "rotation": np.eye(3).tolist(),
                    "translation_mean": [0, 0, 0],
                    "translation_covariance": (np.eye(3) * 0.01).tolist(),
                    "reference": initial.reference,
                    "generation": 3,
                }
            },
        }
    definition = graph.definition_bytes()
    graph.seal_private_history()
    scene = {
        "id": "explicit-test-collector167",
        "conditions": conditions,
        "features": features,
        "shared": {"synthetic-shared": (np.eye(3) * 1e-5).tolist()},
    }
    clock = [100.0]
    args = {
        "directory": tmp_path / "app",
        "scene": scene,
        "definition": definition,
        "capabilities": Capabilities("workstation", True),
        "standing": "always_on",
        "clock": lambda: clock[0],
        "max_iterations": 10,
        "observation_limit": 1,
        "proposal_limit": 2,
    }
    return client, args, initial, declarations, clock


def send(server, raw, receipt, options):
    with ThreadPoolExecutor(max_workers=1) as worker:
        future = worker.submit(submit_packet, server.address, raw, receipt, **options)
        deadline = time.monotonic() + 10
        server.timeout = 0.01
        while not future.done() and time.monotonic() < deadline:
            server.handle_request()
        return future.result(timeout=1)


def test_real_collector_packet_revision_lost_ack_restart_and_native_time(
    tmp_path, monkeypatch
):
    rows, raw, receipt = archive(tmp_path)
    database = tmp_path / "new-authority.sqlite"
    replies = {}
    with authority(database) as (child, endpoint):
        client, args, initial, declarations, clock = configured(
            tmp_path, RemoteResearchService(endpoint), rows
        )
        options = {
            "session": rows[0]["session"],
            "owner": "browser",
            "uncertainties": {r["id"]: declarations[r["id"]] for r in rows[1:]},
        }
        with SceneRuntime(client, **args) as runtime, Server(runtime) as server:
            assert runtime.ingest(validation.observation(initial))
            early = tick(runtime, clock)
            assert early["posterior"]["best"] == "a"
            assert early["calculation"]["snapshot"]["solver"] is not None
            original_send = Handler._send

            def drop_ack(self, value, code=200):
                if self.path == "/packets" and value.get("accepted"):
                    self.close_connection = True  # AFTER real durable queue commit.
                    return
                return original_send(self, value, code)

            monkeypatch.setattr(Handler, "_send", drop_ack)
            with pytest.raises(http.client.RemoteDisconnected):
                send(server, raw, receipt, options)
            assert runtime.status()["observations"]["queued"] == 3
            monkeypatch.setattr(Handler, "_send", original_send)
        with SceneRuntime(client, **args) as runtime, Server(runtime) as server:
            ack = send(server, raw, receipt, options)
            assert ack["added"] == 0 and ack["selected"] == 2
            replies["ack"] = ack
            revised = tick(runtime, clock)
            assert revised["posterior"]["best"] == "b"
            assert revised["posterior"]["used_count"] == 75
            assert revised["observations"]["pending"] == 1
            assert revised["calculation"]["snapshot"]["solver"] is not None
            # Original mixed packet/event and all quality/clock fields persist exactly.
            stored = runtime._outbox._db.execute(
                "SELECT raw,receipt FROM packets"
            ).fetchall()
            assert stored == [(raw, receipt)]
            audits = [
                json.loads(r[0])
                for r in runtime._outbox._db.execute("SELECT audit FROM observations")
            ]
            assert all(any(a.get("row") == r for a in audits) for r in rows[1:])
            for _ in range(5):
                final = tick(runtime, clock)
            original = client.read_inputs()
            decoded = [pb.Observation.FromString(x.data) for x in original.observations]
            assert len(decoded) == 3 and all(
                o.reference_generation == 3 for o in decoded
            )
            assert sum(o.HasField("acquired_ns") for o in decoded) == 1
            assert len(original.claims) == 4  # A retained; three revised B claims.
            replies["final"] = final
            child.kill()
            child.wait(timeout=5)
            offline = tick(runtime, clock)
            assert offline["posterior"]["best"] == "b"
            assert offline["posterior"]["evidence_scope"] == "local-only"
            assert offline["calculation"] is None
            replies["offline"] = offline
        origin, scope = client.origin, client.scope
    with authority(database, port=urlparse(endpoint).port) as (_, endpoint):
        fresh = CorrespondenceClient(
            ReferenceChannels(
                RemoteResearchService(endpoint).connect("node/" + origin)
            ),
            scope,
        )
        with SceneRuntime(fresh, **args) as runtime, Server(runtime) as server:
            assert send(server, raw, receipt, options)["added"] == 0
            restored = tick(runtime, clock)
            assert (
                restored["posterior"]["basis_sha256"]
                == final["posterior"]["basis_sha256"]
            )
            assert (
                restored["posterior"]["probabilities"]
                == final["posterior"]["probabilities"]
            )
            assert fresh.read_inputs() == original
            assert restored["calculation"]["snapshot"]["solver"] is not None
            replies["restored"] = restored
    (tmp_path / "collector-replies.json").write_bytes(canonical(replies))


def test_byte_ingress_atomic_quality_refusal_and_file_equivalence(tmp_path):
    paths = packet(tmp_path, [row(), row(2)])
    raw, receipt = [p.read_bytes() for p in paths]
    with ObservationOutbox(
        tmp_path / "queue.sqlite", origin="source", scope="scope"
    ) as queue:
        options = {
            "session": row()["session"],
            "owner": "browser",
            "uncertainties": {row()["id"]: noise(), row(2)["id"]: noise()},
        }
        bad = deepcopy(options)
        del bad["uncertainties"][row(2)["id"]]["joints"]["wrist"]
        with pytest.raises(ValueError):
            queue.ingest_packet_bytes(raw, receipt, **bad)
        assert queue.status()["queued"] == 0
        assert queue.ingest_packet_bytes(raw, receipt, **options) == 2
        assert queue.ingest_packet(*paths, **options) == 0
        changed = deepcopy(options)
        changed["uncertainties"][row()["id"]]["conditions"] = (
            "Changed model declaration"
        )
        with pytest.raises(ValueError, match="changed"):
            queue.ingest_packet_bytes(raw, receipt, **changed)
        assert queue.status()["queued"] == 2


@pytest.mark.parametrize("wire_first", [True, False])
def test_wire_and_receipt_order_preserves_one_original_and_quality_audit(
    tmp_path, wire_first
):
    raw, receipt = [p.read_bytes() for p in packet(tmp_path)]
    _, original = observation(row(), noise(), origin="source", scope="scope")
    options = {
        "session": row()["session"],
        "owner": "browser",
        "uncertainties": {row()["id"]: noise()},
    }
    with ObservationOutbox(
        tmp_path / "queue.sqlite", origin="source", scope="scope"
    ) as queue:
        if wire_first:
            assert queue.ingest_observation(original)
            assert queue.ingest_packet_bytes(raw, receipt, **options) == 0
        else:
            assert queue.ingest_packet_bytes(raw, receipt, **options) == 1
            assert not queue.ingest_observation(original)
        assert queue.ingest_packet_bytes(raw, receipt, **options) == 0
        assert queue.observations() == (original,)
        audit = json.loads(
            queue._db.execute("SELECT audit FROM observations").fetchone()[0]
        )
        assert audit["row"] == row() and audit["uncertainty"] == noise()
        if wire_first:
            assert audit["prior_ingress"] == {
                "format": "explicit-observation-v1",
                "origin": "source",
            }
    with ObservationOutbox(
        tmp_path / "queue.sqlite", origin="source", scope="scope"
    ) as queue:
        assert queue.ingest_packet_bytes(raw, receipt, **options) == 0
        assert queue.observations() == (original,)


@pytest.mark.parametrize("wire_first", [True, False])
def test_changed_observation_id_cannot_duplicate_original_sources(tmp_path, wire_first):
    raw, receipt = [p.read_bytes() for p in packet(tmp_path)]
    _, original = observation(row(), noise(), origin="source", scope="scope")
    changed = pb.Observation.FromString(original)
    changed.id = "different-observation-same-original-sources"
    for sample in changed.samples:
        sample.provenance.origin = pb.Provenance.CURATED
    wire = changed.SerializeToString(deterministic=True)
    options = {
        "session": row()["session"],
        "owner": "browser",
        "uncertainties": {row()["id"]: noise()},
    }
    with ObservationOutbox(
        tmp_path / "queue.sqlite", origin="source", scope="scope"
    ) as queue:
        if wire_first:
            assert queue.ingest_observation(wire)
            with pytest.raises(ValueError, match="Original source repeated"):
                queue.ingest_packet_bytes(raw, receipt, **options)
            assert queue.observations() == (wire,)
            assert queue._db.execute("SELECT COUNT(*) FROM packets").fetchone()[0] == 0
        else:
            assert queue.ingest_packet_bytes(raw, receipt, **options) == 1
            with pytest.raises(ValueError, match="Original source repeated"):
                queue.ingest_observation(wire)
            assert queue.observations() == (original,)


@pytest.mark.parametrize(
    "change",
    [
        "extra",
        "base64",
        "wrong-owner",
        "wrong-hash",
        "uncertainty",
        "duplicate",
        "large",
    ],
)
def test_packet_envelope_refuses_invalid_before_ingress(tmp_path, change):
    raw, receipt = [p.read_bytes() for p in packet(tmp_path)]
    body = pack(
        raw,
        receipt,
        session=row()["session"],
        owner="browser",
        uncertainties={row()["id"]: noise()},
    )
    v = json.loads(body)
    if change == "extra":
        v["path"] = "/not-a-file-api"
    elif change == "base64":
        v["packet_base64"] += "!"
    elif change == "wrong-owner":
        v["owner"] = "wrong"
    elif change == "wrong-hash":
        v["packet_base64"] = base64.b64encode(raw + b" ").decode()
    elif change == "uncertainty":
        v["uncertainties"] = {}
    if change == "duplicate":
        body = b'{"owner":"duplicate",' + body[1:]
    elif change == "large":
        body = b" " * (MAX_REQUEST + 1)
    else:
        body = canonical(v)
    with pytest.raises((ValueError, TypeError)):
        unpack(body)


def test_http_packet_access_and_body_limits(tmp_path):
    rows, raw, receipt = archive(tmp_path)
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        client, args, _, declarations, _ = configured(tmp_path, store, rows)
        body = pack(
            raw,
            receipt,
            session=rows[0]["session"],
            owner="browser",
            uncertainties={rows[1]["id"]: declarations[rows[1]["id"]]},
        )
        with SceneRuntime(client, **args) as runtime, Server(runtime) as server:
            token = json.loads(request(server, "/session")[1])["token"]
            assert (
                request(server, "/packets", raw=body, content_type="application/json")[
                    0
                ]
                == 403
            )
            assert (
                request(
                    server, "/packets", raw=body, token=token, content_type="text/plain"
                )[0]
                == 400
            )
            assert (
                request(
                    server,
                    "/packets",
                    raw=body,
                    token=token,
                    origin="http://elsewhere",
                    content_type="application/json",
                )[0]
                == 403
            )
            assert runtime.status()["observations"]["queued"] == 0
            response = request(
                server,
                "/packets",
                raw=body,
                token=token,
                content_type="application/json",
            )
            assert response[0] == 200 and json.loads(response[1])["added"] == 1


@pytest.mark.parametrize(
    "address",
    [
        "http://example.com:80",
        "http://127.0.0.1",
        "http://u@127.0.0.1:80",
        "http://127.0.0.1:80/path",
        "https://127.0.0.1:80",
    ],
)
def test_sender_refuses_nonexplicit_loopback_before_network(address):
    with pytest.raises(ValueError, match="address"):
        submit_packet(address, b"", b"", session="s", owner="o", uncertainties={})


def test_original_reference_generation_and_mixed_events():
    r = row()
    r["reference"]["generation"] = 7
    _, encoded = observation(r, noise(), origin="source", scope="scope")
    assert pb.Observation.FromString(encoded).reference_generation == 7
    raw = canonical(
        {
            "session": r["session"],
            "owner": "o",
            "seq": 0,
            "records": [{"kind": "event", "type": "quality-note"}, r],
        }
    )
    receipt = canonical(
        {
            "session": r["session"],
            "owner": "o",
            "seq": 0,
            "records": 2,
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
    )
    assert decode_packet(raw, receipt, session=r["session"], owner="o")[0] == raw


def test_real_sender_command_and_fresh_token(tmp_path):
    rows, raw, receipt = archive(tmp_path)
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        client, args, _, declarations, _ = configured(tmp_path, store, rows)
        selected = {rows[1]["id"]: declarations[rows[1]["id"]]}
        for name, value in [
            ("packet", raw),
            ("receipt", receipt),
            ("uncertainties", canonical(selected)),
        ]:
            (tmp_path / name).write_bytes(value)
        with SceneRuntime(client, **args) as runtime, Server(runtime) as server:
            command = [
                sys.executable,
                "-m",
                "scene_app.collector",
                "--application",
                server.address,
                "--packet",
                str(tmp_path / "packet"),
                "--receipt",
                str(tmp_path / "receipt"),
                "--uncertainties",
                str(tmp_path / "uncertainties"),
                "--session",
                rows[0]["session"],
                "--owner",
                "browser",
            ]
            server.timeout = 0.01
            with subprocess.Popen(
                command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
            ) as child:
                try:
                    deadline = time.monotonic() + 10
                    while child.poll() is None and time.monotonic() < deadline:
                        server.handle_request()
                    assert child.poll() == 0
                    stdout, stderr = child.communicate(timeout=1)
                    assert not stderr
                    assert json.loads(stdout)["added"] == 1
                finally:
                    if child.poll() is None:
                        child.terminate()
                        child.wait(timeout=5)
            server.token = "new-process-token"
            assert (
                send(
                    server,
                    raw,
                    receipt,
                    {
                        "session": rows[0]["session"],
                        "owner": "browser",
                        "uncertainties": selected,
                    },
                )["added"]
                == 0
            )


@pytest.mark.parametrize(
    "fault", ["hash", "oversize", "partial", "redirect", "session"]
)
def test_sender_refuses_bad_real_http_reply_without_retry(tmp_path, monkeypatch, fault):
    rows, raw, receipt = archive(tmp_path)
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        client, args, _, declarations, _ = configured(tmp_path, store, rows)
        selected = {rows[1]["id"]: declarations[rows[1]["id"]]}
        original_send = Handler._send
        requests = []

        def broken(self, value, code=200):
            requests.append(self.path)
            if self.path == "/session" and fault == "session":
                return original_send(self, {"not-token": "invalid"})
            if self.path == "/packets":
                if fault == "hash":
                    value = {**value, "sha256": "0" * 64}
                elif fault == "redirect":
                    code = 302
                elif fault in ("oversize", "partial"):
                    self.send_response(200)
                    self.send_header(
                        "Content-Length",
                        str(MAX_REPLY + 1 if fault == "oversize" else 100),
                    )
                    self.end_headers()
                    if fault == "partial":
                        self.wfile.write(b"{}")
                    self.close_connection = True
                    return
            return original_send(self, value, code)

        monkeypatch.setattr(Handler, "_send", broken)
        with SceneRuntime(client, **args) as runtime, Server(runtime) as server:
            with pytest.raises((ValueError, http.client.IncompleteRead)):
                send(
                    server,
                    raw,
                    receipt,
                    {
                        "session": rows[0]["session"],
                        "owner": "browser",
                        "uncertainties": selected,
                    },
                )
            assert requests == (
                ["/session"] if fault == "session" else ["/session", "/packets"]
            )
            assert runtime.status()["observations"]["queued"] == (
                0 if fault == "session" else 1
            )
