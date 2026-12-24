// The site of Plasma: its name, its address and the order of its pages. The name of a page in the menu is its title.
import type { Site } from './docs/sites';

const plasma: Site = {
  name: 'Plasma',
  url: 'https://plasma.danitrrga.com',
  repo: 'https://github.com/danitrrga/plasma',
  marks: '',
  picture: { src: '/share.jpg', alt: 'Plasma: one setup for every coding agent, in white on a field of blue plasma' },
  other: { title: 'Apex', href: 'https://apex.danitrrga.com/docs/' },
  front: true,
  band: true,
  menu: [
    { title: 'Get started', pages: ['what-plasma-is', 'install', 'your-first-project'] },
    { title: 'How it works', pages: ['your-stack', 'projects-and-sync', 'profiles', 'plugins', 'the-guard'] },
    { title: 'Do it', pages: ['add-a-skill', 'add-someone-elses-skill', 'connect-a-tool-server', 'make-a-profile', 'set-up-a-team-project', 'protect-a-repository', 'keep-memory-between-chats', 'move-to-another-computer', 'update', 'uninstall'] },
    { title: 'Look it up', pages: ['commands', 'project-settings', 'stack-settings', 'health-checks', 'coding-agents'] },
    { title: 'Help', pages: ['when-something-breaks', 'apex'] },
  ],
};

export default plasma;
