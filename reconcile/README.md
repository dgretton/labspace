# Independent reconciliation

**December 10 direction and implementation:** [posterior reconciliation](POSTERIOR.md)
now supplies independent generative inference, provisional interpretations and a
one-way Nestbox selection adapter. It does not require agreement with Nestbox's
current fit. Ambiguity and late unrelated inputs do not prevent best-effort progress.
This supersedes the older mandatory-consistency-gate plan below. The remaining
sections describe the existing gate-event reducer and its historical integration.

## Gate-event component

This package owns declared options, immutable input events, revisable beliefs and
**decision proposals**. It has no Labspace domain imports and executes no action.
Shape/settling/site/estimator-consistency calculations belong to domain adapters;
Nestbox remains the estimator. `test_core.py` enforces a strict import allowlist,
including rejection of dynamic import escapes. Domain examples live next door in
`reconcile_examples/`. The [numerical placement plugin](../reconcile_plugins/README.md)
now supplies shape, stillness and declared-site gate results from explicit raw
windows. Estimator consistency remains unknown, so its assignments stay hypotheses.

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

The [read-only state viewer](../reconcile_view/README.md) observes this journal
without taking its writer lock. `decode_journal` validates complete framing, and
`Reconciler.from_events` reconstructs a detached state through the same reducer,
without attaching a writer or executing effects. Partial or invalid history is
never exposed as a newer valid snapshot.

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
ask proposals are not delivered prompts. The numerical plugin is separate from
these scripted scenarios. The 2D/VR viewer now exposes its persisted hypotheses;
live input/estimate binding and continuous app integration remain to be built. The
bounded shared demo already
composes arm/Vantage rendering in one reference; it is not the completed VR app.

## Nestbox application boundary and continuous operation

Dana's December 8 Addendum 2 supersedes the earlier integration wording. Labspace
uses the **Nestbox application API**, not substrate channel operations. The configured
`nestbox.correspondence.CorrespondenceClient` accepts unlabelled observations and
plain correspondence proposals and exposes the inputs/current decision. See the
[Nestbox API README](../../nestbox-ng/nestbox/net/README.md).

Local proposers perform gates/segmentation and can submit source-asserted claims.
The domain reconciler is one exclusive responsibility under an existing Nestbox
lease, with configured eligible nodes and the workstation as the normal choice.
There is no placement policy or second reconciliation layer. It reads all permitted
inputs, decides which associations are supported, and writes a complete selection.
Unresolved alternatives stay pending/prompt state here. Withdrawing an association
omits it from the next selection; no informed-retract/horizon or removal-history
machinery is needed. Retention is the declared custody default, indefinite in dev.
Core plans remain proposals; they do not themselves write selections or execute actions.

The application domain persists across headset presence, connection loss and XR
reference changes. A new reference is a new frame to align, not the end of the lab.
The future live driver keeps waiting, shows stale/disconnected state, appends locally
when offline, and synchronizes on return. The source's acquisition-session label,
where available, is provenance only. Existing bounded demo pages retain their own
session controls; this direction does not silently change those collectors.

Live backend integration, the numerical plugin's input/consistency binding,
continuous domain synchronization and the chaos-restart development script remain
to be built. Chaos restart is development
tooling, not a provider requirement. Arm-side issue-time freshness dropping is a
separate Labspace/arm integration detail; this core supplies no execution guarantee,
command replay, authority protocol or physical action. No new hardware activity is
authorized by the software direction. The desired-position inverse also remains
separate from generic Nestbox alignment.
