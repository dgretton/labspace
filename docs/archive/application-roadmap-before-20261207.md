Non-binding exploration, archived 2026-12-07; not a gate or contract.

# Labspace application roadmap

2026-12-05. Product direction from Dana's request in the current working chat.
This is a sequence of objectives, not an implemented application or a frozen schema.
The basket-transfer demo remains the first priority; pursue this work between demo
tasks. The first six objectives are deliberate design investigations. A durable
decision, a rejected alternative, or a well-defined unresolved question is useful
progress. A screen or a code change is not required to complete an investigation.

## Product intent

Labspace makes the movement and meaning of laboratory data understandable. People
register useful resources and streams, describe geometry and properties, choose
who may use data, configure connections and associations, and stop sharing again.
Registration does not assert ownership of the physical instrument or require a
complete inventory of the laboratory. A resource can be useful before its physical
instance, geometry, location or upstream system is fully known.

The application must eventually install and feel like maintained software to a
colleague who does not live in a terminal. At every consequential step, make clear:
what is happening, which data and resources it concerns, who can receive it, what
is known or uncertain, and what the user can do next. Dana's prospective Paris /
Pasteur visit in the next few months motivates this outcome; no date or platform
support promise has been fixed.

Lab-specific 3D and VR content belongs here: apparatus models, the lab layout,
geometry editing, passthrough overlays and method hints such as plate outlines and
placement arrows. Nestbox remains a separate, independently inspectable tool.

## Responsibility boundary

| Layer | Owns | Boundary |
|---|---|---|
| Labspace | Instrument and lab meaning; resource descriptions, attachment and placement decisions; lab scenes; method context and lab-specific VR | Uses authorized data and alignment APIs. Does not reimplement alignment, quietly mint grants, or infer instrument control authority from data access. |
| Nestbox | Generic nodes, channels, domains, frames, aligners, estimates and uncertainty; consistent flows and inspectable connection/processing state | Exposes supported operations and diagnostics without needing an instrument ontology. Its GUI remains independently useful. |
| Configured substrate | Identity/enrollment, sharing decisions, grants and custody under the applicable contracts | Remains the authority behind sharing surfaces, including in a standalone installation. Changing provider must not change the meaning of consent. |

The Labspace sharing workflow supplies understandable lab context to authoritative
operations. A second permission database in the frontend would create conflicting
answers. The standalone service must enforce the same participation rights even
when an optional provider is absent. Provider-specific vocabulary and mappings
belong in the companion boundary documents, not application or Nestbox contracts.

Experimental methods should be navigable from Labspace, but whether Labspace owns
execution is unresolved. Start from compatibility with an existing LIMS or custom
automation stack. A useful initial integration can supply spatial context, data
connections and guidance while another system remains the execution authority.
Do not commit to replacing those systems, or to a general workflow engine.

## Sequence and evidence of completion

Each design objective gets a short decision record: problem and concrete scenarios,
constraints, alternatives, proposed choice, counterexamples, migration consequences,
open questions and the smallest next step. Distinguish a product requirement from
an architectural hypothesis and from observed implementation behavior. A targeted
technical spike is appropriate only when it resolves a named uncertainty. Do not
run old experiments or build speculative target detectors to make progress visible.

### A1. Establish the product charter and user journeys — design

Work through first installation, adding an existing instrument's data connection,
configuring a headset and a printed fiducial, inspecting a stale scene, sharing one
stream, leaving, and returning. Include a lab operator, a collaborator who only
reads results, and an integrator who retains an existing command stack. These are
usage perspectives, not predetermined security roles.

Compare a lab application, an asset registry, and a general automation console.
Record why each proposed feature belongs here or elsewhere. Define the smallest
useful experience and what the user sees when nothing is connected. Establish
separate meanings for registering a description, enrolling a producer, connecting
a stream, subscribing, configuring an interpretation, and granting access.

**Exit:** scenario walkthroughs and a responsibility matrix can explain every
user action without compulsory physical asset ownership or hidden execution.
The [paper walkthrough](../application-journeys.md) is recorded; user validation and
the separate A6 challenge review remain open.

