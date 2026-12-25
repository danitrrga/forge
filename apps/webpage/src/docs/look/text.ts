// The text of a page with the parts of the library. Markdown needs nothing extra; these are the rules by which its blocks become boxes:
// - `sh`, `bash`: a command. `powershell`: the same with PowerShell's sign. One directly after the other: tabs for the two systems.
// - `chat`, or `text` whose first line begins with a slash command (`/skills`): a line for the agent's chat.
// - any other `text`: output, and one box with the command it follows. A tree of files and a question with letters have no name.
// - every other language: a file. A paragraph that is only one path in code, directly before a block, is its title.
// - a paragraph that is bold from beginning to end, directly before a command: the warning on that command.
import { headingLink, outputBox, plainBox, systemsBox, typedBox, withBreaks, type Kind, type Typed } from '../../components/blocks';

const LONG_TABLE = 20;

interface Block {
  language: string;
  code: string;
}

const isChat = ({ language, code }: Block) => language === 'chat' || (language === 'text' && /^\/[a-z][\w-]*(:[\w-]+)?(\s|$)/.test(code));
const isPrinted = (block?: Block) => block?.language === 'text' && !isChat(block) && !isDrawn(block);
/** A tree of files, or a question whose answers have letters. */
const isDrawn = ({ code }: Block) => /[├└]/.test(code) || /^[\w.~@/-]+\/\s*\n/.test(code) || (code.match(/^\s*[A-Da-d][.):]\s/gm)?.length ?? 0) > 1;
const kindOf = (block: Block): Kind => isChat(block) ? 'chat' : /^(sh|bash|shell|zsh)$/.test(block.language) ? 'shell' : /^(powershell|ps1)$/.test(block.language) ? 'powershell' : 'file';

function boxes(run: string, warning?: string, path?: string) {
  const blocks = [...run.matchAll(/<pre><code(?: class="language-([^"]*)")?>(.*?)<\/code><\/pre>/gs)].map(([, language = 'text', code = '']): Block => ({ language, code }));
  const out: string[] = [];
  if (warning && !path && blocks[0] && (isPrinted(blocks[0]) || isDrawn(blocks[0]))) out.push(`<p><strong>${warning}</strong></p>`);
  for (let k = 0; k < blocks.length; k++) {
    const block = blocks[k];
    if (!block) break;
    const title = k ? undefined : path;
    if (block.language === 'text' && !isChat(block) && !title) {
      out.push(isDrawn(block) ? plainBox(block.code) : outputBox(block.code));
      continue;
    }
    const kind = kindOf(block);
    const typed: Typed = { kind, code: block.code, language: block.language, path: title, warning: k ? undefined : warning };
    const next = blocks[k + 1];
    if (kind === 'shell' && next && kindOf(next) === 'powershell') {
      out.push(systemsBox({ linux: typed, windows: { ...typed, kind: 'powershell', code: next.code, language: next.language } }));
      k++;
    } else if (kind !== 'file' && next && isPrinted(next)) {
      out.push(typedBox({ ...typed, output: next.code }));
      k++;
    } else out.push(typedBox(typed));
  }
  return out.join('\n');
}

/**
 * On a phone each row becomes a small record: its name, then the other cells with the name of their column. A table whose first
 * head is empty compares its columns, so it stays a table and scrolls. The roles are written out, since `display` takes them away.
 */
function table(html: string) {
  const [head = '', body = ''] = html.split('</thead>');
  const heads = [...head.matchAll(/<th(?: [^>]*)?>(.*?)<\/th>/gs)].map(([, text = '']) => text);
  const across = !heads[0]?.trim();
  const rows = body.split('<tr>').slice(1).map((row) => [...row.matchAll(/<td([^>]*)>(.*?)<\/td>/gs)].map(([, more = '', text = ''], k) => {
    if (!k) return `<th scope="row" role="rowheader"${more}>${text}</th>`;
    const name = heads.length > 2 && !across ? ` data-head="${(heads[k] ?? '').replace(/<[^>]+>/g, '')}"` : '';
    return `<td role="cell"${more}${name}>${name ? `<div>${text}</div>` : text}</td>`; // one element beside the name of its column
  }).join(''));
  const look = ['table', across && 'across', rows.length > LONG_TABLE && 'long'].filter(Boolean).join(' ');
  return `<div class="${look}" data-wide role="group" aria-label="Table" style="--columns:${heads.length}"><table class="m" role="table"><thead role="rowgroup"><tr role="row">${
    heads.map((text) => text.trim() ? `<th scope="col" role="columnheader">${text}</th>` : '<td role="cell"></td>').join('')
  }</tr></thead><tbody role="rowgroup">${rows.map((row) => `<tr role="row">${row}</tr>`).join('')}</tbody></table></div>`;
}

/** Words in code: a short one breaks only between words (never after the dashes of `--apply`), a long path after a slash. */
const words = (html: string) => html.replace(/<code>([^<]*)<\/code>/g, (all, text: string) => text.length > 24 ? `<code class="long">${withBreaks(text)}</code>` : text.includes(' ') ? `<code>${text.split(' ').map((word) => `<span>${word}</span>`).join(' ')}</code>` : all);

export const dress = (html: string) => html
  .replace(/(?:<p><strong>((?:(?!<\/strong>|<\/p>).)*)<\/strong><\/p>\s*)?(?:<p><code>([^<]*)<\/code><\/p>\s*)?((?:<pre>.*?<\/pre>\s*)+)/gs,
    (_, warning: string | undefined, path: string | undefined, run: string) => `${boxes(run, warning, path)}\n`)
  .replace(/<table>.*?<\/table>/gs, table)
  .split(/(<pre[ >].*?<\/pre>)/s).map((part, k) => k % 2 ? part : words(part)).join('')
  .replace(/<ol start="(\d+)">/g, (_, first: string) => `<ol start="${first}" style="counter-reset:s ${Number(first) - 1}">`)
  .replace(/<h([23]) id="([^"]*)">(.*?)<\/h\1>/gs, (_, level: string, id: string, text: string) => `<h${level} id="${id}"${/^<code[^>]*>(?:(?!<\/code>).)*<\/code>$/s.test(text) ? ' class="entry"' : ''}>${text}${headingLink(id)}</h${level}>`);
