#!/usr/bin/env python3
"""`fwx pr status N` and `fwx pr wait N [--timeout S]`: one GraphQL read of a PR, through the real bin/fwx and a fake `gh` on PATH.

The fake answers the one GraphQL read (`gh api --method POST graphql --input -`, the flags of the real `gh api --help` of gh 2.106.0; any
other argument, any path but `graphql` and any query that is not a `query` it refuses) from a scenario file: a list of answers, one per
call, the last one repeating. It logs each call, and, as the real gh does, exits 4 with the "To get started" message when the scenario
says there is no login, and answers `HTTP 502` when told to. The fake answers what the query asks for as the schema names it (`state`,
`isDraft`, `mergedAt`, `headRefOid`, `mergeStateStatus`, `autoMergeRequest`, `labels`, the check runs and status contexts of the head's
`statusCheckRollup`). The real gh was run once by hand against the same query on a merged public pull request (a `wait --timeout 0` of the latest merged pull request of a public repository: `checks 13/13`, exit 0, `-> merged`).

Contract: `status` prints one line (state, checks passed of total, the Review gate's state and text, auto-merge, head) and exits 0.
`wait` prints the same line with its outcome and exits on the first read that decides: 0 merged; 1 a failed check run, a Review gate
failure or error, mergeStateStatus DIRTY, or closed unmerged; 3 the owner's move (the gate text says owner merges, a `review` label, or
every check and the gate green with no auto-merge request); 124 still pending at `--timeout`; 2 a bad N, a PR the read does not find or a
gh that failed; 77 no gh or no login (NOT RUN, NOT ARMED). Nothing here writes to GitHub.

Seen red before the command existed (every case, `fwx: unknown command: pr`, exit 2):
  FAIL: merged: exit: got 2, want 0
Seen red on a planted wait that treats `all green, not armed` as pending (the owner's move missed):
  FAIL: all green, not armed is the owner's move: exit: got 124, want 3
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, os.path.join(helpers.ROOT, "lib"))
s = helpers.Suite()
FAKE = r'''
import json, os, sys
a = sys.argv[1:]
sc = json.load(open(os.environ["FAKE_GH"]))
body = sys.stdin.read() if "--input" in a else ""
log = open(sc["log"], "a")
log.write(json.dumps({"argv": a, "body": body}) + "\n")
log.close()
n = len(open(sc["log"]).read().splitlines())
def fail(msg, code=1):
    sys.stderr.write(msg + "\n"); sys.exit(code)
if sc.get("no_login"):
    fail("To get started with GitHub CLI, please run:  gh auth login", 4)
if a != ["api", "--method", "POST", "graphql", "--input", "-"]:
    fail("fake gh: unexpected arguments: %s" % " ".join(a))
req = json.loads(body)
q = req["query"].lstrip()
if not q.startswith("query"):
    fail("fake gh: this fake answers a query only")
v = req["variables"]
if (v.get("owner"), v.get("name")) != ("example", "toy"):
    fail("gh: Could not resolve to a Repository with the name '%s/%s'. (HTTP 404)" % (v.get("owner"), v.get("name")))
ans = sc["answers"][min(n, len(sc["answers"])) - 1]
if ans == "502":
    fail("gh: HTTP 502: Bad Gateway")
pr = ans if v.get("number") == sc["number"] else None
print(json.dumps({"data": {"repository": {"pullRequest": pr}}}))
'''
HEAD = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"
d = helpers.mkdtemp("fwx-pr-")
GBIN = os.path.join(d, "bin")
helpers.stub(GBIN, "gh", FAKE)
CALLS = os.path.join(d, "calls.log")
NOGH = helpers.git_tools(helpers.mkdtemp("fwx-nogh-"))
repo = helpers.toy_repo()
helpers.git(repo, "remote", "add", "origin", "https://github" + ".com/example/toy.git")
nogithub = helpers.toy_repo()
helpers.git(nogithub, "remote", "add", "origin", "https://git.example.org/example/toy.git")


def check(name, state="SUCCESS", status="COMPLETED"):
    return {"__typename": "CheckRun", "name": name, "status": status, "conclusion": None if status != "COMPLETED" else state}


def gate(state, text):
    return {"__typename": "StatusContext", "context": "Review gate", "state": state, "description": text}


def pull(state="OPEN", draft=False, checks=(), gate_=None, merge_state="CLEAN", armed=True, labels=(), total=None):
    """The `pullRequest` object of the answer: `checks` the check runs, `gate_` the Review gate's status context (None: none yet)."""
    nodes = list(checks) + ([gate_] if gate_ else [])
    rollup = {"contexts": {"totalCount": len(nodes) if total is None else total, "nodes": nodes}} if nodes else None
    return {"number": 7, "state": state, "isDraft": draft, "mergedAt": "2026-01-01T00:00:00Z" if state == "MERGED" else None,
            "headRefOid": HEAD, "mergeStateStatus": merge_state, "autoMergeRequest": {"enabledAt": "2026-01-01T00:00:00Z"} if armed else None,
            "labels": {"nodes": [{"name": n} for n in labels]}, "commits": {"nodes": [{"commit": {"statusCheckRollup": rollup}}]}}


