// copied-from: cosscom/ui apps/ui/registry/default/ui/collapsible.tsx @30e2d2bc4fdfa71087dd9d14cb309323023e7fd2, with: the suite's tokens,
// a focus ring and a disabled look on the trigger, reduced motion, and the one chevron that turns with it
import { Collapsible as CollapsiblePrimitive } from "@base-ui/react/collapsible";
import { ChevronRightIcon } from "lucide-react";
import { cn } from "@/lib/utils";

type Styled<Props> = Omit<Props, "className"> & { className?: string };

/** Open or closed by itself with `defaultOpen`, or held by the page with `open` and `onOpenChange`. */
export function Collapsible(props: CollapsiblePrimitive.Root.Props) {
  return <CollapsiblePrimitive.Root data-slot="collapsible" {...props} />;
}

/** The row that opens it. It lays out what it is given, a CollapsibleChevron included. */
export function CollapsibleTrigger({ className, ...props }: Styled<CollapsiblePrimitive.Trigger.Props>) {
  return (
    <CollapsiblePrimitive.Trigger
      className={cn(
        "group/trigger focus-ring-inset flex w-full min-w-0 items-center gap-2 text-left transition-colors data-disabled:pointer-events-none data-disabled:opacity-(--opacity-disabled)",
        className,
      )}
      data-slot="collapsible-trigger"
      {...props}
    />
  );
}

/** Points at the row while it is closed and down while it is open. It goes inside the trigger, at either end. */
export function CollapsibleChevron({ className }: { className?: string }) {
  return (
    <ChevronRightIcon
      aria-hidden
      className={cn(
        "size-3.5 shrink-0 text-muted-foreground transition-transform duration-base group-data-panel-open/trigger:rotate-90 motion-reduce:transition-none",
        className,
      )}
      data-slot="collapsible-chevron"
    />
  );
}

export function CollapsiblePanel({ className, ...props }: Styled<CollapsiblePrimitive.Panel.Props>) {
  return (
    <CollapsiblePrimitive.Panel
      className={cn(
        "h-(--collapsible-panel-height) overflow-hidden transition-[height] duration-base data-ending-style:h-0 data-starting-style:h-0 motion-reduce:transition-none",
        className,
      )}
      data-slot="collapsible-panel"
      {...props}
    />
  );
}
