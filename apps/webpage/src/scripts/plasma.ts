// The background: a ribbon of plasma, drawn in characters by one shader. Blue in the body, white only where the ribbon folds.
// The fine lines of an old screen lie over it, always.
import { RAMP, loop } from './dom';

export type Box = [x: number, y: number, width: number, height: number];

export interface Look {
  /** Nothing is drawn here, so the words can be read. */
  quiet: Box;
  /** A window in front: the plasma is brighter around it. */
  window?: Box;
  seed: number;
  zoom: number;
  angle: number;
  y: number;
  gain: number;
}

/** The ribbon that ends a page and joins its parts. */
export const RIBBON = { seed: 11, zoom: 1.75, angle: 0.16, y: 0.05, gain: 1 } as const;
/** Nothing to keep clear of. */
export const FAR: Box = [-9e3, 0, 1, 1];

/** The size of a canvas, in characters and in pixels. */
export interface Scene {
  columns: number;
  lines: number;
  cell: { w: number; h: number };
  width: number;
  height: number;
}

/** A picture in place of the ribbon: it writes the light of each character, 0 to 1. */
export interface Picture {
  /** The size of one character; the background's own when left out. */
  cell?: { w: number; h: number };
  /** The letter size of the characters, in line heights. Above 1 the lines sit close, without dark stripes between them. */
  type?: number;
  /** How pale it is: 0 is the blue of the plasma, 1 almost white. */
  pale?: number;
  light: (light: Float32Array, scene: Scene, seconds: number) => void;
}

/** A canvas of which the graphics card is already preparing the formula. */
export interface Prepared {
  canvas: HTMLCanvasElement;
  gl: WebGLRenderingContext;
  program: WebGLProgram;
  /** Where its settings go; `ready` finds them, because each question to the graphics card costs time. */
  places?: Map<string, WebGLUniformLocation | null>;
}

const CELL = { w: 5, h: 8 };
const SCALE = Math.min(2, Math.ceil(devicePixelRatio || 1));
/** The lines of an old screen: fine, close together and still, a little darker than what is under them. No two are exactly alike. */
export const LINES = { every: 4, amount: 0.2 };

/** For a picture, which has a look of its own. */
const plain = (): Look => ({ quiet: FAR, seed: 0, zoom: 1, angle: 0, y: 0, gain: 1 });

/** Every character of the ramp in one row, to be read by the shader. */
function characters(cell: { w: number; h: number }, type = 0.98): HTMLCanvasElement {
  const sheet = document.createElement('canvas');
  sheet.width = RAMP.length * cell.w * SCALE * 2;
  sheet.height = cell.h * SCALE * 2;
  const g = sheet.getContext('2d');
  if (g) {
    g.scale(SCALE * 2, SCALE * 2);
    g.fillStyle = '#fff';
    g.font = `500 ${cell.h * type}px "Geist Mono"`;
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    [...RAMP].forEach((c, k) => g.fillText(c, (k + 0.5) * cell.w, cell.h * 0.54));
  }
  return sheet;
}

/** Puts the canvas that src/components/Early.astro has prepared in the place of the one in the page. */
export function prepared(canvas: HTMLCanvasElement, name: string): Prepared | undefined {
  const early = (window as Window & { drawings?: Record<string, Prepared> }).drawings?.[name];
  if (!early) return;
  early.canvas.className = canvas.className;
  early.canvas.ariaHidden = canvas.ariaHidden;
  canvas.replaceWith(early.canvas);
  return early;
}

/** Waits until the graphics card is ready; to ask for the result too early would stop the whole page. False when it cannot draw this. */
export async function ready(drawing: Prepared): Promise<boolean> {
  const { gl, program } = drawing;
  const parallel = gl.getExtension('KHR_parallel_shader_compile');
  while (parallel && !gl.isContextLost() && !gl.getProgramParameter(program, parallel.COMPLETION_STATUS_KHR)) await new Promise((go) => setTimeout(go, 4));
  if (gl.getProgramParameter(program, gl.LINK_STATUS)) {
    drawing.places = new Map([...'RCTNZGSQKLVADBW'].map((name) => [name, gl.getUniformLocation(program, name)]));
    return true;
  }
  console.error((gl.getAttachedShaders(program) ?? []).map((shader) => gl.getShaderInfoLog(shader)).join('') || 'The plasma shader does not compile'); // one drawing less, and the page goes on
  return false;
}

/** Draws at once, and goes on from there. `read` gives the look again after each change of size. */
export function background({ canvas, gl, program, places }: Prepared, read: () => Look = plain, picture?: Picture) {
  const cell = picture?.cell ?? CELL;
  let light = new Float32Array();
  let bytes = new Uint8Array();
  gl.useProgram(program);
  const at = (name: string) => places?.get(name) ?? null;

  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0);
  gl.bindAttribLocation(program, 0, 'a');
  gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
  gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, characters(cell, picture?.type));
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  gl.uniform2f(at('C'), cell.w, cell.h);
  gl.uniform1f(at('N'), RAMP.length);
  gl.uniform2f(at('V'), LINES.every, LINES.amount);

  gl.uniform1i(at('A'), 0);
  gl.uniform1i(at('D'), 1);
  if (picture) {
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  }

  const time = at('T');
  let now = 0;
  const draw = (seconds: number) => {
    now = seconds;
    if (picture) {
      const [width, height] = [canvas.clientWidth, canvas.clientHeight];
      const columns = Math.ceil(width / cell.w);
      const lines = Math.ceil(height / cell.h);
      if (light.length !== columns * lines) {
        light = new Float32Array(columns * lines);
        bytes = new Uint8Array(columns * lines);
      }
      picture.light(light, { columns, lines, cell, width, height }, seconds);
      for (let k = 0; k < bytes.length; k++) bytes[k] = 255 * Math.min(1, Math.max(0, light[k] ?? 0));
      gl.uniform2f(at('B'), columns, lines);
      gl.uniform1f(at('W'), picture.pale ?? 0);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.LUMINANCE, columns, lines, 0, gl.LUMINANCE, gl.UNSIGNED_BYTE, bytes);
    }
    gl.uniform1f(time, seconds + 5);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  };

  let drawn = '';
  const fit = () => {
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    const look = read();
    const key = JSON.stringify([width, height, look]);
    if (!width || key === drawn) return;
    drawn = key;
    canvas.width = width * SCALE;
    canvas.height = height * SCALE;
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.uniform2f(at('R'), canvas.width, canvas.height);
    gl.uniform1f(at('Z'), look.zoom);
    gl.uniform1f(at('G'), look.gain);
    gl.uniform2f(at('L'), look.angle, look.y);
    gl.uniform1f(at('S'), look.seed);
    gl.uniform4f(at('Q'), ...look.quiet);
    gl.uniform4f(at('K'), ...(look.window ?? FAR));
    if (now) draw(now); // a new size shows the same moment
  };
  fit();
  new ResizeObserver(fit).observe(canvas);
  loop(canvas, draw);
}
