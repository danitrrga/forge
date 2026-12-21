// copied-from: cosscom/ui apps/ui/registry/default/ui/scroll-area.tsx @30e2d2bc4fdfa71087dd9d14cb309323023e7fd2, with: the suite's tokens, and
// without the `fill` and `clampContentMinWidth` options
import { ScrollArea as ScrollAreaPrimitive } from "@base-ui/react/scroll-area";
import { cn } from "@/lib/utils";

export interface ScrollAreaProps extends ScrollAreaPrimitive.Root.Props {
  /** Fades the edge that has more behind it. */
  scrollFade?: boolean;
  /** Keeps the content clear of the scrollbar. */
  scrollbarGutter?: boolean;
  /** Stops the page behind from scrolling at the end. */
  overscrollContain?: boolean;
}

export function ScrollArea({ className, children, scrollFade = false, scrollbarGutter = false, overscrollContain = false, ...props }: ScrollAreaProps) {
  return (
    <ScrollAreaPrimitive.Root className={cn("size-full min-h-0 rounded-[inherit]", className)} data-slot="scroll-area" {...props}>
      <ScrollAreaPrimitive.Viewport
        className={cn(
          "focus-ring-inset h-full rounded-[inherit]",
          overscrollContain && "data-has-overflow-y:overscroll-y-contain data-has-overflow-x:overscroll-x-contain",
          scrollFade &&
            "mask-t-from-[calc(100%-min(--spacing(6),var(--scroll-area-overflow-y-start)))] mask-b-from-[calc(100%-min(--spacing(6),var(--scroll-area-overflow-y-end)))] mask-l-from-[calc(100%-min(--spacing(6),var(--scroll-area-overflow-x-start)))] mask-r-from-[calc(100%-min(--spacing(6),var(--scroll-area-overflow-x-end)))]",
          scrollbarGutter && "data-has-overflow-y:pe-2.5 data-has-overflow-x:pb-2.5",
        )}
        data-slot="scroll-area-viewport"
      >
        <ScrollAreaPrimitive.Content data-slot="scroll-area-content" style={{ minWidth: 0 }}>
          {children}
        </ScrollAreaPrimitive.Content>
      </ScrollAreaPrimitive.Viewport>
      <ScrollBar orientation="vertical" />
      <ScrollBar orientation="horizontal" />
      <ScrollAreaPrimitive.Corner data-slot="scroll-area-corner" />
    </ScrollAreaPrimitive.Root>
  );
}

function ScrollBar({ orientation }: { orientation: "vertical" | "horizontal" }) {
  return (
    <ScrollAreaPrimitive.Scrollbar
      className="m-1 flex opacity-0 transition-opacity delay-slow data-[orientation=horizontal]:h-1.5 data-[orientation=vertical]:w-1.5 data-[orientation=horizontal]:flex-col data-hovering:opacity-100 data-scrolling:opacity-100 data-hovering:delay-0 data-scrolling:delay-0"
      data-slot="scroll-area-scrollbar"
      orientation={orientation}
    >
      <ScrollAreaPrimitive.Thumb className="relative flex-1 rounded-full bg-foreground/20" data-slot="scroll-area-thumb" />
    </ScrollAreaPrimitive.Scrollbar>
  );
}
