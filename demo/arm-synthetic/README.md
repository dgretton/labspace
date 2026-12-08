# Synthetic command-to-hand observations

Generate the input for developing the arm map before Semai's collection arrives.
The map is `command xyz → geometric IK → physical FK → fixed hand mount → 25
joint positions in VR`. **No grip position is required.** All code belongs to
Labspace; there are no Nestbox, robot, network or acquisition calls.

From the Labspace root, using an existing Python with NumPy/SciPy:

```sh
python demo/arm-synthetic/generate.py --output /tmp/arm-synthetic-new \
  --commands 200 --views 4 --samples 5 --seed 1
```

The destination must be new. `--commands-file commands.json` selects an explicit
JSON array of xyz triples in metres. `--config example.json` selects the model;
`--resource` and `--cad` select the empirical appearance and nominal geometry.
The Python `predict_hand(commands, config, template)` function returns noiseless
joint positions and complete hand poses. It does not require saved observations.

## Files and later replacement

- `observations.jsonl`: command ID/xyz, view and viewing-direction group, viewer
  pose, session/reference, synthetic elapsed clocks, and all 25 named positions.
- `reach.json`: vertices and `A x <= b` for a chosen convex command subset.
- `ground-truth.json`: actual poses, geometric angles, parameters, empirical
  template, shared shape error and view biases. Keep this separate from fitting.
- `manifest.json`: completion marker, source context, counts and exact file hashes.

This is an application analysis record, not a browser acquisition packet or a
managed publication. Every row is marked synthetic. Joint orientations/radii are
not simulated; no identity quaternions or pretend sensor timestamps are inserted.
Semai's eventual adapter can supply the same command/view/position fields while
retaining real clocks, source/reference and command/reply/observation provenance.
Its exact collection format has not been supplied yet. No existing live collector
or motion path is replaced. A failed write leaves partial files without a complete
manifest; rerun into a new directory. Bounds are 1,000 commands, 24 views, 120
samples/view, 250,000 rows and 64 MiB total serialized output, not heap guarantees.

## Model choices

