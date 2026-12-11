# Development restart exercise

Run the site workflow with the existing software-test environment and a **new output
directory** whose parent already exists:

```sh
cd /Users/rim/Dev/labspace
/Users/rim/Dev/.venv-nestbox/bin/python -m devtools.site_chaos /tmp/site-chaos-NEW
```

The command refuses an existing output path before starting children or opening a
database. It keeps all evidence on success and failure. It accepts no device, remote
host, PID, historical authority database or acquisition archive. Initial authority
binding uses an OS-assigned loopback port; restarts use that same invocation's own
just-closed endpoint. A bind failure stops the run; it does not search other ports.

The runner uses the existing synthetic software fixtures, with fresh UUID acquisition
labels, explicit synthetic covariance/shared errors and native clocks. It provisions
only its new development authority, then supplies the existing CorrespondenceClient
to the actual SiteRuntime. Fixture/setup imports live only in this development/test
path; production application code is unchanged. No observation time mapping or live
sensor noise is invented. Generic frame variables are separately declared for the
two references; an initial solver seed is not an identity alignment.

The driver and application are separate processes. Seven ordered phases exercise:

1. Application startup and durable observation admission before the authority is
   available. Authentication setup retries with1–30s backoff; its waiting state is
   distinct from a configured runtime's status.
2. Application exit immediately after the first real observation commit returns,
   before the queue can record its acknowledgement.
3. The same cut after the first real proposal commit, followed by authority crash.
4. Offline application restart, then authority recovery, complete catalog recovery
   and exact ordered observation/proposal history without duplicate appends.
5. Application crash after a complete selection, followed by reconstruction without
   changing the selected register bytes or catalog.
6. A second acquisition/reference in the same domain, with126 observations and six
   complete sibling claims. Shared errors remain shared.
7. Authority crash while the application remains alive, result withholding during
   outage, then catch-up with identical final input/selection hashes.

Actual receipt ingestion, numerical proposal gates, queues, leased selection, HTTP
authority,152 estimate operation and journal observer run. The observation digest is
checked against the original generated addressed bytes. First committed proposal
bytes, original sequences and later whole-history hashes are checked across process
cuts. No passing consistency gate is supplied: the actual estimate remains pending
for mapped acquisition time, and journal hypotheses wait for consistency. This is
software recovery evidence, not a physical accuracy or wearer test.

`result.json` records pass/failure, phases, exact snapshots, selected source hashes,
timestamps and owned-child termination. `events.json` records the actual protocol
replies and process outcomes. Per-child stderr logs, synthetic packet/receipt files,
fixture configuration, exact spatial definition, application queues, journal and
authority database are retained. These JSON files are diagnostics and setup fixtures,
not an application backend. A failed run is never resumed by this command; inspect
it and choose a new output path for a corrected development run. The process cuts
*inside* one invocation reopen only the queues and authority it created.

Default progress deadline180s, configurable with `--timeout` from30 to600. It uses
real process-local monotonic time and the application's normal cadence/backoff; no
test clock is substituted. Child replies are at most64KiB, requests1KiB. Individual
read waits are at most40s, startup15s, and cleanup waits5s before killing a still-running
owned child. The progress deadline is checked between operations and bounds child
reads; it cannot interrupt every native/setup call or promise total latency, heap or
disk usage. Logs are retained rather than pruned.

Normal completion, handled failures and Ctrl-C stop only live children created by
this invocation. The tool uses live Popen handles, never stored PIDs or unrelated
processes. A forced driver kill or machine failure cannot run its cleanup; no
persistent janitor or process discovery/recovery is installed. Authority and
application crashes are deliberate fixed cuts, not a random stress campaign or
full distributed-backend conformance claim.

The standalone tool does not deploy the continuous VR app, migrate live collectors,
bind belief consistency, add time/uncertainty adapters, acquire measurements or send
commands. Existing demo pages, hardware ownership and all closed studies remain
unchanged. Run it for a concrete development change or recovery investigation, not
as a routine heartbeat checkpoint.

Focused driver ownership/failure checks:

```sh
PYTHONPATH=. python -m pytest -q devtools/test_site_chaos.py
```

[Application workflow and bounds](../reconcile_plugins/README.md#site-application-runtime)


## Independent mixed-position fixture

```sh
PYTHONPATH=/Users/rim/Dev/labspace /Users/rim/Dev/.venv-nestbox/bin/python -m devtools.reconcile_positions --fixture reconcile_plugins/fixtures/mixed-nest-2120i.json --output /tmp/mixed-positions-NEW.json
```

The command reads the [derived 2120i fixture](../reconcile_plugins/fixtures/mixed-nest-2120i.json)
and creates a new output file; it never opens an authority database, network client,
device or original acquisition directory. The fixture contains exact original
window means, source IDs, clocks, references and source verification digest. Its
raw declared labels are audit, not likelihood evidence. Output retains those audits,
provisional superseding local interpretations and every prefix's conditional
posterior. These are local interpretation records, not addressed Nestbox proposals.

The [model](../reconcile_plugins/rigid_positions.py) enumerates 648 explicit conditions:
72 five-degree rotations about Y-up times nine assignments of the two positions to
three sites, including repeated sites. A shared translation is integrated with a
common flat location prior. Full 25-joint covariance uses the existing empirical
within/view/shape terms and a fixed factor of two on the independent blocks, the
existing two-position profile. That scale stays fixed across prefixes. Shared
shape errors are integrated jointly; means do not gain fictitious independent-row
precision. Labels, previous decisions, saved fits and current Nestbox results never
enter likelihoods. One position already gives a provisional answer with one-third
marginals for absolute site; two favor 17-front then 17-rear. Reverse order and
journal reconstruction give the same final posterior.

The measured centroid displacement is 385.44 mm versus the declared 384 mm. The
finite model assigns essentially all mass to front/rear (next joint assignment
about 3.1e-93). That sharp number is **conditional on a restrictive orientation
grid and uncalibrated empirical error model**, not calibrated physical confidence,
independent validation or proof that unmodeled alternatives cannot occur. This is
not a continuous rotation posterior or live sensor-noise migration. Evidence has
static-position meaning; original native observation clocks are retained, without
a time conversion. Unknown references wait while supported data proceeds.

Model bounds: 3 positions of 25 joints, 3 sites, 4096 finite conditions, 75 shared
shape loading columns, positive definite independent block, core 2 MiB definition
and evidence limits. Dense likelihood cost is bounded here by 225 coordinates;
no total-latency/heap guarantee. The reusable finite posterior core remains
standard-library-only and Nestbox-free. This plugin uses existing NumPy/SciPy.
