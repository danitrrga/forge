# The memory health gate, and the record of it failing

`scripts/sync/memory_doctor.py` asserts that memory works — per project, per agent. It runs
at SessionStart in every project, and can be run by hand anywhere.

```bash
python3 scripts/sync/memory_doctor.py                    # every project, local only, ~40 ms
python3 scripts/sync/memory_doctor.py --project plasma    # one project
python3 scripts/sync/memory_doctor.py --bank              # also recall from the hindsight bank
python3 scripts/sync/memory_doctor.py --all              # ignore the declared backlog
python3 scripts/sync/memory_doctor.py --hook             # silent when clean, always exit 0
```

Exit code is the number of *unexpected* failures. Declared backlog entries and warnings
never fail.

## The declared backlog

Some stores are empty or missing by history rather than by fault (nine on 2026-09-21). A gate
that prints the same failures at every session start trains the reader to stop reading it — the
exact failure this tool exists to prevent, self-inflicted. So they live in
[`../config/memory-known-empty.json`](../config/memory-known-empty.json), which is the current
list, each with a reason and a date: silent in `--hook` mode, listed separately in full output, and shown as ordinary
failures under `--all`.

The file cannot quietly rot, because an entry that **stops** failing is itself reported:

```
STALE plasma/store-has-rows no longer fails — drop it from /config/memory-known-empty.json
```

Proved by adding a deliberately bogus entry for a store that is healthy and watching the
gate name it, in both full and `--hook` output.

## Why a gate at all

Memory is the one subsystem here that breaks without a symptom. Nothing errors; the agent
simply does not know what it knew yesterday. Three cases inside four days:

- 2026-09-19, the hindsight injection aborted at 4.9 s and that whole session ran with no
  memory. Found a day later, by chance, in a log.
- 2026-09-20 19:12, the same injection hit the 7,000 ms budget. Still unaddressed a day after.
- 2026-09-21, a store whose registry entry calls it a *"read-only historical record"* was
  found to have been collecting other projects' observations for four months.

Every one of those was sitting in a file on disk the whole time.

## The control record

**A check never seen to fail is not evidence.** Each check below was broken on purpose, in an
isolated fixture under the scratchpad — never against the live registry or projects — and the
message it produced is recorded verbatim. The fixture is one synthetic project with its own
store, `settings.local.json`, `.codex/config.toml` and `CODEX_HOME`, tuned so the baseline run
is **0 failed, 0 warnings**; each break mutates exactly one thing from that baseline.

> **Since 2026-09-25** the claude-mem rows below (`registry-entry` through `capture-agrees`, and
> `mcp-handshake` / `--mcp`) describe checks removed when claude-mem was retired. The record stays
> because it is how the remaining checks were proved; the Codex trust, hindsight and lite checks
> are still live.

| check | how it was broken | what it said |
|---|---|---|
| `registry-entry` | project names a server absent from the registry | `claude-mem-ghost not in mcp-registry.json` |
| `store-configured` | registry entry with no `CLAUDE_MEM_DATA_DIR` | `claude-mem-fix has no CLAUDE_MEM_DATA_DIR` |
| `store-exists` | store path pointed at a directory that does not exist | `no claude-mem.db at …/store-nope` |
| `store-writable` | `chmod 555` on the store directory | `not writable: …/store-ok` |
| `store-readable` | 35 bytes of plain text written over `claude-mem.db` | `file is not a database` |
| `store-has-rows` | store with the schema and no rows | `0 rows — granted but nothing ever written` |
| `store-fresh` | newest row backdated 60 days | `newest row is 60 days old (threshold 14)` — a WARN, not a FAIL |
| `claude-env` | `settings.local.json` env pointed elsewhere | `settings.local.json says '/somewhere/else', registry says '…/store-ok'` |
| `codex-mcp` | Codex MCP env pointed elsewhere | `codex MCP store is '/other/store', registry says '…/store-ok'` |
| `codex-mcp` (absent) | `.codex/config.toml` deleted | `no .codex/config.toml — Codex sees no memory here` — a WARN |
| `codex-hook-env` | `[shell_environment_policy.set]` emptied | `shell_environment_policy.set gives None — Codex capture would fall through to the default store` |
| `capture-agrees` | claude-mem plugin set to false with a store still granted | `store granted but the claude-mem plugin is False — nothing captures into it` |
| `codex-trust` | the manifest a trust record points at, deleted | `…/proj/.codex/hooks.json — trusted but the manifest is gone, so the hook can never fire` |
| `mcp-handshake` | server command replaced with a non-existent binary | `cannot spawn: [Errno 2] No such file or directory: 'definitely-not-a-binary'` |
| `hindsight-config` | run against a `HOME` with no hindsight config | `missing …/fakehome/.hindsight/coding-agent.json` |
| `hindsight-recall` | `apiUrl` pointed at a host that does not resolve | `URLError: <urlopen error [Errno -2] Name or service not known> in 0.05s` |
| `codex-untrusted` | fired for real by registering two new Codex hooks | `2 hook(s) registered with no trust record, so they do not fire until the next Codex session approves them: …` |
| `codex-untrusted` (quiet side) | a fixture where every hook has a trust record | `every registered hook is trusted` — and `--hook` emits zero bytes |