OK = [check("lint"), check("All checks")]
GREEN_GATE = gate("SUCCESS", "low [area:docs]: no review owed")


def ask(*argv, answers=None, cwd=None, path=None, **extra):
    """(exit, stdout, stderr, the calls as [argv, body]) of `fwx pr ARGV` in `cwd`; the scenario's answers come in turn."""
    if os.path.exists(CALLS):
        os.remove(CALLS)
    sc = dict({"log": CALLS, "number": 7, "answers": answers or [pull()]}, **extra)
    env = {"FAKE_GH": helpers.write(d, "scenario.json", json.dumps(sc)), "PATH": path or (GBIN + os.pathsep + os.environ["PATH"]), "FWX_PR_POLL_S": "0.05"}
    r = helpers.fwx(cwd or repo, "pr", *argv, env=env)
    calls = [json.loads(x) for x in open(CALLS).read().splitlines()] if os.path.exists(CALLS) else []
    return r.returncode, r.stdout, r.stderr, calls


def wait(label, answers, code, line=None, *argv, **kw):
    got = ask("wait", "7", "--timeout", "0", *argv, answers=answers, **kw)
    s.eq("%s: exit" % label, got[0], code)
    if line:
        s.ok("%s: the line says %r" % (label, line), line in got[1], got[1] + got[2])
    s.ok("%s: one line on stdout" % label, len(got[1].splitlines()) == 1, repr(got[1]))
    return got


# the status line: one line, the fields, exit 0 whatever the PR's state
code, out, err, calls = ask("status", "7", answers=[pull(checks=OK, gate_=GREEN_GATE)])
s.eq("status: exit 0", code, 0)
s.eq("status: one line", len(out.splitlines()), 1)
for field in ("#7", "open", "checks 2/2", "Review gate success", "low [area:docs]: no review owed", "auto-merge on", "head " + HEAD):
    s.ok("status: the line has %r" % field, field in out, out)
code, out, err, calls = ask("status", "7", answers=[pull(draft=True, checks=[check("a"), check("b", "FAILURE")], gate_=gate("PENDING", "waiting for the review"), armed=False)])
s.eq("status of a draft with a failed check: exit 0", code, 0)
for field in ("draft", "checks 1/2", "Review gate pending", "waiting for the review", "auto-merge off"):
    s.ok("status: the line has %r" % field, field in out, out)
code, out, err, calls = ask("status", "7", answers=[pull(checks=OK)])
s.ok("status: no Review gate yet", code == 0 and "Review gate none" in out, out)
code, out, err, calls = ask("status", "7", answers=[pull(state="MERGED", checks=OK, gate_=GREEN_GATE)])
s.ok("status: merged", code == 0 and "merged" in out and "#7 merged" in out, out)
code, out, err, calls = ask("status", "7", answers=[pull(state="CLOSED")])
s.ok("status: closed", code == 0 and "#7 closed" in out, out)

# it only reads, through the one GraphQL path, naming the repository from origin (gh fills no placeholder in a request body)
if s.eq("one read, one call", len(calls), 1):
    body = json.loads(calls[0]["body"])
    s.eq("the read names owner, repository and number", (body["variables"]["owner"], body["variables"]["name"], body["variables"]["number"]), ("example", "toy", 7))
    s.ok("the read is a query, not a mutation", body["query"].lstrip().startswith("query") and "mutation" not in body["query"], body["query"])

# wait: the first read that decides
wait("merged", [pull(state="MERGED", checks=OK, gate_=GREEN_GATE)], 0, "merged")
wait("a failed check run", [pull(checks=[check("lint"), check("All checks", "FAILURE")], gate_=GREEN_GATE)], 1, "failed")
wait("a timed out check run", [pull(checks=[check("All checks", "TIMED_OUT")])], 1)
wait("a failed check run beside a pending one", [pull(checks=[check("a", status="IN_PROGRESS"), check("b", "FAILURE")])], 1)
wait("a Review gate failure", [pull(checks=OK, gate_=gate("FAILURE", "medium [area:app]: a review record is owed"))], 1, "Review gate failure")
wait("a Review gate error", [pull(checks=OK, gate_=gate("ERROR", "the gate could not decide"))], 1, "Review gate error")
wait("a conflict (DIRTY)", [pull(checks=OK, gate_=GREEN_GATE, merge_state="DIRTY")], 1, "conflict")
wait("closed unmerged", [pull(state="CLOSED", checks=OK, gate_=GREEN_GATE)], 1, "closed")
wait("the gate says owner merges", [pull(checks=OK, gate_=gate("PENDING", "critical [area:gate]: owner merges"), armed=False)], 3, "owner merges")
wait("the gate says owner merges, with a check still running", [pull(checks=[check("a", status="IN_PROGRESS")], gate_=gate("PENDING", "critical [area:gate]: owner merges"))], 3)
wait("a `review` label", [pull(checks=OK, gate_=gate("PENDING", "medium [area:app]: a review record is owed"), labels=["review", "area:app"])], 3, "review")
got = wait("all green, not armed is the owner's move", [pull(checks=OK, gate_=GREEN_GATE, armed=False)], 3, "not armed")
wait("all green and armed is still pending", [pull(checks=OK, gate_=GREEN_GATE)], 124, "still waiting")
wait("a check still running is pending", [pull(checks=[check("lint"), check("All checks", status="IN_PROGRESS")], gate_=GREEN_GATE, armed=False)], 124, "still waiting")
wait("no check yet is pending, not green", [pull(gate_=GREEN_GATE, armed=False)], 124)
wait("a gate not seen yet is pending, not green", [pull(checks=OK, armed=False)], 124)
wait("more checks than the read returned is pending, not green", [pull(checks=OK, gate_=GREEN_GATE, armed=False, total=150)], 124)
wait("a draft that is all green and not armed is the owner's move", [pull(draft=True, checks=OK, gate_=GREEN_GATE, armed=False)], 3)

