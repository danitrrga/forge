#!/usr/bin/env python3
"""`forge project add` (forge/new.py): a project set up to the whole system, new or already there, in a toy world of tests/sandbox.py:
W/forge (an engine copy with its own config/forge.json, an origin and a toy plugin), W/home, W/projects (the `projects_dir` of that
forge.json) and W/cwd (an empty directory every command runs from). GitHub is a fake `gh` on PATH that logs each call and answers
the repository alice/myapp; the programs and people have neutral names (AGENTS.md rule 5).

Cases, each seen failing first on the tree before `forge project add` existed (every `project add` run died with the usage line,
`invalid choice: 'project'`; the old-command case passed there for `forge new` of a path only and failed for a name):
  - the plan prints the sections project file, instructions, plugins, .fwx/, hooks and guards, repository, Linear, missing, doctor
    in that order and leaves the world's fingerprint as it was; the fake GitHub is asked reads only.
  - `forge project add myapp --template python --apply` makes the folder (.gitignore, README.md, git init), registers the project,
    syncs it and renders the repo kit; the repository is not on GitHub yet, and `missing` says so.
  - `forge project add DIR` adopts a folder that exists; the folder's own files are kept; a second add is refused.
  - `--team --plugin toyplug` writes `team: true`, the plugins and the guard flag in the checkout's shared file, none of them in the
    project file, the .fwx/ folder, and runs the plugin's setup command with the project's name (the Linear step).
  - with the guard, GitHub is asked for allow_auto_merge, the ruleset and the review gate's caller.
  - `--no-guard --no-guard-reason WHY`: no `default_branch_protected` anywhere, GitHub is not called, and `missing` names the review
    gate with WHY.
  - a GitHub that answers 403 to every write: each guard step is listed under missing with GitHub's words, the Linear step still runs,
    the exit is 1. Control: the team case, the same run against the answering GitHub, lists no 403.
  - `forge new NAME`, `forge new PATH` and `forge new ... --stack` exit 2 naming `forge project add` (and `--template`), writing nothing.
Mutant of the 403 case (Report.step not catching GitHub's errors, so a guard error stops the run): FAIL refused: the words -- missing: ;
FAIL refused: the run goes on -- setup.log [], sections ['project file', ..., 'repository (repo kit, ruleset and review gate)'] (no Linear).
The driver replaces guard.gh_api in the world's own forge: a fake `gh` on PATH is a .cmd on Windows, where cmd.exe reads the `&` of a
query. The world's doctor has no gh, so its pr guard row is a SKIP."""
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.realpath(__file__))))

SECTIONS = ["project file", "instructions", "plugins", ".fwx/", "hooks and guards", "repository (repo kit, ruleset and review gate)",
            "Linear", "missing", "doctor"]
failures, n_checks = [], [0]

