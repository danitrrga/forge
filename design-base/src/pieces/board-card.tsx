// copied-from: ski043/marshal-factory-v2 apps/web/src/components/board/board-card.tsx @641b310ada40535c1968960d925a7ab44d2f217a, with: plain
// props in place of a job, the suite's Badge and motion tokens, and no clipping, which hid the arrival ring
import { GitPullRequestIcon, ListChecksIcon } from "lucide-react";
import { motion } from "motion/react";
import { useId } from "react";
import { duration, ease, spring } from "@/lib/motion";
import { TONE, type Tone } from "@/lib/tones";
import { cn } from "@/lib/utils";
import { type ItemProps, openOnPlainClick, StatusBadge } from "./_item";

export interface BoardCardProps extends ItemProps {
  /** A mark beside the status, as in `3/4`; the label says it in words, in the card's tooltip and to a screen reader. */
  checks?: { count: string; label: string; tone?: Tone };
  /** Its own link on the card, as in `#862`. */
  pullRequest?: { label: string; href: string };
  /** The quiet last detail, first to give way. */
  meta?: string;
  /** It just moved here: a ring fades out around it. */
  arrived?: boolean;
}

/** An `li` for a BoardColumn. In a Board it travels to its new column by its `code`. */
export function BoardCard({ code, title, status, agent, age, checks, pullRequest, meta, href, onOpen, selected = false, arrived = false, className, ...item }: BoardCardProps) {
  const titleId = useId();
  const detailed = Boolean(status || checks || pullRequest || meta || age);
  // The link covers the card, so nothing under it can have a tooltip of its own.
  const words = [status?.label, checks?.label].filter(Boolean).join(" · ");
  return (
    <motion.li
      {...item}
      animate={{ opacity: 1, scale: 1 }}
      className={cn(
        "focus-ring relative flex min-w-0 shrink-0 scroll-my-2 list-none flex-col gap-2 rounded-lg border bg-card p-2.5 text-left transition-[background-color,border-color,scale] hover:bg-fill-hover/40 active:scale-(--press-scale) motion-reduce:active:scale-100 data-selected:bg-fill-selected data-active:ring data-active:ring-ring data-active:ring-offset-(length:--border-width) data-active:ring-offset-background",
        className,
      )}
      data-selected={selected || undefined}
      data-slot="board-card"
      exit={{ opacity: 0, scale: 0.97, transition: { duration: duration("fast"), ease: ease("out") } }}
      initial={{ opacity: 0, scale: 0.97 }}
      layout
      layoutId={code}
      transition={{ layout: spring("move"), default: { duration: duration("base"), ease: ease("out") } }}
    >
      {/* As in a ListRow: the fill and this bar are the open item, the ring alone is the keyboard's place. */}
      {selected ? <span aria-hidden className="pointer-events-none absolute inset-y-2.5 -left-(--border-width) w-0.5 rounded-pill bg-primary" data-slot="board-card-indicator" /> : null}
      {arrived ? (
        <motion.span
          animate={{ opacity: 0 }}
          aria-hidden
          className="pointer-events-none absolute -inset-(--border-width) rounded-lg ring ring-foreground/20"
          data-slot="board-card-arrival"
          initial={{ opacity: 1 }}
          transition={{ duration: duration("arrival"), ease: ease("out") }}
        />
      ) : null}
      <a
        aria-current={selected || undefined}
        aria-labelledby={titleId}
        className="focus-ring absolute inset-0 rounded-lg"
        data-slot="board-card-link"
        href={href}
        onClick={openOnPlainClick(onOpen)}
        title={words || undefined}
      />
      <span className="flex min-w-0 items-center gap-2 text-muted-foreground text-xs" data-slot="board-card-header">
        <span className="shrink-0 font-mono" data-slot="board-card-code">
          {code}
        </span>
        <span className="ms-auto truncate" data-slot="board-card-agent">
          {agent}
        </span>
      </span>
      <span className="wrap-break-word line-clamp-2" data-slot="board-card-title" id={titleId}>
        {title}
      </span>
      {/* One line at every width: the meta text gives way first, then the status, so the age never wraps or leaves the card. */}
      {detailed ? (
        <span className="flex min-w-0 items-center gap-2 text-muted-foreground text-xs" data-slot="board-card-footer">
          {status ? <StatusBadge className="pointer-events-none max-w-[65%] shrink" status={status} /> : null}
          {checks ? (
            <span
              className={cn("inline-flex shrink-0 items-center gap-0.5 tabular-nums", TONE[checks.tone ?? "neutral"].text)}
              data-slot="board-card-checks"
              data-tone={checks.tone ?? "neutral"}
            >
              <ListChecksIcon aria-hidden className="size-3" />
              <span aria-hidden>{checks.count}</span>
              <span className="sr-only">{checks.label}</span>
            </span>
          ) : null}
          {pullRequest ? (
            <a
              className="focus-ring relative z-10 inline-flex shrink-0 items-center gap-0.5 rounded-2xs text-foreground underline-offset-2 hover:underline"
              data-slot="board-card-pull-request"
              href={pullRequest.href}
            >
              <GitPullRequestIcon aria-hidden className="size-3" />
              {pullRequest.label}
            </a>
          ) : null}
          <span className="ms-auto min-w-0 shrink-1000 truncate font-mono text-2xs text-faint-foreground" data-slot="board-card-meta">
            {meta}
          </span>
          <span className="shrink-0 tabular-nums" data-slot="board-card-age">
            {age}
          </span>
        </span>
      ) : null}
    </motion.li>
  );
}
