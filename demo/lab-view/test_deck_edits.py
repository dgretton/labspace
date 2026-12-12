"""Actual receipt/worker and read-only restore of attributed position edits."""

import json
import threading
from copy import deepcopy

import numpy as np
import pytest
from restore_source import load_source
from test_lab_view_server import (
    context_action,
    continuation,
    current_packet,
    deck_rows,
    server,
    setup,
    wait_result,
)
from test_restore_source import CONFIG, begin, destination, identities


def edit(s, ids, target=None, *, exclude=False, op="edit-170"):
    return {
        **context_action(s, "edit-deck", op),
        "edit": "exclude" if exclude else "relabel",
        "target": target,
        "position_ids": ids,
        "position_basis": s.estimate()["position_basis"],
    }


def test_actual_relabel_corrects_solve_originals_and_new_run_restore(tmp_path):
    s, arm, _ = setup(tmp_path)
    sites = list(s.config["sites"])
    try:
        for i, site in enumerate(sites):
            rows = deck_rows(s, arm, tag=f"position-{i}", site=site)
            if i == 1:
                for row in rows:
                    row["site_id"] = sites[0]
            s.ingest(current_packet(s, rows))
        raw = identities(s.output / "packets")
        s.thread = threading.Thread(target=s.work)
        s.thread.start()
        before = wait_result(s)
        request = edit(s, ["position-1"], sites[1])
        receipt = s.context_action(request)
        assert s.context_action(request) == receipt
        assert "original_positions" not in receipt
        after = wait_result(s)
        np.testing.assert_allclose(
            np.asarray(after["T_quest_vantage"])[:3, 3], [0.25, 0.8, -0.7], atol=2e-5
        )
        assert after["rms_m"] < before["rms_m"]
        assert s.groups["position-1"]["interpretation"]["original_label"] == sites[0]
        assert identities(s.output / "packets") == raw
        s.context_action(edit(s, ["position-0"], exclude=True, op="exclude-170"))
        assert "position-0" not in s.groups
        wait_result(s)
    finally:
        s.close()
    snapshot = load_source(s.output, CONFIG, server.Session, server.vantage)
    assert set(snapshot["groups"]) == {"position-1", "position-2"}
    assert snapshot["groups"]["position-1"]["site"] == sites[1]
    assert identities(s.output / "packets") == raw
    d = destination(tmp_path / "destination", s.output)
    try:
        begin(d)
        d.context_action(context_action(d, op="import-edited"))
        assert (
            set(d.groups) == {"position-1", "position-2"}
            and d.groups["position-1"]["site"] == sites[1]
        )
    finally:
        d.close()


def test_exact_basis_owner_budget_and_changed_id_refuse_before_selection(tmp_path):
    s, arm, _ = setup(tmp_path)
    sites = list(s.config["sites"])
    try:
        s.ingest(current_packet(s, deck_rows(s, arm, tag="a", site=sites[0])))
        request = edit(s, ["a"], sites[1])
        before = deepcopy(s.groups)
        for bad in [
            {**request, "owner": "old"},
            {**request, "position_basis": "old"},
            {**request, "position_ids": ["missing"]},
            {**request, "position_ids": ["a", "a"]},
            {**request, "target": "unknown"},
        ]:
            with pytest.raises(ValueError):
                s.context_action(bad)
            assert (
                s.estimate()["position_basis"] == request["position_basis"]
                and not s.context_actions
            )
        s.action_bytes = 16 * 1024 * 1024
        with pytest.raises(ValueError, match="budget"):
            s.context_action(request)
        assert s.groups["a"]["site"] == before["a"]["site"]
        s.action_bytes = 0
        s.context_action(request)
        with pytest.raises(ValueError, match="reuse"):
            s.context_action({**request, "target": sites[2]})
        # Later packets cannot silently reinstate an excluded original.
        s.context_action(edit(s, ["a"], exclude=True, op="exclude"))
        s.ingest(current_packet(s, [{"kind": "event", "type": "no-measurement"}]))
        assert not s.groups
    finally:
        s.close()


def test_infer_reassigns_placement_and_context_continuation_retains_selection(tmp_path):
    s, arm, _ = setup(tmp_path)
    sites = list(s.config["sites"])
    try:
        s.start(
            {
                **continuation(s),
                "configuration": {
                    **continuation(s)["configuration"],
                    "site_mode": "infer",
                },
            }
        )
        s.ingest(current_packet(s, deck_rows(s, arm, tag="a", site=sites[0])))
        s.context_action(edit(s, ["a"], "placement-2"))
        assert (
            s.groups["a"]["placement_id"] == "placement-2"
            and s.groups["a"]["site"] == sites[0]
        )
        s.start(continuation(s, reference_id="third-frame"))
        s.context_action(context_action(s, op="continue-edited"))
        assert s.groups["a"]["placement_id"] == "placement-2"
    finally:
        s.close()
    snap = load_source(s.output, CONFIG, server.Session, server.vantage)
    assert snap["groups"]["a"]["placement_id"] == "placement-2"