### A2. Design participation, sharing and failure semantics — design

Describe join, decline, partial sharing, stop sharing, leave, historical access,
retained derived results and borrowed-history removal in plain language. Reconcile
these with existing contracts before designing controls. Separate device enrollment
from record ownership and channel authority; identify who can actually decide each
operation. An attractive button cannot substitute for a missing backend capability.

Trace the same journeys with one producer in two independent scopes, a disconnected
recipient, a stale view, an unknown request outcome, an interrupted cleanup, and a
newly installed client. Leaving is not a network disconnect. Stop-sharing and
history-removal completion must be backed by their distinct acknowledgments.
Do not promise erasure of previously delivered plaintext or automatic withdrawal
of every permitted environmental result. A reconnect must not renew withdrawn
authority. Follow the applicable historical-coverage and retention policy rather
than inventing a universal live-only default.

Include discovery, aliases, geometry, thumbnails, diagnostics, logs and render
caches in disclosure/custody analysis: metadata can itself be private. Define what
is unknown while the authority cannot be reached. Never turn an unreachable
custodian into a successful deletion check mark.

**Exit:** a state/operation table names authority, scope, user wording, request
identity, pending/unknown/failure/completion meanings, and effects on retained data.
Separate existing support from contract and implementation gaps, including the
current trusted-lab authentication profile and production identity requirements.

The initial [action/state/authority review](../application-sharing.md) is recorded.
It separates configuration publication from selection and control acknowledgments
from current state and cleanup. Its listed implementation gaps remain open.

### A3. Design a plural, versioned resource and geometry model — design

Compare a small common record envelope with typed components and relationships
against a single instrument hierarchy and unconstrained property bags. The working
hypothesis is a small common core with explicitly versioned types, not one giant
asset object or a database/ontology framework chosen in advance.

Keep these distinctions expressible:

- Resource description/type, optional physical instance, mounting site, and the
  producer or service supplying information about them.
- Stream identity and schema, payload representation, source context and references
  to the resources it describes. One resource can have multiple streams; one stream
  can concern multiple resources. A passive fiducial need not be a network node.
- Nominal geometry/type revision, actual attachment or placement over an interval,
  and estimated pose with its evidence, reference context and uncertainty status.
- Original observation, revised interpretation, selected configuration, and an
  immutable answer issued using those selections.

Use liquid-handler, headset and printed-hand descriptions to reason through the
current needs. Consider another vision-target type on paper to identify extension
seams only; no detector, target implementation, test or demo is requested now.
An attachment statement is not automatically a calibrated rigid transform. Unknown
identity, unknown geometry and conflicting placement claims must remain representable.

Define validation, units/axes at boundaries, extension namespaces, compatibility,
migration and safe handling of unknown types. Older clients may preserve/show an
opaque extension without editing or using its unknown semantics. A hash identifies
content, not authority. Avoid silently choosing physical truth by last-writer-wins.

**Exit:** conceptual records and worked examples cover the required distinctions,
relationships and a schema evolution story without fixing all future resource types.
Explicitly identify what can reuse existing records and what needs a new contract.

The first [record-boundary and selection review](../application-records.md) chooses a
small envelope with typed content/relationships as a working direction. It separates
candidate publication, configuration selection and actual consumer application.
The [compatibility/admission review](../application-compatibility.md) completes A3's
initial paper deliverable: operation-specific requirements, permitted result-reader
context and coherent selections per use. Public schemas, service operations and
authority mappings remain future work; A6 has not yet challenged these decisions.

### A4. Design the two spatial workspaces and their truth semantics — design

The lab view answers “what is where, according to which information, now or at the
selected time?” The geometry view answers “what geometry or attachment am I
configuring?” They can be separate tabs or visible together, with linked selection
when appropriate. Editing nominal geometry must not move an observed instrument
or replace the active calibration merely because both are drawn in 3D.

