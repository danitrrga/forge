// referent: ski043/marshal-factory-v2 apps/web/src/components/job/replay/run-replay.tsx @641b310ada40535c1968960d925a7ab44d2f217a, Plan and
// StepNode: plain steps in place of his job model, the suite's tones, Spinner and Collapsible, a loading state and a placeholder
import { CheckIcon, CircleDashedIcon, HandIcon, type LucideIcon, MinusIcon, SquareIcon, XIcon } from "lucide-react";
import { AnimatePresence, MotionConfig, motion } from "motion/react";
import { type ReactNode, useId, useState } from "react";
import { duration, ease, spring } from "@/lib/motion";
import { ICON_TONE, TONE, type Tone } from "@/lib/tones";
import { cn } from "@/lib/utils";
import { Collapsible, CollapsibleChevron, CollapsibleTrigger } from "@/ui/collapsible";
import { Skeleton } from "@/ui/skeleton";
import { Spinner } from "@/ui/spinner";
import { Halo } from "./_halo";

export type StepState = "pending" | "running" | "waiting" | "done" | "done-earlier" | "skipped" | "stopped" | "failed";

export interface PlanStep {
  /** Unique in its plan. */
  id: string;
  title: string;
  /** Ready to print, as in `4 tool calls · 14s`. */
  detail?: string;
  state: StepState;
}

/** `label` is what a screen reader hears after the title. A running step has a ring in place of an icon. */
const STEP: Readonly<Record<StepState, { label: string; tone: Tone; icon?: LucideIcon; iconClass?: string; mark?: string; title?: string }>> = {
  pending: { label: "upcoming", tone: "neutral", icon: CircleDashedIcon, iconClass: "size-5", mark: "text-muted-foreground/48", title: "text-muted-foreground" },
  running: { label: "current", tone: "info" },
  waiting: { label: "needs you", tone: "primary", icon: HandIcon, mark: TONE.primary.solid, title: TONE.primary.text },
  done: { label: "done", tone: "success", icon: CheckIcon, mark: TONE.success.solid },
  "done-earlier": { label: "done earlier", tone: "success", icon: CheckIcon, mark: TONE.success.tint },
  skipped: { label: "skipped", tone: "neutral", icon: MinusIcon, mark: "bg-muted text-muted-foreground", title: "text-muted-foreground" },
  stopped: { label: "stopped", tone: "neutral", icon: SquareIcon, iconClass: "size-2.5 fill-current", mark: TONE.neutral.tint },
  failed: { label: "failed", tone: "destructive", icon: XIcon, mark: TONE.destructive.solid, title: TONE.destructive.text },
};

const settled = ({ state }: PlanStep) => state === "done" || state === "done-earlier" || state === "skipped";
const isCurrent = (step: PlanStep) => !settled(step) && step.state !== "pending";

const LOADING_STEPS = ["w-16", "w-24", "w-20", "w-28"];

export interface PlanRailProps {
  title?: string;
  steps: readonly PlanStep[];
  /** A StatsStrip in rows, at the foot. */
  footer?: ReactNode;
  /** Skeleton steps in place of the plan. */
  loading?: boolean;
  /** What shows with no steps: an EmptyPane, for a run with no plan or one that failed to load. */
  placeholder?: ReactNode;
  className?: string;
}

/** Fills the height it is given, with its footer at the bottom. In a window narrower than `md` it folds to the current step. */
export function PlanRail({ title = "Plan", steps, footer, loading = false, placeholder, className }: PlanRailProps) {
  const [open, setOpen] = useState(false);
  const titleId = useId();
  const listId = useId();
  const active = steps.findIndex(isCurrent);
  // With nothing under way the plan stands on the last step it finished, or on its first.
  const at = active >= 0 ? active : Math.max(steps.findLastIndex(settled), 0);
  const empty = steps.length === 0;
  return (
    <MotionConfig reducedMotion="user">
      <section aria-busy={loading || undefined} aria-labelledby={titleId} className={cn("flex min-w-0 flex-col gap-4 text-sm", className)} data-slot="plan-rail">
        <div>
          <div className="flex items-baseline justify-between gap-3" data-slot="plan-rail-header">
            <h2 className="truncate font-medium" data-slot="plan-rail-title" id={titleId}>
              {title}
            </h2>
            {loading ? (
              <Skeleton className="h-3 w-16" />
            ) : empty ? null : (
              <span className="shrink-0 text-muted-foreground text-xs tabular-nums" data-slot="plan-rail-count">
                Step {at + 1} of {steps.length}
              </span>
            )}
          </div>
          {empty && !loading ? null : (
            <div aria-hidden className="mt-2 h-1 overflow-hidden rounded-pill bg-muted" data-slot="plan-rail-track">
              <motion.div
                animate={{ scaleX: loading ? 0 : steps.filter(settled).length / steps.length }}
                className={cn("h-full origin-left rounded-pill", TONE.success.dot)}
                data-slot="plan-rail-indicator"
                initial={false}
                transition={spring("settle")}
              />
            </div>
          )}
        </div>
        {loading ? (
          <LoadingSteps />
        ) : empty ? (
          placeholder
        ) : (
          <Collapsible className="flex flex-col" onOpenChange={setOpen} open={open}>
            <ol aria-label="Steps" className="flex flex-col" data-slot="plan-rail-content" id={listId}>
              {steps.map((step, index) => (
                <Step folded={!open && index !== at} key={step.id} last={index === steps.length - 1} open={open} step={step} />
              ))}
            </ol>
            {steps.length > 1 ? (
              <CollapsibleTrigger
                aria-controls={listId}
                className="mt-2 -mb-1 -ml-2 h-8 w-auto gap-1 self-start rounded-md px-2 text-muted-foreground text-xs hover:text-foreground md:hidden"
                data-slot="plan-rail-trigger"
              >
                {open ? "Show current step" : `Show all ${steps.length} steps`}
                <CollapsibleChevron />
              </CollapsibleTrigger>
            ) : null}
          </Collapsible>
        )}
        {footer ? (
          <div className="mt-auto" data-slot="plan-rail-footer">
            {footer}
          </div>
        ) : null}
      </section>
    </MotionConfig>
  );
}

