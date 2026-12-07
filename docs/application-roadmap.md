# Labspace application roadmap

Updated 2026-12-07 from Dana's application direction. Implementation is authorized
now. Build from working journeys and demo feedback. A5/A6/N5 review gates, prior
"user validation before implementation", separate-authorization requirements and
missing-declaration tables are superseded as prerequisites to building. The
explorations do not amend actual service contracts or authorize physical motion.

## Product intent

Labspace makes the movement and meaning of laboratory data understandable. People
register useful resources and streams, describe geometry and properties, choose
who may use data, configure connections and associations, and stop sharing again.
Registration does not assert ownership of the physical instrument or require a
complete inventory of the laboratory. A resource can be useful before its physical
instance, geometry, location or upstream system is fully known.

The application must eventually install and feel like maintained software to a
colleague who does not live in a terminal. At every consequential step, make clear:
what is happening, which data and resources it concerns, who can receive it, what
is known or uncertain, and what the user can do next. Dana's prospective Paris /
Pasteur visit in the next few months motivates this outcome; no date or platform
support promise has been fixed.

Lab-specific 3D and VR content belongs here: apparatus models, the lab layout,
geometry editing, passthrough overlays and method hints such as plate outlines and
placement arrows. Nestbox remains a separate, independently inspectable tool.

## Responsibility boundary

| Layer | Owns | Boundary |
|---|---|---|
| Labspace | Instrument and lab meaning; resource descriptions, attachment and placement decisions; lab scenes; method context and lab-specific VR | Uses authorized data and alignment APIs. Does not reimplement alignment, quietly mint grants, or infer instrument control authority from data access. |
| Nestbox | Generic nodes, channels, domains, frames, aligners, estimates and uncertainty; consistent flows and inspectable connection/processing state | Exposes supported operations and diagnostics without needing an instrument ontology. Its GUI remains independently useful. |
| Configured substrate | Identity/enrollment, sharing decisions, grants and custody under the applicable contracts | Remains the authority behind sharing surfaces, including in a standalone installation. Changing provider must not change the meaning of consent. |

The Labspace sharing workflow supplies understandable lab context to authoritative
operations. A second permission database in the frontend would create conflicting
answers. The standalone service must enforce the same participation rights even
when an optional provider is absent. Provider-specific vocabulary and mappings
belong in the companion boundary documents, not application or Nestbox contracts.

Experimental methods should be navigable from Labspace, but whether Labspace owns
execution is unresolved. Start from compatibility with an existing LIMS or custom
automation stack. A useful initial integration can supply spatial context, data
connections and guidance while another system remains the execution authority.
Do not commit to replacing those systems, or to a general workflow engine.

## Current build

The [arm loop view](../demo/arm-view/README.md) is the first application slice:
one WebXR page streams left-hand joints with receipts, fits nominal arm/dock CAD,
shows a live grip and named measured targets, and compares observed motion with the
selected target. It is a viewer and recorder; armloop retains command ownership.
The code README describes operation, formats, tests and present limits.

Claude deploys locally on windflower and checks the page with Dana. Improve the
working journeys from concrete results. Thursday December 10 is the demo target;
it is not a standing wearer session or hardware authorization.

## Product reference and working practice

Keep [the journeys](application-journeys.md) as the product reference, alongside
Product intent and Responsibility boundary above. Success means useful working
journeys, not passing a sequence of paper gates. Broader description, sharing,
geometry and independent Nestbox inspection work can grow from concrete uses.

Answer design questions in a short README section beside the code or in comments.
No new design paper by default. No heartbeat requires a paper, fixture, test,
commit or notification when no actionable input or build work remains. Do not
repeat completed experiments to demonstrate activity.

The [archive index](archive/README.md) retains explorations 116–127 and the previous
roadmap. Their gates, deferrals and missing-declaration tables are historical,
non-binding explorations. Earlier application papers are context, not mandatory
implementation stages. Current contracts still govern operations that use them;
the raw demo viewer does not acquire a service grant, solver or motion capability.

## Existing material

- [Journeys](application-journeys.md)
- [Arm loop view: run, records and checks](../demo/arm-view/README.md)
- [Lab-transfer plan](../demo/lab-transfer/PLAN.md), [capture](../demo/lab-transfer/CAPTURE.md)
  and [same-session bridge](../demo/lab-transfer/BRIDGE.md)
- [Materials and nominal geometry](../demo/lab-transfer/MATERIALS.md)
- Nestbox's own conventions, glossary, substrate, public research interfaces and
  independent application roadmap remain in its repository.
