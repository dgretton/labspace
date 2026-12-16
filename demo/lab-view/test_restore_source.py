"""New owned archives only; explicit import exercises real deck worker and receipts."""

import hashlib
import json
import shutil
import threading
from copy import deepcopy

import numpy as np
import pytest
from restore_source import Archive, load_source
from test_lab_view_server import (
    context_action,
    continuation,
    current_packet,
    deck_rows,
    server,
    setup,
    wait_result,
)

CONFIG = server.VANTAGE / "resources/vantage-20261207-conditional.json"


def identities(root):
    return {
        str(p.relative_to(root)): (
            hashlib.sha256(p.read_bytes()).hexdigest(),
            p.stat().st_size,
            p.stat().st_mtime_ns,
        )
        for p in root.rglob("*")
        if p.is_file()
    }


def source_run(tmp_path, *, worker=False):
    s, arm, _ = setup(tmp_path)
    for i, site in enumerate(s.config["sites"]):
        s.ingest(current_packet(s, deck_rows(s, arm, tag=f"old-{i}", site=site)))
    s.ingest(current_packet(s, [arm]))
    if worker:
        s.thread = threading.Thread(target=s.work)
        s.thread.start()
        wait_result(s)
    return s, arm


def destination(tmp_path, source, *, worker=False):
    return server.Session(
        tmp_path / "new",
        10,
        10,
        config=CONFIG,
        restore_from=source,
        worker=worker,
        clock=lambda: 0,
    )


def begin(s):
    return s.start(
        {
            "session": s.id,
            "owner": "new-owner",
            "configuration": {
                "reference": {
                    "type": "local-floor",
                    "generation": 0,
                    "id": "new-run-reference",
                },
                "resource_sha256": s.config_hash,
                "hand_fiducial_policy_sha256": s.models["hand_fiducial_sha256"],
                "site_mode": s.restore_source["site_mode"]
                if s.restore_source
                else "declared",
            },
        }
    )


def test_previous_run_real_solve_explicit_restore_fresh_comparison(tmp_path):
    old, arm = source_run(tmp_path, worker=True)
    baseline = wait_result(old)
    old.close()
    before = identities(old.output)
    s = destination(tmp_path, old.output, worker=True)
    try:
        assert not s.groups and not s.probes and s.result is None
        assert s.info()["reference_notice"]["source_run"]["session"] == old.id
        receipt = begin(s)
        assert receipt["reference_notice"]["source_run"]["path"] == str(old.output)
        assert not s.groups and s.estimate()["restore_available"]
        s.context_action(context_action(s, op="import"))
        assert s.result is None  # No identity relationship after import.
        assert len(s.groups) == 3 and not s.receipts and not s.command_unresolved
        assert all(
            g["session"] == old.id and g["reference"] == old.reference
            for g in s.groups.values()
        )
        new_arm = deepcopy(arm)
        new_arm["session"] = s.id
        site = next(iter(s.config["sites"]))
        s.ingest(
            current_packet(
                s, deck_rows(s, new_arm, tag="fresh", site=site, shift=(0.04, 0, 0))
            )
        )
        mixed = wait_result(s)
        assert len(s.groups) == 4 and len(mixed["references"]) == 2
        expected = np.array(baseline["T_quest_vantage"])
        expected[0, 3] += 0.04
        np.testing.assert_allclose(mixed["T_quest_vantage"], expected, atol=1e-7)
        assert not s.fresh_comparisons and s.restore_baseline is None
        audit = json.loads((s.output / "context-actions/000000.json").read_bytes())
        assert audit["source"]["source_run"]["session"] == old.id
        assert audit["actor"]["page_owner"] == s.owner
        assert set(audit["selected_group_ids"]) == {"old-0", "old-1", "old-2"}
        assert identities(old.output) == before
    finally:
        s.close()


