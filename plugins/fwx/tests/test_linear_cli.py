"""`fwx linear`: the command over lib/fwx/linear.py, against a fake Linear on 127.0.0.1 (port 0, no network).

Every case runs bin/fwx as a subprocess in a toy repo whose .claude/fwx.json fixes the Linear project, with
FWX_LINEAR_ENDPOINT on the fake.

Seen red before lib/fwx/commands/linear.py existed (the file moved away), 76 checks, 44 failed; every case failed on
`fwx: unknown command: linear`:
  FAIL: list: exit 0: got 2, want 0
  FAIL: list --json is not JSON: Expecting value: line 1 column 1 (char 0)
  FAIL: fwx lists linear: stdout "usage: fwx <command> [args]\n\ncommands:\n  budget ..."
Seen red for the second round (no key is exit 2 with `LINEAR_API_KEY is not set: <fix>`, and `create` puts only the labels
an issue names, none by default: lateral bug issues carry no entry label), on the first version (exit 77, `factory` added
to every issue), 78 checks, 6 failed:
  FAIL: create two: no label unless the issue carries it: got [['lab-factory'], ['lab-factory', 'lab-mini-plan']], want [[], ['lab-mini-plan']]
  FAIL: no key (unset): exit 2: got 77, want 2
  FAIL: no key (unset): says LINEAR_API_KEY is not set, with the fix: stderr 'NOT RUN, NOT ARMED: no LINEAR_API_KEY\n ...
"""
import json
import os
import subprocess
import sys
import threading
import time
import http.server

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

ROOT = helpers.ROOT
CFG = {"schema": 1, "project": {"linear_project": "toy-project"},
       "linear": {"labels": {"needs-owner": "toy-needs-help"}}}
OWNER = {"name": "Toy Owner", "email": "owner@example.test"}


def iso(ago):
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(time.time() - ago))


class Fake:
    """An in-memory Linear on 127.0.0.1: the operations the command's five subcommands need."""

    def __init__(self):
        self.requests, self.issues, self.comment_ids, self.created, self.n = [], {}, set(), {}, 0
        self.more = False  # the issues query then says there is a next page
        self.projects = {"toy-project": {"id": "p1", "teams": [{"id": "t1", "key": "TOY"}]},
                         "other-project": {"id": "p2", "teams": [{"id": "t2", "key": "OTH"}]}}
        names = ["factory", "review", "factory-review", "factory-failed", "toy-needs-help", "mini-plan", "full-plan"]
        self.teams = {"TOY": "t1", "OTH": "t2"}
        self.labels = [{"id": "lab-" + n, "name": n, "team": None} for n in names]
        fake = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                req = json.loads(self.rfile.read(int(self.headers["content-length"])))
                req["auth"] = self.headers.get("authorization")
                fake.requests.append(req)
                body = json.dumps(fake.answer(req["query"], req["variables"])).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.server.daemon_threads = True
        self.server.handle_error = lambda *a: None
        self.port = self.server.server_address[1]
        self.url = "http://127.0.0.1:%d/graphql" % self.port
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def add_issue(self, ident, project="toy-project", labels=(), state=("Todo", "unstarted"), ago=90, assignee=None):
        self.issues[ident] = {"id": "uuid-" + ident, "identifier": ident, "title": "title of " + ident,
                              "description": "what is wrong", "updatedAt": iso(ago),
                              "state": {"name": state[0], "type": state[1]}, "labels": list(labels),
                              "project": project, "assignee": assignee, "comments": []}

    def find(self, key):
        return next((i for i in self.issues.values() if key in (i["id"], i["identifier"])), None)

    def node(self, issue, query):
        out = {"id": issue["id"], "identifier": issue["identifier"]}
        for k in ("title", "description", "updatedAt", "state", "assignee"):
            if k in query:
                out[k] = issue[k]
        if "labels" in query:
            out["labels"] = {"nodes": [{"name": n} for n in issue["labels"]]}
        if "project" in query:
            out["project"] = {"name": issue["project"]}
        if "url" in query:
            out["url"] = "https://linear.example.test/" + issue["identifier"]
        return out

    def answer(self, query, v):
        conflict = {"errors": [{"message": "conflict on insert", "extensions": {}}]}
        if "commentCreate" in query:
            i = v["input"]
            if i["id"] in self.comment_ids:
                return conflict
            self.comment_ids.add(i["id"])
            self.find(i["issueId"])["comments"].append(i["body"])
            return {"data": {"commentCreate": {"success": True}}}
        if "teams(" in query:
            nodes = [{"id": tid, "key": key} for key, tid in self.teams.items() if key == v["key"]]
            return {"data": {"teams": {"nodes": nodes}}}
        if "projectCreate" in query:
            i = v["input"]
            if i["id"] in self.created or i["name"] in self.projects:
                return conflict
            self.created[i["id"]] = i["name"]
            team = next(k for k, tid in self.teams.items() if tid in i["teamIds"])
            self.projects[i["name"]] = {"id": i["id"], "teams": [{"id": self.teams[team], "key": team}]}
            return {"data": {"projectCreate": {"success": True, "project": {"id": i["id"], "name": i["name"]}}}}
        if "issueCreate" in query:
            i = v["input"]
            if i["id"] in self.created:
                return conflict
            self.n += 1
            ident = "TOY-%d" % (100 + self.n)
            self.add_issue(ident)
            self.issues[ident].update(id=i["id"], title=i["title"], description=i["description"])
            self.created[i["id"]] = ident
            return {"data": {"issueCreate": {"issue": {"id": i["id"], "identifier": ident,
                                                       "url": "https://linear.example.test/" + ident}}}}
        if "issueUpdate" in query:
            issue, i = self.find(v["id"]), v["input"]
            by_id = {l["id"]: l["name"] for l in self.labels}
            for lid in i.get("addedLabelIds", []):
                issue["labels"].append(by_id[lid])
            for lid in i.get("removedLabelIds", []):
                issue["labels"] = [n for n in issue["labels"] if n != by_id[lid]]
            return {"data": {"issueUpdate": {"success": True}}}
        if "issueLabels(" in query:
            nodes = [l for l in self.labels if l["name"].lower() == v["name"].lower()]
            return {"data": {"issueLabels": {"nodes": nodes}}}
        if "projects(" in query:
            p = self.projects.get(v["name"])
            nodes = [{"id": p["id"], "name": v["name"], "teams": {"nodes": p["teams"]}}] if p else []
            return {"data": {"projects": {"nodes": nodes}}}
        if "issues(" in query:
            hits = [i for i in self.issues.values() if i["project"] == v["project"]]
            if "labels" in v:
                hits = [i for i in hits if set(i["labels"]) & set(v["labels"])]
            if "closed" in v:  # list --open: the state types that are not open, asked for as a nin filter
                hits = [i for i in hits if i["state"]["type"] not in v["closed"]]
            return {"data": {"issues": {"nodes": [self.node(i, query) for i in hits], "pageInfo": {"hasNextPage": self.more}}}}
        if "issue(" in query:
            issue = self.find(v["id"])
            if issue is None:
                return {"errors": [{"message": "Entity not found: Issue",
                                    "extensions": {"userPresentableMessage": "Could not find referenced Issue."}}]}
            return {"data": {"issue": self.node(issue, query)}}
        raise AssertionError("the fake does not know this query: " + query)

    def mutations(self):
        return [r for r in self.requests if r["query"].lstrip().startswith("mutation")]

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def env(fake=None, key="key-123", **extra):
    e = helpers.clean_env()
    for k in list(e):
        if k.lower().endswith("_proxy") or k in ("LINEAR_API_KEY", "FWX_LINEAR_ENDPOINT"):
            del e[k]
    e["no_proxy"] = "*"
    if key is not None:
        e["LINEAR_API_KEY"] = key
    if fake is not None:
        e["FWX_LINEAR_ENDPOINT"] = fake.url  # no case reaches Linear: the endpoint is always the fake
    e.update(extra)
    return e


