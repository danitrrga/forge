import { getCollection, type CollectionEntry } from 'astro:content';
import site from 'virtual:site';

export { site };

export interface Heading {
  depth: number;
  slug: string;
  text: string;
  /** The heading is one name in code: a command, a setting. */
  code?: boolean;
}

export interface Page {
  id: string;
  href: string;
  title: string;
  description: string;
  markdown: string;
  /** The address of the same page as Markdown. */
  markdownHref: string;
  html: string;
  /** Second and third level. */
  headings: Heading[];
}

export interface MenuGroup {
  title: string;
  items: { href: string; title: string; current: boolean }[];
}

const order = site.menu.flatMap((group) => group.pages);

const toPage = ({ id, data, body = '', rendered }: CollectionEntry<'docs'>): Page => {
  const html = rendered?.html ?? '';
  const inCode = new Set([...html.matchAll(/<h[23] id="([^"]*)"><code>[^<]*<\/code><\/h/g)].map(([, slug]) => slug));
  return {
  id,
  href: `/docs/${id}/`,
  ...data,
  markdown: body.trim().replace(/<!-- \/?picture.*?-->\n*/g, ''),
  markdownHref: `/docs/${id}.md`,
  html,
  headings: ((rendered?.metadata?.headings ?? []) as Heading[]).filter(({ depth }) => depth === 2 || depth === 3).map((heading) => ({ ...heading, code: inCode.has(heading.slug) })),
  };
};

/** The written pages of this site, in the order of the menu. */
export async function getPages(): Promise<Page[]> {
  const written = (await getCollection('docs')).map(toPage);
  return order.flatMap((id) => written.find((page) => page.id === id) ?? []);
}

/** The groups that have a page, for the page with this id. */
export async function getMenu(current: string): Promise<MenuGroup[]> {
  const pages = await getPages();
  return site.menu
    .map((group) => ({ title: group.title, items: pages.filter(({ id }) => group.pages.includes(id)).map(({ id, href, title }) => ({ href, title, current: id === current })) }))
    .filter(({ items }) => items.length);
}

/** Says what is missing or leads nowhere. Fails if a file is not in the menu, or with DOCS_COMPLETE=1. */
export async function checkPages() {
  const pages = await getPages();
  const written = new Set(pages.map(({ id }) => id));
  const extra = (await getCollection('docs')).filter(({ id }) => !order.includes(id));
  if (extra.length) throw new Error(`Not in the menu of ${site.name} (src/site.ts): ${extra.map(({ id }) => `${id}.md`).join(', ')}`);

  const open = order.filter((id) => !written.has(id)).map((id) => `${id}.md is not written`);
  for (const { id, html } of pages) {
    for (const [, href = ''] of html.matchAll(/<a [^>]*?href="([^"]*)"/g)) {
      const page = href.match(/^\/docs\/([^/#]+)\/(#.*)?$/)?.[1];
      if (!/^(https?:|mailto:|#|\/$)/.test(href) && !(page && written.has(page))) open.push(`${id}.md: ${href} leads to no page`);
    }
  }
  if (!open.length) return;
  const report = `The docs of ${site.name} are not complete:\n  ${open.join('\n  ')}`;
  if (import.meta.env['DOCS_COMPLETE'] === '1') throw new Error(report);
  console.warn(report);
}
