# Vantage resource and alignment

Labspace owns the Vantage geometry, deck sites and sentinel template, authoring,
probe/hand adapters, and 2D/VR views. Nestbox receives generic fixed features,
measurements and uncertainty declarations and performs the SE(3) solve. The basket
demo consumes those resources and estimates. The supplied armloop is unchanged.

## Run locally with Dana

Use the existing Python environment with NumPy, GTSAM and this version of Nestbox
(the generic `add_landmark(..., estimated=False)` option is required). From Labspace:

```sh
python vantage/server.py --config vantage/resources/vantage-20261207-conditional.json \
  --output NEW-RUN --port 18776 --seconds 300
```

The server binds loopback. Claude manages the existing Quest USB HTTP route locally
on windflower; preserve local edits and every run when updating. Open the printed
URL for the 2D resource view, provenance, authoring residuals and Nestbox status.
Select AR or VR explicitly and press **Enter and Start** for acquisition. There is
no automatic XR mode fallback. Default preparation is 600 seconds, capture 300;
preparation allows 10–900 seconds and capture 10–900 seconds. Page loads do not
start capture or extend deadlines. No rejoin; use a new output/run after ending.

Show one printed **left** sentinel and hide your own left hand. The right hand or
controller operates the lazy world panel: look at a button for 0.7 seconds, then
pinch or trigger. Matching desktop buttons work too.

1. After three seconds of reference settling, choose **Next site** until the actual
   site is displayed: track 17 front, track 17 rear, or track 4 second from front.
   These are operator declarations, not identities inferred from tracking handles.
2. Press **New view**. One second of settling precedes raw samples at at most 10 Hz.
   The first estimate needs at least 15 admitted rows spanning 1.9 seconds. Keep the
   sentinel seated while varying viewpoint. An active view supplies a rolling
   two-second window; a new explicit view preserves the previous window separately.
3. To move sites, select the new site, seat the sentinel, then start **New view**.
   At most 12 views are admitted. Missing/ambiguous tracking, source replacement or
   a frame gap over 250 ms ends that view; start another explicitly.
4. **Hand / Probe** switches to the selected left controller stylus. **Capture**
   records one original grip pose for the displayed enclosure feature and advances
   the guide. **Next point** skips/cycles labels; a new touch replaces that label's
   active selection while all prior raw touches remain in the journal. The selected
   tip hash/profiles must match. Its supplied `needs_review` acceptance is recorded;
   matching profiles do not verify the physical controller or tip mounting.
5. **Done** ends XR and drains queued records within the original deadline. Keep the
   fallback journal for any upload/exit failure. There are no automatic retries.

The turquoise wireframe is transformed only by Nestbox's returned estimate for
this session/reference. It remains a last-observation static estimate between
views, not evidence of continuing physical validity. Hidden/blurred visibility
**pauses sampling and controls without ending the run**. The partial hand view is
preserved and ends interrupted; when visible again, press **New view** to collect
a fresh window. Pending probe capture and armed pinch/gaze actions clear: request
the next touch explicitly. The panel and page keep `TRACKING INTERRUPTION xN`
with elapsed time and `Done = abort and restart if thorough`. World geometry is
withheld while paused; afterward the last-observation estimate remains labelled
as such. Visibility returning does not prove physical frame continuity; inspect
the interruption boundaries afterward or abort and start fresh for a thorough check.
The original deadline runs throughout, including stalled XR callbacks. Desktop
Done/Exit can end a paused run. A real reference reset, deadline or transport
failure still ends this viewer and removes its world placement. Arm-view's
separate reset-continuation behavior is unchanged.

When hand and at least three non-collinear probe correspondences exist, each saved
revision includes combined, hand-only and probe-only solves plus their disagreement.
The comparison uses the same immutable input selection. It does not test alternative
site labels. The 2D view shows the comparison and full residual/covariance details.
Opening a second page can inspect an active run but cannot acquire/rejoin it.

## Records and model

`resource-config.json` preserves exact configuration bytes. `packets/` contains
exact UTF-8 JSON and SHA256 receipts binding session, owner, sequence and record
count. Original positions, xyzw orientations, radii, viewer/source metadata and XR
clocks are retained. Start records `warn-and-continue-v1`; raw rows carry
`tracking_interruption_count`. Indexed `tracking-interruption-begin` / `-end`
events retain visibility state, wallclock, monotonic start/end times and duration.
These are diagnostics, not placeholder measurements or a physical-cause diagnosis.
`estimates/` stores immutable revisions with the full
`T_quest_vantage`, conditional 6×6 covariance, per-site/joint residual vectors,
original source IDs, input revision and model/configuration identities. Source
clocks remain native WebXR clocks. Solver time slot 0 is explicitly an algebraic
static slot, not TAI or a calibrated acquisition timestamp.

The fixed ideal geometry uses metres and right-handed x-right/y-up/z-front axes.
The adapter rotates both native frames into Nestbox's Z-up convention and converts
its transform/covariance back using Nestbox geometry operations. The deck transfer
assumes common seating orientation: 22.5 mm per track along x, 96 mm per site toward
−z. Relative to 17-front the declared offsets are `[0,0,-.384]` and
`[-.2925,0,-.096]`. No installed seating orientation is inferred from a handle.

