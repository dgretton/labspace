> December 7 direction supersedes the paper review sequence: implementation is authorized. Any A5/A6/N5 gates, user-validation-before-build requirements, separate implementation authorization or missing-declaration tables here are historical exploration, not prerequisites to building. Use the journeys and working code; actual service contracts retain their scope.

# Lab and geometry workspace semantics

2026-12-05, checkpoint 110. A4's initial paper design follows the
[record review](application-records.md) and
[operation-specific compatibility rules](application-compatibility.md). This is a
view-state and interaction decision, not an implemented UI, renderer, public schema
or configuration service. User validation and A6's separate challenge remain open.

## Decision: independent views with explicit links

The geometry workspace edits a definition or attachment proposal in a declared
frame. The lab workspace inspects permitted answers and placement claims in a
chosen reference and time context. Both can be useful simultaneously, even when
they concern different resources or revisions. A resource's absence from 3D does
not mean it is absent from the laboratory.

| Alternative | Benefit | Counterexample and decision |
|---|---|---|
| One shared scene, active object, time and geometry pointer | Few controls; selecting an object immediately updates every view | Previewing G2 could silently replace geometry accompanying A1, or changing the headset reference could relocate the editor. Reject shared truth state. |
| Entirely isolated tools | Each view has a clear scope | Comparing a feature definition with the lab result requires repeated manual identification and obscures mismatches. Keep independent state but allow deliberate links. |
| Independent view contexts, optional linked focus and explicit comparisons | Users can inspect A1 while editing G2; each view says what it uses | Requires visible bindings and a distinction between focus and configuration. Choose this direction, without choosing tabs, windows or a rendering engine. |

Linked focus means “inspect the corresponding permitted resource/feature here.” It
does not replace the other pane's revision, time, camera, query, configuration or
draft. If cross-revision feature identity is unresolved, offer resource-level
inspection rather than guessing from a label or nearest point. Opening a link uses
ordinary authorized reads; it does not traverse a private dependency graph. Closing
or reopening a workspace restores at most view intent and permitted draft content,
not acquisition, a command, a grant or automatic configuration application.

## What each selection means

The word “selected” needs an object and a purpose. These are conceptual distinctions,
not proposed serialized fields or separate stores for every row.

| State | Owner and effect | What changing it does not do |
|---|---|---|
| Navigation focus | Each pane chooses a resource, feature or permitted record for inspection; linking focus is optional | Change which revision a consumer uses |
| Geometry edit context | Editor chooses an exact base revision, local frame/units, draft changes and explicit comparison revision | Change observed placement, source association or a shared setup |
| Lab display context | Lab pane chooses view frame, requested target/source/time, displayed exact answers and geometry bindings; each item retains its own coverage | Invent one global acquisition time or make unrelated items one coherent result |
| Configuration proposal | Editor or inspector prepares an exact compatible set for a named use and intended consumer | Publish it, grant its dependencies or make it effective |
| Authoritative configuration selection | An authorized actor chooses the set against the reviewed predecessor, through a supported operation | Prove a consumer applied it or that apparatus moved |
| Observed consumer use | Consumer evidence identifies the set actually used and its applicable context | Rewrite an earlier selection decision or answer |

Pane focus and camera movement are ordinary local navigation. They need no shared
selection mutation. A result-only collaborator may have a lab inspector without
permission to edit geometry or select any configuration. A geometry publisher can
prepare a candidate while another authorized person decides its use. Controls must
reflect that separation; owning an instrument description is not a substitute for
any of these authorities.

## Paper scene: G2, A1 in Q1, and a headset now in Q2

Assume the reader may inspect A1 and G1/G2. A1 was issued using C1 in reference Q1.
Its separately permitted display binding uses G1 and a known geometry-to-answer
relation. The editor previews candidate G2 in geometry frame F. Any unsaved edits
are a draft based on that exact revision, not changed bytes under the G2 identity.
The headset has reported a reset to Q2; no usable Q2-to-Q1 relation is available.

```text
LAB WORKSPACE                         GEOMETRY WORKSPACE
Historical inspection: A1 / Q1        Nominal preview: G2 / frame F / units
Display geometry: G1                 Base and unsaved changes identified
Answer used C1                       Focus: a hand feature
Focus: Vantage mounting site         Does not change the lab pane's site focus
Value, time coverage, quality        Features and coordinates; compare with G1
and placement basis inspectable      Publish candidate / propose named use

CURRENT HEADSET CONTEXT: Q2
Placement from A1 in Q2 unavailable: required reference relation unavailable
A1 can be opened in historical inspection; it is not a current world overlay
```

The sketch is a content hierarchy, not a pixel layout. Its text must also be
available in a list/inspector interface; color, opacity and a 3D glyph alone cannot
carry these distinctions. A live lab pane already using Q1 must invalidate its
dependent current placement on the known reset. It must not silently turn into a
historical pane that looks live. The example above is an explicitly selected
historical inspection alongside the current-context status.

