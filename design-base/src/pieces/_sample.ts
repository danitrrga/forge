import { CircleAlertIcon, CircleCheckIcon, CircleDashedIcon, CircleDotIcon, CircleXIcon, GitPullRequestArrowIcon } from "lucide-react";
import { useEffect, useId, useState } from "react";
import type { ItemIcon, ItemStatus } from "./_item";

/* Invented jobs, the same for the list and the board, so the two are seen side by side as one product's screens. */

export const STAGE = {
  queued: { icon: CircleDashedIcon, tone: "neutral" },
  building: { icon: CircleDotIcon, tone: "chart-2" },
  checking: { icon: CircleDotIcon, tone: "warning" },
  review: { icon: GitPullRequestArrowIcon, tone: "chart-1" },
  waiting: { icon: CircleAlertIcon, tone: "primary" },
  merged: { icon: CircleCheckIcon, tone: "success" },
  failed: { icon: CircleXIcon, tone: "destructive" },
} as const satisfies Record<string, ItemIcon>;

export interface Job {
  code: string;
  title: string;
  stage: keyof typeof STAGE;
  status: ItemStatus;
  agent: string;
  age: string;
  cost?: string;
}

const QUESTION: ItemStatus = { label: "Question", tone: "primary" };
const WORKING: ItemStatus = { label: "Working", loading: true };
const SLOT: ItemStatus = { label: "Waiting for a slot" };
const WATCHING: ItemStatus = { label: "Watching main" };

export const JOBS: readonly Job[] = [
  { code: "d-sw2by5mc", title: "Migrate transactional emails to templates", stage: "waiting", status: QUESTION, agent: "Builder · Large", age: "5m", cost: "$0.52" },
  { code: "d-r4qdmuyb", title: "Upgrade the web framework to 16.4", stage: "waiting", status: QUESTION, agent: "Builder · Medium", age: "12m", cost: "$0.37" },
  { code: "d-72sellv3", title: "Add rate limiting to the public API", stage: "waiting", status: QUESTION, agent: "Reviewer · Large", age: "3h", cost: "$0.84" },
  { code: "d-jdck5ium", title: "Add integration tests for refunds", stage: "failed", status: { label: "Agent gave up", tone: "destructive" }, agent: "Builder · Large", age: "2h", cost: "$2.10" },
  { code: "d-vmmhpsho", title: "Add a schema for the orders API", stage: "queued", status: SLOT, agent: "Builder · Default", age: "4m" },
  { code: "d-2uvub6oc", title: "Translate checkout into German and French", stage: "queued", status: SLOT, agent: "Writer · Default", age: "4m" },
  { code: "d-cynrkkk2", title: "Fix the flaky checkout test", stage: "checking", status: WORKING, agent: "Reviewer · Large", age: "4m", cost: "$1.28" },
  { code: "d-oikf3zfx", title: "Cache product search results between requests", stage: "building", status: WORKING, agent: "Builder · Default", age: "5m", cost: "$0.08" },
  { code: "d-2u37zpml", title: "Add dark mode to the settings page", stage: "building", status: WORKING, agent: "Builder · Medium", age: "5m", cost: "$0.11" },
  { code: "d-rm2diuhn", title: "Add CSV export to the orders dashboard", stage: "review", status: { label: "CI running", loading: true }, agent: "Builder · Large", age: "5m", cost: "$0.39" },
  { code: "d-p6qxktdz", title: "Remove unused imports", stage: "review", status: { label: "Ready to merge", tone: "success" }, agent: "Builder · Default", age: "18m", cost: "$0.05" },
  { code: "d-ih6s224b", title: "Fix the timezone bug in invoice due dates", stage: "merged", status: WATCHING, agent: "Builder · Large", age: "27s", cost: "$0.61" },
  { code: "d-q6vobllf", title: "Paginate the orders endpoint", stage: "merged", status: WATCHING, agent: "Reviewer · Medium", age: "1d", cost: "$0.44" },
];

/* List keys listen on the whole window, so only one demo of a page may have them: the first, until the pointer or the focus enters another. */
let owner: string | null = null;
const listeners = new Set<() => void>();

function own(id: string | null) {
  owner = id;
  for (const listener of listeners) listener();
}

export function useKeyOwner() {
  const id = useId();
  const [mine, setMine] = useState(false);
  useEffect(() => {
    const listener = () => setMine(owner === id);
    listeners.add(listener);
    if (owner === null) own(id);
    else listener();
    return () => {
      listeners.delete(listener);
      if (owner === id) owner = null;
    };
  }, [id]);
  const take = () => own(id);
  return { enabled: mine, area: { onPointerEnter: take, onFocus: take } };
}
