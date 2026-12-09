# Numerical placement gates

`DeclaredSiteGates` connects Labspace's hand-fiducial calculations to the generic
[reconciler](../reconcile/README.md). It computes shape and stillness from explicitly
grouped raw windows and calls the existing [declared-site scorer](../vantage/README.md)
with the configured template, sites and shared-error model. It emits claim events
and numerical diagnostics. It does not capture, segment, select associations, write
Nestbox inputs or execute plans.

```python
from reconcile import Journal, Reconciler
from reconcile_plugins.declared_sites import GATES, DeclaredSiteGates

# config contains wire, sites and noise; policy is explicitly supplied by the app.
# placements = [{"id": "placement-1", "rows": [original_hand_row, ...]}, ...]
report = DeclaredSiteGates(config, policy).evaluate(placements)
declaration = {
    "entities": {
        p["id"]: {"options": list(config["sites"]), "required_gates": GATES}
        for p in placements
    },
    "unmatched_before_ask": 2,
    "max_prompts_per_context": 1,
}
with Journal("new-beliefs.jsonl") as journal:
    core = Reconciler(declaration, journal=journal)
    core.submit(report["context_event"])
    for event in report["events"]:
        core.submit(event)
    beliefs, proposals = core.snapshot(), core.plans()
```

The policy requires exactly `id`, `minimum_samples`, `minimum_span_ms`, `window_ms`,
`maximum_gap_ms`, `shape_rms_m`, `joint_residual_m`, `spread90_m` and
`latest_displacement_m`. Time thresholds are browser-monotonic milliseconds;
distances are metres. There is no default physical calibration. The existing
arm/dock Ready policy retains its scope; this adapter does not enable those
thresholds on the Vantage capture page or replace operator Ready.

All 25 joints enter each fixed-scale proper rigid shape fit. Stillness uses
coordinatewise medians, per-joint 90th-percentile displacement and latest
displacement, matching the browser calculation. Missing span/count or a gap yields
an unknown stillness gate. Failed shape/stillness prevents assignment scoring.
Supplied `site_id` and `admission` hints do not substitute for the calculations.
Covariance follows the explicit configured joint order, including its shared terms.
Within-window scatter is not divided by sample count to invent precision.

The scorer retains its existing six-candidate/80-evaluation bounds and provisional
residual/margin heuristics. Every competitor must converge. All configured sites
remain alternatives; ambiguity, a joint unmatched result or nonconvergence cannot
declare a particular placement absent or identify which placement is wrong. Site
configuration warnings and both policies accompany the report.

**Estimator consistency remains unknown.** A supported assignment is a hypothesis,
never a confirmed placement or commit proposal through this adapter. The next
integration must bind that gate to a current Nestbox estimate and its exact inputs;
geometry agreement is not a substitute. This module never supplies a passing
scripted consistency gate or a physical-confidence percentage.

## Sources, bounds and current integration limit

Inputs are one to three caller-selected placement windows, at most 64 original
`labspace-vantage-acquisition-v1` hand-fiducial rows each and 2 MiB serialized in
total. Each window retains one source handle, browser clock origin, visible state,
interruption count, session and local-floor reference. All placements share that
reference context and have disjoint source IDs. Emulated, malformed, collapsed or
consecutively identical whole-hand poses refuse. Missing rows are not fabricated.
The caller is responsible for reading and verifying the original packet receipts
and selecting complete windows; this function is not an archive watcher.

Configuration and policy are copied and hashed. Reports retain input hashes,
original source IDs, context, metrics and candidate scores. Every placement claim
carries the **whole joint assignment's source set**, because its result depends on
the other placements. These events are correlated interpretations, not independent
observations. Deterministic IDs make an identical report idempotent in the journal;
the report's canonical input hash is not a hash of the original packet bytes.
Budgets are serialized-content limits, not heap or latency guarantees.

The source-session field is a boundary of this raw-window adapter and the current
local core, not the lifetime of the future application domain. Continuous reference
management and the bound-estimate connection remain integration work. The separate
[observation queue](../observation_ingest/README.md) now verifies receipts and
delivers explicitly modelled raw points through the real Nestbox API; it does not
yet connect this plugin's reports or supply a current-estimate consistency gate.
The [2D/VR belief viewer](../reconcile_view/README.md) now
shows the persisted hypotheses and unresolved gates without selecting claims or
placing objects. Existing acquisition pages are
unchanged. No Nestbox, provider, motion or hardware implementation is added here.

Run the focused checks from the repository root:

```sh
python -m pytest -q reconcile_plugins/test_declared_sites.py reconcile/test_core.py
```

Tests use new synthetic coordinates, including distant origins, and the real
browser gate for numerical parity. One empirical-model synthetic case refuses
because a competitor reaches its bound; a separate explicitly isotropic synthetic
model tests the supported path. Neither is physical validation or an old-data fit.
