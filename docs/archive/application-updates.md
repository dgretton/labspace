Non-binding exploration, archived 2026-12-07; not a gate or contract.

# Application update and recovery boundaries

2026-12-06, checkpoint 116. A5 paper case following the
[connection review](../application-connections.md), [platform roles](../application-platforms.md)
and [lifecycle ownership](../application-lifecycle.md). These are admission requirements
for a future deployment, not an installer, migration procedure, backup command or
permission to replace a running service. A5 remains open.

## Working decision

Replace a component only when its operator can establish the compatibility and state
continuity needed for that component's role. A client update need not replace a
compatible service or worker. Software rollback, storage migration, authority
restoration and worker-duty recovery are different operations with different owners.
An update succeeds only within its declared scope; starting a process or opening a
window does not establish any of the others.

For this case, prefer independently replaceable components with an explicit pause in
affected admissions when continuity cannot be established. Do not make every client
and worker update together, and do not promise uninterrupted service replacement.
This is a lifecycle direction. It selects no supervisor, queue, election, deployment
framework, store, installer or rollback mechanism.

## The one case and its owners

Person P sent request R to select exact C2 against reviewed predecessor C1. Its reply
was lost. A later permitted read observes C3 selected, while the last permitted
consumer report still names C1. Worker W has durable duties for previously delivered
inputs. This is not evidence that W is currently running or that R failed. A view
also has a permitted G2 draft and historical answer A1 in reference Q1; Q2 has no
established relation to Q1. No acquisition or external command is authorized here.

The planned software changes are V-old to V-new for the view, A-old to A-new for the
application decision service, and W-old to W-new for the managed worker. These are
paper labels for releases, not answer revisions, node identities or service epochs.
S is the underlying reference authority for grants and duties. Replacing A does not
automatically replace S, and neither role may bypass the other's public boundary.

| Responsible role | State and evidence it must account for | What the role does not acquire |
|---|---|---|
| Client distributor/operator and actual draft custodian | Approved view release, supported operations/formats, permitted draft lineage, unresolved R context, retained display resources | Authority to decide R, recreate grants, inspect private worker inputs or certify other clients' cleanup |
| Application decision authority/operator | Scoped selection state, retained R decision evidence or honest unavailability, supported profile, admission boundary and service continuity | Ownership of all underlying data, or permission to infer S's current grants from its own old cache |
| Reference authority/operator | Supported durable grants, enrollments, duties, receipts and publication/handoff state under its own contract | Permission to clone a database into competing authorities or promote a backup merely because it opens |
| Worker operator and consumer W | Qualified runtime, stable node/runtime-directory binding, outstanding calls/private buffers, supported duty handling and work-stopped evidence where recovery requires it | Personal selection authority, automatic re-enrollment, or permission to erase duties because a process exits |
| Acquisition and external execution owners | Their own session/command records, explicit lifetime and stop/recovery conditions | A fresh Start, valid physical reference or command replay supplied by any software update |

These roles describe responsibility, not a new administrative inventory exposed to
P. Migration/recovery evidence must be available to the appropriately authorized
operator without disclosing private inputs, hidden identities or counts to a
result-only reader. The [existing control evidence](../../../nestbox-ng/docs/design/gui-control-evidence.md)
still limits what current status, cleanup and recovery calls can establish.

## Evidence required before admitting a replacement

| Question | Required evidence or declared limit |
|---|---|
| Is this the intended software? | Authorized distribution source and exact release/dependency composition for the intended role and qualified host. Integrity alone does not establish that a release is current, still permitted or compatible. No installer may silently activate a solver or broaden a viewer's access. |
| Can this release perform this operation? | Supported application/transport profile, required record and consumer semantics, request/reply behavior and disclosure limits. Package version, stored format version, selection revision and physical reference are distinct. A compatible inspect path does not qualify editing, selection or solving. |
| Can it preserve the durable obligations? | Supported reading/writing of the relevant decision and duty state, exact original identities/bindings, and documented migration failure behavior. Numerical compatibility alone is insufficient for a worker that must also discharge custody duties. |
| Is this still the configured authority? | The protected service/actor binding and supported continuity evidence from the connection review. Same address, copied identity file or successful process start is insufficient. The existing trusted-lab profile is not silently upgraded to protected production identity. |
| What owns the transition? | A named operator, affected scope/components, permitted data handling, admission/stop conditions and a supported recovery or refusal path. Private payloads may not be copied to staging, logs or backups without their actual policy allowing it. |

No capability-discovery endpoint, version negotiation protocol or release manifest
schema is supplied here. When the deployed profile cannot establish one of these
requirements, keep the affected operation unavailable rather than guessing from a
version number. An old release need not remain running if it is no longer permitted;
stopping new work can leave durable duties pending for supported recovery.

## Walk through the update

