# Council on fwx and forge commands: Referents angle

## Recommendation
Cut **fwx from 59 public commands to ~15–17** (after Phase 01's 7 removals) and **forge from 23 to ~11–13**. Across all four referents, deterministic code rarely becomes a public CLI verb: internal orchestration and invariants stay inside a runner or library, simple file/tracker/CRUD work stays prose + native tools (`git`, `gh`, MCP), and a command earns a CLI surface only at an **untrustable evidence gate, external process/API boundary, bulk-extraction/generation step, or human shell entrypoint**.

## Command and script counts vs fwx (59) and forge (23)

| System | Source & commit | Workflow CLIs / public cmds | Skill/private scripts or internal code |
|---|---|---|---|
| **fwx** | `plugins/fwx/bin/fwx --help` | **59** across 25 objects (52 post-P01) | `lib/fwx/` |
| **forge** | `forge/cli.py:2121-2294` | **23** subcommands | `forge/`, `scripts/sync/` |
| **Poteto pstack** | `cursor/plugins` `pstack/` @ `b7b93c36be` | **3** workflow CLIs (`watch-pr`, `worktree-audit.sh`, `log.sh`) + 1 domain tool (`statechart`) | 62 skills, 22 playbooks; **deleted** `orch` (`c742dd6170`) and `check-plan.mjs` (`2f87c854fe`) |
| **marshal-factory** | `ski043/marshal-factory` @ `999ad20959` (`marshal-code-review.md:32,163-164`) | **2** agent tools (`factory-verify` CLI + `report_stage` 1-tool MCP), 0 skills | ~17.8k LOC deterministic runner/lib (`merge-decision`, `trusted-checks`, `merge-service`, `post-merge`, `watchdog`, `cleanup`) |
| **Matt Pocock** | `mattpocock/skills` @ `6f7f7831a6` (`session-workflows.md:158,221`) | **0** runtime workflow CLIs (27 promoted skills) | 4 repo-maintainer scripts, 2 copyable bash templates (`hitl-loop`, `wizard`), 1 unpromoted `misc/` git hook |
| **Every CE** | `EveryInc/compound-engineering-plugin` @ `fcb5e3adc1` (`src/index.ts:10-25`) | **5** platform CLIs (`install`, `convert`, `list`, `cleanup`, `plugin-path`); **0** global workflow CLIs | **41** unique skill-private scripts (68 files across 38 skills; `unit-workspace.py` holds 20 internal subcommands) |

## The principle they follow
All four enforce **"code for deterministic boundaries, prose for judgment"** (`pstack-principles.md:31,38`; `session-workflows.md:209,222`; `.apex/PROJECT.md:51-52`), **but separate "deterministic code" from "public CLI command"**. A command earns a CLI slot only if it crosses one of four boundaries; otherwise it stays prose (with native tools) or an unexposed internal module:
1. **Untrustable evidence / safety gate**: self-reports cannot prove the fact (`marshal` `factory-verify`, `trusted-checks`, `merge-decision`; `pstack` `worktree-audit.sh`; `CE` `validate-*`, `decide.mjs`).
2. **Process / API / isolation lifecycle**: polling, GraphQL pagination, server/browser lifecycle, worktree transactions (`pstack` `watch-pr`; `CE` `peer-job-runner.py`, `light-webserver.js`, `*-pr-thread`, `unit-workspace.py`; `fwx` A3 `wave run`).
3. **Bulk parsing or multi-file generation**: transcript/zip extraction or drift-free config sync (`pstack` `generate.mjs`; `CE` `extract-*.py`, `convert`/`install`; `forge` `sync`, `metrics`).
4. **Single-owner write / human shell UX**: atomic single writer or what the owner types (`pstack` `log.sh`; `marshal` `merge-service`; `forge` `doctor`, `test`, `commit`).

Two sharp warnings from the referents:
- **Bookkeeping CLIs rot.** `pstack` deleted `orch` (`c742dd6170`: "make Orchestrate agentic and delete the orch scripts") and deleted `check-plan.mjs` (`2f87c854fe`: "new text never runs check-plan.mjs") once playbooks shrank.
- **Deterministic machinery does not need public verbs.** `marshal` puts 17.8k LOC behind 2 agent interfaces (`marshal-factory.md:295-305`); `CE` hides 41 helpers inside skill folders instead of a global CLI.

## Applied to fwx (59 → ~15–17 public commands)
- **Already cut in Phase 01 (7)**: `context new/seal/lint/audit`, `state lint`, `report lint`, `decision list` (`01-documents-and-agent-context/decisions.tsv:2,4,8`).
- **`wave` (12 → 3)**: Keep `wave run` (A3 driver, `.apex/adr.tsv:4`), `wave list` (Orca panel), `wave remove` (safe cleanup). Demote 9 (`wave`, `new`, `merge`, `report`, `review`, `findings`, `fix`, `revert`, `setup`) to internal Python calls inside `lib/fwx/execute/` — `execute/run.py:3-11` already orchestrates them (= `marshal` `runner/`).
- **Evidence & state (`verify`, `stage`, `base`, `rounds`, `decide`: 5 → 2)**: Keep `verify` (= `factory-verify`, SHA-pinned clean-tree proof) and `stage` (single-writer transitions feeding Orca, `01-documents-and-agent-context/context.md:53`, = `marshal` `stages.ts`). Fold `base` and `rounds` into `wave run`/`verify` (`executor-pstack-marshal.md:120`). Park `decide` as library code while factory is paused (`.apex/PROJECT.md:63-64`).
- **UI walk & review (`walk` 9, `control` 2, `review` 2 → 13 → ~5)**: Unique to fwx (`.apex/PROJECT.md:49-50`). Keep lifecycle/boundary verbs: `walk start`, `walk stop` (absorb `--orphans`), `walk capture`, `walk converge` (absorb `check-screens`), and `review` (merge `new`/`read` or keep 2). Drop `walk ab`/`walk pw` when Phase 03 moves to Orca's browser; move `walk selftest` into `forge test fwx`; keep `control` internal to `walk` unless agents invoke it directly.
- **Scaffolding, CRUD & plan (`phase` 3, `subphase` 1, `milestone` 1, `decision new` 1, `scratch` 1, `discuss` 1, `model` 1, `plan` 3 → 12 → 2–3)**: Delete `phase new/remove`, `subphase new`, `milestone new`, `scratch new`, `model`, `discuss`, `plan status` (agents create dirs/read small files directly; orientation skill D8 replaces `discuss`, `decisions.tsv:9`). Keep `plan brief` (enforces D10 open-assumption refusal, `decisions.tsv:11`), folding `plan lint` into it (pstack dropped standalone `check-plan.mjs`, `2f87c854fe`). Keep `phase list` only as a fast derived index; `decision new` is borderline (TSV escaping like `pstack` `log.sh`, but D2 shrinks it to a handful of rows).
- **External tracker (`linear` 5, `project state` 1 → 6 → 0–1)**: None of the 4 referents expose a 5-verb tracker CLI to interactive agents (Pocock uses `gh`/prose; `marshal` keeps Linear inside the runner; forge has `linear-forge` MCP). Delete `fwx linear *` as CLI verbs (keep `lib/fwx/linear.py` as internal library for headless runs); drop `project state` unless D8 orientation needs one fast snapshot.
- **Session & one-offs (`session` 2, `statusline` 1, `migrate-gsd` 1 → 4 → 2)**: Merge `session` + `session attach` into `session [path]`; keep `statusline` (shell hook); delete `migrate-gsd` once repos migrate (`pstack` `migrate-callers-then-delete-legacy-apis`, `gsd-pstack-experts.md:639`).

## Applied to forge (23 → ~11–13 subcommands)
Compared to Every CE's 5-command platform CLI (`src/index.ts:10-25`) and pstack's 2 repo scripts (`generate.mjs`, `validate-skills.mjs`):
- **Keep (10)**: `sync`, `doctor`, `test`, `lint` (githook personal-data guard), `commit` (two-history router, `.apex/adr.tsv:2`), `metrics` (JSONL transcript parser, = `marshal` `transcript.ts` & CE `extract-*.py`), `session-start` (hook), `init`, `new`, `uninstall`.
- **Collapse supply-chain & skills (`skills`, `toolchain`, `lock`, `versions`, `update`: 5 → 1–2)**: Fold `skills` into `sync` (`sync --skills`); collapse `toolchain`/`lock`/`versions`/`update` into one `toolchain` command (or drop `versions`/`update` to `mise` + prose).
- **Trim profile launchers (`start`, `switch`, `run`, `shim`, `config`, `list`: 6 → 1–2)**: Referents ship 0 launcher/shim verbs; keep `config` (layer-aware editor) and `list` only if owner uses them; cut `switch`/`run`/`shim`/`start` unless shell-history proves daily use.
- **Cut sugar (`log`, `completion`: 2 → 0–1)**: `log` reads a plain file (drop); keep `completion` only if tab-complete is actively used.

## Not checked
- `research/commands-inventory.md` (did not exist at run time) and the owner's actual shell/session invocation counts for each `forge` and `fwx` command.
- Bodies of Every CE's 41 skill-private scripts beyond filenames, `src/index.ts`, and `unit-workspace.py` (`discussion-phase.md:297` did not audit CE scripts).
- Whether `fwx review new`/`read` or `fwx control` are called outside `walk` in Phase 03's planned Orca design.