_INPROC = helpers.inproc_runner(ROOT)


def cli(root, cwd, fake, *args, stdin=None, **kw):
    if root == ROOT:
        return _INPROC(cwd, "linear", *args, env=env(fake, **kw), input=stdin, replace_env=True)
    return subprocess.run([sys.executable, os.path.join(root, "bin", "fwx"), "linear"] + list(args), cwd=cwd,
                          env=env(fake, **kw), input=stdin, capture_output=True, text=True, timeout=60)


# --- the cases: each takes a Suite, the root of the tree to run, and the two toy repos ---------------------------------
def case_list(s, root, repo, bare):
    f = Fake()
    f.add_issue("TOY-1", labels=["factory"], state=("In Progress", "started"))
    f.add_issue("TOY-2", project="other-project", labels=["factory"])
    f.add_issue("TOY-3", labels=["review"])
    f.add_issue("TOY-4", labels=["toy-needs-help"], assignee=OWNER)
    r = cli(root, repo, f, "list", "--label", "factory")
    s.eq("list: exit 0", r.returncode, 0)
    s.ok("list: the pinned project's issue", "TOY-1" in r.stdout, "stdout %r" % r.stdout)
    s.ok("list: not another project's, not another label's", "TOY-2" not in r.stdout and "TOY-3" not in r.stdout,
         "stdout %r" % r.stdout)
    asked = [q["variables"] for q in f.requests if "project" in q["variables"]]
    s.ok("list: the query is fixed to the configured project", asked and all(a["project"] == "toy-project" for a in asked),
         "got %r" % asked)
    r = cli(root, repo, f, "list", "--label", "factory", "--json")
    s.eq("list --json: exit 0", r.returncode, 0)
    try:
        got = json.loads(r.stdout)
    except ValueError as e:
        s.ok("list --json is not JSON", False, str(e))
        got = []
    s.eq("list --json: the identifiers", [i["identifier"] for i in got], ["TOY-1"])
    if got:
        s.eq("list --json: the state with its type", got[0]["state"], {"name": "In Progress", "type": "started"})
        s.eq("list --json: the project", got[0]["project"], "toy-project")
        s.ok("list --json: labels, title, description, updatedAt",
             got[0]["labels"] == ["factory"] and got[0]["title"] and got[0]["description"] and got[0]["updatedAt"],
             "got %r" % got[0])
    r = cli(root, repo, f, "list", "--label", "needs-owner", "--json")
    try:
        got = json.loads(r.stdout)
    except ValueError:
        got = []
    s.eq("list: the neutral label is asked for, and comes back neutral", [i["labels"] for i in got], [["needs-owner"]])
    s.eq("list: the assignee is kept", [i["assignee"] for i in got], [OWNER])
    s.eq("list without --label: exit 2", cli(root, repo, f, "list").returncode, 2)
    f.close()


def case_waiting(s, root, repo, bare):
    f = Fake()
    f.add_issue("TOY-4", labels=["toy-needs-help"], ago=3600)
    f.add_issue("TOY-5", labels=["factory-review"], ago=60)
    f.add_issue("TOY-6", labels=["factory"])
    f.add_issue("OTH-1", project="other-project", labels=["factory-failed"])
    r = cli(root, repo, f, "list", "--waiting", "--json")
    s.eq("waiting --json: exit 0", r.returncode, 0)
    try:
        got = json.loads(r.stdout)
    except ValueError as e:
        s.ok("waiting --json is not JSON", False, str(e))
        got = {"count": None, "issues": []}
    s.eq("waiting --json: the count", got["count"], 2)
    s.eq("waiting --json: the issues, all of this project", sorted(i["identifier"] for i in got["issues"]), ["TOY-4", "TOY-5"])
    s.ok("waiting --json: updatedAt on each", all(i.get("updatedAt") for i in got["issues"]), "got %r" % got)
    r = cli(root, repo, f, "list", "--waiting")
    # The text names the project and the team of the workspace the key reached, and a key into a workspace without the
    # project is exit 2, not `0 waiting`. Seen red before the code:
    #   FAIL: waiting names its project and team: stdout '2 waiting\n...' (no project, no team)
    #   FAIL: a key into a workspace without the project: exit 0, stdout '0 waiting\n', want exit 2
    s.ok("waiting names its project and team", r.returncode == 0 and r.stdout.startswith("2 waiting in toy-project (team TOY)\n"),
         "stdout %r" % r.stdout)
    r = cli(root, bare, f, "--project", "nosuch-project", "list", "--waiting")
    s.ok("a key into a workspace without the project: exit 2, says so",
         r.returncode == 2 and "Linear has no project named 'nosuch-project'" in r.stderr and "0 waiting" not in r.stdout,
         "exit %d stdout %r stderr %r" % (r.returncode, r.stdout, r.stderr))
    f.close()


