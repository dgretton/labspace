> December 7 direction supersedes the paper review sequence: implementation is authorized. Any A5/A6/N5 gates, user-validation-before-build requirements, separate implementation authorization or missing-declaration tables here are historical exploration, not prerequisites to building. Use the journeys and working code; actual service contracts retain their scope.

# Presentation shell comparison

2026-12-05, checkpoint 114. A5 paper review using the
[platform/role matrix](application-platforms.md). Compare a browser presentation,
a packaged web presentation using Electron as a concrete case, and a native desktop
presentation using Qt Widgets with an OpenGL viewport as a concrete case. These are
three plausible implementations of the same workspace, not an exhaustive framework
survey or a selection of Electron, Qt, a UI library or a renderer. No prototype,
dependency installation, runtime qualification or change to the demo is included.

## Working direction and the workspace being compared

Use browser presentation as the **first evaluation baseline**, conditional on a
later bounded prototype being admitted. The present non-immersive workflow has no
established requirement for native process/device access. Adding a package or native
UI must answer a concrete interaction, deployment or integration need. This is an
ordering of evidence gathering, not a production shell decision or a promise that
browser delivery meets the protected-deployment requirements.

The [workspace paper](application-workspaces.md) supplies the comparison case:

- A permitted resource list and inspector expose exact revisions, units, frames,
  reference/time context and unavailable uncertainty. The list is a scoped projection,
  not an administrative inventory; hidden dependencies must not produce hidden rows
  or counts. A result-only reader needs no worker discovery or private solve inputs.
- The author can edit nominal G2 and undo an unpublished edit while inspecting issued
  A1 separately. A1 retains its C1/Q1 bindings. A Q2 headset reset removes dependent
  current placement and hit targets; the desktop can still inspect permitted Q1
  history explicitly. A graphics failure must not erase that inspectable context.
- A selector can review a coherent C2 and its predecessor, submit deliberate intent,
  then see an unknown request outcome separately from current C3 and last evidenced
  consumer C1. No shell's restart or update resends C2. Selection is not actual use.

For this first workspace, geometry editing means named features, coordinates and
explicit nominal relationships with a visual preview. It does not promise a complete
CAD kernel, arbitrary solid modelling or every future editing gesture. If later
authoring needs exceed this scope, revisit the comparison instead of claiming the
baseline proved a full CAD application.

## Accessibility and rendering are separate work

Require meaningful lists, labels, editable values and status descriptions outside
the viewport. Focus must move predictably between list, inspector and geometry
controls; changing focus must not publish or select a configuration. Provide named
selection and numeric editing without requiring a precise 3D pick or drag. For
navigation, expose deliberate view controls as well as pointer gestures. Keep units,
reference and historical/current status available without relying on color alone.
These are application acceptance requirements for all three candidates.

