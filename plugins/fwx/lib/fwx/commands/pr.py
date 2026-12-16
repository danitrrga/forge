"""`fwx pr`: a pull request read in one call, and waited on in one background call.

    fwx pr status N
    fwx pr wait N [--timeout S]

Both read the PR with one GraphQL query through core.gh (so a transient failure of the read is retried and nothing is written to
GitHub), for the repository of the checkout's `origin`. `status` prints one line and exits 0:

    PR #7 open; checks 2/3; Review gate pending: <text>; auto-merge on; head <sha>

(state: open, draft, merged or closed; checks passed of the check runs and status contexts but the gate; the gate's state and text, `none`
when it has not been posted; auto-merge on when GitHub holds a request). `wait` reads again every `FWX_PR_POLL_S` (30 s) and, on the
first read that decides, prints that line with ` -> <outcome>` and exits:

    0    merged
    1    a failed check run or status, a Review gate failure or error, a conflict with the base (mergeStateStatus DIRTY), closed unmerged
    3    the owner's move: the gate's text says owner merges, a `review` label, or every check and the gate green with no auto-merge request
    124  still pending at --timeout (default 1500 s, so it ends before Claude Code's 30-minute background limit): run it again
    2    a usage error, a PR the read does not find, an origin that is not GitHub, or a gh that failed after its tries
    77   no gh or no login: NOT RUN, NOT ARMED

A check that is not seen yet (no check run, no gate status, more contexts than one page holds) is pending, never green.
"""
import os
import re
import sys
import time

from fwx import util
from fwx.core import gh

USAGE = "usage: fwx pr status N\n       fwx pr wait N [--timeout S]\n"
TIMEOUT_S = 1500.0
POLL_S = 30.0
GATE = "Review gate"
QUERY = """query($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      number state isDraft mergedAt headRefOid mergeStateStatus
      autoMergeRequest { enabledAt }
      labels(first: 50) { nodes { name } }
      commits(last: 1) { nodes { commit { statusCheckRollup { contexts(first: 100) { totalCount nodes {
        __typename
        ... on CheckRun { name status conclusion }
        ... on StatusContext { context state description }
      } } } } } }
    }
  }
}
"""
PASSED_RUN = {"SUCCESS", "NEUTRAL", "SKIPPED"}
PENDING_STATUS = {"PENDING", "EXPECTED"}


class Usage(Exception):
    pass


class NotFound(Exception):
    pass


def _parse(argv):
    if len(argv) < 2 or argv[0] not in ("status", "wait"):
        raise Usage("a verb (status or wait) and a PR number")
    verb, n, rest = argv[0], argv[1], list(argv[2:])
    if not re.fullmatch(r"[1-9][0-9]*", n):
        raise Usage("N is a PR number, got %r" % n)
    timeout = TIMEOUT_S
    if verb == "wait" and rest[:1] == ["--timeout"] and len(rest) == 2:
        try:
            timeout = float(rest[1])
        except ValueError:
            timeout = -1
        if not timeout >= 0:
            raise Usage("--timeout is a number of seconds, got %r" % rest[1])
        rest = []
    if rest:
        raise Usage("unexpected %s" % " ".join(rest))
    return verb, int(n), timeout


