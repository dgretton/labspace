import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from model import GUIDE, apply


def test_author_creates_revision_from_synthetic_guided_points_without_overwrite(
    tmp_path,
):
    # Published geometry is just test fixture shape; the pose below supplies
    # independent synthetic coordinates, not today's observations or a refit.
    config = json.loads(
        (
            Path(__file__).parent / "resources/vantage-20261207-conditional.json"
        ).read_text()
    )
    wire = config["wire"]
    T = np.eye(4)
    T[:3, 3] = [0.2, 1.0, -0.6]
    rows = []
    for i, name in enumerate(GUIDE):
        p = apply(T, wire["points_local_m"][name]).tolist()
        rows.append(
            {
                "kind": "point",
                "id": f"point-{i}",
                "session": "synthetic",
                "reference": {"id": "r", "type": "local-floor", "generation": 0},
                "mode": "stylus",
                "visibility": "visible",
                "feature": ["front-left", "front-right", "back-right", "back-left"][i]
                if i < 4
                else f"plane-{i - 3}",
                "source": {"runtime_id": 1, "handedness": "left", "profiles": ["test"]},
                "clocks": {"callback_timestamp_ms": i * 100},
                "raw": {
                    "grip": {
                        "position_m": p,
                        "quaternion_xyzw": [0, 0, 0, 1],
                        "emulated_position": False,
                    }
                },
            }
        )
    raw = json.dumps({"session": "synthetic", "owner": "o", "seq": 0, "records": rows})
    journal = {
        "format": "labspace-browser-journal-v1",
        "session": {"session": "synthetic"},
        "owner": "o",
        "packets": [
            {"raw": raw, "ack": {"sha256": hashlib.sha256(raw.encode()).hexdigest()}}
        ],
        "pending": [],
    }
    source = tmp_path / "journal.json"
    source.write_text(json.dumps(journal))
    original = source.read_bytes()
    tip = tmp_path / "tip.json"
    tip.write_text(
        json.dumps(
            {
                "format": "labspace-webxr-tip-v1",
                "pose_source": "webxr-grip",
                "status": "repeatability_checked",
                "handedness": "left",
                "profiles": ["test"],
                "tip_in_grip_m": [0, 0, 0],
                "revision": "test",
            }
        )
    )
    out = tmp_path / "geometry.json"
    cmd = [
        sys.executable,
        str(Path(__file__).with_name("author.py")),
        str(source),
        str(tip),
        "--output",
        str(out),
        "--exclude",
        "deck_BR",
    ]
    first = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert first.returncode == 0, first.stderr
    result = json.loads(out.read_text())
    assert result["format"] == "labspace-vantage-geometry-v1"
    assert result["excluded_features"] == ["deck_BR"]
    assert result["reference"]["id"] == "r"
    assert len(result["source_record_ids"]) == 20
    F = np.column_stack([result["frame"][k] for k in ["x_right", "y_up", "z_front"]])
    assert np.linalg.det(F) > 0.999999
    before = out.read_bytes()
    second = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert second.returncode != 0 and "originals are never replaced" in second.stderr
    assert source.read_bytes() == original and out.read_bytes() == before
