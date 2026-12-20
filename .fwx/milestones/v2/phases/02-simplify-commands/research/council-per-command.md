# Commands council: per-command critique

## Recommendation
Cut **82 commands → 26–29 shown** (**13–14 `fwx`** + **13–15 `forge`**, vs inventory's 59 in T1+T2 or 48 in T1–T3). That removes **~21–27k LOC+tests**, shrinks `--help` by ~70% (`fwx`: 75L/6,020B; `forge`: 54L/3,321B), and drops **411 s** of CI wall time (`test_walk` 290 s + `test_ui_walk_workflow` 121 s, `.github/workflows/checks.yml:90`). Every deleted CLI verb is either dead, duplicated, internal-only, or better done by an agent with `git`/`gh`/file reads; every kept command enforces a deterministic invariant, multi-file atomicity, or an external contract (Orca, hooks, fish).

## Inventory errors that change two verdicts
- **`fwx project state` (inventory: keep, called by Orca `worker.ts`) → DELETE.** `plugins/fwx/orca/src/worker.ts:49-56` calls only `session`, `phase list`, `wave list` — never `project state`. Zero callers exist outside `routes.py:53`, `README.md:27`, and `test_project_state.py` (added `bfe7119`, 444 LOC+tests). An agent runs `gh pr list`, `gh run list`, and Linear queries directly.
- **`fwx review new|read` (inventory: keep even if walk goes) → DELETE with UI walk.** `commands/walk.py:1577-1660` reads only walk artifacts (`fix.json`, `contradicted.json`, `rechecked-*.json`), called only by `ui-review.md:6-7`. Without the walk they have no input; phase 03 rebuilds UI walk on Orca (`02-simplify-commands/context.md:9`).

## `fwx` (59 → 13–14 commands)

| Commands (count) | Inventory | Verdict | Cost / what breaks or by-hand alternative |
|---|---|---|---|
| `context new\|seal\|lint\|audit`, `decision list`, `state lint`, `report lint` (7) | T1 DELETE | **Agree DELETE** | ~3,050L; decided phase 01 D1/D3/D7. Reading TSV/MD directly replaces `decision list`. |
| `statusline`, `decide` (CLI), `linear label`, `linear list --waiting`, `walk selftest` (5) | T2 DELETE | **Agree DELETE** | ~981L; 0 callers (`core/decide.py` stays in-process; `discuss.py:79` reads waiting in-process). |
| `wave new\|merge\|report\|review\|findings\|fix\|revert` (7) | T2 HIDE | **DELETE CLI** | `execute/run.py:290-338,597,629,676-726` spawns Python subprocesses only to get JSON + write `<n>-<step>.json`. Calling `integrate`/`report`/`review` in-process deletes ~200L argv glue (`commands/wave.py:101-165,363-438`), removes 7 routes + `wave new` dup, and drops CLI-mocking overhead in 3,576L of wave tests. (`wave fix`'s lone skill caller is parked UI walk, `session/SKILL.md:54`.) |
| `walk start\|stop\|stop --orphans\|ab\|pw\|check-screens\|converge\|capture`, `control new\|judge`, `review new\|read` (12) | T3 / keep (2) | **DELETE NOW** | ~8,900L + 411 s CI (`checks.yml:90`); 0 main calls/30d; parked by D171 and being rebuilt on Orca in phase 03. |
| `migrate-gsd` (1) | T3 owner | **DELETE** | 4,708L (`commands/migrate_gsd.py` 2,457L + tests 2,251L); delete right after converting the 1 remaining `.planning/` repo. |
| `project state` (1) | keep | **DELETE** | 444L; 0 callers (above). Agent runs `gh` + Linear by hand. |
| `discuss` (1) | keep | **MERGE → `session`** | 458L (`commands/discuss.py` 195L + `test_discuss.py` 263L). Duplicates `session --json` + `.claude/fwx.json` (`discuss.py:134-145`); `waiting` is for the paused factory (`PROJECT.md:64`). Add the 4 config fields to `session --json`. |
| `model` (1) | keep | **DELETE** | 147L (`commands/model.py` 21L + tests 126L). `session --json` already loads config (`discuss.py:143` already prints models); or agent reads `.claude/fwx.json` directly. |
| `rounds` (1) | keep | **DELETE CLI** | 262L (`commands/rounds.py` 41L + tests 221L; keep `core/rounds.py` 66L in-process). Skills only call `--reset` (`session/SKILL.md:50,63,68`): add `--reset-rounds TEXT` to `wave run` (writing `audit.tsv` by hand risks malformed TSV). |
| `phase remove` (1) | keep | **DELETE** | ~30L; 0/0 calls/30d. `discuss.py:118` already ignores missing dirs; agent checks no `plan.md` and `rm -rf`s by hand. |
| `subphase new`, `milestone new` (2) | keep | **MERGE → `phase new`** | ~35L; 0/2 and 3/0 calls/30d. Drop 2 nouns (`subphase`, `milestone`): `phase new --subphase DIR SLUG` keeps atomic `_claim` numbering + `audit.tsv` header (`state.py:627-639`); `milestone new` is a flag or `mkdir`+`MILESTONE.md` by hand. |
| `session attach` (1) | keep | **MERGE → `session`** | `fwx session [PATH]` (no arg resolves; path binds, `commands/state.py:88-143`). Drops 1 row, keeps binding invariant. |
| `linear list`, `linear comment` (2) | keep | **DELETE** | 0 skill callers for `list`; `comment` is retaken-factory-only (`closing.md:12`, paused). Agents use `orca linear`/MCP by hand. Keep `lib/fwx/linear.py` internal. |
| `linear new` (1) | keep | **KEEP or DELETE** | Keep only if headless/non-MCP filing stays (`executor.md:43`, `session/SKILL.md:21`); if executors report `outside` and orchestrator uses `orca linear`/MCP, drop all 5 `linear` CLI rows (-640L CLI+tests). |
| `wave` (summary), `wave setup`, `scratch new` (3) | keep | **DELETE** | `wave` summary (`wave.py:419-428`) fed deleted `state` agent (`agents/state.md:24`) and redundant gate recheck (`SKILL.md:49` — make `wave run` verify gate before exit 0). `wave setup` (`SKILL.md:27`, 0/3 calls) duplicates in-process `worktree_setup.run` inside `wave run`/`base`. `scratch new` (`execute/base.py:112-126`) is just `mkdir -p` + `.gitignore` — `run.py` can create it and pass the path in the brief, stripping 1 call from all 4 agent prompts. |
| **Earned KEEP (13)** | keep | **KEEP** | **`session`**, **`phase list`**, **`wave list`**: Orca panel contract (`worker.ts:49-55`; later fold `phase list` into `session --json` to cut 5 s polling from 3→2 processes). **`phase new`**, **`decision new`**, **`stage`**: atomic numbering, TSV escaping, `stages.json` state machine (275/129 calls/30d; hand-edits corrupt TSV/stages). **`plan lint\|brief\|status`**: structural wave/ownership checks + keeps briefs/critiques out of orchestrator context + phase 01 D10 assumption gate (`plan_step.py:4-16`). **`wave run`**, **`wave remove`**: ADR A3 deterministic Orca driver + PID-safe cleanup (`cleanup.py:267L`). **`base`**, **`verify`**: step-0 worktree guard (exit 42/43, prevents writing to main checkout) and clean-HEAD proof (`PROJECT.md:53`). |

## `forge` (23 → 13–15 shown; `session-start` hidden)

| Commands (count) | Inventory | Verdict | Cost / what breaks or by-hand alternative |
|---|---|---|---|
| `sync`, `doctor`, `test`, `lint`, `commit`, `skills`, `toolchain`, `start`, `list`, `init`, `new`, `uninstall` (12) | keep | **KEEP** (flag 2) | Core engine, dual-history router (ADR A1), daily fish `start`/`list --names`, public bootstrap. Caveats: `uninstall` costs 1,138L (keep only for public-product promise); `new` costs 2,483L (20 flags, `cli.py:2256-2287` — trim flags later, keep command). |
| `session-start` (1) | keep | **HIDE from `--help`** | Hook entry point (`hooks.py`), never typed by humans or agents (`cli.py:1400-1454`). |
| `log` (1) | T2 DELETE | **Agree DELETE** | ~43L + part of `test_journal.py` 205L; 0/0 calls. Agent runs `tail`/`grep` on journal file by hand. |
| `lock` (1) | T2 MERGE | **Agree MERGE** | Fold into `forge toolchain lock` (`lockfile.py:114-141`). |
| `versions` (1) | T2 MERGE | **DELETE** | 31L (`lockfile.py:144-176`); 2/0 calls. Agent reads `toolchain.json` + `forge.lock.json` and writes markdown by hand. |
| `update` (1) | T3 owner | **DELETE** | 1,049L (`update.py` 427L + tests 622L); 0/2 calls/30d. Custom PEP-440/wheel/archive updater (`update.py:76-120`); bumping pins by hand (`mise latest`, `git ls-remote`, edit JSON, `toolchain --fix`) is rare and safer. |
| `switch`, `run` (2) | T3 owner | **DELETE** | 1,614L (`launch.py:533-580` + `test_switch` 815L; `run.py` 155L + `test_run` 597L); 0/4 and 2/3 calls/30d; only 1 project defines `profiles`. By hand: `claude @NAME --resume` in a new tab, or Orca workers / `claude -p`. |
| `shim`, `completion` (2 → 1) | keep | **MERGE `shim` → `completion`** | Both print shell init scripts (`shim.py:21-43`, `completion.py:1-14`). Make `completion --shim` print the wrapper and move `--check @NAME` to `start --check` (drops 1 noun, keeps fish wrapper intact). |
| `config`, `metrics` (2) | keep | **Challenge / shrink** | Inventory keeps both without pricing them: `config`+`selector` = ~2,700L (`configure.py` 985L + `selector.py` 228L + 3 test files 1,491L); `metrics` = ~3,012L (`usage.py` 546L + `scripts/metrics/*` 806L + 4 test files 1,485L). Agents edit project JSON + `forge sync` directly by hand: keep `config` **only** if the owner uses the interactive TUI selector; keep `metrics` **only** if `profile-review.md` runs regularly (drop `--by-profile` with `switch`/`run`). |

## Commands an agent does just as well by hand
- **File reads/edits**: `fwx decision list`, `fwx model`, `fwx phase remove`, `fwx milestone new`, `forge log`, `forge versions`, `forge config` (non-TUI edits).
- **Standard git/gh/CLI**: `fwx project state` (`gh pr list`, `gh run list`), `fwx linear list|comment` (`orca linear`/MCP), `fwx scratch new` (`mkdir -p`), `forge update` (`mise latest`/`git ls-remote`), `forge switch`/`run` (`claude @NAME --resume`, `claude -p`/Orca).

## Not checked
- Per-file wall time of non-fwx `forge` tests (only `checks.yml:90` fwx timings checked).
- Exact split of `test_journal.py` (205L) between `forge log` and the journal writer.
- Whether the owner launches `forge config`'s interactive TUI outside Claude transcripts/fish history (fish history had 0 `config` calls per `commands-inventory.md:28`).
