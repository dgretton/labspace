> December 7 direction supersedes the paper review sequence: implementation is authorized. Any A5/A6/N5 gates, user-validation-before-build requirements, separate implementation authorization or missing-declaration tables here are historical exploration, not prerequisites to building. Use the journeys and working code; actual service contracts retain their scope.

# Resource revisions, relationships and configuration selection

2026-12-05, checkpoint 107. First A3 decision record following the
[sharing review](application-sharing.md). This chooses conceptual boundaries, not
public field names, a schema format, storage engine or implemented service. The
subsequent [operation-specific compatibility review](application-compatibility.md)
completes A3's initial paper deliverable before the spatial workspace design.

## Decision: small records with explicit meanings and relationships

Use a small common identity/version envelope with typed content and typed references.
Separate records where meaning, revision lifetime or disclosure differs. Do not
make every property a separate record: a geometry's mutually dependent features
can remain one definition revision. Record boundaries should serve an actual edit,
sharing or interpretation need, rather than a universal ontology.

| Candidate | Benefit | Where it fails for this application |
|---|---|---|
| One instrument hierarchy with nested components | Familiar tree navigation and simple complete-object editing | An observing headset concerns multiple resources; one geometry is reused at several sites. Private stream associations and public geometry need different disclosure. Moving a print needs historical relationships beyond its current parent; adding such references moves this option toward the third model. |
| Unstructured property bags | Easy initial import and addition of new fields | Units, frame direction, unknown values and attachment meaning become conventions each consumer guesses. An older client can silently discard a field that changes interpretation. |
| Small envelope, typed content and relationships | Independent versions and access boundaries; multiple views of the same objects | Requires explicit dependency/compatibility rules and useful authoring views. Choose this direction while keeping the first supported types narrow. |

A tree can still be a navigation view. It must not determine data ownership,
authorization or physical truth. A graph of references does not imply a graph
database, distributed merge engine or plugin framework. Registration creates only
the descriptions needed for the flow being configured; it need not enumerate every
physical item in the laboratory.

## Identity and revision boundaries

An identifier refers to a description or statement, not proof of physical identity.
Names are editable labels. Two descriptions may later prove to concern the same
apparatus; two identical CAD payloads may concern different prints. Preserve an
explicit association/reconciliation decision instead of merging from names or hashes.

The common envelope needs only an unambiguous identity for the referenced item,
an immutable revision identity, a namespaced kind and schema version, and access to
its exact typed content. Each kind defines its semantic references and constraints.
A digest can verify bytes; it cannot replace any of those meanings or grant access.
Exact identifier syntax, encoding and addressing are deferred.

Immutable means that one revision identity cannot later name different content.
It does not mean permanent availability or unlimited retention: access and custody
still govern whether its bytes may remain or be retrieved.

Supersession, acquisition time, effective time, reference space, uncertainty and
author attribution are kind-specific. Do not fill a universal envelope with dummy
poses, timestamps or covariance for nonspatial descriptions. Store provenance and
decision attribution at their permitted disclosure level. Even envelope IDs, link
endpoints and type names can be private; there is no globally public object index.
Service receipts and grants are authoritative external evidence, not editable ACL
fields inside resource content.

| Conceptual record | Meaning and references | Independent facts it must not absorb |
|---|---|---|
| Resource description | Useful name, kind and properties for an instrument, headset, mounting site or optionally identified physical instance | Enrollment, observations, access grants, or a mandatory ownership claim |
| Geometry definition | Exact nominal or otherwise explicitly classified geometry revision; features, units and declared coordinate frames | Installed pose, tracked-joint correspondence or uncertainty invented from CAD precision |
| Attachment / occupancy statement | Which site or resource is associated with which occupant/type over a declared or uncertain interval; basis of that assertion | Proof of rigid coupling, physical instance identity when unknown, or a measured transform |
| Stream association | Exact source/stream and source-context bindings, plus the resource/features it is interpreted as describing | Access permission, source liveness or proof the runtime handle identifies a physical print |
| Interpretation/configuration content | Exact geometry, correspondence, model and association revisions needed for a stated use | New observations, independent evidence or a grant to their dependencies |
| Configuration selection decision | Choose an exact compatible set for one named use/scope, against the reviewed prior selection | Publishing the candidates, making consumers use them, or establishing physical placement |
| Observation / answer reference | Link to preserved acquisition or issued result in its existing format, with its own context and permissions | Rewritten source history or a newly fabricated generic observation wrapper |

