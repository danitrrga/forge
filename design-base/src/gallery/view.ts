import { useSyncExternalStore } from "react";

/* The address holds the whole view, so any view can be reopened, shared and captured. */

export const THEMES = ["light", "dark", "both"] as const;
export const WIDTHS = ["full", "350", "220"] as const;
export const ALL = "all";

export interface View {
  piece: string;
  theme: (typeof THEMES)[number];
  width: (typeof WIDTHS)[number];
  /** The page inside an iframe: the pieces alone, with no gallery around them. */
  frame: boolean;
}

const oneOf = <T extends string>(options: readonly T[], value: string | null, fallback: T): T => options.find((option) => option === value) ?? fallback;

export function readView(search: string): View {
  const params = new URLSearchParams(search);
  return {
    piece: params.get("piece") ?? ALL,
    theme: oneOf(THEMES, params.get("theme"), "both"),
    width: oneOf(WIDTHS, params.get("width"), "full"),
    frame: params.has("frame"),
  };
}

export function viewHref({ piece, theme, width, frame }: View): string {
  const params = new URLSearchParams({ piece, theme, width });
  if (frame) params.set("frame", "1");
  return `?${params}`;
}

const CHANGED = "viewchange";

export function go(view: View) {
  history.pushState(null, "", viewHref(view));
  window.dispatchEvent(new Event(CHANGED));
}

function subscribe(listener: () => void) {
  window.addEventListener("popstate", listener);
  window.addEventListener(CHANGED, listener);
  return () => {
    window.removeEventListener("popstate", listener);
    window.removeEventListener(CHANGED, listener);
  };
}

export const useView = (): View => readView(useSyncExternalStore(subscribe, () => location.search));
