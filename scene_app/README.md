# Continuous scene application

This is a working application profile for the independent [posterior reconciler](../reconcile/POSTERIOR.md): explicit measurement ingress, durable local history, revisable interpretation, immutable proposal publication, real leased selection, downstream estimation and one continuous desktop/WebXR view. It is separate from the older conservative `SiteRuntime` profile and the historical gate-journal observer. There is no mandatory shape/stillness/fit-consistency gate.

Numerical definitions can now be extended through the existing **Revise the scene
model** form and protected `/configuration` route. Supply the complete scene,
matching geometry or null, and optional complete `definition` JSON plus
`expected_definition_sha256`. The initial application binding stays fixed; the
active configuration reports the new definition hash. An extension adds frames,
point or unit-direction features and exact recorded-context bindings. Adding
features permits at most128 total numerical features; frame-only extensions retain
larger legacy finite definitions. There are at most128 numerical frames and
128 context bindings. Existing frame definitions/initial guesses, landmarks,
fixed/estimated choices, gauge, epoch, model ID, calibrations and process assumptions
must remain unchanged. Existing context bindings cannot be removed or rebound.
Introducing or extending a closed table must cover then-available original
contexts using previous numerical frames; this check uses source identities, never
fits or posterior scores. Later unregistered originals may wait without blocking
other supported data.
No automatic frame allocation, identity pose prior or geometry migration occurs.

To add a labelled point or another fiducial after startup, provide the complete
extended definition and scene through **Revise the scene model**. Each new point
has an explicit ID, gauge parent, metre coordinates and fixed/estimated declaration
using the existing definition format. Coordinates of an estimated point are only
an initial guess; they supply no measurement or prior. A fixed point is an explicit
model assumption. Uncertainty and shared dependence come from the original
measurements, not from copying a previous fit. Existing features cannot be removed,
reseeded, changed in kind or switched between fixed and estimated by an extension.
Only points and unit directions can be added through this path.

The complete scene supplies group/slot correspondences to the new features. Already
retained originals waiting for those correspondences can contribute immediately
after revision; useful old claims continue while new claims are delivered. Adding
unobserved estimated geometry does not itself constrain a reset pose. Another full
labelled fiducial can improve the joint relationship when its observations provide
information. No complete-delivery, fit or confidence gate is added. Capture remains
stopped after Apply. The known capture setup helper can then bind loaded profiles
to these features; it never creates geometry implicitly.

The complete extension and scene revision are one durable journal event before
acknowledgement. Exact manual retry recovers the original acknowledgement after a
lost response, later revision or restart. Restart still uses the INITIAL files and
same owned directory. All originals and old claims remain; the policy creates new
claims for the active definition and leased selection publishes usable subsets
while others wait. Calculation state is cleared on revision; availability backoff,
read history, leases and permission refusal latches survive. Existing32-revision,
64MiB journal,6MiB complete request and2MiB individual file bounds still apply.

Nestbox's private `nestbox.spatial-definition/v5` adds a closed `reference_frames`
table. Each row has `origin`, `native_frame`, `session`, `reference`, `generation`
and target `frame`; exact contexts map to distinct declared frames. Capture shows
its source-qualified recorded context, including acquisition/session, before any
sample. With a v5 table, browser Start and server ingress require that exact
context to be registered to its native frame first. Reset requires a fresh frame
and explicit extension; loaded profiles can supply that frame. Capture remains
stopped after application and never retries automatically. A pending old sample
still retains its original context and can be retried exactly against its retained
registration. Files/profiles are caller-owned; none are installed automatically.

The generic join resolves historical observations that reused a native frame name,
without rewriting original bytes. The explicit **known-point continuous policy**
now uses those source-qualified bindings in the running application. The existing
finite point scene remains supported with its original normalized probabilities;
it still requires identity native-to-numerical frame bindings. The explicit mixed known-correspondence profile also supports oriented unit directions, as described below. The demo's separate joint recovery is unchanged.

## Known correspondences and continuous reset poses

Select this profile with a complete scene declaration at startup or through the
ordinary durable revision form:

```json
{
  "format": "labspace-known-point-scene-v1",
  "id": "explicit-lab-correspondences",
  "bindings": {"named-placement": {"wrist": "feature/wrist", "index-tip": "feature/index-tip"}}
}
```

Every group/slot mapping is an explicit identity assumption. This example only
illustrates the format; two points do not determine a full pose. Supply all actual
labelled fiducial points and an explicit spatial-definition v5 with registered
contexts, gauge, numerical initial guesses and fixed/estimated point geometry.
No pose prior, identity transform, noise, clock relationship or feature identity
is generated. Existing definition-extension rules still preserve all old geometry,
fixed/estimated choices and initial guesses. Switching from a fixed finite model
does not silently make its geometry uncertain.

