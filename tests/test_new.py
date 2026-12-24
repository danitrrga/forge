#!/usr/bin/env python3
"""`plasma project add` (plasma/new.py): a project set up to the whole system, new or already there, in a toy world of tests/sandbox.py:
W/plasma (an engine copy with its own config/plasma.json, an origin and a toy plugin), W/home, W/projects (the `projects_dir` of that
plasma.json) and W/cwd (an empty directory every command runs from). GitHub is a fake `gh` on PATH that logs each call and answers
the repository alice/myapp; the programs and people have neutral names (AGENTS.md rule 5).

Cases, each seen failing first on the tree before `plasma project add` existed (every `project add` run died with the usage line,
`invalid choice: 'project'`; the old-command case passed there for `plasma new` of a path only and failed for a name):
  - the plan prints the sections project file, instructions, plugins, .apex/, hooks and guards, repository, plugin setup, missing,
    doctor
    in that order and leaves the world's fingerprint as it was; the fake GitHub is asked reads only.
  - `plasma project add myapp --template python --apply` makes the folder (.gitignore, README.md, git init), registers the project,
    syncs it and renders the repo kit; the repository is not on GitHub yet, and `missing` says so.
  - `plasma project add DIR` adopts a folder that exists; the folder's own files are kept; a second add is refused.
  - `--team --plugin toyplug` writes `team: true`, the plugins and the guard flag in the checkout's shared file, none of them in the
    project file, and runs the plugin's setup command with the project's name (the plugin setup step).
  - with the guard, GitHub is asked for allow_auto_merge, the ruleset, the Actions policy of a public repository and the review gate's caller.
  - `--no-guard --no-guard-reason WHY`: no `default_branch_protected` anywhere, GitHub is not called, and `missing` names the review
    gate with WHY.
  - a GitHub that answers 403 to every write: each guard step is listed under missing with GitHub's words, the plugin setup
    step still runs, the exit is 1. Control: the team case, the same run against the answering GitHub, lists no 403.
  - `plasma new NAME`, `plasma new PATH` and `plasma new ... --stack` exit 2 naming `plasma project add` (and `--template`), writing nothing.
  - the safety of the run, each case with a control that breaks one line of the engine copy and must see the case fail ("control NAME"):
    a folder that is not empty, a link as the folder, GIT_DIR in the caller's environment, a failed step rolled back, STATE/new.lock held
    by another run, a name that is no project name, a --path inside the checkout. (The catalogue copy, .github/tags.json, is the guard's
    now: tests/test_pr_guard.py.)
  - an Actions policy of the owner's that blocks the gate is listed under missing and the exit is 1. Red (seen, when it was only a note):
    "blocked policy: exit" -- exit 0; "blocked policy: missing" -- missing: nothing.
Mutant of the 403 case (Report.step not catching GitHub's errors, so a guard error stops the run): FAIL refused: the words -- missing: ;
FAIL refused: the run goes on -- setup.log [], sections ['project file', ..., 'repository (repo kit, ruleset and review gate)'] (no
plugin setup).
The driver replaces guard.gh_api in the world's own plasma: a fake `gh` on PATH is a .cmd on Windows, where cmd.exe reads the `&` of a
query. The world's doctor has no gh, so its pr guard row is a SKIP."""
import json
import os
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
from plasma import new, plugins, sysutil  # noqa: E402

SECTIONS = ["project file", "instructions", "plugins", ".apex/", "hooks and guards", "repository (repo kit, ruleset and review gate)",
            "plugin setup", "missing", "doctor"]
failures, n_checks, NOT_RUN = [], [0], []

# The driver every command runs through: the world's own plasma with `guard.gh_api` (the `gh api` call) replaced by a fake GitHub that
# knows one repository, alice/myapp, an admin of it, with no rulesets and no pull requests. It logs each call. In the mode `refuse` every
# write is answered 403 with the words gh prints. (A fake `gh` on PATH would be a .cmd file on Windows, where cmd.exe reads the `&` of a
# query as its own.) plasma's other processes (the sync, the doctor) have no fake: with no gh on PATH the doctor's pr guard row is a SKIP.
DRIVER = r'''import json, os, sys
sys.path.insert(0, %(root)r)
from plasma import cli, guard

def hub(method, path, body=None):
    open(%(log)r, "a").write("%%s %%s\n" %% (method, path))
    mode = open(%(mode)r).read().strip() if os.path.exists(%(mode)r) else "ok"
    if method != "GET" and mode == "refuse":
        raise guard.GhError(403, "gh: Resource not accessible by integration (HTTP 403)")
    route = path.split("?")[0].split("/")
    if route[1:3] != ["alice", "myapp"]:
        raise guard.GhError(404, "gh: Not Found (HTTP 404)")
    rest = route[3:]
    if not rest:
        return {"allow_auto_merge": False, "default_branch": "main", "permissions": {"admin": True}, "private": False}
    if method != "GET":
        return {}
    if rest[0] == "actions":  # the repository's Actions policies: none, or in the mode `policy` one that lacks workflow_call
        policy = {"id": 7, "name": "owner's own", "enforcement": "active", "rules": [
            {"type": "restrict_action_events", "parameters": {"allowed_events": ["pull_request_target", "issue_comment"]}}]}
        if rest[-1] == "7":
            return policy
        return {"policies": [{"id": 7, "name": policy["name"]}] if mode == "policy" else []}
    if rest[0] == "branches":
        return {"commit": {"sha": "abc123"}}
    if rest[0] in ("contents", "git"):
        raise guard.GhError(404, "gh: Not Found (HTTP 404)")
    return []

guard.gh_api = hub
if os.environ.get("TOY_LOCK_TIMEOUT"):  # the creation lock waits 60 s for another run: a test that holds it must not
    from plasma import new
    _lock = new.creation_lock
    new.creation_lock = lambda timeout=int(os.environ["TOY_LOCK_TIMEOUT"]): _lock(timeout)
sys.exit(cli.main(sys.argv[1:]))
'''
ENVSETUP = "import os, sys\nopen(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'env.log'), 'a').write(os.environ.get('TOY_SETUP_KEY', 'unset') + '\\n')\n"
SETUP = "import os, sys\nopen(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'setup.log'), 'a').write(sys.argv[1] + '\\n')\n"


def check(label, ok, detail=""):
    n_checks[0] += 1
    if not ok:
        failures.append("%s -- %s" % (label, detail))


def tail(text, n=8):
    return " | ".join(text.strip().splitlines()[-n:])


def read_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


