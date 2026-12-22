// referent: ski043/marshal-factory-v2 apps/web/src/components/job/replay/{activity.tsx,working-out-loud.tsx} @641b310ada40535c1968960d925a7ab44d2f217a,
// Line, Expandable, Box, Waterfall and WorkingOutLoud: one entry of plain props in place of his event kinds, on the suite's Collapsible
import type { LucideIcon } from "lucide-react";
import { AnimatePresence, MotionConfig, motion } from "motion/react";
import { Children, type ReactNode } from "react";
import { duration as seconds, ease, spring } from "@/lib/motion";
import { type Hue, ICON_TONE, TONE, type Tone } from "@/lib/tones";
import { cn } from "@/lib/utils";
import { Collapsible, CollapsibleChevron, CollapsiblePanel, CollapsibleTrigger } from "@/ui/collapsible";
import { Skeleton } from "@/ui/skeleton";
import { Halo } from "./_halo";

const LOADING_ROWS = ["w-2/5", "w-3/5", "w-1/2", "w-1/3"];

export interface CurrentWork {
  /** What is going on, as in `Agent working`. Announced when it changes. */
  title: string;
  /** The step it is on. */
  body?: string;
  /** Ready to print, as in `5m 14s`. */
  time?: string;
}

export interface ActivityListProps {
  /** What the entries are about, for a screen reader. */
  label: string;
  /** The line with the pulse, on top of a list that is still being written. */
  current?: CurrentWork;
  /** Skeleton entries in place of the list. */
  loading?: boolean;
  /** What shows with no entries: an EmptyPane, for an empty list or one that failed. */
  placeholder?: ReactNode;
  /** ActivityEntries. */
  children?: ReactNode;
  className?: string;
}

/** What happened, in order: the log of a run, or a feed of who did what. Its columns follow its own width. */
export function ActivityList({ label, current, loading = false, placeholder, children, className }: ActivityListProps) {
  // toArray gives a key to the entries that have none, which AnimatePresence tells apart by it.
  const entries = Children.toArray(children);
  return (
    <MotionConfig reducedMotion="user">
      <section aria-busy={loading || undefined} aria-label={label} className={cn("@container min-w-0", className)} data-slot="activity-list">
        {/* Always there, so a screen reader hears the first title too; the step and the time change too often to be read out. */}
        <span className="sr-only" role="status">
          {current?.title}
        </span>
        {current ? <Current {...current} /> : null}
        {loading ? (
          LOADING_ROWS.map((width, index) => <LoadingEntry key={index} width={width} />)
        ) : entries.length === 0 ? (
          placeholder
        ) : (
          <ol aria-label={label} className="flex flex-col" data-slot="activity-list-content">
            <AnimatePresence initial={false}>{entries}</AnimatePresence>
          </ol>
        )}
      </section>
    </MotionConfig>
  );
}

function Current({ title, body, time }: CurrentWork) {
  return (
    <div className="mb-2 flex min-w-0 items-center gap-3 rounded-xl border bg-card px-3 py-3 text-sm shadow-raised @md:px-4" data-slot="activity-list-current">
      <span aria-hidden className="relative grid size-8 shrink-0 place-items-center rounded-circle bg-muted" data-slot="activity-list-current-icon">
        <Halo className="inset-1 bg-info/40" />
        <span className={cn("relative size-2.5 rounded-circle", TONE.info.dot)} data-slot="activity-list-current-dot" />
      </span>
      <span className="min-w-0 flex-1">
        <span aria-hidden className="relative block h-5 overflow-hidden font-medium" data-slot="activity-list-current-title">
          <AnimatePresence initial={false} mode="popLayout">
            <motion.span
              animate={{ opacity: 1, y: 0 }}
              className="block truncate"
              exit={{ opacity: 0, y: "-60%" }}
              initial={{ opacity: 0, y: "60%" }}
              key={title}
              transition={{ duration: seconds("base"), ease: ease("out") }}
            >
              {title}
            </motion.span>
          </AnimatePresence>
        </span>
        {body ? (
          <span className="block truncate text-muted-foreground text-xs" data-slot="activity-list-current-body" title={body}>
            {body}
          </span>
        ) : null}
      </span>
      {time ? (
        <span className="hidden shrink-0 text-muted-foreground text-xs tabular-nums @2xs:block" data-slot="activity-list-current-age">
          {time}
        </span>
      ) : null}
    </div>
  );
}

const ROW = "flex w-full min-w-0 items-start gap-x-2 px-2 py-2 text-xs @md:gap-x-3";
const TIME = "w-8 shrink-0 @2xs:w-10 @md:w-13";

function LoadingEntry({ width }: { width: string }) {
  return (
    <div className={ROW} data-slot="activity-list-skeleton">
      <div className={TIME}>
        <Skeleton className="ms-auto mt-0.5 h-3 w-6" />
      </div>
      <Skeleton className="size-4 shrink-0 rounded-circle" />
      <div className="flex min-w-0 flex-1 flex-col gap-2 pt-0.5">
        <Skeleton className={cn("h-3", width)} />
        <Skeleton className="h-2.5 w-1/4" />
      </div>
      <Skeleton className="mt-0.5 hidden h-3 w-8 shrink-0 @md:block" />
    </div>
  );
}

