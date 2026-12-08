import hashlib
import importlib.util
import json
import time
from pathlib import Path

import numpy as np
import pytest
from model import JOINTS, SITES, apply
from test_model import fixture

spec = importlib.util.spec_from_file_location(
    "vantage_server", Path(__file__).with_name("server.py")
)
server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server)


def configuration(tmp_path):
    wire, noise, g, truth = fixture()
    wire.update(
        points_local_m={
            "box_FTL": [0, 0, 0],
            "box_FTR": [1, 0, 0],
            "box_FBR": [0, 1, 0],
        },
        segments=[["box_FTL", "box_FTR"], ["box_FTR", "box_FBR"]],
        residual_mm={},
        run="synthetic",
    )
    tip = {
        "format": "labspace-webxr-tip-v1",
        "status": "needs_review",
        "pose_source": "webxr-grip",
        "handedness": "left",
        "profiles": ["test-controller"],
        "tip_in_grip_m": [0, 0, 0],
    }
    config = {
        "format": "labspace-vantage-config-v1",
        "alignment_model": "vantage-conditional-v3",
        "sites": SITES,
        "wire": wire,
        "wire_sha256": "synthetic",
        "noise": noise,
        "excluded_probe_features": ["deck_BR"],
        "tip": tip,
        "tip_sha256": "test-tip",
        "accept_needs_review_tip": True,
        "source_runs": {},
        "circularity": "Synthetic test only",
    }
    p = tmp_path / "config.json"
    p.write_text(json.dumps(config))
    return p, g, truth


def start(state):
    ref = {"id": "r", "generation": 0, "type": "local-floor"}
    state.start(
        {
            "session": state.id,
            "owner": "o",
            "configuration": {"reference": ref, "resource_sha256": state.config_hash},
        }
    )
    return ref


def hand(state, g, t):
    return {
        "kind": "hand",
        "mode": "hand_fiducial",
        "id": f"row-{t}",
        "view_id": "v",
        "session": state.id,
        "reference": state.reference,
        "visibility": "visible",
        "site_id": g["site"],
        "source": {"handedness": "left", "runtime_id": 1, "profiles": ["test-hand"]},
        "clocks": {
            "performance_now_ms": t,
            "callback_timestamp_ms": t,
            "time_origin_ms": 0,
            "wallclock_ms": t,
        },
        "joints": [
            {
                "name": n,
                "position_m": p.tolist(),
                "quaternion_xyzw": [0, 0, 0, 1],
                "radius_m": 0.01,
                "emulated_position": False,
            }
            for n, p in zip(JOINTS, g["mean"], strict=True)
        ],
    }


def packet(state, rows, seq=0):
    return json.dumps(
        {"session": state.id, "owner": "o", "seq": seq, "records": rows}
    ).encode()


def test_live_worker_receipts_binding_and_original_deadline(tmp_path):
    config, g, truth = configuration(tmp_path)
    now = [0.0]
    state = server.Session(
        tmp_path / "run", 10, 10, config=config, clock=lambda: now[0]
    )
    try:
        ref = start(state)
        rows = [hand(state, g, t) for t in range(0, 2001, 100)]
        raw = packet(state, rows)
        ack = state.ingest(raw)
        assert ack["sha256"] == hashlib.sha256(raw).hexdigest()
        assert state.ingest(raw) == ack
        assert len(state.windows["v"]) == 21
        end = time.monotonic() + 8
        while state.estimate()["result"] is None and time.monotonic() < end:
            time.sleep(0.02)
        result = state.estimate()["result"]
        assert result is not None, state.solve_error
        np.testing.assert_allclose(result["T_quest_vantage"], truth, atol=1e-7)
        assert (
            result["reference"] == ref
            and result["resource_sha256"] == state.config_hash
        )
        assert (state.output / "packets/000000.json").read_bytes() == raw
        assert list((state.output / "estimates").glob("*.json"))
        bad = hand(state, g, 2200)
        bad["reference"] = {**ref, "id": "old"}
        with pytest.raises(ValueError, match="reference"):
            state.ingest(packet(state, [bad], 1))
        malformed = hand(state, g, 2200)
        del malformed["clocks"]
        with pytest.raises(ValueError, match="Malformed"):
            state.ingest(packet(state, [malformed], 1))
        now[0] = 10
        assert state.estimate()["result"] is None
        with pytest.raises(ValueError, match="Closed"):
            state.ingest(packet(state, [hand(state, g, 2200)], 1))
        assert state.ingest(raw) == ack
    finally:
        state.close()
    assert not state.thread.is_alive()