Relationship records have their own meaning and revision: “occupies,” “observes,”
“describes,” and “has a measured relation to” are not interchangeable edges. A record
can name an unresolved occupant while retaining a stable site and occupancy-event
identity. It must not invent a permanent unknown-person/unknown-print entity that
silently becomes the same individual across all observations.

References used in a calculation or configuration selection pin exact revisions.
A label or “latest candidate” link can assist browsing, but cannot resolve silently
to changing geometry during use. Feature IDs are interpreted within their declared
definition/version; continuity across changed definitions needs an explicit mapping.
This is particularly relevant to the proposed CAD/WebXR joint correspondences.

## Selecting a compatible set without changing physical facts

The unit of selection should be the smallest coherent set a particular use needs,
not one global current laboratory document and not independently changing pointers
for mutually dependent settings. For example, geometry and its chosen feature
correspondence may need selection together. Unrelated resources need not share a
revision or a writer. The [compatibility review](application-compatibility.md)
specifies these scopes per use without selecting an API encoding.

The intended sequence is:

1. Prepare a local candidate geometry revision G2. Keep its source lineage and any
   source-data custody obligations. This is not publication or activation.
2. An authorized publisher publishes G2. Its receipt establishes that publication;
   an existing setup selecting G1 continues to select G1.
3. An authorized selector prepares a candidate set C2, pinning G2 and its required
   interpretation/association revisions. Validate the dependencies needed for that
   use under the appropriate actor's access. Publishing G2 did not grant those rights.
4. Submit the selection against the reviewed prior selection S1. The eventual
   authority must reject a stale predecessor; a conflicting candidate remains
   inspectable as permitted, rather than becoming an automatic last-writer winner.
   Atomic installation is scoped to that selection, not a transaction across grants,
   acquisition, external controllers and every configuration in the lab.
5. Consumers bind the set they actually used. An acknowledged selection of C2 does
   not prove an estimator or view has applied it. Show desired selection and actual
   consumed revision separately while application is pending, unsupported or failed.

A consumer must not assemble half of C1 and half of C2 from independent “latest”
lookups. A scene may combine several independently scoped results/configurations,
but that alone is not evidence of one coherent global acquisition time or revision.
Which dependencies a view needs, and which mismatches prohibit use, require an
explicit consumer policy rather than a universal ready flag.

Undo creates another selection decision, possibly selecting earlier content. It
does not restore withdrawn authority, rewrite source facts or retroactively change
an issued answer. A newly selected geometry can require new interpretations and
answers; those retain the original observation identities and dependence. Preserve
older issued answers under their actual retention policy. A changed label need not
invalidate an unrelated numerical result; an incompatible feature mapping must not
be treated as that harmless edit.

Keep administrative decision time, an operator's claim about when an attachment
changed, and sensor acquisition time distinct. A correction recorded today may
describe yesterday's seating. It can revise current interpretation of that period
without changing what an earlier answer said. Unknown transition times remain
unknown or bounded; wall-clock ordering cannot resolve conflicting physical claims.

## Worked cases from the present laboratory

These are paper decompositions of current requirements, not new data, reconciled
physical identities, fits or executable configuration examples.

**Liquid handler and carrier.** A description names the Vantage and a mounting-site
description names track 17/frontmost. The nominal carrier geometry is a separate
revision. An installed-carrier/orientation assertion relates them and can remain
unconfirmed. A measured datum result names its acquisition/reference and selected
interpretation. Reading the nominal grid neither fills in the physical grid index
nor locates the instrument in the headset reference. Different statements can be
shared to different audiences without copying one giant instrument object.

**Printed hand and reseating.** Keep the hand type/scale, geometry revision, mounting
site, occupancy statement, glove/configuration and proposed tracked-feature mapping
distinct. Occupancy O1 may say “left print of type H, instance unknown.” Removing it
and seating a print again creates O2 even if the site and nominal type are unchanged.
No new physical-instance ID is required merely to record O2, and equality of types
does not prove the same physical instance or transferable calibration. A geometry
candidate G2 can be published without changing the mapping selected with G1.

