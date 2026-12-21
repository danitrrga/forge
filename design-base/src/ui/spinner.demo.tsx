import type { Demo } from "@/gallery/demo";
import { Spinner } from "./spinner";

export default {
  title: "Spinner",
  group: "Status",
  states: {
    Sizes: () => (
      <div className="flex items-center gap-4 text-muted-foreground">
        <Spinner size="sm" />
        <Spinner />
        <Spinner size="lg" />
      </div>
    ),
    "In a line of text, in its colour": () => (
      <p className="flex items-center gap-2 text-info-foreground text-row">
        <Spinner label="Running" size="sm" />
        Running the checks
      </p>
    ),
  },
} satisfies Demo;
