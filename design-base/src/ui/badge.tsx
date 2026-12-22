// copied-from: cosscom/ui apps/ui/registry/default/ui/badge.tsx @30e2d2bc4fdfa71087dd9d14cb309323023e7fd2, with: a `tone` prop in place of
// the tone variants, `dot`, `icon` and `loading`, a pill shape, and marshal's hairline status pill as the outline look
import { mergeProps } from "@base-ui/react/merge-props";
import { useRender } from "@base-ui/react/use-render";
import { cva } from "class-variance-authority";
import type { LucideIcon } from "lucide-react";
import { TONE, type Tone } from "@/lib/tones";
import { cn } from "@/lib/utils";
import { Spinner } from "./spinner";

const badgeVariants = cva(
  "focus-ring relative inline-flex min-w-0 max-w-full shrink-0 items-center justify-center whitespace-nowrap rounded-pill border border-transparent transition-[color,background-color,box-shadow] disabled:pointer-events-none disabled:opacity-(--opacity-disabled) [&_svg]:pointer-events-none [&_svg]:shrink-0 [button&,a&]:pointer-coarse:after:absolute [button&,a&]:pointer-coarse:after:size-full [button&,a&]:pointer-coarse:after:min-h-11 [button&,a&]:pointer-coarse:after:min-w-11",
  {
    variants: {
      size: {
        default: "h-5.5 min-w-5.5 gap-1.5 px-2 text-xs sm:h-5 sm:min-w-5 sm:text-2xs [&_svg]:size-3",
        sm: "h-5 min-w-5 gap-1 px-1.5 text-2xs sm:h-4 sm:min-w-4 sm:text-3xs [&_svg]:size-2.5",
        lg: "h-6.5 min-w-6.5 gap-1.5 px-2.5 text-sm sm:h-6 sm:min-w-6 sm:text-xs [&_svg]:size-3.5",
      },
      variant: {
        default: "font-medium [button&,a&]:hover:opacity-90",
        secondary: "font-medium [button&,a&]:hover:bg-current/(--tint-hover)",
        outline: "border-border [button&,a&]:hover:bg-fill-hover",
      },
    },
  },
);

type BadgeVariant = "default" | "secondary" | "outline";

export interface BadgeProps extends useRender.ComponentProps<"span"> {
  variant?: BadgeVariant;
  /** Without one, the `default` variant is primary and the others neutral. */
  tone?: Tone;
  size?: "sm" | "default" | "lg";
  /** A dot in the tone's colour before the label. In the outline look the dot carries the tone and the text stays quiet. */
  dot?: boolean;
  icon?: LucideIcon;
  /** A spinner in the place of the dot or the icon while the work runs. */
  loading?: boolean;
}

function toneClass(variant: BadgeVariant, tone: Tone, marked: boolean): string {
  if (variant === "default") return TONE[tone].solid;
  if (variant === "secondary") return TONE[tone].tint;
  return TONE[marked ? "neutral" : tone].text;
}

export function Badge({
  className,
  variant = "default",
  tone = variant === "default" ? "primary" : "neutral",
  size = "default",
  dot = false,
  icon: Icon,
  loading = false,
  render,
  children,
  ...props
}: BadgeProps) {
  const defaultProps = {
    "aria-busy": loading || undefined,
    children: (
      <>
        {loading ? <Spinner label={null} /> : null}
        {dot && !loading ? <span aria-hidden className={cn("size-1.5 shrink-0 rounded-circle", variant === "default" ? "bg-current" : TONE[tone].dot)} data-slot="badge-dot" /> : null}
        {Icon && !loading ? <Icon aria-hidden data-slot="badge-icon" /> : null}
        <span className="truncate" data-slot="badge-label">
          {children}
        </span>
      </>
    ),
    className: cn(badgeVariants({ size, variant }), toneClass(variant, tone, dot || loading), className),
    "data-size": size,
    "data-slot": "badge",
    "data-tone": tone,
    "data-variant": variant,
  };
  return useRender({ defaultTagName: "span", props: mergeProps<"span">(defaultProps, props), render });
}
