import { defineCollection } from 'astro:content';
import { glob } from 'astro/loaders';
import { z } from 'astro/zod';

/** The written pages of a site: the Markdown in src/content/docs/<folder>. */
export const docsCollection = (folder: string) => defineCollection({
  loader: glob({ base: `./src/content/docs/${folder}`, pattern: '*.md' }),
  schema: z.object({ title: z.string(), description: z.string() }).strict(),
});