WCAG 2.2 provides criteria for keyboard access, visible focus, alternatives to
dragging, programmatic names/roles/values and status messages. We use those criteria
to structure evaluation; this paper makes no conformance claim for an unbuilt UI.
[WCAG 2.2, December 12, 2024 Recommendation](https://www.w3.org/TR/2024/REC-WCAG22-20241212/).

HTML's canvas model includes a bitmap, fallback content and focusable fallback
regions; it also distinguishes graphics context modes. **Inference:** rendered
labels and a working canvas are insufficient evidence of usable semantic controls.
The browser candidate would use ordinary document controls for the list/inspector
and a separate viewport, with equivalent operations kept consistent between them.
[HTML canvas](https://html.spec.whatwg.org/multipage/canvas.html#the-canvas-element).

Electron's accessibility guidance treats its HTML UI similarly to web content and
describes exposing Chromium's accessibility tree to assistive tools. **Inference:**
packaging the same inaccessible canvas does not repair it; actual assistive-tool
checks are still needed in the packaged environment.
[Electron accessibility](https://www.electronjs.org/docs/latest/tutorial/accessibility).

Qt documents keyboard focus/navigation and platform accessibility metadata for
standard controls, plus facilities for custom controls to expose semantics.
**Inference:** standard list/form controls are a useful starting point, while a
custom geometry viewport still needs deliberate accessible operations and testing.
Calling this alternative native does not promise OS-native widgets in every case
or automatic accessibility for custom painting.
[Qt accessibility](https://doc.qt.io/qt-6/accessible.html).

Qt's `QOpenGLWidget` integrates OpenGL drawing into a widget UI, with explicit
context-dependent initialization and cleanup. **Inference:** it offers a concrete
integration route, not a ready-made geometry editor or evidence of superior graphics
performance. GPU objects belong to the renderer; they cannot be the sole record of
G2, A1 or a pending decision.
[QOpenGLWidget](https://doc.qt.io/qt-6/qopenglwidget.html).

## Candidate comparison for this workspace

The tradeoffs below are design inferences from the cited capabilities and prior
application requirements. No frame-rate, memory, package-size, accessibility or
development-effort benchmark has been measured.

| Question | Browser presentation | Packaged web: Electron case | Native desktop: Qt Widgets case |
|---|---|---|---|
| List, inspector and nominal edits | Document controls plus a graphics viewport; browser evaluation can exercise the whole bounded interaction without a native bridge | Could reuse those controls and much of their view logic; menus/dialogs can be supplied by the desktop host | Standard widgets plus a custom viewport; a distinct widget implementation and accessibility integration must be maintained |
| Geometry integration | Canvas graphics are a candidate; chosen API, scene library, picking, precision and failure handling still need qualification | Chromium renderer can host web UI; using the same view code is plausible, but packaged graphics/input behavior still needs checks | OpenGL widget is a documented route; mesh handling, camera controls, picking and semantic geometry behavior remain application work |
| Local access needed by this case | Local draft editing need not manage a worker. File import/export and persistence must be assessed under the selected browser's supported mechanisms | Native integration could help explicit file workflows or later desktop requirements; each exposed operation adds a boundary to constrain | Native host can integrate desktop facilities, but this review specifies no privileged file/process helper or implicit worker management |
| Connection to decisions/results | Needs a deliberately configured, protected application connection; current research HTTP is not such a browser-management API | Can use the same logical service boundary. A native bridge cannot borrow worker authority on behalf of the renderer | Can use the same boundary through a separate client implementation. Native code is not an authorization decision |
| Work after a window closes | Application decision authority and admitted consumer own their lifetimes | Main process or a helper must not silently become the durable authority/supervisor | An application process or background thread must not silently become that authority/supervisor |
| Main extra cost to establish | Browser/assistive-tool/graphics matrix; protected service session; permitted persistence and update consistency | Packaging, privileged IPC review and runtime patch delivery, in addition to the web UI requirements | A separate presentation implementation, graphics integration and per-platform build/distribution/update path |
| Evidence that could favor it | Required operations work without native capabilities, and supported browsers meet interaction/deployment requirements | A named desktop integration materially helps the workflow and a narrowly scoped bridge can meet its trust/lifecycle requirements | A concrete interaction or graphics requirement is demonstrably better served by the native implementation, with acceptable accessibility and maintenance cost |

Electron's process model separates a Node-capable main process from web renderer
processes and supplies desktop facilities such as menus and dialogs.
[Electron process model](https://www.electronjs.org/docs/latest/tutorial/process-model).
Its security guidance calls for renderer isolation/sandboxing, constrained navigation
and validation of IPC senders. It also makes the distributor responsible for the
bundled Electron/Chromium/Node components. **Inference:** retain a small operation
boundary; never expose arbitrary filesystem access, command execution or raw worker
credentials just to reuse a web view.
[Electron security](https://www.electronjs.org/docs/latest/tutorial/security).

The Qt case intentionally compares a widget application, not a web view inside Qt.
Other packaged web runtimes, native toolkits and OS-specific applications remain
unexamined alternatives. Their capabilities cannot be inferred from these two cases;
in particular, an OS-provided webview has a different runtime/update question from
a bundled Chromium case. No ranking of unexamined frameworks is implied.

## Reuse without merging responsibilities

| Layer | Reuse worth preserving | Boundary that remains |
|---|---|---|
| Record meaning and operation rules | Exact revision bindings, units/frames, supported-type checks, display admission and distinction between intent/decision/use | Compatibility checks in a client do not replace authoritative validation or grants. Share semantic contracts first, not a frontend permission database. |
| View state and interaction logic | Independent pane focus, selected revision, nominal draft undo, comparison labels and stale/incomplete/unknown presentation | Browser and packaged-web code may be shared if kept independent of host APIs. Native UI may implement the same semantics in different code; no language rewrite is required now. |
| Renderer | Geometry buffers, camera, picking and visual annotations can consume admitted display descriptions | Browser and headset renderers may reuse portions later, but session/reference and interaction requirements differ. A Qt renderer need not share web graphics code. Buffers and thumbnails remain actual copies under content policy. |
| Shell adapter | Deliberate file dialogs, window behavior and approved integration operations | Capability-specific adapter only if needed; no generic process launcher, arbitrary endpoint proxy or credential inheritance |
| Application decision service | Publication, selection/predecessor checks, permitted reads and exact request recovery | This is an unimplemented boundary, independent of the shell. No direct database read or CLI-output parsing fills the missing API. |
| Managed numerical runtime | Existing Nestbox interfaces, numerical semantics and custody obligations | Rendering a mesh does not port Python/GTSAM into a browser or Qt. Consumer provisioning, qualified native dependencies and input rights remain separate. |

A restored viewport must rebuild only from content still permitted and applicable
to that display. It must not revive a withdrawn mesh or put A1 in Q2 because its
old GPU buffer was convenient. A lost graphics context is not a reference reset,
grant withdrawal or loss of the shared decision; those causes have different owners.
Unavailable graphics should leave permitted lists, numeric inspection and explicit
limitations useful. No renderer recovery may submit a selection or start acquisition.

The [lifecycle](application-lifecycle.md), [reconnect](application-reconnect.md) and
[compatibility](application-compatibility.md) rules therefore apply unchanged to
all three columns. Local previews may remain useful without a service where their
content policy allows it; none of the candidates gains an offline authorization grace
period. Exported files and saved drafts are custody decisions, not harmless UI state.

## Distribution, updates and platform roles

| Candidate | Documented capability / proposed delivery responsibility | Remaining evidence and ownership |
|---|---|---|
| Browser | Proposed web-content delivery with a separately maintained browser; application release and browser release are different version contexts | Specify delivered application version, cache/reload behavior, draft preservation and compatibility before rollout. A refresh is not proof all clients changed version. No offline/PWA mechanism is selected. |
| Electron | Packaging documentation covers macOS, Windows and Linux; this is framework distribution evidence, not Labspace qualification | Distributor owns the shipped runtime and UI. Actual OS/architecture, graphics, assistive tools, signed artifacts and installation/update behavior require qualification. [Packaging](https://www.electronjs.org/docs/latest/tutorial/application-distribution) |
| Electron update path | Built-in `autoUpdater` documents macOS and Windows support, with no built-in Linux updater; macOS automatic updates require signing | A platform-specific update path is still needed. Installer/update events do not establish saved drafts, drained worker state or recovered decisions. [autoUpdater](https://www.electronjs.org/docs/latest/api/auto-updater) |
| Qt desktop | Current documentation is labelled Qt 6.12 and lists constrained desktop OS, architecture and toolchain combinations | Choose and qualify an actual combination rather than claiming all macOS/Linux/Windows versions. The native alternative is not a certified Windows solver. [Supported platforms](https://doc.qt.io/qt-6/supported-platforms.html) |
| Qt distribution option | Qt Installer Framework 4.11.0 documents desktop installers and a maintenance tool for adding/updating/removing components | This is a separate packaging option, not an automatic property of a Qt widget app. Artifact trust, update repository control, migration and applicable distribution terms still need review. [Installer Framework overview](https://doc.qt.io/qtinstallerframework/ifw-overview.html) |

Electron's documented support window covers its latest three stable major releases;
**inference:** a frozen package without a runtime maintenance owner is not a complete
distribution plan. No particular release is pinned or installed by this comparison.
[Electron release/support policy](https://www.electronjs.org/docs/latest/tutorial/electron-timelines).

For every delivery path, updating presentation must preserve unresolved request
context as allowed by its retention policy, re-establish authority/actor/profile and
perform permitted reads. Historical C2 success cannot replace current C3. Compatible
workers need not update with every UI release. Replacing a worker or authority needs
its own supported stop/drain, migration and recovery procedure; an updater cannot
invent it. Rollback of software is not reversal of grants, selections or commands.
No component removal proves that all private copies have been cleaned up.

Headset presentation remains the separate spatial-inspection/explicit-acquisition
role in the platform matrix. Neither Electron desktop support nor Qt's wider platform
list establishes headset browser features, native headset support or a worker port.
Headless authorities/consumers need no presentation shell. This comparison does not
require the same renderer on desktop and headset, and qualifies no new device.

## Counterexamples and evidence for a later prototype

| Shortcut | Counterexample / required evidence |
|---|---|
| A rendered tree and 3D labels are accessible | Keyboard or assistive-tool users cannot inspect a frame or change a value. Demonstrate names, values, focus and equivalent operations with the viewport unavailable. |
| Packaging makes local service calls safe | Imported metadata, a navigated page or the wrong frame reaches a powerful bridge. Validate caller and operation scope without treating renderer input as authority. A sandbox alone does not prove this. |
| Native means the best geometry performance | Rendering cost may be dominated by scene structure or transfers. Compare the same bounded workload and interaction; no unmeasured performance or size ranking. |
| One shared scene removes duplication | G2 editing replaces the geometry attached to A1, or an old reference appears live. Preserve independent bindings even if code and buffers are reused. |
| Auto-update makes recovery seamless | The UI disappears after sending C2; restart sees C3. Retain unknown/history separately and read permitted state without replay. |
| An installed editor can keep private drafts forever | Copied content has its own retention/withdrawal duties. Establish persistence and cleanup behavior; closing or deleting a visible row is insufficient. |

A later bounded presentation prototype would be justified only by a named unresolved
question and a declared workload/device matrix. Its initial scope could be the paper
case above using permitted local sample records, without a production service,
private input access, numerical solve or hardware. It would not validate those absent
boundaries. This review does not start that prototype or authorize dependency installs.

Before admission, specify representative record counts, mesh sizes, update cadence,
target displays/OS/browser or shell versions and acceptable interaction latency and
memory bounds; no useful numeric limits have been supplied yet. Evaluate keyboard
and actual assistive-tool paths, numeric editing/undo, labelled historical inspection,
viewport failure, delayed/incomparable reads and the lost-C2/current-C3 case. A staged
fake reply can test presentation only, not claim that the missing service exists.
Shared sample cases may compare presentations within Labspace; they cannot cross
the Nestbox/provider boundary as a shared implementation fixture.

Prefer a browser baseline if those required operations work within its supported
capabilities. Add an Electron comparison only for a named native integration or
deployment question, and a Qt comparison for a concrete native interaction/rendering
question. An observed failure should first identify its layer: inaccessible custom
controls, an unsuitable renderer or a missing service contract need not imply a
different shell. A6/N5's separate challenge review and user validation remain open.

## Status and next bounded question

This review establishes plausible alternatives and evidence needed to distinguish
them. A5 still lacks a protected application connection, concrete installation/update
and migration plan, qualified support matrix and final architecture decision. The
current trusted-lab reference profile remains explicit; no shell upgrades it to
production authentication or supplies the missing Labspace selection/status API.

Next trace **one permitted result read and one personal C2 selection through a
protected application connection**, comparing a direct application endpoint with a
narrow same-origin intermediary; retain a desktop-local bridge only if a named local
operation needs it. Identify the acting person/session, any mapped node or delegated
service, actual consumer and disclosure at each boundary. Account for session expiry,
service replacement and a lost reply without copying worker credentials, inventing
a personal-reader API in the current reference service, or replaying mutations.
Record the minimum missing capability and which deployment choice it blocks. This
is a bounded trust/delegation paper question, not a general identity system or an
implementation request. Fresh demo evidence takes priority.
