import type { APIRoute } from 'astro';
import { getPages } from '../pages';

/** One part of a page: from a heading to the next. The first one has no heading. */
export interface Part {
  href: string;
  title: string;
  heading: string;
  text: string;
}

const signs: Record<string, string> = { lt: '<', gt: '>', amp: '&', quot: '"', '#39': "'", '#x27': "'" };
const plain = (html: string) => html
  .replace(/<[^>]+>/g, (tag) => /^<\/?(a|code|em|strong)\b/.test(tag) ? '' : ' ')
  .replace(/&([#\w]+);/g, (all, name: string) => signs[name] ?? all)
  .replace(/\s+/g, ' ').trim();

export const GET: APIRoute = async () => Response.json((await getPages()).flatMap(({ title, href, html, headings }): Part[] =>
  html.split(/(?=<h[23][ >])/).map((part) => {
    const [, slug, inside = ''] = part.match(/^<h[23][^>]*? id="([^"]*)"[^>]*>(.*?)<\/h[23]>/s) ?? [];
    const heading = headings.find((one) => one.slug === slug);
    return { title, href: slug ? `${href}#${slug}` : href, heading: heading?.text ?? plain(inside), text: plain(part.replace(/^<h[23].*?<\/h[23]>/s, '')) };
  })));
