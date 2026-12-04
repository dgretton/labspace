# December 3 material review

Checkpoint 094. Independently viewed all twelve photos and the Onshape screenshot,
read all 20 STL meshes and the 19 STEP files' entity/unit data. Sources are preserved
under `nestbox-lab/from-windflower-20261203/`; derived inventory and mesh views are
in `nestbox-lab/20261118/lab-materials-094/`. This is nominal geometry and visual
identification, not a new measurement, fit or verified physical assembly.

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
  The 19-point JSON's corresponding entry has Z = 133.142 mm. Both are retained;
  neither is adopted as a calibrated joint centre. Do not silently fix the JSON.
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

[nominal-geometry-20261203.json](nominal-geometry-20261203.json) records the six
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
joint points retain their 5 mm index-tip discrepancy and are not a tracked template.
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
