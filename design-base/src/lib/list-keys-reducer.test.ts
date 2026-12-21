// copied-from: ski043/marshal-factory-v2 apps/web/src/components/kit/list-keys-reducer.test.ts @641b310ada40535c1968960d925a7ab44d2f217a, with: vitest
// in place of bun:test. Seen failing with a reducer that wraps round at the end: "expected 'a' to be 'c'" in "stops at both ends".
import { describe, expect, test } from "vitest";
import { listCommandOf, type ListKeysState, listKeysReducer } from "./use-list-keys";

const at = (activeId: string | null, ids: readonly string[] = ["a", "b", "c"]): ListKeysState<string> => ({ ids, activeId });
const plain = { altKey: false, ctrlKey: false, metaKey: false, shiftKey: false };

describe("listCommandOf", () => {
  test("maps J, K, the arrows, Enter and Escape", () => {
    expect(["j", "J", "ArrowDown", "k", "K", "ArrowUp", "Enter", "Escape"].map((key) => listCommandOf({ ...plain, key }))).toEqual(["next", "next", "next", "previous", "previous", "previous", "open", "escape"]);
  });

  test("ignores other keys and any modifier", () => {
    expect(listCommandOf({ ...plain, key: "x" })).toBeNull();
    for (const modifier of ["altKey", "ctrlKey", "metaKey", "shiftKey"] as const) {
      expect(listCommandOf({ ...plain, [modifier]: true, key: "j" })).toBeNull();
    }
  });
});

describe("listKeysReducer move", () => {
  test("from nothing active, either direction lands on the first item", () => {
    expect(listKeysReducer(at(null), { type: "move", by: 1 }).activeId).toBe("a");
    expect(listKeysReducer(at(null), { type: "move", by: -1 }).activeId).toBe("a");
  });

  test("steps one item and stops at both ends", () => {
    expect(listKeysReducer(at("a"), { type: "move", by: 1 }).activeId).toBe("b");
    expect(listKeysReducer(at("c"), { type: "move", by: 1 }).activeId).toBe("c");
    expect(listKeysReducer(at("b"), { type: "move", by: -1 }).activeId).toBe("a");
    expect(listKeysReducer(at("a"), { type: "move", by: -1 }).activeId).toBe("a");
  });

  test("an empty list stays empty", () => {
    expect(listKeysReducer(at(null, []), { type: "move", by: 1 })).toEqual(at(null, []));
  });
});

describe("listKeysReducer activate", () => {
  test("takes a listed id or null, and refuses an unlisted one", () => {
    expect(listKeysReducer(at("a"), { type: "activate", id: "c" }).activeId).toBe("c");
    expect(listKeysReducer(at("a"), { type: "activate", id: null }).activeId).toBeNull();
    expect(listKeysReducer(at("a"), { type: "activate", id: "z" }).activeId).toBe("a");
  });
});

describe("listKeysReducer items", () => {
  test("keeps the active id when it is still listed, wherever it moved", () => {
    expect(listKeysReducer(at("b"), { type: "items", ids: ["b", "x", "a"] })).toEqual(at("b", ["b", "x", "a"]));
  });

  test("falls to the next item that is still listed", () => {
    expect(listKeysReducer(at("b"), { type: "items", ids: ["a", "c"] }).activeId).toBe("c");
  });

  test("hiding the active item's group lands on the first row after the group, not on the old index", () => {
    const ids = ["w1", "w2", "w3", "a1", "a2", "a3"];
    expect(listKeysReducer(at("w2", ids), { type: "items", ids: ["a1", "a2", "a3"] }).activeId).toBe("a1");
  });

  test("falls back to the item before when nothing after it is still listed", () => {
    expect(listKeysReducer(at("c"), { type: "items", ids: ["a"] }).activeId).toBe("a");
  });

  test("a list with none of the old items falls to the old index, or the last item", () => {
    expect(listKeysReducer(at("b"), { type: "items", ids: ["x", "y", "z"] }).activeId).toBe("y");
    expect(listKeysReducer(at("c"), { type: "items", ids: ["x"] }).activeId).toBe("x");
  });

  test("clears when the list empties, and stays clear when nothing was active", () => {
    expect(listKeysReducer(at("b"), { type: "items", ids: [] }).activeId).toBeNull();
    expect(listKeysReducer(at(null), { type: "items", ids: ["x"] }).activeId).toBeNull();
  });
});
