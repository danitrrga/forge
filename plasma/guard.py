"""plasma guard: sets up the PR guard in each GitHub repository whose own settings ask for it, and only there.

A repository is guarded when its plasma settings say `default_branch_protected: true`: a project's file in config/projects (whatever plugins
it lists, or none), or a plugin's committed `.claude/plasma-project.json` when the plugin folder is its own git repository with a
github.com origin. Each is keyed by `owner/repo` (two projects on one origin are one repository, whose catalogue takes the protected paths
and production branches of both) and acted on only where the owner is admin. Everything goes through the GitHub API, so no working tree is
touched, and only from the installed checkout (lib.may_write).

Stage 1: `allow_auto_merge`, the branch ruleset (the active `~DEFAULT_BRANCH` one with a `pull_request` rule, updated in place and
keeping its checks, or one built here) with the admin bypass in `pull_request` mode, and a PR on `plasma/pr-guard` carrying the caller
of the gate workflow and the catalogue. The gate is provided by an installed plugin (the one whose plasma-plugin.json has a `gate`
section: never found by a name) and pinned at the plugin's recorded pin (`plasma plugin add`), the same sha in `uses:` and in the input.
A public repository also gets the Actions policy that allows the caller's events (`pull_request_target`, `issue_comment`, `workflow_call`
for the caller's path), or keeps one that already does (GitHub refuses `pull_request_target` on a public repository without it, and the gate ends
in `startup_failure` with no job). An owner's active policy covering the caller that lacks one of the events is never edited and no second one
is made beside it: a note names it. A private repository needs none.
Stage 2, once a `Review gate` status by github-actions[bot] has been seen on one of the newest PRs, which proves the cross-repository
call: `Review gate` (and `All checks` where a check run of that name reported on the default branch's head) become required, `Review gate`
only from the GitHub Actions app (one already required with no source is bound in place, one bound to another app is the owner's choice). A
second run finds nothing to change.

`plan` reads only; its steps write. `gh` is a callable `(method, path, body=None) -> parsed JSON`, raising GhError."""
import ast
import base64
import importlib
import importlib.util
import json
import os
import re
import subprocess
import sys
from urllib.parse import quote

from plasma import lib, plugins, sysutil

