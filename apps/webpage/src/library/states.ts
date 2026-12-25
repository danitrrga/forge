// The states that need a hand, held still: `.is-hover` and `.is-focus` get the styles of `:hover` and `:focus-visible`,
// and ?state=NAME puts the part into that state as a reader would. ?light shows the light values.
export {};
const copy = (rules: CSSRuleList, into: CSSStyleSheet | CSSGroupingRule | CSSStyleRule) => {
  for (let k = rules.length - 1; k >= 0; k--) {
    const rule = rules[k];
    if (rule instanceof CSSStyleRule && /:hover|:focus-visible/.test(rule.selectorText)) {
      into.insertRule(rule.cssText.replace(rule.selectorText, rule.selectorText.replaceAll(':hover', '.is-hover').replaceAll(':focus-visible', '.is-focus')), k + 1);
    } else if ('cssRules' in rule! && rule.cssRules instanceof CSSRuleList && rule.cssRules.length) copy(rule.cssRules, rule as CSSGroupingRule);
  }
};
for (const sheet of document.styleSheets) copy(sheet.cssRules, sheet);

const asked = new URLSearchParams(location.search);
if (asked.has('light')) document.documentElement.classList.add('light');

const type = (selector: string, words: string) => {
  const input = document.querySelector<HTMLInputElement>(selector);
  if (!input) return;
  input.value = words;
  input.dispatchEvent(new Event('input'));
};
const press = (selector: string) => document.querySelector<HTMLElement>(selector)?.click();

const states: Record<string, () => void> = {
  open: () => {
    if (innerWidth <= 900) press('.menu-button');
  },
};
const searches: Record<string, string> = { empty: '', results: 'skill link', error: "plasma config: project 'shop' keeps every global skill (it has no skills_keep list)", nothing: 'kubernetes' };
const state = asked.get('state') ?? '';
if (document.documentElement.dataset['part'] === 'search') {
  const words = searches[state];
  if (words !== undefined) {
    press('[data-search]');
    // the search answers once it has loaded its text
    const wait = setInterval(() => {
      if (!document.querySelector('#docs-search [data-results] a')) return;
      clearInterval(wait);
      type('#docs-search input', words);
      document.documentElement.dataset['ready'] = '';
    }, 30);
  } else document.documentElement.dataset['ready'] = '';
} else {
  states[state]?.();
  document.documentElement.dataset['ready'] = '';
}
