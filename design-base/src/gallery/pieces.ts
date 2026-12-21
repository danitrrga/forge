import { ALL } from "./view";
import type { Demo } from "./demo";

export interface Piece extends Demo {
  /** The file without its extension, as in `ui/button`. */
  id: string;
}

const modules = import.meta.glob<Demo>("../**/*.demo.tsx", { eager: true, import: "default" });

export const PIECES: readonly Piece[] = Object.entries(modules)
  .map(([path, demo]) => ({ ...demo, id: path.replace("../", "").replace(".demo.tsx", "") }))
  .sort((a, b) => a.group.localeCompare(b.group) || a.title.localeCompare(b.title));

export const GROUPS = [...new Set(PIECES.map((piece) => piece.group))];

export const shownPieces = (id: string) => (id === ALL ? PIECES : PIECES.filter((piece) => piece.id === id));
