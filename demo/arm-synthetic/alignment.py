"""Labspace point-pair adapter. This module knows no commands or kinematics."""

from __future__ import annotations

import hashlib
import json

import numpy as np
from google.protobuf.json_format import MessageToDict
from nestbox.geometry import SE3, compose_with_cov
from nestbox.schema import model_pb2 as pb
from nestbox.schema import validation as v
from nestbox.solver.spatial import SpatialGraph

# Only the target input convention changes: native VR Y-up -> solver Z-up.
C = np.array([[1.0, 0.0, 0.0], [0.0, 0.0, -1.0], [0.0, 1.0, 0.0]])
BASIS = np.eye(4)
BASIS[:3, :3] = C


def rigid(source, target):
    source, target = np.asarray(source), np.asarray(target)
    if source.shape != target.shape or source.ndim != 2 or source.shape[1] != 3:
        raise ValueError("Matching point arrays required")
    if not np.isfinite(source).all() or not np.isfinite(target).all():
        raise ValueError("Finite points required")
    centered = source - source.mean(0)
    if np.linalg.matrix_rank(centered, tol=1e-10) < 2:
        raise ValueError("Non-collinear source geometry required")
    u, _, vt = np.linalg.svd(centered.T @ (target - target.mean(0)))
    r = vt.T @ np.diag([1, 1, np.linalg.det(vt.T @ u.T)]) @ u.T
    result = np.eye(4)
    result[:3, :3] = r
    result[:3, 3] = target.mean(0) - r @ source.mean(0)
    return result


def frame(name):
    return pb.Frame(
        id=name,
        owner="local-research",
        motion=pb.Frame.STATIC,
        visibility=pb.ENVIRONMENT,
    )


def build_graph(pairs):
    """Consume positions, covariance/loadings, source IDs and one reference only.

    Covariances/loadings are in native target coordinates, fixed at the caller's
    declared linearization. Shared IDs express dependencies; no opaque ID is used
    as geometry. Expected-point model error may be included by that caller.
    """
    if not 3 <= len(pairs) <= 4000:
        raise ValueError("Need 3..4000 paired points")
    if len({p["id"] for p in pairs}) != len(pairs):
        raise ValueError("Duplicate pair identity")
    contexts = {
        (p["session"], json.dumps(p["reference"], sort_keys=True)) for p in pairs
    }
    if len(contexts) != 1:
        raise ValueError("Mixed session/reference")
    sources = [s for p in pairs for s in p["source_ids"]]
    if len(sources) != len(set(sources)):
        raise ValueError("Overlapping source evidence")
    source = np.asarray([p["expected_m"] for p in pairs])
    target = np.asarray([p["observed_m"] for p in pairs])
    seed = rigid(source, target)
    source_frame, target_frame = "pairing/frame/source", "pairing/frame/target"
    graph = SpatialGraph(
        "pairing",
        pb.Epoch(id="static-algebraic-slot-not-tai", start_ns=0, end_ns=1),
        "paired-points-linearized-v1",
        frame(source_frame),
    )
    graph.add_frame(frame(target_frame), SE3.from_matrix(np.linalg.inv(BASIS @ seed)))
    for pair in pairs:
        key = hashlib.sha256(pair["id"].encode()).hexdigest()
        landmark = "pairing/point/" + key
        graph.add_landmark(
            pb.Landmark(
                id=landmark,
                parent_frame=source_frame,
                kind=pb.Landmark.POINT,
                parameters=pair["expected_m"],
                visibility=pb.ENVIRONMENT,
            ),
            estimated=False,
        )
        factor = pb.Factor(
            id="pairing/measurement/" + key,
            revision=1,
            domain="pairing",
            epoch_id=graph.evidence.epoch.id,
            acquired_ns=0,
            provenance=pb.Provenance(
                source_ids=pair["source_ids"],
                model_id=graph.evidence.model_id,
                noise_model_complete=True,
                origin=pb.Provenance.RAW_OBSERVATION,
            ),
            noise=pb.NoiseModel(
                covariance=v.matrix_message(C @ np.asarray(pair["covariance_m2"]) @ C.T)
            ),
            point_in_frame=pb.PointInFrame(
                frame=target_frame, landmark=landmark, point=C @ pair["observed_m"]
            ),
        )
        for item in pair["shared"]:
            factor.shared_noise.append(
                pb.SharedNoise(
                    id=item["id"],
                    covariance=v.matrix_message(item["covariance"]),
                    loading=v.matrix_message(C @ np.asarray(item["loading"])),
                )
            )
        graph.evidence.admit(factor)
    return graph, seed


def solve_pairs(pairs, *, max_iterations=20, on_timing=None):
    graph, seed = build_graph(pairs)
    result = graph.solve(max_iterations=max_iterations, on_timing=on_timing)
    snapshot = result.inspect("pairing/frame/target", "pairing/frame/source")
    internal = SE3.from_quaternion(
        snapshot.transform.quaternion_xyzw, snapshot.transform.translation
    )
    native = SE3.from_matrix(BASIS.T).compose(internal)
    cov = None
    if snapshot.HasField("constrained_covariance") and snapshot.nullspace.cols == 0:
        native, cov = compose_with_cov(
            SE3.from_matrix(BASIS.T),
            np.zeros((6, 6)),
            internal,
            v.matrix(snapshot.constrained_covariance),
        )
    matrix = native.matrix()
    error = np.asarray([p["observed_m"] for p in pairs]) - (
        np.asarray([p["expected_m"] for p in pairs]) @ matrix[:3, :3].T + matrix[:3, 3]
    )
    return {
        "format": "labspace-paired-alignment-v1",
        "session": pairs[0]["session"],
        "reference": pairs[0]["reference"],
        "T_target_source": matrix.tolist(),
        "conditional_covariance": None if cov is None else cov.tolist(),
        "covariance_chart": "left tangent in native target VR Y-up; rotation radians then translation metres",
        "status": pb.EstimateSnapshot.Status.Name(snapshot.status),
        "stop_reason": snapshot.stop_reason,
        "iterations": snapshot.iteration,
        "nullity": snapshot.nullspace.cols,
        "uncertainty": pb.EstimateSnapshot.Uncertainty.Name(snapshot.uncertainty),
        "observability": pb.EstimateSnapshot.Observability.Name(snapshot.observability),
        "solver_snapshot": MessageToDict(snapshot, preserving_proto_field_name=True),
        "solver_snapshot_convention": "Original Nestbox snapshot: target solver Z-up; the native target transform is T_target_source above. Constrained covariance and nullspace must be interpreted together.",
        "rms_m": float(np.sqrt(np.mean(np.sum(error**2, axis=1)))),
        "pair_count": len(pairs),
        "source_ids": [s for p in pairs for s in p["source_ids"]],
        "seed_only": seed.tolist(),
        "configuration_id": result.configuration_id,
        "physical_accuracy_covariance": None,
        "optimization_error_bound": None,
        "accepted_for_motion": False,
    }
