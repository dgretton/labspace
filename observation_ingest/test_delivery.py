"""New synthetic inputs; no existing acquisition archive or device is read."""

import hashlib
import importlib.util
import json
import selectors
import signal
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pytest
from nestbox.correspondence import CorrespondenceClient
from nestbox.net.substrate import DomainId, Timeout, Unreachable
from nestbox.schema import model_pb2 as pb
from nestbox_substrate_reference import ContributionStore, TrustedLabAuthentication
from nestbox_substrate_reference.channels import ReferenceChannels
from nestbox_substrate_reference.remote import RemoteResearchService
from nestbox_substrate_reference.responsibilities import POLICY

from observation_ingest import ObservationOutbox
from observation_ingest.receipts import JOINTS, canonical, observation


def row(i=1, session="acquisition-a", ref="reference-a"):
    return {
        "format": "labspace-vantage-acquisition-v1",
        "kind": "hand",
        "mode": "hand_fiducial",
        "id": f"row-{i}",
        "view_id": "view-a",
        "session": session,
        "reference": {"id": ref, "generation": 0, "type": "local-floor"},
        "source": {"handedness": "left", "runtime_id": 1, "profiles": ["synthetic"]},
        "clocks": {
            "performance_now_ms": 100.1234567 + i,
            "callback_timestamp_ms": 101 + i,
            "time_origin_ms": 1000000,
            "wallclock_ms": 1000101 + i,
        },
        "visibility": "visible",
        "tracking_interruption_count": 0,
        "site_id": "not-a-binding",
        "joints": [
            {
                "name": n,
                "position_m": [
                    4 + j * 0.004,
                    -2 + (j % 5) * 0.01,
                    0.4 + (j % 3) * 0.02,
                ],
                "quaternion_xyzw": [0, 0, 0, 1],
                "radius_m": 0.01,
                "emulated_position": False,
            }
            for j, n in enumerate(JOINTS)
        ],
    }


def noise():
    return {
        "model_id": "synthetic144",
        "complete": True,
        "conditions": "Explicit synthetic noise only; shared translation persists across rows.",
        "joints": {
            n: {
                "covariance_m2": np.diag([1e-6, 2e-6, 3e-6]).tolist(),
                "shared": [
                    {
                        "id": "synthetic-shared",
                        "covariance": (np.eye(3) * 1e-5).tolist(),
                        "loading": np.eye(3).tolist(),
                    }
                ],
            }
            for n in JOINTS
        },
    }


