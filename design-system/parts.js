// What the parts do when they are used. Load after field.js, at the end of the page.

const tick = '<path d="M3 8.4l3.2 3.2L13 4.8"/>';
document.addEventListener('click', async e => {
  const b = e.target.closest('button'); if (!b) return;
  if (b.matches('.cmd button')) {                                   // copy the command, and say so
    const say = b.closest('.cmd').querySelector('[role=status]');
    try { await navigator.clipboard.writeText(b.closest('.cmd').querySelector('[data-command]').textContent) } catch { say.textContent = 'Could not copy. Select the text instead.'; return }
    const svg = b.querySelector('svg'), old = svg.innerHTML; if (b.dataset.done) return;
    b.dataset.done = 1; svg.innerHTML = tick; say.textContent = 'Copied'; setTimeout(() => { svg.innerHTML = old; say.textContent = ''; delete b.dataset.done }, 1600);
  } else if (b.matches('.sw')) b.setAttribute('aria-checked', b.getAttribute('aria-checked') !== 'true');
  else if (b.matches('.faq button')) b.setAttribute('aria-expanded', b.getAttribute('aria-expanded') !== 'true');
  else if (b.matches('[role=tab]')) pick(b);
});
const pick = b => { for (const t of b.parentElement.children) { const on = t === b; t.setAttribute('aria-selected', on); t.tabIndex = on ? 0 : -1 } b.focus() };
document.addEventListener('keydown', e => {
  const b = e.target.closest?.('[role=tab]'); const step = {ArrowRight: 1, ArrowLeft: -1}[e.key]; if (!b || !step) return;
  const all = [...b.parentElement.children]; e.preventDefault(); pick(all[(all.indexOf(b) + step + all.length) % all.length]);
});
document.querySelectorAll('canvas[data-field]').forEach(c => field(c));
