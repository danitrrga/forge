# Contributing to plasma

Thanks for helping. This file says how a change gets in; [`AGENTS.md`](AGENTS.md) is the guide for the code itself (layout, rules, where
things go), and [`docs/agent-guide.md`](docs/agent-guide.md) is the reference for every command and every `plasma doctor` row.

## Before you start

- Open an issue first for anything bigger than a fix, so the direction is agreed before the code is written.
- Work on a branch (`feat/...`, `fix/...`, `chore/...`) in a git worktree or a clone of your own. The default branch takes changes by
  pull request only, and only the installed checkout of a machine writes to that machine's files.
- plasma needs Python 3.11.4 or newer (it unpacks a plugin with tarfile's data filter) and git. Nothing else is installed to build or test it.

## A change

1. **Write the test first and see it fail.** A bug starts with a test that reproduces it; a feature with the test of its contract. Keep the
   failure message in the test's comment and in the commit message. A test never seen to fail is not evidence, and every new check
   carries a negative control that proves it can fail.
2. **Leave generated output alone unless the change is meant to alter it.** Compare the dry-run of `plasma sync` before and after with
   `cmp`; a change that alters output on purpose says which line changes and why.
3. **Keep personal data out.** Names, home paths, addresses and project names belong in a user's own stack, never in code, comments, tests or
   fixtures. Fixtures use neutral names, the documentation ranges `192.0.2.0/24` and `198.51.100.0/24`, and `example.com`, `example.org`
   or `example.test`.
4. **Document what you add.** A new subcommand needs a `### plasma <cmd>` section in `docs/agent-guide.md`, and a new doctor row a
   `### doctor: <row>` one; `tests/test_agent_guide.py` fails without them.

## Verify

```sh
python3 bin/plasma test                 # every test, in sandboxes that never touch your HOME
python3 bin/plasma lint --all           # no personal data in the engine
python3 bin/plasma doctor               # what is broken, and how to fix it
python3 bin/plasma init                 # sets core.hooksPath to this checkout's githooks (absolute): the personal-data guard on every commit and push (on a machine already initialised it sets only that)
```

A single suite is a plain script: `python3 tests/test_<name>.py` prints its FAILs and exits 1 on any.

## Commit and open the pull request

Commit with plain git: `git add` the paths of the change, never everything, and use a `docs(...)`, `fix(...)`, `test(...)` or `feat(...)`
prefix that says what changed and why. Open the pull request from the template. It merges when `All checks` is green; a change to the
hooks, the workflows or the review gate waits for the owner.

By contributing you agree that your work is licensed under the Apache License 2.0, as the rest of the repository is ([`LICENSE`](LICENSE)).
