"""New synthetic estimates through the real API, observer and browser projection."""

import hashlib
import json
import subprocess
from dataclasses import replace
from urllib.parse import urlsplit

import numpy as np
import pytest
from nestbox.correspondence import CorrespondenceClient
from nestbox.geometry import SE3
from nestbox.net.spatial_aligner import StaleWork
from nestbox.net.substrate import Capabilities, RecordContext, Revoked, Unreachable
from nestbox.schema import correspondence as validation
from nestbox.schema import model_pb2 as pb
from nestbox.schema.validation import matrix_message
from nestbox.solver.spatial import SpatialGraph
from nestbox_substrate_reference import ContributionStore, TrustedLabAuthentication
from nestbox_substrate_reference.channels import ReferenceChannels
from nestbox_substrate_reference.remote import RemoteResearchService

from observation_ingest.test_delivery import authority, setup
from reconcile_view.server import InputConnection
from reconcile_view.test_input_view import viewer


def example(owner, client):
    owner.set_role_grant(client.scope, "reconciler", client.origin, allowed=True)
    owner.set_register_grant(
        client.scope, "claim-selection", client.origin, "write", allowed=True
    )
    frame = lambda name: pb.Frame(
        id=name,
        owner="synthetic-owner",
        motion=pb.Frame.STATIC,
        visibility=pb.ENVIRONMENT,
    )
    graph = SpatialGraph(
        client.scope,
        pb.Epoch(id="synthetic-155", start_ns=1000, end_ns=9000),
        "synthetic-155",
        frame("space/world"),
    )
    points = np.array([[0, 0, 0], [0.27, 0.02, 0.01], [0.02, 0.36, 0], [0, 0.03, 0.43]])
    for i, point in enumerate(points):
        graph.add_landmark(
            pb.Landmark(
                id=f"feature/p{i}",
                parent_frame="space/world",
                kind=pb.Landmark.POINT,
                parameters=point,
                visibility=pb.ENVIRONMENT,
            ),
            estimated=False,
        )
    for i in range(2):
        graph.add_frame(frame(f"space/native{i}"), SE3())
    definition = graph.definition_bytes()
    graph.seal_private_history()

    def append(index, *, native=False, frame_index=0):
        observation = pb.Observation(
            id=f"observation155-{index}",
            origin=client.origin,
            group="synthetic",
            native_frame=f"space/native{frame_index}",
            session=f"acquisition155-{frame_index}",
            reference=f"reference155-{frame_index}",
            clock=f"native-clock155-{frame_index}",
            native_time_ns=738914 + index,
        )
        if not native:
            # Explicitly artificial time and covariance; not a live clock/noise adapter.
            observation.acquired_ns = 2000 + index
            observation.time_uncertainty_ns = 3
        for i, point in enumerate(points):
            sample = observation.samples.add(
                slot=f"p{i}",
                kind=pb.ObservationSample.POINT,
                value=point + np.array([0.12, -0.04, 0.08]) * (frame_index + 1),
                noise=pb.NoiseModel(covariance=matrix_message(np.eye(3) * 0.0001)),
                provenance=pb.Provenance(
                    source_ids=[validation.sample_identity(observation.id, f"p{i}")],
                    model_id="synthetic-155",
                    noise_model_complete=True,
                    origin=pb.Provenance.RAW_OBSERVATION,
                ),
            )
            sample.shared_noise.add(
                id="synthetic-shared155",
                covariance=matrix_message(np.eye(3) * 0.000025),
                loading=matrix_message(np.eye(3)),
            )
        sequence = client.append_observation(
            observation,
            context=RecordContext(
                acquired_ns=None if native else observation.acquired_ns
            ),
        )
        claim = pb.CorrespondenceClaim(
            id=f"claim155-{index}",
            author=client.origin,
            role=pb.CorrespondenceClaim.PROPOSER,
            reason="New synthetic feature correspondences",
            domain=client.scope,
            epoch_id="synthetic-155",
            definition_sha256=hashlib.sha256(definition).hexdigest(),
        )
        claim.observations.add(
            origin=client.origin, first=sequence, last=sequence, group="synthetic"
        )
        for i in range(4):
            claim.bindings.add(
                slot=f"p{i}",
                residual=pb.ClaimBinding.POINT_IN_FRAME,
                variables=[f"feature/p{i}"],
            )
        client.append_claim(claim, context=RecordContext())
        return claim

    return definition, append


