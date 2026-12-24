import { controls } from './controls';
import { playConversation } from './conversation';
import { all, one } from './dom';
import { background, prepared, ready, type Box, type Look, type Picture, type Prepared } from './plasma';
import { corePicture, footPicture } from './pictures';
import { smallPlasma } from './small-plasma';
import { wires } from './wires';

/** Where an element is inside its area. */
function boxIn(area: Element, element: Element, grow = 0): Box {
  const a = area.getBoundingClientRect();
  const e = element.getBoundingClientRect();
  return [e.left - a.left - grow, e.top - a.top - grow, e.width + 2 * grow, e.height + 2 * grow];
}

/** Shared with src/components/LetIn.astro: the letters are here, and this script is at work. */
const page = window as Window & { letters?: Promise<void>; drawing?: boolean };
page.drawing = true;
const root = document.documentElement;
const stage = one('.stage');
const hero = one('.hero');
const finale = one('.finale');

/** The large drawings, from top to bottom. */
interface Drawing {
  canvas: Prepared | undefined;
  read?: () => Look;
  picture?: () => Picture;
}
// How the parts pass into each other.
const look = { seed: 11, zoom: 1.75, angle: 0.16, y: 0.05, gain: 1 };
const passage = (part: HTMLElement, name: string): Drawing => {
  const canvas = prepared(one<HTMLCanvasElement>(':scope > .pass', part), name);
  return { canvas, read: () => ({ quiet: boxIn(canvas?.canvas ?? part, one('.lead, .pairs', part)), ...look }) };
};
const drawings: Drawing[] = [
  {
    canvas: prepared(one<HTMLCanvasElement>('.plasma', hero), 'hero'),
    read: () => ({
      quiet: boxIn(hero, one('.top', hero)),
      window: boxIn(hero, one('.app', hero)),
      seed: 5, zoom: 2.4, angle: -0.2, y: -0.2, gain: innerWidth < 1020 ? 0.55 : 1,
    }),
  },
  passage(one('#tools'), 'tools'),
  { canvas: prepared(one<HTMLCanvasElement>('.orb'), 'core'), picture: corePicture },
  passage(one('#start'), 'start'),
  { canvas: prepared(one<HTMLCanvasElement>('.field'), 'finale'), read: () => ({ quiet: boxIn(finale, one('.calm')), window: boxIn(finale, one('.foot-top')), ...look }) },
  { canvas: prepared(one<HTMLCanvasElement>('.big-name canvas'), 'name'), picture: footPicture },
];
const draw = ({ canvas, read, picture }: Drawing) => canvas && background(canvas, read, picture?.());

// These change what is laid out, so they come before it.
controls();
// ?part=end or ?part=top shows only that part.
root.dataset.part = new URLSearchParams(location.search).get('part') ?? '';

// The first picture is the finished first screen: everything in it is drawn while the page is still unseen, then it is shown at once.
const waiting = new Map(drawings.map((drawing) => [drawing, drawing.canvas ? ready(drawing.canvas) : Promise.resolve(false)]));
const pictures = Promise.all(all<HTMLImageElement>('.bar img, .hero img').map((image) => image.decode().catch(() => {})));
await page.letters;
if (root.classList.contains('first')) {
  // with everything in the cache there was no time yet for the dark colour of the page
  if (!document.hidden && !performance.getEntriesByName('first-paint').length) await new Promise((go) => requestAnimationFrame(() => setTimeout(go)));
} else if (document.readyState !== 'complete') {
  // a place further down: the browser goes there until the page is loaded
  await new Promise((go) => addEventListener('load', go, { once: true }));
}
// the layout, while the graphics card may still be busy
root.classList.replace('wait', 'hold');
dispatchEvent(new Event('resize')); // now that there may be a scroll bar, --fit is a little smaller
if (hero.getBoundingClientRect().bottom < innerHeight) root.classList.remove('first'); // a tall window shows more than the hero
const small = all<HTMLCanvasElement>('.blue canvas');
const smallSeen = small.filter((canvas) => canvas.checkVisibility({ opacityProperty: true }));
smallSeen.forEach(smallPlasma);
const inView = drawings.filter(({ canvas }) => {
  const box = canvas?.canvas.getBoundingClientRect();
  return box?.width && box.top < innerHeight && box.bottom > 0;
});
await pictures;
const drawable = await Promise.all(inView.map((drawing) => waiting.get(drawing)));
inView.filter((_, k) => drawable[k]).forEach(draw);
root.classList.remove('hold');

// Everything further down is drawn right after it, long before somebody scrolls there. But not before the first picture is
// really on the screen: the graphics card does one thing at a time.
if (!performance.getEntriesByName('first-contentful-paint').length) {
  await new Promise<void>((go) => {
    new PerformanceObserver((list) => list.getEntriesByName('first-contentful-paint').length && go()).observe({ type: 'paint', buffered: true });
    setTimeout(go, 1000);
  });
}
const rest = drawings.filter((drawing) => !inView.includes(drawing));
// the one that begins just under the first screen goes before all other work
const next = rest.find(({ canvas }) => canvas?.canvas.clientWidth);
if (next && (await waiting.get(next))) draw(next);
playConversation(stage);
root.classList.remove('first');
small.filter((canvas) => !smallSeen.includes(canvas)).forEach(smallPlasma);
all('.core-art').forEach(wires);
for (const drawing of rest.filter((other) => other !== next)) {
  void waiting.get(drawing)?.then(async (can) => {
    await new Promise((go) => setTimeout(go)); // one at a time, so the page can answer in between
    if (can) draw(drawing);
  });
}