def case_open(s, root, repo, bare):
    # `list --open` is every issue of the project whose state is not completed or canceled, labelled or not.
    # Seen red before the code: FAIL: list --open: exit 0: got 2, want 0 (stderr: `list needs --label L and takes nothing else`)
    f = Fake()
    f.add_issue("TOY-1", labels=["factory"], state=("In Progress", "started"))
    f.add_issue("TOY-2", state=("Backlog", "backlog"))
    f.add_issue("TOY-3", labels=["review"], state=("Done", "completed"))
    f.add_issue("TOY-4", state=("Canceled", "canceled"))
    f.add_issue("TOY-5", state=("Todo", "unstarted"))
    f.add_issue("OTH-1", project="other-project", state=("Todo", "unstarted"))
    r = cli(root, repo, f, "list", "--open")
    s.eq("list --open: exit 0", r.returncode, 0)
    shown = [l.split()[0] for l in r.stdout.splitlines() if l.strip()]
    s.eq("list --open: the open issues of the project, labelled or not", sorted(shown), ["TOY-1", "TOY-2", "TOY-5"])
    r = cli(root, repo, f, "list", "--open", "--json")
    s.eq("list --open --json: exit 0", r.returncode, 0)
    try:
        got = json.loads(r.stdout)
    except ValueError as e:
        s.ok("list --open --json is not JSON", False, str(e))
        got = []
    s.eq("list --open --json: the identifiers", sorted(i["identifier"] for i in got), ["TOY-1", "TOY-2", "TOY-5"])
    s.eq("list --open --json: the state types", sorted(i["state"]["type"] for i in got), ["backlog", "started", "unstarted"])
    # a page with hasNextPage: the list is cut, so the command says so on stderr and still lists what it got
    # Seen red before the fake served it: FAIL: list --open with a next page: the warning names the cut: stderr ''
    f.more = True
    r = cli(root, repo, f, "list", "--open")
    s.eq("list --open with a next page: exit 0", r.returncode, 0)
    s.ok("list --open with a next page: the warning names the cut", "only the first 100 are listed" in r.stderr, "stderr %r" % r.stderr)
    s.ok("list --open with a next page: still lists the open issues", "TOY-1" in r.stdout, "stdout %r" % r.stdout)
    f.more = False
    r = cli(root, repo, f, "list", "--open")
    s.ok("list --open on one page: no warning", "only the first" not in r.stderr, "stderr %r" % r.stderr)
    before = len(f.requests)
    for args in (["list", "--open", "--label", "factory"], ["list", "--label", "factory", "--open"], ["list", "--open", "extra"],
                 ["list", "--open", "--waiting"]):
        r = cli(root, repo, f, *args)
        s.eq("%s: exit 2" % " ".join(args), r.returncode, 2)
    s.eq("the refused forms made no request", len(f.requests), before)
    r = cli(root, repo, f, "list", "--open", key=None)
    s.ok("list --open without a key: exit 2 with the key line", r.returncode == 2 and r.stderr.startswith("LINEAR_API_KEY is not set: "),
         "exit %d stderr %r" % (r.returncode, r.stderr))
    f.close()


def case_comment(s, root, repo, bare):
    f = Fake()
    f.add_issue("TOY-1", labels=["factory"])
    f.add_issue("OTH-1", project="other-project")
    first = cli(root, repo, f, "comment", "TOY-1", "--kind", "claim", stdin="picked up\nby a job\n")
    again = cli(root, repo, f, "comment", "TOY-1", "--kind", "claim", stdin="picked up\nby a job\n")
    s.eq("comment: exit 0", (first.returncode, again.returncode), (0, 0))
    s.ok("comment twice: the first creates, the second says it was there",
         first.stdout.startswith("commented") and again.stdout.startswith("already commented"),
         "stdout %r then %r" % (first.stdout, again.stdout))
    cs = f.issues["TOY-1"]["comments"]
    s.eq("comment twice: one comment on the issue", len(cs), 1)
    s.ok("comment: the mark is the first line, the body follows",
         cs and cs[0] == "<!-- fwx:claim -->\npicked up\nby a job\n", "got %r" % cs)
    # A body piped in as UTF-8 reaches Linear as written even where the console's code page (PYTHONIOENCODING, set on any OS) is not UTF-8.
    # Seen red on a head that reconfigured stdout and stderr only: FAIL: a UTF-8 body piped in reaches Linear as written: got 'cafÃ© â€” Ã±', want 'café — ñ'
    f8 = Fake()
    f8.add_issue("TOY-1", labels=["factory"])
    r = subprocess.run([sys.executable, os.path.join(root, "bin", "fwx"), "linear", "comment", "TOY-1", "--kind", "claim"], cwd=repo,
                       env=env(f8, PYTHONIOENCODING="cp1252"), input="café — ñ".encode("utf-8"), capture_output=True, timeout=60)
    got = f8.issues["TOY-1"]["comments"]
    s.eq("a UTF-8 body piped in reaches Linear as written", got[0].split("\n", 1)[-1] if got else got, "café — ñ")
    # Bytes that are not UTF-8 are read with replacement characters, never a traceback.
    # Seen red on a head that reconfigured stdin strictly: FAIL: non-UTF-8 bytes piped in: no traceback: UnicodeDecodeError ... 'utf-8' codec can't decode byte 0xff
    f9 = Fake()
    f9.add_issue("TOY-1", labels=["factory"])
    r = subprocess.run([sys.executable, os.path.join(root, "bin", "fwx"), "linear", "comment", "TOY-1", "--kind", "claim"], cwd=repo,
                       env=env(f9), input=b"bad \xff byte", capture_output=True, timeout=60)
    s.ok("non-UTF-8 bytes piped in: no traceback", b"Traceback" not in r.stderr, r.stderr.decode("utf-8", "replace"))
    got = f9.issues["TOY-1"]["comments"]
    s.eq("non-UTF-8 bytes piped in: the comment carries a replacement character", got[0].split("\n", 1)[-1] if got else got, "bad � byte")
    r = cli(root, repo, f, "comment", "TOY-1", "--kind", "claim", stdin="   \n")
    s.eq("comment with an empty body: exit 2", r.returncode, 2)
    s.eq("comment without --kind: exit 2", cli(root, repo, f, "comment", "TOY-1", stdin="x").returncode, 2)
    r = cli(root, repo, f, "comment", "OTH-1", "--kind", "claim", stdin="x")
    s.eq("comment on another project's issue: exit 2", r.returncode, 2)
    s.eq("comment on another project's issue: nothing written", f.issues["OTH-1"]["comments"], [])
    r = cli(root, repo, f, "comment", "TOY-999", "--kind", "claim", stdin="x")
    s.ok("comment on an issue that does not exist: exit 2, says so", r.returncode == 2 and ("no issue" in r.stderr.lower() or "could not find" in r.stderr.lower()), "exit %d stderr %r" % (r.returncode, r.stderr))
    f.close()


