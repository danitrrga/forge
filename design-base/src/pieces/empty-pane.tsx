// copied-from: ski043/marshal-factory-v2 apps/web/src/components/empty-pane.tsx @641b310ada40535c1968960d925a7ab44d2f217a, with: a `tone` for an
// error, which is also announced, and the suite's sizes
import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { TONE, type Tone } from "@/lib/tones";
import { cn } from "@/lib/utils";

export interface EmptyPaneProps {
  icon: LucideIcon;
  /** Names what is missing or what went wrong, as in `No jobs match`. */
  title: string;
  /** One line that says how it fills, or what to do. */
  body?: ReactNode;
  /** The way out: one or two Buttons. */
  action?: ReactNode;
  /** `destructive` for a thing that failed. */
  tone?: Tone;
  /** `default` fills a page or a pane, `sm` sits inside a card or a list. */
  size?: "sm" | "default";
  className?: string;
}

export function EmptyPane({ icon: Icon, title, body, action, tone = "neutral", size = "default", className }: EmptyPaneProps) {
  return (
    <div
      className={cn("flex w-full flex-col items-center justify-center text-center", size === "default" ? "h-full flex-1 px-6 py-16" : "px-4 py-8", className)}
      data-size={size}
      data-slot="empty-pane"
      data-tone={tone}
      role={tone === "destructive" ? "alert" : undefined}
    >
      <span className={cn("flex size-10 items-center justify-center rounded-xl border bg-card shadow-raised", TONE[tone].text)} data-slot="empty-pane-icon" data-tone={tone}>
        <Icon aria-hidden className="size-5" />
      </span>
      <p className="mt-4 text-balance font-medium text-foreground text-sm" data-slot="empty-pane-title">
        {title}
      </p>
      {body ? (
        <p className="mt-1 max-w-xs text-pretty text-muted-foreground text-xs" data-slot="empty-pane-body">
          {body}
        </p>
      ) : null}
      {action ? (
        <div className="mt-4 flex flex-wrap justify-center gap-2" data-slot="empty-pane-action">
          {action}
        </div>
      ) : null}
    </div>
  );
}
