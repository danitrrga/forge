// copied-from: ski043/marshal-factory-v2 apps/web/src/components/kit/stats.tsx @641b310ada40535c1968960d925a7ab44d2f217a, with: the suite's tones,
// a loading state, and a second layout in rows, after Stats in job/replay/run-replay.tsx
import { Children, createContext, type ReactNode, useContext } from "react";
import { TONE, type Tone } from "@/lib/tones";
import { cn } from "@/lib/utils";
import { Skeleton } from "@/ui/skeleton";

type StatsLayout = "grid" | "rows";

const Layout = createContext<StatsLayout>("grid");

export interface StatProps {
  label: string;
  /** Ready to print, or a Roll. */
  value: ReactNode;
  /** A quiet line under the value, in the grid only. */
  hint?: ReactNode;
  tone?: Tone;
  loading?: boolean;
}

/** One figure of a StatsStrip. */
export function Stat({ label, value, hint, tone = "neutral", loading = false }: StatProps) {
  const color = tone === "neutral" ? "text-foreground" : TONE[tone].text;
  if (useContext(Layout) === "rows") {
    return (
      <div aria-busy={loading || undefined} className="flex min-w-0 items-center justify-between gap-3 text-xs" data-slot="stat" data-tone={tone}>
        <dt className="shrink-0 text-muted-foreground" data-slot="stat-label">
          {label}
        </dt>
        <dd className={cn("truncate font-medium tabular-nums", color)} data-slot="stat-value">
          {loading ? <Skeleton className="h-3 w-12" /> : value}
        </dd>
      </div>
    );
  }
  return (
    <div aria-busy={loading || undefined} className="min-w-0 bg-background px-4 py-3.5" data-slot="stat" data-tone={tone}>
      <dt className="truncate text-muted-foreground text-xs" data-slot="stat-label">
        {label}
      </dt>
      <dd className={cn("mt-0.5 truncate font-semibold text-xl tabular-nums tracking-title", color)} data-slot="stat-value">
        {loading ? <Skeleton className="my-1 h-5 w-20" /> : value}
      </dd>
      {hint ? (
        <dd className="mt-0.5 truncate text-faint-foreground text-xs tabular-nums" data-slot="stat-hint">
          {loading ? <Skeleton className="my-0.5 h-3 w-16" /> : hint}
        </dd>
      ) : null}
    </div>
  );
}

// Static strings so Tailwind sees every class it must generate.
const WIDE_COLUMNS = ["@2xl:grid-cols-1", "@2xl:grid-cols-2", "@2xl:grid-cols-3", "@2xl:grid-cols-4", "@2xl:grid-cols-5", "@2xl:grid-cols-6"] as const;

export interface StatsStripProps {
  /** What the figures are about, for a screen reader. */
  label: string;
  /** `grid`: hairlines between big figures, one column in the narrowest place, two in a narrow one, one row of up to six in a wide one. `rows`: label left, value right. */
  layout?: StatsLayout;
  /** Stats. */
  children: ReactNode;
  className?: string;
}

export function StatsStrip({ label, layout = "grid", children, className }: StatsStripProps) {
  const count = Math.min(Children.toArray(children).length, WIDE_COLUMNS.length);
  return (
    <Layout value={layout}>
      {layout === "rows" ? (
        <dl aria-label={label} className={cn("flex min-w-0 flex-col gap-1.5 border-t pt-3", className)} data-slot="stats-strip">
          {children}
        </dl>
      ) : (
        <div className={cn("@container border-y", className)} data-slot="stats-strip">
          {/* The gap shows the border colour behind the cells, so the hairlines meet at any number of columns. */}
          <dl
            aria-label={label}
            className={cn("grid gap-(--border-width) bg-border @3xs:grid-cols-2 @3xs:[&>:last-child:nth-child(odd)]:col-span-2 @2xl:[&>:last-child:nth-child(odd)]:col-span-1", WIDE_COLUMNS[count - 1])}
            data-slot="stats-strip-content"
          >
            {children}
          </dl>
        </div>
      )}
    </Layout>
  );
}