_BASE = []


def engine_base():
    """One engine copy with git init/add/commit, copied into each World."""
    if not _BASE or not os.path.isdir(_BASE[0]):
        base = sandbox.mkdtemp("new-engine-base-")
        sandbox.copy_engine(base)
        sandbox.git(base, "init", "-q")
        sandbox.git(base, "add", "-A")
        sandbox.git(base, "commit", "-q", "-m", "engine")
        _BASE[:] = [base]
    return _BASE[0]


class World:
    def __init__(self, tag, origin=True, mutate=()):
        """`origin`: the engine copy has a github.com origin and a fetched default branch, as the checkout a gate caller is pinned to has."""
        self.top = sandbox.mkdtemp("new-%s-" % tag)
        self.root, self.home = os.path.join(self.top, "plasma"), os.path.join(self.top, "home")
        self.projects, self.cwd = os.path.join(self.top, "projects"), os.path.join(self.top, "cwd")
        self.tmp, self.logs = os.path.join(self.top, "tmp"), os.path.join(self.top, "log")
        for d in (self.home, os.path.join(self.home, ".claude"), self.projects, self.cwd, self.tmp, self.logs):
            os.makedirs(d)
        shutil.copytree(engine_base(), self.root)
        self.anchors_missing = []
        for rel, old, new, *every in mutate:  # a control: one place of the engine copy changed; a fourth item True replaces every occurrence
            p = os.path.join(self.root, rel)
            text = open(p, encoding="utf-8").read() if os.path.exists(p) else ""
            if text.count(old) < 1 or (text.count(old) != 1 and not every):
                self.anchors_missing.append("control anchor not found in %s: %r" % (rel, old))
                continue
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(text.replace(old, new))
        if origin:
            sandbox.git(self.root, "remote", "add", "origin", "https://github.com/example-org/plasma.git")
            sandbox.git(self.root, "update-ref", "refs/remotes/origin/master", "HEAD")
        self.stack, self.machine = sandbox.stack_of(self.home), os.path.join(self.home, ".plasma")
        cfg = os.path.join(self.stack, "config")
        os.makedirs(os.path.join(cfg, "projects"))
        doc = read_json(os.path.join(self.root, "examples", "plasma.json"))
        doc["projects_dir"] = self.projects
        write(os.path.join(cfg, "plasma.json"), json.dumps(doc, indent=2) + "\n")
        for name in ("mcp-registry.json", "gateway.json"):
            shutil.copy(os.path.join(self.root, "examples", name), os.path.join(cfg, name))
        os.makedirs(os.path.join(self.machine, "credentials"), mode=0o700)
        write(os.path.join(self.machine, "credentials", "secrets.json"), "{}\n")
        shutil.copy(os.path.join(self.root, "examples", "AGENT-SYSTEM.md"), os.path.join(cfg, "AGENT-SYSTEM.md"))
        # the toy plugin: a settings-less plugin that keeps documents in .apex/ (an ignore block) and has one setup command
        self.plugin = os.path.join(self.machine, "plugins", "toyplug")
        write(os.path.join(self.plugin, "plasma-plugin.json"), json.dumps({"ignore": True, "setup": ["python3 <PLUGIN>/setup.py <PROJECT>"]}) + "\n")
        write(os.path.join(self.plugin, "setup.py"), SETUP)
        # a plugin whose setup needs a secret of credentials/secrets.json in its environment
        self.envplug = os.path.join(self.machine, "plugins", "envplug")
        write(os.path.join(self.envplug, "plasma-plugin.json"), json.dumps({"env": {"TOY_SETUP_KEY": "toy_key"}, "setup": ["python3 <PLUGIN>/setup.py"]}) + "\n")
        write(os.path.join(self.envplug, "setup.py"), ENVSETUP)
        # the gate provider the guard needs: an installed plugin whose manifest has a `gate` section, pinned at a recorded commit; it holds
        # the gate files of a toy provider (the workflow, the script, the default catalogue and the code the catalogue is read with)
        sandbox.toy_gate(os.path.join(self.machine, "plugins", "gatekeeper"))
        write(os.path.join(cfg, "toolchain.json"), json.dumps({"tools": [plugins.pin_entry("gatekeeper", "example-org/gates", "a" * 40)]}) + "\n")
        self.gh_log, self.gh_mode = os.path.join(self.logs, "gh.log"), os.path.join(self.logs, "gh.mode")
        self.driver = os.path.join(self.top, "driver.py")
        write(self.driver, DRIVER % {"root": self.root, "log": self.gh_log, "mode": self.gh_mode})
        self.env = sandbox.bare_env(self.home, self.tmp, None, PLASMA_WRITE_LOG=os.path.join(self.logs, "writes.log"),
                                    GIT_AUTHOR_NAME="alice", GIT_AUTHOR_EMAIL="alice@example.com",
                                    GIT_COMMITTER_NAME="alice", GIT_COMMITTER_EMAIL="alice@example.com")

    def close(self):
        for left in reversed(range(30)):
            try:
                sandbox.rmtree(self.top)
                break
            except PermissionError:  # no case leaves a process: Windows can hold a folder for a moment after its last one has ended
                if not left:
                    raise
                time.sleep(0.1)
        if self.top in sandbox._made:
            sandbox._made.remove(self.top)

    def plasma(self, *args, env=None, cwd=None, raw=False):
        """(exit code, output) of plasma through the driver (a fake GitHub), or with `raw` of bin/plasma itself."""
        entry = os.path.join(self.root, "bin", "plasma") if raw else self.driver
        r = subprocess.run([sys.executable, entry] + list(args), cwd=cwd or self.cwd, env=env or self.env,
                           capture_output=True, text=True, encoding="utf-8", timeout=300, stdin=subprocess.DEVNULL)
        return r.returncode, r.stdout + r.stderr

    def refuse_writes(self):
        write(self.gh_mode, "refuse\n")

    def gh_calls(self):
        try:
            with open(self.gh_log, encoding="utf-8") as fh:
                return fh.read().splitlines()
        except OSError:
            return []

    def path(self, *parts):
        """A path of the world: config/ and skills/ are in the stack `<stack>`, credentials/, data/ and plugins/ in the machine folder
        `~/.plasma`, anything else in the engine copy."""
        home = self.stack if parts[:1] in (("config",), ("skills",)) else self.machine if parts[:1] in (("credentials",), ("data",), ("plugins",)) else self.root
        return os.path.join(home, *parts)

    def snapshot(self):
        """Every file of the world by kind, mode and content (not mtime), the write log left out; .git directories are not walked
        by sandbox.manifest, so their paths are added."""
        snap = {k: v[:3] for k, v in sandbox.manifest(self.top).items() if k != "log" and not k.startswith("log" + os.sep)
                and not k.startswith("home" + os.sep + ".local") and not k.startswith("home" + os.sep + ".plasma" + os.sep + "state")}
        for d, dirs, _ in os.walk(self.top):
            if ".git" in dirs:
                snap[os.path.relpath(os.path.join(d, ".git"), self.top) + "/"] = ("dir-git",)
                dirs.remove(".git")
        return snap

    def project(self, name="myapp"):
        return os.path.join(self.projects, name)

    def project_file(self, name="myapp"):
        return read_json(os.path.join(self.stack, "config", "projects", name + ".claude.json"))

    def setup_log(self):
        try:
            with open(os.path.join(self.plugin, "setup.log"), encoding="utf-8") as fh:
                return fh.read().split()
        except OSError:
            return []

    def fingerprint(self):
        return {k: v[:3] for k, v in sandbox.manifest(self.top).items() if not k.startswith("log" + os.sep) and not k.startswith("home" + os.sep + ".local")}

    def existing(self, origin=True):
        """A folder that exists, a git repository with one commit and, for the guard, a github.com origin of alice/myapp."""
        d = self.project()
        write(os.path.join(d, "README.md"), "myapp, mine\n")
        write(os.path.join(d, "pyproject.toml"), "[project]\nname = 'myapp'\n")
        sandbox.git(d, "init", "-q", "-b", "main")
        if origin:
            sandbox.git(d, "remote", "add", "origin", "https://github.com/alice/myapp.git")
        sandbox.git(d, "add", "-A")
        sandbox.git(d, "commit", "-q", "-m", "first")
        return d


