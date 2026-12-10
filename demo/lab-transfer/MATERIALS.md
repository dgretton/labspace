# December 3 material review

**Latest addition (108, December 5):** the supplied arm-hand CAD placement and
grip point are reviewed [below](#arm-hand-and-grip-reference-108). The source now
relays Dana's seating confirmation, superseding its earlier clocking warning.
The nominal grip point is in the arm-mount CAD frame, not a WebXR joint frame.

Checkpoint 094. Independently viewed all twelve photos and the Onshape screenshot,
read all 20 STL meshes and the 19 STEP files' entity/unit data. Sources are preserved
under `nestbox-lab/from-windflower-20261203/`; derived inventory and mesh views are
in `nestbox-lab/20261118/lab-materials-094/`. This is nominal geometry and visual
identification, not a new measurement, fit or verified physical assembly.

**Current correction (099):** the old and new hand-point coordinates belong to
the level **solo dock-alignment rig**, not the tilted 098 corner/pickup frame.
The new 20-point reference supersedes the old 19 design coordinates for that rig:
all 19 matching points are exactly 5 mm higher in Z, with X/Y unchanged, plus a
new thumb-base candidate. See the [solo-rig review below](#solo-rig-hand-reference-099).
Earlier incoming README claims that all hand and pickup points share one frame
are superseded by Dana's later clarification.

## Corrections that affect use

- **Part Studio 3 Part 1 is the sloped receiving dock.** Parts 2 and 3 are the
  surrounding frame and tray/basket geometry; Part 3 includes rounded feet and
  a projecting feature. Part 6 is the folding handle. The supplied CAD README
  reversed the dock/basket association. The corresponding Assembly 2 parts have
  the same broad roles. Part 4 is the long base with a round hand attachment.
- **STEP length units are metres in all 19 files**, declared by
  `SI_UNIT($,.METRE.)`. The STL numbers follow the supplied millimetre export
  convention; STL itself declares no units. Do not apply one unit rule to both.
- **The selected fingertip in the screenshot is (-178.651, -0.092, 138.142) mm.**
  The old 19-point JSON's corresponding entry has Z = 133.142 mm. Checkpoint 099
  resolves this as part of the exact +5 mm design update across all 19 matching
  solo-rig points. Both files are retained; neither is a calibrated joint centre.
- The old probe fit is `needs_review` (9.491 mm RMS, 5.497 mm split-half offset
  difference, copied from its report). It belongs to the old stylus and OVRPlugin
  controller-node pose in Unity coordinates. It cannot be loaded directly as a
  WebXR grip-space tip offset. The calibration concerns the ball centre; surface
  contact also needs the ball geometry/normal where applicable.
- The incoming root README's statement that CAD is unavailable is superseded by
  the supplied STEP/STL package. The copied probe/demo READMEs mention APKs that
  were not included in this transfer.

## Photo assessment

Numbers are the final six digits of `20261203_*.jpg`; labels below come from direct
inspection, independently of the supplied README. Printed hands are left hands by
Dana's declaration; a photograph does not establish their print revision or scale.

| Photo | Observed content and label assessment |
|---|---|
| 205045 | Gloved hand on a white rectangular fixture at the front of a black Vantage carrier. Rail numbers 15/20 are visible; exact carrier/slot is unresolved. |
| 205052 | Fixture with hand removed; central circular metal fitting and three surrounding screw heads. Its magnetic/bearing/fastening function is not determined by this image. These three visible heads must not be equated with Dana's separately described four nest divots. |
| 205059 | Arm installed on a wedge on the adjacent white table, with three yellow suction fixtures and a printed hand on its end assembly. The 30-degree value is Dana's description, not a photo measurement. |
| 205106 | Close view of the end assembly: hand, angled support, black gripper mechanism, white ringed jaws with metal circular inserts. The earlier generic label omitted the paired jaw structure. |
| 205108 | Another view of the same arrangement and a headset behind it. Model/serial are not established from this photo. |
| 205119 | Vantage at left, arm/wedge on adjacent table at right. The README's 1–1.5 m distance is not established by this uncalibrated image. |
| 205155 | White hand and purple dock on a common black elongated base. Shape agrees with the Part Studio 3 base/dock concept; exact printed revision remains unconfirmed. |
| 205200 | Black 96-well plate inside purple basket/frame on a dock; a separate empty purple dock alongside. The plate and its surrounding carrier are distinct objects. |
| 205228 | Handle upright, white ball tied to its top by cord; basket over the receiving dock. This shows a possible gripper interface absent from the rigid CAD exports. |
| 205235 | Raised basket underside: three rounded feet plus a projecting blade/rib; hinged handle. Confirms separation of carried basket and receiving dock. |
| 205239 | Two receiving docks with sloped channels and projecting guides, basket removed from foreground dock. |
| 205244 | Opposite face/underside of a receiving dock, including a recessed circular region and guides; plate/basket behind. |

The ball/cord and folding handle add configuration dependence: the photographed
pickup feature is not automatically a fixed point in the rigid dock export. Dana's
pickup and drop-off distinction remains. Exact contact, handle state and cord/ball
geometry still need an explicit task definition.

## CAD checks and limits

All meshes are nonempty binary STLs, with consistent triangle counts/file lengths
and finite vertices. STEP was inspected as entities/text, not validated through a
solid-modeling kernel. Triangle views retain export coordinates and show every
triangle; they are illustrations, not collision models or manufacturing checks.

| Export | Axis-aligned mesh extents, nominal mm | Identification |
|---|---:|---|
| Part Studio 3 Part 1 | 128.500 × 124.640 × 37.371 | Receiving dock including guides |
| Part Studio 3 Part 2 | 149.500 × 93.456 × 11.142 | Surrounding frame |
| Part Studio 3 Part 3 | 149.500 × 93.724 × 48.607 | Basket/tray including feet/projection |
| Part Studio 3 Part 4 | 250.516 × 91.550 × 13.000 | Base extending to hand attachment |
| Part Studio 3 Part 6 | 147.500 × 26.889 × 76.663 | Handle in exported pose |
| hand_75pct.stl | 119.361 × 78.265 × 154.384 | Hand surface, separate export coordinates |

These are extents in export axes, including protrusions, not mating dimensions.
Assembly 2 Parts 1/3 are byte-identical STLs to Part Studio 3; Part 2 has identical
unique vertices but different triangle ordering; Part 6 has equal bounds but a
different mesh. Equal bounds do not prove solid equivalence. No extra measurements
come from these duplicate exports.

The Angled Hand Mount composite has paired ringed jaw pieces and an offset round
hand mount consistent in broad shape with the photos. Its export includes a long
180 mm part; exact installed subset, fasteners, linkage motion and arm/tool frame
relation are not established. The bare hand STL has no accompanying rigid placement
into either attachment. No such transform has been guessed or fitted.

## December 3 late additions: mounting sites and pickup geometry

Checkpoint 098 reviewed the e note, nine new Onshape screenshots and the local
Vantage extracts. The earlier 094 mesh/photo review above remains unchanged.
No old fit or capture was repeated. The current named-point collector and
dimension-free centre interpretation are documented in [CAPTURE.md](CAPTURE.md).
Rectangle dimensions are unnecessary for the fingertip-first acquisition.

Dana identifies interchangeable left-hand prints on magnetic kinematic couplings
and asks to label the **mounting sites**. Use `vantage-nest-17-front`, `dock-b` and
`arm` as site labels; record each placement/reseating and the glove as configuration.
A physical hand ID may be unknown. Dana's reported fraction-of-a-millimetre reseating
is useful setup information, not a measured covariance or proof that tracked joint
templates transfer unchanged. Removing a hand does not move the site's identity;
its new attachment and template compatibility still need a recorded check. Runtime
handles do not identify the site or physical print. The coupling is not a collision
or Vantage-motion guarantee.

### Screenshot assessment and frame conversion

All nine images were viewed directly. The four corner filenames are **not** in the
order of the incoming README's table. Their visible coordinate readouts are:

| Screenshot suffix | CAD X, Y, Z (mm) | Meaning |
|---|---|---|
| corner-1 | 64.362, 56.929, -65.601 | +X, +Y bottom corner |
| corner-2 | 64.362, -28.621, -58.117 | +X, -Y bottom corner |
| corner-3 | -64.138, -28.621, -58.117 | -X, -Y bottom corner |
| corner-4 | -64.138, 56.929, -65.601 | -X, +Y bottom corner |
| lower-assembly | 1.112, 66.073, -84.045 | Approximate lowered ball pickup |
| upper-assembly | 1.112, 26.005, 110.821 | Approximate held ball pickup |

Dana declares these six readouts in the common Part Studio 3 frame, with the
pickup side facing the door (+Y). The earlier `held` and `lowered` images show
(0, -0.951, 135.768) and (0, 49.688, 55.903) in tilted mate-connector frames with
unspecified origins. Their side-view screenshot shows the tilted geometry but
does not resolve those origins. Keep those earlier values as history; do not
reverse-engineer a transform between them or mix them with the assembly values.

[../../lab_geometry/resources/dock.json](../../lab_geometry/resources/dock.json) records the six
readouts in metres with screenshot hashes and both transform directions. The
derived `dock_bottom` origin is (0.112, 14.154, -61.859) mm in CAD. Its +X follows
CAD +X; +Y lies in the face toward the door; +Z is X cross Y toward CAD +Z. Thus
`T_cad_dock_bottom` has a rotation of approximately **-5 degrees about CAD X**;
the inverse maps CAD points into the bottom-face axes. The nominal face
is 128.500 by 85.8767 mm. This is coordinate arithmetic on rounded design values,
not a new geometric fit or measured print accuracy.

| Configuration | In dock-bottom axes, mm | Consequence for later planning |
|---|---:|---|
| Lowered ball | (1.000, 53.655, -17.577) | About 10.717 mm beyond the door-side edge and 17.577 mm below the face |
| Held ball | (1.000, -3.243, 173.056) | Nearly over the centre, about 173 mm above the face |

The lower point makes below-edge reach and clearance a concrete item for each
installed dock. These are two handle/string configurations, not a collision-free
straight lift, an arm trajectory or an identified release pose. Dana placed the
upper point approximately by mouse and reports +/-5 mm slip still permits a grab.
That is a reported grasp tolerance, not CAD/localization uncertainty, a Gaussian
sigma, a verified acceptance envelope or clearance margin. String length, seating
and physical configuration remain dependencies.

The collector's `datum` axes differ: +Y is **toward the back**, while `dock_bottom`
+Y is **toward the door**. If both normals point the same way and their in-plane
directions are verified, reversing Y also requires reversing X: the corresponding
rotation is diag(-1, -1, 1), not a one-axis reflection. Origin/height/seating are
still unresolved; `T_datum_dock_bottom` is null. Do not compose it as identity or
replace the four screw divots with these four bottom corners. The old 19 guessed
joint points are superseded for the solo rig by 099 below; neither set is a tracked template.
The new JSON is reference data; no runtime code automatically consumes it.

### Deck and arm access reports

The new Vantage note selects **track 17, frontmost site of a five-site carrier**
using the INSTINCT viewer numbering. Keep the carrier identifier and numeric nest
site unresolved; do not substitute a guessed VENUS site 5. The supplied XML names
the 1.3 m system, eight single channels, IPG and 96MPH. The TSV contains 10,063 rows
but **no system or parent identifier**, so the instruction to filter it by system
cannot be carried out from that file alone. Track 17 rows are compatible with
(370, -27, 14) mm; other track labels have multiple different origins across modules.
The formula X = 22.5n - 12.5 is a reported main-deck rule, not a measured nest pose.
The 26 workspace placements and target-carrier absence are Claude's report; the
supplied files do not independently establish that placement list. Deck-to-Quest
alignment and the frontmost carrier-site offset remain unresolved.

The XML byte stream is not valid UTF-8. Structural inspection used an in-memory
ASCII view with escaped non-ASCII bytes; the original was preserved. No encoding
guess, instrument connection or database query was made here.

Claude reports a successful read-only `ssh roarm` check from windflower to
`pi@sdna-hdb`, Tailscale 100.78.66.117 port 2222, `/dev/ttyUSB0`, server port 8659
and Pi checkout `1c2daa5`. Semai owns the arm-side work. This satisfies the request
for a reported connectivity check; it is not a fresh connection made here or a
lease on the process/address. Dana explicitly says they are **not ready to catch
the arm**. No motion, bridge initialization, deployment or repeated SSH probe was
performed. A concrete supervised first move still needs current setup and stop.

## Solo-rig hand reference (099)

Dana clarifies that the old hand file was exported from a different file and
provides its corresponding solo-rig bottom rectangle. The four new screenshot
readouts, in **filename order**, are:

| solo-rig-bottom-corner | X, Y, Z (mm) |
|---|---:|
| 1 | (64.250, -53.867, -24.000) |
| 2 | (-64.250, -53.867, -24.000) |
| 3 | (-64.250, 31.683, -24.000) |
| 4 | (64.250, 31.683, -24.000) |

The nominal rectangle is 128.50 by 85.55 mm, at constant CAD Z = -24 mm, with
centroid (0, -11.092, -24) mm. A `solo_bottom` frame at that centroid retains the
solo CAD axes; converting points subtracts the centroid without a rotation.
"Level" describes this CAD plane, not independently measured physical gravity.
Door/front orientation and the physical site represented by this rig remain
unassigned. The tilted 098 bottom rectangle has different coordinates and a
different in-plane depth. No rigid relation between the two designs is supplied.
Do not reuse 098 pickup positions in the solo frame or infer a transform merely
from the similar rectangles. Screenshots sharing a `Part Studio 3` tab or a
`Derived 1` tree item do not establish cross-export coordinate identity.

All twenty `hand-point-NN-onshape.png` coordinate readouts were viewed and match
the new `hand_points_solo_rig_20261203.json`. Exact decimal comparison against
the retained old `demo/data/dock_hand_positions.json` confirms that old rows 1–19
match new points 02–20 with delta (0, 0, +5.000) mm. New point 01 is
(-182.750, -18.092, 19.946) mm. This resolves the earlier Z discrepancy; it does
not calibrate a tracked-joint offset. Old source files and earlier issued results
remain unchanged.

[nominal-solo-rig-20261203.json](nominal-solo-rig-20261203.json) stores SI points,
corner/point screenshot hashes, both translation directions and stable CAD feature
IDs. Claude's names are separate `proposed_webxr_joint` fields, all unconfirmed:

| Screenshot / feature IDs | Proposed correspondence |
|---|---|
| 01–04 / cad-01–cad-04 | Thumb metacarpal, proximal, distal, tip |
| 05–08 / cad-05–cad-08 | Index proximal, intermediate, distal, tip |
| 09–12 / cad-09–cad-12 | Middle proximal, intermediate, distal, tip |
| 13–16 / cad-13–cad-16 | Ring proximal, intermediate, distal, tip |
| 17–20 / cad-17–cad-20 | Pinky proximal, intermediate, distal, tip |

No CAD wrist or four finger-metacarpal counterparts were supplied. Dana warns that
a feature may not appear in both systems. Claude reports `thumb-metacarpal` present
in the prior Quest run; that report does not confirm its anatomical correspondence
or guarantee presence in a future observation. The selected markers and supplied
stick figure show plausible finger ordering with no obvious chain swap, but cannot
establish whether a marker represents the same joint centre, knuckle surface or
anatomical feature as WebXR. Thumb-base correspondence remains the first item to
review, not a proven bad point.

The supplied `hand-stick-figures.png` compares the labelled CAD chains with a posed
**right human hand** from the old pointing run, in separate PCA views. It is useful
for a gross connectivity check; it is not a same-object/pose/handedness comparison,
a rigid fit or residual validation of the printed left hand fiducial. Its different
pose and views prevent interpreting visual differences as calibration error. That
plot was inspected, not regenerated; the old capture was not reopened for fitting.

When fresh selected-site hand fiducial data arrives, explicitly select only usable
correspondences present in both sets. Preserve missing/excluded points and reasons;
never synthesize a wrist or metacarpal to fill the template. Report per-joint residual
vectors and norms after a fit, distinguishing fitted residuals from independent
checks. An optional thumb-base exclusion must be a recorded model choice with its
support/consequences reported; it is not automatic removal of an inconvenient
residual. Low residuals alone cannot validate semantics or shared bias. No such
fit ran here. The new reference is not loaded automatically, has uncertainty
unavailable/covariance null and remains unaccepted for motion.

## Supplied leveled visual pose (101)

Dana's d-note addendum 8 requests a level approximation for visual testing, such
as drawing a box around the Vantage. The supplied
`lab-points-097-nest-fingertip/nest-fit-leveled-SYNTHETIC.json` is explicitly
`SYNTHETIC-for-visual-testing-only`. Its source hash matches `nest-fit-plane.json`.
Inspection confirms the same measured centroid, the original X heading projected
into the local-floor horizontal plane, and local +Z replaced by Quest +Y. The
resulting rotation is orthonormal and right-handed. This is an imposed level
orientation, not a new measurement, fit, calibrated gravity reference or identified
cause of the original tilt. The original files remain unchanged.

The supplied file inherits `method`, `axes`, `normal_source`, shape diagnostics
and the fitter's implementation hash from its source. Those fields describe the
original interpretation; they do not validate the leveled transform or identify
the code that leveled it. The `synthetic` block describes the replacement. Its
reported `heading_change_deg` must not be read as a changed horizontal heading:
the projected heading is unchanged by construction.

Use this pose only as an explicitly labelled synthetic visual reference for its
named session `5cb38174-8a22-46cc-a7f3-0f6adef2ee72`, local-floor reference
`8ff40e74-0fb4-412a-af1c-2a90ac9faabf`, generation 0. A fresh headset reference
requires a separately established relation; this file does not enable rejoining
the closed capture. It retains zero assumed seating/offset, unavailable uncertainty,
null covariance and `accepted_for_motion: false`. No current scene loader, arm map
or measurement interpreter is changed to consume it automatically.


## Carrier grid and same-session bridge (102)

Both new carrier photos were inspected independently. The close label reads
`PLT_CAR_L5_DWP_G`, `93522-01 G`, `SR114251`; the wider photo shows the same carrier
with a row of sites on the deck. Images do not verify the numbered track/index,
coordinate signs, a current lease on the setup or clearance for moving equipment.

The full supplied `labware-307.xml` was parsed as text, then its escaped Labware
payload parsed separately. Its bytes contain a UTF-16 XML declaration but UTF-8
text; the source was not rewritten. The site grid directly specifies XCount=1,
YCount=5, ZCount=1, Delta=(0,-96,0) mm, translation=(0,187,35.9099998474) mm and
zero rotation. The 127 by 86 mm footprint and six-track tag match the reported
carrier type. The site alignment explicitly permits zero and approximately pi
rotation about Z, a material ambiguity omitted from the incoming summary.
[The nominal grid record](nominal-carrier-grid-20261204.json) retains source hashes
and unknown physical index/axis/seating relations. Nominal equality of site heights
is not a calibrated gravity or tracking observation.

Dana's addenda 10/11 prioritize a measured bridge over combining approximate CAD
and synthetic touch data into ground truth. [BRIDGE.md](BRIDGE.md) describes the
implemented same-session datum/hand fiducial clips, explicit placement declarations and
grouped empirical export. The original synthetic leveled file remains a separate
visual aid and is not an input to this measurement interpretation. The current
solo CAD frame is not silently assigned to a Vantage-mounted printed hand.

The recipe can collect multiple sites now; the joint deck/template solve and
hand fiducial-only localization still need fresh observations and reviewed orientation
associations. The first bridge anchor retains its datum's shared uncertainty.
Per-view descriptive spread does not measure independent sensor noise, and no
small reseating variance is invented from a trust-in-machining statement. Repeated
seatings can test assumptions; placements used to fit are not withheld validation.
No physical bridge, real fit, device access or motion was performed here.


## December 4 bridge attempt and placement declarations (103)

The supplied `lab-bridge-102-try2` server directory names session
`2727bec8-ccae-4a25-9375-cfbda5bfc6a8`. Start declares finger mode, plane-first false,
three placements and exact bridge-plan hash
`40f4a591d7b63979b1d11d1b52a06fad3b0af0a6147720061d98f3d406b7a9eb`.
The plan relays Dana's choices: track 17 frontmost (datum), track 17 rearmost and
track 4 second from front. It declares the standard hand_75pct left print, blue
nitrile glove and magnetic coupling on a white plate-footprint rectangle. Track
17's carrier label end is declared toward the door; track 4 carrier type and
orientation remain unconfirmed. Numeric grid indices remain null. These are
operator declarations, not measured correspondence, runtime identity recognition
or proof of a common seating rotation.

All twelve packet bodies and forty-two event bodies match their stored receipts,
identities and sequences. Plane mode was selected before the first point; the
records are plane-1 through plane-12 in one reference generation 0. No divot,
bridge-begin or hand fiducial clip was received. Final-state reports twelve of twelve
packets acknowledged, zero pending, no transport/XR-exit error and Capture deadline.
No browser journal or implementation-hash bundle was supplied. The archive cannot
establish unsent browser content or a particular installed source revision.
Thirty-six rejected-pinch diagnostics are not a count of intended attempts. Dana's
soft-lock report motivates 103's UI repair, not a geometric fit or archive relabel.
The preceding hidden-session attempt is reported context; no archive was supplied
here to isolate its cause. No hardware or real-data fit was performed for this review.

## Arm-hand and grip reference (108)

New sources are `lab-cad-20261203/arm_hand_geometry_20261205.json` and
`arm-hand-stick-figure-20261205.png`. The illustration was viewed directly: it
places five proposed finger chains beside the arm/gripper CAD, with the orange
ball centre labelled (-1, -30, 0). It illustrates the nominal arrangement; it
contains no measured WebXR comparison or physical clearance check.

[nominal-arm-hand-20261205.json](nominal-arm-hand-20261205.json) preserves the
twenty supplied coordinates in metres, source hashes and the existing cad-01–20
feature identities. Joint names remain proposed correspondences, all unconfirmed.
The source's rounded mapping from solo CAD hand features is:

```text
p_arm_mount_cad = R @ p_solo_cad + t
R = [[-1, 0, 0], [0, -0.30071, -0.95372], [0, -0.95372, 0.30071]]
t = (-0.158625, 0.123260, -0.061498) m
```

Applying those supplied numbers to the twenty source coordinates agrees with the
new point list within 0.000594 mm (maximum Euclidean difference; RMS 0.000435 mm).
This is a rounding consistency check, not a fit or a physical accuracy estimate.
The rounded matrix has determinant 1.0000083425 and maximum entry error in
`RᵀR - I` of 0.0000083425. It is retained as supplied, not silently normalized
or offered as an exact runtime rotation. This maps the nominal hand features
between CAD placements; it does not locate the installed solo rig relative to
the arm, nor supply a relation to the tilted dock/pickup frame.

The claimed four new Onshape readouts and “0.000 mm” fit residual are relayed
source statements. Those December 5 readouts were not supplied in the inspected
incoming package, so that residual was not independently verified. The twenty
new points are transformed design coordinates, not twenty new observations.

The candidate grip point is **(-0.001, -0.030, 0) m in `arm_mount_cad`**. A targeted
read of the supplied Angled Hand Mount STEP Parts 6 and 7 confirms three radius
0.010 m spherical surfaces at that centre: Part 6 `#14 → #109 → #164`, and Part 7
`#93 → #114 → #170` and `#94 → #126 → #194`. Both files declare metres. These are
CAD entity references, not a solid-model or installed grasp calibration. The JSON
also says Dana named the gripper centre without a coordinate readout; retain the
distinction between a nominal sphere/cup centre and the actual task contact point.

The source's `caveat_clocking` now reports **Dana confirmed arm seating and says
to use the CAD geometry as is**. It explains that the dock-side hands use the older
pin-slot base, so Part 4's balls do not define their clocking; a future reprint
would need changed ball positions. This supersedes the earlier top-level README
warning that a 60-degree discrepancy still awaited confirmation. Keep this as
relayed setup evidence, not calibrated repeatability, verified joint semantics,
or permission for motion. No independent 60-degree correction is applied.

For a future pose explicitly estimated in this CAD frame, use
`p_quest_grip = t_quest_arm_mount_cad + R_quest_arm_mount_cad @ p_arm_mount_cad_grip`.
If the tracked template uses a different frame H, first establish
`T_H_arm_mount_cad` and use `T_quest_H @ T_H_arm_mount_cad @ p_arm_mount_cad_grip`.
The offset is neither a fixed vector in Quest nor automatically relative to the
WebXR wrist. A directly selected CAD-to-joint correspondence model could estimate
the CAD-frame pose; an empirical bridge template needs its separately established
relation. Neither path is implemented or fitted by this review. Shared template,
joint-semantic and tracking errors remain; low residuals would not calibrate them.

The reference retains unavailable uncertainty, null covariance and no motion
acceptance. It does not auto-fill the session's unresolved hand-frame grip offset.
The supplied README relays a priority for a demo sequence by Thursday December 10;
that is a planning target, not a wearer session, arm lease or visit date. Fresh
same-reference hand fiducial observations and reviewed correspondence/configuration
remain the next data dependency; supervised motion still needs current setup,
workspace, stop procedure and the concrete first move reviewed with Dana.