**Headset source and reset.** The optional hardware description, enrolled producer
node, stream identity, runtime handle and reference generation have different
lifetimes. A stream association identifies the context in which the printed hand
was selected. A reference reset creates a new source context, not a moved Vantage,
new hand type or fresh permission grant. Previously issued answers keep their old
reference; an absent relation to the new reference remains absent.

**Result-only collaborator.** The reader may see a permitted pose and a separately
shared geometry revision without the private stream association, model definition
or support graph. They need not traverse the solve configuration to render that
permitted view. If a required mesh is unavailable, dependent rendering is unavailable;
an independently permitted result remains inspectable. No private-reference fetch
or wider sharing request happens merely because the client has a hash or link.

The [existing record critique](../demo/lab-transfer/DATA.md),
[session draft](../demo/lab-transfer/session.template.json),
[solo geometry reference](../demo/lab-transfer/nominal-solo-rig-20261203.json) and
[bridge plan](../demo/lab-transfer/bridge-plan.template.json) supply these distinctions.
They remain unchanged; they are bounded research artifacts, not schemas to promote
wholesale into a shared application API. Another vision-target family only needs
room for its own typed geometry/feature and observation bindings at this stage.

## Compatibility and migration direction

Separate record-format version from content revision, physical-reference epoch,
selection decision and inference revision. Two publishers may make competing content
candidates using the same supported format. A schema upgrade is not a new acquisition
or evidence of a physical change.

An operational reader must understand all semantics required by its requested use.
Unknown fields/types cannot be silently discarded and then declared compatible.
An authorized archive/inspector may preserve bounded opaque content and show that it
is unsupported, subject to its custody policy; it must not execute an extension,
fetch a plugin or reinterpret an unknown relationship as a transform. Whether a
particular optional field is safely ignorable requires an explicit format contract,
not a client guess based on the version number.

A migration produces a separately identified representation with its mapping and
source revision retained. It does not rewrite original bytes, relabel an observation,
change active selections or share content with a new audience as a side effect.
Changing the representation of one observation does not create independent evidence.
An older client that can only preserve unknown fields must not edit and reserialize
them into a new supposedly equivalent operational revision.

At numerical boundaries use the existing Nestbox transform, SI-unit and uncertainty
conventions. Preserve source-native axes, original clocks and original bytes; an
explicit conversion must state its frame/time mapping. WebXR source epoch time is
not TAI merely because the destination expects it. Nominal geometry, unconfirmed
correspondences, unknown placement and unavailable uncertainty cannot acquire
identity transforms or finite covariance through schema defaults.

Missing dependencies can mean inaccessible, unavailable or unsupported, as far as
the caller is allowed to distinguish. They do not automatically mean a relation is
false or absent physically. A new interpretation requiring one must refuse or
remain incomplete. A retained answer can have separate permission and validity;
reading it does not require reacquiring its private raw inputs.

## Reuse and what remains open

Nestbox already distinguishes frame/landmark/calibration definitions, observations,
interpretations, model/configuration bindings and immutable result revisions. Its
bounded `nestbox.survey/v1` manifest pins an exact model and observation set; it
introduces no current-configuration pointer. Model definitions may contain personal
variables and are private. An estimate snapshot's public configuration binding
does not authorize fetching that private definition. Preserve those boundaries.

The source basis is Nestbox's `docs/CONVENTIONS.md`, `docs/GLOSSARY.md`,
`docs/design/reference-survey.md` and `docs/design/estimate-snapshot-wire.md`.
Reuse their numerical/record semantics where applicable, not the synthetic source
encoding as a universal resource model. No new Labspace field is added to generic
Nestbox contracts in this review.

The new application work is typed resource/relationship content, configuration
selection semantics and permitted description projections. The small envelope is
a working direction; a public schema, mutation API, backend authorization mapping,
indexing and persistence choice are still undecided. No runtime or schema was
implemented and no old tests or experiments were repeated.

The [compatibility/admission table](application-compatibility.md) now covers inspect,
edit, select, interpret and render under unknown types, missing/private dependencies,
reset, reseating and withdrawn access. It records minimal result-reader context and
coherent selections per use. These remain proposed application semantics, not an
implemented API. Next is A4's two-workspace design; A6's separate challenge review
remains required.