Specify draft, preview, validation and explicit application of configuration
revisions. Undo selects/revises configuration; it does not rewrite observations or
issued answers. Define placement selection, time/reference bindings, source
coverage, incompatible revisions and conflict presentation before a scene renderer.
Preserve native source axes and clocks and convert explicitly at view boundaries.
Unknown reference changes must not become identity transforms.

Design visible distinctions for nominal, measured, estimated, stale, ambiguous and
unavailable state. Never draw an uncertainty ellipsoid when uncertainty is
unavailable or flatten multiple alternatives into one confident pose. Coordinate
queries retain target, source and time; display continuity cannot supply authority
or a missing relation. Lists and inspectors must make the app usable without 3D.

**Exit:** scene/view-state sketches and invariants explain both workspaces, two
simultaneous selections, a reset, a missing relation and a historical answer.
No mesh engine or calibrated visual accuracy is claimed at this stage.

The [workspace decision record](../application-workspaces.md) completes A4's initial
paper deliverable. Independent pane contexts keep G2 editing, A1/Q1 historical
inspection and current Q2 placement distinct. It specifies lists/inspectors,
explicit comparison and configuration selection without rewriting earlier answers.
User validation and the separate A6 challenge remain open.

### A5. Choose application, process and platform architecture — design

Evaluate candidate cross-platform shells only after establishing device/API needs,
rendering, accessibility, background service lifecycle, installation, local/network
security and update constraints. Treat desktop macOS/Windows/Linux, browser clients,
and headset/VR clients as different runtime roles; one cross-platform UI does not
mean every platform runs a solver or supports every hardware interface.

Compare a browser application, a packaged web shell and native alternatives using
current primary documentation when the choice is investigated. Evaluate reuse of
scene/view state and schema logic independently of sharing a renderer or shell.
Do not choose a framework, language rewrite, plugin runtime, cloud account, database
or distributed synchronization system merely because it is familiar.

Define service/client ownership, authenticated API boundaries, version negotiation,
notifications/subscriptions, bounded buffers, cancellation, restart and diagnostics.
Separate connection reachability, authorization, data freshness and estimate
usability. Inventory existing APIs and installation paths rather than building a
GUI around internal stores or turning CLI output into a permanent application API.
Specify installation and data migration early even though packaging comes later.

**Exit:** an architecture decision record compares plausible alternatives, provides
a platform/role support matrix, lists unknowns and establishes independently
replaceable frontend, application service and Nestbox boundaries. Authentication
and trusted-lab deployment limits remain explicit until addressed.

The first [client/service lifecycle review](../application-lifecycle.md) chooses a
logical service boundary with explicit work ownership and operation-specific recovery.
It compares client, local-service and separately hosted placements without selecting
hosting, supervision or a shell. The [reconnect/read review](../application-reconnect.md)
adds scoped reads as the baseline, optional change hints, explicit incompleteness and
separate recovery of old request decisions. It does not implement those capabilities.
The [platform/role review](../application-platforms.md) allocates client, decision-service,
worker and headset responsibilities and records trust, provisioning and update gaps.
Its matrix is not a qualification claim. The
[presentation shell comparison](../application-shells.md) evaluates browser, Electron
and Qt Widgets cases for one geometry/list/inspector workspace. It favors browser
presentation as an evaluation baseline, with specific evidence required to justify
native integration or another presentation; no framework or prototype is selected.
The [protected connection review](../application-connections.md) traces a permitted
result read and personal selection through direct and same-origin routes. It requires
supported person/reader and delegation bindings and separates request recovery from
current selection and actual use; adding a relay supplies none of those capabilities.
The [update and recovery case](application-updates.md) separates view, service and
worker replacement with an unresolved selection request and outstanding duties.
It requires operation/storage/duty compatibility and authoritative state continuity;
a valid old backup cannot restore current grants or erase later decisions/duties.
The initial [architecture decision record](application-architecture.md) consolidates
the selected logical responsibilities, conditional browser evaluation baseline,
retained/rejected alternatives and platform evidence. Its deployment-gap matrix
distinguishes a permitted local sample presentation exercise from connected
trusted-lab operations, protected deployment and wider platform qualification.
It assesses each A5 exit item without converting a requirement into support evidence.
A5 remains open for final acceptance: concrete connection/operation and deployment
choices must be resolved or explicitly deferred against the first implementation
slice. No framework, identity system, store, installer or prototype is selected.
The [reduced-scope acceptance assessment](application-reduced-acceptance.md) now
settles a foreground, headless D1/exact-A1 operating direction through the existing
reader boundary, with shared decision-service hosting and presentation explicitly
deferred. D1 and A1 remain independently admitted operations, not an inferred
association. Actual recipient/delivery policy, bounded content/copy semantics and a
concrete implementation envelope remain prerequisites; A5 final acceptance stays open.
Design prerequisites and later runtime proof are separate, and no implementation is
authorized by this assessment.
The first separate [A6/N5 handoff challenge](application-handoff-review.md) now tests
one external execution boundary under a lost reply and reference change. It retains
integration/guidance and requires dependency-specific invalidation: loss of current
headset placement is not proof of physical stop or invalidity in every other frame.
Neither the consolidation nor that bounded paper case completes user validation or
authorizes execution, hardware access or implementation.

