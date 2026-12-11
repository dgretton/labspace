"""Finite rigid-position hypotheses with correlated Gaussian measurement errors.

No estimator dependency: integrate the common translation with the same flat
location prior for all conditions, and enumerate explicitly supplied rotations.
The resulting translation-invariant likelihood is proper on the contrast space;
its common location-density constant cancels when comparing these conditions.
"""

from copy import deepcopy

import numpy as np
from scipy.linalg import block_diag, solve_triangular


def matrix(value, shape):
    a = np.asarray(value, dtype=float)
    if a.shape != shape or not np.isfinite(a).all():
        raise ValueError("Finite array with declared dimensions required")
    return a


class RigidPositionsModel:
    """Small, explicit full-joint model; never use fits or old labels as evidence.

    Up to three original 25-point positions, three sites and 4096 conditions.
    Rotation discretization, covariance, priors and exact reference are caller
    supplied. Probabilities are conditional on them, not physical confidence.
    """

    def __init__(self, definition):
        self.definition = deepcopy(definition)
        d = self.definition
        if d.get("format") != "labspace-rigid-positions-v1":
            raise ValueError("Explicit rigid positions model required")
        self.template = matrix(d["template_m"], (25, 3))
        self.center = matrix(d["noise_center_m"], (3,))
        self.slots = d["positions"]
        self.sites = d["sites"]
        if not 1 <= len(self.slots) <= 3 or len(set(self.slots)) != len(self.slots):
            raise ValueError("One to three distinct position IDs required")
        if not 1 <= len(self.sites) <= 3:
            raise ValueError("One to three explicit sites required")
        for site in self.sites.values():
            matrix(site, (3,))
        within = matrix(d["within_covariance_m2"], (25, 3, 3))
        view = matrix(d["shared_view_covariance"], (6, 6))
        self.shape = np.asarray(d["shared_shape_loading_m"], dtype=float)
        if (
            self.shape.ndim != 2
            or self.shape.shape[0] != 75
            or not 1 <= self.shape.shape[1] <= 75
            or not np.isfinite(self.shape).all()
        ):
            raise ValueError("Bounded finite shared shape loading required")
        for cov in [*within, view]:
            if (
                not np.allclose(cov, cov.T, rtol=0, atol=1e-12)
                or np.linalg.eigvalsh(cov).min() < 0
            ):
                raise ValueError("Symmetric positive semidefinite covariance required")
        scale = d["independent_covariance_scale"]
        if type(scale) not in (int, float) or not np.isfinite(scale) or scale <= 0:
            raise ValueError("Explicit positive covariance scale required")
        jac = []
        for x, y, z in self.template - self.center:
            skew = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
            jac.append(np.column_stack([-skew, np.eye(3)]))
        jac = np.concatenate(jac)
        self.block = scale * (block_diag(*within) + jac @ view @ jac.T)
        np.linalg.cholesky(self.block)
        if not 1 <= len(d["conditions"]) <= 4096:
            raise ValueError("One to 4096 conditions required")
        for c in d["conditions"].values():
            r = matrix(c["rotation"], (3, 3))
            if not np.allclose(
                r.T @ r, np.eye(3), rtol=0, atol=1e-10
            ) or not np.isclose(np.linalg.det(r), 1, rtol=0, atol=1e-10):
                raise ValueError("Proper rotations required")
            if set(c["assignment"]) != set(self.slots) or any(
                s not in self.sites for s in c["assignment"].values()
            ):
                raise ValueError("Every condition assigns every position to a site")

    def validate(self, record):
        matrix(record["points_m"], (25, 3))
        if not isinstance(record.get("reference"), dict) or not isinstance(
            record.get("session"), str
        ):
            raise ValueError("Original session/reference required")  # noqa: TRY004
        if len(record.get("clocks", [])) != len(record["sources"]):
            raise ValueError("Original clocks for every source required")

    def evaluate(self, records):
        used, waiting = [], []
        for record in sorted(records, key=lambda r: r["id"]):
            self.validate(record)
            if record["id"] not in self.slots:
                waiting.append((record["id"], "Position not declared in model"))
            elif (
                record["reference"] != self.definition["reference"]
                or record["session"] != self.definition["session"]
            ):
                waiting.append(
                    (record["id"], "Exact model session/reference unavailable")
                )
            else:
                used.append(record)
        conditions = self.definition["conditions"]
        if not used:
            return dict.fromkeys(conditions, 0.0), [], waiting
        count = len(used)
        shared = np.tile(self.shape, (count, 1))
        cov = block_diag(*([self.block] * count)) + shared @ shared.T
        chol = np.linalg.cholesky(cov)
        a = solve_triangular(chol, np.tile(np.eye(3), (25 * count, 1)), lower=True)
        q, r = np.linalg.qr(a, mode="reduced")
        normalizer = 2 * (
            np.log(np.diag(chol)).sum() + np.log(np.abs(np.diag(r))).sum()
        ) + (75 * count - 3) * np.log(2 * np.pi)
        observed = np.concatenate([record["points_m"] for record in used])
        observed = observed - observed.mean(0)
        logs = {}
        for key, c in conditions.items():
            anchor = np.asarray(self.sites[c["assignment"][used[0]["id"]]])
            local = np.concatenate(
                [
                    self.template
                    + (np.asarray(self.sites[c["assignment"][record["id"]]]) - anchor)
                    for record in used
                ]
            )
            delta = observed @ np.asarray(c["rotation"]) - local
            whitened = solve_triangular(chol, delta.ravel(), lower=True)
            residual = whitened - q @ (q.T @ whitened)
            logs[key] = float(-0.5 * (residual @ residual + normalizer))
        return logs, [record["id"] for record in used], waiting
