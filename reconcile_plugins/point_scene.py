"""An explicit finite generative lab scene, independent of Nestbox.

y_i = R_h,frame p_h,feature(t_i) + translation_h,frame + shared_error_i + e_i.
Translations and declared shared Gaussian errors are integrated jointly, not fitted
then counted as known. Rotations/correspondences are finite declared conditions.
"""

import json

import numpy as np
from scipy.linalg import block_diag, cholesky, solve_triangular

from reconcile.core import canonical, identifier


def vector(value):
    result = np.asarray(value, dtype=float)
    if result.shape != (3,) or not np.isfinite(result).all():
        raise ValueError("Finite three-vector required")
    return result


def covariance(value, *, positive=False, dimension=None):
    result = np.asarray(value, dtype=float)
    if (
        result.ndim != 2
        or result.shape[0] != result.shape[1]
        or not 1 <= result.shape[0] <= 32
        or (dimension is not None and result.shape != (dimension, dimension))
        or not np.isfinite(result).all()
        or not np.allclose(result, result.T, atol=1e-14, rtol=1e-12)
    ):
        raise ValueError("Finite symmetric covariance required")
    eig = np.linalg.eigvalsh(result)
    if eig.min() < 0 or (positive and eig.min() <= 0):
        raise ValueError("Positive covariance required")
    return result


