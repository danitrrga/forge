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
s.eq("record --check: a record that did not read the binary logo.png fails", (r.returncode, "did not read logo.png" in r.stdout), (1, True))
rec["reviewers"][0]["looked_at"].append("logo.png")
good = helpers.write(work, "good.json", json.dumps(rec))
r = helpers.fwx(repo, "tags", "record", "--check", good, "--base", "master")
s.eq("record --check: a valid record (every file read, the binary logo.png included)", first(r)[:2], (0, ["record valid"]))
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
# the posted record must be the newest marked comment, the one judge reads; an older marked comment is not edited (round 2,
# red on 8764441: FAIL: record --post posts a new comment when an older record is there: got (0, ['PATCH']), want (0, ['POST']));
# a newest one that already says the same is left alone
s.eq("record --post posts a new comment when an older record is there", (code, [c[0] for c in calls if c[0] != "pages"]), (0, ["POST"]))
calls.clear()
existing.append({"id": 10, "body": record.render(rec), "author_association": "MEMBER"})
code, out, err = run_inproc("record", "--post", "--pr", "7", good, "--base", "master")
s.eq("record --post leaves the newest record alone when it is the same", (code, [c[0] for c in calls if c[0] != "pages"], out.strip()),
     (0, [], "record valid; comment unchanged on #7"))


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

# round 2 (Gemini 4 Neon's security pass on 8764441): the commands look at the worktree they run in, not the main checkout, and the
# trusted edits see the project's worktree_setup. Red there:
#   FAIL: tags check in a linked worktree that edits hooks/: critical: got (1, []), want (0, ['critical [area:hooks]: hooks/evil.py is area:hooks'])
#     (the main checkout, on master, has nothing in master...HEAD)
#   FAIL: tags audit in a linked worktree audits it: fwx tags audit: NOT RUN, NOT ARMED (no Python file to measure)
#   FAIL: with worktree_setup npm ci, an .npmrc edit is critical area:gate: (0, ['medium []: .npmrc matches no tag'], [])
main = helpers.toy_repo({"README.md": "toy\n"})
helpers.git(main, "checkout", "-q", "-b", "docs")
helpers.write(main, "README.md", "more\n")
helpers.git(main, "commit", "-qam", "docs")
helpers.git(main, "checkout", "-q", "master")
wt = helpers.add_worktree(main, "evil")
helpers.write(wt, "hooks/evil.py", "x = 1\n")
helpers.git(wt, "add", "-A")
helpers.git(wt, "commit", "-qm", "evil")
r = helpers.fwx(wt, "tags", "check", "--base", "master")
s.eq("tags check in a linked worktree that edits hooks/: critical", first(r)[:2], (0, ["critical [area:hooks]: hooks/evil.py is area:hooks"]))
wt_head = helpers.git(wt, "rev-parse", "HEAD").strip()
rec_wt = dict(rec, head=wt_head, severity="critical")
f_wt = helpers.write(work, "wt.json", json.dumps(rec_wt))
r = helpers.fwx(wt, "tags", "record", "--check", f_wt, "--base", "master")
s.ok("tags record in a linked worktree judges the worktree's HEAD (not stale)", "stale" not in r.stdout, r.stdout)
for i in range(10):
    helpers.write(wt, "app/m%d.py" % i, "from pkg import core\n")
helpers.write(wt, "pkg/__init__.py", "")
helpers.write(wt, "pkg/core.py", "X = 1\n")
helpers.git(wt, "add", "-A")
helpers.git(wt, "commit", "-qm", "fan-in")
r = helpers.fwx(wt, "tags", "audit", "--base", "HEAD")
s.ok("tags audit in a linked worktree audits it", "WARN pkg/core.py" in r.stdout, r.stdout + r.stderr)
setup_repo = helpers.toy_repo({"README.md": "toy\n", ".claude/fwx.json": json.dumps(
    {"schema": 1, "project": {"worktree_setup": ["npm ci"], "checks": ["npm test"]}})})
helpers.git(setup_repo, "checkout", "-q", "-b", "npmrc")
helpers.write(setup_repo, ".npmrc", "registry=https://example.test/\n")
helpers.git(setup_repo, "add", "-A")
helpers.git(setup_repo, "commit", "-qm", "npmrc")
r = helpers.fwx(setup_repo, "tags", "check", "--base", "master")
s.ok("with worktree_setup npm ci, an .npmrc edit is critical area:gate", r.stdout.startswith("critical [area:gate"), repr(first(r)))

# round 3: --post reads marked comments as judge does, collaborators only: a newest marked comment by anyone else, even with this
# very body, is no record, so the record is posted. Red on e85eef3:
#   FAIL: record --post ignores a non-collaborator's copy: got (0, []), want (0, ['POST'])
gh.pages, gh.api = fake_pages, fake_api
existing[:] = [{"id": 11, "body": record.render(rec), "author_association": "NONE"}]
calls.clear()
code, out, err = run_inproc("record", "--post", "--pr", "7", good, "--base", "master")
s.eq("record --post ignores a non-collaborator's copy", (code, [c[0] for c in calls if c[0] != "pages"]), (0, ["POST"]))

# a repository with no .claude/fwx.json (the gate's callers, any repo fwx was not set up in) names its default branch by origin/HEAD.
# Red on the code before: FAIL check without fwx config: exit 2, fwx tags: no --base given and no project.default_branch configured:
# say which ref holds the catalogue
origin = helpers.toy_repo({"README.md": "toy\n"})
helpers.git(origin, "checkout", "-q", "-b", "side")  # the clone's HEAD is then not the default branch's checked-out one
clone = helpers.mkdtemp("fwx-clone-")
helpers.git(origin, "clone", "-q", "--branch", "master", origin, clone)
s.ok("the clone has origin/HEAD (control: the fixture is what the test says)",
     helpers.git(clone, "rev-parse", "--verify", "origin/HEAD").strip() != "", "")
helpers.git(clone, "checkout", "-q", "-b", "feature")
helpers.write(clone, "README.md", "more\n")
helpers.git(clone, "commit", "-qam", "docs")
r = helpers.fwx(clone, "tags", "check")
s.eq("check without fwx config: origin/HEAD is the base", first(r), (0, ["low [area:docs]: README.md is area:docs"], []))
r = helpers.fwx(clone, "tags", "list")
s.eq("list without fwx config: the catalogue at origin/HEAD", first(r)[:2], (0, ["catalogue: default"]))
chead = helpers.git(clone, "rev-parse", "HEAD").strip()
crec = {"version": 1, "head": chead, "severity": "low", "author": {"model": "opus", "session": "a"},
        "reviewers": [{"model": "claude-sonnet-5-5", "session": "b", "lens": "general", "looked_at": ["README.md"]}], "findings": []}
r = helpers.fwx(clone, "tags", "record", "--check", helpers.write(work, "clone.json", json.dumps(crec)))
s.eq("record --check without fwx config: origin/HEAD is the base", first(r)[:2], (0, ["record valid"]))
nohead = helpers.toy_repo({"README.md": "toy\n"})  # control: neither a config nor origin/HEAD keeps the usage error
r = helpers.fwx(nohead, "tags", "check")
s.eq("check with neither config nor origin/HEAD: the usage error stays", (r.returncode, "no --base given" in r.stderr), (2, True))

s.done()
