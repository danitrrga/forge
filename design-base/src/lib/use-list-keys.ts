// copied-from: ski043/marshal-factory-v2 apps/web/src/components/kit/use-list-keys.ts @641b310ada40535c1968960d925a7ab44d2f217a
"use client";

import { useCallback, useEffect, useRef, useState } from "react";

export interface ListKeysState<Id extends string> {
  ids: readonly Id[];
  activeId: Id | null;
}

export type ListKeysAction<Id extends string> = { type: "move"; by: 1 | -1; wrap?: boolean } | { type: "activate"; id: Id | null } | { type: "items"; ids: readonly Id[] };

export type ListCommand = "next" | "previous" | "open" | "escape";

const COMMAND_BY_KEY: Readonly<Record<string, ListCommand>> = {
  j: "next",
  J: "next",
  ArrowDown: "next",
  k: "previous",
  K: "previous",
  ArrowUp: "previous",
  Enter: "open",
  Escape: "escape",
};

/** The command a plain key press means, or null for any other key or any press with a modifier. */
export function listCommandOf(event: { key: string; altKey: boolean; ctrlKey: boolean; metaKey: boolean; shiftKey: boolean }): ListCommand | null {
  if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return null;
  return COMMAND_BY_KEY[event.key] ?? null;
}

/**
 * Moving with nothing active lands on the first item. Moves stop at either end, or with `wrap` go round to the other end.
 * When the list changes, the active id stays if it is still listed. Otherwise it falls to the next item of the old
 * list that is still listed, or the one before it, so hiding a group lands on the first row after it. A list with
 * none of the old items falls to the item at the old index, or the last item if the list got shorter.
 */
