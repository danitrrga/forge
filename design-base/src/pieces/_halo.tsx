// referent: ski043/marshal-factory-v2 apps/web/src/components/job/replay/{run-replay.tsx,working-out-loud.tsx} @641b310ada40535c1968960d925a7ab44d2f217a,
// the ring that grows out of a live mark: one here, three there
import { motion, useReducedMotion } from "motion/react";
import { duration, ease } from "@/lib/motion";
import { cn } from "@/lib/utils";

/** Fills its positioned parent and grows out of it. `className` gives the colour. Nothing under reduced motion. */
export function Halo({ className }: { className?: string }) {
  if (useReducedMotion()) return null;
  return (
    <motion.span
      animate={{ opacity: [0.5, 0], scale: [1, 1.8] }}
      aria-hidden
      className={cn("absolute inset-0 rounded-circle", className)}
      data-slot="halo"
      transition={{ duration: duration("loop"), ease: ease("out"), repeat: Number.POSITIVE_INFINITY }}
    />
  );
}
