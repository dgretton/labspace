"""Numerical gate proposals for explicitly grouped hand-fiducial placements.

No capture, segmentation, selection write or effect is performed. In particular,
geometric agreement cannot substitute for a bound estimator-consistency gate.
"""

import copy
import hashlib
import json
from numbers import Real

import numpy as np

from reconcile.core import canonical, identifier
from vantage.assignment import POLICY, check_sites, score_assignments

GATES = ["shape", "stillness", "assignment", "consistency"]
MAX_ROWS = 64
MAX_BYTES = 2 * 1024 * 1024


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def number(value):
    if not isinstance(value, Real) or isinstance(value, bool) or not np.isfinite(value):
        raise ValueError("Finite numeric input required")
    return float(value)


def array(value, shape):
    out = np.asarray(value)
    if out.dtype.kind not in "fiu" or out.shape != shape or not np.isfinite(out).all():
        raise ValueError("Finite matching numeric geometry required")
    return out.astype(float)


class DeclaredSiteGates:
    """Stateless bounded interpreter over caller-selected raw placement windows.

    Configuration is copied and hashed. Thresholds are explicit application policy,
    not inferred from residuals; no calibrated probabilities are produced.
    """

    def __init__(self, config, policy):
        self._config = json.loads(canonical(config))
        self._policy = json.loads(canonical(policy))
        self.warnings = tuple(check_sites(self._config["sites"]))
        required = {
            "id",
            "minimum_samples",
            "minimum_span_ms",
            "window_ms",
            "maximum_gap_ms",
            "shape_rms_m",
            "joint_residual_m",
            "spread90_m",
            "latest_displacement_m",
        }
        if set(policy) != required:
            raise ValueError("Declare exact shape/stillness gate policy")
        identifier(policy["id"])
        if (
            type(policy["minimum_samples"]) is not int
            or not 2 <= policy["minimum_samples"] <= MAX_ROWS
        ):
            raise ValueError("Bounded integer sample count required")
        for name in required - {"id", "minimum_samples"}:
            if number(policy[name]) <= 0:
                raise ValueError("Positive gate thresholds required")
        if policy["minimum_span_ms"] > policy["window_ms"]:
            raise ValueError("Minimum span exceeds window")
        template = self._config["wire"]["hand_fiducial"]["joints_local_m"]
        self.names = tuple(self._config["noise"]["joint_names"])
        if (
            len(self.names) != 25
            or len(set(self.names)) != 25
            or set(self.names) != set(template)
        ):
            raise ValueError(
                "25 matching joint names in explicit covariance order required"
            )
        for name in self.names:
            identifier(name)
        self._template = array([template[n] for n in self.names], (25, 3))
        if np.linalg.matrix_rank(self._template - self._template.mean(0)) < 2:
            raise ValueError("Non-collinear template required")
        self.config_id, self.policy_id = digest(self._config), digest(self._policy)

    def _window(self, placement):
        identifier(placement["id"])
        rows = placement["rows"]
        if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_ROWS:
            raise ValueError("A placement needs one bounded explicit window")
        first = rows[0]
        ref = first["reference"]
        if (
            set(ref) != {"id", "type", "generation"}
            or ref["type"] != "local-floor"
            or type(ref["generation"]) is not int
            or ref["generation"] < 0
        ):
            raise ValueError("Exact local-floor reference required")
        identifier(ref["id"])
        identifier(first["session"])
        if first["source"]["handedness"] != "left":
            raise ValueError("Left hand-fiducial source required")
        runtime = first["source"]["runtime_id"]
        if type(runtime) is not int or runtime < 1:
            raise ValueError(
                "Positive runtime source handle required, not physical identity"
            )
        origin = number(first["clocks"]["time_origin_ms"])
        interruption = first["tracking_interruption_count"]
        if type(interruption) is not int or interruption < 0:
            raise ValueError("Nonnegative interruption count required")
        values, times, sources, shape_rms, shape_max = [], [], [], [], []
        for row in rows:
            identifier(row["id"])
            if (
                row.get("format") != "labspace-vantage-acquisition-v1"
                or row.get("kind") != "hand"
                or row.get("mode") != "hand_fiducial"
                or row.get("role") == "arm"
            ):
                raise ValueError("Declared-site hand-fiducial observations required")
            if number(row["clocks"]["time_origin_ms"]) != origin:
                raise ValueError("Window crosses original browser clock origins")
            if (
                row["session"] != first["session"]
                or row["reference"] != ref
                or row["source"] != first["source"]
                or row["visibility"] != "visible"
                or type(row["tracking_interruption_count"]) is not int
                or row["tracking_interruption_count"] != interruption
            ):
                raise ValueError(
                    "Window crosses source, reference or tracking interruption"
                )
            joints = row["joints"]
            by_name = {j["name"]: j for j in joints}
            if len(joints) != 25 or set(by_name) != set(self.names):
                raise ValueError("25 distinct matching joints required")
            for joint in joints:
                if (
                    joint["emulated_position"] is not False
                    or not 0 < number(joint["radius_m"]) < 1
                ):
                    raise ValueError("Unusable joint pose")
                q = array(joint["quaternion_xyzw"], (4,))
                if abs(np.linalg.norm(q) - 1) > 1e-3:
                    raise ValueError("Unit original quaternion required")
            observed = array([by_name[n]["position_m"] for n in self.names], (25, 3))
            if np.all(observed == observed[0]) or (
                values and np.array_equal(observed, values[-1])
            ):
                raise ValueError(
                    "Collapsed or repeated whole-hand sample is not new evidence"
                )
            times.append(number(row["clocks"]["performance_now_ms"]))
            sources.append(row["id"])
            # All 25 joints, proper rigid rotation, fixed scale, no exclusions.
            x, y = self._template - self._template.mean(0), observed - observed.mean(0)
            u, _, vt = np.linalg.svd(x.T @ y)
            rotation = vt.T @ np.diag([1, 1, np.linalg.det(vt.T @ u.T)]) @ u.T
            residual = np.linalg.norm(x @ rotation.T - y, axis=1)
            shape_rms.append(float(np.sqrt(np.mean(residual**2))))
            shape_max.append(float(residual.max()))
            values.append(observed)
        if len(set(sources)) != len(sources) or np.any(np.diff(times) <= 0):
            raise ValueError(
                "Distinct sources and increasing within-window clocks required"
            )
        p = self._policy
        span = times[-1] - times[0]
        if span > p["window_ms"]:
            raise ValueError(
                "Select a bounded current window; no automatic segmentation"
            )
        samples = np.asarray(values)
        centre = np.median(samples, axis=0)
        distances = np.linalg.norm(samples - centre, axis=2)
        spread, latest = (
            float(np.quantile(distances, 0.9, axis=0).max()),
            float(distances[-1].max()),
        )
        shape = (
            "pass"
            if max(shape_rms) <= p["shape_rms_m"]
            and max(shape_max) <= p["joint_residual_m"]
            else "fail"
        )
        enough = (
            len(rows) >= p["minimum_samples"]
            and span >= p["minimum_span_ms"]
            and np.all(np.diff(times) <= p["maximum_gap_ms"])
        )
        stillness = (
            "unknown"
            if not enough
            else "pass"
            if spread <= p["spread90_m"] and latest <= p["latest_displacement_m"]
            else "fail"
        )
        return {
            "id": placement["id"],
            "session": first["session"],
            "reference": ref,
            "mean": samples.mean(0).tolist(),
            "record_ids": sources,
            "gates": {"shape": shape, "stillness": stillness},
            "metrics": {
                "shape_rms_max_m": max(shape_rms),
                "joint_residual_max_m": max(shape_max),
                "spread90_m": spread,
                "latest_displacement_m": latest,
                "span_ms": span,
                "samples": len(rows),
            },
        }

    def evaluate(self, placements):
        raw = canonical(placements)
        if len(raw) > MAX_BYTES:
            raise ValueError("Serialized placement budget exceeded")
        placements = json.loads(raw)
        if not isinstance(placements, list) or not 1 <= len(placements) <= len(
            self._config["sites"]
        ):
            raise ValueError("One to three distinct declared placement slots required")
        groups = [self._window(p) for p in placements]
        if len({g["id"] for g in groups}) != len(groups):
            raise ValueError("Duplicate placement identity")
        contexts = {(g["session"], canonical(g["reference"])) for g in groups}
        if len(contexts) != 1:
            raise ValueError("All placements must share the original reference context")
        sources = [r for g in groups for r in g["record_ids"]]
        if len(sources) != len(set(sources)):
            raise ValueError("Placements cannot duplicate original sources")
        ready = all(set(g["gates"].values()) == {"pass"} for g in groups)
        result = {
            "status": "pending",
            "reason": "Every placement needs shape and stillness gates",
            "selected": {},
            "candidates": [],
        }
        if ready:
            try:
                result = score_assignments(
                    self._config["wire"],
                    self._config["noise"],
                    groups,
                    self._config["sites"],
                    self.names,
                )
            except (ValueError, np.linalg.LinAlgError) as e:
                result.update(status="unavailable", reason=str(e))
        context = {
            "session": groups[0]["session"],
            "reference": groups[0]["reference"]["id"],
            "generation": groups[0]["reference"]["generation"],
        }
        key = digest(
            {
                "raw": placements,
                "config": self.config_id,
                "policy": self.policy_id,
                "assignment_policy": POLICY,
            }
        )
        events = []
        for g in groups:
            selected = result["selected"].get(g["id"])
            assignment = {site: "unknown" for site in self._config["sites"]}
            if result["status"] == "assigned":
                assignment = {
                    s: "pass" if s == selected else "fail" for s in assignment
                }
            # A failed joint assignment cannot blame any particular placement.
            # Ambiguous/unmatched/unavailable outcomes keep each site's gate unknown.
            events.append(
                {
                    "id": key + "/" + digest(g["id"]),
                    "kind": "claim",
                    "entity": g["id"],
                    "context": context,
                    "sources": sorted(sources),
                    "candidates": {
                        site: {
                            **g["gates"],
                            "assignment": outcome,
                            "consistency": "unknown",
                        }
                        for site, outcome in assignment.items()
                    },
                }
            )
        return copy.deepcopy(
            {
                "format": "labspace-declared-site-gates-v1",
                "config_sha256": self.config_id,
                "policy_sha256": self.policy_id,
                "gate_policy": self._policy,
                "assignment_policy": POLICY,
                "configuration_warnings": list(self.warnings),
                "input_sha256": digest(placements),
                "context_event": {
                    "id": "context/" + digest(context),
                    "kind": "context",
                    "context": context,
                },
                "placements": groups,
                "assignment": result,
                "events": events,
                "meaning": "Local numeric gate proposals only; consistency unknown, no selection or physical identity",
            }
        )
