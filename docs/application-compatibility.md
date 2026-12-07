> December 7 direction supersedes the paper review sequence: implementation is authorized. Any A5/A6/N5 gates, user-validation-before-build requirements, separate implementation authorization or missing-declaration tables here are historical exploration, not prerequisites to building. Use the journeys and working code; actual service contracts retain their scope.

# Compatibility by operation and permitted context

2026-12-05, checkpoint 109. This completes A3's initial paper deliverable with the
[record and selection review](application-records.md). These are application design
requirements, not an implemented validator, public schema, mutation API or new
Nestbox contract. A6's separate challenge review remains required.

## Decision and alternatives

Compatibility belongs to a **particular operation, exact revisions, consumer and
permitted context**. It is not one valid/invalid property of a resource. Keep content
understanding, authority, dependency availability, physical applicability and result
quality separate. An authorized unsupported object is not understood; an understood
object is not necessarily authorized. A missing dependency is not proof that a
physical relationship does not exist.

| Approach | Useful property | Counterexample / decision |
|---|---|---|
| One complete lab graph must validate before any operation | Simple global readiness rule | A private source or missing mesh prevents inspection of an independently permitted result. Reject this scope. |
| Each client uses whatever fields it recognizes | Easy partial display | An older editor drops a new frame rule, or an overlay ignores an unknown temporal constraint. Reject silent partial interpretation. |
| Each operation declares its required semantics and exact dependencies | Supports limited inspection and independent sharing | Requires explicit consumer rules and honest refusals. Choose this direction; do not infer optionality from a field name or version number. |

An operation may require only a projection of a known type when that type's contract
explicitly makes the other fields irrelevant to this use. Unknown required semantics
block that use. Unknown optional presentation metadata need not block a computation
only if the supported contract establishes that separation. No code/plugin download
or arbitrary extension execution is implied. Opaque content may be retained only
under its actual access, size and custody policy.

## Admission table: understanding, dependencies and authority

“Allow” below always means within the actor's actual rights. Private/inaccessible/
missing/unsupported reasons are distinguished only as far as the caller is permitted
to know; a diagnostic must not disclose hidden names, endpoints, counts or existence.
Incomplete candidates remain useful work without becoming usable configurations.

| Operation | Unknown type or semantics | Missing or private dependency | Evidence needed to perform the operation |
|---|---|---|---|
| Inspect a candidate | Show permitted envelope metadata and an unsupported-content indication. Do not interpret an unknown relationship as a pose. | Inspect the accessible record without traversing private links. Show only permitted unresolved references; no completeness claim. | Authority for the metadata/content actually shown; record/revision identity and limits of this inspector. Reading a candidate does not select it. |
| Edit a candidate | Do not rewrite an unsupported record through an older representation. A separately authorized, understood label/annotation record can be edited without changing opaque content. | A local edit may remain incomplete, such as geometry drafted without its eventual placement. Editing a relationship requires understanding the endpoints' required semantics, not necessarily all their private contents. | Write authority for the resulting record when published; source-content custody for drafts. New revision retains source/mapping. An incomplete draft may be published explicitly as a candidate, never labelled operationally compatible by that act. |
| Select a set for a named use | The responsible consumer/validator must understand every required semantic dependency; frontend recognition alone is insufficient. | A private dependency can be validated by an independently authorized consumer without downloading it to the selector. If no supported validation path can establish compatibility, retain the proposed set without claiming it is an admitted selection. | Authority to change this selection, exact set/use, reviewed predecessor and scoped compatibility evidence. Selection neither grants dependency access nor proves application. The service mechanism is still a proposal. |
| Interpret observations | Refuse unknown required observation/model/conversion semantics; do not silently drop a required input and call it the same interpretation. | The actual interpreting actor needs permitted use of all required inputs. Explicitly changing an input/model selection is a different interpretation with its own coverage and dependence. | Exact configuration and evidence selection, original identities, source/reference/time bindings and applicable custody. Existing owned/managed Nestbox profiles retain their own stricter admission rules. |
| Render or inspect a result | A known result projection may be readable despite a private or unsupported underlying model. Unknown result semantics needed for the requested visualization block that visualization. | A permitted transform can be inspected without a mesh or private solve inputs. A mesh overlay requires permitted geometry and its explicit relation to the result frame. | Permission for each displayed component; exact answer and display dependencies; understood time/reference and uncertainty meaning. A finite number or successful draw is not quality acceptance or actuation authority. |

**Who validates a private configuration?** Requiring every selector to download its
inputs would enlarge disclosure. Trusting only the selector's visible fields would
miss hidden semantic dependencies. Prefer validation by the intended authorized
consumer, or an explicitly authorized service with the same required understanding.
The selector receives only permitted facts identifying the proposed use/set and
the outcome; the full dependency closure can remain private. The selector must have
enough authorized context to distinguish the intended use and change. An opaque
identifier alone is not a comprehensible approval or a new permission.

