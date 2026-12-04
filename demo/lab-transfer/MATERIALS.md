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

## Next input and implementation

Dana's new `FROM-DANA-20261203-c.md` supplies the next acquisition: four screw divots
in a rectangle centred on the nest/platform, plus optional plane points. Build the
little named-point capture program next. Exact spacing, ordered point orientation,
vertical relation to the nest/platform and the new stylus calibration remain inputs.
Coarse right-index points may support a provisional visual. The current hand labels
are adequate for this demo. Test local arm inversion on task data when needed;
that issue does not block acquisition. No arm, Pi, Vantage or headset action occurred.