# wait polls again until a read decides, and ends at --timeout
code, out, err, calls = ask("wait", "7", "--timeout", "30", answers=[pull(checks=[check("All checks", status="IN_PROGRESS")], gate_=GREEN_GATE),
                                                                     pull(checks=[check("All checks", status="IN_PROGRESS")], gate_=GREEN_GATE),
                                                                     pull(state="MERGED", checks=OK, gate_=GREEN_GATE)])
s.eq("a pending PR that merges at the third read: exit, reads", (code, len(calls)), (0, 3))
s.eq("a pending PR that merges: one line, the outcome's", len(out.splitlines()), 1)
code, out, err, calls = ask("wait", "7", "--timeout", "1", answers=[pull(checks=[check("All checks", status="IN_PROGRESS")])])
s.ok("a PR pending at the timeout: 124 after more than one read", code == 124 and len(calls) > 1, "exit %s, %d reads" % (code, len(calls)))
code, out, err, calls = ask("wait", "7", "--timeout", "0", answers=[pull(checks=[check("All checks", status="IN_PROGRESS")])])
s.eq("--timeout 0: one read, 124", (code, len(calls)), (124, 1))

# a transient failure of the read is retried, as every gh read is
code, out, err, calls = ask("status", "7", answers=["502", pull(state="MERGED")])
s.eq("a read that fails once with HTTP 502 is answered", (code, len(calls)), (0, 2))

# usage and errors
for label, argv in [("a non-number N", ("status", "seven")), ("no N", ("status",)), ("0", ("status", "0")), ("a negative N", ("status", "-3")),
                    ("wait, a non-number N", ("wait", "7x")), ("a non-number timeout", ("wait", "7", "--timeout", "soon")),
                    ("a negative timeout", ("wait", "7", "--timeout", "-1")), ("an unknown option", ("status", "7", "--now")), ("an unknown verb", ("later", "7"))]:
    code, out, err, calls = ask(*argv)
    s.eq("%s: exit 2, no call" % label, (code, calls), (2, []))
    s.ok("%s: says what it wants" % label, "usage: fwx pr" in err or "fwx pr" in err, err)
code, out, err, calls = ask("status", "8")
s.ok("a PR the read does not find: exit 2, says so", code == 2 and "no pull request #8" in err, "%s %r" % (code, err))
code, out, err, calls = ask("wait", "8", "--timeout", "0")
s.eq("wait for a PR the read does not find: exit 2", code, 2)
code, out, err, calls = ask("status", "7", answers=["502"])
s.ok("a gh that fails on every try: exit 2, says gh's reason, 3 tries", code == 2 and "502" in err and len(calls) == 3, "%s %r %d" % (code, err, len(calls)))
code, out, err, calls = ask("status", "7", cwd=nogithub)
s.ok("an origin that is not on GitHub: exit 2, no call", code == 2 and calls == [] and "GitHub" in err, "%s %r" % (code, err))

# no gh, no login: NOT RUN, NOT ARMED
code, out, err, calls = ask("status", "7", path=NOGH)
s.ok("no gh: exit 77, NOT RUN, NOT ARMED", code == 77 and "NOT RUN, NOT ARMED" in err, "%s %r" % (code, err))
code, out, err, calls = ask("wait", "7", "--timeout", "0", path=NOGH)
s.eq("wait with no gh: exit 77", code, 77)
code, out, err, calls = ask("status", "7", no_login=True)
s.ok("no login: exit 77, one call", code == 77 and "NOT RUN, NOT ARMED" in err and len(calls) == 1, "%s %r %d" % (code, err, len(calls)))

# the help line is in the listing
r = helpers.fwx(repo, "pr", "--help")
s.ok("fwx pr --help lists status and wait", r.returncode == 0 and "pr status" in r.stdout and "pr wait" in r.stdout, r.stdout + r.stderr)
r = helpers.fwx(repo, "project", "state")
s.ok("the retired `project state` points at `fwx pr status N`", r.returncode == 2 and "fwx pr status" in r.stderr, r.stdout + r.stderr)
s.done()
