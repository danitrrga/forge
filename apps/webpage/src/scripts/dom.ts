export const all = <E extends Element = HTMLElement>(selector: string, root: ParentNode = document) => [...root.querySelectorAll<E>(selector)];

/** The element, or an error that names what is missing. */
export function one<E extends Element = HTMLElement>(selector: string, root: ParentNode = document): E {
  const found = root.querySelector<E>(selector);
  if (!found) throw new Error(`The page has no ${selector}`);
  return found;
}

/** Show the finished state and move nothing: the person asked for less motion, or the address has ?still. */
export const STILL = matchMedia('(prefers-reduced-motion:reduce)').matches || new URLSearchParams(location.search).has('still');

/** Characters from empty to full. */
export const RAMP = ' .·:-~=+<ic7xoa3e0$8%#&@';

export function onScreen(element: Element, change: (visible: boolean) => void, threshold = 0, rootMargin = '0px') {
  let visible = false;
  new IntersectionObserver((entries) => {
    const now = entries.at(-1)?.isIntersecting ?? false;
    if (now !== visible) change((visible = now));
  }, { threshold, rootMargin }).observe(element);
}

/** Calls draw(seconds) about 15 times a second, only while the element is on the screen or close to it: it moves already when it comes into view. */
export function loop(element: Element, draw: (seconds: number) => void) {
  if (STILL) return draw(3);
  let last = performance.now();
  let behind = 0; // while the page was busy the drawing stood still: it goes on from there and does not jump
  draw(3 + last / 1000);
  let visible = false;
  const frame = (now: number) => {
    if (!visible) return;
    if (now - last > 66) {
      if (last && now - last > 200) behind += now - last - 66;
      last = now;
      draw(3 + (now - behind) / 1000);
    }
    requestAnimationFrame(frame);
  };
  onScreen(element, (now) => {
    visible = now;
    if (performance.now() - last > 1500) last = 0; // it was away for longer: the clock went on without it
    if (now) requestAnimationFrame(frame);
  }, 0, '50% 0px');
}

/** A 2D canvas of width x height, drawn at twice its size. */
export function pen(canvas: HTMLCanvasElement, width: number, height: number): CanvasRenderingContext2D | null {
  canvas.width = width * 2;
  canvas.height = height * 2;
  const g = canvas.getContext('2d');
  g?.scale(2, 2);
  if (g) g.textBaseline = 'middle';
  return g;
}