def case_create(s, root, repo, bare):
    f = Fake()
    two = [{"title": "first", "context": "c1", "expected": "e1"},
           {"title": "second", "context": "c2", "expected": "e2", "labels": ["mini-plan"]}]
    r = cli(root, repo, f, "new", "--template", "general", stdin=json.dumps(two))
    s.eq("create two: exit 0", r.returncode, 0)
    ids = [l.split()[0] for l in r.stdout.splitlines() if l.strip()]
    s.eq("create two: two identifiers", ids, ["TOY-101", "TOY-102"])
    sent = [m["variables"]["input"]["labelIds"] for m in f.mutations() if "issueCreate" in m["query"]]
    s.eq("create two: no label unless the issue carries it", sent, [[], ["lab-mini-plan"]])
    s.ok("create: the description is the template's, with the sections",
         f.issues.get("TOY-101", {}).get("description", "").startswith("## Context\n\nc1"),
         "got %r" % f.issues.get("TOY-101"))
    n = len(f.created)
    r = cli(root, repo, f, "new", "--template", "general", stdin=json.dumps(two))
    s.ok("create replayed: nothing new, said so", r.returncode == 0 and len(f.created) == n and "already there" in r.stdout,
         "exit %d, created %d, stdout %r" % (r.returncode, len(f.created), r.stdout))
    r = cli(root, repo, f, "new", "--template", "general", stdin=json.dumps({"title": "one", "context": "c", "expected": "e"}))
    s.ok("create one issue as an object", r.returncode == 0 and r.stdout.startswith("TOY-103"), "stdout %r" % r.stdout)
    r = cli(root, repo, f, "new", "--template", "general",
            stdin=json.dumps({"title": "entry", "context": "c", "expected": "e", "labels": ["factory", "needs-owner"]}))
    sent = [m["variables"]["input"]["labelIds"] for m in f.mutations() if "issueCreate" in m["query"]][-1]
    s.eq("create: the labels the issue names, by their Linear names", (r.returncode, sent),
         (0, ["lab-factory", "lab-toy-needs-help"]))
    n += 1
    for label, text in (("not JSON", "title: x"), ("empty", ""), ("a number", "3"),
                        ("an issue with no expected", json.dumps({"title": "t", "context": "c"}))):
        r = cli(root, repo, f, "new", "--template", "general", stdin=text)
        s.eq("create with stdin %s: exit 2" % label, r.returncode, 2)
    r = cli(root, repo, f, "new", "--template", "nope", stdin=json.dumps(two[0]))
    s.eq("create with an unknown template: exit 2", r.returncode, 2)
    s.eq("create refused: nothing more was created", len(f.created), n + 1)
    f.close()


def case_label(s, root, repo, bare):
    f = Fake()
    f.add_issue("TOY-1", labels=["factory", "toy-needs-help"])
    f.add_issue("OTH-1", project="other-project")
    r = cli(root, repo, f, "label", "TOY-1", "+factory-review", "-needs-owner")
    s.eq("label: exit 0", r.returncode, 0)
    s.eq("label: added and removed, by the Linear names", sorted(f.issues["TOY-1"]["labels"]), ["factory", "factory-review"])
    before = len(f.mutations())
    r = cli(root, repo, f, "label", "OTH-1", "+needs-owner")
    s.eq("label on another project's issue: exit 2", r.returncode, 2)
    s.ok("label on another project's issue: the message names the project", "other-project" in r.stderr, "stderr %r" % r.stderr)
    s.eq("label on another project's issue: no mutation", len(f.mutations()) - before, 0)
    for args in (["-factory"], ["-review"], ["+Bug"]):
        r = cli(root, repo, f, "label", "TOY-1", *args)
        s.eq("label %s (not ours to set or take): exit 2" % args[0], r.returncode, 2)
    s.eq("label with nothing to do: exit 2", cli(root, repo, f, "label", "TOY-1").returncode, 2)
    s.eq("label with a bare word: exit 2", cli(root, repo, f, "label", "TOY-1", "review").returncode, 2)
    f.close()


