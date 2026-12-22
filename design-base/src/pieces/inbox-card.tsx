// referent: ski043/marshal-factory-v2 apps/web/src/components/inbox/{inbox-request.tsx,inbox-meta.ts} @641b310ada40535c1968960d925a7ab44d2f217a,
// Frame and ActionButton: plain props in place of his item kinds and server actions, the suite's Button and tones, and its own keys
import type { LucideIcon } from "lucide-react";
import { type KeyboardEvent as ReactKeyboardEvent, type ReactNode, useEffect, useId, useRef } from "react";
import { KEYS, type KeyToken, keyLabel, pressedKey } from "@/lib/shortcuts";
import { TONE, type Tone } from "@/lib/tones";
import { insideLayer, isTyping } from "@/lib/use-list-keys";
import { cn } from "@/lib/utils";
import { Button, type ButtonProps } from "@/ui/button";
import { Kbd } from "@/ui/kbd";
import { openOnPlainClick } from "./_item";

export interface InboxAction {
  label: string;
  onAct: () => void;
  /** `yes` does what the card proposes, `no` dismisses it. */
  shortcut?: "yes" | "no";
  icon?: LucideIcon;
  variant?: ButtonProps["variant"];
  tone?: Tone;
  /** It is being sent: every other control of the card waits. */
  loading?: boolean;
  disabled?: boolean;
}

export interface InboxCardProps {
  icon: LucideIcon;
  tone?: Tone;
  /** Why it is here, in a few words, as in `Would merge`. */
  reason: string;
  /** Where it comes from, after the reason. */
  source?: string;
  title: string;
  href?: string;
  /** Called on a plain click on the title. A click with a modifier follows `href`, as any link does. */
  onOpen?: () => void;
  /** Ready to print, as in `6m`. */
  age?: string;
  /** The question, or the full sentence on why it waits. */
  body?: ReactNode;
  /** Ready answers: one click sends one. As with an action, `loading` says it is being sent, and the rest of the card waits. */
  choices?: readonly Pick<InboxAction, "label" | "onAct" | "loading">[];
  /** An answer box, or anything else the decision needs. */
  children?: ReactNode;
  /** The quiet line under the decision: a key, a pull request, a link. */
  meta?: ReactNode;
  /** The last one is the one the card proposes. */
  actions?: readonly InboxAction[];
  onLater?: () => void;
  /** What went wrong with the last action or answer. */
  error?: string;
  /** Y, N and J act on this card. One card of a page has them. */
  keys?: boolean;
  className?: string;
}

const LATER = KEYS.inbox.later.keys[0];

