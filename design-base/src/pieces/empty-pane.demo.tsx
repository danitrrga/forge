import { FunnelXIcon, ListIcon, RotateCwIcon, ServerOffIcon } from "lucide-react";
import type { Demo } from "@/gallery/demo";
import { Button } from "@/ui/button";
import { EmptyPane } from "./empty-pane";

export default {
  title: "Empty pane",
  group: "Status",
  states: {
    "Nothing here yet": () => (
      <EmptyPane action={<Button>New job</Button>} body="Jobs show up here once they are filed, and move across the stages as the agent works." icon={ListIcon} title="No jobs yet" />
    ),
    "Nothing matches": () => (
      <EmptyPane action={<Button variant="outline">Clear filters</Button>} body="There are jobs, but none for this repository or agent." icon={FunnelXIcon} title="No jobs match these filters" />
    ),
    "It failed": () => (
      <EmptyPane
        action={
          <>
            <Button>
              <RotateCwIcon />
              Try again
            </Button>
            <Button variant="outline">Back to home</Button>
          </>
        }
        body="The server may be restarting, or the connection dropped. Try again in a moment."
        icon={ServerOffIcon}
        title="The jobs could not load"
        tone="destructive"
      />
    ),
    "Small, inside a card": () => (
      <div className="max-w-sm rounded-lg border bg-card">
        <EmptyPane body="The first run of the day fills this in." icon={ListIcon} size="sm" title="No runs today" />
      </div>
    ),
  },
} satisfies Demo;