def select(client, claims):
    old = client.read_inputs().selection
    previous = pb.ClaimSelection.FromString(old) if old else None
    revision = 1 if previous is None else previous.revision + 1
    lease = client.claim_reconciler(Capabilities("workstation", True), "always_on")
    assert lease
    client.select(
        pb.ClaimSelection(
            id=f"selection155-{revision}",
            revision=revision,
            previous="" if previous is None else previous.id,
            reconciler=client.origin,
            reason="Explicit test-only choice",
            claims=claims,
        ),
        lease,
    )


@pytest.fixture
def local(tmp_path):
    store = ContributionStore(
        tmp_path / "new155.sqlite", authenticator=TrustedLabAuthentication()
    )
    try:
        owner, client = setup(store)
        definition, append = example(owner, client)
        claim = append(1)
        select(client, [claim.id])
        clock = [0.0]
        source = InputConnection(
            lambda: client, definition=definition, clock=lambda: clock[0]
        )
        yield owner, client, definition, append, clock, source
    finally:
        store.close()


def test_exact_cache_revalidation_age_and_detached_projection(local, monkeypatch):
    _, client, _, append, clock, source = local
    actual, calls = client.estimate_current, []

    def measured(*args, **kwargs):
        calls.append(1)
        return actual(*args, **kwargs)

    monkeypatch.setattr(client, "estimate_current", measured)
    first = source.poll()
    assert first["estimate"]["snapshot"]["solver"]["status"] == "STATIONARY"
    assert (
        first["estimate"]["snapshot"]["input_sha256"]
        == first["snapshot"]["content_sha256"]
    )
    first["estimate"]["snapshot"]["solver"]["status"] = "mutated"
    clock[0] = 2
    second = source.poll()
    assert (
        len(calls) == 1 and second["estimate"]["snapshot"]["computed_age_seconds"] == 2
    )
    assert second["estimate"]["snapshot"]["solver"]["status"] == "STATIONARY"
    append(
        2, native=True, frame_index=1
    )  # Even unrelated input changes the exact basis.
    clock[0] = 4
    assert (
        source.poll()["estimate"]["snapshot"]["input_sha256"]
        != second["snapshot"]["content_sha256"]
    )
    assert len(calls) == 2
    assert source._estimate._estimate.result.factor_diagnostics[0].shared_noise_ids == (
        "synthetic-shared155",
    )


@pytest.mark.parametrize(
    "fault", ["basis", "slow", "permission", "unexpected", "availability"]
)
def test_estimate_failure_after_input_read_never_leaks_old_result(
    local, monkeypatch, fault
):
    owner, client, _, append, clock, source = local
    first = source.poll()
    append(2, native=True, frame_index=1)
    clock[0] = 2
    actual = client.estimate_current

    def failing(*args, **kwargs):
        if fault == "permission":
            owner.set_log_grant(
                client.scope, "observations", client.origin, "read", allowed=False
            )
            raise Revoked("Lost grant during calculation")
        if fault == "unexpected":
            raise ValueError("Malformed numerical admission")
        if fault == "availability":
            raise Unreachable("Authority interrupted")
        result = actual(*args, **kwargs)
        if fault == "slow":
            clock[0] += 6
            return result
        return replace(result, domain="wrong-domain")

    monkeypatch.setattr(client, "estimate_current", failing)
    failed = source.poll()
    assert failed["estimate"]["snapshot"] is None
    assert source._estimate._estimate is None
    if fault == "slow":
        assert failed["estimate"]["retry_after_seconds"] == 1
        assert source.poll()["estimate"]["snapshot"] is None
    if fault in {"permission", "unexpected"}:
        assert failed["snapshot"] is None and source._reader.current_inputs() is None
        assert failed["delivery"] == (
            "not-permitted" if fault == "permission" else "refused"
        )
    else:
        assert failed["estimate"]["delivery"] == (
            "waiting-inputs" if fault == "slow" else "disconnected"
        )
    monkeypatch.setattr(client, "estimate_current", actual)
    if fault == "permission":
        owner.set_log_grant(
            client.scope, "observations", client.origin, "read", allowed=True
        )
        clock[0] = 31
        assert source.poll()["delivery"] == "not-permitted"
    clock[0] = 40
    resumed = source.poll()
    if fault == "unexpected":
        assert resumed["delivery"] == "refused"
    else:
        assert resumed["estimate"]["snapshot"] is not None
        assert (
            resumed["estimate"]["snapshot"]["input_sha256"]
            != first["snapshot"]["content_sha256"]
        )