BRANCH = "plasma/pr-guard"
CALLER = ".github/workflows/review-gate.yml"
CATALOGUE = ".github/tags.json"
GATE = "Review gate"
ALL_CHECKS = "All checks"
BOT = "github-actions[bot]"
ACTIONS_APP = 15368  # the GitHub Actions app on github.com, the same for every repository: the only source the gate's status is accepted from
ADMIN = {"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "pull_request"}
NEWEST = 10  # how many of the newest PRs are looked at for the first gate status
WAITS = "stage 2 waits for the first gate status"  # starts the note of a repository where the gate was not seen posting
UNBOUND = "`%s` is accepted from any source" % GATE  # starts the note of a required gate with no source that was not seen posting
PROTECTED_TAG = "area:guard-protected"
POLICY_EVENTS = ("pull_request_target", "issue_comment", "workflow_call")  # what the caller needs: GitHub refuses pull_request_target on a public repository without a policy allowing it
POLICY_BLOCKED = "the Actions policy "  # starts the note of a policy of the owner's that blocks the gate
POLICY_NAME = "Allow pull_request_target for review-gate"
SLUG = re.compile(r"github\.com[:/]([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")
REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
BRANCH_NAME = re.compile(r"^[A-Za-z0-9._/-]+$")

CALLER_TEXT = """name: Review gate

# Written by `plasma guard`: calls the gate provider's workflow, pinned to one commit (the same value in `uses:` and in the input).
# The pin moves with the provider's recorded pin: `plasma guard NAME --apply` opens the PR that re-pins it.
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
    uses: %(provider)s/%(workflow)s@%(pin)s
    with:
      engine_repo: %(provider)s
      engine_sha: %(pin)s
"""


class GhError(Exception):
    """A GitHub call that failed: `status` is the HTTP status (0 when gh could not run at all)."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class GuardError(Exception):
    """Something the guard cannot go on from, said in one line."""


class NoProvider(GuardError):
    """No installed plugin provides the gate, so there is nothing to guard with."""


def gh_api(method, path, body=None):
    """The real `gh api`: JSON in, JSON out, GhError on a failed call or a missing gh."""
    exe = sysutil.which("gh")  # Windows resolves a bare name to an .exe only, never a .cmd on PATH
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
    # errors: `ls-files -z` prints a file name as the bytes git holds, which on Linux need not be UTF-8.
    r = subprocess.run(["git", "-C", path] + list(args), capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, r.stdout.strip()


def slug_of(path):
    """`owner/repo` of the github.com origin of the checkout at `path`, or None."""
    code, url = _git(path, "remote", "get-url", "origin")
    m = SLUG.search(url) if code == 0 else None
    return "%s/%s" % m.groups() if m else None


def gate_files(home, gate):
    """What the gate runs, relative to the plugin folder `home` whose `gate` section is `gate`: its workflow, its script, the default
    catalogue, and the modules under the library folder that the script imports, transitively (a package's __init__ with each
    package on the way to a module)."""
    lib_dir = os.path.join(home, *gate["lib"].split("/"))
    seen, todo = {gate["script"]}, [gate["script"]]
    while todo:
        rel = todo.pop()
        with open(os.path.join(home, *rel.split("/")), encoding="utf-8") as f:
            tree = ast.parse(f.read(), filename=rel)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                names = [node.module] + [node.module + "." + a.name for a in node.names]
            else:
                continue
            for name in names:
                parts = name.split(".")
                for i in range(1, len(parts) + 1):
                    base = os.path.join(lib_dir, *parts[:i])
                    for cand in (base + ".py", os.path.join(base, "__init__.py")):
                        found = os.path.relpath(cand, home).replace(os.sep, "/")
                        if os.path.isfile(cand) and found not in seen:
                            seen.add(found)
                            todo.append(found)
    return sorted(seen | {gate["workflow"], gate["catalogue"]})


class Provider:
    """The installed plugin that provides the gate: its folder, its `gate` section, the owner/repo and the commit its recorded pin names
    (both None for a folder linked with --edit and never pinned: the slug then comes from the folder's own origin, when it has one),
    and the files the gate runs (`files`)."""

    def __init__(self, name, home, gate, slug, sha):
        self.name, self.home, self.gate, self.slug, self.sha = name, home, gate, slug, sha
        self.files = gate_files(home, gate)

    def path(self, key):
        return os.path.join(self.home, *self.gate[key].split("/"))


def find_provider(plugins_root):
    """The one plugin of `plugins_root` whose plasma-plugin.json has a `gate` section, as a Provider; a GuardError saying what is wrong
    otherwise: none, more than one, an invalid section, or a workflow that declares no workflow_call (a caller of it would fail every
    run). It needs no recorded pin: reading the provider and its catalogue is the doctor's work, and only Engine.pin, which a caller
    that is written needs, refuses a provider without one."""
    try:
        names = sorted(os.listdir(plugins_root))
    except FileNotFoundError:
        names = []
    found = []
    for n in names:
        try:
            with open(os.path.join(plugins_root, n, plugins.FILE), encoding="utf-8") as f:
                doc = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(doc, dict) and "gate" in doc:
            found.append((n, doc["gate"]))
    if not found:
        raise NoProvider("no installed plugin provides the gate: none has a `gate` section in its plasma-plugin.json (`plasma plugin add OWNER/REPO` installs one)")
    if len(found) > 1:
        raise GuardError("more than one installed plugin has a `gate` section (%s): the guard cannot tell which one the callers run" % ", ".join(n for n, _ in found))
    name, gate = found[0]
    home = os.path.realpath(os.path.join(plugins_root, name))
    why = plugins.gate_error(gate, home)
    if why:
        raise GuardError("plugins/%s/%s: %s" % (name, plugins.FILE, why))
    pin = plugins.pins().get(name) or {}
    slug, sha = pin.get("repo"), pin.get("version")
    if not (isinstance(slug, str) and REPO.match(slug) and isinstance(sha, str) and re.fullmatch(r"[0-9a-f]{40}", sha)):
        slug, sha = slug_of(home), None
    with open(os.path.join(home, *gate["workflow"].split("/")), encoding="utf-8") as f:
        if "workflow_call" not in f.read():
            raise GuardError("the gate workflow of plugin %s (%s) does not declare workflow_call, so a caller of it would fail every run" % (name, gate["workflow"]))
    try:
        return Provider(name, home, gate, slug, sha)
    except (OSError, SyntaxError) as e:  # a gate file that cannot be read or parsed, so its imports cannot be followed
        raise GuardError("plugin %s: the gate's files cannot be read (%s)" % (name, e))


class Engine:
    """What the guard acts for: the gate provider found among the installed plugins (`plugins_root`, the machine's by default), whose
    recorded pin the callers use. Its repository runs the gate itself; every other repository, plasma's included, is a caller."""

    def __init__(self, plugins_root=None):
        self.plugins_root = plugins_root
        self._provider = None

    def provider(self):
        if self._provider is None:
            self._provider = find_provider(self.plugins_root or os.path.join(lib.MACHINE, "plugins"))
        return self._provider

    def pin(self):
        """The commit the callers pin: the provider's recorded pin, which writing a caller needs and reading one does not."""
        provider = self.provider()
        if provider.sha is None:
            raise GuardError("plugin %s provides the gate but has no recorded pin: `plasma plugin add OWNER/REPO` pins it, and the callers need that commit" % provider.name)
        return provider.sha

    def runs_gate(self, repo):
        """Whether `repo` runs the gate itself and so gets no caller: it is the provider's, when its repository is known."""
        try:
            return (self.provider().slug or "").lower() == repo.slug.lower()
        except GuardError:
            return False


class Repo:
    def __init__(self, slug):
        self.slug, self.names = slug, []
        self.checkouts = []  # (path, settings) of each project of `names`; a plugin folder has no settings here
        self.guard_pr = None  # the number of the guard's open pull request: 0 when `plan` saw every pull request and none is it, None when it cannot say

    @property
    def name(self):
        return self.names[0]


class Found:
    def __init__(self):
        self.repos, self.looked, self.skipped, self.unreadable, self.not_looked = [], [], [], [], []


def _plugin_flag(folder):
    """Whether the plugin folder is its own git repository whose committed `.claude/plasma-project.json` has the flag."""
    code, top = _git(folder, "rev-parse", "--show-toplevel")
    if code or os.path.realpath(top) != os.path.realpath(folder):
        return False
    code, text = _git(folder, "show", "HEAD:.claude/plasma-project.json")
    try:
        return code == 0 and json.loads(text).get("default_branch_protected") is True
    except (ValueError, AttributeError):
        return False


def find(projects, plugins_root, gh, only=None):
    """Every guarded repository once, as a Found: `repos` (admin), `looked` (every distinct repository asked of GitHub), `skipped`
    (looked at, not acted on: the owner is not admin there), `unreadable` (GitHub would not show it: a failure, never a SKIP) and `not_looked` (a folder not on this machine, or no github.com origin).
    `only` keeps the repository of that name, with every other project on it."""
    found = Found()
    candidates = []  # (name, path, project or None)
    for name, p in sorted(projects.items()):
        if p.get("default_branch_protected") is True:
            candidates.append((name, p.get("project_path"), p))
    try:
        folders = sorted(n for n in os.listdir(plugins_root) if os.path.isfile(os.path.join(plugins_root, n, "plasma-plugin.json")))
    except FileNotFoundError:
        folders = []
    for n in folders:
        folder = os.path.join(plugins_root, n)
        if _plugin_flag(folder):
            candidates.append((n, folder, None))
    candidates.sort(key=lambda c: c[0] != only)  # the name asked for is the first of its repository, the one the messages use
    by_slug = {}
    for name, path, p in candidates:
        here = path and os.path.isdir(path)
        slug = slug_of(path) if here else None
        if slug is None:
            if only in (None, name):
                found.not_looked.append("%s (%s)" % (name, "no github.com origin" if here else "not on this machine"))
            continue
        r = by_slug.setdefault(slug.lower(), Repo(slug))  # GitHub ignores the case of a name, and a clone's URL may have any
        r.names.append(name)
        if p:
            r.checkouts.append((path, p))
    for r in by_slug.values():
        if only and only not in r.names:
            continue
        slug = r.slug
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


def _catalogue_code(provider):
    """The provider's catalogue code, (tags, globs): the `core.tags` and `core.globs` modules of the one package in the library folder its
    `gate` section names, which is the provider's contract (what it validates, classifies and matches with). Imported late, only a plan that
    builds a catalogue needs it; a library folder with no such package or with several is a GuardError."""
    path = provider.path("lib")
    packages = sorted(n for n in os.listdir(path) if os.path.isfile(os.path.join(path, n, "__init__.py")))
    if len(packages) != 1:
        raise GuardError("plugin %s: the library folder %s holds %d package(s) (%s), the guard reads the catalogue code from exactly one"
                         % (provider.name, provider.gate["lib"], len(packages), ", ".join(packages) or "none"))
    # By path, never by sys.path: the provider's folder on sys.path would let any module beside its package be imported by name for the rest of
    # the process. The package's own absolute imports (`from <pkg>.core import globs`) resolve through its entry in sys.modules.
    name, pkg_dir = packages[0], os.path.join(path, packages[0])
    for loaded in [m for m in sys.modules if m == name or m.startswith(name + ".")]:
        del sys.modules[loaded]
    try:
        spec = importlib.util.spec_from_file_location(name, os.path.join(pkg_dir, "__init__.py"), submodule_search_locations=[pkg_dir])
        sys.modules[name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[name])
        return importlib.import_module(name + ".core.tags"), importlib.import_module(name + ".core.globs")
    except ImportError as e:
        raise GuardError("plugin %s: the catalogue code cannot be imported from %s (%s)" % (provider.name, provider.gate["lib"], e))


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


def gate_seen(repo, gh, base):
    """Whether a `Review gate` status by github-actions[bot] that ran (success or pending, never error or failure) is on the head of one
    of the newest PRs, open or closed: a gate that crashed proves nothing, and requiring it would freeze the repository. Notes the guard's
    own open PR into the default branch in `repo.guard_pr` on the way."""
    prs = gh("GET", "%s/pulls?state=all&sort=created&direction=desc&per_page=%d" % (base, NEWEST))
    own = "%s:%s" % (repo.slug.split("/")[0].lower(), BRANCH)
    repo.guard_pr = next((pr["number"] for pr in prs if pr["state"] == "open" and (pr["head"].get("label") or "").lower() == own
                          and pr["base"]["ref"] == repo.default),
                         0 if len(prs) < NEWEST else None)  # a full list may leave an older one out
    for pr in prs:
        for s in gh("GET", "%s/commits/%s/statuses?per_page=30" % (base, pr["head"]["sha"])):
            if s.get("context") == GATE and s.get("state") in ("success", "pending") and (s.get("creator") or {}).get("login") == BOT:
                return True
    return False


def _glob(pattern):
    """A workflow-path pattern as a regex: `*` stays inside one path segment; `**` at the start of a segment crosses them (`**/` there may be
    no directory at all); anywhere else `**` is two single stars. A character class stays literal, which fails safe (it covers less)."""
    out, i = "", 0
    while i < len(pattern):
        at_start = i == 0 or pattern[i - 1] == "/"
        if at_start and pattern.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif at_start and pattern.startswith("**", i) and i + 2 == len(pattern):
            out, i = out + ".*", i + 2
        elif pattern[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif pattern[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    return re.compile(out)


def _covers(workflow_path, path):
    """Whether a policy's `workflow_path` condition (include and exclude patterns; none at all is every workflow) reaches `path`."""
    wp = workflow_path or {}
    include, exclude = wp.get("include") or [], wp.get("exclude") or []
    hit = lambda pats: any(p == "~ALL" or _glob(p).fullmatch(path) for p in pats)  # noqa: E731
    return (not include or hit(include)) and not hit(exclude)


def policy_state(gh, base):
    """(allowing, blockers) of the repository's own Actions policies for the caller's workflow: `allowing` is whether an active policy that
    covers it and restricts events exists, `blockers` the active covering ones that lack some of POLICY_EVENTS, as (id, name, missing events).
    Every such policy applies at once, so the caller runs only when there is no blocker. The list names the policies and leaves their rules
    out, so each is read by its id. Only the repository's own policies are judged (`has_parents=false`), so a restriction a parent
    (an organisation or enterprise) puts on the repository is not seen; a hundred to a page."""
    allowing, blockers = False, []
    for x in gh("GET", base + "/actions/policies?has_parents=false&per_page=100").get("policies", []):
        pol = gh("GET", "%s/actions/policies/%s" % (base, x["id"]))
        if pol.get("enforcement") != "active" or not _covers((pol.get("conditions") or {}).get("workflow_path"), CALLER):
            continue
        for rule in pol.get("rules") or []:
            if rule.get("type") != "restrict_action_events":
                continue
            missing = [e for e in POLICY_EVENTS if e not in ((rule.get("parameters") or {}).get("allowed_events") or [])]
            if missing:
                blockers.append((pol.get("id", x["id"]), pol.get("name", ""), missing))
            else:
                allowing = True
    return allowing, blockers


def _policy_steps(info, gh, base, steps, notes):
    if info.get("private"):
        notes.append("private repository: no Actions policy needed")
        return
    allowing, blockers = policy_state(gh, base)
    for pid, name, missing in blockers:  # the owner's policy: never edited here, and a second policy cannot lift it
        notes.append("%s%s %r does not allow %s for %s, so the gate cannot run: edit policy %s to allow %s, or remove it"
                     % (POLICY_BLOCKED, pid, name, ", ".join(missing), CALLER, pid, ", ".join(missing)))
    if blockers or allowing:
        return
    body = {"name": POLICY_NAME, "enforcement": "active",
            "conditions": {"workflow_path": {"include": [CALLER], "exclude": []}},
            "rules": [{"type": "restrict_action_events", "parameters": {"allowed_events": list(POLICY_EVENTS)}}]}
    steps.append(Step("create the Actions policy that allows %s for %s (a public repository's gate ends in startup_failure without it)"
                      % (", ".join(POLICY_EVENTS), CALLER), lambda: gh("POST", base + "/actions/policies", body)))


def _ruleset_steps(repo, gh, base, default, eng, steps, notes):
    rulesets = [gh("GET", "%s/rulesets/%s" % (base, x["id"])) for x in gh("GET", base + "/rulesets?includes_parents=false")]
    mine = [r for r in sorted(rulesets, key=lambda r: r["id"]) if r.get("enforcement") == "active" and r.get("target") == "branch"
            and "~DEFAULT_BRANCH" in r["conditions"]["ref_name"]["include"] and _rule(r, "pull_request")]
    required = ((_rule(mine[0], "required_status_checks") or {}).get("parameters") or {}).get("required_status_checks", []) if mine else []
    current = [c["context"] for c in required]
    unpinned = [c for c in required if c["context"] == GATE and c.get("integration_id") is None]
    pin = (unpinned or GATE not in current) and gate_seen(repo, gh, base)  # binding a gate that posts another way would block every merge
    added = []
    if GATE in current or pin:
        if GATE not in current:
            added.append({"context": GATE, "integration_id": ACTIONS_APP})
        if ALL_CHECKS not in current:
            head = gh("GET", "%s/branches/%s" % (base, quote(default, safe="")))["commit"]["sha"]
            for run in gh("GET", "%s/commits/%s/check-runs?per_page=100" % (base, head)).get("check_runs", []):
                if run.get("name") == ALL_CHECKS:
                    added.append({"context": ALL_CHECKS, "integration_id": run["app"]["id"]})
                    break
    else:
        posted = "the gate has posted on a pull request" if eng.runs_gate(repo) else "the guard's pull request is merged and the gate has posted on a later one"
        notes.append("%s: once %s, run `plasma guard %s --apply` again" % (WAITS, posted, repo.name))
    if unpinned and not pin:
        notes.append("%s: open a pull request on which the gate posts as %s, then plasma guard can bind it to GitHub Actions" % (UNBOUND, BOT))
    source = "; `%s` only from GitHub Actions" % GATE if pin else ""
    if not mine:
        steps.append(Step("create the ruleset (deletion, non_fast_forward, pull_request, admin bypass%s)" % (", " + ", ".join(c["context"] for c in added) + " required" + source if added else ""),
                          lambda: gh("POST", base + "/rulesets", new_ruleset(added))))
        return
    rs = mine[0]
    want = {k: json.loads(json.dumps(rs[k])) for k in ("name", "target", "enforcement", "conditions", "rules", "bypass_actors")}
    for kind in ("deletion", "non_fast_forward"):
        if not _rule(want, kind):
            want["rules"].append({"type": kind})
    if ADMIN not in want["bypass_actors"]:
        want["bypass_actors"] = [b for b in want["bypass_actors"] if not (b.get("actor_id") == 5 and b.get("actor_type") == "RepositoryRole")] + [dict(ADMIN)]
    if unpinned and pin:
        for c in _rule(want, "required_status_checks")["parameters"]["required_status_checks"]:
            if c in unpinned:
                c["integration_id"] = ACTIONS_APP
    if added:
        existing = _rule(want, "required_status_checks")
        if existing:
            existing["parameters"]["required_status_checks"] += added
        else:
            want["rules"].append(_checks_rule(added))
    if want != {k: rs[k] for k in want}:
        steps.append(Step("update ruleset %r in place (admin bypass in pull_request mode%s)" % (rs["name"], ("; require " + ", ".join(c["context"] for c in added) if added else "") + source),
                          lambda: gh("PUT", "%s/rulesets/%s" % (base, rs["id"]), want)))


def _catalogue(repo, gh, base, default, eng):
    """The catalogue the repository should have, as a dict: its own or the provider's default, plus the protected paths no tag holds at
    critical, plus owner_merges medium for a production branch (a stricter one is kept). A catalogue the provider rejects is a GuardError."""
    provider = eng.provider()
    tags, globs = _catalogue_code(provider)
    try:
        return _build_catalogue(repo, gh, base, default, provider, tags, globs)
    except tags.TagsError as e:
        raise GuardError(str(e))


def _build_catalogue(repo, gh, base, default, provider, tags, globs):
    own = _text(gh, base, CATALOGUE, default)
    if own:
        cat = json.loads(own[0])
    else:
        with open(provider.path("catalogue"), encoding="utf-8") as f:
            cat = json.load(f)
    cat = tags.validate(cat, "the catalogue of %s" % repo.slug)
    held = {g for t in cat["tags"].values() if t["floor"] == "critical" for g in t["paths"]}
    new = set()
    for path, prof in repo.checkouts:
        prefix = _git(path, "rev-parse", "--show-prefix")[1]  # the project's folder in its repository: the catalogue's paths start at the root
        rc, listing = _git(path, "ls-files", "-z", "--full-name")  # -z: without it git quotes a name that is not plain ASCII
        tracked = [p for p in listing.split("\0") if p] if rc == 0 else []
        for g in (prefix + g for g in (prof.get("protected_paths") or []) if isinstance(g, str)):
            # with no file yet: a path without a wildcard is judged as the file it names, and a pattern is written, so that what comes
            # later is protected from its first file
            files = [p for p in tracked if globs.matches(p, g, nocase=True)] or ([] if any(c in g for c in "*?[") else [g])
            if g not in held and (not files or any(tags.rank(tags.classify([p], cat)["severity"]) < tags.rank("critical") for p in files)):
                new.add(g)
        if default in ((prof.get("production") or {}).get("branches") or []) and tags.rank(tags.owner_merges(cat)) > tags.rank("medium"):
            cat["owner_merges"] = "medium"  # only tightened: a stricter threshold (low) is the repository's own
    if new:
        cat["tags"][PROTECTED_TAG] = {"floor": "critical", "paths": sorted(set(cat["tags"].get(PROTECTED_TAG, {}).get("paths", [])) | new),
                                      "description": "the project's protected_paths, which the gate cannot read from plasma's private project file"}
    return tags.validate(cat, "the catalogue of %s" % repo.slug)


def protected_paths(cat):
    """The patterns a catalogue holds under PROTECTED_TAG, as a set."""
    return set(((cat.get("tags") or {}).get(PROTECTED_TAG) or {}).get("paths", []))


def _pr_steps(repo, gh, base, default, eng, steps):
    if eng.runs_gate(repo):
        return
    if not BRANCH_NAME.match(default):
        raise GuardError("%s: the default branch %r cannot be written into the caller" % (repo.slug, default))
    pin = eng.pin()
    provider = eng.provider()
    caller = CALLER_TEXT % {"branch": default, "provider": provider.slug, "workflow": provider.gate["workflow"], "pin": pin}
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
    from_branch = gh("GET", "%s/pulls?state=open&head=%s&per_page=100" % (base, quote("%s:%s" % (owner, BRANCH), safe="/:")))
    open_pr = [pr for pr in from_branch if pr["base"]["ref"] == default]
    if from_branch and not open_pr:  # opening the guard's own would reset the branch that this one is made of
        other = from_branch[0]
        raise GuardError("pull request %d goes from %s into %s, not into %s, so nothing was changed: close it or change its base to %s, then run this again"
                         % (other["number"], BRANCH, other["base"]["ref"], default, default))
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
                                         "body": "Written by `plasma guard`: the caller of the gate workflow, pinned to %s of %s "
                                                "(the commit that holds the gate's %d files), and the catalogue.\n" % (pin, provider.slug, len(provider.files))})

    # the patterns come from a private project file and the repository may be public: a person reads them before --apply
    held = protected_paths(json.loads(on_default[CATALOGUE][0])) if on_default[CATALOGUE] else set()
    added = sorted(protected_paths(json.loads(catalogue)) - held) if CATALOGUE in todo else []
    steps.append(Step("%s the guard PR on %s (%s, pin %s)%s" % ("update" if open_pr else "open", BRANCH, ", ".join(todo), pin[:10],
                                                              "; it adds the protected paths " + ", ".join(added) if added else ""), go))


def plan(repo, gh, eng, pr=True):
    """([Step], [note]) for one repository: only reads GitHub. `pr` False leaves out the guard PR (and with it the pin), which is what
    the doctor wants: it judges the settings and the files on the default branch, not the pin's freshness."""
    base = "repos/" + repo.slug
    info = gh("GET", base)
    default = info["default_branch"]
    steps, notes = [], []
    if not info.get("allow_auto_merge"):
        steps.append(Step("turn allow_auto_merge on", lambda: gh("PATCH", base, {"allow_auto_merge": True})))
    _ruleset_steps(repo, gh, base, default, eng, steps, notes)
    _policy_steps(info, gh, base, steps, notes)
    if pr:
        _pr_steps(repo, gh, base, default, eng, steps)
    return steps, notes


def run(projects, plugins_root, gh, eng, name, apply, out):
    """plasma guard: a dry-run unless `apply`. Returns the exit code: 0, or 1 for an unknown NAME, a checkout that may not write, a
    repository that could not be guarded or whose Actions policy blocks the gate, or a gh that is missing."""
    known = set(projects) | set(n for n in (os.listdir(plugins_root) if os.path.isdir(plugins_root) else []))
    if name and name not in known:
        out("! plasma guard: unknown project or plugin: %s" % name)
        return 1
    if apply:
        ok, why = lib.may_write()
        if not ok:
            out(why)
            return 1
    try:
        eng.provider()
    except GuardError as e:
        out("! plasma guard: %s" % e)
        return 1
    try:
        found = find(projects, plugins_root, gh, name)
    except GhError as e:
        out("%splasma guard: %s" % (lib.NOT_ARMED, e))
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
        blocked = any(n.startswith(POLICY_BLOCKED) for n in notes)
        failed = failed or blocked
        if not steps and not blocked:
            out("  nothing to change")
        for n in notes:
            out("  " + n)
    return 1 if failed else 0