def test_duplicate_start_no_extension_and_replaced_source_clears_window(tmp_path):
    config, g, _ = configuration(tmp_path)
    now = [0.0]
    state = server.Session(
        tmp_path / "run", 10, 10, config=config, clock=lambda: now[0], worker=False
    )
    start(state)
    now[0] = 9
    start(state)
    assert state.deadline == 10
    state.ingest(packet(state, [hand(state, g, t) for t in range(0, 1001, 100)]))
    new = hand(state, g, 1100)
    new["source"]["runtime_id"] = 2
    state.ingest(packet(state, [new], 1))
    assert len(state.windows["v"]) == 1
    assert not state.groups
    state.close()


def test_http_resource_modules_and_raw_packet_routes(tmp_path):
    import http.client
    import threading

    config, _g, _ = configuration(tmp_path)
    state = server.Session(tmp_path / "run", 10, 10, config=config, worker=False)
    httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    httpd.state = state
    thread = threading.Thread(target=httpd.serve_forever)
    thread.start()
    try:
        for route in [
            "/",
            "/?from=bookmark",
            "/resource",
            "/resource?refresh=1",
            "/estimate",
            "/session?refresh=1",
            "/client.mjs",
            "/client.mjs?v=133",
            "/resource-view.mjs",
            "/stream.mjs",
            "/shared/point.mjs",
            "/shared/view.mjs",
            "/shared/interaction.mjs",
            "/shared/controllers.mjs",
        ]:
            conn = http.client.HTTPConnection("127.0.0.1", httpd.server_port, timeout=3)
            conn.request("GET", route)
            r = conn.getresponse()
            assert r.status == 200
            assert r.read()
            conn.close()
        conn = http.client.HTTPConnection("127.0.0.1", httpd.server_port, timeout=3)
        conn.request("GET", "/../server.py")
        r = conn.getresponse()
        assert r.status == 404
        r.read()
        conn.close()
    finally:
        httpd.shutdown()
        thread.join()
        state.close()
        httpd.server_close()


def test_live_separate_routes_and_archive_budget_keep_raw_receipts(
    tmp_path, monkeypatch
):
    config, g, truth = configuration(tmp_path)
    state = server.Session(tmp_path / "run", 30, 10, config=config)
    try:
        start(state)
        rows = [hand(state, g, t) for t in range(0, 2001, 100)]
        for i, (name, point) in enumerate(
            state.config["wire"]["points_local_m"].items()
        ):
            rows.append(
                {
                    "kind": "point",
                    "id": f"probe-{i}",
                    "session": state.id,
                    "reference": state.reference,
                    "visibility": "visible",
                    "mode": "stylus",
                    "feature": name,
                    "tip_sha256": "test-tip",
                    "source": {"handedness": "left", "profiles": ["test-controller"]},
                    "clocks": {"performance_now_ms": i * 100},
                    "raw": {
                        "grip": {
                            "position_m": apply(truth, point).tolist(),
                            "quaternion_xyzw": [0, 0, 0, 1],
                            "emulated_position": False,
                        }
                    },
                }
            )
        ack = state.ingest(packet(state, rows))
        end = time.monotonic() + 10
        while state.result is None and time.monotonic() < end:
            time.sleep(0.02)
        assert state.result is not None, state.solve_error
        for result in state.result["route_estimates"].values():
            np.testing.assert_allclose(result["T_quest_vantage"], truth, atol=1e-6)
        assert state.result["route_comparison"]["angle_deg"] < 1e-4
        assert state.result["route_comparison"]["standardized_disagreement"] is None
        saved = list((state.output / "estimates").glob("*.json"))
        assert state.estimate_bytes == sum(p.stat().st_size for p in saved)
        monkeypatch.setattr(server, "ESTIMATE_LIMIT", state.estimate_bytes)
        raw2 = packet(state, [hand(state, g, 2100)], 1)
        ack2 = state.ingest(raw2)
        end = time.monotonic() + 10
        while not state.estimates_exhausted and time.monotonic() < end:
            time.sleep(0.02)
        assert state.estimates_exhausted and state.result is None
        assert "budget" in state.solve_error
        assert (state.output / "packets/000001.json").read_bytes() == raw2
        assert state.ingest(raw2) == ack2 and state.ingest(packet(state, rows)) == ack
        assert list((state.output / "estimates").glob("*.json")) == saved
    finally:
        state.close()