### A6. Review integration boundaries and challenge the foundation — design

Map one existing automation-stack handoff without assuming a specific external
product: identify selected resources and data, supply a versioned spatial answer,
hand off context, and receive external status. Preserve command intent, transport
reply and observed outcome separately. A method hint does not execute a command;
access to position data does not authorize actuation.

Compare “integration and guidance” with “execution orchestrator.” Record evidence
that would justify the latter later, including ownership of stops, retries, device
state and operator coordination. Leave the product question open where evidence
is missing. Do not build an orchestration engine to settle it.

Revisit A1–A5 in a separate review pass. Challenge duplicated authorization,
mandatory ownership, renderer-driven schemas, incompatible revisions, partial
grants, unbounded caches, offline departure, upgrades and provider substitution.
Reduce abstractions that do not serve a demonstrated scenario. Turn uncovered
contract gaps into bounded proposals with observable obligations.

**Exit:** a reviewed first vertical-slice specification, risk/decision register,
dependency order and explicit deferred work. This is a design gate, not a demand
for a new calibration session or approval of routine documentation work.

The [first handoff challenge](application-handoff-review.md) separates context
delivery, external command admission, transport reply and physical observation.
It identifies a missing scoped handoff and evidence contract, while command recovery
and physical stop remain with the execution owner. A reference reset affects actual
dependencies; neither automatic continuation nor universal cancellation follows.
This is one separate review case, not completion of A6/N5 or an execution adapter.
The [shared-node scope challenge](application-scope-review.md) keeps another use's
authority separate from the current worker's node-wide admission and cleanup gates.
It distinguishes the node's own duties from aggregate pending removal elsewhere,
and retains output-only reading and the lost-withdrawal/intervening-regrant limit.
Independent rights do not promise concurrent or uninterrupted managed work. This is
a second paper case, not completion of A6/N5 or user validation.

