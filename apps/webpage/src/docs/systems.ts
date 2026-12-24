import { all } from './dom';

/** The tabs for two systems. A choice holds for every box and for the next visit; the first one comes from the browser. */
export function systems(boxes: HTMLElement[]) {
  const pick = (system: string) => {
    for (const box of boxes) {
      for (const tab of all<HTMLButtonElement>('[role=tab]', box)) {
        const on = tab.value === system;
        tab.setAttribute('aria-selected', String(on));
        tab.tabIndex = on ? 0 : -1;
      }
      for (const panel of all('[data-system]', box)) panel.toggleAttribute('data-chosen', panel.dataset['system'] === system);
    }
  };
  const choose = (tab: HTMLButtonElement) => {
    const top = tab.getBoundingClientRect().top;
    pick(tab.value);
    scrollBy({ top: tab.getBoundingClientRect().top - top, behavior: 'instant' }); // boxes above may have changed their height
    try {
      localStorage.setItem('system', tab.value);
    } catch { /* no storage: it holds for this page */ }
  };
  for (const box of boxes) {
    const tabs = all<HTMLButtonElement>('[role=tab]', box);
    tabs.forEach((tab, k) => {
      tab.addEventListener('click', () => choose(tab));
      tab.addEventListener('keydown', ({ key }) => {
        const step = key === 'ArrowRight' ? 1 : key === 'ArrowLeft' ? -1 : 0;
        const next = tabs[(k + step + tabs.length) % tabs.length];
        if (!step || !next) return;
        choose(next);
        next.focus();
      });
    });
  }
  let kept: string | null = null;
  try {
    kept = localStorage.getItem('system');
  } catch { /* as above */ }
  if (boxes.length) pick(kept === 'linux' || kept === 'windows' ? kept : navigator.userAgent.includes('Windows') ? 'windows' : 'linux');
}
