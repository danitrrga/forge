// Real pages for the parts that list pages.
import { getPages, site } from '../docs/pages';

const titles: Record<string, string> = { 'add-someone-elses-skill': 'Add someone else’s skill' };
const written = await getPages();
const nameOf = (id: string) => written.find((page) => page.id === id)?.title ?? titles[id] ?? (id[0] ?? '').toUpperCase() + id.slice(1).replaceAll('-', ' ');

export const pages = written;
/** The menu as it will be when every page is written. */
export const wholeMenu = site.menu.map(({ title, pages: ids }) => ({ title, items: ids.map((id) => ({ href: written.some((page) => page.id === id) ? `/docs/${id}/` : '#', title: nameOf(id), current: id === 'add-a-skill' })) }));