def test_legacy_layout_and_keep_fresh(tmp_path):
    old, _ = source_run(tmp_path)
    old.close()
    shutil.rmtree(old.output / "contexts")
    shutil.rmtree(old.output / "context-actions")
    before = identities(old.output)
    s = destination(tmp_path, old.output)
    try:
        begin(s)
        assert len(s.restore_source["groups"]) == 3
        s.context_action(context_action(s, action="acknowledge-reset"))
        assert not s.groups and s.reference_notice is None and not s.receipts
        assert identities(old.output) == before
    finally:
        s.close()


def test_latest_nonempty_context_and_in_run_restore(tmp_path):
    old, arm = source_run(tmp_path)
    try:
        old.start(continuation(old))
        old.context_action(context_action(old))
        arm["session"] = old.id
        site = next(iter(old.config["sites"]))
        old.ingest(
            current_packet(
                old, deck_rows(old, arm, tag="newer", site=site, shift=(0.01, 0, 0))
            )
        )
        expected = old.deck_snapshot()
        old.start(continuation(old, reference_id="empty-final"))
    finally:
        old.close()
    loaded = load_source(old.output, CONFIG, server.Session, server.vantage)
    assert loaded["context_revision"] == 3
    assert loaded["groups"] == expected["groups"] and "old-0" in loaded["groups"]


def test_chained_previous_runs_reverify_original(tmp_path):
    old, _ = source_run(tmp_path)
    old.close()
    s = destination(tmp_path, old.output)
    try:
        begin(s)
        s.context_action(context_action(s))
    finally:
        s.close()
    loaded = load_source(s.output, CONFIG, server.Session, server.vantage)
    assert len(loaded["groups"]) == 3
    assert all(g["session"] == old.id for g in loaded["groups"].values())
    p = old.output / "packets/000000.json"
    p.write_bytes(p.read_bytes() + b" ")
    with pytest.raises(ValueError, match="hash|changed"):
        load_source(s.output, CONFIG, server.Session, server.vantage)


@pytest.mark.parametrize(
    "fault",
    [
        "missing-receipt",
        "corrupt-packet",
        "receipt-count",
        "receipt-owner",
        "gap",
        "bad-config",
        "missing-start",
        "bad-context",
        "bad-selection",
        "bad-action",
        "nonfinite",
        "empty",
    ],
)
def test_source_fault_refuses_before_new_output(tmp_path, fault):
    old, _ = source_run(tmp_path)
    old.close()

    def edit(path, fn):
        p = old.output / path
        v = json.loads(p.read_bytes())
        fn(v)
        p.write_text(json.dumps(v))

    if fault == "missing-receipt":
        (old.output / "packets/000000.receipt.json").unlink()
    elif fault == "corrupt-packet":
        p = old.output / "packets/000000.json"
        p.write_bytes(p.read_bytes() + b" ")
    elif fault == "receipt-count":
        edit("packets/000000.receipt.json", lambda v: v.update(records=1))
    elif fault == "receipt-owner":
        edit("packets/000000.receipt.json", lambda v: v.update(owner="other"))
    elif fault == "gap":
        for p in (old.output / "packets").glob("000000*"):
            p.unlink()
    elif fault == "bad-config":
        p = old.output / "resource-config.json"
        p.write_bytes(p.read_bytes() + b" ")
    elif fault == "missing-start":
        (old.output / "start.json").unlink()
    elif fault == "bad-context":
        edit("contexts/000000.json", lambda v: v.update(next_sequence=1))
    elif fault == "bad-selection":
        # An audited reset must agree with the packet-derived selection.
        old.start(continuation(old))
        old.close()
        edit("contexts/000001.json", lambda v: v["deck_selection"]["groups"].clear())
    elif fault == "bad-action":
        (old.output / "context-actions/000000.json").write_text("{}")
    elif fault == "nonfinite":
        edit("contexts/000000.json", lambda v: v.update(extra=float("nan")))
    elif fault == "empty":
        for p in (old.output / "packets").iterdir():
            p.unlink()
    before = identities(old.output)
    with pytest.raises((ValueError, OSError)):
        destination(tmp_path, old.output)
    assert not (tmp_path / "new").exists() and identities(old.output) == before


