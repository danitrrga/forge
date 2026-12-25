import type { APIRoute } from 'astro';
import { getPages, type Page } from '../pages';

export const getStaticPaths = async () => (await getPages()).map((page) => ({ params: { page: page.id }, props: page }));

export const GET: APIRoute<Page> = ({ props }) =>
  new Response(`# ${props.title}\n\n${props.description}\n\n${props.markdown}\n`, { headers: { 'Content-Type': 'text/markdown; charset=utf-8' } });
