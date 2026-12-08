# Reconciliation core skeleton

This package owns declared options, immutable input events, revisable beliefs and
**decision proposals**. It has no Labspace domain imports and executes no action.
Shape/settling/site/estimator-consistency calculations belong to domain adapters;
Nestbox remains the estimator. `test_core.py` enforces a strict import allowlist,
including rejection of dynamic import escapes. Domain examples live next door in
`reconcile_examples/`.

A declaration names entities, their allowed options and required gates, plus an
explicit prompt budget. `Reconciler.submit` accepts context changes, candidate
claims, explicit withdrawals and scoped absence observations. Each claim names its
original sources and context (session/reference/generation), with pass/fail/unknown
gate outcomes for declared options. IDs deduplicate exact events; conflicting reuse
refuses. Unknown options/gates and cross-reference relabelling refuse. Leaving a
competing option untested cannot make another option win.

States are unknown, hypothesised, confirmed, stale, conflicting and absent.
**Confirmed means one option passed the supplied declared gates**, not proof of
physical identity or calibrated confidence. Competing passes, missing gates and
failed consistency remain unresolved. A contradictory claim is held; it does not
silently overwrite the prior committed interpretation. Explicit withdrawal can
retire that interpretation before a replacement. A changed reference stales prior
beliefs and proposes retracting their committed claims. Missing tracking is not an
absence observation. A domain adapter must supply the actual basis for any scoped
absence; this kernel cannot establish it from a timeout.

`plans()` exposes stable-ID commit, hold, retract, observe and ask proposals;
`snapshot()` exposes each entity's status, evidence, last option and what is missing.
Only a **confirmed** status is eligible for a current placement. A retained option
in another status is historical context. No device command, prompt delivery, raw
capture or solver edit is executed. A future application driver must bind proposal
IDs to its effect records and the original context; simply iterating plans after
resume is not an effect-execution protocol. There is no background owner.

Unmatched attempts can propose one specific configuration/placement check under
the declared budget. Replaying the same source set does not advance that counter.
Distinct source sets are interaction attempts, **not statistically independent
votes**. More correlated data does not acquire a confidence percentage here.
Observation proposals name missing gates; viewpoint optimization and the complete
next-observation chooser remain future work.

## Local persistence and resume

```python
from reconcile import Journal, Reconciler

with Journal("example-evidence.jsonl") as journal:
    core = Reconciler(declaration, journal=journal)
    core.submit(event)  # validates on a detached reducer before writing
    state, proposals = core.snapshot(), core.plans()
```

The POSIX journal holds one nonblocking OS writer lock, flushes/fsyncs each accepted
line and binds the exact declaration. Reopening reduces the same events into the
same state and proposals without executing effects. Changed declarations, an
incomplete tail, a sequence gap or a failed write refuse; there is no silent tail
repair or compatibility migration. Failed writes can leave bytes on disk: inspect
them rather than assuming no event was written. The journal becomes unusable after
such an unresolved write. This is a local research file, not managed authorization,
custody, protected storage or a qualified all-platform crash-recovery service.

Default reducer/journal limits are 10,000 events and 8 MiB serialized content,
configurable by their owner. The reducer counts declaration/event bytes; the journal
also counts its framing. Limits are not heap or latency guarantees. Exhaustion
refuses before changing the in-memory belief; closing releases the writer lock.
No periodic compaction, infinite archive, automatic capture or restart is added.

## Scenario harness

From the repository root, using the existing environment:

```sh
python -m reconcile_examples.scenarios \
  --recorded-run /path/to/lab-vantage-align-live-20261207 \
  --synthetic-run /path/to/generated-synthetic-data \
  --config vantage/resources/vantage-20261207-conditional.json \
  --output /path/to/NEW-SCENARIO-OUTPUT
python -m pytest -q reconcile/test_core.py
```

The first seven scenarios use selected source/reference bindings from the recorded
session and a synthetic generator row. Declared options come from the configuration,
never just from the observed hints. Recorded observations keep unknown gates and
therefore remain unconfirmed. The synthetic supported/off-target/ambiguous and
absence cases inject **labelled scripted gate outcomes** to exercise the reducer;
they do not recompute archived fits or pretend to test the perception gates. A
reference-change scenario is also explicitly synthetic. Resume checks compare
state and proposal IDs, not replayed effects.

Output includes state/evidence/waiting fields, proposals, scripted-step count,
reducer time, ask-proposal count and confirmed-wrong count against the scripted
oracle. Zero wrong confirmations in this small harness is not an estimate of the
live confidently-wrong rate. Reducer time is not acquisition/resolution latency;
ask proposals are not delivered prompts. Live gate plugins, the 2D/VR state view,
arm/Vantage composition in one reference and autonomous app integration remain to
be built. This is the requested separated core and harness starting point, not the
completed VR app.

## Observation and claim streams

Dana's December 8 update makes the application curator write correspondence claims
separately from unlabelled observations. Nestbox now supplies the bounded generic
[record/join foundation](../../nestbox-ng/nestbox/net/README.md): group/range
references, exact definition binding, informed removals, role-gated selection and
pending/conflict status. A core proposal still executes no write. The domain driver
must retain its original source/context and record actual authorized effects.

The bounded reference deployment still needs the new log/curator-lease/retention
support, and this core is not yet connected to it. Do not substitute local belief
JSON, a fixed publisher epoch or a fake substrate for that deployment. Existing
raw demo pages remain separately scoped collectors while the application path is
implemented; their direct solver route is not the new managed app architecture.
