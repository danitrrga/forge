# Verifying a change to forge, beyond `CLAUDE.md`

`CLAUDE.md` ("Verifying a change") lists the commands every change runs: `forge sync`, `forge skills`, `forge doctor`, `forge test`, `forge lint --all`. This file holds the rest. Read it when a change touches a generator, a skill link, the toolchain or memory.

## Commands

- `forge doctor NAME` runs the checks that concern one project, scoped to it; use it for a project that is stuck.
- `forge test` skips the mutant suite `hooks/test_guard_mutants.py` (one SKIP line); `forge test --mutants` runs only it. It saturates every core, so not while the owner dictates.
- `forge metrics NAME` prints a project's harness metrics from its Claude Code transcripts (`--baseline`: what one session loads at start; `--usage`: what its agent used, the first step of `skills/new-project/references/profile-review.md`).
- `forge toolchain [--fix]` checks the global npm and pip packages pinned in `config/toolchain.json` against the current node and python (a mise upgrade leaves them behind); `--fix` installs only the missing ones. `forge doctor` runs it as the `toolchain` row.

A session start syncs only its own project (the `forge session-start` user hook); a frozen project gets nothing. Everything else needs `forge sync --apply --all` or the script below.

## The scripts the generators run

```bash
python3 scripts/sync/relink_skills.py        # dry-run; --apply prunes/creates ~/.claude/skills links
python3 scripts/sync/verify_skill_refs.py    # exit 0 = every skills_keep name resolves, none empty
python3 scripts/sync/sync_skill_keep.py      # cross-project baseline; --apply to write
python3 scripts/sync/sync_agent_config.py    # servers + overrides; --apply to write
python3 scripts/sync/sync_system_doc.py      # propagate AGENT-SYSTEM.md; --apply to write
python3 scripts/sync/hindsight_doctor.py     # project-L memory path and the coding Hindsight backup; --probe for the full set
python3 scripts/sync/memory_doctor.py        # every project's store, both agents; --bank for the full set
```

## What a clean run is

- `sync_skill_keep.py` prints `0 project(s) would change`.
- `sync_agent_config.py --apply` leaves every `settings.local.json` byte-identical.
- `memory_doctor.py` names only the stores already known to be empty (`config/memory-known-empty.json`).
- `hindsight_doctor.py` exits 0. project-L' memory depends on a package whose own installer undoes half the setup, and the doctor also fails when the newest coding Hindsight backup is older than its `BACKUP_MAX_H`.

A skill is not deleted until the first two say so.