| Transition in the case | Permitted path if its evidence exists | State that must survive or remain unknown |
|---|---|---|
| Replace only V | Preserve or migrate still-permitted draft/view context under a supported mapping, then reconnect as P to the deliberately configured authority. Use fresh authorized scoped reads before current-state claims. | R remains unresolved until supported evidence says otherwise. C3 and last evidenced C1 remain separate. G2 migration is not publication/selection; A1 is unchanged and cannot acquire Q2 placement or hit targets. |
| V-new needs semantics that A-old lacks | Disable that operation; keep independently supported permitted inspection useful where possible. Upgrade A only as a separately admitted change. | Do not strip an unknown required field, reinterpret a rejection as empty state, or send a weaker operation to make the new UI appear functional. |
| Prepare A replacement | Its operator stops new affected mutations through a supported admission boundary and accounts for in-flight requests. Already admitted work must settle or retain durable recoverable/unknown status. Establish that the previous authority cannot keep committing before admitting a successor. | R's reply need not be known to V for a sound replacement. A missing relay log is not proof that R never committed. This is a requirement for transition control, not an implemented stop/drain API. |
| Start compatible A-new on the admitted state | Establish the same authorized service/profile continuity, check required state semantics and admit operations only within that continuity. S remains its own authority. | Preserve C3 and supported R evidence with exact actor/use/predecessor bindings. If history legitimately expired, preserve its limits without inventing a noncommit result. Recheck S through supported operations; no cached permission override. |
| Replace W's software on the same device | Stop new work admission and drain the old managed calls/private work, or enter an explicit interrupted state requiring supported recovery. Retain the stable node and runtime-directory binding; acquire the existing guard only after the old process releases it. | Duties are not cleared by guard acquisition. W-new must understand the outstanding duty protocol before accepting new work. No private retry queue, rerun of an ambiguous solve, or conversion of C3 into an automatic job. |
| W crashed before draining or cannot be accounted for | Leave duties pending. Use the profile's explicit recovery only with its required stopped/private-cache evidence and authority. If those prerequisites cannot be established, refuse to claim recovery. | OS-lock release proves no completion of durable duties. A new runtime directory or another device cannot stand in for the old holder. The operator must not fabricate a work-stopped assertion. |
| Read after the changes | P performs supported scoped reads and operation-specific recovery. W's actual-use evidence, when permitted, comes from the consumer boundary. | A later R/C2 success is historical and cannot replace C3. A new client or service cannot declare W current or cleaned up, reopen acquisition or repeat a physical command. |

The [current reference service](../../../nestbox-ng/docs/design/reference-service.md)
already requires one service to open its configured local database, forbids competing
writable authorities and preserves durable state across supported restart. The
managed caller must drain local calls before releasing its process guard; death
releases the OS lock, not duties. These are existing profile limits, not an online
upgrade protocol.
The [installation documentation](../../../nestbox-ng/docs/design/reference-installation.md)
names its schema-4 change as a distinct deployment operation. It does not offer
arbitrary backward migration or hot replacement. No existing installation, database
or runtime was opened or modified in this review.

Moving W to a different device is a distinct enrollment/handoff problem. An actual
new worker uses its own identity and permitted inputs through supported handoff;
the old worker's duties do not transfer merely with a package or configuration copy.
This case defines neither an automatic failover path nor a new worker migration API.

## Migration, backup and restore are separate claims

A representation migration identifies its source and mapping as required by the
[record review](../application-records.md). It may create a new representation where
policy allows; it cannot rewrite raw observations or an issued answer, silently
select the migrated candidate, or invent physical evidence. Preserving an original
is also subject to its content policy, not an unconditional retention instruction.

A durable-store migration has a different obligation: preserve the meaning and
identity of grants, decisions, duties and supported recovery evidence. Before use,
specify which old/new readers and writers are supported, who has exclusive write
authority, how completion is established, and what happens after partial failure.
Do not let the old and new writers race on incompatible meanings. If interruption
leaves completion unknown, a failed installer is not evidence of rollback; keep
affected admission stopped until a supported inspection or recovery resolves it.
No migration transaction, journal or storage design is selected by these requirements.

Consider backup B_A of A from before C3, and backup B_S of S from before a later
withdrawal and an additional duty acquired by W. Each copy has its own boundary;
no common database or global snapshot is implied. Both might be internally consistent
yet omit their later transitions. Restoring A must not revive the old selection;
restoring S must not revive the withdrawn grant or report that W has no duty. A
signed package and valid backup checksums do not repair those gaps.

