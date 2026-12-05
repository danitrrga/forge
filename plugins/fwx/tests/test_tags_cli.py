#!/usr/bin/env python3
"""`fwx tags list|check|record`: the catalogue in force, the parcel of base...HEAD, and a review record checked and posted, in a toy
standalone fwx repository with no forge and no .claude/fwx.json.

`list` and `check` run through the real bin/fwx; `record --post` runs the handler in-process with core.gh's api and pages replaced
by fakes (no fake tool on PATH).

Seen red before the rows existed (bin/fwx had no `tags` object):
  FAIL: tags list: exit 0 and the source line: got (2, '', 'fwx: unknown command: tags')
"""
import io
import json
import os
import sys
from contextlib import redirect_stderr, redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, os.path.join(helpers.ROOT, "lib"))
s = helpers.Suite()

CAT = {"schema": 1, "unmatched": "medium",
       "tags": {"area:docs": {"floor": "low", "paths": ["**/*.md"]}, "area:hooks": {"floor": "critical", "paths": ["hooks/**"]},
                "area:core": {"floor": "high", "paths": ["lib/**"]}}}


def first(r):
    return (r.returncode, r.stdout.strip().splitlines()[:1], r.stderr.strip().splitlines()[:1])


repo = helpers.toy_repo({"README.md": "toy\n", "lib/a.py": "a = 1\n"})
r = helpers.fwx(repo, "tags", "list", "--base", "master")
s.eq("tags list: exit 0 and the source line", first(r)[:2], (0, ["catalogue: default"]))
s.ok("tags list names the default's tags with their floors", "area:hooks" in r.stdout and "critical" in r.stdout, r.stdout)
helpers.git(repo, "checkout", "-q", "-b", "work")
helpers.write(repo, ".github/tags.json", json.dumps(CAT))
helpers.git(repo, "add", "-A")
helpers.git(repo, "commit", "-qm", "catalogue")
r = helpers.fwx(repo, "tags", "list", "--base", "work")
s.eq("tags list --base work reads the ref's catalogue", first(r)[:2], (0, ["catalogue: work:.github/tags.json"]))
r = helpers.fwx(repo, "tags", "list")
s.eq("tags list with no --base and no default_branch: exit 2 naming --base", (r.returncode, "--base" in r.stderr), (2, True))

# check: the parcel of base...HEAD; the base's catalogue (none: the default) decides
helpers.git(repo, "checkout", "-q", "-b", "change", "master")
helpers.write(repo, "README.md", "more\n")
helpers.git(repo, "commit", "-qam", "docs")
r = helpers.fwx(repo, "tags", "check", "--base", "master")
s.eq("tags check: a docs change is low by the default", first(r), (0, ["low [area:docs]: README.md is area:docs"], []))
r = helpers.fwx(repo, "tags", "check", "--base", "master", "--labels", "sev:high,wontfix")
s.eq("tags check --labels: a sev: label raises", first(r)[:2], (0, ["high [area:docs]: labelled sev:high"]))
helpers.write(repo, ".claude/settings.json", "{}\n")
helpers.git(repo, "add", "-A")
helpers.git(repo, "commit", "-qm", "hooks")
r = helpers.fwx(repo, "tags", "check", "--base", "master", "--json")
got = json.loads(r.stdout) if r.returncode == 0 else r.stderr
s.eq("tags check --json: severity, tags, source", (got.get("severity"), got.get("tags"), got.get("source")) if isinstance(got, dict) else got,
     ("critical", ["area:agent-config", "area:docs", "area:hooks"], "default"))
phase = helpers.mkdtemp("fwx-phase-")
helpers.write(phase, "12.1-x/plan.md", "---\n" + json.dumps({"tasks": [{"id": "T1", "ui": True}]}) + "\n---\n")
helpers.git(repo, "reset", "-q", "--hard", "HEAD~1")
r = helpers.fwx(repo, "tags", "check", "--base", "master", "--phase", phase)
s.eq("tags check --phase: a ui task adds surface:ui", first(r)[:2], (0, ["medium [area:docs, surface:ui]: a ui task"]))
r = helpers.fwx(repo, "tags", "check", "--base", "HEAD")
s.eq("tags check with nothing changed: exit 1, never low", (r.returncode, "no changed path" in r.stderr), (1, True))
# a malformed catalogue at the base: exit 1 naming the field, never the default
helpers.git(repo, "checkout", "-q", "master")
helpers.write(repo, ".github/tags.json", json.dumps(dict(CAT, unmatched="urgent")))
helpers.git(repo, "add", "-A")
helpers.git(repo, "commit", "-qm", "broken catalogue")
helpers.git(repo, "checkout", "-q", "change")
r = helpers.fwx(repo, "tags", "check", "--base", "master")
s.eq("tags check over a malformed catalogue: exit 1 naming the field", (r.returncode, "master:.github/tags.json: unmatched" in r.stderr),
     (1, True))
