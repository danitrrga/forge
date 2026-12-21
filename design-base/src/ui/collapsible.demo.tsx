import { CircleAlertIcon, TerminalIcon } from "lucide-react";
import type { Demo } from "@/gallery/demo";
import { Collapsible, CollapsibleChevron, CollapsiblePanel, CollapsibleTrigger } from "./collapsible";

const ROWS = ["Migrate the emails to templates", "Upgrade the framework", "Add rate limiting to the public API"];

export default {
  title: "Collapsible",
  group: "Layout",
  states: {
    "A group of rows, open at first": () => (
      <Collapsible className="max-w-md border-t" defaultOpen>
        <CollapsibleTrigger className="h-9 border-b px-4 text-row">
          <CollapsibleChevron />
          <CircleAlertIcon aria-hidden className="size-3.5 text-primary" />
          <span className="font-medium">Needs you</span>
          <span className="text-muted-foreground text-xs">{ROWS.length}</span>
        </CollapsibleTrigger>
        <CollapsiblePanel>
          <ul>
            {ROWS.map((row) => (
              <li className="truncate border-b px-4 py-2 text-row" key={row}>
                {row}
              </li>
            ))}
          </ul>
        </CollapsiblePanel>
      </Collapsible>
    ),
    "The details of a row, closed at first": () => (
      <Collapsible className="max-w-md rounded-lg transition-colors data-open:bg-muted">
        <CollapsibleTrigger className="rounded-lg p-2 text-xs hover:bg-fill-hover">
          <TerminalIcon aria-hidden className="size-4 shrink-0 text-muted-foreground" />
          <span className="min-w-0 flex-1 truncate">Ran the tests of the limiter</span>
          <span className="text-muted-foreground tabular-nums">13s</span>
          <CollapsibleChevron />
        </CollapsibleTrigger>
        <CollapsiblePanel>
          <pre className="overflow-x-auto px-2 pb-2 ps-8 text-muted-foreground text-xs">12 passed, 0 failed</pre>
        </CollapsiblePanel>
      </Collapsible>
    ),
    Disabled: () => (
      <Collapsible className="max-w-md" disabled>
        <CollapsibleTrigger className="p-2 text-row">
          <CollapsibleChevron />
          Nothing to open yet
        </CollapsibleTrigger>
      </Collapsible>
    ),
  },
} satisfies Demo;
