> December 7 direction supersedes the paper review sequence: implementation is authorized. Any A5/A6/N5 gates, user-validation-before-build requirements, separate implementation authorization or missing-declaration tables here are historical exploration, not prerequisites to building. Use the journeys and working code; actual service contracts retain their scope.

# Application journeys and responsibility decisions

2026-12-05. A1 design walkthrough, checkpoint 105. This is a paper review of the
[application roadmap](application-roadmap.md), not implemented behavior or a user
study. The decisions below guide A2–A6 and will receive their separate challenge
review before implementation. No framework or persistence format is selected.

## Decision: describe, connect, share and locate are separate actions

The first useful Labspace workflow should be:

**Describe a resource → associate a supported source → inspect its flow → make
the required sharing decisions → inspect or stop that flow.** Spatial configuration
and querying enrich this workflow without making a complete calibrated lab a
prerequisite for useful data management.

A description can exist with no source. A source can supply multiple streams about
multiple resources. A stream can work while its resource cannot yet be placed in
the lab view. A spatial answer can remain available under its stated permission
and validity even when its producer is disconnected. No single “registered” or
“connected” flag should stand for these different facts.

This favors a data-connection application over an asset registry or an execution
console as the first product slice. An inventory-first design would force people
to claim or identify every passive object before doing useful work. A scene-first
design would make a missing spatial relation look like a broken data connection.
An execution-first design would require replacing existing control responsibilities
before proving that the data/geometry tool is useful.

## Journeys

### J1. First installation, with an existing lab setup or with none

The user can understand the product and prepare a local description before joining
anything. An unshared draft is a requirement for the design, not a storage solution
implemented here. The landing state distinguishes “no setup selected,” “selected
setup unavailable” and “access awaiting a decision.” None means an empty laboratory.

For an existing setup, select its authoritative service and establish the acting
identity through the supported enrollment/access process. A displayed alias is not
an identity. For a genuinely new setup, creation must be an explicit act; failure
to reach an existing service cannot silently create a replacement authority.

**Responsibility:** Labspace explains the choice and local work; Nestbox exposes
service/profile capabilities; the substrate establishes identity and access.
**Counterexample:** a colleague imports a setup file onto another laptop. Reusing
its label or endpoint cannot silently make that laptop the original enrolled node.
**Visible outcome:** what was selected, what is available locally, which connection
or decision is pending, and a safe next action without requiring terminal output.

### J2. Describe an instrument or passive fiducial

An operator adds a useful name, type/geometry reference and known properties.
Physical ownership is not requested merely to describe it. A mounting site can
be known while the particular interchangeable printed hand is unknown. A passive
hand has no network endpoint; the headset observing it is a distinct producer.

An authorized shared description and an unshared draft are distinct. Preparing a
description does not publish its existence, enroll a device, connect to equipment,
or send nominal geometry into an estimator as measured evidence. Publishing lab
layout metadata has a data-access decision of its own.

**Responsibility:** Labspace owns descriptions and association meaning; Nestbox
receives only the generic spatial/data bindings appropriate to an authorized use.
**Counterexample:** two interchangeable prints occupy the same named coupling at
different times. Their shared CAD and site label cannot establish one physical
instance or prove an unchanged tracked-joint calibration.
**Visible outcome:** the useful description exists, with unknowns represented and
its publication/connection state shown separately.

### J3. Associate a stream and begin an authorized flow

Choose a supported producer/stream and say which resource it describes. Inspect
its declared schema, source/reference context and intended use. Existing access
can be reused within its actual scope; missing access is requested from the
proper decision maker. A source association never grants access by itself.

If a bundle requests geometry, observations and results, show partial decisions
without presenting the entire bundle as enabled. Existing acquisition that another
system owns can be consumed within permission. Starting a new capture is a separate
explicit operation; opening an inspector cannot start one. Opening a live view may
subscribe to permitted data, with that activity apparent.

**Responsibility:** Labspace associates meaning; the substrate enforces access;
the producer owns acquisition; Nestbox interprets generic admitted spatial data.
**Counterexample:** transport and delivery are healthy but no transform relates
the source reference to the selected lab reference. The stream is working; placement
is unavailable. Do not hide the resource or draw it at the origin.
**Visible outcome:** selected source, relevant permissions, actual delivery state
and separately available spatial context. No “all connected” inference.

### J4. Configure geometry while inspecting the lab

The user selects a geometry revision in an editing workspace and sees its draft
preview. The lab workspace continues to name the active configuration and observed
or estimated placement. Both views can show the same resource with different
clearly identified purposes. A local edit does not change a published answer.

Applying a revision requires the appropriate configuration authority, validation and
an explicit choice of affected associations. How that authority is represented is
an A2/A3 question; a frontend boolean will not supply it. Undo can select a previous
configuration or create a new revision, while preserving historical decisions.

