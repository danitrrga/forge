// Every part on the library page: its file in ./parts, its name, and one line on what it is for.
export interface Part {
  id: string;
  name: string;
  line: string;
  /** Fills a window: shown in frames of this height instead of its own. */
  window?: number;
  /** One frame for each of these, wide and phone; the part gets the name as `state`. */
  states?: string[];
}

export const parts: Part[] = [
  { id: 'base', name: 'Values and small parts', line: 'The greys, the sizes of type, buttons, keys and states that everything else is made of.' },
  { id: 'text', name: 'Running text', line: 'What Markdown makes by itself: headings, paragraphs, lists, links, words in code, a new term.' },
  { id: 'heading', name: 'Link to a heading', line: 'Sends a colleague to one check or one error. A click copies the address.' },
  { id: 'command', name: 'Command', line: 'What one types in a shell. The sign says which shell, and is not copied.' },
  { id: 'file', name: 'File', line: 'What stands in a file, with its path. In Markdown: a path in code, then the block.' },
  { id: 'output', name: 'Output', line: 'What a program prints. It says so, wraps long lines, and has no copy button.' },
  { id: 'chat', name: 'Line for the agent’s chat', line: 'What one types to the agent, not in a shell. In Markdown: a text block that begins with a slash command.' },
  { id: 'warning', name: 'Warning', line: 'Before a command that destroys something, on the command itself. In Markdown: a bold paragraph, then the block.' },
  { id: 'systems', name: 'Two systems', line: 'The same command for Linux and Windows. The choice holds for every box and for the next visit.' },
  { id: 'steps', name: 'Steps', line: 'A numbered list. With commands inside, each step gets a line and its boxes keep their full width on a phone.' },
  { id: 'table', name: 'Table', line: 'For reading. On a phone a row becomes a small record; only a table that compares its columns scrolls.' },
  { id: 'bar', name: 'Top bar', line: 'The logo leads home. On a small screen the search is its icon, and a button opens the menu.' },
  { id: 'menu', name: 'Menu of pages', line: 'Every page in its group. On a small screen its button opens it over the page.', window: 620, states: ['open'] },
  { id: 'on-page', name: 'On this page', line: 'The headings of the page, beside the text on a wide screen. A line marks the one in view.', window: 460 },
  { id: 'search', name: 'Search', line: 'Opens with / or Ctrl K. Finds titles, headings, text and a pasted line of an error.', window: 560, states: ['empty', 'results', 'error', 'nothing'] },
  { id: 'before-after', name: 'Previous and next', line: 'Where the text goes on.' },
  { id: 'foot', name: 'Footer', line: 'The band of plasma of the landing page, then the groups with their first pages and the links outside. The docs of Apex have only the links.', window: 760 },
  { id: 'lost', name: 'Wrong address', line: 'The page for an address that leads nowhere.', window: 720 },
];