def case_no_key(s, root, repo, bare):
    f = Fake()
    f.add_issue("TOY-1", labels=["factory"])
    for label, kw in (("unset", {"key": None}), ("empty", {"key": ""})):
        r = cli(root, repo, f, "list", "--label", "factory", **kw)
        s.eq("no key (%s): exit 2" % label, r.returncode, 2)
        s.ok("no key (%s): says LINEAR_API_KEY is not set, with the fix" % label,
             r.stderr.startswith("LINEAR_API_KEY is not set: ") and "forge" in r.stderr, "stderr %r" % r.stderr)
        # the fix names the command that writes, as config.py's does (`forge sync` alone is a dry-run). Seen red on master:
        #   FAIL: no key (unset): the fix is `forge sync --apply --all`: stderr 'LINEAR_API_KEY is not set: ... (run `forge sync`); ...'
        s.ok("no key (%s): the fix is `forge sync --apply --all`" % label, "`forge sync --apply --all`" in r.stderr, "stderr %r" % r.stderr)
    r = cli(root, repo, f, "comment", "TOY-1", "--kind", "claim", stdin="x", key=None)
    s.eq("no key, a write: exit 2", r.returncode, 2)
    s.eq("no key: no request reached Linear", len(f.requests), 0)
    # Seen red before replace_env=True: inproc_runner merged clean_env() over os.environ, leaking LINEAR_API_KEY back:
    #   FAIL: no key (host env has LINEAR_API_KEY): exit 2: got 0, want 2
    #   FAIL: no key (host env has LINEAR_API_KEY): no request reached Linear: got 1, want 0
    prev = os.environ.get("LINEAR_API_KEY")
    os.environ["LINEAR_API_KEY"] = "leaked-host-key"
    try:
        r = cli(root, repo, f, "list", "--label", "factory", key=None)
        s.eq("no key (host env has LINEAR_API_KEY): exit 2", r.returncode, 2)
        s.ok("no key (host env has LINEAR_API_KEY): says LINEAR_API_KEY is not set",
             r.stderr.startswith("LINEAR_API_KEY is not set: "), "stderr %r" % r.stderr)
        s.eq("no key (host env has LINEAR_API_KEY): no request reached Linear", len(f.requests), 0)
    finally:
        if prev is None:
            os.environ.pop("LINEAR_API_KEY", None)
        else:
            os.environ["LINEAR_API_KEY"] = prev
    f.close()


def case_endpoint(s, root, repo, bare):
    f = Fake()
    f.add_issue("TOY-1", labels=["factory"])
    ok = cli(root, repo, f, "list", "--label", "factory")
    s.ok("the loopback override is read: the fake answered", ok.returncode == 0 and f.requests, "exit %d" % ok.returncode)
    s.eq("the key goes as the bare authorization header", {q["auth"] for q in f.requests}, {"key-123"})
    f.requests.clear()
    for label, url in (("localhost", "http://localhost:%d/graphql" % f.port),
                       ("127.0.0.2", "http://127.0.0.2:%d/graphql" % f.port)):
        r = subprocess.run([sys.executable, os.path.join(root, "bin", "fwx"), "linear", "list", "--label", "factory"],
                           cwd=repo, env=env(None, FWX_LINEAR_ENDPOINT=url), capture_output=True, text=True, timeout=60)
        s.eq("endpoint %s: exit 2" % label, r.returncode, 2)
        s.ok("endpoint %s: the message names 127.0.0.1" % label, "127.0.0.1" in r.stderr, "stderr %r" % r.stderr)
        s.eq("endpoint %s: no request reached it" % label, len(f.requests), 0)
    f.close()


def case_project(s, root, repo, bare):
    f = Fake()
    f.add_issue("TOY-1", labels=["factory"])
    f.add_issue("OTH-1", project="other-project", labels=["factory"])
    r = cli(root, repo, f, "--project", "toy-project", "list", "--label", "factory")
    s.ok("--project the same as the configured one: accepted", r.returncode == 0 and "TOY-1" in r.stdout, "exit %d" % r.returncode)
    f.requests.clear()
    r = cli(root, repo, f, "--project", "other-project", "list", "--label", "factory")
    s.eq("--project other-project: exit 2", r.returncode, 2)
    s.ok("--project other-project: the message names both", "other-project" in r.stderr and "toy-project" in r.stderr,
         "stderr %r" % r.stderr)
    s.eq("--project other-project: no request", len(f.requests), 0)
    r = cli(root, bare, f, "list", "--label", "factory")
    s.ok("no .claude/fwx.json and no --project: exit 2, says so", r.returncode == 2 and "--project" in r.stderr,
         "exit %d stderr %r" % (r.returncode, r.stderr))
    r = cli(root, bare, f, "--project", "toy-project", "list", "--label", "factory")
    s.ok("no .claude/fwx.json, --project: accepted", r.returncode == 0 and "TOY-1" in r.stdout, "exit %d" % r.returncode)
    f.close()


def case_project_ensure(s, root, repo, bare):
    # `fwx linear project ensure NAME` makes the Linear project in the configured team (linear.team of .claude/fwx.json) when
    # Linear has none by that name, and says it exists when it has; a second run changes nothing. Seen red before the code:
    #   FAIL: project ensure: exit 0: got 2, want 0   (stderr: `fwx linear: unknown subcommand 'project'`)
    sited = helpers.toy_repo({".claude/fwx.json": json.dumps(dict(CFG, linear={"labels": {}, "team": "TOY"})), "README": "toy\n"})
    f = Fake()
    r = cli(root, sited, f, "project", "ensure", "new-project")
    s.eq("project ensure: exit 0", r.returncode, 0)
    s.ok("project ensure: made in the configured team", f.projects.get("new-project", {}).get("teams") == [{"id": "t1", "key": "TOY"}],
         "projects %r" % f.projects.get("new-project"))
    s.ok("project ensure: says created", "created" in r.stdout and "new-project" in r.stdout, "stdout %r" % r.stdout)
    f.requests.clear()
    r = cli(root, sited, f, "project", "ensure", "new-project")
    s.eq("project ensure, again: exit 0", r.returncode, 0)
    s.ok("project ensure, again: says it exists", "exists" in r.stdout, "stdout %r" % r.stdout)
    s.eq("project ensure, again: nothing written", len(f.mutations()), 0)
    r = cli(root, sited, f, "project", "ensure", "toy-project")
    s.ok("project ensure of a project that is there: exists, nothing written", r.returncode == 0 and "exists" in r.stdout and not f.mutations(),
         "exit %d stdout %r" % (r.returncode, r.stdout))
    r = cli(root, repo, f, "project", "ensure", "another")
    s.ok("project ensure without linear.team: exit 2 naming linear.team, nothing written",
         r.returncode == 2 and "linear.team" in r.stderr and "another" not in f.projects, "exit %d stderr %r" % (r.returncode, r.stderr))
    for args in (["project"], ["project", "ensure"], ["project", "drop", "x"], ["project", "ensure", "a", "b"]):
        s.eq("usage %r: exit 2" % (args,), cli(root, sited, f, *args).returncode, 2)
    f.close()


