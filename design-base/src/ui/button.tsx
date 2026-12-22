// copied-from: cosscom/ui apps/ui/registry/default/ui/button.tsx @30e2d2bc4fdfa71087dd9d14cb309323023e7fd2, with: a `tone` prop in place
// of the destructive variants, the suite's tokens, no xl sizes, and a loading state that hides the label without a colour of its own
import { mergeProps } from "@base-ui/react/merge-props";
import { useRender } from "@base-ui/react/use-render";
import { cva } from "class-variance-authority";
import type { MouseEvent } from "react";
import { TONE, type Tone } from "@/lib/tones";
import { cn } from "@/lib/utils";
import { Spinner } from "./spinner";

// A button in a `<fieldset disabled>` is :disabled with no aria-disabled, and one that is loading the other way round, so both are named.
const buttonVariants = cva(
  "focus-ring relative inline-flex shrink-0 select-none items-center justify-center gap-2 whitespace-nowrap rounded-lg border border-transparent font-medium text-base transition-[color,background-color,border-color,box-shadow] before:pointer-events-none before:absolute before:inset-0 before:rounded-[calc(var(--radius-lg)-var(--border-width))] disabled:pointer-events-none disabled:opacity-(--opacity-disabled) aria-busy:cursor-default aria-disabled:not-aria-busy:pointer-events-none aria-disabled:opacity-(--opacity-disabled) pointer-coarse:after:absolute pointer-coarse:after:size-full pointer-coarse:after:min-h-11 pointer-coarse:after:min-w-11 sm:text-sm [&_svg:not([class*='opacity-'])]:opacity-80 [&_svg:not([class*='size-'])]:size-4.5 sm:[&_svg:not([class*='size-'])]:size-4 [&_svg]:pointer-events-none [&_svg]:-mx-0.5 [&_svg]:shrink-0",
  {
    variants: {
      size: {
        default: "h-9 px-[calc(--spacing(3)-var(--border-width))] sm:h-8",
        sm: "h-8 gap-1.5 px-[calc(--spacing(2.5)-var(--border-width))] sm:h-7",
        lg: "h-10 px-[calc(--spacing(3.5)-var(--border-width))] sm:h-9",
        icon: "size-9 sm:size-8",
        "icon-xs":
          "size-7 rounded-md before:rounded-[calc(var(--radius-md)-var(--border-width))] sm:size-6 [&_svg:not([class*='size-'])]:size-4 sm:[&_svg:not([class*='size-'])]:size-3.5",
        "icon-sm": "size-8 sm:size-7",
        "icon-lg": "size-10 sm:size-9",
      },
      variant: {
        default:
          "shadow-raised not-disabled:not-aria-disabled:inset-shadow-shine hover:opacity-90 active:inset-shadow-dent active:shadow-none disabled:shadow-none aria-disabled:shadow-none data-pressed:inset-shadow-dent",
        secondary: "hover:bg-current/(--tint-hover) active:bg-current/(--tint-pressed) data-pressed:bg-current/(--tint-pressed)",
        outline:
          "border-input bg-popover shadow-raised not-dark:bg-clip-padding not-disabled:not-aria-disabled:not-active:not-data-pressed:before:shadow-edge hover:bg-fill-hover active:shadow-none disabled:shadow-none aria-disabled:shadow-none data-pressed:bg-fill-selected data-pressed:shadow-none dark:bg-input/32 dark:data-pressed:bg-input/64 dark:hover:bg-input/64",
        ghost: "hover:bg-current/(--tint-rest) active:bg-current/(--tint-hover) data-pressed:bg-current/(--tint-rest)",
        link: "underline-offset-4 hover:underline data-pressed:underline",
      },
    },
  },
);

type ButtonVariant = "default" | "secondary" | "outline" | "ghost" | "link";

function toneClass(variant: ButtonVariant, tone: Tone): string {
  if (variant === "default") return TONE[tone].solid;
  if (variant === "secondary") return TONE[tone].tint;
  if (tone === "neutral") return "text-foreground";
  return cn(TONE[tone].text, variant === "outline" && "hover:border-current/32");
}

export interface ButtonProps extends useRender.ComponentProps<"button"> {
  variant?: ButtonVariant;
  /** Without one, the `default` variant is primary and the others neutral. */
  tone?: Tone;
  size?: "sm" | "default" | "lg" | "icon" | "icon-xs" | "icon-sm" | "icon-lg";
  /** The button keeps the focus while it waits, and does nothing. It still takes the pointer, or a second click would focus what lies under it. */
  loading?: boolean;
}

function stop(event: MouseEvent) {
  event.preventDefault();
  event.stopPropagation();
}

/** `render={<a href="…" />}` makes it a link that looks like a button. */
export function Button({
  className,
  variant = "default",
  tone = variant === "default" ? "primary" : "neutral",
  size = "default",
  render,
  children,
  loading = false,
  disabled = false,
  ...props
}: ButtonProps) {
  const off = loading || disabled;
  const defaultProps = {
    "aria-busy": loading || undefined,
    "aria-disabled": off || undefined,
    children: (
      <>
        <span className={cn("contents", loading && "text-transparent")} data-slot="button-label">
          {children}
        </span>
        {loading ? <Spinner className="absolute" /> : null}
      </>
    ),
    className: cn(buttonVariants({ size, variant }), toneClass(variant, tone), className),
    "data-size": size,
    "data-slot": "button",
    "data-tone": tone,
    "data-variant": variant,
    // Neither a link nor a button that must keep its focus can use the native `disabled`, so a click that still arrives goes nowhere.
    ...(off ? { onClickCapture: stop } : {}),
    // A link out of use leaves the tab order, as a button does by itself.
    ...(render ? (disabled ? { tabIndex: -1 } : {}) : { disabled, type: "button" as const }),
  };
  return useRender({ defaultTagName: "button", props: mergeProps<"button">(defaultProps, props), render });
}
