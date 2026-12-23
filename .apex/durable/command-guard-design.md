# Command guard: the minimal guard (as merged in PR #359)

`hooks/guard_tool_use.py` is the PreToolUse hook every guarded project shares: exit 2 and one stderr line refuse the tool call.
This file describes what is merged. The 2026-10 design (a Portal copy of about 2,500 lines, 476 cases) is in the data history;
PR #359 replaced it with a guard of 819 lines (599 of code) that has no model of bash.

## What it is for

An EXTRA layer that steers agents, not the boundary. The credential stores have real boundaries elsewhere: Claude Code's native
deny rules for the file tools (`plasma/hooks.py` `SECRET_DENY`) and, on Linux, a sandbox that hides them. A name built at run
time, a glob, a script written now and run later and an unknown writer get past a word rule; `KNOWN_GAPS` in
`hooks/test_guard_tool_use.py` lists them. Every check always enforces (no bypass variable): the project line is the switch, and
a command the guard refuses that the user wants run, the user runs themselves.

## The rules

One shlex tokenizer (comments off; a run of punctuation is a redirect or a separator; a second, non-POSIX pass when the command
holds a backslash). It follows shell code up to three levels deep (`sh -c`, `eval`, ssh, `env -S`, `su -c`, `cmd /c`,
`powershell -Command`) and parses the body of every `$(...)` and backtick, except the text bash keeps literal (an escaped
substitution, a quoted heredoc body, the `$(cat <<'EOF' ...)` message idiom). The rules are on the words:

- **K1** a credential store named in a command, the store directories included (`~/.hindsight` is targeted). The metadata
  exception reads only the command word and is never granted when the command holds a substitution. grep's pattern operand is
  not read; its file operands are. Message flags (`git commit -m`, `gh pr create -b`, `plasma commit -m`, `orca orchestration
  send`) are not read either, only for the subcommands that carry a message.
- **K2** a file tool on a protected path, as given, joined to the cwd and through links.
- **K3** a git-hook bypass: `--no-verify` and its prefixes (also inside a `-c` value), `commit -n`, LEFTHOOK, HUSKY,
  `GIT_CONFIG_*` only when the value is `core.hooksPath`, `-c core.hooksPath`; and every `git config` call that is not a read
  form (the config is shared by every worktree), with a hint to put the read flag first.
- **K4** a shell write to the guard's wiring or the git hooks, judged by write intent (a `>` redirect or a write verb, including
  PowerShell's and cmd's, `unlink`, `touch`, `git mv`). plasma's relative paths count only in plasma or a linked worktree of it.
- **K5** a keyring dump, unless stdout goes to a file.

Deleted with #359: the inert-segment analysis, `cd_resolved`, the ancestor walkers and glob pins, the spelling-chasers, prose and
heredoc blanking, harness-write tracing, `hookspath_set`, `DANGEROUS_SHELL`, `PIPE_TO_SHELL`, `OOB_DOMAINS`, the `gh issue
create` rule and the Orca duplicate-chat rule. The hook starts no subprocess.

The guard has no rule on `gh issue create`. A project that does not want its agents to open issues denies it in its own file under
`config/projects/`, with `Bash(gh issue create:*)` in `permissions.deny` (refuses `-R` too). Where issues go is ADR 0029.

## Shape

`evaluate(tool, input, cwd, config)` is pure; `main()` keeps the wiring: stdin read as UTF-8 bytes, the alert log in `logs/`
(read by `security_audit.py`) and the exit code. `consent_guard.py` is separate and untouched by the guard.

## Parameters: per project

- A project turns the guard on with `"command_guard": true`: `write_settings_local` writes one PreToolUse entry running
  `hooks/guard_tool_use.py --project <name>`, owns every entry that runs the guard, and removes them all when the line is absent.
  Guarded today: project-a, project-p, learnharness, project-l, omarchy-plugins. Claude Code only.
- `config/guard/<name>.json` (optional) holds `secret_paths` (`pattern`, `why`) and `harness_paths` (`path`, `why`) that join the
  core's. A file that does not parse or carries an unknown key refuses every call, naming its path; `plasma doctor` reports it
  first. Today: project-a and project-n-control.

## Tests

`hooks/test_guard_tool_use.py` (block and allow rows, hint rows, `KNOWN_GAPS`) and `hooks/test_guard_mutants.py` (74 mutants, 0
survived; run by `plasma test --mutants`; mutants only for the security invariants). Merge evidence: a replay of 13,298 recorded
commands, 0 regressions and 0 crashes, p99 15.5 ms. The R2 trade the owner accepted: about 220 new refusals against 63 removed
at first, down by 43 after the fix round; every refusal class carries a hint.

## Probing the guard

Never run a probe command from a shell: a probe once ran for real and overwrote a repository's `.git/config`. A probe is a JSON
payload (`{"tool_name": "Bash", "tool_input": {"command": ...}, "cwd": ...}`) written with the Write tool and piped into the
hook, or a row in the test file.