def test_transient_calculation_backoff_and_input_history_refusal(local, monkeypatch):
    _, client, _, _, clock, source = local
    calls = []
    actual = client.estimate_current

    def unavailable(*args, **kwargs):
        calls.append(1)
        raise StaleWork("changed during computation")

    monkeypatch.setattr(client, "estimate_current", unavailable)
    assert source.poll()["estimate"]["retry_after_seconds"] == 1
    source.poll()
    assert len(calls) == 1
    clock[0] = 1
    assert source.poll()["estimate"]["retry_after_seconds"] == 2
    monkeypatch.setattr(client, "estimate_current", actual)
    clock[0] = 3
    assert source.poll()["estimate"]["snapshot"] is not None
    original = client.read_inputs()
    monkeypatch.setattr(
        client, "read_inputs", lambda **kwargs: replace(original, observations=())
    )
    clock[0] = 5
    refused = source.poll()
    assert refused["delivery"] == "refused" and refused["snapshot"] is None
    assert refused["estimate"]["snapshot"] is None


@pytest.mark.parametrize(
    "definition,iterations",
    [
        (b"", 100),
        (b"x" * (2 * 1024 * 1024 + 1), 100),
        (b"x", True),
        (b"x", -1),
        (b"x", 1001),
    ],
)
def test_configuration_bounds_before_any_setup(definition, iterations):
    with pytest.raises(ValueError):
        InputConnection(
            lambda: pytest.fail("No setup before validation"),
            definition=definition,
            max_iterations=iterations,
        )


