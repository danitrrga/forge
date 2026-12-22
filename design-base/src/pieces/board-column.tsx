// copied-from: ski043/marshal-factory-v2 apps/web/src/components/board/{column.tsx,board.tsx} @641b310ada40535c1968960d925a7ab44d2f217a, with:
// plain props in place of stages, the cards as children, loading cards, a placeholder, and an `action` in place of `Show all`
import { AnimatePresence, LayoutGroup, MotionConfig } from "motion/react";
import { Children, type ReactNode, useId } from "react";
import { ICON_TONE } from "@/lib/tones";
import { cn } from "@/lib/utils";
import { Skeleton } from "@/ui/skeleton";
import type { ItemIcon } from "./_item";

export interface BoardProps {
  /** What the board shows, for a screen reader. */
  label: string;
  /** BoardColumns. */
  children: ReactNode;
  className?: string;
}

/** Columns side by side that scroll sideways when they do not fit. On a phone one column fills most of the width and snaps. */
export function Board({ label, children, className }: BoardProps) {
  return (
    <section
      aria-label={label}
      className={cn("flex min-h-0 min-w-0 flex-1 snap-x snap-mandatory divide-x overflow-x-auto text-sm [scrollbar-width:thin] sm:snap-none", className)}
      data-slot="board"
    >
      <MotionConfig reducedMotion="user">
        <LayoutGroup id={useId()}>{children}</LayoutGroup>
      </MotionConfig>
    </section>
  );
}

export interface BoardColumnProps extends ItemIcon {
  label: string;
  /** Ready to print, as in `3` or `20 of 41`. */
  count?: string | number;
  /** Skeleton cards in place of the cards. */
  loading?: boolean;
  /** What shows with no cards: a short line, or an EmptyPane for a column that failed. */
  placeholder?: ReactNode;
  /** After the last card, as a Button that shows the rest. */
  action?: ReactNode;
  /** BoardCards. */
  children?: ReactNode;
  className?: string;
}

export function BoardColumn({ label, icon: Icon, tone = "neutral", count, loading = false, placeholder, action, children, className }: BoardColumnProps) {
  const empty = Children.toArray(children).length === 0;
  return (
    <section
      aria-busy={loading || undefined}
      aria-label={label}
      className={cn("flex min-h-0 w-[85%] shrink-0 snap-start flex-col gap-1.5 p-2 sm:w-auto sm:min-w-64 sm:max-w-sm sm:flex-1 sm:basis-0", className)}
      data-slot="board-column"
      data-tone={tone}
    >
      <header className="flex h-8 shrink-0 items-center gap-2 px-2" data-slot="board-column-header">
        <Icon aria-hidden className={cn("size-3.5 shrink-0", ICON_TONE[tone])} data-slot="board-column-icon" data-tone={tone} />
        <h2 className="truncate font-medium" data-slot="board-column-label">
          {label}
        </h2>
        <span className="shrink-0 text-muted-foreground text-xs tabular-nums" data-slot="board-column-count">
          {count}
        </span>
      </header>
      {empty && !loading && placeholder ? (
        <div className="px-2 text-faint-foreground text-xs" data-slot="board-column-placeholder">
          {placeholder}
        </div>
      ) : null}
      {/* popLayout takes a leaving card out of flow; `relative` keeps it inside the column instead of widening the page. */}
      <ul
        className="relative -m-2 flex min-h-0 flex-1 flex-col gap-1.5 overflow-y-auto overscroll-y-contain p-2 [scrollbar-width:thin]"
        data-slot="board-column-content"
      >
        {loading ? (
          ["w-4/5", "w-1/2", "w-3/5"].map((width) => <LoadingCard key={width} width={width} />)
        ) : (
          <AnimatePresence initial={false} mode="popLayout">
            {children}
          </AnimatePresence>
        )}
        {action && !loading ? (
          <li className="flex flex-col" data-slot="board-column-action">
            {action}
          </li>
        ) : null}
      </ul>
    </section>
  );
}

function LoadingCard({ width }: { width: string }) {
  return (
    <li className="flex shrink-0 flex-col gap-2 rounded-lg border bg-card p-2.5" data-slot="board-column-skeleton">
      <div className="flex h-4 items-center justify-between gap-3">
        <Skeleton className="h-3 w-20" />
        <Skeleton className="h-3 w-16" />
      </div>
      <div className="flex h-5 items-center">
        <Skeleton className={cn("h-3.5", width)} />
      </div>
      <div className="flex h-5 items-center justify-between">
        <Skeleton className="h-5 w-20 rounded-pill" />
        <Skeleton className="h-3 w-6" />
      </div>
    </li>
  );
}
