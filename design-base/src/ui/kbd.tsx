// copied-from: cosscom/ui apps/ui/registry/default/ui/kbd.tsx @30e2d2bc4fdfa71087dd9d14cb309323023e7fd2, with: the suite's tokens, and a fill
// that follows the button it sits in
import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

export function Kbd({ className, ...props }: ComponentProps<"kbd">) {
  return (
    <kbd
      className={cn(
        "pointer-events-none inline-flex h-5 min-w-5 select-none items-center justify-center gap-1 rounded-xs bg-muted px-1 font-medium font-sans text-muted-foreground text-xs in-data-[variant=default]:bg-current/16 in-data-[variant=default]:text-inherit [&_svg:not([class*='size-'])]:size-3",
        className,
      )}
      data-slot="kbd"
      {...props}
    />
  );
}

export function KbdGroup({ className, ...props }: ComponentProps<"kbd">) {
  return <kbd className={cn("inline-flex items-center gap-1", className)} data-slot="kbd-group" {...props} />;
}