The empirical hand model uses all 11 complete supplied clips across both runs:
per-joint 3×3 within-clip covariance, full correlated shape variation, and
empirical view-pose covariance mapped to each positional block. Each view-pose
block is inflated by 25 times the clip count: this block-diagonal covariance
dominates the joint shared linear perturbation covariance by Cauchy–Schwarz.
It is a local conditional approximation, not an extra pose observation.
Clip means keep full sample scatter (no division by sample count); clip-count
inflation prevents repeated views from claiming independent precision. Covariances
use explicit 10% diagonal shrinkage; the mixed pose chart uses a declared 0.1 m
lever arm. This is a conditional empirical model, not calibrated tracking noise.

The tip file supplies **no covariance**. Probe covariance therefore represents
same-data idealization discrepancy, conditional on the fixed accepted tip. Shared
absolute tip, SLAM and template errors remain unqualified. Full physical-accuracy
covariance and optimization-error bounds are unavailable; no motion is approved.
Hand/probe cross-correlation is unknown, so no covariance-sum chi² validation is
claimed. A stationary solve does not remove those limitations.

One worker runs bounded 30-iteration solves over latest selected input; it never
queues detached solves. At most 12 rolling windows of 21 rows, 20 probe labels,
2 MiB per packet, 64 MiB raw server data, 64 MiB derived-estimate archive,
32 MiB serialized client journal and 2 MiB outstanding JSON are allowed. Reaching
the estimate archive limit stops further estimation while retaining raw data.
These are serialized-byte/work limits, not heap or hard real-time guarantees.
Native solver interruption is cooperative. This is raw local research integration;
managed grant/custody/publication contracts are unchanged.

## Supplied December 7 replay

The new right-handed wireframe supersedes the earlier mirrored z-back file.
The original wireframe and template were authored from the Vantage run, and the
noise model reuses both runs. These results are reconstruction/model checks,
**not independent validation**. All final solves reached stationary status.

| Input | Hand residual RMS | Probe residual RMS | Combined residual RMS |
|---|---:|---:|---:|
| Vantage, 3 clips / 265 rows, 19 selected touches | 11.11 mm | 12.46 mm | 11.78 mm |
| Three-site bridge, 8 clips / 708 rows | 11.71 mm | unavailable | 11.71 mm |

Vantage hand versus probe differs by **2.54°**, **24.34 mm at the Vantage origin**,
and **17.14–45.90 mm over the wireframe vertices**. The bridge's divots lack known
enclosure correspondences; they are not relabelled as wireframe corners. Separate
site rigid-fit offsets differ from the declared grid by 35.45 mm at 17-rear and
16.73 mm at 4-second, with relative rotations 5.02° and 4.51°. These are descriptive
checks using this empirical template, not measured machining or physical accuracy.
The supplied `deck_BR` exclusion remains explicit; its original row/residual survives.

To create a new replay record (existing destinations are refused):

```sh
python vantage/replay.py --wire INPUT/vantage-wire-20261207.json \
  --vantage VANTAGE-RUN --bridge BRIDGE-RUN --tip TIP.json \
  --accept-needs-review-tip --output NEW-REPLAY
```

This emits `config.json`, `report.json` and per-run results including matrices,
covariances and raw residuals. The checked-in resource is the configuration from
this supplied replay. Keep it fixed for new-session comparisons. To author a new
version from the historical 20-point guide and optional complete 17-front clips:

```sh
python vantage/author.py RUN TIP.json --accept-needs-review-tip \
  --exclude deck_BR --output NEW-GEOMETRY.json
```

Authoring preserves source hashes/IDs and the explicit exclusion/override; it does
not replace raw observations or silently activate new geometry. The original
supplied authoring script and quick Horn viewer remain untouched as source material.

## Addendum 2: correspondence and counterfactual recommendation

Prefer the declared small site set, placement segmentation and explicit
ambiguous/unmatched states first. Consistency under the current estimate can flag
a bad placement; it cannot distinguish grid-symmetric assignments or establish
which group caused a conflict. Shared errors also mean individual residual
norms are not independent calibrated chi² values. Absolute cues remain necessary
when the allowed configurations are observationally equivalent.

A bounded offline candidate is mechanically straightforward: reconstruct a fresh
`SpatialGraph` from its definition and exact selected evidence, then solve without
publishing or changing the active selection. The small local synthetic cases are inexpensive, which is not a concurrency
or headset throughput promise. A general live counterfactual facility would additionally need candidate
identity, permissions/copies, resource bounds, cancellation and stale-result rules;
that service is not already present. Do not add it before Dana decides.

Existing `EvidenceStore` supports immutable factor revisions and explicit
interpretation selection, but same-ID interpretations must retain sources **and
variable bindings**. Reassigning a point to another landmark is not automatically
supported as that same interpretation. It is a working set, not a durable
actor/reason/group-history API. Labspace must preserve correspondence claims and
active manifests separately; generic changes need an actual supported representation.
The present viewer uses **explicit site/view selection** and retains its source
manifest per estimate. Automatic placement segmentation/categorization, revisable
placement claims, group retraction/history and a generic Nestbox inspector are
not implemented by this first Vantage view. No counterfactual service was built.

## Verification

Synthetic nontrivial SE(3)/covariance checks, source-context refusal, real worker
and exact receipt/archive-budget cases, loopback routes, and actual client/renderer
VM checks pass. Desktop resource/residual layout was inspected. The browser does
not fit the sentinel itself. No new hardware/wearer check or armloop execution ran.
