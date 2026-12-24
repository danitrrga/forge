// The line under the bar, the Linux and Windows tabs, and the copy buttons.
import { all, one } from './dom';

export function controls() {
  const bar = one('.bar');
  const line = () => bar.classList.toggle('down', scrollY > 8);
  addEventListener('scroll', line, { passive: true });
  line();

  const tabs = all<HTMLButtonElement>('.os button');
  const pick = (tab: HTMLButtonElement) => {
    for (const other of tabs) {
      other.setAttribute('aria-selected', String(other === tab));
      other.tabIndex = other === tab ? 0 : -1;
    }
    for (const part of all('[data-os]')) part.hidden = part.dataset.os !== tab.value;
  };
  tabs.forEach((tab, k) => {
    tab.addEventListener('click', () => pick(tab));
    tab.addEventListener('keydown', (event) => {
      const step = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0;
      const next = tabs[(k + step + tabs.length) % tabs.length];
      if (!step || !next) return;
      pick(next);
      next.focus();
    });
  });
  const windows = tabs.find((tab) => tab.value === 'windows');
  if (windows && navigator.userAgent.includes('Windows')) pick(windows);

  const said = one('#said');
  for (const box of all('.cmd')) {
    const code = one('[data-command]', box);
    one<HTMLButtonElement>('button', box).addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText(code.textContent ?? '');
      } catch {
        getSelection()?.selectAllChildren(code); // no clipboard: leave it selected
        return;
      }
      box.classList.add('done');
      said.textContent = 'Copied';
      setTimeout(() => {
        box.classList.remove('done');
        said.textContent = '';
      }, 1400);
    });
  }
}
