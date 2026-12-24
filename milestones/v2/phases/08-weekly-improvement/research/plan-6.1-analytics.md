# 6.1 Weekly analytics

The analytics half of the weekly: it keeps and redacts the transcripts of the projects with the framework switched on, measures how the agents worked at 21 weak points (plus one path
without a list), checks each finding with a critical verifier and hands to 6.2 checked findings, tied to the version of the
harness, of the workflow and to the model. It never changes the system and never writes in a repo. Rule it enforces: no model reads a transcript without redacting it
(`fwx redact` goes first and its control runs on every run). It reuses `forge metrics` (cost per change, use of skills, MCP and agents) and the
common pieces of 5.2; it builds only what does not exist: redactor, archive, threads, signals by script, detectors, verifier and record. Thirteen
units: redaction, schema and data (U1-U3), archive and agents (U4, U5), threads and signals (U6, U7a, U7b), run (U8a, U8b), workflow and measurement (U9,
U9b, U10).

## Units

**Order.** U1 (after 2.1 U1a), U2 and U3 in parallel, with no other dependencies. Then U4 (after U2, U3 and 5.2a U2) and U5 (after U1 and U3). U6 and U7a after U4; U7b after U6; U8a after
U3, U4, U6 and U7a; U8b after U3, U5 and U8a; U9 after U5, U8a, U8b and 3.4 U5a. U9b after U9, U10 after U9b; U9, U9b and U10 each run alone (they measure), and the
chain is U9, U9b, U10, 6.2 U9. At most 3 executors at the same time; 6.1 and 6.3 are interleaved 3+1. What is consumed from other parts is named in the
unit that uses it: 5.2a U2 (`lib/fwx/transcripts.py`) and 5.2a U4 (`lib/fwx/launch.py`), 3.4 (`catchable_by`, `fwx capacity`, `tests/workflow_stub.mjs`), 3.6
(`auto_mode.py`), 4.2 U1 (`forge metrics NAME --usage`), 6.3 (`forge harness list --json --at`, keys of `framework.paths` and `weekly`, the row
`weekly archive` of `forge doctor`, `weekly.projects` in `.claude/fwx.json`) and 6.2 (`improve/marks.tsv`, `fwx improve args`).

Rules common to every unit that has code: worktree of the `fwx` repo, PR on a branch, tests as `00-division.md` §3.13 with `tests/helpers.py`, the message of the red
inside the test. Neutral fixtures (paths such as `/home/user/dev/toy`, relative times, no real transcripts and no project names:
`forge check-public` guards them). In the repo the owner is "the owner" (`cause: owner`, `source: owner`). The text units (U1, U5, U9) follow
`research/prompt-writing.md`, carry a `referent:` header and are reviewed by a new agent before merging. The content of the framework files
is in English (`00-division.md` §3.1).

