"""Arm alignment refinement loop (Dana's back-and-forth), Labspace-side conductor core.

Claude, 2026-12-08. Runs on windflower. One round:
  propose a command inside the reach polyhedron -> wearer presses Move in the headset ->
  the arm is sent there once (never queued or replayed) -> wearer presses Ready in the arm
  view -> admitted hand-fiducial rows arrive -> they bind to the acknowledged command ID ->
  Nestbox re-solves T_quest_armbase (implicitly: the latest fit is always what you get).

Pure logic lives here (no HTTP, no robot). `server.py` wires it to arm-view's run directory,
the RoArm bridge and an HTTP API. Kinematics, template and pairing are the existing
`demo/arm-synthetic` code (nominal model until Semai's calibration replaces it).
"""

from __future__ import annotations

import copy
import itertools
import sys
import threading
import time
import uuid
from numbers import Real
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DEFAULT_CONFIG = HERE / "models/dana-endpoint-stock-tip-20261210.json"
sys.path.insert(0, str(HERE.parent / "arm-synthetic"))
import alignment
import generate
import pairing

POLICY = {
    "move_request_max_age_ms": 5000,  # a Move press older than this is dropped quietly
    "min_commands_for_fit": 1,  # always report: fit from the first admitted view; state says how weak it is
    "initial_fraction": (0.15, 0.85),  # initial poses span this fraction of each bound
    "grid": (5, 5, 4),  # candidate grid inside the bounds
    "view_sigma_m": 0.015,  # per-view effective point sigma used ONLY to rank proposals
    "move_penalty_per_m": 0.05,  # prefer shorter moves (relative to uncertainty in m^2)
    "max_iterations": 60,
    "max_rows": 200_000,
    "max_commands": 2_000,
    "max_packet_files": 16_384,
}


def finite(x):
    return isinstance(x, Real) and not isinstance(x, bool) and bool(np.isfinite(x))


def context_of(row):
    """The exact XR frame a row was measured in."""
    r = row["reference"]
    return (row["session"], r["id"], int(r["generation"]), r["type"])


class Reach:
    """Convex reach region A x <= b (Semai's polyhedron later); a box until then."""

    def __init__(self, A, b):
        self.A, self.b = np.asarray(A, float), np.asarray(b, float)

    @classmethod
    def box(cls, lo, hi):
        lo, hi = np.asarray(lo, float), np.asarray(hi, float)
        return cls(np.vstack([np.eye(3), -np.eye(3)]), np.concatenate([hi, -lo]))

    def contains(self, x, margin=1e-9):
        return bool(np.all(self.A @ np.asarray(x) <= self.b + margin))

    def bounds(self):
        """Axis-aligned bounds of the box form (used to lay the candidate grid)."""
        from scipy.optimize import linprog

        lo, hi = [], []
        for k in range(3):
            c = np.zeros(3)
            c[k] = 1
            lo.append(
                linprog(c, A_ub=self.A, b_ub=self.b, bounds=[(None, None)] * 3).x[k]
            )
            hi.append(
                linprog(-c, A_ub=self.A, b_ub=self.b, bounds=[(None, None)] * 3).x[k]
            )
        return np.array(lo), np.array(hi)


def skew(p):
    x, y, z = p
    return np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])


