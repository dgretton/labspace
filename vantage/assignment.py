"""Bounded Labspace correspondence scoring, independent of Nestbox estimates.

Each supplied group is one explicitly selected placement, not a tracking identity.
Scores are conditional on the empirical template/noise. Gates are interaction
heuristics, not calibrated probabilities or proof that a physical site is correct.
"""

from itertools import permutations

import numpy as np
from scipy.linalg import block_diag, solve_triangular
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation

POLICY = {
    "id": "declared-sites-v1",
    "max_sites": 3,
    "max_placements": 3,
    "max_evaluations": 80,
    "optimizer": "Levenberg-Marquardt, rigid SVD seed; local convergence only",
    "max_weighted_rms": 3.0,
    "min_relative_margin": 0.2,
    "meaning": "Conditional heuristic gates, not posterior confidence or physical accuracy",
}


def check_sites(sites):
    if not isinstance(sites, dict) or not 1 <= len(sites) <= POLICY["max_sites"]:
        raise ValueError("Declare one to three sites")
    if any(not isinstance(n, str) or not n or len(n) > 100 for n in sites):
        raise ValueError("Bounded site names required")
    values = np.array(list(sites.values()), dtype=float)
    if values.shape != (len(sites), 3) or not np.isfinite(values).all():
        raise ValueError("Finite metre site offsets required")
    warnings, seen = [], []
    for a, b in permutations(sites, 2):
        delta = np.array(sites[b]) - sites[a]
        if np.linalg.norm(delta) < 1e-9:
            warnings.append(f"Coincident sites: {a}, {b}")
        for x, y, previous in seen:
            if np.allclose(delta, previous, rtol=0, atol=1e-9):
                warnings.append(f"Repeated displacement: {x} -> {y} and {a} -> {b}")
        seen.append((a, b, delta))
    return warnings


def _rigid(x, y):
    u, _, vt = np.linalg.svd((x - x.mean(0)).T @ (y - y.mean(0)))
    r = vt.T @ np.diag([1, 1, np.linalg.det(vt.T @ u.T)]) @ u.T
    return r, y.mean(0) - x.mean(0) @ r.T


def score_assignments(wire, noise, groups, sites, names, *, cancelled=lambda: False):
    warnings = check_sites(sites)
    count = len(groups)
    if not 1 <= count <= len(sites):
        raise ValueError("One placement per distinct declared site; at most three")
    contexts = {(g["session"], str(sorted(g["reference"].items()))) for g in groups}
    if len(contexts) != 1 or len({g["id"] for g in groups}) != count:
        raise ValueError("Distinct placements in one session/reference required")
    template = np.array([wire["hand_fiducial"]["joints_local_m"][n] for n in names])
    observed = np.concatenate([np.asarray(g["mean"]) for g in groups])
    if template.shape != (25, 3) or observed.shape != (25 * count, 3):
        raise ValueError("25 matched joints per placement required")
    if not np.isfinite(template).all() or not np.isfinite(observed).all():
        raise ValueError("Finite joint coordinates required")
    if np.linalg.matrix_rank(template - template.mean(0)) < 2:
        raise ValueError("Template cannot constrain a rigid orientation")
    # Full within-placement shared pose and across-placement shape correlation.
    # Count inflation avoids treating repeated views as independent precision.
    # Use a common local hand-centre chart for every candidate; a more distant
    # candidate must not earn a lower score just by receiving a larger covariance.
    jac = []
    for x, y, z in template - np.asarray(noise["center_m"]):
        skew = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
        jac.append(np.column_stack([-skew, np.eye(3)]))
    jac = np.concatenate(jac)
    within = block_diag(*np.asarray(noise["within_covariance_m2"]))
    pose = jac @ np.asarray(noise["shared_view_covariance"]) @ jac.T
    shape = np.asarray(noise["shared_shape_loading_m"])
    shared = np.tile(shape, (count, 1))
    cov = block_diag(*([count * (within + pose)] * count)) + shared @ shared.T
    if cov.shape != (75 * count, 75 * count) or not np.isfinite(cov).all():
        raise ValueError("Finite matching empirical covariance required")
    if not np.allclose(cov, cov.T):
        raise ValueError("Symmetric covariance required")
    chol = np.linalg.cholesky(cov)
    candidates = []
    for chosen in permutations(sites, count):
        if cancelled():
            raise ValueError("Assignment cancelled")
        local = np.concatenate([template + sites[s] for s in chosen])
        r, t = _rigid(local, observed)
        seed = np.r_[Rotation.from_matrix(r).as_rotvec(), -t @ r]

        def residual(p, local=local):
            if cancelled():
                raise ValueError("Assignment cancelled")
            # Observations in candidate local coordinates; covariance is common
            # to candidates and its determinant is invariant under this rotation.
            delta = observed @ Rotation.from_rotvec(p[:3]).as_matrix() + p[3:] - local
            return solve_triangular(chol, delta.ravel(), lower=True)

        opt = least_squares(
            residual, seed, method="lm", max_nfev=POLICY["max_evaluations"]
        )
        r = Rotation.from_rotvec(opt.x[:3]).as_matrix()
        t = -r @ opt.x[3:]
        delta = local @ r.T + t - observed
        candidates.append(
            {
                "assignment": dict(zip([g["id"] for g in groups], chosen, strict=True)),
                "score": float(opt.fun @ opt.fun),
                "weighted_rms": float(np.sqrt(np.mean(opt.fun**2))),
                "rms_m": float(np.sqrt(np.mean(np.sum(delta**2, axis=1)))),
                "per_placement_rms_m": {
                    g["id"]: float(np.sqrt(np.mean(np.sum(d**2, axis=1))))
                    for g, d in zip(groups, delta.reshape(count, 25, 3), strict=True)
                },
                "converged": bool(opt.success),
                "evaluations": opt.nfev,
            }
        )
    candidates.sort(key=lambda c: c["score"])
    best = candidates[0]
    second = candidates[1]["score"] if len(candidates) > 1 else None
    margin = (
        None
        if second is None
        else max(0.0, (second - best["score"]) / max(second, 1e-10))
    )
    if not all(c["converged"] for c in candidates):
        status, reason = "unavailable", "A candidate did not converge within its bound"
    elif best["weighted_rms"] > POLICY["max_weighted_rms"]:
        status, reason = (
            "unmatched",
            "No full assignment passes the conditional residual gate; no single placement is blamed",
        )
    elif count == 1 and len(sites) > 1:
        status, reason = (
            "ambiguous",
            "One placement cannot identify absolute site under free translation; move to another declared site",
        )
    elif margin is not None and margin < POLICY["min_relative_margin"]:
        status, reason = "ambiguous", "Candidate margin is small; retain alternatives"
    else:
        status, reason = "assigned", "Conditional residual and margin heuristics passed"
    return {
        "status": status,
        "reason": reason,
        "policy": POLICY,
        "author": "labspace-declared-sites-v1",
        "warnings": warnings,
        "relative_margin": margin,
        "candidates": candidates,
        "selected": best["assignment"] if status == "assigned" else {},
        "sources": [
            {k: g[k] for k in ["id", "record_ids", "session", "reference"]}
            for g in groups
        ],
    }
