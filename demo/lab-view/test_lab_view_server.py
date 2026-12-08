import hashlib
import importlib.util
import json
import threading
import urllib.request
from copy import deepcopy
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("combined_server", HERE / "server.py")
server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server)


def setup(tmp_path):
    now = [0.0]
    s = server.Session(
        tmp_path / "run",
        10,
        10,
        config=server.VANTAGE / "resources/vantage-20261207-conditional.json",
        worker=False,
        clock=lambda: now[0],
    )
    ref = {"id": "new-reference", "type": "local-floor", "generation": 0}
    s.start(
        {
            "session": s.id,
            "owner": "o",
            "configuration": {
                "reference": ref,
                "resource_sha256": s.config_hash,
                "hand_fiducial_policy_sha256": s.models["hand_fiducial_sha256"],
            },
        }
    )
    joints = [
        {
            "name": name,
            "position_m": p,
            "quaternion_xyzw": [0, 0, 0, 1],
            "radius_m": 0.01,
            "emulated_position": False,
        }
        for name, p in s.models["hand_fiducial"]["template"].items()
    ]
    row = {
        "format": "labspace-arm-joints-v1",
        "kind": "hand",
        "role": "arm",
        "id": "a",
        "session": s.id,
        "reference": ref,
        "visibility": "visible",
        "source": {"handedness": "left", "runtime_id": 1},
        "joints": joints,
        "monotonic_ms": 2000,
        "t_ms": 1002000,
        "clocks": {
            "wallclock_ms": 1002000,
            "time_origin_ms": 1000000,
            "callback_timestamp_ms": 2000,
            "performance_now_ms": 2000,
        },
        "admission": {
            "accepted": True,
            "ready_at_ms": 0,
            "policy_sha256": s.models["hand_fiducial_sha256"],
        },
    }
    return s, row, now


def packet(s, rows, seq=0):
    return json.dumps(
        {"session": s.id, "owner": "o", "seq": seq, "records": rows}
    ).encode()


def test_shared_archive_separate_estimation_and_deadline(tmp_path):
    s, arm, now = setup(tmp_path)
    try:
        deck = deepcopy(arm)
        for key in ["role", "admission"]:
            del deck[key]
        deck.update(
            id="d",
            format="labspace-vantage-acquisition-v1",
            mode="hand_fiducial",
            site_id=next(iter(s.config["sites"])),
            view_id="deck-view",
        )
        raw = packet(s, [deck, arm])
        ack = s.ingest(raw)
        assert ack["records"] == 2 and ack["sha256"] == hashlib.sha256(raw).hexdigest()
        assert (s.output / "packets/000000.json").read_bytes() == raw
        assert len(s.windows["deck-view"]) == 1
        assert len(s.windows) == 1 and not s.groups
        assert s.ingest(raw) == ack
        for mutate in [
            lambda r: r["reference"].update(id="old"),
            lambda r: r["admission"].update(accepted=False),
            lambda r: r["joints"][0].update(emulated_position=True),
            lambda r: r["clocks"].update(wallclock_ms=float("nan")),
            lambda r: r["joints"].pop(),
        ]:
            bad = deepcopy(arm)
            mutate(bad)
            with pytest.raises(ValueError):
                s.ingest(packet(s, [bad], 1))
        now[0] = 10
        with pytest.raises(ValueError, match="Closed"):
            s.ingest(packet(s, [arm], 1))
        assert s.ingest(raw) == ack
    finally:
        s.close()


def test_loopback_routes_only(tmp_path):
    s, _, _ = setup(tmp_path)
    http = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    http.state = s
    thread = threading.Thread(target=http.serve_forever)
    thread.start()
    try:
        for name in [
            "",
            "client.mjs",
            "display.mjs",
            "conductor-link.mjs",
            "hand_fiducial.mjs",
            "geometry.mjs",
            "resource-view.mjs",
            "stream.mjs",
            "shared/view.mjs",
            "shared/interaction.mjs",
            "shared/point.mjs",
            "shared/controllers.mjs",
            "resource",
            "models",
            "estimate",
            "session",
        ]:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{http.server_port}/{name}?v=test"
            ) as r:
                assert r.status == 200 and r.read()
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(f"http://127.0.0.1:{http.server_port}/../server.py")
        assert e.value.code == 404
    finally:
        http.shutdown()
        thread.join()
        http.server_close()
        s.close()
