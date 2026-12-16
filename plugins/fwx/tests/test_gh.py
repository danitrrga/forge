#!/usr/bin/env python3
"""core/gh.py's retry rule for `gh` reads (DTC-337), against a fake `gh` that counts its calls.

A read is a GET, or a POST to `graphql` whose query, past leading whitespace and `#` comments, does not start with `mutation`; `api`
decides it from the method, the path and the body. A read that fails on a transient error (a timeout, an HTTP 5xx, a connection reset
or an EOF in gh's message) is tried again, 3 tries in all, with a backoff (FWX_GH_BACKOFF_S, here 0). A write, an HTTP 4xx and a missing
`gh` or login are called once. The fake takes the flags of the real `gh api --help` of gh 2.106.0 (`--method`, `--input`, `--jq`) and
refuses any other. The real gh ran once by hand through `fwx pr status` (a GraphQL read of a public pull request: answered, and a missing
number gives `Could not resolve to a PullRequest`), which is where `api` meets it.

Seen red before the rule existed (master's gh.api raises at the first failure):
  FAIL: a GET that fails once with HTTP 502 is answered: raised GhError('gh api repos/{owner}/{repo}/pulls/7 failed (1): HTTP 502')
  FAIL: a GET that fails once with HTTP 502 is asked twice: got 1, want 2
Negative control (a rule that retries every call, a write too): `a POST that fails with HTTP 502 is called once: got 3, want 1`.
"""
import json
import os
import sys
import time
import types

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, os.path.join(helpers.ROOT, "lib"))
from fwx.core import gh  # noqa: E402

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
ok = {"--method", "--input", "--jq"}
if a[0] != "api" or [x for x in a[1:] if x.startswith("--") and x not in ok] or a[a.index("--method") + 1] not in ("GET", "POST", "PATCH"):
    sys.stderr.write("fake gh: unknown flags: %s\n" % " ".join(a)); sys.exit(1)
ans = sc["answers"][min(n, len(sc["answers"])) - 1]
if ans.get("rc"):
    sys.stderr.write(ans["err"] + "\n"); sys.exit(ans["rc"])