class Conductor:
    def __init__(
        self,
        model,
        template,
        noise,
        reach,
        *,
        roi_arm_m=None,
        policy=None,
        clock=None,
        elapsed_ms=None,
    ):
        self.model, self.template, self.noise = model, template, noise
        self.reach = reach
        self.policy = {**POLICY, **(policy or {})}
        self.clock = clock or (lambda: time.time() * 1000)
        self.elapsed_ms = elapsed_ms or (lambda: time.monotonic() * 1000)
        self.sequence = None
        self.sequence_unknown = False
        self.sequence_after = None
        self.sequence_start_command = None
        self._sequence_auto_done = False
        self._sequence_auto_error = None
        try:
            lo, hi = reach.bounds()
            ok = (
                np.all(np.isfinite(lo)) and np.all(np.isfinite(hi)) and np.all(hi >= lo)
            )
        except (ValueError, TypeError, IndexError):
            ok = False
        if not ok:
            lo = hi = np.zeros(3)
        self.lo, self.hi = lo, hi
        g = self.policy["grid"]
        axes = [np.linspace(lo[k], hi[k], g[k]) for k in range(3)]
        self.candidates = (
            np.array(
                [
                    c
                    for c in itertools.product(*axes)
                    if reach.contains(c) and self._feasible(c)
                ]
            )
            if ok
            else np.zeros((0, 3))
        ).reshape(-1, 3)
        self.reach_problem = (
            None if ok else "reach region infeasible or unbounded; no proposals"
        )
        # Region where accuracy matters, in ARM coordinates for now (whole workspace by default).
        # A Quest-frame ROI (deck/docks) is mapped through the current estimate when given.
        self.roi_arm = None if roi_arm_m is None else np.asarray(roi_arm_m, float)
        self.roi_quest = None
        a, b = self.policy["initial_fraction"]
        mid = lo + (hi - lo) * 0.5
        span = lambda f: lo + (hi - lo) * f
        P, Q = span(a), span(b)
        initial = [
            [P[0], P[1], P[2]],
            [Q[0], Q[1], P[2]],
            [Q[0], P[1], Q[2]],
            [P[0], Q[1], Q[2]],
            mid,
        ]
        if self.policy.get("initial_xyz"):
            # Declared starting poses (e.g. Dana's hand-placed easy-to-track poses), arm frame metres.
            initial = [np.asarray(c, float) for c in self.policy["initial_xyz"]]
        self.initial = [
            np.asarray(c)
            for c in initial
            if ok and reach.contains(c) and self._feasible(c)
        ]
        self.lock = threading.RLock()
        # Process-local history must never reuse IDs after restart: watched packets
        # may still name a command issued by a previous conductor.
        self.instance = uuid.uuid4().hex
        self.commands = []  # {id, xyz_m, sent_ms, reply}
        self.rows = {}  # id -> admitted arm row (arm-view format)
        self.proposal = None
        self.proposal_seq = 0
        self.estimate = None  # latest fit (revision increments); poll state() for it
        self.revision = 0
        self.fit_error = None
        self.in_flight = False
        self.offsets = []  # server_ms - client_ms samples from polls (headset clock offset)
        self._new_rows = threading.Event()
        self._propose()

    def _feasible(self, xyz):
        """Only propose points the arm's IK accepts (reach, |base|, lean-back limit)."""
        try:
            self._expected(xyz)
            return True
        except ValueError:
            return False

    # ---------------------------------------------------------------- proposals
    def _prediction_model(self):
        """Command limits do not censor reported poses; retain the IK branch convention."""
        model = copy.deepcopy(self.model)
        model["firmware_ik"].pop("shoulder_min_rad", None)
        return model

    def _expected(self, xyz):
        return pairing.expectation(list(map(float, xyz)), self.model, self.template)

    def _propose(self):
        if self.sequence_unknown:
            return self._sequence_unavailable(
                "Sequence outcome unknown; inspect locally, no replay"
            )
        if getattr(self, "sequence", None) is not None:
            return self._propose_sequence()
        if self._sequence_auto_error:
            return self._sequence_unavailable(self._sequence_auto_error)
        done = len(self.commands)
        if done < len(self.initial):
            xyz = self.initial[done]
            why = f"initial spread pose {done + 1}/{len(self.initial)}"
        else:
            xyz, why = self._best_candidate()
        if xyz is None:
            self.proposal = {
                "id": None,
                "xyz_m": None,
                "why": why,
                "unavailable": True,
                "issued_ms": self.clock(),
            }
            return
        self.proposal_seq += 1
        self.proposal = {
            "id": f"{self.instance}/proposal-{self.proposal_seq}",
            "xyz_m": np.asarray(xyz).tolist(),
            "why": why,
            "issued_ms": self.clock(),
        }

    @staticmethod
    def _J(q):
        """d(world point)/d(left-tangent [rotation, translation]) about the headset origin."""
        return np.hstack([-skew(q), np.eye(3)])

    def _info(self, xyz, T):
        """Information about the 6-dof alignment from one view of the hand at command xyz."""
        p = (
            self._expected(xyz) @ T[:3, :3].T + T[:3, 3]
        )  # world points (chart is about the headset origin)
        # Ranking heuristic only. Errors are dominated by each view's shared bias (one whole-hand offset per
        # view), so a view is worth about one point, at the hand centroid, with the per-view sigma. Within-view
        # shape adds almost nothing that differs between candidates; counting it made every candidate look
        # equally informative, so the move penalty kept re-proposing the current pose.
        q = p.mean(0)
        J = self._J(q)
        return J.T @ J / self.policy["view_sigma_m"] ** 2

    def _roi_points_world(self, T):
        if self.roi_quest is not None:
            return self.roi_quest
        roi = self.roi_arm if self.roi_arm is not None else self.candidates
        return roi @ T[:3, :3].T + T[:3, 3]

    def _usable_covariance(self, est):
        """Finite, symmetric, positive definite, from a full-rank solve; otherwise None."""
        if (
            est is None
            or est.get("conditional_covariance") is None
            or est.get("nullity") != 0
            or est.get("status") not in ("STATIONARY", "STOPPED")
        ):
            return None
        C = np.asarray(est["conditional_covariance"], float)
        if (
            C.shape != (6, 6)
            or not np.all(np.isfinite(C))
            or not np.allclose(C, C.T, rtol=1e-6, atol=1e-15)
        ):
            return None
        if np.linalg.eigvalsh((C + C.T) / 2).min() <= 0:
            return None
        return (C + C.T) / 2

    def _best_candidate(self):
        if not len(self.candidates):
            return (
                None,
                self.reach_problem or "no remaining candidates in the reach region",
            )
        est = self.estimate
        C = self._usable_covariance(est)
        visited = (
            np.array([c["xyz_m"] for c in self.commands])
            if self.commands
            else np.zeros((0, 3))
        )
        candidates = self.candidates
        if len(visited):
            unvisited = ~np.any(
                np.all(candidates[:, None] == visited[None], axis=2), axis=1
            )
            # Prefer a new command location while any remain. A changed nominal
            # mount must not turn the intended spread into repeated corner poses.
            # Exhaustion returns to the existing heuristic; no measurement is cut.
            if np.any(unvisited):
                candidates = candidates[unvisited]
        if C is None:
            # No usable estimate yet: farthest candidate from what's been visited (spread).
            d = (
                np.min(
                    np.linalg.norm(candidates[:, None] - visited[None], axis=2),
                    axis=1,
                )
                if len(visited)
                else np.ones(len(candidates))
            )
            return candidates[int(np.argmax(d))], "spread (no usable covariance yet)"
        T = np.asarray(est["T_target_source"])
        # Rank visited and candidate commands under the same nominal centroid
        # information model. Conditional fitted covariance does not substitute
        # for this acquisition heuristic. The fit supplies only the pose T here;
        # its actual shared-error numerical model remains unchanged.
        H0 = sum(
            (self._info(np.asarray(k["xyz_m"]), T) for k in self.commands),
            np.eye(6) * 1e-9,
        )
        roi = self._roi_points_world(T)
        last = (
            np.asarray(self.commands[-1]["xyz_m"])
            if self.commands
            else self.candidates.mean(0)
        )
        best, score_best = None, np.inf
        for c in candidates:
            Cn = np.linalg.inv(H0 + self._info(c, T))
            # Expected mean squared ROI-point uncertainty after this view (A-optimal on the ROI).
            tr = np.mean([np.trace(self._J(q) @ Cn @ self._J(q).T) for q in roi])
            score = (
                tr + self.policy["move_penalty_per_m"] * np.linalg.norm(c - last) * tr
            )
            if score < score_best:
                best, score_best = c, score
        return (
            best,
            f"most reduces ROI uncertainty (model-predicted ROI sd {np.sqrt(score_best / 3) * 1000:.1f} mm/axis; model is overconfident until calibrated)",
        )

    # ---------------------------------------------------------------- clocks
    def observe_client_clock(self, client_ms):
        """Each headset poll carries its Date.now(); keep recent server-minus-client samples.

        Heuristic: the minimum includes unknown one-way delay; it is not a bound on request age.
        Only the active acquisition page polls with client_ms (one clock in this history)."""
        if not finite(client_ms):
            return
        with self.lock:
            self.offsets = (self.offsets + [self.clock() - float(client_ms)])[-50:]

    def client_offset_ms(self):
        """Smallest recent sample: poll latency only ever inflates server-minus-client."""
        return min(self.offsets) if self.offsets else None

    # ---------------------------------------------------------------- move requests
    def request_move(self, proposal_id, requested_ms, send):
        """Wearer pressed Move. Stale, mismatched or overlapping requests are dropped quietly."""
        with self.lock:
            if self.in_flight or self.sequence_unknown:
                return {
                    "sent": False,
                    "reason": "busy or sequence outcome unknown; ignored",
                }
            if self.sequence is not None:
                self._propose_sequence()  # Changed sources produce a new ID; never dispatch a retargeted press.
            p = self.proposal
            if self.sequence is not None and p and not p.get("unavailable"):
                import sequence as _seq

                try:
                    _, _, binding = _seq.load_sources(
                        self.sequence["run_dir"], self.estimate
                    )
                    binding["model_sha256"] = _seq.digest(self.model)
                    if binding != p["sequence"]["binding"]:
                        raise ValueError("Sequence sources changed during preparation")
                except (
                    OSError,
                    ValueError,
                    TypeError,
                    KeyError,
                    IndexError,
                    OverflowError,
                ) as e:
                    self._sequence_unavailable(str(e))
                    return {"sent": False, "reason": str(e)}
            now = self.clock()
            if (
                not finite(requested_ms)
                or len(self.commands) >= self.policy["max_commands"]
            ):
                return {
                    "sent": False,
                    "reason": "invalid timestamp or command budget exhausted; ignored",
                }
            requested_ms = float(requested_ms)
            offset = self.client_offset_ms()
            age = None if offset is None else now - (requested_ms + offset)
            if (
                p is None
                or p.get("unavailable")
                or proposal_id != p["id"]
                or self.in_flight
                or age is None
                or age > self.policy["move_request_max_age_ms"]
                or age < -1000
            ):
                return {
                    "sent": False,
                    "reason": "stale, mismatched, busy or unknown headset clock; ignored",
                }
            if (p.get("sequence") or {}).get("action") == "dwell":
                action = {"step": 9, "proposal_id": p["id"], "server_ms": now}
                self.sequence["actions"].append(action)
                self.log_event({"event": "sequence-dwell", **action})
                self._propose()
                return {
                    "sent": False,
                    "sequence_action": action,
                    "reason": "Dwell elapsed; no command sent",
                }
            self.in_flight = True
            xyz = list(p["xyz_m"])
            grip = p.get("grip_rad")
            seq = copy.deepcopy(p.get("sequence"))
            sent_ms = float(
                requested_ms
            )  # HEADSET clock, the same clock as admitted rows
        pending_raise = None
        try:
            reply = (
                send(xyz) if grip is None else send(xyz, grip=grip)
            )  # one attempt; never retried
            # Only an explicit pre-dispatch refusal establishes that no command was sent.
            ok = not (isinstance(reply, dict) and reply.get("status") == "error")
            if seq is not None:
                ok = (
                    isinstance(reply, dict)
                    and reply.get("status") != "error"
                    and reply.get("outcome")
                    not in ("unknown", "refused-before-dispatch")
                    and reply.get("sent") is not False
                    and (
                        reply.get("status") == "success" or reply.get("dry_run") is True
                    )
                )
        except BaseException as e:  # noqa: BLE001 - record cancellation, re-raise below; never retry
            reply, ok = {"error": str(e), "outcome": "unknown"}, False
            if not isinstance(e, Exception):
                pending_raise = e
        with self.lock:
            cmd = {
                "id": f"{self.instance}/command-{len(self.commands) + 1}",
                "xyz_m": xyz,
                "sent_ms": sent_ms,
                "sent_clock": "headset Date.now (same clock as admitted rows)",
                "server_issued_ms": now,
                "proposal": proposal_id,
                "reply": reply,
                "send_ok": ok,
            }
            if seq is not None:
                cmd["sequence"] = {**seq, "grip_rad": grip}
                cmd["server_completed_ms"] = self.clock()
                refused = (
                    isinstance(reply, dict)
                    and reply.get("status") == "error"
                    and reply.get("outcome") == "refused-before-dispatch"
                    and reply.get("sent") is not True
                    and reply.get("dry_run") is not True
                )
                if not ok and not refused:
                    self.sequence_unknown = True
                if ok:
                    self.sequence["ack_times"][cmd["id"]] = self.elapsed_ms()
            rep = reply.get("reported") if isinstance(reply, dict) else None
            if (
                ok
                and isinstance(rep, dict)
                and all(finite(rep.get(k)) for k in ("x_m", "y_m", "z_m"))
            ):
                # Where the arm says it went (firmware T:105 after the move); used for prediction.
                cmd["xyz_reported_m"] = [rep["x_m"], rep["y_m"], rep["z_m"]]
            self.commands.append(cmd)
            self._log_command(cmd)
            self.in_flight = False
            if seq is not None:
                self.proposal = None
            auto = self.sequence_after
            if (
                auto is not None
                and seq is None
                and not self._sequence_auto_done
                and sum(c.get("send_ok") is True for c in self.commands) >= auto[0]
            ):
                self._sequence_auto_done = True
                try:
                    self.start_sequence(auto[1])
                except (OSError, ValueError, TypeError, KeyError, IndexError) as e:
                    self._sequence_auto_error = f"Sequence preparation failed: {e}; explicitly prepare or stop sequence mode"
                    self.log_event({"event": "sequence", "auto_failed": str(e)})
            self._propose()
            refused = (
                isinstance(reply, dict)
                and reply.get("outcome") == "refused-before-dispatch"
                and (
                    seq is None
                    or (
                        reply.get("status") == "error"
                        and reply.get("sent") is not True
                        and reply.get("dry_run") is not True
                    )
                )
            )
            if pending_raise is not None:
                raise pending_raise
            return {"sent": not refused, "command": cmd}

    command_log = (
        None  # optional Path: append-only JSONL of every command (temporary diagnostic)
    )

    def log_event(self, record):
        """Append one JSON line to command_log; never raises (logging must not change behaviour)."""
        if self.command_log is None:
            return
        try:
            import json as _json

            self.command_log.parent.mkdir(parents=True, exist_ok=True)
            with open(self.command_log, "a") as f:
                f.write(
                    _json.dumps({"wall_time_s": time.time(), **record}, default=str)
                    + "\n"
                )
        except Exception:  # noqa: BLE001 -- diagnostic failure cannot change command state
            return

    def _log_command(self, cmd):
        if self.command_log is None:
            return
        try:
            model_joints = list(
                generate.inverse(list(cmd["xyz_m"]), self.model["firmware_ik"])
            )
        except Exception as e:  # noqa: BLE001
            model_joints = f"model IK refused: {e}"
        reply = cmd.get("reply") if isinstance(cmd.get("reply"), dict) else {}
        self.log_event(
            {
                "event": "command",
                **cmd,
                "conductor_model_joints_rad": model_joints,
                "conductor_model_joint_convention": "yaw, upper-link elevation, elbow bend; geometric, not servo readings",
                "pi_joints_cmd_rad": reply.get("joints_cmd_rad"),
                "pi_joint_convention": "base, shoulder, elbow, hand; commanded servo radians, not Ready-time measurements",
                "timing_note": "host wall time is diagnostic only; before/after feedback is not synchronized to hand capture",
            }
        )

    # ---------------------------------------------------------------- dock sequence
    def configure_sequence(self, *, start_command=None, after=None, run_dir=None):
        """Startup-only declaration; no default physical approach or command restoration."""
        import sequence as _seq

        if self.commands or self.sequence is not None:
            raise ValueError("Configure the sequence before commands")
        start = None if start_command is None else _seq.vector(start_command)
        if start is not None:
            generate.inverse(start.tolist(), self.model["firmware_ik"])
        if after is not None and (
            type(after) is not int
            or not 1 <= after <= self.policy["max_commands"]
            or run_dir is None
        ):
            raise ValueError(
                "Sequence-after requires a positive bounded count and run directory"
            )
        self.sequence_start_command = None if start is None else start.tolist()
        self.sequence_after = None if after is None else (after, str(run_dir))

    def start_sequence(self, run_dir):
        """Explicitly select conditional proposals; no dispatch or history restoration."""
        import sequence as _seq

        with self.lock:
            if self.in_flight or self.sequence_unknown:
                raise ValueError(
                    "Move busy or sequence outcome unknown; no sequence change"
                )
            if self.sequence is not None:
                raise ValueError(
                    "Sequence already active; stop it explicitly before restarting"
                )
            if self.estimate is None:
                raise ValueError("No arm estimate in an acquisition reference")
            if self.sequence_start_command is None:
                raise ValueError("Explicit arm-frame pre-approach command required")
            for command in self.commands:
                reply = command.get("reply") or {}
                known = isinstance(reply, dict) and (
                    (
                        command.get("send_ok") is True
                        and (
                            reply.get("status") == "success"
                            or reply.get("dry_run") is True
                        )
                        and reply.get("outcome")
                        not in ("unknown", "refused-before-dispatch")
                        and reply.get("sent") is not False
                    )
                    or (
                        command.get("send_ok") is False
                        and reply.get("status") == "error"
                        and reply.get("outcome") == "refused-before-dispatch"
                        and reply.get("sent") is not True
                    )
                )
                if not known:
                    raise ValueError(
                        "Earlier command outcome unknown; no sequence mode change"
                    )
            _, _, binding = _seq.load_sources(run_dir, self.estimate)
            self.sequence = {
                "run_dir": str(run_dir),
                "actions": [],
                "ack_times": {},
                "first_command": len(self.commands),
                "model_sha256": _seq.digest(self.model),
                "scope": {key: copy.deepcopy(binding[key]) for key in _seq.SCOPE_KEYS},
                "start_command": copy.deepcopy(self.sequence_start_command),
            }
            self._sequence_auto_done = True
            self._sequence_auto_error = None
            self.log_event({"event": "sequence", "on": True, "run_dir": str(run_dir)})
            self._propose()
            return copy.deepcopy(self.proposal)

    def stop_sequence(self):
        with self.lock:
            if self.in_flight or self.sequence_unknown:
                raise ValueError(
                    "Move busy or sequence outcome unknown; no sequence change"
                )
            self.sequence = None
            self._sequence_auto_done = True
            self._sequence_auto_error = None
            self.log_event({"event": "sequence", "on": False})
            self._propose()
            return copy.deepcopy(self.proposal)

    def _sequence_unavailable(self, why):
        self.proposal = {
            "id": None,
            "xyz_m": None,
            "why": why,
            "unavailable": True,
            "issued_ms": self.clock(),
            "sequence": {"mode": "sequence"},
        }

    def _propose_sequence(self):
        try:
            return self._sequence_plan()
        except (
            OSError,
            ValueError,
            TypeError,
            KeyError,
            IndexError,
            OverflowError,
            np.linalg.LinAlgError,
        ) as e:
            return self._sequence_unavailable(f"sequence unavailable: {e}")

    def _sequence_plan(self):
        import sequence as _seq

        S, est = self.sequence, self.estimate
        if self.sequence_unknown:
            return self._sequence_unavailable(
                "sequence outcome unknown; inspect locally, no replay"
            )
        if est is None or self.fit_error:
            raise ValueError("No current arm estimate")
        if self.rows and list(
            context_of(
                max(self.rows.values(), key=lambda r: r["clocks"]["wallclock_ms"])
            )
        ) != est.get("context"):
            raise ValueError("Arm estimate belongs to a former acquisition context")
        if S["model_sha256"] != _seq.digest(self.model):
            raise ValueError(
                "Sequence model changed; stop and explicitly prepare again"
            )
        dock, deck, binding = _seq.load_sources(S["run_dir"], est)
        if S["scope"] != {key: binding[key] for key in _seq.SCOPE_KEYS}:
            raise ValueError(
                "Acquisition context or resource changed; stop and explicitly prepare again"
            )
        binding["model_sha256"] = S["model_sha256"]
        tgt = _seq.targets_in_arm(
            dock["transfer_points_vantage_m"],
            deck["T_quest_vantage"],
            est["T_target_source"],
        )
        cmds = [
            c
            for c in self.commands[S["first_command"] :]
            if c.get("send_ok") and c.get("sequence")
        ]
        spec = dock["transfer_sequence"]
        grips = spec["gripper_rad"]
        info = {
            "binding": binding,
            "deck_input_revision": deck["input_revision"],
            "deck_revision": deck.get("revision"),
            "deck_rms_m": deck.get("rms_m"),
            "arm_revision": est.get("revision"),
            "arm_rms_m": est.get("rms_m"),
            "arm_constraint": est.get("constraint"),
            "arm_status": est.get("status"),
            "targets_arm_m": {k: v.tolist() for k, v in tgt.items()},
            "physical_status": "conditional model; arrival, grasp, release and clearance unverified",
        }
        i = _seq.next_step(cmds, S["actions"])
        if i is None:
            return self._sequence_unavailable("sequence complete")
        st = _seq.STEPS[i]
        if st.get("undefined"):
            return self._sequence_unavailable(
                "step 6: excursion undefined; no connecting move or automatic skip"
            )
        # Only the next target is required. Later infeasibility is not a certainty barrier.
        target_command = _seq.command_for_ball(tgt[st["to"]], self.model)
        entered_dock = any(c["sequence"].get("step") is not None for c in cmds)
        if not entered_dock:
            pickup = _seq.command_for_ball(tgt["pickup"], self.model)
            started = any(c["sequence"].get("transit_start") for c in cmds)
            if not started:
                here = _seq.vector(S["start_command"])
                generate.inverse(here.tolist(), self.model["firmware_ik"])
            else:
                here = np.asarray(cmds[-1]["xyz_m"])
            # A sampled IK check can reveal infeasibility, not prove continuous clearance.
            for fraction in np.linspace(0, 1, 60):
                try:
                    generate.inverse(
                        list(here + (pickup - here) * fraction),
                        self.model["firmware_ik"],
                    )
                except ValueError as e:
                    raise ValueError(
                        f"Transit line has an infeasible sampled command at {fraction:.0%}: {e}"
                    ) from e
            if not started:
                return self._sequence_offer(
                    here,
                    grips["open"],
                    "transit start: explicitly declared arm-frame command, gripper open; approach clearance unverified",
                    {"transit_start": True, "step": None, **info},
                )
            gap = pickup - here
            distance = float(np.linalg.norm(gap))
            k = sum(bool(c["sequence"].get("transit_k")) for c in cmds) + 1
            step = _seq.transit_step_m(k)
            if distance > step + 1e-9:
                xyz = here + gap / distance * step
                generate.inverse(xyz.tolist(), self.model["firmware_ik"])
                return self._sequence_offer(
                    xyz,
                    grips["open"],
                    f"transit {k}: {step * 1000:.0f} mm command-space step",
                    {"transit_k": k, "step": None, **info},
                )
        if st.get("dwell"):
            prev = next(
                (c for c in reversed(cmds) if c["sequence"].get("step") == 8), None
            )
            if prev is None or prev["id"] not in S["ack_times"]:
                raise ValueError(
                    "Dwell has no current-process acknowledged approach command"
                )
            deadline = (
                S["ack_times"][prev["id"]]
                + 1000 * spec["dwell_s"]["settle_above_dropoff"]
            )
            if self.elapsed_ms() < deadline:
                return self._sequence_unavailable(
                    f"step 9: wait {max(0, (deadline - self.elapsed_ms()) / 1000):.1f} s after reply; arrival unverified"
                )
        return self._sequence_offer(
            target_command,
            grips[st["grip"]],
            f"step {st['n']}/12: {st['label']}",
            {
                "step": st["n"],
                "to": st["to"],
                "action": "dwell" if st.get("dwell") else "move",
                **info,
            },
        )

    def _sequence_offer(self, xyz, grip, why, seq):
        value = {
            "xyz_m": np.asarray(xyz).tolist(),
            "why": why,
            "grip_rad": float(grip),
            "sequence": {"mode": "sequence", **seq},
        }
        previous = {
            k: v
            for k, v in (self.proposal or {}).items()
            if k not in ("id", "issued_ms")
        }
        if previous == value:
            return
        self.proposal_seq += 1
        self.proposal = {
            "id": f"{self.instance}/proposal-{self.proposal_seq}",
            "issued_ms": self.clock(),
            **value,
        }

    def skip(self, proposal_id):
        with self.lock:
            if self.in_flight:
                return self.proposal
            if self.sequence_unknown:
                return self.proposal
            if self.sequence is not None:
                if proposal_id is not None and proposal_id == (self.proposal or {}).get(
                    "id"
                ):
                    return self.stop_sequence()  # Skip cancels the sequence; it never fabricates a completed step.
                return self.proposal
            if (
                self.proposal
                and not self.proposal.get("unavailable")
                and proposal_id == self.proposal["id"]
            ):
                self.commands_skipped = getattr(self, "commands_skipped", 0) + 1
                self.initial = [
                    c
                    for c in self.initial
                    if not np.allclose(c, self.proposal["xyz_m"])
                ]
                self.candidates = np.array(
                    [
                        c
                        for c in self.candidates
                        if not np.allclose(c, self.proposal["xyz_m"])
                    ]
                )
                self._propose()
            return self.proposal

    # ---------------------------------------------------------------- observations
    def ingest(self, rows):
        """Admitted arm-role rows from arm-view (any order, duplicates ignored)."""
        n = 0
        with self.lock:
            for r in rows if isinstance(rows, list) else []:
                try:
                    if not (
                        isinstance(r, dict)
                        and r.get("kind") == "hand"
                        and r.get("role") == "arm"
                        and isinstance(r.get("admission"), dict)
                        and r["admission"].get("accepted") is True
                    ):
                        continue
                    if (
                        not isinstance(r["id"], str)
                        or not r["id"]
                        or r["id"] in self.rows
                        or len(self.rows) >= self.policy["max_rows"]
                    ):
                        continue
                    ref = r["reference"]
                    if (
                        not isinstance(r["session"], str)
                        or not r["session"]
                        or not isinstance(ref["id"], str)
                        or not ref["id"]
                        or type(ref["generation"]) is not int
                        or ref["generation"] < 0
                        or ref["type"] != "local-floor"
                    ):
                        continue
                    context_of(r)
                    if not finite(r["clocks"]["wallclock_ms"]) or not finite(
                        r["admission"]["ready_at_ms"]
                    ):
                        continue
                    joints = r["joints"]
                    if (
                        not isinstance(joints, list)
                        or len(joints) != 25
                        or {j["name"] for j in joints} != set(self.template["names"])
                        or not all(
                            len(j["position_m"]) == 3
                            and all(map(finite, j["position_m"]))
                            for j in joints
                        )
                    ):
                        continue
                    cc = r.get("conductor_command", "absent")
                    if cc not in ("absent", None) and not (
                        isinstance(cc, dict) and isinstance(cc.get("id"), str)
                    ):
                        continue
                except (KeyError, TypeError, ValueError, OverflowError):
                    continue
                self.rows[r["id"]] = copy.deepcopy(r)
                n += 1
        if n:
            self._new_rows.set()
        return n

    def _paired_rows(self):
        """Bind by explicit command ID (legacy time fallback); group by Ready window."""
        out = []
        if not self.rows:
            return out, None
        # Current context = the XR frame of the most recent admitted row. Older frames are not mixed in.
        latest = max(self.rows.values(), key=lambda r: r["clocks"]["wallclock_ms"])
        ctx = context_of(latest)
        by_id = {c["id"]: c for c in self.commands}
        sent = sorted(
            (c for c in self.commands if c["send_ok"]), key=lambda c: c["sent_ms"]
        )
        for r in self.rows.values():
            if context_of(r) != ctx:
                continue
            t = r["clocks"]["wallclock_ms"]
            cc = r.get("conductor_command", "absent")
            if cc is None:
                continue  # page says: no acknowledged command
            if cc != "absent":  # explicit binding (lab-view)
                c = by_id.get(cc["id"])
                if c is None or not c["send_ok"]:
                    continue  # unknown command or unknown send outcome: not used
            else:  # older arm-view rows: latest successful command before the row
                before = [c for c in sent if c["sent_ms"] <= t]
                if not before:
                    continue
                c = before[-1]
            window = f"{r['session']}/{r['admission']['ready_at_ms']}"
            out.append(
                {
                    "id": r["id"],
                    "session": r["session"],
                    "reference": r["reference"],
                    "source": r.get("source", {}),
                    "command": {
                        "id": c["id"],
                        "frame": "arm-command",
                        "xyz_m": c.get("xyz_reported_m", c["xyz_m"]),
                        "requested_xyz_m": c["xyz_m"],
                        "endpoint_basis": "firmware report at reply; gate-time pose unverified"
                        if "xyz_reported_m" in c
                        else "commanded endpoint",
                    },
                    "view": {"id": window, "direction_group": window},
                    "clocks": {"basis": "wallclock-ms", "sample_ms": t},
                    "joints": [
                        {"name": j["name"], "position_m": j["position_m"]}
                        for j in r["joints"]
                    ],
                }
            )
        # a Ready window must belong to exactly one command: keep only rows of its first command
        first = {}
        for o in sorted(out, key=lambda o: o["clocks"]["sample_ms"]):
            first.setdefault(o["view"]["id"], o["command"]["id"])
        return [o for o in out if first[o["view"]["id"]] == o["command"]["id"]], ctx

    def refit_once(self):
        try:
            with self.lock:
                rows, ctx = self._paired_rows()
                input_revision = len(self.rows)
            commands = {r["command"]["id"] for r in rows}
            if len(commands) < self.policy["min_commands_for_fit"]:
                return None
            rows.sort(key=lambda r: r["clocks"]["sample_ms"])
            pairs, _ = pairing.make_pairs(
                rows, self._prediction_model(), self.template, self.noise
            )
            est = alignment.solve_pairs(
                pairs, max_iterations=self.policy["max_iterations"]
            )
        except Exception as e:  # noqa: BLE001 -- isolate numerical worker errors, retaining diagnostic
            with self.lock:
                self.fit_error = f"{type(e).__name__}: {e}"
            return None
        with self.lock:
            _, now_ctx = self._paired_rows()
            current = self.estimate
            stale = now_ctx != ctx or (
                current is not None
                and current.get("context") == list(ctx)
                and current["input_revision"] >= input_revision
            )
            if stale:
                return None  # a newer context or a newer solve already delivered; never replace it
            self.revision += 1
            out = {
                k: est[k]
                for k in (
                    "session",
                    "reference",
                    "T_target_source",
                    "conditional_covariance",
                    "covariance_chart",
                    "status",
                    "nullity",
                    "rms_m",
                    "pair_count",
                    "iterations",
                    "stop_reason",
                    "optimization_error_bound",
                )
            }
            out.update(
                revision=self.revision,
                input_revision=input_revision,
                context=list(ctx),
                commands=len(commands),
                views=len({r["view"]["id"] for r in rows}),
                source_ids=est["source_ids"],
                note="T_target_source = T_quest_armbase (arm command frame -> headset local-floor of `reference`)",
            )
            out["constraint"] = _constraint_note(out)
            est = out
            self.estimate, self.fit_error = est, None
            if self.proposal and not self.proposal["why"].startswith("initial"):
                self._propose()  # re-rank with the new covariance
        return est

    def refit_loop(self, stop):
        while not stop.is_set():
            if self._new_rows.wait(0.5):
                self._new_rows.clear()
                self.refit_once()

    # ---------------------------------------------------------------- state for polling
    def state(self):
        with self.lock:
            if self.sequence is not None and not self.in_flight:
                self._propose_sequence()
            prop = copy.deepcopy(self.proposal)
            if prop and not prop.get("unavailable") and self.estimate:
                T = np.asarray(self.estimate["T_target_source"])
                pts = self._expected(prop["xyz_m"]) @ T[:3, :3].T + T[:3, 3]
                prop["predicted_joints_quest_m"] = dict(
                    zip(self.template["names"], pts.tolist())
                )
                grip = self.model.get("grip_point_arm_mount_cad_m")
                if grip is not None:
                    import sequence as _seq

                    ball = _seq.ball_for_command(prop["xyz_m"], self.model)
                    prop["predicted_grip_quest_m"] = (
                        T[:3, :3] @ ball + T[:3, 3]
                    ).tolist()
                    prop["grip_prediction"] = {
                        "status": "nominal uncalibrated model; display only, not observed gripper position",
                        "cad_sha256": self.template["provenance"]["cad_sha256"],
                        "estimate_revision": self.estimate.get("revision"),
                        "uncertainty_status": "unavailable",
                    }
            current = None
            sent = self.commands[-1:] if not self.in_flight else []
            sent = [k for k in sent if k.get("send_ok")]
            if sent and self.estimate:
                T = np.asarray(self.estimate["T_target_source"])
                try:
                    pts = (
                        pairing.expectation(
                            sent[-1].get("xyz_reported_m", sent[-1]["xyz_m"]),
                            self._prediction_model(),
                            self.template,
                        )
                        @ T[:3, :3].T
                        + T[:3, 3]
                    )
                except ValueError:
                    pts = None  # Retain the report; never replace an unusable report with a guessed pose.
                current = {
                    "command_id": sent[-1]["id"],
                    "estimate_revision": self.estimate.get("revision"),
                    "endpoint_basis": "firmware report at reply (not gate-time arrival)"
                    if "xyz_reported_m" in sent[-1]
                    else "commanded endpoint",
                    "xyz_m": sent[-1]["xyz_m"],
                    "predicted_joints_quest_m": None
                    if pts is None
                    else dict(zip(self.template["names"], pts.tolist())),
                    "status": "display only: where the current fit expects the hand after the last sent move",
                }
            return {
                "format": "labspace-arm-conductor-state-v1",
                "current": current,
                "instance": self.instance,
                "proposal": prop,
                "estimate": copy.deepcopy(self.estimate),
                "fit_error": self.fit_error,
                "in_flight": self.in_flight,
                "sequence_unknown": self.sequence_unknown,
                "sequence_active": self.sequence is not None,
                "sequence_configuration": {
                    "start_command_arm_m": copy.deepcopy(self.sequence_start_command),
                    "after": None
                    if self.sequence_after is None
                    else self.sequence_after[0],
                    "automatic_preparation_attempted": self._sequence_auto_done,
                    "preparation_error": self._sequence_auto_error,
                    "status": "explicit proposals only; no automatic dispatch or physical clearance claim",
                },
                "noise": copy.deepcopy(self.noise),
                "noise_override": copy.deepcopy(self.model.get("noise_override")),
                "commands": copy.deepcopy(self.commands),
                "admitted_rows": len(self.rows),
                "reach": {"A": self.reach.A.tolist(), "b": self.reach.b.tolist()},
            }


