# 6.2 Weekly improvement with Musk's algorithm

The weekly analyses (6.1) and this part proposes: a gather context written once by a script, Musk's five steps (is it necessary?, delete, simplify,
accelerate, automate) as blocks of their own, in series and in that order, each one a different `vision` agent that starts from that context and receives only the result
of the previous one, a synthesis and blocks on a page that the owner approves, rejects or modifies. What is approved comes out as Linear issues in `forge` that the owner works on
in his session; the weekly never changes the system and runs on Sundays at 19:00 through Orca (6.3 U5). The code enforces two rules: no step works
on something that an earlier one removed, and every fix goes in the strongest layer possible (`layer`: `code`, `check`, `prose`, `skill`). In addition, two different
workflows, one for the engine (advanced) and one for project profiles (simple), and the `improve` skill for single parts. The five steps run in all the branches and in the
three workflows, `project-config` included (`discuss.md` «Musk en la revisión de los perfiles»). Opus on "is it necessary?", "delete", the whole engine review and the
synthesis; Sonnet on simplify, accelerate and automate. All in the `fwx` repo.

## Units

**Order.** It starts with 6.1 merged (its store) and the branch rules of the tree approved in 2.1. W1: U1a, U1b, U2, U3, U4c. W2: U4a, U4b, U5, U5b, U6. W3: U7,
U8. W4: U9. W5: U10. Cap of executors at once: 3 with the owner present, 4 with nobody, together with whatever of 6.3 is running. No pair of a wave touches the same
file. Measurement window, alone: 6.1 U9, 6.1 U10, 6.2 U9. Branch `feat/6.2-improve`, one worktree per unit; PR after U9. The text units (U1a, U1b, U5,
U7, U8) carry a `copied-from:`/`referent:` header and a separate review (brief of `HANDOFF-NEW-SESSION.md` §3 with `research/prompt-writing.md`). Nothing personal in
the repo; what `discuss.md` cites lives in `~/dev/Projects/forge/framework-discuss/plan/6.2-review/`. The referents of `/tmp/pstack-src` and
`/tmp/harness-src`: if they are missing, they are cloned whole and the cited commit is checked. They ask other parts for: **6.1** U9b, measure with
`scripts/bench/auto_mode.py run` the commands `Bash(fwx improve *)`, `Bash(fwx linear create *)`, `Bash(fwx linear comment *)`,
`Bash(python3 <forge>/scripts/design/design.py verdict *)` and Read/Write under `<analytics_dir>/improve/`; that `fwx weekly run` launch `improve` and the other two
with what `fwx improve args` prints and respect `skip`. **6.3** U5, the Orca automation of the weekly (`framework.weekly.trigger`, Sunday 19:00, created
`--disabled`, turned on by `consent-run` after the first run by hand); that the generator pass `framework.weekly.improve` to the `weekly` of `.claude/fwx.json`;
`forge harness tag|list --json` (U1) and `forge metrics` with workflow
agents (U6). **3.4** U0a (whether `agentType` restricts tools) and `tests/workflow_stub.mjs` (U5a). **Orchestrator:** `fwx improve` in the command list of
`00-division.md` §3.8; `principles.md` is no longer written by this part (Appendix A).

