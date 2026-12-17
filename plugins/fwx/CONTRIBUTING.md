# Contributing to fwx

Thank you for sending a change. fwx is small on purpose and gets better by being used: the people who run it on their own
projects find what is missing, and they are the ones who fix it.

## Philosophy

fwx is modular and improved over time by the people who use it. A teammate or a stranger who hits a problem sends the fix as a
pull request, to fwx's repository, and the next person starts from it. So the project is written to be changed:

- **One place for each thing.** A command is named once, in `lib/fwx/routes.py`, and is one file in `lib/fwx/commands/`. A rule is
  said once and the rest point to it. A stage change is a row of `data/stages.json`. If you must edit three files to add one
  thing, say so in the pull request: the design is wrong, not you.
- **Put a fix at the strongest layer that works.** Code first (make the mistake impossible), then a check that fails with a message
  saying what to use instead, then prose, and a skill last. Prose is for judgement, because nothing fails when an agent skips it.
  `playbooks/principles.md` holds the rules and what enforces each.
- **A check is seen to fail before it is trusted.** Write the test, run it against the current code, keep the failure message in the
  test's comment and in the commit message. A check that looks at zero things fails; one that could not run prints
  `NOT RUN, NOT ARMED`.
- **The smallest diff that solves it.** Delete before you add. No option nothing asks for, no wrapper with one caller. What always
  loads costs the most, so a new line in a skill or agent has to earn its place.
- **Nothing personal in the repository.** No names, home paths, addresses or project names in code, comments, tests or fixtures: use
  neutral names and the documentation ranges (`192.0.2.0/24`, `example.com`).
- **Say what you borrowed.** Text or code taken word for word has a `copied-from:` header and an entry in [NOTICE](NOTICE); code
  that was reimplemented from a source has `referent:`.
- **You own the result, not only your task.** A small defect you see next to your change is fixed in its own commit. A big one is
  filed as an issue, not worked around.

## How to send a change

1. Work on a branch (`feat/...`, `fix/...`, `chore/...`) and open a pull request; the default branch takes changes
   by pull request only.
2. Start with the test: a bug with a test that reproduces it, a refactor with a test that passes before and after.
3. Run the suite: `python3 tests/test_<name>.py` for one file; the whole suite runs in CI as `checks.yml`.
4. A change to a command also changes its section in [docs/agent-guide.md](docs/agent-guide.md); `tests/test_agent_guide.py` fails
   when a command, agent, skill, playbook, stage or configuration key has no mention, and when the README grows a table.
5. The review gate decides who must review it from the tags of what you changed (`.github/tags.json`); the guide's section 5 says how.
   Agents do not merge their own pull requests.

## Reporting a problem

Open an issue with what you ran, what you expected and what happened, and the output of `fwx --help` for the version. A security
problem goes to the maintainers privately, not in a public issue.
