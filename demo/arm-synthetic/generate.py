"""Offline command -> hand observations. No device, service or grip dependency."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
MAX_BYTES = 64 * 1024 * 1024


def encoded(value):
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path):
    raw = Path(path).read_bytes()
    if len(raw) > MAX_BYTES:
        raise ValueError("Input exceeds 64 MiB")
    return json.loads(raw), digest(raw)


def array(value, shape):
    out = np.asarray(value, dtype=float)
    if out.shape != shape or not np.isfinite(out).all():
        raise ValueError(f"Expected finite array of shape {shape}")
    return out


def transform(value):
    out = array(value, (4, 4))
    r = out[:3, :3]
    if not (
        np.allclose(out[3], [0, 0, 0, 1], atol=1e-10, rtol=0)
        and np.allclose(r.T @ r, np.eye(3), atol=1e-10, rtol=0)
        and abs(np.linalg.det(r) - 1) < 1e-10
    ):
        raise ValueError("Expected a proper rigid transform, not a reflection/scale")
    return out


def psd_root(cov):
    if not np.isfinite(cov).all() or not np.allclose(cov, cov.T, atol=1e-12, rtol=0):
        raise ValueError("Invalid covariance")
    eig, vec = np.linalg.eigh(cov)
    if eig.min() < -1e-12:
        raise ValueError("Covariance is not positive semidefinite")
    return vec @ np.diag(np.sqrt(np.maximum(eig, 0)))


def prepare_template(resource_path, cad_path):
    """Transfer empirical shape into angled CAD axes through the 20 proposed names.

    This is a synthetic appearance choice, not an empirical arm-mount calibration.
    All 25 measured template points survive; the five without CAD names are not
    invented or filled from ideal geometry. No grip field is read.
    """
    resource, resource_hash = read(resource_path)
    cad, cad_hash = read(cad_path)
    noise = resource["noise"]
    names = noise["joint_names"]
    if len(names) != 25 or len(set(names)) != 25:
        raise ValueError("Need 25 distinct template joint names")
    points = array(
        [resource["wire"]["hand_fiducial"]["joints_local_m"][n] for n in names], (25, 3)
    )
    features = cad["hand_features"]
    indices = [names.index(f["proposed_webxr_joint"]) for f in features]
    if len(indices) != 20 or len(set(indices)) != 20:
        raise ValueError("Need 20 distinct proposed CAD correspondences")
    target = array([f["point_arm_mount_cad_m"] for f in features], (20, 3))
    source = points[indices]
    u, _, vt = np.linalg.svd((source - source.mean(0)).T @ (target - target.mean(0)))
    r = vt.T @ np.diag([1, 1, np.linalg.det(vt.T @ u.T)]) @ u.T
    t = target.mean(0) - r @ source.mean(0)
    local = points @ r.T + t
    within = array(noise["within_covariance_m2"], (25, 3, 3))
    within = np.array([r @ c @ r.T for c in within])
    loading = np.asarray(noise["shared_shape_loading_m"], dtype=float)
    if loading.ndim != 2 or loading.shape[0] != 75 or not np.isfinite(loading).all():
        raise ValueError("Invalid shared shape loading")
    loading = np.einsum("ab,jbk->jak", r, loading.reshape(25, 3, -1))
    change = np.zeros((6, 6))
    change[:3, :3] = change[3:, 3:] = r
    view_cov = change @ array(noise["shared_view_covariance"], (6, 6)) @ change.T
    return {
        "names": names,
        "points": local,
        "within": within,
        "shape_loading": loading,
        "view_cov": view_cov,
        "provenance": {
            "resource_sha256": resource_hash,
            "cad_sha256": cad_hash,
            "training_clips": noise["training_clips"],
            "T_arm_mount_cad_empirical": np.block(
                [[r, t[:, None]], [np.array([[0, 0, 0, 1]])]]
            ).tolist(),
            "registration_rms_m": float(
                np.sqrt(np.mean(np.sum((local[indices] - target) ** 2, axis=1)))
            ),
            "interpretation": "Empirical 25-point shape transferred using 20 proposed CAD names; includes angled geometry once. Not installed mount/physical joint calibration.",
        },
    }


def validate(config):
    if config["format"] != "labspace-arm-synthetic-config-v1":
        raise ValueError("Unsupported config")
    for key in ["firmware_ik", "physical_fk"]:
        link = config[key]
        for name in ["upper_m", "forearm_m"]:
            if not np.isfinite(link[name]) or not 0 < link[name] <= 2:
                raise ValueError("Invalid link length")
        if not np.isfinite(link["shoulder_height_m"]):
            raise ValueError("Invalid shoulder height")
    transform(config["T_tool_hand"])
    transform(config["T_vr_base"])
    bounds = array(config["command_bounds_m"], (2, 3))
    if not np.all(bounds[0] < bounds[1]):
        raise ValueError("Invalid command bounds")
    # The box is a declared convex *subset*, not the convex hull of a curved
    # reach set. Check its nearest/farthest distances, including its interior.
    fw = config["firmware_ik"]
    shifted = bounds - [0, 0, fw["shoulder_height_m"]]
    nearest = np.maximum(shifted[0], np.minimum(0, shifted[1]))
    farthest = np.maximum(abs(shifted[0]), abs(shifted[1]))
    horizontal = np.maximum(bounds[0, :2], np.minimum(0, bounds[1, :2]))
    if (
        np.linalg.norm(nearest) <= abs(fw["upper_m"] - fw["forearm_m"]) + 1e-8
        or np.linalg.norm(farthest) >= fw["upper_m"] + fw["forearm_m"] - 1e-8
        or np.linalg.norm(horizontal) <= 1e-8
    ):
        raise ValueError("Command box crosses a reach or yaw singularity")
    for key in [
        "jitter_scale",
        "shape_scale",
        "view_translation_rms_m",
        "view_rotation_scale",
    ]:
        if not np.isfinite(config["noise"][key]) or config["noise"][key] < 0:
            raise ValueError("Invalid noise scale")
    if not 0 <= config["noise"]["shared_view_fraction"] <= 1:
        raise ValueError("Invalid shared view fraction")
    for key in ["translation_m", "rotation_rad"]:
        array(config["distortion"][key], (3,))
    for c in itertools.product(*zip(bounds[0], bounds[1])):
        inverse(np.array(c), fw)
    return bounds


def inverse(command, firmware):
    """Geometric elbow-up IK; no unreachable-target clipping or device calls.

    Angles are yaw, upper-link elevation, elbow bend, not servo encoder radians.
    Nominal lengths are effective centre-to-centre lengths. Servo zero offsets,
    step quantisation, joint stops and command timing are outside this simulator.
    """
    c = array(command, (3,))
    a, b = firmware["upper_m"], firmware["forearm_m"]
    r, z = np.hypot(c[0], c[1]), c[2] - firmware["shoulder_height_m"]
    distance = np.hypot(r, z)
    if r <= 1e-8 or not abs(a - b) + 1e-8 < distance < a + b - 1e-8:
        raise ValueError("Unreachable or singular command; not clamped")
    yaw = np.arctan2(c[1], c[0])
    limit = firmware.get("base_limit_rad")
    if limit is not None and (not np.isfinite(limit) or not 0 < limit <= np.pi / 2):
        raise ValueError("Invalid base limit")
    if limit is not None and abs(yaw) > limit:
        # Labspace RoArm IK (roarm/leanback_ik.py): keep |base| <= limit and lean back (negative reach).
        yaw -= np.sign(yaw) * np.pi
        r = -r
    if limit is not None and abs(yaw) > limit + 1e-9:
        raise ValueError("Beyond the base limit; not clamped")
    bend = np.arccos((distance**2 - a * a - b * b) / (2 * a * b))
    elevation = np.arctan2(z, r) + np.arctan2(b * np.sin(bend), a + b * np.cos(bend))
    smin = firmware.get("shoulder_min_rad")
    if smin is not None:
        if not np.isfinite(smin) or not -np.pi <= smin <= 0:
            raise ValueError("Invalid shoulder limit")
        # Firmware shoulder angle (0 = upper link vertical, + forward); see roarm/leanback_ik.py.
        shoulder = np.pi / 2 - elevation - firmware.get("shoulder_link_offset_rad", 0.0)
        if shoulder < smin:
            raise ValueError("Beyond the lean-back shoulder limit; not clamped")
    return np.array([yaw, elevation, bend])


def forward(angles, physical):
    yaw, upper, bend = array(angles, (3,))
    phi = upper - bend
    radial = physical["upper_m"] * np.cos(upper) + physical["forearm_m"] * np.cos(phi)
    height = (
        physical["shoulder_height_m"]
        + physical["upper_m"] * np.sin(upper)
        + physical["forearm_m"] * np.sin(phi)
    )
    fwd = np.array([np.cos(yaw) * np.cos(phi), np.sin(yaw) * np.cos(phi), np.sin(phi)])
    left = np.array([-np.sin(yaw), np.cos(yaw), 0])
    out = np.eye(4)
    out[:3, :3] = np.column_stack([fwd, left, np.cross(fwd, left)])
    out[:3, 3] = [radial * np.cos(yaw), radial * np.sin(yaw), height]
    return out


def hand_pose(command, config):
    angles = inverse(command, config["firmware_ik"])
    pose = forward(angles, config["physical_fk"]) @ transform(config["T_tool_hand"])
    # Smooth, declared synthetic pose discrepancy. Rotate about the hand origin,
    # not the distant VR origin. Never represents an observed physical error.
    x, y, z = np.asarray(command) / 0.4
    trans = np.asarray(config["distortion"]["translation_m"]) * [
        np.sin(y),
        np.sin(x * z),
        x * x + y * y,
    ]
    rot = np.asarray(config["distortion"]["rotation_rad"]) * [y, x * z, np.sin(x)]
    pose[:3, :3] = Rotation.from_rotvec(rot).as_matrix() @ pose[:3, :3]
    pose[:3, 3] += trans
    return transform(config["T_vr_base"]) @ pose, angles


def predict_hand(commands, config, template):
    """Pure noiseless xyz -> 25 joint positions and hand poses in VR coordinates."""
    validate(config)
    commands = np.asarray(commands, dtype=float)
    if commands.ndim != 2 or commands.shape[1] != 3 or not len(commands):
        raise ValueError("Commands must be a nonempty N x 3 array")
    bounds = np.asarray(config["command_bounds_m"])
    if (
        not np.isfinite(commands).all()
        or np.any(commands < bounds[0])
        or np.any(commands > bounds[1])
    ):
        raise ValueError("Command outside declared synthetic polyhedron")
    poses = np.array([hand_pose(c, config)[0] for c in commands])
    points = (
        np.einsum("nab,jb->nja", poses[:, :3, :3], template["points"])
        + poses[:, None, :3, 3]
    )
    return points, poses


def viewer_pose(center, view, views):
    # Synthetic viewpoint, shared across this view's frames, never actual XR.
    theta = -0.7 + 1.4 * (view + 0.5) / views
    position = center + [0.7 * np.sin(theta), 0.25, 0.7 * np.cos(theta)]
    back = position - center
    back /= np.linalg.norm(back)
    right = np.cross([0, 1, 0], back)
    right /= np.linalg.norm(right)
    r = np.column_stack([right, np.cross(back, right), back])
    return {
        "position_m": position.tolist(),
        "quaternion_xyzw": Rotation.from_matrix(r).as_quat().tolist(),
    }


def generate(
    output,
    config,
    template,
    commands,
    *,
    seed=1,
    views=4,
    samples=5,
    max_bytes=MAX_BYTES,
):
    """Write observations separately from truth. A manifest marks complete output."""
    if (
        isinstance(seed, bool)
        or not isinstance(seed, int)
        or not 0 <= seed < 2**32
        or not isinstance(views, int)
        or not 1 <= views <= 24
        or not isinstance(samples, int)
        or not 1 <= samples <= 120
        or not 1 <= len(commands) <= 1000
        or len(commands) * views * samples > 250000
        or not 0 < max_bytes <= MAX_BYTES
    ):
        raise ValueError("Invalid seed/count or generation budget")
    _, poses = predict_hand(commands, config, template)
    rng = np.random.default_rng(np.random.SeedSequence([seed, 1]))
    noise = config["noise"]
    shape = (
        np.einsum(
            "jak,k->ja",
            template["shape_loading"],
            rng.normal(size=template["shape_loading"].shape[-1]),
        )
        * noise["shape_scale"]
    )
    actual_template = template["points"] + shape
    center = actual_template.mean(0)
    jitter_root = (
        np.array([psd_root(c) for c in template["within"]]) * noise["jitter_scale"]
    )
    view_cov = template["view_cov"]
    magnitude = np.sqrt(np.trace(view_cov[3:, 3:]))
    if magnitude <= 0:
        raise ValueError("No empirical view translation variation")
    scale = np.diag(
        [noise["view_rotation_scale"]] * 3
        + [noise["view_translation_rms_m"] / magnitude] * 3
    )
    view_root = psd_root(scale @ view_cov @ scale)
    shared = rng.normal(size=(views, 6))
    fraction = noise["shared_view_fraction"]
    run_id = digest(
        encoded(
            {
                "config": config,
                "commands": np.asarray(commands).tolist(),
                "seed": seed,
                "views": views,
                "samples": samples,
                "sources": template["provenance"],
            }
        )
    )[:24]
    session = "synthetic-" + run_id
    reference = {
        "id": session + "-vr",
        "type": "synthetic-local-floor",
        "generation": 0,
    }
    truth = {
        "format": "labspace-arm-truth-v1",
        "synthetic": True,
        "session": session,
        "reference": reference,
        "config": config,
        "seed": seed,
        "template_names": template["names"],
        "actual_template_m": actual_template.tolist(),
        "provenance": template["provenance"],
        "commands": [],
        "views": [],
    }
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    used, files = 0, {}

    def save(name, value):
        nonlocal used
        raw = encoded(value)
        if used + len(raw) > max_bytes:
            raise ValueError("Output budget exceeded; partial directory is incomplete")
        (output / name).write_bytes(raw)
        used += len(raw)
        files[name] = {"sha256": digest(raw), "bytes": len(raw)}

    rows, obs_hash, obs_bytes = 0, hashlib.sha256(), 0
    with (output / "observations.jsonl").open("xb") as stream:
        for ci, (command, pose) in enumerate(zip(commands, poses)):
            command_id = f"command-{ci:04d}"
            true_points = actual_template @ pose[:3, :3].T + pose[:3, 3]
            truth["commands"].append(
                {
                    "id": command_id,
                    "xyz_m": np.asarray(command).tolist(),
                    "T_vr_hand": pose.tolist(),
                    "joint_positions_m": true_points.tolist(),
                    "angles_rad": inverse(command, config["firmware_ik"]).tolist(),
                }
            )
            for vi in range(views):
                view_id = f"{command_id}-view-{vi:02d}"
                bias = view_root @ (
                    np.sqrt(fraction) * shared[vi]
                    + np.sqrt(1 - fraction) * rng.normal(size=6)
                )
                biased = (
                    (actual_template - center)
                    @ Rotation.from_rotvec(bias[:3]).as_matrix().T
                    + center
                    + bias[3:]
                )
                truth["views"].append(
                    {
                        "id": view_id,
                        "bias_about_hand_center_rad_m": bias.tolist(),
                        "shared_bias_group": f"view-direction-{vi}",
                    }
                )
                viewer = viewer_pose(true_points.mean(0), vi, views)
                for si in range(samples):
                    jitter = np.einsum(
                        "jab,jb->ja", jitter_root, rng.normal(size=(25, 3))
                    )
                    observed = (biased + jitter) @ pose[:3, :3].T + pose[:3, 3]
                    time = ((ci * views + vi) * (samples + 10) + si) * 100
                    row = {
                        "format": "labspace-arm-observation-v1",
                        "synthetic": True,
                        "id": f"{view_id}-sample-{si:03d}",
                        "session": session,
                        "reference": reference,
                        "command": {
                            "id": command_id,
                            "frame": "arm-command",
                            "xyz_m": np.asarray(command).tolist(),
                        },
                        "view": {
                            "id": view_id,
                            "direction_group": f"view-direction-{vi}",
                            "sample": si,
                        },
                        "viewer": viewer,
                        "source": {
                            "kind": "synthetic-printed-hand",
                            "handedness": "left",
                        },
                        "clocks": {
                            "basis": "synthetic-elapsed-ms",
                            "time_origin_ms": 0,
                            "sample_ms": time,
                        },
                        "joints": [
                            {"name": name, "position_m": p.tolist()}
                            for name, p in zip(template["names"], observed)
                        ],
                    }
                    raw = encoded(row)
                    if used + len(raw) > max_bytes:
                        raise ValueError(
                            "Output budget exceeded; partial observations retained without a complete manifest"
                        )
                    stream.write(raw)
                    obs_hash.update(raw)
                    obs_bytes += len(raw)
                    used += len(raw)
                    rows += 1
    files["observations.jsonl"] = {"sha256": obs_hash.hexdigest(), "bytes": obs_bytes}
    lower, upper = np.asarray(config["command_bounds_m"])
    save(
        "reach.json",
        {
            "format": "labspace-synthetic-reach-v1",
            "synthetic": True,
            "frame": "arm-command",
            "units": "metres",
            "A": np.vstack([np.eye(3), -np.eye(3)]).tolist(),
            "b": np.r_[upper, -lower].tolist(),
            "vertices_m": list(itertools.product(*zip(lower, upper))),
            "meaning": "Chosen convex command subset; not measured reach, collision clearance or hardware joint limits",
            "accepted_for_motion": False,
        },
    )
    save("ground-truth.json", truth)
    manifest = {
        "format": "labspace-arm-synthetic-run-v1",
        "complete": True,
        "synthetic": True,
        "session": session,
        "reference": reference,
        "records": rows,
        "commands": len(commands),
        "views_per_command": views,
        "samples_per_view": samples,
        "files": dict(files),
        "observation_contract": "25 named positions; per-joint orientations/radii are not simulated. No transport or actual-arrival claim.",
        "physical_accuracy_covariance": None,
        "accepted_for_motion": False,
    }
    save("manifest.json", manifest)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--config", type=Path, default=HERE / "example.json")
    parser.add_argument(
        "--resource",
        type=Path,
        default=ROOT / "vantage/resources/vantage-20261207-conditional.json",
    )
    parser.add_argument(
        "--cad",
        type=Path,
        default=ROOT / "demo/lab-transfer/nominal-arm-hand-20261205.json",
    )
    parser.add_argument("--commands", type=int, default=200)
    parser.add_argument(
        "--commands-file",
        type=Path,
        help="JSON array of explicit command xyz triples in metres",
    )
    parser.add_argument("--views", type=int, default=4)
    parser.add_argument("--samples", type=int, default=5)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    config, _ = read(args.config)
    bounds = validate(config)
    if not 1 <= args.commands <= 1000 or not 0 <= args.seed < 2**32:
        parser.error("commands must be 1..1000 and seed 0..2^32-1")
    if args.commands_file:
        commands, _ = read(args.commands_file)
        commands = np.asarray(commands, dtype=float)
    else:
        command_rng = np.random.default_rng(np.random.SeedSequence([args.seed, 0]))
        commands = command_rng.uniform(*bounds, size=(args.commands, 3))
    result = generate(
        args.output,
        config,
        prepare_template(args.resource, args.cad),
        commands,
        seed=args.seed,
        views=args.views,
        samples=args.samples,
    )
    print(
        json.dumps(
            {
                "output": str(args.output),
                "records": result["records"],
                "session": result["session"],
            }
        )
    )


if __name__ == "__main__":
    main()
