"""forge guard: sets up the PR guard in each GitHub repository whose own settings ask for it, and only there.

A repository is guarded when its forge settings say `default_branch_protected: true`: a project's file in config/projects (with
`framework` on), or a plugin's committed `.claude/forge-project.json` when the plugin folder is its own git repository with a
github.com origin. Each is keyed by `owner/repo` (two projects on one origin are one repository) and acted on only where the owner is
admin. Everything goes through the GitHub API, so no working tree is touched, and only from the installed checkout (lib.may_write).

Stage 1: `allow_auto_merge`, the branch ruleset (the active `~DEFAULT_BRANCH` one with a `pull_request` rule, updated in place and
keeping its checks, or one built here) with the admin bypass in `pull_request` mode, and a PR on `forge/pr-guard` carrying the caller
of the gate workflow and the catalogue. Stage 2, once a `Review gate` status by github-actions[bot] has been seen on one of the
newest PRs, which proves the cross-repository call: `Review gate` (and `All checks` where a check run of that name reported on the
default branch's head) become required. A second run finds nothing to change.

`plan` reads only; its steps write. `gh` is a callable `(method, path, body=None) -> parsed JSON`, raising GhError."""
import base64
import json
import os
import re
import shutil
import subprocess
import sys
from urllib.parse import quote

from forge import lib

BRANCH = "forge/pr-guard"
CALLER = ".github/workflows/review-gate.yml"
CATALOGUE = ".github/tags.json"
DEFAULT_CATALOGUE = "plugins/fwx/data/tags.default.json"
# The files the gate runs: its workflow, its script, the fwx modules the script imports (review_gate.py -> fwx.core.record, tags,
# trusted; tags and trusted -> globs; record -> tags) and the default catalogue tags.py falls back to. The pin is the newest commit of
# the engine's default branch that touched one of them; tests/test_pr_guard.py compares this list to the script's import closure.
GATE_FILES = [CALLER, ".github/scripts/review_gate.py", DEFAULT_CATALOGUE,
              "plugins/fwx/lib/fwx/__init__.py", "plugins/fwx/lib/fwx/core/__init__.py", "plugins/fwx/lib/fwx/core/tags.py",
              "plugins/fwx/lib/fwx/core/record.py", "plugins/fwx/lib/fwx/core/trusted.py", "plugins/fwx/lib/fwx/core/globs.py"]
