// Display-only controller visuals (Semai/Dana 2026-12-07): show each controller's grip axes and a stylus
// guide line, green while tracked, red at the last good pose when tracking is lost or emulated.
// Nothing here is recorded or sent; it only helps the wearer see tracking state.
import {transformPoint} from './point.mjs';

// Visual guide only: today's (needs_review) pivot fit, left grip -> tip, metres.
export const GUIDE_TIP_IN_GRIP_M = [-0.02422, -0.18803, -0.02494]; // pooled 3-sweep fit
const last = new Map();

function segs(p, q, axes, tip) {
  const o = p.position_m, v = [];
  const ax = [[.04, 0, 0], [0, .04, 0], [0, 0, .04]].map(a => transformPoint(p, a));
  for (const a of ax) v.push(...o, ...a);
  if (tip) v.push(...o, ...transformPoint(p, tip));
  return v;
}

export function controllerGeometry(frame, ref, tip = null) {
  const groups = [], now = performance.now();
  for (const s of frame.session.inputSources) {
    if (s.hand || !s.gripSpace) continue;
    const key = s.handedness;
    const raw = frame.getPose(s.gripSpace, ref);
    const guide = key === 'left' ? (tip ?? GUIDE_TIP_IN_GRIP_M) : null;
    if (raw && !raw.emulatedPosition) {
      const p = {position_m: [raw.transform.position.x, raw.transform.position.y, raw.transform.position.z],
        quaternion_xyzw: [raw.transform.orientation.x, raw.transform.orientation.y, raw.transform.orientation.z, raw.transform.orientation.w]};
      last.set(key, {p, at: now});
      groups.push({vertices: segs(p, null, true, guide), color: [.2, 1, .35, 1]});
    } else if (last.has(key)) {
      const {p} = last.get(key);
      groups.push({vertices: segs(p, null, true, guide), color: [1, .15, .15, 1]});
    }
  }
  return groups;
}

export function trackingWarning(frame) {
  const lost = [];
  for (const s of frame.session.inputSources) {
    if (s.hand || !s.gripSpace) continue;
    if (last.has(s.handedness) && performance.now() - last.get(s.handedness).at > 100) lost.push(s.handedness);
  }
  return lost.length ? `\nTRACKING LOST: ${lost.join(', ')} controller` : '';
}