class PointSceneModel:
    """Exact finite-condition posterior likelihood with Gaussian marginalization.

    No inferred noise, clock conversion, Nestbox transform, default rotation,
    hypothesis pruning, capture or effect. This is a bounded supported model, not
    an automatic model of every lab condition or calibrated sensor likelihood.
    """

    def __init__(self, definition):
        self._raw = canonical(definition)
        if len(self._raw) > 2 * 1024 * 1024:
            raise ValueError("Scene exceeds 2 MiB")
        self._d = json.loads(self._raw)
        if set(self._d) != {"id", "conditions", "features", "shared"}:
            raise ValueError("Exact scene definition required")
        identifier(self._d["id"])
        if (
            not 1 <= len(self._d["conditions"]) <= 256
            or not 1 <= len(self._d["features"]) <= 1024
        ):
            raise ValueError("Bounded finite scene required")
        for key, feature in self._d["features"].items():
            identifier(key)
            if set(feature) != {"point", "motion"}:
                raise ValueError("Explicit point and motion (or null) required")
            vector(feature["point"])
            motion = feature["motion"]
            if motion is not None:
                if (
                    set(motion) != {"clock", "origin_ns", "velocity"}
                    or type(motion["origin_ns"]) is not int
                ):
                    raise ValueError("Explicit native observation-time motion required")
                identifier(motion["clock"])
                vector(motion["velocity"])
        if len(self._d["shared"]) > 32:
            raise ValueError("At most 32 declared shared error variables")
        for key, cov in self._d["shared"].items():
            identifier(key)
            covariance(cov)
        for key, condition in self._d["conditions"].items():
            identifier(key)
            if set(condition) != {"prior", "bindings", "frames"}:
                raise ValueError("Each condition needs prior, bindings and frames")
            for entity, slots in condition["bindings"].items():
                identifier(entity)
                if not slots:
                    raise ValueError("Declare condition feature bindings")
                for slot, feature in slots.items():
                    identifier(slot)
                    if feature not in self._d["features"]:
                        raise ValueError("Undeclared feature")
            for frame, pose in condition["frames"].items():
                identifier(frame)
                if set(pose) != {
                    "rotation",
                    "translation_mean",
                    "translation_covariance",
                    "reference",
                    "generation",
                }:
                    raise ValueError(
                        "Explicit frame rotation and translation prior required"
                    )
                identifier(pose["reference"])
                if type(pose["generation"]) is not int or pose["generation"] < 0:
                    raise ValueError("Explicit original frame generation required")
                rotation = np.asarray(pose["rotation"], dtype=float)
                if (
                    rotation.shape != (3, 3)
                    or not np.isfinite(rotation).all()
                    or not np.allclose(
                        rotation.T @ rotation, np.eye(3), atol=1e-10, rtol=0
                    )
                    or abs(np.linalg.det(rotation) - 1) > 1e-10
                ):
                    raise ValueError("Proper finite rotation required")
                vector(pose["translation_mean"])
                covariance(pose["translation_covariance"], dimension=3)

    @property
    def definition(self):
        return json.loads(self._raw)

    def validate(self, record):
        if set(record) != {
            "id",
            "sources",
            "entity",
            "slot",
            "frame",
            "clock",
            "time_ns",
            "reference",
            "generation",
            "acquisition",
            "point",
            "covariance",
            "shared",
        }:
            raise ValueError("Exact point observation fields required")
        for name in ("id", "entity", "slot", "frame", "clock", "reference"):
            identifier(record[name])
        if (
            type(record["generation"]) is not int
            or record["generation"] < 0
            or not isinstance(record["acquisition"], str)
        ):
            raise ValueError("Original context metadata required")
        if (
            type(record["time_ns"]) is not int
            or not -(2**63) <= record["time_ns"] < 2**63
        ):
            raise ValueError("Original integer observation time required")
        vector(record["point"])
        covariance(record["covariance"], positive=True, dimension=3)
        if not isinstance(record["shared"], dict):
            raise TypeError("Explicit shared-error loadings required")
        for key, loading in record["shared"].items():
            if key not in self._d["shared"]:
                raise ValueError("Undeclared shared error")
            values = np.asarray(loading, dtype=float)
            if (
                values.shape != (3, len(self._d["shared"][key]))
                or not np.isfinite(values).all()
            ):
                raise ValueError("Shared loading dimensions differ")

    def _waiting(self, record):
        for condition in self._d["conditions"].values():
            slots = condition["bindings"].get(record["entity"], {})
            if (
                record["slot"] not in slots
                or record["frame"] not in condition["frames"]
            ):
                return "scene lacks a binding or frame for this observation"
            pose = condition["frames"][record["frame"]]
            if (pose["reference"], pose["generation"]) != (
                record["reference"],
                record["generation"],
            ):
                return "original reference differs; no identity alignment assumed"
            motion = self._d["features"][slots[record["slot"]]]["motion"]
            if motion is not None and motion["clock"] != record["clock"]:
                return "motion clock differs; no clock mapping supplied"
        return None

    def prediction(self, condition_id, record):
        condition = self._d["conditions"][condition_id]
        feature = self._d["features"][
            condition["bindings"][record["entity"]][record["slot"]]
        ]
        pose = condition["frames"][record["frame"]]
        point = vector(feature["point"])
        if feature["motion"] is not None:
            motion = feature["motion"]
            if motion["clock"] != record["clock"]:
                raise ValueError("No mapping between observation and motion clocks")
            point = point + vector(motion["velocity"]) * (
                (record["time_ns"] - motion["origin_ns"]) / 1e9
            )
        return np.asarray(pose["rotation"]) @ point + vector(pose["translation_mean"])

    def evaluate(self, records):
        if len(records) > 128:
            raise ValueError(
                "Dense scene likelihood supports at most 128 point observations"
            )
        for record in records:
            self.validate(record)
        waiting = tuple(
            (r["id"], reason) for r in records if (reason := self._waiting(r))
        )
        skipped = {key for key, _ in waiting}
        rows = tuple(r for r in records if r["id"] not in skipped)
        used = tuple(r["id"] for r in rows)
        if not rows:
            return dict.fromkeys(self._d["conditions"], 0.0), used, waiting
        observed = np.concatenate([vector(r["point"]) for r in rows])
        noise = block_diag(*[np.asarray(r["covariance"]) for r in rows])
        # The same latent ID contributes one joint block across ALL measurements.
        for key, cov in sorted(self._d["shared"].items()):
            loading = np.vstack(
                [r["shared"].get(key, np.zeros((3, len(cov)))) for r in rows]
            )
            noise += loading @ np.asarray(cov) @ loading.T
        result = {}
        for key, condition in sorted(self._d["conditions"].items()):
            joint = noise.copy()
            for frame, pose in sorted(condition["frames"].items()):
                loading = np.vstack(
                    [
                        np.eye(3) if r["frame"] == frame else np.zeros((3, 3))
                        for r in rows
                    ]
                )
                joint += (
                    loading @ np.asarray(pose["translation_covariance"]) @ loading.T
                )
            delta = observed - np.concatenate([self.prediction(key, r) for r in rows])
            chol = cholesky(joint, lower=True)
            whitened = solve_triangular(chol, delta, lower=True)
            # Includes the normalizer; an optimized residual alone is not evidence.
            result[key] = float(
                -0.5
                * (
                    whitened @ whitened
                    + 2 * np.log(np.diag(chol)).sum()
                    + len(delta) * np.log(2 * np.pi)
                )
            )
        return result, used, waiting

    def interpretation(self, posterior):
        """Provisional joint MAP bindings, with marginal alternatives per entity/slot."""
        import hashlib

        if posterior.model_sha256 != hashlib.sha256(self._raw).hexdigest():
            raise ValueError("Posterior belongs to another scene")
        marginals = {}
        for key, probability in posterior.probabilities:
            for entity, slots in self._d["conditions"][key]["bindings"].items():
                for slot, feature in slots.items():
                    options = marginals.setdefault(entity, {}).setdefault(slot, {})
                    options[feature] = options.get(feature, 0.0) + probability
        return {
            "basis_sha256": posterior.basis_sha256,
            "condition": posterior.best,
            "bindings": {}
            if posterior.best is None
            else json.loads(
                canonical(self._d["conditions"][posterior.best]["bindings"])
            ),
            "marginals": marginals,
            "tied_conditions": list(posterior.tied),
            "meaning": "Provisional conditional model posterior, not calibrated physical confidence",
        }