def test_source_changes_during_read_refuse(tmp_path, monkeypatch):
    old, _ = source_run(tmp_path)
    old.close()
    finish = Archive.finish

    def changed(self):
        (self.root / "packets/000004.json").write_text("{}")
        return finish(self)

    monkeypatch.setattr(Archive, "finish", changed)
    with pytest.raises(ValueError, match="inventory changed"):
        destination(tmp_path, old.output)
    assert not (tmp_path / "new").exists()


def test_missing_source_and_budget_refuse(tmp_path, monkeypatch):
    with pytest.raises(OSError):
        destination(tmp_path, tmp_path / "absent")
    old, _ = source_run(tmp_path)
    old.close()
    import restore_source

    monkeypatch.setattr(restore_source, "MIB", 1)
    with pytest.raises(ValueError, match="bound|budget"):
        destination(tmp_path, old.output)
    assert not (tmp_path / "new").exists()


def test_infer_mode_and_probe_originals_survive_import(tmp_path):
    old, arm, _ = setup(tmp_path)
    try:
        request = continuation(old)
        request["configuration"]["site_mode"] = "infer"
        old.start(request)
        for i, site in enumerate(old.config["sites"]):
            old.ingest(
                current_packet(old, deck_rows(old, arm, tag=f"infer-{i}", site=site))
            )
        row = {k: deepcopy(arm[k]) for k in ("id", "session", "visibility", "clocks")}
        row.update(
            reference=old.reference,
            kind="point",
            mode="stylus",
            feature=server.vantage.GUIDE[0],
            source={"handedness": "left", "profiles": old.config["tip"]["profiles"]},
            tip_sha256=old.config["tip_sha256"],
            raw={
                "grip": {
                    "position_m": [0.1, 0.2, 0.3],
                    "quaternion_xyzw": [0, 0, 0, 1],
                    "emulated_position": False,
                }
            },
        )
        old.ingest(current_packet(old, [row]))
    finally:
        old.close()
    before = identities(old.output)
    s = destination(tmp_path, old.output)
    try:
        assert s.info()["restore_site_mode"] == "infer"
        begin(s)
        s.context_action(context_action(s))
        assert len(s.groups) == 3 and len(s.probes) == 1
        assert all(
            g["session"] == old.id for g in [*s.groups.values(), *s.probes.values()]
        )
        fresh = deepcopy(row)
        fresh.update(id="fresh-probe", session=s.id, reference=s.reference)
        s.ingest(current_packet(s, [fresh]))
        assert len(s.probes) == 2 and list(s.probes.values())[-1]["id"] == "fresh-probe"
        assert identities(old.output) == before
    finally:
        s.close()