function Step({ step, last, open, folded }: { step: PlanStep; last: boolean; open: boolean; folded: boolean }) {
  const { label, title } = STEP[step.state];
  return (
    <li
      aria-current={isCurrent(step) ? "step" : undefined}
      className={cn(
        "grid grid-cols-[minmax(0,1fr)] grid-rows-[1fr] transition-[grid-template-rows,opacity,visibility] duration-base motion-reduce:transition-none",
        folded && "max-md:invisible max-md:grid-rows-[0fr] max-md:opacity-0",
      )}
      data-slot="plan-rail-step"
      data-state={step.state}
    >
      {/* The halo of a waiting step grows past the row, so only the rows that fold are clipped. */}
      <div className={cn("relative flex min-h-0 gap-3", !isCurrent(step) && "max-md:overflow-hidden", !last && "pb-4", !open && "max-md:pb-0")}>
        {last ? null : (
          <span
            aria-hidden
            className={cn("absolute top-6 bottom-1 left-2.25 w-0.5 overflow-hidden rounded-pill bg-border", !open && "max-md:hidden")}
            data-slot="plan-rail-step-track"
          >
            <motion.span
              animate={{ scaleY: step.state === "done" ? 1 : 0 }}
              className={cn("block h-full origin-top", TONE.success.dot)}
              data-slot="plan-rail-step-indicator"
              initial={false}
              transition={spring("settle")}
            />
          </span>
        )}
        <Mark state={step.state} />
        <div className="min-w-0 flex-1">
          <p className={cn("truncate font-medium transition-colors", title)} data-slot="plan-rail-step-title">
            {step.title}
            <span className="sr-only">, {label}</span>
          </p>
          {step.detail ? (
            <p className="truncate text-muted-foreground text-xs tabular-nums" data-slot="plan-rail-step-meta" title={step.detail}>
              {step.detail}
            </p>
          ) : null}
        </div>
      </div>
    </li>
  );
}

const HIDDEN = { opacity: 0, scale: 0.9 };

function Mark({ state }: { state: StepState }) {
  const { tone, icon: Icon, iconClass = "size-3 stroke-[calc(var(--icon-stroke)*1.5)]", mark } = STEP[state];
  return (
    <span aria-hidden className="relative size-5 shrink-0" data-slot="plan-rail-step-icon" data-tone={tone}>
      <AnimatePresence initial={false} mode="popLayout">
        <motion.span
          animate={{ opacity: 1, scale: 1 }}
          className={cn("relative flex size-5 items-center justify-center rounded-circle", mark)}
          exit={HIDDEN}
          initial={HIDDEN}
          key={state}
          transition={{ duration: duration("base"), ease: ease("out") }}
        >
          {state === "waiting" ? <Halo className={TONE.primary.dot} /> : null}
          {Icon ? <Icon className={cn("relative", iconClass)} /> : <Spinner className={ICON_TONE.info} size="lg" />}
        </motion.span>
      </AnimatePresence>
    </span>
  );
}

function LoadingSteps() {
  return (
    <div className="flex flex-col gap-4" data-slot="plan-rail-skeleton">
      {LOADING_STEPS.map((width, index) => (
        <div className={cn("flex gap-3", index > 0 && "max-md:hidden")} key={index}>
          <Skeleton className="size-5 shrink-0 rounded-circle" />
          <div className="flex flex-col gap-2 pt-1">
            <Skeleton className={cn("h-3", width)} />
            <Skeleton className="h-2.5 w-12" />
          </div>
        </div>
      ))}
    </div>
  );
}