export function listKeysReducer<Id extends string>(state: ListKeysState<Id>, action: ListKeysAction<Id>): ListKeysState<Id> {
  switch (action.type) {
    case "move": {
      if (state.ids.length === 0) return state;
      const at = state.activeId === null ? -1 : state.ids.indexOf(state.activeId);
      const n = state.ids.length;
      const next = at === -1 ? 0 : action.wrap ? (at + action.by + n) % n : Math.min(Math.max(at + action.by, 0), n - 1);
      return { ...state, activeId: state.ids[next] ?? null };
    }
    case "activate":
      if (action.id !== null && !state.ids.includes(action.id)) return state;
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
 * A dialog, menu or popup listbox floats above the page and owns its own keys. A listbox that is part of the page,
 * such as Health's checks, does not, so the global keys (⌘K, `?`, `[`) still work while one of its options has focus.
 */
/** The open layer nearest the target, such as a dialog, sheet or menu, or null outside every layer. */
export function innermostLayer(target: EventTarget | null): Element | null {
  if (!(target instanceof Element)) return null;
  for (let layer = target.closest(LAYER); layer !== null; layer = layer.parentElement?.closest(LAYER) ?? null) {
    if (!layer.hasAttribute("data-closed")) return layer;
  }
  return null;
}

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
  initialActiveId?: Id | null;
  /** `aria-selected` for items with an option, row or tab role; `aria-current` otherwise. */
  activeAttribute?: "aria-current" | "aria-selected";
  /** False while something else owns the keyboard, such as an open dialog. */
  enabled?: boolean;
  /** Called after J/K or an arrow moved the active item. A change to `ids` never calls it. */
  onMove?: (id: Id) => void;
  /** True for a key press the list should leave alone, such as one inside a side panel. */
  ignore?: (event: KeyboardEvent) => boolean;
  /** False to move once per press: a held J/K or arrow then stays put and still keeps the page from scrolling. */
  moveOnRepeat?: boolean;
  /** True to go round from the last item to the first and back, as a queue does. */
  wrap?: boolean;
}

export interface ListItemProps {
  ref: (element: HTMLElement | null) => void;
  tabIndex: -1;
  "data-active": true | undefined;
  "aria-current"?: true | undefined;
  "aria-selected"?: boolean;
}

/**
 * J/K and the arrows move through `ids` and focus the active item, Enter opens it, Escape calls `onEscape`.
 * Keys typed into a field or inside a dialog, menu or listbox are left alone. Give items `scroll-mt-12 scroll-mb-12`
 * so the shell's sticky bands do not cover the active one.
 */
export function useListKeys<Id extends string>({ ids, onOpen, onEscape, initialActiveId = null, activeAttribute = "aria-current", enabled = true, onMove, ignore, moveOnRepeat = true, wrap = false }: ListKeysOptions<Id>) {
  const [state, setState] = useState<ListKeysState<Id>>(() => listKeysReducer({ ids, activeId: null }, { type: "activate", id: initialActiveId }));
  // An initial id that is not listed yet (data still loading) applies when it first appears.
  const pendingInitial = useRef(state.activeId === null ? initialActiveId : null);
  let current = state;
  if (!sameIds(state.ids, ids)) {
    current = listKeysReducer(state, { type: "items", ids });
    const pending = pendingInitial.current;
    if (current.activeId === null && pending !== null && ids.includes(pending)) {
      current = { ids, activeId: pending };
      pendingInitial.current = null;
    }
    setState(current);
  }
  const { activeId } = current;

  const latest = useRef({ activeId, onOpen, onEscape, onMove, ignore });
  useEffect(() => {
    latest.current = { activeId, onOpen, onEscape, onMove, ignore };
  });

  const movedByKey = useRef(false);
  const hasItems = ids.length > 0;

  useEffect(() => {
    if (!enabled) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.isComposing || isTyping(event.target) || insideLayer(event.target)) return;
      const command = listCommandOf(event);
      if (command === null || latest.current.ignore?.(event)) return;
      if (command === "next" || command === "previous") {
        if (!hasItems) return;
        event.preventDefault();
        if (event.repeat && !moveOnRepeat) return;
        setState((s) => {
          const next = listKeysReducer(s, { type: "move", by: command === "next" ? 1 : -1, wrap });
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
  }, [enabled, hasItems, moveOnRepeat, wrap]);

  const elements = useRef(new Map<Id, HTMLElement>());
  // Only a keyboard move takes focus and scrolls, so hover, clicks and the first render leave the page where it is.
  useEffect(() => {
    if (activeId === null || !movedByKey.current) return;
    movedByKey.current = false;
    const element = elements.current.get(activeId);
    element?.focus({ preventScroll: true });
    element?.scrollIntoView?.({ block: "nearest" });
    latest.current.onMove?.(activeId);
  }, [activeId]);

  const setActiveId = useCallback((id: Id | null) => setState((s) => listKeysReducer(s, { type: "activate", id })), []);
  /** Moves as J/K do, focusing and scrolling to the item and calling `onMove`, for keys the list itself does not own. */
  const moveTo = useCallback((id: Id) => {
    setState((s) => {
      const next = listKeysReducer(s, { type: "activate", id });
      if (next.activeId !== s.activeId) movedByKey.current = true;
      return next;
    });
  }, []);

  /** Focuses the active item without scrolling, as a closing panel returns focus to the row that opened it. */
  const focusActive = useCallback(() => {
    if (activeId !== null) elements.current.get(activeId)?.focus({ preventScroll: true });
  }, [activeId]);

  const getItemProps = useCallback(
    (id: Id): ListItemProps => {
      const active = id === activeId;
      const ref = (element: HTMLElement | null) => {
        if (element) elements.current.set(id, element);
        else elements.current.delete(id);
      };
      return activeAttribute === "aria-selected"
        ? { ref, tabIndex: -1, "data-active": active || undefined, "aria-selected": active }
        : { ref, tabIndex: -1, "data-active": active || undefined, "aria-current": active || undefined };
    },
    [activeId, activeAttribute],
  );

  return { activeId, setActiveId, moveTo, focusActive, getItemProps };
}
