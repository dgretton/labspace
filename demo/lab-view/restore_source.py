"""Read-only verification of one previous demo run; no Session, worker or writes."""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from reference_history import import_originals

MIB = 1024 * 1024


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def plain(value):
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [plain(v) for v in value]
    return value


def canonical(value):
    return json.dumps(plain(value), sort_keys=True, allow_nan=False).encode()


class Archive:
    """Bounded files and stable inventories; hashes check bytes, not authorship."""

    def __init__(self, root, budget):
        self.root = Path(root).resolve(strict=True)
        if not self.root.is_dir():
            raise ValueError("Source run is not a directory")
        self.files = {}
        self.inventories = {}
        self.total = 0
        self.budget = budget

    def read(self, name, limit=2 * MIB):
        path = self.root / name
        if (
            path.is_symlink()
            or not path.is_file()
            or path.resolve().parent != (self.root / Path(name).parent).resolve()
        ):
            raise ValueError(f"Missing/nonregular source file: {name}")
        with path.open("rb") as f:
            raw = f.read(limit + 1)
        if len(raw) > limit:
            raise ValueError(f"Source file exceeds byte bound: {name}")
        self.total += len(raw)
        self.budget[0] += len(raw)
        if (
            self.total > 164 * MIB
            or self.budget[0] > 256 * MIB
            or len(self.files) >= 30000
        ):
            raise ValueError("Source archive read budget exhausted")
        self.files[name] = [len(raw), digest(raw)]
        return raw

    def value(self, name, limit=2 * MIB):
        value = json.loads(self.read(name, limit))
        if not isinstance(value, dict):
            raise TypeError(f"Expected source object: {name}")
        canonical(value)  # Refuse nonfinite values, including ignored metadata.
        return value

    def listing(self, name, maximum, *, optional=False):
        directory = self.root / name
        if optional and not directory.exists():
            paths = []
        else:
            if directory.is_symlink() or not directory.is_dir():
                raise ValueError(f"Missing/nonregular source directory: {name}")
            paths = []
            for p in directory.iterdir():
                paths.append(p.name)
                if len(paths) > maximum:
                    raise ValueError(f"Source file count bound: {name}")
        paths.sort()
        self.inventories[name] = paths
        return paths

    def numbered(self, name, maximum, *, optional=False):
        paths = self.listing(name, maximum, optional=optional)
        if paths != [f"{i:06d}.json" for i in range(len(paths))]:
            raise ValueError(f"Missing/unexpected source {name} entry")
        return paths

    def finish(self):
        # A stopped/copied source is expected. Refuse observed concurrent changes;
        # this does not claim an atomic filesystem snapshot after returning.
        for name, expected in self.files.items():
            path = self.root / name
            with path.open("rb") as f:
                raw = f.read(expected[0] + 1)
            if path.is_symlink() or [len(raw), digest(raw)] != expected:
                raise ValueError(f"Source changed during verification: {name}")
        for name, expected in self.inventories.items():
            directory = self.root / name
            actual = (
                sorted(p.name for p in directory.iterdir())
                if directory.exists()
                else []
            )
            if actual != expected:
                raise ValueError(f"Source inventory changed: {name}")
        return digest(canonical(self.files))


def load_source(
    path, config, session_type, vantage, ancestors=(), cache=None, budget=None
):
    """Return a verified selection, never an active session or a numerical pass."""
    try:
        return _load(
            path,
            config,
            session_type,
            vantage,
            ancestors,
            {} if cache is None else cache,
            [0] if budget is None else budget,
        )
    except (KeyError, TypeError, IndexError, AttributeError, OverflowError) as exc:
        raise ValueError(f"Malformed restore source: {exc}") from exc


