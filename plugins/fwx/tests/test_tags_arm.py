#!/usr/bin/env python3
"""`fwx tags arm --pr N`: arm GitHub's auto-merge on a PR as the owner, only when four rules hold, through the real bin/fwx and a fake
`gh` on PATH.

The fake answers each REST path from a scenario file (the PR, the repository, the rules of the default branch, the PR's files, the
head's statuses), logs every call (argv and stdin) and, like the real gh, answers an unknown path with HTTP 404 and exits 4 with its
"To get started" message when the scenario says it has no login. `gh pr merge` is checked against the real `gh pr merge --help` of gh
2.106.0 (`--merge`, `--match-head-commit SHA`, `--admin`): the fake refuses any other flag. The real gh ran once by hand against a
merged PR of this repository (SKIP: the PR is closed, no mutation); the mutations were not run against a real PR.

Rules (design §3): 1 gh present and logged in (else exit 77, NOT RUN, NOT ARMED); 2 the PR is open, not a draft, based on the
default branch, `allow_auto_merge` on, and the rules of the default branch require `Review gate` (else SKIP); 3 the severity of the
PR's files and labels is below the catalogue's `owner_merges` and no `review` label (else `not armed: owner merges`); 4 `Review gate`
on the head, when there is one, names that severity (a head with no status yet is armed). Armed: GraphQL
`enablePullRequestAutoMerge`, MERGE; GitHub's "clean status" answer: `gh pr merge N --merge --match-head-commit <sha>`, only when
`Review gate` is success at that sha naming that severity. Never `--admin`.

Seen red before the verb existed (today's bin/fwx):
  FAIL no gh: exit 77: got 2, want 77     (stderr: fwx tags: unknown verb or argument)
Seen red on a first version without rule 3:
  FAIL critical PR: gh was asked [graphql enablePullRequestAutoMerge ...], want no mutation and not armed: owner merges
Seen red on a first version that read rule 4 as requiring a status:
  FAIL head with no Review gate yet: not armed, want armed
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, os.path.join(helpers.ROOT, "lib"))
s = helpers.Suite()

CAT = {"schema": 1, "unmatched": "medium",
       "tags": {"area:docs": {"floor": "low", "paths": ["**/*.md"]}, "area:app": {"floor": "medium", "paths": ["app/**"]},
                "area:core": {"floor": "high", "paths": ["core/**"]}, "area:hooks": {"floor": "critical", "paths": ["hooks/**"]}}}
FAKE = r'''
import base64, json, os, sys
a = sys.argv[1:]
sc = json.load(open(os.environ["FAKE_GH"]))
body = sys.stdin.read() if "--input" in a else ""
open(sc["log"], "a").write(json.dumps({"argv": a, "body": body}) + "\n")
def out(x):
    print(json.dumps(x)); sys.exit(0)
def fail(msg, code=1):
    sys.stderr.write(msg + "\n"); sys.exit(code)
if sc.get("no_login"):
    fail("To get started with GitHub CLI, please run:  gh auth login", 4)
if a[:2] == ["pr", "merge"]:
    allowed = {"--merge", "--match-head-commit", "--admin", "--auto", "--squash", "--rebase", "--delete-branch"}
    bad = [x for x in a[3:] if x.startswith("-") and x not in allowed]
    if bad or not a[2].isdigit():
        fail("unknown flag or number: %s" % " ".join(a))
    out(sc.get("merge_out", {})) if sc.get("merge_ok", True) else fail("merge refused")
if a[0] != "api":
    fail("unknown command %s" % a[0])
path = [x for x in a[1:] if not x.startswith("-") and x not in ("GET", "POST", "PATCH", "DELETE", "-")][0]
route = path.split("?")[0]
if route == "graphql":
    q = json.loads(body)["query"]
    if "enablePullRequestAutoMerge" in q:
        if sc.get("enable") == "clean":
            fail("gh: Pull request Pull request is in clean status")
        if sc.get("enable") == "broken":
            fail("HTTP 502: Bad Gateway")
    out({"data": {}})
if sc.get("contents_err") and route.endswith("/contents/.github/tags.json"):
    fail(sc["contents_err"])
table = {"repos/{owner}/{repo}/pulls/7": sc["pull"], "repos/{owner}/{repo}": sc["repo"],
         "repos/{owner}/{repo}/pulls/7/files": sc["files"],
         "repos/{owner}/{repo}/rules/branches/%s" % sc["repo"]["default_branch"]: sc["rules"],
         "repos/{owner}/{repo}/contents/.github/tags.json": {"content": base64.b64encode(sc["contents"].encode()).decode()} if sc.get("contents") else None,
         "repos/{owner}/{repo}/commits/%s/status" % sc["pull"]["head"]["sha"]: {"statuses": sc["statuses"]}}
if table.get(route) is not None:
    out(table[route])
fail("gh: Not Found (HTTP 404): %s" % route)
'''
GATE = {"type": "required_status_checks", "parameters": {"required_status_checks": [{"context": "All checks"}, {"context": "Review gate"}]}}


def world(owner_merges=None):
    cat = dict(CAT, **({"owner_merges": owner_merges} if owner_merges else {}))
    repo = helpers.toy_repo({"README.md": "toy\n", ".github/tags.json": json.dumps(cat)})
    helpers.git(repo, "remote", "add", "origin", "https://github" + ".com/example/toy.git")
    helpers.git(repo, "checkout", "-q", "-b", "work")
    helpers.write(repo, "README.md", "more\n")
    helpers.git(repo, "commit", "-qam", "docs")
    return repo


HEAD = "a" * 40
d = helpers.mkdtemp("fwx-gh-")
GBIN = os.path.join(d, "bin")
helpers.stub(GBIN, "gh", FAKE)
CALLS = os.path.join(d, "calls.log")
NOGH = helpers.mkdtemp("fwx-nogh-")


def scenario(**kw):
    sc = {"log": CALLS, "pull": {"number": 7, "node_id": "PR_node7", "state": "open", "draft": False, "base": {"ref": "master"},
                                  "head": {"sha": HEAD}, "labels": []},
          "repo": {"default_branch": "master", "allow_auto_merge": True}, "rules": [GATE],
          "files": [{"filename": "README.md"}], "statuses": [], "enable": "ok"}
    for k, v in kw.items():
        if k == "labels":
            sc["pull"]["labels"] = [{"name": n} for n in v]
        elif k in sc["pull"]:
            sc["pull"][k] = v
        else:
            sc[k] = v
    return sc


def arm(repo, sc, *argv, path=None):
    """(exit, stdout, stderr, the gh calls as [(argv, body)]) of `fwx tags arm --pr 7 --base master` in `repo`."""
    if os.path.exists(CALLS):
        os.remove(CALLS)
    if "contents" not in sc:  # the catalogue the default branch holds: the repository's own, unless a case says otherwise
        sc = dict(sc, contents=helpers.git(repo, "show", "master:.github/tags.json"))
    p = helpers.write(d, "scenario.json", json.dumps(sc))
    env = {"FAKE_GH": p, "PATH": path or (GBIN + os.pathsep + os.environ["PATH"])}
    r = helpers.fwx(repo, "tags", "arm", *(argv or ("--pr", "7", "--base", "master")), env=env)
    calls = [json.loads(x) for x in open(CALLS).read().splitlines()] if os.path.exists(CALLS) else []
    return r.returncode, r.stdout, r.stderr, [(c["argv"], c["body"]) for c in calls]


def mutations(calls):
    out = []
    for argv, body in calls:
        if argv[:2] == ["pr", "merge"]:
            out.append("pr merge " + " ".join(argv[2:]))
        elif "graphql" in argv:
            out.append("graphql " + re.search(r"(?:enable|disable)PullRequestAutoMerge", json.loads(body)["query"]).group(0))
    return out


ALL = []  # every call of every case: no case may use --admin
plain = world()
high = world("high")


def case(label, repo, sc, want_code, want_text, want_mut, **kw):
    code, out, err, calls = arm(repo, sc, **kw)
    ALL.extend(calls)
    s.eq("%s: exit" % label, code, want_code)
    s.ok("%s: says %r" % (label, want_text), want_text in out + err, out + err)
    s.eq("%s: gh was asked to change" % label, mutations(calls), want_mut)
    return code, out, err, calls


# rule 1: no gh, no login
code, out, err, calls = arm(plain, scenario(), path=helpers.git_tools(NOGH))
s.eq("no gh: exit 77", code, 77)
s.ok("no gh: NOT RUN, NOT ARMED", "NOT RUN, NOT ARMED" in out + err, out + err)
case("no login", plain, scenario(no_login=True), 77, "NOT RUN, NOT ARMED", [])

# rule 2: SKIP, never a mutation
for label, kw in (("a draft", {"draft": True}), ("a closed PR", {"state": "closed"}), ("a base other than the default branch", {"base": {"ref": "release"}}),
                  ("allow_auto_merge off", {"repo": {"default_branch": "master", "allow_auto_merge": False}}),
                  ("rules without Review gate", {"rules": [{"type": "required_status_checks", "parameters": {"required_status_checks": [{"context": "All checks"}]}}]}),
                  ("no rule at all", {"rules": []})):
    case(label, plain, scenario(**kw), 1, "SKIP", [])

# rule 3: the owner merges
case("critical PR", plain, scenario(files=[{"filename": "hooks/x.py"}]), 1, "not armed: owner merges", [])
case("a PR at owner_merges (high)", high, scenario(files=[{"filename": "core/x.py"}]), 1, "not armed: owner merges", [])
case("a critical PR whose labels say it (sev:critical on a docs change)", plain, scenario(labels=["sev:critical"]), 1, "not armed: owner merges", [])
case("a PR labelled review", plain, scenario(labels=["review"]), 1, "not armed: owner merges", [])
case("a PR labelled Review (GitHub's case)", plain, scenario(labels=["Review"]), 1, "not armed: owner merges", [])
case("a rename out of a critical path", plain, scenario(files=[{"filename": "app/y.py", "previous_filename": "hooks/y.py"}]), 1,
     "not armed: owner merges", [])

# rules 3 and 4 hold: armed with one GraphQL enablePullRequestAutoMerge, MERGE, at the head
code, out, err, calls = case("a docs PR, no status yet", plain, scenario(), 0, "armed", ["graphql enablePullRequestAutoMerge"])
q = json.loads(calls[-1][1]) if calls and calls[-1][1] else {}
s.ok("the mutation merges with MERGE at this head", "MERGE" in q.get("query", "") and HEAD in json.dumps(q.get("variables")), str(q)[:300])
case("a medium PR under owner_merges high", high, scenario(files=[{"filename": "app/x.py"}]), 0, "armed", ["graphql enablePullRequestAutoMerge"])
status = lambda sev, state="pending": [{"context": "Review gate", "state": state, "description": "%s [area:docs]: review record owed" % sev}]
case("a Review gate naming the same severity", plain, scenario(statuses=status("low")), 0, "armed", ["graphql enablePullRequestAutoMerge"])
case("another context only", plain, scenario(statuses=[{"context": "All checks", "state": "success", "description": "ok"}]), 0, "armed",
     ["graphql enablePullRequestAutoMerge"])

# the catalogue is the default branch's tip (the contents API), never --base: owner_merges gained after the branch was cut still counts.
# Red before: FAIL a catalogue that gained owner_merges at the default tip: exit: got 0, want 1 (armed from the merge-base's catalogue)
tip = json.dumps(dict(CAT, owner_merges="medium"))
case("a catalogue that gained owner_merges at the default tip", plain, scenario(files=[{"filename": "app/x.py"}], contents=tip), 1,
     "not armed: owner merges", [])
case("control: the same PR under the old catalogue is armed", plain, scenario(files=[{"filename": "app/x.py"}]), 0, "armed",
     ["graphql enablePullRequestAutoMerge"])
# a Review gate that says `owner merges` is refused even when it names the parcel's severity
# Red before: FAIL a Review gate saying owner merges: exit: got 0, want 1
case("a Review gate saying owner merges", plain, scenario(statuses=[{"context": "Review gate", "state": "pending",
                                                                     "description": "low [area:docs]: pending owner merges"}]), 1,
     "not armed: Review gate says owner merges", [])

# the contents read: only a real HTTP 404 means "no catalogue, use fwx's own"; any other failure refuses, even when its text holds 404
# Red before: FAIL a contents read failing with 404 inside another message: exit: got 0, want 2 (armed from fwx's default catalogue)
case("a contents read failing with a 502 that mentions 404", high, scenario(files=[{"filename": "core/x.py"}], contents_err="HTTP 502: Bad Gateway, request 404abc"),
     2, "502", [])
case("control: a real HTTP 404 on the contents read falls back to fwx's own catalogue", plain, scenario(contents=""), 0, "armed",
     ["graphql enablePullRequestAutoMerge"])
# a catalogue that is JSON but not a catalogue refuses like one that is not JSON
# Red before: FAIL a catalogue that fails validation: exit: got 1, want 2 (TagsError escaped)
case("a catalogue that is not valid", plain, scenario(contents=json.dumps({"schema": 1, "tags": "x"})), 2, "not a catalogue", [])
case("a catalogue that is not JSON", plain, scenario(contents="{"), 2, "not a catalogue", [])

# rule 4: a Review gate naming another severity is not trusted
case("a Review gate naming another severity", plain, scenario(statuses=status("high", "success")), 1, "not armed: Review gate says high", [])
case("a Review gate that is an error", plain, scenario(statuses=[{"context": "Review gate", "state": "error",
                                                                    "description": "the gate could not decide: boom"}]), 1, "not armed: Review gate says", [])

# GitHub's clean-status answer: merge now, only on a success naming the severity, at this sha
code, out, err, calls = case("clean, Review gate success at the head", plain, scenario(enable="clean", statuses=status("low", "success")), 0, "merged",
                             ["graphql enablePullRequestAutoMerge", "pr merge 7 --merge --match-head-commit " + HEAD])
case("clean, Review gate still pending", plain, scenario(enable="clean", statuses=status("low", "pending")), 1, "not merged",
     ["graphql enablePullRequestAutoMerge"])
case("clean, no Review gate status", plain, scenario(enable="clean"), 1, "not merged", ["graphql enablePullRequestAutoMerge"])
case("clean, a failed merge", plain, scenario(enable="clean", statuses=status("low", "success"), merge_ok=False), 2, "merge refused",
     ["graphql enablePullRequestAutoMerge", "pr merge 7 --merge --match-head-commit " + HEAD])

# a gh failure is exit 2; a missing --pr is a usage error
case("gh refusing the mutation", plain, scenario(enable="broken"), 2, "502", ["graphql enablePullRequestAutoMerge"])
code, out, err, calls = arm(plain, scenario(), "--base", "master")
s.eq("no --pr: usage error, no call", (code, calls), (2, []))
code, out, err, calls = arm(plain, scenario(), "--pr", "0x7", "--base", "master")
s.eq("--pr 0x7: usage error, no call", (code, calls), (2, []))

s.ok("no call of any case used --admin", ALL and not [c for c in ALL if "--admin" in c[0]], "%d calls" % len(ALL))
s.done()
