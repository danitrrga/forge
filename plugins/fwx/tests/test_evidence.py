#!/usr/bin/env python3
"""core.evidence: the effective checks recipe.

Ports marshal's pure cases of evidence-regressions.ts:75-152 on what to run, with the project's recipe (`project.checks`) in
place of `.factory/setup.json`. Not ported: the output-tail redaction (lines 105-123), which belongs to `verify` (2.4 U6), and
`requiredChecks`, which reads marshal's database. Added: the recipe that wins over package.json, one package manager per
lockfile and a recipe of plain commands. (Its cases of `headEvidence`, `evidence_state` here, went with that function: only the
merge decision, `fwx decide`, read it, and both were deleted as parked code.)

Seen red before the code existed (lib/fwx/core/evidence.py absent; the test stops at the import):
  FAIL: cannot import fwx.core.evidence: cannot import name 'evidence' from 'fwx.core' (<worktree>/lib/fwx/core/__init__.py)

Controls, each seen red on a copy of the repo with one thing changed (first FAIL line shown):
  - `plan_checks` that ignores the recipe:
      FAIL: the recipe's checks, in the recipe's order: got [], want ['pytest -q', 'ruff check .']
  - `plan_checks` whose lockfile table puts npm first:
      FAIL: two lockfiles: bun first: got ['npm run test']
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

ROOT = helpers.ROOT
sys.path.insert(0, os.path.join(ROOT, "lib"))
s = helpers.Suite()
try:
    from fwx.core import evidence  # noqa: E402
except ImportError as e:
    print("FAIL: cannot import fwx.core.evidence: %s" % e)
    sys.exit(1)

# ---- plan_checks: what to run --------------------------------------------------------------------------------------


def repo(files):
    d = helpers.mkdtemp("fwx-ev-")
    for rel, text in files.items():
        helpers.write(d, rel, text)
    return d


def pkg(**scripts):
    return json.dumps({"scripts": scripts})


plan = evidence.plan_checks
# project_commands is the recipe with no root (replaces the os.devnull roots); trusted.commands is the one reader both modules share.
# Seen red before the helper existed: AttributeError: module 'fwx.core.evidence' has no attribute 'project_commands'
s.eq("project_commands: stripped, blanks dropped, dicts read",
     evidence.project_commands(["  a ", "", {"command": " b"}, "  "]), ["a", "b"])
s.eq("project_commands: none is empty", evidence.project_commands(None), [])
s.eq("project_commands is what plan_checks takes from a root with no package.json",
     evidence.project_commands([" x "]), plan([" x "], os.devnull))
# ...and it never falls back to a root's package.json, which plan_checks does for an empty or blank recipe (the fallback is hit here)
withpkg = repo({"package.json": pkg(lint="eslint", test="vitest")})
s.ok("plan_checks with a blank recipe falls back to package.json", plan(["  "], withpkg) == ["npm run test", "npm run lint"], "got %r" % plan(["  "], withpkg))
s.eq("project_commands of a blank or empty recipe does not", [evidence.project_commands(["  "]), evidence.project_commands([])], [[], []])
only_dev = pkg(dev="next dev")
two = pkg(lint="eslint", test="vitest", dev="next dev")

s.eq("the recipe's checks, in the recipe's order",
     plan(["pytest -q", "ruff check ."], repo({})), ["pytest -q", "ruff check ."])
s.eq("the recipe wins over package.json",
     plan(["pytest -q"], repo({"package.json": two, "bun.lock": ""})), ["pytest -q"])
s.eq("plain commands count as checks, so does a dict with a command",
     plan(["python3 bin/fwx test", {"command": "make lint"}], repo({})), ["python3 bin/fwx test", "make lint"])
s.eq("without a recipe, package.json scripts in check order, by the lockfile's manager",
     plan([], repo({"package.json": two, "bun.lock": ""})), ["bun run test", "bun run lint"])
s.eq("no recipe at all (None) is no recipe", plan(None, repo({"package.json": two, "bun.lock": ""})),
     ["bun run test", "bun run lint"])
s.eq("all four scripts, test lint typecheck build",
     plan([], repo({"package.json": pkg(build="b", typecheck="t", lint="l", test="x")})),
     ["npm run test", "npm run lint", "npm run typecheck", "npm run build"])
for lock, runner in (("bun.lock", "bun run"), ("bun.lockb", "bun run"), ("pnpm-lock.yaml", "pnpm run"),
                     ("yarn.lock", "yarn run"), ("package-lock.json", "npm run")):
    s.eq("lockfile %s runs %s" % (lock, runner), plan([], repo({"package.json": two, lock: ""})),
         ["%s test" % runner, "%s lint" % runner])
s.eq("npm without a lockfile", plan([], repo({"package.json": pkg(test="jest")})), ["npm run test"])
s.eq("two lockfiles: bun first", plan([], repo({"package.json": pkg(test="jest"), "yarn.lock": "", "bun.lock": "",
                                                "package-lock.json": ""})), ["bun run test"])
s.eq("a broken package.json defines nothing", plan([], repo({"package.json": "{not json"})), [])
s.eq("no recipe, no package.json: no checks", plan([], repo({})), [])
s.eq("package.json with no script named like a check", plan([], repo({"package.json": only_dev})), [])
s.eq("a script that is not a string is no check", plan([], repo({"package.json": json.dumps({"scripts": {"test": 1}})})), [])
s.eq("blank commands are no recipe", plan(["", "  "], repo({"package.json": pkg(test="x")})), ["npm run test"])
try:
    plan([3], repo({}))
    s.ok("a check that is not a command is an error", False, "no error")
except ValueError:
    s.ok("a check that is not a command is an error", True)

s.done()
