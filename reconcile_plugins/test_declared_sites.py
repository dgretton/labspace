import json
import subprocess
from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from reconcile import Journal, Reconciler
from reconcile_plugins.declared_sites import GATES, DeclaredSiteGates

ROOT = Path(__file__).resolve().parents[1]


def fixture(count=3):
    config = json.loads(
        (ROOT / "vantage/resources/vantage-20261207-conditional.json").read_text()
    )
    original = json.loads(
        (ROOT / "demo/arm-view/hand_fiducial-policy.json").read_text()
    )["policy"]
    # Explicit test policy derived from the existing interaction gates; not a
    # change to Vantage/arm capture policies or a new physical calibration.
    policy = {k: v for k, v in original.items() if k != "timeout_ms"}
    policy["id"] = "synthetic-plugin-check-140"
    names = config["noise"]["joint_names"]
    points = np.array(
        [config["wire"]["hand_fiducial"]["joints_local_m"][n] for n in names]
    )
    transform = Rotation.from_rotvec([0.19, -0.37, 0.23]).as_matrix()
    placements = []
    for i, site in enumerate(list(config["sites"])[::-1][:count]):
        base = (points + config["sites"][site]) @ transform.T + [3.2, 1.1, -2.7]
        rows = []
        for k in range(21):
            observed = base + np.sin(np.arange(75).reshape(25, 3) + k) * 0.0001
            rows.append(
                {
                    "format": "labspace-vantage-acquisition-v1",
                    "kind": "hand",
                    "mode": "hand_fiducial",
                    "id": f"new-source-{i}-{k}",
                    "session": "raw-acquisition-label",
                    "role": "deck",
                    "reference": {
                        "id": "native-xr-frame",
                        "type": "local-floor",
                        "generation": 0,
                    },
                    "source": {"runtime_id": 2, "handedness": "left"},
                    "visibility": "visible",
                    "tracking_interruption_count": 0,
                    "monotonic_ms": k * 100,
                    "clocks": {
                        "time_origin_ms": 1796776000000,
                        "performance_now_ms": k * 100,
                        "wallclock_ms": 1796776000000 + k * 100,
                    },
                    "site_id": "deliberately-wrong-hint",
                    "admission": {"accepted": False},
                    "joints": [
                        {
                            "name": n,
                            "position_m": p.tolist(),
                            "quaternion_xyzw": [0, 0, 0, 1],
                            "radius_m": 0.01,
                            "emulated_position": False,
                        }
                        for n, p in zip(names, observed)
                    ],
                }
            )
        placements.append({"id": f"placement-{i}", "rows": rows})
    return config, policy, placements


def reducer(config, placements, **kwargs):
    return Reconciler(
        {
            "entities": {
                p["id"]: {"options": list(config["sites"]), "required_gates": GATES}
                for p in placements
            },
            "unmatched_before_ask": 2,
            "max_prompts_per_context": 1,
        },
        **kwargs,
    )


