"""Application scheduling over real queues/API; new synthetic inputs only."""

import hashlib
import sqlite3
import threading
from dataclasses import replace

import numpy as np
import pytest
from nestbox.correspondence import CorrespondenceClient
from nestbox.geometry import SE3
from nestbox.net.substrate import RecordContext, Revoked, Timeout
from nestbox.schema import model_pb2 as pb
from nestbox.solver.spatial import SpatialGraph
from nestbox_substrate_reference import ContributionStore, TrustedLabAuthentication
from nestbox_substrate_reference.channels import ReferenceChannels
from nestbox_substrate_reference.remote import RemoteResearchService

from observation_ingest.receipts import observation
from observation_ingest.test_delivery import authority, packet, setup
from reconcile import Journal
from reconcile_plugins.runtime import SiteRuntime
from reconcile_plugins.test_declared_sites import reducer
from reconcile_plugins.test_proposals import material
from reconcile_plugins.test_selection import CAPS
from reconcile_view.server import Inspection


def fresh(path, scope, suffix):
    config, gates, placements, binding, rows, args = material(path, scope=scope)
    uncertainties = {}
    for r in rows:
        uncertainty = args["uncertainties"][r["id"]]
        r["id"] = "runtime153-" + suffix + "-" + r["id"]
        r["session"] = "runtime153-acquisition-" + suffix
        r["reference"]["id"] = "runtime153-reference-" + suffix
        for j in r["joints"]:
            j["position_m"][0] += 0.043
        uncertainties[r["id"]] = uncertainty
    for w, p in zip(args["windows"], placements):
        w["session"] = rows[0]["session"]
        w["row_ids"] = [r["id"] for r in p["rows"]]
    args["uncertainties"] = uncertainties
    paths = packet(path, rows)
    args["packets"] = [
        {
            "path": paths[0],
            "receipt_path": paths[1],
            "session": rows[0]["session"],
            "owner": "browser",
        }
    ]
    return config, gates, placements, binding, rows, args


def configured(path, client, *, two=False, tag=""):
    config, gates, placements, binding, rows, args = fresh(
        path, client.scope, tag + "a"
    )
    second = None
    groups = [(rows, args)]
    if two:
        extra = path / "second"
        extra.mkdir()
        second = fresh(extra, client.scope, tag + "b")
        groups.append((second[4], second[5]))
    frame = lambda name: pb.Frame(
        id=name, owner="owner", motion=pb.Frame.STATIC, visibility=pb.ENVIRONMENT
    )
    graph = SpatialGraph(
        client.scope,
        pb.Epoch(id=binding["epoch_id"], start_ns=0, end_ns=1000000),
        "synthetic-runtime153",
        frame("space/world"),
    )
    for r, a in groups:
        raw = observation(
            r[0],
            a["uncertainties"][r[0]["id"]],
            origin=client.origin,
            scope=client.scope,
        )[1]
        graph.add_frame(frame(pb.Observation.FromString(raw).native_frame), SE3())
    template = config["wire"]["hand_fiducial"]["joints_local_m"]
    for site, targets in binding["landmarks"].items():
        for joint, name in targets.items():
            graph.add_landmark(
                pb.Landmark(
                    id=name,
                    parent_frame="space/world",
                    kind=pb.Landmark.POINT,
                    parameters=np.array(template[joint]) + config["sites"][site],
                    visibility=pb.ENVIRONMENT,
                ),
                estimated=False,
            )
    definition = graph.definition_bytes()
    graph.seal_private_history()
    binding["definition_sha256"] = hashlib.sha256(definition).hexdigest()
    options = {
        "observation_path": path / "observation-queue.sqlite",
        "proposal_path": path / "proposal-queue.sqlite",
        "config": config,
        "gate_policy": gates,
        "binding": binding,
        "definition": definition,
        "capabilities": CAPS,
        "standing": "always_on",
        "observation_limit": 64,
        "proposal_limit": 1,
    }
    return options, placements, args, second


