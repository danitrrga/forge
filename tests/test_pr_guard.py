#!/usr/bin/env python3
"""15.2 T1: `plasma guard`, the setup of the PR guard in each repository whose own settings ask for it (plasma/guard.py).

A fake GitHub (Hub) answers the `gh` callable the guard takes, in a world of toy git repositories; nothing real is touched.
Cases:
  find     which repositories are guarded: a project with framework and the flag; a plugin folder that is its own git repository
           with a github.com origin and a committed flag; not a plugin inside its parent's repository, an uncommitted flag, a
           project without framework or with the flag off; two projects on one origin counted once; a repository the owner is
           not admin of is skipped by name; a project folder not on this machine is listed as not looked at.
  stages   the active ruleset with a pull_request rule is updated in place whatever its name, keeping its checks; none: one is
           created from the engine's body; one with no pull_request rule is left alone; allow_auto_merge on; stage 2 only after
           a `Review gate` status by github-actions[bot] on a recent PR (closed counts, a bounded page of pulls?state=all);
           All checks only where a check run of that name reported on the default branch's head; a second apply changes nothing.
  pr       the guard PR on plasma/pr-guard through the API, reused while open, no working tree touched; one pin in `uses:` and
           in the input, `<provider's slug>/<workflow>@<pin>`; the catalogue (own or the provider's default, plus tracked
           protected paths no tag holds at critical, plus owner_merges for a production branch); none for plasma's own
           repository nor the provider's; actionlint and zizmor when on PATH.
  provider the gate provider is the installed plugin whose manifest has a `gate` section, found by that and never by a name; its
           slug and pin are the plugin's recorded pin (never `git log` of a branch); the gate's file list is the import closure
           of its script inside its tree plus the workflow and the default catalogue; no write from a checkout that is not the
           installed one; plasma sync and the session start call no gh.
Seen failing first, on the tree before plasma/guard.py existed: `ModuleNotFoundError: No module named 'plasma.guard'` (the suite
imports it at the top). The red messages each case names were written from the task's alternatives: a guard reading only
config/projects is `plugin repository with its own flag not guarded: got ['proj-a'], want [...]`; one keyed by project `one
repository counted twice`; one rebuilding the checks `required checks after apply: ['Review gate'], want ['All checks', 'Review gate']`.
Negative controls are inside the cases (a status by another login, a PR with no gate status, a repository without the flag, a
ruleset without pull_request, a gh that logs, may_write true): each one makes the opposite assertion."""
import ast
import base64
import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import fakebin  # noqa: E402
import sandbox  # noqa: E402

sys.path.insert(0, sandbox.PLASMA)
from plasma import cli, guard, lib, plugins  # noqa: E402

# This suite runs from a linked worktree, which lib.may_write refuses; the cases that apply need it open, and case_writes closes it.
ALLOW = lambda: (True, "")  # noqa: E731
lib.may_write = ALLOW

fails = []
checks = [0]


def check(cond, msg):
    checks[0] += 1
    if not cond:
        fails.append(msg)
        print("FAIL " + msg)