def _constraint_note(est):
    """Plain-language state of the fit. Always reported; consumers decide what to do with a weak fit."""
    n = est["commands"]
    if est.get("nullity"):
        return f"{n} pose(s): underdetermined (nullity {est['nullity']}); provisional"
    if n < 3:
        return f"{n} pose(s): poorly constrained, mostly by the hand model; provisional"
    if n < 5:
        return f"{n} poses: weakly constrained; improving"
    return f"{n} poses: model-limited (uncalibrated arm model)"


def nominal(resource=None, cad=None, config=None):
    """Declared stock-tip model and empirical template; never an installed calibration."""
    config, _ = generate.read(Path(config) if config is not None else DEFAULT_CONFIG)
    generate.transform(config["T_tool_hand"])
    cad_path = (
        Path(cad)
        if cad
        else generate.ROOT / "demo/lab-transfer/nominal-arm-hand-20261205.json"
    )
    template = generate.prepare_template(
        Path(resource)
        if resource
        else generate.ROOT / "vantage/resources/vantage-20261207-conditional.json",
        cad_path,
    )
    model = {
        k: copy.deepcopy(config[k])
        for k in ["firmware_ik", "physical_fk", "T_tool_hand"]
    }
    cad_geometry, cad_hash = generate.read(cad_path)
    if cad_hash != template["provenance"]["cad_sha256"]:
        raise ValueError("CAD resource changed during model preparation")
    if config.get("cad_sha256", cad_hash) != cad_hash:
        raise ValueError("Model configuration names different CAD bytes")
    grip = cad_geometry.get("grip_point_arm_mount_cad_m")
    if grip is not None:
        model["grip_point_arm_mount_cad_m"] = generate.array(grip, (3,)).tolist()
    return config, model, template, copy.deepcopy(config["noise"])
