// The rules of README.md a script can judge: values come from src/tokens.css, imports stay inside the suite's list, and
// each component has a demo, a source header, its slot and its tone, size and variant as attributes. It reads classes as text, so a
// class built from pieces at run time escapes it.
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { basename, dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const src = join(root, "src");
const tokens = readFileSync(join(src, "tokens.css"), "utf8");

/** The steps src/tokens.css declares for a scale: `text` gives 3xs, 2xs, xs… */
const steps = (scale) => new Set([...tokens.matchAll(new RegExp(`^\\s*--${scale}-([a-z0-9]+(?:-[a-z0-9]+)*):`, "gm"))].map((match) => match[1]));
const TEXT = steps("text");
const LINE = steps("line");
const LEADING = steps("leading");
const TRACKING = steps("tracking");
const RADIUS = steps("radius");
const SHADOW = steps("shadow");
const INSET_SHADOW = steps("inset-shadow");
const EASE = steps("ease");
const ANIMATE = steps("animate");
const BLUR = steps("blur");

const PALETTE = "slate|gray|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose";
const LENGTH = /(?<![\w.#-])-?(?:\d*\.)?\d*[1-9]\d*(?:\.\d+)?(?:px|rem|em)\b/;
const TIME = /(?<![\w.])(?:\d*\.)?\d*[1-9]\d*m?s\b/;
const COLOR_FUNCTION = /\b(?:rgba?|hsla?|hwb|oklch|oklab|lch|lab|color|color-mix)\(/;
const HEX = /#(?:[0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{3,4})\b/i;
const SIZE_STEP = /^(?:\d*xs|sm|md|base|lg|\d*xl)$/;

/** `dark:hover:bg-primary/8!` without its variants, sign and importance. A colon inside brackets belongs to the value. */
function utility(token) {
  let depth = 0;
  let start = 0;
  for (let i = 0; i < token.length; i++) {
    if (token[i] === "[" || token[i] === "(") depth++;
    else if (token[i] === "]" || token[i] === ")") depth--;
    else if (token[i] === ":" && depth <= 0) start = i + 1;
  }
  return token.slice(start).replace(/^[!-]+/, "").replace(/!$/, "");
}

/** What a class breaks, or null. */
function classRule(token) {
  const name = utility(token);
  const value = /\[(.*)\]/.exec(name)?.[1] ?? "";
  const variants = token.slice(0, token.lastIndexOf(name));
  const masked = /^mask-|^\[mask/.test(name);

  if (new RegExp(`(?:^|-)(?:${PALETTE})-\\d{2,3}(?:/|$)`).test(name) || new RegExp(`--color-(?:${PALETTE}|black|white)\\b`).test(name)) return "colour";
  if (/^(?:bg|text|border(?:-[xytrblse])?|divide|outline|ring|ring-offset|fill|stroke|from|via|to|shadow|inset-shadow|inset-ring|drop-shadow|caret|accent|decoration|placeholder)-(?:black|white)(?:\/|$)/.test(name)) return "colour";
  if (value && !masked && (HEX.test(value) || COLOR_FUNCTION.test(value) || /(?:^|[_,(])(?:black|white)(?:$|[_,)])/.test(value))) return "colour";

  const text = /^text-(.+?)(?:\/.*)?$/.exec(name)?.[1];
  if (text && (/^\[(?:length:)?[\d.]/.test(text) || (SIZE_STEP.test(text) && !TEXT.has(text)))) return "text size";
  if (/^\[font-size:/.test(name)) return "text size";

  // A size brings its own line; `leading-text` is for running text, and `leading-(--line-3xl)` borrows another size's.
  const line = /^leading-(.+)$/.exec(name)?.[1];
  if (line && !LEADING.has(line) && !LINE.has(/^\(--line-(.+)\)$/.exec(line)?.[1])) return "line height";
  if (TEXT.has(text) && name.includes("/")) return "line height";

  const radius = /^rounded(?:-(?:[trblse]|[tb][lr]|[se][se]))?(?:-(.+))?$/.exec(name);
  if (radius && radius[1] !== "none" && !(radius[1]?.startsWith("[") || radius[1]?.startsWith("(") ? !LENGTH.test(radius[1]) : RADIUS.has(radius[1]))) return "radius";

  const tracking = /^tracking-(.+)$/.exec(name)?.[1];
  if (tracking && !TRACKING.has(tracking)) return "letter spacing";

  // A number here is out of a theme's reach. 100 switches the effect off.
  if (/(?<!\bnot-(?:[a-z]+-)?)\bdisabled\b/.test(variants) && /^opacity-(?!100$)[\d[]/.test(name)) return "disabled opacity";
  if (/(?:^|:|\b(?:group|peer)-)active\b/.test(variants) && /^scale-(?:[xyz]-)?(?!100$)[\d[]/.test(name)) return "press scale";

  const shadow = /^(inset-|drop-|text-)?shadow(?:-(.+?))?(?:\/\d+)?$/.exec(name);
  if (shadow) {
    const [, kind, step] = shadow;
    const declared = kind === "inset-" ? INSET_SHADOW : SHADOW;
    if ((!step && !kind) || step?.startsWith("[") || (step && (SIZE_STEP.test(step) || step === "inner") && !declared.has(step))) return "shadow";
  }
  if (/^(?:backdrop-)?blur(?:-(?!none$)(.+))?$/.test(name) && !BLUR.has(/blur-(.+)$/.exec(name)?.[1])) return "shadow";

  if (/^(?:border|divide|outline|ring|inset-ring|ring-offset)(?:-[xytrblse])?-(?:[1-9]\d*|\[(?:length:)?[\d.].*\])$/.test(name)) return "border width";

  if (/^(?:duration|delay)-(?:[1-9]|\[)/.test(name)) return "motion";
  const ease = /^ease-(.+)$/.exec(name)?.[1];
  if (ease && ease !== "linear" && !EASE.has(ease)) return "motion";
  const animate = /^animate-(.+)$/.exec(name)?.[1];
  if (animate && animate !== "none" && !ANIMATE.has(animate)) return "motion";
  if (/^\[(?:transition|animation)/.test(name) && TIME.test(name)) return "motion";

  if (/^[a-z][a-z-]*-px$/.test(name) || LENGTH.test(value)) return "spacing";
  // A breakpoint or a selector written by hand: `max-[350px]:hidden`.
  if (/^[a-z@-]*\[[^\]]*\]:/.test(token) && LENGTH.test(token.slice(0, token.indexOf("]:")))) return "spacing";
  return null;
}

/** What a line of code breaks outside its classes: inline styles, SVG attributes and motion's options. */
const LINE_RULES = [
  ["colour", /\b(?:color|fill|stroke|stopColor|background|backgroundColor|borderColor)\s*[=:]\s*\{?["'`](?!none|currentColor|transparent|inherit|var\(|url\(|--)[a-z#][^"'`]*["'`]/i],
  // A run of digits alone is more often an issue number (#862) than a colour.
  ["colour", /["'`\s](?!#\d{3,5}\b)#(?:[0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{3,4})(?=["'`\s;,])/i],
  ["text size", /\bfontSize\s*[=:]\s*\{?\s*["'`]?[\d.]*[1-9]/],
  ["line height", /\blineHeight\s*[=:]\s*\{?\s*["'`]?[\d.]*[1-9]/],
  ["radius", /\bborderRadius\s*[=:]\s*\{?\s*["'`]?[\d.]*[1-9]/],
  ["shadow", /\bboxShadow\s*:\s*["'`](?!none|var\()/],
  ["border width", /\bborder(?:Top|Right|Bottom|Left)?Width\s*:\s*["'`]?[\d.]*[1-9]/],
  ["spacing", /\b(?:padding|margin|gap|rowGap|columnGap)(?:Top|Right|Bottom|Left|Inline|Block)?\s*:\s*["'`]?-?[\d.]*[1-9]/],
  ["motion", /\b(?:duration|delay|stiffness|damping|bounce|mass)\s*:\s*[\d_.]*[1-9]/],
  ["motion", /\bease\s*:\s*(?:\[|["'`](?!linear))/],
  ["motion", /\btype\s*:\s*["'`]spring["'`]/],
  ["motion", /\bcubic-bezier\(/],
];

const LINE_LENGTH = /["'`(\s:](-?(?:\d*\.)?\d*[1-9]\d*(?:px|rem))(?=["'`)\s,;])/;

const IMPORTS = [
  /^react(?:-dom)?(?:\/|$)/,
  /^@base-ui\/react(?:\/|$)/,
  /^motion(?:\/|$)/,
  /^lucide-react$/,
  /^class-variance-authority$/,
  /^cn(?:\/|$)/,
  /^@fontsource-variable\/geist(?:-mono)?(?:\/|$)/,
  /^@\//,
  /^\.{1,2}\//,
];
const IMPORT = /\b(?:from|import)\s*\(?\s*["']([^"']+)["']/g;

/** Comments go, their line breaks stay, so a finding keeps its line. */
const withoutComments = (code) => code.replace(/\/\*[\s\S]*?\*\//g, (comment) => comment.replace(/[^\n]/g, " ")).replace(/(^|[\s;{}(,])\/\/.*$/gm, "$1");

/** Every finding in one file: `[line, rule, text]`. `file` is relative to src/, with forward slashes. */
function judge(file, code) {
  const found = [];
  // The one file that turns the tokens into springs and curves.
  const ownsMotion = file === "lib/motion.ts";
  withoutComments(code)
    .split("\n")
    .forEach((line, index) => {
      const add = (rule, text) => found.push([index + 1, rule, text]);
      for (const [, name] of line.matchAll(IMPORT)) {
        const allowed = IMPORTS.some((pattern) => pattern.test(name)) || (name === "vitest" && /\.test\.tsx?$/.test(file));
        if (!allowed) add("import outside the suite", name);
      }
      if (/^\s*(?:import|export)\b[^"'`]*\bfrom\s*["'][^"']+["'];?\s*$/.test(line)) return;
      const classes = new Set();
      // Quotes inside brackets belong to a selector: [&_svg:not([class*='size-'])]:size-4.
      for (const token of line.match(/(?:\[[^\s"`]*\]|[^\s"'`,;{}<>=])+/g) ?? []) {
        const rule = classRule(token);
        if (rule) {
          classes.add(token);
          add(rule, token);
        }
      }
      for (const [rule, pattern] of LINE_RULES) {
        const match = pattern.exec(line)?.[0].trim();
        if (match && !(ownsMotion && rule === "motion")) add(rule, match);
      }
      const length = LINE_LENGTH.exec(line)?.[1];
      if (length && ![...classes].some((token) => token.includes(length))) add("spacing", length);
    });
  return found;
}

/** A component file is `ui/x.tsx` or `pieces/x.tsx`; one whose name starts with `_` is internal to another and needs no demo. */
const isComponent = (file) => /^(?:ui|pieces)\/.*\.tsx$/.test(file) && !/\.(?:demo|test)\.tsx$/.test(file);

/** `BoardCard` is `board-card`. */
const slotName = (component) => component.replace(/(?<=[a-z0-9])(?=[A-Z])/g, "-").toLowerCase();

/**
 * Every exported component of a file whose root lacks its slot. The root's slot is the one in the props object of `useRender`,
 * or else the first one written, since a root's attributes come before its children. A second `return` is not looked at.
 */
function unslotted(code) {
  const bare = withoutComments(code);
  const components = [...bare.matchAll(/^export (?:default )?function ([A-Z]\w*)/gm)];
  if (components.length === 0) return [[1, "no slot", "it exports no component"]];
  return components.flatMap(({ 1: name, index }) => {
    const body = bare.slice(index).split(/^\}\s*$/m, 1)[0];
    // A field's root is the box of ui/_control.ts, and the slot with the bare name is the control inside it.
    const slot = slotName(name) + (body.includes("controlBox(") ? "-control" : "");
    const found = (/["']data-slot["']:\s*["']([^"']+)/.exec(body) ?? /\sdata-slot=["']([^"']+)/.exec(body))?.[1];
    return found === slot ? [] : [[bare.slice(0, index).split("\n").length, "no slot", `the root of ${name} needs data-slot="${slot}", the first one found is ${found ?? "missing"}`]];
  });
}

/** The attributes that stand together with the root's slot, in JSX or in the props object of `useRender`. */
const JSX_DATA = /(?:\s+data-[\w-]+=(?:"[^"]*"|\{[^{}]*\}))+/g;
const OBJECT_DATA = /(?:\s+"data-[\w-]+":[^,\n]+,?)+/g;

/** Every exported component that takes `tone`, `size` or `variant` and whose root does not show it under the same name. */
function unmarked(code) {
  const bare = withoutComments(code);
  return [...bare.matchAll(/^export (?:default )?function ([A-Z]\w*)(?:<[^(]*>)?\(\{([\s\S]*?)\}:/gm)].flatMap(({ 0: head, 1: name, 2: props, index }) => {
    const body = bare.slice(index + head.length).split(/^\}\s*$/m, 1)[0];
    const root = [OBJECT_DATA, JSX_DATA].flatMap((pattern) => body.match(pattern) ?? []).find((attributes) => attributes.includes("data-slot")) ?? "";
    return ["tone", "size", "variant"]
      .filter((prop) => new RegExp(`(?:^|,)\\s*${prop}\\b`).test(props) && !new RegExp(`data-${prop}(?:=\\{|": )${prop}\\b`).test(root))
      .map((prop) => [bare.slice(0, index).split("\n").length, "no attribute", `${name} takes ${prop}, so its root needs data-${prop}={${prop}} beside its data-slot`]);
  });
}

function judgeComponent(file, code, hasDemo) {
  const found = [...(basename(file).startsWith("_") ? [] : unslotted(code)), ...unmarked(code)];
  if (!/^(?:\/\/|\/\*).*?(?:copied-from:|referent:)\s*\S/.test(code)) found.push([1, "no source header", "the first line says copied-from: or referent:"]);
  if (!basename(file).startsWith("_") && !hasDemo) found.push([1, "no demo", file.replace(/\.tsx$/, ".demo.tsx")]);
  return found;
}

/* The check proves itself first: each planted line must be refused by its rule, and each good line must pass. */
const PLANTED = [
  ["colour", 'className="bg-[#0057ff]"'],
  ["colour", 'className="dark:text-blue-500/50"'],
  ["colour", 'className="hover:bg-white"'],
  ["colour", 'className="bg-[oklch(0.6_0.2_250)]"'],
  ["colour", 'className="shadow-[0_1px_--theme(--color-black/4%)]"'],
  ["colour", '<path fill="#fff" />'],
  ["colour", 'style={{ color: "red" }}'],
  ["text size", 'className="text-[11px]"'],
  ["text size", 'className="sm:text-5xl"'],
  ["text size", "style={{ fontSize: 12 }}"],
  ["radius", 'className="rounded-[.25rem]"'],
  ["radius", 'className="rounded-4xl"'],
  ["radius", 'className="rounded-pills"'],
  ["radius", 'className="rounded-t-[calc(var(--radius-xl)-1px)]"'],
  ["radius", 'className="rounded-full"'],
  ["radius", 'className="before:rounded-t-full"'],
  ["colour", 'export const fade = "from-[#000]";'],
  ["line height", 'className="leading-[1.15]"'],
  ["line height", 'className="sm:leading-snug"'],
  ["line height", 'className="leading-4"'],
  ["line height", 'className="leading-(--line-huge)"'],
  ["line height", 'className="text-sm/6"'],
  ["line height", "style={{ lineHeight: 1.2 }}"],
  ["letter spacing", 'className="sm:tracking-tight"'],
  ["letter spacing", 'className="tracking-[-0.01em]"'],
  ["disabled opacity", 'className="disabled:opacity-64"'],
  ["disabled opacity", 'className="has-disabled:opacity-[.5]"'],
  ["disabled opacity", 'className="group-data-disabled/row:opacity-50!"'],
  ["press scale", 'className="active:scale-[0.98]"'],
  ["press scale", 'className="group-active/card:scale-95"'],
  ["shadow", 'className="shadow-md/5"'],
  ["shadow", 'className="shadow-[0_1px_2px_var(--shade)]"'],
  ["spacing", 'className="[&>svg]:p-[7px]"'],
  ["spacing", 'className="w-[calc(100%-2rem)]"'],
  ["spacing", 'className="gap-px"'],
  ["spacing", 'className="max-[350px]:hidden"'],
  ["spacing", 'style={{ width: "350px" }}'],
  ["border width", 'className="border-2"'],
  ["border width", 'className="focus-visible:ring-[3px]"'],
  ["border width", 'className="ring-offset-1"'],
  ["motion", 'className="duration-200"'],
  ["motion", 'className="ease-[cubic-bezier(0,0,1,1)]"'],
  ["motion", 'className="animate-bounce"'],
  ["motion", "transition={{ duration: 0.15 }}"],
  ["motion", 'const move = { type: "spring" };'],
  ["motion", "useSpring(value, { stiffness: 120 })"],
  ["motion", 'transition={{ ease: "easeOut" }}'],
  ["import outside the suite", 'import clsx from "clsx";'],
  ["import outside the suite", 'import { test } from "vitest";'],
];
const GOOD = [
  'className="bg-primary/8 text-2xs rounded-3xs shadow-raised inset-shadow-shine p-2.5 border border-input ring ring-hairline duration-fast ease-out"',
  'className="w-[65%] max-w-[32ch] grid-cols-[1fr_auto] h-[5lh] p-0 border-0 duration-0 shadow-none rounded-none"',
  'className="hover:opacity-90 not-disabled:opacity-90 motion-reduce:active:scale-100"',
  'className="rounded-[calc(var(--radius-lg)-var(--border-width))] px-[calc(--spacing(3)-var(--border-width))]"',
  "className=\"[&_svg:not([class*='size-'])]:size-4.5 data-[size=sm]:h-6 bg-current/12 text-transparent\"",
  'className="[mask-image:linear-gradient(transparent,black_20%,black_80%,transparent)]"',
  'className="rounded-pill before:rounded-circle tracking-title font-semibold hover:bg-fill-hover bg-fill-selected/60 active:bg-current/(--tint-pressed) active:scale-(--press-scale) disabled:opacity-(--opacity-disabled)"',
  '<circle fill="currentColor" stroke="none" r={3} strokeWidth={1.5} />',
  'transition={{ duration: duration("fast"), ease: ease("out") }}',
  '<Row age="27s" pr="#862" title="Upgrade to 16.4" />',
  'import { cn } from "@/lib/utils";',
  'export { type Tone, TONE } from "@/lib/tones";',
  'className="text-xs leading-text text-primary/40"',
  'className="leading-(--line-3xl)"',
  "// marshal has text-[13px] here",
];

const UNSLOTTED = [
  'export function Planted() {\n  return <div><b data-slot="planted-label" /></div>;\n}',
  'export function Planted() {\n  return <div data-slot="other" />;\n}',
  'export function Planted() {\n  return <i data-slot="planted" />;\n}\nexport function PlantedRow() {\n  return <i />;\n}',
  'export function Planted() {\n  return <span className={controlBox("flex")}><input data-slot="planted" /></span>;\n}',
];
const SLOTTED = [
  'export function Planted({\n  label,\n}: Props) {\n  return <Provider><div data-slot="planted"><b data-slot="planted-label" /></div></Provider>;\n}',
  'export function Planted() {\n  const defaultProps = { children: <b data-slot="planted-label" />, "data-slot": "planted" };\n  return useRender({ props: defaultProps });\n}',
  'export function Planted() {\n  return <span className={controlBox("flex")} data-slot="planted-control"><input data-slot="planted" /></span>;\n}',
];
const UNMARKED = [
  'export function Planted({ tone = "neutral" }: Props) {\n  return <div data-slot="planted" />;\n}',
  'export function Planted({ size }: Props) {\n  return <div data-size="sm" data-slot="planted" />;\n}',
  'export function Planted({ label, tone }: Props) {\n  return (\n    <div\n      data-slot="planted"\n    >\n      <Icon data-slot="planted-icon" data-tone={tone} />\n    </div>\n  );\n}',
  'export function Planted({\n  variant = "default",\n  ...props\n}: Props) {\n  const defaultProps = {\n    "data-slot": "planted",\n    "data-state": variant,\n  };\n  return useRender({ props: defaultProps });\n}',
];
const MARKED = [
  'export function Planted<T extends string>({ size = "default", tone = "neutral" }: Props<T>) {\n  return (\n    <div\n      data-size={size}\n      data-slot="planted"\n      data-tone={tone}\n    />\n  );\n}',
  'export function Planted({\n  variant = "default",\n  tone = variant === "default" ? "primary" : "neutral",\n}: Props) {\n  const defaultProps = {\n    "data-slot": "planted",\n    "data-tone": tone,\n    "data-variant": variant,\n  };\n  return useRender({ props: defaultProps });\n}',
  'export function Planted({ label }: Props) {\n  return <div data-slot="planted"><Badge size="sm" tone="info" /></div>;\n}',
];

function selfCheck() {
  const broken = [];
  for (const [rule, line] of PLANTED) if (!judge("ui/planted.tsx", line).some(([, found]) => found === rule)) broken.push(`let through (${rule}): ${line}`);
  for (const line of GOOD) for (const [, rule, text] of judge("ui/planted.tsx", line)) broken.push(`refused a good line (${rule}: ${text}): ${line}`);
  if (judgeComponent("ui/planted.tsx", "export {};", false).length !== 3) broken.push("let through a component with no header, no demo or no slot");
  if (judgeComponent("ui/_planted.tsx", "// referent: x", false).length !== 0) broken.push("refused an internal file with a header");
  for (const body of UNSLOTTED) if (judgeComponent("ui/planted.tsx", `// referent: x\n${body}`, true).length !== 1) broken.push(`let through a root with no slot: ${body}`);
  for (const body of SLOTTED) if (judgeComponent("ui/planted.tsx", `// referent: x\n${body}`, true).length !== 0) broken.push(`refused a root with its slot: ${body}`);
  for (const body of UNMARKED) if (!judgeComponent("ui/planted.tsx", `// referent: x\n${body}`, true).some(([, rule]) => rule === "no attribute")) broken.push(`let through a root with no tone, size or variant: ${body}`);
  for (const body of MARKED) if (judgeComponent("ui/planted.tsx", `// referent: x\n${body}`, true).length !== 0) broken.push(`refused a root with its attributes: ${body}`);
  return broken;
}

const broken = selfCheck();
if (broken.length > 0) {
  console.error(`suite check: its own rules fail\n${broken.map((line) => `  ${line}`).join("\n")}`);
  process.exit(1);
}

const files = readdirSync(src, { recursive: true, withFileTypes: true })
  .filter((entry) => entry.isFile() && /\.tsx?$/.test(entry.name))
  .map((entry) => relative(src, join(entry.parentPath, entry.name)).replaceAll("\\", "/"))
  .sort();
const components = files.filter(isComponent);
if (files.length === 0 || components.length === 0) {
  console.error(`suite check: read ${files.length} files and ${components.length} components, so it checked nothing`);
  process.exit(1);
}

let count = 0;
for (const file of files) {
  const code = readFileSync(join(src, file), "utf8");
  const found = judge(file, code);
  if (isComponent(file)) found.push(...judgeComponent(file, code, existsSync(join(src, file.replace(/\.tsx$/, ".demo.tsx")))));
  for (const [line, rule, text] of found) console.error(`src/${file}:${line}: ${rule}: ${text}`);
  count += found.length;
}
console.log(`suite check: ${files.length} files read, ${components.length} components, ${PLANTED.length} planted lines refused, ${count} findings`);
process.exit(count > 0 ? 1 : 0);
