"""Idealized Vantage wireframe from 20 guided stylus points (+ hand fiducial clips), Claude 2026-12-07.

Guide order (vantage-guide-20261207.json): 1-4 enclosure front TL,TR,BR,BL; 5-6 enclosure back-left T,B;
7-8 windshield top L,R; 9-10 fold R,L; 11-12 face bottom L,R; 13-16 opening TL,TR,BR,BL; 17-20 deck FL,FR,BR,BL.
Historical page guide labels are mapped explicitly; append-only selection decisions are honoured.
Duplicate active labels are refused; raw observations are never overwritten.

Frame: up from the deck normal + the box's vertical edges; right from all left->right edges (made orthogonal to up);
front = right cross up, making a proper right-handed frame. Everything idealized in that frame:
box = axis-aligned prism; front face = two panels whose edges run along x; opening and deck = x-aligned rectangles.

  python3 vantage/author.py RUN TIP.json [--png out.png] [--output out.json]
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from model import JOINTS, fit, hand_points, load_clips

NAMES = fit.DIVOTS

GUIDE = [
    "box_FTL",
    "box_FTR",
    "box_FBR",
    "box_FBL",
    "box_BTL",
    "box_BBL",
    "face_TL",
    "face_TR",
    "fold_R",
    "fold_L",
    "face_BL",
    "face_BR",
    "open_TL",
    "open_TR",
    "open_BR",
    "open_BL",
    "deck_FL",
    "deck_FR",
    "deck_BR",
    "deck_BL",
]


def unit(v):
    return v / np.linalg.norm(v)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("tip")
    ap.add_argument("--png")
    ap.add_argument("--output", required=True)
    ap.add_argument("--accept-needs-review-tip", action="store_true")
    ap.add_argument(
        "--exclude",
        nargs="*",
        default=[],
        help="points left out of the fit (still reported)",
    )
    a = ap.parse_args()
    if Path(a.output).exists() or (a.png and Path(a.png).exists()):
        raise ValueError("Choose new output paths; originals are never replaced")
    journal, rec = fit.read_journal(a.run)
    selected, observations = fit.point_observations(
        journal,
        rec,
        a.tip,
        use_plane=True,
        accept_needs_review_tip=a.accept_needs_review_tip,
    )
    by_label = {r["feature"]: x for r, x in zip(selected, observations, strict=True)}
    P = {}
    for k, name in enumerate(GUIDE):
        lab = NAMES[k] if k < 4 else f"plane-{k - 3}"
        if lab in by_label:
            P[name] = by_label[lab]
    missing = [n for n in GUIDE if n not in P]
    print(f"{len(P)}/20 points" + (f"; missing {missing}" if missing else ""))

    if missing:
        raise ValueError("All twenty guide points required")
    if set(a.exclude) - {"deck_BR"}:
        raise ValueError(
            "This authoring profile only supports the supplied deck_BR exclusion"
        )

    # --- frame
    EXCL = set(a.exclude)
    deck = np.array(
        [P[n] for n in ("deck_FL", "deck_FR", "deck_BR", "deck_BL") if n not in EXCL]
    )
    dn = np.linalg.svd(deck - deck.mean(0))[2][2]
    dn *= np.sign(dn[1])
    ups = [dn] + [
        unit(P[t] - P[b])
        for t, b in (
            ("box_FTL", "box_FBL"),
            ("box_FTR", "box_FBR"),
            ("box_BTL", "box_BBL"),
        )
    ]
    for i, v in enumerate(ups):
        print(
            f"  up estimate {i}: tilt vs deck normal {np.degrees(np.arccos(np.clip(v @ dn, -1, 1))):.2f} deg"
        )
    u = unit(np.mean(ups, 0))
    pairs = [
        ("box_FTL", "box_FTR"),
        ("box_FBL", "box_FBR"),
        ("face_TL", "face_TR"),
        ("fold_L", "fold_R"),
        ("face_BL", "face_BR"),
        ("open_TL", "open_TR"),
        ("open_BL", "open_BR"),
        ("deck_FL", "deck_FR"),
        ("deck_BL", "deck_BR"),
    ]
    pairs = [(l, r) for l, r in pairs if l not in EXCL and r not in EXCL]
    rs = [unit(P[r] - P[l]) for l, r in pairs]
    rr = unit(np.mean(rs, 0))
    rr = unit(rr - (rr @ u) * u)
    for (l, r), v in zip(pairs, rs):
        print(
            f"  {l[:-2]:6s} L->R off parallel {np.degrees(np.arccos(np.clip(unit(v - (v @ u) * u) @ rr, -1, 1))):.2f} deg"
        )
    b = np.cross(
        rr, u
    )  # right-handed: x right, y up, z toward the FRONT (a z_back frame would be a mirror image)
    assert (P["box_BTL"] - P["box_FTL"]) @ b < 0, (
        "front/back sign inconsistent with right-handed frame"
    )
    o = P["box_FBL"]
    F = np.column_stack([rr, u, b])  # world = o + F @ local
    L = {n: F.T @ (p - o) for n, p in P.items()}
    m = lambda names, i: float(
        np.mean([L[n][i] for n in names if n not in EXCL] or [L[n][i] for n in names])
    )

    # --- idealized parameters (local: x right, y up, z front; right-handed), metres
    xL, xR = (
        m(["box_FTL", "box_FBL", "box_BTL", "box_BBL"], 0),
        m(["box_FTR", "box_FBR"], 0),
    )
    yB, yT = (
        m(["box_FBL", "box_FBR", "box_BBL"], 1),
        m(["box_FTL", "box_FTR", "box_BTL"], 1),
    )
    zF, zK = (
        m(["box_FTL", "box_FTR", "box_FBR", "box_FBL"], 2),
        m(["box_BTL", "box_BBL"], 2),
    )
    prof = {
        k: (
            m(
                [
                    f"{k}_L" if k == "fold" else f"face_{k[0]}L",
                    f"{k}_R" if k == "fold" else f"face_{k[0]}R",
                ],
                1,
            ),
            m(
                [
                    f"{k}_L" if k == "fold" else f"face_{k[0]}L",
                    f"{k}_R" if k == "fold" else f"face_{k[0]}R",
                ],
                2,
            ),
        )
        for k in ("T", "fold", "B")
    }
    fxL = m(["face_TL", "fold_L", "face_BL"], 0)
    fxR = m(["face_TR", "fold_R", "face_BR"], 0)
    oxL, oxR = m(["open_TL", "open_BL"], 0), m(["open_TR", "open_BR"], 0)
    oT = (m(["open_TL", "open_TR"], 1), m(["open_TL", "open_TR"], 2))
    oB = (m(["open_BL", "open_BR"], 1), m(["open_BL", "open_BR"], 2))
    dxL, dxR = m(["deck_FL", "deck_BL"], 0), m(["deck_FR", "deck_BR"], 0)
    dzF, dzK = m(["deck_FL", "deck_FR"], 2), m(["deck_BL", "deck_BR"], 2)
    dy = m(["deck_FL", "deck_FR", "deck_BR", "deck_BL"], 1)

    ideal = {
        "box_FTL": (xL, yT, zF),
        "box_FTR": (xR, yT, zF),
        "box_FBR": (xR, yB, zF),
        "box_FBL": (xL, yB, zF),
        "box_BTL": (xL, yT, zK),
        "box_BBL": (xL, yB, zK),
        "box_BTR": (xR, yT, zK),
        "box_BBR": (xR, yB, zK),
        "face_TL": (fxL, *prof["T"]),
        "face_TR": (fxR, *prof["T"]),
        "fold_L": (fxL, *prof["fold"]),
        "fold_R": (fxR, *prof["fold"]),
        "face_BL": (fxL, *prof["B"]),
        "face_BR": (fxR, *prof["B"]),
        "open_TL": (oxL, *oT),
        "open_TR": (oxR, *oT),
        "open_BR": (oxR, *oB),
        "open_BL": (oxL, *oB),
        "deck_FL": (dxL, dy, dzF),
        "deck_FR": (dxR, dy, dzF),
        "deck_BR": (dxR, dy, dzK),
        "deck_BL": (dxL, dy, dzK),
    }
    ideal = {k: np.array(v) for k, v in ideal.items()}
    print("residuals measured - idealized (mm):")
    res = {}
    for n in GUIDE:
        if n in L:
            d = (L[n] - ideal[n]) * 1000
            res[n] = float(np.linalg.norm(d))
            print(f"  {n:8s} {np.round(d, 1)}  |{res[n]:.1f}|")
    print(
        f"box {1000 * (xR - xL):.0f} W x {1000 * (yT - yB):.0f} H x {abs(1000 * (zK - zF)):.0f} D mm; deck {1000 * (dxR - dxL):.0f} x "
        f"{abs(1000 * (dzK - dzF)):.0f} mm at {1000 * (dy - yB):.0f} mm above box bottom; opening {1000 * (oxR - oxL):.0f} wide"
    )

    edges = [
        ("box_FTL", "box_FTR"),
        ("box_FTR", "box_FBR"),
        ("box_FBR", "box_FBL"),
        ("box_FBL", "box_FTL"),
        ("box_BTL", "box_BTR"),
        ("box_BTR", "box_BBR"),
        ("box_BBR", "box_BBL"),
        ("box_BBL", "box_BTL"),
        ("box_FTL", "box_BTL"),
        ("box_FTR", "box_BTR"),
        ("box_FBR", "box_BBR"),
        ("box_FBL", "box_BBL"),
        ("face_TL", "face_TR"),
        ("face_TL", "fold_L"),
        ("fold_L", "face_BL"),
        ("face_TR", "fold_R"),
        ("fold_R", "face_BR"),
        ("face_BL", "face_BR"),  # fold line itself omitted (Dana)
        ("open_TL", "open_TR"),
        ("open_TR", "open_BR"),
        ("open_BR", "open_BL"),
        ("open_BL", "open_TL"),
        ("deck_FL", "deck_FR"),
        ("deck_FR", "deck_BR"),
        ("deck_BR", "deck_BL"),
        ("deck_BL", "deck_FL"),
    ]
    W = {k: (o + F @ v) for k, v in ideal.items()}
    out = {
        "frame": {
            "origin_m": o.tolist(),
            "x_right": rr.tolist(),
            "y_up": u.tolist(),
            "z_front": b.tolist(),
            "space": "WebXR local-floor of this session",
        },
        "points_local_m": {k: v.tolist() for k, v in ideal.items()},
        "points_world_m": {k: v.tolist() for k, v in W.items()},
        "segments": [[a_, b_] for a_, b_ in edges],
        "residual_mm": res,
        "run": a.run,
        "tip": a.tip,
    }

    # --- hand fiducial template: complete clips only; no CAD or anatomical fit.
    rows = [r for r in rec if r.get("kind") == "hand_fiducial"]
    if rows:
        _, _, clips = load_clips(a.run)
        selected_ids = {i for clip in clips for i in clip["record_ids"]}
        rows = [r for r in rows if r["id"] in selected_ids]
        if {r["site_id"] for r in rows} != {"vantage-nest-17-front"} or len(
            {str(r["source"]) for r in rows}
        ) != 1:
            raise ValueError("One explicitly selected template site/source required")
        if any(
            r["session"] != selected[0]["session"]
            or r["reference"] != selected[0]["reference"]
            for r in rows
        ):
            raise ValueError("Hand fiducial template and probe reference differ")
        med = np.median([hand_points(r) for r in rows], axis=0)
        out["hand_fiducial"] = {
            "rows": len(rows),
            "clips": len({r["clip_id"] for r in rows}),
            "joints_local_m": {
                name: (F.T @ (point - o)).tolist()
                for name, point in zip(JOINTS, med, strict=True)
            },
        }
    out.update(
        format="labspace-vantage-geometry-v1",
        units="m",
        reference=selected[0]["reference"],
        session=selected[0]["session"],
        source_record_ids=[r["id"] for r in selected] + [r["id"] for r in rows],
        source_sha256=fit.digest(a.run),
        tip_sha256=fit.digest(a.tip),
        excluded_features=a.exclude,
        tip_decision=fit.tip_decision(
            journal, selected, a.tip, a.accept_needs_review_tip
        ),
        uncertainty="unavailable",
        accepted_for_motion=False,
        note="Idealization of the same touches, not independent truth; template reuses this same reference",
    )
    out["revision"] = hashlib.sha256(
        json.dumps(out, sort_keys=True).encode()
    ).hexdigest()
    if a.output:
        with Path(a.output).open("x") as output:
            output.write(json.dumps(out, indent=1, allow_nan=False) + "\n")
        print("saved", a.output)
    if a.png:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        fig = plt.figure(figsize=(16, 6))
        for i, (e, az) in enumerate([(20, -60), (0, -90), (90, -90)]):
            ax = fig.add_subplot(1, 3, i + 1, projection="3d")
            for a_, b_ in edges:
                p, q = ideal[a_] * 1000, ideal[b_] * 1000
                ax.plot([p[0], q[0]], [p[2], q[2]], [p[1], q[1]], "k-", lw=1)
            for n, v in L.items():
                ax.scatter(v[0] * 1000, v[2] * 1000, v[1] * 1000, c="r", s=8)
            if "hand_fiducial" in out:
                J = (
                    np.array(list(out["hand_fiducial"]["joints_local_m"].values()))
                    * 1000
                )
                ax.scatter(J[:, 0], J[:, 2], J[:, 1], c="m", s=4)
            ax.set_xlabel("x right")
            ax.set_ylabel("z front")
            ax.set_zlabel("y up")
            ax.view_init(e, az)
            ax.set_box_aspect((xR - xL, abs(zK - zF), yT - yB))
        plt.tight_layout()
        plt.savefig(a.png, dpi=80)
        print("saved", a.png)


if __name__ == "__main__":
    main()
