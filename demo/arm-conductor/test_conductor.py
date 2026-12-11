"""Closed-loop simulation of the conductor: Move -> admitted rows -> implicit refit -> next proposal."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import conductor
from sim import SimArmView


def rot_err_deg(A, B):
    R = A[:3, :3].T @ B[:3, :3]
    return np.degrees(np.arccos(np.clip((np.trace(R) - 1) / 2, -1, 1)))


def run(seed, rounds=10, verbose=True):
    config, model, template, noise = conductor.nominal(
        config=Path(__file__).resolve().parent.parent / "arm-synthetic/example.json"
    )
    lo, hi = np.asarray(config["command_bounds_m"])
    sim = SimArmView(config, template, seed=seed)
    c = conductor.Conductor(
        model, template, noise, conductor.Reach.box(lo, hi), clock=sim.now
    )
    truth = generate_truth(config)
    history = []
    for i in range(rounds):
        c.observe_client_clock(
            sim.now() - 3456.0
        )  # headset clock 3.456 s behind windflower
        p = c.state()["proposal"]
        # stale and mismatched presses are dropped
        assert not c.request_move(p["id"], sim.now() - 3456.0 - 10_000, sim.send)[
            "sent"
        ]
        assert not c.request_move("nope", sim.now(), sim.send)["sent"]
        assert not c.request_move(p["id"], float("nan"), sim.send)["sent"]
        r = c.request_move(p["id"], sim.now() - 3456.0, sim.send)
        assert r["sent"], r
        rows = sim.drain()
        if i % 2:  # lab-view style: rows carry the acknowledged command id explicitly
            for row in rows:
                row["conductor_command"] = {
                    "id": r["command"]["id"],
                    "proposal_id": p["id"],
                    "requested_ms": r["command"]["sent_ms"],
                }
        c.ingest(rows)
        c.refit_once()
        s = c.state()
        if s["estimate"]:
            T = np.asarray(s["estimate"]["T_target_source"])
            terr = np.linalg.norm(T[:3, 3] - truth[:3, 3]) * 1000
            rerr = rot_err_deg(T, truth)
            cov = s["estimate"]["conditional_covariance"]
            sd = None if cov is None else np.sqrt(np.diag(cov))
            history.append((i + 1, terr, rerr))
            if verbose:
                print(
                    f"seed {seed} round {i + 1}: {s['estimate']['commands']} commands, T err {terr:5.1f} mm {rerr:4.2f} deg, "
                    f"rms {s['estimate']['rms_m'] * 1000:4.1f} mm, sd rot {None if sd is None else np.round(np.degrees(sd[:3]), 2)} "
                    f"trans {None if sd is None else np.round(sd[3:] * 1000, 1)} mm | next: {s['proposal']['why']}"
                )
    return history


def generate_truth(config):
    import generate

    return np.asarray(generate.transform(config["T_vr_base"]))


def edge_cases():
    config, model, template, noise = conductor.nominal(
        config=Path(__file__).resolve().parent.parent / "arm-synthetic/example.json"
    )
    lo, hi = np.asarray(config["command_bounds_m"])
    # infeasible reach -> explicit unavailable proposal, no exceptions
    bad = conductor.Conductor(model, template, noise, conductor.Reach.box(hi, lo))
    s = bad.state()["proposal"]
    assert s["unavailable"] and s["id"] is None, s
    assert not bad.request_move(None, 0.0, lambda x: 1)["sent"]
    # an XR frame change: rows from the old frame are never mixed with the new one
    sim = SimArmView(config, template, seed=7)
    c = conductor.Conductor(
        model, template, noise, conductor.Reach.box(lo, hi), clock=sim.now
    )
    for i in range(4):
        c.observe_client_clock(sim.now() - 3456.0)
        p = c.state()["proposal"]
        c.request_move(p["id"], sim.now() - 3456.0, sim.send)
        c.ingest(sim.drain())
    est = c.refit_once()
    assert (
        est
        and est["reference"]["id"] == "sim-reference"
        and est["session"] == sim.session
    )
    sim.reference = {"id": "new-reference", "type": "local-floor", "generation": 0}
    c.observe_client_clock(sim.now() - 3456.0)
    p = c.state()["proposal"]
    c.request_move(p["id"], sim.now() - 3456.0, sim.send)
    c.ingest(sim.drain())
    est1 = (
        c.refit_once()
    )  # always report: one view in the new frame already yields a provisional fit
    assert est1 and est1["reference"]["id"] == "new-reference" and est1["commands"] == 1
    assert est1["constraint"].startswith("1 pose(s)"), est1["constraint"]
    assert (
        c.state()["estimate"]["reference"]["id"] == "new-reference"
    )  # the new fit carries its OWN binding; old-frame rows are not mixed in
    # skip refuses while a move is in flight
    c.in_flight = True
    before = c.state()["proposal"]["id"]
    assert c.skip(before)["id"] == before
    c.in_flight = False
    # malformed rows are ignored without exceptions
    assert (
        c.ingest(
            [
                {"kind": "hand", "role": "arm", "admission": {"accepted": True}},
                "junk",
                None,
            ]
        )
        == 0
    )
    print(
        "OK: edge cases (infeasible reach, frame change, skip during move, malformed rows, NaN time)"
    )


if __name__ == "__main__":
    edge_cases()
    worst = []
    for seed in (1, 2, 3):
        h = run(seed)
        worst.append(h[-1])
    for n, t, r in worst:
        assert t < 40 and r < 3, (t, r)
    print(
        "OK: final alignment within 40 mm / 3 deg of truth in all seeds (nominal model, synthetic distortion + view bias)"
    )
