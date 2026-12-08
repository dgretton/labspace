"""Arm alignment refinement loop (Dana's back-and-forth), Labspace-side conductor core.

Claude, 2026-12-08. Runs on windflower. One round:
  propose a command inside the reach polyhedron -> wearer presses Move in the headset ->
  the arm is sent there once (never queued or replayed) -> wearer presses Ready in the arm
  view -> admitted hand-fiducial rows arrive -> they are paired with the command by time ->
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
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "arm-synthetic"))
import alignment  # noqa: E402
import generate  # noqa: E402
import pairing  # noqa: E402

POLICY = {
    "move_request_max_age_ms": 5000,   # a Move press older than this is dropped quietly
    "min_commands_for_fit": 3,
    "initial_fraction": (0.15, 0.85),  # initial poses span this fraction of each bound
    "grid": (5, 5, 4),                 # candidate grid inside the bounds
    "view_sigma_m": 0.015,             # per-view effective point sigma used ONLY to rank proposals
    "move_penalty_per_m": 0.05,        # prefer shorter moves (relative to uncertainty in m^2)
    "max_iterations": 60,
}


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
            c = np.zeros(3); c[k] = 1
            lo.append(linprog(c, A_ub=self.A, b_ub=self.b, bounds=[(None, None)] * 3).x[k])
            hi.append(linprog(-c, A_ub=self.A, b_ub=self.b, bounds=[(None, None)] * 3).x[k])
        return np.array(lo), np.array(hi)


def skew(p):
    x, y, z = p
    return np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])


class Conductor:
    def __init__(self, model, template, noise, reach, *, roi_arm_m=None, policy=None, clock=None):
        self.model, self.template, self.noise = model, template, noise
        self.reach = reach
        self.policy = {**POLICY, **(policy or {})}
        self.clock = clock or (lambda: time.time() * 1000)
        lo, hi = reach.bounds()
        self.lo, self.hi = lo, hi
        g = self.policy["grid"]
        axes = [np.linspace(lo[k], hi[k], g[k]) for k in range(3)]
        self.candidates = np.array([c for c in itertools.product(*axes) if reach.contains(c)])
        # Region where accuracy matters, in ARM coordinates for now (whole workspace by default).
        # A Quest-frame ROI (deck/docks) is mapped through the current estimate when given.
        self.roi_arm = None if roi_arm_m is None else np.asarray(roi_arm_m, float)
        self.roi_quest = None
        a, b = self.policy["initial_fraction"]
        mid = lo + (hi - lo) * 0.5
        span = lambda f: lo + (hi - lo) * f
        P, Q = span(a), span(b)
        initial = [[P[0], P[1], P[2]], [Q[0], Q[1], P[2]], [Q[0], P[1], Q[2]], [P[0], Q[1], Q[2]], mid]
        self.initial = [np.asarray(c) for c in initial if reach.contains(c)]
        self.lock = threading.RLock()
        self.commands = []          # {id, xyz_m, sent_ms, reply}
        self.rows = {}              # id -> admitted arm row (arm-view format)
        self.proposal = None
        self.proposal_seq = 0
        self.estimate = None        # latest fit (revision increments); poll state() for it
        self.revision = 0
        self.fit_error = None
        self.in_flight = False
        self.offsets = []           # server_ms - client_ms samples from polls (headset clock offset)
        self._new_rows = threading.Event()
        self._propose()

    # ---------------------------------------------------------------- proposals
    def _expected(self, xyz):
        return pairing.expectation(list(map(float, xyz)), self.model, self.template)

    def _propose(self):
        done = len(self.commands)
        if done < len(self.initial):
            xyz = self.initial[done]
            why = f"initial spread pose {done + 1}/{len(self.initial)}"
        else:
            xyz, why = self._best_candidate()
        self.proposal_seq += 1
        self.proposal = {"id": f"proposal-{self.proposal_seq}", "xyz_m": np.asarray(xyz).tolist(), "why": why,
                         "issued_ms": self.clock()}

    @staticmethod
    def _J(q):
        """d(world point)/d(left-tangent [rotation, translation]) about the headset origin."""
        return np.hstack([-skew(q), np.eye(3)])

    def _info(self, xyz, T):
        """Information about the 6-dof alignment from one view of the hand at command xyz."""
        p = self._expected(xyz) @ T[:3, :3].T + T[:3, 3]  # world points (chart is about the headset origin)
        s2 = self.policy["view_sigma_m"] ** 2
        H = np.zeros((6, 6))
        for q in p:
            J = self._J(q)
            H += J.T @ J / s2
        # The 25 joints of one view share that view's bias: count a view as ~one measurement's worth.
        return H / len(p)

    def _roi_points_world(self, T):
        if self.roi_quest is not None:
            return self.roi_quest
        roi = self.roi_arm if self.roi_arm is not None else self.candidates
        return roi @ T[:3, :3].T + T[:3, 3]

    def _best_candidate(self):
        est = self.estimate
        if est is None or est.get("conditional_covariance") is None:
            # No usable estimate yet: farthest candidate from what's been visited (spread).
            visited = np.array([c["xyz_m"] for c in self.commands]) if self.commands else np.zeros((0, 3))
            d = np.min(np.linalg.norm(self.candidates[:, None] - visited[None], axis=2), axis=1) if len(visited) else np.ones(len(self.candidates))
            return self.candidates[int(np.argmax(d))], "spread (no usable covariance yet)"
        T = np.asarray(est["T_target_source"])
        C = np.asarray(est["conditional_covariance"])
        H0 = np.linalg.inv(C + 1e-12 * np.eye(6))
        roi = self._roi_points_world(T)
        last = np.asarray(self.commands[-1]["xyz_m"]) if self.commands else self.candidates.mean(0)
        best, score_best = None, np.inf
        for c in self.candidates:
            Cn = np.linalg.inv(H0 + self._info(c, T))
            # Expected mean squared ROI-point uncertainty after this view (A-optimal on the ROI).
            tr = np.mean([np.trace(self._J(q) @ Cn @ self._J(q).T) for q in roi])
            score = tr + self.policy["move_penalty_per_m"] * np.linalg.norm(c - last) * tr
            if score < score_best:
                best, score_best = c, score
        return best, f"most reduces ROI uncertainty (model-predicted ROI sd {np.sqrt(score_best / 3) * 1000:.1f} mm/axis; model is overconfident until calibrated)"

    # ---------------------------------------------------------------- clocks
    def observe_client_clock(self, client_ms):
        """Each headset poll carries its Date.now(); keep recent server-minus-client samples."""
        with self.lock:
            self.offsets = (self.offsets + [self.clock() - float(client_ms)])[-50:]

    def client_offset_ms(self):
        """Smallest recent sample: poll latency only ever inflates server-minus-client."""
        return min(self.offsets) if self.offsets else None

    # ---------------------------------------------------------------- move requests
    def request_move(self, proposal_id, requested_ms, send):
        """Wearer pressed Move. Stale, mismatched or overlapping requests are dropped quietly."""
        with self.lock:
            now = self.clock()
            p = self.proposal
            offset = self.client_offset_ms()
            age = None if offset is None else now - (requested_ms + offset)
            if (p is None or proposal_id != p["id"] or self.in_flight or age is None
                    or age > self.policy["move_request_max_age_ms"] or age < -1000):
                return {"sent": False, "reason": "stale, mismatched, busy or unknown headset clock; ignored"}
            self.in_flight = True
            xyz = list(p["xyz_m"])
            sent_ms = float(requested_ms)  # HEADSET clock, the same clock as admitted rows
        try:
            reply = send(xyz)                      # one attempt; never retried or replayed
            ok = True
        except Exception as e:                     # an unknown outcome is still recorded as sent
            reply, ok = {"error": str(e)}, False
        with self.lock:
            cmd = {"id": f"command-{len(self.commands) + 1}", "xyz_m": xyz, "sent_ms": sent_ms,
                   "sent_clock": "headset Date.now (same clock as admitted rows)", "server_issued_ms": now,
                   "proposal": proposal_id, "reply": reply, "send_ok": ok}
            self.commands.append(cmd)
            self.in_flight = False
            self._propose()
            return {"sent": True, "command": cmd}

    def skip(self, proposal_id):
        with self.lock:
            if self.proposal and proposal_id == self.proposal["id"]:
                self.commands_skipped = getattr(self, "commands_skipped", 0) + 1
                self.initial = [c for c in self.initial if not np.allclose(c, self.proposal["xyz_m"])]
                self.candidates = np.array([c for c in self.candidates if not np.allclose(c, self.proposal["xyz_m"])])
                self._propose()
            return self.proposal

    # ---------------------------------------------------------------- observations
    def ingest(self, rows):
        """Admitted arm-role rows from arm-view (any order, duplicates ignored)."""
        n = 0
        with self.lock:
            for r in rows:
                if r.get("kind") == "hand" and r.get("role") == "arm" and r.get("admission", {}).get("accepted") \
                        and r["id"] not in self.rows:
                    self.rows[r["id"]] = r; n += 1
        if n:
            self._new_rows.set()
        return n

    def _paired_rows(self):
        """Attach each admitted row to the latest command sent before it; group by Ready window."""
        out = []
        sent = sorted(self.commands, key=lambda c: c["sent_ms"])
        for r in self.rows.values():
            t = r["clocks"]["wallclock_ms"]
            before = [c for c in sent if c["sent_ms"] <= t]
            if not before:
                continue
            c = before[-1]
            window = f"{r['session']}/{r['admission']['ready_at_ms']}"
            out.append({
                "id": r["id"], "session": r["session"], "reference": r["reference"], "source": r.get("source", {}),
                "command": {"id": c["id"], "frame": "arm-command", "xyz_m": c["xyz_m"]},
                "view": {"id": window, "direction_group": window},
                "clocks": {"basis": "wallclock-ms", "sample_ms": t},
                "joints": [{"name": j["name"], "position_m": j["position_m"]} for j in r["joints"]],
            })
        # a Ready window must belong to exactly one command: keep only rows of its first command
        first = {}
        for o in sorted(out, key=lambda o: o["clocks"]["sample_ms"]):
            first.setdefault(o["view"]["id"], o["command"]["id"])
        return [o for o in out if first[o["view"]["id"]] == o["command"]["id"]]

    def refit_once(self):
        with self.lock:
            rows = self._paired_rows()
        commands = {r["command"]["id"] for r in rows}
        if len(commands) < self.policy["min_commands_for_fit"]:
            return None
        rows.sort(key=lambda r: r["clocks"]["sample_ms"])
        try:
            pairs, _ = pairing.make_pairs(rows, self.model, self.template, self.noise)
            est = alignment.solve_pairs(pairs, max_iterations=self.policy["max_iterations"])
        except Exception as e:  # keep the previous fit; report the problem
            with self.lock:
                self.fit_error = str(e)
            return None
        with self.lock:
            self.revision += 1
            est = {k: est[k] for k in ("T_target_source", "conditional_covariance", "status", "nullity",
                                       "rms_m", "pair_count", "iterations")}
            est.update(revision=self.revision, commands=len(commands), views=len({r["view"]["id"] for r in rows}),
                       note="T_target_source = T_quest_armbase (arm command frame -> headset local-floor)")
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
            prop = copy.deepcopy(self.proposal)
            if prop and self.estimate:
                T = np.asarray(self.estimate["T_target_source"])
                pts = self._expected(prop["xyz_m"]) @ T[:3, :3].T + T[:3, 3]
                prop["predicted_joints_quest_m"] = dict(zip(self.template["names"], pts.tolist()))
            return {"format": "labspace-arm-conductor-state-v1", "proposal": prop, "estimate": copy.deepcopy(self.estimate),
                    "fit_error": self.fit_error, "in_flight": self.in_flight, "commands": copy.deepcopy(self.commands),
                    "admitted_rows": len(self.rows), "reach": {"A": self.reach.A.tolist(), "b": self.reach.b.tolist()}}


def nominal(resource=None, cad=None, config=None):
    """The current rough model: arm-synthetic example config + empirical template (Dana: fine for testing)."""
    config, _ = generate.read(Path(config) if config else generate.HERE / "example.json")
    template = generate.prepare_template(
        Path(resource) if resource else generate.ROOT / "vantage/resources/vantage-20261207-conditional.json",
        Path(cad) if cad else generate.ROOT / "demo/lab-transfer/nominal-arm-hand-20261205.json")
    model = {k: copy.deepcopy(config[k]) for k in ["firmware_ik", "physical_fk", "T_tool_hand"]}
    return config, model, template, copy.deepcopy(config["noise"])