| Proposed action after loss or failure | Admission rule |
|---|---|
| Restore an earlier executable with the current store | Permit only if that release is still authorized and supports the current operation, storage and duty semantics. Backward wire compatibility alone is insufficient. Otherwise refuse the downgrade for the affected role. |
| Restore an older backup as its live authority | Require supported evidence/reconciliation that preserves that authority's current decisions or grants/duties, plus exclusive authority continuity. The present profile supplies no general recovery of later transitions from an older backup. Without that evidence, refuse to serve affected current authority from the copy. |
| Open that backup as a read-only inspector to get around the refusal | Read-only access can still disclose withdrawn or otherwise private data. It needs independently established permission and retention terms for that inspection; the copy's own old grants are insufficient to certify current access. A result reader does not get a backup browser. |
| Restore a permitted client draft | Keep source/mapping and its historical/local status, re-establish applicable rights and context, and make any new shared publication/selection explicit. Restoring a draft does not replay R. |
| Continue independently permitted service while one scope/component is unavailable | Use an unaffected, supported authority and operation with its own current access context. Do not claim a global outage or a global atomic restore, and do not use unrelated availability to bypass the failed boundary. |
| Delete an old installation or backup after replacement | Follow the actual retention/custody policy and account for all relevant copies through supported evidence. Uninstall success, an empty directory or a blank view is not global cleanup proof. |

Recovery cannot reconstruct a complete authority merely by merging clients' cached
observations or choosing the newest timestamp. If later authoritative state is lost
and no supported recovery exists, the affected service remains unavailable with that
limit recorded. A new authority, grant or selection would be a separately authorized
decision, not silent restoration. This paper does not specify such a reset procedure.

Backups themselves need authorized content, storage, access and retention ownership
before they are made. Migration staging and diagnostic exports are copies too.
There is no blanket instruction to retain private payloads forever to simplify
recovery, nor a permanent noncommit tombstone or new offline grace policy.

## Primary evidence and its narrow use

Read December 6, 2026. [SQLite's Online Backup API documentation](https://sqlite.org/backup.html)
describes a completed database snapshot and discusses concurrent writes/restarts of
the copy. The page reports its last update as November 13, 2025. A database snapshot
is evidence about copied database state; our design inference is that it cannot by
itself establish later application authority or discharge custody. This is not a
backup method selected for Labspace, nor permission for a UI to open S's store.

[The Update Framework's security documentation](https://theupdateframework.io/docs/security/)
describes rollback, freeze and mix-and-match attacks on software distribution, and
separates integrity from freshness. The page reports October 12, 2024 as its last
modification. The inference here is to distinguish admissible software delivery from
admissible application-state restoration. TUF is not selected or installed; this
source does not provide Labspace migration, authority recovery or deployment proof.

These two primary-document checks establish no backup correctness, power-loss
behavior, installer security, OS support or runtime compatibility for this project.
The earlier shell updater findings and protected-connection gaps remain separately
scoped; they were not reinvestigated or implemented here.

## Alternatives and remaining capability gaps

| Alternative | Decision or counterexample |
|---|---|
| Replace every component together | Reject as the default. V-new may only improve permitted inspection while W-old remains compatible. Coupling all roles increases the transition surface without resolving R or duties. |
| Independent compatible releases with an explicit admission pause where needed | Working direction for this case. It needs declared compatibility and transition/recovery evidence; it is not a claim of zero downtime or a selected deployment mechanism. |
| Keep the old worker indefinitely until duties disappear | Reject as an unconditional rule. Its release or access may no longer be permitted. Stop new work and retain explicit pending duties for supported recovery rather than inventing cleanup or extending authority. |
| Treat successful solve/runtime smoke checks as update qualification | Insufficient: they cannot prove migration preserved decisions, withdrawals and duties, or that interrupted transitions recover correctly. Presentation, consumer, authority and security evidence remain distinct. No tests were run for this paper. |
| Restore the whole machine image and resume | Reject as sufficient evidence. It may clone identity, revive private copies or stale grants, erase later duty records and restart acquisition/commands. Each owner and authority boundary needs its own admitted recovery. |

The missing deployment capabilities are an operation/storage/duty compatibility
declaration, controlled replacement with accounted in-flight decisions, a specified
migration completion/failure contract, authorized backup handling and supported
authority restoration. Existing process guards and explicit recovery cover narrower
current-profile duties; they do not fill these gaps. A compatible view-only update
need not wait for a worker replacement, but protected personal delivery still needs
the capabilities identified in checkpoint 115. This case does not complete A5.

## Next bounded question

Assemble A5's architecture decision record from the completed lifecycle, reconnect,
platform, shell, connection and update reviews. State the selected logical boundaries
and evaluation baseline, the alternatives retained/rejected, and exactly which gaps
block a trusted-lab presentation exercise, a protected deployment or broader platform
qualification. Keep implementation/prototype admission and A6/N5 challenge/user
validation separate. Do not expand the architecture merely to fill an open cell or
declare a framework, installer or secure identity system chosen by implication.
