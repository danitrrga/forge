// copied-from: ski043/marshal-factory-v2 apps/web/src/components/palette/shortcuts.ts @641b310ada40535c1968960d925a7ab44d2f217a, with: only the
// keys of the list, the inbox, a chart and the palette, and without the shortcut sheet
export type Platform = "mac" | "other";

/** A key token. `mod` is ⌘ on a Mac and Ctrl elsewhere. */
export type KeyToken = "mod" | "enter" | "esc" | "up" | "down" | "left" | "right" | "home" | "end" | Letter;
type Letter = "f" | "h" | "j" | "k" | "l" | "n" | "y";

export interface Shortcut {
  label: string;
  keys: readonly KeyToken[];
  /** Another key that does the same. */
  or?: readonly KeyToken[];
  /** The word a page footer shows next to the keys, such as `move`. */
  hint?: string;
}

const shortcut = (label: string, keys: readonly KeyToken[], extra: Omit<Shortcut, "label" | "keys"> = {}): Shortcut => ({ label, keys, ...extra });

/** Every shortcut the suite knows, by piece. Key handlers and hints both read their keys from here, so the two never disagree. */
export const KEYS = {
  list: {
    move: shortcut("Move through the items", ["j", "k"], { or: ["up", "down"], hint: "move" }),
    column: shortcut("Move between columns", ["h", "l"], { or: ["left", "right"], hint: "column" }),
    open: shortcut("Open the item", ["enter"], { hint: "open" }),
    close: shortcut("Close the item", ["esc"], { hint: "close" }),
    fullScreen: shortcut("Open the item full screen", ["f"], { hint: "full screen" }),
  },
  inbox: {
    move: shortcut("Next or previous item (J is Later)", ["j", "k"], { or: ["up", "down"], hint: "move" }),
    open: shortcut("Open the item", ["enter"], { hint: "open" }),
    yes: shortcut("Do what the item proposes", ["y"]),
    no: shortcut("Dismiss the item", ["n"]),
    leave: shortcut("Leave the answer box", ["esc"]),
  },
  chart: {
    inspect: shortcut("Step through the points", ["left", "right"]),
    ends: shortcut("First or last point", ["home", "end"]),
    leave: shortcut("Stop inspecting", ["esc"]),
  },
  palette: {
    toggle: shortcut("Search and run commands", ["mod", "k"], { hint: "search" }),
    move: shortcut("Move through results", ["up", "down"], { hint: "move" }),
    open: shortcut("Open the result", ["enter"], { hint: "open" }),
    close: shortcut("Close the palette", ["esc"], { hint: "close" }),
  },
} as const satisfies Record<string, Record<string, Shortcut>>;

const EVENT_KEY: Partial<Record<KeyToken, string>> = { enter: "Enter", esc: "Escape", up: "ArrowUp", down: "ArrowDown", left: "ArrowLeft", right: "ArrowRight", home: "Home", end: "End" };

/**
 * Which of a shortcut's single keys a plain press is, or null. Letters match either case; a press with a modifier never
 * matches. For shortcuts whose keys each act alone, such as J or K.
 */
export function pressedKey(shortcut: Shortcut, event: { key: string; altKey: boolean; ctrlKey: boolean; metaKey: boolean }): KeyToken | null {
  if (event.altKey || event.ctrlKey || event.metaKey) return null;
  for (const token of [...shortcut.keys, ...(shortcut.or ?? [])]) {
    if ((EVENT_KEY[token] ?? token) === (token.length === 1 ? event.key.toLowerCase() : event.key)) return token;
  }
  return null;
}

const SHARED_LABELS = { up: "↑", down: "↓", left: "←", right: "→", home: "Home", end: "End" } as const;
const SHARED_SPOKEN = { up: "Up", down: "Down", left: "Left", right: "Right", home: "Home", end: "End" } as const;

const LABELS: Record<Platform, Partial<Record<KeyToken, string>>> = {
  mac: { ...SHARED_LABELS, mod: "⌘", enter: "↵", esc: "Esc" },
  other: { ...SHARED_LABELS, mod: "Ctrl", enter: "Enter", esc: "Esc" },
};

const SPOKEN: Record<Platform, Partial<Record<KeyToken, string>>> = {
  mac: { ...SHARED_SPOKEN, mod: "Command", enter: "Return", esc: "Escape" },
  other: { ...SHARED_SPOKEN, mod: "Control", enter: "Enter", esc: "Escape" },
};

/** A letter shows as its capital. */
export const keyLabel = (key: KeyToken, platform: Platform): string => LABELS[platform][key] ?? key.toUpperCase();

export const spokenKeys = (keys: readonly KeyToken[], platform: Platform): string => keys.map((key) => SPOKEN[platform][key] ?? key.toUpperCase()).join(" ");

export const platformOf = (name: string): Platform => (/mac|iphone|ipad/i.test(name) ? "mac" : "other");
