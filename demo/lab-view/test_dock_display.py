"""New owned output only; the declared overlay does not enter estimation."""

import hashlib
import importlib.util
import json
import subprocess
import sys
import threading
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("dock_view_server", HERE / "server.py")
server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server)
CONFIG = server.VANTAGE / "resources/vantage-20261207-conditional.json"


def test_http_models_and_exact_separate_config(tmp_path):
    state = server.Session(
        tmp_path / "new",
        config=CONFIG,
        worker=False,
        dock_carrier_position=30,
        dock_nest=2,
        dock_seat_offset_m=[0.001, 0.02, -0.03],
    )
    listener = None
    thread = None
    try:
        listener = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        listener.state = state
        thread = threading.Thread(target=listener.serve_forever)
        thread.start()
        with urllib.request.urlopen(
            f"http://127.0.0.1:{listener.server_port}/models", timeout=5
        ) as response:
            models = json.load(response)
        dock = models["dock"]
        assert dock["carrier_position"] == 30 and dock["nest"] == 2
        assert dock["seat_offset_vantage_m"] == [0.001, 0.02, -0.03]
        assert json.loads((state.output / "dock-display.json").read_bytes()) == dock
        raw = CONFIG.read_bytes()
        assert (state.output / "resource-config.json").read_bytes() == raw
        assert state.config_hash == hashlib.sha256(raw).hexdigest()
        assert "dock" not in state.config
        assert not state.groups and not state.windows and not state.probes
        assert state.result is None
    finally:
        if listener is not None:
            if thread is not None:
                listener.shutdown()
                thread.join()
            listener.server_close()
        state.close()


def test_invalid_dock_before_output_or_worker(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail(
            "Invalid placement must refuse before base Session opens output/worker"
        )

    monkeypatch.setattr(server.vantage.Session, "__init__", forbidden)
    with pytest.raises(ValueError, match="carrier position"):
        server.Session(tmp_path / "new", config=CONFIG, dock_carrier_position=0)
    assert not (tmp_path / "new").exists()


def test_display_archive_failure_stops_owned_worker(tmp_path, monkeypatch):
    original = Path.write_bytes
    owned = []
    close = server.Session.close

    def record_close(self):
        owned.append(self)
        close(self)

    def fail(path, data):
        if path.name == "dock-display.json":
            raise OSError("synthetic display archive failure")
        return original(path, data)

    monkeypatch.setattr(Path, "write_bytes", fail)
    monkeypatch.setattr(server.Session, "close", record_close)
    with pytest.raises(OSError, match="synthetic"):
        server.Session(tmp_path / "new", config=CONFIG)
    assert len(owned) == 1 and not owned[0].thread.is_alive()


def test_cli_integer_flags_and_prestart_validation(tmp_path):
    result = subprocess.run(
        [
            sys.executable,
            str(HERE / "server.py"),
            "--config",
            str(CONFIG),
            "--output",
            str(tmp_path / "new"),
            "--dock-carrier-position",
            "3.5",
        ],
        capture_output=True,
        check=False,
        text=True,
        timeout=10,
    )
    assert result.returncode == 2 and "invalid int value" in result.stderr
    assert not (tmp_path / "new").exists()
    result = subprocess.run(
        [
            sys.executable,
            str(HERE / "server.py"),
            "--config",
            str(CONFIG),
            "--output",
            str(tmp_path / "new"),
            "--dock-seat-offset-mm",
            "0",
            "nan",
            "0",
        ],
        capture_output=True,
        check=False,
        text=True,
        timeout=10,
    )
    assert result.returncode == 2 and "Finite three-vector" in result.stderr
    assert not (tmp_path / "new").exists()
