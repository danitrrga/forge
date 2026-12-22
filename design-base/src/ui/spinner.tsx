// copied-from: cosscom/ui apps/ui/registry/default/ui/spinner.tsx @30e2d2bc4fdfa71087dd9d14cb309323023e7fd2, with: a `label` prop, sizes
import { Loader2Icon } from "lucide-react";
import { cn } from "@/lib/utils";

const SIZE = { sm: "size-3", default: "size-4", lg: "size-5" } as const;

export interface SpinnerProps {
  /** What is loading, for a screen reader. Null hides it from one, where the words beside it already say it. */
  label?: string | null;
  size?: keyof typeof SIZE;
  className?: string;
}

export function Spinner({ label = "Loading", size = "default", className }: SpinnerProps) {
  return <Loader2Icon aria-hidden={label === null || undefined} aria-label={label ?? undefined} className={cn("shrink-0 animate-spin", SIZE[size], className)} data-size={size} data-slot="spinner" role={label === null ? undefined : "status"} />;
}
