"""Shared deck/arm XR page; exact raw archive and Vantage estimator, no motion path."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import sys
import time
from copy import deepcopy
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np

WEB = Path(__file__).resolve().parent
ROOT = WEB.parents[1]
VANTAGE = ROOT / "vantage"
ARM = WEB.parent / "arm-view"
sys.path.insert(0, str(VANTAGE))
sys.path.insert(0, str(WEB))
sys.path.insert(0, str(ROOT))
from deck_edits import apply_edit, basis

from lab_geometry.dock import declared_dock

spec = importlib.util.spec_from_file_location("vantage_server", VANTAGE / "server.py")
vantage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vantage)


class Session(vantage.Session):
    MAX_HAND_WINDOWS = 128  # Rolling deck collection; standalone Vantage remains 12.
    MAX_DURATION = 43200  # New combined page only; original viewers keep their limits.
    MAX_PREPARE = 43200  # Dana: a fresh run must still be startable whenever she returns to the headset.

    def __init__(
        self,
        *args,
        restore_from=None,
        dock_carrier_position=23,
        dock_nest=4,
        dock_seat_offset_m=(0, 0, 0),
        **kwargs,
    ):
        # Verification precedes output creation and worker startup. The source is
        # never opened as a writable Session or as a command history.
        from restore_source import load_source

        dock = declared_dock(
            carrier_position=dock_carrier_position,
            nest=dock_nest,
            seat_offset_m=dock_seat_offset_m,
            config=kwargs["config"],
        )
        source = (
            load_source(restore_from, kwargs["config"], Session, vantage)
            if restore_from is not None
            else None
        )
        super().__init__(*args, **kwargs)
        model = json.loads((ARM / "hand_fiducial-policy.json").read_bytes())
        model["arm_policy"] = json.loads((WEB / "arm-policy.json").read_bytes())
        raw = vantage.base.encoded(model)
        self.contexts = []
        self.context_bytes = 0
        self.command_unresolved = None
        self.historical_alignment = None
        self.restore_source = source
        self.reference_notice = (
            {"wallclock_ns": time.time_ns(), "source_run": source["source_run"]}
            if source
            else None
        )
        self.restore_receipt = None
        self.restore_baseline = None
        self.restore_revision = None
        self.fresh_comparisons = {}
        self.position_edits = {}
        self.context_actions = {}
        self.action_bytes = 0
        (self.output / "contexts").mkdir()
        (self.output / "context-actions").mkdir()
        self.models = {
            "hand_fiducial": json.loads(raw),
            "hand_fiducial_sha256": hashlib.sha256(raw).hexdigest(),
            "dock": dock,
        }
        try:
            (self.output / "hand_fiducial-policy.json").write_bytes(raw)
            (self.output / "dock-display.json").write_bytes(vantage.base.encoded(dock))
        except BaseException:
            self.close()
            raise

    def info(self):
        with self.lock:
            return {
                **super().info(),
                "owner": self.owner,
                "command_unresolved": self.command_unresolved,
                "context_revision": len(self.contexts),
                "next_sequence": len(self.receipts),
                "next_event_sequence": len(self.event_receipts),
                "reference_notice": deepcopy(self.reference_notice),
                "restore_site_mode": self.restore_source.get("site_mode")
                if self.restore_source
                else None,
            }

    def start(self, value):
        # Explicit page takeover / reference transition. Compare the last owner
        # and context revision under the same lock used by ingestion. No motion
        # requests are recovered, queued or replayed by this operation.
        with self.lock:
            self.expire()
            c = value.get("configuration") or {}
            r = c.get("reference")
            owner = value.get("owner")
            if (
                value.get("session") != self.id
                or self.reason
                or not isinstance(owner, str)
                or not 1 <= len(owner) <= 100
                or len(vantage.base.encoded(c)) > 65536
                or c.get("hand_fiducial_policy_sha256")
                != self.models["hand_fiducial_sha256"]
                or c.get("resource_sha256") != self.config_hash
                or not isinstance(r, dict)
                or r.get("type") != "local-floor"
                or not isinstance(r.get("id"), str)
                or not 1 <= len(r["id"]) <= 100
                or type(r.get("generation")) is not int
                or r["generation"] != 0
                or c.get("site_mode", "declared") not in ("declared", "infer")
            ):
                raise ValueError(
                    "Invalid active run/resource/policy/fresh reference binding"
                )
            if self.restore_source and c.get(
                "site_mode", "declared"
            ) != self.restore_source.get("site_mode", self.assignment_mode):
                raise ValueError("Use the source run's declared/infer site mode")
            if (
                self.contexts
                and owner == self.owner
                and c == self.contexts[-1]["configuration"]
            ):
                return deepcopy(self.contexts[-1])
            if self.owner and (
                value.get("previous_owner") != self.owner
                or type(value.get("previous_context_revision")) is not int
                or value["previous_context_revision"] != len(self.contexts)
            ):
                raise ValueError("Explicit current owner/context continuation required")
            if len(self.contexts) >= 128 or any(
                x["configuration"]["reference"]["id"] == r["id"] for x in self.contexts
            ):
                raise ValueError("Context budget or reused reference")
            receipt = {
                "session": self.id,
                "owner": owner,
                "configuration": deepcopy(c),
                "context_revision": len(self.contexts) + 1,
                "hand_window_limit": self.MAX_HAND_WINDOWS,
                "next_sequence": len(self.receipts),
                "next_event_sequence": len(self.event_receipts),
                "duration_s": self.duration,
                "remaining_s": max(0, self.deadline - self.clock())
                if self.deadline is not None
                else self.duration,
                "wallclock_ns": time.time_ns(),
                "previous_owner": self.owner,
                "previous_reference": deepcopy(self.reference),
                "command_unresolved": self.command_unresolved,
            }
            archived = {
                **receipt,
                "historical_alignment": self.result,
                "historical_assignment": self.assignment,
                "historical_view_ids": list(self.groups),
                "historical_probe_ids": [x["id"] for x in self.probes.values()],
                # Selected derived observations retain their original source IDs,
                # clocks and frame provenance. Raw receipt packets never change.
                "deck_selection": self.deck_snapshot(),
            }
            raw = vantage.base.encoded(archived)
            if (
                len(raw) > 2 * 1024 * 1024
                or self.context_bytes + len(raw) > 16 * 1024 * 1024
            ):
                raise ValueError("Context archive byte budget exhausted")
            (self.output / "contexts" / f"{len(self.contexts):06d}.json").write_bytes(
                raw
            )
            if self.owner is None:
                super().start(value)
            self.owner = owner
            self.reference = deepcopy(r)
            self.assignment_mode = c.get("site_mode", "declared")
            self.contexts.append(receipt)
            self.context_bytes += len(raw)
            if self.groups or self.probes or self.position_edits:
                self.restore_source = archived["deck_selection"]
            self.reference_notice = (
                {
                    "wallclock_ns": receipt["wallclock_ns"],
                    "previous_reference": receipt["previous_reference"],
                    "reference": deepcopy(r),
                    "context_revision": len(self.contexts),
                }
                if receipt["previous_reference"] is not None
                else deepcopy(self.reference_notice)
            )
            self.restore_receipt = self.restore_baseline = None
            self.restore_revision = None
            self.fresh_comparisons = {}
            receipt["reference_notice"] = deepcopy(self.reference_notice)
            self.position_edits.clear()
            self.groups.clear()
            self.windows.clear()
            self.probes.clear()
            if self.result is not None:
                self.historical_alignment = {
                    key: deepcopy(self.result[key])
                    for key in ("reference", "solver_status", "rms_m", "input_revision")
                    if key in self.result
                }
            self.result = self.assignment = self.solve_error = None
            self.revision += 1  # Old in-flight solver results cannot publish here.
            return deepcopy(receipt)

    def deck_snapshot(self):
        def plain(value):
            if isinstance(value, np.ndarray):
                return value.tolist()
            if isinstance(value, dict):
                return {k: plain(v) for k, v in value.items()}
            if isinstance(value, (list, tuple)):
                return [plain(v) for v in value]
            return value

        return plain(
            {
                "context_revision": len(self.contexts),
                "reference": deepcopy(self.reference),
                "site_mode": self.assignment_mode,
                "session": self.id,
                "groups": deepcopy(self.groups),
                "probes": deepcopy(self.probes),
                "last_alignment": deepcopy(self.result),
            }
        )

    def save_context_action(self, event):
        if event["operation_id"] in self.context_actions:
            raise ValueError("Context action ID already recorded")
        raw = vantage.base.encoded(event)
        if (
            len(self.context_actions) >= 2048
            or len(raw) > 2 * 1024 * 1024
            or self.action_bytes + len(raw) > 16 * 1024 * 1024
        ):
            raise ValueError("Context action archive budget exhausted")
        path = self.output / "context-actions" / f"{len(self.context_actions):06d}.json"
        path.write_bytes(raw)
        self.action_bytes += len(raw)
        self.context_actions[event["operation_id"]] = deepcopy(event)
        return deepcopy(event)

    def context_action(self, value):
        with self.lock:
            event = self._context_action(value)
            # The complete source selection stays in the bounded server archive.
            # Browser acknowledgement events need only this attributed receipt.
            return {
                k: deepcopy(v)
                for k, v in event.items()
                if k not in ("source", "request", "original_positions")
            }

    def _context_action(self, value):
        self.expire()
        if not isinstance(value, dict):
            raise ValueError("Context action must be an object")  # noqa: TRY004
        action, op = value.get("context_action"), value.get("operation_id")
        operator = value.get("operator_label", "unnamed local operator")
        if (
            self.reason
            or self.owner is None
            or value.get("session") != self.id
            or value.get("owner") != self.owner
            or type(value.get("context_revision")) is not int
            or value.get("context_revision") != len(self.contexts)
            or value.get("reference") != self.reference
            or action not in ("restore-deck", "acknowledge-reset", "edit-deck")
            or not isinstance(op, str)
            or not 1 <= len(op) <= 100
            or not isinstance(operator, str)
            or not 1 <= len(operator) <= 100
        ):
            raise ValueError("Explicit current owner/context action required")
        request = deepcopy(value)
        if op in self.context_actions:
            old = self.context_actions[op]
            if old.get("request") != request:
                raise ValueError("Changed context action ID reuse")
            return deepcopy(old)
        if action == "restore-deck" and self.restore_receipt:
            return deepcopy(self.restore_receipt)
        if action == "acknowledge-reset" and self.reference_notice is None:
            return {
                "session": self.id,
                "context_revision": len(self.contexts),
                "acknowledged": True,
            }
        if action == "restore-deck" and self.command_unresolved:
            raise ValueError("Move/Skip unresolved; restore is withheld")
        event = {
            "type": action,
            "next_sequence": len(self.receipts),
            "operation_id": op,
            "request": request,
            "session": self.id,
            "context_revision": len(self.contexts),
            "reference": deepcopy(self.reference),
            "wallclock_ns": time.time_ns(),
            "actor": {
                "page_owner": self.owner,
                "kind": "local operator",
                "label": operator,
                "authenticated_person": False,
            },
        }
        if action == "edit-deck":
            groups, originals = apply_edit(
                self.groups, request, self.config["sites"], self.assignment_mode
            )
            event.update(
                original_positions=originals,
                selected_basis=basis(groups),
                scope="deck interpretation only; original rows retained",
            )
            receipt = self.save_context_action(
                event
            )  # Commit audit before changing selection.
            for key in originals:
                self.position_edits[key] = {
                    "record_ids": originals[key]["record_ids"],
                    "group": deepcopy(groups.get(key)),
                }
            self.groups = groups
            self.result = self.assignment = self.solve_error = None
            self.revision += 1
            self.changed.set()
            return receipt
        groups, probes = deepcopy(self.groups), deepcopy(self.probes)
        if action == "restore-deck":
            source = self.restore_source
            if source is None:
                raise ValueError("No previous deck measurements to restore")
            event.update(
                reason="operator asserted continuity after reset",
                assumption="identity transform between references; not measured",
                scope="deck only; arm windows retain original command/frame binding",
                projection_version=2,
                source=deepcopy(source),
            )
            unit = "placement_id" if self.assignment_mode == "infer" else "site"
            fresh_units = {g.get(unit) for g in groups.values()}
            for name, old in source["groups"].items():
                if old.get(unit) in fresh_units:
                    continue  # A fresh current-context window already supersedes this unit.
                if name in groups:
                    raise ValueError("Restored/fresh position ID conflict")
                groups[name] = self.project_restored(old, source, op)
                groups[name]["mean"] = np.asarray(groups[name]["mean"])
            for name, old in source["probes"].items():
                if name not in probes:
                    probes[name] = self.project_restored(old, source, op)
                    for k in ("local", "observed", "tip_loading"):
                        probes[name][k] = np.asarray(probes[name][k])
            event["selected_group_ids"] = list(groups)
            event["selected_probe_ids"] = [p["id"] for p in probes.values()]
        receipt = self.save_context_action(
            event
        )  # Audit precedes the active selection.
        self.reference_notice = None
        if action == "restore-deck":
            self.restore_receipt = receipt
            self.groups, self.probes = groups, probes
            self.restore_baseline = deepcopy(source.get("last_alignment"))
            if self.restore_baseline:
                self.restore_baseline["frame_continuity"] = self.result_metadata(
                    [
                        self.project_restored(g, source, op)
                        for g in source["groups"].values()
                    ],
                    [
                        self.project_restored(p, source, op)
                        for p in source["probes"].values()
                    ],
                )["frame_continuity"]
            self.result = self.assignment = self.solve_error = None
            self.revision += 1
            self.restore_revision = self.revision
            self.changed.set()
        return receipt

    def project_restored(self, old, source, operation_id):
        projected = deepcopy(old)
        projected["session"] = self.id
        projected["reference"] = deepcopy(self.reference)
        projected["frame_continuity"] = {
            "operation_id": operation_id,
            "source_context_revision": source["context_revision"],
            "source_reference": deepcopy(source["reference"]),
            "source_session": old["session"],
            "original_session": old.get("frame_continuity", {}).get(
                "original_session", old["session"]
            ),
            "source_run": deepcopy(
                source.get("source_run")
                or old.get("frame_continuity", {}).get("source_run")
            ),
            "original_reference": deepcopy(
                old.get("frame_continuity", {}).get(
                    "original_reference", old["reference"]
                )
            ),
            "prior_operation_id": old.get("frame_continuity", {}).get("operation_id"),
        }
        return projected

    def result_metadata(self, groups, probes):
        restored = [
            {"id": g["id"], **deepcopy(g["frame_continuity"])}
            for g in [*groups, *probes]
            if "frame_continuity" in g
        ]
        metadata = (
            {
                "frame_continuity": {
                    "label": "restored from previous run / pre-reset frame (assumed same)"
                    if any(g.get("source_run") for g in restored)
                    else "restored from pre-reset frame (assumed same)",
                    "sources": restored,
                    "uncertainty": "Frame continuity is operator asserted, not measured or represented by the conditional covariance",
                }
            }
            if restored
            else {}
        )
        metadata["placement_sites"] = {
            g["placement_id"]: g["site"] for g in groups if g.get("placement_id")
        }
        # Capture from this solve's immutable group snapshot, never from the live
        # collector after it has advanced. These are exactly the 25 window means
        # consumed by the model, in their observed reference (no display drift).
        metadata["hand_windows"] = [
            {
                "id": g["id"],
                "site": g["site"],
                "placement_id": g.get("placement_id"),
                "points_m": np.asarray(g["mean"]).tolist(),
                "record_count": len(g["record_ids"]),
                "restored": "frame_continuity" in g,
                "interpretation": deepcopy(g.get("interpretation")),
            }
            for g in groups
        ]
        return metadata

    def result_context(self):
        return {
            "context_revision": len(self.contexts),
            "context_action_ids": [
                op
                for op, action in self.context_actions.items()
                if action["context_revision"] == len(self.contexts)
            ],
        }

    def estimate(self):
        with self.lock:
            return {
                **super().estimate(),
                "historical_alignment": deepcopy(self.historical_alignment),
                "context_count": len(self.contexts),
                "position_basis": basis(self.groups),
                "positions": self.result_metadata(list(self.groups.values()), [])[
                    "hand_windows"
                ],
                "curated_position_ids": list(self.position_edits),
                "reference_notice": deepcopy(self.reference_notice),
                "restore_available": self.restore_source is not None
                and self.restore_receipt is None,
                "restore_receipt": deepcopy(
                    self.restore_receipt
                    and {
                        k: self.restore_receipt[k]
                        for k in ("operation_id", "context_revision", "scope")
                    }
                ),
                "fresh_comparisons": deepcopy(list(self.fresh_comparisons.values())),
                "comparison_status": (
                    "First complete fresh position versus the frozen last pre-reset alignment (no refit)"
                    if self.restore_baseline
                    else "No calculated restored baseline available yet; fresh fit is not a comparison"
                )
                if self.restore_receipt
                else None,
            }

    def ingest(self, raw):
        with self.lock:
            value = json.loads(raw)
            if (
                self.restore_baseline is None
                and self.result
                and self.result.get("frame_continuity")
                and self.result.get("input_revision") == self.restore_revision
            ):
                self.restore_baseline = deepcopy(self.result)
            old_groups = deepcopy(self.groups)
            old_count = len(self.receipts)
            receipt = super().ingest(raw)
            for key, edit in self.position_edits.items():
                group = self.groups.get(key)
                if group is not None and group["record_ids"] != edit["record_ids"]:
                    self.stop("Edited position sources changed; raw retained")
                    raise ValueError("Edited position source identity changed")
                if edit["group"] is None:
                    self.groups.pop(key, None)
                elif group is not None:
                    self.groups[key] = deepcopy(edit["group"])
            if len(self.receipts) != old_count:
                # A new full window replaces restored windows for that site/placement.
                # It is compared with the frozen restored fit before a fresh refit.
                for key, group in list(self.groups.items()):
                    if "frame_continuity" in group or (
                        key in old_groups
                        and group["record_ids"] == old_groups[key]["record_ids"]
                    ):
                        continue
                    unit = "placement_id" if self.assignment_mode == "infer" else "site"
                    for old_key, old in list(self.groups.items()):
                        if "frame_continuity" in old and old.get(unit) == group.get(
                            unit
                        ):
                            del self.groups[old_key]
                    try:
                        self.compare_fresh(group)
                    except (ValueError, OSError):
                        # Raw append already committed. Do not allow an unaudited
                        # derived transition to continue after archive failure.
                        self.stop(
                            "Fresh comparison archive failed; raw packet retained"
                        )
                        raise
                for row in value["records"]:
                    if row.get("kind") != "event":
                        continue
                    if row.get("type") == "conductor-request":
                        self.command_unresolved = row.get("request_id") or "unknown"
                    elif (
                        row.get("type") == "conductor-reply"
                        and row.get("request_id") == self.command_unresolved
                        and isinstance(row.get("reply"), dict)
                        and not row["reply"].get("error")
                    ):
                        self.command_unresolved = None
            return receipt

    def compare_fresh(self, group):
        baseline = self.restore_baseline
        if baseline is None or group["id"] in self.fresh_comparisons:
            return
        site = group["site"]
        if self.assignment_mode == "infer":
            # Freeze the old assigned label for this explicit placement. Never
            # choose the closest site to make this comparison look good.
            site = baseline["placement_sites"].get(group.get("placement_id"))
            if site is None:
                return
        local = (
            np.array(
                [
                    self.config["wire"]["hand_fiducial"]["joints_local_m"][n]
                    for n in vantage.JOINTS
                ]
            )
            + self.config["sites"][site]
        )
        T = np.asarray(baseline["T_quest_vantage"])
        residuals = np.asarray(group["mean"]) - (local @ T[:3, :3].T + T[:3, 3])
        norms = np.linalg.norm(residuals, axis=1)
        event = {
            "type": "fresh-versus-restored",
            "operation_id": f"comparison-{len(self.contexts)}-{len(self.fresh_comparisons)}",
            "session": self.id,
            "context_revision": len(self.contexts),
            "reference": deepcopy(self.reference),
            "wallclock_ns": time.time_ns(),
            "view_id": group["id"],
            "site": site,
            "record_ids": list(group["record_ids"]),
            "clocks": deepcopy(group["clocks"]),
            "restored_input_revision": baseline["input_revision"],
            "baseline_reference": baseline["reference"],
            "restored_T_quest_vantage": baseline["T_quest_vantage"],
            "frame_continuity": baseline["frame_continuity"],
            "rms_m": float(np.sqrt(np.mean(norms**2))),
            "max_joint_m": float(norms.max()),
            "mean_residual_m": residuals.mean(0).tolist(),
            "meaning": "First complete fresh position minus frozen restored prediction, without refit. Includes tracking, shape and placement errors; not pure reset motion or independent validation.",
        }
        self.save_context_action(event)
        self.fresh_comparisons[group["id"]] = event

    @staticmethod
    def _arm_row(r):
        # Gate events also carry role "arm" (163); only arm HAND rows are arm measurements.
        return r.get("role") == "arm" and r.get("kind") != "event"

    def estimation_rows(self, rows):
        return [r for r in rows if not self._arm_row(r)]

    def validate(self, rows):
        super().validate(self.estimation_rows(rows))
        for r in rows:
            if not self._arm_row(r):
                continue
            if (
                r.get("kind") != "hand"
                or r.get("format") != "labspace-arm-joints-v1"
                or r.get("session") != self.id
                or r.get("reference") != self.reference
                or r.get("visibility") != "visible"
                or r.get("source", {}).get("handedness") != "left"
                or r.get("admission", {}).get("accepted") is not True
                or r.get("admission", {}).get("policy_sha256")
                != self.models["hand_fiducial_sha256"]
            ):
                raise ValueError("Invalid admitted arm context/policy")
            joints = r.get("joints", [])
            if len(joints) != 25 or {j.get("name") for j in joints} != set(
                vantage.JOINTS
            ):
                raise ValueError("Expected all 25 named arm joints")
            for j in joints:
                if j.get("emulated_position") is not False:
                    raise ValueError("Emulated arm pose is not admitted")
                for key, length in [("position_m", 3), ("quaternion_xyzw", 4)]:
                    v = j.get(key)
                    if (
                        not isinstance(v, list)
                        or len(v) != length
                        or not all(
                            type(x) in (int, float) and math.isfinite(x) for x in v
                        )
                    ):
                        raise ValueError("Malformed arm joint pose")
                if not isinstance(j.get("radius_m"), (int, float)) or not (
                    math.isfinite(j["radius_m"]) and j["radius_m"] > 0
                ):
                    raise ValueError("Invalid joint radius")
            for x in [
                r.get("monotonic_ms"),
                r.get("t_ms"),
                r["admission"].get("ready_at_ms"),
                *[
                    r.get("clocks", {}).get(k)
                    for k in (
                        "time_origin_ms",
                        "callback_timestamp_ms",
                        "performance_now_ms",
                        "wallclock_ms",
                    )
                ],
            ]:
                if type(x) not in (int, float) or not math.isfinite(x):
                    raise ValueError("Arm record needs finite original clocks")


class Handler(vantage.Handler):
    def do_POST(self):
        if urlsplit(self.path).path != "/context-action":
            return super().do_POST()
        try:
            if (
                self.headers.get("Transfer-Encoding")
                or self.headers.get("Content-Encoding", "identity") != "identity"
            ):
                raise ValueError("Only bounded identity bodies supported")
            size = int(self.headers.get("Content-Length", "-1"))
            if not 0 < size <= 16384:
                raise ValueError("Context action request limit")
            self.connection.settimeout(5)
            raw = self.rfile.read(size)
            if len(raw) != size:
                raise ValueError("Incomplete context action")
            result = self.server.state.context_action(json.loads(raw))
            self.reply(200, vantage.base.encoded(result))
        except (ValueError, TypeError, OSError) as exc:
            self.reply(409, vantage.base.encoded({"error": str(exc)}))

    def do_GET(self):
        name = urlsplit(self.path).path.removeprefix("/") or "index.html"
        if name == "models":
            return self.reply(200, vantage.base.encoded(self.server.state.models))
        local = {
            "index.html",
            "client.mjs",
            "display.mjs",
            "conductor-link.mjs",
            "arm-window.mjs",
            "bird.mjs",
            "deck-collection.mjs",
            "measurement-accept.mjs",
        }
        arm = {"geometry.mjs", "hand_fiducial.mjs", "arm-view/geometry.mjs"}
        if name in local | arm:
            return self.reply(
                200,
                (
                    (WEB if name in local else ARM) / (name.removeprefix("arm-view/"))
                ).read_bytes(),
                "text/html" if name.endswith("html") else "text/javascript",
            )
        return super().do_GET()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument(
        "--restore-from",
        type=Path,
        action="append",
        help="Offer explicit deck restoration from one verified previous run (read only)",
    )
    p.add_argument("--seconds", type=int, default=43200)
    p.add_argument("--prepare-seconds", type=int, default=43200)
    p.add_argument("--port", type=int, default=18778)
    p.add_argument("--dock-carrier-position", type=int, default=23)
    p.add_argument("--dock-nest", type=int, default=4, help="0=rear; 4=front/door")
    p.add_argument(
        "--dock-seat-offset-mm",
        type=float,
        nargs=3,
        default=(0, 0, 0),
        metavar=("RIGHT", "UP", "FRONT"),
        help="Unverified display correction from carrier seat to dock bottom",
    )
    a = p.parse_args()
    if a.restore_from and len(a.restore_from) != 1:
        p.error("Specify --restore-from once, with one previous run directory")
    try:
        state = Session(
            a.output,
            a.seconds,
            a.prepare_seconds,
            config=a.config,
            restore_from=a.restore_from[0] if a.restore_from else None,
            dock_carrier_position=a.dock_carrier_position,
            dock_nest=a.dock_nest,
            dock_seat_offset_m=[v / 1000 for v in a.dock_seat_offset_mm],
        )
    except (ValueError, OSError) as exc:
        p.error(f"Restore/start refused: {exc}")
    try:
        server = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    except BaseException:
        state.close()
        raise
    server.state = state
    print(
        json.dumps({"url": f"http://localhost:{server.server_port}", **state.info()}),
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        state.stop("Local server stopped")
    finally:
        state.close()
        server.server_close()


if __name__ == "__main__":
    main()