**Responsibility:** Labspace owns the edit/selection workflow; Nestbox determines
which spatial calculations are supported by their actual evidence and configuration.
**Counterexample:** rotating a CAD model to improve a preview is mistaken for a
newly measured placement. Keep preview geometry, selected mounting and measured
pose distinct even if a renderer can draw all three with the same matrix.
**Visible outcome:** which revision is being edited, which is in use, what changes
on application, and which relations remain unsupported or need new interpretation.

### J5. Collaborate with a person who only needs results

A collaborator receives an authorized result and enough permitted resource/context
information to use it. That does not authorize raw headset observations, personal
motion, attribution, full topology or private numerical support. The visible scene
is the projection of that person's authorized data, not a full scene downloaded
and then cosmetically hidden.

“Inspect why” must respect the same boundary. It can explain a supported result's
time, validity and uncertainty without exposing private observations. A missing
private diagnostic is not grounds to acquire it in the background.

**Responsibility:** each authority controls its data; Labspace builds an appropriate
view; Nestbox separates outputs from restricted evidence/support.
**Counterexample:** a convenient scene export includes hidden meshes and source
identifiers. A2 must consider geometry, thumbnails, exports and render caches as
data, not simply the visible UI controls.
**Visible outcome:** useful results with honest limits, without demanding full
participation or access to every stream in the lab.

### J6. Stop sharing, leave, disconnect and return

Present the operation the user actually wants: stop a named acquisition/share,
withdraw a result-reader grant, leave a participation scope, or request removal of
borrowed history. Do not label all of these “remove device.” Physical assets and
their descriptions are not revoked by stopping a flow.

A lost reply leaves an operation with an unknown outcome, not an invitation to
invent a fresh request or claim success. Keep the original intent and inspect its
status using supported operations. A network disconnect is reachability evidence,
not departure. Returning must not resurrect withdrawn grants; existing retained
results and independent authorizations follow their own policies.

**Responsibility:** the sharing authority acknowledges the control; obligated
consumers/caches report cleanup; Labspace and Nestbox display only supported scope
and completion. Declining access is a normal usable state.
**Counterexample:** a source serves two activities and the user leaves one. The
other activity and any permitted retained result are not implicitly removed.
**Visible outcome:** affected flow/scope, installed cutoff or grant change, retained
information and any pending cleanup. The exact state table is the next A2 task.

### J7. Work alongside an existing method controller

The existing automation stack remains the execution authority. Labspace supplies
resource/placement context and authorized spatial answers; a user can navigate to
the relevant activity and see externally reported progress. A guidance arrow means
an instruction or suggestion, not proof that a plate was moved or a command sent.

**Responsibility:** the controller owns its command lifecycle; Labspace preserves
the source of status and any linked intent/reply/observation separately.
**Counterexample:** replaying a previous geometry selection on reconnect reissues a
move. Restoring a view or configuration never implies replaying an external command.
**Visible outcome:** what Labspace supplied, what the external system reported,
and what remains unobserved. Specific integrations and execution ownership remain
open for A6; no command adapter is implemented by this walkthrough.

## Consequences and unresolved questions

These journeys support three working decisions for subsequent design:

1. **Registration creates a description, not universal authority.** Keep description,
   enrollment, association, sharing, acquisition and spatial registration separable.
   Which of these are combined in a convenience workflow remains a UI decision.
2. **The application's state is multidimensional.** Resource definition, connection,
   access, delivery, placement and configuration selection can progress independently.
   Prefer explicit task/state explanations to one readiness badge or one linear wizard.
3. **The initial execution boundary is integration and guidance.** The data/geometry
   product must be useful without taking over a lab's method runner. A later decision
   may extend this; current registration and access must not smuggle in actuation.

Open questions are substantive: who can publish/select shared configuration; which
metadata a result-only reader needs; how setup/peer discovery can be authorized;
and how pending controls span service restart and offline consumers. The existing
bounded Nestbox research service is not a ready-made global connection inventory.
Its status operation reports the calling actor and its pending duties; its retained
query path is distinct from current provisional inspection. See the source-backed
inventory in Nestbox `docs/design/gui-capability-inventory.md` before specifying APIs.

A1's paper walkthrough deliverable is recorded. This is not user validation or the
A6 challenge review. The subsequent [A2 action/state/authority review](application-sharing.md)
uses J3, J5 and J6; its requirements now constrain A3's plural record model. Revisit
these decisions when a concrete counterexample changes them, not every heartbeat.

The [demo record critique](../demo/lab-transfer/DATA.md) remains relevant evidence
for separating descriptions, observations, configurations and issued answers.
