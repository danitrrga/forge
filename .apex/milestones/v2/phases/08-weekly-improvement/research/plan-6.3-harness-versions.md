# 6.3 Harness versions

A harness version is a git tag on forge's configuration (the engine's and the data histories) plus a manifest; going back to it is checking out the tag and `forge sync` (`discuss.md` «Versiones del harness con git»). A version is a model generation, because "Opus and Sonnet of the same generation are not separated"; there is a single active harness, the one that is checked out, and the archived ones take up nothing but their manifest.
It is used by skill-bench (its `run.json` carries the version, U2), the analytics of 6.1 (each finding carries the version of its session, through `list --json`), 6.2 (the deep pass over the tree, "A new model comes out: the current version of the harness is saved and then what the model no longer needs is deleted", requires the tagged version beforehand) and 9.1 (each publication cites the one in force).
Rule it enforces: a version is exactly what ran. `tag` refuses on a state that is not entirely in git, and `list` compares trees, not commits.
Since it owns forge's files in phase 6 (`00-division.md` §3.12), this part also carries what forge gives the weekly: the list of projects, the `weekly archive` row, the Orca automation (U4, U5) and that `forge metrics` count the workflow agents (U6).
Out of scope: subcommands to go back, archive or purge (they go with git and `forge sync`); the separate versions repository (9.1); taking the harness to another model or CLI («Abierto a otros modelos por diseño, sin trabajo ahora»: only the shape stays neutral); measuring one version against another with a benchmark (separate project, Appendix A).
Units in order: U1, U6, U4, U2, U5, U3; U7 and U8 are steps of the orchestrator in the installed checkout.

## Units

**Order.** U1 and U6 depend on nothing. After U1, in parallel: U2 (`scripts/bench/`) and U4 (`forge/framework.py`, `forge/cli.py`). U5 after U4 and after 5.3 U2 (the `orca` step). U3 after U1, U4 and U5 (it copies the real output). U7 after U1 and U3; U8 after U4, U5 and U3 and after 6.2 U9, alone, with no other live measurement. `forge/cli.py` is touched by U1, U4 and U5 in different waves: each PR is rebased on the previous one, already merged. Load: the common cap of `00-division.md` §1 (`discuss.md` «Tres ejecutores a la vez»); while 6.1 has three executors, 6.3 goes one at a time in the order above.
`<plugin>` is the name in `.claude-plugin/plugin.json` of the checkout of `framework.plugin_source`: it is not written in forge's code.

### U1 · Create `forge harness tag` and `forge harness list`
- **Model:** Sonnet.
- **Depends on:** nothing (2.2 already merged: `framework.plugin_source`).
- **Files:**
  - `forge/harness.py` (create)
  - `forge/cli.py` (edit: `harness` subparser with `tag` and `list`, imported only when running as `_publish`; two lines in the header docstring)
  - `tests/test_harness.py` (create)
