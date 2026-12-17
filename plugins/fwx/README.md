# fwx

**Run a software project with agents in structured steps: a plan, waves of agents that carry it out in their own worktrees, and the checks that gate every wave and every merge.**

fwx is a plugin for Claude Code, Codex and Antigravity, and a command line, `fwx`. It takes a change from a discussion with you
to a merged pull request: a discuss, a freeze, a pre-mortem, a plan, a post-mortem, parallel executors, a review and a
close. Each step leaves a file in your project's `.fwx/` folder and a row in an audit log, so a session that dies is picked up from
the files and not from anyone's memory.

![the workflow tree: discuss, premortem, plan, postmortem, execute in waves, review, close](docs/workflow-tree.svg)

## Why

Agents are fast and they skip things: a test never seen to fail, a review nobody read, a plan for work nobody asked for. fwx
does not ask them to be careful; it puts the deciding steps in commands and the proof in checks.

- **Every deciding step is a command, not the model's judgement.** Whether the work is good is `fwx verify`, which runs your checks
  on a clean tree at the exact commit. Which stage may follow which is a table. Which model a role uses is read from a file.
- **A check is seen to fail before it is trusted.** A test is written first and run against the current code. A check that looked
  at nothing fails; one that could not run says `NOT RUN, NOT ARMED`.
- **Whoever checks did not make it.** Reviewers, a verifier and a security reviewer are other agents than the executors, and a
  review gate lets a pull request merge only when the review its changes owe is on record.
- **You are asked only what is yours.** A question is about taste or direction, with the options and what each implies.
- **Every agent gets what its job needs, by path.** Nothing is injected into every agent, and a critic reads files, never the
  author's reasoning.

It is built on ideas from others (pstack, marshal, Every's compound engineering, mattpocock/skills, GSD); each file that took text or
shape from a source names it, and [NOTICE](NOTICE) lists them.

## Use

```
fwx discuss --json          # what a session opens with: the configuration, the phases, the models
fwx phase new <slug>        # the next phase folder, the session bound to it
fwx plan lint <dir>         # the structure of a phase's plan
fwx wave run --part-dir <dir> --plane session --branch <phase branch>    # a part, every agent an Orca worker
fwx wave close --phase <dir>    # the one review of a phase, its record, labels, post and arm
fwx verify                  # your checks, on a clean tree at HEAD
fwx tags check --base main  # the severity of what a branch changes, and who must review it
fwx --help                  # every command, grouped by object
```

In a session you rarely type these: you start a skill, in words (Codex and Antigravity) or as `/fwx:<skill>` (Claude Code):
`discuss`, `premortem` (closes the discussion and runs the checks before any code, then stops for you), `execute`, `heal`,
`catch-up`, `gather-context`, `wayfinder`. Every command and every key is in the [agent guide](docs/agent-guide.md).

## Configure

One file, `.claude/fwx.json` of the project, with only what you change. A setup tool such as forge writes it; by hand:

```json
{ "schema": 1,
  "project": { "checks": ["npm test"], "default_branch": "main" },
  "rounds": 3 }
```

`project.checks` are the commands that gate a wave. The rest, the keys and the worktree setting a first run needs are in the
[agent guide](docs/agent-guide.md).

## Install

With [forge](https://github.com/danitrrga/forge): `forge plugin add danitrrga/fwx`. By hand, with the `claude` command line:

```
claude plugin marketplace add danitrrga/fwx
claude plugin install fwx@fwx
```

In a plain terminal run `python3 <clone>/bin/fwx`. fwx needs Python 3.11 or newer and `git`; on Windows also Git for Windows.
`fwx wave run` needs the Orca app and its `orca` command line, because every agent of a part is an
Orca worker; discuss, plan and the mortems do not.

## Contributing

fwx is meant to be improved by the people who use it. Read [CONTRIBUTING.md](CONTRIBUTING.md) first, then
[AGENTS.md](AGENTS.md) and the [agent guide](docs/agent-guide.md). Licensed under Apache-2.0, see [LICENSE](LICENSE).
