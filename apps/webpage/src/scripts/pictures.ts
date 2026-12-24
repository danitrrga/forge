// What is drawn in characters besides the background: the core, the ring of the closing and the big logo of the footer.
// Each one answers how much light every character has, from 0 to 1; src/scripts/plasma.ts draws it.
import type { Picture, Scene } from './plasma';
import { dustRing, type Pose } from './ring';

/** The logo as it hangs still, breathing a little, its dust running along it. */
const breathing = (t: number, amount: number): Pose => ({
  lean: amount * 0.5 * Math.sin(t * 0.27),
  turn: amount * Math.sin(t * 0.21),
  wheel: amount * 0.6 * Math.sin(t * 0.13),
  run: t * 0.05,
});

// ---------------------------------------------------------------- noise

/** A number from 0 to 1 that belongs to a place: always the same one. */
const chance = (x: number, y: number, z = 0) => {
  let n = Math.imul(x, 374761393) ^ Math.imul(y, 668265263) ^ Math.imul(z, 1274126177);
  n = Math.imul(n ^ (n >>> 13), 1103515245);
  return ((n ^ (n >>> 16)) >>> 0) / 4294967295;
};
const mix = (a: number, b: number, k: number) => a + (b - a) * k;
const ease = (k: number) => k * k * (3 - 2 * k);

/** Smooth noise in space, 0 to 1. */
function noise(x: number, y: number, z: number): number {
  const [ix, iy, iz] = [Math.floor(x), Math.floor(y), Math.floor(z)];
  const [u, v, w] = [ease(x - ix), ease(y - iy), ease(z - iz)];
  const row = (dy: number, dz: number) => mix(chance(ix, iy + dy, iz + dz), chance(ix + 1, iy + dy, iz + dz), u);
  return mix(mix(row(0, 0), row(1, 0), v), mix(row(0, 1), row(1, 1), v), w);
}
/** Three sizes of noise on top of each other. */
const cloud = (x: number, y: number, z: number) => 0.57 * noise(x, y, z) + 0.29 * noise(x * 2.1, y * 2.1, z * 2.1 + 7) + 0.14 * noise(x * 4.3, y * 4.3, z * 4.3 + 19);

// ---------------------------------------------------------------- the core: a star

/** Where the surface ends, as a part of the radius. */
const BODY = 0.67;
/** Loops of plasma that stand on the edge: where, how large, and when they breathe. */
const LOOPS = [
  { angle: -0.75, size: 0.15, pace: 0.31 },
  { angle: 1.05, size: 0.12, pace: 0.23 },
  { angle: 2.6, size: 0.17, pace: 0.19 },
  { angle: 4.1, size: 0.11, pace: 0.37 },
];

function surface(x: number, y: number, r: number, t: number): number {
  // the point of the ball that is here, and the ball turns
  const depth = Math.sqrt(Math.max(0, 1 - (r / BODY) ** 2));
  const [sx, sy] = [x / BODY, y / BODY];
  const [c, s] = [Math.cos(t * 0.09), Math.sin(t * 0.09)];
  const [px, pz] = [sx * c + depth * s, depth * c - sx * s];
  const swirl = cloud(px * 1.6 + 3, sy * 1.6, pz * 1.6 + t * 0.05);
  // fine bright veins, and a few pools of light where the plasma comes up
  const veins = 1 - Math.abs(2 * cloud(px * 3.4 + swirl * 2, sy * 3.4 - swirl * 1.6, pz * 3.4 + t * 0.1) - 1);
  const pool = ease(Math.min(1, Math.max(0, (cloud(px * 1.9 - 5, sy * 2.6 + 2, pz * 1.9 - t * 0.05) - 0.55) * 6)));
  // the rim: a thin string of light, in beads that travel along it
  const at = r / BODY;
  const beads = noise((sx / at) * 5 + 4, (sy / at) * 5, t * 0.3);
  const line = Math.exp(-(((at - 0.93) / 0.035) ** 2)) * (0.3 + 1.05 * beads);
  return 0.13 + 0.12 * swirl + 0.34 * veins ** 8 + pool * (0.38 + 0.4 * veins) + line + 0.12 * at ** 6;
}

function corona(x: number, y: number, r: number, t: number): number {
  const [cx, cy] = [x / r, y / r];
  const out = r - BODY;
  // flames that leave the surface, longer in some places
  const reach = noise(cx * 2.2 + 9, cy * 2.2, t * 0.12);
  const flame = cloud(cx * 6, cy * 6, out * 5 - t * 0.5);
  let light = Math.exp(-out * (17 - 13.5 * ease(reach))) * (0.12 + 0.95 * flame);
  for (const { angle, size, pace } of LOOPS) {
    const a = angle + t * 0.03;
    const away = Math.hypot(x - Math.cos(a) * BODY, y - Math.sin(a) * BODY);
    const radius = size * (0.8 + 0.25 * Math.sin(t * pace));
    light = Math.max(light, Math.exp(-(((away - radius) / 0.018) ** 2)) * (0.5 + 0.35 * Math.sin(t * pace * 1.7 + angle)));
  }
  return light;
}