def test_edit_audit_tamper_and_sequence_boundary_refuse(tmp_path):
    s, arm, _ = setup(tmp_path)
    sites = list(s.config["sites"])
    try:
        s.ingest(current_packet(s, deck_rows(s, arm, tag="a", site=sites[0])))
        s.context_action(edit(s, ["a"], sites[1]))
        # New observations after the edit survive chronological reconstruction.
        s.ingest(current_packet(s, deck_rows(s, arm, tag="b", site=sites[2])))
    finally:
        s.close()
    snap = load_source(s.output, CONFIG, server.Session, server.vantage)
    assert set(snap["groups"]) == {"a", "b"}
    p = s.output / "context-actions/000000.json"
    original = p.read_text()
    value = json.loads(original)
    value["original_positions"]["a"]["mean"][0][0] += 0.1
    p.write_text(json.dumps(value))
    with pytest.raises(ValueError):
        load_source(s.output, CONFIG, server.Session, server.vantage)
    value = json.loads(original)
    value["next_sequence"] = 0
    p.write_text(json.dumps(value))
    with pytest.raises(ValueError):
        load_source(s.output, CONFIG, server.Session, server.vantage)


def test_exclude_all_does_not_resurrect_older_nonempty_context(tmp_path):
    s, arm, _ = setup(tmp_path)
    try:
        s.ingest(
            current_packet(
                s, deck_rows(s, arm, tag="a", site=next(iter(s.config["sites"])))
            )
        )
        s.start(continuation(s))
        s.context_action(context_action(s, op="restore-before-exclude"))
        s.context_action(edit(s, ["a"], exclude=True))
        s.start(continuation(s, reference_id="third"))
        s.context_action(context_action(s, op="restore-empty"))
        assert not s.groups
    finally:
        s.close()
    with pytest.raises(ValueError, match="no complete"):
        load_source(s.output, CONFIG, server.Session, server.vantage)


def test_real_http_edit_acknowledgement_and_current_display_without_solve(tmp_path):
    import urllib.error
    import urllib.request
    from http.server import ThreadingHTTPServer

    s, arm, _ = setup(tmp_path)
    sites = list(s.config["sites"])
    http = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    http.state = s
    thread = threading.Thread(target=http.serve_forever)
    thread.start()
    origin = f"http://127.0.0.1:{http.server_port}"

    def call(path, value=None):
        request = urllib.request.Request(
            origin + path,
            data=None if value is None else json.dumps(value).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request) as response:
            return json.loads(response.read())

    try:
        s.ingest(current_packet(s, deck_rows(s, arm, tag="a", site=sites[0])))
        before = call("/estimate")
        assert before["result"] is None and before["positions"][0]["site"] == sites[0]
        request = edit(s, ["a"], sites[1])
        receipt = call("/context-action", request)
        assert call("/context-action", request) == receipt
        after = call("/estimate")
        assert after["positions"][0]["site"] == sites[1] and after["result"] is None
        assert before["position_basis"] != after["position_basis"] and after[
            "curated_position_ids"
        ] == ["a"]
        with pytest.raises(urllib.error.HTTPError):
            call("/context-action", {**request, "operation_id": "stale"})
        (tmp_path / "http-replies.json").write_text(
            json.dumps({"before": before, "receipt": receipt, "after": after})
        )
    finally:
        http.shutdown()
        thread.join()
        http.server_close()
        s.close()


def test_solve_archive_retains_input_selection_during_concurrent_edit(
    tmp_path, monkeypatch
):
    """Real solve, with a selection change before the first result is archived."""
    s, arm, _ = setup(tmp_path)
    computed, release = threading.Event(), threading.Event()
    original = server.vantage.solve
    count = 0

    def delayed(*args, **kwargs):
        nonlocal count
        result = original(*args, **kwargs)
        count += 1
        if count == 1:
            computed.set()
            assert release.wait(10)
        return result

    monkeypatch.setattr(server.vantage, "solve", delayed)
    try:
        sites = list(s.config["sites"])
        for i, site in enumerate(sites):
            s.ingest(
                current_packet(s, deck_rows(s, arm, tag=f"metadata-{i}", site=site))
            )
        before_revision = s.revision
        s.thread = threading.Thread(target=s.work)
        s.thread.start()
        assert computed.wait(15)
        request = edit(s, ["metadata-1"], sites[0], op="during-solve")
        s.context_action(request)
        release.set()
        after = wait_result(s)
        before = json.loads(
            (s.output / "estimates" / f"{before_revision:06d}.json").read_text()
        )
        assert before["context_revision"] == after["context_revision"] == 1
        assert before["context_action_ids"] == []
        assert after["context_action_ids"] == ["during-solve"]
        assert (
            next(g for g in before["hand_windows"] if g["id"] == "metadata-1")["site"]
            == sites[1]
        )
        assert (
            next(g for g in after["hand_windows"] if g["id"] == "metadata-1")["site"]
            == sites[0]
        )
    finally:
        release.set()
        s.close()