The [first-slice acceptance proposal](application-first-slice.md) chooses local,
unshared description/association revisions, exact permitted retained inspection and
removal of one known borrowed offer through its actual authority. Shared configuration
selection and output-grant editing are explicitly deferred; current offer state is
not a historical request journal. The trace maps existing capabilities, Labspace
gaps and exclusions, including partial outcomes and legitimately pending cleanup.
It is a candidate initial part of A7, not implementation authorization or the complete
A6/N5 exit. The [local content and intent contract](application-local-state.md)
now separates exact local revision completion from remote request evidence,
current observations and duties. It requires permitted metadata retention and a
completed record of possible dispatch before an explicit submission, with no mutation
on reopen. Partial saves, actor changes and loss of disallowed metadata preserve
uncertainty instead of reviving a request. This remains a paper requirement with
storage and retention-profile support unqualified. The
[reconciliation trace](application-reconciliation.md) now maps exact public reads,
actor bindings and failure evidence when A1 is readable but F_A inspection is
unavailable. Offer removal does not itself revoke the original person's inspection
rights, and a node's actual owner relationship can confer offer access despite an
“output-only” pane label. An offer terms revision does not order mutable state reads.
Partial outcomes remain useful without replay or a universal status projection.
The [metadata policy proposal](application-metadata-policy.md) now requires an explicit
actor/workspace/purpose allowance, finite retention for L1/M even while an attempt is
unknown, and supported handling of actual copies through interruption and policy end.
Neither actual permission nor enforcement is established, so persistent L1/M and the
integrated removal path remain deferred: 121's durable possible-dispatch record cannot
be replaced with memory-only intent. Independently permitted D1 and bounded transient
exact-A1 inspection remain a reduced useful scope, not completion of 120 or A7.
The [reduced acceptance assessment](application-reduced-acceptance.md) records the
operation/deployment decisions and their remaining evidence. The
[public-result context audit](application-result-context.md) maps one static accepted
survey's receipt, snapshot, time and uncertainty semantics. Exact public identifiers
support historical numeric inspection; physical resource/reference meaning needs its
own permitted binding. Model epoch is not a headset reference, and stored staleness
is not today's state. No private dependency fetch, new schema or implementation follows.
The [foreground-read lifetime challenge](application-read-lifetime.md) separates
use end, local waiting, call settlement and content-policy end. The current RPC has
no per-read cancellation/deadline operation; stopping a wait or closing its connection
does not complete decoding/copy duties. A later composition needs supported delivery
ordering and finite invocation handling before admission, without a hidden background
owner. The [reduced-candidate disposition](application-review-disposition.md) now
separates established paper decisions, explicit deferrals and missing actual use,
content/policy/recipient and deployment declarations. No further independently
answerable paper question is identified for this candidate under the current scope
and evidence. Resume on new relevant declarations, a concrete proposal or an explicit
bounded question; fresh demo input remains first. This consolidation is not another
independent challenge, full A5/A6/N5 acceptance, user validation or implementation
authorization. The larger A7 association/sharing/cessation exit remains open.

### A7. Implement one headless application foundation

After A1–A6, implement the smallest usable path: register a resource description,
associate an existing supported stream, inspect configuration and flow, make an
authorized sharing decision, and observe its scoped cessation. Use the existing
standalone backend where it supports the contract; implement a missing capability
at its owning layer, not as a frontend workaround. Choose persistence from A3/A5.

**Exit:** focused conformance evidence for actual operations, restart, migration,
denied access and ambiguous outcomes. Versioned APIs can serve more than one client;
no UI-only permission state or physical equipment is needed for this foundation.
This future software verification does not reopen closed demo experiments.

### A8. Deliver the small, separate Nestbox GUI

Follow Nestbox's own GUI roadmap. Start with connection/service state and authorized
nodes/flows, then inspect types, domains, frames, current/retained results and reasons
for missing or unusable answers. Provide independent join/leave and sharing controls
through the configured authority. Keep routine solver/provider machinery behind
details. A bounded frame/relationship view can follow when it improves inspection.

**Exit:** an independently installed Nestbox can explain what is connected and what
data is permitted to flow, without Labspace or an optional provider being required.
The UI demonstrates only capabilities the selected backend actually provides.

### A9. Deliver Labspace's first coherent application workflow

Build a resource list, stream/permission inspector, configuration editor and the two
spatial workspaces against A7. Make progress, pending decisions, disconnected state
and recovery understandable. Preserve existing demo tools and archives while an
explicit, reviewed migration path is developed; do not silently enroll raw research
captures in a managed sharing system.

**Exit:** a colleague can register a supported source, understand where its data
goes, inspect/configure its geometry, and stop a flow without terminal knowledge.
No speculative detector families or method engine are required for this milestone.

### A10. Add Labspace VR and method guidance through the same model

Reuse resource/configuration meaning, selected revisions and authorized spatial
answers in headset views. Add lab-specific models/overlays and explicit guidance
steps. Keep headset reference changes, source availability and user interaction
visible; the desktop and VR view must not invent different truth or permissions.