This is a missing application capability, not an existing HTTP endpoint or a general
attestation service. Its eventual response must bind the exact set, use and consumer
semantics it checked. It cannot assert physical truth, current acquisition, numerical
accuracy or future access. Compatibility evidence must not silently apply to another
set or consumer version. Selection checks its predecessor and actor authority; the
consumer checks relevant access/applicability again when applying or using the set.
No transaction across independent grant authorities is promised. If an input becomes
unavailable between selection and use, application can remain blocked while the
selection decision remains recorded. Never fall back to a different configuration.

## Admission table: changed context and withdrawn access

| Operation | Reference reset | Reseating or changed attachment | Withdrawn access |
|---|---|---|---|
| Inspect | Old records retain their old reference; a reset need not prevent historical inspection. | Show permitted original and revised claims without choosing physical truth from arrival order. | Stop inspection of content whose use is no longer permitted. Independently retained public results or own records follow their separate policies. |
| Edit | Nominal geometry in its own CAD frame remains editable. A draft relation into a new headset reference needs new explicit support. | New attachment claim/version; do not overwrite the former observation or infer unchanged calibration from the same type. | A draft copied from withdrawn shared content follows that content's custody rules; calling it a draft does not make it independently owned. Unrelated authorized work can continue. |
| Select | A set relying on the old-to-current relation cannot be admitted for the new reference without that relation. A reference-independent geometry choice may remain. | A selection depending on the prior occupancy or rigid relation must address the new attachment and transfer assumption. Nominal type equality is insufficient. | New selection requiring withdrawn use cannot be admitted on a cached grant. Existing selection history is not erased or a license to continue using its dependencies. |
| Interpret | Bind observations to their actual source generation and time. Do not join across a reset with an invented identity transform. | Assign observation intervals to the relevant attachment context; retain uncertainty/alternatives or refuse where the boundary is unresolved. No tight averaged template across incompatible seatings. | Apply the actual input/cutoff/removal profile. Required borrowed inputs cannot be replayed from a local cache to evade withdrawal. Do not infer that all permitted environmental results must disappear. |
| Render | An old answer can remain inspectable in its named historical frame. Current-reference placement is unavailable until a supported relation exists. | Historical rendering retains its original context; current placement cannot inherit the old attachment merely to keep a mesh visible. | Remove affected content from display and managed render/cache use as required. An independently permitted pose can remain inspectable after its mesh becomes unavailable. Hiding it does not certify cleanup. |

These rules do not introduce a universal reset handler or automatic rejoin. The
current research collector's terminal reset behavior remains unchanged. A new
reference is not evidence of physical motion or a changed grant. Reseating may
change a particular attachment relation without changing the instrument's geometry,
node enrollment or an unrelated placement. Unknown transition times are not supplied
by the timestamp of a later administrative edit.

Known withdrawal takes effect under its actual policy; an unreachable authority
does not prove a new grant or successful cleanup. Where continuing offline use is
not established by the selected profile, current authorization stays unknown and
the dependent use cannot claim permission. No new offline grace period is chosen.
Retained output eligibility, private-input removal and owner history remain separate,
as in the [sharing review](application-sharing.md). Reconnect does not restore rights.

## Smallest coherent selections

Select an immutable composition for **one named use**, containing exact references
to the dependencies whose meanings must agree. An unchanged referenced revision
can be shared by many sets; selecting a new composition does not copy its bytes or
make a new observation. The closure is the required semantic dependencies of that
use, not every reachable reference in the lab. Presentation-only links may be
outside it only when their irrelevance is defined, not guessed by a client.

| Named use | Revisions/context that must agree | What need not change with it |
|---|---|---|
| Edit/preview nominal geometry | Geometry definition, feature identity, units/frame declaration and any edit mapping required to understand it | Live placement, enrollment, grants and an unrelated active interpretation |
| Interpret a selected source | Source representation/conversion, source/resource association, feature correspondence, geometry/template/calibration and model choices, plus applicable reference/attachment constraints | Descriptive labels and unrelated resources. Actual observation IDs/times are bound by the interpretation/result, not invented as editable configuration. |
| Predict a grip point from a hand pose | The pose's exact template/frame definition, grip-point geometry, relation between those frames and attachment applicability | An independent dock target or global arm-base pose. A missing relation blocks this composition even if both point lists are readable. |
| Display one result with geometry | Exact answer, exact geometry/feature frame, authorized geometry-to-answer-frame relation and the declared display/time context | Private solve model/support and unrelated scene objects. Geometry can be omitted for a result-only inspector. |
| Assemble a lab view | Each displayed item's already coherent result/display binding and an explicit relation to the chosen view frame/time | A single global lab configuration or acquisition time. Unsupported cross-item relations remain unavailable. |

Geometry and correspondence revisions need not always have equal version numbers;
their **declared compatibility** must hold. A cosmetic label change can be irrelevant
to numerical interpretation. A renamed/redefined feature used by a correspondence
requires a reviewed mapping; silently matching a new feature by position or label
is not that mapping. Operations still bind the exact revisions they used.

