import { CommandIcon } from "lucide-react";
import type { Demo } from "@/gallery/demo";
import { Button } from "./button";
import { Kbd, KbdGroup } from "./kbd";

export default {
  title: "Kbd",
  group: "Status",
  states: {
    "Keys and groups": () => (
      <div className="flex flex-wrap items-center gap-4 text-muted-foreground text-xs">
        <span className="flex items-center gap-1.5">
          <KbdGroup>
            <Kbd>J</Kbd>
            <Kbd>K</Kbd>
          </KbdGroup>
          move
        </span>
        <span className="flex items-center gap-1.5">
          <Kbd>Enter</Kbd>
          open
        </span>
        <KbdGroup>
          <Kbd>
            <CommandIcon aria-label="Command" />
          </Kbd>
          <Kbd>K</Kbd>
        </KbdGroup>
      </div>
    ),
    "In a button": () => (
      <div className="flex flex-wrap items-center gap-2">
        <Button>
          Merge
          <Kbd>Y</Kbd>
        </Button>
        <Button variant="outline">
          Dismiss
          <Kbd>N</Kbd>
        </Button>
        <Button variant="ghost">
          Later
          <Kbd>J</Kbd>
        </Button>
        <Button disabled>
          Merge
          <Kbd>Y</Kbd>
        </Button>
        <Button loading>
          Merge
          <Kbd>Y</Kbd>
        </Button>
      </div>
    ),
  },
} satisfies Demo;