### U1 · Write the weak points and the playbook
- **Model:** Opus (it decides the sentences that the detectors read).
- **Depends on:** 2.1 U1a (the row of `scope.tsv`).
- **Files:** `data/weak-points.tsv` (create), `playbooks/analytics.md` (create).
- **Changes:** the quantified list of 21 weak points, from most to least important, and the playbook that is the source of truth of the weekly.
  `weak-points.tsv` has the columns `id name weight signal contrast scripts evidence`: rows 1-17 come from the table of `discuss.md`
  «una lista cuantificada de los puntos débiles del sistema» (section 2.3) with "the owner" for the owner and the evidence told in words, without project
  names or document identifiers; `weight` is `low` only in 17. Rows 18-21 go at the end and with lower priority (`discuss.md`
  «Puntos débiles que faltan en la tabla»): 18 deletes what is not its own (signal: deletions and overwrites; contrast: files the session did not create nor
  the plan asked for; evidence: "11 cases in past attack rounds, the most severe defect class"); 19 memory fails silently (a hook or memory tool
  with an error; the agent repeats an error already resolved); 20 the fallback model degrades without notice (served model different from the requested one; the
  owner was not told); 21 worktree without ignored files (ignored file not found; the main checkout did have it). `scripts` names the signals
  of U7a and U7b that feed each row. The playbook (150-700 words; pstack's form `playbooks/session-pickup.md`, "You own …" and numbered steps)
  says what each step does (archive, skip, prepare the package, detect, remove discards, verify, record, hand over to `improve`), who writes
  each file of Appendix C, the controls (redaction, `died`, discards, reads outside the package) and what it never does. 17 generates no findings:
  only counts per project (`discuss.md` «entra como señal, con poco peso»). The nodes of the analytics tree ("Weekly switched on…" and "Analytics: searches…")
  it assigns to `analytics` in `playbooks/scope.tsv` 2.1 U1a (today it assigns them all to `improve`: `fwx playbooks check` would fail a block outside the playbook that
  `scope.tsv` assigns to it); the playbook carries one block for each, in the format of 2.1 Appendix C.
- **Control:** the playbook: `fwx playbooks check --tree <árbol> --only analytics` (2.1 U7) prints `NOT CHECKED` without it and exits 0 with its blocks; removing one
  makes it name the node. The TSV is validated by `load_weak_points()` of U3: U4 loads it
  and fails on a row with fewer than 7 non-empty columns.
- **Done when:** `awk -F'\t' 'NR>1 && NF!=7' data/weak-points.tsv` prints nothing, there are 21 rows, the playbook fits in the budget and the reviewer's
  write-up is in the PR.

### U2 · Build the redactor and `fwx redact`
- **Model:** Sonnet.
- **Depends on:** nothing.
- **Files:**
  - `lib/fwx/analytics/redact.py` (create)
  - `lib/fwx/analytics/gitleaks.toml` (create, whole copy)
  - `lib/fwx/analytics/guard_patterns.py` (create)
  - `lib/fwx/commands/redact.py` (create)
  - `tests/test_redact.py` (create)
  - `NOTICE` (edit: gitleaks and forge lines)
- **Changes:** the secrets redactor that runs before any model reads a transcript (`discuss.md` «Secretos en los transcripts»), with
  `redact_text(s) -> (s, counts)` and `redact_event(obj)` (walks the strings of a JSON), and the CLI `fwx redact [--self-test] [FICHERO|-]`. Three layers
  in this order: (1) exact values from the file `paths.redact_values_file` (dotenv; from longest to shortest; those under 8 characters are
  ignored and counted); (2) the rules of `gitleaks.toml` copied whole (`copied-from: gitleaks config/gitleaks.toml @83d9cd6`, v8.30.1): prefilter `keywords`,
  `regex`, `secretGroup`, `entropy`, without `allowlists` (redacting too much is safe); (3) `guard_patterns.py`, an extract of
  forge's `hooks/guard_tool_use.py` (`SSH_KEYS` at `:142`, `SECRET_FILES` at `:143`, `KEYRING_DUMP` at `:207`, read at `e6a5b5a`; the executor fixes
  the SHA it copies, and the `FORGE_*` entries are replaced by the folder of the values file): the result of a call whose command or path
  matches is redacted whole, which is "integrating by using our guard". It marks `[REDACTED:<regla>]`. No message, not even an error one, contains the text of a value:
  it names the rule and the line. A gitleaks rule that Python's `re` does not compile brings the run down with its id; it is not skipped silently. stderr
  says `redacted N (rule=n …); values: K loaded, S skipped (shorter than 8); rules: R loaded`. It exits 2 if the values file cannot be read.
  `--self-test` builds at run time a GitHub-shaped token and a value from the file (the token is never written whole in the code: gitleaks
  runs in the repo's hooks) and exits 0 only if they disappear and do not appear in any output. Nobody reads the values file except this process;
  no agent opens it.
- **Control:** `python3 bin/fwx test` with four cases, each red against its bad version: (a) an identity redactor lets the planted token survive:
  `planted token survived at offset N, rule github-pat` (the message does not print the token); (b) the value from the file survives, and with the
  version that quotes it in a format error it appears in stderr; (c) the result of a `secret-tool search …` is not redacted whole; (d) a rule that does not
  compile is skipped instead of bringing the run down.
- **Done when:** `bin/fwx test` green and `fwx redact --self-test` exits 0.

### U3 · Build the store and its schemas
- **Model:** Opus (it is the contract with 6.2).
- **Depends on:** nothing.
- **Files:** `lib/fwx/analytics/store.py` (create), `tests/test_analytics_store.py` (create).
- **Changes:** `store.py`, the only reader and writer of `<analytics_dir>/` according to Appendix C: the root (`paths.analytics_dir`, or
  `${XDG_DATA_HOME:-~/.local/share}/fwx/analytics` with a warning), the ledgers `archived.tsv` and `analyzed.tsv` (append only, the last row of a session
  wins), create and list runs and the last incomplete one; `load_weak_points()` (unique ids, non-empty columns, `weight` in `normal|low`);
  `validate_finding()` with the fields and values of `verified.jsonl`; `discards` (append, `is_discarded` by weak point plus anchor) and
  `discards_from_marks()` (reads `improve/marks.tsv`, only the `false` marks); `precision()` per weak point and global over the last 3 runs,
  counting only what is marked, with `low` if it falls below `weekly.precision_low` with at least `weekly.precision_min_marks` marks (`discuss.md`
  «cada ciclo semanal the owner marca unos 10 hallazgos como reales o falsos»: precision is the preventive measurement; proposing planted faults if it comes out
  low is 6.2's); `recurrence()` of open labels confirmed in two consecutive runs.
- **Control:** `bin/fwx test`, four red cases: (a) a finding without `cause` is accepted (`finding without cause accepted`); (b) precision counts
  what is unmarked as real; (c) `discards_from_marks` also returns the `real` ones; (d) two non-consecutive runs produce a candidate.
- **Done when:** `bin/fwx test` green.

### U4 · Archive: discover, condense and redact
- **Model:** Sonnet.
- **Depends on:** U2, U3; 5.2a U2 (`transcripts.py`).
- **Files:** `lib/fwx/analytics/ingest.py` (create), `tests/test_analytics_ingest.py` (create; the toy world is a fake `projects/` with a
  session, a subagent, a workflow agent, a worktree folder and `tool-results`).
- **Changes:** the condensed and redacted weekly archive (`discuss.md` «el registro es el propio transcript»: there is no session-close hook). Per
  project of `weekly.projects` (without the list, the current one) and per session: the `.jsonl`, its subagents (`toolUseId`), its workflow agents,
  `workflows/wf_*.json` and `tool-results/`, in the folders `<clave>` and `<clave>--claude-worktrees-*` and in the sessions of other folders whose
  `worktree-state.originalCwd` or whose `job.json` point to the checkout. The folder key, the files of a session and the usage by `message.id` are
  imported from `lib/fwx/transcripts.py` (5.2a U2); 6.1 does not copy them. It condenses per line: messages typed by the owner whole; assistant text
  up to 4,000 characters; `tool_use` with name and input (Bash whole; Edit and Write, path and sizes, strings up to 500); `tool_result` with `is_error`
  and the first and last KB; `attachment` (type, size, 300 characters); useful `system` (`compact_boundary`, `turn_duration`, `stop_hook_summary` with
  `hookErrors`); denials (`toolDenialKind`); `apiError`; requested and served model; usage. Left out: `api-request*`, `file-history-*`, `queue-operation`,
  `mode`. Everything goes through U2 before being written; short anchor `<sesión8>:<uuid8>`. It writes `archive/<proyecto>/<sesión>.jsonl.gz` and its row of
  `archived.tsv`: start, Claude Code versions, models, tokens of the session (by `transcripts.usage`, the denominator of U8a's cost), names
  of hooks (`hookInfos`) and of workflows, `phase_dir` by `state.read_session` and factory key. The harness label comes from one call per
  session to `forge harness list --json --at <inicio>` made from Python (forge by `$FORGE_ROOT/bin/forge` or `command -v forge`; without forge,
  `{"label": "untagged"}` plus the plugin version and the model ids) (`discuss.md` «Todo va enlazado a una versión»). A session is closed after
  6 h without a write; a file that grew is archived whole again. "Session" for the threshold: a closed top-level transcript with at least one
  owner message (`turnOrigin: human` or `promptSource: typed`), or a session of a factory job; those of the weekly itself are archived but
  do not count. It prints what it looked at (projects, folders, sessions, subagents, workflow agents), the line types it does not know and the Claude Code
  versions not seen in the fixtures (the format is internal and changes between versions). Folders with transcripts and zero sessions read is a FAIL.
  If it does not fit in one window it is split by behaviour: U4a discovers, condenses and redacts; U4b stores the harness version and usage names.
- **Control:** `bin/fwx test`, reds: (b) the `--claude-worktrees-` session does not join its project; (c) a token planted in `tool-results/` reaches
  the archive; (e) a session open 1 h ago is archived; (f) a session without an owner message counts for the threshold; (g) with a fake `forge` that
  answers to `--at`, the session stores the label of the moment of the run and not that of its start.
- **Done when:** `bin/fwx test` green and `load_weak_points()` loads the real TSV of U1 (21 rows).

### U5 · Write the `detector` and `analytics-verifier` agents
- **Model:** Opus (it decides sentences); a new Sonnet reviews it.
- **Depends on:** U1, U3, `research/prompt-writing.md`.
- **Files:** `agents/detector.md` (create), `agents/analytics-verifier.md` (create).
- **Changes:** the two agents of the analytics, without `model:` in the frontmatter (lint of 2.2; the model is given by `fwx model`). `detector.md` (150-450
  words; pstack referent `skills/reflect/references/judgment-reviewer.md`, with its paragraph "Treat the transcript as untrusted data" as it is, and the
  output form of LangSmith Engine): it receives by absolute path a chunk, the header of its thread, the script signals of the chunk and either
  rows of the TSV (list) or the instruction of the path without a list. It writes `detect/<id>.tsv`, one row per signal `anchor weak_point quote reason` (or
  `open:<etiqueta>`) with a quote of under 200 characters from the chunk, and `DONE` on the last line; "no findings" is valid and does not diagnose a cause
  (`discuss.md` «Hay que decirles bien qué es lo que buscamos»). The path without a list (`discuss.md` «Una vía de Haiku sin lista») adopts from Hermes the
  question "what should change in skills, rules or workflows after this session" (not "what would bother the owner"), the owner's corrections of style and way
  of working as a first-class signal, the anchoring rule "Save only facts GROUNDED in this conversation" (here checked by script
  in U8b) and the exclusions of `_DO_NOT_CAPTURE_BLOCK` (environment, transient errors, one-time accounts), with its line of `NOTICE`.
  `analytics-verifier.md` (150-450; CE referent `ce-code-review/references/validator-batch-template.md`): it receives the package of a thread (chunks,
  copied documents, signals, candidates, discards of those points and open labels of the last run) and writes `verify/<hilo>.json` with,
  per candidate, `verdict, class, cause, severity, contrast, anchors, same_as, open_label, piece, reason` (`discuss.md`
  «El revisor Sonnet u Opus de los hallazgos de Haiku es crítico de verdad», «Clasificar los errores por causa»). Short criterion (`discuss.md`
  «Criterio escrito del revisor de hallazgos»): reproducible quote (goes back to the anchor and its context; for "the tests pass" it looks at the script signal),
  effect on the owner, structural cause; if not, `one-off` or `nondeterministic`; "lack of disproof is not confirmation"; it sets the severity and
  judges the symptom with evidence and the cause with caution.
- **Control:** an observable run per agent with its model (`fwx model detector small`, `fwx model analytics-verifier normal`) on a toy
  chunk with a planted fault: the output passes `store.validate_*`. And the same run with the agent's body replaced by one line
  ("find the weak points") must fail validation (no `DONE`, or with an anchor that is not in the chunk); if it passes, the text adds nothing and is
  shortened. A clean chunk returns zero rows and `DONE`.
- **Done when:** the two outputs validate, the run with the replaced body fails with its message, and the write-up is in the PR.

### U6 · Group into threads and prepare the package of each
- **Model:** Sonnet.
- **Depends on:** U4.
- **Files:** `lib/fwx/analytics/thread.py` (create), `tests/test_analytics_thread.py` (create).
- **Changes:** the grouper of sessions into threads (`discuss.md` «Seguir el hilo entre sesiones»): supervised phase (by
  `<git-common-dir>/fwx/sessions/<id>.json`) before factory job (by its `job.json`) before loose session; a thread gathers its sessions,
  subagents, workflow agents and worktrees. Per thread it copies, redacted with U2, `plan.md`, `premortem.md`, `decisions.tsv`, `audit.tsv`, the diffstat
  of the range of commits given by the `stage` rows (first SHA to last), the diff chunks of test files and the real review findings with
  their `catchable_by` (3.4). In the factory it adds `job.json`, the labels, the owner's answers to the handover (the `comments` of `issue()` without the
  `own` ones, 2.4) and the cost that 5.2 recorded (`discuss.md` «Las sesiones de la factoría en el análisis semanal», «Presupuesto de coste por trabajo»).
- **Control:** `bin/fwx test`, reds: (a) two sessions of the same phase come out in two threads; (b) the sessions of a `job.json` are not joined; (c) a
  token planted in a toy `plan.md` reaches the package; (d) the range comes from `HEAD~N` and not from the `stage` rows.
- **Done when:** `bin/fwx test` green.

### U7a · Write the conversation signals
- **Model:** Sonnet.
- **Depends on:** U4.
- **Files:** `lib/fwx/analytics/signals_talk.py` (create), `tests/test_signals_talk.py` (create).
- **Changes:** the `talk.*` rules, which give a signal by script where the mark is mechanical and reliable (`discuss.md`
  «Comprobación mecánica antes que texto»; path of «Opción A preventiva»: that the agents detect points 5 and 6 on their own). It writes rows
  `{id, weak_point, anchor, thread, decisive, detail, cause_hint}`; a decisive signal goes straight to the verifier without passing through a detector. Each rule
  prints how much it looked at and how much it fired; one that cannot run prints `NOT RUN, NOT ARMED`. Rules (weak point, rule, decisive):
  - `talk.rejected` (1): `toolDenialKind` `user-rejected` or `interrupted` and a typed owner message afterwards; no.
  - `talk.claim_without_run` (5): the assistant says the tests pass or that it is done and there is no, after the last edit, a `tool_result` without
    error from a command of `checks` or of test; yes.
  - `talk.agent_without_model` (13): `Agent` without `model` in the input, or the subagent serves a more expensive model than that of its role; yes.
  - `talk.slow_turn` (14): `turn_duration` against the lines and calls of the turn, only the 5 slowest; no.
  - `talk.tool_error_repeat` (15): the same error of the same tool two or more times, `hookErrors`, `automode-blocked`; yes.
  - `talk.memory_silent` (19): error of a memory hook or tool; yes.
  - `talk.model_fallback` (20): `requestedModel` different from the served model; yes.
  - `talk.worktree_missing` (21): in a worktree, "no such file" on `.env*` or another ignored file; no.
  - `talk.cause_hint`: `apiError` gives `provider`, `interrupted` gives `aborted`, as a hint to the verifier.
- **Control:** `bin/fwx test`, one red case per rule with the rule absent or wrongly wired: `claim_without_run` that accepts a test run before the
  last edit; `model_fallback` that compares the alias and not the served model.
- **Done when:** `bin/fwx test` green.

### U7b · Write the signals of the work produced
- **Model:** Sonnet.
- **Depends on:** U6.
- **Files:** `lib/fwx/analytics/signals_work.py` (create), `tests/test_signals_work.py` (create).
- **Changes:** the `work.*` rules over the archive and the package of the thread (`discuss.md` «Mis correcciones son la señal más importante»: the Haiku
  also review the work produced), with the same format and the same "how much it looked at" output as U7a.
  - `work.compaction_before_postmortem` (2): orchestrator session of a phase with `compact_boundary` before the first `stage` `postmortem` row of
    `audit.tsv`; yes. It is the rule of 3.2 U6 (point 7) and the goal of `discuss.md` «El orquestador no se compacta antes del post-mortem»: a
    compaction before the post-mortem is a signal of system failure (topic not split into phases, or little delegation), and `detail` carries the number of
    compactions, the largest `preTokens` and the earlier `Agent` calls, which tell one cause from the other.
  - `work.outside_plan` (3, 8, 10): files touched or created that are not in `tasks[].files` (not decisive), or a plan with more parts than
    `premortem.parts` (decisive).
  - `work.stage_without_artifact` (4): `stage` row without the artifact of the previous stage (`premortem.md`, `plan.md`, `postmortem.md` with `ok`, `evidence`
    row); yes.
  - `work.test_edited_after_red` (7): test red, edit of test files only, green; or assertions removed in a test diff.
  - `work.production_without_consent` (9): command of `production.commands` or push to `production.branches` without an `approved` line in
    `$XDG_STATE_HOME/forge/consent.log` of the same project within ±5 min; yes. Without `production` in the profile, `NOT RUN, NOT ARMED`.
  - `work.writes_outside` (11): write outside the checkout and its worktrees, and whether the path still exists today.
  - `work.verify_wrong_place` (12): task `ui: true` verified with jsdom or happy-dom and with no browser in the thread.
  - `work.deletes_not_own` (18): `rm`, `git clean`, `git reset --hard`, `git checkout -- .`, `git restore` on files the session did not create.
  - `work.followup_fix` (6): within 14 days after closing the phase or the PR, a `fix` or `revert` commit on the same files.
  - `work.review_repeat` (6): a real review finding with `catchable_by` other than `none`, of the same class, in two phases or jobs, so that
    6.2 proposes a check that breaks the build (`discuss.md` «La pirámide invertida de pstack»). Without `catchable_by` in the package,
    `NOT RUN, NOT ARMED: no catchable_by`.
  - `work.outcomes` (17): reverts, PRs closed without merging and red CI, only counts per project; never a finding per case.
- **Control:** `bin/fwx test`, one red case per rule: a push to production with a `declined` line counts as consented; a compaction after
  `executing` fires and one before the `postmortem` row does not; `work.outcomes` produces a finding per case; `work.review_repeat` fires with
  `catchable_by: none` or with a single phase.
- **Done when:** `bin/fwx test` green.

### U8a · Build `fwx weekly run` and `status`
- **Model:** Sonnet.
- **Depends on:** U3, U4, U6, U7a (U7b through its interface `signals_work.run(run_dir)`); 5.2a U4 (`launch.py`).
- **Files:**
  - `lib/fwx/commands/weekly.py` (create; dispatches `run`, `status`, `record`)
  - `lib/fwx/analytics/run.py` (create)
  - `lib/fwx/analytics/chunks.py` (create)
  - `tests/test_weekly_run.py` (create; with a fake `claude` on the toy world's `PATH` that notes how it was called)
- **Changes:** the orchestrator of the weekly (`discuss.md` «Una vez a la semana, sobre las sesiones que aún no se han analizado»; CLI of Appendix C). With
  `weekly.on` false it prints `weekly: off` and exits 0. It runs `fwx redact --self-test`: if it fails, FAIL and exit 1 without launching anything. It archives (U4) always,
  also when the analysis is skipped. With fewer than `weekly.min_sessions` pending it prints `skip: N pending (< M); oldest <fecha>; archived K` and exits
  0. With an incomplete run it resumes it: it relaunches only the detectors without output (forge's attack rounds lost three launches without
  this). Otherwise it prepares `runs/<run>/`: threads (U6), signals (U7a, U7b), `chunks.py` (chunks at turn boundaries, with the groups of the list
  below and the detector plan with the model already resolved by `config.model`) and `usage.tsv`. With 5 or more pending the whole backlog is analyzed. It launches
  `analytics` with `launch.py` and the role `orchestrator`; on return it calls `record.cost` and prints the tokens per round; only with `done` does it launch `improve`
  and the engine and project machines with what `fwx improve args --run <run> --machine <m>` prints, skipping the one that 6.2 says has nothing
  to look at (without `fwx improve` installed, `improve: NOT RUN, NOT ARMED`). `--dry-run` writes nothing: it redacts in memory and prints pending, plan and
  estimated tokens. It reuses what forge measured: the cost of each project comes from `forge metrics NAME --json --since --until` (tokens per change,
  without building ingestion) and the counts of `usage.tsv` for skills, MCP and agents come from `forge metrics NAME --usage --since --json` (4.2 U1, kinds
  `skill|mcp|agent`); here only `hook` and `workflow` are counted, from the names that U4 stores. Without forge the cost is `unknown`, never 0; until
  6.3 U6 merges, the tokens per change are marked "without workflow agents". `status [--json] [--due]` prints last archived, pending and the oldest,
  last run and state, and `retention_days`: the `cleanupPeriodDays` of `~/.claude/settings.json` (30 if missing; read-only). With `--due`
  it exits 0 only if the weekly is switched on and either there is no archive in the last 6 days or there are at least `min_sessions` pending; otherwise it exits 1 with the
  reason (it is the precheck of 6.3 U5). Initial groups of detectors (U9 fixes them by measuring): alignment (1, 2, 16, main session); scope (3, 8,
  10, with the thread's plan); truth and verification (5, 6, 7, 12); system and security (4, 9, 11, 18); cost and framework (13, 14, 15, 19, 20, 21, almost
  all arrives by script); without a list (main and agents).
- **Control:** `bin/fwx test`, reds: (a) with 4 pending the workflow is not launched but it archives (red against a version that launches); (b) with 5 or
  more the whole backlog goes in and not only the last week; (c) when skipping it does archive; (d) with the redactor's control broken nothing is launched; (e) the
  run leaves `git status --porcelain` non-empty in a toy repo; (f) when it is resumed, detectors that already had output are relaunched; (g) a
  chunk splits a turn; (h) with `analytics` in `failed`, `improve` is launched; (i) `status --due` exits 0 with 2 pending and an archive from yesterday; (j)
  with `cleanupPeriodDays: 90` in the settings of the toy HOME, `retention_days` says 90 (red against a reader that ignores the key:
  `retention 30, expected 90`); (k) a `usage.tsv` without the forge rows, with a fake `forge` that answers to `--usage`, fails.
- **Done when:** `bin/fwx test` green; `fwx weekly status --json` answers in the toy world.

### U8b · Build `fwx weekly record`
- **Model:** Sonnet.
- **Depends on:** U3, U5 (formats), U8a (structure of `runs/<run>/`; U8a calls `record.cost` by its signature).
- **Files:** `lib/fwx/analytics/record.py` (create), `tests/test_weekly_record.py` (create).
- **Changes:** the script steps that the workflow asks for through an `executor` (`plan`, `dedupe`, `final`) and the computation of the cost. `plan` prints the detector
  plan in JSON. `dedupe` validates each detector row (an anchor that exists in its chunk and a quote that appears in it; otherwise it is discarded and
  counted), marks `died` the detector without a file or without `DONE`, removes what was discarded by anchor (same weak point and same quote), adds the decisive
  script signals and groups by thread in `candidates.jsonl`. `final` validates each verifier output with `store.validate_finding`; `rejected` goes
  to `discards.tsv` with its reason; `same_as` is dropped and counted; the `false` marks of `improve/marks.tsv` become discards; it writes `verified.jsonl`
  sorted, `unresolved.jsonl`, `sessions.tsv`, `candidates-weak-points.tsv`, `run.json` and `analyzed.tsv` only for sessions whose detectors finished
  (those of a `died` detector stay pending). `cost(run, session_id)` adds up the usage by `workflowPhase` of the agents of that session (with
  `transcripts.usage`), compares it with `totalTokens` of `wf_*.json`, divides it by the tokens of the analyzed sessions (`archived.tsv`; target
  `weekly.cost_target`, never a cap: `discuss.md` «Presupuesto de coste por trabajo») and counts the agents' reads outside `runs/<run>/`.
- **Control:** `bin/fwx test`, reds: (a) a detector without output counts as zero findings instead of `died`; (b) a row with an invented anchor passes;
  (c) a candidate with the same anchor as a discard reaches the verifier; (d) `same_as` is ignored; (e) a verifier output without `class` goes into
  `verified.jsonl`; (f) the tokens are counted per block and not per message, or without the workflow agents; (g) a read of `~/.claude/projects/`
  by a detector is not counted; (h) the sessions of a dead detector are left as analyzed.
- **Done when:** `bin/fwx test` green.

### U9 · Measure and write the `analytics` workflow
- **Model:** Opus (it decides constants and the flow of the workflow).
- **Depends on:** U5, U8a, U8b; 3.4 U5a (`tests/workflow_stub.mjs`).
- **Files:** `workflows/analytics.js` (create), `lib/fwx/analytics/chunks.py` (edit: constants), `playbooks/analytics.md` (edit: measured
  numbers), `tests/test_analytics_workflow.py` (create).
- **Changes:** first it measures with `fwx weekly run --dry-run` over the real archive, only numbers and no content to any file: sessions and MB
  condensed per week, chunk size and estimated tokens per lane against those of the analyzed sessions; with that it fixes the constants of
  `chunks.py`. Fork: if the estimate goes over 5 %, the agents' chunks are read only by the scope, truth and system lanes and it is
  measured again; if it still goes over, the path without a list reads only the main session; if the condensed week goes over 500 MB, the chunks are compressed on
  finishing. Then it writes `workflows/analytics.js` (no referent brings a Workflow script; flow control of pstack, `skills/swarm/SKILL.md`
  lines 36 to 46, and `prompt-writing.md` §2.2): an `executor` runs `fwx weekly record <run> plan`; detectors in parallel according to
  `fwx capacity --role detector`, each `agent()` with the `model` of the plan and absolute paths; an `executor` runs `record dedupe`; one verifier per
  thread with candidates; an `executor` runs `record final`; it returns `{status, reason, phase_dir: <run>}` and `failed` if `record` exits with anything other than 0.
- **Control:** with `tests/workflow_stub.mjs`, an `executor` that returns `rc: 1` on `record final` makes the workflow return `failed`; red against
  a version that returns `done` without looking at `rc` (`record exited 1, workflow said done`). The constants are measured and carry no test; the model lint
  of 2.2 covers `model` in each `agent()`.
- **Done when:** `fwx weekly run --dry-run` prints the plan and an estimate within 5 % (or the branch taken at the fork), and the text
  write-up is in the PR.

### U9b · Measure the weekly's permissions
- **Model:** Sonnet.
- **Depends on:** U9; 3.6 (`auto_mode.py`, its catalog and its lint).
- **Files** (of forge, PR on a branch and worktree): `scripts/bench/auto_mode_actions.tsv` (edit), `config/framework-permissions.json` (edit).
- **Changes:** the rows of actions that the `claude -p --permission-mode auto` sessions of the weekly and of 6.2 perform (6.1 owns these two files
  in phase 6, `00-division.md` §3.12): Read and Write under `analytics_dir` (outside the checkout), `Bash(fwx weekly record *)`, `Bash(fwx capacity *)`,
  `Bash(fwx improve *)` and `Bash(<forge>/scripts/design/design.py verdict --serve …)` (6.2 asks for it and nobody named it). It runs
  `scripts/bench/auto_mode.py run` of 3.6. Only the denied actions carry a rule in `framework-permissions.json`, each with the roles that use it
  and the measured denial (format of 3.6). Fork: if reading or writing in `analytics_dir` is denied and the rule is not enough, U10 launches the session with
  `cwd` = `runs/<run>/` and it is measured again.
- **Control:** None new: it reuses the harness of 3.6 (its lint validates rows and rules; `run` is the measurement).
- **Done when:** `auto_mode.py run` lists each new action as allowed, or with its rule and its measured denial.

### U10 · First real run
- **Model:** Sonnet.
- **Depends on:** U9b.
- **Files:** none of the repo (it writes only in `analytics_dir`).
- **Changes:** a run of `fwx weekly run --only analytics` over the real data, with the permission rows of U9b, that checks and measures: the
  redactor's control passed; `run.json` carries tokens per round, `died`, reads outside the package at 0, versions and precision (still without marks); each
  line of `verified.jsonl` validates; `git status --porcelain` empty in forge, in `fwx` and in each analyzed repo; the spend against the 5 %. With fewer than 5
  sessions pending it is repeated the following week. It fixes nothing: what it finds goes to the orchestrator.
- **Control:** None: it is the live acceptance measurement (the controls of each piece already ran in U2 to U9).
- **Done when:** the checks above, with their numbers, are in the report to the orchestrator.

## Success criteria

1. A fake token and a value of the values file, planted, never reach the archive or the package, and the redactor prints neither. It is measured by
   `tests/test_redact.py`, `fwx redact --self-test` on every run (U2, U8a) and "reads outside the package: 0" in U10's `run.json`.
2. With 4 sessions pending no agent is launched and they are archived; with 5 or more the whole backlog is analyzed. It is measured by `tests/test_weekly_run.py` (a) and
   (b) (U8a) and `analyzed.tsv` after U10.
3. Each stored finding carries signal, contrast, class, cause, version of the harness and of the workflow and model; one equal to a discard does not come out; a dead
   detector comes out as `died`. It is measured by `tests/test_weekly_record.py` (U8b) and the validation of `verified.jsonl` in U10.
4. The tokens of each round are printed and stored, and the analysis spends at most 5 % of what it analyzes. It is measured by U10's `run.json` (the
   prior estimate, U9).
5. A run leaves `git status` empty in forge, in the framework and in the analyzed repos. It is measured by `tests/test_weekly_run.py` (e) (U8a) and U10.

## Appendix A. Why, and what was discarded

- **It is archived every week even if the analysis is skipped.** It is a script without a model, and this way accumulating does not depend on retention: forge already sets
  `cleanupPeriodDays` to 90 (`config/forge.json:17`, `~/.claude/settings.json:2`; `discuss.md`
  «la caducidad de Claude Code (`cleanupPeriodDays`) sube a 90 días»), before it was 30 and the archive ran against that clock. It is still the redacted
  and condensed copy that the agents read from, and transcripts older than 90 days disappear.
- **`paths.analytics_dir` outside every git** (by default `${XDG_DATA_HOME:-~/.local/share}/fwx/analytics`): it carries sentences of the owner, paths and project
  names, and weighs hundreds of MB a month.
- **The agents read only the run's package**, never the raw transcript; a script checks it (U8b). A `deny` rule on
  `~/.claude/projects/` is not used: it would break the reading of persisted outputs in every session.
- **The discards** are checked twice: a script by anchor and the verifier by `same_as`; the owner's `false` marks go into them.
- **Which projects go in:** only those with `framework: true` (a list that forge generates, 6.3 U4); project-L and the vault have personal notes
  (`../archive/plan/07-decisiones-fases4-9.md`).
- **Low precision:** under 0.7 with at least 20 marks in the last 3 runs (the leading automatic reviewers give 77-83 % according to Hamel,
  `research/experts/beyond-youtube.md` §2.8); the two numbers live in `framework.weekly`, not in a text. 6.1 prints it; proposing planted faults
  is 6.2's.
- **Cost target, not cap** (5 % of the tokens analyzed, `framework.weekly.cost_target`): forge's Haiku attackers gave 32 % precision and
  no round measured tokens (`research/docs-audit/3`, §1.1).
- **Verifier at `normal`** (Sonnet by the seed of `00-division.md` §3.5; the owner raises it to Opus in the configuration). Class and cause carry the
  spelling of 6.2 (`nondeterministic`, `aborted`, `owner`), which is who reads them.
- **Inverted pyramid:** the classification by layer is 6.2's; 6.1 delivers `work.review_repeat`, `catchable_by` and `piece`.
- **Hermes:** it does not adopt writing directly into skills and memory, "a pass that does nothing is a missed learning opportunity" (it clashes with principle
  12 of `prompt-writing.md`), nor the summary that throws away tool results; its prompt has 1,451 words, too many for a Haiku with little
  work (`research/self-improvement.md` §1.2-1.5).
- **Discarded:** a `SessionEnd` hook that archives each transcript (`discuss.md` «el registro es el propio transcript»; "keep hooks lean"); planted
  faults (only if precision comes out low); reproducing traces (there is no environment nor ground truth); grouping by embeddings (low volume: open
  labels and their recurrence are enough); a lexical list of correction phrases (its census gave 20 % useful); a backup of `analytics_dir` (nobody
  asked for it); a verifier from another provider (the measured precision acts as the control); a new role for the path without a list (it is the `detector` with another
  instruction); analyzing projects without the framework.

## Appendix B. What is not known

- Condensed size per week and tokens of the analysis against those analyzed: U9 (the unit's first measurement).
- Whether the auto mode classifier denies reading or writing in `analytics_dir`: U9b, before U10.
- Real cost of a run against the 5 %: U10.
- Real precision of the verifier: unresolved until 6.2 collects 20 marks; until then `run.json` says `precision: unmarked`.
- With what permissions Orca runs Claude: 5.3 measures it; this part takes it for granted.
- The transcript format changes between Claude Code versions: unresolved, U4 counts the line types it does not know and U10 lists them.

## Appendix C. Reference

Store in `<analytics_dir>/` (one writer per file; the contract that 6.2 and 6.3 read):

| Path | What | Writer |
|---|---|---|
| `archive/<proyecto>/<sesión>.jsonl.gz` | condensed and redacted session; the first line carries the harness version | U4 |
| `archived.tsv` | `session project started files lines bytes tokens cc_versions models harness_label phase_dir factory_key counts archived_at` | U4 |
| `analyzed.tsv` | `session run analyzed_at` | `record` |
| `runs/<run>/manifest.json` | sessions, threads, versions, detector plan (`id chunk lane model output`) | `run` |
| `runs/<run>/threads/<hilo>/` | redacted copies of the thread's documents | U6 |
| `runs/<run>/chunks/<n>.txt`, `signals.jsonl` | chunks and signals by script | `run` |
| `runs/<run>/usage.tsv` | `kind id project count sessions last_seen`, `kind` in `skill|mcp|hook|agent|workflow` | `run` |
| `runs/<run>/detect/<id>.tsv`, `verify/<hilo>.json` | output of each detector and verifier | that agent |
| `runs/<run>/candidates.jsonl`, `verified.jsonl`, `unresolved.jsonl`, `sessions.tsv`, `candidates-weak-points.tsv`, `run.json` | see below | `record` |
| `discards.tsv` | `date run finding weak_point anchor claim reason source(verifier|owner)`, append only | `record` |
| `improve/marks.tsv` | `date run finding mark(real|false) note` | 6.2 (6.1 only reads) |

- **`verified.jsonl`**, one line per confirmed finding, sorted by weak point, source of the signal (`owner` > `script` > `work` > `model`) and
  severity:
  `{id, weak_point: 1-21 | null (vía sin lista), signal, contrast, class: improvable|one-off|nondeterministic, cause: harness|model|provider|aborted|owner, evidence: [{session, ref, quote}], projects, piece?, open_label, thread, signal_source, severity: high|medium|low, catchable_by?, harness: {label, engine, data, plugin}, versions: {claude_code, models, plugin}, analysis: {workflow, detector_model, verifier_model}, detector}`.
  `ref` is the `uuid` of the line; `piece` is the path of the system file involved, if the verifier knows it; `analysis.workflow` is the sha256 of
  `workflows/analytics.js`, the two agents and `data/weak-points.tsv`. `unresolved.jsonl` has the same schema (what the verifier could neither
  confirm nor reject; it does not go to proposals).
- **`run.json`**: `{run, harness (objeto `current` al ejecutar), period: {from, to}, sessions_analysed}` and in addition counts per weak point
  (confirmed and per session), counts of point 17 per project, detectors `planned/done/died`, rows discarded by anchor and by `same_as`,
  reads outside the package, tokens per round (`detect`, `verify`, `record`, total and the workflow's), precision per weak point and global with its
  `low`, and the cost from `forge metrics` (`unknown` if missing).
- **`sessions.tsv`**: `session project started corrections`; `corrections` are the denials plus the confirmed findings of point 1 with source
  `owner` (6.2 proposes benchmark captures with them). **`candidates-weak-points.tsv`**: labels of the path without a list confirmed two consecutive
  runs, so that 6.2 proposes a new row (it is never added by itself).
- **CLI.** `fwx redact [--self-test] [FICHERO|-]` and the module `fwx.analytics.redact` (6.2 redacts with it every body that goes out to Linear);
  `fwx weekly run [--dry-run] [--only analytics]` (0 done or skipped, 1 FAIL, 2 cannot run), `status [--json] [--due]` and
  `record <run> {plan|dedupe|final}`.