export function corePicture(): Picture {
  return {
    cell: { w: 3, h: 4.8 },
    light: (light, { columns, cell, width, height }, t) => {
      const radius = width * 0.44;
      for (let k = 0; k < light.length; k++) {
        const x = (((k % columns) + 0.5) * cell.w - width / 2) / radius;
        const y = ((Math.floor(k / columns) + 0.5) * cell.h - height / 2) / radius;
        const r = Math.hypot(x, y);
        light[k] = r < BODY ? surface(x, y, r, t) : r < 1.12 ? corona(x, y, r, t) : 0;
      }
    },
  };
}

// ---------------------------------------------------------------- the foot of the page: the big logo. Pale; dots at the top, fuller characters further down, and page.css turns them into mist before the page cuts them

/** Of the letter size: the radius of the ring, and how close the letters are. GAP is in radii: where the name starts. */
const RING = 0.335;
const GAP = 2.84;
const TIGHT = 0.05;
/** The widest the logo gets, and the free space at its sides, in pixels. */
const WIDEST = 1344;

export function footPicture(): Picture {
  const ring = dustRing(60000);
  let mask: Float32Array = new Float32Array();
  // how wide the name is, for a letter size of 1
  const probe = document.createElement('canvas').getContext('2d');
  if (probe) probe.font = '500 100px Geist';
  const nameWidth = (probe?.measureText('Plasma').width ?? 330) / 100 - 6 * TIGHT;
  const logoWidth = RING * GAP + nameWidth + 0.02;
  const letter = (width: number) => Math.min(WIDEST, width - (width < 700 ? 40 : 96)) / logoWidth;
  let made = '';
  return {
    cell: innerWidth < 700 ? { w: 1.8, h: 2.35 } : { w: 4.5, h: 5.85 }, // a small logo needs small characters
    type: 1.27,
    pale: 1,
    light: (light, scene, t) => {
      const { columns, lines, cell, width } = scene;
      if (!columns || !lines) return;
      const size = letter(width);
      const left = (width - size * logoWidth) / 2;
      const radius = size * RING;
      const middle = size * 0.46;
      if (made !== `${columns} ${lines}`) {
        made = `${columns} ${lines}`;
        mask = nameMask(scene, size, left + radius * GAP, middle);
      }
      ring(light, { columns, lines, cell }, left + radius * 1.32, middle, radius, breathing(t, 0.12));
      for (let y = 0; y < lines; y++) {
        // dots at the top, full where the page cuts it: the mist there needs more light to look the same
        const full = mix(0.3, 1.15, ease(Math.min(1, Math.max(0, ((y * cell.h) / size - 0.08) / 0.5))));
        for (let x = 0; x < columns; x++) {
          const k = y * columns + x;
          const name = mask[k] ?? 0;
          light[k] = full * Math.min(0.66, light[k] ?? 0); // even light, no bright spots
          if (name > 0.02) light[k] = Math.max(light[k] ?? 0, full * name * (0.56 + 0.3 * (noise(x * cell.w * 0.011, y * cell.h * 0.02, t * 0.35) - 0.35)));
        }
      }
    },
  };
}

/** The name, as how much of each character it covers. */
function nameMask({ columns, lines, cell }: Scene, size: number, left: number, middle: number): Float32Array {
  const over = 3;
  const sheet = document.createElement('canvas');
  sheet.width = columns * over;
  sheet.height = lines * over;
  const g = sheet.getContext('2d', { willReadFrequently: true });
  const mask = new Float32Array(columns * lines);
  if (!g) return mask;
  g.scale(over / cell.w, over / cell.h);
  g.font = `500 ${size}px Geist`;
  g.letterSpacing = `${-TIGHT * size}px`;
  g.textBaseline = 'alphabetic';
  g.fillText('Plasma', left, middle + size * 0.35);
  const { data } = g.getImageData(0, 0, sheet.width, sheet.height);
  for (let y = 0; y < sheet.height; y++) {
    for (let x = 0; x < sheet.width; x++) {
      const k = Math.floor(y / over) * columns + Math.floor(x / over);
      mask[k] = (mask[k] ?? 0) + (data[(y * sheet.width + x) * 4 + 3] ?? 0) / 255 / over ** 2;
    }
  }
  return mask;
}