def _load(path, config, session_type, vantage, ancestors, cache, budget):
    archive = Archive(path, budget)
    root = str(archive.root)
    if root in ancestors or len(ancestors) >= 8:
        raise ValueError("Restore source cycle or eight-run ancestry bound")
    if root in cache:
        return cache[root]
    ancestors = (*ancestors, root)
    source_config = archive.read("resource-config.json")
    with Path(config).open("rb") as f:
        current_config = f.read(2 * MIB + 1)
    if source_config != current_config:
        raise ValueError("Restore source resource config differs from current config")
    configuration = json.loads(source_config)
    config_hash = digest(source_config)
    session = archive.value("session.json", 4096)["session"]
    start = archive.value("start.json", 65536)
    policy_hash = digest(archive.read("hand_fiducial-policy.json"))
    names = archive.numbered("contexts", 128, optional=True)
    contexts = (
        [archive.value(f"contexts/{n}") for n in names]
        if names
        else [dict(start, context_revision=1, next_sequence=0)]
    )
    if sum(archive.files[f"contexts/{n}"][0] for n in names) > 16 * MIB:
        raise ValueError("Source context byte bound")
    if (
        start["session"] != session
        or start["configuration"] != contexts[0]["configuration"]
        or start["owner"] != contexts[0]["owner"]
    ):
        raise ValueError("Source start/context identity differs")
    seen_refs = set()
    last_seq = 0
    for i, c in enumerate(contexts):
        cfg = c["configuration"]
        ref = cfg["reference"]
        seq = c["next_sequence"]
        if (
            c["session"] != session
            or type(c["context_revision"]) is not int
            or c["context_revision"] != i + 1
            or type(seq) is not int
            or seq < last_seq
            or (i == 0 and seq != 0)
            or cfg["resource_sha256"] != config_hash
            or cfg["hand_fiducial_policy_sha256"] != policy_hash
            or cfg.get("site_mode", "declared") not in ("declared", "infer")
            or c.get("reference_policy") not in (None, "joint-originals-v1")
            or ref["type"] != "local-floor"
            or type(ref["generation"]) is not int
            or ref["generation"] != 0
            or not isinstance(ref["id"], str)
            or not ref["id"]
            or ref["id"] in seen_refs
            or not isinstance(c["owner"], str)
            or not c["owner"]
        ):
            raise ValueError("Invalid source context/resource/policy binding")
        seen_refs.add(ref["id"])
        last_seq = seq
    paths = archive.listing("packets", 20000)
    count = len(paths) // 2
    expected = sorted(
        n for i in range(count) for n in (f"{i:06d}.json", f"{i:06d}.receipt.json")
    )
    if paths != expected or last_seq > count:
        raise ValueError("Missing/unexpected source packet or receipt/sequence")
    packets = [[] for _ in contexts]
    records = {}
    raw_total = 0
    ci = 0
    for seq in range(count):
        while ci + 1 < len(contexts) and contexts[ci + 1]["next_sequence"] <= seq:
            ci += 1
        name = f"packets/{seq:06d}.json"
        raw = archive.read(name)
        raw_total += len(raw)
        value = json.loads(raw)
        receipt = archive.value(f"packets/{seq:06d}.receipt.json", 4096)
        rows = value["records"]
        if (
            raw_total > 64 * MIB
            or type(value["seq"]) is not int
            or value["seq"] != seq
            or value["session"] != session
            or value["owner"] != contexts[ci]["owner"]
            or not isinstance(rows, list)
            or not 1 <= len(rows) <= 100
            or not all(isinstance(r, dict) for r in rows)
            or type(receipt.get("seq")) is not int
            or type(receipt.get("records")) is not int
            or receipt
            != {
                "session": session,
                "owner": value["owner"],
                "seq": seq,
                "sha256": digest(raw),
                "records": len(rows),
            }
        ):
            raise ValueError(f"Source packet/receipt/hash/identity mismatch: {name}")
        canonical(value)
        for row in rows:
            if row.get("kind") == "event" or row.get("role") == "arm":
                continue
            if row["id"] in records:
                raise ValueError("Repeated original deck record ID")
            records[row["id"]] = row
        packets[ci].append(rows)
    action_names = archive.numbered("context-actions", 2048, optional=True)
    actions = [archive.value(f"context-actions/{n}") for n in action_names]
    if sum(archive.files[f"context-actions/{n}"][0] for n in action_names) > 16 * MIB:
        raise ValueError("Source action byte bound")
    restores = {}
    operations = set()
    for a in actions:
        cr = a["context_revision"]
        if (
            type(cr) is not int
            or not 1 <= cr <= len(contexts)
            or a["session"] != session
            or a["reference"] != contexts[cr - 1]["configuration"]["reference"]
            or a["operation_id"] in operations
            or a["type"]
            not in (
                "restore-deck",
                "acknowledge-reset",
                "fresh-versus-restored",
                "edit-deck",
            )
        ):
            raise ValueError("Invalid source context action")
        operations.add(a["operation_id"])
        if a["type"] in ("restore-deck", "edit-deck"):
            request = a["request"]
            if (
                any(
                    request.get(k) != a[k]
                    for k in (
                        "session",
                        "reference",
                        "context_revision",
                        "operation_id",
                    )
                )
                or request.get("owner") != contexts[cr - 1]["owner"]
                or request.get("context_action") != a["type"]
                or a.get("projection_version", 1) not in (1, 2, 3)
            ):
                raise ValueError("Source restore action/request binding differs")
            if "retained_noop" in a and (
                a["retained_noop"] is not True
                or a.get("projection_version") != 3
                or "source" in a
                or contexts[cr - 1].get("reference_policy") != "joint-originals-v1"
            ):
                raise ValueError("Invalid retained selection acknowledgement")
            if a["type"] == "edit-deck" or a.get("retained_noop") is True:
                continue
            if cr in restores:
                raise ValueError("Multiple restores in one source context")
            restores[cr] = a
    latest = None
    snapshots = []
    bindings = {}
    placements = {}
    for row in records.values():
        view = row["view_id"] if row["kind"] == "hand" else row["id"]
        key = (row["session"], row["reference"]["id"], view)
        bindings[(*key, row["id"])] = row["clocks"]
        if row.get("placement_id"):
            placements[key] = row["placement_id"]
    placement_options = {k: {v} for k, v in placements.items()}
    for a in actions:
        if a["type"] == "edit-deck" and a["request"].get("edit") == "relabel":
            for gid in a["original_positions"]:
                if a["request"]["target"].startswith("placement-"):
                    placement_options.setdefault(
                        (
                            a["original_positions"][gid]["session"],
                            a["original_positions"][gid]["reference"]["id"],
                            gid,
                        ),
                        set(),
                    ).add(a["request"]["target"])
    for i, c in enumerate(contexts):
        preceding = (
            snapshots[-1]
            if i
            else {"context_revision": 0, "reference": None, "groups": {}, "probes": {}}
        )
        if "deck_selection" in c and any(
            canonical(c["deck_selection"][k]) != canonical(preceding[k])
            for k in ("context_revision", "reference", "groups", "probes")
        ):
            raise ValueError(
                "Archived context selection differs from verified packets/actions"
            )
        cfg = c["configuration"]
        # Reconstruct the admission profile that actually owned this context.
        # Old archives must not gain previously refused raw windows on replay.
        window_limit = c.get("hand_window_limit", 12)
        if type(window_limit) is not int or window_limit not in (12, 128):
            raise ValueError("Invalid source hand window limit")
        joint = c.get("reference_policy") == "joint-originals-v1"
        inherited_groups = deepcopy(preceding["groups"]) if joint else {}
        inherited_probes = deepcopy(preceding["probes"]) if joint else {}
        state = SimpleNamespace(
            id=session,
            config=configuration,
            reference=cfg["reference"],
            assignment_mode=cfg.get("site_mode", "declared"),
            groups=deepcopy(inherited_groups),
            probes=deepcopy(inherited_probes),
            reference_policy=c.get("reference_policy"),
            windows={},
            MAX_HAND_WINDOWS=window_limit,
            solve_error=None,
        )
        state.estimation_rows = lambda rows: [r for r in rows if r.get("role") != "arm"]
        for rows in packets[i]:
            vantage.Session.validate(state, state.estimation_rows(rows))
            vantage.Session.collect_observations(state, rows)
        if state.solve_error:
            raise ValueError(f"Source deck admission refused: {state.solve_error}")
        prior = None
        if i + 1 in restores:
            action = restores[i + 1]
            supplied = action["source"]
            if supplied.get("source_run"):
                external = supplied["source_run"]
                prior = load_source(
                    external["path"],
                    config,
                    session_type,
                    vantage,
                    ancestors,
                    cache,
                    budget,
                )
                if prior["source_run"] != external:
                    raise ValueError("Referenced source run changed")
            else:
                prior = latest
            if prior is None or any(
                canonical(supplied[k]) != canonical(prior[k])
                for k in ("context_revision", "reference", "groups", "probes")
            ):
                raise ValueError(
                    "Restored source selection does not match verified history"
                )
            if prior["site_mode"] != state.assignment_mode:
                raise ValueError("Source restore changes declared/infer site meaning")
            if action.get("projection_version") == 3:
                state.groups, state.probes = import_originals(
                    state.groups, state.probes, prior
                )
                for g in state.groups.values():
                    key = (g["session"], g["reference"]["id"], g["id"])
                    for rid, clock in zip(g["record_ids"], g["clocks"], strict=True):
                        bindings[(*key, rid)] = clock
                    if g.get("placement_id"):
                        placements[key] = g["placement_id"]
                        placement_options.setdefault(key, set()).add(g["placement_id"])
                for p in state.probes.values():
                    bindings[(p["session"], p["reference"]["id"], p["id"], p["id"])] = (
                        p["clocks"]
                    )
            else:
                for g in prior["groups"].values():
                    key = (state.id, state.reference["id"], g["id"])
                    for rid, clock in zip(g["record_ids"], g["clocks"], strict=True):
                        bindings[(*key, rid)] = clock
                    if g.get("placement_id"):
                        placements[key] = g["placement_id"]
                        placement_options.setdefault(key, set()).add(g["placement_id"])
                for p in prior["probes"].values():
                    bindings[(state.id, state.reference["id"], p["id"], p["id"])] = p[
                        "clocks"
                    ]
                unit = "placement_id" if state.assignment_mode == "infer" else "site"
                fresh_units = {g.get(unit) for g in state.groups.values()}
                for key, old in prior["groups"].items():
                    if old.get(unit) not in fresh_units:
                        if key in state.groups:
                            raise ValueError("Restored/fresh view ID conflict")
                        state.groups[key] = session_type.project_restored(
                            state, old, supplied, action["operation_id"]
                        )
                for key, old in prior["probes"].items():
                    if key not in state.probes:
                        state.probes[key] = session_type.project_restored(
                            state, old, supplied, action["operation_id"]
                        )
                if action.get("projection_version", 1) == 1:
                    # 157's within-run audit predates cross-run session provenance.
                    for value in [*state.groups.values(), *state.probes.values()]:
                        continuity = value.get("frame_continuity")
                        if (
                            continuity
                            and continuity["operation_id"] == action["operation_id"]
                        ):
                            for key in (
                                "source_session",
                                "original_session",
                                "source_run",
                            ):
                                continuity.pop(key, None)
        edits = [
            a
            for a in actions
            if a["context_revision"] == i + 1 and a["type"] == "edit-deck"
        ]
        if edits:
            _replay_position_edits(
                state,
                packets[i],
                c["next_sequence"],
                [a for a in actions if a["context_revision"] == i + 1],
                prior,
                session_type,
                vantage,
                inherited=(inherited_groups, inherited_probes),
            )
        snapshot = plain(
            {
                "context_revision": i + 1,
                "session": session,
                "reference": state.reference,
                "site_mode": state.assignment_mode,
                "groups": state.groups,
                "probes": state.probes,
                "last_alignment": None,
            }
        )
        snapshots.append(snapshot)
        if state.groups or state.probes or edits:
            latest = snapshot
    if latest is None or not (latest["groups"] or latest["probes"]):
        raise ValueError(
            "Source run has no complete deck windows or probe observations"
        )
    # Saved fits are historical calculations. Validate their frame/resource and
    # source coverage; do not run a solver or pretend receipts authenticate a fit.
    estimates = archive.listing("estimates", 10000)
    estimate_total = 0
    previous_revision = -1
    for name in estimates:
        if len(name) != 11 or not name[:6].isdigit() or name[6:] != ".json":
            raise ValueError("Unexpected source estimate filename")
        result = archive.value(f"estimates/{name}")
        estimate_total += archive.files[f"estimates/{name}"][0]
        revision = result["input_revision"]
        if (
            estimate_total > 64 * MIB
            or type(revision) is not int
            or revision != int(name[:6])
            or revision <= previous_revision
            or result["resource_sha256"] != config_hash
            or result["session"] != session
            or result["reference"]
            not in [c["configuration"]["reference"] for c in contexts]
        ):
            raise ValueError("Invalid saved estimate identity/resource/frame")
        previous_revision = revision
        T = np.asarray(result["T_quest_vantage"], dtype=float)
        if (
            T.shape != (4, 4)
            or not np.isfinite(T).all()
            or not np.allclose(T[3], [0, 0, 0, 1])
            or not np.allclose(T[:3, :3].T @ T[:3, :3], np.eye(3), atol=1e-6)
            or not np.isclose(np.linalg.det(T[:3, :3]), 1)
        ):
            raise ValueError("Invalid saved estimate transform")
        # Each fitted source must exist in this exact frame's verified raw or
        # explicitly restored history, including windows later superseded.
        if not isinstance(result["source_groups"], list) or not result["source_groups"]:
            raise ValueError("Saved estimate has no fitted source groups")
        fitted_placements = {}
        fitted_windows = {g["id"]: g for g in result.get("hand_windows", [])}
        for group in result["source_groups"]:
            key = (
                group.get("session", result["session"]),
                group.get("reference", result["reference"])["id"],
                group["id"],
            )
            if not group["record_ids"] or group["site"] not in (
                *configuration["sites"],
                "probe",
            ):
                raise ValueError("Invalid saved estimate source group/site")
            for rid, clock in zip(group["record_ids"], group["clocks"], strict=True):
                if bindings.get((*key, rid)) != clock:
                    raise ValueError("Saved estimate source/clock coverage differs")
            if key in placements:
                placement = fitted_windows.get(group["id"], {}).get(
                    "placement_id", placements[key]
                )
                if placement not in placement_options[key]:
                    raise ValueError(
                        "Saved estimate placement has no original/edit binding"
                    )
                if key[:2] == (result["session"], result["reference"]["id"]):
                    fitted_placements[placement] = group["site"]
        if result.get("placement_sites", fitted_placements) != fitted_placements:
            raise ValueError("Saved estimate placement/site binding differs")
        if result["reference"] == latest["reference"]:
            if any(
                a["type"] == "edit-deck" and a["reference"] == latest["reference"]
                for a in actions
            ):
                current = {g["id"]: g["record_ids"] for g in latest["groups"].values()}
                fitted = {
                    g["id"]: g["record_ids"]
                    for g in result["source_groups"]
                    if g["site"] != "probe"
                }
                if current != fitted or any(
                    fitted_windows.get(k, {}).get("interpretation")
                    != g.get("interpretation")
                    or fitted_windows.get(k, {}).get("placement_id")
                    != g.get("placement_id")
                    or (
                        latest["site_mode"] == "declared"
                        and fitted_windows.get(k, {}).get("site") != g["site"]
                    )
                    for k, g in latest["groups"].items()
                ):
                    continue  # Never reuse a fit of an older interpretation.
            result.setdefault("placement_sites", fitted_placements)
            latest["last_alignment"] = result
    latest["source_run"] = {
        "path": root,
        "session": session,
        "verified_files": len(archive.files),
        "verified_sha256": archive.finish(),
        "selection_sha256": digest(canonical(latest)),
    }
    if len(canonical(latest)) > 1024 * 1024:
        raise ValueError("Verified source selection exceeds 1 MiB")
    cache[root] = latest
    return latest