| Surface after the reset | Remains usable, subject to its own access/custody | Unavailable or changed |
|---|---|---|
| Geometry editor | G2's nominal features in F, numerical edits, local camera and G1 comparison | A preview requiring placement in Q2 needs its own compatible relation; Q1 placement is not inherited |
| Historical lab inspection | A1, its original Q1/time/quality context and the permitted G1 display binding | A1 cannot acquire Q2 or a newer acquisition time by changing a caption |
| Current lab/headset view in Q2 | Independently applicable items; nonspatial status and permitted resource navigation | A1's dependent world placement is removed, including hit targets and placement arrows. No faded copy remains at assumed coordinates |
| Lists and inspectors | Permitted result values, source/target references and reasons; nominal geometry may open separately | Dependent placement controls report unavailable; missing private context is not fetched to fill the inspector |
| Configuration status | Last evidenced selection and actual consumer use, separately identified | Reset alone does not change a grant, select G2, claim a physical bump or complete a pending request |

A historical desktop scene is a visualization in Q1, with an arbitrary inspection
camera. That camera is not the current headset pose. A future headset history panel
would likewise be an explicitly bounded document, not registered world content.
This review does not implement such a panel or alter the demo's terminal-reset rule.
If a supported, authorized Q2-to-Q1 relation later becomes available, a new display
composition can reference A1 and that relation. It preserves A1 and still needs the
time, applicability and quality context required by the requested use. A frame
relation alone does not make an old apparatus pose current.

## Lists, inspectors and time behavior

Start with the permitted resource/result list and inspector as a complete path.
Selecting a row identifies its exact record/answer before any spatial drawing.
Offer separate entries for geometry, observed or asserted placement, and the named
configuration use. A navigation tree does not assert physical containment or access.
An authorized unplaced item can remain in the list; do not pile unknown positions
at the origin. An empty permitted list cannot claim that the lab is empty.

The inspector answers, where disclosure permits: what is described; which exact
answer and geometry are displayed; target/source frames and units; reference and
physical-time applicability; nominal, observed, asserted or inferred basis; supplied
quality/uncertainty; and the selected versus actually used configuration. These are
independent properties. A nominal mesh placed using an estimate is still nominal
geometry; stale describes applicability, not whether its shape was measured.
Do not summarize all of this as one green “ready” state.

Unknown or private context gets only a permitted explanation, such as “placement
unavailable for this view.” More specific reasons, names, hidden endpoints, counts
or even the existence of a relationship require disclosure rights. No placeholder
rows enumerate hidden resources. Existing result receipts retain their authority
identifiers; this design adds no anonymity claim. An independently permitted pose
can remain numerically inspectable when a mesh is missing or withdrawn.

Choose between **pinned inspection** of an exact answer and **follow available
updates** within a declared query context. Following only replaces a displayed
answer when the supported source supplies a compatible permitted result; it does
not mean “live.” The current reference, actual coverage and freshness evidence still
govern current-use claims. Pinning stops display replacement, not producer sampling,
service work, revocation or custody obligations. A newer result can be indicated
without replacing the answer being inspected, when that indication is authorized.

A historical time request keeps the requested time distinct from returned coverage
and result publication/receipt time. No supported answer at that time means
unavailable, not the nearest answer silently relabelled. A snapshot epoch is not
continuous coverage. There is no timeline scrub/interpolation promise unless the
chosen result profile supplies it. In an assembled lab view, show each item's
coverage; objects from different times can be inspected together as an explicit
comparison, but must not imply simultaneous occupancy or clearance. Local receipt
age cannot establish remote freshness. The existing installed reference query
remains a retained accepted-output path, not a new live subscription API.

## Missing and competing placement relations

Missing geometry-to-answer or answer-to-view relations block only their dependent
placement. Keep independently permitted numerical results and nominal editing.
Unsupported required relationship semantics have the same operational consequence;
do not reinterpret an unknown relationship as a rigid transform. Native axes and
clocks remain original; any display conversion must be explicit and identified.

For competing attachment claims, reference mappings or answer modes, the inspector
lists the permitted alternatives and their basis without choosing the newest writer
as physical truth. An explicit comparison may show supported alternatives separately
with labels, provided their comparison frame is established. If that relation is
missing, compare records or separate local-frame views instead. Never average modes,
invent probabilities, or turn a highlighted candidate into an accepted current pose.
Numeric uncertainty remains unavailable where so reported; no ellipsoid is drawn.
Supported covariance visualization must retain the supplied frame and uncertainty
semantics, including unobservable directions, rather than imply a full finite bound.

