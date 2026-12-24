// The wires of the core: they light up through it, one after another.
import { STILL, all, onScreen } from './dom';

export function wires(art: HTMLElement) {
  const incoming = all<SVGElement>('[data-in]', art);
  const outgoing = all<SVGElement>('[data-out]', art);
  const light = (k: number) => incoming.forEach((wire) => wire.classList.toggle('hot', Number(wire.dataset.in) === k));
  if (STILL) {
    light(0);
    outgoing.forEach((wire) => wire.classList.add('hot'));
    return;
  }
  let k = 0;
  let timers: number[] = [];
  const step = () => {
    timers = [window.setTimeout(step, 3000)];
    light(k);
    k = (k + 1) % 6;
    for (const wire of outgoing) {
      wire.classList.remove('hot');
      timers.push(window.setTimeout(() => wire.classList.add('hot'), 520 + Number(wire.dataset.out) * 70));
    }
  };
  onScreen(art, (visible) => {
    timers.forEach(clearTimeout);
    if (visible) step();
  }, 0.3);
}