### U1a · Write the `improve.md` playbook
- **Model:** Opus: it fixes the shape of the cycle and the branch rules that `vision` will read.
- **Depends on:** branch rules approved in 2.1; `principles.md` of phase 2; writing guide (exists).
- **Files:** `fwx/playbooks/improve.md` (create).
- **Changes:** the playbook of the whole cycle, up to 700 words (what only some branches use, in a linked final section): inputs from 6.1; the route (the
  node "which large part is affected?" of the tree); the gather context, written once; the six branches with their "failure of this part" rule and their measure, as
  the tree draws them (`CLAUDE.md`; skills and MCPs; workflows, prompts and playbooks with agents, model per role and limits, `discuss.md`
  «Van dentro de la rama de workflows y prompts»; hooks and guards and tools, different branches, `discuss.md`
  «Si, hooks y guards son una rama y tools es otra»; memory); the five steps, in all the branches (`discuss.md` «El algoritmo de Musk va en orden»); what the code imposes and
  why (Musk's spoken sentences about optimizing what should not exist and about not accelerating before deleting live here, not in the text of a step); the
  four values of `layer` with the owner's reason (`discuss.md` «La prioridad de los arreglos») and the sources of `../research/principles-proposal.md` §1; blocks and their
  validation, page, channel, consolidation, upkeep, capture, `part` and `deep-delete` modes, args contract. The attributions to people go here, not in
  an agent (check 12 of the guide). It points to `principles.md` without copying it. Referent: pstack `reflect/SKILL.md` @36885ea.
- **Control:** None new: it is a specification that the owner reads; `fwx playbooks check --tree` (2.1 U7) and `tests/test_notice.py` (2.4 U10) have already been seen to fail.
- **Done when:** `python3 tests/test_notice.py` passes; the separate review is in the PR.

### U1b · Write the engine and profile playbooks
- **Model:** Sonnet.
- **Depends on:** U1a only for the coherence of terms (U1a's glossary in the brief).
- **Files:** `fwx/playbooks/engine-review.md` (create), `fwx/playbooks/project-config.md` (create).
- **Changes:** two different playbooks, not one with two machines (`discuss.md` «dos workflows distintos»). `engine-review.md`, the advanced one: forge's pieces
  (generators of `forge sync`, rows of `forge doctor`, hook rows, modules of `forge/`, `scripts/`, `hooks/`), evaluated by findings caused in the
  engine, hook failures (weak point 15) and churn of `fix(` commits; it names the already existing skills that the engine needs and the profiles one does not (The owner's "skill set"),
  without creating any. `project-config.md`, the simple one: per project with sessions, only its skills and MCPs (`discuss.md`
  «por eso dentro de esa parte pondría solo skills y MCPs»), with the five steps and not only the first two (`discuss.md` «Musk en la revisión de los perfiles»); usage source `forge metrics NAME --usage` (4.2) outside
  `weekly.projects` and `usage.tsv` of 6.1 inside; the profile's `_*_doc` keys as the place for the reason of each change. Referent: forge
  `.claude/workflows/forge-simplify.js` (lenses and synthesis; "say keep").
- **Control:** None new: specification; `test_notice.py` already seen to fail.
- **Done when:** `test_notice.py` and the separate review pass; no term with two names with respect to `improve.md`.

### U2 · Create the ledger, the validation of proposals and the dispatch
- **Model:** Sonnet.
- **Depends on:** skeleton of 2.2 (`config.py`, `fwx model`).
- **Files:** `lib/fwx/commands/improve.py`, `lib/fwx/improve/{__init__,paths,ledger,collect,blocks_check,settings}.py`, `tests/test_improve_ledger.py`,
  `tests/test_improve_collect.py` (create all).
- **Changes:** `fwx improve <sub>` dispatches to `lib/fwx/improve/<sub>.py:main(argv)`, discovered, so that each unit adds its own. `paths.py`: root
  `<analytics_dir>/improve/`, any write outside it raises an error; without `analytics_dir`, `NOT RUN, NOT ARMED: no analytics_dir` and exit 77. `ledger.py`: rows of
  `ledger.tsv`, current state per proposal, pending ones with age, fingerprint `(machine, target, step)`. `collect.py` validates each `step-<b>-<paso>.json` (Appendix
  C): `step` is the one in its name, `questioned` only in `requirements`, `context_sha` that of `context-<b>.md` and `carry_sha` that of the `carry-…` of that step; a
  file with another one is discarded whole and it says so. It joins the five steps and removes what simplify, accelerate and automate propose on a piece that the delete step
  proposes to delete in the same run (`removed_pieces(ficheros de paso)`, the one `carry` uses, U5b: `discuss.md`
  «ningún paso trabaja sobre algo que uno anterior quitó»); it removes what is equal to a rejected one (same machine, piece and step) with no more findings than when it was
  rejected; it rejects a target that is not in `machine.json` and does not start with `new:` (the map only lists reversible pieces, so deleting data or history has no
  target) and a deletion whose only evidence is an `unmeasured` usage. It applies the ladder of `discuss.md` «La prioridad de los arreglos»: a `fix`
  proposal without `layer`; in `check`, `prose` or `skill` with a `skipped` that does not name each stronger layer with its reason; a `check` without `runs_in` or with a value outside
  `ci|checks|workflow|doctor` (a hook is not one: decision in force «Keep hooks lean»). A deletion carries the layer of the piece it removes and carries no `skipped`.
  It writes `candidates.json` and prints how much it removed and why. `blocks_check.py`: each candidate in a single block, none invented, `removed_in_exchange` not
  empty, size `big` if it adds or removes a workflow, hook, skill, MCP or agent or has 3 or more proposals, `prediction` mandatory in the big ones, the block's `layer`
  the strongest of its proposals, and a proposal whose `layer` differs from the candidate's carries `moved_from` and only goes towards a stronger layer.
  `settings.py`: the thresholds as configuration (`weekly.improve` in `.claude/fwx.json`, default values here): big 3 proposals, consolidation 7 days and
  4 weeks, capture 3 corrections, stalled phase 14 days, and `step_size` (`requirements`, `delete` and `synthesis` `big`; `simplify`, `accelerate`, `automate` and `route` `normal`) and `machine_size` (`engine: big`: all the
  steps of that machine use that size; `discuss.md` «Musk en la revisión de los perfiles»).
- **Control:** one control per behaviour, each one seen to fail against the bad version; the message stays in the test comment.
  `python3 tests/test_improve_collect.py` and `python3 tests/test_improve_ledger.py`. Expected reds: `simplify kept for a piece another step deletes`;
  `step from another context accepted`; `step from another carry accepted`; a proposal equal to a rejected one with no new findings gets through; a deletion with only
  `unmeasured` use gets through; `skill proposal accepted with no stronger layer considered` (`layer: skill` proposal with empty `skipped`);
  `check with runs_in hook accepted`; a block without `removed_in_exchange` passes; a block with an added skill marked `small` and with no prediction passes; a synthesis that
  moves to a weaker layer passes (`blocks-check accepted a weaker layer`); a write to `../fuera` accepted; with `weekly.improve.big_min: 5` a block of 3
  proposals is still forced to `big`.
- **Done when:** the two tests exit 0 with their twelve controls seen to fail.

### U3 · Create the analytics reader, the machine map and "nothing changed"
- **Model:** Sonnet.
- **Depends on:** `tests/helpers.py` (2.2); the schema that 6.1 gives (Appendix C).
- **Files:** `lib/fwx/improve/{analytics_in,machine,snapshot,check_clean}.py`, `tests/fixtures/improve/run-a/*`, `tests/test_improve_machine.py`,
  `tests/test_improve_clean.py` (create all).
- **Changes:** `analytics_in.py` reads what comes from 6.1; a file that is missing is `NOT RUN, NOT ARMED: <cuál>`; only the `improvable` findings pass to `vision` (`one-off`
  as a count per pattern; those of the `work.review_repeat` signal, marked with their `catchable_by`). `run-a/` fixtures with that schema, which U4-U9 use.
  `machine.py` writes `machine.json`: machine `system` (skills visible per project and in `~/.claude/skills`, MCP servers per project by name and
  type only, rows of hooks and guards, `CLAUDE.md` with its lines, agents, workflows, playbooks, `principles.md`, one piece per role of `framework.models` and per
  limit of `limits`, tools, memory stores via `scripts/sync/memory_doctor.py`), `engine` (what U1b covers) and `projects` (per project with sessions, its
  skills and MCPs). Each piece carries a branch (`claude-md`, `skills-mcp`, `workflows`, `hooks-guards`, `tools`, `memory`), size, origin by
  `git log --diff-filter=A`, layer (hook or guard `check`; `CLAUDE.md`, playbook, agent or workflow `prose`; skill `skill`; the rest `code`) and usage from
  `runs/<run>/usage.tsv` or `unmeasured`. Zero pieces exits 1. It never opens `credentials/` nor prints a value of `env`. `snapshot.py` and `check_clean.py`: HEAD and
  `git status --porcelain` of forge (engine and `.forge-data.git`, without `<analytics_dir>`) and of `fwx`; `check-clean` exits 1 and names each changed file.
- **Control:** `python3 tests/test_improve_machine.py` and `python3 tests/test_improve_clean.py`. Reds: with a toy `~/.claude.json` whose `env` carries
  `TOY-SECRET-VALUE`, the value appears in `machine.json`; without `usage.tsv` the usage comes out `0`; an empty map exits 0; a file touched between `snapshot` and
  `check-clean` in the toy repo gives 0.
- **Done when:** the two tests exit 0 with their four controls; `fwx improve machine --machine system` on the toy HOME prints how many pieces it looked at
  per branch.

### U4a · Create the consolidation, the 10 % signal and the revert proposals
- **Model:** Sonnet.
- **Depends on:** U2, U3.
- **Files:** `lib/fwx/improve/{consolidate,stats}.py`, `tests/test_improve_consolidate.py` (create all).
- **Changes:** `consolidate.py`: for each approved proposal it looks for its issue key in `git log --all --grep` of forge and `fwx` (merge date: `done`); if it is
  from a big block and 7 days have passed and at least `min_sessions` sessions, it compares per session the signals of `prediction.fixes` and `at_risk` before and after
  in equal windows (of the past `verified.jsonl`): `dejó de fallar | sigue | empeoró | sin datos`; the small ones, at 4 weeks. It writes
  `consolidation.json` with the sessions of each side and the small-sample warning; a verdict `empeoró` adds a proposal `kind: revert` with `reverts` (the
  node "revertir: otro issue" of the tree). `stats.py`: of what was deleted and approved, how much came back (proposals with `restores`); with 10 or more deletions and fewer than 10
  % returned, the informational line "perhaps not enough was deleted"; it never blocks.
- **Control:** `python3 tests/test_improve_consolidate.py`. Reds: a big change whose signal disappears comes out `sigue`; with 4 sessions after it comes out with a verdict
  instead of `sin datos`; a small one at a week gets a verdict; `empeoró` produces no revert proposal; the 10 % signal returns a code other than 0.
- **Done when:** the test exits 0 with its five controls.

### U4b · Create the upkeep, the benchmark capture, the new weak points and the args
- **Model:** Sonnet.
- **Depends on:** U2, U3, U4c; `state.py` (2.3); `fwx capacity` (3.4); `forge harness list --json` (6.3 U1), with a fake `forge` in the test.
- **Files:** `lib/fwx/improve/{upkeep,captures,args}.py`, `tests/test_improve_upkeep.py`, `tests/test_improve_args.py` (create all).
- **Changes:** `upkeep.py` over the `.apex/` of each project with the framework (through `state.py`, read only): phases not closed and with no row in `audit.tsv` for 14
  days, `state.md` older than the last row of `audit.tsv`, paths cited in `.md` files of `.apex/` that do not exist; it writes `upkeep.json` (upkeep, not a part
  that is improved). `captures.py`: sessions with 3 or more corrections (`sessions.tsv`) are `kind: capture` candidates with session, project, count, quotes already
  redacted and the how (the `capture.py` command of `bench-capture` if forge has it, or the steps written by hand); each row of `candidates-weak-points.tsv` is a
  `kind: weak-point` proposal for a new row in `data/weak-points.tsv`; it writes `captures.json`. `args.py` prints the args of the workflows (Appendix C), with
  `models` per step: `fwx model vision <size>` according to `weekly.improve.step_size` and, for `engine`, `machine_size` (`discuss.md`
  «Opus en "¿hace falta?" y "borrar", Sonnet en simplificar, acelerar y automatizar» and «Musk en la revisión de los perfiles»), the absolute path of `bin/fwx` and `fwx capacity`; or `{skip: true, reason}`
  with exit 0 when the machine has nothing to look at (projects with sessions; engine with findings caused in the engine or new commits since the last
  review) or, with `--mode deep-delete`, when `forge harness list --json` gives no exact version (`current.label` `untagged`, `<nombre>+changed` or
  `unknown`; without forge, `untagged`): the reason names `forge harness tag <nombre>` so that it is possible to go back after deleting. For `engine` and `projects` it also reads the
  `route.json` of the run (U5b).
- **Control:** `python3 tests/test_improve_upkeep.py` and `python3 tests/test_improve_args.py`. Reds: a phase stalled for 20 days does not come out; a session with 2
  corrections comes out as a capture; without forge in the toy HOME the capture comes out without the how to do it
  (`capture proposal has no manual steps without bench-capture`); with `engine` with no engine findings or new commits `args` prints args instead of `skip`;
  with a `route.json` that assigns a finding to `engine`, `args` prints args (red against one that does not read `route.json`: `args skipped a routed engine`);
  `args --mode deep-delete` with `current.label` `untagged` or `<nombre>+changed` gives `skip` that names `forge harness tag`
  (`deep-delete args printed on an untagged harness`) and with an exact version prints args; `requirements` and `delete` come out with the model of `big` and the other
  three with that of `normal` in `system` and in `projects` (`step models all equal`); `synthesis` comes out with that of `big` (`synthesis on sonnet`); with `--machine engine`
  the five steps come out with that of `big` (`engine step simplify on sonnet`).
- **Done when:** the two tests exit 0 with their nine controls.

### U4c · Change the seed of the `vision` model and the owner's configuration
- **Model:** Sonnet.
- **Depends on:** nothing.
- **Files:** `lib/fwx/config.py`, `tests/test_model.py` (edit); in forge, `config/forge.json` (The owner's data) and `examples/forge.json` (edit).
- **Changes:** the seed of `models` puts `vision.big` on Opus and leaves `small` and `normal` on Sonnet, so that `fwx model vision big` gives the model of the steps of
  questioning and deleting, of the synthesis and of the engine review without any text naming a model (`discuss.md` «Opus en "¿hace falta?" y "borrar"»). The owner's config, which today fixes `vision` on
  Sonnet, is changed by this same unit: `framework.models.vision.big: "opus"` in `config/forge.json` and in `examples/forge.json` (without it, those steps would run on
  Sonnet, against the decision); each file is committed with `forge commit`. 6.3 does not touch it.
- **Control:** `python3 tests/test_model.py`: new case `vision big` expects `opus` and `vision normal` expects `sonnet`; red against the current code
  (`vision big: got sonnet, want opus`). In forge there is no profile with `framework: true` and `forge sync --all` as a dry run stays byte-identical (`cmp`); that the key reaches
  `fwx model` is seen by U9 live.
- **Done when:** `python3 tests/test_model.py` and `python3 tests/test_config.py` exit 0; `python3 bin/fwx model vision big` prints `opus`; `config/forge.json` and `examples/forge.json` carry the key and `forge commit` prints their hashes.

### U5 · Write the `vision` agent, the texts of the steps and the branches
- **Model:** Opus: it is the prompt that decides what the owner sees each week.
- **Depends on:** U1a, U3.
- **Files:** `fwx/agents/vision.md`, `lib/fwx/improve/branches.json`, `lib/fwx/improve/steps/{requirements,delete,simplify,accelerate,automate}.md` (create),
  `fwx/NOTICE` (edit).
- **Changes:** `vision.md` (150-450 words, `color` of `style.md`, tools `Read, Grep, Glob, Write`): the part common to the five steps and to the modes
  `route` and synthesis. It is a critic of the analytics (it may discard a finding with its reason); for each fix, first "which stronger layer fixes it?",
  starting with code ("make the shortest path the correct one"), with one sentence for each layer discarded (`layer`, `skipped`); a finding repeated in
  review and catchable by lint, types or test is proposed as `check`; it writes only its output file; "no proposals" is valid; the text of the
  proposals, in the language of the cited corrections; of the other steps it only knows the name of what it receives. One text per step (40-120 words, the one that
  `brief` copies into the brief), only its own, with the spoken sentence of Musk that defines it and without naming him: `requirements` ("make your requirements less dumb",
  "it must come with a name not a department"; it returns `questioned` and proposes the requirement that changes), `delete` ("try very hard to delete the part or
  process"; the 10 % only informs), `simplify`, `accelerate` ("every process can be sped up"), `automate` ("the final step is automate"); each one except
  `requirements` says that it receives "what remains and what has been proposed so far" and that it should not work on anything else. `route` mode: faced with findings without a piece and
  the owner's concept, it looks at the whole `machine.json` and writes `route.json` (machine and branch of each one). Synthesis mode (criteria copied from pstack
  `reflect/references/synthesizer.md` @36885ea: "Durability", "Decision-changing", "Structural-mechanism check", "Already-covered"; its line in `NOTICE`): it joins
  what each step proposed, in order, and moves each proposal to the strongest layer possible, with `moved_from` and the reason for each layer it discards.
  `branches.json`: the six branches with their distribution rule, their measure and which types of piece and weak points each one looks at, those of hooks and guards and of
  tools as the tree draws them.
- **Control:** a real run of `vision` in synthesis mode on the `run-a` fixture (a `layer: prose` proposal whose `skipped` gives no real reason for
  `check`, when the finding `work.review_repeat` is caught by a lint): with the full text it comes out as `check` with `moved_from: prose`; with the same text without
  the layers section it stays in `prose` (`candidate kept in prose; a lint catches it`). Each text is read by a new agent with the model that will use it (Opus in
  `requirements`, `delete` and the synthesis, Sonnet in simplify, accelerate and automate; review list 15). The rest of the behaviour is exercised by U9.
- **Done when:** the control is seen in the PR with the output of the two cases; the separate review; the five texts fit their budget.

### U5b · Create the gather context, the result between steps and the brief of each step
- **Model:** Sonnet.
- **Depends on:** U3, U2 (ledger and `removed_pieces`); `branches.json` and `steps/` of U5, which in the wave are read from fixtures until it merges.
- **Files:** `lib/fwx/improve/{context,carry,brief}.py`, `tests/test_improve_context.py`, `tests/test_improve_brief.py` (create all).
- **Changes:** `context.py` is the only writer and writes once (`discuss.md` «partan del contexto general que se ha recogido desde el gather context»): it reads
  `analytics_in`, `machine.json`, `ledger.tsv`, `branches.json` and `route.json` if it exists, and writes `context.md` and a `context-<b>.md` per branch with data (the rule
  of the branch, its pieces with their layer, its findings by `piece` or weak point, those of `work.review_repeat` in a section of their own with their `catchable_by`, pending
  and rejected ones with notes, and with `--concept` what the owner brought); in `deep-delete`, all the pieces. It refuses to write if `context.md` already exists in that
  run (exit 2), exits 2 if `route.json` names a branch that `branches.json` does not have, and never opens `credentials/`. `carry.py`
  (`fwx improve carry --branch B --step S`) writes `carry-<b>-<paso>.md` from `context-<b>.md` and the earlier `step-<b>-*.json`: the pieces that remain
  (minus those of `removed_pieces`), each with the `change` line and the layer of what has been proposed so far and, for `delete`, the `verdict` mark of
  `requirements`; nothing of `why`, `evidence`, `questioned` or `rejected_findings` (`discuss.md`
  «recibe solo el resultado del paso anterior (lo que queda), no su razonamiento»). `brief.py`: just before launching a step, a `brief-<b>-<paso>.md` per branch
  with data: text of the step (U5), absolute path and sha of `context-<b>.md` and of the `carry-…`, output schema and absolute path of its own
  `step-<b>-<paso>.json`; no output path of another step. In `deep-delete`, only the `delete` step, without `carry`.
- **Control:** `python3 tests/test_improve_context.py` and `python3 tests/test_improve_brief.py`. Reds: the brief of the `claude-md` branch includes pieces or
  findings of another one; an unknown branch exits 0; a second `context` in the same run overwrites (`context rewritten`); the briefs of the five steps
  of a branch do not carry the same sha (`briefs with 2 different context shas`); the `carry` of `simplify` includes a piece that `delete` proposed deleting
  (`simplify carry lists deleted piece p7`); the `carry` or the brief carries the `why` of the previous step, planted with a mark
  (`delete brief carried requirements reasoning`); the brief names the path of an earlier `step-*.json` (`brief names step-b-requirements.json`); in
  `deep-delete` briefs other than `delete` come out; a `route.json` with an invented branch is accepted (`route to unknown branch accepted`).
- **Done when:** the two tests exit 0 with their nine controls.

### U6 · Create the page and the channel to Linear
- **Model:** Sonnet.
- **Depends on:** U2, U3; Linear client (2.4) with its fake transport; hand-made fixtures of the JSON of U4a and U4b.
- **Files:** `lib/fwx/improve/{page,apply}.py`, `tests/test_improve_page.py`, `tests/test_improve_apply.py` (create all).
- **Changes:** `page.py` writes the `decisions.json` of the verdict: one item per block with `options: [approve, reject, modify]`, `what` with summary, nature and
  return, proposals with their layer and, in those of a soft layer, why each stronger layer was discarded, "what was removed or rewritten in exchange" and, in the big ones, the
  prediction with the warning that "what it may break" is rarely right; blocks from the strongest layer to the weakest (`code`, `check`, `prose`, `skill`; within the
  same one, by impact); pending ones from earlier weeks grouped with their age; a table of about 10 verified findings at random with a seed from the run,
  with more weight on weak points 5 and 6, `marks: ["real","false"]` without `default`; read-only items with consolidation, the 10 % signal and upkeep, and
  those of `revert` with approve and reject; it leaves `proposed` rows. Without `paths.verdict`, it writes a numbered `proposals.md`. `apply.py --answers <json>`: `approve` creates
  per block one issue per proposal with the `general` template (Context, Expected, Evidence, Origin `improve <run> <bloque>`), without `factory`, each body
  redacted with `redact_text` of 6.1, and an `improve-group` comment on each one with the keys of the group and the name `improve-<bloque>-<run>` (only the name:
  `apply` creates neither the branch nor the PR); `reject` only writes the row; `modify` writes a `modify` row and the list to review; the marks go to `marks.tsv`;
  `open` stays pending; `stale` is ignored. Reapplying the same answers creates nothing (ids of the 2.4 client).
- **Control:** `python3 tests/test_improve_page.py` and `python3 tests/test_improve_apply.py`. Reds: approving sends the mutation with `factory`; approving creates a branch or
  PR (`apply created branch improve-…`); rejecting calls the transport or changes a file outside `ledger.tsv`; a fake token planted in a proposal reaches
  the transport; reapplying creates issues twice; a small block shows a prediction; the marks table carries `default`; a `skill` block comes out before a
  `code` one.
- **Done when:** the two tests exit 0 with their eight controls.

### U7 · Create the three workflows
- **Model:** Sonnet.
- **Depends on:** U2-U6, U5b; `tests/workflow_stub.mjs` (3.4 U5a).
- **Files:** `fwx/workflows/{improve,engine-review,project-config}.js`, `tests/test_improve_workflows.py` (create all).
- **Changes:** `improve.js` (machine `system`), phases in this order: **Machine** (runner `snapshot`, `machine`); **Route** (a route `vision`, only if there are
  findings without a piece or a `--concept`; the routes to `engine` or `projects` are launched afterwards by whoever launched it, with `fwx improve args`); **Context** (runner `context`,
  once, before any step); **Requirements, Delete, Simplify, Accelerate, Automate**, the five blocks of the tree, in series: per step, runner `carry` (all
  except Requirements) and `brief` of each branch with data, then a `vision` per branch, in parallel up to `capacity`, and all are awaited before the next step;
  in `deep-delete`, only Delete and all the pieces; the workflow never puts into a prompt what an agent returned, only the path of the brief; **Collect** (runner
  `collect`, `consolidate`, `stats`, `upkeep`, `captures`); **Blocks** (a synthesis `vision`; runner `blocks-check`; if it fails, one more round with the error and
  then `failed`); **Page** (runner `page`); in `finally`, the runner `check-clean`: if it exits 1, `status: failed` with the files. It returns
  `{status, reason, phase_dir}`. Every `agent()` with `model: args.models.<paso>` and `agentType` of the plugin according to 3.4 U0a. `engine-review.js` and `project-config.js` have the same shape
  as `improve.js`, with the five steps, and differ only in `meta`, `machine` and their playbook (`discuss.md` «Musk en la revisión de los perfiles»): the engine one is the
  advanced workflow (all its steps in `big`, through `args.models`) and the profiles one is the simple one (`discuss.md` «muchísimo más sencillo»: only skills and MCPs of
  each project). They are three files because of the decision of «dos workflows distintos». The gate of "something to look at" is not here: whoever launches does not launch it if `args` gave `skip`. Referent: forge `forge-simplify.js` (control).
- **Control:** `python3 tests/test_improve_workflows.py` with `workflow_stub.mjs` (each step agent returns a different mark). Reds: a line changed in
  the common part of `engine-review.js` or of `project-config.js` with respect to `improve.js` passes; a step is launched before the previous one ends
  (`simplify agent launched before delete finished`); the prompt of a step agent carries what another one returned (`delete prompt carried requirements result`);
  `context` is called after launching a step or twice (`context called after steps`); `project-config.js` launches `simplify`
  (`project-config skipped simplify`, with a `project-config.js` that cuts after Delete). That a step does not receive a deleted piece belongs to `carry` (U5b). The explicit-model lint of 2.2 covers each
  `agent()`.
- **Done when:** the test exits 0 with its five controls; separate review in the PR.

### U8 · Write the `improve` skill
- **Model:** Sonnet.
- **Depends on:** U6 (commands), U7 (args and names).
- **Files:** `fwx/skills/improve/SKILL.md`, `fwx/skills/improve/references/*.md` (create).
- **Changes:** 100-500 words, the rare branches in `references/`: (1) **review**: it finds the last page not closed, serves it with
  `design.py verdict --serve` and `wait` in the background, applies with `fwx improve apply`, relaunches `vision` on each `modify` block with the owner's note,
  rewrites that item and waits again; what is not answered stays pending without expiring (a workflow cannot ask for anything midway, which is why this lives here); (2)
  **a single part**: the analytics alone (workflow `analytics`), a branch or machine, or a concept of the owner's (`--concept`, which goes through the route), always with
  the args of `fwx improve args` (with `skip`, it says why and launches nothing); after the workflow, it launches those of `engine` or `projects` that `route.json` left; (3)
  **deep pass** with a new model (`deep-delete`), which `args` only allows with the harness version tagged beforehand: it says the `forge harness tag` command
  and does not take it for granted, and that what was deleted is not verified with a benchmark here; (4) **how others improve**, only if the owner asks: a `researcher` that writes
  `others.md` and then the concept mode. With `framework.weekly.on: false` nothing runs by itself, and the skill says so. Referents: pstack `reflect/SKILL.md` (present and
  wait for the yes before applying) and `thermos/SKILL.md` (a thin wrapper of an agent), both @36885ea.
- **Control:** an observable run: a new agent follows it in the toy world of U9 and must name the command that follows in each branch; without the section
  of `modify` it does not relaunch `vision` (`modify block not re-run`).
- **Done when:** `test_notice.py` and the review list pass; that agent executes it with no doubts about which command follows.

### U9 · Accept end to end and measure the models per step
- **Model:** Sonnet; the orchestrator launches the workflows (only the main session can).
- **Depends on:** U7, U8; Linear key and labels (2.4); first real cycle of 6.1; permission rows measured by 6.1 U9b; own window, after 6.1 U10.
- **Files:** none of the repo, except fixes that come out (each one goes back to its unit with its test); the log goes to `6.2-review/u9.md` (create).
- **Changes:** (1) toy world with the analytics of `run-a`: a skill with no measured usage as zero, a line of `CLAUDE.md` contradicted by two findings, a
  big finding with a prediction, a `work.review_repeat` catchable by a lint; it runs `improve` (`weekly`), `project-config` (it is noted that it launched the five steps) and a single part (branch `claude-md`); it is noted
  in which layer each proposal came out (the lint one, as `check`), that the five `step-*.json` of a branch carry the same `context_sha` and each one the `carry_sha` of
  its summary, that nothing `delete` removed is in the later `carry` and that `context.md` was written once; (2) the owner approves one block and rejects another on the
  page: `[test]` issues in the `forge` project of Linear (permission `discuss.md` «Probar sin límite y preguntar solo lo necesario»), with their group comment,
  without `factory`; (3) `check-clean` and `git status --porcelain` equal before and after a run without approvals; (4) the first real run on the
  first real cycle of 6.1, with the page for the owner; (5) the measurement of the models per step (`discuss.md` «se mide»): tokens and cost of each step and branch, of the engine review and of the synthesis with
  `forge metrics` (6.3 U6), and of each step how many proposals reach a block and how many the owner approves or rejects; (6) whether a permission rule `deny Read`
  on `steps/` stops a step agent from reading an earlier `step-*.json`, and if so, it is asked of 6.1 (owner of `config/framework-permissions.json`).
- **Control:** the acceptance; its control is that of `check-clean` (U3), already seen to fail.
- **Done when:** the success criteria are seen in `u9.md` with commands and outputs; the test issues are closed as `Canceled` after checking them.

### U10 · Close the phase: playbooks against the tree
- **Model:** Sonnet.
- **Depends on:** U9.
- **Files:** `fwx/playbooks/improve.md`, `fwx/playbooks/engine-review.md`, `fwx/playbooks/project-config.md`, `fwx/playbooks/scope.tsv`, `fwx/NOTICE` (edit).
- **Changes:** it leaves the weekly lane of the playbooks equal to what was built (the drawing is the owner's: a node or an arrow that is missing or is extra is asked for in the PR and the orchestrator applies it): analytics, route ("which large part is affected?"), the branches, the gather context before the
  algorithm, the five steps as blocks of their own in series each one with the result of the previous one, the synthesis, the page, the return of `modify`, the workflows
  of engine and profiles, `deep-delete` ("only the delete step"), the consolidation and "revertir: otro issue"; `NOTICE` with every copy of the phase.
- **Control:** None new: `fwx playbooks check --tree` and `test_notice.py` have already been seen to fail.
- **Done when:** `fwx playbooks check --tree <árbol>` exits 0 with no `NOT CHECKED` for `improve`, `engine-review` or `project-config`, and `test_notice.py` exits 0; the "Open" list of the tree has nothing from phase 6 except what was deliberately postponed.

## Success criteria

1. With the test analytics, the page shows blocks per phase of the process, each one with nature, return and the line of what was removed or rewritten, prediction
   only in the big ones, and from the strongest layer to the weakest. U6 and U9 measure it.
2. Approving a block creates in `forge` one issue per proposal, without `factory`, with the group comment; rejecting creates no issue and changes no file outside
   `ledger.tsv`, and the same proposal does not come back without new evidence. U6, U2 and U9 measure it.
3. A run without approvals leaves `git status --porcelain` equal in forge (engine and data history) and in `fwx`. U3 and U9 measure it.
4. No proposal on something that an earlier step proposed removing reaches the page, and none in a soft layer arrives without the reason for each stronger layer;
   the synthesis only moves towards a stronger layer. U2, U5 and U5b measure it.
5. The five steps go in series and in order in all the branches and in the three workflows, each one a different agent from the same gather context, written once,
   that receives the result of the previous one without its reasoning; the model of each step is that of `weekly.improve.step_size` (the engine and the synthesis, `big`) and comes out
   measured; a single part runs on request. U4b, U5b, U7 and U9 measure it.

## Appendix A. Why, and what was discarded

- **`principles.md` is no longer written here.** `../research/principles-proposal.md` says it is brought forward to phase 2, but no plan of that phase takes it:
  `../archive/plan/2.1-arbol-y-playbooks.md` leaves it out and `00-division.md` §3.12 still assigns it to 6.1 and 6.2. This part only reads it and does not start without it.
- **Outside this part:** detecting and verifying findings, redacting secrets, measuring the precision and `fwx weekly run` (6.1); version tags of the harness (6.3);
  benchmark per block (`discuss.md` «Aplazado» to the benchmarks project); Excalidraw diagrams; building what was approved (The owner, in his session).
- **Everything mechanical is a script `fwx improve <sub>`; the models only judge.** This way Musk's order does not depend on the model respecting it ("optimize the
  thing that should not exist", `research/musk-algorithm.md` §1b): the workflow gives the series and the code applies twice the rule of not working on what was
  removed, in `carry` and in `collect`.
- **One `vision` per step and branch, in series, and one synthesis** (`discuss.md` «El algoritmo de Musk, paso a paso»). It costs up to 30 calls a week with six
  branches; earlier it was discarded for "no gain", and the gain is the order and the independence that the owner asked for. Discarded: the five steps at once without seeing anything
  of the other and one agent per branch with the five steps (the first reading of the request). `deep-delete` runs only the delete step.
- **Model per step:** Opus in questioning and deleting (`discuss.md` «Bugs de UI en la factoría con Docker y modelos de Musk», point 2) and in the most structural and
  general: the engine review, with its five steps, and the synthesis that joins the branches (`discuss.md` «Musk en la revisión de los perfiles»); Sonnet in simplifying,
  accelerating and automating of the others. Discarded: Opus in all (the earlier recommendation) and Sonnet in all. It goes in `args.models`: changing it touches no text.
- **What a step sees is fixed by the brief, which a script writes.** An agent with `Read` and `Grep` could open an earlier `step-*.json`; `context_sha` and
  `carry_sha` prove what it started from, not that it did not read anything else (U9, measurement 6).
- **"With a name, not a department" comes from git:** each piece carries the commit that added it. **An unmeasured usage is not zero** (`ecc/skills/skill-stocktake`:
  "Missing usage data is never evidence for retiring a skill").
- **Block = phase of the process = one PR.** The weekly does not open the branch or the PR (`discuss.md` «cada propuesta aprobada se convierte en un issue»: the PR is opened by
  the owner when he works the issues). **"Big" is fixed by the script**: without that the mandatory prediction would be voluntary.
- **What is equal to a rejected one does not come back without new evidence:** an inbox that repeats what was rejected stops being read (netresearch's "Coach" ended with 1,011
  pending and 0 decided, `research/self-improvement-2.md` §3.3). What goes out to Linear passes through the redactor of 6.1. Modifying is resolved in the same sitting,
  in the skill.
- **The ladder, four values** (`discuss.md` «La prioridad de los arreglos»): `code`, changing the code or the structure so that the short path is the
  correct one; `check`, what breaks the build or the run (lint, types, test, CI, row of `forge doctor`, script step of a workflow); `prose`, prompts,
  workflows, rules and `CLAUDE.md`; `skill`. It replaces the five layers of Lauren Tan's talk (youtube.com/watch?v=ONeM6YDmvqA), which put skills before
  the style guide. `skipped` is a design of this part: no source gives a format for a discarded layer. A deletion carries no `skipped` and `delete` is not a value of
  `layer`: deleting is already a step. A hook is not a `runs_in` (decision in force «Keep hooks lean»).
- **Thresholds as configuration:** the owner changes them without touching a playbook. **"Never changes the system" is a detection, not a block:** `vision` has
  `Write` for its file and `check-clean` gives `failed` if anything else changed. **The gather context is written by a script:** everything it joins is already data.
- **Engine and profiles, two different workflows** (`discuss.md` «dos workflows distintos»): it departs from the recommendation of the tree, which was one with two machines.
  The "much, much simpler" of `project-config` is its scope (skills and MCPs of each project), no longer its steps: the earlier reading, only "is it necessary?" and "delete",
  was discarded by the owner (`discuss.md` «Musk en la revisión de los perfiles»). The weekly runs engine and profiles only if there is
  something to look at; `args` decides.
- **Musk's 10 %** is an informational signal, bounded to the reversible (`discuss.md` «Límites de la pasada de borrado»); his spoken sentences and the book differ
  ("of the time" against "of them", `research/musk-algorithm.md` §2).
- **Orca:** `orca automations create --trigger weekly --day 0 --time 19:00 --timezone <tz>` with `--precheck`, `--missed-run-grace-minutes` and `--disabled` (docs
  `onorca.dev/docs/cli/automations`); it is a prompt to a main Claude session, which can launch workflows. The day was decided by the owner: Sunday at 19:00
  (`discuss.md` «Asegurate de que sabemos como hacer esto con orca»).
- **Verdict page:** it covers what was asked without changing it (`design/verdict/README.md`: `options` with a note, `marks` without `default`, `open`, `stale`, `wait`).
  **`bench-capture`** needs a base, a fix, a prompt in the owner's voice and checks, and does not run the benchmark.
- **Experts** (`research/experts/`): rewrite or delete before adding (the line "what was removed in exchange"); the prediction of regressions is right 11.8 %
  (the page warns); no expert groups by phase of the process: that is the owner's.
- **Considered and not built:** the weekly opening the PRs; one more critic over `vision`; loading `principles.md` in every prompt (prose is the weakest
  component of the only ablation found); an expiry date per change; statistical tests in the consolidation (one person and one week do not give a sample); a
  `fwx` project in Linear; archiving without the owner's yes; a permissions rule that stops `vision` from reading unredacted transcripts (its brief only points to the
  redacted store); warning when the page is ready.

## Appendix B. What is not known

- Does `agentType` restrict the tools of a plugin agent? 3.4 U0a measures it; if so, `vision` has only `Read, Grep, Glob, Write`; if not, the guarantee is
  `check-clean`.
- Does a permission rule `deny Read` on `steps/` reach the agents of a workflow? U9 measures it (measurement 6).
- With which permission mode Orca runs Claude: 5.3 measures it in its acceptance; this part takes it as given.
- Does Sonnet get simplifying, accelerating and automating as right as Opus? U9 measures it (measurement 5); there is no written threshold, the owner decides with the first
  cycles.
- The model of `route`: the decision does not name it; it stays `normal` until U9 measures. Not settled by a test.
- Which existing skills the engine needs and the profiles one does not: U1b fixes it when writing the playbook.

## Appendix C. Reference

What another part reads. The names of §3 of `00-division.md` are not repeated. Command:
`fwx improve {args|machine|snapshot|check-clean|context|carry| brief|collect|blocks-check|consolidate|stats|upkeep|captures|page|apply}`. Everything under
`<analytics_dir>/improve/`, the only place where anything is written:

```
improve/
  ledger.tsv   date  run  block  proposal  fingerprint  status  detail  issue  (append only; the last row wins;
               status ∈ proposed|approved|rejected|modify|done|reverted)
  marks.tsv    date  run  finding  mark(real|false)  note   (6.2 writes it; 6.1 reads it for the precision; the false ones go into its discards)
  runs/<run>-<machine>/
    snapshot.json, machine.json {branches, pieces: [{id, kind, branch, path, size, origin: {commit, author, date, subject}, layer,
                 usage: {count, sessions, last_seen} | "unmeasured"}]}
    context.md, context-<b>.md   (writer: `context`, once)      route.json {assignments: [{ref: <hallazgo>|concept,
                 machine: system|engine|projects, branch?}]}   (writer: the route `vision`)
    carry-<b>-<paso>.md, brief-<b>-<paso>.md   (writers: `carry` and `brief`, just before launching the step)
    step-<b>-<paso>.json (writer: that `vision`)   candidates.json (`collect`, id `c<n>` and fingerprint)   blocks.json (synthesis)
    consolidation.json, stats.json, upkeep.json, captures.json   page/decisions.json, answers-<n>.json
```

- `step-<b>-<paso>.json`, `<paso>` ∈ `requirements|delete|simplify|accelerate|automate`:
  `{branch, machine, step, context_sha, carry_sha (todos menos requirements), looked_at: {pieces, findings}, questioned?: [{target, requirement, named, verdict: keep|less-dumb|delete, why}] (solo requirements), proposals: [P], rejected_findings: [{id, why}]}`.
  In `requirements`, a `less-dumb` carries its `P` (the requirement that changes) and a `delete` passes to the delete step as a marked piece, without that step proposing
  to delete it.
- `P = {target: <pieza>|new:<nombre>, change, evidence: [<hallazgo>|usage:<pieza>], kind?: fix|capture|weak-point|maintenance|revert (defecto fix; los demás no llevan capa), layer: code|check|prose|skill, skipped: [{layer, why}], runs_in?: ci|checks|workflow|doctor (solo con check), impact: high|medium|low, cost: small|medium|large, moved_from?: <capa> (solo la síntesis), restores?: <propuesta>, reverts?: <propuesta>}`.
- `blocks.json`:
  `{blocks: [{id, process_phase (una etapa de data/stages.json, o transversal|benchmark|maintenance), title, summary, proposals: [c<n>], layer (la más fuerte de sus propuestas, la pone blocks-check), nature, return, removed_in_exchange, size: big|small, prediction?: {fixes: [señal], at_risk: [señal], measure}}]}`.
- Args of the workflows:
  `{run, machine, out, mode: weekly|part|deep-delete, branches?, concept?, models: {requirements, delete, simplify, accelerate, automate, route, synthesis, runner}, capacity, fwx}`,
  or `{skip: true, reason}`; `fwx improve args --run R --machine M [--mode …]` prints them.
- From 6.1 (in 6.1 «Produce»; if a name changes only `analytics_in.py` changes): per cycle `run.json`, `verified.jsonl`
  (`class: improvable|one-off|nondeterministic`, `cause`, `evidence`, `piece?`, `severity`), `usage.tsv`, `sessions.tsv`, `candidates-weak-points.tsv`; the signal
  `work.review_repeat` with `catchable_by`; `redact_text(s) -> (s, counts)`.
- Without forge, the page falls back to `proposals.md` and a numbered answer in the chat; the benchmark capture remains as text.
