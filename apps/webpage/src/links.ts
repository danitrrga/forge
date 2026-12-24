const repo = 'https://github.com/danitrrga/plasma';

export const links = {
  repo,
  docs: '/docs/',
  guide: `${repo}/blob/master/docs/agent-guide.md`,
  agents: `${repo}/blob/master/docs/harness-support.md`,
  issues: `${repo}/issues`,
  license: `${repo}/blob/master/LICENSE`,
  raw: 'https://raw.githubusercontent.com/danitrrga/plasma/master',
} as const;