def _replay_position_edits(
    state,
    packets,
    start_sequence,
    actions,
    prior,
    session_type,
    vantage,
    inherited=({}, {}),
):
    """Replay ordered edits at their exact raw receipt boundary; never solve/write."""
    from copy import deepcopy

    from deck_edits import replay_edit

    state.groups, state.windows, state.probes = (
        deepcopy(inherited[0]),
        {},
        deepcopy(inherited[1]),
    )
    overrides = {}
    relevant = [
        a
        for a in actions
        if a["type"] in ("restore-deck", "edit-deck") and not a.get("retained_noop")
    ]
    seqs = [a.get("next_sequence") for a in relevant]
    if any(
        type(n) is not int or not start_sequence <= n <= start_sequence + len(packets)
        for n in seqs
    ) or seqs != sorted(seqs):
        raise ValueError("Invalid edit receipt boundary/order")

    def consume(rows):
        old = deepcopy(state.groups)
        vantage.Session.collect_observations(state, rows)
        for key, (ids, group) in overrides.items():
            if key in state.groups and state.groups[key]["record_ids"] != ids:
                raise ValueError("Edited source changed in archive")
            if group is None:
                state.groups.pop(key, None)
            elif key in state.groups:
                state.groups[key] = deepcopy(group)
        if getattr(state, "reference_policy", None) == "joint-originals-v1":
            return
        for key, group in list(state.groups.items()):
            if "frame_continuity" in group or (
                key in old and group["record_ids"] == old[key]["record_ids"]
            ):
                continue
            unit = "site" if state.assignment_mode == "declared" else "placement_id"
            for k, g in list(state.groups.items()):
                if "frame_continuity" in g and g.get(unit) == group.get(unit):
                    del state.groups[k]

    cursor = 0
    for action in relevant:
        target = action["next_sequence"] - start_sequence
        while cursor < target:
            consume(packets[cursor])
            cursor += 1
        if action["type"] == "edit-deck":
            updated = replay_edit(
                state.groups, action, state.config["sites"], state.assignment_mode
            )
            for key, g in action["original_positions"].items():
                overrides[key] = (g["record_ids"], deepcopy(updated.get(key)))
            state.groups = updated
        else:
            if prior is None:
                raise ValueError("Missing restored source for edit replay")
            if action.get("projection_version") == 3:
                state.groups, state.probes = import_originals(
                    state.groups, state.probes, prior
                )
                continue
            unit = "site" if state.assignment_mode == "declared" else "placement_id"
            fresh_units = {g.get(unit) for g in state.groups.values()}
            for key, group in prior["groups"].items():
                if group.get(unit) not in fresh_units:
                    state.groups[key] = session_type.project_restored(
                        state, group, action["source"], action["operation_id"]
                    )
            for key, p in prior["probes"].items():
                if key not in state.probes:
                    state.probes[key] = session_type.project_restored(
                        state, p, action["source"], action["operation_id"]
                    )
    for rows in packets[cursor:]:
        consume(rows)
