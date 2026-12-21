// copied-from: cosscom/ui apps/ui/registry/default/ui/skeleton.tsx @30e2d2bc4fdfa71087dd9d14cb309323023e7fd2, with: the suite's tokens, and
// hidden from screen readers, since the piece around it says that it loads
import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

export function Skeleton({ className, ...props }: ComponentProps<"div">) {
  return (
    <div
      aria-hidden
      className={cn(
        "animate-skeleton rounded-sm [background:linear-gradient(120deg,transparent_40%,var(--shimmer),transparent_60%)_var(--muted)_0_0/200%_100%_fixed]",
        className,
      )}
      data-slot="skeleton"
      {...props}
    />
  );
}
