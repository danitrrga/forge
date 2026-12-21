import { ListTreeIcon, RotateCwIcon, ServerOffIcon } from "lucide-react";
import { useState } from "react";
import type { Demo } from "@/gallery/demo";
import { Button } from "@/ui/button";
import { EmptyPane } from "./empty-pane";
import { PlanRail, type PlanStep, type StepState } from "./plan-rail";
import { Roll } from "./roll";
import { Stat, StatsStrip } from "./stat";

const rail = "rounded-lg border p-4 md:w-70";

const PLAN = [
  { id: "start", title: "Starting", detail: "2s" },
  { id: "triage", title: "Triage", detail: "Skipped" },
  { id: "investigate", title: "Investigating", detail: "4 tool calls · 14s" },
  { id: "implement", title: "Implementing", detail: "3 tool calls · 5s" },
  { id: "verify", title: "Verifying", detail: "8 tool calls · 1m 40s" },
  { id: "review", title: "PR · CI", detail: "5 checks · 3m 12s" },
  { id: "merge", title: "Merged", detail: "1s" },
] as const;

/** The plan with step `at` in `state`, the ones before it done and the ones after it to come. */
function planAt(at: number, state: StepState, detail: string): PlanStep[] {
  return PLAN.map((step, index) => {
    if (index === at) return { ...step, state, detail };
    if (index > at) return { ...step, state: "pending", detail: "Upcoming" };
    return { ...step, state: step.id === "triage" ? "skipped" : "done" };
  });
}

function Running() {
  const [at, setAt] = useState(4);
  const over = at === PLAN.length;
  return (
    <div className="flex flex-col items-start gap-3">
      <PlanRail
        className={`${rail} w-full md:h-160`}
        footer={
          <StatsStrip label="This run" layout="rows">
            <Stat label="Tokens" value="—" />
            <Stat label="Cost" value={<Roll value={`$${(1.28 + (at - 4) * 0.37).toFixed(2)}`} />} />
            <Stat label="Tool calls" value={<Roll value={String(8 + (at - 4) * 5)} />} />
            <Stat label="Model" value="Large" />
          </StatsStrip>
        }
        steps={planAt(at, "running", "Calling the checkout suite, 20 times on one browser")}
      />
      <Button onClick={() => setAt(over ? 2 : at + 1)} size="sm" variant="outline">
        {over ? "Start again" : "Finish this step"}
      </Button>
    </div>
  );
}

const ENDINGS: readonly (readonly [string, PlanStep[]])[] = [
  ["Waits for a person", planAt(3, "waiting", "Needs you")],
  ["Failed", planAt(4, "failed", "Failed · 12 tool calls · 6m 2s")],
  ["Stopped", planAt(2, "stopped", "Stopped · 2 tool calls · 9s")],
  [
    "Sent back",
    planAt(4, "done-earlier", "Done earlier · 8 tool calls").map((step) => (step.id === "implement" ? { ...step, state: "running", detail: "Reading the review" } : step)),
  ],
  ["Done", planAt(PLAN.length, "done", "")],
];

export default {
  title: "Plan rail",
  group: "Status",
  states: {
    "A run under way; below the md width it folds to the current step": Running,
    "The other states of a step": () => (
      <div className="flex flex-wrap gap-4">
        {ENDINGS.map(([title, steps]) => (
          <PlanRail className={`${rail} w-full`} key={title} steps={steps} title={title} />
        ))}
      </div>
    ),
    Loading: () => (
      <PlanRail
        className={rail}
        footer={
          <StatsStrip label="This run" layout="rows">
            <Stat label="Cost" loading value="" />
            <Stat label="Tool calls" loading value="" />
          </StatsStrip>
        }
        loading
        steps={[]}
      />
    ),
    Empty: () => <PlanRail className={rail} placeholder={<EmptyPane body="The steps show up here once the run starts." icon={ListTreeIcon} size="sm" title="No plan yet" />} steps={[]} />,
    "Could not load": () => (
      <PlanRail
        className={rail}
        placeholder={
          <EmptyPane
            action={
              <Button size="sm" variant="outline">
                <RotateCwIcon />
                Try again
              </Button>
            }
            body="The connection dropped. Try again in a moment."
            icon={ServerOffIcon}
            size="sm"
            title="The plan could not load"
            tone="destructive"
          />
        }
        steps={[]}
      />
    ),
  },
} satisfies Demo;
