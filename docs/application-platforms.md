> December 7 direction supersedes the paper review sequence: implementation is authorized. Any A5/A6/N5 gates, user-validation-before-build requirements, separate implementation authorization or missing-declaration tables here are historical exploration, not prerequisites to building. Use the journeys and working code; actual service contracts retain their scope.

# Platform roles and trust boundaries

2026-12-05, checkpoint 113. A5 paper review following
[lifecycle ownership](application-lifecycle.md) and
[scoped reconnect reads](application-reconnect.md). This is a requirements matrix,
not a supported-platform announcement, implementation, identity protocol or shell
choice. The current demo and its run/hardware policies are unchanged.

## Working allocation

Keep presentation clients replaceable. Nominal authoring and permitted inspection
can happen in a client; shared publication/selection decisions belong to their
configured authority. Computation and private-input duties belong to an explicitly
admitted consumer. Installing these components together does not merge their rights
or lifecycle, and placing them on different hosts does not grant data-transfer rights.

The minimum headset application role is spatial inspection plus a separately and
explicitly started acquisition role where supported. It need not administer the
service, provision workers or contain their credentials. Rich geometry authoring
and configuration review should have an accessible non-immersive path; immersive
controls are not a prerequisite for those operations. This is an initial product
allocation, not a claim that administrative UI on a headset is technically impossible
or a permanent prohibition on a separately reviewed future workflow.

## What must be local, and what may be delegated

| Role | Work at the client/device | Work at a separately accountable boundary | Required limit |
|---|---|---|---|
| Nominal geometry author | Editing, draft undo, view controls and previews of permitted content | Shared revision publication and selection, if requested | Local save/preview does not publish, select or start computation. Draft custody follows its content. |
| Result reader | Inspect permitted answer/context; admit each display composition; keep lists useful without 3D | Authorized result/geometry reads from their configured authorities | No worker inventory, private solve inputs or administrative access prerequisite. |
| Authorized selector | Present the exact permitted review context, named use and predecessor; submit deliberate intent | Selection decision/recovery and authorized dependency validation | Validation service needs its own input rights. Selection is not consumer adoption or actuation. |
| Headset spatial client | Session/reference-bound poses and rendering; explicit controls and local interruption handling | Read permitted answers; deliver a separately authorized acquisition journal to its chosen receiver | Rendering and acquisition are distinct roles. No standing presence, automatic Start, reset reuse or motion authority. |
| Managed numerical consumer | Work and private state reside on its chosen, qualified worker host | Fetch/publish through supported boundaries under its node identity; duties persist at their authority | Host selection follows runtime qualification, input rights and custody, not proximity to the UI. No browser solver port is required by this design. |
| Application decision service | No requirement to run in a particular user's presentation process | Own application records and scoped decisions independently of views | Logical boundary chosen; local/remote hosting, supervision and storage remain open. No mirrored permission database. |
| Existing external controller | Device interface and execution remain with its actual controller/owner | A later reviewed integration may exchange bounded intent/status | Viewing or selecting geometry cannot silently execute a method, reconnect a device or repeat a command. |

“Local” is relative to the component's host. A service local to a desktop is not
automatically local to a headset. A route must be explicitly configured and supported;
the old USB demo route is evidence for that supervised workflow, not a general
management channel or a reason to change network/device settings now.

## Platform matrix: candidates, evidence and gaps

All application presentation cells below are **design candidates**, not new tested
clients. The existing collector is a separate demo implementation, not an application
management frontend. Browser and desktop are overlapping categories: a browser can
run on a desktop without the desktop running a numerical worker.

