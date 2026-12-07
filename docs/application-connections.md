> December 7 direction supersedes the paper review sequence: implementation is authorized. Any A5/A6/N5 gates, user-validation-before-build requirements, separate implementation authorization or missing-declaration tables here are historical exploration, not prerequisites to building. Use the journeys and working code; actual service contracts retain their scope.

# Protected application connections and delegated actions

2026-12-05, checkpoint 115. A5 paper review following the
[platform/role matrix](application-platforms.md), [shell comparison](application-shells.md)
and [scoped reconnect rules](application-reconnect.md). The traces below describe
required behavior, not existing endpoints, a token format or a selected identity
system. No protected deployment or application selection service is implemented.

## Working decision

Preserve the acting person and the authority for the particular operation across
every application hop. A connection must not convert a person's permitted result
read into the intermediary's broader access, or convert a personal selection into
a worker action. Receiving a request and authenticating its sender do not establish
permission to perform it or disclose its result.

Compare two routes to the **same logical application boundary**: a client connecting
directly to that boundary, and a client using a narrow same-origin intermediary.
Neither route is selected for production. A direct application connection does not
mean exposing the current reference HTTP service to a browser. An intermediary does
not repair a missing authorization or recovery contract by forwarding requests.

The two operations here need no named device-local capability. Therefore they do
not justify a desktop-local bridge. A later file/device integration would need its
own bounded operation and owner; arbitrary files, commands, endpoint proxying and
worker credential access are not implied by the desktop shell.

## Actors and the existing boundary

These letters are paper roles, not wire identifiers or proposed public inventory.
They may share a host while retaining separate responsibilities.

| Role | Responsibility and limit |
|---|---|
| Person P and presentation client V | P has a deliberately established personal session for permitted application reads/decisions. V holds view intent and permitted content; it does not become a worker by signing in. A session identifies an access context, not perpetual permission. |
| Application authority A | Authorizes the named application operation and owns its shared selection decision. Its configured service identity/profile must be established independently of a display name or route. It uses supported downstream operations, not internal stores. |
| Optional intermediary I | Terminates the selected browser session and relays only admitted application operations to A. A must recognize the supported authority under which I represents P; I's own machine/service identity is not P's personal consent. |
| Result reader node N and reference authority S | Under the current reference profile, S authorizes a query by an enrolled node N. A future personal result view needs an explicit supported binding to such access and permission for delivery to P. N is not automatically the solving worker. |
| Actual consumer W | Obtains its own authorized private inputs, performs work and owns its custody duties. It can validate a private dependency set if authorized. A selection or browser login neither supplies those rights nor proves W used the set. |

The [reference installation](../../nestbox-ng/docs/design/reference-installation.md)
distinguishes personal decisions from enrolled node operations. Its result reader
is a node; it does not supply a personal-reader API. The
[reference service](../../nestbox-ng/docs/design/reference-service.md) rechecks
identity/enrollment and permissions, but its trusted-lab actor assertions are not a
protected browser session or a general delegation mechanism. Its `identity()` names
the caller, not a durable authenticated service. The
[capability inventory](../../nestbox-ng/docs/design/gui-capability-inventory.md)
does not supply Labspace selection or decision-recovery endpoints.

There are two possible future result-access bindings to examine: a permitted person
using an explicitly enrolled reader on their device, or an explicitly authorized
service delivering permitted results to that person. Neither follows just from
ownership of a login account. The first needs a protected session-to-reader binding;
the second needs both service access and an authorized onward-delivery policy.
A service's ability to query as N is insufficient evidence that P may receive the
answer. A front-end user list must not become a second source of substrate grants.
If the required binding is unsupported, the personal view remains unavailable.

Opening another pane creates no node. Another device does not inherit N's identity
or runtime directory. No route copies W's configuration or credentials, enrolls a
reader automatically, or fetches private inputs to make a result-only view work.

## Trace one permitted result read

P requests an accepted retained answer for an authorized target/source relation,
physical time or coverage and reader criteria. The answer in this example is A1,
bound to configuration C1 and reference Q1. This read need not know who selected C1,
the private model, or the worker topology. Geometry for placement is separately
authorized; A1 does not become current in Q2 through this connection.