GATE = "Review gate"
ALL_CHECKS = "All checks"
BOT = "github-actions[bot]"
ADMIN = {"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "pull_request"}
NEWEST = 10  # how many of the newest PRs are looked at for the first gate status
WAITS = "stage 2 waits for the first gate status"
PROTECTED_TAG = "area:guard-protected"
SLUG = re.compile(r"github\.com[:/]([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")
BRANCH_NAME = re.compile(r"^[A-Za-z0-9._/-]+$")

CALLER_TEXT = """name: Review gate

# Written by `forge guard`: calls the engine's gate workflow, pinned to one commit (the same value in `uses:` and in the input).
# The PR is read through the API only and never checked out or run.

on:
  pull_request_target: # zizmor: ignore[dangerous-triggers] base-branch checkout only; the PR is read through the API, never checked out or run
    types: [opened, synchronize, reopened, ready_for_review, labeled, unlabeled, edited]
    branches: [%(branch)s]
  issue_comment: # zizmor: ignore[dangerous-triggers] runs the default branch's copy; reads the PR through the API only
    types: [created, edited, deleted]

permissions: {}

jobs:
  gate:
    permissions:
      contents: read
      pull-requests: read
      issues: read
      statuses: write
    uses: %(engine)s/%(workflow)s@%(pin)s
    with:
      engine_repo: %(engine)s
      engine_sha: %(pin)s
"""


class GhError(Exception):
    """A GitHub call that failed: `status` is the HTTP status (0 when gh could not run at all)."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class GuardError(Exception):
    """Something the guard cannot go on from, said in one line."""


def gh_api(method, path, body=None):
    """The real `gh api`: JSON in, JSON out, GhError on a failed call or a missing gh."""
    exe = shutil.which("gh")  # Windows resolves a bare name to an .exe only, never a .cmd on PATH
    if exe is None:
        raise GhError(0, "gh is not installed")
    cmd = [exe, "api", "-X", method, path] + (["--input", "-"] if body is not None else [])
    try:
        r = subprocess.run(cmd, input=json.dumps(body) if body is not None else None, capture_output=True, text=True, encoding="utf-8")
    except FileNotFoundError:
        raise GhError(0, "gh is not installed")
    if r.returncode:
        m = re.search(r"HTTP (\d+)", r.stderr)
        raise GhError(int(m.group(1)) if m else 0, (r.stderr or r.stdout).strip().splitlines()[0] if (r.stderr or r.stdout).strip() else "gh failed")
    return json.loads(r.stdout) if r.stdout.strip() else {}


def _git(path, *args):
    r = subprocess.run(["git", "-C", path] + list(args), capture_output=True, text=True, encoding="utf-8")
    return r.returncode, r.stdout.strip()


def slug_of(path):
    """`owner/repo` of the github.com origin of the checkout at `path`, or None."""
    code, url = _git(path, "remote", "get-url", "origin")
    m = SLUG.search(url) if code == 0 else None
    return "%s/%s" % m.groups() if m else None


class Engine:
    """The engine's own checkout: its owner/repo (from its origin, so no name is in this code) and the pin."""

    def __init__(self, root):
        self.root = root
        self.slug = slug_of(root)
        code, ref = _git(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
        self.default = ref.split("/", 1)[1] if code == 0 and "/" in ref else "master"

    def pin(self):
        code, sha = _git(self.root, "log", "-1", "--format=%H", "refs/remotes/origin/" + self.default, "--", *GATE_FILES)
        if code or not re.fullmatch(r"[0-9a-f]{40}", sha):
            raise GuardError("no commit of origin/%s touched the gate's files (fetch origin first)" % self.default)
        code, wf = _git(self.root, "show", "%s:%s" % (sha, CALLER))
        if code or "workflow_call" not in wf:
            raise GuardError("the gate workflow at the pin %s does not declare workflow_call, so a caller of it would fail every run "
                             "(origin/%s predates the gate: fetch origin first)" % (sha[:10], self.default))
        return sha


class Repo:
    def __init__(self, slug, name, path, prof):
        self.slug, self.names, self.path, self.prof = slug, [name], path, prof

    @property
    def name(self):
        return self.names[0]


class Found:
    def __init__(self):
        self.repos, self.looked, self.skipped, self.unreadable, self.not_looked = [], [], [], [], []


def _plugin_flag(folder):
    """Whether the plugin folder is its own git repository whose committed `.claude/forge-project.json` has the flag."""
    code, top = _git(folder, "rev-parse", "--show-toplevel")
    if code or os.path.realpath(top) != os.path.realpath(folder):
        return False
    code, text = _git(folder, "show", "HEAD:.claude/forge-project.json")
    try:
        return code == 0 and json.loads(text).get("default_branch_protected") is True
    except (ValueError, AttributeError):
        return False


def find(projects, plugins_root, gh, only=None):
    """Every guarded repository once, as a Found: `repos` (admin), `looked` (every distinct repository asked of GitHub), `skipped`
    (looked at, not acted on: the owner is not admin there), `unreadable` (GitHub would not show it: a failure, never a SKIP) and `not_looked` (a folder not on this machine, or no github.com origin)."""
    found = Found()
    candidates = []  # (name, path, project or None)
    for name, p in sorted(projects.items()):
        if p.get("framework") is True and p.get("default_branch_protected") is True:
            candidates.append((name, p.get("project_path"), p))
    try:
        folders = sorted(n for n in os.listdir(plugins_root) if os.path.isfile(os.path.join(plugins_root, n, "forge-plugin.json")))
    except FileNotFoundError:
        folders = []
    for n in folders:
        folder = os.path.join(plugins_root, n)
        if _plugin_flag(folder):
            candidates.append((n, folder, None))
    by_slug = {}
    for name, path, p in candidates:
        if only and name != only:
            continue
        if not path or not os.path.isdir(path):
            found.not_looked.append("%s (not on this machine)" % name)
            continue
        slug = slug_of(path)
        if slug is None:
            found.not_looked.append("%s (no github.com origin)" % name)
            continue
        if slug in by_slug:
            by_slug[slug].names.append(name)
            continue
        by_slug[slug] = Repo(slug, name, path, p)
    for slug, r in by_slug.items():
        found.looked.append(slug)
        try:
            info = gh("GET", "repos/" + slug)
        except GhError as e:
            if e.status in (0, 401):  # no gh, no login or no network: nothing GitHub says about this repository
                raise
            found.unreadable.append("%s (cannot read it: %s)" % (slug, e))
            continue
        if not (info.get("permissions") or {}).get("admin"):
            found.skipped.append("%s (the owner is not admin there)" % slug)
            continue
        r.default = info["default_branch"]
        r.info = info
        found.repos.append(r)
    found.repos.sort(key=lambda r: r.name)
    return found


class Step:
    def __init__(self, text, fn):
        self.text, self.fn = text, fn


def _fwx():
    """fwx's catalogue code, from this checkout (the engine ships it); imported late, only a plan that builds a catalogue needs it."""
    path = os.path.join(lib.ROOT, "plugins", "fwx", "lib")
    if path not in sys.path:
        sys.path.append(path)
    from fwx.core import globs, tags
    return tags, globs


def _text(gh, base, path, ref):
    """The text of a file at `ref`, or None when there is none."""
    try:
        doc = gh("GET", "%s/contents/%s?ref=%s" % (base, path, quote(ref, safe="/")))
    except GhError as e:
        if e.status == 404:
            return None
        raise
    return base64.b64decode(doc["content"]).decode("utf-8"), doc.get("sha")


def new_ruleset(checks=()):
    """The ruleset a repository with none gets, built here and not from a file: deletion, non_fast_forward, a pull request with no
    approvals, the admin's bypass in pull_request mode, and the required checks only once stage 2 has them."""
    rules = [{"type": "deletion"}, {"type": "non_fast_forward"}, _pull_request_rule()]
    if checks:
        rules.append(_checks_rule(checks))
    return {"name": "Protect default branch", "target": "branch", "enforcement": "active",
            "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}}, "bypass_actors": [dict(ADMIN)], "rules": rules}


def _pull_request_rule():
    return {"type": "pull_request", "parameters": {
        "required_approving_review_count": 0, "dismiss_stale_reviews_on_push": False, "require_code_owner_review": False,
        "require_last_push_approval": False, "required_review_thread_resolution": False,
        "allowed_merge_methods": ["merge", "squash", "rebase"]}}


def _checks_rule(checks):
    return {"type": "required_status_checks", "parameters": {"required_status_checks": list(checks),
                                                              "strict_required_status_checks_policy": False}}


def _rule(rs, kind):
    return next((r for r in rs["rules"] if r["type"] == kind), None)


def gate_seen(gh, base):
    """Whether a `Review gate` status by github-actions[bot] that ran (success or pending, never error or failure) is on the head of one
    of the newest PRs, open or closed: a gate that crashed proves nothing, and requiring it would freeze the repository."""
    for pr in gh("GET", "%s/pulls?state=all&sort=created&direction=desc&per_page=%d" % (base, NEWEST)):
        for s in gh("GET", "%s/commits/%s/statuses?per_page=30" % (base, pr["head"]["sha"])):
            if s.get("context") == GATE and s.get("state") in ("success", "pending") and (s.get("creator") or {}).get("login") == BOT:
                return True
    return False


def _ruleset_steps(repo, gh, base, default, steps, notes):
    rulesets = [gh("GET", "%s/rulesets/%s" % (base, x["id"])) for x in gh("GET", base + "/rulesets?includes_parents=false")]
    mine = [r for r in sorted(rulesets, key=lambda r: r["id"]) if r.get("enforcement") == "active" and r.get("target") == "branch"
            and "~DEFAULT_BRANCH" in r["conditions"]["ref_name"]["include"] and _rule(r, "pull_request")]
    current = [c["context"] for c in ((_rule(mine[0], "required_status_checks") or {}).get("parameters") or {}).get("required_status_checks", [])] if mine else []
    added = []
    if GATE in current or gate_seen(gh, base):
        if GATE not in current:
            added.append({"context": GATE})
        if ALL_CHECKS not in current:
            head = gh("GET", "%s/branches/%s" % (base, quote(default, safe="")))["commit"]["sha"]
            for run in gh("GET", "%s/commits/%s/check-runs?per_page=100" % (base, head)).get("check_runs", []):
                if run.get("name") == ALL_CHECKS:
                    added.append({"context": ALL_CHECKS, "integration_id": run["app"]["id"]})
                    break
    else:
        notes.append(WAITS)
    if not mine:
        steps.append(Step("create the ruleset (deletion, non_fast_forward, pull_request, admin bypass%s)" % (", " + ", ".join(c["context"] for c in added) + " required" if added else ""),
                          lambda: gh("POST", base + "/rulesets", new_ruleset(added))))
        return
    rs = mine[0]
    want = {k: json.loads(json.dumps(rs[k])) for k in ("name", "target", "enforcement", "conditions", "rules", "bypass_actors")}
    for kind in ("deletion", "non_fast_forward"):
        if not _rule(want, kind):
            want["rules"].append({"type": kind})
    if ADMIN not in want["bypass_actors"]:
        want["bypass_actors"] = [b for b in want["bypass_actors"] if not (b.get("actor_id") == 5 and b.get("actor_type") == "RepositoryRole")] + [dict(ADMIN)]
    if added:
        existing = _rule(want, "required_status_checks")
        if existing:
            existing["parameters"]["required_status_checks"] += added
        else:
            want["rules"].append(_checks_rule(added))
    if want != {k: rs[k] for k in want}:
        steps.append(Step("update ruleset %r in place (admin bypass in pull_request mode%s)" % (rs["name"], "; require " + ", ".join(c["context"] for c in added) if added else ""),
                          lambda: gh("PUT", "%s/rulesets/%s" % (base, rs["id"]), want)))


def _catalogue(repo, gh, base, default, eng):
    """The catalogue the repository should have, as a dict: its own or fwx's default, plus the tracked protected paths no tag holds at
    critical, plus owner_merges medium for a production branch (a stricter one is kept). A catalogue fwx rejects is a GuardError."""
    tags, globs = _fwx()
    try:
        return _build_catalogue(repo, gh, base, default, eng, tags, globs)
    except tags.TagsError as e:
        raise GuardError(str(e))


def _build_catalogue(repo, gh, base, default, eng, tags, globs):
    own = _text(gh, base, CATALOGUE, default)
    if own:
        cat = json.loads(own[0])
    else:
        with open(os.path.join(eng.root, *DEFAULT_CATALOGUE.split("/")), encoding="utf-8") as f:
            cat = json.load(f)
    cat = tags.validate(cat, "the catalogue of %s" % repo.slug)
    prof = repo.prof
    if prof:
        rc, listing = _git(repo.path, "ls-files")
        tracked = listing.splitlines() if rc == 0 else []
        new = [g for g in (prof.get("protected_paths") or []) if isinstance(g, str)
               if any(tags.rank(tags.classify([p], cat)["severity"]) < tags.rank("critical") for p in tracked if globs.matches(p, g, nocase=True))]
        if new:
            cat["tags"][PROTECTED_TAG] = {"floor": "critical", "paths": sorted(set(cat["tags"].get(PROTECTED_TAG, {}).get("paths", [])) | set(new)),
                                          "description": "the project's protected_paths, which the gate cannot read from forge's private project file"}
        if default in ((prof.get("production") or {}).get("branches") or []) and tags.rank(tags.owner_merges(cat)) > tags.rank("medium"):
            cat["owner_merges"] = "medium"  # only tightened: a stricter threshold (low) is the repository's own
    return tags.validate(cat, "the catalogue of %s" % repo.slug)


def _pr_steps(repo, gh, base, default, eng, steps):
    if repo.slug == eng.slug:
        return
    if not BRANCH_NAME.match(default):
        raise GuardError("%s: the default branch %r cannot be written into the caller" % (repo.slug, default))
    pin = eng.pin()
    caller = CALLER_TEXT % {"branch": default, "engine": eng.slug, "workflow": CALLER, "pin": pin}
    catalogue = json.dumps(_catalogue(repo, gh, base, default, eng), indent=2) + "\n"
    desired = {CALLER: caller, CATALOGUE: catalogue}

    def same(path, have):
        if have is None:
            return False
        return json.loads(have) == json.loads(desired[path]) if path == CATALOGUE else have == desired[path]

    on_default = {p: _text(gh, base, p, default) for p in desired}
    if all(same(p, (on_default[p] or (None,))[0]) for p in desired):
        return
    owner = repo.slug.split("/")[0]
    open_pr = gh("GET", "%s/pulls?state=open&head=%s&per_page=1" % (base, quote("%s:%s" % (owner, BRANCH), safe="/:")))
    try:
        gh("GET", "%s/git/ref/heads/%s" % (base, BRANCH))
        branch_exists = True
    except GhError as e:
        if e.status != 404:
            raise
        branch_exists = False
    # With no open guard PR the branch is whatever an old one left (delete_branch_on_merge is off): it is reset to the default
    # branch's head and everything that differs from the default branch is written again, never committed onto that history.
    fresh = not open_pr
    have = on_default if fresh else {p: _text(gh, base, p, BRANCH) if branch_exists else None for p in desired}
    todo = [p for p in desired if not same(p, (have[p] or (None,))[0])]
    if open_pr and not todo:
        return

    def go():
        if fresh or not branch_exists:
            head = gh("GET", "%s/branches/%s" % (base, quote(default, safe="")))["commit"]["sha"]
            if branch_exists:
                gh("PATCH", "%s/git/refs/heads/%s" % (base, BRANCH), {"sha": head, "force": True})
            else:
                gh("POST", base + "/git/refs", {"ref": "refs/heads/" + BRANCH, "sha": head})
        for p in todo:
            body = {"message": "chore(guard): %s" % p, "branch": BRANCH, "content": base64.b64encode(desired[p].encode("utf-8")).decode("ascii")}
            if have[p]:
                body["sha"] = have[p][1]
            gh("PUT", "%s/contents/%s" % (base, p), body)
        if not open_pr:
            gh("POST", base + "/pulls", {"title": "chore(guard): the PR guard", "head": BRANCH, "base": default,
                                         "body": "Written by `forge guard`: the caller of the gate workflow, pinned to %s, and the catalogue.\n" % pin})

    steps.append(Step("%s the guard PR on %s (%s, pin %s)" % ("update" if open_pr else "open", BRANCH, ", ".join(todo), pin[:10]), go))


def plan(repo, gh, eng, pr=True):
    """([Step], [note]) for one repository: only reads GitHub. `pr` False leaves out the guard PR (and with it the pin), which is what
    the doctor wants: it judges the settings and the files on the default branch, not the pin's freshness."""
    base = "repos/" + repo.slug
    info = gh("GET", base)
    default = info["default_branch"]
    steps, notes = [], []
    if not info.get("allow_auto_merge"):
        steps.append(Step("turn allow_auto_merge on", lambda: gh("PATCH", base, {"allow_auto_merge": True})))
    _ruleset_steps(repo, gh, base, default, steps, notes)
    if pr:
        _pr_steps(repo, gh, base, default, eng, steps)
    return steps, notes


def run(projects, plugins_root, gh, eng, name, apply, out):
    """forge guard: a dry-run unless `apply`. Returns the exit code: 0, or 1 for an unknown NAME, a checkout that may not write, a
    repository that could not be guarded or a gh that is missing."""
    known = set(projects) | set(n for n in (os.listdir(plugins_root) if os.path.isdir(plugins_root) else []))
    if name and name not in known:
        out("! forge guard: unknown project or plugin: %s" % name)
        return 1
    if apply:
        ok, why = lib.may_write()
        if not ok:
            out(why)
            return 1
    if eng.slug is None:
        out("! forge guard: this checkout has no github.com origin, so the gate cannot be called")
        return 1
    try:
        found = find(projects, plugins_root, gh, name)
    except GhError as e:
        out("%sforge guard: %s" % (lib.NOT_ARMED, e))
        return 1
    failed = bool(found.unreadable)
    for line in found.unreadable:
        out("! %s" % line)
    for line in found.skipped:
        out("SKIP %s" % line)
    if found.not_looked:
        out("not looked at: %s" % ", ".join(found.not_looked))
    if not found.repos:
        out("%sno repository with the flag was looked at%s" % (lib.NOT_ARMED, " (%d asked)" % len(found.looked) if found.looked else ""))
    for r in found.repos:
        out("%s (%s)" % (r.slug, ", ".join(r.names)))
        try:
            steps, notes = plan(r, gh, eng)
            for s in steps:
                if apply:
                    s.fn()
                out("  %s %s" % ("done:" if apply else "would:", s.text))
        except (GhError, GuardError, ValueError) as e:
            out("  ! %s" % e)
            failed = True
            continue
        if not steps:
            out("  nothing to change")
        for n in notes:
            out("  " + n)
    return 1 if failed else 0
