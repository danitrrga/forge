import type { Demo } from "@/gallery/demo";
import { Skeleton } from "./skeleton";

export default {
  title: "Skeleton",
  group: "Status",
  states: {
    "A row and a card while they load": () => (
      <div aria-busy aria-label="Loading" className="flex max-w-md flex-col gap-6" role="status">
        <div className="flex items-center gap-3">
          <Skeleton className="h-3 w-16" />
          <Skeleton className="size-3.5 rounded-circle" />
          <Skeleton className="h-3.5 flex-1" />
          <Skeleton className="h-5 w-20 rounded-pill" />
        </div>
        <div className="flex flex-col gap-2.5 rounded-lg border bg-card p-2.5">
          <Skeleton className="h-3 w-[40%]" />
          <Skeleton className="h-4 w-[85%]" />
          <Skeleton className="h-3 w-[62%]" />
        </div>
      </div>
    ),
  },
} satisfies Demo;
