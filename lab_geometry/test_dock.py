"""Declared geometry arithmetic only: no acquisition, solver, or motion."""

import json
import math
import subprocess
from pathlib import Path

import numpy as np
import pytest

from lab_geometry.dock import RESOURCE, declared_dock


def test_original_cad_chain_and_slope():
    d = json.loads(RESOURCE.read_bytes())
    T = np.array(d["T_cad_dock_bottom"])
    inv = np.array(d["T_dock_bottom_cad"])
    np.testing.assert_allclose(T @ inv, np.eye(4), atol=1e-14)
    for p in [*d["bottom_corners"], *d["pickup_configurations"].values()]:
        np.testing.assert_allclose(
            (T @ [*p["point_dock_bottom_m"], 1])[:3], p["point_cad_m"], atol=1e-14
        )
    front, back = d["bottom_corners"][:2]
    delta = np.array(front["point_cad_m"]) - back["point_cad_m"]
    assert delta[1] > 0 and delta[2] < 0
    slope = -math.degrees(math.atan2(delta[2], delta[1]))
    assert slope == pytest.approx(
        d["coupling_slope"]["rise_toward_positive_dock_y_deg"]
    )
    placed = declared_dock()
    R = np.array(placed["T_vantage_dock_bottom"])[:3, :3]
    assert np.linalg.det(R) == pytest.approx(1)
    np.testing.assert_allclose(
        R[:, 2], d["carrier_grid"]["calibration"]["plane_normal_vantage"], atol=1e-14
    )
    assert R[2, 1] > 0.99
    a, b = np.array(placed["slope_arrow_vantage_m"])
    assert b[1] > a[1] and b[2] > a[2]  # up toward door, native Y-up
    assert not placed["accepted_for_motion"]
    assert placed["uncertainty_status"] == "unavailable"
    assert "UNVERIFIED" in placed["warning"]


def test_grid_matches_declared_hand_site_differences_and_offset():
    config = json.loads(
        (
            RESOURCE.parents[2] / "vantage/resources/vantage-20261207-conditional.json"
        ).read_bytes()
    )
    anchor = np.array(declared_dock(carrier_position=17)["carrier_seat_vantage_m"])
    for carrier, nest, name in [
        (17, 0, "vantage-nest-17-rear"),
        (4, 3, "vantage-nest-04-second-from-front"),
    ]:
        seat = declared_dock(carrier_position=carrier, nest=nest)[
            "carrier_seat_vantage_m"
        ]
        np.testing.assert_allclose(
            (np.array(seat) - anchor)[[0, 2]],
            np.array(config["sites"][name])[[0, 2]],
            atol=1e-15,
        )
    default = declared_dock()
    corrected = declared_dock(seat_offset_m=(0.01, 0.02, -0.03))
    for key in [
        "outline_vantage_m",
        "coupling_cue_vantage_m",
        "wings_arrow_vantage_m",
        "slope_arrow_vantage_m",
    ]:
        np.testing.assert_allclose(
            np.array(corrected[key]) - default[key],
            np.tile([0.01, 0.02, -0.03], (len(default[key]), 1)),
            atol=1e-15,
        )
    assert default["resource_sha256"] == corrected["resource_sha256"]
    assert default["placement_sha256"] != corrected["placement_sha256"]
    np.testing.assert_allclose(
        np.array(default["T_vantage_dock_bottom"])[:3, 3],
        [0.6150649143424689, 0.1825346139141731, -0.19784901974951247],
    )


@pytest.mark.parametrize(
    "kwargs",
    [
        {"carrier_position": True},
        {"carrier_position": 1.5},
        {"carrier_position": 0},
        {"carrier_position": 65},
        {"nest": -1},
        {"nest": 5},
        {"nest": "1"},
        {"seat_offset_m": [0, float("nan"), 0]},
        {"seat_offset_m": [0, 0]},
        {"seat_offset_m": [0, True, 0]},
        {"seat_offset_m": [0, 11, 0]},
    ],
)
def test_bad_placement_refuses(kwargs):
    with pytest.raises(ValueError):
        declared_dock(**kwargs)


