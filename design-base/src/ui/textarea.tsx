// copied-from: cosscom/ui apps/ui/registry/default/ui/textarea.tsx @30e2d2bc4fdfa71087dd9d14cb309323023e7fd2, with: the suite's tokens, the box
// in _control.ts, and without the unstyled and numeric-size forms
import { Field as FieldPrimitive } from "@base-ui/react/field";
import { mergeProps } from "@base-ui/react/merge-props";
import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";
import { type ControlSize, controlBox, controlText } from "./_control";

const SIZE: Readonly<Record<ControlSize, string>> = {
  sm: "min-h-19.5 px-[calc(--spacing(2.5)-var(--border-width))] py-[calc(--spacing(1)-var(--border-width))] sm:min-h-16.5",
  default: "min-h-20.5 px-[calc(--spacing(3)-var(--border-width))] py-[calc(--spacing(1.5)-var(--border-width))] sm:min-h-17.5",
  lg: "min-h-21.5 px-[calc(--spacing(3)-var(--border-width))] py-[calc(--spacing(2)-var(--border-width))] sm:min-h-18.5",
};

export interface TextareaProps extends ComponentProps<"textarea"> {
  size?: ControlSize;
}

/** It grows with its text. `aria-invalid` shows the error look; the message beside it is the page's. */
export function Textarea({ className, size = "default", ref, ...props }: TextareaProps) {
  return (
    <span className={controlBox(cn("inline-grid", className))} data-size={size} data-slot="textarea-control">
      <FieldPrimitive.Control
        defaultValue={props.defaultValue}
        disabled={props.disabled}
        id={props.id}
        name={props.name}
        ref={ref}
        render={(defaultProps: ComponentProps<"textarea">) => (
          <textarea className={cn(controlText, "field-sizing-content", SIZE[size])} data-slot="textarea" {...mergeProps<"textarea">(defaultProps, props)} />
        )}
        value={props.value}
      />
    </span>
  );
}
