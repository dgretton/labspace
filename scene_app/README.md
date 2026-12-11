# Continuous scene application

This is a working application profile for the independent [posterior reconciler](../reconcile/POSTERIOR.md): explicit measurement ingress, durable local history, revisable interpretation, immutable proposal publication, real leased selection, downstream estimation and one continuous desktop/WebXR view. It is separate from the older conservative `SiteRuntime` profile and the historical gate-journal observer. There is no mandatory shape/stillness/fit-consistency gate.

The supported model is still the explicitly configured finite [point scene](../reconcile_plugins/point_scene.py). This is an integration of that model, not automatic discovery of every lab condition or a calibrated live hand sensor model. It does not infer absence, contact, dropout, physical frame continuity, or sensor noise. No device is captured or controlled by starting the application or opening its view.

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

The scene and exact spatial definition are read once, at most 2 MiB each. The point model's static fixed features must exactly match the definition's gauge-frame landmarks, with declared frames and rotations. The standalone model's moving features are not silently projected as static landmarks. Restart with the same directory and exact configuration. A different scene/definition/node/domain refuses before the observation queue opens. An initialized application with a missing queue or missing binding refuses rather than starting fresh. No model migration or source-directory scan is performed.

The existing `Journal` stores the exact configuration hashes and initialization marker in `binding.jsonl`; the existing `ObservationOutbox` stores original measurements in `observations.sqlite`. Both hold writer ownership. All retained observation bytes/checksums validate on open and before steps, including acknowledged entries. No posterior, remote-read or solver-result cache is persisted. Do not open a historical authority DB as an application queue. One serialized writer per node/domain remains required, including other applications outside this directory.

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

The desktop and XR panel are presentations of the same application state. XR entry is explicit; hidden/blurred or missing viewer poses clear controls/display; reference reset re-anchors only the panel. No hand-pose capture, object placement or physical alignment of the view is performed. The UI does not bind its display reference to an evidence frame or treat XR reset as measurement continuity. Existing bounded acquisition pages are unchanged.

## Bounds and verification

One owning thread serializes ingestion, inference, writes, reads and HTTP requests. The runtime itself starts no worker/timer; the command runs its owner loop (healthy runtime cadence 1 s, HTTP idle wait at most 0.2 s). A blocking solver/backend call delays HTTP and other progress. Browser requests time out after 3 s (explicit actions 5 s); this does not cancel server work. Stale replies hide details after 5 s, conservatively adding full request duration and server read age. No total latency, heap, disk or thread guarantee is claimed.

Defaults: 16 observation appends/step (1–128), 16 proposal appends/step (1–16), 100 solver iterations (0–1000), 5 s read/estimate age (positive up to 60 s in Python). Queue: 10,000 observations/64 MiB existing encoded-content accounting; per-ingress message and HTTP response at most 2 MiB. The point model and application reasoner now support **10,000 point records / 64 MiB**, 256 finite conditions, 1,024 features and 32 shared variables of dimension at most 32. Each point slot counts separately; this is not 10,000 multi-joint windows. The square-root Gaussian integration supports up to128 referenced latent dimensions per condition (shared errors plus frame translations); for fixed dimension cost grows linearly with point count. Larger latent models retain the original dense path for at most128 supported points. Full originals and all shared dependencies remain; no point thinning, posterior-as-prior update or confidence shortcut occurs. See [numerical method and bounds](../reconcile/POSTERIOR.md#bounds-and-checks). These are separate limits: reaching the reasoner's capacity visibly refuses inference while already accepted queue history remains intact; it does not silently discard observations or choose an arrival-dependent subset. This is not yet an unlimited high-rate collector or an automatic live model migration.

A full-history real-HTTP check now exercises41 observations/164 points: a provisional A interpretation revises to B before delivery finishes, estimates already exist during partial selection, an authority outage leaves local reasoning available, and application/authority restart reconstructs the original queue and exact final selection. Reversed arrival yields the same final posterior and alignment; old A claims remain history. Separate analytic checks retain the shared-error floor at10,000 points.

The integration tests also exercise early numerical progress with pending delivery, ambiguous-to-revised labels, equivalent information under reverse/batched arrival, native-time reasoning without a fit, unknown references alongside supported data, exact retry after real observation/claim commits, runtime and actual-command crash/reconstruction, owned authority crash/restart, permission loss between components/resume, missing/corrupt files, argument bounds, ownership/reentry and real app HTTP ingress. The browser checks consume real HTTP test responses through the actual client and shared renderer. Only new synthetic fixtures/authority DBs are used; no historical run or hardware is touched.

```sh
python -m pytest -q scene_app/test_runtime.py scene_app/test_capacity.py \
  reconcile_plugins/test_scene_capacity.py
# The browser test takes the two JSON replies produced by the HTTP checks:
node --experimental-vm-modules scene_app/client.test.mjs \
  /new-test-folder/test_http_owned_authority_lost0/actual-http-replies.json \
  /new-test-folder/test_real_app_http_explicit_in0/actual-app-state.json
```

Next integration work includes actual live sensor-model/time bindings, richer application conditions, explicit model evolution and useful scene geometry. Receipt-backed collector delivery is now connected; it does not supply those missing models. The reusable reasoner stays Nestbox-free. This is a continuous executable workflow, not completed headset-on autonomy, live calibration, deployment, private custody or physical verification.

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

XR displays the same scene **at life size in a virtual inspection space**. Look at
an original point and use the right controller trigger to inspect it; the world
controls switch condition/frame or exit. You can walk around the geometry. Its
presentation translation is fixed on entry/frame change and re-anchored after XR
reference reset; it never changes an evidence coordinate or claims physical lab
registration. Hidden/missing viewer clears drawing and interaction. Exit/reload
leaves the continuous application running. No actual headset entry was performed
in software verification. Physical registration, automatic live acquisition and a
calibrated live sensor model are still separate integration work.

### Declared lab geometry

An optional `--geometry FILE` supplies `labspace-scene-geometry-v1` with exact
`scene_sha256`, `definition_sha256`, the spatial definition's gauge `frame`, and
`objects` containing distinct `id`, `label`, `segments` (pairs of3D metre points)
and `provenance`. It validates before queue initialization. Geometry is display-only:
it does not become a measurement, feature constraint, likelihood or queue binding.
Changing the file requires server restart; responses carry its exact hash.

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
