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
    np.testing.assert_array_equal(R @ [0, 1, 0], [0, 0, 1])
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
    anchor = np.array(declared_dock(track=17)["carrier_seat_vantage_m"])
    for track, position, name in [
        (17, 5, "vantage-nest-17-rear"),
        (4, 2, "vantage-nest-04-second-from-front"),
    ]:
        seat = declared_dock(track=track, position=position)["carrier_seat_vantage_m"]
        np.testing.assert_allclose(
            np.array(seat) - anchor, config["sites"][name], atol=1e-15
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
        np.array(default["T_vantage_dock_bottom"])[:3, 3], [1.1125, 0.093, -0.235]
    )


@pytest.mark.parametrize(
    "kwargs",
    [
        {"track": True},
        {"track": 1.5},
        {"track": 0},
        {"track": 65},
        {"position": 0},
        {"position": 6},
        {"position": "1"},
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
 assert.equal(g.geometry.length,5);assert.equal(g.markers.length,5);
 assert.deepEqual(g.geometry[0].vertices.slice(0,3),point(displayed,d.outline_vantage_m[0]));
 assert.ok(g.geometry.every(x=>x.vertices.every(Number.isFinite)));
 assert.match(g.markers[0].label,/track 38 position 1/);
}
assert.equal(dockGeometry({...d,accepted_for_motion:true},I).geometry.length,0);
assert.equal(dockGeometry({...d,pickup_points_vantage_m:{}},I).geometry.length,0);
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
