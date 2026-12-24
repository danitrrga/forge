// The story of the first screen, in seconds. The conversation and the popup follow the same clock.

/** The moment the profile changes from @code to @docs. */
export const SWITCH = 7.4;

/** data-do="class|second,...": each class is added at its second. */
export const at = (...steps: [className: string, second: number][]) => steps.map(([c, t]) => `${c}|${t}`).join(',');

/** The classes of a data-do that count from second 0: the page is sent with them, so its first picture is the first state of the story. */
export const first = (steps = '') => steps.split(',').filter((step) => step.endsWith('|0')).map((step) => step.slice(0, -2));

/** A value that changes: each one shows from its second until the next one starts. */
export const until = (starts: number[], k: number) => {
  const next = starts[k + 1];
  return next === undefined ? at(['in', starts[k] ?? 0]) : at(['in', starts[k] ?? 0], ['out', next]);
};
