"""New generative scenes -> actual claims/lease/solver, with no estimate feedback."""

import copy
from contextlib import closing
from urllib.parse import urlparse

import numpy as np
import pytest
from nestbox.correspondence import CorrespondenceClient
from nestbox.geometry import SE3
from nestbox.net.substrate import Capabilities, RecordContext, Revoked, Unreachable
from nestbox.schema import correspondence as validation
from nestbox.schema import model_pb2 as pb
from nestbox.schema.validation import matrix_message
from nestbox.solver.spatial import SpatialGraph
from nestbox_substrate_reference import ContributionStore, TrustedLabAuthentication
from nestbox_substrate_reference.channels import ReferenceChannels
from nestbox_substrate_reference.remote import RemoteResearchService

from observation_ingest.test_delivery import authority, setup
from reconcile_plugins.point_scene import PointSceneModel
from reconcile_plugins.point_scene_selection import PointSceneSelection
from reconcile_plugins.selection import SelectionReconciler


def material(client):
    frame = lambda name: pb.Frame(
        id=name, owner="owner", motion=pb.Frame.STATIC, visibility=pb.ENVIRONMENT
    )
    graph = SpatialGraph(
        client.scope,
        pb.Epoch(id="scene159", start_ns=1000, end_ns=9000),
        "artificial-sensor159",
        frame("lab/world"),
    )
    graph.add_frame(frame("sensor/frame"), SE3())
    points = np.array(
        [[0.02, 0.01, -0.03], [0.23, 0.02, 0], [0, 0.31, 0.04], [0.04, 0, 0.41]]
    )
    features, conditions = {}, {}
    for name, offset in [("a", 0), ("b", 1)]:
        bindings = {}
        for i, point in enumerate(points):
            key = f"feature/{name}{i}"
            position = point + [offset, 0, 0]
            features[key] = {"point": position.tolist(), "motion": None}
            graph.add_landmark(
                pb.Landmark(
                    id=key,
                    parent_frame="lab/world",
                    kind=pb.Landmark.POINT,
                    parameters=position,
                    visibility=pb.ENVIRONMENT,
                ),
                estimated=False,
            )
            bindings[f"p{i}"] = key
        conditions[name] = {
            "prior": 0.5,
            "bindings": {"object": bindings},
            "frames": {
                "sensor/frame": {
                    "rotation": np.eye(3).tolist(),
                    "translation_mean": [0, 0, 0],
                    "translation_covariance": (np.eye(3) * 0.01).tolist(),
                    "reference": "original-reference159",
                    "generation": 0,
                }
            },
        }
    definition = graph.definition_bytes()
    graph.seal_private_history()
    model = PointSceneModel(
        {
            "id": "synthetic-scene-159",
            "conditions": conditions,
            "features": features,
            "shared": {"shared159": (np.eye(3) * 0.001).tolist()},
        }
    )
    rows = []
    for n, offset, variance in [(0, 0.2, 1), (1, 1, 0.01)]:
        observation = pb.Observation(
            id=f"fresh159-{n}",
            origin=client.origin,
            group="object",
            native_frame="sensor/frame",
            session="synthetic-acquisition159",
            reference="original-reference159",
            clock="native159",
            native_time_ns=10000 - n,
            acquired_ns=2000 - n,
            time_uncertainty_ns=0,
        )
        for i, point in enumerate(points):
            slot = f"p{i}"
            sample = observation.samples.add(
                slot=slot,
                kind=pb.ObservationSample.POINT,
                value=point + [offset, 0, 0],
                noise=pb.NoiseModel(covariance=matrix_message(np.eye(3) * variance)),
                provenance=pb.Provenance(
                    source_ids=[validation.sample_identity(observation.id, slot)],
                    model_id="artificial-sensor159",
                    noise_model_complete=True,
                    origin=pb.Provenance.RAW_OBSERVATION,
                ),
            )
            sample.shared_noise.add(
                id="shared159",
                covariance=matrix_message(np.eye(3) * 0.001),
                loading=matrix_message(np.eye(3)),
            )
        rows.append(observation)
    return model, definition, rows


