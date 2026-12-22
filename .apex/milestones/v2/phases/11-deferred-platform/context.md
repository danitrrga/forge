# Context: 11-deferred-platform

**Status: not started.** Opened on 2026-12-02 by phase 10's discuss to hold what phase 10 left Linux-only on Windows and macOS.

## Intent
The owner, 2026-12-02: "for now its fine i agree. i would add a phase in v2.3 where we manage those that we defered" (he chose a phase
of v2, right after phase 10).

## What success means
To be settled in its discuss. Starting point: each deferred feature either works on Windows and macOS or is decided to stay Linux-only,
with a doctor SKIP row naming it.

## Decisions

## Assumptions

## Surfaces

## Approved UI
None.

## Research
- The deferred list, from phase 10's plan (`../10-windows-compat/plan.md`, `later`): profiles on Windows and macOS (Claude Code; Codex
  has config profiles and `CODEX_HOME`, agy has a session-only `--settings` flag and `--agent`, both to be researched), hindsight, the
  worktree prune timer (launchd, Task Scheduler), skill-bench (bwrap, /proc), toolchain/update (manylinux-only wheels), shell completion
  and the `claude` shim (PowerShell).
