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

This delivers the generator. Fitting, command/view-count sweeps and a physical
±5 mm grasp claim are separate work. The latter eventually needs the chosen
grasp point and its relation to the hand; generating or fitting hand observations
does not. No old-data nonlinear fit is rerun to unblock synthetic generation.

Tests: `python -m pytest demo/arm-synthetic/test_generate.py`.