def read(number):
    """The facts of PR `number` in the checkout's repository: {state, checks: (passed, total), failed, pending, truncated, gate:
    (state, text) or None, armed, labels, merge_state, head}. NotFound when GitHub has no such PR."""
    where = gh.origin(os.getcwd())
    if not where:
        raise gh.GhError("the origin of this checkout is not a GitHub repository")
    try:
        got = gh.api("graphql", "POST", {"query": QUERY, "variables": {"owner": where[0], "name": where[1], "number": number}})
    except gh.GhNotArmed:
        raise
    except gh.GhError as e:
        if "Could not resolve to a PullRequest" in str(e):
            raise NotFound(number)
        raise
    pr = (((got or {}).get("data") or {}).get("repository") or {}).get("pullRequest")
    if not isinstance(pr, dict):
        raise NotFound(number)
    state = {"MERGED": "merged", "CLOSED": "closed"}.get(pr.get("state"), "draft" if pr.get("isDraft") else "open")
    commit = ((pr.get("commits") or {}).get("nodes") or [{}])[0].get("commit") or {}
    contexts = ((commit.get("statusCheckRollup") or {}).get("contexts")) or {}
    nodes = [c for c in contexts.get("nodes") or [] if isinstance(c, dict)]
    gate, passed, failed, pending = None, 0, [], 0
    for c in nodes:
        if c.get("context") == GATE:
            gate = ((c.get("state") or "").lower(), " ".join((c.get("description") or "").split()))
        elif c.get("__typename") == "CheckRun":
            if c.get("status") != "COMPLETED":
                pending += 1
            elif c.get("conclusion") in PASSED_RUN:
                passed += 1
            else:
                failed.append(c.get("name") or "?")
        elif c.get("state") == "SUCCESS":
            passed += 1
        elif c.get("state") in PENDING_STATUS:
            pending += 1
        else:
            failed.append(c.get("context") or "?")
    total = len(nodes) - (1 if gate else 0)
    return {"number": number, "state": state, "checks": (passed, total), "failed": failed, "pending": pending, "gate": gate,
            "truncated": (contexts.get("totalCount") or 0) > len(nodes), "armed": bool(pr.get("autoMergeRequest")),
            "labels": {(x.get("name") or "").lower() for x in (pr.get("labels") or {}).get("nodes") or [] if isinstance(x, dict)},
            "merge_state": pr.get("mergeStateStatus"), "head": pr.get("headRefOid") or "unknown"}


def line(f):
    gate = "none" if not f["gate"] else "%s: %s" % f["gate"] if f["gate"][1] else f["gate"][0]
    return "PR #%d %s; checks %d/%d; Review gate %s; auto-merge %s; head %s" % (
        f["number"], f["state"], f["checks"][0], f["checks"][1], gate, "on" if f["armed"] else "off", f["head"])


def decide(f):
    """(exit code, outcome) of the first rule that fits, or (None, "still waiting"). Failures come before the owner's move, which
    comes before waiting: a red PR is never left to the owner to find."""
    gate_state, gate_text = f["gate"] or ("", "")
    if f["state"] == "merged":
        return 0, "merged"
    if f["state"] == "closed":
        return 1, "closed, not merged"
    if f["failed"]:
        return 1, "failed: %s" % ", ".join(f["failed"])
    if gate_state in ("failure", "error"):
        return 1, "Review gate %s" % gate_state
    if f["merge_state"] == "DIRTY":
        return 1, "conflict with the base (mergeStateStatus DIRTY)"
    if re.search(r"owner merges", gate_text, re.IGNORECASE):
        return 3, "owner's move: the gate says owner merges"
    if "review" in f["labels"]:
        return 3, "owner's move: the PR has a review label"
    green = (f["checks"][1] > 0 and not f["pending"] and not f["truncated"] and f["checks"][0] == f["checks"][1] and gate_state == "success")
    if green and not f["armed"]:
        return 3, "owner's move: all green, not armed"
    return None, "still waiting"


def _fail(why, code):
    sys.stderr.write("fwx pr: %s\n" % why)
    return code


def main(argv):
    try:
        verb, number, timeout = _parse(argv)
    except Usage as e:
        sys.stderr.write("fwx pr: %s\n%s" % (e, USAGE))
        return 2
    poll = util.env_seconds("FWX_PR_POLL_S", POLL_S)
    deadline = time.monotonic() + timeout
    while True:
        try:
            f = read(number)
        except gh.GhNotArmed as e:
            return _fail("NOT RUN, NOT ARMED (%s)" % e, 77)
        except NotFound:
            return _fail("no pull request #%d in this repository" % number, 2)
        except gh.GhError as e:
            return _fail(str(e), 2)
        if verb == "status":
            print(line(f))
            return 0
        code, outcome = decide(f)
        left = deadline - time.monotonic()
        if code is not None or left <= 0:
            print("%s -> %s" % (line(f), outcome))
            return 124 if code is None else code
        time.sleep(min(poll, left))
