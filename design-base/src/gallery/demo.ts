import type { ComponentType } from "react";

/** What a `<name>.demo.tsx` exports by default. Each state is a component, so it may hold its own state. */
export interface Demo {
  title: string;
  group: "Controls" | "Status" | "Layout" | "Collections" | "Figures" | "Decisions";
  states: Record<string, ComponentType>;
}
