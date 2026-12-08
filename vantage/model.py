"""Application-owned fixed-feature alignment through Nestbox's spatial solver.

Raw research adapter: original XR clocks remain metadata. Solver slot 0 is an
algebraic static slot, not a physical TAI timestamp or managed publication.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np

TRANSFER = Path(__file__).resolve().parent.parent / "demo" / "lab-transfer"
sys.path.insert(0, str(TRANSFER))
import fit
from bridge import JOINTS, events_for
from nestbox.geometry import SE3, compose_with_cov
from nestbox.geometry.se3 import point_with_uncertainty
from nestbox.schema import model_pb2 as pb
from nestbox.schema import validation as v
from nestbox.solver.spatial import SpatialGraph

GUIDE = [
    "box_FTL",
    "box_FTR",
    "box_FBR",
    "box_FBL",
    "box_BTL",
    "box_BBL",
    "face_TL",
    "face_TR",
    "fold_R",
    "fold_L",
    "face_BL",
    "face_BR",
    "open_TL",
    "open_TR",
    "open_BR",
    "open_BL",
    "deck_FL",
    "deck_FR",
    "deck_BR",
    "deck_BL",
]
# Physical descriptions, not inferred Hamilton numeric indices. Dana's Dec 7 direction.
SITES = {
    "vantage-nest-17-front": [0.0, 0.0, 0.0],
    "vantage-nest-17-rear": [0.0, 0.0, -0.384],
    "vantage-nest-04-second-from-front": [-0.2925, 0.0, -0.096],
}
C = np.array([[1.0, 0.0, 0.0], [0.0, 0.0, -1.0], [0.0, 1.0, 0.0]])
BASIS = np.eye(4)
BASIS[:3, :3] = C  # native Y-up -> solver Z-up, proper rotation


def read_json(path):
    raw = Path(path).read_bytes()
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def vector(x):
    return fit.xyz(x)


def apply(matrix, points):
    return np.asarray(points) @ matrix[:3, :3].T + matrix[:3, 3]


def hand_points(row):
    joints = row.get("joints", row.get("raw", {}).get("joints", []))
    if len(joints) != 25 or {j["name"] for j in joints} != set(JOINTS):
        raise ValueError("Need the 25 distinct named joints")
    by_name = {j["name"]: j for j in joints}
    out = []
    for name in JOINTS:
        joint = by_name[name]
        if joint.get("emulated_position") or not 0 < joint["radius_m"] < 1:
            raise ValueError("Invalid/emulated joint")
        fit.rotation(joint["quaternion_xyzw"])
        out.append(vector(joint["position_m"]))
    result = np.array(out)
    if np.all(result == result[0]):
        raise ValueError("Collapsed hand")
    return result


def load_clips(path):
    journal, rows = fit.read_journal(path)
    events = events_for(journal)
    groups = []
    for end in events:
        if (
            end["type"] != "hand_fiducial-clip-end"
            or end["clip"]["reason"] != "Clip complete"
        ):
            continue
        clip = end["clip"]
        starts = [
            e
            for e in events
            if e["type"] == "hand_fiducial-clip-begin" and e["clip"]["id"] == clip["id"]
        ]
        selected = [
            r
            for r in rows
            if r.get("kind") == "hand_fiducial" and r["clip_id"] == clip["id"]
        ]
        if (
            len(starts) != 1
            or len(selected) != clip["count"]
            or not 3 <= len(selected) <= 100
        ):
            raise ValueError("Incomplete clip evidence")
        if (
            clip["ended_ms"] < clip["began_ms"] + 10000
            or starts[0]["clip"]["placement"] != clip["placement"]
        ):
            raise ValueError("Invalid clip bounds/placement")
        times = np.array([r["clocks"]["performance_now_ms"] for r in selected])
        if (
            not np.isfinite(times).all()
            or np.any(np.diff(times) <= 0)
            or times[0] < clip["began_ms"] + 1000
            or times[-1] >= clip["began_ms"] + 10000
        ):
            raise ValueError("Invalid clip clock interval")
        context = selected[0]["reference"]
        site = selected[0]["site_id"]
        if site not in SITES:
            raise ValueError(f"Undeclared deck site: {site}")
        if any(
            r["session"] != journal["session"]["session"]
            or r["reference"] != context
            or r["site_id"] != site
            or r["placement_id"] != clip["placement"]["id"]
            or r["source"] != selected[0]["source"]
            or r["visibility"] != "visible"
            for r in selected
        ):
            raise ValueError("Mixed clip context")
        if selected[0]["source"]["handedness"] != "left":
            raise ValueError("Left hand fiducial required")
        values = np.array([hand_points(r) for r in selected])
        groups.append(
            {
                "id": clip["id"],
                "site": site,
                "session": journal["session"]["session"],
                "reference": context,
                "mean": values.mean(0),
                "samples": values,
                "record_ids": [r["id"] for r in selected],
                "clocks": [r["clocks"] for r in selected],
            }
        )
    if not groups:
        raise ValueError("No selected complete clips")
    return journal, rows, groups


def regularized(cov):
    # Explicit 10% diagonal shrinkage for the small empirical sample. Not an
    # accuracy prior. Numerical eigenvalue floor is relative to measured scale.
    cov = np.asarray(cov)
    scale = float(np.trace(cov) / len(cov))
    if not np.isfinite(cov).all() or scale <= 0:
        raise ValueError("No empirical variance to qualify the model")
    return 0.9 * cov + 0.1 * np.diag(np.maximum(np.diag(cov), scale * 1e-6))


def train(wire, groups):
    template = np.array([wire["hand_fiducial"]["joints_local_m"][n] for n in JOINTS])
    center = template.mean(0)
    residual_means, within, poses, keys = [], [], [], []
    for g in groups:
        local = template + SITES[g["site"]]
        transform = fit.rigid(local, g["mean"])
        aligned = (g["samples"] - transform[:3, 3]) @ transform[:3, :3] - SITES[
            g["site"]
        ]
        residual_means.append((aligned.mean(0) - template).ravel())
        within.append(
            np.array([np.cov(aligned[:, j, :], rowvar=False) for j in range(25)])
        )
        # Pose variation within each session/site, at the hand centre to avoid
        # origin-dependent translation magnification. Shared across the solve.
        local_pose = transform.copy()
        local_pose[:3, 3] = apply(transform, center + SITES[g["site"]])
        poses.append(local_pose)
        keys.append((g["session"], g["site"]))
    shape = np.array(residual_means)
    shape = (shape - shape.mean(0)).T / np.sqrt(len(shape) - 1)
    deviations = []
    for key in sorted(set(keys)):
        indices = [i for i, k in enumerate(keys) if k == key]
        anchor = SE3.from_matrix(poses[indices[0]])
        delta = np.array(
            [anchor.inverse().compose(SE3.from_matrix(poses[i])).log() for i in indices]
        )
        deviations.extend(delta - delta.mean(0))
    # mixed rad/metre shrinkage is performed in a declared 0.1 m lever-arm chart
    units = np.diag([0.1] * 3 + [1.0] * 3)
    scaled = np.array(deviations) @ units
    pose_cov = (
        np.linalg.inv(units)
        @ regularized(np.cov(scaled, rowvar=False))
        @ np.linalg.inv(units)
    )
    within = np.mean(within, axis=0)
    return {
        "format": "labspace-vantage-noise-v1",
        "joint_names": JOINTS,
        "within_covariance_m2": [regularized(c).tolist() for c in within],
        "shared_shape_loading_m": shape.tolist(),
        "shared_view_covariance": pose_cov.tolist(),
        "center_m": center.tolist(),
        "training_clips": [
            {k: g[k] for k in ["id", "site", "session", "reference", "record_ids"]}
            for g in groups
        ],
        "model": "One full-rate scatter per clip mean (no /N); clip-count inflation; shared empirical shape; view-pose covariance inflated by all joint/view blocks (25 * clip count), with no fictitious pose measurement. 10% diagonal shrinkage; no calibrated absolute SLAM/template/tip uncertainty.",
        "physical_accuracy_covariance": None,
    }


def probe_rows(journal, rows, tip, wire, *, accept_needs_review_tip=False):
    if tip["status"] == "needs_review" and not accept_needs_review_tip:
        raise ValueError("Explicit --accept-needs-review-tip required")
    if (
        tip["format"] != "labspace-webxr-tip-v1"
        or tip["pose_source"] != "webxr-grip"
        or tip["status"] not in ["repeatability_checked", "needs_review"]
    ):
        raise ValueError("Incompatible tip")
    out = []
    for r in fit.active_points(rows):
        label = r["feature"]
        index = (
            fit.DIVOTS.index(label)
            if label in fit.DIVOTS
            else int(label.removeprefix("plane-")) + 3
        )
        if index >= len(GUIDE):
            raise ValueError("Unknown wireframe guide point")
        name = GUIDE[index]
        source = r["source"]
        if (
            source["handedness"] != tip["handedness"]
            or source["profiles"] != tip["profiles"]
            or r["mode"] != "stylus"
        ):
            raise ValueError("Tip source mismatch")
        p = r["raw"]["grip"]
        if p.get("emulated_position"):
            raise ValueError("Emulated probe")
        rotation = fit.rotation(p["quaternion_xyzw"])
        out.append(
            {
                "name": name,
                "local": np.array(wire["points_local_m"][name]),
                "observed": rotation @ vector(tip["tip_in_grip_m"])
                + vector(p["position_m"]),
                "id": r["id"],
                "reference": r["reference"],
                "session": r["session"],
                "clocks": r["clocks"],
                "tip_loading": rotation,
            }
        )
    if len({r["name"] for r in out}) != len(out):
        raise ValueError("Select duplicate probe touches explicitly")
    return out


def frame(name):
    return pb.Frame(
        id=name,
        owner="local-research",
        motion=pb.Frame.STATIC,
        visibility=pb.ENVIRONMENT,
    )


def solve(wire, noise, groups, probes=(), *, cancelled=None, sites=None):
    sites = SITES if sites is None else sites
    contexts = {
        (g["session"], json.dumps(g["reference"], sort_keys=True))
        for g in [*groups, *probes]
    }
    if len(contexts) != 1:
        raise ValueError(
            "One session/reference required; no cross-reset or cross-session join"
        )
    session, reference_raw = next(iter(contexts))
    reference = json.loads(reference_raw)
    template = np.array([wire["hand_fiducial"]["joints_local_m"][n] for n in JOINTS])
    local, observed = [], []
    for g in groups:
        local.extend(template + sites[g["site"]])
        observed.extend(g["mean"])
    for p in probes:
        local.append(p["local"])
        observed.append(p["observed"])
    seed = fit.rigid(local, observed)
    quest = f"vantage/quest-{session}"
    graph = SpatialGraph(
        "vantage",
        pb.Epoch(id="static-algebraic-slot-not-tai", start_ns=0, end_ns=1),
        "vantage-conditional-v3",
        frame("vantage/ideal"),
    )
    graph.add_frame(
        frame(quest), SE3.from_matrix(BASIS @ np.linalg.inv(seed) @ BASIS.T)
    )
    measurements = []
    shape = np.array(noise["shared_shape_loading_m"])
    center = np.array(noise["center_m"])
    R = seed[:3, :3]
    # Shared view-pose variation is an uncertainty model, never a made-up
    # pose observation. Inflate each 3x3 positional block by the number of
    # represented joint/view blocks. For a joint shared linear perturbation,
    # N * blockdiag(J_i C J_i.T) dominates J C J.T by Cauchy-Schwarz.
    # It is deliberately conservative within this local empirical model;
    # it does not qualify omitted absolute SLAM/template error.
    view_cov = np.array(noise["shared_view_covariance"])
    block_count = 25 * max(1, len(groups))
    for g in groups:
        for j, name in enumerate(JOINTS):
            p = template[j] + sites[g["site"]]
            d = p - center
            x, y, z = d
            skew_d = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
            jacobian = R @ np.column_stack([-skew_d, np.eye(3)])
            measurements.append(
                {
                    "id": f"{g['id']}-{j}",
                    "feature": f"{g['site']}/{name}",
                    "local": p,
                    "observed": g["mean"][j],
                    "cov": R
                    @ np.array(noise["within_covariance_m2"][j])
                    @ R.T
                    * max(1, len(groups))
                    + block_count * jacobian @ view_cov @ jacobian.T,
                    "shared": [
                        (
                            "hand-shape",
                            np.eye(shape.shape[1]),
                            R @ shape[j * 3 : j * 3 + 3],
                        ),
                    ],
                    "record_ids": g["record_ids"],
                    "group_id": g["id"],
                    "site": g["site"],
                    "joint": name,
                }
            )
    if probes:
        # Probe model residual is an empirical idealization discrepancy, NOT
        # independent tip calibration. Condition explicitly on this tip offset.
        cov = np.array(noise["probe_covariance_m2"])
        for p in probes:
            measurements.append(
                {
                    "id": p["id"],
                    "feature": p["name"],
                    "local": p["local"],
                    "observed": p["observed"],
                    "cov": R @ cov @ R.T,
                    "shared": [],
                    "record_ids": [p["id"]],
                    "group_id": p["id"],
                    "site": "probe",
                    "joint": p["name"],
                }
            )
    for i, m in enumerate(measurements):
        landmark = f"vantage/point-{i}"
        graph.add_landmark(
            pb.Landmark(
                id=landmark,
                parent_frame="vantage/ideal",
                kind=pb.Landmark.POINT,
                parameters=C @ m["local"],
                visibility=pb.ENVIRONMENT,
            ),
            estimated=False,
        )
        f = pb.Factor(
            id=f"measurement/{m['id']}",
            revision=1,
            domain="vantage",
            epoch_id=graph.evidence.epoch.id,
            acquired_ns=0,
            provenance=pb.Provenance(
                source_ids=[f"raw/{r}/{m['joint']}" for r in m["record_ids"]],
                model_id=graph.evidence.model_id,
                noise_model_complete=True,
                origin=pb.Provenance.RAW_OBSERVATION,
            ),
            noise=pb.NoiseModel(covariance=v.matrix_message(C @ m["cov"] @ C.T)),
            point_in_frame=pb.PointInFrame(
                frame=quest,
                landmark=landmark,
                point=C @ m["observed"],
            ),
        )
        for name, cov, loading in m["shared"]:
            f.shared_noise.append(
                pb.SharedNoise(
                    id=name,
                    covariance=v.matrix_message(cov),
                    loading=v.matrix_message(C @ loading),
                )
            )
        graph.evidence.admit(f)
    result = graph.solve(max_iterations=30, cancelled=cancelled)
    snapshot = result.inspect(quest, "vantage/ideal")
    internal = SE3.from_quaternion(
        snapshot.transform.quaternion_xyzw, snapshot.transform.translation
    )
    cov = (
        v.matrix(snapshot.constrained_covariance)
        if snapshot.HasField("constrained_covariance") and snapshot.nullspace.cols == 0
        else None
    )
    native = SE3.from_matrix(BASIS.T).compose(internal).compose(SE3.from_matrix(BASIS))
    if cov is not None:
        native, cov = compose_with_cov(
            SE3.from_matrix(BASIS.T), np.zeros((6, 6)), internal, cov
        )
        native, cov = compose_with_cov(
            native, cov, SE3.from_matrix(BASIS), np.zeros((6, 6))
        )
    matrix = native.matrix()
    residuals = [
        {
            "site": m["site"],
            "joint": m["joint"],
            "id": m["id"],
            "source_group_id": m["group_id"],
            "residual_m": (m["observed"] - apply(matrix, m["local"])).tolist(),
            "norm_m": float(np.linalg.norm(m["observed"] - apply(matrix, m["local"]))),
        }
        for m in measurements
    ]
    vertex_sigmas = {}
    if cov is not None:
        for name, p in wire.get("points_local_m", {}).items():
            _, point_cov, _ = point_with_uncertainty(native, p, cov, np.zeros((6, 0)))
            vertex_sigmas[name] = float(np.sqrt(np.max(np.linalg.eigvalsh(point_cov))))
    return {
        "vertex_max_direction_conditional_sigma_m": vertex_sigmas,
        "format": "labspace-vantage-estimate-v1",
        "session": session,
        "reference": reference,
        "target": f"quest-{session}",
        "source": "vantage",
        "T_quest_vantage": matrix.tolist(),
        "quaternion_xyzw": native.quaternion_xyzw().tolist(),
        "conditional_covariance": None if cov is None else cov.tolist(),
        "covariance_chart": "left tangent in native Quest Y-up; rot xyz radians, translation xyz metres",
        "uncertainty": "conditional local nonlinear; empirical noise, fixed template/geometry/tip; absolute accuracy unavailable",
        "physical_accuracy_covariance": None,
        "accepted_for_motion": False,
        "solver_status": pb.EstimateSnapshot.Status.Name(snapshot.status),
        "stop_reason": snapshot.stop_reason,
        "iterations": snapshot.iteration,
        "nullity": snapshot.nullspace.cols,
        "optimization_error_bound": None,
        "configuration_id": result.configuration_id,
        "generation": result.generation,
        "revision": result.revision,
        "residuals": residuals,
        "source_groups": [
            {"id": g["id"], "site": g["site"], "record_ids": g["record_ids"]}
            for g in groups
        ]
        + [{"id": p["id"], "site": "probe", "record_ids": [p["id"]]} for p in probes],
        "rms_m": float(np.sqrt(np.mean([r["norm_m"] ** 2 for r in residuals]))),
        "clock": "Static algebraic solver slot 0 only; original XR clocks preserved with source records, not converted to TAI",
    }


def comparison(a, b, wire=None):
    if a is None or b is None:
        return {
            "available": False,
            "reason": "No known wireframe probe correspondences in this run; divots are not enclosure corners",
        }
    first = SE3.from_matrix(np.array(a["T_quest_vantage"]))
    second = SE3.from_matrix(np.array(b["T_quest_vantage"]))
    difference = first.inverse().compose(second)
    point_differences = {
        name: float(np.linalg.norm(first.act(point) - second.act(point)))
        for name, point in (wire or {}).get("points_local_m", {}).items()
    }
    return {
        "wireframe_disagreement_m": point_differences,
        "available": True,
        "T_probe_vantage_inverse_times_T_hand_vantage": difference.matrix().tolist(),
        "angle_deg": float(np.rad2deg(np.linalg.norm(difference.log()[:3]))),
        "translation_mm": float(np.linalg.norm(difference.matrix()[:3, 3]) * 1000),
        "standardized_disagreement": None,
        "reason": "Unknown cross-route SLAM, tip and template errors; covariance-sum independence is not justified. Today's wireframe/template reuse these observations; not a validation.",
    }
