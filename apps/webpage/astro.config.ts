import { copyFileSync, mkdirSync } from 'node:fs';
import { createRequire } from 'node:module';
import { defineConfig } from 'astro/config';
import type { AstroIntegration } from 'astro';
import { docs } from './src/docs/integration';
import { library } from './src/library/integration';
import plasma from './src/site';

// The marks of the three agents are pictures of their makers, so the repository does not carry them: a package does.
const marks: AstroIntegration = {
  name: 'agent-marks',
  hooks: {
    'astro:config:setup': ({ config }) => {
      const { resolve } = createRequire(import.meta.url);
      const to = new URL('agents/', config.publicDir);
      mkdirSync(to, { recursive: true });
      for (const [agent, file] of [['claude', 'claude-color'], ['codex', 'codex'], ['antigravity', 'antigravity-color']]) {
        copyFileSync(resolve(`@lobehub/icons-static-svg/icons/${file}.svg`), new URL(`${agent}.svg`, to));
      }
    },
  },
};

export default defineConfig({
  site: plasma.url,
  integrations: [docs, library, marks],
  markdown: { syntaxHighlight: false },
  devToolbar: { enabled: false }, // it floats over the design
});
