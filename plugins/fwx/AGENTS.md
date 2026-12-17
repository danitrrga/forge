# fwx

fwx runs a software project in stages (a plan, waves of agents, checks that gate each merge) as a plugin for Claude Code, Codex and
Antigravity and a command line. This file is for an agent working **on fwx**. Everything about what fwx is made of, every command and
every key is in [docs/agent-guide.md](docs/agent-guide.md): read the section you need, not the file. People start at the
[README](README.md); the philosophy is in [CONTRIBUTING.md](CONTRIBUTING.md).

## Layout

```
bin/fwx            the one entry point (it loads only the module a command needs)
lib/fwx/           routes.py (the one table of commands), commands/, core/ (the gate's logic), execute/ (waves), config.py, state.py
skills/ agents/ playbooks/ templates/ data/    the text that steers agents; data/stages.json is the stage machine
gate/ .github/     the review gate, its workflow, fwx's own checks and tag catalogue
orca/              the Orca plugin (status chip and Session panel)
forge-plugin.json  the manifest a setup tool reads; permissions.json the allow rules for fwx's commands
tests/             plain scripts: `python3 tests/test_<name>.py` prints its FAILs and exits 1 on any
```

## Rules for a change

1. **Test first, seen failing.** A new check carries a negative control and the failure message it printed. A check that looked at
   zero things fails; one that could not run prints `NOT RUN, NOT ARMED` and exits 77.
2. **The smallest diff.** Delete before adding; change every caller and remove the old path in the same change.
3. **A command is named once.** Add or rename it in `lib/fwx/routes.py` and give its object a `### fwx <object>` section in the guide
   (`tests/test_agent_guide.py` fails otherwise); an old name is refused with one line, never kept as an alias.
4. **Only commands write `.fwx/`.** Never write a file there by hand, never write outside your own worktree, never push or merge as an
   agent. Free text goes in through the `-file` twin of an option.
5. **Nothing personal in any file.** Neutral names and the documentation ranges; fixtures never name a real person or project.
6. **Say where text came from.** `copied-from:` only over text or code taken word for word; `referent:` over what was reimplemented;
   [NOTICE](NOTICE) lists the sources.
7. **A test reads neither the real home nor the real configuration.** Build a toy world with `tests/helpers.py`.

## Branches and the gate

The default branch takes changes by pull request only. `.github/tags.json` gives each changed path a severity floor and the PR takes the
highest; `gate/` and `.github/` are `critical` and wait for the owner. The review gate and the record are in the guide, section 5.
`python3 tests/test_agent_guide.py` is the one to run after touching a command, a skill, an agent or this folder's docs.