def test_cli_visible_refusal_and_single_source(tmp_path):
    import subprocess
    import sys

    command = [
        sys.executable,
        server.__file__,
        "--config",
        str(CONFIG),
        "--output",
        str(tmp_path / "no-output"),
        "--restore-from",
        str(tmp_path / "missing"),
    ]
    result = subprocess.run(
        command, capture_output=True, text=True, timeout=15, check=False
    )
    assert result.returncode == 2 and "Restore/start refused" in result.stderr
    result = subprocess.run(
        command + ["--restore-from", str(tmp_path / "second")],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert result.returncode == 2 and "Specify --restore-from once" in result.stderr
    assert not (tmp_path / "no-output").exists()


def test_cli_real_http_previous_run_offer_and_action(tmp_path):
    import signal
    import subprocess
    import sys
    import urllib.request

    old, _ = source_run(tmp_path)
    old.close()
    before = identities(old.output)
    with (tmp_path / "stderr.log").open("w") as errors:
        child = subprocess.Popen(
            [
                sys.executable,
                server.__file__,
                "--config",
                str(CONFIG),
                "--output",
                str(tmp_path / "cli-new"),
                "--restore-from",
                str(old.output),
                "--port",
                "0",
            ],
            stdout=subprocess.PIPE,
            stderr=errors,
            text=True,
        )
        try:
            import selectors

            with selectors.DefaultSelector() as selector:
                selector.register(child.stdout, selectors.EVENT_READ)
                assert selector.select(15), "Owned server startup timeout"
            line = child.stdout.readline()
            assert line, (tmp_path / "stderr.log").read_text()
            info = json.loads(line)
            url = info["url"]
            with urllib.request.urlopen(url + "/session", timeout=3) as reply:
                current = json.load(reply)
            assert current["reference_notice"]["source_run"]["session"] == old.id

            def post(route, value):
                request = urllib.request.Request(
                    url + route,
                    data=json.dumps(value).encode(),
                    headers={"Content-Type": "application/json"},
                )
                with urllib.request.urlopen(request, timeout=3) as reply:
                    return json.load(reply)

            with urllib.request.urlopen(url + "/models", timeout=3) as reply:
                models = json.load(reply)
            ref = {"type": "local-floor", "id": "cli-fresh-reference", "generation": 0}
            receipt = post(
                "/start",
                {
                    "session": info["session"],
                    "owner": "cli-owner",
                    "configuration": {
                        "reference": ref,
                        "resource_sha256": old.config_hash,
                        "hand_fiducial_policy_sha256": models["hand_fiducial_sha256"],
                    },
                },
            )
            assert receipt["reference_notice"]
            with urllib.request.urlopen(url + "/estimate", timeout=3) as reply:
                estimate = json.load(reply)
            assert estimate["result"] is None and estimate["restore_available"]
            ack = post(
                "/context-action",
                {
                    "session": info["session"],
                    "owner": "cli-owner",
                    "reference": ref,
                    "context_revision": 1,
                    "context_action": "restore-deck",
                    "operation_id": "cli-explicit",
                    "operator_label": "Synthetic CLI test",
                },
            )
            assert ack["scope"].startswith("deck only")
            assert identities(old.output) == before
        finally:
            if child.poll() is None:
                child.send_signal(signal.SIGINT)
                try:
                    child.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=5)
            child.stdout.close()
        assert child.returncode == 0


@pytest.mark.parametrize(
    "fault", ["frame", "source-id", "transform", "placement", "empty-sources"]
)
def test_saved_baseline_binding_refuses_corruption(tmp_path, fault):
    old, _ = source_run(tmp_path, worker=True)
    old.close()
    p = max((old.output / "estimates").glob("*.json"))
    v = json.loads(p.read_bytes())
    if fault == "frame":
        v["reference"]["id"] = "other-frame"
    elif fault == "source-id":
        v["source_groups"][0]["id"] = "invented-view"
    elif fault == "transform":
        v["T_quest_vantage"][0][0] = 2
    elif fault == "empty-sources":
        v["source_groups"] = []
    else:
        v["placement_sites"] = {"placement-1": "wrong-site"}
    p.write_text(json.dumps(v))
    with pytest.raises(ValueError):
        destination(tmp_path, old.output)
    assert not (tmp_path / "new").exists()


def test_nonempty_initial_context_snapshot_refuses(tmp_path):
    old, _ = source_run(tmp_path)
    old.close()
    p = old.output / "contexts/000000.json"
    v = json.loads(p.read_bytes())
    v["deck_selection"]["groups"] = {"invented": {}}
    p.write_text(json.dumps(v))
    with pytest.raises(ValueError, match="Archived context selection"):
        destination(tmp_path, old.output)
    assert not (tmp_path / "new").exists()


def test_imported_exclusions_survive_reset_without_reoffering_source(tmp_path):
    from test_deck_edits import edit

    old, _ = source_run(tmp_path)
    old.close()
    s = destination(tmp_path, old.output)
    try:
        begin(s)
        s.context_action(context_action(s, op="import"))
        s.context_action(edit(s, list(s.groups), exclude=True))
        s.start(continuation(s, reference_id="after-exclusion"))
        assert (
            not s.groups
            and s.restore_source is None
            and not s.estimate()["restore_available"]
        )
        s.context_action(context_action(s, op="redundant"))
        assert not s.groups
    finally:
        s.close()
    with pytest.raises(ValueError, match="no complete"):
        load_source(s.output, CONFIG, server.Session, server.vantage)
