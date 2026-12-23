#!/usr/bin/env python3
"""plasma's own tag catalogue, .github/tags.json: what the review gate reads from the base branch to say what a PR owes.

The catalogue is read here with the catalogue code of a toy gate provider (tests/fixtures/toy-gate): the real reader lives in the provider's own
repository, with the rules of the gate (the same schema, floors and globs: `**` crosses `/`, `*` and `?` do not, every match ignores case).

- it loads through the reader without error;
- the keystones carry the owner's classes: plasma/lib.py critical (area:keystone), plasma/cli.py high (area:core);
- area:gate is critical and holds the gate's own files: the check runners (bin/plasma, plasma/testgroup.py), .coderabbit.yaml and .github/**
  (the caller of the provider's gate among them), and the three scripts checks.yml runs from the PR's own
  checkout (scripts/dev/dryrun_cmp.py, scripts/dev/newcomer.py, scripts/dev/installer_run.py);
- area:gate also holds the command that sets the merge rules (plasma/guard.py), the personal-data check (plasma/publish.py), the secret scan's own
  lists (.gitleaks*), the scan the commit hook runs (scripts/dev/posix_calls.py) and the checks the repo kit gives other repositories;
- a path no tag names is medium, prose is low, the hooks critical, what steers the agents (CLAUDE.md, AGENTS.md, .claude/)
  at least medium (area:agent-config, as apex's default has), the modules that load secret values (mcp, launch, memory) critical;
- every glob names at least one tracked file, so a renamed or missing folder cannot leave a tag that silently matches nothing
  (negative control: a planted glob naming no file must be reported).

The agent-config, gate-import and secrets rows were seen failing first against the catalogue without them:
  "FAIL CLAUDE.md steers the agents: want at least medium [area:agent-config], got low [area:docs]: CLAUDE.md is area:docs"
Seen failing first, the two scripts of checks.yml (PR 433 review) against the catalogue without them:
  "FAIL scripts/dev/dryrun_cmp.py: want critical, got medium" (and the same for scripts/dev/newcomer.py, and "want tag area:gate, got []")
Seen failing first, the installer run, against the catalogue without it:
  "FAIL scripts/dev/installer_run.py: want critical, got medium"
Seen failing first, the rows of the merge rules, the checks' own files and the kit's CI:
  "FAIL plasma/guard.py: want critical" and "FAIL scripts/dev/posix_calls.py: want critical, got medium"
Seen failing first, with section 3 of the design (proposal-tags-v2.md) copied as written:
  "FAIL plasma/lib.py: want critical, got medium"
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests", "fixtures", "toy-gate", "lib"))

FAILS = []
CHECKED = [0]


def check(cond, label):
    CHECKED[0] += 1
    if not cond:
        FAILS.append(label)


# Globs that may match nothing today, each with why: a file that is ignored or not yet there, and must be classed if committed.
ABSENT_OK = {"**/CLAUDE.md": "renamed AGENTS.md (phase 10 part 8); classed if a project commits one",
             "**/AGENTS.local.md": "CLAUDE.local.md is renamed later",
             "**/CLAUDE.local.md": "ignored: private, classed if ever committed",
             "**/.claude/**": "ignored in the engine (generated settings), classed if ever committed",
             "**/SKILL.md": "skills are the user's data, not the engine's; classed if one is committed",
             "**/*.svg": "the engine tracks no vector image now (apex's diagram moved with it); classed if one is committed"}


def unmatched_globs(catalogue, tracked, globs, absent_ok=ABSENT_OK):
    """`<glob>: matches no tracked file` for each glob of the catalogue that names no path of `tracked`, but those of absent_ok."""
    out = []
    for name, t in sorted(catalogue["tags"].items()):
        for g in t["paths"]:
            if g not in absent_ok and not any(globs.matches(p, g, nocase=True) for p in tracked):
                out.append("%s (%s): matches no tracked file" % (g, name))
    return out


def main():
    from gatelib.core import globs, tags
    path = os.path.join(ROOT, tags.FILE)
    try:
        with open(path, encoding="utf-8") as f:
            catalogue = tags.validate(json.load(f), tags.FILE)
    except (OSError, ValueError, tags.TagsError) as e:
        print("FAIL %s does not load: %s" % (tags.FILE, e))
        return 1

    def want(p, severity, tag):
        got = tags.classify([p], catalogue)
        check(got["severity"] == severity, "%s: want %s, got %s" % (p, severity, got["severity"]))
        check(tag in got["tags"], "%s: want tag %s, got %s" % (p, tag, got["tags"]))

    want("plasma/lib.py", "critical", "area:keystone")
    want("plasma/cli.py", "high", "area:core")
    want("plasma/sync.py", "high", "area:core")
    for p in ("bin/plasma", "plasma/testgroup.py", ".coderabbit.yaml", ".github/workflows/review-gate.yml", ".github/tags.json",
              "scripts/dev/dryrun_cmp.py", "scripts/dev/newcomer.py", "scripts/dev/installer_run.py", "scripts/dev/posix_calls.py", "plasma/guard.py", "plasma/publish.py", ".gitleaksignore", ".gitleaks.toml",
              "repo-kit/kit.py", "repo-kit/files/common/.github/workflows/ci.yml", "repo-kit/files/common/.github/zizmor.yml",
              "repo-kit/skeleton/node-pnpm/scripts/run-tests.mjs"):
        want(p, "critical", "area:gate")
    want("repo-kit/files/common/.github/PULL_REQUEST_TEMPLATE.md", "low", "area:docs")  # a template decides no check
    want("hooks/guard_tool_use.py", "critical", "area:hooks")
    want("plasma/hooks.py", "critical", "area:hooks")
    want("plasma/mcp.py", "critical", "area:secrets")
    want("README.md", "low", "area:docs")
    for p in ("CLAUDE.md", "AGENTS.md", "CLAUDE.local.md", "AGENTS.local.md", ".claude/settings.json", "examples/x/CLAUDE.md"):
        got = tags.classify([p], catalogue)
        check(tags.rank(got["severity"]) >= tags.rank("medium") and "area:agent-config" in got["tags"],
              "%s steers the agents: want at least medium [area:agent-config], got %s" % (p, tags.line(got)))
    want("plasma/__init__.py", "critical", "area:gate")
    want("plasma/launch.py", "critical", "area:secrets")
    want("plasma/memory.py", "critical", "area:secrets")
    check(catalogue["unmatched"] == "medium", "unmatched is %s, want medium" % catalogue["unmatched"])
    got = tags.classify(["plasma/render.py"], catalogue)
    check(got["severity"] == "medium" and got["tags"] == [], "a path no tag names: want medium [], got %s" % tags.line(got))

    r = subprocess.run(["git", "-C", ROOT, "ls-files", "-z"], capture_output=True, text=True, encoding="utf-8")
    tracked = [p for p in r.stdout.split("\0") if p]
    check(r.returncode == 0 and len(tracked) > 100, "git ls-files listed %d files (exit %d)" % (len(tracked), r.returncode))
    for m in unmatched_globs(catalogue, tracked, globs):
        check(False, m)
    planted = {"tags": {"area:x": {"floor": "low", "paths": ["scripts/backup/**"]}}}
    check(unmatched_globs(planted, tracked, globs) == ["scripts/backup/** (area:x): matches no tracked file"],
          "control: a glob naming no tracked file was not reported")
    check(sum(len(t["paths"]) for t in catalogue["tags"].values()) > 0, "the catalogue has no glob at all")

    # G5: the toy rejects what the provider's real core.tags.validate rejects, so this suite cannot pass a catalogue the real gate answers with
    # `Review gate: error` on every PR. Red on 1659d363, each of these accepted by the toy:
    #   FAIL toy validate accepted an unknown top-level field ('owner_merge'); ... a bool schema; ... a catalogue with no unmatched; ... a tag named 'Area:x';
    #   ... an unknown tag field ('path'); ... an empty glob; ... a non-string glob; ... a brace glob ('plasma/*.{py,sh}')
    good = {"schema": 1, "about": "x", "unmatched": "medium", "owner_merges": "high",
            "tags": {"area:x": {"floor": "low", "paths": ["x/**"], "description": "d"}, "surface:y-2": {"floor": "high", "paths": []}}}
    try:
        tags.validate(json.loads(json.dumps(good)), "control")
    except tags.TagsError as e:
        check(False, "control: the toy refused a catalogue the real validate accepts: %s" % e)
    row = lambda **kw: {"floor": "low", "paths": ["x/**"], **kw}  # noqa: E731
    bad = [("a catalogue that is not an object", ["schema"]),
           ("an unknown top-level field ('owner_merge')", dict(good, owner_merge="high")),
           ("a bool schema", dict(good, schema=True)),
           ("a schema of 2", dict(good, schema=2)),
           ("a catalogue with no unmatched", {k: v for k, v in good.items() if k != "unmatched"}),
           ("an unmatched that is no severity", dict(good, unmatched="urgent")),
           ("an owner_merges that is no severity", dict(good, owner_merges="soon")),
           ("tags that are not an object", dict(good, tags=[])),
           ("a tag named 'Area:x'", dict(good, tags={"Area:x": row()})),
           ("a tag named 'area:'", dict(good, tags={"area:": row()})),
           ("a tag named 'docs'", dict(good, tags={"docs": row()})),
           ("a tag that is not an object", dict(good, tags={"area:x": "low"})),
           ("an unknown tag field ('path')", dict(good, tags={"area:x": row(path=["y"])})),
           ("a tag floor that is no severity", dict(good, tags={"area:x": row(floor="urgent")})),
           ("paths that are not a list", dict(good, tags={"area:x": row(paths="x/**")})),
           ("an empty glob", dict(good, tags={"area:x": row(paths=[""])})),
           ("a non-string glob", dict(good, tags={"area:x": row(paths=[1])})),
           ("a brace glob ('plasma/*.{py,sh}')", dict(good, tags={"area:x": row(paths=["plasma/*.{py,sh}"])}))]
    for what, doc in bad:
        try:
            tags.validate(doc, "case")
            check(False, "toy validate accepted %s" % what)
        except tags.TagsError:
            check(True, what)
    for m in FAILS:
        print("FAIL " + m)
    print("%d failure(s) in %d checks" % (len(FAILS), CHECKED[0]))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
