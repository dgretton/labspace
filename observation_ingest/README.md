# Receipted observation delivery

`ObservationOutbox` connects explicitly selected saved WebXR hand rows to the
existing Nestbox `CorrespondenceClient`. It verifies the original packet and
receipt, saves the selected observations durably, then delivers them when the
configured Nestbox service is reachable. A queue persists across acquisition
sessions, reference changes and application restarts in one domain.

This component is separate from the bounded acquisition pages. It neither starts
capture nor changes their deadlines, interruption behavior or command handling.
It does not select correspondences, run gates, produce an estimate or confirm a
belief. [Placement consistency](../reconcile_plugins/README.md) remains unknown.

## Application use

Nestbox setup supplies the configured application client. The queue checks its
public `origin` and `scope` before sending anything; these identify its binding,
not current permission. Production code imports no reference backend or channel
operations. Setup retains enrollment, grants and backend configuration. This queue is for the
ordinary same-owner research profile; it does not implement managed private-input
custody or cross-owner sharing.

```python
from observation_ingest import ObservationOutbox

# client: existing CorrespondenceClient supplied by Nestbox setup.
# uncertainty_by_row: explicit row-id -> complete uncertainty declaration below.
with ObservationOutbox(
    "new-observations.sqlite", origin=client.origin, scope=client.scope
) as queue:
    queue.ingest_packet(
        "run/packets/000000.json",
        "run/packets/000000.receipt.json",
        session=original_session,
        owner=original_owner,
        uncertainties=uncertainty_by_row,
    )
    state = queue.pump(client, limit=16)
    # Schedule later calls using state["retry_after_seconds"]. No worker is started.
    # queue.delivered() gives original observation IDs and acknowledged sequences.
```

Use a **new application queue path**, then reopen that same queue with the same
origin/domain and limits. It is not an authority database. One POSIX writer lock
covers the queue lifetime; SQLite transactions with FULL synchronization commit
before ingestion returns. Changed bindings/schema refuse without migration.
Packet acceptance and all its selected observations commit atomically. All accepted
history remains, including delivered inputs. No silent pruning or domain reset.

The current delivery target is Nestbox's real reference binding, whose stable
serialized-record/context operation IDs make exact repeats idempotent. A backend
without that contract is unsupported for retrying this queue. A lost reply leaves
the record pending; the next step repeats identical bytes, recovering its original
sequence even across sender/authority restart. Transient unavailable/timeout errors
back off from 1 to 30 seconds. Permission, schema and unexpected failures latch a
visible `blocked` reason; after correcting the problem, `resume()` explicitly
allows another attempt. No selections or commands can enter this queue.