Firmware-model and physical link lengths are distinct. The example uses nominal
effective lengths from the [pinned Waveshare configuration](https://github.com/waveshareteam/roarm_m2/blob/c6ccc5bda2eb92df2f0850d3e63cc42b81557f4f/RoArm-M2_example/RoArm-M2_config.h):
`hypot(236.82,30)` and `hypot(280.15,1.73)` mm. Geometric angles are elbow-up link
angles, not servo encoder radians. The [source IK](https://github.com/waveshareteam/roarm_m2/blob/c6ccc5bda2eb92df2f0850d3e63cc42b81557f4f/RoArm-M2_example/RoArm-M2_module.h#L621)
uses command z at the shoulder; the 126.06 mm base-height constant is not silently
subtracted from commands. This is a nominal planar model, not an exact installed
firmware emulator. Servo limits, clamping, quantisation and timing are not modeled.
Unreachable/singular inputs are refused, never silently clamped.

The default physical forearm is deliberately 80 mm longer: a **synthetic scenario**,
not a measurement inferred from the old photograph. Copy `firmware_ik` to
`physical_fk` for matching geometry. With equal geometry and zero distortion the
tool origin equals command xyz. Shoulder height, the arbitrary fixed mount offset
and the distant VR origin are explicit configuration; transforms use column-vector
`p_target = R @ p_source + t`, metres, proper rotations and xyzw output quaternions.
Base is Z-up and VR is Y-up. No physical reach or clearance is certified by the box.

The 25-point empirical template comes from the existing Vantage/bridge resource.
Twenty proposed named correspondences register its shape into the **already angled**
arm CAD frame; all 25 empirical positions are retained, with the registration
residual and source hashes recorded. The 72.5° mounting geometry is therefore not
added again as an unexplained rotation. The configured tool-to-CAD transform is a
synthetic fixture, not a historical/installed calibration; **no grip field is read**.

Noise uses the existing anisotropic per-joint covariance, full shared shape loading
and view-pose covariance. A run shares one shape error. Each view shares a pose
bias about the hand centre; repeated frames do not average it away. The example
rescales view translation to 20 mm RMS, and half its covariance is shared by the
same viewing-direction group across commands. These are declared simulation
choices, not calibrated probabilities or proof that new views are independent.
Within-view jitter is conditionally independent in this simulator. Smooth
command-dependent translation/rotation adds a discrepancy for a later offset map
to learn. Shape/view errors and distortion rotate about local hand origins, not a
distant VR origin. No physical absolute-accuracy covariance is claimed.

No old-data nonlinear fit is rerun to unblock synthetic generation. A physical
±5 mm grasp claim eventually needs the chosen grasp point and its relation to
the hand; generating observations and aligning their coordinate frames do not.

Tests: `python -m pytest demo/arm-synthetic/test_generate.py`.

## Paired-point alignment and the separate arm inverse

`pairing.py` is the Labspace interpretation: use the actual command xyz to obtain
expected hand positions in the arm frame, and match those to the observed VR
positions. Commands and the kinematic model remain in Labspace. `alignment.py`
passes only paired points, anisotropic covariance, shared-error loadings and opaque
source identities to existing Nestbox `SpatialGraph` facilities. Nestbox solves
the frame transform. It receives no command coordinates, kinematic parameters,
gripper geometry, hand-joint names or inverse-control logic. No Nestbox code changes.

The subsequent inverse is a separate Labspace process: a desired abstract grasp
position produces an arm command. A fresh measurement after that command can
produce another expected/observed hand pair indexed by the **actual new command**.
The desired target or Nestbox's answer must not be relabelled as a measurement.
Preserve source IDs, references, model revisions and shared dependencies; reused
data are not new evidence. New pairs may improve alignment, subject to model
validity and bias. No inverse or physical feedback loop is implemented here.

The adapter averages samples within a view. Only the generator's declared
independent frame jitter receives `/N`; view-pose error, common viewing-direction
error and run-wide shape error remain explicit shared variables. All 25 positions
remain point factors, without substituting a fitted hand pose as evidence.
Descriptive fits orient the fixed linearized covariance/loadings only. This is a
conditional local model; its covariance does not cover large nonlinear view biases
or omitted model error. The expected geometry is fixed for a
solve; a later application model can supply its error covariance/loadings without
putting the model's equations into Nestbox. Shared error support already exists.

Expected arm points use native Z-up. Observed VR points and their uncertainty are
converted from native Y-up to the solver convention and the returned transform
is converted back. Static algebraic slot zero is not TAI or an acquisition clock.
Raw clocks/context remain with the Labspace selection manifest. Mixed references,
overlapping evidence and duplicate pair IDs are refused.
The adapter retains the original solver snapshot, including constrained covariance
and nullspace together, in its solver Z-up convention. The separate native full
covariance remains absent when any uncertainty direction is unresolved. Optimizer
stationarity and observability are separate results.

This first sweep estimates only the frame relation. It does not fit arm
parameters or an offset map. Run it using an existing environment that also has
Nestbox:

```sh
python demo/arm-synthetic/study.py --output /tmp/arm-pairs-study-new
```

The study declares its expected model and noise before producing observations.
It tests `(commands, views)` of `(8,1/2/4)`, `(32,1/2/4)` and `(128,1)` across three
synthetic sessions. Each command contributes three frames/view. Eight box corners
anchor coverage; 64 other commands are held out completely. Views are selected
across the simulated directions. The budget is 128 views / 3,200 point pairs and
20 optimizer iterations per cell; omitted larger combinations are untested.
Estimates are saved **before** truth is read for evaluation. Solver statuses and
all cells, including failures, are retained. Cells share nested data and are not
independent trials. No parameters or noise settings are tuned using test truth.
Training RMS is the unweighted geometric point mismatch before shared-bias
corrections; it is not the optimizer's weighted objective.

Two errors are reported: alignment-only point error against the known frame
transform, and complete hand-prediction error including the generator's shape
variation and smooth discrepancy. The expected physical geometry is a specified
simulation condition, not inferred knowledge about the real arm. The smooth
discrepancy is omitted from the alignment uncertainty model, so its covariance
cannot certify full prediction accuracy. Five-millimetre statistics use Euclidean
distance for held-out hand points, not a grasp point or physical guarantee. The
separate arm inverse and offset-map learning remain future work.

The first execution (December 8, 2026) saved all 21 cells: 12 reached stationarity
and nine stopped at the 20-iteration limit. Every noisy case retained five or six
unresolved uncertainty directions, so no full native covariance was available.
Returned point estimates are diagnostic results; the numerical uncertainty
behavior needs investigation before making an uncertainty-qualified comparison.
The run used the earlier output serializer, which saved nullity and covariance
availability; the final adapter additionally preserves the full solver snapshot.

The historical 143-command xyz/hand dataset is not an input to this study. These
deliberately biased synthetic scenarios exercise the pipeline; they do not predict
the accuracy of Semai's forthcoming recollection. Assess real accuracy from that
new data, rather than using the historical dataset to judge the 5 mm objective.

Boundary tests: `python -m pytest demo/arm-synthetic/test_alignment.py`.
