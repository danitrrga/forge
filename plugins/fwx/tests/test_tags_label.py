#!/usr/bin/env python3
"""`fwx tags label --pr N [--issue KEY] [--phase DIR]`: the parcel of base...HEAD as labels on its PR and its Linear issue, its
tags and one `sev:` label, a severity only ever raised.

The command runs in-process in a toy repository, with core.gh's api and pages replaced by a stateful fake of one PR's labels and
fwx.linear's Client by a recorder (the client's own severity rule is test_linear.py's); no fake tool on PATH, no network.

Seen red before the verb existed:
  FAIL: an unlabelled PR: exit 0: got 2, want 0
Seen red on a version that sets the computed severity (mutant on a copy: the PR's own sev: label not read):
  FAIL: a PR a person labelled sev:critical keeps it: got ['area:app', 'sev:medium'], want ['area:app', 'sev:critical']
"""
import io
import json
import os
import sys
import urllib.parse
from contextlib import redirect_stderr, redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, os.path.join(helpers.ROOT, "lib"))
from fwx import linear  # noqa: E402
from fwx.commands import tags as cmd  # noqa: E402
from fwx.core import gh  # noqa: E402

s = helpers.Suite()
CAT = {"schema": 1, "unmatched": "medium",
       "tags": {"area:app": {"floor": "medium", "paths": ["app/**"]}, "area:docs": {"floor": "low", "paths": ["**/*.md"]}}}
BASE = "repos/{owner}/{repo}/issues/7/labels"


class PR:
    """The labels of PR 7: `pages` lists them, POST adds, DELETE of one removes it; every call is recorded."""

    def __init__(self, names=(), fail_post=False, armed=False):
        self.names, self.calls, self.fail_post, self.armed = list(names), [], fail_post, armed

    def pages(self, path, key=None, cwd=None):
        self.calls.append(("pages", path))
        return [{"name": n} for n in self.names]

    def api(self, path, method="GET", body=None, cwd=None):
        self.calls.append((method, path, body))
        if method == "GET" and path == "repos/{owner}/{repo}/pulls/7":
            return {"node_id": "PR_node7", "auto_merge": {"merge_method": "merge"} if self.armed else None}
        if path == "graphql" and "disablePullRequestAutoMerge" in body["query"]:
            self.armed = False
        elif method == "POST" and path == BASE:
            if self.fail_post:
                raise gh.GhError("gh api %s failed (1): HTTP 502" % path)
            # GitHub's label names ignore case: a label already there in another case is not added again
            self.names += [n for n in body["labels"] if n.lower() not in [x.lower() for x in self.names]]
        elif method == "DELETE" and path.startswith(BASE + "/"):
            gone = urllib.parse.unquote(path[len(BASE) + 1:])
            self.names = [n for n in self.names if n.lower() != gone.lower()]
        return {}

    def writes(self):
        return [c[:2] for c in self.calls if c[0] not in ("pages", "GET")]

    def disarms(self):
        return [i for i, c in enumerate(self.calls) if c[1] == "graphql" and "disablePullRequestAutoMerge" in c[2]["query"]]


class Linear:
    calls = []

    def __init__(self, key, project, cfg=None, tags=(), **kw):
        self.tags = set(tags)

    def label(self, ident, add, remove):
        Linear.calls.append((ident, list(add), list(remove), self.tags))
        return {"added": list(add), "removed": [], "kept": []}


def make_repo(origin="https://github.com/example/toy.git", fwx_json=None, cat=CAT):
    files = {"README.md": "toy\n", ".github/tags.json": json.dumps(cat)}
    if fwx_json:
        files[".claude/fwx.json"] = json.dumps(fwx_json) + "\n"
    repo = helpers.toy_repo(files)
    if origin:
        helpers.git(repo, "remote", "add", "origin", origin)
    helpers.git(repo, "checkout", "-q", "-b", "work")
    helpers.write(repo, "app/x.py", "x = 1\n")
    helpers.git(repo, "add", "-A")
    helpers.git(repo, "commit", "-qm", "app")
    return repo