def test_inferred_claim_history_and_no_ambiguous_hand_solve(tmp_path):
    config, g, truth = configuration(tmp_path)
    state = server.Session(tmp_path / "infer", 30, 10, config=config)
    try:
        state.start(
            {
                "session": state.id,
                "owner": "o",
                "configuration": {
                    "reference": {"id": "r", "generation": 0, "type": "local-floor"},
                    "resource_sha256": state.config_hash,
                    "site_mode": "infer",
                },
            }
        )
        site_names = list(SITES)

        def submit(placement, actual_site, sequence):
            shifted = {
                **g,
                "mean": g["mean"] + np.asarray(SITES[actual_site]) @ truth[:3, :3].T,
            }
            rows = [
                hand(state, shifted, t + sequence * 3000) for t in range(0, 2001, 100)
            ]
            for row in rows:
                row.update(
                    view_id=f"view-{placement}", placement_id=f"placement-{placement}"
                )
            raw = packet(state, rows, sequence)
            ack = state.ingest(raw)
            assert ack["sha256"] == hashlib.sha256(raw).hexdigest()
            end = time.monotonic() + 10
            while time.monotonic() < end:
                e = state.estimate()
                if (
                    e["assignment"]
                    and e["assignment"].get("input_revision") == state.revision
                ):
                    return e, raw
                time.sleep(0.02)
            pytest.fail(str(state.solve_error))

        first, raw1 = submit(1, site_names[2], 0)
        assert first["assignment"]["status"] == "ambiguous" and first["result"] is None
        claim1 = (state.output / "assignments/000001.json").read_bytes()
        second, raw2 = submit(2, site_names[0], 1)
        assert second["assignment"]["selected"] == {
            "view-1": site_names[2],
            "view-2": site_names[0],
        }
        assert second["assignment"]["supersedes"] == 1
        assert second["result"]["assignment_revision"] == 2
        np.testing.assert_allclose(
            second["result"]["T_quest_vantage"], truth, atol=1e-6
        )
        assert (state.output / "assignments/000001.json").read_bytes() == claim1
        assert (state.output / "packets/000000.json").read_bytes() == raw1
        assert (state.output / "packets/000001.json").read_bytes() == raw2
        # The wrong raw hint is preserved; only the separate correspondence changes.
        assert json.loads(raw1)["records"][0]["site_id"] == site_names[0]
        assert second["result"]["source_groups"][0]["site"] == site_names[2]
    finally:
        state.close()


def test_custom_declared_grid_is_checked_before_start(tmp_path):
    config, _, _ = configuration(tmp_path)
    data = json.loads(config.read_text())
    data["sites"] = {"a": [0, 0, 0], "b": [1, 0, 0], "c": [2, 0, 0]}
    config.write_text(json.dumps(data))
    state = server.Session(tmp_path / "custom", 30, 10, config=config, worker=False)
    assert any("Repeated displacement" in w for w in state.site_warnings)
    state.close()


def test_stale_worker_result_is_archived_without_current_delivery(
    tmp_path, monkeypatch
):
    import threading

    config, g, _ = configuration(tmp_path)
    entered = [threading.Event(), threading.Event()]
    release = [threading.Event(), threading.Event()]
    original = server.solve
    calls = []

    def blocked(*args, **kwargs):
        result = original(*args, **kwargs)
        i = len(calls)
        calls.append(i)
        if i < 2:
            entered[i].set()
            assert release[i].wait(5)
        return result

    monkeypatch.setattr(server, "solve", blocked)
    state = server.Session(tmp_path / "stale", 30, 10, config=config)
    try:
        start(state)
        state.ingest(packet(state, [hand(state, g, t) for t in range(0, 2001, 100)]))
        assert entered[0].wait(5)
        state.ingest(packet(state, [hand(state, g, 2100)], 1))
        release[0].set()
        assert entered[1].wait(5)
        assert (state.output / "estimates/000001.json").exists()
        assert state.estimate()["result"] is None
        release[1].set()
        end = time.monotonic() + 5
        while state.result is None and time.monotonic() < end:
            time.sleep(0.02)
        assert state.result["input_revision"] == 2
    finally:
        for event in release:
            event.set()
        state.close()
