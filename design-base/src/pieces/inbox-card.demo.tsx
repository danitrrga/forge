import { ChevronRightIcon, CircleAlertIcon, GitMergeIcon, GitPullRequestIcon, MessageCircleQuestionIcon, RotateCcwIcon, SendIcon } from "lucide-react";
import { useState } from "react";
import type { Demo } from "@/gallery/demo";
import { Button } from "@/ui/button";
import { Textarea } from "@/ui/textarea";
import { useKeyOwner } from "./_sample";
import { InboxCard } from "./inbox-card";

const frame = "max-w-xl";
const nothing = () => {};

function Meta({ code, pullRequest }: { code: string; pullRequest?: string }) {
  return (
    <>
      <span className="font-mono">{code}</span>
      {pullRequest ? (
        <a className="focus-ring inline-flex items-center gap-0.5 rounded-2xs underline-offset-2 hover:text-foreground hover:underline" href={`#${pullRequest}`}>
          <GitPullRequestIcon aria-hidden className="size-3" />
          {pullRequest}
        </a>
      ) : null}
      <a className="focus-ring ms-auto inline-flex items-center gap-0.5 rounded-2xs font-medium text-foreground underline-offset-2 hover:underline" href={`#${code}`}>
        Open job
        <ChevronRightIcon aria-hidden className="size-3" />
      </a>
    </>
  );
}

function Review() {
  const { enabled, area } = useKeyOwner();
  const [said, setSaid] = useState("Nothing yet");
  const [text, setText] = useState("");
  return (
    <div className={`${frame} flex flex-col gap-2`} {...area}>
      <InboxCard
        actions={[
          { label: "Dismiss", shortcut: "no", onAct: () => setSaid("Dismissed") },
          { label: "Request changes", icon: SendIcon, disabled: text.trim() === "", onAct: () => setSaid("Changes requested") },
          { label: "Merge", shortcut: "yes", icon: GitMergeIcon, variant: "default", onAct: () => setSaid("Merged") },
        ]}
        age="6m"
        body="Nothing blocks this merge. Merges wait for you while this project is on trial."
        href="#d-p6qxktdz"
        icon={GitPullRequestIcon}
        keys={enabled}
        meta={<Meta code="d-p6qxktdz" pullRequest="#862" />}
        onLater={() => setSaid("Later")}
        reason="Would merge"
        source="shop/web"
        title="Remove unused imports"
        tone="info"
      >
        <Textarea aria-label="What to change" onChange={(event) => setText(event.target.value)} placeholder="Tell the agent what to change" value={text} />
      </InboxCard>
      <p className="text-muted-foreground text-xs" role="status">
        {said}
      </p>
    </div>
  );
}

const question = {
  age: "3h",
  body: "Should the limit count per API key or per client address? Partners share one address, so a limit by address alone would block them.",
  icon: MessageCircleQuestionIcon,
  reason: "Question",
  source: "shop/api",
  title: "Add rate limiting to the public API",
  tone: "primary",
} as const;

const CHOICES = ["Per API key", "Per client address", "Per API key, and per client address for anonymous calls"].map((label) => ({ label, onAct: nothing }));

function Question() {
  const [text, setText] = useState("");
  return (
    <InboxCard
      {...question}
      actions={[{ label: "Send answer", icon: SendIcon, variant: "default", disabled: text.trim() === "", onAct: nothing }]}
      choices={CHOICES}
      className={frame}
      href="#d-72sellv3"
      meta={<Meta code="d-72sellv3" />}
      onLater={nothing}
    >
      <Textarea aria-label="An answer of your own" onChange={(event) => setText(event.target.value)} placeholder="Add a note, or answer in your own words" value={text} />
    </InboxCard>
  );
}

/** What a page does with an answer: it is sent, and here it always fails. */
function useAttempt() {
  const [sending, setSending] = useState<string | null>(null);
  const [failed, setFailed] = useState(0);
  const attempt = (label: string) => ({
    label,
    loading: sending === label,
    onAct: () => {
      setSending(label);
      setTimeout(() => {
        setSending(null);
        setFailed((times) => times + 1);
      }, 1500);
    },
  });
  return { attempt, failed };
}

function Choices() {
  const { attempt, failed } = useAttempt();
  return (
    <InboxCard
      {...question}
      choices={CHOICES.map(({ label }) => attempt(label))}
      className={frame}
      error={failed > 0 ? `The answer did not reach the agent (sent ${failed}×). Try again.` : undefined}
    />
  );
}

const failure = {
  age: "2h",
  body: "The agent stopped after three attempts at the same test.",
  icon: CircleAlertIcon,
  reason: "Agent gave up",
  source: "shop/web",
  title: "Add integration tests for refunds",
  tone: "destructive",
} as const;

function Retry() {
  const { attempt, failed } = useAttempt();
  return (
    <InboxCard
      {...failure}
      actions={[
        { label: "Dismiss", onAct: nothing },
        { ...attempt("Retry job"), icon: RotateCcwIcon, variant: "default" },
      ]}
      className={frame}
      error={`The retry did not start: the job moved on in the meantime.${failed > 0 ? ` Tried again ${failed}×.` : ""}`}
      onLater={nothing}
    />
  );
}

export default {
  title: "Inbox card",
  group: "Decisions",
  states: {
    "A review: Y merges, N dismisses, J is for later; Escape leaves the box": Review,
    "A question with choices": Question,
    "Choices alone: an answer is sent, and fails": Choices,
    "A failure": () => (
      <InboxCard
        {...failure}
        actions={[
          { label: "Dismiss", onAct: nothing },
          { label: "Retry job", icon: RotateCcwIcon, variant: "default", onAct: nothing },
        ]}
        className={frame}
        meta={<Meta code="d-jdck5ium" />}
        onLater={nothing}
      />
    ),
    "Sending the answer": () => (
      <InboxCard {...question} actions={[{ label: "Send answer", icon: SendIcon, variant: "default", loading: true, onAct: nothing }]} choices={CHOICES.slice(0, 2)} className={frame} onLater={nothing}>
        <Textarea aria-label="An answer of your own" defaultValue="Per API key. Leave the status route out of it." disabled />
      </InboxCard>
    ),
    "The action failed; Retry sends it again": Retry,
    "Nothing to decide but to read": () => <InboxCard className={frame} icon={CircleAlertIcon} meta={<Button size="sm" variant="outline">Open settings</Button>} reason="Notice" title="The nightly run is switched off" />,
  },
} satisfies Demo;