def grant_selection(owner, client):
    owner.set_role_grant(client.scope, "reconciler", client.origin, allowed=True)
    owner.set_register_grant(
        client.scope, "claim-selection", client.origin, "write", allowed=True
    )


def admit(runtime, args):
    p = args["packets"][0]
    return runtime.ingest_packet(**p, uncertainties=args["uncertainties"])


def tick(runtime, clock):
    clock[0] += 2
    state = runtime.step()
    assert state["state"] != "refused", state
    return state


@pytest.fixture
def local(tmp_path):
    store = ContributionStore(
        tmp_path / "new-authority.sqlite", authenticator=TrustedLabAuthentication()
    )
    try:
        owner, client = setup(store)
        grant_selection(owner, client)
        options, _, args, _ = configured(tmp_path, client)
        yield owner, client, options, args
    finally:
        store.close()


def test_actual_http_whole_workflow_offline_catalog_restart_and_new_reference(
    tmp_path, monkeypatch
):
    database, clock = tmp_path / "new-http-authority.sqlite", [0.0]
    with authority(database) as (child, endpoint):
        service = RemoteResearchService(endpoint)
        owner, client = setup(service)
        grant_selection(owner, client)
        options, placements, args, second = configured(tmp_path, client, two=True)
        with SiteRuntime(client, **options, clock=lambda: clock[0]) as runtime:
            tick(runtime, clock)
            assert tick(runtime, clock)["estimate"]["state"] == "empty"
            assert admit(runtime, args) == 63
            assert tick(runtime, clock)["observations"]["delivered"] == 63
            assert runtime.prepare(**args)
            batch_id = runtime.batch_ids()[0]
            assert not runtime.prepare(**args)
            # Actual commit precedes a lost reply; the queue must repeat exact bytes.
            append = client.append_claim

            def lost_once(*a, **k):
                append(*a, **k)
                client.append_claim = append
                raise Timeout("Injected lost reply AFTER actual commit")

            client.append_claim = lost_once
            assert tick(runtime, clock)["proposals"]["pending"] == 3
            assert len(client.read_inputs().claims) == 1
            assert not pb.ClaimSelection.FromString(
                client.read_inputs().selection
            ).claims
            for _ in range(5):
                tick(runtime, clock)
            selected = client.read_inputs()
            assert [r.sequence for r in selected.claims] == [1, 2, 3]
            assert len(pb.ClaimSelection.FromString(selected.selection).claims) == 3
            estimate = runtime.current_estimate()
            assert estimate.state == "pending" and estimate.result is None
            assert all(
                "mapped acquisition time" in s.waiting_for
                for s in estimate.evidence.statuses
            )
            # Same authorized basis reuses computation; expiry withholds it.
            with monkeypatch.context() as m:
                m.setattr(
                    client,
                    "estimate_current",
                    lambda *a, **k: pytest.fail("Unchanged solve repeated"),
                )
                tick(runtime, clock)
            clock[0] += 6
            assert runtime.current_estimate() is None
            tick(runtime, clock)
            assert runtime.current_estimate() is estimate
            with Journal(tmp_path / "beliefs.jsonl") as journal:
                core = reducer(options["config"], placements, journal=journal)
                runtime.record_beliefs(batch_id, core)
            viewed = Inspection(tmp_path / "beliefs.jsonl").read()
            assert all(
                e["status"] == "hypothesised" and e["waiting_for"] == ["consistency"]
                for e in viewed["snapshot"]["entities"].values()
            )
            child.kill()
            child.wait(timeout=5)
            assert tick(runtime, clock)["state"] == "waiting-inputs"
            assert runtime.current_estimate() is None
            assert runtime.batch_ids() == (batch_id,)
    with authority(database) as (_, endpoint):
        service = RemoteResearchService(endpoint)
        client = CorrespondenceClient(
            ReferenceChannels(service.connect("node/" + client.origin)), client.scope
        )
        with SiteRuntime(client, **options, clock=lambda: clock[0]) as runtime:
            for _ in range(2):
                tick(runtime, clock)
            assert runtime.batch_ids() == (batch_id,)
            assert client.read_inputs() == selected
            assert runtime.current_estimate().state == "pending"
            assert admit(runtime, second[5]) == 63
            tick(runtime, clock)
            assert runtime.prepare(**second[5])
            for _ in range(5):
                tick(runtime, clock)
            inputs = client.read_inputs()
            assert len(inputs.observations) == 126 and len(inputs.claims) == 6
            assert len(pb.ClaimSelection.FromString(inputs.selection).claims) == 6
            assert (
                len(
                    {
                        pb.Observation.FromString(r.data).reference
                        for r in inputs.observations
                    }
                )
                == 2
            )
            assert runtime.current_estimate().state == "pending"
            # Unknown wire interpretation prevents a weaker site-only selection.
            unknown = pb.CorrespondenceClaim.FromString(inputs.claims[0].data)
            unknown.id = "runtime153-unsupported"
            unknown.reason = "Not in the trusted complete local catalog"
            client.append_claim(unknown, context=RecordContext())
            tick(runtime, clock)
            tick(runtime, clock)
            assert not pb.ClaimSelection.FromString(
                client.read_inputs().selection
            ).claims
            assert runtime.current_estimate().state == "empty"
            assert runtime.status()["estimate_consistency"] == "unknown"
        # Reopening reconstructs all retained competing preparations, never a
        # handpicked subset. A different policy cannot silently use this catalog.
        changed = {
            **options,
            "gate_policy": {**options["gate_policy"], "id": "changed"},
        }
        with pytest.raises(ValueError, match="binding differs"):
            SiteRuntime(client, **changed)
        with SiteRuntime(client, **options) as runtime:
            assert len(runtime.batch_ids()) == 2
            before = client.read_inputs()
            db = sqlite3.connect(options["proposal_path"])
            with db:
                db.execute("UPDATE batches SET sha='corrupted'")
            db.close()
            assert runtime.step()["state"] == "refused"
            assert runtime.current_estimate() is None
            assert client.read_inputs() == before


