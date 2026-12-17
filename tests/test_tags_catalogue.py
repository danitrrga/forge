#!/usr/bin/env python3
"""forge's own tag catalogue, .github/tags.json: what the review gate and fwx read from the base branch to say what a PR owes.

- it loads through fwx.core.tags (the one reader, the gate imports it too) without error;
- the keystones carry the owner's classes: forge/lib.py critical (area:keystone), fwx's state.py and plan.py high
  (area:fwx-engine), forge/cli.py high (area:core);
- area:gate is critical and holds the gate's own files: the rules it imports from fwx (core/tags, record, globs, trusted), the
  check runners (bin/forge, forge/testgroup.py), .coderabbit.yaml and .github/**, and the two scripts checks.yml runs from the PR's own
  checkout (scripts/dev/dryrun_cmp.py, scripts/dev/newcomer.py: one edited to `return 0` would pass the job on one reviewer; PR 433 review);
- a path no tag names is medium, prose is low, the hooks critical, what steers the agents (CLAUDE.md, AGENTS.md, .claude/)
  at least medium (area:agent-config, as fwx's default has), the modules that load secret values (mcp, launch, memory) critical;
- everything the gate executes is area:gate: fwx's package __init__ files, a top-level module of plugins/fwx/lib (it would sit
  on the gate's import path) and fwx's default catalogue;
- every glob names at least one tracked file, so a renamed or missing folder cannot leave a tag that silently matches nothing
  (negative control: a planted glob naming no file must be reported).

The agent-config, gate-import and secrets rows were seen failing first against the catalogue without them:
  "FAIL CLAUDE.md steers the agents: want at least medium [area:agent-config], got low [area:docs]: CLAUDE.md is area:docs"
Seen failing first, the two scripts of checks.yml (PR 433 review) against the catalogue without them:
  "FAIL scripts/dev/dryrun_cmp.py: want critical, got medium" (and the same for scripts/dev/newcomer.py, and "want tag area:gate, got []")
Seen failing first, with section 3 of the design (proposal-tags-v2.md) copied as written:
  "FAIL forge/lib.py: want critical, got medium"
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "plugins", "fwx", "lib"))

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
             "plugins/fwx/lib/*": "no top-level file today: one there would sit on the gate's import path"}


def unmatched_globs(catalogue, tracked, globs, absent_ok=ABSENT_OK):
    """`<glob>: matches no tracked file` for each glob of the catalogue that names no path of `tracked`, but those of absent_ok."""
    out = []
    for name, t in sorted(catalogue["tags"].items()):
        for g in t["paths"]:
            if g not in absent_ok and not any(globs.matches(p, g, nocase=True) for p in tracked):
                out.append("%s (%s): matches no tracked file" % (g, name))
    return out


def main():
    from fwx.core import globs, tags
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

    want("forge/lib.py", "critical", "area:keystone")
    want("plugins/fwx/lib/fwx/state.py", "high", "area:fwx-engine")
    want("plugins/fwx/lib/fwx/plan.py", "high", "area:fwx-engine")
    want("forge/cli.py", "high", "area:core")
    want("forge/sync.py", "high", "area:core")
    for p in ("plugins/fwx/lib/fwx/core/tags.py", "plugins/fwx/lib/fwx/core/record.py", "plugins/fwx/lib/fwx/core/globs.py",
              "plugins/fwx/lib/fwx/core/trusted.py", "bin/forge", "forge/testgroup.py", ".coderabbit.yaml",
              ".github/scripts/review_gate.py", ".github/tags.json", "scripts/dev/dryrun_cmp.py", "scripts/dev/newcomer.py"):
        want(p, "critical", "area:gate")
    want("hooks/guard_tool_use.py", "critical", "area:hooks")
    want("forge/hooks.py", "critical", "area:hooks")
    want("forge/mcp.py", "critical", "area:secrets")
    want("plugins/fwx/agents/executor.md", "medium", "area:prompts")
    want("README.md", "low", "area:docs")
    for p in ("CLAUDE.md", "AGENTS.md", "CLAUDE.local.md", "AGENTS.local.md", ".claude/settings.json", "examples/x/CLAUDE.md"):
        got = tags.classify([p], catalogue)
        check(tags.rank(got["severity"]) >= tags.rank("medium") and "area:agent-config" in got["tags"],
              "%s steers the agents: want at least medium [area:agent-config], got %s" % (p, tags.line(got)))
    for p in ("plugins/fwx/lib/fwx/__init__.py", "plugins/fwx/lib/fwx/core/__init__.py", "plugins/fwx/lib/shlex.py",
              "plugins/fwx/data/tags.default.json", "forge/__init__.py"):
        want(p, "critical", "area:gate")
    want("forge/launch.py", "critical", "area:secrets")
    want("forge/memory.py", "critical", "area:secrets")
    check(catalogue["unmatched"] == "medium", "unmatched is %s, want medium" % catalogue["unmatched"])
    got = tags.classify(["forge/render.py"], catalogue)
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

    for m in FAILS:
        print("FAIL " + m)
    print("%d failure(s) in %d checks" % (len(FAILS), CHECKED[0]))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
