"""Failure/ownership checks for the standalone development process harness."""

import json
import subprocess
import sys

import pytest

from devtools import site_chaos as chaos


def test_existing_output_refuses_without_opening_history(tmp_path, monkeypatch):
    saved = tmp_path / "historical-authority.sqlite"
    saved.write_bytes(b"untouched sentinel, not a database")
    before = saved.stat().st_mtime_ns
    monkeypatch.setattr(
        chaos, "Child", lambda *a: pytest.fail("Must refuse before spawning")
    )
    with pytest.raises(FileExistsError):
        chaos.run(tmp_path)
    assert saved.read_bytes() == b"untouched sentinel, not a database"
    assert saved.stat().st_mtime_ns == before
    assert not (tmp_path / "result.json").exists()


@pytest.mark.parametrize("timeout", [0, 601, True, float("nan")])
def test_invalid_deadline_refuses_before_creation(tmp_path, timeout):
    root = tmp_path / "new"
    with pytest.raises(RuntimeError, match="Timeout"):
        chaos.run(root, timeout=timeout)
    assert not root.exists()


@pytest.mark.parametrize("case", ["partial", "oversize", "deadline"])
def test_owned_child_protocol_bounds_and_cleanup(tmp_path, case):
    code = (
        "import sys,time; sys.stdout.write('partial');sys.stdout.flush();time.sleep(20)"
        if case != "oversize"
        else "print('x'*70000)"
    )
    child = chaos.Child(tmp_path, case, [sys.executable, "-c", code], [])
    try:
        if case == "deadline":
            child.deadline = 0
            with pytest.raises(RuntimeError, match="deadline"):
                child.request("step")
        else:
            with pytest.raises(RuntimeError, match="timeout|too large"):
                child.read(timeout=0.3)
    finally:
        child.stop()
    assert child.process.poll() is not None and child.stderr.closed


@pytest.mark.parametrize(
    "failure", [RuntimeError("injected protocol error"), KeyboardInterrupt()]
)
def test_failed_or_interrupted_run_preserves_report_and_stops_own_child(
    tmp_path, monkeypatch, failure
):
    owned = []

    class TestChild(chaos.Child):
        def __init__(self, root, name, args, events):
            # Only a failure fixture, not an authority or a successful backend stand-in.
            super().__init__(
                root, name, [sys.executable, "-c", "import time;time.sleep(20)"], events
            )
            owned.append(self)

        def read(self, timeout=40):
            raise failure

    monkeypatch.setattr(chaos, "Child", TestChild)
    root = tmp_path / "new"
    with pytest.raises(type(failure)):
        chaos.run(root)
    report = json.loads((root / "result.json").read_text())
    assert report["status"] == "failed" and report["owned_children_stopped"]
    assert len(owned) == 1 and owned[0].process.poll() is not None
    assert (root / "authority-1.stderr.log").exists()


def test_failure_during_child_initialization_reaps_started_process(
    tmp_path, monkeypatch
):
    owned, original = [], subprocess.Popen

    def start(*args, **kwargs):
        process = original(*args, **kwargs)
        owned.append(process)
        return process

    def refuse(*args):
        raise RuntimeError("injected descriptor setup failure")

    monkeypatch.setattr(chaos.subprocess, "Popen", start)
    monkeypatch.setattr(chaos.os, "set_blocking", refuse)
    with pytest.raises(RuntimeError, match="descriptor"):
        chaos.Child(
            tmp_path, "init", [sys.executable, "-c", "import time;time.sleep(20)"], []
        )
    assert len(owned) == 1 and owned[0].poll() is not None
    assert owned[0].stdin.closed and owned[0].stdout.closed