`not-contacted`, `disconnected`, `blocked` and `acknowledged` describe delivery.
Acknowledged means a historical append succeeded, **not** that a connection is
currently live, an observation is recent, or an estimate is current. Queue counts
are not independent evidence. The queue has no read cache or background catch-up.
The separate [application input reader](../reconcile_plugins/README.md#application-input-reader)
schedules `client.read_inputs()` under current grants. That API returns immutable
addressed records (`origin`, `sequence`, `data`), allowing a proposer to refer to
an observation without receiving this queue's append acknowledgement.

## Raw values, uncertainty and identity

For each selected `labspace-vantage-acquisition-v1` hand-fiducial row, the adapter
creates one observation with 25 named point slots. Only usable visible left-hand
rows are admitted; emulated joints, malformed geometry/clocks, missing joints and
collapsed hands refuse. This is transport admission, not a stationary/shape/site
gate and not proof of physical identity. Arm and probe rows need their own adapters.
Unselected rows remain in the exact saved packet but are not appended as observations.

Positions stay in native right-handed WebXR Y-up metres. Original quaternions,
radii, clocks, source handles, reference metadata and hints remain in the local
receipt audit; point observations do not pretend to measure joint orientations
with an invented pose covariance. Original packet/receipt bytes are retained,
with a source-to-packet index. Receipts prove byte/identity/count agreement only,
not authenticated acquisition or physical tracking validity.

Observation/sample identities derive from the acquisition UUID and original row
ID, independent of packet location, retries, model choice and publishing node.
A copied acquisition cannot become new independent evidence by changing its writer;
the Nestbox join refuses duplicate record IDs. Setup must assign one publisher for
an acquisition. Reusing an original ID with changed values or uncertainty refuses.
Views, runtime source handles and site hints are not physical identity claims.
No site, feature, gripper, command or kinematic binding enters the observation.

References receive distinct native frame IDs in the same domain, without assigning
an identity transform between them. Browser performance milliseconds convert to
integer native nanoseconds, round-to-nearest/even (at most half a nanosecond
representation rounding); the original readings are retained. Time-origin identity
scopes the opaque browser clock. **No shared acquisition time or TAI mapping is
fabricated.** Current Nestbox joins requiring mapped time remain pending until a
supported time binding is provided; this delivery test does not establish a solve.

Every row requires an explicit uncertainty declaration:

```python
{
    "model_id": "declared-model-revision",
    "complete": True,
    "conditions": "The actual assumptions and omitted-error conditions",
    "joints": {
        "wrist": {
            "covariance_m2": covariance_3_by_3_in_native_axes,
            "shared": [
                {
                    "id": "persistent-error-id",
                    "covariance": latent_covariance,
                    "loading": loading_3_by_latent_dimension_in_native_axes,
                }
            ],
        },
        # All other 24 joint names, with an explicit shared list for each.
    },
}
```

Nestbox validates positive covariance, dimensions and complete provenance. Shared
IDs/loadings pass through unchanged across joints, rows, packets and restarts;
reusing a shared ID with a different covariance refuses. Empty shared lists are an
explicit model assertion, never an adapter default. Neither sample count nor
retransmission reduces covariance. The declaration/conditions are retained exactly
in the audit; the adapter cannot certify their physical validity.

There is deliberately **no default conversion of Vantage's fit-conditioned noise
into raw sensor uncertainty**: that model currently depends on a selected template,
view/placement set and estimated orientation. Separating sensor uncertainty from
feature/template uncertainty is remaining model-adapter work. Tests supply explicitly
synthetic anisotropic covariance and a persistent shared error; no live model is
retuned or represented as calibrated.

## Receipt bytes from a collector

`ingest_packet_bytes(raw, receipt, session=..., owner=..., uncertainties=...)`
uses the same validation and atomic transaction as file ingress. The
[continuous scene application](../scene_app/README.md#collector-packets-and-retained-quality-information)
exposes this through explicit loopback HTTP, a sender command and desktop file
controls. No source path is opened by the HTTP server and no sensor/noise/time
adapter is guessed.

Mixed packets may contain events without measurement IDs; they remain in the
original raw audit and are never numerical inputs. Selected rows still require
original IDs and the full valid hand/uncertainty declaration. Nonzero reference
generation is now copied into the observation field; old queued bytes remain
unchanged, and changed reimports refuse rather than migrating historical records.

Both wire-first and receipt-first import of identical observation bytes deduplicate.
An explicitly supplied matching receipt enriches an earlier wire record's audit
while retaining its original ingress audit, raw bytes, ID and acknowledged sequence.
No second observation is created. Later changed uncertainty/quality/source audit
under that identity refuses. Original packet events and selected quality annotations
are retained as audit, not interpreted as measurement absence or calibrated evidence.

## Bounds and verification

Each call reads at most 2 MiB packet + 4 KiB receipt, at most 100 packet rows and
2 MiB uncertainty declarations; each selected row has 25 joints and at most 16
shared terms per joint (latent dimension at most 64). Nestbox's 2 MiB observation
record bound also applies. The queue permits at most 10,000 packets, observations
and unique shared IDs each, with 64 MiB total stored packet/receipt, observation,
audit and shared-covariance payload. The source index has at most 100 associations
per accepted packet. Smaller queue limits may be configured at creation. These
are payload/count bounds, not SQLite metadata, disk/heap or timing guarantees.
A pump has at most 128 synchronous calls; configure the client's transport timeout.
Budget exhaustion refuses the whole incoming transaction while preserving history.

```sh
python -m pytest -q observation_ingest/test_delivery.py
```

New synthetic tests use the actual raw archive writer and real Nestbox HTTP/log/API
binding. The owned sender exits after remote commit but before saving its ack;
the owned authority then crashes/restarts. Resume delivers exactly two observations
with original sequences and distinct reference frames, without claims or fabricated
times. Other checks cover malformed receipts, uncertainty, atomic refusals, byte/count
limits, writer ownership, original identity, permission recovery and backoff. All
authorities/queues are new temporary paths; all test children are closed. No existing
acquisition, numerical study, hardware, wearer or motion check runs.

Full continuous-app collector migration, concrete live uncertainty/time bindings,
read-side catch-up/state UI, claim workflows and exact current-estimate consistency
remain integration work. This is an implemented delivery component, not that app.

## Explicit wire observation ingress

`ObservationOutbox.ingest_observation(raw)` additionally accepts a canonical existing
Nestbox Observation message from a trusted collector. It validates the configured
origin, complete original provenance/noise, duplicate identities/source reuse and
shared covariance; exact repeats of a stored observation deduplicate. No sensor
receipt is invented for this ingress. `observations()` returns validated immutable
owned bytes including pending delivery; this enables independent local reasoning in
the [scene application](../scene_app/README.md). Actual provided mapped acquisition
time, when present, is copied into the append context. The receipt-backed Vantage
path continues to preserve its original native clocks and invents no mapped time.
An optional injected monotonic clock controls outbox backoff; the default is unchanged.