export interface ActivityEntryProps {
  /** Ready to print, as in `11s` or `3h`. */
  time: string;
  icon: LucideIcon;
  /** Colours the icon and the bar; `destructive` the title too. A hue only tells kinds apart. */
  tone?: Tone | Hue;
  /** A `<code>` in it shows as code. With `children` the row is a button, so the title holds no link of its own. */
  title: ReactNode;
  /** A second line. */
  body?: ReactNode;
  /** When it ran, as parts of the whole from 0 to 1. Hidden in a narrow list. */
  bar?: { from: number; to: number };
  /** Ready to print, as in `<1s` or `running`. */
  duration?: string;
  /** Work is running: the bar pulses, and a dot stands before the duration. */
  live?: boolean;
  /** The details. The row unfolds to show them. */
  children?: ReactNode;
  defaultOpen?: boolean;
  className?: string;
}

/** One entry of an ActivityList. A row with details keeps each text to one line; a row without shows its texts whole. */
export function ActivityEntry({ time, icon, tone = "neutral", title, body, bar, duration, live = false, children, defaultOpen = false, className }: ActivityEntryProps) {
  const unfolds = Boolean(children);
  const row = <Row bar={bar} body={body} duration={duration} icon={icon} live={live} time={time} title={title} tone={tone} unfolds={unfolds} />;
  return (
    <motion.li
      animate={{ height: "auto", opacity: 1 }}
      className={cn("overflow-hidden", className)}
      data-slot="activity-entry"
      data-tone={tone}
      exit={{ height: 0, opacity: 0, transition: { duration: seconds("fast"), ease: ease("out") } }}
      initial={{ height: 0, opacity: 0 }}
      transition={{ duration: seconds("base"), ease: ease("out") }}
    >
      {unfolds ? (
        <Collapsible className="rounded-lg transition-colors has-data-panel-open:bg-fill-selected" defaultOpen={defaultOpen}>
          <CollapsibleTrigger className={cn(ROW, "rounded-lg hover:bg-fill-hover active:bg-fill-pressed")} data-slot="activity-entry-trigger">
            {row}
            <CollapsibleChevron className="mt-0.25" />
          </CollapsibleTrigger>
          <CollapsiblePanel>
            <div className="wrap-anywhere mx-2 mb-2 rounded-lg border bg-background p-3 text-xs @md:ms-25" data-slot="activity-entry-content">
              {children}
            </div>
          </CollapsiblePanel>
        </Collapsible>
      ) : (
        <div className={ROW}>
          {row}
          {/* Keeps the figures in line with those of the rows that unfold. */}
          {duration ? <span className="size-3.5 shrink-0" /> : null}
        </div>
      )}
    </motion.li>
  );
}

type RowProps = Omit<ActivityEntryProps, "children" | "defaultOpen" | "className"> & { unfolds: boolean };

function Row({ time, icon: Icon, tone = "neutral", title, body, bar, duration, live = false, unfolds }: RowProps) {
  const failed = tone === "destructive";
  const text = unfolds ? "truncate" : "text-pretty wrap-anywhere leading-relaxed";
  return (
    <>
      <span className={cn(TIME, "truncate text-right font-mono text-2xs text-muted-foreground tabular-nums leading-4")} data-slot="activity-entry-age">
        {time}
      </span>
      <Icon aria-hidden className={cn("size-4 shrink-0", ICON_TONE[tone])} data-slot="activity-entry-icon" data-tone={tone} />
      <span className="min-w-0 flex-1">
        <span className={cn("block", text, unfolds && "font-medium", failed && TONE.destructive.text)} data-slot="activity-entry-title">
          {title}
        </span>
        {body ? (
          <span className={cn("mt-0.5 block text-muted-foreground", text)} data-slot="activity-entry-body">
            {body}
          </span>
        ) : null}
      </span>
      {bar ? <Bar from={bar.from} live={live} to={bar.to} tone={tone} /> : null}
      {duration ? (
        <span
          className={cn("hidden shrink-0 items-center justify-end gap-1.5 text-muted-foreground tabular-nums @2xs:flex @md:w-16", failed && TONE.destructive.text)}
          data-slot="activity-entry-value"
        >
          {live ? <span aria-hidden className={cn("size-1.5 animate-pulse rounded-circle", TONE.info.dot)} data-slot="activity-entry-dot" /> : null}
          {duration}
        </span>
      ) : null}
    </>
  );
}

/** The least that still shows as a mark. */
const SHORTEST = 0.02;

function Bar({ from, to, tone, live }: { from: number; to: number; tone: Tone | Hue; live: boolean }) {
  const start = Math.min(Math.max(from, 0), 1 - SHORTEST);
  const length = Math.min(Math.max(to - start, SHORTEST), 1 - start);
  return (
    <span
      aria-hidden
      className={cn("relative mt-1.25 hidden h-1.5 w-28 shrink-0 overflow-hidden rounded-pill bg-muted @md:block", ICON_TONE[tone])}
      data-slot="activity-entry-track"
      data-tone={tone}
    >
      <motion.span
        animate={{ scaleX: 1 }}
        className={cn("absolute inset-y-0 origin-left rounded-pill bg-current", live && "animate-pulse")}
        data-slot="activity-entry-indicator"
        initial={{ scaleX: 0 }}
        style={{ left: `${start * 100}%`, width: `${length * 100}%` }}
        transition={spring("settle")}
      />
    </span>
  );
}
