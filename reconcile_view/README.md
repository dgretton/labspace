# Belief state viewer

This read-only 2D and WebXR view shows the [reconciler](../reconcile/README.md)'s
persisted interpretations: unknown, hypothesised, confirmed, stale, conflicting and
absent. Select an entity to inspect its declared options, unresolved gates, original
source references and historical decision proposals. Confirmation means the declared
gates passed; it does not establish physical identity or calibrated confidence.

From the repository root, with the existing environment:

```sh
python -m reconcile_view.server --journal /path/to/beliefs.jsonl --port 18779
```

Open the printed loopback URL. The journal is an existing `reconcile.Journal` output,
selected explicitly by the operator. The observer can start before that file exists
and can read while the producer holds its writer lock. It never creates, locks for
writing, appends, repairs or replaces the journal. It does not execute proposals,
select Nestbox claims, acquire observations or control an instrument.

## Nestbox input delivery

To also display authorized application inputs, pass an explicit trusted local
Nestbox setup factory. It takes no arguments and returns the existing configured
`nestbox.correspondence.CorrespondenceClient` for one node/domain:

```sh
PYTHONPATH=/path/to/local-nestbox-setup python -m reconcile_view.server \
  --journal /path/to/beliefs.jsonl --inputs-setup lab_nestbox_setup:client --port 18779
```

The setup module belongs to local Nestbox configuration, not the application or
browser. It constructs the client using the configured backend/endpoint and existing
enrollment/read grants; it must not provision permissions, append inputs or perform
effects. The viewer calls only the application's `read_inputs()` via
[InputReader](../reconcile_plugins/README.md#application-input-reader). It has no
channel operations, browser-supplied endpoint, credentials, grant/lease writes or
second application client. There is no default authority or database to open.

Setup is deferred until polling, so the viewer can start before the authority.
Availability failures back off 1–30 seconds; permission refusals retry after 30.
Unexpected setup errors latch visibly until the server is reopened after correction.
Once configured, the existing reader handles catch-up and same-domain new references.
Without `--inputs-setup`, the input panel explicitly says unconfigured.

The separate Nestbox section shows read availability, domain/reader, observation and
proposal counts, reference contexts, native-clock-only counts, exact input hash and
retained selection attribution/missing proposals. Retained selection is not current
holder endorsement or a valid solve. The journal and input feed are **not bound to
each other**: an available feed never confirms or refreshes a recorded belief.
Observation recency and estimate consistency remain unknown. No raw position is
rendered as a world placement. Original addresses and data remain in Nestbox; this
endpoint returns only the bounded status summary.

`/inputs` and `/state` poll independently, so an unavailable journal or authority
does not block the other view. Both endpoints are read-only and no-store. Input
polling uses a three-second browser timeout, healthy one-second cadence and up to
30-second backoff. The browser accounts for both server read age and elapsed time
since the response, plus its five-second reply-age bound. Transient failures retain
labelled history. Permission/refusal responses clear the browser's input details;
malformed successful responses also clear them. Binding changes refuse until the
page is reopened. The reader's default five-second age bound does not cancel a
blocking backend request. These thresholds describe reads, not measurement freshness.

The input response is capped at 2 MiB; an oversized projection is visibly refused
without returning its details. Reader limits remain 10,000 records/64 MiB inputs,
first 32 reference contexts/missing proposal IDs with full counts. No browser local
storage or durable private cache is added. These are payload limits, not heap,
server-thread-count or latency guarantees. A restarted observer reconstructs from
the actual authority, never a saved local response. This is the ordinary same-owner
research profile, not managed private-input delivery.

## Recorded state and delivery state

The page distinguishes **connected to the journal** from the age or validity of its
observations. A successful poll does not make an old observation fresh. Source
context remains attached to evidence, including evidence from an earlier reference.
Counts describe events and references, not independent evidence or votes.

An incomplete append, malformed event, changed declaration, replaced file, rewritten
prefix or exhausted budget makes the observer unavailable. It retains the last
complete validated snapshot and labels it historical. A completed append can recover;
replacement or rollback requires explicitly reopening the observer. The browser also
refuses a changed declaration, decreasing event count or changed hash at the same
count. Unavailable responses and connection failures back off from 2 to 10 seconds;
healthy polling is once per second. Requests time out after 3 seconds, and a reply
older than 5 seconds is displayed as stale. These are delivery thresholds, not
measurement freshness policies or physical absence detection.

The server binds only `127.0.0.1`, serves an explicit asset allowlist and exposes only
a read endpoint. It is a local research observer, not managed access or custody.
Journal limits are 10,000 events and 8 MiB, with at most 128 entities and a 2 MiB
response. The display includes the last 16 evidence events and decision proposals
per entity, and the first 16 source IDs per event; full counts and the exact journal
hash identify the bounded projection. Originals remain in the journal. These are
serialized-content limits, not heap, thread-count or latency guarantees.

## Immersive view

Select AR or VR and explicitly open the view; there is no mode fallback. The existing
world-anchored panel shows the same recorded status and missing gates. Gaze at Previous,
Next, Inputs/Beliefs or Exit, then press the right controller trigger. The Inputs
panel shows the separate read summary and explicit unknown consistency. Desktop
controls also work.
There is no hand-pose capture or world object placement. The panel reads no journal
coordinates as XR coordinates.

Hidden or blurred visibility clears the panel and armed controls. Returning visible
does not prove physical frame continuity. A display reference reset re-anchors the
panel; it does not change the journal's reference or align it by assumption. Exiting
XR leaves the page and journal polling active, and explicit re-entry is possible.
This passive viewer does not change any bounded acquisition page's deadline,
interruption or reset policy.

## Integration and checks

The [numerical gate plugin](../reconcile_plugins/README.md) can already persist
source-bound hypotheses in this journal. Its consistency gate stays unknown, so the
viewer says **hypothesised — waiting for consistency**. The optional input panel now
reads the real Nestbox application API/reference binding, including catch-up after
authority restart. It is a read-side integration, not the completed continuous app.
Proposal/belief workflows, supported live uncertainty/time adapters and exact
observation/estimate binding remain work. No fixed epoch, local JSON or injected
consistency pass substitutes for them.

```sh
python -m pytest -q reconcile_view/test_view.py reconcile/test_core.py
node --experimental-vm-modules reconcile_view/client.test.mjs
python -m pytest -q reconcile_view/test_input_view.py
```

The numerical integration test uses new synthetic joints through the real numerical
gates, journal, read-only projection, actual browser client and shared renderer. It
never injects a consistency pass. Other state-machine tests explicitly script gate
outcomes to cover all six statuses, outages, history refusals and XR lifecycle. The
HTTP fixture binds an ephemeral loopback port. Desktop visual inspection uses a
labelled synthetic journal; no wearer or hardware verification is implied.

The new input integration uses two new synthetic rows through verified packet
receipts, the durable outbox, actual HTTP reference logs, the application API,
viewer HTTP responses and actual browser/shared renderer. It tests startup order,
owned authority crash/restart on its own port, a new reference in the same domain,
missing selected proposals, grant loss/restoration and observer reconstruction.
The journal in this check is absent; the browser's separate recorded-state fixture
is explicitly scripted and cannot gain confirmation from the feed. No numerical
fit, acquisition or instrument action runs.