def write_json(path, doc):
    write(path, json.dumps(doc, indent=2) + "\n")


def changed(before, after):
    return sorted(k for k, v in after.items() if before.get(k) != v)


def left_behind(before, after):
    return changed(before, after) + [k for k in before if k not in after]


def sections_of(out):
    return [l[3:-3] for l in out.splitlines() if l.startswith("== ") and l.endswith(" ==")]


def section(out, title):
    """The lines of one section of the output."""
    lines, on = [], False
    for l in out.splitlines():
        if l.startswith("== ") and l.endswith(" =="):
            on = l[3:-3] == title
        elif on:
            lines.append(l)
    return "\n".join(lines)


def a_old_command(w):
    before = w.fingerprint()
    for args, want in ((("new", "myapp"), ["plasma project add"]), (("new", "myapp", "--stack", "generic", "--apply"), ["plasma project add", "--template"]),
                       (("new", w.project()), ["plasma project add"])):
        code, out = w.plasma(*args)
        check("plasma %s" % " ".join(args[:2]), code == 2 and all(x in out for x in want), "exit %d, want 2 naming %s: %s" % (code, want, tail(out)))
    check("plasma new wrote", w.fingerprint() == before, "the world changed")
    # A profile has two questions, skills and servers. Seen failing: "plasma new --help promises a memory question: ... profiles, skills
    # (groups, then the final list), servers, memory. ...".
    code, out = w.plasma("new", "--help")
    check("plasma new --help", code == 0 and "servers" in out and "memory" not in out, "promises a memory question: %s" % out[:900])


def a_plan(w):
    w.existing()
    before = w.fingerprint()
    code, out = w.plasma("project", "add", w.project(), "--team", "--plugin", "toyplug")
    check("plan exit", code == 0, "exit %d: %s" % (code, tail(out)))
    check("plan sections", sections_of(out) == SECTIONS, "sections %s, want %s" % (sections_of(out), SECTIONS))
    check("plan writes nothing", w.fingerprint() == before, "the dry-run changed the world")
    writes = [c for c in w.gh_calls() if not c.startswith("GET ")]
    check("plan reads GitHub only", w.gh_calls() and not writes, "calls %s" % w.gh_calls())
    check("plan names the Actions policy step", "would: actions policy: create the Actions policy" in out,
          section(out, "repository (repo kit, ruleset and review gate)"))
    check("plan names the steps", "would:" in section(out, "plugin setup") and "toyplug" in section(out, "plugin setup"), tail(section(out, "plugin setup")))


def a_make(w):
    code, out = w.plasma("project", "add", "myapp", "--template", "python", "--apply")
    d = w.project()
    check("make exit", code == (1 if "plasma doctor myapp fails:" in out else 0), "exit %d: %s" % (code, tail(out)))
    for f in (".gitignore", "README.md", ".git"):
        check("made %s" % f, os.path.lexists(os.path.join(d, f)), "no %s in %s: %s" % (f, d, tail(out)))
    doc = w.project_file()
    check("made registers", doc is not None and doc["project"] == "myapp", "project file %s" % doc)
    check("made synced", os.path.isfile(os.path.join(d, ".claude", "settings.local.json")), "no .claude/settings.local.json: %s" % tail(out))
    check("made renders the kit", os.path.isfile(os.path.join(d, ".github", "workflows", "ci.yml")), "no ci.yml: %s" % tail(section(out, "repository (repo kit, ruleset and review gate)")))
    check("made: not on GitHub yet", "github.com origin" in section(out, "missing") or "not on this machine" in section(out, "missing") or "origin" in section(out, "missing"),
          tail(section(out, "missing")))
    check("made: no github call without a repository", not w.gh_calls(), "calls %s" % w.gh_calls())


def a_adopt(w):
    d = w.existing()
    code, out = w.plasma("project", "add", d, "--apply")
    doc = w.project_file()
    check("adopt registers", doc is not None and doc["project"] == "myapp" and doc.get("default_branch_protected") is True,
          "exit %d, project file %s: %s" % (code, doc, tail(out)))
    check("adopt keeps the folder", open(os.path.join(d, "README.md"), encoding="utf-8").read() == "myapp, mine\n", "README.md changed")
    check("adopt a second time", w.plasma("project", "add", d, "--apply")[0] == 1, "a registered folder was added again")
    # The same folder in another spelling: another case on macOS, the device prefix on Windows (whose realpath gives the case of the disk).
    # On Linux another case is another folder. Red (seen on Windows): "adopt a folder registered in another spelling -- exit 0".
    if sys.platform in ("win32", "darwin"):
        path = os.path.join(w.stack, "config", "projects", "myapp.claude.json")
        write_json(path, dict(doc, project_path="\\\\?\\" + os.path.realpath(d) if sysutil.WINDOWS else os.path.realpath(d).upper()))
        code, out = w.plasma("project", "add", d, "--name", "again")
        check("adopt a folder registered in another spelling", code == 1 and "already registered as the project myapp" in out, "exit %d: %s" % (code, tail(out)))


