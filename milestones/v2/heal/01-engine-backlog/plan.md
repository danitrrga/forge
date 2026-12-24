# Heal: 01-engine-backlog

## Purpose
The forge engine's open issues are a mix of real defects, issues the December 17 split already solved, and ideas. The owner asked to "fix all the issues", with each one judged first: does it add value, does it trace to a failure in real use, does it fit the philosophy.

## Extent
- In: a project's own plugin settings (so the Opus rule holds in forge and fwx only); the open Linear issues of project `forge` that touch the engine; the GitHub issues of the engine repository (#501, #483, #511; #450 only as steps for the owner); security first, Aikido's open findings for the engine included.
- Out: the fwx engine, phase 20 (issues in GitHub) and Marshal Factory v2, each in a lane of its own; the fwx sidebar in Orca (#453 and its issues); large new directions, which get a verdict and no code.
- If it grows past this, stop and say so.

## Decisions
- Claude Code: the official, self-updating install is the only one, and forge stops pinning it (#511). Owner: "lets keep oficial yes".
- Ponytail is repaired, not removed: installed on this machine, off in normal sessions and on for the reviewing agents (DTC-309). Owner: "install ponytail in this machine".
- claude-mem-lite goes on this machine without its automatic model calls, once memory is free; the steps and the proof are in `research/claude-mem-lite-install.md`. The coordinator passed on the owner's choice, not a quote.

## Assumptions
- No per-machine file for a stack shared by several machines (#501, #483): a link carries a project's path, the secret store and the installed programs carry the servers, `os` carries the tools.
- Ponytail's own hook does not replace forge's: it gives reviewers the ruleset only while the whole session has it on.
- A project overrides a plugin's settings with a `plugin_settings` field of its project file, merged key by key over the stack's table. `CLAUDE_CODE_SUBAGENT_MODEL` needs no engine change: the stack's `common_opt_out` already takes a common variable out of one project.
- `plugin_settings` is not a field a shared (team) file may set: which models run is each member's own bill.

## Growth
What would grow the system beyond the problem (a new capability nobody needs for the fix, or something big) is not done here: it becomes a new phase, or a milestone if it is big enough, and this heal never takes more work for it.
