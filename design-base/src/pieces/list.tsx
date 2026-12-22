// copied-from: ski043/marshal-factory-v2 apps/web/src/components/jobs/jobs-list.tsx @641b310ada40535c1968960d925a7ab44d2f217a, with: plain props
// in place of jobs and stages, the suite's Badge and Collapsible, loading rows, a placeholder, and rows that also leave with a motion
import { AnimatePresence, MotionConfig, motion } from "motion/react";
import { Children, type ReactNode } from "react";
import { duration, ease } from "@/lib/motion";
import { ICON_TONE } from "@/lib/tones";
import { cn } from "@/lib/utils";
import { Collapsible, CollapsibleChevron, CollapsiblePanel, CollapsibleTrigger } from "@/ui/collapsible";
import { Skeleton } from "@/ui/skeleton";
import { type ItemIcon, type ItemProps, openOnPlainClick, StatusBadge } from "./_item";

const LOADING_ROWS = ["w-3/5", "w-2/5", "w-1/2", "w-3/4", "w-2/5"];

export interface ListProps {
  /** What is listed, for a screen reader. */
  label: string;
  /** Skeleton rows in place of the groups. */
  loading?: boolean;
  /** What shows with no groups: an EmptyPane, for an empty list or one that failed. */
  placeholder?: ReactNode;
  /** ListGroups. */
  children?: ReactNode;
  className?: string;
}

/** Its columns follow its own width, not the window's. */
export function List({ label, loading = false, placeholder, children, className }: ListProps) {
  const empty = Children.toArray(children).length === 0;
  return (
    <MotionConfig reducedMotion="user">
      <section aria-busy={loading || undefined} aria-label={label} className={cn("@container min-w-0", className)} data-slot="list">
        {loading ? LOADING_ROWS.map((width, index) => <LoadingRow key={index} width={width} />) : empty ? placeholder : children}
      </section>
    </MotionConfig>
  );
}

function LoadingRow({ width }: { width: string }) {
  return (
    <div className="flex h-10 items-center gap-3 border-b px-4 last:border-b-0 @3xl:h-9 @3xl:px-5" data-slot="list-skeleton">
      <Skeleton className="hidden h-3 w-20 shrink-0 @md:block" />
      <Skeleton className="size-3.5 shrink-0 rounded-circle" />
      <div className="min-w-0 flex-1">
        <Skeleton className={cn("h-3", width)} />
      </div>
      <Skeleton className="size-3.5 shrink-0 rounded-circle @3xs:h-5 @3xs:w-20 @3xs:rounded-pill" />
      <div className="hidden w-40 shrink-0 justify-end @3xl:flex">
        <Skeleton className="h-3 w-24" />
      </div>
      <Skeleton className="hidden h-3 w-8 shrink-0 @xl:block" />
    </div>
  );
}

export interface ListGroupProps extends ItemIcon {
  label: string;
  /** Ready to print, as in `3` or `20 of 41`. */
  count?: string | number;
  /** Open or closed by itself with `defaultOpen`, or held by the page with `open` and `onOpenChange`, as list keys need. */
  defaultOpen?: boolean;
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  /** ListRows. */
  children?: ReactNode;
}

export function ListGroup({ label, icon: Icon, tone = "neutral", count, defaultOpen = true, open, onOpenChange, children }: ListGroupProps) {
  return (
    <Collapsible data-slot="list-group" data-tone={tone} defaultOpen={defaultOpen} onOpenChange={onOpenChange} open={open} render={<section />}>
      <CollapsibleTrigger className="sticky top-0 z-10 h-9 border-b bg-background px-4 @3xl:px-5" data-slot="list-group-header">
        <CollapsibleChevron />
        <Icon aria-hidden className={cn("size-3.5 shrink-0", ICON_TONE[tone])} data-slot="list-group-icon" data-tone={tone} />
        <span className="truncate font-medium text-row" data-slot="list-group-label">
          {label}
        </span>
        <span className="shrink-0 text-muted-foreground text-xs tabular-nums" data-slot="list-group-count">
          {count}
        </span>
      </CollapsibleTrigger>
      <CollapsiblePanel>
        <ul aria-label={label} data-slot="list-group-content">
          <AnimatePresence initial={false}>{children}</AnimatePresence>
        </ul>
      </CollapsiblePanel>
    </Collapsible>
  );
}

export interface ListRowProps extends ItemProps, ItemIcon {
  /** What the icon says, for a screen reader. */
  iconLabel?: string;
  /** Work is running: the icon pulses. */
  live?: boolean;
}

export function ListRow({ code, icon: Icon, iconLabel, tone = "neutral", live = false, title, status, agent, age, href, onOpen, selected = false, className, ...item }: ListRowProps) {
  return (
    <motion.li
      {...item}
      animate={{ height: "auto", opacity: 1 }}
      className={cn("group/row scroll-mt-9 overflow-hidden border-b outline-none last:border-b-0", className)}
      data-selected={selected || undefined}
      data-slot="list-row"
      data-tone={tone}
      exit={{ height: 0, opacity: 0, transition: { duration: duration("fast"), ease: ease("out") } }}
      initial={{ height: 0, opacity: 0 }}
      transition={{ duration: duration("base"), ease: ease("out") }}
    >
      <a
        aria-current={selected || undefined}
        className="focus-ring-inset relative flex h-10 w-full items-center gap-3 px-4 text-left transition-colors hover:bg-fill-hover/60 focus-visible:bg-fill-selected active:bg-fill-pressed group-data-active/row:bg-fill-selected group-data-selected/row:bg-fill-selected @3xl:h-9 @3xl:px-5"
        data-slot="list-row-link"
        href={href}
        onClick={openOnPlainClick(onOpen)}
      >
        <span
          aria-hidden
          className="absolute inset-y-0 left-0 hidden w-0.5 bg-primary group-data-active/row:block group-data-selected/row:block"
          data-slot="list-row-indicator"
        />
        <span className="hidden w-20 shrink-0 truncate font-mono text-muted-foreground text-xs @md:block" data-slot="list-row-code">
          {code}
        </span>
        <Icon
          aria-hidden={iconLabel ? undefined : true}
          aria-label={iconLabel}
          className={cn("size-3.5 shrink-0", ICON_TONE[tone], live && "animate-pulse")}
          data-slot="list-row-icon"
          data-tone={tone}
          role={iconLabel ? "img" : undefined}
        />
        <span className="min-w-0 flex-1 truncate text-row" data-slot="list-row-title">
          {title}
        </span>
        {/* In the narrowest list only the dot stays, so the title keeps the room; a screen reader still gets the words. */}
        {status ? (
          <StatusBadge className="max-w-[40%] @max-3xs:border-transparent @max-3xs:px-0 @max-3xs:[&>span:last-child]:sr-only @md:max-w-40" status={status} />
        ) : null}
        <span className="hidden w-40 shrink-0 truncate text-right text-muted-foreground text-xs @3xl:block" data-slot="list-row-agent">
          {agent}
        </span>
        <span className="hidden w-8 shrink-0 text-right text-muted-foreground text-xs tabular-nums @xl:block" data-slot="list-row-age">
          {age}
        </span>
      </a>
    </motion.li>
  );
}
