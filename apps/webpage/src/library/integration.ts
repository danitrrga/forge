import type { AstroIntegration } from 'astro';

/** /library shows every part of the design system. Only `pnpm dev` has it: a build never writes it. */
export const library: AstroIntegration = {
  name: 'library',
  hooks: {
    'astro:config:setup': ({ injectRoute, command }) => {
      if (command !== 'dev') return;
      injectRoute({ pattern: '/library', entrypoint: new URL('./index.astro', import.meta.url), prerender: true });
      injectRoute({ pattern: '/library/[part]', entrypoint: new URL('./part.astro', import.meta.url), prerender: true });
    },
  },
};
