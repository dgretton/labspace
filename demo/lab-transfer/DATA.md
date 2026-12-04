# Demo records and critique of the proposed data model

The separation of physical things, observations and estimates is a good start.
Keep it, but add explicit configuration/selection decisions and model definitions.
The following corrections matter now; a distributed storage implementation does
not belong on this demo's critical path.

1. **Immutable bytes do not make interpretation a grow-only set.** Union is useful
   for deduplicating acquired records. It does not resolve two incompatible deck
   selections, overlapping placement claims, competing calibrations or a revoked
   input. Store those decisions as records too. For this demo, one named operator
   selects the configuration, referencing its predecessor. Preserve conflicts
   and refuse dependent use until resolved. Materialized current-value indexes
   are fine; they must name the decision/revision they materialize. Do not use
   wall-clock last-writer-wins to choose physical truth.
2. **Missing data can invalidate an answer.** A missing reset, mounting change or
   calibration dependency can leave a confidently wrong answer, not merely a
   wider covariance. Report the source coverage/frontier, missing dependencies,
   age and validity of the particular answer. Even adding valid data can move
   the estimate, reveal another mode or change a nonlinear covariance. A local
   replica cannot promise it has all remote evidence. Return absent, incomplete
   or ambiguous when required context is unavailable.
3. **Nominal CAD is not a calibrated measurement.** A printed dimension is a design
   definition; assembly seating, print scale, flex and tracked landmark offsets
   are additional facts/assumptions. Neither ±0.3 mm for CAD nor ±1–2 cm for a poke
   is established by the supplied evidence. State uncertainty as unavailable or
   label a justified modeling assumption explicitly. A residual cannot reliably
   reveal a common bias that the other free variables absorb. Printed anatomical
   geometry does not identify Meta's inferred joint centers.
4. **Separate raw observations from their interpretations.** Retain original
   coordinates, joint names, times/clock domains, reference resets, source context
   and source-provided uncertainty. Put the chosen likelihood/noise model in an
   immutable, revisable model definition; an interpretation refers to both.
   Superseding an interpretation neither erases acquisition history nor supplies
   independent evidence. Tip/template/SLAM calibration shared across observations
   creates shared error. Keep the shared variables or a sufficient joint
   representation; many tiny independent per-point covariances are not a substitute.
5. **Some estimates are durable records.** Scratch optimizer state and disposable
   display caches can be discarded. Issued query answers, published revisions,
   calibration selections and estimates used to plan a move must remain auditable.
   Save their exact selected evidence, model/configuration, solver/code version,
   relevant seed/convergence status, query time and output. A newer fit does not
   mutate an earlier answer. Raw evidence plus code alone may not reproduce an
   answer if configuration, numerical execution or dependency availability differs.
6. **Placements, references and estimates are different revisions.** An operator
   can declare a new mounting/placement now. Record its effective interval and
   uncertainty about the transition separately from receipt time. A headset reset
   makes a new reference context; restarting an estimator makes a new generation.
   Neither proves a physical bump. Future change detection may propose alternatives,
   but there is no bump implementation in this demo. Preserve uncertain boundaries
   instead of silently choosing or averaging placements.
7. **Hashes provide integrity, not access or availability.** A SHA-256 blob address
   does not authorize reading it, promise a surviving copy, or make metadata public.
   Eagerly replicating envelopes can reveal personal motion and participation.
   Scope metadata and blobs under the same relevant access/retention policy.
   Small records inline and large raw captures in bounded immutable chunks is a
   reasonable local format. Separate content identity from observation identity:
   identical payloads can be distinct acquisitions, while a retry is the same one.
8. **Two vague queries are insufficient.** Use explicit `target`, `source`, time,
   configuration/placement and required coverage. Keep inspectable provisional
   state separate from an accepted result for a particular use. An observation
   index is a separate authorized history query, with pagination/coverage, not a
   side effect of reading an output transform. Motion also needs reachability,
   approach geometry and domain checks; a coordinate transform is not a trajectory.

## Existing Nestbox work to preserve

The local nestbox-ng [glossary](https://github.com/dgretton/nestbox-ng/blob/4c49b36868512965d716338e3c68db6e78d81930/docs/GLOSSARY.md) already
distinguishes observations, interpretations, working evidence, model constraints,
environment records and estimate snapshots. Its [conventions](https://github.com/dgretton/nestbox-ng/blob/4c49b36868512965d716338e3c68db6e78d81930/docs/CONVENTIONS.md)
specify transform direction, units and shared calibration dependence. The
[snapshot profile](https://github.com/dgretton/nestbox-ng/blob/4c49b36868512965d716338e3c68db6e78d81930/docs/design/estimate-snapshot-wire.md) separates
inspection from acceptance and exposes uncertainty/observability/optimization status.
These are better starting points than a new generic “best current” API.

Its [contribution](https://github.com/dgretton/nestbox-ng/blob/4c49b36868512965d716338e3c68db6e78d81930/nestbox/net/contributions.py) and
[publication](https://github.com/dgretton/nestbox-ng/blob/4c49b36868512965d716338e3c68db6e78d81930/nestbox/net/publications.py) interfaces already
separate stable evidence, owner history, delivery receipts, exact output revisions
and restricted support. The [substrate contract](https://github.com/dgretton/nestbox-ng/blob/4c49b36868512965d716338e3c68db6e78d81930/docs/SUBSTRATE.md)
§10.6–10.8 explains history/coverage and the bounded implemented reference backend.
That is not a deployed, arbitrary eventually consistent geometry database. Keep
object meaning and numerical admission in the application; future provider binding
belongs at the existing boundary. The companion adapter remains documentation only.

“Always available” is a useful owner-history aspiration, conditional on reachable
copies and grants, not permission to resurrect removed private data from a replica.
The current raw demo archive is explicitly local research collection; matching
record shapes does not by itself implement managed custody or synchronized access.

## Minimal local convention now

Use a fresh run directory outside versioned source for every physical/reference
session. Save `session.json` as an immutable copy of the selected configuration,
`decisions.jsonl` for subsequent explicit operator choices, `raw/<source>/` for
original packets or bounded capture chunks, `interpretations.jsonl` for derived
measurements, and `answers/` for immutable query/action outputs. One writer owns
each append log; interrupted tails are retained and reported, not overwritten.
No general replication layer, new database or automatic importer is implemented here.

Each record needs a schema/kind, stable acquisition or decision identity, source
sequence, session/reference/placement bindings, original acquisition clocks and
units/axes, raw payload or hash plus local location, and explicit dependencies.
Unspecified fields are null/unknown. Store noise model references and dependence
groups in interpretations, not invented precision in the raw data. Keep a command
intent, transport reply and observed outcome as separate records linked by command
ID; retain the exact planning answer/revision that motivated the intent.

CAD type revisions, mounting-site IDs, physical instance IDs (when known) and
attachment/placement revisions stay distinct. Dana's interchangeable prints are
labelled by mounting site for this demo; the glove is an occupancy/configuration
attribute, not an identity. Removal/reseating retains the site label while recording
the new attachment state and its compatibility check. Reported magnetic-coupling
repeatability does not establish calibrated tracked-template transfer or collision
safety. A reusable type calibration and an instance correction may share evidence;
do not count them again as fresh observations. JSON is enough for tonight. The
draft manifest describes the inputs we need, not a final public schema, motion
permission, calibrated geometry or implemented synchronization contract.