def case_failures(s, root, repo, bare):
    port = helpers.free_port()
    e = env(None, FWX_LINEAR_ENDPOINT="http://127.0.0.1:%d/graphql" % port)
    r = subprocess.run([sys.executable, os.path.join(root, "bin", "fwx"), "linear", "list", "--label", "factory"],
                       cwd=repo, env=e, capture_output=True, text=True, timeout=60)
    s.ok("Linear unreachable: exit 1, says so", r.returncode == 1 and "cannot reach" in r.stderr, "exit %d stderr %r" % (r.returncode, r.stderr))
    f = Fake()
    for args in ([], ["nope"], ["list", "--label", "factory", "extra"], ["list", "--waiting", "--bogus"], ["--project"]):
        r = cli(root, repo, f, *args)
        s.eq("usage %r: exit 2" % (args,), r.returncode, 2)
    # The usage and the refusals name the verbs of the grammar (`list --waiting`, `new`), not the ones that now exit 2 (`waiting`, `create`).
    # Seen red with the old text: FAIL: the usage of `fwx linear list` names `list --waiting` and `new --template`: ...
    # `fwx linear [--project NAME] waiting [--json]` ... `create --template T`
    r = cli(root, repo, f, "list")
    s.ok("the usage of `fwx linear list` names `list --waiting` and `new --template`",
         "linear [--project NAME] list --waiting" in r.stderr and "linear [--project NAME] new --template" in r.stderr, r.stderr)
    s.ok("the usage names no verb that now exits 2", " waiting [--json]" not in r.stderr.replace("list --waiting [--json]", "")
         and "] create " not in r.stderr, r.stderr)
    for argv, old_word in ((["new"], "linear: create needs"), (["list", "--waiting", "x"], "linear: waiting takes")):
        r = cli(root, repo, f, *argv)
        s.ok("`fwx linear %s`: the refusal does not say `%s`" % (" ".join(argv), old_word), r.returncode == 2 and old_word not in r.stderr, r.stderr)
    r = cli(root, repo, f, "--help")
    s.ok("--help: exit 0, the usage on stdout", r.returncode == 0 and "usage: fwx linear" in r.stdout, "exit %d" % r.returncode)
    s.eq("usage and help made no request", len(f.requests), 0)
    f.close()
    r = helpers.fwx(repo, "help")
    s.ok("fwx lists linear", any(l.split()[:2] == ["fwx", "linear"] for l in r.stdout.splitlines()), "stdout %r" % r.stdout)


class CloseFake(Fake):
    """The Fake plus what `close` asks: the issue's team and state, the team's workflow states (with a Duplicate state of type
    `duplicate`, as Linear's own teams have), a relation, a state update."""

    def __init__(self):
        Fake.__init__(self)
        self.states = [{"id": "st-%d" % n, "name": name, "type": kind, "position": pos}
                       for n, (name, kind, pos) in enumerate((("Todo", "unstarted", 1), ("Closed", "completed", 5),
                                                              ("Done", "completed", 7), ("Canceled", "canceled", 3),
                                                              ("Duplicate", "duplicate", 4)))]
        self.relations = []
        self.dup_moves = True  # Linear closes the source of a duplicate relation into the team's duplicate state

    def answer(self, query, v):
        if "issueRelationCreate" in query:
            self.relations.append(v["input"])
            if v["input"]["type"] == "duplicate" and self.dup_moves:
                st = next(n for n in self.states if n["type"] == "duplicate")
                self.find(v["input"]["issueId"])["state"] = {"name": st["name"], "type": st["type"]}
            return {"data": {"issueRelationCreate": {"success": True}}}
        if "workflowStates(" in query:
            return {"data": {"workflowStates": {"nodes": [n for n in self.states if n["type"] == v["type"]]}}}
        if "issueUpdate" in query and "stateId" in v["input"]:
            st = next(n for n in self.states if n["id"] == v["input"]["stateId"])
            self.find(v["id"])["state"] = {"name": st["name"], "type": st["type"]}
            return {"data": {"issueUpdate": {"success": True}}}
        out = Fake.answer(self, query, v)
        if "issue(" in query and "team {" in query and out.get("data", {}).get("issue"):
            out["data"]["issue"]["team"] = {"id": "t1"}
        return out