def run(repo, *argv, key=None):
    out, err = io.StringIO(), io.StringIO()
    old, old_key = os.getcwd(), os.environ.pop("LINEAR_API_KEY", None)
    if key:
        os.environ["LINEAR_API_KEY"] = key
    os.chdir(repo)
    try:
        with redirect_stdout(out), redirect_stderr(err):
            code = cmd.main(["label"] + list(argv))
    finally:
        os.chdir(old)
        os.environ.pop("LINEAR_API_KEY", None)
        if old_key is not None:
            os.environ["LINEAR_API_KEY"] = old_key
    return code, out.getvalue(), err.getvalue()


def use(pr):
    gh.pages, gh.api = pr.pages, pr.api


linear.Client = Linear
repo = make_repo()

pr = PR()
use(pr)
code, out, err = run(repo, "--pr", "7", "--base", "master")
s.eq("an unlabelled PR: exit 0", code, 0)
s.eq("an unlabelled PR gets the parcel's tags and its severity", sorted(pr.names), ["area:app", "sev:medium"])
s.ok("the parcel line is printed", "medium [area:app]" in out, out)
s.ok("Linear without --issue is SKIP", "linear: SKIP (no --issue)" in out, out)
pr.calls.clear()
code, out, err = run(repo, "--pr", "7", "--base", "master")
s.eq("a second run writes nothing", (code, pr.writes()), (0, []))

pr = PR(["sev:low", "wontfix"])
use(pr)
code, out, err = run(repo, "--pr", "7", "--base", "master")
s.eq("a lower sev: label is replaced by the computed one", (code, sorted(pr.names)), (0, ["area:app", "sev:medium", "wontfix"]))
s.ok("the replaced label is said", "removed sev:low" in out, out)

for person in ("sev:critical", "sev:medium"):
    pr = PR([person])
    use(pr)
    code, out, err = run(repo, "--pr", "7", "--base", "master")
    s.eq("a PR a person labelled %s keeps it" % person, sorted(pr.names), ["area:app", person])
    s.ok("%s: no label of the PR is removed" % person, not [c for c in pr.writes() if c[0] == "DELETE"], str(pr.writes()))

pr = PR()
use(pr)
for bad in ("x7", "0", "007x", "٧", "²"):  # ٧ an Arabic-Indic seven, ² a superscript two: str.isdigit says yes
    pr.calls.clear()
    code, out, err = run(repo, "--pr", bad, "--base", "master")
    s.eq("--pr %r must be a positive number: exit 2, nothing written" % bad, (code, pr.writes()), (2, []))

# council of PR 367: the higher label goes on before the lower one comes off, so a failed POST never leaves the PR without a
# severity, and a PR ends with one severity, whatever the case of its labels
pr = PR(["sev:low"], fail_post=True)
use(pr)
code, out, err = run(repo, "--pr", "7", "--base", "master")
s.eq("a POST that fails: exit 2 and the PR keeps its severity", (code, pr.names), (2, ["sev:low"]))
pr = PR(["sev:low"])
use(pr)
run(repo, "--pr", "7", "--base", "master")
s.eq("the higher severity is added before the lower one is removed", [c[0] for c in pr.writes()], ["POST", "DELETE"])
pr = PR(["sev:low", "sev:high"])
use(pr)
code, out, err = run(repo, "--pr", "7", "--base", "master")
s.eq("two severities on the PR: the higher stays, the lower goes", (code, sorted(pr.names)), (0, ["area:app", "sev:high"]))
for case in ("SEV:CRITICAL", "Sev:Low"):
    pr = PR([case])
    use(pr)
    code, out, err = run(repo, "--pr", "7", "--base", "master")
    want = sorted(["area:app", case] if case == "SEV:CRITICAL" else ["area:app", "sev:medium"])
    s.eq("a PR labelled %s ends with one severity" % case, (code, sorted(pr.names)), (0, want))