print(json.dumps(ans["out"]))
'''
d = helpers.mkdtemp("fwx-gh-")
BIN = os.path.join(d, "bin")
helpers.stub(BIN, "gh", FAKE)
LOG = os.path.join(d, "calls.log")
os.environ["FWX_GH_BACKOFF_S"] = "0"
os.environ["PATH"] = BIN + os.pathsep + os.environ["PATH"]
SLEPT = []
# the backoff, counted and not waited for: only gh's own sleeps, since subprocess polls with time.sleep on newer Pythons
# (seen on CI: `no backoff for a 4xx or a missing login: got 362, want 0` with time.sleep patched process-wide)
gh.time = types.SimpleNamespace(sleep=SLEPT.append, monotonic=time.monotonic)


def fail(msg, rc=1):
    return {"rc": rc, "err": msg}


def go(label, answers, want_calls, want, *call):
    """Run gh.api(*call) against the fake whose answers come in turn (the last one repeats): `want` is the returned JSON, or the class of
    the exception; and the fake is asked `want_calls` times."""
    if os.path.exists(LOG):
        os.remove(LOG)
    os.environ["FAKE_GH"] = helpers.write(d, "scenario.json", json.dumps({"log": LOG, "answers": answers}))
    del SLEPT[:]
    try:
        got = gh.api(*call)
    except gh.GhError as e:
        got = type(e)
        why = str(e)
    else:
        why = ""
    calls = len(open(LOG).read().splitlines()) if os.path.exists(LOG) else 0
    s.ok("%s: answer" % label, got == want, "got %r %s, want %r" % (got, why, want))
    s.ok("%s: asked %d times" % (label, want_calls), calls == want_calls, "got %d, want %d" % (calls, want_calls))
    return calls


GREEN = {"rc": 0, "out": {"ok": True}}
PULL = "repos/{owner}/{repo}/pulls/7"
for label, msg in [("HTTP 502", "gh: HTTP 502: Bad Gateway (https://api.github.com/x)"), ("HTTP 503", "HTTP 503: Service Unavailable"),
                   ("an i/o timeout", "Get \"https://api.github.com/x\": dial tcp: i/o timeout"), ("a connection reset", "read tcp: connection reset by peer"),
                   ("an unexpected EOF", "Get \"https://api.github.com/x\": unexpected EOF")]:
    go("a GET that fails once with %s is answered" % label, [fail(msg), GREEN], 2, {"ok": True}, PULL)
go("a GET that fails once with HTTP 502 is answered", [fail("HTTP 502"), GREEN], 2, {"ok": True}, PULL)
s.eq("the retry waited once, between the two tries", len(SLEPT), 1)
go("a GET that fails on every try ends as GhError after 3 tries", [fail("HTTP 502")], 3, gh.GhError, PULL)
s.eq("the backoff ran between the tries, not after the last", len(SLEPT), 2)
go("a GET that fails twice then answers", [fail("HTTP 502"), fail("HTTP 504"), GREEN], 3, {"ok": True}, PULL)

# a write is never tried again: the first call may have been done
for method in ("POST", "PATCH"):
    go("a %s that fails with HTTP 502 is called once" % method, [fail("HTTP 502"), GREEN], 1, gh.GhError, PULL + "/comments", method, {"body": "x"})
go("a GraphQL mutation that fails with HTTP 502 is called once", [fail("HTTP 502"), GREEN], 1, gh.GhError, "graphql", "POST",
   {"query": "mutation($id:ID!){enablePullRequestAutoMerge(input:{pullRequestId:$id}){clientMutationId}}"})
go("a GraphQL mutation behind whitespace and comments is called once", [fail("HTTP 502"), GREEN], 1, gh.GhError, "graphql", "POST",
   {"query": "  \n# arm it\n\t# again\nmutation { x }"})
go("a GraphQL query that fails once with HTTP 502 is answered", [fail("HTTP 502"), GREEN], 2, {"ok": True}, "graphql", "POST",
   {"query": "query($n:Int!){repository{pullRequest(number:$n){state}}}"})
go("a GraphQL query behind a comment (the word mutation inside it) is a read", [fail("HTTP 502"), GREEN], 2, {"ok": True}, "graphql", "POST",
   {"query": "# not a mutation\n  query { viewer { login } }"})
go("a shorthand GraphQL query is a read", [fail("HTTP 502"), GREEN], 2, {"ok": True}, "graphql", "POST", {"query": "{ viewer { login } }"})
go("a POST to graphql with no query text is not known to be a read: called once", [fail("HTTP 502"), GREEN], 1, gh.GhError, "graphql", "POST", {})
go("a POST to another path with a query body is a write", [fail("HTTP 502"), GREEN], 1, gh.GhError, PULL, "POST", {"query": "query { x }"})

# not transient: the answer is the same the next time
go("an HTTP 404 is called once", [fail("gh: Not Found (HTTP 404)"), GREEN], 1, gh.GhError, PULL)
go("an HTTP 422 is called once", [fail("gh: Validation Failed (HTTP 422)"), GREEN], 1, gh.GhError, PULL)
go("a read that says it needs a login is not armed and called once", [fail("To get started with GitHub CLI, please run:  gh auth login", gh.NO_LOGIN_EXIT), GREEN],
   1, gh.GhNotArmed, PULL)
s.eq("no backoff for a 4xx or a missing login", len(SLEPT), 0)

# a timeout of the subprocess is transient for a read, and only for a read
real_run = gh.subprocess.run
state = {"n": 0}


def times_out_once(cmd, **kw):
    state["n"] += 1
    if state["n"] == 1:
        raise gh.subprocess.TimeoutExpired(cmd, 1)
    return real_run(cmd, **kw)


gh.subprocess.run = times_out_once
go("a read that times out once is answered", [GREEN], 1, {"ok": True}, PULL)
s.eq("a read that times out once: two tries", state["n"], 2)
gh.subprocess.run = lambda cmd, **kw: (_ for _ in ()).throw(gh.subprocess.TimeoutExpired(cmd, 1))
try:
    gh.api(PULL + "/comments", "POST", {"body": "x"})
    got = None
except gh.GhError as e:
    got = str(e)
s.ok("a write that times out is not tried again and says so", got and "did not answer" in got, got)
gh.subprocess.run = real_run

# no gh at all: GhNotArmed, no retry, no wait
saved = os.environ["PATH"]
os.environ["PATH"] = helpers.mkdtemp("fwx-nogh-")
del SLEPT[:]
try:
    gh.api(PULL)
    got = None
except gh.GhNotArmed:
    got = "not armed"
os.environ["PATH"] = saved
s.eq("a missing gh is GhNotArmed with no backoff", (got, len(SLEPT)), ("not armed", 0))

# the retry rule on its own, for a caller that runs gh itself (ci_gate's base check)
tries = []


def flaky():
    tries.append(1)
    return gh.subprocess.CompletedProcess(["gh"], 1 if len(tries) < 2 else 0, "", "HTTP 502" if len(tries) < 2 else "")


if s.ok("gh.retry is the one function of the rule", hasattr(gh, "retry"), "no gh.retry"):
    r = gh.retry(flaky)
    s.eq("retry: a transient failure is run again", (r.returncode, len(tries)), (0, 2))
    del tries[:]
    r = gh.retry(lambda: (tries.append(1), gh.subprocess.CompletedProcess(["gh"], 1, "", "gh: Not Found (HTTP 404)"))[1])
    s.eq("retry: a 4xx is run once and handed back", (r.returncode, len(tries)), (1, 1))

# the owner and name of origin, which gh fills in no request body
AT = "@"  # the lint reads a literal user@host as an address
for url, want in [("https://github.com/example/toy.git", ("example", "toy")), ("https://github.com/example/toy", ("example", "toy")),
                  ("https://user" + AT + "github.com/example/toy.git/", ("example", "toy")), ("git" + AT + "github.com:example/toy.git", ("example", "toy")),
                  ("ssh://git" + AT + "github.com/example/toy.git", ("example", "toy")), ("https://git.example.org/example/toy.git", None),
                  ("https://notgithub.com/example/toy.git", None), ("https://github.com/example", None), ("https://github.com/a/b/c", None)]:
    repo = helpers.toy_repo()
    helpers.git(repo, "remote", "add", "origin", url)
    s.eq("origin of %s" % url, gh.origin(repo), want)
    s.eq("is_github of %s" % url, gh.is_github(repo), want is not None)
s.eq("origin with no origin remote", gh.origin(helpers.toy_repo()), None)
s.done()