# The driver every command runs through: the world's own forge with `guard.gh_api` (the `gh api` call) replaced by a fake GitHub that
# knows one repository, alice/myapp, an admin of it, with no rulesets and no pull requests. It logs each call. In the mode `refuse` every
# write is answered 403 with the words gh prints. (A fake `gh` on PATH would be a .cmd file on Windows, where cmd.exe reads the `&` of a
# query as its own.) forge's other processes (the sync, the doctor) have no fake: with no gh on PATH the doctor's pr guard row is a SKIP.
DRIVER = r'''import json, os, sys
sys.path.insert(0, %(root)r)
from forge import cli, guard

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
        return {"allow_auto_merge": False, "default_branch": "main", "permissions": {"admin": True}}
    if method != "GET":
        return {}
    if rest[0] == "branches":
        return {"commit": {"sha": "abc123"}}
    if rest[0] in ("contents", "git"):
        raise guard.GhError(404, "gh: Not Found (HTTP 404)")
    return []

guard.gh_api = hub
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
        self.root, self.home = os.path.join(self.top, "forge"), os.path.join(self.top, "home")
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
            sandbox.git(self.root, "remote", "add", "origin", "https://github.com/example-org/forge.git")
            sandbox.git(self.root, "update-ref", "refs/remotes/origin/master", "HEAD")
        self.stack, self.machine = os.path.join(self.home, "forge"), os.path.join(self.home, ".forge")
        cfg = os.path.join(self.stack, "config")
        os.makedirs(os.path.join(cfg, "projects"))
        doc = read_json(os.path.join(self.root, "examples", "forge.json"))
        doc["projects_dir"] = self.projects
        write(os.path.join(cfg, "forge.json"), json.dumps(doc, indent=2) + "\n")
        for name in ("mcp-registry.json", "gateway.json"):
            shutil.copy(os.path.join(self.root, "examples", name), os.path.join(cfg, name))
        os.makedirs(os.path.join(self.machine, "credentials"), mode=0o700)
        write(os.path.join(self.machine, "credentials", "secrets.json"), "{}\n")
        shutil.copy(os.path.join(self.root, "examples", "AGENT-SYSTEM.md"), os.path.join(cfg, "AGENT-SYSTEM.md"))
        # the toy plugin: a settings-less plugin that keeps documents in .fwx/ (an ignore block) and has one setup command
        self.plugin = os.path.join(self.machine, "plugins", "toyplug")
        write(os.path.join(self.plugin, "forge-plugin.json"), json.dumps({"ignore": True, "setup": ["python3 <PLUGIN>/setup.py <PROJECT>"]}) + "\n")
        write(os.path.join(self.plugin, "setup.py"), SETUP)
        # a plugin whose setup needs a secret of credentials/secrets.json in its environment (fwx's `linear project ensure` needs LINEAR_API_KEY)
        self.envplug = os.path.join(self.machine, "plugins", "envplug")
        write(os.path.join(self.envplug, "forge-plugin.json"), json.dumps({"env": {"TOY_SETUP_KEY": "toy_key"}, "setup": ["python3 <PLUGIN>/setup.py"]}) + "\n")
        write(os.path.join(self.envplug, "setup.py"), ENVSETUP)
        # what the guard's catalogue reads of fwx: the engine's own copy of its default catalogue and code
        for rel in ("lib", "data"):
            shutil.copytree(os.path.join(sandbox.FORGE, "plugins", "fwx", rel), os.path.join(self.root, "plugins", "fwx", rel),
                            ignore=shutil.ignore_patterns("__pycache__", "tests"))
        self.gh_log, self.gh_mode = os.path.join(self.logs, "gh.log"), os.path.join(self.logs, "gh.mode")
        self.driver = os.path.join(self.top, "driver.py")
        write(self.driver, DRIVER % {"root": self.root, "log": self.gh_log, "mode": self.gh_mode})
        self.env = sandbox.bare_env(self.home, self.tmp, None, FORGE_WRITE_LOG=os.path.join(self.logs, "writes.log"),
                                    GIT_AUTHOR_NAME="alice", GIT_AUTHOR_EMAIL="alice@example.com",
                                    GIT_COMMITTER_NAME="alice", GIT_COMMITTER_EMAIL="alice@example.com")

    def close(self):
        sandbox.rmtree(self.top)
        if self.top in sandbox._made:
            sandbox._made.remove(self.top)

    def forge(self, *args, env=None, cwd=None, raw=False):
        """(exit code, output) of forge through the driver (a fake GitHub), or with `raw` of bin/forge itself."""
        entry = os.path.join(self.root, "bin", "forge") if raw else self.driver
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
        """A path of the world: config/ and skills/ are in the stack `~/forge`, credentials/, data/ and plugins/ in the machine folder
        `~/.forge`, anything else in the engine copy."""
        home = self.stack if parts[:1] in (("config",), ("skills",)) else self.machine if parts[:1] in (("credentials",), ("data",), ("plugins",)) else self.root
        return os.path.join(home, *parts)

    def snapshot(self):
        """Every file of the world by kind, mode and content (not mtime), the write log left out; .git directories are not walked
        by sandbox.manifest, so their paths are added."""
        snap = {k: v[:3] for k, v in sandbox.manifest(self.top).items() if k != "log" and not k.startswith("log" + os.sep)
                and not k.startswith("home" + os.sep + ".local") and not k.startswith("home" + os.sep + ".forge" + os.sep + "state")}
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
    for args, want in ((("new", "myapp"), ["forge project add"]), (("new", "myapp", "--stack", "generic", "--apply"), ["forge project add", "--template"]),
                       (("new", w.project()), ["forge project add"])):
        code, out = w.forge(*args)
        check("forge %s" % " ".join(args[:2]), code == 2 and all(x in out for x in want), "exit %d, want 2 naming %s: %s" % (code, want, tail(out)))
    check("forge new wrote", w.fingerprint() == before, "the world changed")


def a_plan(w):
    w.existing()
    before = w.fingerprint()
    code, out = w.forge("project", "add", w.project(), "--team", "--plugin", "toyplug")
    check("plan exit", code == 0, "exit %d: %s" % (code, tail(out)))
    check("plan sections", sections_of(out) == SECTIONS, "sections %s, want %s" % (sections_of(out), SECTIONS))
    check("plan writes nothing", w.fingerprint() == before, "the dry-run changed the world")
    writes = [c for c in w.gh_calls() if not c.startswith("GET ")]
    check("plan reads GitHub only", w.gh_calls() and not writes, "calls %s" % w.gh_calls())
    check("plan names the steps", "would:" in section(out, "Linear") and "toyplug" in section(out, "Linear"), tail(section(out, "Linear")))


def a_make(w):
    code, out = w.forge("project", "add", "myapp", "--template", "python", "--apply")
    d = w.project()
    check("make exit", code == (1 if "forge doctor myapp fails beyond" in out else 0), "exit %d: %s" % (code, tail(out)))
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
    code, out = w.forge("project", "add", d, "--apply")
    doc = w.project_file()
    check("adopt registers", doc is not None and doc["project"] == "myapp" and doc.get("default_branch_protected") is True,
          "exit %d, project file %s: %s" % (code, doc, tail(out)))
    check("adopt keeps the folder", open(os.path.join(d, "README.md"), encoding="utf-8").read() == "myapp, mine\n", "README.md changed")
    check("adopt a second time", w.forge("project", "add", d, "--apply")[0] == 1, "a registered folder was added again")


def a_team(w):
    d = w.existing()
    code, out = w.forge("project", "add", d, "--team", "--plugin", "toyplug", "--apply")
    shared = read_json(os.path.join(d, ".claude", "forge-project.json"))
    check("team shared file", shared == {"team": True, "plugins": ["toyplug"], "default_branch_protected": True},
          "shared file %s: %s" % (shared, tail(out)))
    doc = w.project_file()
    check("team project file", doc is not None and doc.get("shared") == ".claude/forge-project.json"
          and not any(k in doc for k in ("team", "plugins", "default_branch_protected")), "project file %s" % doc)
    check("team .fwx", os.path.isfile(os.path.join(d, ".fwx", "README.md")), "no .fwx/README.md: %s" % tail(section(out, ".fwx/")))
    check("team runs setup", w.setup_log() == ["myapp"], "setup.log %s: %s" % (w.setup_log(), tail(section(out, "Linear"))))
    calls = w.gh_calls()
    for want in ("PATCH repos/alice/myapp", "POST repos/alice/myapp/rulesets", "PUT repos/alice/myapp/contents/.github/workflows/review-gate.yml",
                 "POST repos/alice/myapp/pulls"):
        check("team guard: %s" % want, any(c.startswith(want) for c in calls), "calls %s" % calls)
    # Seen failing with TMPDIR=/tmp/t403d (a random temp name holding "403" is in the output's paths): "FAIL team missing -- nothing"
    # (CI Engine suite 1/4). GitHub's words are the datum, not the digits.
    check("team missing", "failed" not in section(out, "missing") and "HTTP 403" not in out, tail(section(out, "missing")))


def a_setup_env(w):
    """A plugin's `env` names the secret its setup command needs; it comes from credentials/secrets.json, not from the caller's shell.
    Red (seen): "setup gets the secret of the store" failed, env.log held 'unset' -- run_command passed git_env() alone.
    Control: a project whose store lacks the secret runs the setup with the variable unset, and the shell's own value wins."""
    write(os.path.join(w.machine, "credentials", "secrets.json"), json.dumps({"toy_key": "fake-secret-one", "TOY_SETUP_KEY": "fake-secret-two"}) + "\n")
    d = w.existing()
    shell = dict(w.env)
    assert "TOY_SETUP_KEY" not in shell, "the caller's shell must not hold the secret"
    code, out = w.forge("project", "add", d, "--plugin", "envplug", "--no-guard", "--no-guard-reason", "toy", "--apply", env=shell)
    log = os.path.join(w.envplug, "env.log")
    got = open(log, encoding="utf-8").read().split() if os.path.exists(log) else []
    check("setup gets the secret of the store", got == ["fake-secret-two"], "env.log %s: %s" % (got, tail(section(out, "Linear"))))
    check("setup output names no secret value", "fake-secret" not in out, tail(out))


def a_no_guard(w):
    d = w.existing()
    code, out = w.forge("project", "add", d, "--no-guard", "--no-guard-reason", "waits for the runner", "--apply")
    doc = w.project_file()
    check("no-guard project file", doc is not None and "default_branch_protected" not in doc, "project file %s: %s" % (doc, tail(out)))
    check("no-guard calls nothing", not w.gh_calls(), "calls %s" % w.gh_calls())
    check("no-guard missing", "review gate" in section(out, "missing") and "waits for the runner" in section(out, "missing"), tail(section(out, "missing")))
    check("no-guard caller", not os.path.exists(os.path.join(d, ".github", "workflows", "review-gate.yml")), "a gate caller was written")


def a_refused(w):
    d = w.existing()
    w.refuse_writes()
    code, out = w.forge("project", "add", d, "--plugin", "toyplug", "--apply")
    missing = section(out, "missing")
    check("refused: the words", missing.count("HTTP 403") >= 2 and "Resource not accessible by integration" in missing, "missing: %s" % tail(missing))
    check("refused: exit", code == 1, "exit %d" % code)
    check("refused: the run goes on", w.setup_log() == ["myapp"] and "Linear" in sections_of(out), "setup.log %s, sections %s" % (w.setup_log(), sections_of(out)))
    check("refused: registered", w.project_file() is not None, "no project file")


def main():
    for label, fn in (("the old command", a_old_command), ("plan", a_plan), ("make", a_make), ("adopt", a_adopt), ("team", a_team),
                      ("setup env", a_setup_env), ("no guard", a_no_guard), ("a refused guard", a_refused)):
        w = World("w")
        try:
            fn(w)
        finally:
            w.close()
    sandbox.cleanup()
    if failures:
        print("%d check(s), %d failure(s)" % (n_checks[0], len(failures)))
        for f in failures:
            print("FAIL %s" % f)
        sys.exit(1)
    print("%d check(s), 0 failures" % n_checks[0])


if __name__ == "__main__":
    main()