def test_permission_loss_resume_binding_and_detached_status(local):
    owner, client, options, _ = local
    clock = [0.0]
    with SiteRuntime(client, **options, clock=lambda: clock[0]) as r:
        tick(r, clock)
        state = tick(r, clock)
        state["inputs"].clear()
        assert r.status()["inputs"]
        owner.set_log_grant(
            client.scope, "observations", client.origin, "read", allowed=False
        )
        clock[0] += 2
        assert r.step()["state"] == "refused"
        assert r.current_estimate() is None and r.status()["inputs"]["snapshot"] is None
        owner.set_log_grant(
            client.scope, "observations", client.origin, "read", allowed=True
        )
        r.reconnect(client)
        assert r.step()["state"] == "refused"
        with pytest.raises(ValueError, match="differs"):
            r.reconnect(type("Wrong", (), {"origin": "other", "scope": client.scope})())
        r.resume()
        tick(r, clock)
        assert tick(r, clock)["estimate"]["state"] == "empty"


@pytest.mark.parametrize("failure", ["permission", "availability", "changed-basis"])
def test_estimator_failure_has_no_cached_fallback(local, monkeypatch, failure):
    _, client, options, _ = local
    clock = [0.0]
    with SiteRuntime(client, **options, clock=lambda: clock[0]) as r:
        tick(r, clock)
        real = client.estimate_current

        def fail(*a, **k):
            if failure == "changed-basis":
                estimate = real(*a, **k)
                return replace(estimate, domain="wrong")
            raise (
                Revoked("lost permission")
                if failure == "permission"
                else Timeout("offline")
            )

        monkeypatch.setattr(client, "estimate_current", fail)
        state = tick(r, clock) if failure != "permission" else r.step()
        if failure == "permission":
            clock[0] += 2
            state = r.step()
        assert state["state"] == (
            "refused" if failure == "permission" else "disconnected"
        )
        assert r.current_estimate() is None
        if failure == "permission":
            assert state["inputs"]["snapshot"] is None