| Boundary | Direct application route | Route through same-origin I | Permitted disclosure and refusal |
|---|---|---|---|
| V establishes the connection | V establishes the deliberately selected A/profile and P's supported session. A validates P and the request context. | V establishes the selected I/session; the deployment also binds I's permitted upstream A/profile. I validates P and request context. A validates the supported representation of P by I. | A familiar URL, an asserted person header, a successful login at another service or an arbitrary caller-supplied upstream URL is insufficient. No fallback authority. |
| Application read is admitted | A checks P's authority for this exact result operation and the supported reader binding. | I restricts its exposed operation; A still performs the authoritative application check. I cannot broaden the scope or replace P with its own unrestricted account. | Only the needed query context crosses this boundary. Selection history, private dependencies and administrative inventory are unnecessary. |
| Authorized downstream query | If S is needed, the actual N makes the supported scoped query; S checks N's rights. A must have a valid basis for delivering the answer to P. | The same downstream rule applies. I need not be N or contact S. If I is also a downstream client, that is an additional explicit role with its own binding and limits. | No P-as-node assertion, borrowed W identity, bypass of S, or hidden-input fetch. S's permission to N and permission for delivery to P are distinct requirements. |
| Reply reaches V | A returns only P's permitted result projection, bound to this request/access context. | I relays only that projection to the matching P session. It acquires responsibility for any content it actually receives or retains. | A1's status/revision, frame/units/time/coverage and quality context remain intact. Public receipts retain whatever identifiers their existing contract exposes; no new anonymity promise. |
| V interprets the answer | V applies the existing compatibility and display rules. | Identical interpretation; an extra hop supplies no freshness or geometry relation. | Missing data is not absence. Hidden names/counts/reasons remain hidden. Local receipt age is not remote physical freshness. |

A reader can be admitted while selection/history inspection is denied. Conversely,
being allowed to select a configuration does not grant its private dependencies or
all results. This separation is part of the operation contract, not a menu convention.
Oversized current reference replies still reject; this route adds no pagination or
global inventory promise.

## Trace one personal C2 selection

P has reviewed exact candidate C2 for one named use against predecessor C1. The last
permitted consumer report still says C1. C2 includes enough coherent review context
for P's decision; private dependencies may be checked by W or another independently
authorized validator. These are the existing
[compatibility requirements](application-compatibility.md), not proof that such a
validation or selection service already exists.

| Step | Direct application route | Route through same-origin I | Required decision boundary |
|---|---|---|---|
| Review | V obtains A's permitted exact-set/use/predecessor context under P's session. | I relays the same scoped read without substituting a cached review from another actor or scope. | A coherent named use and supported consumer semantics matter; a hash or opaque set ID alone is not understandable approval. |
| Submit request R | V sends P's explicit selection intent to A with the reviewed bindings. | I sends the same intent under a supported, constrained representation of P. Its transport identity remains distinguishable from the personal decision maker. | A future operation binds authority, P, named use, exact C2, reviewed C1 and R. No invented HTTP shape or current grant-setter retry wrapper. |
| Decide | A checks authorization and the reviewed predecessor at its decision boundary. | A performs the same check; I's successful forwarding or local acceptance is not the decision. | If validation waits, the final decision cannot rely indefinitely on earlier session/permission checks. A must record the decision and its binding durably before reporting success. This does not make downstream grants/inputs globally atomic. |
| Deliver outcome | V receives permitted evidence about R. | I relays that evidence without relabelling its own acknowledgement as A's success. | R's outcome, current selection and actual use are separate observations. Unknown reply delivery is not failure or cancellation. |
| Apply and observe | W independently admits C2 under its own current rights, semantics and applicable context. | Same W boundary; I need not receive W's private inputs or credentials. | Missing inputs can block use without erasing selection. W's permitted exact-use report can remain C1; no notification proves continued work or physical arrival. |

The personal authorization is checked when A makes the shared decision, under a
specified admission policy. A request merely waiting at I has not acquired an
open-ended authorization lifetime. A committed selection can remain after P's
session ends; session expiry does not undo it. Any subsequent work needs the owner,
scope, lifetime and termination conditions from the
[lifecycle review](application-lifecycle.md), with actual consumer authority rechecked.
This paper grants no work permission and schedules nothing.

## Expiry, replacement and the lost reply

| Event in the two traces | Required behavior |
|---|---|
| P's session expires or is revoked before a new admission | Refuse new operations under that session. Re-establish the deliberate identity/profile through the supported mechanism before another permitted read. Do not enroll, borrow a node, silently downgrade or resubmit R during sign-in. |
| Session expires while R's reply is missing | R may already have committed. Obtain fresh authorization to inspect its evidence through supported recovery. The new session need not have the old session's identifier, but must establish the correct actor and current right to inspect. No access is conferred by holding R. |
| Another person signs in while an old reply arrives | Do not deliver P's content into the new person's view. Retain, discard or clean the old context according to its actual policy; changing a view does not certify every retained copy is gone. |
| I restarts or loses its local request record | Recover from A's supported decision evidence if permitted. A relay log is not authoritative proof of noncommit. No mutation replay or replacement operation identity to make the UI appear complete. |
| Same address now serves a replacement A or S | Establish approved service/profile identity and supported state continuity before combining evidence. A route or transport connection alone does not attest continuity of selection history, grants or duties. If continuity cannot be established, keep histories separate and stop dependent claims. No fallback to an older database. |
| New read shows C3 selected and W last evidenced on C1; R's C2 outcome is unavailable | Preserve all three facts: observed C3, last evidenced C1, unknown R. Missing/expired/undisclosed history does not prove R never committed. Recovery must not expose a hidden expiry reason. |
| R's C2 success is later recovered | Record it as historical evidence under the correct authority/use. It cannot replace C3 or trigger selection of C2 again. A new deliberate selection requires fresh permitted review and its own supported decision. |