def a_team(w):
    d = w.existing()
    code, out = w.plasma("project", "add", d, "--team", "--plugin", "toyplug", "--apply")
    shared = read_json(os.path.join(d, ".claude", "plasma-project.json"))
    check("team shared file", shared == {"team": True, "plugins": ["toyplug"], "default_branch_protected": True, "docs_branch": True},
          "shared file %s: %s" % (shared, tail(out)))
    doc = w.project_file()
    check("team project file", doc is not None and doc.get("shared") == ".claude/plasma-project.json"
          and not any(k in doc for k in ("team", "plugins", "default_branch_protected")), "project file %s" % doc)
    check("team .apex is left to `apex docs branch`", not os.path.lexists(os.path.join(d, ".apex")), "plasma made .apex/: %s" % tail(section(out, ".apex/")))
    check("team .apex/ section", on_docs_branch(out), tail(section(out, ".apex/")))
    # Red (seen): "team handover: the team's file -- config/projects/myapp.claude.json", the member's own file
    handover = out.partition("== handover")[2]
    check("team handover: the team's file", ".claude/plasma-project.json" in handover and "config/projects/" not in handover,
          "config/projects/myapp.claude.json" if "config/projects/" in handover else tail(handover))
    check("team runs setup", w.setup_log() == ["myapp"], "setup.log %s: %s" % (w.setup_log(), tail(section(out, "plugin setup"))))
    calls = w.gh_calls()
    for want in ("PATCH repos/alice/myapp", "POST repos/alice/myapp/rulesets", "PUT repos/alice/myapp/contents/.github/workflows/review-gate.yml",
                 "POST repos/alice/myapp/pulls", "POST repos/alice/myapp/actions/policies"):
        check("team guard: %s" % want, any(c.startswith(want) for c in calls), "calls %s" % calls)
    # Seen failing with TMPDIR=/tmp/t403d (a random temp name holding "403" is in the output's paths): "FAIL team missing -- nothing"
    # (CI Engine suite 1/4). GitHub's words are the datum, not the digits.
    check("team missing", "failed" not in section(out, "missing") and "HTTP 403" not in out, tail(section(out, "missing")))


def on_docs_branch(out):
    """Whether the .apex/ section says that the documents are pushed to apex-docs, who can read them and the next step, and no longer
    that they are committed with the project.
    Red (seen, a clone with an empty origin was sent to a fetch that fails): next: `apex docs branch`, once in each clone that has its origin."""
    said = section(out, ".apex/")
    return all(x in said for x in ("branch apex-docs", "public repository", "`apex docs branch`, once in each clone, after the default branch is on origin")) and "committed with the project" not in said


def a_docs_branch(w):
    """A new team project behind the guard keeps its documents on apex-docs: a protected default branch takes no save of a document.
    Red (seen, the setup never set it): "team shared file" -- shared file {'team': True, 'plugins': ['toyplug'], 'default_branch_protected':
    True}; "docs branch, team: the plan" -- toyplug: the folder is made (README.md) and its documents are committed with the project.
    Controls: the plans under "not" lack one condition each and must keep the setting out. Seen failing, each alone, with its condition taken
    out of plasma/new.py: "docs branch, not with --no-guard", "... no --team", "... no plugin with documents", "... .apex/ tracked"."""
    def plan(*args):
        code, out = w.plasma("project", "add", *args)
        return code == 0 and "docs_branch" in section(out, "project file"), on_docs_branch(out), section(out, "project file") + section(out, ".apex/")

    d, team = w.existing(), ("--team", "--plugin", "toyplug")
    plain = os.path.join(w.top, "plain")  # no git repository yet: nothing in it is tracked
    os.makedirs(plain)
    for label, args in (("team", (d,) + team), ("a folder that is no git repository", (plain,) + team), ("a made project", ("fresh", "--template", "python") + team)):
        field, said, text = plan(*args)
        check("docs branch, %s: the plan" % label, field and said, text)
    write(os.path.join(d, ".apex", "STATE.md"), "mine\n")
    check("docs branch, .apex/ there and untracked: the plan", plan(d, *team)[:2] == (True, True), plan(d, *team)[2])
    for label, args in (("--no-guard", team + ("--no-guard",)), ("no --team", team[1:]), ("no plugin with documents", ("--team", "--plugin", "envplug"))):
        field, said, text = plan(d, *args)
        check("docs branch, not with %s" % label, not field and not said and "myapp.claude.json" in text, text)
    sandbox.git(d, "add", "-A")
    sandbox.git(d, "commit", "-q", "-m", "documents")
    field, said, text = plan(d, *team)
    check("docs branch, not with .apex/ tracked", not field and "committed with the project" in text, text)


def a_docs_branch_no_guard(w):
    """Without the guard a team's documents are committed with the project, so the folder is made and says so."""
    d = w.existing()
    out = w.plasma("project", "add", d, "--team", "--plugin", "toyplug", "--no-guard", "--apply")[1]
    readme = os.path.join(d, ".apex", "README.md")
    check("docs branch, --no-guard: .apex/README.md", os.path.isfile(readme) and "committed with the project" in open(readme, encoding="utf-8").read(), tail(out))
    shared = read_json(os.path.join(d, ".claude", "plasma-project.json"))
    check("docs branch, --no-guard: shared file", shared == {"team": True, "plugins": ["toyplug"]}, "shared file %s" % shared)


def a_docs_branch_shared(w):
    """A clone whose shared file is there: the file stays as it is, and the .apex/ section and folder follow what it says.
    Red (seen): "docs branch, shared with it: .apex/" -- toyplug: the folder is made with a README and its documents are committed with the
    project. (A README of the clone's own is refused by `apex docs branch` when apex-docs holds another one.)"""
    d = w.existing()
    path = os.path.join(d, ".claude", "plasma-project.json")
    doc = {"team": True, "plugins": ["toyplug"], "default_branch_protected": True}
    write_json(path, doc)
    out = w.plasma("project", "add", d)[1]
    check("docs branch, shared without it: committed with the project", "committed with the project" in section(out, ".apex/"), tail(section(out, ".apex/")))
    write_json(path, dict(doc, docs_branch=True))
    before = open(path, encoding="utf-8").read()
    out = w.plasma("project", "add", d, "--apply")[1]
    check("docs branch, shared with it: .apex/", on_docs_branch(out) and not os.path.lexists(os.path.join(d, ".apex")), tail(section(out, ".apex/")))
    check("docs branch, shared with it: the file is kept", open(path, encoding="utf-8").read() == before, "the shared file changed")


