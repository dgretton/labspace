"""An explicit finite generative lab scene, independent of Nestbox.

y_i = R_h,frame p_h,feature(t_i) + translation_h,frame + shared_error_i + e_i.
Translations and declared shared Gaussian errors are integrated jointly, not fitted
then counted as known. Rotations/correspondences are finite declared conditions.
"""

import json

import numpy as np
from scipy.linalg import block_diag, cholesky, qr, solve_triangular

from reconcile.core import canonical, identifier

MAX_POINTS = 10000
MAX_LATENTS = 128
DENSE_POINTS = 128
QR_POINTS = 64


def _root(cov):
    """PSD square root; remove only exactly zero eigenvalues, not small modes."""
    values, axes = np.linalg.eigh(cov)
    if values.min() < 0:
        raise ValueError("Negative shared covariance eigenvalue")
    nonzero = values > 0
    return axes[:, nonzero] * np.sqrt(values[nonzero])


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
        if set(self._d) not in (
            {"id", "conditions", "features", "shared"},
            {"id", "conditions", "features", "shared", "site_profile"},
        ):
            raise ValueError("Exact scene definition required")
        if "site_profile" in self._d:
            from reconcile_plugins.site_scene import expand

            expanded, _ = expand(self._d["site_profile"])
            if canonical(expanded) != canonical(
                {k: v for k, v in self._d.items() if k != "site_profile"}
            ):
                raise ValueError("Site declaration and expanded point scene differ")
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
        if len(records) > MAX_POINTS:
            raise ValueError(
                "Scene likelihood supports at most 10000 point observations"
            )
        # Public direct calls have the same reduction order as the reusable core.
        records = tuple(sorted(records, key=lambda r: r["id"]))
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
        independent = tuple(cholesky(r["covariance"], lower=True) for r in rows)
        logdet = sum(2 * np.log(np.diag(c)).sum() for c in independent)
        shared_ids = sorted({k for r in rows for k in r["shared"]})
        shared = {k: _root(self._d["shared"][k]) for k in shared_ids}
        frames = sorted({r["frame"] for r in rows})
        result = {}
        for key, condition in sorted(self._d["conditions"].items()):
            translations = {
                f: _root(condition["frames"][f]["translation_covariance"])
                for f in frames
            }
            width = sum(r.shape[1] for r in (*shared.values(), *translations.values()))
            if width > MAX_LATENTS:
                if len(rows) > DENSE_POINTS:
                    raise ValueError(
                        "More than 128 active Gaussian latent dimensions requires "
                        "at most 128 supported points; history is not truncated"
                    )
                # Preserve the earlier small, high-dimensional supported profile.
                result[key] = self._dense_likelihood(key, rows)
                continue
            triangular = self._reduction(key, rows, independent, shared, translations)
            result[key] = float(
                -0.5
                * (
                    triangular[-1, -1] ** 2
                    + 2 * np.log(np.abs(np.diag(triangular)[:width])).sum()
                    + logdet
                    + 3 * len(rows) * np.log(2 * np.pi)
                )
            )
        return result, used, waiting

    def _reduction(self, key, rows, independent, shared, translations):
        width = sum(r.shape[1] for r in (*shared.values(), *translations.values()))
        # Integral over standardized z with prior N(0,I): whiten [B, delta],
        # append [I,0], and QR. The final residual is ||delta-Bz||²+||z||².
        # This avoids subtracting nearly equal Woodbury quadratic forms.
        # Each chunk reduces to the same small triangular sufficient statistic;
        # it is recomputed from originals, never persisted as a new prior.
        triangular = np.zeros((width + 1, width + 1))
        triangular[:width, :width] = np.eye(width)
        for start in range(0, len(rows), QR_POINTS):
            batch = rows[start : start + QR_POINTS]
            augmented = np.zeros((3 * len(batch), width + 1))
            for i, row in enumerate(batch):
                loading = np.zeros((3, width))
                at = 0
                for name, root in shared.items():
                    n = root.shape[1]
                    if name in row["shared"]:
                        loading[:, at : at + n] = np.asarray(row["shared"][name]) @ root
                    at += n
                for frame, root in translations.items():
                    n = root.shape[1]
                    if row["frame"] == frame:
                        loading[:, at : at + n] = root
                    at += n
                delta = vector(row["point"]) - self.prediction(key, row)
                augmented[3 * i : 3 * i + 3] = solve_triangular(
                    independent[start + i],
                    np.column_stack((loading, delta)),
                    lower=True,
                )
            triangular = qr(
                np.vstack((triangular, augmented)), mode="r", check_finite=True
            )[0][: width + 1]
        return triangular

    def _dense_likelihood(self, key, rows):
        """Bounded exact fallback for the original high-latent/small-data profile."""
        observed = np.concatenate([vector(r["point"]) for r in rows])
        noise = block_diag(*[np.asarray(r["covariance"]) for r in rows])
        # The same latent ID contributes one joint block across ALL measurements.
        for shared_id, cov in sorted(self._d["shared"].items()):
            loading = np.vstack(
                [r["shared"].get(shared_id, np.zeros((3, len(cov)))) for r in rows]
            )
            noise += loading @ np.asarray(cov) @ loading.T
        for frame, pose in sorted(self._d["conditions"][key]["frames"].items()):
            loading = np.vstack(
                [np.eye(3) if r["frame"] == frame else np.zeros((3, 3)) for r in rows]
            )
            noise += loading @ np.asarray(pose["translation_covariance"]) @ loading.T
        delta = observed - np.concatenate([self.prediction(key, r) for r in rows])
        chol = cholesky(noise, lower=True)
        whitened = solve_triangular(chol, delta, lower=True)
        return float(
            -0.5
            * (
                whitened @ whitened
                + 2 * np.log(np.diag(chol)).sum()
                + len(delta) * np.log(2 * np.pi)
            )
        )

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
        result = {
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
        if "site_profile" in self._d:
            from reconcile_plugins.site_scene import interpretation

            result.update(interpretation(self._d["site_profile"], posterior))
        return result

    def _frame_moments(self, posterior, condition_id, pair=None):
        """Frame translation moments conditional on ONE finite interpretation.

        Reconstruct from original evidence and prior. This is not a Nestbox pose,
        a mixture average, or a posterior predictive distribution for new noise.
        Shared errors are marginalized jointly, including their confounding with
        frame translations. Unobserved frames retain their explicit prior.
        """
        self.interpretation(posterior)  # Exact model identity check.
        condition = self._d["conditions"][condition_id]
        used = set(posterior.used)
        rows = tuple(json.loads(raw) for raw in posterior.evidence)
        rows = tuple(row for row in rows if row["id"] in used)
        shared_ids = sorted({key for row in rows for key in row["shared"]})
        shared = {key: _root(self._d["shared"][key]) for key in shared_ids}
        frames = sorted({row["frame"] for row in rows})
        translations = {
            frame: _root(condition["frames"][frame]["translation_covariance"])
            for frame in frames
        }
        width = sum(
            root.shape[1] for root in (*shared.values(), *translations.values())
        )
        result = json.loads(canonical(condition["frames"]))
        for frame, pose in result.items():
            pose["basis"] = "conditioned" if frame in frames else "prior"
        cross_covariance = np.zeros((3, 3))
        factors = {}
        if not rows:
            return result, cross_covariance
        if width <= MAX_LATENTS:
            triangular = self._reduction(
                condition_id,
                rows,
                tuple(cholesky(row["covariance"], lower=True) for row in rows),
                shared,
                translations,
            )
            upper = triangular[:width, :width]
            mean = solve_triangular(upper, triangular[:width, -1])
            inverse = solve_triangular(upper, np.eye(width))
            at = sum(root.shape[1] for root in shared.values())
            for frame, root in translations.items():
                n = root.shape[1]
                pose = result[frame]
                pose["translation_mean"] = (
                    vector(pose["translation_mean"]) + root @ mean[at : at + n]
                ).tolist()
                loading = root @ inverse[at : at + n]
                if pair and frame in pair:
                    factors[frame] = loading
                pose["translation_covariance"] = (loading @ loading.T).tolist()
                at += n
        else:
            # The existing high-latent profile is limited to 128 points.
            if len(rows) > DENSE_POINTS:
                raise ValueError("Unsupported conditional frame expansion")
            noise = block_diag(*[np.asarray(row["covariance"]) for row in rows])
            for key, root in shared.items():
                loading = np.vstack(
                    [
                        np.asarray(row["shared"].get(key, np.zeros((3, root.shape[0]))))
                        @ root
                        for row in rows
                    ]
                )
                noise += loading @ loading.T
            loadings = {}
            for frame, root in translations.items():
                loading = np.vstack(
                    [
                        root if row["frame"] == frame else np.zeros((3, root.shape[1]))
                        for row in rows
                    ]
                )
                loadings[frame] = loading
                noise += loading @ loading.T
            chol = cholesky(noise, lower=True)
            delta = np.concatenate(
                [
                    vector(row["point"]) - self.prediction(condition_id, row)
                    for row in rows
                ]
            )
            whitened = solve_triangular(chol, delta, lower=True)
            for frame, root in translations.items():
                cross = loadings[frame] @ root.T
                projected = solve_triangular(chol, cross, lower=True)
                if pair and frame in pair:
                    factors[frame] = projected.T
                pose = result[frame]
                pose["translation_mean"] = (
                    vector(pose["translation_mean"]) + projected.T @ whitened
                ).tolist()
                covariance = (
                    np.asarray(pose["translation_covariance"]) - projected.T @ projected
                )
                pose["translation_covariance"] = (
                    (covariance + covariance.T) / 2
                ).tolist()
        if pair and all(frame in factors for frame in pair):
            cross_covariance = factors[pair[0]] @ factors[pair[1]].T
            if width > MAX_LATENTS:
                cross_covariance = -cross_covariance
        return result, cross_covariance

    def conditioned_frames(self, posterior, condition_id):
        """Translation moments for one finite condition, from original evidence."""
        return self._frame_moments(posterior, condition_id)[0]

    def conditioned_pair(self, posterior, condition_id, source, target):
        """Conditional source-to-target transform, retaining joint translation error.

        Rotations are fixed by this finite condition. This is neither a mixture
        average nor a predictive measurement covariance or physical registration.
        Explicit frame priors are independent; shared measurement errors can create
        posterior cross covariance. Only the requested pair's block is retained.
        """
        frames, cross = self._frame_moments(posterior, condition_id, (source, target))
        a, b = frames[source], frames[target]
        if source == target:
            rotation, translation, covariance = np.eye(3), np.zeros(3), np.zeros((3, 3))
            cross = np.asarray(a["translation_covariance"])
        else:
            rotation = np.asarray(b["rotation"]) @ np.asarray(a["rotation"]).T
            translation = vector(b["translation_mean"]) - rotation @ vector(
                a["translation_mean"]
            )
            covariance = (
                np.asarray(b["translation_covariance"])
                + rotation @ np.asarray(a["translation_covariance"]) @ rotation.T
                - cross.T @ rotation.T
                - rotation @ cross
            )
            covariance = (covariance + covariance.T) / 2
        return frames, {
            "rotation": rotation.tolist(),
            "translation_mean": translation.tolist(),
            "translation_covariance": covariance.tolist(),
            "source_target_covariance": cross.tolist(),
            "source_basis": a["basis"],
            "target_basis": b["basis"],
        }