def test_actual_resource_shared_renderer():
    script = """
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {dockGeometry,point,Drift} from './demo/lab-view/display.mjs';
const d=JSON.parse(fs.readFileSync(0,'utf8'));
const I=[[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]], T=[[0,-1,0,3],[1,0,0,-2],[0,0,1,5],[0,0,0,1]];
const drift=new Drift();drift.update(I,'r',0);drift.update(T,'r',10);
for(const time of [10,1010,2010,4010]){
 const displayed=drift.at(time),g=dockGeometry(d,displayed);
 assert.equal(g.geometry.length,7);assert.equal(g.markers.length,10);
 assert.deepEqual(g.geometry[0].vertices.slice(0,3),point(displayed,d.outline_vantage_m[0]));
 assert.ok(g.geometry.every(x=>x.vertices.every(Number.isFinite)));
 assert.match(g.markers[0].label,/carrier 23 nest 4/);
}
assert.equal(dockGeometry({...d,accepted_for_motion:true},I).geometry.length,0);
assert.equal(dockGeometry({...d,pickup_points_vantage_m:{}},I).geometry.length,0);
const {transfer_points_vantage_m:_omit,...noTransfer}=d;assert.equal(dockGeometry(noTransfer,I).geometry.length,5);
assert.ok(dockGeometry(d,I).markers.some(m=>/waypoint/.test(m.label)));
const transfer=dockGeometry(d,T),tp=d.transfer_points_vantage_m,seq=d.transfer_sequence;
assert.equal(transfer.geometry[5].vertices.length,36); // six segments, with a gap at the excursion
const names=[['pickup','waypoint'],['waypoint','dropoff'],['dropoff','plate_lift'],['approach_far','approach_near'],['approach_near','dropoff'],['dropoff','waypoint']];
assert.deepEqual(transfer.geometry[5].vertices,names.flatMap(pair=>pair.flatMap(k=>point(T,tp[k]))));
assert.ok(transfer.markers.some(m=>/dwell 20 s/.test(m.label)));
assert.ok(transfer.markers.some(m=>/Excursion TBD/.test(m.label)));
assert.ok(transfer.markers.some(m=>/hold ball; no release/.test(m.label)));
for(const broken of [{...seq,accepted_for_motion:true},{...seq,steps:seq.steps.map(s=>s.n===4?{...s,to:'unknown'}:s)},{...seq,dwell_s:{settle_above_dropoff:NaN}}]){
 assert.equal(dockGeometry({...d,transfer_sequence:broken},I).geometry.length,5);
}
assert.deepEqual(d.transfer_sequence,seq);
console.log('Actual declared dock passes through the same displayed deck transform at every drift step');
"""
    result = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        input=json.dumps(declared_dock()),
        text=True,
        capture_output=True,
        cwd=Path(__file__).parents[1],
        check=True,
    )
    print(result.stdout)


def test_calibration_plane_chain_and_every_base_corner():
    d = json.loads(RESOURCE.read_bytes())
    c = d["carrier_grid"]["calibration"]
    T = np.array(c["T_source_vantage"])
    transferred = (np.array(c["original_points_source_m"]) - T[:3, 3]) @ T[:3, :3]
    np.testing.assert_allclose(transferred, c["points_vantage_m"], atol=1e-14)
    plane = transferred[4:]
    centre = plane.mean(0)
    n = np.linalg.svd(plane - centre)[2][-1]
    n *= np.sign(n[1])
    np.testing.assert_allclose(n, c["plane_normal_vantage"], atol=1e-14)
    assert c["plane_rms_m"] == pytest.approx(
        np.sqrt(np.mean(((plane - centre) @ n) ** 2))
    )
    for carrier, nest in [(17, 4), (23, 4), (24, 4), (25, 0), (4, 3)]:
        placed = declared_dock(carrier_position=carrier, nest=nest)
        bottom = np.array(placed["outline_vantage_m"])
        np.testing.assert_allclose((bottom - centre) @ n, 0, atol=1e-14)
        assert (
            np.mean(bottom, axis=0)[1] > 0.16
        )  # measured carrier, not old deck y=.093
    assert declared_dock()["carrier_position"] == 23
    assert declared_dock()["nest"] == 4


def test_calibration_refuses_different_frame_before_placement(tmp_path):
    config = json.loads(
        (
            RESOURCE.parents[2] / "vantage/resources/vantage-20261207-conditional.json"
        ).read_bytes()
    )
    config["wire"]["frame"]["origin_m"][0] += 0.1
    path = tmp_path / "changed.json"
    path.write_text(json.dumps(config))
    with pytest.raises(ValueError, match="different Vantage"):
        declared_dock(config=path)