def test_real_http_solver_pending_restart_permission_and_actual_browser(tmp_path):
    clock, sequence = [0.0], {}
    database = tmp_path / "new155-http.sqlite"
    with authority(database) as (child, endpoint):
        service = RemoteResearchService(endpoint)
        owner, writer = setup(service)
        definition, append = example(owner, writer)

        def factory():
            return CorrespondenceClient(
                ReferenceChannels(
                    RemoteResearchService(endpoint, timeout=0.5).connect(
                        "node/" + writer.origin
                    )
                ),
                writer.scope,
            )

        source = InputConnection(factory, definition=definition, clock=lambda: clock[0])
        with viewer(tmp_path / "no-journal", source) as read:
            sequence["empty"] = read("/inputs")
            assert sequence["empty"]["estimate"]["snapshot"]["state"] == "empty"
            a = append(1)
            select(writer, [a.id])
            clock[0] = 2
            sequence["estimated"] = read("/inputs")
            result = sequence["estimated"]["estimate"]["snapshot"]
            assert (
                result["solver"]["status"] == "STATIONARY"
                and result["solver"]["nullity"] == 0
            )
            native = append(2, native=True, frame_index=1)
            select(writer, [a.id, native.id])
            clock[0] = 4
            sequence["partial"] = read("/inputs")
            assert (
                "mapped acquisition time"
                in sequence["partial"]["estimate"]["snapshot"]["waiting_for"]
            )
            assert (
                sequence["partial"]["estimate"]["snapshot"]["solver"]["status"]
                == "STATIONARY"
            )
            assert (
                sequence["partial"]["estimate"]["snapshot"]["claim_states"]["pending"]
                == 1
            )
            b = append(3, frame_index=1)
            select(writer, [a.id, b.id])
            clock[0] = 6
            sequence["both"] = read("/inputs")
            assert sequence["both"]["estimate"]["snapshot"]["solver"]["nullity"] == 0
            assert sequence["both"]["snapshot"]["reference_context_count"] == 2
            before = writer.read_inputs()
            clock[0] = 8
            assert read("/inputs")["estimate"]["snapshot"]["computed_age_seconds"] == 2
            assert writer.read_inputs() == before  # Viewer has performed no writes.
            poses = dict(source._estimate._estimate.result.poses)
            for index in range(2):
                np.testing.assert_allclose(
                    np.array(poses[f"space/native{index}"])[:3, 3],
                    np.array([-0.12, 0.04, -0.08]) * (index + 1),
                    atol=1e-7,
                )
            child.kill()
            child.wait(timeout=5)
            clock[0] = 10
            sequence["outage"] = read("/inputs")
            assert sequence["outage"]["estimate"]["snapshot"] is None
    with authority(database, port=urlsplit(endpoint).port) as (_, endpoint2):
        assert endpoint2 == endpoint
        owner = RemoteResearchService(endpoint).connect("person/owner144")
        with viewer(tmp_path / "no-journal", source) as read:
            clock[0] = 12
            sequence["restored"] = read("/inputs")
            assert (
                sequence["restored"]["estimate"]["snapshot"]["input_sha256"]
                == sequence["both"]["snapshot"]["content_sha256"]
            )
            owner.set_log_grant(
                writer.scope, "observations", writer.origin, "read", allowed=False
            )
            clock[0] = 14
            sequence["denied"] = read("/inputs")
            assert (
                sequence["denied"]["snapshot"]
                is sequence["denied"]["estimate"]["snapshot"]
                is None
            )
            owner.set_log_grant(
                writer.scope, "observations", writer.origin, "read", allowed=True
            )
            clock[0] = 44
            sequence["recovered"] = read("/inputs")
            assert (
                sequence["recovered"]["estimate"]["snapshot"]["solver"]["status"]
                == "STATIONARY"
            )
            assert (
                InputConnection(factory, definition=definition).poll()["estimate"][
                    "snapshot"
                ]["input_sha256"]
                == before.content_sha256
            )
    path = tmp_path / "actual-estimate-replies.json"
    path.write_text(json.dumps(sequence))
    subprocess.run(
        [
            "node",
            "--experimental-vm-modules",
            "reconcile_view/client.test.mjs",
            "-",
            "",
            str(path),
        ],
        check=True,
        text=True,
    )


def test_invalid_selection_zero_iterations_and_invalid_definition(local):
    _, client, definition, _, clock, source = local
    provisional = InputConnection(
        lambda: client, definition=definition, max_iterations=0
    ).poll()
    assert provisional["estimate"]["snapshot"]["solver"]["iteration"] == 0
    assert provisional["estimate"]["snapshot"]["solver"]["status"] != "STATIONARY"
    original = client.read_inputs()
    duplicate = pb.CorrespondenceClaim.FromString(original.claims[0].data)
    duplicate.id += "-overlap"
    client.append_claim(duplicate, context=RecordContext())
    select(client, ["claim155-1", duplicate.id])
    invalid = source.poll()
    assert invalid["estimate"]["snapshot"]["state"] == "invalid"
    assert invalid["estimate"]["snapshot"]["solver"] is None
    select(client, [])
    clock[0] = 2
    assert source.poll()["estimate"]["snapshot"]["state"] == "empty"
    bad = InputConnection(lambda: client, definition=b"not a definition")
    assert bad.poll()["delivery"] == "refused"
    assert bad.poll()["snapshot"] is None


def test_estimation_setup_is_deferred_and_retries_without_default_authority(local):
    _, client, definition, _, clock, _ = local
    calls = []

    def factory():
        calls.append(1)
        if len(calls) == 1:
            raise Unreachable("Not started yet")
        return client

    source = InputConnection(factory, definition=definition, clock=lambda: clock[0])
    assert not calls
    assert source.poll()["estimate"]["snapshot"] is None
    assert source.poll()["delivery"] == "disconnected" and len(calls) == 1
    clock[0] = 1
    assert source.poll()["estimate"]["snapshot"]["solver"]["status"] == "STATIONARY"
