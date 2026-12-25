// Plays the first screen once, when it is seen, and leaves it finished. Its marks, in the components:
// data-t="3.2" appears at 3.2 s; data-words arrives word by word; data-do="class|3.2,other|5" gets those classes at those seconds.
import { STILL, all, onScreen } from './dom';

const WORD = 0.045;

function splitWords(element: Element) {
  const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
  const texts: Text[] = [];
  while (walker.nextNode()) texts.push(walker.currentNode as Text);
  for (const text of texts) {
    text.replaceWith(...text.data.split(/(?<=\s)/).map((word) => Object.assign(document.createElement('span'), { className: 'w', textContent: word })));
  }
}

export function playConversation(stage: HTMLElement) {
  all('[data-words]', stage).forEach(splitWords);

  const marked = all('[data-do]', stage).map((element) => ({
    element,
    steps: (element.dataset.do ?? '').split(',').map((step) => {
      const [name = '', second = '0'] = step.split('|');
      return { name, second: Number(second) };
    }),
  }));
  const jobs: { second: number; run: () => void }[] = marked.flatMap(({ element, steps }) => steps.map(({ name, second }) => ({ second, run: () => element.classList.add(name) })));
  for (const element of all('[data-t]', stage)) {
    const second = Number(element.dataset.t);
    jobs.push({ second, run: () => element.classList.add('seen') });
    all('.w', element).forEach((word, k) => jobs.push({ second: second + k * WORD, run: () => word.classList.add('seen') }));
  }
  jobs.sort((a, b) => a.second - b.second);

  if (STILL) {
    jobs.forEach((job) => job.run());
    return;
  }

  let next = 0;
  let time = 0;
  let last = 0;
  let visible = false;
  const run = () => {
    for (let job = jobs[next]; job && job.second <= time; job = jobs[++next]) job.run();
  };
  const frame = (now: number) => {
    if (!visible) return;
    time += Math.min(0.1, (now - last) / 1000);
    last = now;
    run();
    if (next < jobs.length) requestAnimationFrame(frame);
  };

  stage.classList.add('play');
  run();
  onScreen(stage, (now) => {
    visible = now;
    last = performance.now();
    if (now) requestAnimationFrame(frame);
  }, 0.15);
}