def not_armed(path, key=None, cwd=None):
    raise gh.GhNotArmed("gh is not installed or not on PATH")


gh.pages = not_armed
code, out, err = run(repo, "--pr", "7", "--base", "master")
s.eq("without gh: github NOT RUN, NOT ARMED, exit 0", (code, "github: NOT RUN, NOT ARMED" in out), (0, True))
pr = PR()
use(pr)
other = make_repo("https://example.org/toy.git")
code, out, err = run(other, "--pr", "7", "--base", "master")
s.eq("an origin that is not GitHub: SKIP, nothing asked", (code, "github: SKIP (origin is not GitHub)" in out, pr.calls),
     (0, True, []))

# Linear: the issue gets the parcel's tags and its severity through the client, which keeps a higher one
lin = make_repo("https://example.org/toy.git", {"schema": 1, "project": {"linear_project": "toy-project"}})
code, out, err = run(lin, "--pr", "7", "--issue", "TOY-3", "--base", "master", key="key-123")
s.eq("linear: one label call, the tags and the severity, nothing removed", (code, [c[:3] for c in Linear.calls]),
     (0, [("TOY-3", ["area:app", "sev:medium"], [])]))
s.ok("linear: the client may add the catalogue's tags and fwx's own", Linear.calls and {"area:app", "area:docs", "area:gate",
     "surface:ui"} <= Linear.calls[-1][3], str(Linear.calls[-1:]))
del Linear.calls[:]
code, out, err = run(lin, "--pr", "7", "--issue", "TOY-3", "--base", "master", key=None)
s.eq("linear with no key: NOT RUN, NOT ARMED, exit 0, no call", (code, "linear: NOT RUN, NOT ARMED" in out, Linear.calls), (0, True, []))

# an armed PR that the label raises to or above the catalogue's owner_merges is disarmed first (DTC-180): the owner merges it now.
# Red on _github_label before the disarm: FAIL armed PR raised to critical: no disablePullRequestAutoMerge in the gh calls [...]
crit = make_repo(cat=dict(CAT, tags=dict(CAT["tags"], **{"area:app": {"floor": "critical", "paths": ["app/**"]}})))
early = make_repo(cat=dict(CAT, owner_merges="medium"))  # the default threshold is critical; medium makes app/** reach it
for label, where, armed, want in (("armed PR raised to critical", crit, True, 1), ("armed PR raised to owner_merges medium", early, True, 1),
                                  ("unarmed PR raised to critical", crit, False, 0), ("armed PR kept below owner_merges", repo, True, 0)):
    pr = PR(armed=armed)
    use(pr)
    code, out, err = run(where, "--pr", "7", "--base", "master")
    post = [i for i, c in enumerate(pr.calls) if c[0] == "POST" and c[1] == BASE]
    s.eq("%s: exit and the labels" % label, (code, len(post)), (0, 1))
    s.eq("%s: disablePullRequestAutoMerge calls" % label, len(pr.disarms()), want)
    if want:
        first = (pr.disarms() or [None])[0]
        s.ok("%s: the disarm comes before the labels are posted" % label, first is not None and first < post[0],
             "no disablePullRequestAutoMerge in the gh calls %s" % pr.calls)
        s.eq("%s: the PR ends disarmed" % label, pr.armed, False)
        s.eq("%s: the mutation names the PR's node" % label, pr.calls[first][2]["variables"] if first is not None else None, {"id": "PR_node7"})
pr = PR(armed=True, fail_post=True)
use(pr)
code, out, err = run(crit, "--pr", "7", "--base", "master")
s.eq("a label POST that fails after the disarm: exit 2, the PR stays disarmed (never armed at a severity the owner merges)",
     (code, pr.armed), (2, False))

s.done()
