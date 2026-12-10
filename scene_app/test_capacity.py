"""More than 128 original points through the real continuous application."""

import copy
import json
from urllib.parse import urlparse

import numpy as np
import pytest
from nestbox.correspondence import CorrespondenceClient
from nestbox.net.substrate import Unreachable
from nestbox.schema import correspondence as validation
from nestbox.schema import model_pb2 as pb
from nestbox.schema.validation import matrix_message
from nestbox_substrate_reference.channels import ReferenceChannels
from nestbox_substrate_reference.remote import RemoteResearchService

from observation_ingest.test_delivery import authority
from scene_app.runtime import SceneRuntime
from scene_app.test_runtime import configured, tick


def measurements(originals):
    rows = []
    for i in range(41):
        row = copy.deepcopy(originals[int(i == 40)])
        row.id = f"capacity162-{i:03}"
        row.native_time_ns = 100000 - i  # Original time differs from arrival order.
        row.acquired_ns = 2000 + i  # Explicit artificial mapped times in test epoch.
        for sample in row.samples:
            sample.provenance.source_ids[:] = [
                validation.sample_identity(row.id, sample.slot)
            ]
            if i == 40:
                sample.noise.covariance.CopyFrom(matrix_message(np.eye(3) * 1e-5))
        rows.append(validation.observation(row))
    return rows


def finish(runtime, clock):
    for _ in range(40):
        status = tick(runtime, clock)
        if (
            status["observations"]["pending"] == 0
            and len(runtime._client.read_inputs().claims) >= 41
        ):
            exact = runtime._client.read_inputs()
            if len(pb.ClaimSelection.FromString(exact.selection).claims) == 41:
                return status
    pytest.fail("Bounded continuous application did not finish delivery/selection")


def test_full_history_partial_delivery_relabelling_reordering_and_http_restart(
    tmp_path, monkeypatch
):
    finals, poses = [], []
    for reverse in (False, True):
        root = tmp_path / ("reverse" if reverse else "forward")
        root.mkdir()
        database = root / "new-authority.sqlite"
        with authority(database) as (child, endpoint):
            _, client, args, originals, clock = configured(
                RemoteResearchService(endpoint),
                root,
                monkeypatch,
                observation_limit=7,
                proposal_limit=3,
            )
            records = measurements(originals)
            ordered = records[::-1] if reverse else records
            with SceneRuntime(client, **args) as runtime:
                runtime.ingest(ordered[0])
                early = tick(runtime, clock)
                assert early["posterior"]["best"] == ("b" if reverse else "a")
                assert early["calculation"]["snapshot"]["solver"] is not None
                before = client.read_inputs()
                for raw in ordered[1:]:
                    runtime.ingest(raw)
                partial = tick(runtime, clock)
                assert partial["posterior"]["best"] == "b"
                assert partial["posterior"]["used_count"] == 164
                assert partial["observations"]["pending"] > 0
                assert partial["calculation"]["snapshot"]["solver"] is not None
                assert len(client.read_inputs().claims) < 41
                child.kill()
                child.wait(timeout=5)
                unavailable = tick(runtime, clock)
                assert unavailable["state"] == "local-only"
                assert unavailable["posterior"]["used_count"] == 164
                assert unavailable["posterior"]["best"] == "b"
                assert unavailable["calculation"] is None
            with pytest.raises(Unreachable):
                client.read_inputs()
        port = urlparse(endpoint).port
        with authority(database, port=port) as (_, endpoint):
            client = CorrespondenceClient(
                ReferenceChannels(
                    RemoteResearchService(endpoint).connect("node/" + client.origin)
                ),
                client.scope,
            )
            with SceneRuntime(client, **args) as resumed:
                final = finish(resumed, clock)
                actual = client.read_inputs()
                assert {x.data for x in actual.observations} == set(records)
                assert {x.data for x in before.claims} <= {
                    x.data for x in actual.claims
                }
                assert len(actual.observations) == 41
                assert len(actual.claims) == (41 if reverse else 42)
                assert len(pb.ClaimSelection.FromString(actual.selection).claims) == 41
                estimate = client.estimate_current(args["definition"])
                assert estimate.complete and estimate.result is not None
                poses.append(dict(estimate.result.poses)["sensor/frame"])
                finals.append(final["posterior"])
            with SceneRuntime(client, **args) as observer:
                recovered = tick(observer, clock)
                assert (
                    recovered["posterior"]["basis_sha256"]
                    == final["posterior"]["basis_sha256"]
                )
                assert client.read_inputs() == actual
            (root / "states.json").write_text(
                json.dumps(
                    {
                        "early": early,
                        "partial": partial,
                        "offline": unavailable,
                        "final": final,
                    },
                    indent=2,
                )
            )
    assert finals[0]["basis_sha256"] == finals[1]["basis_sha256"]
    assert finals[0]["probabilities"] == finals[1]["probabilities"]
    np.testing.assert_allclose(poses[0], poses[1], atol=1e-8)