Selection C2 can be acknowledged while a consumer still reports C1. Keep both.
The consumer must apply a complete supported composition or report why it cannot;
never mix C2's geometry with C1's correspondence through floating “latest” reads.
An answer produced under C1 remains that answer. Viewing it with an unrelated C2
mesh is a separately declared comparison/preview requiring a valid frame mapping,
not a retrospective correction of the answer. Whether C1 is acceptable for the
current task is a consumer decision, not something a selection receipt proves.

## Minimum context for a result-only reader

The required context grows with the requested operation. Neither a complete resource
record nor a private dependency graph is a prerequisite for every result view.

| Requested view | Minimum permitted context | If absent or unsupported |
|---|---|---|
| Inspect a result's status | Supported result format/profile, exact result identity/revision, supplied status/reason and actual current/retained meaning | Show only independently permitted envelope information; do not interpret unknown payload fields. |
| Inspect a relative value | Above, plus named target/source frame identities, units/convention, presence/absence of the transform, applicable reference/epoch/time coverage and uncertainty/observability/optimization meaning | No numerical pose interpretation if required semantics are unknown. Missing transform is not identity. Unavailable uncertainty is reported, not replaced by an ellipsoid. |
| Place geometry using that value | Above, plus separately permitted exact geometry and its frame relation to the answer; any required attachment/context binding | Keep a numerical/list inspector or a separately labelled local geometry preview. Do not invent world placement or fetch hidden definitions. |
| Claim a current overlay meets a task requirement | Above, plus the required relation to the current view reference, supported temporal coverage/freshness evidence and explicit consumer quality criteria | Display unavailable/retained/provisional state as appropriate; never label an old value current by receipt time or visual continuity. |

Descriptive names and thumbnails improve comprehension but are separate authorized
context. Use a permitted frame identifier or a local neutral label when appropriate;
do not disclose a hidden resource name to decorate a result. The minimal view need
not expose private observation identities, source associations, model definitions,
factor/residual data, custody topology or personal trajectories. Existing public
result receipts do include original authority identifiers: this design does not
promise anonymous results or change those receipt bytes.

Nestbox's snapshot profile already binds model/configuration identities without
granting their contents. Its epoch is not proof of continuous temporal coverage;
serialized local age cannot certify remote freshness without the necessary clock
or transport binding. The installed reference query is retained accepted output,
not the local `SpatialAligner.inspect_current` interface. This table defines what a
view needs, not what all present profiles can supply. Use the
[prior capability findings](application-journeys.md), not a fabricated live API.

## Paper counterexamples and remaining work

1. **Private model, shared result.** A collaborator can inspect an allowed frame-pair
   answer and separately shared mesh without seeing the model that produced it.
   They cannot recreate that solve. A selector may choose an authorized opaque
   configuration only through a supported scoped validation/control path; this
   path is still to be designed, not a reason to download private inputs now.
2. **New geometry, old correspondence.** G2 moves a feature or changes its meaning;
   C1's mapping is still selected. Publishing G2 leaves C1 intact. A C2 proposal must
   include a compatible mapping before interpretation; an editor may preview G2
   independently while the lab view keeps the exact geometry bound to its answer.
3. **Reset then reseat.** Answer A1 belongs to reference Q1 and occupancy O1. The
   current headset uses Q2 and the hand has occupancy O2. A1 may remain a permitted
   historical answer; neither a reset nor a matching CAD type supplies Q2-to-Q1 or
   O2's attachment relation. The CAD editor remains usable in its own frame.
4. **Private mesh withdrawn, pose retained.** The mesh and drafts derived from it
   follow their removal policy, including render resources. An independently
   permitted environmental pose can remain inspectable. No blank scene proves
   that an offline custodian completed removal, and no retained pose restores mesh
   access. A later regrant is a new authority observation, not an old retry result.

Existing Nestbox conventions, survey manifests, snapshot semantics and substrate
custody rules provide constraints, not a Labspace configuration API. New typed
resource schemas, consumer compatibility rules, selection/validation operations
and their exact authority mapping remain future design/implementation work. No
storage, shell, renderer or plugin system is selected here. No runtime or old
experiment was run. Source basis: Nestbox `docs/CONVENTIONS.md`, `docs/GLOSSARY.md`,
`docs/SUBSTRATE.md`, `docs/design/reference-survey.md`,
`docs/design/estimate-snapshot-wire.md` and `docs/design/gui-control-evidence.md`.

A3's conceptual records, migration direction, operation tables and selection
boundaries are now recorded as a paper deliverable. This is not user validation,
an executable schema, provider parity or A6's challenge review. Next, A4 should
draw the simultaneous views when **the geometry editor previews G2, the lab view
shows answer A1 in Q1, and the headset has reset to Q2**: what stays visible,
what becomes unavailable, what selection each pane owns, and what explicit action
could change the chosen configuration without rewriting A1?