**Exit:** a bounded lab content path uses the same contracts and reports unsupported
or stale relationships honestly. Any physical validation requires a newly coordinated
session. Guidance remains separate from execution unless a later decision adds it.

### A11. Make installation, upgrades and recovery product features

Package the selected supported platforms, service lifecycle and versioned client
compatibility. Define first launch, joining an existing setup, permission explanation,
diagnostics export with appropriate redaction, update/rollback, backup/export and
uninstall behavior. Rehearse migration without losing history or reviving grants.
Make Labspace and Nestbox recognizably separate tools with clear dependency status.

**Exit:** clean-machine installation and upgrade/recovery checks for the declared
platform matrix; no terminal prerequisite for ordinary use. Do not advertise
platforms, protected transport or production security from a single-host test.

### A12. Prepare an adoption pilot and the Paris presentation

Use the actual visit timing when available. Prepare a short first-run narrative,
sample lab descriptions clearly marked as examples, documentation and independent
failure demonstrations. Assess comprehension with willing users when arranged:
can they tell what is connected, shared, being configured, and awaiting action?

**Exit:** an installable, bounded product whose capabilities and limits are legible,
with a small next integration chosen from feedback rather than a required lab retool.
No outreach, deployment or laboratory session is scheduled by this plan.

## Pace, decisions and next work

The dependency sequence is A1–A6 design/review, A7 foundation, A8 and A9 product
surfaces, then A10–A12 delivery and adoption. Design work can inform both products
in parallel intellectually; it does not authorize parallel agents. Installation
and compatibility requirements enter A5, rather than being postponed to A11.
Boundaries are firm requirements; component shape, storage, shell, renderer and
integration mechanics remain proposals until their decision records are reviewed.

Do not infer that elapsed weeks require a UI or that each heartbeat requires a
commit. Each idle work session should advance one named question and save its
reasoning, evidence and next question. Stop polishing a completed decision without
new evidence. Fresh actionable demo direction interrupts this track; the latest
design checkpoint makes resumption straightforward. Notify only for meaningful
decisions/results, failures or information actually needed from Dana.

**Current state:** charter and objective sequence recorded. The [A1 paper
walkthrough](../application-journeys.md) covers seven journeys and records working
responsibility decisions; user validation and A6's challenge review remain open.
The [A2 paper review](../application-sharing.md) covers partial sharing, result-only
readers and scoped departure, including a lost-grant-reply recovery gap. The first
[A3 record review](../application-records.md) covers versioned definitions, relationships
and scoped selection. The [A3 compatibility review](../application-compatibility.md)
records operation-specific admission and minimum result-reader context. The
[A4 workspace review](../application-workspaces.md) records independent pane contexts,
historical/current display and explicit configuration changes. The first
[A5 lifecycle review](../application-lifecycle.md) separates UI lifetime, authoritative
decisions and consumer duties. Next define scoped reconnect/read semantics for a
result reader and selector, including missed updates and expired request history,
before evaluating application shells. A5 remains open.
No application framework selected,
no public schema changed, no new GUI, detector, runtime, synchronization or hardware
work performed.

## Existing material to preserve

- [Demo plan](../../demo/lab-transfer/PLAN.md) and [record distinctions and data-model
  critique](../../demo/lab-transfer/DATA.md).
- [Current acquisition](../../demo/lab-transfer/CAPTURE.md) and [same-session hand fiducial
  bridge](../../demo/lab-transfer/BRIDGE.md); these are bounded research workflows.
- [Materials and association limits](../../demo/lab-transfer/MATERIALS.md); nominal
  geometry and reported coupling repeatability do not establish tracking covariance.
- Nestbox's `docs/CONVENTIONS.md`, `docs/GLOSSARY.md`, `docs/SUBSTRATE.md`, snapshot
  profile, reference-service/installation documents and `docs/design/gui-roadmap.md`.
  Use current local contracts and distinguish documented promises from implementation.