helpers.git(repo, "checkout", "-q", "master")
helpers.git(repo, "reset", "-q", "--hard", "HEAD~1")
helpers.git(repo, "checkout", "-q", "change")

# record --check: the parcel of base...head and the rules of core.record
from fwx.core import record  # noqa: E402

head = helpers.git(repo, "rev-parse", "HEAD").strip()
helpers.write(repo, "logo.png", "\0\1\2binary")
helpers.git(repo, "add", "-A")
helpers.git(repo, "commit", "-qm", "logo")
head = helpers.git(repo, "rev-parse", "HEAD").strip()
rec = {"version": 1, "head": head, "severity": "low", "author": {"model": "opus", "session": "a"},
       "reviewers": [{"model": "claude-sonnet-5-5", "session": "b", "lens": "general", "looked_at": ["README.md"]}], "findings": []}
work = helpers.mkdtemp("fwx-rec-")
good = helpers.write(work, "good.json", json.dumps(rec))
r = helpers.fwx(repo, "tags", "record", "--check", good, "--base", "master")
s.eq("record --check: a valid record (the binary logo.png is not owed)", first(r)[:2], (0, ["record valid"]))
stale = helpers.write(work, "stale.json", json.dumps(dict(rec, head="f" * 40)))
r = helpers.fwx(repo, "tags", "record", "--check", stale, "--base", "master")
s.eq("record --check: a stale record prints its first problem, exit 1", (r.returncode, r.stdout.startswith("stale")), (1, True))
r = helpers.fwx(repo, "tags", "record", "--check", good, "--base", "master", "--labels", "sev:medium")
s.eq("record --check: a low record for a parcel raised to medium fails", (r.returncode, "the record says low" in r.stdout), (1, True))

# record --post: through core.gh, replaced in-process
from fwx.commands import tags as cmd  # noqa: E402
from fwx.core import gh  # noqa: E402

calls = []
existing = []


def fake_pages(path, key=None, cwd=None):
    calls.append(("pages", path))
    return list(existing)


def fake_api(path, method="GET", body=None, cwd=None):
    calls.append((method, path, body))
    return {}


gh.pages, gh.api = fake_pages, fake_api


def run_inproc(*argv):
    out, err = io.StringIO(), io.StringIO()
    old = os.getcwd()
    os.chdir(repo)
    try:
        with redirect_stdout(out), redirect_stderr(err):
            code = cmd.main(list(argv))
    finally:
        os.chdir(old)
    return code, out.getvalue(), err.getvalue()


code, out, err = run_inproc("record", "--post", "--pr", "7", good, "--base", "master")
posted = [c for c in calls if c[0] == "POST"]
s.eq("record --post: one comment created on the PR", (code, len(posted), posted[0][1] if posted else None),
     (0, 1, "repos/{owner}/{repo}/issues/7/comments"))
s.ok("record --post: the body is render(record)", posted and posted[0][2] == {"body": record.render(rec)}, repr(posted[:1]))
calls.clear()
code, out, err = run_inproc("record", "--post", "--pr", "7", stale, "--base", "master")
s.eq("record --post refuses an invalid record and posts nothing", (code, [c for c in calls if c[0] != "pages"]), (1, []))
calls.clear()
existing.append({"id": 9, "body": record.MARKER + "\nold"})
code, out, err = run_inproc("record", "--post", "--pr", "7", good, "--base", "master")
s.eq("record --post edits the marked comment in place", (code, [c[0] for c in calls if c[0] != "pages"]), (0, ["PATCH"]))


def not_armed(path, key=None, cwd=None):
    raise gh.GhNotArmed("gh is not installed or not on PATH")


gh.pages = not_armed
code, out, err = run_inproc("record", "--post", "--pr", "7", good, "--base", "master")
s.eq("record --post without gh: NOT RUN, NOT ARMED, exit 2", (code, "NOT RUN, NOT ARMED" in err), (2, True))

# fix round: --head is resolved before it is compared, so a short sha or a ref names the same head. Red on 13b669e:
#   FAIL: record --check --head <short sha>: record valid: got (1, ['stale: the record is for 85ee4b8, the head is 85ee4b8']), want (0, ['record valid'])
#   FAIL: record --check --head <no commit>: exit 2 naming it: got (1, True), want (2, True)
short = head[:9]
r = helpers.fwx(repo, "tags", "record", "--check", good, "--base", "master", "--head", short)
s.eq("record --check --head <short sha>: record valid", first(r)[:2], (0, ["record valid"]))
r = helpers.fwx(repo, "tags", "record", "--check", good, "--base", "master", "--head", "nosuch-ref")
s.eq("record --check --head <no commit>: exit 2 naming it", (r.returncode, "nosuch-ref" in r.stderr), (2, True))

s.done()
