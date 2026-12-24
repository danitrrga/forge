/// <reference path="./virtual.d.ts" />
import { existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import type { AstroIntegration } from 'astro';

/** Adds /docs to a site. The site says what it is in src/site.ts, and may bring pictures in src/pictures.ts. */
export const docs: AstroIntegration = {
  name: 'docs',
  hooks: {
    'astro:config:setup': ({ config, injectRoute, updateConfig }) => {
      const own = (file: string) => fileURLToPath(new URL(file, config.srcDir));
      const pictures = existsSync(own('pictures.ts')) ? own('pictures.ts') : fileURLToPath(new URL('./pictures.ts', import.meta.url));
      updateConfig({ vite: { resolve: { alias: { 'virtual:site': own('site.ts'), 'virtual:pictures': pictures } } } });
      const add = (pattern: string, file: string) => injectRoute({ pattern, entrypoint: new URL(`./routes/${file}`, import.meta.url) });
      add('/docs', 'index.astro');
      add('/docs/[page]', 'page.astro');
      add('/docs/[page].md', 'markdown.ts');
      add('/docs/search.json', 'search.ts');
      add('/404', '404.astro');
      add('/sitemap.xml', 'sitemap.ts');
      add('/robots.txt', 'robots.ts');
    },
  },
};