def git(cwd, *args):
    return sandbox.git(cwd, *args)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def commit(path, message="c"):
    git(path, "add", "-A")
    env = dict(sandbox.GIT_ENV, PATH=os.environ["PATH"], GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")
    for k in ("HOME", "SYSTEMROOT"):
        if k in os.environ:
            env[k] = os.environ[k]
    r = subprocess.run(["git", "-C", path, "commit", "-q", "-m", message], capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stderr
    return subprocess.run(["git", "-C", path, "rev-parse", "HEAD"], capture_output=True, text=True, env=env).stdout.strip()


def repo(path, origin=None, branch="main"):
    os.makedirs(path, exist_ok=True)
    git(path, "init", "-q", "-b", branch)
    if origin:
        git(path, "remote", "add", "origin", origin)
    return path


# ------------------------------------------------------------------------------------------------------------------ the fake GitHub

class Hub:
    """The REST calls the guard makes, answered from a dict per repository; every call is recorded in .calls."""

    def __init__(self):
        self.repos = {}
        self.calls = []
        self.pulls_queries = []

    def add(self, slug, admin=True, default="main", **kw):
        r = {"admin": admin, "allow_auto_merge": False, "default": default, "rulesets": {}, "next": 100,
             "files": {default: {}}, "branches": {default: "sha-" + default}, "prs": [], "statuses": {}, "check_runs": {},
             "private": False, "policies": {}}
        r.update(kw)
        self.repos[slug] = r
        return r

    def ruleset(self, slug, name, rules, checks=None, bypass=(), enforcement="active", include=("~DEFAULT_BRANCH",)):
        r = self.repos[slug]
        r["next"] += 1
        rs = {"id": r["next"], "name": name, "target": "branch", "enforcement": enforcement,
              "conditions": {"ref_name": {"include": list(include), "exclude": []}},
              "rules": [{"type": t} if t != "pull_request" else
                        {"type": "pull_request", "parameters": {"required_approving_review_count": 0}} for t in rules],
              "bypass_actors": list(bypass), "source": slug, "created_at": "x"}
        if checks is not None:
            rs["rules"].append({"type": "required_status_checks",
                                "parameters": {"required_status_checks": checks, "strict_required_status_checks_policy": False}})
        r["rulesets"][rs["id"]] = rs
        return rs

    def policy(self, slug, events=("pull_request_target", "issue_comment", "workflow_call"), include=(".github/workflows/review-gate.yml",),
               enforcement="active", name="a policy", exclude=(), conditions=True):
        """An Actions policy as the real API holds it: `rules` with a restrict_action_events rule, `conditions.workflow_path`."""
        r = self.repos[slug]
        r["next"] += 1
        r["policies"][r["next"]] = {"id": r["next"], "name": name, "target": "actions", "source_type": "Repository", "source": slug,
                                    "enforcement": enforcement, "conditions": {"workflow_path": {"include": list(include), "exclude": list(exclude)}} if conditions else {},
                                    "rules": [{"type": "restrict_action_events", "parameters": {"allowed_events": list(events)}}]}
        return r["policies"][r["next"]]

    def __call__(self, method, path, body=None):
        self.calls.append((method, path, body))
        route, _, query = path.partition("?")
        q = dict(p.split("=", 1) for p in query.split("&") if "=" in p)
        parts = route.split("/")
        if parts[0] != "repos" or len(parts) < 3 or "/".join(parts[1:3]) not in self.repos:
            raise guard.GhError(404, "Not Found")
        slug = "/".join(parts[1:3])
        r = self.repos[slug]
        rest = parts[3:]
        if not rest:
            if method == "PATCH":
                r.update({k: v for k, v in body.items() if k == "allow_auto_merge"})
            return {"allow_auto_merge": r["allow_auto_merge"], "default_branch": r["default"], "permissions": {"admin": r["admin"]},
                    "private": r["private"]}
        if rest[0] == "actions" and rest[1:2] == ["policies"]:
            if rest[2:] == []:
                if method == "GET":  # an organisation's policy is listed unless has_parents=false, and 30 is the page
                    assert q.get("has_parents") == "false" and q.get("per_page") == "100", "fake hub: the policies list needs has_parents=false and per_page=100: %s" % path
                if method == "POST":
                    assert not r["private"], "fake hub: a policy was created on a private repository"
                    if set(body) - {"name", "enforcement", "conditions", "rules"}:  # the documented fields only
                        raise guard.GhError(422, "HTTP 422: Invalid request: unknown keys %s" % sorted(set(body) - {"name", "enforcement", "conditions", "rules"}))
                    r["next"] += 1
                    r["policies"][r["next"]] = dict(body, id=r["next"], target="actions", source=slug, source_type="Repository")
                    return {"id": r["next"]}
                # the list names each policy and leaves its rules out, as the real one does
                return {"total_count": len(r["policies"]), "policies": [
                    {k: x[k] for k in ("id", "name", "target", "source_type", "source", "enforcement")} for x in r["policies"].values()]}
            return json.loads(json.dumps(r["policies"][int(rest[2])]))
        if rest == ["rulesets"]:
            if method == "POST":
                r["next"] += 1
                r["rulesets"][r["next"]] = dict(body, id=r["next"])
                return {"id": r["next"]}
            return [{"id": i, "name": x["name"], "target": x["target"], "enforcement": x["enforcement"]} for i, x in r["rulesets"].items()]
        if rest[0] == "rulesets":
            i = int(rest[1])
            if method == "PUT":
                r["rulesets"][i] = dict(r["rulesets"][i], **body)
            return json.loads(json.dumps(r["rulesets"][i]))
        if rest == ["pulls"]:
            if method == "POST":
                r["next"] += 1
                sha = r["branches"][body["head"]]
                # GitHub writes the owner its own way, whatever case the URL of the clone has: here in upper case
                pr = {"number": r["next"], "state": "open", "head": {"ref": body["head"], "label": slug.split("/")[0].upper() + ":" + body["head"], "sha": sha},
                      "base": {"ref": body["base"]}}
                r["prs"].insert(0, pr)
                return pr
            self.pulls_queries.append(q)
            out = [p for p in r["prs"] if q.get("state", "open") in ("all", p["state"])]
            if "head" in q:
                out = [p for p in out if q["head"].endswith(":" + p["head"]["ref"])]
            return out[:int(q.get("per_page", 30))]
        if rest[0] == "commits" and rest[2] == "statuses":
            return r["statuses"].get(rest[1], [])
        if rest[0] == "commits" and rest[2] == "check-runs":
            return {"check_runs": [{"name": n, "app": {"id": 15368}} for n in r["check_runs"].get(rest[1], [])]}
        if rest[0] == "branches":
            return {"commit": {"sha": r["branches"][rest[1]]}}
        if rest[:2] == ["git", "ref"]:
            b = "/".join(rest[3:])
            if b not in r["branches"]:
                raise guard.GhError(404, "Not Found")
            return {"object": {"sha": r["branches"][b]}}
        if rest[:3] == ["git", "refs", "heads"] and method == "PATCH":
            b = "/".join(rest[3:])
            assert b in r["branches"] and body.get("force") is True, "fake hub: a ref update needs an existing branch and force"
            r["branches"][b] = body["sha"]
            r["files"][b] = dict(r["files"][[k for k, v in r["branches"].items() if v == body["sha"] and k != b][0]])
            return {}
        if rest == ["git", "refs"]:
            b = body["ref"][len("refs/heads/"):]
            r["branches"][b] = body["sha"]
            r["files"][b] = dict(r["files"][r["default"]])
            return {}
        if rest[0] == "contents":
            f = "/".join(rest[1:])
            ref = q.get("ref") or (body or {}).get("branch") or r["default"]
            if method == "PUT":
                r["files"][ref][f] = base64.b64decode(body["content"]).decode("utf-8")
                return {}
            if f not in r["files"].get(ref, {}):
                raise guard.GhError(404, "Not Found")
            text = r["files"][ref][f]
            return {"content": base64.b64encode(text.encode("utf-8")).decode("ascii"), "encoding": "base64", "sha": "blob-%d" % len(text)}
        raise AssertionError("fake hub: unrouted %s %s" % (method, path))

    def writes(self):
        return [c for c in self.calls if c[0] != "GET"]


# ------------------------------------------------------------------------------------------------------------------ the toy engine

def engine(top, origin="https://github.com/eng/plasma.git"):
    """A checkout of plasma with origin/main at its tip (plasma's own repository runs the provider's gate by a caller of its own, so it holds
    no gate file): (path, sha of its commit)."""
    e = repo(os.path.join(top, "engine"), origin)
    write(os.path.join(e, "README.md"), "x\n")
    sha = commit(e, "first")
    git(e, "update-ref", "refs/remotes/origin/main", sha)
    git(e, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
    return e, sha


PROVIDER = "gatekeeper"  # a name no code of the engine knows: the provider is found by its manifest's `gate` section
PIN = "c" * 40  # the plugin's recorded pin: no commit of any toy repository has this sha
PROVIDER_SLUG = "prov/gates"
GATE = {"workflow": ".github/workflows/review-gate.yml", "script": "gate/review_gate.py", "catalogue": "data/tags.default.json", "lib": "lib"}
TOY_GATE = os.path.join(sandbox.PLASMA, "tests", "fixtures", "toy-gate")  # the provider's tree: a workflow with workflow_call, a script, the default catalogue, the catalogue code
GATE_TREE = {rel: rel for rel in (".github/workflows/review-gate.yml", "gate/review_gate.py", "data/tags.default.json", "lib/gatelib/__init__.py",
                                  "lib/gatelib/core/__init__.py", "lib/gatelib/core/tags.py", "lib/gatelib/core/globs.py")}
PINS = {}


def provider_plugin(top, name=PROVIDER, gate=None, tree=None):
    """The plugin folder of a gate provider under top/plugins, with its manifest; not a git repository."""
    home = os.path.join(top, "plugins", name)
    for rel, src in (tree or GATE_TREE).items():
        write(os.path.join(home, rel), open(os.path.join(TOY_GATE, src), encoding="utf-8").read())
    write(os.path.join(home, "plasma-plugin.json"), json.dumps({"harness": ["claude"], "gate": GATE if gate is None else gate}) + "\n")
    return home


def project_repo(top, name, origin, files=None, branch="main"):
    p = repo(os.path.join(top, "projects", name), origin, branch)
    for rel, text in (files or {"README.md": "x\n"}).items():
        write(os.path.join(p, rel), text)
    commit(p, "first")
    return p


def prof(path, **kw):
    d = {"project_path": path, "default_branch_protected": True}
    d.update(kw)
    return d


def checks_of(rs):
    for rule in rs["rules"]:
        if rule["type"] == "required_status_checks":
            return [c["context"] for c in rule["parameters"]["required_status_checks"]]
    return None


def entries_of(rs):
    return [c for rule in rs["rules"] if rule["type"] == "required_status_checks" for c in rule["parameters"]["required_status_checks"]]


def run(top, hub, projects, plugins_root=None, eng=None, apply=False, name=None):
    out = []
    eng = eng or guard.Engine()
    code = guard.run(projects, plugins_root or os.path.join(top, "plugins"), hub, eng, name, apply, out.append)
    return code, "\n".join(out)


def toy():
    """A toy machine: plasma's own checkout (top/engine, which still holds its own gate until apex's repository holds the only one) and
    an installed plugin that provides the gate, pinned at PIN of PROVIDER_SLUG. Returns (top, plasma's checkout, the pin)."""
    top = sandbox.mkdtemp("guard-")
    e, _ = engine(top)
    os.makedirs(os.path.join(top, "plugins"))
    provider_plugin(top)
    lib.MACHINE = top  # guard.Engine reads <MACHINE>/plugins and the pins of this toy machine
    PINS.clear()
    PINS[PROVIDER] = {"name": "http:" + PROVIDER, "plugin": PROVIDER, "repo": PROVIDER_SLUG, "version": PIN}
    plugins.pins = lambda: dict(PINS)
    return top, e, PIN


# ------------------------------------------------------------------------------------------------------------------ find

def case_find():
    top, e, _ = toy()
    hub = Hub()
    for s in ("o/a", "o/b", "o/plug", "o/na", "o/nofw"):
        hub.add(s, admin=s != "o/na")
    projects = {
        "proj-a": prof(project_repo(top, "proj-a", "https://github.com/o/a.git")),
        "proj-b": prof(project_repo(top, "proj-b", "https://github.com/o/b.git")),
        "proj-b2": prof(project_repo(top, "proj-b2", "https://github.com/O/B.git")),  # the same repository: GitHub ignores the case
        "proj-nofw": prof(project_repo(top, "proj-nofw", "https://github.com/o/nofw.git"), plugins=[]),  # no plugin at all: guarded all the same
        "proj-off": prof(project_repo(top, "proj-off", "https://github.com/o/off.git"), default_branch_protected=False),
        "proj-na": prof(project_repo(top, "proj-na", "https://github.com/o/na.git")),
        "proj-away": prof(os.path.join(top, "projects", "away")),
    }
    plugins = os.path.join(top, "plugins")
    plug = repo(os.path.join(plugins, "plug"), "ssh://github.com/o/plug.git")
    write(os.path.join(plug, "plasma-plugin.json"), "{}\n")
    write(os.path.join(plug, ".claude", "plasma-project.json"), '{"default_branch_protected": true}\n')
    commit(plug)
    unc = repo(os.path.join(plugins, "uncommitted"), "https://github.com/o/unc.git")
    write(os.path.join(unc, "plasma-plugin.json"), "{}\n")
    commit(unc)
    write(os.path.join(unc, ".claude", "plasma-project.json"), '{"default_branch_protected": true}\n')
    off = repo(os.path.join(plugins, "flagoff"), "https://github.com/o/flagoff.git")
    write(os.path.join(off, "plasma-plugin.json"), "{}\n")
    write(os.path.join(off, ".claude", "plasma-project.json"), '{"default_branch_protected": false}\n')
    commit(off)
    # a plugin inside its parent's repository: the parent's flag is not the plugin's
    inner = os.path.join(top, "parentplugins")
    repo(inner, "https://github.com/o/parent.git")
    write(os.path.join(inner, "inside", "plasma-plugin.json"), "{}\n")
    write(os.path.join(inner, "inside", ".claude", "plasma-project.json"), '{"default_branch_protected": true}\n')
    commit(inner)
    found = guard.find(projects, plugins, hub)
    names = sorted(r.name for r in found.repos)
    # Red before the guard stopped asking for `framework: true` (guard.find): "FAIL a toy project with default_branch_protected and no framework
    # is not found: got ['plug'], want ['plug', 'proj-a', 'proj-b', 'proj-nofw']" (0 repositories of the projects).
    check(names == ["plug", "proj-a", "proj-b", "proj-nofw"],
          "a toy project with default_branch_protected and no framework is not found: got %s, want %s" % (names, ["plug", "proj-a", "proj-b", "proj-nofw"]))
    # Red with the names compared as spelled (seen): "one repository counted twice: looked at 6, want 5"
    check(len(found.looked) == 5, "one repository counted twice: looked at %d, want 5 (a, b once, nofw, plug, na)" % len(found.looked))
    check(any("o/na" in s and "admin" in s for s in found.skipped), "a repository without admin is not a SKIP naming it: %s" % found.skipped)
    check(not any(r.slug == "o/na" for r in found.repos), "a repository the owner is not admin of is guarded")
    check(any("proj-away" in s for s in found.not_looked), "a project folder not on this machine is not listed: %s" % found.not_looked)
    inside = guard.find({}, inner, hub)
    check(inside.repos == [], "a plugin inside its parent's repository was guarded: %s" % [r.name for r in inside.repos])
    b = [r for r in found.repos if r.slug == "o/b"][0]
    check(sorted(b.names) == ["proj-b", "proj-b2"], "the shared repository does not name both projects: %s" % b.names)
    # control: the same world with the flag of proj-a off finds one fewer
    projects["proj-a"]["default_branch_protected"] = False
    again = sorted(r.name for r in guard.find(projects, plugins, hub).repos)
    check(again == ["plug", "proj-b", "proj-nofw"], "a project with the flag off is guarded: %s" % again)
    # the scope: a NAME runs one repository, an unknown one is an error
    code, out = run(top, hub, projects, name="plug")
    check(code == 0 and "o/plug" in out and "o/b" not in out, "plasma guard NAME did not scope to that repository: %s %s" % (code, out))
    code, out = run(top, hub, projects, name="nope")
    check(code == 1 and "unknown" in out, "an unknown NAME was not refused: %s %s" % (code, out))
    check(guard.find({}, plugins, hub).repos[0].slug == "o/plug", "a plugin alone is not found")


# ------------------------------------------------------------------------------------------------------------------ stages

_worlds = [0]


def stage_world(top, **kw):
    hub = Hub()
    r = hub.add("o/a", **kw)
    _worlds[0] += 1
    p = project_repo(top, "a%d" % _worlds[0], "https://github.com/o/a.git")
    return hub, r, {"a": prof(p)}


def case_stages():
    top, e, _ = toy()
    gate_ok = [{"context": "Review gate", "state": "success", "creator": {"login": "github-actions[bot]"}}]
    # an existing ruleset with another name, its checks kept with their integration_id
    hub, r, projects = stage_world(top)
    rs = hub.ruleset("o/a", "Some name", ["deletion", "non_fast_forward", "pull_request"], checks=[{"context": "All checks", "integration_id": 15368}])
    other = hub.ruleset("o/a", "Only me updates", ["update"])
    before_other = json.dumps(other, sort_keys=True)
    code, out = run(top, hub, projects)
    check(code == 0 and not hub.writes(), "the dry-run wrote: %s" % hub.writes())
    check("stage 2 waits for the first gate status" in out, "stage 1 did not say stage 2 waits: %s" % out)
    code, out = run(top, hub, projects, apply=True)
    # Red (seen): "the first run does not say to run it again after the merge: ... stage 2 waits for the first gate status" and no more
    check("is merged" in out and "run `plasma guard a --apply` again" in out, "the first run does not say to run it again after the merge: %s" % out)
    now = r["rulesets"][rs["id"]]
    check(now["name"] == "Some name" and len(r["rulesets"]) == 2, "the ruleset was not updated in place: %s" % [x["name"] for x in r["rulesets"].values()])
    check(ADMIN_OK(now), "the admin bypass in pull_request mode was not set: %s" % now["bypass_actors"])
    check(checks_of(now) == ["All checks"], "stage 1 made Review gate required before any gate status was seen: %s" % checks_of(now))
    kept = [c for c in now["rules"] if c["type"] == "required_status_checks"][0]["parameters"]["required_status_checks"]
    check(kept == [{"context": "All checks", "integration_id": 15368}], "the integration_id of a kept check was lost: %s" % kept)
    check(r["allow_auto_merge"] is True, "allow_auto_merge was not turned on")
    check(json.dumps(r["rulesets"][other["id"]], sort_keys=True) == before_other, "a ruleset with no pull_request rule was touched")
    # a Review gate status by another login does not open stage 2 (control); an unrelated status context neither
    r["prs"].append({"number": 1, "state": "open", "head": {"ref": "x", "sha": "s1"}})
    r["statuses"]["s1"] = [{"context": "Review gate", "creator": {"login": "someone"}}, {"context": "ci", "creator": {"login": "github-actions[bot]"}}]
    run(top, hub, projects, apply=True)
    check(checks_of(r["rulesets"][rs["id"]]) == ["All checks"], "a status by another login opened stage 2: %s" % checks_of(r["rulesets"][rs["id"]]))
    # a gate that crashed posts `error`: that is no proof the call works, and requiring it would freeze the repository (negative control:
    # with gate_seen counting any state this printed `required checks ['All checks', 'Review gate']` here, red before the fix)
    r["prs"][0]["state"] = "closed"
    r["statuses"]["s1"] = [{"context": "Review gate", "state": "error", "creator": {"login": "github-actions[bot]"}}]
    run(top, hub, projects, apply=True)
    check(checks_of(r["rulesets"][rs["id"]]) == ["All checks"], "a gate status in state error opened stage 2: %s" % checks_of(r["rulesets"][rs["id"]]))
    # the only PR with the gate's status is closed: stage 2 runs, keeping All checks (the one rebuilt list would drop it)
    r["prs"][0]["state"] = "closed"
    r["statuses"]["s1"] = gate_ok
    run(top, hub, projects, apply=True)
    got = checks_of(r["rulesets"][rs["id"]])
    check(got == ["All checks", "Review gate"],
          "required checks after apply: %s, want %s" % (got, ["All checks", "Review gate"]))
    # Red while the added entry named no source: `FAIL a new Review gate check is not bound to the GitHub Actions app: [{'context': 'Review gate'}]`
    entry = [c for c in entries_of(r["rulesets"][rs["id"]]) if c["context"] == "Review gate"]
    check(entry == [{"context": "Review gate", "integration_id": 15368}], "a new Review gate check is not bound to the GitHub Actions app: %s" % entry)
    check(all(q.get("state") == "all" and 0 < int(q.get("per_page", 99)) <= 20 for q in hub.pulls_queries if "head" not in q),
          "the gate status was looked for with an unbounded or open-only pulls call: %s" % hub.pulls_queries)
    # a second apply: nothing to change, nothing written
    n = len(hub.writes())
    code, out = run(top, hub, projects, apply=True)
    check(code == 0 and "nothing to change" in out and len(hub.writes()) == n, "a second apply did not print nothing to change: %s %s" % (out, hub.writes()[n:]))

    # no ruleset with a pull_request rule at all: one is created from the engine's body
    hub, r, projects = stage_world(top)
    hub.ruleset("o/a", "update only", ["update"])
    run(top, hub, projects, apply=True)
    made = [x for x in r["rulesets"].values() if x["name"] != "update only"]
    check(len(made) == 1, "no ruleset was created when none had a pull_request rule: %s" % list(r["rulesets"].values()))
    if made:
        m = made[0]
        types = sorted(x["type"] for x in m["rules"])
        check(types == ["deletion", "non_fast_forward", "pull_request"], "the created ruleset's rules: %s" % types)
        pr = [x for x in m["rules"] if x["type"] == "pull_request"][0]["parameters"]
        check(pr["required_approving_review_count"] == 0, "the created ruleset requires approvals: %s" % pr)
        check(m["conditions"]["ref_name"]["include"] == ["~DEFAULT_BRANCH"] and m["enforcement"] == "active" and ADMIN_OK(m),
              "the created ruleset's target, enforcement or bypass is wrong: %s" % m)
        check(checks_of(m) is None, "the created ruleset requires checks at stage 1: %s" % checks_of(m))
    # an inactive ruleset is not the one updated
    hub, r, projects = stage_world(top)
    hub.ruleset("o/a", "off", ["pull_request"], enforcement="disabled")
    run(top, hub, projects, apply=True)
    check(len(r["rulesets"]) == 2, "a disabled ruleset was updated instead of creating one: %s" % len(r["rulesets"]))

    # All checks only where a check run of that name reported on the default branch's head
    for reported, want in ((["All checks"], ["Review gate", "All checks"]), (["lint"], ["Review gate"])):
        hub, r, projects = stage_world(top)
        rs = hub.ruleset("o/a", "p", ["pull_request"], checks=[])
        r["prs"].append({"number": 1, "state": "closed", "head": {"ref": "x", "sha": "s1"}})
        r["statuses"]["s1"] = gate_ok
        r["check_runs"]["sha-main"] = reported
        run(top, hub, projects, apply=True)
        got = sorted(checks_of(r["rulesets"][rs["id"]]))
        check(got == sorted(want), "check runs %s: required checks %s, want %s" % (reported, got, want))
    # a repository with no gate status anywhere, on a no-checks ruleset: still waits
    hub, r, projects = stage_world(top)
    hub.ruleset("o/a", "p", ["pull_request"])
    code, out = run(top, hub, projects, apply=True)
    check("stage 2 waits for the first gate status" in out, "a repository with no PR did not wait for stage 2: %s" % out)


def ADMIN_OK(rs):
    return {"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "pull_request"} in rs["bypass_actors"]


# ------------------------------------------------------------------------------------------------------------------ the guard PR

def read_branch(r, path, branch=guard.BRANCH):
    return r["files"].get(branch, {}).get(path)


def parcel(catalogue, path):
    sys.path.insert(0, os.path.join(TOY_GATE, "lib"))
    from gatelib.core import tags
    return tags.classify([path], tags.validate(catalogue, "test"))["severity"]


def case_pr():
    top, e, sha = toy()
    hub = Hub()
    r = hub.add("o/a")
    files = {"README.md": "x\n", "infra/firewall/rules.v4": "r\n", ".gitignore": "secret/\n", "docs/a.md": "d\n", ".claude/apex.json": "{}\n"}
    p = project_repo(top, "a", "https://github.com/o/a.git", files)
    status_before = git(p, "status", "--porcelain")
    projects = {"a": prof(p, protected_paths=["infra/firewall/**", "secret/**", "docs/**", ".claude/apex.json"],
                          production={"branches": ["main"], "commands": []})}
    code, out = run(top, hub, projects, apply=True)
    caller = read_branch(r, ".github/workflows/review-gate.yml")
    cat = read_branch(r, ".github/tags.json")
    check(caller is not None and cat is not None, "the guard PR branch lacks the caller or the catalogue: %s" % list(r["files"].get(guard.BRANCH, {})))
    open_prs = [x for x in r["prs"] if x["head"]["ref"] == guard.BRANCH and x["state"] == "open"]
    check(len(open_prs) == 1 and open_prs[0]["base"]["ref"] == "main", "no guard PR into the default branch: %s" % r["prs"])
    pin = guard.Engine().pin()
    check(pin == sha, "the pin is %s, want the plugin's recorded pin %s (not a commit of any branch)" % (pin, sha))
    want_uses = "%s/%s@%s" % (PROVIDER_SLUG, GATE["workflow"], PIN)
    check(caller and caller.count(PIN) == 2 and "uses: " + want_uses in caller and "engine_sha: " + PIN in caller and "engine_repo: " + PROVIDER_SLUG in caller,
          "the caller does not name the provider's workflow `%s` with its recorded pin in uses: and in its input: %s" % (want_uses, caller))
    check(caller and "eng/plasma" not in caller, "the caller names plasma's own repository: %s" % caller)
    check(caller and "permissions: {}" in caller and "branches: [main]" in caller and caller.count("zizmor: ignore[dangerous-triggers]") == 2,
          "the caller lacks permissions {}, the default-branch filter or the zizmor ignore on both triggers")
    check(git(p, "status", "--porcelain") == status_before and not os.path.exists(os.path.join(p, ".github")),
          "the guard touched the local working tree")
    cat_json = json.loads(cat or "{}")
    sev = parcel(cat_json, "infra/firewall/rules.v4") if cat else None
    check(sev == "critical", "protected path infra/firewall/rules.v4 classifies %s under the guard's catalogue, want critical" % sev)
    check(cat_json.get("owner_merges") == "medium", "a production branch did not give owner_merges: medium: %s" % cat_json.get("owner_merges"))
    sev = parcel(cat_json, "secret/key.txt") if cat else None
    # Control, a pattern written only for a file tracked today: "a protected path that no tracked file matches: secret/key.txt classifies medium"
    check(sev == "critical", "a protected path that no tracked file matches: secret/key.txt classifies %s, want critical" % sev)
    # red against the mutated guard.py (the `< critical` filter deleted, so every tracked protected path is added): the second check
    # printed `a path a tag already holds at critical (.claude/apex.json, area:gate) was added again: ['.claude/apex.json', 'docs/**', ...]`;
    # the first is unconditional, so a catalogue that never gained docs/** fails it
    sev = parcel(cat_json, "docs/a.md") if cat else None
    check(sev == "critical", "a tracked protected path (docs/**) was not added as critical: docs/a.md classifies %s" % sev)
    added = (cat_json.get("tags", {}).get(guard.PROTECTED_TAG) or {}).get("paths", [])
    check(".claude/apex.json" not in added, "a path a tag already holds at critical (.claude/apex.json, area:gate) was added again: %s" % added)
    # reused while open: a second apply writes nothing
    n = len(hub.writes())
    code, out = run(top, hub, projects, apply=True)
    check("nothing to change" in out and len(hub.writes()) == n, "a second apply with the guard PR open wrote or did not say nothing to change: %s" % out)
    # the PR is merged: the default branch holds the files, still nothing to change
    r["files"]["main"].update(r["files"][guard.BRANCH])
    r["prs"][0]["state"] = "closed"
    code, out = run(top, hub, projects, apply=True)
    check("nothing to change" in out and len(hub.writes()) == n, "after the merge the guard still had something to change: %s" % out)
    # the same with that path in a critical tag of the repository's own: it is protected already
    moved = json.loads(cat)
    moved["tags"][guard.PROTECTED_TAG]["paths"].remove("secret/**")
    moved["tags"]["area:keys"] = {"floor": "critical", "paths": ["secret/**"]}
    r["files"]["main"][".github/tags.json"] = json.dumps(moved)
    code, out = run(top, hub, projects, apply=True)
    check("nothing to change" in out and len(hub.writes()) == n, "a path in a critical tag of the repository's own was added again: %s" % out)
    # a changed recorded pin re-pins through the same branch (a newer commit of plasma's own checkout moves nothing)
    write(os.path.join(e, "README.md"), "y\n")
    git(e, "update-ref", "refs/remotes/origin/main", commit(e, "gate again"))
    code, out = run(top, hub, projects, apply=True)
    check(PIN in (read_branch(r, ".github/workflows/review-gate.yml") or ""), "a commit of plasma's checkout moved the caller's pin: %s" % out)
    new = "d" * 40
    PINS[PROVIDER]["version"] = new
    code, out = run(top, hub, projects, apply=True)
    check(new in (read_branch(r, ".github/workflows/review-gate.yml") or "") and PIN not in (read_branch(r, ".github/workflows/review-gate.yml") or ""),
          "a newer recorded pin did not re-pin the caller: %s" % out)
    check(len([x for x in r["prs"] if x["state"] == "open"]) == 1, "the re-pin did not open one PR: %s" % r["prs"])
    # the guard PR was closed unmerged and the branch lingers (delete_branch_on_merge is off): the branch is reset to the default
    # branch's head and both files are written again, never committed onto the stale history. Red before the fix: with the files
    # unchanged the plan said `open the guard PR on plasma/pr-guard ()` (nothing to write) and a stale extra file stayed on the branch.
    r["files"][guard.BRANCH]["stale.txt"] = "old\n"
    for x in r["prs"]:
        x["state"] = "closed"
    r["files"]["main"].pop(".github/tags.json", None)
    r["files"]["main"].pop(".github/workflows/review-gate.yml", None)
    code, out = run(top, hub, projects, apply=True)
    check(".github/workflows/review-gate.yml" in out and ".github/tags.json" in out,
          "reopening a closed guard PR did not name the files it writes: %s" % out)
    check("stale.txt" not in r["files"][guard.BRANCH], "the guard branch kept stale history instead of being reset to the default branch")
    check(len([x for x in r["prs"] if x["state"] == "open"]) == 1, "no guard PR was opened again: %s" % r["prs"])
    check(any(c[0] == "PATCH" and "git/refs/heads/" + guard.BRANCH in c[1] for c in hub.calls), "the guard branch was not reset with a ref update")
    # no production branch, no owner_merges
    hub2 = Hub()
    r2 = hub2.add("o/a")
    run(top, hub2, {"a": prof(p)}, apply=True)
    check("owner_merges" not in json.loads(read_branch(r2, ".github/tags.json") or "{}"), "owner_merges was set without a production branch")
    # a production branch never lowers a stricter owner_merges (low: the owner merges everything); red before the fix: the catalogue
    # got `owner_merges: medium` over its own `low`
    hub5 = Hub()
    r5 = hub5.add("o/a")
    r5["files"]["main"][".github/tags.json"] = json.dumps({"schema": 1, "unmatched": "low", "owner_merges": "low", "tags": {"area:x": {"floor": "high", "paths": ["x/**"]}}})
    run(top, hub5, projects, apply=True)
    got = json.loads(read_branch(r5, ".github/tags.json") or "{}")
    check(got.get("owner_merges") == "low", "a production branch lowered a stricter owner_merges low: %s" % got.get("owner_merges"))
    # a repository's own catalogue is kept
    own = {"schema": 1, "unmatched": "low", "tags": {"area:x": {"floor": "high", "paths": ["x/**"]}}}
    hub3 = Hub()
    r3 = hub3.add("o/a")
    r3["files"]["main"][".github/tags.json"] = json.dumps(own)
    run(top, hub3, {"a": prof(p)}, apply=True)
    got = json.loads(read_branch(r3, ".github/tags.json") or "{}")
    check(got.get("unmatched") == "low" and "area:x" in got.get("tags", {}), "the repository's own catalogue was not the base: %s" % got)
    # only the provider's repository runs the gate itself and gets no caller; plasma's own is a caller of the provider's gate like any other
    # (G2). Red on 1659d363: FAIL eng/plasma got no caller: [] (Engine.own() still held plasma's slug) and, after a new recorded pin,
    # FAIL eng/plasma's caller was not re-pinned
    # Red with the names compared as spelled (seen): "PROV/GATES got a caller: ['.github/workflows/review-gate.yml', '.github/tags.json']"
    for folder, spelled in (("own-provider", PROVIDER_SLUG), ("own-provider2", PROVIDER_SLUG.upper())):
        hub4 = Hub()
        r4 = hub4.add(spelled)
        ep = project_repo(top, folder, "https://github.com/%s.git" % spelled)
        code, out = run(top, hub4, {"f": prof(ep)}, apply=True)
        check(read_branch(r4, ".github/workflows/review-gate.yml") is None and not r4["prs"],
              "%s got a caller: %s" % (spelled, list(r4["files"].get(guard.BRANCH, {}))))
        # no guard PR is opened there, so none is to be merged. Red (seen): "the provider's own repository is told to merge a guard PR: ...
        # once the guard's pull request is merged and the gate has posted on a later one, run `plasma guard f --apply` again"
        check("once the gate has posted on a pull request, run `plasma guard f --apply` again" in out and "is merged" not in out,
              "the provider's own repository is told to merge a guard PR: %s" % out)
    hub7 = Hub()
    r7 = hub7.add("eng/plasma")
    fp = project_repo(top, "own-plasma", "https://github.com/eng/plasma.git")
    plasma_proj = {"f": prof(fp)}
    run(top, hub7, plasma_proj, apply=True)
    now = PINS[PROVIDER]["version"]
    check(now in (read_branch(r7, ".github/workflows/review-gate.yml") or ""),
          "eng/plasma got no caller: %s" % list(r7["files"].get(guard.BRANCH, {})))
    r7["files"]["main"].update(r7["files"][guard.BRANCH])
    r7["prs"][0]["state"] = "closed"
    PINS[PROVIDER]["version"] = "b" * 40
    run(top, hub7, plasma_proj, apply=True)
    check("b" * 40 in (read_branch(r7, ".github/workflows/review-gate.yml") or ""), "eng/plasma's caller was not re-pinned by a new recorded pin")
    PINS[PROVIDER]["version"] = now
    # a repository with no catalogue of its own gets the provider's default, read from the provider's tree (a tag only it holds)
    marker = os.path.join(top, "plugins", PROVIDER, GATE["catalogue"])
    doc = json.load(open(marker, encoding="utf-8"))
    doc["tags"]["area:provider-marker"] = {"floor": "high", "paths": ["marker/**"], "description": "a tag only the provider's catalogue holds"}
    write(marker, json.dumps(doc))
    hub6 = Hub()
    r6 = hub6.add("o/a")
    run(top, hub6, {"a": prof(p)}, apply=True)
    got = json.loads(read_branch(r6, ".github/tags.json") or "{}")
    check("area:provider-marker" in got.get("tags", {}), "the default catalogue is not the provider's: %s" % sorted(got.get("tags", {})))
    # the rendered caller through actionlint and zizmor, when they are on PATH
    for tool, args in (("actionlint", []), ("zizmor", ["--offline"])):
        d = sandbox.mkdtemp("guard-lint-")
        write(os.path.join(d, ".github", "workflows", "review-gate.yml"), caller or "")
        # a mise shim with no version set is on PATH and runs nothing: only a tool that answers --version is armed
        if shutil.which(tool) and subprocess.run([tool, "--version"], capture_output=True).returncode == 0:
            res = subprocess.run([tool] + args + [os.path.join(d, ".github", "workflows", "review-gate.yml")], capture_output=True, text=True)
            check(res.returncode == 0, "the rendered caller fails %s: %s" % (tool, (res.stdout + res.stderr)[-400:]))
        else:
            print("NOT RUN, NOT ARMED: %s is not on PATH or does not run, so the rendered caller was not checked with it" % tool)


def case_shared_repository():
    """Two projects on one repository: the catalogue takes the protected paths and the production branches of both, whichever of the two is
    named, and the doctor's row asks for the same.
    Red (seen): "plasma guard (all): the protected paths are ['one/**'], want ['one/**', 'two/**']", "plasma guard (all): owner_merges None, want
    medium", the same for the name a, "plasma guard b: the protected paths are ['two/**']" and the row's PASS for a catalogue without two/**."""
    top, _, _ = toy()
    url = "https://github.com/o/a.git"
    projects = {"a": prof(project_repo(top, "a", url, {"one/x.md": "x\n"}), protected_paths=["one/**"]),
                "b": prof(project_repo(top, "b", url, {"two/x.md": "x\n"}), protected_paths=["two/**"],
                          production={"branches": ["main"], "commands": []})}
    for name in (None, "a", "b"):
        hub = Hub()
        r = hub.add("o/a")
        code, out = run(top, hub, projects, apply=True, name=name)
        what = "plasma guard %s" % (name or "(all)")
        cat = json.loads(read_branch(r, ".github/tags.json") or "{}")
        paths = (cat.get("tags", {}).get(guard.PROTECTED_TAG) or {}).get("paths")
        check(paths == ["one/**", "two/**"], "%s: the protected paths are %s, want ['one/**', 'two/**']: %s" % (what, paths, out))
        check(cat.get("owner_merges") == "medium", "%s: owner_merges %s, want medium" % (what, cat.get("owner_merges")))
        check(len(r["prs"]) == 1 and out.count("o/a (") == 1, "%s: the repository was not handled once: %s" % (what, out))
    r["files"]["main"].update(r["files"][guard.BRANCH])
    cat["tags"][guard.PROTECTED_TAG]["paths"] = ["one/**"]
    r["files"]["main"][".github/tags.json"] = json.dumps(cat)
    for name in (None, "a", "b"):
        res = row(top, hub, projects, name)
        check(res.level == "FAIL" and "lacks the protected paths two/**" in res.detail, "the row of %s: want a FAIL naming two/**, got %s %s" % (name, res.level, res.detail))
    # the dry-run names the pattern that the catalogue on the default branch lacks, and only that one. Red (seen): "the dry-run's step does not
    # name two/** alone: ['  would: open the guard PR on plasma/pr-guard (.github/tags.json, pin cccccccccc)']"
    r["prs"][0]["state"] = "closed"
    step = [line for line in run(top, hub, projects)[1].splitlines() if "the guard PR on" in line]
    check(len(step) == 1 and "two/**" in step[0] and "one/**" not in step[0], "the dry-run's step does not name two/** alone: %s" % step)


def case_nested_project():
    """A project whose folder is a subfolder of its repository: its protected paths are in the catalogue as paths from the repository's root.
    Red (seen): "a nested project: the protected paths are ['deploy/**'], want ['apps/web/deploy/**']" and "apps/web/deploy/run.sh
    classifies medium, want critical".
    docs/**, which no file of the project's folder matches, is added as a path of that folder too, never as the root's docs/**."""
    top, _, _ = toy()
    hub = Hub()
    r = hub.add("o/a")
    p = project_repo(top, "a", "https://github.com/o/a.git", {"apps/web/deploy/run.sh": "x\n", "docs/a.md": "x\n"})
    code, out = run(top, hub, {"web": prof(os.path.join(p, "apps", "web"), protected_paths=["deploy/**", "docs/**"])}, apply=True)
    cat = json.loads(read_branch(r, ".github/tags.json") or "{}")
    paths = (cat.get("tags", {}).get(guard.PROTECTED_TAG) or {}).get("paths")
    check(paths == ["apps/web/deploy/**", "apps/web/docs/**"],
          "a nested project: the protected paths are %s, want ['apps/web/deploy/**', 'apps/web/docs/**']: %s" % (paths, out))
    sev = parcel(cat, "apps/web/deploy/run.sh")
    check(sev == "critical", "apps/web/deploy/run.sh classifies %s, want critical" % sev)


def case_protected_path_without_files():
    """Protected paths that no tracked file matches, beside a critical tag of the repository's own. `.env` names one file, which `**/.env`
    holds, so it is not written; `db/**` is a pattern of which `db/*` holds only a part, so it is.
    Red (seen): "protected paths without files: the protected paths are ['.env', 'db/**'], want ['db/**']"."""
    top, _, _ = toy()
    hub = Hub()
    r = hub.add("o/a")
    own = json.loads(open(os.path.join(TOY_GATE, GATE["catalogue"]), encoding="utf-8").read())
    own["tags"]["area:keys"] = {"floor": "critical", "paths": ["**/.env", "db/*"]}
    r["files"]["main"][".github/tags.json"] = json.dumps(own)
    p = project_repo(top, "a", "https://github.com/o/a.git")
    code, out = run(top, hub, {"a": prof(p, protected_paths=[".env", "db/**"])}, apply=True)
    paths = (json.loads(read_branch(r, ".github/tags.json") or "{}").get("tags", {}).get(guard.PROTECTED_TAG) or {}).get("paths")
    check(paths == ["db/**"], "protected paths without files: the protected paths are %s, want ['db/**']: %s" % (paths, out))


def case_accented_folder():
    """A protected path in a folder whose name is not plain ASCII, which git quotes in a plain listing, is in the catalogue.
    Red (seen): "an accented folder: the protected paths are None, want ['c\u00f3digo/**']"."""
    top, _, _ = toy()
    hub = Hub()
    r = hub.add("o/a")
    p = project_repo(top, "a", "https://github.com/o/a.git", {"c\u00f3digo/run.sh": "x\n"})
    code, out = run(top, hub, {"a": prof(p, protected_paths=["c\u00f3digo/**"])}, apply=True)
    cat = json.loads(read_branch(r, ".github/tags.json") or "{}")
    paths = (cat.get("tags", {}).get(guard.PROTECTED_TAG) or {}).get("paths")
    check(paths == ["c\u00f3digo/**"], "an accented folder: the protected paths are %s, want ['c\u00f3digo/**']: %s" % (paths, out))


def case_name_not_utf8():
    """A tracked file whose name is not UTF-8 (git stores the bytes) does not stop the catalogue: the other protected paths are in it.
    Red (seen): "UnicodeDecodeError: 'utf-8' codec can't decode byte 0xe9 in position 3: invalid continuation byte"."""
    top, _, _ = toy()
    hub = Hub()
    r = hub.add("o/a")
    p = project_repo(top, "a", "https://github.com/o/a.git", {"infra/run.sh": "x\n"})
    blob = sandbox.git(p, "rev-parse", "HEAD:infra/run.sh").strip()
    entry = b"100644 %s\tcaf\xe9.txt\n" % blob.encode()
    subprocess.run(["git", "-C", p, "update-index", "--index-info"], input=entry, capture_output=True, check=True)
    listed = subprocess.run(["git", "-C", p, "ls-files", "-z"], capture_output=True).stdout
    check(b"caf\xe9.txt" in listed, "control: git does not list the raw name: %r" % listed)
    code, out = run(top, hub, {"a": prof(p, protected_paths=["infra/**"])}, apply=True)
    paths = (json.loads(read_branch(r, ".github/tags.json") or "{}").get("tags", {}).get(guard.PROTECTED_TAG) or {}).get("paths")
    check(paths == ["infra/**"], "a file name that is not UTF-8: the protected paths are %s, want ['infra/**']: %s" % (paths, out))


def case_guard_branch_in_use():
    """An open pull request from the guard's branch into another branch than the default one: plasma guard names it, exits 1 and writes
    nothing, so the branch is not reset under it.
    Red (seen): "the guard's branch in use: exit 0, want 1 naming pull request 103 and release: ..." and "it wrote [('PATCH', 'repos/o/a')]".
    Control: with that pull request closed the guard opens its own into the default branch."""
    top, _, _ = toy()
    hub, r, projects = stage_world(top)
    run(top, hub, projects, apply=True)
    pr = r["prs"][0]
    pr["base"]["ref"] = "release"
    r["allow_auto_merge"] = False  # a step that is owed whatever the branch holds
    n = len(hub.writes())
    code, out = run(top, hub, projects, apply=True)
    check(code == 1 and "pull request %d" % pr["number"] in out and "release" in out,
          "the guard's branch in use: exit %s, want 1 naming pull request %d and release: %s" % (code, pr["number"], out))
    check(len(hub.writes()) == n, "the guard's branch in use: it wrote %s" % [c[:2] for c in hub.writes()[n:]])
    pr["state"] = "closed"
    code, out = run(top, hub, projects, apply=True)
    check(code == 0 and [x["base"]["ref"] for x in r["prs"] if x["state"] == "open"] == ["main"], "control: no guard PR into main: %s %s" % (code, out))


# ------------------------------------------------------------------------------------------------------------------ pin, writes, sync

def imports(home, rel, seen):
    """The files of the package under home/lib that a module imports, transitively (the package's __init__ with it), relative to home."""
    root = os.path.join(home, "lib")
    tree = ast.parse(open(os.path.join(home, rel), encoding="utf-8").read())
    for node in ast.walk(tree):
        mods = []
        if isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[0] == "gatelib":
            mods = [node.module] + [node.module + "." + a.name for a in node.names]
        elif isinstance(node, ast.Import):
            mods = [a.name for a in node.names if a.name.split(".")[0] == "gatelib"]
        for m in mods:
            parts = m.split(".")
            for i in range(1, len(parts) + 1):
                base = os.path.join(root, *parts[:i])
                for cand in (base + ".py", os.path.join(base, "__init__.py")):
                    if os.path.isfile(cand):
                        r = os.path.relpath(cand, home).replace(os.sep, "/")
                        if r not in seen:
                            seen.add(r)
                            imports(home, r, seen)
    return seen


def closure(home, gate):
    """What the gate runs, worked out here and not by the guard: the workflow, the script, the default catalogue, the script's imports."""
    return sorted(imports(home, gate["script"], {gate["script"]}) | {gate["workflow"], gate["catalogue"]})


def case_provider():
    top, e, sha = toy()
    eng = guard.Engine()
    prov = eng.provider()
    check(prov.name == PROVIDER and prov.slug == PROVIDER_SLUG and prov.sha == PIN,
          "the provider is %s %s@%s, want %s %s@%s: found by the manifest's gate section, slug and pin from the recorded pin" %
          (prov.name, prov.slug, prov.sha, PROVIDER, PROVIDER_SLUG, PIN))
    check(eng.pin() == PIN, "pin %s, want the recorded pin %s" % (eng.pin(), PIN))
    check(prov.files == closure(os.path.join(top, "plugins", PROVIDER), GATE), "the toy provider's file list is not its gate script's import closure: %s" % prov.files)
    # the pin is the plugin's record, never git: a git repository around the plugin with an origin and commits moves nothing
    home = os.path.join(top, "plugins", PROVIDER)
    repo(home, "https://github.com/other/place.git")
    git(home, "update-ref", "refs/remotes/origin/main", commit(home, "tip"))
    check(guard.Engine().pin() == PIN and guard.Engine().provider().slug == PROVIDER_SLUG,
          "the provider's git history or origin moved the pin or the slug: %s@%s" % (guard.Engine().provider().slug, guard.Engine().pin()))
    # a plugin named apex whose manifest has no gate section is not the provider (found by the section, never by the name) ...
    write(os.path.join(top, "plugins", "apex", "plasma-plugin.json"), "{}\n")
    PINS["apex"] = {"name": "http:apex", "plugin": "apex", "repo": "dec/oy", "version": "e" * 40}
    check(guard.Engine().provider().name == PROVIDER, "a plugin named apex without a gate section was taken for the provider")
    # ... and two plugins that do hold one are ambiguous
    provider_plugin(top, name="second")
    PINS["second"] = {"name": "http:second", "plugin": "second", "repo": "sec/ond", "version": "f" * 40}
    try:
        guard.Engine().provider()
        check(False, "two plugins with a gate section were accepted")
    except guard.GuardError as exc:
        check("second" in str(exc) and PROVIDER in str(exc), "the refusal for two providers does not name both: %s" % exc)
    shutil.rmtree(os.path.join(top, "plugins", "second"))
    # no plugin with the section: a refusal naming the section and the fix
    none, _, _ = toy()
    os.remove(os.path.join(none, "plugins", PROVIDER, "plasma-plugin.json"))
    write(os.path.join(none, "plugins", PROVIDER, "plasma-plugin.json"), "{}\n")
    try:
        guard.Engine().provider()
        check(False, "no plugin with a gate section, and the guard found a provider")
    except guard.GuardError as exc:
        check("gate" in str(exc) and "plasma plugin add" in str(exc), "the refusal without a provider does not name the gate section and plasma plugin add: %s" % exc)
    hub0, _r0, projects0 = stage_world(none)
    code, out = run(none, hub0, projects0, apply=True)
    check(code == 1 and "no installed plugin provides the gate" in out and not hub0.calls,
          "plasma guard with no gate provider: exit %s, want 1 naming it before any GitHub call (%d made): %s" % (code, len(hub0.calls), out))
    # a provider with no recorded pin (a folder linked with --edit and never pinned) cannot be called: no pin to write into the caller
    nopin, _, _ = toy()
    PINS.clear()
    unpinned = guard.Engine().provider()  # G1, red on 1659d363: GuardError: plugin gatekeeper provides the gate but has no recorded pin
    check(unpinned.name == PROVIDER and unpinned.sha is None and unpinned.slug is None,
          "a provider with no recorded pin is located with no pin and no slug: %s %s@%s" % (unpinned.name, unpinned.slug, unpinned.sha))
    # an --edit clone is a git checkout: its origin names the repository, which the row's check of the callers' repository needs
    repo(os.path.join(nopin, "plugins", PROVIDER), "https://github.com/prov/gates.git")
    check(guard.Engine().provider().slug == PROVIDER_SLUG, "the unpinned provider's slug is not its origin's")
    try:
        guard.Engine().pin()
        check(False, "a provider with no recorded pin gave a pin")
    except guard.GuardError as exc:
        check("pin" in str(exc) and "plasma plugin add" in str(exc), "the refusal without a recorded pin does not name it and plasma plugin add: %s" % exc)
    # a gate file the plugin's tree lacks, and a workflow with no workflow_call: a caller of either would fail every run
    for what, mutate, word in (("the default catalogue", lambda h: os.remove(os.path.join(h, "data", "tags.default.json")), "tags.default.json"),
                               ("the gate script", lambda h: os.remove(os.path.join(h, "gate", "review_gate.py")), "review_gate.py"),
                               ("a gate script that does not parse", lambda h: write(os.path.join(h, "gate", "review_gate.py"), "def (:\n"), "review_gate.py"),
                               ("workflow_call in the workflow", lambda h: write(os.path.join(h, ".github", "workflows", "review-gate.yml"),
                                                                                 "on: workflow_dispatch\n"), "workflow_call")):
        w, _, _ = toy()
        mutate(os.path.join(w, "plugins", PROVIDER))
        try:
            guard.Engine().pin()
            check(False, "a provider without %s was accepted" % what)
        except guard.GuardError as exc:
            check(word in str(exc), "the refusal for a provider without %s does not name %s: %s" % (what, word, exc))
    # an invalid gate section is refused by the manifest's own check (a path out of the plugin, a missing key)
    for bad in ({"workflow": "../x.yml", "script": "gate/review_gate.py", "catalogue": "data/tags.default.json", "lib": "lib"},
                {"workflow": GATE["workflow"], "script": GATE["script"], "catalogue": GATE["catalogue"]}, {"workflow": 1}):
        check(plugins.gate_error(bad, os.path.join(top, "plugins", PROVIDER)) is not None, "an invalid gate section was accepted: %s" % bad)
    # plasma's own reader of the manifest holds the same section: valid, it loads; invalid, the whole file is refused
    lib.MACHINE = top  # the toy machines above each took it over
    spec, why = plugins.load(PROVIDER)
    check(why is None and spec["gate"] == GATE, "plugins.load did not return the gate section of a valid manifest: %s %s" % (spec and spec["gate"], why))
    write(os.path.join(top, "plugins", PROVIDER, "plasma-plugin.json"), json.dumps({"gate": dict(GATE, lib="nope")}) + "\n")
    spec, why = plugins.load(PROVIDER)
    check(spec is None and "gate.lib" in (why or ""), "plugins.load accepted a gate section whose lib is not a folder: %s %s" % (spec, why))
    # control: the valid one is accepted
    check(plugins.gate_error(GATE, os.path.join(top, "plugins", PROVIDER)) is None, "control: the valid gate section was refused: %s" %
          plugins.gate_error(GATE, os.path.join(top, "plugins", PROVIDER)))


def case_writes():
    top, e, _ = toy()
    hub, r, projects = stage_world(top)
    hub.ruleset("o/a", "p", ["pull_request"])
    real = ALLOW
    try:
        guard.lib.may_write = lambda: (False, "plasma: not the installed checkout")
        code, out = run(top, hub, projects, apply=True)
        check(not hub.writes() and code != 0 and "not the installed checkout" in out,
              "--apply from a checkout that is not the installed one made writes %s (exit %s): %s" % (hub.writes()[:2], code, out))
        guard.lib.may_write = lambda: (True, "")
        run(top, hub, projects, apply=True)
        check(hub.writes(), "control: with may_write true the apply wrote nothing")
    finally:
        guard.lib.may_write = real


def case_sync_calls():
    sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
    import test_new as tn
    w = tn.World("guard", origin=False)
    try:
        log = os.path.join(w.top, "gh.log")
        bin_dir = os.path.join(w.top, "ghbin")
        fakebin.script(bin_dir, "gh", "import sys\nopen(%r, 'a').write(' '.join(sys.argv[1:]) + '\\n')\nprint('{}')\n" % log)
        env = dict(w.env, PATH=fakebin.path_with(bin_dir, ("python3", "git")))
        # A world a guard step could act in: the checkout has a github.com origin and one project is guarded (a world with neither
        # makes no gh call whatever the sequence holds, so the check below could not fail).
        git(w.root, "remote", "add", "origin", "https://github.com/eng/plasma.git")
        proj = project_repo(w.top, "gp", "https://github.com/o/gp.git")
        write(w.path("config", "projects", "gp.claude.json"),
              json.dumps({"project_path": proj, "default_branch_protected": True}))
        code, out = w.plasma("guard", env=env, raw=True)
        armed = open(log).read().split("\n")[:-1] if os.path.exists(log) else []
        check(any("repos/o/gp" in c for c in armed), "control: plasma guard in this world made no gh call for the guarded project (exit %s): %s %s" % (code, armed, out))
        # A project whose file has a mistake is no unknown name: the reason is said, as plasma sync NAME does. Red (seen): "a project file with a
        # mistake: exit 1, ! plasma guard: unknown project or plugin: broken".
        write(w.path("config", "projects", "broken.claude.json"), "{")
        code, out = w.plasma("guard", "broken", env=env, raw=True)
        check(code == 1 and "config/projects/broken.claude.json" in out and "unknown" not in out, "a project file with a mistake: exit %s, %s" % (code, out))
        # Without a NAME it is named too, the other projects are looked at, and the exit is 1. Red (seen): "plasma guard --all beside a file with
        # a mistake: exit 0, SKIP o/gp (the owner is not admin there)".
        for argv in (["guard"], ["guard", "--all"]):
            code, out = w.plasma(*argv, env=env, raw=True)
            named = [l for l in out.splitlines() if l.startswith("!") and "config/projects/broken.claude.json" in l]
            check(code == 1 and len(named) == 1 and "o/gp" in out, "plasma %s beside a file with a mistake: exit %s, %s" % (" ".join(argv), code, out))
        os.remove(w.path("config", "projects", "broken.claude.json"))
        code, out = w.plasma("guard", "--all", env=env, raw=True)
        check(code == 0, "control: plasma guard --all without that file: exit %s, %s" % (code, out))
        open(log, "w").close()
        for argv in (["sync"], ["sync", "--all"], ["skills"]):
            w.plasma(*argv, env=env, raw=True)
        w.plasma("session-start", env=env, cwd=proj, raw=True)
        called = open(log).read().split("\n")[:-1] if os.path.exists(log) else []
        check(not called, "plasma sync dry-run called gh: %s" % called)
        subprocess.run([shutil.which("gh", path=env["PATH"]), "api", "repos/o/r"], env=env, capture_output=True)
        check(os.path.exists(log), "control: the fake gh on PATH logs nothing")
    finally:
        w.close()


def guarded_world(top, production=True, slug="o/a"):
    """A repository guarded all the way: stage 1 and 2 applied, the guard PR merged. (hub, repo dict, projects)."""
    hub = Hub()
    r = hub.add(slug)
    r["prs"].append({"number": 1, "state": "closed", "head": {"ref": "x", "sha": "s1"}})
    r["statuses"]["s1"] = [{"context": "Review gate", "state": "success", "creator": {"login": "github-actions[bot]"}}]
    p = project_repo(top, "a", "https://github.com/%s.git" % slug, {"README.md": "x\n", "infra/fw.v4": "r\n"})
    extra = {"production": {"branches": ["main"], "commands": []}} if production else {}
    projects = {"a": prof(p, protected_paths=["infra/**"], **extra)}
    run(top, hub, projects, apply=True)
    r["files"]["main"].update(r["files"][guard.BRANCH])
    r["prs"][0]["state"] = "closed"
    code, out = run(top, hub, projects, apply=True)
    assert "nothing to change" in out, out
    return hub, r, projects


def row(top, hub, projects, only=None, eng=None):
    return cli.pr_guard_row(only, projects=projects, plugins_root=os.path.join(top, "plugins"), gh=hub,
                            eng=eng or guard.Engine())


def case_row():
    """The `pr guard` doctor row. Red before cli.pr_guard_row existed: `AttributeError: module 'plasma.cli' has no attribute
    'pr_guard_row'`; a row that read only the ruleset would show `FAIL production repository without owner_merges: want FAIL ...
    plasma guard a --apply, got PASS looked at 1` below."""
    top, e, _ = toy()
    hub, r, projects = guarded_world(top)
    setup_writes = len(hub.writes())
    res = row(top, hub, projects)
    check(res.level == "PASS" and res.detail.startswith("looked at 1"), "a repository guarded all the way: want PASS looked at 1, got %s %s" % (res.level, res.detail))
    check(res.name == "pr guard", "the row is named %r, want 'pr guard'" % res.name)
    check(len(hub.writes()) == setup_writes, "the doctor row wrote to GitHub: %s" % hub.writes()[setup_writes:][:2])
    cat = json.loads(r["files"]["main"][".github/tags.json"])
    caller = r["files"]["main"][".github/workflows/review-gate.yml"]
    sha = guard.Engine().pin()
    other = "0" * 40
    mutations = [
        ("allow_auto_merge off", lambda: r.update(allow_auto_merge=False)),
        ("a ruleset short of its stage", lambda: [x["rules"].remove(rule) for x in r["rulesets"].values() for rule in list(x["rules"])
                                                  if rule["type"] == "required_status_checks"]),
        ("no caller on the default branch", lambda: r["files"]["main"].pop(".github/workflows/review-gate.yml")),
        ("a caller whose two pin values differ", lambda: r["files"]["main"].update(
            {".github/workflows/review-gate.yml": caller.replace("engine_sha: " + sha, "engine_sha: " + other)})),
        # G4: the pin pair agrees, but the caller names another repository than the provider's. Red on 1659d363: the row said PASS for each of
        # these two (it compared only `uses: ...@SHA` with `engine_sha:`), so a repository still calling plasma's old gate passed C2
        ("a caller of another repository's gate (uses: and engine_repo:)", lambda: r["files"]["main"].update(
            {".github/workflows/review-gate.yml": caller.replace(PROVIDER_SLUG, "old/plasma")})),
        ("a caller whose uses: and engine_repo: name two repositories", lambda: r["files"]["main"].update(
            {".github/workflows/review-gate.yml": caller.replace("engine_repo: " + PROVIDER_SLUG, "engine_repo: old/plasma")})),
        ("production repository without owner_merges", lambda: r["files"]["main"].update(
            {".github/tags.json": json.dumps({k: v for k, v in cat.items() if k != "owner_merges"})})),
        ("a catalogue lacking an implied protected path", lambda: r["files"]["main"].update(
            {".github/tags.json": json.dumps(dict(cat, tags={k: v for k, v in cat["tags"].items() if k != guard.PROTECTED_TAG}))})),
    ]
    saved = (json.dumps(r["rulesets"], sort_keys=True), dict(r["files"]["main"]), r["allow_auto_merge"])
    for what, mutate in mutations:
        mutate()
        for only in (None, "a"):
            res = row(top, hub, projects, only)
            check(res.level == "FAIL" and "-- fix: plasma guard a --apply" in res.detail and "Actions minutes" in res.detail,
                  "%s: want FAIL ... plasma guard a --apply (and the Actions minutes), got %s %s" % (what, res.level, res.detail))
        r["rulesets"] = {int(k): v for k, v in json.loads(saved[0]).items()}
        r["files"]["main"] = dict(saved[1])
        r["allow_auto_merge"] = saved[2]
        res = row(top, hub, projects)
        check(res.level == "PASS", "control: after undoing %s the row is %s %s" % (what, res.level, res.detail))
    # `Review gate` is required, so the row lists no pull requests and cannot know whether the guard's is open: it says what comes first.
    # Red (seen): "a caller owed by the guard PR: got ... -- fix: plasma guard a --apply | a private repository ..."
    gone = r["files"]["main"].pop(".github/workflows/review-gate.yml")
    res = row(top, hub, projects)
    check("a guard pull request that is already open has to be merged first" in res.detail, "a caller owed by the guard PR: got %s" % res.detail)
    r["files"]["main"][".github/workflows/review-gate.yml"] = gone
    # GitHub ignores the case of a repository's name, so a caller that spells the provider's another way is right.
    # Red (seen): "want PASS, got FAIL ... the caller names another repository than the gate provider's prov/gates (uses: PROV/GATES, ..."
    r["files"]["main"][".github/workflows/review-gate.yml"] = caller.replace(PROVIDER_SLUG, PROVIDER_SLUG.upper())
    res = row(top, hub, projects)
    check(res.level == "PASS", "a caller with the provider's name in upper case: want PASS, got %s %s" % (res.level, res.detail))
    r["files"]["main"][".github/workflows/review-gate.yml"] = caller
    # a stricter owner_merges (low) is not a lack (red before the fix: FAIL the catalogue lacks owner_merges: medium)
    r["files"]["main"][".github/tags.json"] = json.dumps(dict(cat, owner_merges="low"))
    res = row(top, hub, projects)
    check(res.level == "PASS", "a catalogue with owner_merges low in a production repository: want PASS, got %s %s" % (res.level, res.detail))
    r["files"]["main"][".github/tags.json"] = json.dumps(cat)
    # no production branch: owner_merges is not wanted, so the same repository without it passes
    top2, _, _ = toy()
    hub2, r2, projects2 = guarded_world(top2, production=False)
    res = row(top2, hub2, projects2)
    check(res.level == "PASS", "a repository with no production branch FAILed for owner_merges: %s %s" % (res.level, res.detail))
    # stage 1 only (the caller is on the default branch, Review gate is not required because no gate status was ever seen): a FAIL naming
    # the fix, since apex tags arm skips there. Red before the fix: PASS looked at 1 repository (plan's note was dropped).
    top3, _, _ = toy()
    hub3, r3, projects3 = guarded_world(top3)
    r3["statuses"].clear()
    for x in r3["rulesets"].values():
        x["rules"] = [rule for rule in x["rules"] if rule["type"] != "required_status_checks"]
    res = row(top3, hub3, projects3)
    check(res.level == "FAIL" and "plasma guard a --apply" in res.detail and "Review gate" in res.detail and "has not posted" in res.detail,
          "a repository stuck at stage 1: want FAIL naming Review gate and plasma guard a --apply, got %s %s" % (res.level, res.detail))
    # the row does not depend on the pin: a provider installed with --edit has none, and the row (which only reads) must still run.
    # G1, red on 1659d363 (the old NoPin subclass overrode pin() while PINS stayed filled, so it could not fail): FAIL pr guard: looked at 1
    # repository: o/a (a): cannot be read: plugin gatekeeper provides the gate but has no recorded pin: `plasma plugin add OWNER/REPO` pins it
    saved_pins = dict(PINS)
    PINS.clear()
    res = row(top, hub, projects)
    check(res.level == "PASS", "a provider with no recorded pin: want PASS, got %s %s" % (res.level, res.detail))
    # negative control: with the pin cleared a mutation is still caught, so the PASS above is not a row that looks at nothing
    r["files"]["main"].pop(".github/workflows/review-gate.yml")
    res = row(top, hub, projects)
    check(res.level == "FAIL" and "plasma guard a --apply" in res.detail, "no pin and no caller: want FAIL naming plasma guard a --apply, got %s %s" % (res.level, res.detail))
    r["files"]["main"][".github/workflows/review-gate.yml"] = caller.replace("engine_repo: " + PROVIDER_SLUG, "engine_repo: old/plasma")
    res = row(top, hub, projects)  # no pin and no known slug: the caller's two repositories must still agree with each other
    check(res.level == "FAIL" and "another repository" in res.detail, "no pin, uses: and engine_repo: differ: want FAIL, got %s %s" % (res.level, res.detail))
    r["files"]["main"][".github/workflows/review-gate.yml"] = caller
    PINS.update(saved_pins)
    # plasma's own repository is a caller like any other, so the row looks at its caller too (G2). Red on 1659d363: PASS looked at 1
    # repository: eng/plasma (a) for a plasma whose caller is gone, since Engine.own() held plasma's slug and the row skipped the check
    topf, _, _ = toy()
    hubf, rf, projectsf = guarded_world(topf, slug="eng/plasma")
    check(row(topf, hubf, projectsf).level == "PASS", "control: plasma guarded all the way: %s" % row(topf, hubf, projectsf).detail)
    rf["files"]["main"].pop(".github/workflows/review-gate.yml")
    res = row(topf, hubf, projectsf)
    check(res.level == "FAIL" and "plasma guard a --apply" in res.detail and "eng/plasma" in res.detail,
          "plasma's own repository without its caller: want FAIL naming plasma guard a --apply, got %s %s" % (res.level, res.detail))
    # a checkout not on this machine is named, not counted
    gone = dict(projects, away=prof(os.path.join(top, "projects", "away")))
    res = row(top, hub, gone)
    check(res.level == "PASS" and "looked at 1" in res.detail and "; not looked at: away (not on this machine)" in res.detail,
          "a checkout not on this machine: %s %s" % (res.level, res.detail))
    # no repository has the flag: a SKIP; the flag off in the project is the same
    for p in ({}, {"a": dict(projects["a"], default_branch_protected=False)}):
        res = row(top, hub, p)
        check(res.level == "SKIP" and res.detail.startswith(lib.NOT_ARMED), "no repository with the flag: want SKIP NOT RUN, NOT ARMED, got %s %s" % (res.level, res.detail))
    # no gh, no login, no network: NOT RUN, NOT ARMED, never a PASS or a FAIL
    for status, msg in ((0, "gh is not installed"), (401, "HTTP 401: Bad credentials"), (0, "error connecting to api.github.com")):
        def dead(*a, **k):
            raise guard.GhError(status, msg)
        res = row(top, dead, projects)
        check(res.level == "SKIP" and res.detail.startswith(lib.NOT_ARMED) and msg in res.detail,
              "gh answering %r: want SKIP NOT RUN, NOT ARMED naming it, got %s %s" % (msg, res.level, res.detail))
    # the row is in the doctor, whole and per project
    check(any(x[0] == "pr guard" for x in cli.CHECKS), "pr guard is not in CHECKS")
    names = [x[0] for x in cli.project_checks("a", projects["a"], "")]
    check("pr guard" in names, "plasma doctor NAME has no pr guard row: %s" % names)


def case_row_no_provider():
    """No installed plugin brings the review gate: the row is a SKIP that says so, and offers no `plasma guard`, which would only refuse.
    Red (seen): "no gate provider: want SKIP NOT RUN, NOT ARMED, got FAIL looked at 1 repository: o/a (a): cannot be read: no installed
    plugin provides the gate: ... -- fix: plasma guard a --apply".
    Control: two providers, which the guard cannot choose between, stay a FAIL."""
    top, _, _ = toy()
    hub, r, projects = guarded_world(top)
    provider_plugin(top, name="second")
    res = row(top, hub, projects)
    check(res.level == "FAIL" and "more than one" in res.detail, "control: two gate providers: want FAIL, got %s %s" % (res.level, res.detail))
    for name in (PROVIDER, "second"):
        write(os.path.join(top, "plugins", name, "plasma-plugin.json"), "{}\n")
    res = row(top, hub, projects)
    check(res.level == "SKIP" and res.detail.startswith(lib.NOT_ARMED) and "no installed plugin brings one" in res.detail and "plasma guard" not in res.detail,
          "no gate provider: want SKIP NOT RUN, NOT ARMED, got %s %s" % (res.level, res.detail))


def case_row_open_guard_pr():
    """While the guard's own pull request waits for its merge, `plasma guard` changes nothing, so the row's fix is the merge.
    Red (seen): "an open guard PR: want fix: merge pull request 103, got ... -- fix: plasma guard a --apply", and the same with the owner
    compared as the clone's URL spells it.
    Controls: the PR closed unmerged, the same branch name in a fork, a PR of the branch into another branch than the default one (red, seen:
    "control: a guard PR into another branch: got ... -- fix: merge pull request 103"), and a setting `plasma guard` still has to change: each names `plasma guard`,
    and none says that an open guard PR comes first, since the row looked. Red (seen): "control: a guard PR closed unmerged: got ... -- fix:
    plasma guard a --apply (a guard pull request that is already open has to be merged first)"."""
    top, _, _ = toy()
    hub, r, projects = stage_world(top)
    name = next(iter(projects))
    run(top, hub, projects, apply=True)
    pr = r["prs"][0]
    calls = len(hub.calls)
    res = row(top, hub, projects)
    check(res.level == "FAIL" and "-- fix: review and merge pull request %d" % pr["number"] in res.detail and "plasma guard" not in res.detail,
          "an open guard PR: want fix: review and merge pull request %d, got %s" % (pr["number"], res.detail))
    lists = [p for _, p, _ in hub.calls[calls:] if "/pulls" in p]
    check(len(lists) == 1, "the row asked GitHub for pull requests %d times, want the one list the gate status needs: %s" % (len(lists), lists))
    for what, change, undo in (("closed unmerged", lambda: pr.update(state="closed"), lambda: pr.update(state="open")),
                               ("of a fork", lambda: pr["head"].update(label="other:" + guard.BRANCH), lambda: pr["head"].update(label="O:" + guard.BRANCH)),
                               ("into another branch", lambda: pr["base"].update(ref="release"), lambda: pr["base"].update(ref="main")),
                               ("with auto-merge off", lambda: r.update(allow_auto_merge=False), lambda: r.update(allow_auto_merge=True))):
        change()
        res = row(top, hub, projects)
        check("-- fix: plasma guard %s --apply" % name in res.detail and "merge pull request" not in res.detail and "merged first" not in res.detail, "control: a guard PR %s: got %s" % (what, res.detail))
        undo()
    # newer pull requests fill the list, so the guard's open one is not in it: the row cannot say that there is none.
    # Red (seen): "a guard PR older than the newest ones: got ... no .github/tags.json on main -- fix: plasma guard a --apply | a private ..."
    r["prs"][:0] = [{"number": 200 + n, "state": "closed", "head": {"ref": "x", "label": "O:x", "sha": "n%d" % n}} for n in range(guard.NEWEST)]
    res = row(top, hub, projects)
    check("a guard pull request that is already open has to be merged first" in res.detail, "a guard PR older than the newest ones: got %s" % res.detail)


def case_unreadable():
    """r1-F1: a guarded repository GitHub will not show is not a SKIP (only a missing admin right is): `plasma guard` exits 1 and the
    row FAILs. Red before the fix: `row with one unreadable guarded repository: want FAIL naming o/gone, got PASS looked at 1
    repository; not looked at: o/gone (cannot read it: Not Found): o/a (a)` and `plasma guard exit 0, want 1`."""
    top, e, _ = toy()
    hub, r, projects = guarded_world(top)
    hub.add("o/na", admin=False)
    projects["na"] = prof(project_repo(top, "na", "https://github.com/o/na.git"))
    res = row(top, hub, projects)
    check(res.level == "PASS" and "o/na" in res.detail, "control: a repository without admin is the one allowed SKIP: %s %s" % (res.level, res.detail))
    code, out = run(top, hub, projects)
    check(code == 0 and "SKIP o/na" in out, "control: plasma guard with a non-admin repository: exit %s: %s" % (code, out))
    projects["gone"] = prof(project_repo(top, "gone", "https://github.com/o/gone.git"))
    res = row(top, hub, projects)
    check(res.level == "FAIL" and "o/gone" in res.detail, "row with one unreadable guarded repository: want FAIL naming o/gone, got %s %s" % (res.level, res.detail))
    code, out = run(top, hub, projects)
    check(code == 1 and "o/gone" in out, "plasma guard with an unreadable repository: exit %s, want 1: %s" % (code, out))
    # r1-F1.x: a gh that is missing or not logged in is not a per-repository read failure: plasma guard exits 1 and says NOT RUN, NOT ARMED
    # (red: the output was `! o/a (cannot read it: gh is not installed)`, not `NOT RUN, NOT ARMED: plasma guard: gh is not installed`)
    for status, msg in ((0, "gh is not installed"), (401, "HTTP 401: Bad credentials")):
        def dead(*a, **k):
            raise guard.GhError(status, msg)
        code, out = run(top, dead, {"a": projects["a"]})
        check(code == 1 and "%splasma guard: %s" % (lib.NOT_ARMED, msg) in out, "plasma guard with gh answering %r: exit %s, want 1 and NOT RUN, NOT ARMED: %s" % (msg, code, out))
    # one repository answering 500 while another passes: the row FAILs (a 500 is not a missing right)
    def flaky(method, path, body=None):
        if path.startswith("repos/o/gone"):
            raise guard.GhError(500, "HTTP 500: Internal Server Error")
        return hub(method, path, body)
    res = row(top, flaky, projects)
    check(res.level == "FAIL" and "o/gone" in res.detail, "row with a 500 on one repository: want FAIL, got %s %s" % (res.level, res.detail))


def case_stage2_late():
    """r1-F2.x: once Review gate is required, All checks is still judged: a check run of that name on the default branch's head
    that the ruleset lacks is a step, for plasma guard and the row. Red before the fix: `Review gate required, All checks reported:
    plasma guard printed nothing to change` and `row PASS`."""
    top, e, _ = toy()
    for reported, want_step in ((["All checks"], True), (["lint"], False)):
        hub, r, projects = stage_world(top)
        rs = hub.ruleset("o/a", "p", ["pull_request"], checks=[{"context": "Review gate"}])
        r["check_runs"]["sha-main"] = reported
        code, out = run(top, hub, projects, apply=True)
        got = checks_of(r["rulesets"][rs["id"]])
        check(("All checks" in got) == want_step, "Review gate required, check runs %s: required %s, want All checks %s" % (reported, got, "added" if want_step else "left out"))
        check(not (want_step and "nothing to change" in out), "Review gate required, All checks reported: plasma guard printed nothing to change: %s" % out)
        check("stage 2 waits" not in out, "a ruleset already requiring Review gate waits for a gate status: %s" % out)
    hub, r, projects = stage_world(top)
    hub.ruleset("o/a", "p", ["pull_request"], checks=[{"context": "Review gate"}])
    r["check_runs"]["sha-main"] = ["All checks"]
    res = cli.pr_guard_row(None, projects=projects, plugins_root=os.path.join(top, "plugins"), gh=hub, eng=guard.Engine())
    check(res.level == "FAIL" and "All checks" in res.detail, "Review gate required, All checks reported: row want FAIL naming All checks, got %s %s" % (res.level, res.detail))


def case_pin():
    """A `Review gate` that is already required gets its source, the GitHub Actions app, once the gate was seen to post as github-actions[bot].
    Red while the guard only added missing checks:
    `FAIL an unpinned Review gate was not bound to GitHub Actions in place: [{'context': 'lint'}, {'context': 'Review gate'}, ...]`,
    `FAIL the dry-run does not say what it binds: o/a (a) ... nothing to change`, `FAIL the row for an unpinned Review gate: want FAIL ..., got PASS`
    and `FAIL an unpinned Review gate whose gate was not seen: no note: ...`.
    That GitHub refuses the status from another source is not proven here: the toy hub evaluates no required check."""
    top, _, _ = toy()
    hub, r, projects = guarded_world(top)
    rs = next(iter(r["rulesets"].values()))
    rule = [x for x in rs["rules"] if x["type"] == "required_status_checks"][0]["parameters"]
    lint, ci = {"context": "lint"}, {"context": "ci", "integration_id": 99}
    unpinned, pinned = [lint, {"context": "Review gate"}, ci], [lint, {"context": "Review gate", "integration_id": 15368}, ci]
    says, unbound = "`Review gate` only from GitHub Actions", "`Review gate` is accepted from any source"

    def world(entries, login):
        rule["required_status_checks"] = json.loads(json.dumps(entries))
        r["statuses"]["s1"] = [{"context": "Review gate", "state": "success", "creator": {"login": login}}]

    # not seen: someone else's status proves nothing about the gate, so the entry stays and a note says why
    world(unpinned, "someone")
    n = len(hub.writes())
    code, out = run(top, hub, projects, apply=True)
    check(len(hub.writes()) == n and entries_of(r["rulesets"][rs["id"]]) == unpinned, "a gate seen only from another login was bound: %s" % hub.writes()[n:])
    check(out.count(unbound) == 1, "an unpinned Review gate whose gate was not seen: no note: %s" % out)
    # the row says it too, without the command, which cannot bind it yet. Red while the row dropped the note:
    # `FAIL the row for an unpinned Review gate whose gate was not seen: want FAIL with the note and no --apply, got PASS looked at 1 repository: o/a (a)`
    res = row(top, hub, projects)
    check(res.level == "FAIL" and unbound in res.detail and "open a pull request" in res.detail and "--apply" not in res.detail,
          "the row for an unpinned Review gate whose gate was not seen: want FAIL with the note and no --apply, got %s %s" % (res.level, res.detail))
    # bound to another app: the owner's choice, whoever posts
    other = [{"context": "Review gate", "integration_id": 99}]
    world(other, "github-actions[bot]")
    code, out = run(top, hub, projects, apply=True)
    check(len(hub.writes()) == n and entries_of(r["rulesets"][rs["id"]]) == other and unbound not in out,
          "a Review gate bound to another app was not left alone: %s %s" % (hub.writes()[n:], out))
    check(row(top, hub, projects).level == "PASS", "the row for a Review gate bound to another app: want PASS, got %s" % row(top, hub, projects).detail)
    # seen: bound in place, its neighbours and their order kept
    world(unpinned, "github-actions[bot]")
    code, out = run(top, hub, projects)
    check("would: update ruleset" in out and says in out and len(hub.writes()) == n, "the dry-run does not say what it binds: %s" % out)
    res = row(top, hub, projects)
    check(res.level == "FAIL" and says in res.detail and "plasma guard a --apply" in res.detail,
          "the row for an unpinned Review gate: want FAIL naming the source and plasma guard a --apply, got %s %s" % (res.level, res.detail))
    run(top, hub, projects, apply=True)
    got = entries_of(r["rulesets"][rs["id"]])
    check(got == pinned, "an unpinned Review gate was not bound to GitHub Actions in place: %s" % got)
    n = len(hub.writes())
    code, out = run(top, hub, projects, apply=True)
    check("nothing to change" in out and len(hub.writes()) == n, "a second apply after binding wrote again: %s %s" % (out, hub.writes()[n:]))
    check(row(top, hub, projects).level == "PASS", "the row after binding: want PASS, got %s" % row(top, hub, projects).detail)


def case_bad_catalogue():
    """r1-F4: one repository whose own .github/tags.json fails apex's validation is reported and the others go on, for plasma guard
    and the row. Red before the fix: `TagsError: the catalogue of o/a: schema: is 999, want 1` escaped plasma guard and the row."""
    top, e, _ = toy()
    hub, r, projects = guarded_world(top)
    hub.add("o/b")
    projects["b"] = prof(project_repo(top, "b", "https://github.com/o/b.git"))
    r["files"]["main"][".github/tags.json"] = json.dumps({"schema": 999, "unmatched": "medium", "tags": {}})
    code, out = run(top, hub, projects)
    check(code == 1 and "o/a" in out and "schema" in out and "o/b (b)" in out, "a schema-invalid catalogue: plasma guard exit %s, want 1 naming o/a and going on to o/b: %s" % (code, out))
    res = row(top, hub, projects)
    check(res.level == "FAIL" and "o/a" in res.detail and "schema" in res.detail, "a schema-invalid catalogue: row want FAIL naming o/a, got %s %s" % (res.level, res.detail))


def case_policy():
    """DTC-393: a public guarded repository needs the Actions policy that allows pull_request_target, issue_comment and workflow_call for the
    caller (GitHub refuses pull_request_target on a public repository without one: the gate ends in startup_failure with zero jobs); a private
    one needs none. Red on origin/master's guard.py (the tree before the fix: it knew no policy), 24 of 187 checks (two cases raise
    AttributeError on guard.POLICY_BLOCKED, which cli.py now reads), each line cut at 120 characters:
      FAIL a public repository with no policy: the dry-run did not say it would create the policy: o/a (a)
      FAIL a public repository with no policy: apply made no POST to actions/policies: [('PATCH', 'repos/o/a'), ('POST', 'repo
      FAIL no active policy was stored: {}
      FAIL an insufficient policy (evaluate only) was taken for enough: [('PATCH', 'repos/o/a'), ('POST', 'repos/o/a/rulesets'
      the same line for: disabled, another workflow, excluding the caller, excluding the caller by a glob, a `*` that would have to
      cross a directory, a `*` in the wrong segment
      FAIL a blocking policy beside one that allows all three: the note does not name it by id and name: o/a (a)
      FAIL the row for a blocking policy beside one that allows all three: want FAIL naming policy 104, got PASS looked at 1 r
      FAIL a private repository: the dry-run does not say it needs no policy: o/a (a)
      FAIL the pr guard row PASSed a public repository with no Actions policy: PASS looked at 1 repository: o/a (a)
    Red on b64bdafd's guard.py (round 1, which took the first allowing policy for enough), the blocking-policy checks, e.g.
      FAIL a blocking policy alone: a policy was written: [('POST', 'repos/o/a/actions/policies')]
      FAIL the row for a blocking policy beside one that allows all three: want FAIL naming policy 105, got PASS looked at 1 repository
      FAIL a `**` inside a segment, or a `*`, crossed a directory
    Mutants of guard.py, each reverted, red as
      `_covers` without the exclude test:   FAIL an insufficient policy (excluding the caller) was taken for enough (and "... by a glob")
      no workflow_path made not cover:      FAIL a policy allowing the three events (workflow_path () {'conditions': False}) was not left alone
      `*` made to cross `/`:                FAIL an insufficient policy (a `*` that would have to cross a directory) ... (and "a `*` in the wrong segment")
      `!= "active"` made `== "evaluate"`:   FAIL an insufficient policy (disabled) was taken for enough
      a superset of the events a blocker:   FAIL a policy allowing the three events (workflow_path () {'events': ('push', ...)}) was not left alone
    Red on the run() that only printed the note, for each of the three blockers:
      FAIL a blocking policy alone, everything else in place: exit 0, want 1 with the policy and no `nothing to change`: ... nothing to change
        """
    top, e, _ = toy()
    want = ["issue_comment", "pull_request_target", "workflow_call"]  # written here, not read from the guard
    # public, none: the dry-run says what it would do and writes nothing; the apply POSTs one policy of the real API's shape
    hub, r, projects = stage_world(top)
    code, out = run(top, hub, projects)
    check(code == 0 and "would: create the Actions policy" in out and ".github/workflows/review-gate.yml" in out,
          "a public repository with no policy: the dry-run did not say it would create the policy: %s" % out)
    check(not hub.writes(), "the dry-run wrote: %s" % hub.writes())
    code, out = run(top, hub, projects, apply=True)
    posts = [c for c in hub.writes() if c[1] == "repos/o/a/actions/policies"]
    check(len(posts) == 1 and posts[0][0] == "POST", "a public repository with no policy: apply made no POST to actions/policies: %s" % [c[:2] for c in hub.writes()])
    if posts:
        b = posts[0][2]
        rule = b["rules"][0] if len(b.get("rules", [])) == 1 else {}
        check(sorted(b) == ["conditions", "enforcement", "name", "rules"] and b["enforcement"] == "active" and b["name"]
              and b["conditions"] == {"workflow_path": {"include": [".github/workflows/review-gate.yml"], "exclude": []}}
              and rule.get("type") == "restrict_action_events" and sorted(rule["parameters"]["allowed_events"]) == want,
              "the policy body is not the real API's shape (workflow_path include the caller, restrict_action_events of the three events): %s" % b)
    check(any(x["enforcement"] == "active" for x in r["policies"].values()), "no active policy was stored: %s" % r["policies"])
    # a second apply: the policy is there, nothing more is written (the stage world has none of the other files, so only POSTs are compared)
    n = len([c for c in hub.writes() if "policies" in c[1]])
    run(top, hub, projects, apply=True)
    check(len([c for c in hub.writes() if "policies" in c[1]]) == n, "a second apply made a second policy: %s" % list(r["policies"]))

    # negative controls: a policy that already allows the three events for the caller (a wider path scope too) gets no POST ...
    for include, kw in (((".github/workflows/review-gate.yml",), {}), (("~ALL",), {}), ((".github/workflows/*.yml",), {}), ((".github/**",), {}),
                        ((), {}), ((), dict(conditions=False)), (("~ALL",), dict(exclude=(".github/workflows/ci.yml",))),
                        ((), dict(events=("push", "pull_request_target", "issue_comment", "workflow_call"))), (("**/review-gate.yml",), {})):
        hub, r, projects = stage_world(top)
        hub.policy("o/a", include=include, **kw)
        code, out = run(top, hub, projects, apply=True)
        check(not [c for c in hub.writes() if "policies" in c[1]] and "Actions policy" not in out,
              "a policy allowing the three events (workflow_path %s %s) was not left alone: %s" % (include, kw, [c[:2] for c in hub.writes()]))
    # ... one that does not allow them all, is not active, or is scoped to another workflow is no policy for the caller at all: a new one is made
    for what, kw in (("evaluate only", dict(enforcement="evaluate")),
                     ("disabled", dict(enforcement="disabled")),
                     ("another workflow", dict(include=(".github/workflows/ci.yml",))),
                     ("excluding the caller", dict(include=("~ALL",), exclude=(".github/workflows/review-gate.yml",))),
                     ("excluding the caller by a glob", dict(include=(), exclude=(".github/**",))),
                     ("a `*` that would have to cross a directory", dict(include=(".github/*.yml",))),
                     ("a `*` in the wrong segment", dict(include=("*/review-gate.yml",)))):
        hub, r, projects = stage_world(top)
        hub.policy("o/a", **kw)
        run(top, hub, projects, apply=True)
        check(len([c for c in hub.writes() if c[0] == "POST" and c[1] == "repos/o/a/actions/policies"]) == 1,
              "an insufficient policy (%s) was taken for enough: %s" % (what, [c[:2] for c in hub.writes()]))
    # B2: every active policy covering the caller applies, so one that lacks an event blocks the gate even beside one that allows them all:
    # no second policy (it cannot lift the first), the owner's policy is not edited, and a note names it by id and what it lacks
    for what, allowing, events in (("beside one that allows all three", True, ("pull_request_target", "issue_comment")),
                                   ("alone", False, ("pull_request_target", "issue_comment")), ("alone, lacking pull_request_target", False, ("issue_comment", "workflow_call"))):
        hub, r, projects = stage_world(top)
        if allowing:
            hub.policy("o/a", name="allows all")
        blocker = hub.policy("o/a", name="owner's own", events=events)
        code, out = run(top, hub, projects, apply=True)
        check(not [c for c in hub.writes() if "policies" in c[1]], "a blocking policy %s: a policy was written: %s" % (what, [c[:2] for c in hub.writes() if "policies" in c[1]]))
        check("policy %d" % blocker["id"] in out and "owner's own" in out,
              "a blocking policy %s: the note does not name it by id and name: %s" % (what, out))
        missing = [e for e in want if e not in events]
        check(all(e in out for e in missing) and "edit policy %d" % blocker["id"] in out and "or remove it" in out,
              "a blocking policy %s: the note does not name the missing event and the fix: %s" % (what, out))
        check(len(r["policies"]) == (2 if allowing else 1) and r["policies"][blocker["id"]]["rules"][0]["parameters"]["allowed_events"] == list(events),
              "a blocking policy %s: the owner's policies were changed or added to: %s" % (what, list(r["policies"].values())))
        # the doctor: FAIL naming the policy, with its own fix (plasma guard cannot do it); control: the blocker removed, PASS or the plain FAIL
        topw, _, _ = toy()
        hubw, rw, projectsw = guarded_world(topw)
        rw["policies"].clear()
        if allowing:
            hubw.policy("o/a", name="allows all")
        bw = hubw.policy("o/a", name="owner's own", events=events)
        res = row(topw, hubw, projectsw)
        check(res.level == "FAIL" and "policy %d" % bw["id"] in res.detail and "owner's own" in res.detail and all(e in res.detail for e in missing) and "or remove it" in res.detail,
              "the row for a blocking policy %s: want FAIL naming policy %d, got %s %s" % (what, bw["id"], res.level, res.detail))
        check("plasma guard a --apply" not in res.detail, "the row sends a blocking owner's policy to plasma guard, which does not edit it: %s" % res.detail)
        # the command on that finished repository: a gate that cannot run is a failure, though no step is left
        code, out = run(topw, hubw, projectsw, apply=True)
        check(code == 1 and "policy %d" % bw["id"] in out and "nothing to change" not in out,
              "a blocking policy %s, everything else in place: exit %s, want 1 with the policy and no `nothing to change`: %s" % (what, code, out))
        del rw["policies"][bw["id"]]
        res = row(topw, hubw, projectsw)
        check(res.level == ("PASS" if allowing else "FAIL"), "control: the blocker removed (%s), the row is %s %s" % (what, res.level, res.detail))
    # the globs: `**` crosses directories only where it starts a segment
    c = guard._covers
    wp = lambda *inc: {"include": list(inc), "exclude": []}  # noqa: E731
    check(c(wp("**/review-gate.yml"), ".github/workflows/review-gate.yml") and c(wp(".github/**"), ".github/workflows/review-gate.yml"),
          "`**` at the start of a segment does not cross directories")
    check(not c(wp(".github/w**/review-gate.yml"), ".github/workflows/sub/review-gate.yml") and not c(wp(".github/*/review-gate.yml"), ".github/a/b/review-gate.yml"),
          "a `**` inside a segment, or a `*`, crossed a directory")
    # a private repository gets none, and the dry-run says so
    hub, r, projects = stage_world(top, private=True)
    code, out = run(top, hub, projects, apply=True)
    check(code == 0 and not [c for c in hub.calls if "policies" in c[1]], "a private repository was asked about or given a policy: %s" % [c[:2] for c in hub.calls if "policies" in c[1]])
    code, out = run(top, hub, projects)
    check("private" in out and "no Actions policy" in out, "a private repository: the dry-run does not say it needs no policy: %s" % out)

    # the doctor row: a public guarded repository without the policy FAILs naming it and the fix; with it, PASS; a private one passes without
    hub, r, projects = guarded_world(top)
    check(len(r["policies"]) == 1, "control: the apply of guarded_world made %d policies, want 1" % len(r["policies"]))
    r["policies"].clear()  # the policy is gone (or was never made by hand)
    res = row(top, hub, projects)
    check(res.level == "FAIL" and "Actions policy" in res.detail and "plasma guard a --apply" in res.detail,
          "the pr guard row PASSed a public repository with no Actions policy: %s %s" % (res.level, res.detail))
    hub.policy("o/a")
    res = row(top, hub, projects)
    check(res.level == "PASS", "control: the policy made, the row is %s %s" % (res.level, res.detail))
    r["policies"].clear()
    r["private"] = True
    res = row(top, hub, projects)
    check(res.level == "PASS", "a private guarded repository needs no policy: want PASS, got %s %s" % (res.level, res.detail))


PROVEN_PIN = "e6be50ec1d7e24903a61545898a6a0bf4735ed88"  # the merge of pull request 64 in apex's own repository; its gate was run read-only on a pull request of this one


def case_own_gate():
    """plasma's own repository calls the gate like every guarded one: its `.github/workflows/review-gate.yml` is a caller of the provider's
    reusable workflow at PROVEN_PIN, whose gate was run read-only on a pull request here (one value in `uses:` and in the input), and plasma holds no gate script.
    Red before 14.3/T5: `plasma's own review-gate.yml still runs .github/scripts/review_gate.py`."""
    wf = os.path.join(sandbox.PLASMA, ".github", "workflows", "review-gate.yml")
    text = open(wf, encoding="utf-8").read()
    check("review_gate.py" not in text, "plasma's own review-gate.yml still runs .github/scripts/review_gate.py")
    check(not os.path.exists(os.path.join(sandbox.PLASMA, ".github", "scripts", "review_gate.py")), ".github/scripts/review_gate.py is still in plasma")
    m = re.search(r"uses: ([\w.-]+/[\w.-]+)/\.github/workflows/review-gate\.yml@([0-9a-f]{40})\b", text)
    check(m is not None and m.group(2) == PROVEN_PIN, "plasma's own review-gate.yml does not call the gate at the proven pin %s: %s" % (PROVEN_PIN, m and m.group(0)))
    if m:
        check("engine_sha: " + PROVEN_PIN in text and "engine_repo: " + m.group(1) in text, "the caller's input does not repeat the provider and the pin")
    check("workflow_call:" not in text, "plasma's own review-gate.yml still declares workflow_call: it is a caller now, not the provider")
    # G2: plasma's own caller is the text `plasma guard` writes (so `plasma guard plasma --apply` finds nothing to change), and it says how its pin moves.
    # Red on 1659d363: FAIL plasma's own review-gate.yml is not the caller plasma guard writes: it says "Move the pin with ... (`plasma plugin update`)"
    want = guard.CALLER_TEXT % {"branch": "master", "provider": m.group(1) if m else "", "workflow": ".github/workflows/review-gate.yml", "pin": PROVEN_PIN}
    check(text == want, "plasma's own review-gate.yml is not the caller plasma guard writes for a repository whose default branch is master")
    check("plasma guard NAME --apply" in text, "plasma's own review-gate.yml does not say how its pin moves (plasma guard NAME --apply)")
    check(text != want.replace(PROVEN_PIN, "0" * 40), "control: the comparison does not notice a different pin")
    # control: the caller the guard writes for another repository passes the same checks
    top, e, _ = toy()
    caller = guard.CALLER_TEXT % {"branch": "master", "provider": PROVIDER_SLUG, "workflow": GATE["workflow"], "pin": PIN}
    check(re.search(r"uses: [\w.-]+/[\w.-]+/\.github/workflows/review-gate\.yml@[0-9a-f]{40}\b", caller) is not None, "control: the guard's own caller is not matched by the check's pattern")


CATALOGUE_PROBE = """
import json, os, sys
sys.path.insert(0, sys.argv[1])
from plasma import guard

class Provider:
    name = "toy"
    gate = {"lib": "lib"}
    def path(self, rel):
        return os.path.join(sys.argv[2], rel)

lib = os.path.join(sys.argv[2], "lib")
tags, globs = guard._catalogue_code(Provider())
try:
    import planted_mod
    planted = planted_mod.__file__
except ImportError:
    planted = None
print(json.dumps({"on_path": [p for p in sys.path if os.path.realpath(p) == os.path.realpath(lib)],
                  "tags": tags.__file__, "globs": globs.__file__, "planted": planted}))
"""


def case_catalogue_path():
    """The provider's `lib` folder is never put on sys.path: the catalogue package loads by its own path, so a module planted beside it
    cannot be imported by name afterwards. Run in a fresh process: this suite itself puts the toy gate's lib on sys.path (`parcel`).
    Red before the change (plasma/guard.py appended `path` to sys.path): FAIL <provider>/lib is on sys.path after the catalogue was built
    ... and `import planted_mod` succeeded. Control: the same probe against a toy whose `planted_mod` sits on sys.path by hand imports it."""
    top = sandbox.mkdtemp("catalogue-probe-")
    gate = sandbox.toy_gate(os.path.join(top, "gate"))
    lib_dir = os.path.join(gate, "lib")
    write(os.path.join(lib_dir, "planted_mod.py"), "MARK = 1\n")
    probe = os.path.join(top, "probe.py")
    write(probe, CATALOGUE_PROBE)
    env = sandbox.bare_env(top, top)
    r = subprocess.run([sys.executable, probe, sandbox.PLASMA, gate], capture_output=True, text=True, env=env, timeout=60)
    check(r.returncode == 0, "the catalogue probe failed: %s" % (r.stderr or r.stdout)[-400:])
    if r.returncode == 0:
        got = json.loads(r.stdout.strip().splitlines()[-1])
        check(not got["on_path"], "the provider's lib folder is on sys.path after the catalogue was built: %s" % got["on_path"])
        check(got["planted"] is None, "import planted_mod succeeded after the catalogue was built: %s" % got["planted"])
        for name in ("tags", "globs"):
            check(os.path.realpath(got[name]).startswith(os.path.realpath(lib_dir) + os.sep),
                  "the %s module is not the provider's (its __file__ is %s, want under %s)" % (name, got[name], lib_dir))
    ctl = subprocess.run([sys.executable, "-c", "import sys; sys.path.append(sys.argv[1]); import planted_mod; print('imported')", lib_dir],
                         capture_output=True, text=True, env=env, timeout=60)
    check(ctl.stdout.strip() == "imported", "control: a module beside the package is not importable once its folder is on sys.path: %s" % ctl.stderr[-200:])


for case in (case_find, case_stages, case_pr, case_shared_repository, case_nested_project, case_protected_path_without_files, case_accented_folder, case_name_not_utf8, case_guard_branch_in_use, case_provider, case_own_gate, case_catalogue_path, case_writes, case_sync_calls, case_row, case_row_no_provider, case_row_open_guard_pr, case_unreadable, case_stage2_late, case_pin, case_bad_catalogue, case_policy):
    try:
        case()
    except Exception as exc:  # a case that raises is a failure, with where
        import traceback
        check(False, "%s raised %s: %s" % (case.__name__, type(exc).__name__, traceback.format_exc(limit=-3)))

print("%d checks, %d failed" % (checks[0], len(fails)))
sys.exit(1 if fails else 0)
