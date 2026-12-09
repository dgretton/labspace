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
Next or Exit, then press the right controller trigger. Desktop controls also work.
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
viewer says **hypothesised — waiting for consistency**. The observer is not the live
Nestbox application API/reference backend integration. Verified observation/estimate
binding, long-lived domain synchronization, offline append/catch-up and the final
application driver remain work; no fixed epoch or local JSON is substituted for them.

```sh
python -m pytest -q reconcile_view/test_view.py reconcile/test_core.py
node --experimental-vm-modules reconcile_view/client.test.mjs
```

The numerical integration test uses new synthetic joints through the real numerical
gates, journal, read-only projection, actual browser client and shared renderer. It
never injects a consistency pass. Other state-machine tests explicitly script gate
outcomes to cover all six statuses, outages, history refusals and XR lifecycle. The
HTTP fixture binds an ephemeral loopback port. Desktop visual inspection uses a
labelled synthetic journal; no wearer or hardware verification is implied.
