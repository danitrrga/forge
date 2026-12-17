---
name: premortem
description: "Closes the discussion and runs the checks before any code (freeze, pre-mortem, plan, post-mortem), then stops for the owner. Use only when the owner says 'premortem'."
argument-hint: "[v1 --phase 8.1] [model: <name>]"
---
<!-- referent: pstack plugins/pstack/skills/thermos/SKILL.md @36885ea (one agent per step, waited for) and plugins/pstack/skills/poteto-mode/playbooks/session-pickup.md @36885ea (step 0: read the trail, redo nothing) -->
<!-- Differs from the referents: the steps are the phase's stage rows, run in one conversation with no owner question between them; the agent reads its own brief, so the brief never enters this conversation; the model comes from the project's configuration unless the owner names another, and then a Claude model is the launch's model and another provider's runs through Orca; the chain ends in a stop that only his own ask to execute passes (`execute`, typed or said). -->

The owner asked for this (asked for `premortem`, typed or said it in his own message): that is his sign-off of the discuss. Carry the phase from here to the stop alone, with `$(fwx path playbooks/orchestrating.md)` (read it first: who speaks, agents, stages, questions, ownership, back to the discuss). You write no code, and the owner is asked nothing until the stop.

Your argument is `$ARGUMENTS`: nothing or a phase (`v1 --phase 8`, or `v1 --phase 8.1` for a part), and optionally `model: <name>`, the model of the critiques (Claude's: the `model` of the launch; Gemini's or Codex's: `references/another-model.md`). Started from his words rather than typed, the argument is the phase he named or nothing, never one he did not name; a bare number ("phase 8") takes the milestone that the refusal of `fwx phase find 8` names (`v1 --phase 8`). `--unattended` in it means nobody can answer: there is no stop, and the chain ends with the last `fwx plan status` line printed. That path belongs to the factory, which is paused in v2, and nothing here starts execution unattended; this text never tells you to pass the flag.

## Where you are

Take `model: <name>` and `--unattended` out of `$ARGUMENTS`, then run `fwx phase find <the rest>`: the folder it prints is the phase. Exit 1 (no such phase, or none bound and several open): ask the numbered question of the Questions rule from the open phases it lists on stderr. When the command refuses, show its refusal line to the person as it is and do what it names (never add `--take` unless the person asked). Run `fwx plan status <folder>` (no step): it prints the stage, whether the chain is finished, each step's word, the size and each part. Then read `context.md`. Redo nothing: the stage says where to go on, and the word of a step says whether it finished.

- `discuss` (or none): step 1. `premortem`: step 2. `planning`: step 3. `postmortem`: step 4.
- The chain is finished (`$(fwx path playbooks/stage-commands.md)` says how to tell): step 5, the stop again.
- An `executing` row anywhere in the phase or its parts: the checks are past. Say `execute` continues it and stop.
- `closed` or `cancelled`: say so and stop.

The last row is already written, so skip the "Stage ..." sentence of the step you resume at (the table refuses a stage after itself).

## The launch of a critique or the plan

Steps 2, 3 and 4 launch one agent the same way; `<step>` is `premortem`, `plan` or `postmortem`.

On a resume, run the status of the step (3 below) first: `done` means it already finished, so launch nothing and go on to the next step; relaunch only when it is not done.

1. `fwx plan brief <dir> <step> --head` prints `{agent, model, round, launch}`. Exit 1: the phase is not ready; exit 2: the folder or the configuration cannot be used. Tell the owner the message and stop.
2. Launch as `launch` says, with that `model` unchanged: in Claude Code the `Agent` tool with that `agent` as `subagent_type`; in any other session an Orca worker (`fwx agent start <role> --size <size> --brief FILE`, then `fwx agent wait <dispatch>` in the background, and `orca orchestration worker-release --dispatch <dispatch>` once it settled), FILE being the output of `fwx plan brief <dir> <step>` with the flags below, written to your scratch folder, and the language named in a line at its end. The `Agent` text that follows holds for both: the owner set the model for this size of work, and a default from elsewhere in the session does not replace it (his `model: <name>` replaces it, for a critique). The prompt is "Run `fwx plan brief <dir> <step>` and follow it." with `--unattended` added if it applies (and `--diff <base>..<branch>` for a post-mortem of a job that came back), then "Write in <language>." A launch returns at once: wait for the completion notice before step 3. If the launch fails or the agent returns an error, launch it once more the same way. A later round of a step in this conversation (a replan, the post-mortem of an amended plan) goes, in Claude Code, to the agent that ran the step before, by `SendMessage` with the same prompt, so its cache holds; launch a new one only when `--head` prints another `agent` or `model` or that agent cannot be reached. An Orca worker is started again each round.
3. `fwx plan status <dir> <step>` (with `--unattended` if it applies) prints `{status, reason, phase_dir}`. On `failed`, launch the agent once more the same way and run the status again; a second `failed` is told to the owner as it is, and you stop. The first word of `reason` is the verdict of a critique (`ok`, `objections`, `back-to-discuss`); a `back-to-discuss` carries the critique's sentence after the colon.

## 1. Close the discussion

Stage `discuss` is already the phase's; write no row.

1. When `Surfaces` of the draft `context.md` lists `ui`, and before anything else:

   > Before closing the discussion, check that every screen, component or flow the work changes has a settled page listed under `## Approved UI` in `context.md` (a path under `demo/settled/`), or a waiver line `none: <screen>: <his words>` for it. If one has neither, do not start the chain and write no stage: tell him in plain words which screen has no settled prototype, and that the discussion goes on with it (`discuss`). His asking for `premortem` does not waive it; only a sentence of his naming the screen does, and you record it as that waiver line.

2. **Demo in the app.** With UI and `verdict_command` (`fwx discuss --json`), launch `demo` (`models.demo.normal`) to run it in the app; a UI change goes back to the discuss.
3. **Freeze.** Rewrite the discuss's draft `context.md` as final, with the sections of `$(fwx path templates/phase/context.md)` and the `Approved UI` its demos settled.
4. **The claim check.** Launch one `researcher` (`models.researcher.normal`) in the background with the absolute path of `context.md`: it checks every claim in them against the code and the documents and lists who and what the change touches (callers, documents, other phases, rules, ADRs). It runs beside the pre-mortem; step 2 reads its summary before the plan.

## 2. Pre-mortem

Stage `premortem`. The pre-mortem always runs. Launch it as above, with `<step>` `premortem`. The status:

- `failed`: say so and stop. `back-to-discuss`: Back to the discuss of `orchestrating.md`.
- `ok` or `objections`: read the claim check's summary now (wait for its completion notice; it runs beside the pre-mortem). A claim of `context.md` that is false, unproven or contradicted stops the chain here: Back to the discuss of `orchestrating.md`, with the claim as the reason, because the planner would plan from a wrong context. What the code settles you say as fact, and the stop shows the result. Otherwise step 3.
- The objections are not asked now: the planner addresses them, and the stop shows them.

## 3. Plan

Stage `planning`. Launch the planner (`<step>` `plan`). The planner writes one `plan.md` per part, sets `size.tag`, and a planner that finds the intent misread writes no `plan.md` and replies `back-to-discuss` with its sentence: Back to the discuss, with that sentence as the reason. Otherwise run `fwx plan lint <dir>`: on exit 1 with `plan.md: file: missing`, launch once more and check again; on any other exit 1, `SendMessage` its output to the same agent, once, as the errors to fix before it replies as before, and wait for its notice. Then the status as above.

## 4. Post-mortem

Read `size.tag` in the first lines of the frontmatter of each part's `plan.md` (`head -5`): when every part is `small` the post-mortem is skipped, because the planner's own checks stood in for it, and you go on to step 5 with no stage `postmortem` (`fwx wave run` still stops a small plan that has no post-mortem and no `security_review`); the owner can ask for one anyway. A job that came back from the factory runs it even when the plan is `small`, with `--diff <base>..<branch>` (`skills/execute/references/factory-return.md`). Otherwise: stage `postmortem`, launch it (`<step>` `postmortem`). `failed`: say so and stop. `back-to-discuss`: Back to the discuss. Read only the frontmatter and `## Findings` of `postmortem.md`. A reply with `blockers=0` ends the rounds: start no replan for its warnings; the stop lists them.

## 5. The stop

Read `$(fwx path skills/premortem/references/stop.md)` and do what it says: you end your turn there, and only the owner's own ask to execute (`execute`, typed or said in his message) goes on.
