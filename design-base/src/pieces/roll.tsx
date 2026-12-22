// copied-from: ski043/marshal-factory-v2 apps/web/src/components/insight/roll.tsx @641b310ada40535c1968960d925a7ab44d2f217a, with: the suite's
// spring, `value` in place of `text`, a digit as tall as its line, and no delay
import { animate, type MotionValue, motion, useMotionValue, useReducedMotion, useTransform } from "motion/react";
import { useEffect, useRef } from "react";
import { spring } from "@/lib/motion";
import { cn } from "@/lib/utils";

const DIGITS = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9];

function Face({ n, turn }: { n: number; turn: MotionValue<number> }) {
  const y = useTransform(turn, (t) => {
    let offset = (((n - t) % 10) + 10) % 10;
    if (offset > 5) offset -= 10;
    return `${offset * 100}%`;
  });
  return (
    <motion.span className="absolute inset-x-0 top-0 block text-center" style={{ y }}>
      {n}
    </motion.span>
  );
}

function Wheel({ digit, instant }: { digit: number; instant: boolean }) {
  const reduce = useReducedMotion();
  const turn = useMotionValue(digit);
  const target = useRef(digit);
  useEffect(() => {
    // The short way round: from 9 to 0 is one step forward.
    let step = digit - (((target.current % 10) + 10) % 10);
    if (step > 5) step -= 10;
    else if (step < -5) step += 10;
    target.current += step;
    if (reduce || instant) turn.jump(target.current);
    else if (step !== 0 || (!turn.isAnimating() && turn.get() !== target.current)) animate(turn, target.current, spring("move"));
  }, [digit, instant, reduce, turn]);
  useEffect(() => () => turn.stop(), [turn]);
  return (
    <span className="relative block overflow-hidden [mask-image:linear-gradient(transparent,black_20%,black_80%,transparent)]" data-slot="roll-digit">
      <span className="invisible block">0</span>
      {DIGITS.map((n) => (
        <Face key={n} n={n} turn={turn} />
      ))}
    </span>
  );
}

export interface RollProps {
  /** Ready to print, as in `$1,284.50`. Its digits turn to their new place; everything else is replaced. */
  value: string;
  /** Jumps to the new value, for one that follows the pointer. */
  instant?: boolean;
  className?: string;
}

export function Roll({ value, instant = false, className }: RollProps) {
  // Keys count from the right, so the units stay the units when the number grows a digit.
  let digits = 0;
  let others = 0;
  const glyphs = [...value]
    .reverse()
    .map((char) => (char >= "0" && char <= "9" ? { char, digit: Number(char), key: `d${digits++}` } : { char, digit: null, key: `s${others++}${char}` }))
    .reverse();
  return (
    <span className={cn("inline-flex whitespace-pre tabular-nums leading-(--line-3xl)", className)} data-slot="roll">
      <span className="sr-only">{value}</span>
      <span aria-hidden className="inline-flex">
        {glyphs.map(({ char, digit, key }) => (digit === null ? <span key={key}>{char}</span> : <Wheel digit={digit} instant={instant} key={key} />))}
      </span>
    </span>
  );
}
