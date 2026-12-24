import { one } from './dom';
import type { Part } from './routes/search';

const MOST = 20;

const wordsOf = (asked: string) => asked.toLowerCase().split(/\s+/).map((word) => word.replace(/^['"`(]+|['"`),:;]+$/g, '')).filter(Boolean);

/** Finds these words where a word begins: "it" is not in "repository", "keep" is in "skills_keep". */
const pattern = (words: string[], flags = '') => new RegExp(`(?<![a-z0-9])(${words.map((word) => word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`, `i${flags}`);

/** The best parts of the docs for these words. If no part has all of them, as with a pasted error that holds somebody's own names, those with most of them. */
function find(parts: Part[], asked: string): { found: Part[]; all: boolean } {
  const words = wordsOf(asked);
  if (!words.length) return { found: [], all: true };
  const each = words.map((word) => pattern([word]));
  const pairs = words.slice(1).map((word, k) => `${words[k]} ${word}`);
  const scored = parts.map((part) => {
    const text = part.text.toLowerCase();
    let has = 0;
    let score = pairs.filter((pair) => text.includes(pair)).length * 4; // words that stand together, as in an error line
    for (const word of each) {
      const [heading, title, inText] = [word.test(part.heading), word.test(part.title), word.test(text)];
      if (heading || title || inText) has++;
      score += (heading ? 4 : 0) + (title ? (part.heading ? 1 : 8) : 0) + (inText ? 1 : 0);
    }
    return { part, has, score };
  });
  const best = (some: typeof scored) => some.sort((a, b) => b.score - a.score || b.has - a.has).map(({ part }) => part);
  const whole = scored.filter(({ has }) => has === words.length);
  if (whole.length || words.length < 3) return { found: best(whole), all: true };
  return { found: best(scored.filter(({ has }) => has * 2 > words.length)), all: false };
}

/** The words around the first find, with the found ones marked. */
function around(text: string, words: string[]) {
  if (!words.length) return [text.slice(0, 160)];
  const pair = words.slice(1).map((word, k) => text.toLowerCase().indexOf(`${words[k]} ${word}`)).find((at) => at >= 0);
  const at = pair ?? text.search(pattern(words));
  const start = at > 40 ? text.indexOf(' ', at - 40) + 1 : 0;
  const out: (string | Node)[] = start ? ['… '] : [];
  text.slice(start, start + 160).split(pattern(words, 'g')).forEach((part, k) => {
    out.push(k % 2 ? Object.assign(document.createElement('mark'), { textContent: part }) : part);
  });
  return out;
}

/** The dialog has an input, [role=status], [data-results], [data-close] and a template of one result: `a`, [data-title], [data-page], [data-words]. */
export function search(dialog: HTMLDialogElement, buttons: HTMLElement[]) {
  const input = one<HTMLInputElement>('input', dialog);
  const list = one('[data-results]', dialog);
  const said = one('[role=status]', dialog);
  const template = one<HTMLTemplateElement>('template', dialog);
  let parts: Part[] | undefined;

  const row = ({ href, title, heading, text }: Part, words: string[]) => {
    const item = document.importNode(template.content, true);
    one<HTMLAnchorElement>('a', item).href = href;
    one('[data-title]', item).textContent = heading || title;
    one('[data-page]', item).textContent = heading && title;
    one('[data-words]', item).replaceChildren(...around(text, words));
    return item;
  };

  const show = () => {
    const asked = input.value.trim();
    const { found, all } = !parts ? { found: [], all: true } : asked ? find(parts, asked) : { found: parts.filter(({ heading }) => !heading), all: true };
    list.replaceChildren(...found.slice(0, asked ? MOST : Infinity).map((part) => row(part, wordsOf(asked))));
    list.scrollTop = 0;
    said.textContent = !parts ? 'Loading'
      : !asked ? 'All pages'
      : !found.length ? `Nothing found for “${asked.length > 60 ? `${asked.slice(0, 60)}…` : asked}”. Try fewer or other words.`
      : !all ? 'No part has all of these words. These have most of them:'
      : found.length > MOST ? `The first ${MOST} of ${found.length} results` : `${found.length} result${found.length > 1 ? 's' : ''}`;
  };
  const open = async () => {
    dialog.showModal();
    input.select();
    show();
    if (parts) return;
    try {
      parts = await (await fetch('/docs/search.json')).json() as Part[];
      show();
    } catch {
      said.textContent = 'The search could not be loaded. Close it and try again.';
    }
  };

  for (const button of buttons) button.addEventListener('click', open);
  one('[data-close]', dialog).addEventListener('click', () => dialog.close());
  input.addEventListener('input', show);
  addEventListener('keydown', (event) => {
    const typing = event.target instanceof Element && event.target.closest('input, textarea, select, [contenteditable]');
    const slash = event.key === '/' && !event.ctrlKey && !event.metaKey && !event.altKey && !typing;
    const k = event.key.toLowerCase() === 'k' && (event.ctrlKey || event.metaKey) && !event.shiftKey && !event.altKey;
    if (!(slash || k) || dialog.open) return;
    event.preventDefault();
    void open();
  });
  dialog.addEventListener('click', (event) => {
    if (event.target === dialog || (event.target instanceof Element && event.target.closest('a'))) dialog.close();
  });
  dialog.addEventListener('keydown', (event) => {
    const links = [...list.querySelectorAll('a')];
    const at = links.indexOf(document.activeElement as HTMLAnchorElement);
    if (event.key === 'Enter' && event.target === input && !event.isComposing) links[0]?.click();
    if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
    event.preventDefault();
    const next = at + (event.key === 'ArrowDown' ? 1 : -1);
    if (next < 0) input.focus();
    else links[next]?.focus();
  });
}
