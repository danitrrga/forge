import type { Transition } from "motion/react";

/* The motion tokens of src/tokens.css for animations that run in JS. Nothing is cached: an edited token applies to the next animation. */

const read = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

/** Seconds, as motion wants them. */
export function duration(step: "fast" | "base" | "slow" | "loop" | "arrival"): number {
  const value = read(`--duration-${step}`);
  return Number.parseFloat(value) / (value.endsWith("ms") ? 1000 : 1);
}

export function ease(curve: "out" | "in-out"): [number, number, number, number] {
  const [x1 = 0, y1 = 0, x2 = 1, y2 = 1] = (read(`--curve-${curve}`).match(/-?[\d.]+/g) ?? []).map(Number);
  return [x1, y1, x2, y2];
}

/** `move` carries a thing to a new place, `settle` fills a bar or redraws a line. */
export function spring(kind: "move" | "settle"): Transition {
  return kind === "move"
    ? { type: "spring", stiffness: Number(read("--spring-move-stiffness")), damping: Number(read("--spring-move-damping")) }
    : { type: "spring", duration: duration("slow"), bounce: Number(read("--spring-settle-bounce")) };
}
