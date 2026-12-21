import { CheckIcon, FilePenIcon, FlagIcon, HistoryIcon, type LucideIcon, MessageSquareIcon, PlayIcon, RotateCwIcon, SearchIcon, ServerOffIcon, SquareTerminalIcon, TagIcon, UserPlusIcon } from "lucide-react";
import { useState } from "react";
import type { Demo } from "@/gallery/demo";
import { Badge } from "@/ui/badge";
import { Button } from "@/ui/button";
import { ActivityEntry, type ActivityEntryProps, ActivityList } from "./activity-list";
import { EmptyPane } from "./empty-pane";

const frame = "max-w-3xl rounded-lg border p-2";
const log = "whitespace-pre-wrap";

const CHANGE = `-  <Button type="submit" disabled={!valid}>
+  <Button type="submit" disabled={!valid || !ready}>`;

const OUTPUT = `checkout.spec › pays with a saved card
  20 runs, 20 passed
Done in 41s`;

const RUN: readonly (ActivityEntryProps & { id: string })[] = [
  { id: "say", time: "11s", icon: MessageSquareIcon, title: "Pay is enabled before the payment field is ready. One browser loads it later, so the test clicks too early and the click is lost." },
  { id: "report", time: "0s", icon: FlagIcon, title: <Badge dot tone="info" variant="outline">Implementing</Badge>, body: "Holding Pay until the payment field says it is ready" },
  { id: "read", time: "<1s", icon: SearchIcon, tone: "info", title: <code>Read src/checkout/pay-button.tsx</code>, body: "84 lines", bar: { from: 0.02, to: 0.05 }, duration: "<1s", children: <pre className={log}>{CHANGE.split("\n")[0]?.slice(3)}</pre> },
  { id: "edit", time: "2s", icon: FilePenIcon, tone: "chart-3", title: <code>Edit src/checkout/pay-button.tsx</code>, body: "1 line added, 1 removed", bar: { from: 0.18, to: 0.3 }, duration: "2s", children: <pre className={log}>{CHANGE}</pre> },
  { id: "fail", time: "9s", icon: SquareTerminalIcon, tone: "destructive", title: <code>npm run typecheck</code>, body: "Cannot find name 'ready'", bar: { from: 0.42, to: 0.6 }, duration: "failed", children: <pre className={log}>pay-button.tsx(31,52): Cannot find name 'ready'.</pre> },
  { id: "test", time: "21s", icon: SquareTerminalIcon, tone: "warning", title: <code>npm test -- checkout --repeat 20</code>, body: "20 passed", bar: { from: 0.62, to: 1 }, duration: "41s", children: <pre className={log}>{OUTPUT}</pre> },
];

function Live() {
  const [shown, setShown] = useState(5);
  const over = shown > RUN.length;
  const entries = RUN.slice(0, shown);
  return (
    <div className="flex flex-col items-start gap-3">
      <div className={`${frame} w-full`}>
        <ActivityList current={over ? undefined : { title: shown < 6 ? "Agent working" : "Checking the change", body: "Verifying · npm test, 20 times on one browser", time: "5m 14s" }} label="Activity of this run">
          {entries.map(({ id, ...entry }, index) => {
            const live = !over && index === entries.length - 1 && Boolean(entry.duration);
            return <ActivityEntry key={id} {...entry} body={live ? undefined : entry.body} duration={live ? "running" : entry.duration} live={live} tone={live && entry.tone === "destructive" ? "warning" : entry.tone} />;
          })}
        </ActivityList>
      </div>
      <Button onClick={() => setShown(over ? 3 : shown + 1)} size="sm" variant="outline">
        {over ? "Start again" : "Next entry"}
      </Button>
    </div>
  );
}

const PEOPLE: readonly { id: string; time: string; icon: LucideIcon; who: string; what: string; on: string }[] = [
  { id: "1", time: "5m", icon: MessageSquareIcon, who: "Reviewer", what: "answered a question on", on: "Add rate limiting to the public API" },
  { id: "2", time: "42m", icon: CheckIcon, who: "You", what: "merged", on: "Remove unused imports" },
  { id: "3", time: "3h", icon: UserPlusIcon, who: "Builder", what: "took over", on: "Translate checkout into German and French" },
  { id: "4", time: "1d", icon: TagIcon, who: "You", what: "raised the priority of", on: "Fix the timezone bug in invoice due dates" },
];

export default {
  title: "Activity list",
  group: "Collections",
  states: {
    "A run being written: a row with details unfolds": Live,
    "A feed: who did what": () => (
      <div className={frame}>
        <ActivityList label="Latest changes">
          {PEOPLE.map(({ id, time, icon, who, what, on }) => (
            <ActivityEntry
              icon={icon}
              key={id}
              time={time}
              title={
                <>
                  <span className="font-medium">{who}</span> <span className="text-muted-foreground">{what}</span>{" "}
                  <a className="focus-ring rounded-2xs underline-offset-4 hover:underline" href={`#${id}`}>
                    {on}
                  </a>
                </>
              }
            />
          ))}
        </ActivityList>
      </div>
    ),
    "An entry open, one with a figure and nothing to unfold": () => (
      <div className={frame}>
        <ActivityList label="Activity of this run">
          <ActivityEntry bar={{ from: 0, to: 0.1 }} duration="4s" icon={PlayIcon} time="0s" title="The run started in a new worktree" />
          <ActivityEntry bar={{ from: 0.1, to: 0.7 }} defaultOpen duration="41s" icon={SquareTerminalIcon} time="4s" title={<code>npm test -- checkout --repeat 20 --reporter list --project the-browser-that-fails</code>} tone="success">
            <pre className={log}>{OUTPUT}</pre>
          </ActivityEntry>
        </ActivityList>
      </div>
    ),
    Loading: () => (
      <div className={frame}>
        <ActivityList label="Activity" loading />
      </div>
    ),
    Empty: () => (
      <div className={frame}>
        <ActivityList label="Activity" placeholder={<EmptyPane body="What the agent does shows up here, as it does it." icon={HistoryIcon} title="Nothing has happened yet" />} />
      </div>
    ),
    Failed: () => (
      <div className={frame}>
        <ActivityList
          label="Activity"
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
              title="The activity could not load"
              tone="destructive"
            />
          }
        />
      </div>
    ),
  },
} satisfies Demo;