def configured(service):
    owner, client = setup(service)
    owner.set_role_grant(client.scope, "reconciler", client.origin, allowed=True)
    owner.set_register_grant(
        client.scope, "claim-selection", client.origin, "write", allowed=True
    )
    model, definition, observations = material(client)
    policy = PointSceneSelection(
        model, definition, domain=client.scope, author=client.origin
    )
    clock = [0.0]
    loop = SelectionReconciler(
        client,
        capabilities=Capabilities("workstation", True),
        standing="always_on",
        clock=lambda: clock[0],
    )
    return owner, client, policy, definition, observations, clock, loop


def tick(loop, policy, clock):
    clock[0] += 2
    status = loop.step(policy)
    assert status["state"] in {"written", "unchanged"}, status


def drive(service, order):
    owner, client, policy, definition, rows, clock, loop = configured(service)
    prefixes = []
    for n in order:
        client.append_observation(
            rows[n], context=RecordContext(acquired_ns=rows[n].acquired_ns)
        )
        inputs = client.read_inputs()
        # Policies never call estimate_current; this call only publishes proposals.
        policy.publish(client, inputs, limit=1)
        tick(loop, policy, clock)
        early = client.estimate_current(definition, max_iterations=15)
        assert (
            early.result is not None
        )  # Even with another desired proposal still in transit.
        while policy.publish(client, client.read_inputs(), limit=1):
            tick(loop, policy, clock)
        tick(loop, policy, clock)
        posterior = policy.prepare(client.read_inputs())[0]
        prefixes.append(posterior.best)
    final = client.estimate_current(definition, max_iterations=30)
    assert final.result is not None and final.complete
    assert policy.prepare(client.read_inputs())[0].best == "b"
    assert len(client.read_inputs().observations) == 2
    return owner, client, policy, definition, rows, prefixes, final


def test_delivery_permutations_keep_early_progress_and_equal_eventual_alignment(
    tmp_path,
):
    finals, posteriors = [], []
    for n, order in enumerate([(0, 1), (1, 0)]):
        with closing(
            ContributionStore(
                tmp_path / f"new-{n}.sqlite", authenticator=TrustedLabAuthentication()
            )
        ) as store:
            _, client, policy, _, _, prefixes, result = drive(store, order)
            if order == (0, 1):
                assert prefixes == ["a", "b"]
                assert (
                    len(client.read_inputs().claims) == 3
                )  # The old interpretation remains.
            finals.append(np.array(dict(result.result.poses)["sensor/frame"]))
            posteriors.append(policy.prepare(client.read_inputs())[0])
    np.testing.assert_allclose(finals[0], finals[1], atol=1e-8)
    assert posteriors[0] == posteriors[1]


def test_real_http_reconstruction_after_crash_and_permission_loss(tmp_path):
    database = tmp_path / "new-http159.sqlite"
    with authority(database) as (child, endpoint):
        owner, client, policy, definition, _rows, prefixes, estimate = drive(
            RemoteResearchService(endpoint), (0, 1)
        )
        assert prefixes == ["a", "b"]
        original = client.read_inputs()
        posterior = policy.prepare(original)[0]
        owner.set_log_grant(
            client.scope, "observations", client.origin, "read", allowed=False
        )
        with pytest.raises(Revoked):
            client.read_inputs()
        owner.set_log_grant(
            client.scope, "observations", client.origin, "read", allowed=True
        )
        assert policy.prepare(client.read_inputs())[0] == posterior
        node, scope = client.origin, client.scope
        child.kill()
        child.wait(timeout=5)
        with pytest.raises(Unreachable):
            client.read_inputs()
    with authority(database, port=urlparse(endpoint).port) as (_, resumed_endpoint):
        service = RemoteResearchService(resumed_endpoint)
        observer = CorrespondenceClient(
            ReferenceChannels(service.connect("node/" + node)), scope
        )
        fresh_policy = PointSceneSelection(
            copy.deepcopy(policy.model), definition, domain=scope, author=node
        )
        assert observer.read_inputs() == original
        assert fresh_policy.prepare(observer.read_inputs())[0] == posterior
        restored = observer.estimate_current(definition, max_iterations=30)
        assert restored.result is not None
        np.testing.assert_allclose(
            dict(restored.result.poses)["sensor/frame"],
            dict(estimate.result.poses)["sensor/frame"],
            atol=1e-8,
        )
        assert not fresh_policy.publish(observer, observer.read_inputs())