def test_transfer_sequence_waypoint_and_offsets():
    """Dana 2026-12-11: waypoint a little front-ward and at least halfway up the pickup->dropoff rise."""
    from lab_geometry.dock import transfer_points_dock_bottom

    d = json.loads(RESOURCE.read_bytes())
    t = {k: np.array(v) for k, v in transfer_points_dock_bottom(d).items()}
    pick, drop, way = t["pickup"], t["dropoff"], t["waypoint"]
    assert drop[2] > pick[2]
    assert way[2] == pytest.approx(pick[2] + 0.6 * (drop[2] - pick[2]))
    assert way[2] >= pick[2] + 0.5 * (drop[2] - pick[2])  # at least halfway up
    assert way[1] - pick[1] == pytest.approx(0.015)  # front-ward (+Y toward door)
    np.testing.assert_allclose(t["plate_lift"] - drop, [0, 0, 0.020])
    np.testing.assert_allclose(t["approach_far"] - drop, [0, 0.080, 0.020])
    np.testing.assert_allclose(t["approach_near"] - drop, [0, 0, 0.020])
    steps = d["transfer_sequence"]["steps"]
    assert [s["n"] for s in steps] == list(range(1, len(steps) + 1))
    assert [s.get("to") for s in steps if s["action"] == "move"] == [
        "pickup",
        "waypoint",
        "dropoff",
        "plate_lift",
        "approach_far",
        "approach_near",
        "dropoff",
        "waypoint",
    ]
    assert (
        any(s["action"] == "dwell" for s in steps)
        and d["transfer_sequence"]["dwell_s"]["settle_above_dropoff"] == 20
    )
    assert (
        steps[-1]["action"] == "release"
        and not d["transfer_sequence"]["accepted_for_motion"]
    )
    placed = declared_dock()
    R = np.array(placed["T_vantage_dock_bottom"])
    for k, v in t.items():
        np.testing.assert_allclose(
            (R @ [*v, 1])[:3], placed["transfer_points_vantage_m"][k], atol=1e-12
        )


def test_waypoint_below_halfway_refuses():
    from lab_geometry.dock import transfer_points_dock_bottom

    d = json.loads(RESOURCE.read_bytes())
    d["transfer_sequence"]["waypoint"]["height_fraction_pickup_to_dropoff"] = 0.4
    with pytest.raises(ValueError):
        transfer_points_dock_bottom(d)


@pytest.mark.parametrize(
    "key,value",
    [
        ("forward_of_pickup_m", float("nan")),
        ("forward_of_pickup_m", 0),
        ("forward_of_pickup_m", True),
        ("minimum_height_fraction", 0.4),
        ("height_fraction_pickup_to_dropoff", float("inf")),
    ],
)
def test_transfer_invalid_waypoint_refuses(key, value):
    from lab_geometry.dock import transfer_points_dock_bottom

    d = json.loads(RESOURCE.read_bytes())
    d["transfer_sequence"]["waypoint"][key] = value
    with pytest.raises(ValueError):
        transfer_points_dock_bottom(d)


def test_transfer_unknown_step_and_dwell_refuse():
    from lab_geometry.dock import transfer_points_dock_bottom

    for change in ("point", "dwell", "acceptance"):
        d = json.loads(RESOURCE.read_bytes())
        seq = d["transfer_sequence"]
        if change == "point":
            seq["steps"][0]["to"] = "not-declared"
        elif change == "dwell":
            seq["dwell_s"]["settle_above_dropoff"] = -20
        else:
            seq["accepted_for_motion"] = True
        with pytest.raises(ValueError):
            transfer_points_dock_bottom(d)


def test_declared_gripper_targets_keep_dana_source_and_refuse_malformed():
    from copy import deepcopy

    from lab_geometry.dock import transfer_points_dock_bottom

    d = json.loads(RESOURCE.read_bytes())
    g = declared_dock()["transfer_sequence"]["gripper_rad"]
    assert g == d["transfer_sequence"]["gripper_rad"]
    assert g["closed"] == 3.2114 and g["open"] == 2.7838 and "Dana" in g["source"]
    for key, value in [
        ("closed", 3.31),
        ("open", float("nan")),
        ("open", True),
        ("source", ""),
    ]:
        bad = deepcopy(d)
        bad["transfer_sequence"]["gripper_rad"][key] = value
        with pytest.raises(ValueError):
            transfer_points_dock_bottom(bad)