def packet(tmp_path, rows=None, seq=0):
    rows = rows or [row()]
    raw = canonical(
        {"session": rows[0]["session"], "owner": "browser", "seq": seq, "records": rows}
    )
    ack = canonical(
        {
            "session": rows[0]["session"],
            "owner": "browser",
            "seq": seq,
            "records": len(rows),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
    )
    path, receipt = tmp_path / f"p{seq}.json", tmp_path / f"p{seq}.receipt.json"
    path.write_bytes(raw)
    receipt.write_bytes(ack)
    return path, receipt


def ingest(queue, paths, rows=None, **kwargs):
    rows = rows or [row()]
    return queue.ingest_packet(
        *paths,
        session=rows[0]["session"],
        owner="browser",
        uncertainties={r["id"]: noise() for r in rows},
        **kwargs,
    )


def setup(service):
    owner = service.connect("person/owner144")
    node = service.prepare_node("source144", "Application source")
    owner.enroll(node)
    scope = DomainId(owner.create_scope("domain144", "Continuous application test"))
    for channel in ("observations", "claims"):
        owner.declare_log(scope, channel, POLICY)
        for mode in ("read", "write"):
            owner.set_log_grant(scope, channel, node, mode, allowed=True)
    owner.configure_role(scope, "reconciler", 60_000_000_000)
    owner.declare_register(scope, "claim-selection", "reconciler", POLICY)
    owner.set_register_grant(scope, "claim-selection", node, "read", allowed=True)
    client = CorrespondenceClient(
        ReferenceChannels(service.connect("node/" + node)), scope
    )
    return owner, client


@pytest.fixture
def local(tmp_path):
    store = ContributionStore(
        tmp_path / "new-authority.sqlite", authenticator=TrustedLabAuthentication()
    )
    try:
        yield setup(store)
    finally:
        store.close()


def test_receipt_native_context_shared_noise_and_same_domain_new_reference(
    tmp_path, local
):
    _, client = local
    rows = [row(), row(2, ref="reference-b")]
    paths = packet(tmp_path, rows)
    before = [p.read_bytes() for p in paths]
    with ObservationOutbox(
        tmp_path / "queue.sqlite", origin=client.origin, scope=client.scope
    ) as queue:
        assert ingest(queue, paths, rows) == 2
        assert ingest(queue, paths, rows) == 0
        assert queue.pump(client)["delivered"] == 2
        inputs = client.read_inputs()
        assert len(inputs.observations) == 2 and not inputs.claims
        values = [pb.Observation.FromString(x.data) for x in inputs.observations]
        assert values[0].reference != values[1].reference
        assert values[0].native_frame != values[1].native_frame
        assert values[0].clock == values[1].clock
        assert len(values[0].samples) == 25
        for original, value in zip(rows, values):
            assert not value.HasField("acquired_ns") and not value.HasField(
                "time_uncertainty_ns"
            )
            assert value.session == original["session"]
            for j, sample in enumerate(value.samples):
                assert list(sample.value) == original["joints"][j]["position_m"]
                assert sample.shared_noise[0].id == "synthetic-shared"
        assert values[0].native_time_ns == 101123457
        assert len(queue.delivered()) == 2
    assert before == [p.read_bytes() for p in paths]


def test_original_sample_ids_survive_a_different_publishing_node():
    _, a = observation(row(), noise(), origin="node-a", scope="domain")
    _, b = observation(row(), noise(), origin="node-b", scope="domain")
    a, b = pb.Observation.FromString(a), pb.Observation.FromString(b)
    assert (
        a.id == b.id and a.reference == b.reference and a.native_frame == b.native_frame
    )
    assert a.samples[0].provenance.source_ids == b.samples[0].provenance.source_ids


@pytest.mark.parametrize(
    "mutation",
    ["receipt", "missing", "owner", "count", "bool-seq", "duplicate", "large"],
)
def test_packet_refusals_are_atomic(tmp_path, mutation):
    paths = packet(tmp_path)
    raw, ack = [json.loads(p.read_bytes()) for p in paths]
    if mutation == "missing":
        paths[1].unlink()
    elif mutation == "large":
        paths[0].write_bytes(b"x" * (2 * 1024 * 1024 + 1))
    elif mutation == "duplicate":
        paths[0].write_bytes(b'{"seq":0,"seq":0}')
    else:
        if mutation == "receipt":
            ack["sha256"] = "bad"
        if mutation == "owner":
            raw["owner"] = ack["owner"] = "other"
        if mutation == "count":
            ack["records"] = 2
        if mutation == "bool-seq":
            raw["seq"] = ack["seq"] = False
        paths[0].write_bytes(canonical(raw))
        paths[1].write_bytes(canonical(ack))
    with ObservationOutbox(
        tmp_path / "queue.sqlite", origin="node", scope="domain"
    ) as q:
        with pytest.raises((ValueError, OSError)):
            ingest(q, paths)
        assert q.status()["queued"] == 0


@pytest.mark.parametrize(
    "mutation",
    [
        "noise",
        "shared",
        "nan",
        "emulated",
        "quaternion",
        "duplicate-joint",
        "session",
        "arm",
    ],
)
def test_observation_refusals_preserve_prior_input(tmp_path, mutation):
    r, n = row(2), noise()
    if mutation == "noise":
        n["complete"] = False
    if mutation == "shared":
        n["joints"][JOINTS[0]]["shared"][0]["covariance"][0][0] *= 2
    if mutation == "nan":
        r["clocks"]["wallclock_ms"] = "NaN"
    if mutation == "emulated":
        r["joints"][0]["emulated_position"] = True
    if mutation == "quaternion":
        r["joints"][0]["quaternion_xyzw"] = [0, 0, 0, 0]
    if mutation == "duplicate-joint":
        r["joints"][0]["name"] = JOINTS[1]
    if mutation == "session":
        r["session"] = "wrong"
    if mutation == "arm":
        r["role"] = "arm"
    with ObservationOutbox(
        tmp_path / "queue.sqlite", origin="node", scope="domain"
    ) as q:
        ingest(q, packet(tmp_path))
        paths = packet(tmp_path, [row(3), r], seq=1)
        with pytest.raises((ValueError, TypeError)):
            q.ingest_packet(
                *paths,
                session="acquisition-a",
                owner="browser",
                uncertainties={"row-3": noise(), "row-2": n},
            )
        assert q.status()["queued"] == 1


def test_identity_conflict_budget_lock_and_restart_binding(tmp_path):
    path = tmp_path / "queue.sqlite"
    with ObservationOutbox(path, origin="node", scope="domain", max_records=1) as q:
        ingest(q, packet(tmp_path))
        with pytest.raises((ValueError, BlockingIOError)):
            ObservationOutbox(path, origin="node", scope="domain", max_records=1)
        with pytest.raises(ValueError, match="budget"):
            ingest(q, packet(tmp_path, [row(2)], seq=1), [row(2)])
        assert q.status()["queued"] == 1
    with pytest.raises(ValueError, match="binding"):
        ObservationOutbox(path, origin="node", scope="other", max_records=1)
    with ObservationOutbox(path, origin="node", scope="domain", max_records=1) as q:
        changed = row()
        changed["joints"][0]["position_m"][0] += 0.01
        with pytest.raises(ValueError, match="changed"):
            ingest(q, packet(tmp_path, [changed]))
        assert q.status()["pending"] == 1
    with ObservationOutbox(
        tmp_path / "tiny.sqlite", origin="node", scope="domain", max_bytes=100
    ) as q:
        with pytest.raises(ValueError, match="budget"):
            ingest(q, packet(tmp_path))
        assert q.status()["queued"] == 0


def test_backoff_lost_ack_permission_pause_and_explicit_resume(
    tmp_path, local, monkeypatch
):
    owner, client = local
    import observation_ingest.outbox as module

    now = [0.0]
    monkeypatch.setattr(module.time, "monotonic", lambda: now[0])

    class Link:
        origin, scope = client.origin, client.scope
        calls, fail = 0, "offline"

        def append_observation(self, value, *, context):
            self.calls += 1
            if self.fail == "offline":
                raise Unreachable("offline")
            result = client.append_observation(value, context=context)
            if self.fail == "lost":
                raise Timeout("ack lost after commit")
            return result

    link = Link()
    path = tmp_path / "queue.sqlite"
    with ObservationOutbox(path, origin=client.origin, scope=client.scope) as q:
        ingest(q, packet(tmp_path))
        assert q.pump(link)["state"] == "disconnected"
        assert q.pump(link)["pending"] == 1 and link.calls == 1
        now[0] = 2
        link.fail = "lost"
        assert q.pump(link)["state"] == "disconnected"
    with ObservationOutbox(path, origin=client.origin, scope=client.scope) as q:
        link.fail = None
        owner.set_log_grant(
            client.scope, "observations", client.origin, "write", allowed=False
        )
        assert q.pump(link)["state"] == "blocked"
        owner.set_log_grant(
            client.scope, "observations", client.origin, "write", allowed=True
        )
        assert q.pump(link)["state"] == "blocked"
        q.resume()
        assert q.pump(link)["delivered"] == 1
        assert len(client.read_inputs().observations) == 1
        with pytest.raises(ValueError, match="binding"):
            q.pump(type("Wrong", (), {"origin": client.origin, "scope": "different"})())


@contextmanager
def authority(path, *, port=0):
    with subprocess.Popen(
        [
            sys.executable,
            "-m",
            "nestbox_substrate_reference.service",
            "--database",
            str(path),
            "--port",
            str(port),
            "--trusted-lab-assertions",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    ) as child:
        try:
            with selectors.DefaultSelector() as sel:
                sel.register(child.stdout, selectors.EVENT_READ)
                assert sel.select(timeout=10), "authority did not start"
            line = child.stdout.readline()
            assert line, child.stderr.read()
            yield child, json.loads(line)["endpoint"]
        finally:
            if child.poll() is None:
                child.send_signal(signal.SIGINT)
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=5)
            assert not child.stderr.read()


def test_real_archive_http_and_process_crash_restart(tmp_path):
    # Use the actual raw collector's packet/receipt writer, without a listener or XR.
    root = Path(__file__).resolve().parents[1]
    transfer = root / "demo/lab-transfer"
    sys.path.insert(0, str(transfer))
    spec = importlib.util.spec_from_file_location(
        "raw_archive_144", transfer / "server.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    s = module.Session(tmp_path / "new-run", clock=lambda: 0)
    s.start({"session": s.id, "owner": "browser", "configuration": {}})
    rows = [row(session=s.id), row(2, session=s.id, ref="reference-b")]
    raw = canonical({"session": s.id, "owner": "browser", "seq": 0, "records": rows})
    s.ingest(raw)
    paths = (s.output / "packets/000000.json", s.output / "packets/000000.receipt.json")
    database, queue_path = tmp_path / "new-authority.sqlite", tmp_path / "queue.sqlite"
    with authority(database) as (child, endpoint):
        _, client = setup(RemoteResearchService(endpoint))
        scope, origin = client.scope, client.origin
        with ObservationOutbox(queue_path, origin=origin, scope=scope) as q:
            ingest(q, paths, rows)
        # Crash after server commit but before the local acknowledgement transaction.
        program = """
import os,sys
from nestbox.correspondence import CorrespondenceClient
from nestbox_substrate_reference.remote import RemoteResearchService
from nestbox_substrate_reference.channels import ReferenceChannels
from observation_ingest import ObservationOutbox
endpoint,origin,scope,path=sys.argv[1:]
c=CorrespondenceClient(ReferenceChannels(RemoteResearchService(endpoint).connect('node/'+origin)),scope)
class LostAck:
    pass
link=LostAck(); link.origin=origin; link.scope=scope
def send(value, *, context):
    c.append_observation(value, context=context)
    os._exit(23)
link.append_observation=send
with ObservationOutbox(path,origin=origin,scope=scope) as q:
    q.pump(link)
"""
        result = subprocess.run(
            [sys.executable, "-c", program, endpoint, origin, scope, str(queue_path)],
            cwd=root,
            timeout=20,
            check=False,
        )
        assert result.returncode == 23
        assert len(client.read_inputs().observations) == 1
        child.kill()
        child.wait(timeout=5)
    with authority(database) as (_, endpoint):
        client = CorrespondenceClient(
            ReferenceChannels(
                RemoteResearchService(endpoint).connect("node/" + origin)
            ),
            scope,
        )
        with ObservationOutbox(queue_path, origin=origin, scope=scope) as q:
            assert q.status()["pending"] == 2
            assert q.pump(client)["delivered"] == 2
            assert [seq for _, seq in q.delivered()] == [1, 2]
            assert ingest(q, paths, rows) == 0
            inputs = client.read_inputs()
            assert (
                len(inputs.observations) == 2
                and not inputs.claims
                and inputs.selection is None
            )
            assert (
                len(
                    {
                        pb.Observation.FromString(x.data).native_frame
                        for x in inputs.observations
                    }
                )
                == 2
            )
    assert paths[0].read_bytes() == raw


def test_new_acquisition_and_changed_model_do_not_reset_or_reidentify(tmp_path, local):
    _, client = local
    path = tmp_path / "queue.sqlite"
    original = packet(tmp_path)
    with ObservationOutbox(path, origin=client.origin, scope=client.scope) as q:
        ingest(q, original)
        q.pump(client)
        revised = noise()
        revised["model_id"] = "different-model"
        with pytest.raises(ValueError, match="changed data/model"):
            q.ingest_packet(
                *original,
                session="acquisition-a",
                owner="browser",
                uncertainties={"row-1": revised},
            )
    new = row(session="new-acquisition", ref="new-reference")
    new["clocks"]["time_origin_ms"] = 2000000
    with ObservationOutbox(path, origin=client.origin, scope=client.scope) as q:
        ingest(q, packet(tmp_path, [new]), [new])
        assert q.status()["delivered"] == 1 and q.status()["pending"] == 1
        assert q.pump(client)["delivered"] == 2
        values = [
            pb.Observation.FromString(record.data)
            for record in client.read_inputs().observations
        ]
        assert len({v.session for v in values}) == 2
        assert len({v.clock for v in values}) == 2
        assert len({v.native_frame for v in values}) == 2


def test_corrupted_pending_bytes_block_delivery(tmp_path, local):
    _, client = local
    path = tmp_path / "queue.sqlite"
    with ObservationOutbox(path, origin=client.origin, scope=client.scope) as q:
        ingest(q, packet(tmp_path))
    import sqlite3

    with sqlite3.connect(path) as db:
        db.execute("UPDATE observations SET raw=?", (b"changed",))
    with ObservationOutbox(path, origin=client.origin, scope=client.scope) as q:
        assert q.pump(client)["state"] == "blocked"
        assert q.status()["delivered"] == 0
        assert not client.read_inputs().observations
