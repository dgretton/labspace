"""Export existing lab geometry with an explicitly supplied Vantage-to-gauge pose."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from lab_geometry.dock import declared_dock
from reconcile.core import canonical
from scene_app.spatial import geometry_config

RESOURCE = (
    Path(__file__).parents[1] / "vantage/resources/vantage-20261207-conditional.json"
)


def lab_geometry(scene, definition, transform, *, carrier_position=23, nest=4):
    t = np.asarray(transform, dtype=float)
    if (
        t.shape != (4, 4)
        or not np.isfinite(t).all()
        or not np.allclose(t[3], [0, 0, 0, 1], atol=1e-10, rtol=0)
        or not np.allclose(t[:3, :3].T @ t[:3, :3], np.eye(3), atol=1e-10, rtol=0)
        or abs(np.linalg.det(t[:3, :3]) - 1) > 1e-10
    ):
        raise ValueError("Explicit proper Vantage-to-gauge rigid transform required")
    raw = RESOURCE.read_bytes()
    wire = json.loads(raw)["wire"]
    dock = declared_dock(carrier_position=carrier_position, nest=nest, config=RESOURCE)
    point = lambda p: (t[:3, :3] @ np.asarray(p) + t[:3, 3]).tolist()
    closed = lambda points: [
        [point(p), point(points[(i + 1) % len(points)])] for i, p in enumerate(points)
    ]
    source = f"Existing resource sha256:{hashlib.sha256(raw).hexdigest()}; explicit declared T_gauge_vantage:{json.dumps(t.tolist(), separators=(',', ':'))}; not an observed registration"
    value = {
        "format": "labspace-scene-geometry-v1",
        "scene_sha256": hashlib.sha256(canonical(scene)).hexdigest(),
        "definition_sha256": hashlib.sha256(definition).hexdigest(),
        "frame": json.loads(definition)["gauge"],
        "objects": [
            {
                "id": "vantage",
                "label": "Vantage (declared geometry)",
                "segments": [
                    [point(wire["points_local_m"][a]), point(wire["points_local_m"][b])]
                    for a, b in wire["segments"]
                ],
                "provenance": source,
            },
            {
                "id": "dock",
                "label": f"Dock {carrier_position}/{nest} (seating unverified)",
                "segments": closed(dock["outline_vantage_m"])
                + closed(dock["coupling_cue_vantage_m"]),
                "provenance": f"dock resource sha256:{dock['resource_sha256']}; placement sha256:{dock['placement_sha256']}; {dock['warning']}",
            },
        ],
    }
    return geometry_config(value, scene, definition)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("scene", "definition", "vantage-to-gauge", "output"):
        parser.add_argument("--" + flag, required=True, type=Path)
    parser.add_argument("--dock-carrier-position", type=int, default=23)
    parser.add_argument("--dock-nest", type=int, default=4)
    args = parser.parse_args()

    def read(path):
        with path.open("rb") as file:
            raw = file.read(2 * 1024 * 1024 + 1)
        if not 0 < len(raw) <= 2 * 1024 * 1024:
            raise ValueError("Explicit input exceeds 2 MiB")
        return raw

    value = lab_geometry(
        json.loads(read(args.scene)),
        read(args.definition),
        json.loads(read(args.vantage_to_gauge)),
        carrier_position=args.dock_carrier_position,
        nest=args.dock_nest,
    )
    with args.output.open("xb") as file:
        file.write(canonical(value))


if __name__ == "__main__":
    main()