| Surface / host | Minimum intended role | Existing evidence | Missing before claiming support |
|---|---|---|---|
| macOS desktop | Non-immersive authoring, inspector and authorized selector; optional separately managed local worker/service | Current research installation describes a POSIX Python environment and explicit service/client processes | Application shell, accessibility, graphics, signed distribution/update and protected local connection; qualify the actual Python/native dependency combination separately |
| Linux desktop | Same presentation requirements; optional worker/service deployment | Same documented POSIX installation path; it is not a blanket certification of every distribution/architecture | Distribution/runtime matrix, graphics/accessibility integration, packaging/update and protected connection; no new Linux validation here |
| Windows desktop | Same presentation requirements; a delegated worker can keep these useful | Reference documentation describes an isolated Windows process-guard check, explicitly excluding numerical-runtime qualification | Full numerical package availability/validation and installer/service/update design; a lock primitive does not qualify a solver host |
| Browser client on an evaluated device | Result reading and non-immersive authoring/selection through an appropriate application boundary | Browser origin and API rules constrain the boundary; no installed Labspace browser-management client exists | Identity/session model, supported service API, request/origin protections, file/draft behavior, accessibility and device-specific graphics checks |
| Headset browser | Permitted spatial inspection and separately admitted device acquisition; ordinary inspection when spatial placement is unavailable | Supplied Quest demo evidence is limited to those recorded runs; current WebXR requirements are summarized below | Exact browser/device/session-feature qualification and protected application connection; no inference of full editor, worker or management support from a demo run |
| Worker/service host without a GUI | Explicitly provisioned numerical/custody or authority role | Existing foreground reference service and managed consumer profile | Production supervision/identity/update operations; numerical dependencies where needed; separate qualification from presentation support |

The [reference service profile](../../nestbox-ng/docs/design/reference-service.md)
is the existing evidence for process guards, durable duties and the trusted-lab
transport limits below; its isolated checks are not a full platform qualification.

The current [package declaration](../../nestbox-ng/pyproject.toml) requires Python
at least 3.13 and includes native numerical dependencies, including pinned GTSAM.
The [installation instructions](../../nestbox-ng/docs/design/reference-installation.md)
describe Python 3.13 on a supported POSIX host, a platform-specific wheelhouse and
explicit failure when required binary wheels are unavailable. That is a documented
research path, not evidence for a browser build, a self-contained desktop installer,
all later Python versions or a new Windows solver port. No builds or package checks
were repeated for this paper review.

## Narrow current platform evidence

The following primary sources were read on December 5, 2026. They constrain the
design; they do not certify the supplied headset or any proposed shell.

