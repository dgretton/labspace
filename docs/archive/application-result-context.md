Non-binding exploration, archived 2026-12-07; not a gate or contract.

# Public context for one retained survey answer

2026-12-06, checkpoint 125. Bounded contract audit for
[124's independent D1 and A1 operations](application-reduced-acceptance.md).
The chosen answer is the **static accepted-survey `EstimateSnapshot`** returned by
`read_accepted_survey` at an explicit publication revision. This paper does not audit
the separate temporal envelopes or qualify a live query. No result was fetched and
no source module was executed. A5 final acceptance, remaining A6/N5 review, full A7,
user validation and implementation authorization remain open.

## Finding and reduced claim

The existing public route supplies an original publication receipt and a separately
decoded, validated snapshot. It can support a permitted historical numeric inspection
for named frames and a caller-selected time within the model epoch, subject to the
supported acceptance criteria. It does **not** supply the physical identity and
reference relations needed to call those frames a particular D1 resource, a Quest
reference or a current placement. An opaque identifier can bind an exact record
without explaining its physical meaning.

Consequently, earlier papers' C1 and Q1 are conceptual bindings to preserve **when
established**, not literal fields that this result necessarily contains. Here C1 can
refer to the returned model/configuration/generation/inference identifiers only with
their actual meanings. They are not a Labspace shared-selection receipt. Q1 cannot be
filled with `generation`, `epoch.id`, an endpoint or a frame label by assumption.
If the original physical-reference meaning is unavailable, report that limitation;
do not manufacture Q1 and then claim a relation to Q2.

The smallest missing obligation for the reduced composition is an **application
interpretation binding**: identify the deliberately selected answer profile, check
the exact requested public context, and separate its intrinsic numeric meaning from
any independently permitted physical/frame/reference meaning the caller supplies.
This is an obligation on Labspace and the source of that context, not a demand for
new substrate storage or private-input access. Bare historical numeric inspection
need not acquire the extra relations required for placement.

## Exact route and what remains original

The [public types](../../../nestbox-ng/nestbox/net/publications.py) define
`PublishedResult(receipt, data)`. The receipt contains `id`, original `authority`
(scope, channel, role, holder, authority epoch), `key`, publication `revision`,
`previous` and `custody="local_commit"`. There is no receipt timestamp, personal
recipient binding, physical-reference definition or content-type tag in that type.
Local commit is the supported publication completion boundary, not replication,
freshness, a read lease or a grant to export the received copy.

The [survey reader](../../../nestbox-ng/nestbox/net/survey_publication.py) validates
target/source syntax and requests key `target->source`. For this reduced path the
caller must pass the exact positive publication revision; the helper's optional
default is not an exact-answer request. A missing result refuses. The helper decodes
`EstimateSnapshot`, checks the requested frame pair, sets `retained=True` on that
decoded object, applies `SpatialAcceptance`, and returns **both** `PublishedResult`
and the selected snapshot copy. The original `result.data` bytes and receipt remain
unchanged. The retained flag labels this inspection; it is not a republished answer.

The composition still needs the deliberately configured authority/profile and V,
permitted scope/channel/revision and expected context. Check returned receipt
scope/channel/key/revision and any independently supplied expected receipt identity,
plus the expected snapshot bindings required by the intended interpretation. The
helper checks frames and acceptance, not every Labspace expectation. Do not equate
output scope with snapshot domain merely because their strings resemble one another.
An original publication authority need not equal today's publisher for an RP5 read.
No current-authority probe or RP9 fence is a prerequisite for this retained operation.

The static producer writes raw snapshot bytes as public data. Its
`nestbox.accepted-survey/v1` format label, original acceptance criteria, manifest,
input receipts and evidence accounting are in **restricted context**, not additional
public fields. The configured output/profile must establish that this is the supported
static-survey type; protobuf parsing alone is not type provenance or proof of the
publisher's original acceptance policy. Do not fetch `result_support`, model definitions
or observations to decorate a result-only view. The reader applies its own explicitly
admitted criteria; it cannot claim they equal the publisher's private criteria.

## Returned, supplied and unsupported meaning

The field names below are from the current
[snapshot schema](../../../nestbox-ng/proto/nestbox/schema/model.proto) and
[ES3 contract](../../../nestbox-ng/docs/design/estimate-snapshot-wire.md), not proposed
Labspace schema fields. “Caller supplies” requires independently permitted context;
a printed label or local assertion cannot create the missing evidence or permission.

| Concern | Returned public meaning | What the permitted caller must establish; limits |
|---|---|---|
| Exact publication | Receipt identity, original authority, key, publication revision and predecessor; original payload bytes | Configured authority/profile and actual V, exact requested output and intended recipient/use. Receipt IDs confer no rights; the predecessor is not permission to fetch other results. Publication revision is not inference revision, authority epoch or physical time. |
| Scientific configuration | `domain`, `model_id`, `configuration_id`, `generation`, inference `revision`, `chain` | Expected identifiers where the use requires them and any permitted explanation of their meaning. The current producer hashes variable/solver configuration, including solve options; it does not return the private definitions or an application selection. `chain` is a checkpoint binding, not a public input/support manifest or proof the solver used D1/L1. |
| Relative numeric value | `frame_a=target`, `frame_b=source`, optional `transform` | Use the type's source-to-target direction, SI translation and scalar-last unit quaternion. Missing transform means no returned value, not identity or proof of physical disconnection. The frame IDs name coordinates; their association with physical equipment, geometry, installed seating or a tracking session needs separate evidence. |
| Units and axes | Type conventions: metres; right-handed frames; quaternion `[x,y,z,w]`; relative left tangent ordered rotation xyz in radians then translation xyz in metres | These are contract semantics, not per-result unit/axis fields. The conventions distinguish local/body/site Z-up from camera +X right/+Y down/+Z forward. Establish which semantics apply to each named frame. A frame string does not implement a conversion, and native WebXR Y-up coordinates cannot be silently relabelled. |
| Physical epoch and reference | `epoch.id`, `start_ns`, optional `end_ns` describe a model validity interval in int64 TAI nanoseconds, half-open | A requested historical `time_ns` in that timescale and any actual mapping to the physical reference involved. Epoch identity is not a headset session/reset generation; estimator generation is not a physical reset either. The result supplies no Q1-to-Q2 relation, geometry-to-frame transform or installed attachment calibration. |
| Acquisition coverage | Optional paired `oldest_acquired_ns` / `newest_acquired_ns`; current solver takes extrema over admitted observations | Preserve absence when absent. Extrema do not expose every acquisition, prove uniform/continuous coverage, identify pair-specific measurement times or establish continued validity of a changing physical scene. A static model epoch is not a sampled trajectory or a live measurement at every enclosed time. |
| Snapshot age and timestamp | `age_ns` captured from local monotonic age when inspected for serialization; optional `snapshot_time_ns` has TAI semantics | The inspected static producer calls `solve` without a shared snapshot clock, so it supplies no `snapshot_time_ns`. Stored age does not accumulate delivery/storage time. The retained helper rejects every non-None `max_age_ns`; supplying local wall time, resetting age or observing a recent read cannot repair this. Even a timestamp alone would not prove physical freshness. |
| Solver and uncertainty | `status`, `iteration`, `stop_reason`; `uncertainty`, `observability`; optional paired `constrained_covariance`/`nullspace`; `optimization_error` and optional justified bounds | Apply the explicitly chosen criteria without weakening them after refusal. Stationarity is an optimizer status, not independent accuracy. Current nonlinear projection reports local nonlinear uncertainty where available and unknown optimization error. No zero covariance for unavailable uncertainty, finite covariance in null directions, global-basin guarantee or calibrated physical error bound. |
| Stored evidence state | `stale`, `current_revision`, `retained` | Staleness and current revision describe the snapshot's original inspection boundary. This producer's inspection defaults current revision to its own inference revision. A saved `stale=False` does not prove newest evidence today. Reader-local retained selection changes neither original payload nor current shared selection. |

The [conventions](../../../nestbox-ng/docs/CONVENTIONS.md) specify
`p_target = T_target_source @ p_source`. The covariance/nullspace rows are the
relative transform's **left tangent in target coordinates**, rotation before
translation. A constrained covariance with nonempty nullspace is not full finite
uncertainty. Separate pair results do not provide cross-covariance for arbitrary
composition; never assume their independence. A later display conversion must handle
the applicable geometry and dependence correctly, or refuse that composition.

## Acceptance and physical interpretation stay separate

[SpatialAcceptance](../../../nestbox-ng/nestbox/query/spatial.py) requires a caller's
physical query time. Selection validates the snapshot, requires a transform and epoch
containment, explicitly admits retained data, handles stale data according to the
declared policy, and rejects failed solver state. Stationarity and observability are
required by default; optional variance bounds inspect the largest eigenvalue in each
rotation/translation block. Optional optimization-error limits require the corresponding
justified bound. Those are distinct requirements, not one generic “quality” score.

An explicitly admitted diagnostic policy may allow some nonstationary or degenerate
values, with their actual limitations. The reduced application must not change to
that policy merely to make a failed request pass. `allow_retained=True` admits a
historical view; it does not waive the other criteria or make an unavailable age
criterion supported. Validation of TAI-shaped integers and epoch containment is not
independent qualification of a source clock or a conversion from WebXR/UTC/local time.

For this static type, a useful statement is conditional: “this exact retained
publication's transform from the named source to target meets these supported
criteria at this requested time under its declared model epoch.” It does not say the
resource is currently there, all inputs are still present, a worker is active or an
actuator target is safe. A fresh RP5 read can succeed after input removal under V's
own current right; it is not a cessation/control probe or RP9 current response fence.

Consider the paper case where D1 is saved and exact A1 is readable, but no permitted
binding ties its frames/epoch to the current headset reference. D1 remains independent;
A1 can retain its supported numeric meaning without a physical resource label or
current placement. Do not draw it at an assumed origin, attach D1's mesh, or silently
identify an opaque epoch with Q1. If an independently supplied exact relation later
permits a display composition, record that relation's own meaning, validity and
uncertainty separately. It does not rewrite A1, create a new solve or establish that
A1 used D1. A known reset still removes dependent current placement when the necessary
relation is missing. The reduced path supplies no placement or command execution.

## Owning obligations and deferred work

Labspace's later composition must bind the original public response and supported
interpretation to its exact request, caller criteria and still-permitted actor/recipient
context. It must identify which claims need extra permitted frame/reference meaning,
and refuse those claims when that meaning is absent. An actual context supplier must
support the asserted relation; the application cannot make it true by naming it.
Any future requirement to deliver missing semantics as part of a public answer belongs
to that application's output contract and producer, with disclosure reviewed there.
This audit selects no such extension or new generic provider operation.

The research authority continues to own enrollment/grants and exact public reads;
the numerical producer owns snapshot/configuration and uncertainty semantics. No
private support retrieval, custody recovery or new policy service is needed merely
to inspect the public value. N/H's duties remain separately owned. A1 read success
does not resolve C2/R, replace current C3 with last evidenced C1, or prove there were
no prior requests. D1 and A1 remain independently admitted; persistent L1/M and the
integrated removal path remain deferred by [123](application-metadata-policy.md).

All transient request context, identifiers, receipts, decoded copies, late replies
and diagnostics still follow their actual copy/end policy and finite bounds. The
helper's copied snapshot is another actual copy. No persistent reference/cache,
stdout export or retention permission follows from this audit. Actor/recipient
changes detach late content from the new context; no fallback authority, automatic
requery, weaker criteria, invented missing fields or redirection to another reader.
Protected personal delivery and the three implementation prerequisites in 124 remain
open. No new runtime, schema, service, fixture or prototype is authorized here.

## Evidence and next bounded question

Focused plain-text inspection used Nestbox
`a0d34f26d09549f579ba67c79abf2db644b9ee1f`: the public publication types, static
survey producer/reader, snapshot proto, validation and selection, plus
[SpatialResult projection](../../../nestbox-ng/nestbox/solver/spatial_state.py),
[configuration/clock construction](../../../nestbox-ng/nestbox/solver/spatial.py) and
[exact retained storage read](../../../nestbox-ng/nestbox_substrate_reference/publications.py).
The [RP contract](../../../nestbox-ng/docs/design/reference-publications.md), ES3,
[survey contract](../../../nestbox-ng/docs/design/reference-survey.md), conventions and
glossary supply the declared semantics. These are source findings, not new runtime,
clock, physical-accuracy or platform qualification. Generic contracts, provider
mappings, demo implementation and source records are unchanged.

Next, if the demo remains idle, challenge **one reduced read's foreground lifetime**:
an exact read is outstanding when the admitted use ends or the actor/recipient changes.
Separate admission, local waiting, late delivery and actual copy disposal; identify
the smallest supported boundary still needed to meet finite handling without treating
socket inactivity, process exit or a missing reply as cancellation or erasure. Keep
this a paper case using existing evidence, not a timeout wrapper, background cleaner,
service call or implementation. Fresh demo input remains first.