def a_docs_branch_alone(w):
    """`docs_branch` needs no `team`: plasma accepts the project file and the sync writes it for the plugin, with no `team` beside it.
    Control: a value that is no boolean is refused."""
    d = w.existing()
    write(os.path.join(w.plugin, "plasma-plugin.json"), json.dumps({"ignore": True, "settings": True}) + "\n")
    w.plasma("project", "add", d, "--plugin", "toyplug", "--apply")
    path, settings = os.path.join(w.stack, "config", "projects", "myapp.claude.json"), os.path.join(d, ".claude", "toyplug.json")
    for value, want in ((True, 0), ("yes", 1)):
        write_json(path, dict(read_json(path), docs_branch=value))
        code, out = w.plasma("sync", "--apply", "myapp")
        project = (read_json(settings) or {}).get("project", {})
        check("docs_branch %r without team" % value, code == want and project.get("docs_branch") is True and "team" not in project,
              "exit %d, project %s: %s" % (code, project, tail(out)))


def a_team_member(w):
    """A member who has not installed the team's plugin yet: the sync is done, and the plugin is what is missing, with the command. Red while the
    sync printed a `!` for it: "a member without the team's plugin: the sync is done -- sync           plasma sync --apply myapp exited 1: ..."."""
    d = w.existing()
    write_json(os.path.join(d, ".claude", "plasma-project.json"), {"team": True, "plugins": ["notyet"]})
    code, out = w.plasma("project", "add", d, "--apply")
    missing = section(out, "missing")
    check("a member without the team's plugin: the sync is done", "done:  plasma sync --apply myapp" in out and "exited" not in missing, missing)
    check("a member without the team's plugin: the plugin is missing, with the command", "plugin notyet" in missing and "plasma plugin add" in missing, missing)


def a_claude_plugin(w):
    """Listing a plugin that Claude Code loads turns it on, so the project file does not write down the plugins and skills the member has that day.
    Red (seen): "a plugin Claude Code loads: no list of the day" -- project file {..., 'plugins_keep': ['mine@market'], ...}, --team too."""
    write(os.path.join(w.plugin, "plasma-plugin.json"), json.dumps({"ignore": True, "harness": ["claude"]}) + "\n")
    write_json(os.path.join(w.home, ".claude", "settings.json"), {"enabledPlugins": {"mine@market": True}})
    d = w.existing()
    code, out = w.plasma("project", "add", d, "--team", "--plugin", "toyplug", "--apply")
    doc = w.project_file() or {}
    check("a plugin Claude Code loads: no list of the day", doc.get("project") and not {"plugins_keep", "skills_keep"} & set(doc),
          "project file %s: %s" % (doc, tail(out)))


def a_setup_env(w):
    """A plugin's `env` names the secret its setup command needs; it comes from credentials/secrets.json, not from the caller's shell.
    Red (seen): "setup gets the secret of the store" failed, env.log held 'unset' -- run_command passed git_env() alone.
    Control: a project whose store lacks the secret runs the setup with the variable unset, and the shell's own value wins."""
    write(os.path.join(w.machine, "credentials", "secrets.json"), json.dumps({"toy_key": "fake-secret-one", "TOY_SETUP_KEY": "fake-secret-two"}) + "\n")
    d = w.existing()
    shell = dict(w.env)
    assert "TOY_SETUP_KEY" not in shell, "the caller's shell must not hold the secret"
    code, out = w.plasma("project", "add", d, "--plugin", "envplug", "--no-guard", "--no-guard-reason", "toy", "--apply", env=shell)
    log = os.path.join(w.envplug, "env.log")
    got = open(log, encoding="utf-8").read().split() if os.path.exists(log) else []
    check("setup gets the secret of the store", got == ["fake-secret-two"], "env.log %s: %s" % (got, tail(section(out, "plugin setup"))))
    check("handover of a project with no team: its own file", "config/projects/myapp.claude.json" in out.partition("== handover")[2], tail(out))
    check("setup output names no secret value", "fake-secret" not in out, tail(out))


def a_no_guard(w):
    d = w.existing()
    code, out = w.plasma("project", "add", d, "--no-guard", "--no-guard-reason", "waits for the runner", "--apply")
    doc = w.project_file()
    check("no-guard project file", doc is not None and "default_branch_protected" not in doc, "project file %s: %s" % (doc, tail(out)))
    check("no-guard calls nothing", not w.gh_calls(), "calls %s" % w.gh_calls())
    check("no-guard missing", "review gate" in section(out, "missing") and "waits for the runner" in section(out, "missing"), tail(section(out, "missing")))
    check("no-guard caller", not os.path.exists(os.path.join(d, ".github", "workflows", "review-gate.yml")), "a gate caller was written")
    # Seen failing: "no-guard writes no kit file -- .github, lefthook.yml, uv.toml".
    kit = [n for n in (".github", "lefthook.yml", "uv.toml") if os.path.lexists(os.path.join(d, n))]
    check("no-guard writes no kit file", not kit, ", ".join(kit))


def a_own_kit_file(w):
    """A file of the person's own where the kit has one stays, the kit writes nothing and `missing` says it; the run is no failure.
    Red (seen): "own lefthook.yml: exit" -- exit 1, missing: repo kit  python.exe exited 1: ... already has lefthook.yml -- nothing written."""
    d = w.existing()
    write(os.path.join(d, "lefthook.yml"), "mine: true\n")
    code, out = w.plasma("project", "add", d, "--apply")
    missing = section(out, "missing")
    check("own lefthook.yml: exit", code == 0, "exit %d, missing: %s" % (code, tail(missing)))
    check("own lefthook.yml: missing names it", any("repo kit" in l and "lefthook.yml" in l for l in missing.splitlines()), tail(missing))
    check("own lefthook.yml: kept, and no kit file beside it", open(os.path.join(d, "lefthook.yml"), encoding="utf-8").read() == "mine: true\n"
          and not os.path.lexists(os.path.join(d, ".github")), "%s" % os.listdir(d))


