"""Explicit foreground registration and known identities; preparation writes nothing."""

import hashlib
import json

from nestbox.geometry import SE3
from nestbox.schema import model_pb2 as pb
from nestbox.schema.reference_frames import FIELDS, from_definition
from nestbox.solver.spatial import SpatialGraph

from observation_ingest.receipts import JOINTS
from reconcile.core import canonical, identifier
from reconcile_plugins.known_points import KnownPoints
from scene_app import configuration

FORMAT = "labspace-known-capture-setup-v1"


def prepare(scene, geometry, definition, current, value, *, origin):
    """Append explicit frames/context bindings and known slots in one ordinary revision.

    Existing frames, feature definitions, bindings and uncertainty stay unchanged.
    Initial matrices are numerical seeds in T_gauge_frame convention, not priors.
    """
    if len(canonical(value)) > 2 * 1024 * 1024:
        raise ValueError("Capture setup exceeds 2 MiB")
    value = json.loads(canonical(value))
    if (
        not isinstance(value, dict)
        or set(value)
        != {
            "format",
            "operation_id",
            "expected_scene_sha256",
            "expected_definition_sha256",
            "descriptors",
            "declaration",
        }
        or value["format"] != FORMAT
    ):
        raise ValueError("Complete known capture setup required")
    if (
        value["expected_scene_sha256"] != current["scene_sha256"]
        or value["expected_definition_sha256"] != hashlib.sha256(definition).hexdigest()
    ):
        raise ValueError("Scene or numerical definition revision basis changed")
    model = KnownPoints(scene)
    mapping = from_definition(definition)
    if mapping is None:
        raise ValueError("Known capture setup requires an explicit reference table")
    ds = value["descriptors"]
    if not isinstance(ds, list) or not 1 <= len(ds) <= 9:
        raise ValueError("One to eight hand placements and at most one axis required")
    pairs, required_slots, kinds, registrations = set(), {}, {}, {}
    for d in ds:
        if not isinstance(d, dict) or set(d) != set(FIELDS) | {
            "group",
            "clock",
            "kind",
            "slots",
        }:
            raise ValueError("Exact source-qualified capture descriptor required")
        for key in (*FIELDS[:-1], "group", "clock"):
            identifier(d[key])
        if type(d["generation"]) is not int or not 0 <= d["generation"] < 2**32:
            raise ValueError("Original collector generation required")
        if d["origin"] != origin or any(
            d[k] != ds[0][k]
            for k in ("origin", "session", "reference", "generation", "clock")
        ):
            raise ValueError(
                "Same actual application origin/reference/acquisition/clock required"
            )
        if d["kind"] not in ("hand", "reference-axis") or not isinstance(
            d["slots"], list
        ):
            raise ValueError("Explicit hand or reference-axis slots required")
        slots = d["slots"]
        if (d["kind"] == "hand" and slots != list(JOINTS)) or (
            d["kind"] == "reference-axis" and len(slots) != 1
        ):
            raise ValueError("Complete original collector slots required")
        pair = (d["native_frame"], d["group"], d["kind"])
        if pair in pairs:
            raise ValueError("Duplicate capture descriptor")
        pairs.add(pair)
        kind = pb.Landmark.POINT if d["kind"] == "hand" else pb.Landmark.UNIT_DIRECTION
        for slot in slots:
            identifier(slot)
            key = (d["group"], slot)
            if key in kinds and kinds[key] != kind:
                raise ValueError(
                    "One declared slot cannot be both a point and direction"
                )
            kinds[key] = kind
        required_slots.setdefault(d["group"], set()).update(slots)
        key = tuple(d[k] for k in FIELDS)
        if key in mapping and mapping[key] != d["native_frame"]:
            raise ValueError(
                "Future capture requires identity native-to-numerical binding"
            )
        registrations[key] = {k: d[k] for k in FIELDS} | {"frame": d["native_frame"]}
    if (
        sum(d["kind"] == "hand" for d in ds) > 8
        or sum(d["kind"] == "reference-axis" for d in ds) > 1
    ):
        raise ValueError("At most eight hand placements and one reference axis")
    supplied = value["declaration"]
    if not isinstance(supplied, dict) or set(supplied) != {"frames", "bindings"}:
        raise ValueError(
            "Explicit new frame seeds and complete requested bindings required"
        )
    bindings = supplied["bindings"]
    if not isinstance(bindings, dict) or set(bindings) != set(required_slots):
        raise ValueError("Supply every requested capture group's bindings")
    document = json.loads(definition)
    features = {
        f.id: f
        for raw in document["landmarks"]
        for f in [pb.Landmark.FromString(bytes.fromhex(raw))]
    }
    previous = {}
    for group, slots in bindings.items():
        if not isinstance(slots, dict) or set(slots) != required_slots[group]:
            raise ValueError("Supply exactly every requested original slot")
        previous[group] = dict(model.definition["bindings"].get(group, {}))
        for slot, feature in slots.items():
            identifier(feature)
            if feature not in features or features[feature].kind != kinds[group, slot]:
                raise ValueError(
                    "Known capture slots require matching existing feature kinds"
                )
            if slot in previous[group] and previous[group][slot] != feature:
                raise ValueError(
                    "Setup preserves old correspondences; use a complete revision to relabel"
                )
        model.definition["bindings"].setdefault(group, {}).update(slots)
    scene = KnownPoints(model.definition).definition
    frames = {
        pb.Frame.FromString(bytes.fromhex(r["definition"])).id
        for r in document["frames"]
    }
    seeds = supplied["frames"]
    required_frames = {d["native_frame"] for d in ds} - frames
    if not isinstance(seeds, dict) or set(seeds) != required_frames:
        raise ValueError(
            "Supply exactly every NEW frame's owner and T_gauge_frame initial seed"
        )
    graph = SpatialGraph.from_definition(definition)
    try:
        for name, seed in seeds.items():
            if not isinstance(seed, dict) or set(seed) != {"owner", "initial"}:
                raise ValueError(
                    "Explicit frame owner and proper initial matrix required"
                )
            identifier(seed["owner"])
            graph.add_frame(
                pb.Frame(
                    id=name,
                    owner=seed["owner"],
                    motion=pb.Frame.STATIC,
                    visibility=pb.ENVIRONMENT,
                ),
                SE3.from_matrix(seed["initial"]),
            )
        # Bind on a fresh graph; distinct-context/target and model limits remain exact.
        old = {tuple(r[k] for k in FIELDS): r for r in document["reference_frames"]}
        if len(old | registrations) > 16:
            raise ValueError(
                "Known capture setup supports at most 16 retained contexts"
            )
        graph.bind_reference_frames(list((old | registrations).values()))
        extended = json.loads(graph.definition_bytes())
    finally:
        graph.seal_private_history()
    if geometry is not None:
        geometry = json.loads(canonical(geometry))
        geometry["scene_sha256"] = configuration.digest(scene)
        geometry["definition_sha256"] = configuration.digest(extended)
    revision = configuration.request(
        {
            "operation_id": value["operation_id"],
            "expected_scene_sha256": value["expected_scene_sha256"],
            "expected_definition_sha256": value["expected_definition_sha256"],
            "scene": scene,
            "definition": extended,
            "geometry": geometry,
        }
    )
    configuration.extend_definition(definition, revision)
    configuration.event(revision, current)
    return revision, {
        "kind": "known-capture",
        "descriptors": ds,
        "declaration": supplied,
        "previous_bindings": previous,
        "registered_references_before": document["reference_frames"],
        "registered_references_after": extended["reference_frames"],
        "geometry_preserved": geometry is not None,
        "meaning": "Explicit known identities and numerical seeds, not pose priors or measured registration. Old frames, originals and correspondences remain. Applying keeps capture stopped.",
    }
