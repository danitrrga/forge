import type { Demo } from "@/gallery/demo";
import { KEYS } from "@/lib/shortcuts";
import { KbdHint } from "./kbd-hint";

const footer = "flex flex-wrap items-center gap-x-4 gap-y-2";

export default {
  title: "Key hint",
  group: "Status",
  states: {
    "The footer of a list or a board": () => (
      <div className={`${footer} border-t pt-2`}>
        <KbdHint shortcut={KEYS.list.move} />
        <KbdHint shortcut={KEYS.list.column} />
        <KbdHint shortcut={KEYS.list.open} />
        <KbdHint shortcut={KEYS.list.close} />
        <KbdHint shortcut={KEYS.list.fullScreen} />
      </div>
    ),
    "With a label of its own": () => (
      <div className={footer}>
        <KbdHint label="merge" shortcut={KEYS.inbox.yes} />
        <KbdHint label="dismiss" shortcut={KEYS.inbox.no} />
      </div>
    ),
    "On a Mac and elsewhere": () => (
      <div className={footer}>
        <KbdHint platform="mac" shortcut={KEYS.palette.toggle} />
        <KbdHint platform="mac" shortcut={KEYS.palette.open} />
        <KbdHint platform="other" shortcut={KEYS.palette.toggle} />
        <KbdHint platform="other" shortcut={KEYS.palette.open} />
      </div>
    ),
  },
} satisfies Demo;
