"""Build the empirical demo model and replay only explicitly supplied new runs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from model import (
    JOINTS,
    SE3,
    SITES,
    apply,
    comparison,
    fit,
    load_clips,
    probe_rows,
    read_json,
    regularized,
    solve,
    train,
)


def tiling(wire, groups):
    template = np.array([wire["hand_fiducial"]["joints_local_m"][n] for n in JOINTS])
    poses = {
        site: fit.rigid(
            template, np.mean([g["mean"] for g in groups if g["site"] == site], axis=0)
        )
        for site in {g["site"] for g in groups}
    }
    front = poses["vantage-nest-17-front"]
    output = {}
    for site, pose in poses.items():
        rel = np.linalg.inv(front) @ pose
        delta = rel[:3, 3] - SITES[site]
        output[site] = {
            "measured_delta_m": rel[:3, 3].tolist(),
            "declared_delta_m": SITES[site],
            "delta_error_m": delta.tolist(),
            "error_mm": float(np.linalg.norm(delta) * 1000),
            "relative_angle_deg": float(
                np.rad2deg(np.linalg.norm(SE3.from_matrix(rel).log()[:3]))
            ),
        }
    return output


def run(wire_path, vantage, bridge, tip_path, output, accept=False):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    wire, wire_hash = read_json(wire_path)
    tip, tip_hash = read_json(tip_path)
    basis = np.column_stack([wire["frame"][k] for k in ["x_right", "y_up", "z_front"]])
    if (
        not np.allclose(basis.T @ basis, np.eye(3), atol=1e-8)
        or np.linalg.det(basis) < 0.999999
    ):
        raise ValueError("Require supplied right-handed wireframe")
    jv, rv, gv = load_clips(vantage)
    _jb, _rb, gb = load_clips(bridge)
    probes = probe_rows(jv, rv, tip, wire, accept_needs_review_tip=accept)
    excluded = [p for p in probes if p["name"] == "deck_BR"]
    selected = [p for p in probes if p["name"] != "deck_BR"]
    noise = train(wire, gv + gb)
    residual = [
        (basis.T @ (p["observed"] - wire["frame"]["origin_m"]) - p["local"])
        for p in selected
    ]
    noise["probe_covariance_m2"] = regularized(np.cov(residual, rowvar=False)).tolist()
    noise["probe_noise_note"] = (
        "Empirical same-data idealization discrepancy; conditional on fixed accepted tip. No calibrated per-touch/tip covariance supplied."
    )
    config = {
        "format": "labspace-vantage-config-v1",
        "alignment_model": "vantage-conditional-v3",
        "wire": wire,
        "wire_sha256": wire_hash,
        "noise": noise,
        "tip": tip,
        "tip_sha256": tip_hash,
        "accept_needs_review_tip": accept,
        "sites": SITES,
        "site_orientation_assumption": "Common seated orientation and translation-only grid transfer, explicitly assumed from supplied December 7 direction; runtime handles do not verify placement",
        "excluded_probe_features": ["deck_BR"],
        "exclusion_basis": "Supplied December 7 direction; original raw row and residual retained",
        "source_runs": {"vantage": fit.digest(vantage), "bridge": fit.digest(bridge)},
        "circularity": "Geometry and template derived from this Vantage run; training reuses both runs. Replay is a reconstruction/model check, never independent validation. New probe/hand routes still share SLAM and calibration errors.",
    }
    (output / "config.json").write_text(
        json.dumps(config, indent=2, allow_nan=False) + "\n"
    )
    report = {
        "configuration": config["source_runs"],
        "circularity": config["circularity"],
        "runs": {},
    }
    for name, groups, ps in [("vantage", gv, selected), ("bridge", gb, [])]:
        hand = solve(wire, noise, groups)
        probe = solve(wire, noise, [], ps) if ps else None
        combined = solve(wire, noise, groups, ps) if ps else hand
        report["runs"][name] = {
            "hand": hand,
            "probe": probe,
            "combined": combined,
            "comparison": comparison(probe, hand, wire),
            "tiling": tiling(wire, groups),
        }
        (output / f"{name}-result.json").write_text(
            json.dumps(report["runs"][name], indent=2, allow_nan=False) + "\n"
        )
        print(
            name,
            "hand RMS mm",
            hand["rms_m"] * 1000,
            "probe",
            None if probe is None else probe["rms_m"] * 1000,
            flush=True,
        )
    transform = np.array(report["runs"]["vantage"]["combined"]["T_quest_vantage"])
    report["excluded_probe_diagnostics"] = [
        {
            "name": p["name"],
            "record_id": p["id"],
            "residual_m": (p["observed"] - apply(transform, p["local"])).tolist(),
        }
        for p in excluded
    ]
    report["tip_covariance"] = tip.get("covariance")
    report["tip_loading_per_touch"] = {
        p["id"]: p["tip_loading"].tolist() for p in probes
    }
    report["physical_accuracy_covariance"] = None
    (output / "report.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n"
    )
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ["wire", "vantage", "bridge", "tip", "output"]:
        p.add_argument("--" + key, type=Path, required=True)
    p.add_argument("--accept-needs-review-tip", action="store_true")
    a = p.parse_args()
    run(a.wire, a.vantage, a.bridge, a.tip, a.output, a.accept_needs_review_tip)
