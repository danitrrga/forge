// The logo of Plasma as a solid thing: a strip bent into a ring with three half turns, made of dust.
// The same formula as the logo itself. Here it can turn, and its dust can run along it.

const TILT = 0.5;
const SPIN = 0.35;
const WIDTH = 0.33;

export interface Pose {
  /** Added to the angles of the logo, in radians: leaning back, turning sideways, turning like a wheel. */
  lean?: number;
  turn?: number;
  wheel?: number;
  /** How far the dust has run along the ring. */
  run?: number;
}

export interface Grid {
  columns: number;
  lines: number;
  /** Width and height of one cell, in pixels. */
  cell: { w: number; h: number };
}

/** Returns a function that fills a grid with the light of the ring, 0 to 1 in each cell. `radius` is in pixels. */
export function dustRing(grains: number) {
  // Dust, the same on every visit: random numbers from a fixed seed. Each grain keeps its place on the strip, so nothing flickers.
  let seed = 7;
  const random = () => {
    seed = (seed * 48271) % 2147483647;
    return seed / 2147483647;
  };
  // For each grain: cos and sin of its place along the ring and of 1.5 times it, its place across, its light.
  const grain = new Float32Array(grains * 6);
  for (let k = 0; k < grains; k++) {
    const p = random() * Math.PI * 2;
    const u = random() * 2 - 1;
    const light = 0.42 + 1.5 * Math.exp((Math.abs(u) - 1) * 9); // both edges of the strip shine
    grain.set([Math.cos(p), Math.sin(p), Math.cos(1.5 * p), Math.sin(1.5 * p), WIDTH * u, light], k * 6);
  }

  return (light: Float32Array, grid: Grid, x: number, y: number, radius: number, pose: Pose = {}) => {
    const { columns, lines, cell } = grid;
    const [ca, sa] = [Math.cos(TILT + (pose.lean ?? 0)), Math.sin(TILT + (pose.lean ?? 0))];
    const [cb, sb] = [Math.cos(pose.turn ?? 0), Math.sin(pose.turn ?? 0)];
    const [cc, sc] = [Math.cos(SPIN + (pose.wheel ?? 0)), Math.sin(SPIN + (pose.wheel ?? 0))];
    // The dust runs by turning those angles a little: no cos or sin for each grain, which is what made it slow.
    const run = pose.run ?? 0;
    const [c1, s1] = [Math.cos(run), Math.sin(run)];
    const [c2, s2] = [Math.cos(1.5 * run), Math.sin(1.5 * run)];
    // A small ring needs less dust: about fourteen grains for each character it covers.
    const area = (radius * radius * 4.2) / (cell.w * cell.h);
    const used = Math.min(grains, Math.ceil(area * 14));
    light.fill(0);
    for (let k = 0; k < used; k++) {
      const at0 = k * 6;
      const gc = grain[at0]!;
      const gs = grain[at0 + 1]!;
      const hc = grain[at0 + 2]!;
      const hs = grain[at0 + 3]!;
      const s = grain[at0 + 4]!;
      const shine = grain[at0 + 5]!;
      const cosP = gc * c1 - gs * s1;
      const sinP = gs * c1 + gc * s1;
      const cosH = hc * c2 - hs * s2;
      const sinH = hs * c2 + hc * s2;
      const r = 1 + s * cosH + 0.05 * (2 * cosH * cosH - 1);
      const px = r * cosP;
      const py = r * sinP;
      const pz = s * sinH + 0.14 * sinH * cosH;
      // in the order of the logo: like a wheel, sideways, back
      const x1 = px * cc - py * sc;
      const y1 = px * sc + py * cc;
      const x2 = x1 * cb + pz * sb;
      const z1 = pz * cb - x1 * sb;
      const y2 = y1 * ca - z1 * sa;
      const z2 = y1 * sa + z1 * ca;
      const near = 5 / (5 - z2);
      const u = (x + x2 * radius * near) / cell.w - 0.5;
      const v = (y - y2 * radius * near) / cell.h - 0.5;
      const iu = Math.floor(u);
      const iv = Math.floor(v);
      if (iu < 0 || iv < 0 || iu >= columns - 1 || iv >= lines - 1) continue;
      const fu = u - iu;
      const fv = v - iv;
      const w = shine * near;
      const at = iv * columns + iu;
      light[at] = (light[at] ?? 0) + w * (1 - fu) * (1 - fv);
      light[at + 1] = (light[at + 1] ?? 0) + w * fu * (1 - fv);
      light[at + columns] = (light[at + columns] ?? 0) + w * (1 - fu) * fv;
      light[at + columns + 1] = (light[at + columns + 1] ?? 0) + w * fu * fv;
    }
    // The same exposure at any size: how many grains an average cell of the ring gets.
    const exposure = area / used;
    for (let k = 0; k < light.length; k++) light[k] = 1 - Math.exp(-(light[k] ?? 0) * exposure * 0.62);
  };
}
