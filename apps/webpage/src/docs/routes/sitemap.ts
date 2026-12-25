import type { APIRoute } from 'astro';
import { getPages, site } from '../pages';

/** Every page with the address of its own, for the search engines. Only Plasma has a page in front of its docs. */
export const GET: APIRoute = async () => {
  const addresses = [...(site.front ? ['/'] : []), ...(await getPages()).map(({ href }) => href)];
  const lines = addresses.map((address) => `  <url><loc>${site.url}${address}</loc></url>`);
  return new Response(`<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${lines.join('\n')}\n</urlset>\n`, { headers: { 'Content-Type': 'application/xml; charset=utf-8' } });
};