An expired notification cursor concerns missed transitions, not R's outcome. The
[reconnect review](application-reconnect.md) requires scoped reconciliation for
gaps and access-context changes; neither I nor V may replay mutations to rebuild
state. Logout, service replacement and software restart do not discharge W's durable
custody duties or restart capture. Copied drafts, render resources, intermediary
buffers and logs follow the actual content policy; no new offline grace is created.

## Primary evidence and limits

Read December 5 local time / December 6 UTC, 2026. These sources constrain possible
mechanisms; their existence does not select OAuth, an identity provider, credentials,
a token service or a deployment.

* **RFC 10017, BCP 212, August 2026:** the BFF pattern keeps OAuth tokens out of
  browser application code, but malicious code in that application can still issue
  requests through the user's session. Its security discussion requires CSRF defenses
  and restricted proxy destinations and notes the intermediary's visibility into
  traffic. The former draft URL now resolves to this RFC; it is not cited as a draft.
  See [architecture and security sections 6.1–6.1.4](https://www.rfc-editor.org/rfc/rfc10017.html#section-6.1).
* **RFC 9700, BCP 240, January 2025:** limit access-token privileges and intended
  recipients; receiving services must check the audience. A TLS-terminating proxy
  must protect its upstream link and prevent externally supplied security headers
  from defeating authentication. See [section 2.3](https://www.rfc-editor.org/rfc/rfc9700.html#section-2.3)
  and [section 4.13](https://www.rfc-editor.org/rfc/rfc9700.html#section-4.13).
* **RFC 8693, Standards Track, January 2020:** delegation preserves an actor distinct
  from the represented subject. Token exchange permits such semantics but leaves
  deployment trust and policy choices to profiles. It is not a universal grant or
  proof of Labspace support. See [introduction and section 1.1](https://www.rfc-editor.org/rfc/rfc8693.html#section-1.1).

Design inference: a narrow same-origin I can reduce browser exposure to upstream
credentials, at the cost of another trusted operator and content-handling boundary.
Direct A removes that extra application hop but still needs a protected browser
surface and supported personal authorization. Same origin, HTTPS, CORS and a signed
desktop package do not by themselves establish the person-to-node or delegated
decision binding. No production security, browser/device behavior or provider parity
was tested here. The earlier platform and shell evidence remains separately scoped.

## Alternatives, counterexamples and missing capabilities

| Choice or shortcut | Finding and minimum capability still needed |
|---|---|
| Direct protected application endpoint A | Viable candidate if A can establish the selected person/session, constrain exposed operations and authorize result delivery and personal decisions. Current trusted-lab reference assertions do not provide this surface. This blocks calling a browser connection protected. |
| Narrow same-origin I in front of A | Viable candidate only with explicit upstream service trust and a supported, constrained way for A to recognize P's authority through I. I also needs an owner for updates, session handling and content custody. Without these, an extra hop only moves the gap. |
| Shared service node N plus a login screen | Reject as sufficient authorization: N might read an answer that P cannot receive. Missing supported personal-to-reader binding or onward-delivery authority blocks a protected result view in either topology. No application ACL copy may override substrate grants. |
| Relay labels every request as P using a client-supplied header | Reject: an asserted label is not authenticated delegation. A must accept such context only through its supported protected boundary, with the actual relay role and scope established. Current reference actor strings do not supply that protection. |
| Use W's credentials for both reads and C2 | Reject: it erases the personal decision boundary and exposes worker authority. W's input access remains independent even when P owns W. |
| Treat a standard token exchange as the missing selection API | Reject: authentication/delegation cannot supply coherent review, predecessor checks, durable exact-R evidence or permissible recovery. These missing application capabilities block C2 selection in both routes. |
| Retry after login, relay restart or timeout | Reject: R may have committed before C3. Missing recovery remains visible; the existing grant setter's lost-reply case is not made safe by this topology. See the [control-evidence review](../../nestbox-ng/docs/design/gui-control-evidence.md). |
| Add a desktop helper to bypass the browser boundary | No local operation here justifies it. A helper still needs the same actor, scope, disclosure and lifecycle rules; packaging is not a permission grant. |

The minimum missing capabilities are therefore **protected actor/service binding,
authorized personal result delivery, supported constrained delegation where a relay
acts for P, and the application selection/recovery contract**. They are separate
gaps, with owners on the application or underlying authority boundary as appropriate.
This document changes neither a generic substrate contract nor the companion's
provider mappings. It chooses no identity mechanism, general gateway or second
permission database.

## Next bounded question

Trace an application update and recovery with R unresolved, C3 selected and W still
holding duties. Separate replacement of the view, application decision service and
worker. State what compatibility, migration/backup and authority-continuity evidence
permits each transition, when to refuse a downgrade/restore, and who owns recovery.
Use one paper case to expose installation/update gaps before assembling A5's final
architecture decision record; no installer, migration tool or runtime is requested.
A5 remains open, as do A6/N5's separate challenge review and user validation.
