// copied-from: cosscom/ui apps/ui/registry/default/ui/input.tsx @30e2d2bc4fdfa71087dd9d14cb309323023e7fd2, with: the box that input.tsx and
// textarea.tsx share taken out, and the suite's tokens
import { cn } from "@/lib/utils";

export type ControlSize = "sm" | "default" | "lg";

/**
 * The box around a text control: border, fill, focus, error and disabled. The control inside has none of its own. High-contrast
 * mode drops the ring and the border's colour, so there `outline-hidden` draws an outline around the box, on focus only.
 */
export const controlBox = (className?: string) =>
  cn(
    "relative w-full rounded-lg border border-input bg-background text-base shadow-raised ring-ring/24 transition-[border-color,box-shadow] not-dark:bg-clip-padding before:pointer-events-none before:absolute before:inset-0 before:rounded-[calc(var(--radius-lg)-var(--border-width))] sm:text-sm dark:bg-input/32",
    "not-has-disabled:not-has-focus-visible:not-has-aria-invalid:before:shadow-edge has-focus-visible:border-ring has-focus-visible:outline-hidden has-focus-visible:ring has-[:disabled,:focus-visible,[aria-invalid]]:shadow-none has-disabled:opacity-(--opacity-disabled)",
    "has-aria-invalid:border-destructive/64 has-focus-visible:has-aria-invalid:border-destructive has-focus-visible:has-aria-invalid:ring-destructive/24",
    className,
  );

export const controlText = "w-full min-w-0 rounded-[inherit] text-foreground outline-none placeholder:text-muted-foreground/72 disabled:cursor-not-allowed";