Restoring the baseline after all sixteen returned **0 failed, 0 warnings** again, so no break
leaked into the next.

**One check did not fire on its first attempt.** `store-readable` returned exit 0 and printed
nothing. That was a bug in the harness, not in the gate: the mutation was written as
`open(...).write(...) or jset(...)`, and `write()` returns a byte count, which is truthy, so
the `or` short-circuited and the registry was never repointed at the corrupt file. Re-run
correctly, it failed with `file is not a database`. This is the reason the controls are worth
the time — a check that had genuinely been dead would have looked exactly the same.

**Breaking one store path trips four checks, not one.** Repointing `CLAUDE_MEM_DATA_DIR` in
the registry also fails `claude-env`, `codex-mcp` and `codex-hook-env`, because those three
assert agreement with the registry rather than any absolute value. That cascade is correct
and is the point: the registry is the single source of truth, so a store that moves without
the generator being re-run shows up three more times.

**Two checks that were not broken, and why.** `store-fresh` when a row carries no timestamp,
and the `hindsight-recall` path returning HTTP 401 on a bad token — the second was attempted
but could not be reached, because the tailnet was down and the request failed at DNS before
any token was sent. Both remain unproven.

## The claude-mem-lite checks, and their control record

One set per project that enables the plugin, added 2026-09-21 with the rollout. Each was broken
on purpose against plasma's own generated settings and restored between:

| check | how it was broken | what it said |
|---|---|---|
| `lite-env` | the store directory repointed in `settings.local.json` | `settings.local.json says '/tmp/otro-sitio', the project name says '…/data/memory-lite/plasma'` |
| `lite-dir-exists` | the directory moved aside | `no directory at /data/memory-lite/plasma` |
| `lite-dir-writable` | `chmod 555` | `not writable: /data/memory-lite/plasma` |
| `lite-capture-agrees` | the plugin set to false with a store configured | `store configured but the claude-mem-lite plugin is False` |
| `lite-store-has-rows` | **fired on real data** — five of the nine projects | `no claude-mem-lite.db yet — nothing has been written` |
| `lite-rows-are-labelled-for-this-project` | one store put back under the old label | `0 rows under 'Projects--quick-task' — the store's rows say 'quick-task', so every project-scoped read returns nothing` |

The five real ones are declared in the backlog rather than left red, and each goes stale the
first time anyone works in that project.

**Writing them exposed a gap that predates them.** The gate visited a project only when it
granted a claude-mem server or the hindsight one. claude-mem-lite grants nothing in `servers`
— it is a plugin, and listing it *is* the grant — so the vault was skipped entirely, and
being skipped is indistinguishable from passing. A project that lists the plugin is now
visited on that basis alone.

## What the first real run found

Run against the live machine on 2026-09-21, the gate immediately reported:

- **Nine failures across seven projects** — the "ten of seventeen stores have never held a
  row" finding, reproduced automatically instead of by hand. Five stores have no
  `claude-mem.db` at all (`project-i-main`, `personal-web`, `quick-task`, `project-v`,
  `project-y`); four exist with zero rows (`project-p`, `project-p-hero`, `project-f`,
  `web-owner-consulting`).
