// The boxes of the running text as HTML. The components (Code.astro) and the text from Markdown (docs/look/text.ts) both use them.
// Every `code` here is HTML already; `escape` makes it from plain text.
import { icons, type IconName } from '../icons';

export const escape = (text: string) => text.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;');

export const icon = (name: IconName, look = '') =>
  `<svg class="i${look && ` ${look}`}" viewBox="0 0 16 16" aria-hidden="true" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[name]}" /></svg>`;

/** What somebody types or keeps: a command, a line for the agent, a file. */
export type Kind = 'shell' | 'powershell' | 'chat' | 'file';

export interface Typed {
  kind: Kind;
  code: string;
  /** The name of the language in the Markdown. */
  language?: string;
  /** The path of the file, shown above it. */
  path?: string | undefined;
  /** What the command prints, or the agent answers. */
  output?: string | undefined;
  /** What the command destroys, in one sentence. */
  warning?: string | undefined;
}

const names: Record<Kind, { name: string; copy: string; sign?: string }> = {
  shell: { name: 'Command', copy: 'Copy the command', sign: '$' },
  powershell: { name: 'PowerShell command', copy: 'Copy the PowerShell command', sign: 'PS&gt;' },
  chat: { name: 'Line for the agent', copy: 'Copy the line' },
  file: { name: 'File', copy: 'Copy the text of the file' },
};

const line = (text: string, look = '') => `<span class="l${look}">${text}\n</span>`;

/** Each line knows where it ends, so a long one can wrap and still be told from the next. A state word gets its colour, a cut is dim, a wide gap closes on a phone. */
const lines = (code: string) => code.replace(/\n+$/, '').split('\n').map((text) =>
  /^\s*\[\.\.\.\]$/.test(text) ? line(text, ' cut') : line(text
    .replace(/^(\s*)(PASS|WARN|FAIL|SKIP)\b/, (_, space: string, word: string) => `${space}<b data-state="${word.toLowerCase()}">${word}</b>`)
    .replace(/^! /, '<b data-state="fail">!</b> ')
    .replace(/(?<=\S) {3,}(?=\S)/, '<span class="gap">$&</span>'))).join('');

const printed = (code: string, name = 'Output') => `<div class="out" role="group" aria-label="${name}"><p aria-hidden="true">${name}</p><pre><code class="language-text">${lines(code)}</code></pre></div>`;

function typed({ kind, code, language = kind, path, output, warning }: Typed) {
  const { copy, sign } = names[kind];
  const prose = language === 'markdown' || path?.endsWith('.md'); // sentences: they wrap, code scrolls
  const head = kind === 'chat' ? 'In the agent’s chat' : path && `<span class="path">${withBreaks(path)}</span>`;
  return [
    warning && `<p class="care">${icon('warn')}<span>${warning}</span></p>`,
    `<div class="type${head ? ' titled' : ''}" data-copy>`,
    head && `<div class="head">${head}</div>`,
    sign && `<span class="sign" aria-hidden="true">${sign}</span>`,
    `<pre${prose ? ' class="prose"' : ''}><code class="language-${language}">${prose ? code.replace(/\n+$/, '').split('\n').map((text) => line(text)).join('') : code}</code></pre>`,
    `<button type="button" aria-label="${path ? `Copy ${path}` : copy}">${icon('copy')}${icon('ok', 'done')}</button></div>`,
    output !== undefined && printed(output, kind === 'chat' ? 'Answer' : 'Output'),
  ].filter(Boolean).join('');
}

export const typedBox = (box: Typed) => `<div class="code" role="group" aria-label="${box.path ? `File ${box.path}` : names[box.kind].name}">${typed(box)}</div>`;

/** What a program printed, without the command: an error to compare with one's own. */
export const outputBox = (code: string) => `<div class="code">${printed(code)}</div>`;

/** Neither typed nor printed: a tree of files, a question with its answers. */
export const plainBox = (code: string) => `<div class="code plain"><pre><code class="language-text">${code}</code></pre></div>`;

export type System = 'linux' | 'windows';
const systems: Record<System, string> = { linux: 'Linux', windows: 'Windows 11' };

/** The same command for both systems. Without scripts both show, each with its name. */
export const systemsBox = (boxes: Record<System, Typed>) => {
  const all = Object.keys(systems) as System[];
  return [
    '<div class="code" data-systems role="group" aria-label="Command for your system"><div class="tabs-line" role="tablist" aria-label="Your system">',
    ...all.map((id, k) => `<button type="button" role="tab" value="${id}" aria-selected="${!k}"${k ? ' tabindex="-1"' : ''}>${systems[id]}</button>`),
    '</div>',
    ...all.map((id, k) => `<div role="tabpanel" aria-label="${systems[id]}" data-system="${id}"${k ? '' : ' data-chosen'}><p class="alone">${systems[id]}</p>${typed(boxes[id])}</div>`),
    '</div>',
  ].join('');
};

/** A long path may break after a slash, not in the middle of a name. */
export const withBreaks = (path: string) => path.replace(/(?<=[^~./\\])[/\\](?=[^/\\])/g, '$&<wbr>');

/** The link to a heading; its click also copies the address. */
export const headingLink = (id: string) => `<a class="here" href="#${id}" data-link aria-label="Link to this heading">${icon('link')}${icon('ok', 'done')}</a>`;