def case_close(s, root, repo, bare):
    # Seen red on master (no `close` verb): `fwx linear close TOY-1` exited 2 with `unknown subcommand 'close'`:
    #   FAIL: close: exit 0: got 2, want 0
    #   FAIL: close: says `TOY-1 closed: Done`: stdout ''
    f = CloseFake()
    for k in ("TOY-1", "TOY-2", "TOY-3", "TOY-4"):
        f.add_issue(k, labels=["factory"], state=("In Progress", "started"))
    f.add_issue("TOY-5", state=("Canceled", "canceled"))
    f.add_issue("OTH-1", project="other-project", state=("Todo", "unstarted"))
    r = cli(root, repo, f, "close", "TOY-1")
    s.eq("close: exit 0", r.returncode, 0)
    s.eq("close: says TOY-1 closed: Done (the one named Done, not the lowest position)", r.stdout, "TOY-1 closed: Done\n")
    s.eq("close: the issue is in the completed state", f.issues["TOY-1"]["state"], {"name": "Done", "type": "completed"})
    s.eq("close: one update, to the state's id", [m["variables"].get("input") for m in f.mutations()], [{"stateId": "st-2"}])
    r = cli(root, repo, f, "close", "TOY-2", "--canceled")
    s.ok("close --canceled: exit 0, one line", r.returncode == 0 and r.stdout == "TOY-2 closed: Canceled\n", "exit %d %r" % (r.returncode, r.stdout))
    s.eq("close --canceled: the canceled state", f.issues["TOY-2"]["state"], {"name": "Canceled", "type": "canceled"})
    f.requests.clear()
    r = cli(root, repo, f, "close", "TOY-3", "--duplicate-of", "TOY-4")
    s.ok("close --duplicate-of: exit 0, one line", r.returncode == 0 and r.stdout == "TOY-3 closed: duplicate of TOY-4 (Duplicate)\n",
         "exit %d %r stderr %r" % (r.returncode, r.stdout, r.stderr))
    s.eq("close --duplicate-of: a duplicate relation from TOY-3 to TOY-4",
         [(x["issueId"], x["relatedIssueId"], x["type"]) for x in f.relations], [("uuid-TOY-3", "uuid-TOY-4", "duplicate")])
    s.eq("close --duplicate-of: the issue is in the team's Duplicate state", f.issues["TOY-3"]["state"],
         {"name": "Duplicate", "type": "duplicate"})
    s.eq("close --duplicate-of: TOY-4 is left open", f.issues["TOY-4"]["state"]["type"], "started")
    # no mutation other than the relation and the state update: no delete, no archive, no label or comment
    names = sorted(r["query"].split("{")[1].split("(")[0].strip() for r in f.mutations())
    s.eq("close --duplicate-of: only issueRelationCreate was sent, no state update (Linear closes the source itself)", names,
         ["issueRelationCreate"])
    s.ok("close: no query anywhere says delete or archive", not any(w in q["query"].lower() for q in f.requests
         for w in ("delete", "archive", "trash")), "requests %r" % [q["query"] for q in f.requests])
    s.ok("close: the updates only set stateId", all(list(m["variables"]["input"]) == ["stateId"] for m in f.mutations()
         if "issueUpdate" in m["query"]), "got %r" % [m["variables"] for m in f.mutations()])
    # an already closed issue: a no-op line, exit 0, no mutation
    before = len(f.mutations())
    for argv in (["TOY-5"], ["TOY-1"], ["TOY-1", "--duplicate-of", "TOY-4"]):
        r = cli(root, repo, f, "close", *argv)
        s.ok("close %s on a closed issue: exit 0, says already closed" % " ".join(argv),
             r.returncode == 0 and r.stdout.startswith("%s already closed: " % argv[0])
             and r.stdout.rstrip().endswith("; no duplicate link made") == ("--duplicate-of" in argv), "exit %d %r" % (r.returncode, r.stdout))
    s.eq("close on a closed issue: no mutation", len(f.mutations()) - before, 0)
    # another project's issue, as the target or as the duplicate's original: exit 2, one line, no mutation
    for argv in (["OTH-1"], ["TOY-4", "--duplicate-of", "OTH-1"]):
        r = cli(root, repo, f, "close", *argv)
        s.eq("close %s: exit 2" % " ".join(argv), r.returncode, 2)
        s.ok("close %s: names the other project" % " ".join(argv), "other-project" in r.stderr, "stderr %r" % r.stderr)
        s.eq("close %s: no mutation" % " ".join(argv), len(f.mutations()) - before, 0)
    s.eq("close: the other project's issue is untouched", f.issues["OTH-1"]["state"]["type"], "unstarted")
    # usage: no issue, both flags, itself as the original, an issue that is not there
    for argv in ([], ["TOY-4", "--canceled", "--duplicate-of", "TOY-1"], ["TOY-4", "--duplicate-of", "TOY-4"], ["TOY-4", "x"],
                 ["TOY-9"], ["TOY-4", "--duplicate-of"]):
        r = cli(root, repo, f, "close", *argv)
        s.eq("close %r: exit 2" % (argv,), r.returncode, 2)
    s.eq("close: a refused request made no mutation", len(f.mutations()) - before, 0)
    s.eq("close: TOY-4 still open after the refusals", f.issues["TOY-4"]["state"]["type"], "started")
    f.close()


def case_close_duplicate_type(s, root, repo, bare):
    # Linear has a workflow state TYPE `duplicate` (a team's Duplicate state, system managed): an issue in it is closed, `list --open`
    # leaves it out, and a duplicate relation (issueRelationCreate, type duplicate) closes the source into it by itself, so
    # `--duplicate-of` sends no state update and reads the state back.
    # Seen red with CLOSED = (completed, canceled) and `--duplicate-of` sending the relation then a stateId update to Canceled:
    #   FAIL: list --open leaves out an issue of type duplicate: got ['TOY-1', 'TOY-2', 'TOY-3', 'TOY-4', 'TOY-5'], want ['TOY-1', 'TOY-3', 'TOY-4', 'TOY-5']
    #   FAIL: close --duplicate-of: the issue ends in Duplicate: got {'name': 'Canceled', 'type': 'canceled'}, want {'name': 'Duplicate', 'type': 'duplicate'}
    #   FAIL: close --duplicate-of: no issueUpdate was sent: got ['issueRelationCreate', 'issueUpdate'], want ['issueRelationCreate']
    #   FAIL: close on an issue of type duplicate: says already closed: exit 0 'TOY-2 closed: Done\n'
    f = CloseFake()
    f.add_issue("TOY-1", state=("In Progress", "started"))
    f.add_issue("TOY-2", state=("Duplicate", "duplicate"))
    f.add_issue("TOY-3", state=("In Progress", "started"))
    f.add_issue("TOY-4", state=("Todo", "unstarted"))
    f.add_issue("TOY-5", state=("In Progress", "started"))
    r = cli(root, repo, f, "list", "--open")
    shown = sorted(l.split()[0] for l in r.stdout.splitlines() if l.strip())
    s.eq("list --open leaves out an issue of type duplicate", shown, ["TOY-1", "TOY-3", "TOY-4", "TOY-5"])
    r = cli(root, repo, f, "close", "TOY-3", "--duplicate-of", "TOY-1")
    s.ok("close --duplicate-of: exit 0, the state read back in the line",
         r.returncode == 0 and r.stdout == "TOY-3 closed: duplicate of TOY-1 (Duplicate)\n", "exit %d %r stderr %r" % (r.returncode, r.stdout, r.stderr))
    s.eq("close --duplicate-of: the issue ends in Duplicate", f.issues["TOY-3"]["state"], {"name": "Duplicate", "type": "duplicate"})
    s.eq("close --duplicate-of: no issueUpdate was sent", [m["query"].split("{")[1].split("(")[0].strip() for m in f.mutations()],
         ["issueRelationCreate"])
    before = len(f.mutations())
    r = cli(root, repo, f, "close", "TOY-2")
    s.ok("close on an issue of type duplicate: says already closed",
         r.returncode == 0 and r.stdout == "TOY-2 already closed: Duplicate\n", "exit %d %r" % (r.returncode, r.stdout))
    r = cli(root, repo, f, "close", "TOY-2", "--duplicate-of", "TOY-1")
    s.ok("close --duplicate-of on a closed issue: says no duplicate link was made",
         r.returncode == 0 and r.stdout == "TOY-2 already closed: Duplicate; no duplicate link made\n", "exit %d %r" % (r.returncode, r.stdout))
    s.eq("close on an issue of type duplicate: no mutation", len(f.mutations()) - before, 0)
    # a relation that did not close the source (nothing moved it): the command says so, exit 1, not a closed line
    f.dup_moves = False
    r = cli(root, repo, f, "close", "TOY-5", "--duplicate-of", "TOY-1")
    s.ok("close --duplicate-of that left the issue open: exit 1, names the state it is in",
         r.returncode == 1 and "still in the state In Progress" in r.stderr and "closed:" not in r.stdout, "exit %d %r %r" % (r.returncode, r.stdout, r.stderr))
    f.close()