/** One decision. Its keys do nothing while someone types, inside a dialog or a menu, or while an action is being sent. */
export function InboxCard({ icon: Icon, tone = "neutral", reason, source, title, href, onOpen, age, body, choices = [], children, meta, actions = [], onLater, error, keys = false, className }: InboxCardProps) {
  const titleId = useId();
  const decides = actions.length > 0 || onLater !== undefined;
  const sending = [...choices, ...actions].some(({ loading }) => loading);

  const latest = useRef({ actions, onLater, sending });
  useEffect(() => {
    latest.current = { actions, onLater, sending };
  });
  useEffect(() => {
    if (!keys) return;
    const onKeyDown = (event: KeyboardEvent) => {
      const { actions: offered, onLater: later, sending: busy } = latest.current;
      if (event.defaultPrevented || event.repeat || event.isComposing || busy || isTyping(event.target) || insideLayer(event.target)) return;
      const pressed = (["yes", "no"] as const).find((name) => pressedKey(KEYS.inbox[name], event));
      const act = pressed ? offered.find((action) => action.shortcut === pressed && !action.disabled)?.onAct : pressedKey(KEYS.inbox.later, event) ? later : undefined;
      if (!act) return;
      event.preventDefault();
      act();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [keys]);

  // Escape gives the card its keys back.
  const leaveBox = (event: ReactKeyboardEvent) => {
    if (event.target instanceof HTMLElement && isTyping(event.target) && pressedKey(KEYS.inbox.leave, event)) event.target.blur();
  };

  return (
    <article
      aria-busy={sending || undefined}
      aria-labelledby={titleId}
      className={cn("@container min-w-0 rounded-xl border bg-card text-sm shadow-raised", className)}
      data-slot="inbox-card"
      data-tone={tone}
    >
      <div className="m-2 rounded-lg border bg-background p-3 @sm:p-4" data-slot="inbox-card-content">
        <div className="flex items-start gap-3" data-slot="inbox-card-header">
          <span aria-hidden className={cn("flex size-8 shrink-0 items-center justify-center rounded-circle", TONE[tone].tint)} data-slot="inbox-card-icon" data-tone={tone}>
            <Icon className="size-4" />
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate text-muted-foreground text-xs" data-slot="inbox-card-label">
              <span className="text-foreground">{reason}</span>
              {source ? (
                <>
                  {" · "}
                  <span className="font-mono">{source}</span>
                </>
              ) : null}
            </p>
            <h3 className="wrap-anywhere mt-0.5 text-pretty font-medium text-base sm:text-sm" data-slot="inbox-card-title" id={titleId}>
              {href ? (
                <a className="focus-ring rounded-2xs underline-offset-4 hover:underline" href={href} onClick={openOnPlainClick(onOpen)}>
                  {title}
                </a>
              ) : (
                title
              )}
            </h3>
          </div>
          <span className="shrink-0 font-mono text-muted-foreground text-xs tabular-nums" data-slot="inbox-card-age">
            {age}
          </span>
        </div>
        {body || choices.length > 0 || children ? (
          <div className="mt-3 flex flex-col gap-2.5" onKeyDown={leaveBox}>
            {body ? (
              <div className="wrap-anywhere whitespace-pre-wrap text-pretty rounded-md bg-muted px-3 py-2.5 text-base leading-text sm:text-xs" data-slot="inbox-card-body">
                {body}
              </div>
            ) : null}
            {choices.length > 0 ? (
              <div className="flex flex-col gap-1.5" data-slot="inbox-card-choices">
                {choices.map(({ label, onAct, loading }) => (
                  <Button
                    className="h-auto min-h-8 justify-start whitespace-normal py-1.5 text-left sm:h-auto"
                    disabled={sending && !loading}
                    key={label}
                    loading={loading}
                    onClick={onAct}
                    variant="outline"
                  >
                    {label}
                  </Button>
                ))}
              </div>
            ) : null}
            {children}
          </div>
        ) : null}
        {meta ? (
          <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-dashed pt-2.5 text-muted-foreground text-xs" data-slot="inbox-card-meta">
            {meta}
          </div>
        ) : null}
      </div>
      {decides || error ? (
        <div className="border-t px-3 py-2.5" data-slot="inbox-card-footer">
          {decides ? (
            <div className="flex flex-wrap items-center justify-end gap-1.5">
              {onLater ? <Act action={{ label: "Later", onAct: onLater, variant: "ghost" }} className="me-auto" disabled={sending} hint={keys ? LATER : undefined} /> : null}
              {/* In a narrow card the proposed action takes the room the others leave: a line of its own when there are several. */}
              {actions.map((action, index) => (
                <Act action={action} className={cn(index === actions.length - 1 && (index > 0 ? "@max-md:basis-full" : "@max-md:flex-1"), "@max-3xs:h-auto @max-3xs:min-h-9 @max-3xs:basis-full @max-3xs:whitespace-normal")} disabled={sending} hint={keys && action.shortcut ? KEYS.inbox[action.shortcut].keys[0] : undefined} key={action.label} />
              ))}
            </div>
          ) : null}
          <p className="not-first:mt-3 px-[calc(--spacing(2)+var(--border-width))] pb-0.5 text-destructive-foreground text-xs empty:hidden @sm:px-[calc(--spacing(3)+var(--border-width))]" data-slot="inbox-card-error" role="alert">
            {error}
          </p>
        </div>
      ) : null}
    </article>
  );
}

function Act({ action, hint, disabled, className }: { action: InboxAction; hint?: KeyToken; disabled: boolean; className?: string }) {
  const { label, onAct, icon: Icon, variant = "outline", tone, loading } = action;
  return (
    <Button aria-keyshortcuts={hint} className={className} disabled={!loading && (disabled || action.disabled)} loading={loading} onClick={onAct} tone={tone} variant={variant}>
      {Icon ? <Icon aria-hidden className="@max-md:hidden" /> : null}
      {label}
      {hint ? (
        <Kbd aria-hidden className="@max-md:hidden">
          {keyLabel(hint, "other")}
        </Kbd>
      ) : null}
    </Button>
  );
}