def test_reentry_thread_and_close_refuse_without_effects(local, monkeypatch):
    _, client, options, _ = local
    with SiteRuntime(client, **options) as r:

        def nested(**kwargs):
            with pytest.raises(RuntimeError, match="non-reentrant"):
                r.step()
            with pytest.raises(RuntimeError, match="idle owning"):
                r.close()
            return original(**kwargs)

        original = client.read_inputs
        monkeypatch.setattr(client, "read_inputs", nested)
        r.step()
        failures = []

        def wrong_thread():
            try:
                r.step()
            except RuntimeError as exc:
                failures.append(str(exc))

        thread = threading.Thread(target=wrong_thread)
        thread.start()
        thread.join(timeout=3)
        assert len(failures) == 1
    with pytest.raises(RuntimeError):
        r.step()


@pytest.mark.parametrize("change", ["paths", "age", "limit", "definition", "epoch"])
def test_setup_refuses_before_delivery(local, change):
    _, client, options, _ = local
    options = dict(options)
    if change == "paths":
        options["proposal_path"] = options["observation_path"]
    elif change == "age":
        options["maximum_age"] = float("nan")
    elif change == "limit":
        options["proposal_limit"] = True
    elif change == "definition":
        options["definition"] += b"changed"
    else:
        options["binding"] = {**options["binding"], "epoch_id": "changed"}
    with pytest.raises(ValueError):
        SiteRuntime(client, **options)
    assert (
        not client.read_inputs().observations and client.read_inputs().selection is None
    )


def test_second_queue_failure_releases_first_writer(local):
    _, client, options, _ = local
    options["proposal_path"].write_bytes(b"not sqlite")
    with pytest.raises(sqlite3.DatabaseError):
        SiteRuntime(client, **options)
    options["proposal_path"].unlink()
    with SiteRuntime(client, **options) as runtime:
        assert not runtime.batch_ids()


def test_own_delivery_withholds_cached_estimate_even_if_reader_has_not_polled(
    local, monkeypatch
):
    _, client, options, args = local
    clock = [0.0]
    with SiteRuntime(client, **options, clock=lambda: clock[0]) as r:
        tick(r, clock)
        tick(r, clock)
        assert r.current_estimate().state == "empty"
        admit(r, args)
        # A recent cached read and a different role holder must not let our known
        # newly committed observation bytes leave the old result exposed.
        monkeypatch.setattr(r._reader, "poll", r._reader.status)
        monkeypatch.setattr(
            r._selection,
            "step",
            lambda _: {
                "state": "not-holder",
                "reason": "Synthetic holder change",
                "input_delivery": "waiting",
            },
        )
        assert tick(r, clock)["state"] == "waiting-selection"
        assert r.current_estimate() is None
        assert len(client.read_inputs().observations) == 63


def test_prepare_reentry_refusal_releases_guard(local, monkeypatch):
    _, client, options, args = local
    with SiteRuntime(client, **options) as r:
        original = client.read_inputs

        def nested(**kwargs):
            with pytest.raises(RuntimeError, match="non-reentrant"):
                r.step()
            return original(**kwargs)

        monkeypatch.setattr(client, "read_inputs", nested)
        # Undelivered rows refuse; no prepared batch or journal is invented.
        with pytest.raises(ValueError):
            r.prepare(**args)
        assert not r.batch_ids()
        assert r.status()["state"] == "waiting"


def test_permission_loss_between_components_clears_both_readers(local, monkeypatch):
    owner, client, options, _ = local
    claim = client.claim_reconciler

    def revoke(*args):
        lease = claim(*args)
        owner.set_log_grant(
            client.scope, "observations", client.origin, "read", allowed=False
        )
        return lease

    monkeypatch.setattr(client, "claim_reconciler", revoke)
    with SiteRuntime(client, **options) as runtime:
        state = runtime.step()
        assert state["state"] == "refused"
        assert state["inputs"]["snapshot"] is None
        assert runtime.current_estimate() is None
