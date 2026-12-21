import { ColumnsIcon, ListIcon } from "lucide-react";
import { useState } from "react";
import type { Demo } from "@/gallery/demo";
import { SegmentedControl, type SegmentedControlProps } from "./segmented-control";

const PERIODS = [
  { value: "7d", label: "7d" },
  { value: "30d", label: "30d" },
  { value: "90d", label: "90d" },
] as const;

function Example({ initial, ...props }: Omit<SegmentedControlProps<string>, "value" | "onValueChange"> & { initial: string }) {
  const [value, setValue] = useState(initial);
  return <SegmentedControl {...props} onValueChange={setValue} value={value} />;
}

export default {
  title: "Segmented control",
  group: "Controls",
  states: {
    Sizes: () => (
      <div className="flex flex-col items-start gap-3">
        <Example initial="30d" label="Period, small" options={PERIODS} size="sm" />
        <Example initial="30d" label="Period" options={PERIODS} />
        <Example initial="30d" label="Period, large" options={PERIODS} size="lg" />
      </div>
    ),
    "With icons": () => (
      <Example
        initial="list"
        label="Layout"
        options={[
          { value: "list", label: "List", icon: ListIcon },
          { value: "board", label: "Board", icon: ColumnsIcon },
        ]}
      />
    ),
    "One option off, and all of it off": () => (
      <div className="flex flex-col items-start gap-3">
        <Example initial="spend" label="Metric" options={[{ value: "spend", label: "Spend" }, { value: "turns", label: "Turns" }, { value: "tokens", label: "Tokens", disabled: true }]} />
        <Example disabled initial="7d" label="Period, disabled" options={PERIODS} />
      </div>
    ),
    "Labels too long for the place": () => (
      <div className="max-w-48">
        <Example initial="repository" label="Group by" options={[{ value: "harness", label: "Harness" }, { value: "repository", label: "Repository" }, { value: "model", label: "Model" }]} />
      </div>
    ),
  },
} satisfies Demo;