def case_phase(s, root, repo, bare):
    # A phase is a label `phase:<milestone>-<NN>` in the Phase group, checked against .fwx/milestones/<m>/phases/<NN>-*:
    # `new --phase v2/14` (or a `phase` field), `label ISSUE +phase:v2-14`, `list --phase v2/14`.
    # Seen red before the command knew it: FAIL: new --phase: exit 0: got 2, want 0
    #   (stderr: `new needs --template T and takes nothing else`), and `list --phase v2/14`: `list needs --label L ...`
    helpers.write(repo, ".fwx/milestones/v2/phases/14-toy-phase/context.md", "toy\n")
    f = Fake()
    f.labels += [{"id": "lab-Phase", "name": "Phase", "team": {"id": "t1"}, "isGroup": True},
                 {"id": "lab-phase:v2-14", "name": "phase:v2-14", "team": {"id": "t1"}, "parent": {"id": "lab-Phase"}},
                 {"id": "lab-phase:to-place", "name": "phase:to-place", "team": {"id": "t1"}, "parent": {"id": "lab-Phase"}}]
    two = [{"title": "first", "context": "c1", "expected": "e1"},
           {"title": "second", "context": "c2", "expected": "e2", "phase": "to-place"}]
    r = cli(root, repo, f, "new", "--template", "general", "--phase", "v2/14", stdin=json.dumps(two))
    s.eq("new --phase: exit 0", r.returncode, 0)
    sent = [m["variables"]["input"]["labelIds"] for m in f.mutations() if "issueCreate" in m["query"]]
    s.eq("new --phase: the batch's phase, and the issue's own over it", sent, [["lab-phase:v2-14"], ["lab-phase:to-place"]])
    n = len(f.created)
    r = cli(root, repo, f, "new", "--template", "general", "--phase", "v2/99",
            stdin=json.dumps({"title": "third", "context": "c", "expected": "e"}))
    s.ok("new --phase of a phase with no folder: exit 2 naming the phases it knows",
         r.returncode == 2 and "phase:v2-14" in r.stderr, "exit %d, stderr %r" % (r.returncode, r.stderr))
    s.eq("new --phase of a phase with no folder: nothing created", len(f.created), n)
    f.add_issue("TOY-1", labels=["factory"])
    f.add_issue("TOY-2", labels=["factory"])
    r = cli(root, repo, f, "label", "TOY-1", "+phase:v2-14")
    s.eq("label +phase: exit 0 and the issue carries it", (r.returncode, sorted(f.issues["TOY-1"]["labels"])),
         (0, ["factory", "phase:v2-14"]))
    r = cli(root, repo, f, "label", "TOY-2", "+phase:v2-99")
    s.ok("label +phase of a phase with no folder: exit 2 naming the phases it knows",
         r.returncode == 2 and "phase:v2-14" in r.stderr, "exit %d, stderr %r" % (r.returncode, r.stderr))
    r = cli(root, repo, f, "list", "--phase", "v2/14", "--json")
    try:
        got = json.loads(r.stdout)
    except ValueError:
        got = None
    s.eq("list --phase: the issues of that phase only", (r.returncode, [i["identifier"] for i in got or []]), (0, ["TOY-1"]))
    r = cli(root, repo, f, "list", "--phase", "v2/14", "--label", "factory")
    s.eq("list --phase with --label: exit 2", r.returncode, 2)
    # review fix (PR 400): list --phase checks the phase like new does, and v1/8 means folder 08. Red before:
    #   FAIL: list --phase v2/1 with no such folder: exit 2 naming the phases it knows: exit 0, stderr ''
    r = cli(root, repo, f, "list", "--phase", "v2/1")
    s.ok("list --phase v2/1 with no such folder: exit 2 naming the phases it knows",
         r.returncode == 2 and "phase:v2-14" in r.stderr, "exit %d, stderr %r" % (r.returncode, r.stderr))
    helpers.write(repo, ".fwx/milestones/v1/phases/08-x/context.md", "toy\n")
    f.labels.append({"id": "lab-phase:v1-08", "name": "phase:v1-08", "team": {"id": "t1"}, "parent": {"id": "lab-Phase"}})
    f.add_issue("TOY-3", labels=["phase:v1-08"])
    for spelled in ("v1/8", "v1/08"):
        r = cli(root, repo, f, "list", "--phase", spelled, "--json")
        try:
            got = [i["identifier"] for i in json.loads(r.stdout)]
        except ValueError:
            got = None
        s.eq("list --phase %s finds folder 08's issues" % spelled, (r.returncode, got), (0, ["TOY-3"]))
    r = cli(root, repo, f, "list", "--phase", "nonsense")
    s.eq("list --phase nonsense: exit 2", r.returncode, 2)
    f.close()


CASES = [case_list, case_waiting, case_open, case_comment, case_create, case_label, case_no_key, case_endpoint, case_project, case_project_ensure,
         case_failures, case_close, case_close_duplicate_type, case_phase]


def main():
    s = helpers.Suite()
    repo = helpers.toy_repo({".claude/fwx.json": json.dumps(CFG), "README": "toy\n"})
    bare = helpers.toy_repo()
    for case in CASES:
        case(s, ROOT, repo, bare)
    s.done()


if __name__ == "__main__":
    main()
