import { CircleDotIcon, ListIcon, RotateCwIcon, ServerOffIcon } from "lucide-react";
import { useState } from "react";
import type { Demo } from "@/gallery/demo";
import { useListKeys } from "@/lib/use-list-keys";
import { Button } from "@/ui/button";
import type { ItemIcon } from "./_item";
import { JOBS, type Job, STAGE, useKeyOwner } from "./_sample";
import { EmptyPane } from "./empty-pane";
import { List, ListGroup, ListRow } from "./list";

const GROUPS: readonly (ItemIcon & { label: string; stages: readonly Job["stage"][] })[] = [
  { label: "Needs you", stages: ["waiting"], ...STAGE.waiting },
  { label: "Failed", stages: ["failed"], ...STAGE.failed },
  { label: "Active", stages: ["queued", "building", "checking", "review"], icon: CircleDotIcon },
  { label: "Merged", stages: ["merged"], ...STAGE.merged },
];

const frame = "overflow-hidden rounded-lg border";

function row(job: Job) {
  const { code, title, status, agent, age, stage } = job;
  return { code, title, status, agent, age, ...STAGE[stage], iconLabel: stage, live: status.loading, href: `#${code}` };
}

function FullList() {
  const [closed, setClosed] = useState<ReadonlySet<string>>(new Set());
  const [selected, setSelected] = useState<string | null>("d-72sellv3");
  const [gone, setGone] = useState<readonly string[]>([]);
  const groups = GROUPS.map((group) => ({ ...group, jobs: JOBS.filter((job) => group.stages.includes(job.stage) && !gone.includes(job.code)) })).filter((group) => group.jobs.length > 0);
  const { enabled, area } = useKeyOwner();
  const keys = useListKeys({
    ids: groups.flatMap((group) => (closed.has(group.label) ? [] : group.jobs.map((job) => job.code))),
    onOpen: setSelected,
    onEscape: () => setSelected(null),
    enabled,
  });
  const fold = (label: string) =>
    setClosed((before) => {
      const next = new Set(before);
      if (!next.delete(label)) next.add(label);
      return next;
    });
  return (
    <div className="flex flex-col items-start gap-3">
      <div className="w-full border-y" {...area}>
        <List label="Jobs">
          {groups.map(({ label, icon, tone, jobs }) => (
            <ListGroup count={jobs.length} icon={icon} key={label} label={label} onOpenChange={() => fold(label)} open={!closed.has(label)} tone={tone}>
              {jobs.map((job) => (
                <ListRow key={job.code} {...row(job)} {...keys.getItemProps(job.code)} onOpen={() => setSelected(job.code)} selected={selected === job.code} />
              ))}
            </ListGroup>
          ))}
        </List>
      </div>
      <Button onClick={() => setGone(gone.length > 0 ? [] : ["d-r4qdmuyb", "d-oikf3zfx"])} size="sm" variant="outline">
        {gone.length > 0 ? "Bring them back" : "Take two rows out"}
      </Button>
    </div>
  );
}

export default {
  title: "List",
  group: "Collections",
  states: {
    "A full list: J and K move, Enter opens, Escape closes": FullList,
    "One group closed, one with a part of its rows": () => (
      <div className={frame}>
        <List label="Jobs">
          <ListGroup count={3} defaultOpen={false} label="Needs you" {...STAGE.waiting}>
            {JOBS.slice(0, 3).map((job) => (
              <ListRow key={job.code} {...row(job)} />
            ))}
          </ListGroup>
          <ListGroup count="2 of 41" label="Merged" {...STAGE.merged}>
            {JOBS.slice(-2).map((job) => (
              <ListRow key={job.code} {...row(job)} />
            ))}
          </ListGroup>
        </List>
      </div>
    ),
    Loading: () => (
      <div className={frame}>
        <List label="Jobs" loading />
      </div>
    ),
    Empty: () => (
      <div className={frame}>
        <List label="Jobs" placeholder={<EmptyPane body="Jobs show up here once they are filed." icon={ListIcon} title="No jobs yet" />} />
      </div>
    ),
    Failed: () => (
      <div className={frame}>
        <List
          label="Jobs"
          placeholder={
            <EmptyPane
              action={
                <Button variant="outline">
                  <RotateCwIcon />
                  Try again
                </Button>
              }
              body="The connection dropped. Try again in a moment."
              icon={ServerOffIcon}
              title="The jobs could not load"
              tone="destructive"
            />
          }
        />
      </div>
    ),
  },
} satisfies Demo;