def a_kit_variant(w):
    """The kit of a Node.js folder is npm's or pnpm's by its `packageManager`, else by its lock file, and pnpm's with neither.
    Red (seen, the kit was always pnpm's): "npm kit: its files -- checks.yml runs npm ci False, pnpm-workspace.yaml there True"."""
    for label, manager, locks, want in (("neither", None, (), "node-pnpm"), ("pnpm-lock.yaml", None, ("pnpm-lock.yaml", "package-lock.json"), "node-pnpm"),
                                        ("package-lock.json", None, ("package-lock.json",), "node-npm"),
                                        ("packageManager npm", "npm@11.4.0", ("pnpm-lock.yaml",), "node-npm"),
                                        ("packageManager pnpm", "pnpm@10.12.1", ("package-lock.json",), "node-pnpm")):
        folder = os.path.join(w.top, label)
        write_json(os.path.join(folder, "package.json"), {"packageManager": manager} if manager else {})
        for lock in locks:
            write(os.path.join(folder, lock), "{}\n")
        got = new.kit_variant(folder, None, False)
        check("kit variant: %s" % label, got == want, "got %s, want %s" % (got, want))
    d = w.existing()
    os.remove(os.path.join(d, "pyproject.toml"))
    write_json(os.path.join(d, "package.json"), {"name": "myapp"})
    write_json(os.path.join(d, "package-lock.json"), {})
    out = w.plasma("project", "add", d, "--apply")[1]
    checks = os.path.join(d, ".github", "workflows", "checks.yml")
    npm_ci = os.path.isfile(checks) and "run: npm ci" in open(checks, encoding="utf-8").read()
    pnpm_file = os.path.lexists(os.path.join(d, "pnpm-workspace.yaml"))
    check("npm kit: its files", npm_ci and not pnpm_file, "checks.yml runs npm ci %s, pnpm-workspace.yaml there %s: %s" % (
        npm_ci, pnpm_file, tail(section(out, "repository (repo kit, ruleset and review gate)"))))


def guard_hooks(w, folder):
    """(the PreToolUse hook entries of the project's settings.local.json that run hooks/guard_tool_use.py, the entry plasma writes for
    `myapp` as the world's own engine builds it): compared with skills.guard_command, never a literal line."""
    sl = read_json(os.path.join(folder, ".claude", "settings.local.json")) or {}
    found = [h for g in (sl.get("hooks") or {}).get("PreToolUse") or [] for h in g.get("hooks") or [] if "guard_tool_use.py" in json.dumps(h)]
    r = subprocess.run([sys.executable, "-c", "import json; from plasma import skills; print(json.dumps(skills.canonical_hook(skills.guard_command('myapp'))))"],
                       cwd=w.root, env=w.env, capture_output=True, text=True, encoding="utf-8", timeout=60)
    return found, json.loads(r.stdout) if r.returncode == 0 else r.stderr


def a_command_guard(w):
    """A new project asks for the command guard: its file says so, the add output names it and sync wires one PreToolUse entry.
    Red (seen, before plasma/new.py wrote it): "command_guard on: project file" -- project file had no command_guard; the entry
    check found no guard hook.
    Control: `--no-guard` alone (the review gate) still writes command_guard, and the flag `--no-command-guard` alone leaves
    default_branch_protected as it was."""
    d = w.existing()
    code, out = w.plasma("project", "add", d, "--apply")
    doc = w.project_file() or {}
    check("command_guard on: project file", doc.get("command_guard") is True, "project file %s: %s" % (doc, tail(out)))
    check("command_guard on: the output names it", "guards       command_guard" in out, tail(section(out, "hooks and guards")))
    found, want = guard_hooks(w, d)
    check("command_guard on: one guard entry, the canonical one", found == [want], "found %s, want %s" % (found, want))


def a_command_guard_team(w):
    """The same for --team: command_guard is not a shared field, so it is in the project file and not in the shared file."""
    d = w.existing()
    code, out = w.plasma("project", "add", d, "--team", "--apply")
    doc = w.project_file() or {}
    shared = read_json(os.path.join(d, ".claude", "plasma-project.json")) or {}
    check("command_guard team: in the project file only", doc.get("command_guard") is True and "command_guard" not in shared,
          "project file %s, shared %s: %s" % (doc, shared, tail(out)))
    found, want = guard_hooks(w, d)
    check("command_guard team: the guard entry", found == [want], "found %s, want %s" % (found, want))


def a_command_guard_shared(w):
    """A checkout that already holds the shared file: the member's project file gets command_guard all the same, and with both values of the
    handover in the team's file there is no handover. Red (seen): "joining a team that set both values: no handover -- : paste this into
    claude, started in ...". Control: a_team, whose shared file has neither, prints one."""
    d = w.existing()
    write_json(os.path.join(d, ".claude", "plasma-project.json"), {"team": True, "default_branch_protected": True, "plugins": ["toyplug"],
                                                                   "protected_paths": ["README.md"], "checks_quick": ["git status"]})
    sandbox.git(d, "add", "-A")
    sandbox.git(d, "commit", "-q", "-m", "shared")
    code, out = w.plasma("project", "add", d, "--apply")
    doc = w.project_file() or {}
    check("command_guard shared checkout: project file", doc.get("command_guard") is True, "exit %d, project file %s: %s" % (code, doc, tail(out)))
    found, want = guard_hooks(w, d)
    check("command_guard shared checkout: the guard entry", found == [want], "found %s, want %s" % (found, want))
    check("joining a team that set both values: no handover", "open a session in the folder" in out and "== handover" not in out,
          tail(out.partition("== handover")[2][:400] or out))


def a_no_command_guard(w):
    """`--no-command-guard` leaves the guard out and the review gate as it was; `--no-guard` leaves the review gate out and keeps the guard.
    Red (seen): "no-command-guard exits 0" -- exit 2, unrecognized arguments: --no-command-guard."""
    d = w.existing()
    code, out = w.plasma("project", "add", d, "--no-command-guard", "--apply")
    doc = w.project_file() or {}
    check("no-command-guard exits 0", code in (0, 1) and doc, "exit %d: %s" % (code, tail(out)))
    check("no-command-guard: no field", "command_guard" not in doc and doc.get("default_branch_protected") is True, "project file %s" % doc)
    check("no-command-guard: prints no guard", "guards       none asked" in out and "guards       command_guard" not in out, tail(section(out, "hooks and guards")))
    check("no-command-guard: no guard hook", guard_hooks(w, d)[0] == [], "hooks %s" % guard_hooks(w, d)[0])