def test_numeric_assignment_stays_hypothesis_without_consistency_and_resumes(tmp_path):
    config, policy, placements = fixture()
    original = deepcopy(placements)
    # All-candidate convergence under the configured empirical shared model is
    # not promised. Preserve its bounded refusal for these new coordinates.
    bounded = DeclaredSiteGates(config, policy).evaluate(placements)
    assert bounded["assignment"]["status"] == "unavailable"
    assert any(not c["converged"] for c in bounded["assignment"]["candidates"])
    # Separate declared isotropic synthetic model exercises a supported path;
    # this does not change the live config, optimizer limits or failed result.
    config["noise"]["within_covariance_m2"] = [(0.0001 * np.eye(3)).tolist()] * 25
    config["noise"]["shared_shape_loading_m"] = np.zeros((75, 1)).tolist()
    config["noise"]["shared_view_covariance"] = np.zeros((6, 6)).tolist()
    plugin = DeclaredSiteGates(config, policy)
    report = plugin.evaluate(placements)
    assert placements == original
    assert report["assignment"]["status"] == "assigned", report["assignment"]
    assert report["assignment"]["selected"] == dict(
        zip([p["id"] for p in placements], list(config["sites"])[::-1])
    )
    with Journal(tmp_path / "beliefs.jsonl") as journal:
        core = reducer(config, placements, journal=journal)
        core.submit(report["context_event"])
        for event in report["events"]:
            assert (
                len(event["sources"]) == 63
            )  # each assignment depends on all placements
            assert set(event["candidates"]) == set(config["sites"])
            assert core.submit(event)
            assert not core.submit(event)
        snapshot, plans = core.snapshot(), core.plans()
        assert all(
            v["status"] == "hypothesised" and v["waiting_for"] == ["consistency"]
            for v in snapshot["entities"].values()
        )
        assert not any(p["kind"] in {"commit", "ask"} for p in plans)
    with Journal(tmp_path / "beliefs.jsonl") as journal:
        resumed = reducer(config, placements, journal=journal)
        assert resumed.snapshot() == snapshot and resumed.plans() == plans
    assert plugin.evaluate(placements) == report


def test_single_placement_ambiguity_and_shape_stillness_failures():
    config, policy, placements = fixture(1)
    plugin = DeclaredSiteGates(config, policy)
    report = plugin.evaluate(placements)
    assert report["assignment"]["status"] == "ambiguous"
    assert all(
        v["assignment"] == "unknown" for v in report["events"][0]["candidates"].values()
    )
    moving = deepcopy(placements)
    for row in moving[0]["rows"]:
        for joint in row["joints"]:
            joint["position_m"][0] += 0.00004 * row["monotonic_ms"]
    report = plugin.evaluate(moving)
    assert report["placements"][0]["gates"] == {"shape": "pass", "stillness": "fail"}
    assert (
        report["assignment"]["status"] == "pending"
        and not report["assignment"]["candidates"]
    )
    misshaped = deepcopy(placements)
    for row in misshaped[0]["rows"]:
        row["joints"][0]["position_m"][2] += 0.2
    report = plugin.evaluate(misshaped)
    assert report["placements"][0]["gates"]["shape"] == "fail"
    assert report["assignment"]["status"] == "pending"
    partial = deepcopy(placements)
    partial[0]["rows"] = partial[0]["rows"][:10]
    assert plugin.evaluate(partial)["placements"][0]["gates"]["stillness"] == "unknown"


@pytest.mark.parametrize(
    "mutation",
    [
        lambda p: p[0]["rows"][-1]["reference"].update(generation=1),
        lambda p: p[0]["rows"][-1].update(visibility="hidden"),
        lambda p: p[0]["rows"][-1].update(tracking_interruption_count=1),
        lambda p: p[0]["rows"][-1]["source"].update(runtime_id=3),
        lambda p: p[0]["rows"][-1]["joints"][0].update(emulated_position=True),
        lambda p: p[0]["rows"][-1]["joints"].pop(),
        lambda p: p[0]["rows"][-1].update(id=p[0]["rows"][0]["id"]),
        lambda p: p[0]["rows"][-1].update(joints=deepcopy(p[0]["rows"][-2]["joints"])),
        lambda p: p[0]["rows"][-1]["clocks"].update(performance_now_ms=float("nan")),
        lambda p: p[0]["rows"][-1]["clocks"].update(time_origin_ms=12345),
        lambda p: p[0]["rows"][-1].update(role="arm"),
        lambda p: p[0]["rows"][-1].update(tracking_interruption_count=False),
    ],
)
def test_invalid_window_is_not_a_negative_measurement(mutation):
    config, policy, placements = fixture(1)
    mutation(placements)
    with pytest.raises(ValueError):
        DeclaredSiteGates(config, policy).evaluate(placements)


