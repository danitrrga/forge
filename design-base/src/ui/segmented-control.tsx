// referent: cosscom/ui apps/ui/registry/default/ui/segmented-control.tsx @30e2d2bc4fdfa71087dd9d14cb309323023e7fd2, rebuilt on Base UI's toggle
// group for the arrow keys; the moving thumb is motion's shared layout, as in marshal's list and board switch
import { Toggle } from "@base-ui/react/toggle";
import { ToggleGroup } from "@base-ui/react/toggle-group";
import type { LucideIcon } from "lucide-react";
import { LayoutGroup, MotionConfig, motion } from "motion/react";
import { useId } from "react";
import { spring } from "@/lib/motion";
import { cn } from "@/lib/utils";

const SIZE = {
  sm: "h-7.5 px-[calc(--spacing(2)-var(--border-width))] sm:h-6.5",
  default: "h-8.5 px-[calc(--spacing(2.5)-var(--border-width))] sm:h-7.5",
  lg: "h-9.5 px-[calc(--spacing(3)-var(--border-width))] sm:h-8.5",
} as const;

export interface SegmentedOption<T extends string> {
  value: T;
  label: string;
  icon?: LucideIcon;
  disabled?: boolean;
}

export interface SegmentedControlProps<T extends string> {
  /** What is being chosen, for a screen reader. */
  label: string;
  options: readonly SegmentedOption<T>[];
  value: T;
  onValueChange: (value: T) => void;
  size?: keyof typeof SIZE;
  disabled?: boolean;
  className?: string;
}

/** One of a few views, always exactly one. Tab reaches it, the arrows move in it, Enter or Space chooses. */
export function SegmentedControl<T extends string>({ label, options, value, onValueChange, size = "default", disabled, className }: SegmentedControlProps<T>) {
  const group = useId();
  return (
    <MotionConfig reducedMotion="user">
      <LayoutGroup id={group}>
        <ToggleGroup
          aria-label={label}
          className={cn("flex w-fit max-w-full items-center gap-0.5 rounded-lg bg-muted p-0.5", className)}
          data-size={size}
          data-slot="segmented-control"
          disabled={disabled}
          // Pressing the chosen one again empties the group; one of them always stays chosen.
          onValueChange={([next]) => next !== undefined && onValueChange(next as T)}
          value={[value]}
        >
          {options.map(({ value: option, label: text, icon: Icon, disabled: off }) => (
            <Toggle
              className={cn(
                "focus-ring relative inline-flex min-w-0 select-none items-center justify-center rounded-md border border-transparent font-medium text-base text-muted-foreground transition-colors hover:text-foreground disabled:pointer-events-none disabled:opacity-(--opacity-disabled) data-pressed:text-foreground sm:text-sm",
                SIZE[size],
              )}
              data-slot="segmented-control-item"
              disabled={off}
              key={option}
              value={option}
            >
              {option === value ? (
                <motion.span
                  aria-hidden
                  className="absolute -inset-(--border-width) rounded-md bg-background shadow-raised dark:bg-input"
                  data-slot="segmented-control-thumb"
                  layoutId="thumb"
                  transition={spring("move")}
                />
              ) : null}
              <span className="relative flex min-w-0 items-center gap-1.5">
                {Icon ? <Icon aria-hidden className="-ms-0.5 size-4 shrink-0 opacity-80" data-slot="segmented-control-icon" /> : null}
                <span className="truncate" data-slot="segmented-control-label">
                  {text}
                </span>
              </span>
            </Toggle>
          ))}
        </ToggleGroup>
      </LayoutGroup>
    </MotionConfig>
  );
}