def a_no_guard_keeps_command_guard(w):
    d = w.existing()
    code, out = w.plasma("project", "add", d, "--no-guard", "--no-guard-reason", "toy", "--apply")
    doc = w.project_file() or {}
    check("no-guard alone: command_guard stays", doc.get("command_guard") is True and "default_branch_protected" not in doc, "project file %s: %s" % (doc, tail(out)))
    found, want = guard_hooks(w, d)
    check("no-guard alone: the guard entry", found == [want], "found %s, want %s" % (found, want))


def a_refused(w):
    d = w.existing()
    w.refuse_writes()
    code, out = w.plasma("project", "add", d, "--plugin", "toyplug", "--apply")
    missing = section(out, "missing")
    check("refused: the words", missing.count("HTTP 403") >= 2 and "Resource not accessible by integration" in missing, "missing: %s" % tail(missing))
    check("refused: exit", code == 1, "exit %d" % code)
    check("refused: the run goes on", w.setup_log() == ["myapp"] and "plugin setup" in sections_of(out), "setup.log %s, sections %s" % (w.setup_log(), sections_of(out)))
    check("refused: registered", w.project_file() is not None, "no project file")


def a_blocked_policy(w):
    d = w.existing()
    write(w.gh_mode, "policy\n")
    code, out = w.plasma("project", "add", d, "--apply")
    missing = section(out, "missing")
    check("blocked policy: missing", "actions policy" in missing and "policy 7" in missing and "workflow_call" in missing, "missing: %s" % tail(missing))
    check("blocked policy: exit", code == 1, "exit %d" % code)
    repo = section(out, "repository (repo kit, ruleset and review gate)")
    check("blocked policy: not nothing to change", not any("actions policy" in l and "nothing to change" in l for l in repo.splitlines()), repo)


def a_not_empty(w):
    """A folder that is there and holds something is never written into: refused with exit 1, its files and the world as they were."""
    target = w.project()
    write(os.path.join(target, "keep.txt"), "mine\n")
    before = w.fingerprint()
    code, out = w.plasma("project", "add", "myapp", "--template", "python", "--apply")
    check("not empty: refused", code == 1 and "not empty" in out, "exit %d: %s" % (code, tail(out)))
    check("not empty: nothing written", w.fingerprint() == before and w.project_file() is None, "changed: %s" % left_behind(before, w.fingerprint()))


def a_link(w):
    """A link in the folder's place is refused, never written through."""
    elsewhere = os.path.join(w.top, "elsewhere")
    os.makedirs(elsewhere)
    try:
        os.symlink(elsewhere, w.project(), target_is_directory=True)
    except (OSError, NotImplementedError) as e:
        NOT_RUN.append("a link as the project's folder (this account cannot make a link: %s)" % e)
        return
    code, out = w.plasma("project", "add", "myapp", "--template", "python", "--apply")
    check("link: refused", code == 1 and "is a link" in out, "exit %d: %s" % (code, tail(out)))
    check("link: nothing written through it", os.listdir(elsewhere) == [] and w.project_file() is None,
          "elsewhere holds %s, project file %s" % (os.listdir(elsewhere), w.project_file()))


def a_git_dir(w):
    """GIT_DIR in the caller's environment must not send `git init` of the new project somewhere else."""
    stray = os.path.join(w.top, "stray.git")
    w.plasma("project", "add", "myapp", "--template", "python", "--apply", env=dict(w.env, GIT_DIR=stray))
    check("GIT_DIR: the repository is in the project", os.path.isdir(os.path.join(w.project(), ".git")), "no .git in %s" % w.project())
    check("GIT_DIR: nothing made where the variable points", not os.path.exists(stray), "%s was made" % stray)


def a_rollback(w):
    """A step that fails after the folder exists takes out what the run made: here git init, refused by an invalid init.defaultBranch."""
    env = dict(w.env, GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="init.defaultBranch", GIT_CONFIG_VALUE_0="a..b")
    code, out = w.plasma("project", "add", "myapp", "--template", "python", "--apply", env=env)
    check("rollback: the run fails with git's words", code == 1 and "git init failed" in out, "exit %d: %s" % (code, tail(out)))
    check("rollback: it says what it removed", "what this run made was removed" in out, tail(out))
    check("rollback: the folder and the registration are gone", not os.path.lexists(w.project()) and w.project_file() is None,
          "folder %s, project file %s" % (os.path.lexists(w.project()), w.project_file()))


def a_empty_folder(w):
    """An empty folder already in the new project's place is used, and a failed run leaves it there, empty.
    Red (seen, the folder was always made): "empty folder: used" -- exit 1: ! plasma project add: [WinError 183] Cannot create a file when
    that file already exists.
    Red (seen, the plan looked for a repository that only --apply makes): "empty folder: the plan  says what --apply does with the kit" --
    exit 0: repo kit     needs a git repository."""
    os.makedirs(w.project())
    for extra, want in (((), "would: render the python-uv repo kit"), (("--no-git",), "needs a git repository")):
        code, out = w.plasma("project", "add", "myapp", "--template", "python", *extra)
        repo = section(out, "repository (repo kit, ruleset and review gate)")
        check("empty folder: the plan %s says what --apply does with the kit" % " ".join(extra), code == 0 and want in repo, "exit %d: %s" % (code, tail(repo)))
    env = dict(w.env, GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="init.defaultBranch", GIT_CONFIG_VALUE_0="a..b")
    code, out = w.plasma("project", "add", "myapp", "--template", "python", "--apply", env=env)
    check("empty folder: a failed run fails with git's words", code == 1 and "git init failed" in out, "exit %d: %s" % (code, tail(out)))
    check("empty folder: a failed run leaves it there and empty", os.path.isdir(w.project()) and os.listdir(w.project()) == [] and w.project_file() is None,
          "folder %s, project file %s" % (os.path.isdir(w.project()) and os.listdir(w.project()), w.project_file()))
    code, out = w.plasma("project", "add", "myapp", "--template", "python", "--apply")
    check("empty folder: used", code == 0 and w.project_file() is not None and os.path.isfile(os.path.join(w.project(), "README.md")),
          "exit %d: %s" % (code, tail(out)))