def test_metrics_match_existing_browser_gate_without_replacing_ready():
    config, policy, placements = fixture(1)
    plugin = DeclaredSiteGates(config, policy)
    report = plugin.evaluate(placements)
    data = {
        "spec": {
            "template": config["wire"]["hand_fiducial"]["joints_local_m"],
            "policy": {**policy, "timeout_ms": 2000},
        },
        "rows": placements[0]["rows"],
    }
    script = """
import fs from 'node:fs';
import {HandFiducialGate} from './demo/arm-view/hand_fiducial.mjs';
const {spec,rows}=JSON.parse(fs.readFileSync(0,'utf8'));
const gate=new HandFiducialGate(spec);gate.arm(0);let last;
for(const row of rows)last=gate.step(row);
console.log(JSON.stringify(last));
"""
    answer = json.loads(
        subprocess.check_output(
            ["node", "--input-type=module", "-e", script],
            input=json.dumps(data),
            text=True,
            cwd=ROOT,
        )
    )
    assert answer["accepted"]
    metrics = report["placements"][0]["metrics"]
    assert metrics["spread90_m"] == pytest.approx(answer["spread90_m"], abs=1e-12)
    assert metrics["latest_displacement_m"] == pytest.approx(
        answer["latest_displacement_m"], abs=1e-12
    )
    # Python checks every row's fit; browser reports the final row's fit.
    assert metrics["shape_rms_max_m"] >= answer["shape"]["rms_m"] - 1e-10


def test_covariance_order_and_nonconvergence_do_not_invent_support(monkeypatch):
    import reconcile_plugins.declared_sites as adapter

    config, policy, placements = fixture(1)
    plugin = DeclaredSiteGates(config, policy)
    assert list(plugin.names) == config["noise"]["joint_names"]

    def unavailable(*args, **kwargs):
        raise np.linalg.LinAlgError("unsupported covariance")

    monkeypatch.setattr(adapter, "score_assignments", unavailable)
    report = plugin.evaluate(placements)
    assert report["assignment"]["status"] == "unavailable"
    assert all(
        v["assignment"] == "unknown" and v["consistency"] == "unknown"
        for v in report["events"][0]["candidates"].values()
    )
    monkeypatch.setattr(
        adapter,
        "score_assignments",
        lambda *args, **kwargs: {
            "status": "unmatched",
            "reason": "No joint assignment passes",
            "selected": {},
            "candidates": [],
        },
    )
    report = plugin.evaluate(placements)
    assert all(
        v["assignment"] == "unknown" for v in report["events"][0]["candidates"].values()
    )


def test_bounded_windows_source_dependencies_and_copied_configuration():
    config, policy, placements = fixture(2)
    plugin = DeclaredSiteGates(config, policy)
    expected = plugin.evaluate(placements[:1])
    # Mutating the caller's declarations cannot change an existing interpreter.
    config["sites"].clear()
    policy["shape_rms_m"] = 1e9
    assert plugin.evaluate(placements[:1]) == expected
    reused = deepcopy(placements)
    reused[1]["rows"][0]["id"] = reused[0]["rows"][0]["id"]
    with pytest.raises(ValueError, match="duplicate original sources"):
        plugin.evaluate(reused)
    crossed = deepcopy(placements)
    for row in crossed[1]["rows"]:
        row["reference"]["generation"] = 1
    with pytest.raises(ValueError, match="share the original reference"):
        plugin.evaluate(crossed)
    too_many = deepcopy(placements[:1])
    too_many[0]["rows"] *= 4
    with pytest.raises(ValueError, match="bounded explicit window"):
        plugin.evaluate(too_many)
    too_large = deepcopy(placements[:1])
    too_large[0]["extra"] = "x" * (2 * 1024 * 1024)
    with pytest.raises(ValueError, match="budget"):
        plugin.evaluate(too_large)
    gap = deepcopy(placements[:1])
    gap[0]["rows"] = gap[0]["rows"][:8] + gap[0]["rows"][11:]
    assert plugin.evaluate(gap)["placements"][0]["gates"]["stillness"] == "unknown"