Each registered original context has its own continuous pose. Contexts include
origin, native frame, acquisition/session, reference and generation. Reused native
names stay exact in originals and resolve only through the explicit table. A new
collector frame must be registered before capture, using the existing profile and
complete definition form. The finite-site capture-setup helper remains specific
to finite site declarations. Known-point and mixed point/direction profiles also
have an explicit [capture reference setup](#known-correspondence-capture-setup) path;
the complete configuration form remains available for broader changes.

Known correspondences produce claims immediately, even for a single point or
while other claims are undelivered. Claim eligibility never runs or reads a pose
solve. The independent declaration module has no Nestbox dependency. Its application
adapter uses the existing generic spatial graph for an ephemeral **joint** solve
from all currently supported original points, including owned pending originals.
Estimated geometry and explicit shared errors retain their joint dependence.
One new noncollinear full fiducial may constrain a reset pose through geometry
also observed before reset. More evidence can refine it. Exact fixed independent
geometry need not make an old pose informative about a new one. This is a local
nonlinear estimate, not a physical-accuracy or calibrated-confidence guarantee.

The spatial route computes that joint geometry on demand. It may reuse the
calculation only for identical original bytes, model and numerical definition.
It never uses a prior fit as an initialization, prior, extra observation or gate.
The ordinary downstream estimate remains separately visible and still requires
its original mapped-time rules. The local static calculation uses the declared
epoch's start as an **algebraic solver slot only**; original native/mapped clocks
are neither rewritten nor mapped. No acquisition age is inferred from that slot.
Temporal processes and nonstatic numerical frames are refused by this profile.

The existing desktop/shared XR renderer shows declared correspondences without
alternative percentages. Each source page retains original coordinates, context,
source IDs and exact integer native time. Relative projection and optional target
page use the same joint solve, including cross covariance. A 6x6 left-tangent pose
covariance is separate from the 3x3 covariance of the transformed origin; the
latter includes rotation/translation cross terms. The purple contour is drawn at
that origin, **not** as a predictive envelope around a selected point. Underconstrained
absolute geometry is withheld while originals and declared claims remain usable.
An estimated feature glyph is shown only when an original observes it from a
gauge-observable frame; otherwise its declared correspondence remains visible
without a predicted point. This conservative display rule does not exclude any
measurement or delay claims or the joint pose answer.
An observable relative relationship can still project two recordings when their
shared relationship to the gauge is unconstrained. Unobserved/unregistered or
underconstrained comparisons refuse rather than substitute identity. Current XR
placement additionally matches the original origin/acquisition and actual live
reference object; historical reuse cannot pass by matching a frame label alone.

Selecting an original point in the existing desktop scene also opens three
component projections in **that original recording's native axes**. Cyan is the
untouched original; gold is the joint model point. Purple ellipses project its
local one-standard-deviation Cartesian covariance. A common metre scale and centre
are shown for all three planes. Selecting a projected source or an untouched target
still inspects its own native recording; the comparison transform and virtual
presentation offset are not applied to this diagram. Exact values stay in the
selected-point details. Numerically unrepresentable diagrams are withheld, never
clipped. Permission loss, stale replies and malformed bindings clear the diagram.

Each known-policy point row carries a separate `model_point` from the SAME joint
solve, including frame/feature cross covariance and shared-error marginalization.
A single observed point may be locally observable even while its full frame pose
and absolute feature are unresolved. The main scene's pose, feature-glyph and object
rules above remain unchanged. Unsupported originals remain inspectable with the
query marked unavailable. A partially unresolved query does not draw a mean or
ellipse. Finite policy geometry and probabilities are unchanged.

This covariance is correlated with the original and with other queries. It is not
predictive residual noise, an independent measurement, a reusable posterior, a
globally normalized nonlinear distribution, calibrated physical confidence or an
optimization-error bound. The query inherits the solve status and read binding;
it never gates claims or feeds back as evidence. No sensor noise or timestamp is
invented. At most16 contexts ×128 features imply at most2048 observed point query
pairs in this application; only actual observed pairs are requested. Existing
10,000-slot evidence,256-point pages/512 dual display and2MiB reply bounds remain;
an oversized reply refuses rather than thinning. Computation may block the owner.

Bounds for this profile:1–16 registered contexts,1–128 groups with1–128 slots each,
128 total numerical point landmarks,10,000 supported point slots,128 shared-error
dimensions,2MiB declaration/definition and64MiB original evidence. The existing
iteration setting (default100,0–1000), revision, queue, page (256 per recording),
response and authorization limits remain. No pruning or frame recycling. A solve
can block the single application owner and exceed HTTP deadlines. No heap, latency,
disk, power-loss, global convergence or physical readiness guarantee is implied.
This profile does not score arbitrary alternatives; those require a justified
normalized model such as the existing finite policy. The mixed profile below adds typed directions; no calibrated headset noise or time settings are installed.

### Inspect the original point uncertainty

Select a point in the existing desktop scene, then choose **Inspect original
uncertainty**. This read-only action adds the selected original's declared noise
and provenance to the same `/spatial` response. It works with the finite and known
policies, including waiting or locally queued originals that are on the displayed
page. A selected target original is resolved in its own recorded context. Inspection
neither revises a model nor submits, relabels, selects or excludes evidence.

The detail shows the original independent residual covariance in square metres,
kernel fields, shared source IDs with their covariance and three-row loadings,
model ID, completeness assertion and provenance origin. Shared latent units come
from that declared model; they are not all metres. The terms stay separate, retaining
their cross-observation meaning. They are not added to the fitted `model_point`
covariance or presented as predictive residual uncertainty or calibrated noise.
Collector profile/audit conditions remain in the retained capture audit; this is
inspection of canonical observation fields, not a new calibration record.

Original origin/acquisition, native clock and exact integer time are shown. Mapped
time/uncertainty appears only if the original supplied it; a native-only original
does not acquire a clock map. Observation/sample SHA256 values identify canonical
bytes, not sensor authentication or an external integrity anchor.

Only one selected sample on the requested source/target pages can be inspected per
reply. The runtime resolves it from then-current authorized originals and its owned
outbox, checking identity, coordinates, sources and recorded context against the
page. It retains no new private-read cache. The same basis/condition/request binding,
before/after read-age check and 2MiB reply cap apply. Original inspection scans at most
64MiB of deduplicated observation bytes and refuses inconsistencies or oversize
replies without thinning. Work can block the serialized owner. Ordinary pages do
not carry every point's uncertainty, avoiding that repeated payload.

The client checks the requested sample and original fields, and clears the detail
on selection changes, stale/malformed replies or permission loss. An explicitly
opened detail refreshes with that selected point while it remains on the current
pages. Page/basis changes first display the ordinary page and then refresh the detail
if the same selected original remains visible. There is no second client, new store,
capture action, timestamp/noise inference, posterior feedback or physical-readiness
claim. The original raw records and existing command/acknowledgement rules remain.

## Oriented directions and the reference up axis

Use `labspace-known-spatial-scene-v1` with the same exact `format`, `id`, `bindings`
shape as the known-point declaration to explicitly bind both point and oriented
unit-direction slots. Feature kinds come from the complete numerical definition.
A direction slot cannot bind a point feature or vice versa. The old known-point
format and finite models retain their original meanings. There are no inferred
alternative probabilities or fit-based admission tests in this declared policy.

Nestbox spatial-definition/v6 adds `Landmark.UNIT_DIRECTION`, with three unit
parameters and two estimated tangent degrees of freedom. The shared domain
vector is estimated unless explicitly fixed; an initial vector is a numerical
seed, not a gravity prior. A floor/deck is not assumed level. The ordinary durable
configuration revision can append new direction features and frame/context rows,
while retaining every old feature, fixed/estimated choice, pose initialization,
process assumption and original. New point features can also be appended through
the same revision; existing geometry cannot be replaced. New claims are projected
from originals at the new exact definition hash, with partial leased publication.
Lost acknowledgements, INITIAL-file reconstruction, grant refusal and exact manual
retry use the existing journal and queue paths.

A typed original direction has a three-component unit value, an explicit3×2
orthonormal basis tangent at that value, positive2×2 angular covariance in rad²,
and dimension-correct2×k loadings for each shared source. The shortest S2 logarithm
in this measured chart is the residual. Opposite directions differ. The antipode
and its numerical singular neighbourhood refuse instead of choosing a bearing or
returning zero. A changed basis requires correspondingly transformed covariance
and shared loadings. Point and direction measurements can share a latent error
with different row counts, retaining their dependence in the same joint solve.
This is local nonlinear uncertainty, not a normalized global S2 posterior.

A direction constrains tilt, leaving yaw and translation free. One point plus one
direction still leaves yaw free. The app reports the resulting nullity and retains
originals/claims even when full spatial placement is underconstrained. A full labelled
fiducial can supply the remaining information. No complete-delivery, confidence or
all-old-sites-superseded barrier is introduced. Original directions are inspected
under **Original directions in these recordings**, including context, native integer
time, source IDs, chart/covariance/shared terms and declared correspondence. They
are not drawn as fake positions or translated points. Both point and direction
originals condition the same current pose query; existing cross covariance and
origin-contour semantics remain.

**Directions in these recordings** now separates each original from its
`model_direction`: the declared feature's joint estimate in that original's native
reference. It can report a constrained direction while the full pose still has
unresolved yaw or translation. All supported original points/directions and shared
errors participate in the SAME joint solve; frame/direction cross covariance is
retained. The query does not add a measurement, correspondence, prior or acceptance
gate. Unknown/unused originals remain inspectable with the derived query unavailable.

Choose a source or target direction to inspect three unit-sphere projections in its
OWN native axes. Cyan is the original, gold the joint estimate, and the purple ring
is a local one-standard-deviation angular contour. These diagrams have no position,
metre scale or registration offset. The returned 3×2 query basis at the estimated
mean and 2×2 angular covariance are separate from the original's measured basis and
noise. A contour reaching the antipode is withheld rather than clipped; exact values
remain in details. Unavailable or underconstrained direction queries withhold their
means/contours, without hiding originals or stopping publication. The full pose still
uses its existing observability rule. Shared XR reports original and observable joint
direction counts; no new capture action is introduced.

The result is a local nonlinear angular marginal, correlated with other queries and
with the source observation itself. It is not independent evidence, predictive residual
uncertainty, a normalized global directional posterior, calibrated confidence or
gravity accuracy. It inherits the same response/model/evidence/definition/read binding
and solver status. Permission loss, malformed replies or the existing five-second age
bound clear this inspection. Selection changes no model or original. At most one
private query per observed frame/feature pair is computed (bounded by the existing
128 supported direction originals here); no new queue, schema or provider API is added.

**Record the reference up axis** is an explicit foreground action, also available
as a shared XR control after loading a profile and registering the exact current
context. The browser must hold the actual visible `local-floor` reference object.
It records +Y as a **reference-axis-derived** convention, not raw IMU or calibrated
gravity. It does not observe whether the deck is level. There is no supplied live
Quest2/Quest3 noise profile, precision ranking or acquisition-time mapping.

The complete profile has exactly:

```text
format: labspace-reference-axis-profile-v1
frame: the registered numerical/native frame
group: explicit placement/measurement group
slot: explicit unit-direction slot
uncertainty:
  model_id: exact numerical model ID
  complete: true
  conditions: explicit nonempty uncertainty/dependency assumptions, including cross-reset dependence
  tangent_basis: supplied 3x2 orthonormal columns at [0,1,0]
  covariance_rad2: supplied positive 2x2 angular covariance
  shared: complete list of {id, covariance, loading}; each loading is 2xk
```

The indentation above is descriptive; the actual file is JSON. No numerical noise
values are suggested. Reference conventions provide no calibrated covariance.
The primary [WebXR specification](https://www.w3.org/TR/2026/CRD-webxr-20261204/)
defines reference-space conventions, not raw IMU precision or sensor timestamps.
Cross-reference uncertainty must be declared, including shared loadings where
appropriate. An explicit empty shared list asserts independence under that model;
it is not inferred from a reset or two different clocks.

A fresh explicit action records on the next visible XR callback while hand capture
stays stopped. It reads no hand/device sensor pose. Callback time is retained as
native **display/declaration time**, not sensor acquisition time. Exact callback,
performance, time-origin and wallclock values remain in the audit; mapped time is
absent. The existing local static pose calculation may use it immediately while
ordinary downstream time-dependent admission waits for a justified mapping.

The action uses the SAME `/xr-observations` endpoint, pending request, atomic owned
outbox, protected loopback transport and exact manual retry/export/import controls.
There is no second client, store or automatic sampler. Observation identity is
stable per origin/acquisition/reference/generation/model. Renaming frame, group or
slot cannot create another observation of that same constant axis. Source identity
also remains common across model IDs. Another callback with changed original fields
refuses; exact request retry deduplicates even after reconstruction. Clearing a local
retry cannot remove an accepted original. A reset changes the reference and still
requires explicit frame registration/profile/action; shared cross-reset errors are
never filled in automatically. Loss/hidden/reset cancels an unsubmitted action;
unknown submitted outcomes keep the exact original request across resets.

The mixed known profile permits128 total point/direction features,128 direction
originals across16 registered contexts,16 shared terms per direction,10,000 total
supported slots,128 shared latent dimensions and64MiB original evidence. Existing
2MiB profile/request/definition/scene/reply,32 revisions/64MiB journal and point-page
bounds remain. All direction originals in each displayed context are returned in
the same bounded current-read spatial reply; oversized replies refuse, without
thinning inference. Browser validation includes direction counts, unique source
rows, exact context, unit/basis/covariance/loadings and the existing5-second request
age. Direction details clear on stale/malformed/refused reads. One owner can block;
there is no heap/disk/latency/power-loss/global-convergence guarantee.

This completes the requested software direction path. Actual calibrated live
uncertainty, sensor acquisition-time adapters, device deployment and wearer testing
remain separate. Gravity is not added to the bounded WebXR demo.

## Start and resume

From Labspace, in the existing software environment:

```sh
PYTHONPATH=/path/to/trusted/setup python -m scene_app.server \
  --setup lab_setup:scene_client \
  --scene /path/to/explicit-point-scene.json \
  --definition /path/to/exact-spatial-definition.json \
  --directory /path/to/owned-application-directory --port 18780
```

The trusted local setup factory takes no arguments and returns exactly:

```python
{
    "client": existing_correspondence_client,
    "capabilities": configured_capabilities,
    "standing": "always_on",
}  # Or explicitly "intermittent".
```

Setup supplies the existing `CorrespondenceClient` and actual enrollment/grants; it must not capture, command instruments or silently provision permissions. There is no default authority, historical database, fixed epoch, second application client, application channel access or fake scene. If the factory itself needs an unavailable authority to construct its connection, startup fails visibly; it is not a deferred authentication service. An already constructed client can enter the runtime while the authority is offline.

The initial scene and exact spatial definition are read at startup, at most 2 MiB each. The finite point model's static fixed features must exactly match the definition's gauge-frame landmarks, with declared frames and rotations. The standalone model's moving features are not silently projected as static landmarks. Restart with the same directory and exact **initial** configuration; accepted scene revisions reconstruct from the journal. A different initial scene/definition/node/domain refuses before the observation queue opens. An initialized application with a missing queue or missing binding refuses rather than starting fresh. No implicit model migration or source-directory scan is performed.

The existing `Journal` stores the exact initial configuration hashes, initialization marker and explicit scene revisions in `binding.jsonl`; the existing `ObservationOutbox` stores original measurements in `observations.sqlite`. Both hold writer ownership. All retained observation bytes/checksums validate on open and before steps, including acknowledged entries. No posterior, remote-read or solver-result cache is persisted. Do not open a historical authority DB as an application queue. One serialized writer per node/domain remains required, including other applications outside this directory.

The process advances without a browser. Closing/reloading the page or exiting XR does not stop it, change a reference, or replay an action. Ctrl-C closes its HTTP listener and releases the local queue/journal; the authority role expires under its configured TTL. After an abrupt process loss, reopen the same directory to reconstruct. A refused tail/checksum/history is preserved for inspection, not repaired automatically.

## Explicit measurements, before downstream availability

A trusted collector can call `SceneRuntime.ingest(canonical_observation_bytes)` or POST the same existing serialized `Observation` message to `/observations`. The desktop file picker offers this explicit ingress too. It is not a new measurement schema or an implicit capture adapter. Supply original IDs, origin, frame/reference/generation, observation clock/time and full declared uncertainty/shared errors. Mapped time is optional; when supplied it is copied exactly into the existing append context, never inferred from arrival time. Observation origin must match the configured publisher. Raw original source identities remain canonical; curated sources retain explicit dependency accounting.

HTTP ingress requires `Content-Type: application/octet-stream`, a bounded `Content-Length`, and `X-Labspace-Token` from `/session`. The page obtains this per-process token for explicit actions. Exact Host and same Origin (when present) are checked; there is no CORS permission. A trusted local collector may omit Origin. This is loopback research access, not an authenticated private-custody product. Reopening the page obtains a new token after server restart. No automatic browser retry follows an unknown response.

An acknowledgement means the exact measurement is committed in the FULL-synchronous application queue, **not** accepted by a numerical fit. Identical repeats return `added: false`; changed IDs/sources or conflicting shared covariance refuse. Queue exhaustion preserves accepted history. The explicit byte ingress does not claim an independent sensor receipt or authenticate a forged local message. `SceneRuntime.ingest_packet(...)` also exposes the existing receipt-verifying Vantage adapter with caller-supplied uncertainty; it does not invent a live hand noise model or select windows. Its original receipt/packet checks and all-25-joint semantics remain.

Owned queued measurements inform the independent posterior even before network delivery. There is no fabricated log address for them. When authorized remote observations are available, local and remote originals merge by exact identity/bytes, so a lost acknowledgement cannot double-count evidence. Proposal construction uses only actual addressed remote observations, but their provisional interpretation can already incorporate locally known measurements still in transit. Once all information is delivered, the same model/evidence/observation-time relationships produce the same posterior regardless of batching, delivery order or process recovery.

Every step recomputes from the original declared prior and retained evidence. Old selections, old claims, fitted poses and previous posteriors are never likelihood inputs. New evidence can relabel old measurements. Existing claims remain immutable history; deterministic IDs avoid duplicate publication and the leased reconciler selects available desired claims while other proposals are still undelivered. The app owns the **complete configured domain selection**; external proposals are history, not extra evidence or automatically trusted choices. This must be an intentional setup decision.

## Collector packets and retained quality information

An existing collector can explicitly deliver its **original saved packet and
receipt**, plus a row-ID-to-uncertainty declaration, through the running app:

```sh
python -m scene_app.collector --application http://127.0.0.1:18780 \
  --packet /path/to/000000.json --receipt /path/to/000000.receipt.json \
  --session ORIGINAL_ACQUISITION_ID --owner ORIGINAL_OWNER_ID \
  --uncertainties /path/to/explicit-row-uncertainties.json
```

The desktop's **Import a saved collector packet** controls perform the same
operation. A trusted collector may call `scene_app.collector.submit_packet(...)`
with original bytes after its own archive commits, or call
`SceneRuntime.ingest_packet_bytes(...)` in the runtime's owning thread. This
connects a producer to the continuing application without requiring it to import
Nestbox or construct protocol observations. There is no directory scanner,
automatic capture, installed sensor-noise profile, generated time map or implicit
row selection. Configure the scene's actual groups, references/generations and
measurement model explicitly; unsupported references remain waiting while other
evidence proceeds.

Use the [existing complete uncertainty declaration](../observation_ingest/README.md#raw-values-uncertainty-and-identity)
for each selected row, including all 25 covariances and explicit shared lists.
The selected rows are original usable Vantage hand measurements. No averaging,
shape/stillness/site gate or current-estimate test is introduced. Arm/probe rows
still require their own supported adapters. Events without measurement IDs may
share the packet and remain raw audit only; selecting an event refuses.

`POST /packets` uses `Content-Type: application/json` and the same token/Host/Origin
checks as wire ingress. Its exact envelope has `format` equal to
`labspace-receipted-packet-v1`, expected `session` and `owner`, base64-encoded
`packet_base64`/`receipt_base64`, and `uncertainties`. Original packet/receipt bytes
are checked and stored exactly, including whitespace. The server accepts no file
paths. Every selected row validates before one durable queue transaction commits;
an invalid row refuses the whole submission. The reply reports the original packet
SHA256, selected count and newly added count, not fit acceptance or observation
freshness. Receipts establish byte agreement, not authenticated sensor provenance.

The queue retains the complete packet, including unselected rows/events, and each
selected row's original radii, quaternions, source metadata, clocks, quality/gate
annotations and explicit uncertainty declaration. These fields are audit evidence;
they are not silently converted into extra observations, likelihood terms, identity
claims or calibrated probabilities. Native coordinates and clock conversion retain
their existing semantics. Nonzero original reference generations now populate the
corresponding observation field as well as the hashed frame/reference identity.
Old queued bytes are never rewritten: reimport of an older nonzero-generation
observation with different serialized bytes refuses, requiring explicit correction
outside this profile rather than silent history migration.

The sender obtains a fresh process token for each explicit submission and checks
that the acknowledgement names the exact packet and selected count. It sends once,
with no redirect, retry or source deletion. A timeout or malformed/lost reply can
follow successful acceptance; repeating the exact source is safe and deduplicates
after app restart. A matching receipt can also enrich an identical earlier wire
observation's local audit; its earlier ingress audit, observation bytes, ID and
delivery sequence remain. Both import orders contain one original observation.
Changed data or uncertainty under the same original identity still refuses.

Limits: 6 MiB encoded HTTP envelope, 2 MiB original packet, 4 KiB receipt, 2 MiB
uncertainty declarations, 100 packet records/selected rows, and the existing queue
and model limits. Python sender replies are at most64 KiB; each socket operation
defaults to5 s (explicit positive timeout up to30 s). This is not a total wall-clock
deadline. Browser action timeout remains5 s, replies at most2 MiB. A timed-out
browser does not cancel the serialized server operation. No heap/disk/latency or
managed private-custody promise is added.

New tests send actual raw-archive output with events through real HTTP ingress,
lose the reply after a real durable commit, reopen the application, revise A to B
while delivery remains pending, and reconstruct after an owned authority restart.
Native-time packet rows influence interpretation without fabricated mapped time;
an explicitly artificial mapped-time anchor continues to supply a partial numerical
fit. The raw quality audit and generation3 survive. A real sender command, fresh
tokens, access/body checks, atomic refusals, both import orders and bounded bad
replies are also checked. These are new synthetic fixtures, not a live sensor
calibration or unattended collector deployment.

## Visible progress and failures

The page and world panel show the provisional joint MAP, every finite-condition probability, per-slot marginal alternatives, evidence scope (`local-only` or `local-and-authorized`), waiting/unsupported counts, queue delivery, last lease operation and downstream solver state. An offline local-only posterior may differ because remote evidence is currently unavailable; this is explicitly labelled. No previous posterior becomes its prior. Conditional probabilities are not calibrated physical confidence or a guarantee that the correct condition was included in the model. Exact ties remain visible; a stable representative is only a working choice.

The app attempts an actual selected-input calculation after catching up its writes in the same step. It does not wait for an empty observation queue, complete proposal delivery, certainty, or a passing fit. The existing generic join can solve supported partial evidence. Native-clock-only observations may already inform the scene posterior while the numerical estimate remains pending for mapped time. Calculation unavailability does not prevent revised interpretations or subsequent claims.

An independent `InputReader` checks authorized history and exact calculation basis. Identical fresh reads revalidate an in-memory calculation without another solve; computation age differs from read age and observation age. Current retained selection may belong to another node's previous lease; last-operation status is not current-holder endorsement. No globally atomic read/write snapshot or continuous authorization promise is made.

Availability failures back off using the components' existing 1–30 s schedules. Current remote-based details disappear when reads expire; owned local evidence can continue to be interpreted during outages. Permission, history, schema or unexpected failures clear the runtime's remote readers, posterior projection and calculation and latch visible refusal. After correction, the explicit **Resume** action clears baselines and re-derives; reconnect alone cannot clear the refusal. Local queue history remains ordinary research data with its existing retention/disposal duties. Caller-held copies have their own duties.

The desktop and XR panel present the same application state. XR entry is explicit and does not start capture. The optional foreground collector below binds its own originals to the actual live reference object. Older recordings remain virtual unless explicitly compared into the current reference through the supported model relationship below. Hidden/missing viewer poses clear controls/display, and reset stops capture and replaces its reference identity. No reset continuity or physical accuracy is inferred. Existing bounded acquisition pages are unchanged.

## Bounds and verification

One owning thread serializes ingestion, inference, writes, reads and HTTP requests. The runtime itself starts no worker/timer; the command runs its owner loop (healthy runtime cadence 1 s, HTTP idle wait at most 0.2 s). A blocking solver/backend call delays HTTP and other progress. Browser requests time out after 3 s (explicit actions 5 s); this does not cancel server work. Stale replies hide details after 5 s, conservatively adding full request duration and server read age. No total latency, heap, disk or thread guarantee is claimed.

Defaults: 16 observation appends/step (1–128), 16 proposal appends/step (1–16), 100 solver iterations (0–1000), 5 s read/estimate age (positive up to 60 s in Python). Queue: 10,000 observations/64 MiB existing encoded-content accounting; per-ingress message and HTTP response at most 2 MiB. The point model and application reasoner now support **10,000 point records / 64 MiB**, 256 finite conditions, 1,024 features and 32 shared variables of dimension at most 32. Each point slot counts separately; this is not 10,000 multi-joint windows. The square-root Gaussian integration supports up to128 referenced latent dimensions per condition (shared errors plus frame translations); for fixed dimension cost grows linearly with point count. Larger latent models retain the original dense path for at most128 supported points. Full originals and all shared dependencies remain; no point thinning, posterior-as-prior update or confidence shortcut occurs. See [numerical method and bounds](../reconcile/POSTERIOR.md#bounds-and-checks). These are separate limits: reaching the reasoner's capacity visibly refuses inference while already accepted queue history remains intact; it does not silently discard observations or choose an arrival-dependent subset. This is not yet an unlimited high-rate collector or an automatic live model migration.

A full-history real-HTTP check now exercises41 observations/164 points: a provisional A interpretation revises to B before delivery finishes, estimates already exist during partial selection, an authority outage leaves local reasoning available, and application/authority restart reconstructs the original queue and exact final selection. Reversed arrival yields the same final posterior and alignment; old A claims remain history. Separate analytic checks retain the shared-error floor at10,000 points.

The integration tests also exercise early numerical progress with pending delivery, ambiguous-to-revised labels, equivalent information under reverse/batched arrival, native-time reasoning without a fit, unknown references alongside supported data, exact retry after real observation/claim commits, runtime and actual-command crash/reconstruction, owned authority crash/restart, permission loss between components/resume, missing/corrupt files, argument bounds, ownership/reentry and real app HTTP ingress. The browser checks consume real HTTP test responses through the actual client and shared renderer. Only new synthetic fixtures/authority DBs are used; no historical run or hardware is touched.

```sh
python -m pytest -q scene_app/test_runtime.py scene_app/test_configuration.py \
  scene_app/test_spatial.py scene_app/test_sites.py scene_app/test_capture.py \
  scene_app/test_capture_setup.py scene_app/test_comparison.py scene_app/test_templates.py \
  reconcile_plugins/test_joint_scene.py
# The browser test takes actual replies produced by these HTTP checks:
node --experimental-vm-modules scene_app/client.test.mjs \
  /new-test-folder/test_http_owned_authority_lost0/actual-http-replies.json \
  /new-test-folder/test_real_app_http_explicit_in0/actual-app-state.json \
  /new-test-folder/test_http_owned_authority_lost0/actual-spatial-replies.json \
  /new-test-folder/test_http_lost_revision_reply_0/actual-revision-http.json \
  /new-test-folder/test_actual_site_app_revision_0/actual-site-http.json \
  /new-test-folder/test_browser_originals_actual_0/actual-capture-http.json \
  /new-test-folder/test_http_spatial_pages_keep_f0/actual-paged-http.json \
  /new-test-folder/test_actual_http_prepare_apply0/actual-capture-setup-http.json \
  /new-test-folder/test_actual_http_comparison_re0/actual-comparison-http.json \
  /new-test-folder/test_actual_http_templates_rev1/actual-template-http.json \
  /new-test-folder/test_browser_capture_setup_rev1/actual-joint-setup-http.json \
  /new-test-folder/test_actual_http_two_recording0/actual-overlay-http.json \
  /new-test-folder/test_actual_http_prepare_apply1/actual-capture-placements-http.json
```

Next integration work includes calibrated live sensor-model/time bindings, richer application conditions and registration across independently acquired references. Foreground capture can now display originals in its own still-live reference, as below. It does not supply those broader missing models or relationships. The reusable reasoner stays Nestbox-free. This is a continuous executable workflow, not completed headset-on autonomy, live calibration, deployment, private custody or physical verification.

## Foreground hand capture and the current XR reference

The continuous app has an explicit Start/Stop collector. Opening XR or the server
alone captures nothing. Load a complete JSON profile, open XR and press **Start
capture**, either on desktop, by aiming the right-hand Bird cursor at its world control,
or with the existing gaze/right-controller control. Any fresh Bird click anywhere
while collecting stops capture and consumes the entire action. Stop retains accepted measurements. The sampler reads the original 25
left-hand joint poses using the current `XRReferenceSpace`, in native right-handed
Y-up metres; it applies no smoothing, stillness/shape gate, fitted transform or
coordinate reflection. This is separate from the bounded demo's measurement gates; its existing Bird
geometry and click policy are reused unchanged for UI input.

The profile has exactly these fields, with no default sensor model:

| Field | Required declaration |
| --- | --- |
| `frame` | Frame ID already present in the fixed numerical definition. This name alone asserts no reference identity. |
| `group` | Explicit placement group; use a different group for a different modelled placement. |
| `interval_ms` | Integer 500–60,000; no catch-up burst for missed samples. |
| `maximum_samples` | Integer 1–128 per explicit Start. |
| `maximum_seconds` | Integer 1–3,600 per explicit Start. |
| `uncertainty` | Existing complete 25-joint uncertainty object: explicit `model_id`, `complete: true`, `conditions`, and every joint's `covariance_m2` plus `shared` dependency list. |

A single profile file still works. To prepare several placements before entering XR,
load one `labspace-capture-profiles-v1` file with exactly `format` and `profiles`.
The latter is a list of 1–8 entries, each containing exactly `id` (distinct, nonempty,
at most 128 characters), `label` (nonblank, at most 80 characters), and `profile`
(the complete six-field object above). The entire file is limited to 2 MiB. Every
entry is checked before any replaces the current list; full uncertainty validation
still occurs on server acceptance. No missing uncertainty is filled in or copied
from another placement.

Select a placement on desktop, or use **Next capture placement** with Bird or the
existing gaze/controller controls in XR. The panel shows its label, group and frame.
Selection only changes future capture requests. It keeps the actual XR reference,
generation, acquisition and native clock; it does not retag accepted originals,
revise the scene, create a frame, relabel evidence or start capture. Use explicit
Start each time. Selecting a different group declares a different placement to the
model; it does not establish where the hand is or automatically segment motion.
Profiles may deliberately share a group, but repeated use asserts that same modelled
placement. Shared error IDs retain their original declared dependence.

Stop and resolve any pending sample before loading or switching profiles. Model
preparation/application and profile loading also lock switching. Selecting a profile
invalidates any unapplied capture-reference review, even if only uncertainty changed.
A held Bird click cannot select again or start capture; the existing any-click Stop
rule still takes priority while collecting. Closing the page loses the loaded list,
so retain the original file. Accepted history and exact exported pending requests
keep their existing recovery rules.

The [existing uncertainty format](../observation_ingest/README.md) applies unchanged.
The profile must actually justify its independent and shared terms across all
samples where it is used. Repeating a profile does not make tracking errors
independent. Geometry, observed scatter, joint radius and tracking availability do
not supply calibration. The server validates the full profile/sample before queue
acceptance. The [new synthetic test](test_capture.py) is an example of wiring with
deliberately artificial noise, not a suitable live hand profile.

Each XR entry creates fresh acquisition, clock and reference identities. The
displayed descriptor supplies the actual frame/reference/generation/group/clock
values. Use an explicit scene revision to declare supported model conditions for
that reference and group; the frame must already exist in the numerical definition.
No initial rotation, translation prior, time map or reference identity is guessed.
Unknown references/groups remain inspectable originals and wait for a supported
model while unrelated evidence continues. This is not automatic model creation.

One complete hand sample is submitted at a time through protected
`POST /xr-observations`, or Python `SceneRuntime.ingest_webxr(original_request_bytes)`.
The existing ObservationOutbox commits canonical Observation bytes **and the exact
original JSON request** atomically before acknowledgement. The audit retains the
original joint orientations/radii, source profiles/identity, all browser clocks and
full uncertainty profile. This is a direct collector acknowledgement, not a claimed
independent archive receipt or sensor authentication. Wire-first and capture-first
imports deduplicate; attaching matching capture audit retains earlier wire audit.
Changed original IDs, sources, uncertainty/shared covariance or capture audit refuse.

The original XR animation-frame timestamp becomes integer native nanoseconds by
nearest/even rounding, at most0.5 ns representation rounding. It represents the
browser's display-time pose, **not a measured sensor acquisition time**. Original
callback, performance, time-origin and wall clocks remain in audit. No TAI or mapped
acquisition time is fabricated. Independent static/native-clock models can reason
while these numerical rows wait for mapped time. See the W3C draft
[hand input interface](https://www.w3.org/TR/webxr-hand-input-1/) and
[XR animation frames](https://www.w3.org/TR/webxr/#animation-frames).

Backpressure permits only one pending sample, with no automatic network retry.
Unknown acknowledgements stop capture and keep the exact request in browser memory.
**Retry exact pending sample** uses the existing idempotent queue. **Export pending
sample** saves those bytes; after reopening, **Load saved request for exact retry**
restores only that request, without retagging its reference or restarting capture.
**Clear pending retry locally** cannot undo server acceptance and can discard the
only local copy of an unaccepted sample: export first if it must be retained.
Page closure loses unexported browser memory; acknowledged samples remain in the
owned application queue and reconstruct after app restart.

Missing/ambiguous/replaced hand sources, unusable or emulated joints, missing viewer
pose, hidden page/XR, reference reset, elapsed/sample bounds and unavailable current
app state stop collection. A fresh explicit Start is required. No failure row,
absence likelihood or sensor-freshness claim is invented. Stop does not cancel an
already submitted sample or prove that its write failed. The continuous application
continues even when collection stops or XR exits.

The optional **Draw only geometry in this current XR reference** mode draws with
zero presentation offset ONLY when the displayed context exactly matches the
collector's frame/reference/generation AND the live reference object used to sample.
Otherwise geometry is withheld; it never falls back to an unlabelled virtual offset.
Reset creates a new reference identity and generation, clearing this relationship;
exit/reload/re-entry also clears it. A delayed old reply cannot recreate it.
Virtual inspection remains the default for historical data. Model features are
conditional hypotheses, not physical truth; reference matching does not measure
tracking drift, guarantee physical accuracy or register unrelated recordings.

Bounds are one pending request,2 MiB encoded request/profile+sample,25 joints per
sample,128 attempted samples/Start and1 hour/Start at most. All original queue,
point-model, input, response, latency and retention limits remain separate. Sampling
is paced by acknowledgements and therefore can be slower than the requested interval.
The loopback app is unchanged: a headset still needs an explicitly configured secure
browser origin/connection. No network/TLS/deployment change or actual wearer capture
is performed by this implementation.

Tests run the actual browser sampler with synthetic XR objects, then send its
original requests through the real HTTP app/authority, durable queue, independent
reasoner and leased claim selection. Every informative prefix reasons; a later
placement revises Front to Rear, reverse arrival agrees, native-time numerical rows
remain pending, lost acknowledgements deduplicate, and authority/app restart retain
exact originals. Shared-renderer tests bind real HTTP geometry to the matching
reference, withhold it after reset, and cover explicit UI Start/manual retry/export
reload. These are software checks, not an actual XR/wearer test.

## Hands-only spatial inspection

The continuous app reuses the existing [Bird implementation](../demo/lab-view/bird.mjs)
for right-hand pointing: sphere fit, nonlinear reach,7mm press/5mm release and40ms
hysteresis/debounce. Root and direction follow the current pose immediately; only
scalar reach is filtered. There is no target dwell. These are UI parameters, not
measurement uncertainties. The right-hand UI poses are neither ingested nor retained.

Reach an original point, open and then curl the index finger to inspect it. The
nearest original within the finite reach and pointing tolerance is selected; exact
geometric ties use stable original IDs. The tolerance is a visual picking aid, not
an uncertainty envelope. A point in front of a control wins over the button; the
main opaque panel blocks picking through its text or controls. Wireframe objects
are not treated as solid occluders, and real-world occlusion is not inferred.

The selected original is highlighted with its conditional correspondence. Its group,
slot, feature, original native clock/time and up to three marginal alternatives are
shown in XR; desktop retains full sources/alternatives. **Clear point** removes only
this inspection selection. **Next points** visits the next256-point display page,
then wraps to the first. All original evidence still conditions the posterior and
geometry; paging does not thin measurements. **Interpretation** inspects alternatives
without publishing, relabeling, choosing a new working mode or changing priors.

Aim Bird at **Start capture** after loading an explicit profile. While capture is
active, any fresh Bird down edge means **Stop**, including away from the panel or
without the measuring left hand. It consumes point/button actions and is handled
before that frame can submit a sample. A previously submitted sample may still be
accepted and acknowledged. A held Start cannot Stop, and a held Stop cannot Start.
Opening the hand and making a new click is required. The existing explicit retry
and acknowledgement rules remain; Stop does not undo accepted observations.

A source replacement, ambiguous/missing/emulated right-hand poses, frame gap,
visibility loss, reset, control-layout or inspected evidence/model/page change
clears Bird intent and requires release. Controller input remains the existing
gaze/right-trigger path, with ambiguous right sources ignored. No hand select event
is interpreted as an additional controller click. Scene/reference binding, expiry
and permission clearing are unchanged. Actual wearer feel, accuracy and deployment
still need local validation; software tests do not establish them.

Checks exercise the actual app and shared renderer with synthetic hand poses and
fresh real HTTP replies, including direct picking, held edges, any-click Stop with
an in-flight receipt and absent left hand, reset withholding, and260-point paging.
New pure interaction checks cover exact ties, finite reach, panel occlusion,
emulation/loss, source replacement and basis changes. No actual XR entry or device
capture is needed to run these checks.

## Declared rigid sites and revisable placements

The [rigid-site compiler](../reconcile_plugins/site_scene.py) creates a point scene
for a rigid template that may occupy several declared sites. It expands **every**
combination of supplied placement/site and joint frame hypotheses. Each condition
assigns a whole placement, including all its slots, to one site. The working answer
comes from the joint MAP; per-position site marginals show the alternatives without
combining unrelated marginal winners into an impossible configuration. Multiple
placements may use the same site; there is no implicit one-to-one constraint.

Compile a complete explicit declaration, then use the existing app and exact
numerical definition:

```sh
python -m scene_app.sites --declaration RIGID_SITES.json --output NEW_SCENE.json
python -m scene_app.server --setup MODULE:FACTORY --scene NEW_SCENE.json \
  --definition EXACT_DEFINITION --directory OWNED_DIRECTORY
```

`compile_scene(declaration)` is also a Nestbox-free Python API. Its output includes
the full declaration as `site_profile`; the point model verifies that it reproduces
the exact expanded features, conditions and priors. The output can be submitted
through the existing **Revise the scene model** form while the app continues.
Accepted revisions reconstruct from the existing journal as described below.
Compilation creates a new file exclusively, with no authority access or overwrite.
Startup/revision still validates every fixed landmark and frame against the supplied
numerical definition before opening a new queue or accepting the revision.

The declaration has exactly these fields:

| Field | Meaning |
| --- | --- |
| `format`, `id` | `labspace-rigid-site-scene-v1` and an explicit model ID. |
| `template` | Map from original sample-slot names to metre points in the template frame. |
| `sites` | Site ID → `label`, proper 4×4 `transform` (`T_gauge_template`), and `features` mapping every template slot to a distinct existing fixed landmark ID. |
| `positions` | Exact original observation group → display `label` and `site_priors` giving explicit nonnegative weights for **all** sites. |
| `frame_hypotheses` | Hypothesis ID → `label`, explicit `prior` weight, and `frames` containing the existing point-scene rotation, Gaussian translation mean/covariance, reference and generation declarations. |
| `shared` | Explicit shared-variable covariance declarations matching the original observations; `{}` only when none is declared. |

Weights within each position and the frame-hypothesis family normalize separately;
their product is the **declared independent prior** for a joint condition. At least
one weight in each family must be positive. Zero-prior alternatives remain recorded.
Positive weights that would underflow during normalization or joint multiplication
refuse instead of silently removing modes. Coupled assignment priors or exclusivity
constraints need another explicit model; this compiler does not invent them.

For a hand template, use all 25 original slot names and explicit template/site
geometry. An observation's `group` supplies the position identity. The receipt
adapter derives that group from original acquisition/reference/source/window identity;
the raw `site_id` label remains audit and **does not become a likelihood input**.
Inspect exact group IDs in original-point details. Undeclared groups remain waiting
while supported originals proceed. There is no automatic window segmentation, group
allocation, site discovery or split of mixed physical positions under one group.
An explicit model revision can add a known group within the existing bounds.

All original point slots and their supplied independent covariance/shared loadings
enter the existing joint likelihood. No window mean, thinning, shape gate or fitted
Nestbox transform is inserted. Template and site transforms do not automatically
supply an uncertainty model: stable template errors and correlated tracking errors
must be declared consistently in original observations and the scene. This profile
uses the existing **proper Gaussian translation priors** and finite rotations; it
does not silently substitute the older `RigidPositionsModel`'s flat-translation,
averaged-position likelihood or its empirical fixture noise. No old run is replayed.

The desktop and shared XR view show readable whole-placement interpretations and
site alternatives; exact group, condition and feature identities remain inspectable.
Spatial alternative inspection remains read-only. Rounded probabilities, including
100.00%, are conditional on this finite explicit model, not physical confidence.
Physical display registration, a calibrated live hand likelihood and acquisition
remain separate work; neither starting this profile nor opening XR captures data.

Bounds: 1–128 template slots, 1–8 sites, 1–8 declared positions and 1–32 joint frame
hypotheses, further limited to **256 complete conditions** and 1,024 features.
For example, two sites across eight positions and one frame hypothesis already
use all 256 conditions. Both declaration and complete compiled scene must fit
2 MiB. Existing point, latent, queue and response bounds remain; no latency/heap
guarantee. Excessive expansion refuses; alternatives and evidence are never pruned
to fit. See [new synthetic examples and checks](../reconcile_plugins/test_site_scene.py).

Checks exercise original 25-slot observations through real HTTP authority, leased
partial selection and actual solver: the first placement's provisional Front choice
revises to Rear when the second placement arrives, old claims survive, both arrival
orders agree on posterior/basis and final numerical poses, and outage/restart/grant
loss retain existing behavior. A separate receipted-input case preserves original
native time and wrong raw labels while independent reasoning proceeds and numerical
mapping remains pending. Site-profile revision/restart and actual client/shared
renderer checks cover the same running application, not a parallel demonstration.

## Explicit scene revisions

The desktop's **Revise the scene model** form accepts a complete point-scene file
and optional matching display geometry. It retains original measurements and old
claims, immediately recomputes the independent posterior from the new original
prior and all currently available original evidence, and lets normal application
steps publish revised claims and selection. No Nestbox calculation is consulted
to accept the model. Pending delivery and ambiguity do not block useful inference.

For example, original measurements in a previously unsupported reference can
already be retained and inspected. An explicit revision declaring that reference,
its generation, rotation and translation prior makes those originals usable
without reimporting or retagging them. Its frame must already exist in the exact
numerical definition. This operation does not create numerical frames, migrate a
domain/epoch/definition, infer reference identity, generate a clock mapping or
rewrite measurement uncertainty. Shared covariance and fixed landmarks must remain
compatible with original evidence and the numerical definition. Physical reference
continuity still needs an actual supported binding.

Trusted code can call the owning runtime directly:

```python
ack = runtime.revise_scene({
    "operation_id": unique_operation_id,
    "expected_scene_sha256": runtime.status()["configuration"]["scene_sha256"],
    "scene": complete_scene_declaration,
    "geometry": matching_geometry_or_none,
})
```

`POST /configuration` accepts this same JSON with the existing process token,
Host and Origin checks. The expected hash must match the current scene; an old
scene basis refuses before a write. Deliberate edits are ordered configuration
decisions, not measurement-arrival evidence. Equivalent active model and original
evidence still produce equivalent reasoning regardless of their delivery history.
The returned acknowledgement contains the operation ID, revision number and scene
and revision hashes. The stable `binding` remains the initial application identity;
the separate `configuration` field names the active model. Browser state and spatial
geometry use that active model, and delayed older revision replies cannot redraw it.

Validation considers all owned originals and current authorized remote originals.
An aged remote read refuses the attempted revision before writing. During an outage,
validation uses owned originals and the visible posterior is local-only; later
remote evidence can still reveal an incompatible declaration. A permission/history/
schema refusal remains latched even if a local model correction is accepted.
Explicit Resume is still required after correcting it. Model revisions preserve
input-history checks, lease state and component failure backoff.

The existing journal commits the complete request before acknowledgement or use.
Exact explicit retries recover their original acknowledgement, including after
restart or later revisions; changed reuse of an operation ID refuses. The page
retains exact request bytes for **Retry exact request**, with no automatic retry.
Clearing that retry only clears browser memory and cannot undo an accepted edit.
Page closure loses pending retry memory, so retain the source files and inspect
current state before another submission. If a journal write or subsequent local
installation fails with an uncertain durable outcome, reopen the app to reconstruct;
Resume and further revisions refuse in that process. Invalid declarations leave
the previously running model and accepted observations intact.

Restart with the **initial** scene/definition and same owned directory. The journal
replays the validated revision chain, reconstructs the latest configuration, and
infers anew from originals. Old model declarations are configuration history, never
extra likelihood evidence. Omitting geometry deliberately removes the prior object
overlay; supplied geometry must bind the new scene and unchanged definition exactly.
The last accepted geometry reconstructs with its revision.

Bounds: 32 revisions, 64 MiB total binding journal, 6 MiB revision HTTP envelope,
2 MiB each for scene and geometry; existing inference/response limits also apply.
Validation can block the single owner and exceed the browser's action timeout;
that timeout does not cancel acceptance. These are not heap, latency, power-loss or
atomic-filesystem guarantees. Journal hashes detect inconsistent content, not
authenticated provenance. A cold restart has no external anchor to detect removal
of a complete valid history suffix or a consistently forged history. Ordinary
research retention and disposal duties apply to configurations and original data.

Checks use new synthetic originals through actual HTTP authority, leases and solver:
an explicitly added reference revises existing labels without losing early progress,
both arrival orders reconstruct the same result for their full evidence, exact
lost-reply retry is idempotent, and an actual app child killed after durable revision
acknowledgement restarts with the initial scene and recovers the accepted revision.
Authority restart, permission latching, stale reads, incompatible models, uncertain
journal writes, retained backoff and browser delayed-reply handling are also checked.

## Spatial workspace

The application now renders original measurements, conditional feature positions,
declared object wireframes and a selected correspondence in an interactive 3D
workspace. Drag to orbit, scroll to zoom, and click a point to inspect its exact
source IDs, original coordinates, native clock/time, current interpretation and
marginal alternatives. Native integer nanoseconds are sent as decimal strings to
avoid browser integer rounding. Selecting an interpretation is inspection only;
it never publishes a claim, changes the prior or selects an association.

The default follows the provisional joint MAP. Other declared conditions remain
inspectable even when their floating-point probability is zero. Each condition's
frame translation mean and covariance are computed from **all supported original
evidence**, jointly marginalizing shared errors. The same square-root reduction as
the likelihood supplies these conditional moments; the existing small/high-latent
profile uses its dense Gaussian calculation. An unobserved frame retains its
explicit prior. No Nestbox fit or previous posterior supplies an informative prior.
Modes are never averaged into a single pose. Purple ellipses show one-sigma
**conditional frame-translation** contours, not predictive noise, joint uncertainty
across displayed features, physical accuracy, or uncertainty about unmodelled states.
The finite condition supplies rotation; it is not a continuous rotation posterior.

Choose the original frame/reference/generation to inspect. A different or unsupported
reference can show its original points, but gets no inferred feature/object overlay.
The view pages at256 original point slots, in canonical ID order, with total/next
counts. Paging never truncates inference or changes the evidence basis. At most128
contexts are listed; beyond that spatial inspection is unavailable while inference
continues under its existing bounds. Features remain bounded at1,024; display-only
objects at128/4,096segments/2MiB. The existing2MiB HTTP reply bound applies separately.

`GET /spatial?basis=HASH&context=KEY&condition=ID&offset=0` binds the exact posterior
basis and original context. The runtime checks current authorized input availability
before and after projection when remote evidence is involved. A changed basis,
aged read or refusal withholds geometry; offline local-only reasoning can still
project owned original evidence. Browser state and spatial replies must agree on
model, basis, context, condition and geometry hashes, and each has a5s age bound
including request duration. This is not an atomic remote snapshot or continuous
authorization. Ordinary research read-copy/disposal duties remain.

By default XR displays the same scene **at life size in a virtual inspection space**. Look at
an original point and use the right controller trigger to inspect it; the world
controls switch condition/frame or exit. You can walk around the geometry. Its
presentation translation is fixed on entry/frame change and re-anchored after XR
reference reset; it never changes an evidence coordinate or claims physical lab
registration. Hidden/missing viewer clears drawing and interaction. Exit/reload
leaves the continuous application running. No actual headset entry was performed
in software verification. The explicit current-reference mode described above can
draw samples from this same live collector reference without the presentation
translation. The conditional comparison below can project another reference into that live
reference. Measured physical registration and a calibrated live sensor model
remain separate work.

### Comparing independently recorded references

Choose an **Original frame**, then **Display in reference** to project those
originals into another declared reference under the inspected finite condition.
Orange marks projected originals; their stored coordinates, source IDs and native
times remain unchanged and appear beside the derived display coordinates when
picked. Gold features and declared objects follow the same relationship. Changing
the original frame with the same display reference keeps the orbit camera, so the
recordings can be inspected in the same coordinate system. Inspection does not
register new frames, publish a claim, edit a model or select an interpretation. Returning to **Original coordinates** is explicit.

Both frame/reference/generation triples must match the chosen condition exactly.
Unsupported original contexts remain inspectable without comparison. A comparison
request with an absent, unsupported or malformed target refuses; there is no silent
identity or original-coordinate fallback. Empty declared frames are available with
their explicit prior and labelled **prior**. All supported original evidence informs
the relationship, including evidence outside the displayed 256-point page.

For the point model's `p_frame = R_frame p_gauge + t_frame`, the conditional
source-to-target relationship is `R = R_target R_source^T` and
`t = mean_target - R mean_source`. `PointSceneModel.conditioned_pair` reconstructs
the frame moments and the requested source/target cross-covariance block from the
existing joint Gaussian reduction. Its relative translation covariance is
`C_target + R C_source R^T - C_target,source R^T - R C_source,target`.
Shared errors therefore retain their cancellation or correlation; adding the two
marginal covariances would be incorrect. The existing high-latent dense profile is
also supported. A frame compared with itself has exactly identity/zero relative
covariance. The likelihood, original priors and all alternative modes are unchanged.

The purple contour now represents **conditional relative translation** for this
one condition, in target coordinates. It is not predictive point noise, independent
uncertainty for each displayed feature, continuous rotation uncertainty, calibrated
confidence, or a physical survey. Displayed points themselves participated in the
inference, so the contour must not be read as their independent error envelope.
Only display axes clamp tiny negative covariance roundoff; original moments remain.

The existing `/spatial` query accepts an optional `target=CONTEXT_KEY` and returns
`projection` or null alongside the untouched source page. The result binds both
exact contexts to the same model/basis/condition/geometry and authorized read;
validation before and after projection, refusal clearing, local-only scope and
reply-age limits remain. The browser also checks the intended target, proper
rotation and finite covariance/axes; old or delayed responses cannot change the
chosen reference. No new cache, store, transport or numerical service is introduced.

XR's **Compare reference** control cycles the explicit display choice. Virtual
inspection remains the default. The current-reference option uses zero presentation
offset only when the **target** (or original context without comparison) matches
both the collector descriptor and the actual live reference object. A model-derived
relationship is still conditional, even when drawn there. Reset/re-entry/mismatch
withholds geometry, with no virtual fallback; it does not retag an old sample.
Bird and controller picking use the displayed coordinates while exposing original
source coordinates. Reference/condition/page/basis changes clear held intent.

Verification uses new synthetic scenes and actual HTTP authority/app/leases/solver:
early partial estimates, subsequent revision, reverse arrival, reconstruction,
permission clearing, prior-only frames, shared-error cancellation, independent
Gaussian oracles for both numerical profiles and full-evidence paging. Actual
client/shared-renderer checks cover projection, original details, Bird selection,
current-reference matching/reset and malformed/aged replies. No headset entry or
physical registration was performed. Existing point, condition, response and
single-owner latency limits remain; this adds one requested 3×3 cross block.

### Inspect both recordings together

After choosing a distinct **Display in reference**, explicitly enable **Show target
recording alongside projected source**. Orange points are source originals projected
by the inspected condition; cyan points are untouched target-reference originals.
Waiting originals remain grey. Pick either set to see its own original
frame/reference/generation, coordinates, source IDs, native clock/time and conditional
correspondence. Derived display coordinates are separate; target originals are never
transformed a second time. Hiding a target page clears its point selection.

Each recording has independent256-point pages (at most512 displayed originals).
Desktop offers previous/next target controls; XR **Show target / Hide target** and
**Target points** toggle the overlay and advance/wrap its page. Source paging stays
independent. Exact self-reference comparisons keep one page; requesting a duplicate
self overlay refuses. Empty target recordings are valid empty pages labelled by their
prior. No point matching, simultaneous acquisition, clock equivalence, segmentation,
physical accuracy or measured registration follows from drawing recordings together.
Original native timestamps can differ and remain individually visible.

`SceneRuntime.spatial(..., target=key, target_offset=0)` and the existing GET
`/spatial?...&target=key&target_offset=0` return an `overlay` page or null. The target
page is included in the **same** current model/evidence/condition/authorized-read
response as the source. Both pages use all supported original evidence for the
unchanged conditional relationship. There is no second fetch, client, private cache,
likelihood input or publication. Missing/duplicate/malformed query fields, unsupported
references and invalid pages refuse. The browser checks both complete page bounds,
target identity, IDs unique across pages and intended offset; a missing or delayed
overlay cannot be silently substituted. Changed layout/page/basis clears held intent.
Existing current-live-reference matching, read-grant refusal, local-only outage,
5-second freshness, capture Stop priority and explicit recovery rules still apply.

The existing2 MiB response bound remains: an oversized combined response is unavailable,
without dropping evidence or clipping either page. Existing10,000-point inference and
all model/queue bounds remain. Work stays on the serialized owner and can block;
no total-latency, memory or physical-confidence guarantee is added. The purple contour
still describes only conditional relative translation, not either point set's
independent error or a residual-based calibration.

New actual HTTP checks exercise520 retained originals,512/260 visible points across
independent pages, early partial numerical progress, unchanged remote inputs, later
revised interpretation, reverse arrival, reconstruction and read aging. The actual
client/shared renderer checks both colors, source/target picking and exact original
details, target paging, malformed/aged refusal, reset withholding and no inspection
writes. All fixtures are explicitly synthetic; no headset capture or wearer test.

### Declared lab geometry

An optional `--geometry FILE` supplies `labspace-scene-geometry-v1` with exact
`scene_sha256`, `definition_sha256`, the spatial definition's gauge `frame`, and
`objects` containing distinct `id`, `label`, `segments` (pairs of3D metre points)
and `provenance`. It validates before queue initialization. Geometry is display-only:
it does not become a measurement, feature constraint, likelihood or queue binding.
Responses carry its exact hash. An explicit scene revision can replace or remove
the overlay while running; accepted revision geometry is retained in its journal.

The existing Vantage resource and carrier23/nest4 dock can be exported without
copying geometry or guessing their relation to the configured scene:

```sh
python -m scene_app.geometry --scene SCENE.json --definition DEFINITION \
  --vantage-to-gauge EXPLICIT_TRANSFORM.json --output NEW_GEOMETRY.json
python -m scene_app.server --setup MODULE:FACTORY --scene SCENE.json \
  --definition DEFINITION --geometry NEW_GEOMETRY.json --directory OWNED_DIRECTORY
```

The required transform file is a proper4×4 `T_gauge_vantage` in metres. Identity is
appropriate only when the caller's gauge is actually the resource's Vantage frame;
no default is supplied. `--dock-carrier-position` and `--dock-nest` are explicit
overrides. The same transform places both wireframe and dock; resource/placement
hashes and the declaration are retained in provenance. Dock seating remains
unverified, and the coupling cue remains illustrative. No arm pose, motion or
hardware readiness is inferred from this geometry.

Checks use new synthetic measurements through actual authority/API/leases/solver,
HTTP spatial replies, revisions, outage/restart and read-grant loss. Analytic and
independently assembled dense Gaussian checks cover shared uncertainty floors,
zero covariance,10,000 points, paging and the high-latent fallback. Browser/shared
renderer checks and an actual labelled synthetic desktop preview exercise point
inspection and alternative geometry. Tests make no calibrated-live-model claim.

## Set up a new capture reference

**Set up this capture reference** connects the foreground collector to the existing
rigid-site scene revision path. Load the capture profile and open XR to obtain its
actual descriptor, then supply a small explicit declaration containing only:

- `position`: the placement's `label` and complete `site_priors` keyed by existing
  site IDs. The collector's current `group` identifies this placement.
- `frame_priors`: one entry for **every** existing `site_profile.frame_hypotheses`
  ID, each containing `rotation` (proper3×3), `translation_mean` (metres) and
  `translation_covariance` (proper Gaussian3×3, square metres), with exactly the
  meanings used by the [point model](../reconcile/POSTERIOR.md). Supply these from
  justified setup assumptions; neither a previous fit nor the headset supplies them.

To prepare the complete loaded [capture placement list](#foreground-hand-capture-and-the-current-xr-reference)
in one revision, check **Prepare all loaded capture placements**. Supply a declaration
with `positions` and `frame_priors` instead of the single-placement shape above:

- `positions`: exactly every distinct loaded group → its complete explicit position
  declaration. Several profiles with the same group retain one modelled placement.
- `frame_priors`: exactly every distinct loaded frame → every existing joint frame
  hypothesis → its explicit `rotation`, `translation_mean`, `translation_covariance`.
  Each frame must already exist in the fixed numerical definition. Sharing an actual
  XR reference does not supply or copy a numerical pose prior.
- For a coupled-prior scene, each position supplies only its label, and `joint_prior`
  supplies the COMPLETE replacement table for **all resulting placements**, including
  unchanged ones. No intermediate partial expansion or marginal-product guess occurs.

The collector supplies one descriptor per distinct frame/group pair, in loaded order;
different profile settings for the same pair do not create another placement. All
1–8 descriptors must have the same current reference, generation and native clock.
The preparation reviews all former/proposed positions and frame priors together and
returns one complete ordinary scene revision. One invalid later entry refuses the
whole preparation. Existing 8-placement/256-condition limits still apply to the full
result, including unchanged placements and zero-prior alternatives. Multiple profiles
do not imply segmentation, simultaneous acquisition or physical site identity.

Click **Prepare model for current reference**. The server copies the current site
profile, explicitly sets the requested placements and each hypothesis's affected frame priors,
then fills only the reference ID and generation from the collector descriptor.
It validates the complete expanded model against the fixed numerical definition
and available original evidence. It does not copy an old pose prior or create a
frame, clock map, sensor uncertainty, reference transform or observation. All other
positions, frames, hypothesis priors, sites, template and shared errors remain.
The native clock ID is retained in the review; this static site model does not use
it to manufacture a mapped time.

Review the previous and proposed frame priors/position before clicking **Apply
prepared model**. The complete ordinary revision can also be exported as JSON.
Preparation does not change the working interpretation, queue, claims, selection
or journal. Applying uses the same protected `/configuration` route and durable
journal as a full scene file, and repeats validation against then-available originals.
Original evidence, including any now-waiting older reference, remains exact.
Replacing one numerical frame's reference does **not** keep both references supported:
use another frame already present in the fixed definition when both should remain
modelled independently. No physical relationship between them is inferred.

Existing declared geometry is preserved in its exact gauge coordinates; only its
scene-hash binding changes. It supplies no evidence. The review identifies this
preservation. Invalid geometry, missing frame priors, unallocated frames, incomplete
site priors, unsupported models and complete-expansion bounds refuse without a
write. This helper supports rigid-site profiles; the complete scene-file workflow
remains available for other point scenes.

Capture must be stopped and its pending sample resolved before preparation or
application. Applying leaves capture stopped. Reset, re-entry, a changed descriptor,
a new model revision, changed declaration, setup scope or any loaded/selected capture
profile invalidates the prepared proposal. Choosing all placements does not select a
profile, start sampling, or change uncertainty in any profile.
Replies taking more than5seconds are discarded. Unknown application acknowledgement
uses the existing **Retry exact request**, even after a reference reset: that retry
names the original proposed model and cannot retag it to the new reference. There
is no automatic retry. A page close loses an unexported prepared proposal/pending
retry; durable accepted revisions reconstruct normally.

Python `SceneRuntime.prepare_capture_scene(value)` and protected JSON
`POST /capture-scene` return the same complete proposal. The request has
`format: "labspace-capture-scene-setup-v1"`, `operation_id`,
`expected_scene_sha256`, `descriptor` (exact `frame`, `reference`, `generation`,
`group`, `clock`) and the `declaration` above. For the placement-list form, use
`format: "labspace-capture-placements-setup-v1"` with `descriptors` (a list of those
same exact descriptor objects) instead of `descriptor`, and the batch declaration
above. Duplicate pairs, mixed reference/generation/clock, missing or extra position
or frame entries, and incomplete hypothesis priors refuse. The browser checks the
entire returned descriptor list and its actual live reference object before applying
or exporting. Preparation is read-only despite using POST for its explicit bounded body. Request and complete preview are each
at most2MiB; no truncated model is offered. Existing revision/model/history limits
also apply. Local-only validation is marked; a permission refusal remains latched
through preparation and application until explicit Resume. Later evidence can
still reveal incompatibility. This helper is not calibrated registration or an
automatic reference-discovery system.

New software tests use actual browser-generated synthetic originals and real
HTTP authority/app/lease paths. They assert read-only preparation, early alignment
while new-reference points wait, immediate independent progress after revision,
later Front-to-Rear revision, reverse-arrival equivalence, original/history
preservation, outage/restart and exact lost-ack recovery. Browser/shared-renderer
checks use those real HTTP replies and synthetic reference objects; no headset or
physical capture is exercised.

## Known-correspondence capture setup

For `labspace-known-point-scene-v1` or `labspace-known-spatial-scene-v1`, the existing
**Set up this capture reference** panel can prepare registration of a new foreground
reference and its declared slots. Load explicit capture profiles with the intended
new native/numerical frame name, open XR, check **Prepare a known-correspondence
reference**, and choose the current hand placement or **all loaded capture placements**.
Optionally include the loaded reference-axis profile. Axis-only setup works without a
hand profile. Opening XR or preparing a model emits no measurements.

Supply one declaration with exactly `frames` and `bindings`:

```text
frames:
  each NEW frame named by the requested profiles:
    owner: explicit frame owner ID
    initial: explicit proper 4-by-4 T_gauge_frame numerical seed
bindings:
  each requested group:
    every requested original slot: existing numerical feature ID
```

The matrix maps that frame into the numerical definition's gauge. It is an optimizer
seed, **not a pose prior, measured registration, or identity-continuity assertion**.
No seed, frame name, correspondence, feature, noise or clock mapping is filled in.
Existing frames take no replacement seed. After a reset, an old registered numerical
frame cannot be recycled for the new context; load a profile naming a fresh frame.
Hand and axis profiles may deliberately name the same new frame; they then share
one registered pose. Every hand descriptor has all 25 canonical joint slots; an axis
descriptor has its one supplied slot. Axis setup requires the mixed known-spatial
scene format. Their feature kinds must match. Features must
already exist in the definition; appending points or directions uses
the complete configuration form first. Axis uncertainty remains in its separate
explicit profile and is checked on original ingress.

Requested slots can add correspondences or repeat identical existing ones. They
cannot change an old correspondence; use an explicit complete scene revision for
relabeling. Other groups/slots remain exact. Profiles sharing a frame/group use one
hand descriptor. Different settings for that pair remain collector settings, not
new modelled placements. The helper adds no placement discovery or segmentation.

**Prepare** shows the exact source-qualified descriptors, old/new registration
lists, previous bindings and complete supplied declaration. The browser verifies that the prepared registration table is exactly the current
table plus the requested contexts, including the actual definition returned for Apply.
Preparation writes nothing and never invokes a fit. Old frames, initial seeds, feature definitions, fixed/estimated
choices, original records, claims and model assumptions remain unchanged. Display
geometry keeps its coordinates and provenance; only scene/definition hash bindings
change. Validation includes then-available authorized and owned originals, both
before/after read-age checks, the existing extension rules and known-policy bounds.
Offline/refused preparation is labelled local-only and does not clear a refusal.

**Apply** submits one ordinary durable configuration revision. Capture remains
stopped; hand Start and Record reference axis are separate explicit actions. A lost
acknowledgement retains the exact revision, including its complete definition, for
manual retry even after a reference reset. Accepted history reconstructs from the
INITIAL files and same owned directory. Unapplied review is invalidated by mode,
scope, declaration file, profile settings/selection, actual XR reference object,
reference generation or model changes. A later arrival is revalidated on Apply.
There is no auto-retry, auto-capture, saved fit as evidence, or second store/client.

The same `SceneRuntime.prepare_capture_scene` / protected `POST /capture-scene`
accepts `labspace-known-capture-setup-v1` with exactly `operation_id`,
`expected_scene_sha256`, `expected_definition_sha256`, `descriptors`, `declaration`
and `format`. Each descriptor contains `origin`, `native_frame`, `session`,
`reference`, `generation`, `group`, `clock`, `kind` (`hand` or `reference-axis`) and
ordered `slots`. All use the application's origin and same actual acquisition,
reference, generation and native clock. Preparation returns the existing preview
format with an ordinary complete revision request; it does not create an evidence
record from the descriptor or assert that its clock is mapped.

At most eight distinct hand frame/group pairs and one axis descriptor may be prepared
at once. The resulting known profile retains at most 16 registered contexts; all
other feature/evidence/definition/revision bounds still apply. Preparation request
and complete preview each remain at most 2 MiB; oversized responses refuse without
truncation. Validation can block the single owner; a client timeout does not cancel
server work. Review/export copies live only in browser memory until retained by the
caller. Existing exact-retry and owned-history duties still apply.

## Shared template alternatives

A scene can now retain several **explicit finite template hypotheses**, such as
separately supplied candidate geometries for the same rigid object. One template
choice is shared across **all placements** in a complete condition. Later original
measurements can revise that choice and earlier site assignments together. This is
an explicit stable-template model, not an automatic estimate of hand deformation,
tracking error, mount geometry or calibrated accuracy.

Use the existing compiler, startup, scene revision and capture-reference setup paths
with `format: "labspace-rigid-template-scene-v1"`. The declaration has exactly
`format`, `id`, `templates`, `sites`, `positions`, `frame_hypotheses` and `shared`.
The last three fields have the same meanings as the single-template profile above.
The two geometry fields are:

| Field | Complete declaration |
| --- | --- |
| `templates` | Template ID → `label`, nonnegative `prior`, `points` mapping original slots to metre coordinates, and `features` mapping **every site ID** to a complete slot → fixed-landmark-ID map. |
| `sites` | Site ID → `label` and proper4×4 `transform` (`T_gauge_template`), shared by all template alternatives. Feature IDs now belong to each template. |

All templates must describe exactly the same slots. Every template/site/slot needs
a distinct landmark ID, already present with the exact transformed coordinates in
the fixed numerical definition. There is no landmark allocation or definition
migration. Unused old landmarks may remain in that definition. A template cannot
silently replace the geometry behind an existing landmark. The original
`labspace-rigid-site-scene-v1` declaration and its condition IDs remain unchanged.

The complete prior is the product of the separately normalized template weight,
joint-frame weight and every placement's site weight. This **declares prior
independence**; evidence can make their posterior choices dependent. The compiler
keeps every combination, including repeated use of one site and zero-prior modes.
It refuses positive underflow. Template uncertainty is represented by separate
finite modes, never an averaged shape or extra independent Gaussian error. Any
additional shared template/tracking errors must still be supplied explicitly and
consistently in the observations and model. No covariance is learned from the
spread between templates, residuals or an earlier answer.

All original slots, native clocks, independent noise and joint shared loadings
enter the existing point likelihood unchanged. No fit controls admission. The
working interpretation is one complete joint MAP condition; the **Shared template**
marginal shown on desktop is a sum over those conditions, not another selection.
Readable template labels also appear in XR's joint-condition choices. Inspection
shows all sites of that condition's selected template, with its feature correspondences,
without drawing other template shapes simultaneously or publishing,
relabeling originals, altering priors or changing the working answer.

Capture setup preserves every template, its prior and its landmark bindings while
preparing the explicitly requested reference/placement change. Application uses the
ordinary durable revision journal and manual exact retry. Reopening with the initial
scene reconstructs the accepted revision. Existing freshness, refusal/Resume,
local-only outage and current-XR-reference rules apply unchanged. Native-only
capture remains numerically pending for time while independent interpretation
proceeds; this profile adds no clock mapping or sensor acquisition timestamp.

Bounds:1–8 templates,1–128 identical slots,1–8 sites/placements,1–32 joint frame
hypotheses, at most256 **complete** conditions and1,024 total template/site features.
For example, two templates and two sites across seven placements with one frame
hypothesis exhaust256 conditions. Declaration and compiled model remain bounded
at2MiB; all queue, latent, point, response and revision limits still apply. No
pruning, truncation, total latency or heap guarantee is added.

New artificial tests exercise early partial numerical progress, later shared-template
and site revision, exact plain-point likelihood equivalence, reverse-arrival
inference, read-only spatial inspection, owned-authority crash/restart, permissions,
browser-generated native-time capture, explicit setup/revision and lost-ack recovery.
All authority databases are newly created. They provide software verification,
not calibrated templates, live noise settings, headset feel or physical registration.

## Explicitly coupled template, frame and placement priors

Use `format: "labspace-rigid-joint-scene-v1"` when the finite choices have a known
prior relationship. This profile uses the same compiler, original point likelihood,
continuous application, capture, revision journal and spatial inspection. It supplies
one complete joint-prior table; no product of marginal probabilities is substituted.
For example, an explicitly declared constraint can give some simultaneous placements
zero prior weight while retaining them as visible alternatives. The software does not
infer exclusivity, physical occupancy, object identity or any such constraint.

The declaration has `format`, `id`, `templates`, `sites`, `positions`,
`frame_hypotheses`, `shared` and `joint_prior`. Geometry and fixed landmark bindings
have the same meanings and limits as the template profile above. In this profile:

- Each template has `label`, `points` and `features`, with **no** `prior` field.
- Each position has only `label`, with **no** `site_priors` field.
- Each frame hypothesis has `label` and `frames`, with **no** `prior` field.
- `joint_prior` is a list of rows with exactly `template`, `frame_hypothesis`,
  `sites` (a complete position-ID → site-ID map) and finite nonnegative `weight`.

Supply exactly one row for **every** template × frame hypothesis × simultaneous
site assignment, including zero-weight rows and same-site assignments. Missing,
duplicate, unknown or partial assignments refuse. Weights normalize once across
that full table; all-zero mass and positive underflow refuse. Independent-family
weight fields refuse rather than being ignored or multiplied into the table.
The old independent profiles retain their original behavior and condition IDs.
Joint-profile condition IDs name the same complete assignments, independent of row
order; the retained full declaration still contributes to the model hash.

The working answer is the complete joint MAP. A marginal template winner and
marginal site winners can name a different combination, so they are never assembled
into an answer. Desktop and XR label the explicit joint prior; marginal displays and
alternative inspection remain read-only. An explicit zero prior is a modelling
assumption, not a measured impossibility or confidence claim. A later explicit model
revision can change it; previous posteriors, selections and numerical fits are never
used to set the table. Every infer uses the declared prior and all supported originals.

For **Set up this capture reference**, supply `position: {"label": ...}`,
`frame_priors` for every joint frame hypothesis, and `joint_prior` containing the
**complete replacement table** for all positions after the change. This is required
also when updating an existing position. Adding a position never copies or
factorizes the previous table. The preview includes the former and proposed full
tables. Other geometry, position labels, frame declarations and shared errors retain
the existing setup semantics. Preparation writes nothing; explicit Apply uses the
ordinary durable revision and exact manual retry. Capture remains stopped. Unknown
acknowledgement, reset, stale read, refusal and reconstruction rules are unchanged.

This couples the **finite choices**, not the continuous Gaussian variables inside a
condition. Existing joint shared-error accounting remains mandatory. No sensor
uncertainty, acquisition-time mapping, measured registration or calibrated live
model is supplied. All complete combinations count toward256 conditions even when
most weights are zero; templates/features/bytes and other application limits remain.
There is no pruning, sparse expansion, new numerical definition or latency guarantee.

New checks cover declared joint mass versus products of marginals, coupled frame
choices, joint MAP versus separate marginal winners, zero modes, complete table
validation and256-condition refusal. Actual HTTP checks cover early partial solves,
later template/site revision, both arrival orders, original and old-claim retention,
authority outage/restart, permissions, native browser capture, complete setup review,
durable revision and lost-ack recovery. Synthetic geometry/noise remains test-only.
