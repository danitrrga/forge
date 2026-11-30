<!-- referent: pstack plugins/pstack/skills/poteto-mode/playbooks/pause-safely.md @36885ea (nothing irreversible before the cut, all on disk, the first action on resuming), in words of its own -->
# The stop

The first version; the owner will polish what it shows. It is a hard stop: it ends your turn, every time, whatever the critiques said. Nothing irreversible has happened: you write no stage and make no worktree or branch here, and the code starts only when the owner types `/fwx:execute` (this window or a fresh one: the same command picks the plan up from disk). With `--unattended` in the arguments there is no stop: end with the last `fwx plan status` line printed (the factory path, paused in v2).

## 1. Before the execution

Read the claim check's summary, which step 2 already read before the plan (launch it now, on the frozen `context.md`, if the chain was resumed and it never ran, and wait for it: a false claim then goes back to the discuss as step 2 says, and there is no stop). Run `fwx plan status <phase folder>` (no step) first: its first line must say `finished` (otherwise this is not the stop: go back to the step it names), and the word of `premortem` and `postmortem` says which has objections. Read only `## Failure reasons` of `premortem.md` and `## Findings` of `postmortem.md`, when each says `objections`. Then write one message, in the owner's language, with these parts in this order:

1. **The playback** of everything decided, as `${CLAUDE_PLUGIN_ROOT}/skills/discuss/references/playback.md` says (the problem, what we are building, the call-outs).
2. **The final check.** What the claim check found: a claim of `context.md` that is false, unproven or contradicted, and anything the change touches that the context never named, each a numbered question that ends with `Recommended: <n>, because <reason>`; what the code settles you say as fact. A false claim means the frozen `context.md` is wrong, so it sends the phase back to the discuss, not to a replan.
3. **The objections** of the pre-mortem and of the post-mortem, each numbered and ending with `Recommended: <n>, because <reason>`. They were not asked before: the planner has already addressed those of the pre-mortem. Say plainly when there are none.
4. **The plan:** open `plan.md` (each part's, when the plan has subphases) for the owner the way the user's instructions say, because he does not see tool output, and name it as the last line of the message.

End the message with what he can do: type `/fwx:execute` to build; ask for a replan with the post-mortem's objections (first write each objection he accepts as a line of `## Decisions` in `context.md`, in plain words and the line form of its template, with his words: `- <the objection and what changes>. Owner: "<his words>". Rejected: <what he turned down>.`, so the planner reads it there; then stage `planning` and step 3 of `SKILL.md`); or say the intent was misread, which goes back to the discuss. A revision he asks for is not a confirmation: it goes back to the discuss, and `/fwx:premortem` gives the playback again. There is no way to skip this stop.

## 2. After a part's review amended the plan

When the owner decides something in the review of a part that is not a defect (`skills/execute/references/phase-review.md`), the planner amends the plan and the post-mortem reads it again. The stop applies again only when that post-mortem has objections, because he has just decided: a numbered question with `Recommended:`, whose options are going on with the correction, a replan, or back to the discuss. Write no stage, make no worktree: the part's branch and its `executing` row already exist, and a second `git worktree add` of that branch fails.