- **The hindsight bank unreachable.** `URLError: … Name or service not known`. Cause found
  by following it: Tailscale is logged out since the reboot —

  ```
  You are logged out. The last login error was: fetch control key:
  Get "https://controlplane.tailscale.com/key?v=142":
  read tcp 131.155.206.150:35548->192.200.0.110:443: read: connection reset by peer
  ```

  The address is TU Eindhoven's campus range and **no VPN process is running**. The campus
  wireless itself resets the connection to Tailscale's control plane. The constraint recorded
  until now was "EduVPN blocks the tailnet"; it is broader than that, and the home-server is
  unreachable from the university either way. This is the measured justification for giving
  the tutor a local store rather than a hindsight bank.

## Where it runs

User scope, every project, on SessionStart, in `--hook` mode — written by
its row in `plasma/hooks.py`'s `USER_HOOKS` table, never hand-edited into
`~/.claude/settings.json`.

It was first registered in plasma's own project settings, which was wrong: the gate sweeps every
project's directory in ~40 ms, so running it only where the config is maintained would leave
the others unwatched — and the failure it guards against is discovered *while
working in those projects*, when the agent does not know something it knew yesterday. Its two
siblings, the worker audit and the injection audit, are already user-scope for the same
reason.

**Controls on the registration itself**, all three run against the live file and restored
afterwards:

| what was broken | what the generator did |
|---|---|
| ran twice with nothing changed | `already present (no change)` — idempotent |
| hook deleted from `~/.claude/settings.json` | `appended SessionStart hook` — restored |
| command rewritten to a wrong path | `appended SessionStart hook, pruned 1 stale` — self-healed |

While doing this a mistake was made worth recording: removing the old plasma-local entry with
a filter that dropped the whole hook *group* deleted all seven of plasma's generator hooks
along with it. `git checkout` restored the file immediately, which is what plasma's own rule
that git is the only real rollback is for. The fix filters hooks within the group instead.

## What it does not check yet

- **That capture actually wrote something this session.** Every check is config, schema and
  reachability. A hook that is registered, trusted and silently failing at runtime still
  passes. The nearest evidence available is `store-fresh`, at a granularity of days.
- **Hindsight per-project banks** — now asserted, but by the other gate.
  `hindsight_doctor.py` grew a `per-project banks` section, two server-side bank checks and a
  routing probe on 2026-09-21; `memory_doctor.py` still checks only that the hindsight config
  exists and that the bank answers. The split is deliberate: this gate runs at every session
  start in ~40 ms and stays local, while asking which bank a directory resolves to means
  running the real hooks.
- **A stale generated file is all that two of these checks can now catch.** `claude-env` and
  `codex-hook-env` compare a generated artifact against the registry. As of 2026-09-21 the
  generator *derives* those values from the registry rather than copying them out of a
  project, so the only way they disagree is that the generator has not run since the registry
  changed. That is a real state and worth naming, but it is no longer the class of bug it was
  written for — the second copy those checks were policing does not exist any more.
- **OpenCode.** Left out on purpose (2026-09-21) until Claude Code and Codex are proven.
- **It never writes a memory.** `hindsight_doctor.py` learned that the hard way: seventeen
  canary probe sessions were retained as real documents and then outranked the owner's own
  memories on any similarly-worded query, and had to be deleted. Every check here is a read,
  a stat, or a handshake.

## `memory-one-backend`, and the `--hook` budget

Each project has exactly one backend: `hindsight-coding-agents` in `servers`, or `claude-mem-lite@sdsrss` in `plugins_keep`. FAIL on none or
two. A project declared without memory on purpose is listed in `config/memory-known-empty.json` as `<project>/memory-backend`. NOT RUN in a
checkout that uses no memory at all. Its control record is the docstring of `scripts/sync/test_memory_doctor.py` (eight mutations seen red,
listed there). The MemPalace rows that used to sit beside it, and their control record, are in `docs/archive/memory-health-gate-mempalace.md` (in the data history).
