# labspace
Liquid handlers, robot arms and other things integrated into one 3D space using [Nestbox](http://github.com/dgretton/nestbox/).

## Application direction

The [application roadmap](docs/application-roadmap.md) sets out the cross-platform
Labspace product: lab resources and data sharing, geometry configuration, spatial
views and lab-specific VR. Implementation is authorized and starts with the working
demo below. The journeys guide the product; prior paper gates are superseded and
retained as exploration.

## December 2026 basket-transfer demo

The [shared deck/arm page](demo/lab-view/README.md) keeps deck alignment and the
human-confirmed arm refinement loop in one XR session. Use this for the Thursday
back-and-forth; its README names the required conductor context fields.

The [arm loop view](demo/arm-view/README.md) streams left-hand joints, fits the
nominal arm/dock CAD in the headset, and shows grip-to-target error and observed
move trails. It remains available for the separate dock/grip viewing workflow.

Start with the [lab-session plan](demo/lab-transfer/PLAN.md),
[data model critique and record convention](demo/lab-transfer/DATA.md), and
[draft session manifest](demo/lab-transfer/session.template.json). These prepare the
Vantage nest / second dock / hand fiducial / RoArm demo. The older scripts and their
calibration data remain historical references; the new draft does not send commands.

Named divot/plane acquisition: [local Quest capture](demo/lab-transfer/CAPTURE.md).

[Synthetic arm observations](demo/arm-synthetic/README.md) map command xyz through
kinematics to 25 hand joints, with multiple views and separate ground truth, for
developing the arm map before the new collection arrives.

## Vantage resource and alignment

The [Vantage resource view](vantage/README.md) owns the idealized geometry, deck
sites, capture and measurement adapters, and 2D/VR presentation. It sends generic
features and measurements to Nestbox and renders Nestbox's estimate. The basket
demo consumes these resources; the supplied armloop remains unchanged.

## Reconciliation development

The separated [reconciliation core](reconcile/README.md) provides declared options,
local evidence history/resume, revisable belief states and decision proposals.
Its import-boundary test keeps domain adapters outside the package. The first
recorded-context and scripted scenarios exercise state handling. A
[numerical placement plugin](reconcile_plugins/README.md) computes shape, stillness
and site-assignment gates while holding estimator consistency unknown. The
[read-only belief viewer](reconcile_view/README.md) shows persisted state, missing
gates and evidence in 2D and VR, retaining labelled history through connection loss.
The [observation delivery queue](observation_ingest/README.md) verifies saved hand
packet receipts and delivers explicitly modelled observations through Nestbox's
application API, preserving input identity across offline periods and restarts.
The [application input reader](reconcile_plugins/README.md#application-input-reader)
catches up through that API, exposes addressed inputs and read-status summaries,
and separates retained history from a current authorized read. Its optional
[2D/VR input panel](reconcile_view/README.md#nestbox-input-delivery) reads the actual
application API and shows availability, contexts and missing proposals separately
from recorded beliefs. The [site proposer](reconcile_plugins/README.md#receipt-bound-site-proposals)
matches verified windows to exact application inputs, records gate hypotheses and
appends plain proposals through Nestbox. The
[proposal delivery queue](reconcile_plugins/README.md#durable-proposal-delivery)
retains prepared hypotheses and resumes exact appends after an outage or restart,
rechecking current authorized evidence before delivery. The
[leased selection loop](reconcile_plugins/README.md#leased-selection-loop) re-derives
complete decisions under the real responsibility, with restart/backoff and stale-input
checks. A configured application policy still owns the choice; estimator consistency
remains unknown and selection does not confirm beliefs.
The [site application runtime](reconcile_plugins/README.md#site-application-runtime)
connects durable observation/proposal delivery, recovery of the complete preparation
catalog, conservative leased selection and exact-input Nestbox estimates in one
caller-scheduled step. Native-clock-only inputs still wait for mapped time; it does
not confirm journal beliefs or supply live sensor models.
A [standalone development restart exercise](devtools/README.md) runs this workflow
in owned processes against a new real HTTP authority, checking lost acknowledgements,
startup ordering and exact history recovery across application/authority crashes.
The bounded shared demo renders arm/Vantage together; live model/time adapters,
estimate-based belief consistency and the full continuous VR app remain in development.
