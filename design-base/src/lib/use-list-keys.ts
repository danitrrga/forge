// copied-from: ski043/marshal-factory-v2 apps/web/src/components/kit/use-list-keys.ts @641b310ada40535c1968960d925a7ab44d2f217a, with: its keys read
// from KEYS, and only the options, the results and the helpers that the suite uses
"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { KEYS, pressedKey } from "./shortcuts";

export interface ListKeysState<Id extends string> {
  ids: readonly Id[];
  activeId: Id | null;
}

export type ListKeysAction<Id extends string> = { type: "move"; by: 1 | -1 } | { type: "activate"; id: Id } | { type: "items"; ids: readonly Id[] };

export type ListCommand = "next" | "previous" | "open" | "escape";

/** The command a plain key press means, or null for any other key or any press with a modifier. */
export function listCommandOf(event: { key: string; altKey: boolean; ctrlKey: boolean; metaKey: boolean; shiftKey: boolean }): ListCommand | null {
  if (event.shiftKey) return null;
  if (pressedKey(KEYS.list.open, event)) return "open";
  if (pressedKey(KEYS.list.close, event)) return "escape";
  const key = pressedKey(KEYS.list.move, event);
  if (key === null) return null;
  return key === "j" || key === "down" ? "next" : "previous";
}

/**
 * Moving with nothing active lands on the first item. Moves stop at either end.
 * When the list changes, the active id stays if it is still listed. Otherwise it falls to the next item of the old
 * list that is still listed, or the one before it, so hiding a group lands on the first row after it. A list with
 * none of the old items falls to the item at the old index, or the last item if the list got shorter.
 */
export function listKeysReducer<Id extends string>(state: ListKeysState<Id>, action: ListKeysAction<Id>): ListKeysState<Id> {
  switch (action.type) {
    case "move": {
      if (state.ids.length === 0) return state;
      const at = state.activeId === null ? -1 : state.ids.indexOf(state.activeId);
      const next = at === -1 ? 0 : Math.min(Math.max(at + action.by, 0), state.ids.length - 1);
      return { ...state, activeId: state.ids[next] ?? null };
    }
    case "activate":
      if (!state.ids.includes(action.id)) return state;
      return { ...state, activeId: action.id };
    case "items": {
      const { ids } = action;
      if (state.activeId === null || ids.includes(state.activeId)) return { ids, activeId: state.activeId };
      if (ids.length === 0) return { ids, activeId: null };
      const at = state.ids.indexOf(state.activeId);
      const kept = new Set(ids);
      const after = state.ids.slice(at + 1).find((id) => kept.has(id));
      const before = state.ids.slice(0, Math.max(at, 0)).findLast((id) => kept.has(id));
      return { ids, activeId: after ?? before ?? ids[Math.min(Math.max(at, 0), ids.length - 1)] ?? null };
    }
  }
}

function sameIds(a: readonly string[], b: readonly string[]): boolean {
  return a.length === b.length && a.every((id, i) => id === b[i]);
}

export function isTyping(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  return target.isContentEditable || target instanceof HTMLInputElement || target instanceof HTMLTextAreaElement || target instanceof HTMLSelectElement;
}

const LAYER = '[role="dialog"],[role="alertdialog"],[role="menu"],[aria-modal="true"]';

/** A listbox some open trigger controls, such as a select's popup. A listbox laid out on the page is not one. */
function isPopupListbox(listbox: Element): boolean {
  return listbox.id !== "" && listbox.ownerDocument.querySelector(`[aria-expanded="true"][aria-controls~="${CSS.escape(listbox.id)}"]`) !== null;
}

/**
 * A dialog, menu or popup listbox floats above the page and owns its own keys. A listbox that is part of the page does
 * not, so the page's keys still work while one of its options has focus.
 */
