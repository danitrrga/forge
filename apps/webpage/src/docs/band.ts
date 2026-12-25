// The band of plasma at the end of the page. It is made when the reader comes near it: many never do. So the graphics card gets the
// formula only here, not in the head like on the front page (src/components/Early.astro).
const canvas = document.querySelector<HTMLCanvasElement>('.band');
if (canvas) {
  new IntersectionObserver(async ([entry], watch) => {
    if (!entry?.isIntersecting) return;
    watch.disconnect();
    const [{ FAR, RIBBON, background, ready }, { FRAGMENT, VERTEX }] = await Promise.all([import('../scripts/plasma'), import('../scripts/shader')]);
    const gl = canvas.getContext('webgl', { alpha: true, premultipliedAlpha: true, preserveDrawingBuffer: true });
    const program = gl?.createProgram();
    if (!gl || !program) return; // without WebGL the band stays black
    const head = `#define BETWEEN\n#define SCALE ${Math.min(2, Math.ceil(devicePixelRatio || 1))}.\n`;
    for (const [type, source] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, head + FRAGMENT]] as const) {
      const shader = gl.createShader(type);
      if (!shader) return;
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      gl.attachShader(program, shader);
    }
    gl.linkProgram(program);
    const band = { canvas, gl, program };
    const [drawn] = await Promise.all([ready(band), document.fonts.load('500 8px "Geist Mono"').catch(() => {})]);
    if (drawn) background(band, () => ({ quiet: FAR, ...RIBBON }));
  }, { rootMargin: '300px' }).observe(canvas);
}
