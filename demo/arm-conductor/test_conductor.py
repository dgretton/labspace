"""Closed-loop simulation of the conductor: Move -> admitted rows -> implicit refit -> next proposal."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import conductor  # noqa: E402
from sim import SimArmView  # noqa: E402


def rot_err_deg(A, B):
    R = A[:3, :3].T @ B[:3, :3]
    return np.degrees(np.arccos(np.clip((np.trace(R) - 1) / 2, -1, 1)))


def run(seed, rounds=10, verbose=True):
    config, model, template, noise = conductor.nominal()
    lo, hi = np.asarray(config["command_bounds_m"])
    sim = SimArmView(config, template, seed=seed)
    c = conductor.Conductor(model, template, noise, conductor.Reach.box(lo, hi), clock=sim.now)
    truth = generate_truth(config)
    history = []
    for i in range(rounds):
        c.observe_client_clock(sim.now() - 3456.0)  # headset clock 3.456 s behind windflower
        p = c.state()["proposal"]
        # stale and mismatched presses are dropped
        assert not c.request_move(p["id"], sim.now() - 3456.0 - 10_000, sim.send)["sent"]
        assert not c.request_move("nope", sim.now(), sim.send)["sent"]
        r = c.request_move(p["id"], sim.now() - 3456.0, sim.send)
        assert r["sent"], r
        c.ingest(sim.drain())
        est = c.refit_once()
        s = c.state()
        if s["estimate"]:
            T = np.asarray(s["estimate"]["T_target_source"])
            terr = np.linalg.norm(T[:3, 3] - truth[:3, 3]) * 1000
            rerr = rot_err_deg(T, truth)
            cov = s["estimate"]["conditional_covariance"]
            sd = None if cov is None else np.sqrt(np.diag(cov))
            history.append((i + 1, terr, rerr))
            if verbose:
                print(f"seed {seed} round {i+1}: {s['estimate']['commands']} commands, T err {terr:5.1f} mm {rerr:4.2f} deg, "
                      f"rms {s['estimate']['rms_m']*1000:4.1f} mm, sd rot {None if sd is None else np.round(np.degrees(sd[:3]),2)} "
                      f"trans {None if sd is None else np.round(sd[3:]*1000,1)} mm | next: {s['proposal']['why']}")
    return history


def generate_truth(config):
    import generate
    return np.asarray(generate.transform(config["T_vr_base"]))


if __name__ == "__main__":
    worst = []
    for seed in (1, 2, 3):
        h = run(seed)
        worst.append(h[-1])
    for n, t, r in worst:
        assert t < 40 and r < 3, (t, r)
    print("OK: final alignment within 40 mm / 3 deg of truth in all seeds (nominal model, synthetic distortion + view bias)")
