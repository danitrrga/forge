// copied-from: cosscom/ui apps/ui/registry/default/ui/input.tsx @30e2d2bc4fdfa71087dd9d14cb309323023e7fd2, with: the suite's tokens, the box in
// _control.ts, and without the unstyled, native, file and numeric-size forms
import { Input as InputPrimitive } from "@base-ui/react/input";
import type { RefAttributes } from "react";
import { cn } from "@/lib/utils";
import { type ControlSize, controlBox, controlText } from "./_control";

const SIZE: Readonly<Record<ControlSize, string>> = {
  sm: "h-7.5 px-[calc(--spacing(2.5)-var(--border-width))] sm:h-6.5",
  default: "h-8.5 px-[calc(--spacing(3)-var(--border-width))] sm:h-7.5",
  lg: "h-9.5 px-[calc(--spacing(3)-var(--border-width))] sm:h-8.5",
};

export type InputProps = Omit<InputPrimitive.Props & RefAttributes<HTMLInputElement>, "size" | "className"> & {
  size?: ControlSize;
  className?: string;
};

/** `aria-invalid` shows the error look; the message beside it is the page's. */
export function Input({ className, size = "default", ...props }: InputProps) {
  return (
    <span className={controlBox(cn("inline-flex", className))} data-size={size} data-slot="input-control">
      <InputPrimitive
        className={cn(
          controlText,
          SIZE[size],
          "autofill:bg-clip-text autofill:[-webkit-text-fill-color:var(--foreground)] [&::-webkit-search-cancel-button]:appearance-none",
        )}
        data-slot="input"
        {...props}
      />
    </span>
  );
}
