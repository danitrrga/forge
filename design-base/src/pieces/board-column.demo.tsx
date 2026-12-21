import { ServerOffIcon } from "lucide-react";
import { useEffect, useState } from "react";
import type { Demo } from "@/gallery/demo";
import { KEYS, pressedKey } from "@/lib/shortcuts";
import { isTyping, useListKeys } from "@/lib/use-list-keys";
import { Button } from "@/ui/button";
import { JOBS, type Job, STAGE, useKeyOwner } from "./_sample";
import { BoardCard } from "./board-card";
import { Board, BoardColumn } from "./board-column";
import { EmptyPane } from "./empty-pane";

const COLUMNS = [
  { label: "Building", stage: "building" },
  { label: "PR · CI", stage: "review" },
  { label: "Needs you", stage: "waiting" },
] as const;

const PULLS: Readonly<Record<string, string>> = { "d-rm2diuhn": "#865", "d-p6qxktdz": "#862" };

function card({ code, title, status, agent, age, cost }: Job) {
  const pull = PULLS[code];
  return { code, title, status, agent, age, meta: cost, href: `#${code}`, pullRequest: pull ? { label: pull, href: "#pull" } : undefined };
}

const MOVING = "d-2u37zpml";

function FullBoard() {
  const [selected, setSelected] = useState<string | null>("d-72sellv3");
  const [moved, setMoved] = useState<Job["stage"] | null>(null);
  const jobs = JOBS.map((job) => (job.code === MOVING && moved ? { ...job, stage: moved } : job));
  const columns = COLUMNS.map((column) => ({ ...column, jobs: jobs.filter((job) => job.stage === column.stage) }));
  const { enabled, area } = useKeyOwner();
  const { activeId, moveTo, getItemProps } = useListKeys({
    ids: columns.flatMap((column) => column.jobs.map((job) => job.code)),
    onOpen: setSelected,
    onEscape: () => setSelected(null),
    enabled,
  });
  // The hook knows one line of items; the columns beside each other are the page's.
  useEffect(() => {
    if (!enabled) return;
    const onKeyDown = (event: KeyboardEvent) => {
      const key = pressedKey(KEYS.list.column, event);
      const from = columns.findIndex((column) => column.jobs.some((job) => job.code === activeId));
      if (key === null || from === -1 || isTyping(event.target)) return;
      const row = columns[from]?.jobs.findIndex((job) => job.code === activeId) ?? 0;
      const target = columns[from + (key === "l" || key === "right" ? 1 : -1)]?.jobs;
      const job = target?.[Math.min(row, target.length - 1)];
      event.preventDefault();
      if (job) moveTo(job.code);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  });
  return (
    <div className="flex flex-col items-start gap-3">
      <div className="flex h-96 w-full border-y" {...area}>
        <Board label="Jobs">
          {columns.map(({ label, stage, jobs: shown }) => (
            <BoardColumn count={shown.length} key={stage} label={label} {...STAGE[stage]}>
              {shown.map((job) => (
                <BoardCard
                  key={job.code}
                  {...card(job)}
                  {...getItemProps(job.code)}
                  arrived={job.code === MOVING && moved !== null}
                  onOpen={() => setSelected(job.code)}
                  selected={selected === job.code}
                />
              ))}
            </BoardColumn>
          ))}
        </Board>
      </div>
      <Button onClick={() => setMoved(moved === "review" ? "building" : "review")} size="sm" variant="outline">
        Move a card
      </Button>
    </div>
  );
}

export default {
  title: "Board",
  group: "Collections",
  states: {
    "Three columns: J and K move, H and L change column, Enter opens": FullBoard,
    "Loading, empty, failed, and one with more to show": () => (
      <div className="flex h-72 border-y">
        <Board label="Jobs">
          <BoardColumn label="Building" loading {...STAGE.building} />
          <BoardColumn count={0} label="Checking" placeholder="No jobs" {...STAGE.checking} />
          <BoardColumn
            label="Failed"
            placeholder={<EmptyPane action={<Button variant="outline">Try again</Button>} body="The connection dropped." icon={ServerOffIcon} size="sm" title="This column could not load" tone="destructive" />}
            {...STAGE.failed}
          />
          <BoardColumn
            action={
              <Button size="sm" variant="ghost">
                Show all 41
              </Button>
            }
            count={41}
            label="Merged"
            {...STAGE.merged}
          >
            {JOBS.slice(-1).map((job) => (
              <BoardCard key={job.code} {...card(job)} />
            ))}
          </BoardColumn>
        </Board>
      </div>
    ),
  },
} satisfies Demo;