Reseating from O1 to O2 can invalidate current use of an attachment-dependent answer
without invalidating nominal G1 or an unrelated site's answer. A new occupancy claim
does not establish a rigid relation or transferable template. Unknown reseating time
cannot be inferred from the time the inspector received the claim. Historical A1
remains what was issued, under its actual retention policy; a new interpretation
can disagree without rewriting it.

## From preview to an explicitly chosen configuration

Use the [A2 action and recovery distinctions](application-sharing.md). The following
are intended operations, not buttons backed by existing Labspace endpoints.

1. **Edit and preview.** Change nominal features in the editor's declared frame or
   prepare an explicitly labelled attachment proposal. A drag in the lab view is
   navigation/inspection in the initial design, not a placement edit or command.
   Authoring a placement claim opens a separate proposal with frame, interval and
   basis. A manual placement is an assertion, not an observation or calibration.
2. **Publish a candidate.** Publication identifies exact content G2 under the
   publisher's authority. It does not change C1. Local draft undo reverses unsaved
   edits; undo after publication cannot change bytes under the published identity.
3. **Review a named use.** Prepare coherent C2 with G2 and required mappings,
   associations and interpretation revisions. Show the permitted change summary,
   intended consumer, affected use, unresolved requirements and reviewed predecessor.
   Private dependencies can stay with an authorized validating consumer, as in A3;
   without a supported validation path, the proposal is not admitted for use.
4. **Select explicitly.** An authorized selector submits C2 against that predecessor.
   A conflict requires renewed review, not silently rebasing or overwriting another
   selection. A lost reply stays unknown without operation-specific recovery. No
   retry or new grant is implied by opening or refreshing a pane.
5. **Observe application.** Keep “selected C2” separate from “consumer last reported
   C1,” with the actual evidence context and any permitted pending/refusal reason.
   The consumer rechecks required authority/applicability and reports what it used.
   A selection receipt cannot make an unsupported consumer appear updated.
6. **Inspect a new answer.** A2, if produced using C2, is a new answer with its own
   evidence and context. A1 stays pinned where requested. Follow mode may adopt A2
   only within its declared display rules. Neither answer gains a Q2 relation merely
   because C2 was selected.

“Preview G2 against A1” is a separate comparison action requiring an applicable
G2-to-answer-frame relation. Its label names both revisions and says comparison;
it is not “A1 now uses G2.” Selecting previous content again is a new shared decision
against the current predecessor and current authority. It does not restore revoked
rights, earlier hardware state, deleted data or previous consumer execution.

## Counterexamples and lifecycle consequences

- **Editor on a hand, lab focus on a carrier.** A linked-focus preference may help
  navigate, but cannot discard unsaved edits or replace either binding. Unrelated
  selections can coexist. Moving the editor camera cannot move the carrier.
- **Latest mesh with an older pose.** G2 changes feature meaning while A1 used C1.
  Loading “latest” for drawing can misrepresent the result even if it looks plausible.
  Keep the explicit display binding or require a separately admitted comparison.
- **New headset reference, unchanged room.** Q2's coordinates differ while the
  apparatus may be stationary. Neither an origin reset nor copying the old camera
  makes the relation known. The editor and historical inspector remain useful.
- **Selected C2, offline consumer.** The acknowledged selection remains a decision;
  actual application is unknown or last evidenced as C1. A later old acknowledgment
  cannot overwrite newer observed use. No waiting spinner proves eventual success.
- **Mesh withdrawn, result retained.** Remove or disable the affected mesh, copied
  draft, thumbnails and render resources according to their content/custody policy.
  Keep only independently permitted result inspection. A blank canvas is not a
  cleanup receipt, and hidden rows do not prove offline holders finished removal.

Saved workspace preferences and cached render resources are application data with
their own content and custody implications. A pinned history tab does not authorize
unlimited retention. Reload, reconnect and an application update re-evaluate the
required context rather than revive grants or infer successful application. No new
offline grace, cache-provider implementation or retention mechanism is chosen here.

## Status and next bounded question

The scene sketch, state ownership, reset/missing-relation behavior and explicit
configuration path complete A4's initial paper deliverable. This is not usability,
accessibility, headset accuracy or runtime verification. No framework, scene engine,
public schema, storage, mutation service, detector or command engine is selected.
The result disclosure and control gaps already identified remain gaps; there is no
new global status API. Nestbox's generic inspection responsibilities stay separate
from these lab-specific views.

Next, begin A5 with **client/service roles and lifecycle requirements**: if both
workspaces close while a consumer still uses C1 and a C2 selection is unresolved,
which component owns each record, request outcome and authorized ongoing operation,
and what can a newly opened desktop/browser/headset client discover without replay?
Compare an in-client process, a local service and a separately hosted service before
evaluating shells. Distinguish required behavior from supported APIs, retain the
trusted-lab identity limit, and use current primary evidence for any platform claim.
This is one bounded architecture question, not permission to implement a daemon or
claim all platforms supported. A6/N5 will challenge the combined design separately.
