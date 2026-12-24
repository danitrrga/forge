// The small plasma at the end of a blue row.
import { RAMP, loop, pen } from './dom';
import { LINES } from './plasma';

export function smallPlasma(canvas: HTMLCanvasElement) {
  const row = canvas.parentElement;
  if (!row) return;
  const width = Number(canvas.dataset.w);
  const columns = Math.floor(width / 5);
  let height = 0;
  let g: CanvasRenderingContext2D | null = null;

  loop(row, (t) => {
    // a row that is hidden at first gets its size when it is shown
    if (row.offsetHeight !== height) {
      height = row.offsetHeight;
      g = pen(canvas, width, height);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
    }
    if (!g || !height) return;
    const lines = Math.floor(height / 8);
    const top = (height - lines * 8) / 2 + 4;
    g.clearRect(0, 0, width, height);
    // the same fine lines as the large one, in white, because here there is no black to darken
    const shade = g.createLinearGradient(0, 0, width, 0);
    shade.addColorStop(0, 'rgb(255 255 255 / 0)');
    shade.addColorStop(0.7, 'rgb(255 255 255 / .08)');
    shade.addColorStop(1, 'rgb(255 255 255 / .05)');
    g.fillStyle = shade;
    g.globalAlpha = 1;
    for (let y = 0; y < height; y += LINES.every) g.fillRect(0, y, width, LINES.every / 2);
    g.font = '500 8px "Geist Mono"';
    g.fillStyle = '#fff';
    for (let y = 0; y < lines; y++) {
      for (let x = 0; x < columns; x++) {
        const u = x / columns;
        const wave = 0.5 + 0.5 * Math.sin(x * 0.13 + y * 0.17 + t * 0.9) * Math.sin(x * 0.061 - y * 0.11 - t * 0.5 + 1);
        const light = Math.min(0.99, Math.min(1, u * 1.6) ** 1.5 * Math.min(1, (1 - u) * 6 + 0.15) * (0.14 + 0.86 * wave));
        g.globalAlpha = 0.14 + 0.5 * light;
        g.fillText(RAMP.charAt(Math.floor(light * RAMP.length)), x * 5, y * 8 + top);
      }
    }
  });
}
