// What the docs do. It finds its elements by the names listed in README.md: the look is in ./look.
import './band';
import { all, one } from './dom';
import { search } from './search';
import { systems } from './systems';

declare global {
  interface Window {
    /** Set in the head of the page (look/Docs.astro): its own address, the heading a link asked for, and how far down the page was. */
    docs?: { page: string; place: string; y: number };
  }
}

const maybe = <E extends HTMLElement>(selector: string) => document.querySelector<E>(selector);

const dialog = maybe<HTMLDialogElement>('#docs-search');
if (dialog) search(dialog, all('[data-search]'));
systems(all('[data-systems]'));

// The copy buttons, and the links to headings.
const said = one('#docs-said');
const tell = (element: HTMLElement, words: string) => {
  element.dataset['copied'] = '';
  said.textContent = words;
  setTimeout(() => {
    delete element.dataset['copied'];
    said.textContent = '';
  }, 1400);
};
for (const box of all('[data-copy]')) {
  const code = one('code', box);
  one('button', box).addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText((code.textContent ?? '').trimEnd());
    } catch {
      getSelection()?.selectAllChildren(code); // no clipboard: leave it selected
      return;
    }
    tell(box, 'Copied');
  });
}
for (const link of all<HTMLAnchorElement>('[data-link]')) {
  link.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(new URL(`${window.docs?.page ?? ''}${link.hash}`, location.origin).href);
    } catch {
      return; // the address bar has it
    }
    tell(link, 'Link copied');
  });
}

// What scrolls sideways can be reached with the keyboard, and shows at which side it goes on.
const reach = (part: HTMLElement) => {
  const most = part.scrollWidth - part.clientWidth;
  if (most > 0) part.tabIndex = 0;
  else part.removeAttribute('tabindex');
  const more = [part.scrollLeft > 1 && 'start', part.scrollLeft < most - 1 && 'end'].filter(Boolean).join(' ');
  if (more) part.dataset['more'] = more;
  else delete part.dataset['more'];
};
const sized = new ResizeObserver((entries) => {
  for (const { target } of entries) if (target instanceof HTMLElement) reach(target);
});
for (const part of all('.code pre, [data-wide]')) {
  sized.observe(part);
  part.addEventListener('scroll', () => reach(part), { passive: true });
}

// A place on the page is reached without writing it into the address.
let asking = '';
const reachPlace = (id: string) => {
  const place = document.getElementById(id);
  if (!place) return;
  asking = id;
  place.scrollIntoView();
  if (!place.hasAttribute('tabindex')) place.tabIndex = -1;
  place.focus({ preventScroll: true });
};
if (window.docs) {
  document.addEventListener('click', (event) => {
    const link = event.target instanceof Element && event.target.closest<HTMLAnchorElement>('a[href^="#"]');
    if (!link || event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    link.closest('details')?.removeAttribute('open'); // the list over the text on a small screen
    reachPlace(decodeURIComponent(link.hash.slice(1)));
    mark();
  });
  const { place, y } = window.docs;
  if (y) scrollTo(0, y);
  else if (place) document.fonts.ready.then(() => reachPlace(decodeURIComponent(place)));
}

// On this page: the last heading above the line is the one in view. At the end of the page it is the one asked for, or the last.
const headings = all('[data-text] :is(h2, h3)[id]');
const links = all<HTMLAnchorElement>('[data-on-page] a');
const mark = () => {
  const line = parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) + 24; // a heading that a link leads to is above it
  const shown = headings.filter((heading) => heading.checkVisibility());
  const inView = (heading: Element) => heading.getBoundingClientRect().top < innerHeight;
  const atEnd = scrollY > 0 && scrollY + innerHeight >= document.documentElement.scrollHeight - 2;
  const asked = shown.find(({ id }) => id === asking);
  const now = atEnd
    ? asked && inView(asked) && asked.getBoundingClientRect().top > 0 ? asked : shown.at(-1)
    : shown.findLast((heading) => heading.getBoundingClientRect().top < line);
  for (const link of links) {
    const on = now !== undefined && decodeURIComponent(link.hash) === `#${now.id}`;
    if (on === link.hasAttribute('aria-current')) continue;
    if (!on) link.removeAttribute('aria-current');
    else {
      link.setAttribute('aria-current', 'true');
      follow(link);
    }
  }
};
/** Scrolls the list the link is in, never the page, until the link shows. */
const follow = (link: Element) => {
  if (!link.checkVisibility()) return;
  let list = link.parentElement;
  while (list && !(getComputedStyle(list).overflowY === 'auto' && list.scrollHeight > list.clientHeight)) list = list.parentElement;
  if (!list) return;
  const a = link.getBoundingClientRect();
  const b = list.getBoundingClientRect();
  if (a.top < b.top + 40 || a.bottom > b.bottom - 40) list.scrollTop += a.top - b.top - b.height / 2;
};
addEventListener('scroll', mark, { passive: true });
new ResizeObserver(mark).observe(document.body); // a font that comes late moves the headings
mark();

for (const list of all('[data-on-page]')) {
  const input = list.querySelector('input');
  input?.addEventListener('input', () => {
    const word = input.value.trim().toLowerCase();
    for (const row of all('li', list)) row.hidden = !(row.textContent ?? '').toLowerCase().includes(word);
  });
  input?.addEventListener('keydown', ({ key }) => {
    if (key === 'Enter') list.querySelector<HTMLAnchorElement>('li:not([hidden]) a')?.click();
  });
  list.closest('details')?.addEventListener('toggle', () => {
    const here = list.querySelector('[aria-current]');
    if (here) follow(here);
  });
}

const menu = maybe('#docs-menu');
const current = menu?.querySelector('[aria-current]');
if (current) follow(current);
menu?.addEventListener('focusout', ({ relatedTarget }) => {
  if (relatedTarget instanceof Node && !menu.contains(relatedTarget) && menu.matches(':popover-open')) menu.hidePopover();
});
