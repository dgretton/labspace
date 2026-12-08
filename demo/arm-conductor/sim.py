"""Simulated arm + arm-view for exercising the conductor without hardware.

On each send, the 'arm' moves (truth = arm-synthetic's hand_pose: physical FK, mount, smooth
distortion, T_vr_base) and the 'wearer' presses Ready: one admitted window of rows in the arm-view
row format appears, with a per-view bias (viewing-direction error) plus jitter.
"""

from __future__ import annotations

import uuid

import generate
import numpy as np


class SimArmView:
    def __init__(
        self,
        config,
        template,
        *,
        seed=0,
        view_bias_m=0.012,
        jitter_m=0.002,
        samples=20,
        clock=None,
        headset_offset_ms=3456.0,
    ):
        self.config, self.template = config, template
        self.rng = np.random.default_rng(seed)
        self.view_bias_m, self.jitter_m, self.samples = view_bias_m, jitter_m, samples
        self.session = "sim-" + uuid.uuid4().hex[:8]
        self.reference = {"id": "sim-reference", "type": "local-floor", "generation": 0}
        self.t = 1.8e12
        self.clock = clock
        self.pending = []
        self.headset_offset_ms = (
            headset_offset_ms  # headset Date.now = windflower time - offset
        )

    def now(self):
        return self.t

    def send(self, xyz):
        pose, _ = generate.hand_pose(np.asarray(xyz), self.config)
        pts = self.template["points"] @ pose[:3, :3].T + pose[:3, 3]
        bias = self.rng.normal(0, self.view_bias_m / np.sqrt(3), 3)
        rot = self.rng.normal(
            0, self.view_bias_m / 0.15 / np.sqrt(3), 3
        )  # small view-dependent tilt
        R = generate.Rotation.from_rotvec(rot).as_matrix()
        c = pts.mean(0)
        self.t += 3000
        ready = self.t
        for k in range(self.samples):
            self.t += 100
            obs = (
                (pts - c) @ R.T
                + c
                + bias
                + self.rng.normal(0, self.jitter_m, pts.shape)
            )
            self.pending.append(
                {
                    "format": "labspace-arm-joints-v1",
                    "kind": "hand",
                    "role": "arm",
                    "id": uuid.uuid4().hex,
                    "session": self.session,
                    "reference": self.reference,
                    "source": {"kind": "sim"},
                    "clocks": {"wallclock_ms": self.t - self.headset_offset_ms},
                    "admission": {
                        "accepted": True,
                        "ready_at_ms": ready - self.headset_offset_ms,
                    },
                    "joints": [
                        {"name": n, "position_m": p.tolist()}
                        for n, p in zip(self.template["names"], obs)
                    ],
                }
            )
        return {"status": "simulated move", "xyz": list(xyz)}

    def drain(self):
        out, self.pending = self.pending, []
        return out
