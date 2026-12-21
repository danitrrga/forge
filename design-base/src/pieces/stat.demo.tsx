import { useState } from "react";
import type { Demo } from "@/gallery/demo";
import { Button } from "@/ui/button";
import { Roll } from "./roll";
import { Stat, StatsStrip } from "./stat";

function Running() {
  const [calls, setCalls] = useState(8);
  return (
    <div className="flex max-w-64 flex-col items-start gap-3">
      <StatsStrip className="w-full" label="This run" layout="rows">
        <Stat label="Tokens" value="—" />
        <Stat label="Cost" value={<Roll value={`$${(1.28 + (calls - 8) * 0.07).toFixed(2)}`} />} />
        <Stat label="Tool calls" value={<Roll value={String(calls)} />} />
        <Stat label="Model" value="A model with a name too long for its row" />
      </StatsStrip>
      <Button onClick={() => setCalls(calls + 1)} size="sm" variant="outline">
        One more call
      </Button>
    </div>
  );
}

export default {
  title: "Stats",
  group: "Figures",
  states: {
    "Grid of four": () => (
      <StatsStrip label="This month">
        <Stat hint="12 more than last month" label="Jobs merged" value="148" />
        <Stat hint="of 5 slots" label="Running now" tone="primary" value="3" />
        <Stat hint="$0.41 a job" label="Spend" value="$61.20" />
        <Stat hint="2 on the main branch" label="Failed" tone="destructive" value="7" />
      </StatsStrip>
    ),
    "Grid of three": () => (
      <StatsStrip label="Checks">
        <Stat label="Pass rate" tone="success" value="98.2%" />
        <Stat label="Median time" value="4m 12s" />
        <Stat label="Queue" value="0" />
      </StatsStrip>
    ),
    "Rows, as at the foot of a run": Running,
    Loading: () => (
      <div className="flex flex-col gap-6">
        <StatsStrip label="This month">
          <Stat hint=" " label="Jobs merged" loading value="" />
          <Stat hint=" " label="Spend" loading value="" />
        </StatsStrip>
        <StatsStrip className="w-full max-w-64" label="This run" layout="rows">
          <Stat label="Cost" loading value="" />
          <Stat label="Tool calls" loading value="" />
        </StatsStrip>
      </div>
    ),
  },
} satisfies Demo;