- **Changes:** the two commands and `current(at=None)`, which skill-bench imports, according to the manifest and the `list --json` of Appendix C. All git goes with `LC_ALL=C` and the two histories through `publish.history(data)`.
  - Where it lives: the annotated tag `harness/<nombre>` of the data history carries the manifest in its message (`git tag -a -F -`); the engine carries a lightweight one of the same name, local only, because a lightweight tag never leaves with `push --follow-tags` to the public remote. No file is copied or written into the tree (`discuss.md` «Que ocupe lo mínimo»). Without `.forge-data.git`, everything goes in the single history; if neither tracks `config/forge.json`, exit 2 with `config/ is in no git history (forge init --track makes one)`.
  - `tag NAME [-m NOTE]` writes without `--apply` (it only creates two references and undoing it is a command that it prints) and goes through `lib.may_write()`: only the installed checkout tags. The name is mandatory, `[a-z0-9][a-z0-9._-]*` and valid for `git check-ref-format`; one already used in either of the two histories is exit 1, like a denied `may_write`. Tagging is rare and deliberate (a model generation); the precision between tags is given by the SHAs of `list`.
  - `tag` exits 2 if there are uncommitted changes in either of the two histories or in the plugin checkout (`publish.route([], two)`, which also sees the untracked files of data, and the plugin's `git status --porcelain`; paths are printed, never contents), or if `config/forge.lock.json` is behind (`lockfile.collect()` and `changes()`): the lock is required to be up to date instead of duplicating it in the manifest.
  - Manifest models: the `message.model` ids of the transcripts modified in the last 30 days (recency window; Claude Code keeps the transcripts for `cleanupPeriodDays`, today 90), with their message count; without resolving aliases by calling Claude. `lib.HOME/.claude/projects/*/*.jsonl`, `*/*/subagents/*.jsonl` and `*/*/subagents/workflows/*/agent-*.jsonl` (where the framework spends) are read, only lines that contain `"model"`; ids between `<…>` are not models. Zero transcripts is not a failure: `transcripts: 0` and a `!` line.
  - It prints the manifest, how many transcripts and MB it read, a `!` line if `claude --version` fails or differs from the version in `config/toolchain.json`, the undo command (`git tag -d` in each history) and the backup one (`… push <remoto> --all --follow-tags`).
  - `list` orders the versions by date and marks with `!` the one that lacks the engine's lightweight tag (`engine_tag: false`). `current` is decided by tree (`<rev>^{tree}`): going back in data is a new commit that restores the tree, and comparing commits would say "changed" right afterwards. With `--at`, by `HEAD@{<at>}` in each history and in the plugin: the version of a past moment, because 6.1 analyses sessions that are already past and the improvement compares before and after. A moment earlier than the oldest reflog entry (`git reflog show --date=unix --format=%gd HEAD | tail -1`) gives `unknown`: git silently returns that entry. Without versions: `0 version(s)`, `current: untagged`, exit 0. If the hash of `~/.claude/CLAUDE.md` differs from that of the current version, a line says so.
  - The hash goes in the manifest because that file changes the behaviour of all sessions and is in no history.
- **Control:** `tests/test_harness.py`, a plain script like `tests/test_lockfile.py`, in a toy world under `sandbox.mkdtemp`: an engine history and a data history over the same tree (`toy(overlay=True)` of `tests/test_publish.py`), a toy plugin checkout, a toy HOME with transcripts (neutral ids `model-a` in the main one, `model-b` in a workflow agent, one `<synthetic>`, a `journal.jsonl` and one from 40 days ago), a fake `claude` on the `PATH`, and `lib.ROOT`, `lib.HOME` and `lib.may_write` replaced. Times are fixed with `GIT_COMMITTER_DATE` in seconds since 1970 and the ISO is built at run time: the private list of `check-public` rejects a literal ISO date in an engine file.
  - Cases: `tag` creates the two tags and no file (the two histories the same before and after); the manifest carries the SHAs, `ids` `{model-a: 2, model-b: 1}` and the hash of the toy CLAUDE.md; repeated name, invalid name, uncommitted change in data (also a new untracked file under `skills/`), in the plugin and a stale lock are refused with their exit code. `list`: exact after tagging; `+changed` after a commit in data; exact again after going back with `git restore --source=<etiqueta> --staged --worktree -- .` and a commit (it leaves the tree identical, also removing what was added later) and with the engine on `switch --detach`; `--at` before the change gives the name; `--at` before the reflog gives `unknown`; without versions, `untagged`.
  - Red before the module exists: `ImportError: cannot import name 'harness' from 'forge'`, in the test comment and in the commit.
  - Controls, each one put in and taken out, with its failure in the commit message: (1) remove the refusal for uncommitted changes (`dirty data … exit 0, want 2`); (2) compare commits instead of trees (the going-back case fails); (3) remove the check of the oldest reflog entry (`--at` before the reflog gives a name instead of `unknown`).
- **Done when:** `python3 tests/test_harness.py` exits 0 and prints how many cases it looked at; `python3 bin/forge test` green; `python3 bin/forge check-public --all` exits 0; the engine's merge gate (`scripts/dev/gate.py baseline 6.3-U1` before, `check` after, with the same FAIL rows as the base) with no declared changes (rule 2 of forge `CLAUDE.md`); PR from a branch in a worktree.

### U6 · Count the workflow agents in `forge metrics`
- **Model:** Sonnet.
- **Depends on:** nothing.
- **Files:**
  - `scripts/metrics/harness-metrics.mjs` (edit)
  - `scripts/metrics/test-harness-metrics.mjs` (edit)
- **Changes:** `forge metrics` adds up the transcripts of `subagents/workflows/wf_<id>/agent-<id>.jsonl` that it ignores today: `loadSubagents` (`scripts/metrics/harness-metrics.mjs:424-432`) only reads `subagents/*.jsonl`, and each `wf_<id>/` also carries a `journal.jsonl` that is not an agent. It also reads `subagents/workflows/*/agent-*.jsonl` with the same usage-by-`message.id` rule that it already applies to subagents, every metric that adds up subagents adds them up, and a line of the summary says how many workflow agents it read. 6.1 stops marking its tokens per commit "without workflow agents" when this merges.
- **Control:** in `test-harness-metrics.mjs`, a fixture with a session, a subagent and a workflow agent (plus its `journal.jsonl`). Red against today's code: `expected 3 agent transcripts, got 1` and the session's tokens without those of the workflow agent. The `journal.jsonl` does not count: removing the `agent-*` filter, the test fails with `got 4`.
- **Done when:** `node scripts/metrics/test-harness-metrics.mjs`, `python3 tests/test_harness_metrics.py` (which runs it as a case and demands `cases run: N` with N greater than 0) and `python3 bin/forge test` green; `forge metrics forge --since <hace una semana>` in the installed checkout prints the workflow agents line with more than zero; PR; 6.1 is notified.

### U4 · Give the analytics the list of projects and the `weekly archive` row
- **Model:** Sonnet.
- **Depends on:** U1 merged (`forge/cli.py`); 6.1 U8a merged or, if not, the fake `fwx` fixes the shape of `status --json`.
- **Files:**
  - `forge/framework.py` (edit)
  - `forge/cli.py` (edit: the doctor row)
  - `tests/test_framework_sync.py` (edit)
  - `tests/test_doctor.py` (edit)
- **Changes:** two things that 6.1 asks of forge (its deliveries 2 and 3, «Lo que 6.3 escribe para 6.1»), with the code and the tests here.
  1. The generator of `.claude/<plugin>.json` writes into `weekly` `"projects": [{"name": <perfil>, "main_checkout": <project_path>}]` with the profiles that have `framework: true` and `project_path` (additive key of `00-division.md` §3.4).
  2. `weekly archive` row of `forge doctor`: with `framework.weekly.on` and some profile with framework, it runs `<plugin_source.path>/bin/<plugin> weekly status --json` and reads `last_archive`. PASS at `límite` days or fewer; FAIL `last archive N days ago; transcripts expire at <retention_days>: run fwx weekly run` at more; FAIL if there is none; with the weekly off, `SKIP NOT RUN, NOT ARMED: weekly off`; if the command fails, FAIL with its output. `retention_days` comes from `weekly status --json` itself (6.1 U8a: the `cleanupPeriodDays` of the settings, 30 if missing) and `límite` is the lesser of 21 and `retention_days` − 9: 21 is the weekly not running for three weeks, and `retention_days` − 9 leaves a week and a half before Claude Code deletes the transcripts if the retention is short. The two figures are fixed and their why goes in the code.
- **Control:** one test per behaviour, with a fake `fwx` that prints the requested JSON.
  - Generator: two profiles, one with `framework: true`, the list has one; none, `[]`. Red: `KeyError: 'projects'`.
  - Doctor: with `retention_days` 90, `last_archive` at 22 days gives FAIL and the message says `expire at 90`; at 3, PASS; with no archive, FAIL; weekly off, SKIP. With `retention_days` 14, at 6 days gives FAIL (limit 5). Red before the row: `no doctor row named 'weekly archive'`; red against a row with the 30 written in the message: `message says expire at 30, want 90`.
- **Done when:** the tests and `python3 bin/forge test` green; with the engine's merge gate (`gate.py baseline` before, `check` after) only the `forge sync --all` row changes, with DIFFERS: `weekly.projects` inside `.claude/<plugin>.json` of the profiles with framework, and the PR says that line and its why (rule 2); PR.

### U2 · Write the harness version into skill-bench's `run.json`
- **Model:** Sonnet.
- **Depends on:** U1 merged.
- **Files:**
  - `scripts/bench/skill_bench.py` (edit)
  - `tests/test_skill_bench_run.py` (edit)
- **Changes:** `run.json` already stores the model (`model_alias`, and `model_id` per result), the CLI version and each skill or config by sha256 (`benchmarks/skill-bench/README.md`, «Which model is which»), but not the harness version: `write_manifest` adds `harness` = `harness.current()`, imported from `forge` with the root of `ROOT` in `sys.path`. If the import or the call fails, `{"label": "unknown", "error": "<tipo>: <mensaje>"}` and the run goes on. When extending a directory, `harnesses` stores the labels seen, sorted, like `cli_versions`; `report` adds the label to its header line, next to the CLI. With this, harness version, workflow (the plugin's commit, inside `current`) and model end up in one same record («Todo va enlazado a una versión»).
- **Control:** in `tests/test_skill_bench_run.py`, next to the `run.json` checks: `harness` exists, its `label` has one of the four forms of Appendix C and is equal to the `current.label` that `python3 bin/forge harness list --json` prints in that checkout right afterwards. Red: `KeyError: 'harness'`.
- **Done when:** that test and `python3 bin/forge test` green; a test `run` of the test itself leaves the field; PR.

### U5 · Create the weekly's Orca automation
- **Model:** Sonnet (the shape of the spec was fixed by 5.3 U2).
- **Depends on:** U4 merged (`forge/cli.py`); 5.3 U2 merged (the `orca` step).
- **Files:**
  - `forge/orca.py` (edit: second type of automation)
  - `forge/owned.py` (edit: own claim)
  - `forge/lib.py` (edit: validation of `framework.weekly.trigger`)
  - `forge/cli.py` (edit: `orca weekly` row)
  - `tests/test_orca_sync.py` (edit)
  - `examples/forge.json` (edit: `framework.weekly.trigger: null` and the two paths of 6.1, `framework.paths.analytics_dir` and `framework.paths.redact_values_file`, to `null`)
- **Changes:** the weekly starts by itself: the `orca` step of 5.3 creates, besides the factory's, one automation per machine, in forge's checkout, with this spec (`discuss.md` «Día de mejora»: Sunday at 19:00, by Orca with precheck). It lives in the profile whose `project_path` is the checkout itself (`lib.ROOT`), with no new key to choose it; if that profile does not have `framework: true`, a `!` line and no automation. It is only created with `integrations.orca`, `framework.weekly.on` and a non-null `framework.weekly.trigger`.
  - Spec: name `<plugin> weekly`, `--provider claude`, `--workspace path:<checkout de forge>`, `--trigger weekly --day <day> --time <time> --timezone <IANA de la máquina; se lee, no se configura>`, `--missed-run-grace-minutes <N>` (this unit fixes N and its why on reading `orca automations create --help`), `--disabled`, `--precheck "<plugin_source.path>/bin/<plugin> weekly status --due"`, `--extra-agent-args="--model <framework.models.orchestrator.small>"` and the fixed prompt «Run `<plugin> weekly run` once with the Bash tool and nothing else. Reply with its last line.»
  - The precheck is the cost lever: without it, each firing opens a Claude session even if the weekly is off or already run that week; a precheck that exits with anything other than 0 skips the firing (`skipped_precheck`). It does not need `LINEAR_API_KEY`, so it goes without `forge run`.
  - `--disabled` until the first run by hand (U8 turns it on). On or off does not count as a spec changed by hand: the generator does not touch it afterwards.
  - Own claim in `forge/owned.py` (a key different from the factory's), with the same behaviour as the type of 5.3 in the face of Orca being down, a spec changed by hand or turned off.
  - `framework.weekly.trigger` is `{day, time}` with `day` from 0 to 6 (Sunday 0) and `time` `HH:MM`, or `null`; the time goes in configuration, not in code.
  - `orca weekly` doctor row, with the function of the `orca` row of 5.3: FAIL if it is missing, if its spec is not the claimed one or if the precheck exits 2; SKIP with `trigger: null`.
- **Control:** in `tests/test_orca_sync.py`, with its fake `orca`.
  - Weekly on with trigger: one `automations create` call with each option of the spec; off: none. Red against a version that does not look at `weekly.on`: `automation created for weekly off`.
  - `trigger: null`: none; forge profile without `framework: true`: `!` line and none.
  - From on to off: `remove <id reclamado>`; two `--apply` in a row: a single call; with the automation already turned on by hand, an `--apply` does not call. Red against a version that creates without `--disabled`: `automation created enabled`.
  - Doctor: absent, FAIL; fake precheck that exits 2, FAIL with its message.
- **Done when:** the tests and `python3 bin/forge test` green; the engine's merge gate with no declared changes (nobody has `framework.weekly.trigger` yet); PR.

### U3 · Document the harness versions and the weekly
- **Model:** Sonnet.
- **Depends on:** U1, U4 and U5 merged (the real output of `list` and the real spec are copied from the checkout).
- **Files:**
  - `README.md` (edit)
  - `docs/config-architecture.md` (edit, data side)
  - `docs/AGENT-SYSTEM.md` (edit)
- **Changes:** the procedure to go back, archive and purge is written once, in forge's `README.md`. Two lines in «Commands» and a short section «Harness versions»: what a version is, `tag`, `list`, going back (in data, a commit that restores the tag's tree; in the engine and the plugin, `git switch --detach` to the version's commit; afterwards `forge toolchain --fix`, `forge skills --apply`, `forge sync --apply --all` and `forge doctor`; going to the latest is `git switch master` in engine and plugin and, in data, restoring from the newest version or reverting the restore commit), archiving (it is nothing: the tag already is the archive) and purging (`git tag -d` in the two histories and deleting the one in the backup, once in a while, «Archivo de harness viejos»), and that a backup of the data history needs `--follow-tags`. Plus the `framework.weekly.trigger` key and the weekly's automation (how it is turned off), in the integrations section. No literal dates and nothing personal. `docs/config-architecture.md`: the format of the manifest and of `list --json` (Appendix C), the second type of the `orca` step with its claim and this machine's backup command; it refers to the README for the procedure. `docs/AGENT-SYSTEM.md`: the line that 6.1 delivers («Lo que 6.3 escribe para 6.1», delivery 4) as it is.
- **Control:** None for `README.md` and `docs/config-architecture.md`: they document commands that U1, U4 and U5 already test. Check: each command of the README is run once in U1's toy world and its output matches the one it cites; `forge check-public --all` exits 0; `sync_system_doc.py` as a dry-run and then `--apply`: only the copy of `AGENT-SYSTEM.md` in the projects changes, and that is said. `AGENT-SYSTEM.md` is loaded by all projects: before merging, a new agent that did not write it reads it against `research/prompt-writing.md` and returns in under 150 words what it breaks; it goes in the PR body.
- **Done when:** the three checks come out as stated and the agent's output is in the PR; `README.md` by PR, the data files with `forge commit`.

### U7 · Tag the first version and change the backup command
- **Model:** none; the orchestrator does it in the installed checkout (an executor does not write there, `execution/ORDERS.md` rule 1).
- **Depends on:** U1 and U3 merged.
- **Files:**
  - `config/forge.lock.json` (edit if it is behind)
  - `CLAUDE.local.md` (edit: the backup command of the «Backups» section; no owner in phase 6, §3.12)
- **Changes:** the first version exists, named after the generation shown by `models_seen.ids` (today `claude-opus-5-5` and `claude-sonnet-5-5`: `claude-5.5`), and the data backup carries it. Steps: `python3 bin/forge lock` and, if it is behind, `--apply` and `forge commit -m … config/forge.lock.json`, and whatever pending work is wanted inside the version is committed; `python3 bin/forge harness tag <generación> -m "<qué es>"`; the backup command in `CLAUDE.local.md` becomes `… push backup --all --follow-tags` (with `forge commit`) and is run.
- **Control:** None: it is a step on the user's data with no new behaviour; the Done when checks it.
- **Done when:** `python3 bin/forge harness list` shows the version with `current` exact, and `git --git-dir=<.forge-data.git> ls-remote backup 'refs/tags/harness/*'` lists it.

### U8 · Turn the weekly on through `consent-run`
- **Model:** none; the orchestrator does it in the installed checkout, in its own window (it is persistent and spends tokens every week, and his yes is a rubber stamp, so the check goes first).
- **Depends on:** U4, U5 and U3 merged, and 6.2 U9 done (the first run by hand).
- **Files:**
  - `config/forge.json` (edit, data side)
- **Changes:** Orca has the weekly's automation turned on. Steps in the installed checkout:
  1. `python3 bin/forge sync --all` as a dry-run, output saved.
  2. The two paths of 6.1 are written (`framework.paths.analytics_dir` and `framework.paths.redact_values_file`, its delivery 1, as they are; nobody reads them here, rule 7 of forge `CLAUDE.md`), without `framework.weekly.trigger` yet. `forge sync --all` as a dry-run changes only `paths` inside `.claude/<plugin>.json` of the profiles with framework (that is said); `--apply` and `forge commit -m … config/forge.json`.
  3. With the day and the time decided («Día de mejora»: Sunday, 19:00), a `consent-run` whose script sets `framework.weekly.trigger` to `{day, time}`, runs `python3 bin/forge sync --apply <proyecto de forge>` (it creates the `--disabled` automation), turns it on with the `orca automations` command that U5 fixed and does `forge commit`. `--why`: "Creates and turns on in Orca the weekly automation: a Claude session every <day and time> that runs `<plugin> weekly run` (archives, analyses and prepares the proposals page; it costs what was measured in 6.1 U10). It is turned off with `framework.weekly.trigger: null` and `forge sync --apply`." It is launched with `setsid -f omarchy-launch-floating-terminal-with-presentation "consent-run --title … --why … <script>"`; if the permission checker blocks it, that is said and it is not worked around.
- **Control:** None: it is a configuration step on what U4 and U5 already test; the Done when checks it.
- **Done when:** `forge doctor` gives `orca weekly` PASS and `weekly archive` PASS (6.2 U9 already archived); after the first scheduled firing, `orca automations runs --id <id>` shows it run or `skipped_precheck`, as the case may be.

## Success criteria

1. `forge harness tag` creates the version (annotated in data with the manifest, lightweight in the engine) without writing any file, and does not create it on a state that is not entirely in git (uncommitted changes in data, engine or plugin, or a stale lock). U1 measures it, with its control (1).
2. After going back with the README's commands, `list` says the current version is exactly that one; a change afterwards gives `+changed`, and `--at` answers with the version of each moment or `unknown`. U1 measures it, with controls (2) and (3).
3. A new `run.json` carries the version the same as `forge harness list --json`; a new analysis of 6.1 carries the `current` of `list --json --at <inicio de la sesión>`; `forge metrics` and the manifest count the workflow agents. U2, the acceptance of 6.1 (the second half), U6 and U1 measure it.
4. On the owner's machine the first version exists and is in the data history's backup. U7 measures it.
5. The weekly runs by itself: with the weekly on and its day and time, Orca has the automation and its first firing runs or is skipped by the precheck; off, there is no automation; an archive older than the limit (21 days, or the retention minus 9 if smaller) is a FAIL of `forge doctor`. U4, U5 and U8 measure it.

## Appendix A. Why, and what was discarded

- **Tag and not archive folder:** the tag keeps the harness with no extra space and without copying files; a separate versions repository (independent packages) arrives with the publication of the plugin and is compatible (`discuss.md` «Versiones del harness con git»; 9.1).
- **Manifest in the data's annotated tag:** the data history is the one that has `config/` and the one that is backed up. `git push --all` does not push tags, and `--all --follow-tags` pushes only the annotated ones (measured with git 2.56.0 in a toy repo; `--all --tags` fails): without U7's change, the backup would keep no version.
- **`current` by reflog and not by recording at every start:** the reflogs already exist in both histories (866 entries in the data one and 197 in the engine's when measured, since mid-October: enough for a weekly analysis); one more step at session start goes against the decision in force «Keep hooks lean» of `CLAUDE.local.md`.
- **The hash of `~/.claude/CLAUDE.md` and not its text:** that file is in no history (8111 bytes, neither a link nor generated by forge); storing the text in the tag would be copying a file. The owner decided that forge will be responsible for it ("Forge has to be responsible for it"): a separate change, after phase 6 (the source moves to forge's private side, `forge sync` writes it, and the version stores and restores it). Until then, the fingerprint.
- **Neutral manifest:** the CLI goes as `cli: {name, version}` and the model ids are opaque text, so that another CLI or another model does not change the structure («Abierto a otros modelos por diseño, sin trabajo ahora»). The only thing specific to Claude Code today is where the transcripts are read from.
- **Weekly in forge's checkout, through Orca:** the weekly looks at all the projects that are turned on from a single place, and reusing the generator, the claim and the doctor row of 5.3 avoids a second path to Orca. It is created `--disabled` and turned on through `consent-run` because it opens a Claude session every week that spends tokens.
- **The branch "A new model comes out" and its evaluation** («Ramificaciones del algoritmo, cada una con su evaluación»): this part takes the first step (the tagged version, which is the way back) and 6.2 takes the second (the deleting step, «A fondo con cada modelo nuevo»). Today it is evaluated without a benchmark («sin benchmark por bloque» while there are few captured tasks): 6.1's analytics carries the version, so before and after the pass are compared by tag and SHA, and what is needed again comes back with `forge harness list` and U3. When the benchmarks project exists, a deep pass is two skill-bench arms, the overlay of the tagged version and the trimmed one (`benchmarks/skill-bench/README.md:77-78`: «one arm per config»; `benchmarks/harness-decision/arms/trim` and `arms/layer` are the precedent), with the power measured in `research/benchmark-choice.md:19`: 40 tasks at k=4 see about 16 points, and 9 tasks see about 38. None of that is built here.
- **Not built:**
  - `restore`, `archive` or `purge` subcommands (git and `forge sync` are enough; the README gives the commands);
  - tagging the plugin's repo too (its commits live in its backed-up `main`; the manifest stores the commit and `tag` requires its tree to be clean);
  - checking that the engine's or the plugin's commit is on its remote (the lightweight tag keeps git from deleting it locally; the damage only appears if the machine is lost);
  - pushing the tag from `tag` (a network command inside a local command: it prints it and U7 changes the backup command);
  - a doctor row that checks the backup of the versions (U7 checks it once);
  - putting the lock in the manifest (it would duplicate `config/forge.lock.json`);
  - rejecting a tag on an already tagged state (two names for the same tree break nothing; `list` takes the newest);
  - a key to choose where the weekly's automation lives (forge's checkout is the only place that sees all the turned-on projects);
  - unifying U1's model reader with those of 5.2 and 6.1: U1 only counts ids, with no usage or tokens, and the others live in the `fwx` repo, which forge cannot import.
- **Verified fact that fixes U1 and U6:** Claude Code 2.1.308 is installed by mise and pinned in `config/toolchain.json` (data side), so the data tag already fixes its version and `forge toolchain --fix` installs whichever is missing; the workflow agents are more than 2000 files in `~/.claude/projects` (2233 when measured) that the model count of the earlier research did not count.

## Appendix B. What is not known

- **The `run.json` label is that of the checkout that ran the benchmark, not that of the arm.** With two overlays of different versions, both arms would carry the same label and only the hash of their `config` would tell them apart. Unresolved until the benchmarks project; then U2 is extended with the version of each arm.
- **A benchmark across models mixes subagent models** if they are not fixed: `benchmarks/harness-decision/run_layer.sh` exports `CLAUDE_CODE_SUBAGENT_MODEL` and `CLAUDE_CODE_SUBAGENT_MODEL_FORCE`, and the `model_id` of each result is that of the main thread. Unresolved until the benchmarks project.
- **Almost every analysis will carry `<nombre>+changed`**: tagging is rare (once per generation) and any commit in data or engine changes the label. Before and after a specific change they are compared by the SHAs of `current` (`engine`, `data`, `plugin`), which 6.1 stores with each finding, not by the name. The first week of 6.1 with real data resolves it.
- **How the system finds out that a new model came out:** today only the owner says so. 6.1 stores the model ids per session (`archived.tsv`); warning when an id appears that is not in the manifest of the current version would be one line of the weekly. Unresolved; it is decided after the first real change of generation.
- **When to purge:** `list` gives the list and the README the procedure; offering the purge as a block of the weekly page would be 6.2's and is not decided. Unresolved.
- **`N` of `--missed-run-grace-minutes`:** U5 fixes it on reading `orca automations create --help`.

## Appendix C. Reference

Manifest: JSON in the message of the data's annotated tag; the date is the tag's (`taggerdate`), not repeated inside.

```json
{ "schema": 1, "name": "…", "note": "…",
  "engine": "<sha>", "data": "<sha> | null",
  "plugin": { "name": "<de plugin.json>", "source": "directory", "commit": "<sha>" } | null,
  "cli": { "name": "claude", "version": "<salida de claude --version> | unknown" },
  "models_seen": { "days": 30, "transcripts": N, "ids": { "<id>": <mensajes> } },
  "outside": { "~/.claude/CLAUDE.md": "<sha256> | null" } }
```

`plugin` is `null` without `framework.plugin_source` or with a source other than `directory` (with source `github`, in phase 9, the SHA is already in the plugin's entry of the lock); `~` is expanded against `lib.HOME`. With a folder source, `plugin.json` goes without `version` until phase 9: the plugin's version is the commit of its checkout.

`forge harness list --json [--at ISO]`, which 6.1 reads (the `current` object), 6.2 (`current.label`, to refuse `deep-delete`) and 9.1 (`release.py tag`, for when `current.label` is not an exact version):

```json
{ "history": "data|engine",
  "versions": [ { "name", "date", "engine", "data", "engine_tag": true, "manifest": { … } } ],
  "current": { "at": "<ISO>", "label": "<nombre> | <nombre>+changed | untagged | unknown", "name": "<nombre> | null",
               "exact": true, "engine": "<sha>", "data": "<sha>|null", "plugin": "<sha>|null", "dirty": true|false|null } }
```

- `exact`: the engine, data and plugin trees at `at` are those of a version (the newest if there are several) and, without `--at`, there are no uncommitted changes.
- `<nombre>+changed`: it is not any version; the name is that of the newest one tagged up to `at`.
- `untagged`: no version up to `at`. `unknown`: `at` is earlier than the reflog of one of the three histories.
- `dirty` is `null` with `--at`: what was uncommitted back then is not known.
- `forge/harness.py` `current(at=None)` returns the `current` object over `lib.ROOT`.
- Without forge, 6.1 stores `{"label": "untagged"}` plus the plugin's version and the model ids (`00-division.md` §3.14); 6.1 finds forge like `fwx`'s githooks (`$FORGE_ROOT/bin/forge`, otherwise `command -v forge`) and calls from its Python code, not from an agent, once per session.