- WebXR's December 4, 2026 Candidate Recommendation Draft exposes its entry point
  in secure contexts. Immersive session admission requires user intent and an allowed
  activation/launch context; unavailable required features prevent session creation.
  **Inference:** qualify the actual session/features, and keep explicit application
  Start separate from browser admission. No new session was requested.
  [WebXR initialization, features and immersive admission](https://www.w3.org/TR/2026/CRD-webxr-20261204/).
- Secure Contexts' November 10, 2023 Candidate Recommendation Draft distinguishes
  potentially trustworthy origins, including specified loopback cases, for feature
  exposure. **Inference:** that classification is not Labspace actor authentication
  or permission to manage the local service. Do not turn a loopback exception into
  a protected deployment claim.
  [Secure Contexts §3.1](https://www.w3.org/TR/2023/CRD-secure-contexts-20231110/#is-origin-trustworthy).
- The Fetch Living Standard, shown as updated November 30, 2026, defines CORS around
  sharing responses across origins and preflighting certain requests. **Inference:**
  a successful CORS exchange is not a person's consent, node enrollment or grant;
  origin controls cannot replace application authorization.
  [Fetch CORS protocol](https://fetch.spec.whatwg.org/#http-cors-protocol).

The lifecycle review's prior page/service-worker findings still apply; they were
not reinvestigated here. No claim is made about specific browser versions, operating
system credential stores, native IPC, installer signing APIs or automatic update
mechanisms. Those need candidate-specific primary evidence in the shell comparison.

## Trust boundary: current research versus protected deployment

| Boundary | Current explicit trusted-lab limit | Requirement before a protected deployment |
|---|---|---|
| Service authority and route | Configured HTTP endpoint; no network/physical attacker assumed; caller identity is not authenticated service identity | Establish the intended authority and protect requests/responses and endpoint changes. Do not send credentials to an unverified replacement. Mechanism remains open. |
| Acting person and node | Simple assertions are accepted under the selected research profile; logical enrollment/grants still apply | Authenticate the correct actor; separate personal decisions from worker operations; define provisioning, loss/revocation and recovery without identity cloning |
| Browser-to-service or packaged-client bridge | Existing reference service is not a protected browser-management surface | Constrain exposed operations, caller/session/origin context and request intent, including forged requests; reject unauthorized access before disclosing data or doing work. A broad native bridge or privileged proxy is not the solution by itself. |
| Shared or unattended worker | One configured node/runtime directory and managed guard; durable duties survive process loss | Protect that worker's identity and private state; admit bounded authorized work; establish stopped/drained state for recovery. OS account/process isolation and supervision require deployment review. |
| Remote service or worker | A reachable address supplies no new rights; no remote hosting was selected | Identify operator, scope, data/custody terms and incident/update responsibility before delegation; private inputs cannot be uploaded just because the frontend moved |
| Software installation/update | Installable research code grants no logical authority | Authenticate the delivered software under the chosen distribution model; review capability/version changes and migration; do not silently enable broader access or restore withdrawn state |

Protected deployment is a set of unmet requirements here, not a switch in a
configuration file. Choosing HTTPS, a native shell, a VPN or a same-origin proxy
alone does not meet all of them. Conversely, the explicit research assumption does
not waive logical consent/custody rules. No production identity protocol, key store,
gateway, cloud account or replacement transport is chosen by this review.

For a future browser connection, compare a protected direct application endpoint
with a narrowly scoped same-origin application intermediary. The latter would have
its own service identity and explicit delegation rules, not a universal worker
credential or permission to impersonate every user. A desktop-local bridge has the
same obligation to limit caller and operation scope. Keep these as alternatives;
the current HTTP research service is not automatically promoted to any of them.

## Provisioning without passing worker credentials to clients

Provisioning is a separate authorized setup workflow, not a side effect of opening
a view or installing a package. “Operator” below means responsibility for that
installation, not automatic ownership of all data or physical equipment.

1. The operator deliberately configures an authority/profile and its trust basis.
   A new client cannot bootstrap that choice from a discovered friendly name or
   copy an authority database into a second independently writable service.
2. Establish the person's identity through the chosen deployment's supported setup.
   Use personal authority for decisions that require it. An OS account, purchaser,
   application installer or a worker on the same machine is not that consent.
3. Provision each actual worker/device identity under its relevant enrollment rules.
   The current reference profile requires personal enrollment and one stable managed
   runtime directory per node/device. A new process or view is not a reason to invent
   a new node; another device is not entitled to a copy of the old node configuration.
4. Give a presentation client only the permitted identity/session and operations for
   its role. A current reference retained-result reader is an authorized node; do not
   invent a new direct personal-reader API. A future personal application session and
   a worker node require an explicit mapping/delegation boundary where needed, not
   the same credential copied into the browser, headset and worker.
5. Let the consumer use its own authorized access to reconstruct inputs and publish
   results. An application service validating private dependencies likewise needs
   its own rights and custody handling. A result reader needs neither credential.
6. On loss, revocation, replacement or a moved installation, recover only through
   supported authority and custody operations. No regrant, new node assertion or
   alternate runtime directory may erase prior duties. Human login/session expiry
   and worker authorization expiry are different; the lifetime of already admitted
   work must be explicit rather than universally tied to a browser window.

This describes required relationships, not a new enrollment ceremony, credential
format or implementation. Even diagnostic identity/profile metadata can be private;
do not place credentials in result context, URLs, journals or support reports.

## Installation, update and recovery ownership

| Component | Responsible party/component | Required behavior on update or removal |
|---|---|---|
| Presentation software and local drafts | Client distributor/operator and actual draft custodian | Preserve supported drafts and unresolved intent under content policy; re-establish access/version context. An update or uninstall does not prove all copies removed. |
| Application decision service | Its configured operator and authority | Preserve scoped decisions/recovery evidence under the selected retention rules; negotiate supported versions; define any migration before use. No old intent replay after restart. |
| Reference authority data | Its authority/service operator | Follow supported database migration/restore semantics without competing writable copies. Restoring software or a backup must not silently restore withdrawn rights or superseded decisions. Recovery policy remains to be designed. |
| Managed worker runtime and private state | Worker operator plus the consumer responsible for duties | Stop/drain or retain an explicit pending state before replacement; inspect durable duties through supported recovery. A package upgrade or released lock is not cleanup evidence. |
| Device/session adapter | Source run owner and device operator | A new build cannot resume an old acquisition/reference by default. Preserve original run evidence and identify the new implementation in any newly authorized run. |
| External controller integration | Existing controller/execution owner | Keep command intent, reply and observed outcome separate; an application upgrade cannot replay ambiguous physical commands or change stop procedures implicitly. |

Updating a viewer need not update every worker at once: a supported semantic boundary
can keep compatible operations available. Unsupported required semantics must remain
unavailable, with permitted explanation; no silent downgrade or rewrite of old answers.
Migration of representations cannot invent observations, restore access or select a
new configuration. Software rollback is not configuration undo, grant rollback or
physical reversal. Whether a particular storage migration supports rollback needs its
own design; no universal rollback promise is made.

Before replacing a worker during an unresolved operation, retain the original
operation context and expose unknown outcome/pending duties. Follow supported exact
recovery and current authorized reads. Do not launch another solve with a fresh ID
to make the interface look healthy. The same caution applies to a service update
while C2's decision is unresolved: recovered historical success cannot replace C3.

## Alternatives and counterexamples

| Proposal | Useful case | Reason to retain a boundary or reject the shortcut |
|---|---|---|
| Browser-only presentation with a qualified separate worker | Permitted editing/reading without installing the numerical stack on every viewer | Still needs a protected application connection and deliberate service setup; browser delivery does not solve worker installation or trust |
| Packaged desktop presentation with an optional local worker | Could coordinate a modest local installation and device-facing work | Package membership cannot collapse actor roles; a helper that survives the window needs explicit lifecycle/update ownership |
| Native desktop presentation with local or delegated work | Could fit particular platform interaction requirements | No automatic identity, custody, accessibility or multi-platform benefit can be assumed; compare actual capabilities later |
| One credential for person, viewer and worker | Fewer setup choices | Reject: a viewer could exercise worker authority, and a worker could stand in for personal consent; revoking one role cannot be reasoned about independently |
| Clone the working laptop installation onto a headset/second worker | Appears to preserve a familiar identity | Reject: copying a runtime/configuration is not enrollment or safe recovery; original duties and context still exist |
| Assume all clients can solve because they can show 3D | Superficial UI parity | Reject: graphics, native numerical dependencies, input permissions and custody are separately qualified |
| Automatically restart acquisition after installing an update | Appears seamless | Reject: installation is not wearer presence, an explicit Start or a valid continuing reference |

These alternatives do not rank shells yet. Physical stops and controller ownership
are not delegated to the application through this matrix. The lab demo remains
under its existing coordinated-use limits; this review starts no service or device.

## Status and next bounded question

A5 now has a first platform/role and trust-boundary matrix. It does not yet have a
qualified support matrix, secure identity implementation, installer/update design
or shell decision. The [Nestbox GUI roadmap](../../nestbox-ng/docs/design/gui-roadmap.md)
and existing [capability inventory](../../nestbox-ng/docs/design/gui-capability-inventory.md)
retain their independent generic boundaries. A6/N5's separate challenge review and
user validation remain open.

Next compare **browser-only presentation, a packaged web shell and a native desktop
alternative** against this matrix for a concrete non-immersive geometry/list/inspector
workspace. Use current primary evidence for accessibility, rendering integration,
local-service boundary, distribution/update and supported platform roles. Distinguish
reusable view/domain logic from renderer and worker runtime; preserve the headset as
a separate role. Record tradeoffs, unsupported claims and evidence that would justify
a later bounded prototype. Do not install dependencies, build a prototype or select
a winner merely from a familiar framework. Fresh demo evidence still takes priority.