export function insideLayer(target: EventTarget | null): boolean {
  if (!(target instanceof Element)) return false;
  // A layer playing its exit animation (`data-closed`) no longer owns keys, even while focus still sits in it, but an
  // open layer around it still does, so the walk goes on outward.
  for (let layer = target.closest(LAYER); layer !== null; layer = layer.parentElement?.closest(LAYER) ?? null) {
    if (!layer.hasAttribute("data-closed")) return true;
  }
  const listbox = target.closest('[role="listbox"]');
  return listbox !== null && isPopupListbox(listbox);
}

// The browser already activates a focused link or button on Enter.
function activatesOnEnter(target: EventTarget | null): boolean {
  return target instanceof HTMLAnchorElement || target instanceof HTMLButtonElement;
}

export interface ListKeysOptions<Id extends string> {
  ids: readonly Id[];
  onOpen: (id: Id) => void;
  onEscape?: () => void;
  /** False while something else owns the keyboard, such as an open dialog. */
  enabled?: boolean;
}

export interface ListItemProps {
  ref: (element: HTMLElement | null) => void;
  tabIndex: -1;
  "data-active": true | undefined;
  "aria-current": true | undefined;
}

/**
 * J/K and the arrows move through `ids` and focus the active item, Enter opens it, Escape calls `onEscape`.
 * Keys typed into a field or inside a dialog, menu or listbox are left alone. Give items `scroll-mt-12 scroll-mb-12`
 * so the shell's sticky bands do not cover the active one.
 */
export function useListKeys<Id extends string>({ ids, onOpen, onEscape, enabled = true }: ListKeysOptions<Id>) {
  const [state, setState] = useState<ListKeysState<Id>>({ ids, activeId: null });
  let current = state;
  if (!sameIds(state.ids, ids)) {
    current = listKeysReducer(state, { type: "items", ids });
    setState(current);
  }
  const { activeId } = current;

  const latest = useRef({ activeId, onOpen, onEscape });
  useEffect(() => {
    latest.current = { activeId, onOpen, onEscape };
  });

  const movedByKey = useRef(false);
  const hasItems = ids.length > 0;

  useEffect(() => {
    if (!enabled) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.isComposing || isTyping(event.target) || insideLayer(event.target)) return;
      const command = listCommandOf(event);
      if (command === null) return;
      if (command === "next" || command === "previous") {
        if (!hasItems) return;
        event.preventDefault();
        setState((s) => {
          const next = listKeysReducer(s, { type: "move", by: command === "next" ? 1 : -1 });
          // A move against either end changes nothing, and must not leave a later list change looking like a key move.
          if (next.activeId !== s.activeId) movedByKey.current = true;
          return next;
        });
        return;
      }
      if (event.repeat) return;
      const { activeId: id, onOpen: open, onEscape: escape } = latest.current;
      if (command === "open" && id !== null && !activatesOnEnter(event.target)) {
        event.preventDefault();
        open(id);
      }
      if (command === "escape" && escape) {
        event.preventDefault();
        escape();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [enabled, hasItems]);

  const elements = useRef(new Map<Id, HTMLElement>());
  // Only a keyboard move takes focus and scrolls, so hover, clicks and the first render leave the page where it is.
  useEffect(() => {
    if (activeId === null || !movedByKey.current) return;
    movedByKey.current = false;
    const element = elements.current.get(activeId);
    element?.focus({ preventScroll: true });
    element?.scrollIntoView?.({ block: "nearest" });
  }, [activeId]);

  /** Moves as J/K do, focusing and scrolling to the item, for keys the list itself does not own. */
  const moveTo = useCallback((id: Id) => {
    setState((s) => {
      const next = listKeysReducer(s, { type: "activate", id });
      if (next.activeId !== s.activeId) movedByKey.current = true;
      return next;
    });
  }, []);

  const getItemProps = useCallback(
    (id: Id): ListItemProps => {
      const active = id === activeId;
      const ref = (element: HTMLElement | null) => {
        if (element) elements.current.set(id, element);
        else elements.current.delete(id);
      };
      return { ref, tabIndex: -1, "data-active": active || undefined, "aria-current": active || undefined };
    },
    [activeId],
  );

  return { activeId, moveTo, getItemProps };
}