def a_lock(w):
    """Two runs take turns: with one holding STATE/new.lock the second stops (exit 2) and writes nothing; once the first is done it goes."""
    os.makedirs(os.path.join(w.machine, "state"), exist_ok=True)
    before = w.fingerprint()
    env = dict(w.env, TOY_LOCK_TIMEOUT="1")
    with sysutil.lock(os.path.join(w.machine, "state", "new.lock"), 5):
        code, out = w.plasma("project", "add", "myapp", "--template", "python", "--apply", env=env)
    check("lock: the second run stops", code == 2 and "another plasma new still holds" in out, "exit %d: %s" % (code, tail(out)))
    check("lock: it wrote nothing", not os.path.lexists(w.project()) and w.project_file() is None, "folder %s" % os.path.lexists(w.project()))
    code, out = w.plasma("project", "add", "myapp", "--template", "python", "--apply", env=env)
    check("lock: free again, the run goes", w.project_file() is not None, "exit %d: %s" % (code, tail(out)))


def a_names(w):
    """A name that is no project name, a folder named so without --name, and a --path inside the plasma checkout: exit 2, nothing written."""
    before = w.fingerprint()
    for args, want in ((("project", "add", "My_App", "--template", "python", "--apply"), "not a project name"),
                       (("project", "add", "myapp", "--template", "python", "--path", w.root, "--apply"), "inside the plasma checkout")):
        code, out = w.plasma(*args)
        check("names: %s" % want, code == 2 and want in out, "exit %d: %s" % (code, tail(out)))
    odd = os.path.join(w.top, "Odd_Name")
    write(os.path.join(odd, "README.md"), "x\n")
    before = w.fingerprint()
    code, out = w.plasma("project", "add", odd, "--apply")
    check("names: an adopted folder with no valid name", code == 2 and "--name" in out, "exit %d: %s" % (code, tail(out)))
    check("names: nothing written", w.fingerprint() == before, "changed: %s" % left_behind(before, w.fingerprint()))


# Each control breaks one line of the world's engine copy (plasma/new.py) and the case must then fail: a check that cannot fail proves nothing.
CONTROLS = [
    ("not empty", a_not_empty, ("plasma/new.py", "        if os.listdir(target):", "        if False:")),
    ("link", a_link, ("plasma/new.py", "    if os.path.islink(target):", "    if False:")),
    ("GIT_DIR", a_git_dir, ("plasma/new.py", "capture_output=True, text=True, env=lib.git_env())\n    except FileNotFoundError:",
                           "capture_output=True, text=True)\n    except FileNotFoundError:")),
    ("rollback", a_rollback, ("plasma/new.py", "                    complete = rollback(undo)\n                    raise", "                    complete = True\n                    raise")),
    ("lock", a_lock, ("plasma/new.py", "            held.enter_context(sysutil.lock(path, timeout))", "            pass")),
    ("name", a_names, ("plasma/new.py", "    if not KEBAB.match(name):", "    if False:")),
]


def a_setup_failures(w):
    """A setup command that fails is a failure (`failed:` in the section `plugin setup`, its words under `missing`, exit 1), and so is a
    command shlex cannot split (a ValueError is a setup failure, not a traceback). Red while the section was called `Linear`: "a setup
    command that fails is a failure -- exit 1" with an empty `plugin setup` section; red with `except OSError` alone for the second: a
    ValueError traceback."""
    folder = os.path.join(w.machine, "plugins", "failplug")
    write(os.path.join(folder, "plasma-plugin.json"), json.dumps({"setup": ["python3 <PLUGIN>/setup.py"]}) + "\n")
    write(os.path.join(folder, "setup.py"), "import sys\nsys.stderr.write('disk on fire\\n')\nsys.exit(1)\n")
    code, out = w.plasma("project", "add", w.existing(), "--plugin", "failplug", "--no-guard", "--no-guard-reason", "toy", "--apply")
    check("a setup command that fails is a failure",
          code == 1 and "failed:" in section(out, "plugin setup") and "disk on fire" in section(out, "missing"),
          "exit %d: %s" % (code, tail(out, 14)))
    w2 = World("w2")
    try:
        folder = os.path.join(w2.machine, "plugins", "quoteplug")
        write(os.path.join(folder, "plasma-plugin.json"), json.dumps({"setup": ["python3 'unclosed"]}) + "\n")
        code, out = w2.plasma("project", "add", w2.existing(), "--plugin", "quoteplug", "--no-guard", "--no-guard-reason", "toy", "--apply")
        check("a setup command shlex cannot split is a failure line, not a traceback",
              code == 1 and "failed:" in out and "Traceback" not in out, "exit %d: %s" % (code, tail(out, 14)))
    finally:
        w2.close()


def main():
    for label, fn in (("the old command", a_old_command), ("plan", a_plan), ("make", a_make), ("adopt", a_adopt), ("team", a_team), ("team member", a_team_member),
                      ("docs branch", a_docs_branch), ("docs branch, no guard", a_docs_branch_no_guard), ("docs branch, shared", a_docs_branch_shared),
                      ("docs branch, no team", a_docs_branch_alone), ("a plugin Claude Code loads", a_claude_plugin),
                      ("setup env", a_setup_env), ("setup failures", a_setup_failures), ("no guard", a_no_guard), ("a kit file of their own", a_own_kit_file), ("the kit of a Node.js folder", a_kit_variant), ("command guard", a_command_guard),
                      ("command guard, team", a_command_guard_team), ("command guard, shared", a_command_guard_shared),
                      ("no command guard", a_no_command_guard), ("no guard keeps the guard", a_no_guard_keeps_command_guard), ("a refused guard", a_refused),
                      ("a policy that blocks the gate", a_blocked_policy),
                      ("a folder that is not empty", a_not_empty), ("an empty folder", a_empty_folder), ("a link", a_link), ("GIT_DIR", a_git_dir), ("a failed step", a_rollback),
                      ("the lock", a_lock), ("names and paths", a_names)):
        w = World("w")
        try:
            fn(w)
        finally:
            w.close()
    for label, fn, mutation in CONTROLS:
        w = World("c", mutate=[mutation])
        was, skipped = len(failures), len(NOT_RUN)
        try:
            fn(w)
        finally:
            w.close()
        broke = failures[was:]
        del failures[was:]
        if len(NOT_RUN) > skipped:  # its case could not run here (said once, by the case's own run): there is nothing for the control to break
            del NOT_RUN[skipped:]
            continue
        check("control %s: the case fails on a broken copy" % label, not w.anchors_missing and broke, "; ".join(w.anchors_missing) or "it passed")
    sandbox.cleanup()
    for n in NOT_RUN:
        print("NOT RUN, NOT ARMED: %s" % n)
    if failures:
        print("%d check(s), %d failure(s)" % (n_checks[0], len(failures)))
        for f in failures:
            print("FAIL %s" % f)
        sys.exit(1)
    print("%d check(s), 0 failures" % n_checks[0])


if __name__ == "__main__":
    main()
