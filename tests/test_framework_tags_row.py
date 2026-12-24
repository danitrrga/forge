#!/usr/bin/env python3
"""12.5 T2: the `framework tags` row of `plasma doctor` (plasma/plugins.py tags_row, wired into both row tables of plasma/cli.py).
For each framework project it asks the project's apex (`apex tags list --json`, plasma never imports apex) which catalogue is in force and says
how many tags and globs it looked at and how many protected_paths globs apex still counts as area:protected. Runs in a toy world of
tests/test_new.py (World), once with the toy apex of tests/fixtures/toy-apex as the framework plugin (the plugin's command answers) and once with World's
toy plugin, which has no bin/apex.

Cases (a project made by `plasma project add --plugin apex --apply`, then committed on branch master):
  a  no catalogue committed: PASS naming apex's default catalogue, the counts and the protected_paths globs.
  b  its own `.github/tags.json` committed (a copy of apex's default catalogue): PASS naming it as the project's own.
  c  a catalogue with floor `huge`: FAIL naming the field, the value and the file to edit; `plasma doctor` (no name) FAILs too, exit 1.
  d  no framework project, or the project's framework off: SKIP, NOT RUN, NOT ARMED, saying nothing was looked at.
  e  apex missing from the plugin: SKIP, NOT RUN, NOT ARMED (neither a PASS nor a FAIL), the project named as not looked at.
Seen failing first, on the code before the row existed:
  FAIL real: a: want a PASS naming apex's default catalogue ...: no `framework tags` row in plasma doctor demo
  FAIL real: c: want a FAIL ...: no `framework tags` row in plasma doctor demo (a planted catalogue with floor huge does not FAIL)
DTC-382 (the strict exit-1 rule of make() with no `claude` on PATH, GitHub's Linux runner; run here with PATH holding no claude), red before world() gave the world a stub claude:
  AssertionError: plasma project add demo --plugin apex --apply: exit 1, and not the one tolerated (a failed row that is not apex's setup: sync   plasma sync --apply demo exited 1: == plasma: agent config ==)
Controls (one line of plasma/plugins.py tags_row changed in the world), seen when written, not run since the purge of inline mutants: the
FAIL branch taken out is caught by c; a row that PASSes with nothing looked at is caught by e."""
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402
import test_new as tn  # noqa: E402

REAL_APEX = os.path.join(sandbox.PLASMA, "tests", "fixtures", "toy-apex")  # a toy apex with the one command the row asks: bin/apex tags list --json
looked = [0]


def world(tag, real=True, mutate=()):
    """A toy world whose framework plugin, the one with a `catalogue` command, is the real plugins/apex or (not real) a toy one without bin/apex."""
    w = tn.World(tag, mutate=mutate)
    # A `claude` on PATH that registers the plugin's marketplace in the toy HOME and nothing else: the sync's framework step runs
    # `claude plugin marketplace add`, and with none on PATH (GitHub's Linux runner) it prints a `!` line and the sync exits 1 (DTC-382);
    # with the real one on PATH (a developer's machine) the real claude would run.
    w.env["PATH"] = sandbox.stub_claude(os.path.join(w.top, "fake-bin"), os.path.join(w.logs, "claude.log")) + os.pathsep + w.env["PATH"]
    if real:
        shutil.copytree(REAL_APEX, w.path("plugins", "apex"), ignore=shutil.ignore_patterns("__pycache__", "tests"))  # the installed plugin, in ~/.plasma
        w.fw = "apex"
    else:
        tn.write(os.path.join(w.plugin, "plasma-plugin.json"), '{"harness": ["claude"], "catalogue": ["bin/apex", "tags", "list", "--json"]}\n')
        w.fw = "toyplug"
    return w


def git(path, *args):
    env = dict(sandbox.GIT_ENV, PATH=os.environ["PATH"], GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")
    for k in ("HOME", "SYSTEMROOT"):
        if k in os.environ:
            env[k] = os.environ[k]
    r = subprocess.run(["git", "-C", path] + list(args), capture_output=True, text=True, env=env)
    if r.returncode:
        raise AssertionError("git %s: %s" % (" ".join(args), r.stderr.strip()))


BEYOND = " fails: "  # the line `plasma project add` prints for a doctor FAIL


def exit_1_cause(real, out):
    """None when the 1 of `plasma project add --plugin <framework> --apply` has the cause this toy world gives it, else what is missing. Not
    the handoff sentence about the `instruction files` row: `project add` prints it whenever the project has a handoff, whatever else failed.
    Real apex: a setup command that fails is a failed `missing` row, and doctor fails on nothing (the `instruction files` row is a SKIP for a fresh project).
    Toy plugin (no marketplace.json): the sync dry-run fails, so doctor's `generated` row fails too, and no other row."""
    beyond = [l for l in out.splitlines() if l.startswith("! plasma project add:") and BEYOND in l]
    if real:
        if beyond:
            return "doctor fails: %s" % beyond[0]
        # The stderr wording of a setup command that fails reaches `out` on one platform and not another, so the cause is
        # held by the rows: no failed row but apex's setup. (A runner with no `claude` also fails the sync row: world() gives the world a stub claude, DTC-382.)
        failed = [l for l in out.splitlines() if re.match(r"^  \S.* exited \d+", l)]
        other = [l for l in failed if not l.lstrip().startswith("apex setup")]
        return "a failed row that is not apex's setup: %s" % other[0].strip() if other else None
    if len(beyond) != 1 or "FAIL  generated" not in beyond[0] or " | FAIL" in beyond[0]:
        return "doctor does not fail on `generated` alone: %s" % (beyond or "no `fails:` line")
    return None


def make(w):
    """plasma project add demo --team --plugin <the framework plugin> --apply (a team project: a plugin Claude Code loads turns on through plugins_keep only there) (exit 0, or the 1 that exit_1_cause names for this world; any other exit, or a 1 without that cause, raises), then the
    project's first commit on `master`, the default branch apex.json names (apex reads the catalogue of a commit)."""
    code, out = w.plasma("project", "add", "demo", "--template", "generic", "--team", "--plugin", w.fw, "--no-guard", "--no-guard-reason", "toy world", "--apply")
    p = w.project("demo")
    why = exit_1_cause(w.fw == "apex", out) if code == 1 else None
    if code not in (0, 1) or why:
        raise AssertionError("plasma project add demo --plugin %s --apply: exit %d, and not the one tolerated (%s): %s" % (w.fw, code, why or "exit %d" % code, tn.tail(out, 5)))
    if not os.path.isfile(w.path("config", "projects", "demo.claude.json")):
        raise AssertionError("plasma project add demo --plugin %s --apply: exit %d: %s" % (w.fw, code, tn.tail(out, 5)))
    os.makedirs(os.path.join(p, ".github"), exist_ok=True)  # the project's own copy of apex's default catalogue (nothing in plasma writes it now)
    shutil.copy(os.path.join(REAL_APEX, "data", "tags.default.json"), os.path.join(p, ".github", "tags.json"))
    git(p, "checkout", "-q", "-B", "master")
    git(p, "add", "-A")
    git(p, "commit", "-q", "-m", "first")
    return p


def row(w, *args):
    """(the one `framework tags` row of plasma doctor, or None; the exit code)."""
    code, out = w.plasma("doctor", *args)
    rows = [l for l in out.splitlines() if "framework tags" in l and l.startswith(("PASS", "FAIL", "SKIP", "WARN"))]
    return (rows[0] if len(rows) == 1 else None), code


def case_abc(w):
    bad = []
    p = make(w)
    own = os.path.join(p, ".github", "tags.json")
    git(p, "rm", "-q", ".github/tags.json")
    git(p, "commit", "-q", "-m", "no catalogue")
    default = tn.read_json(os.path.join(REAL_APEX, "data", "tags.default.json"))
    looked[0] += 1
    r, _ = row(w, "demo")
    if not r or not r.startswith("PASS") or "apex's default catalogue" not in r or "looked at 1 project(s)" not in r \
            or "%d tag(s)" % len(default["tags"]) not in r or "protected_paths glob(s) in plasma's project file" not in r:
        bad.append("a: want a PASS naming apex's default catalogue, its tag count and the protected_paths globs: %s"
                   % (r or "no `framework tags` row in plasma doctor demo"))
    git(p, "checkout", "-q", "HEAD~1", "--", ".github/tags.json")
    git(p, "commit", "-q", "-m", "own catalogue")
    looked[0] += 1
    r, _ = row(w, "demo")
    if not r or not r.startswith("PASS") or "its own catalogue (master:.github/tags.json)" not in r:
        bad.append("b: want a PASS naming the project's own catalogue: %s" % (r or "no `framework tags` row in plasma doctor demo"))
    doc = tn.read_json(own)
    doc["tags"]["area:docs"]["floor"] = "huge"
    tn.write_json(own, doc)
    git(p, "commit", "-q", "-am", "broken floor")
    looked[0] += 1
    r, _ = row(w, "demo")
    if not r or not r.startswith("FAIL") or "area:docs.floor" not in r or "huge" not in r or ".github" not in r or "edit and commit" not in r or " on master" not in r:
        bad.append("c: want a FAIL naming the field, the value and the file to edit: %s"
                   % (r or "no `framework tags` row in plasma doctor demo (a planted catalogue with floor huge does not FAIL)"))
    # g: bytes that are no UTF-8 crash apex: any exit that is not a named not-run cause is a FAIL, never a SKIP (rule 4)
    with open(own, "wb") as fh:
        fh.write(b"\xff")
    git(p, "commit", "-q", "-am", "binary catalogue")
    looked[0] += 1
    r, _ = row(w, "demo")
    if not r or not r.startswith("FAIL") or "demo" not in r:
        bad.append("g: a catalogue apex crashes on: want a FAIL naming demo and apex's reason: %s" % r)
    tn.write_json(own, doc)
    git(p, "commit", "-q", "-am", "broken floor again")
    looked[0] += 1
    r, code = row(w)
    if not r or not r.startswith("FAIL") or code != 1:
        bad.append("c: plasma doctor (no name): want the FAIL row and exit 1, got %s, exit %d" % (r, code))
    return bad


def set_repos(w, p, repos, plugins):
    """The project's apex.json `project.repos`, and the plugins its plasma project file lists (besides the framework plugin)."""
    cfg = os.path.join(p, ".claude", "apex.json")
    doc = tn.read_json(cfg)
    doc.setdefault("project", {})["repos"] = repos
    tn.write_json(cfg, doc)
    pf = w.path("config", "projects", "demo.claude.json")
    prof = tn.read_json(pf)
    prof["plugins"] = [w.fw] + plugins
    tn.write_json(pf, prof)


def case_repos_review(w):
    """PR 505 review: with the plugin installed, all three refusals of apex's `_declared` get the plugin fix (the exact #495 case is
    path 'plugins/cache-tax' with the plugin linked in ~/.plasma/plugins, so the workspace has no such folder; an absolute path is
    'not a path relative to the workspace'); and only a name in the project's `plugins` is called a plugin. Red on 4e82646e:
    "i: ... FAIL ... fix: edit and commit .../.github/tags.json" for the first two, and "k: ... names the plugin" for a repo that is not one.
    That repo is a line of the project file, so the fix names that file. Red before: "k: installed, but not one of the project's plugins: want
    the project file: FAIL framework tags ... fix: edit and commit .../.github/tags.json on master"."""
    bad = []
    p = make(w)
    os.makedirs(w.path("plugins", "cache-tax"))  # linked/installed in the machine's folder
    elsewhere = os.path.join(w.top, "elsewhere", "cache-tax")
    for label, path in (("i: path plugins/cache-tax, the workspace has no such folder", "plugins/cache-tax"), ("j: an absolute path", elsewhere)):
        set_repos(w, p, {"cache-tax": {"path": path}}, ["cache-tax"])
        looked[0] += 1
        r, _ = row(w, "demo")
        if not r or not r.startswith("FAIL") or "linked outside the workspace" not in r or "plasma plugin add cache-tax" not in r or "tags.json" in r:
            bad.append("%s, plugin installed: want the plugin fix, not the catalogue file: %s" % (label, r))
    set_repos(w, p, {"cache-tax": {"path": "plugins/cache-tax"}}, [])  # a repository, not one of the project's plugins
    for label in ("k: installed", "k2: not installed"):
        looked[0] += 1
        r, _ = row(w, "demo")
        if not r or not r.startswith("FAIL") or "plasma plugin add" in r or "tags.json" in r or "demo.claude.json" not in r:
            bad.append("%s, but not one of the project's plugins: want the project file: %s" % (label, r))
        if label.startswith("k:"):
            os.rmdir(w.path("plugins", "cache-tax"))
    return bad


def case_repos(w):
    """#484, #495: a `project.repos` entry apex cannot use is a FAIL that names the plugin and plasma's own fix, never `.github/tags.json`.
    f: plugin cache-tax listed in repos and not installed (no ~/.plasma/plugins/cache-tax): `plasma plugin add cache-tax`.
    h: it is installed, but linked outside the workspace (path climbs out): says so, and that the link is the cause.
    Red on 71f82ab3's code: "f: want a FAIL naming `plasma plugin add cache-tax` ...: FAIL framework tags ... fix: edit and commit .../.github/tags.json on master"."""
    bad = []
    p = make(w)
    cfg = os.path.join(p, ".claude", "apex.json")
    doc = tn.read_json(cfg)
    set_repos(w, p, {"cache-tax": {"path": "plugins/cache-tax"}}, ["cache-tax"])
    looked[0] += 1
    r, _ = row(w, "demo")
    if not r or not r.startswith("FAIL") or "plasma plugin add cache-tax" not in r or "not installed" not in r or "tags.json" in r:
        bad.append("f: repos names a plugin that is not installed: want a FAIL naming `plasma plugin add cache-tax`, not the catalogue file: %s" % r)
    os.makedirs(w.path("plugins", "cache-tax"))  # installed, in the machine's folder
    set_repos(w, p, {"cache-tax": {"path": "../elsewhere/cache-tax"}}, ["cache-tax"])
    looked[0] += 1
    r, _ = row(w, "demo")
    if not r or not r.startswith("FAIL") or "outside the workspace" not in r or "plasma plugin add cache-tax" not in r or "tags.json" in r:
        bad.append("h: repos points at a plugin linked outside the workspace: want a FAIL saying so, not the catalogue file: %s" % r)
    return bad


def case_d(w):
    bad = []
    looked[0] += 1
    r, _ = row(w)
    if not r or not r.startswith("SKIP") or "NOT RUN, NOT ARMED" not in r or "no catalogue was looked at" not in r:
        bad.append("d: no framework project: want SKIP, NOT RUN, NOT ARMED, nothing looked at: %s" % r)
    code, out = w.plasma("project", "add", "plain", "--template", "generic", "--no-guard", "--no-guard-reason", "toy world", "--apply")
    looked[0] += 1
    r, _ = row(w, "plain")
    if code != 0 or not r or not r.startswith("SKIP") or "plain lists no plugin with a tag catalogue" not in r:
        bad.append("d: a project with the framework off: want a SKIP naming it (new exit %d): %s" % (code, r))
    return bad


def case_e(w):
    make(w)
    looked[0] += 1
    r, _ = row(w, "demo")
    if not r or not r.startswith("SKIP") or "NOT RUN, NOT ARMED" not in r or "looked at 0 of 1" not in r or "demo (NOT RUN" not in r:
        return ["e: apex missing: want SKIP, NOT RUN, NOT ARMED, demo not looked at: %s" % r]
    return []


def case_unit():
    """The process apex runs in: NoDefaultCurrentDirectoryInExePath=1 in its environment (a git.exe planted in a project's root is not run
    from there on Windows), and the reason shown is apex's own `apex tags:` line, not the usage tail under it."""
    sys.path.insert(0, sandbox.PLASMA)
    from plasma import plugins
    bad, seen = [], {}
    top = sandbox.mkdtemp("tgu-")
    root = os.path.join(top, "root")
    plug = os.path.join(root, "plugins", "unitfw")
    os.makedirs(os.path.join(plug, "bin"))
    open(os.path.join(plug, "bin", "apex"), "w").close()
    with open(os.path.join(plug, "plasma-plugin.json"), "w") as fh:
        fh.write('{"catalogue": ["bin/apex", "tags", "list", "--json"]}')
    saved_machine = plugins.lib.MACHINE
    plugins.lib.MACHINE = root  # the plugins are the machine folder's

    def fake(argv, **kw):
        seen.update(kw)
        return subprocess.CompletedProcess(argv, 2, "", "apex tags: no project.default_branch configured: say which ref\nusage: apex tags list [--base REF]\n")
    real, real_root = plugins.subprocess.run, saved_machine
    plugins.subprocess.run = fake
    try:
        res = plugins._catalogue("unitfw", top)
    finally:
        plugins.subprocess.run = real
        plugins.lib.MACHINE = real_root
        sys.path.remove(sandbox.PLASMA)
    looked[0] += 1
    if (seen.get("env") or {}).get("NoDefaultCurrentDirectoryInExePath") != "1":
        bad.append("unit: apex runs without NoDefaultCurrentDirectoryInExePath=1 in its environment")
    if "default_branch" not in str(res) or "usage:" in str(res):
        bad.append("unit: the reason is not apex's `apex tags:` line: %s" % (res,))
    return bad


def case_settings_fix():
    """A refusal of the project's settings, in the real apex's words, names the file that sets the field: the project file, or the shared file
    when that one does. A refusal of the catalogue names neither. Red before: "AttributeError: module 'plasma.plugins' has no attribute '_settings_fix'"."""
    sys.path.insert(0, sandbox.PLASMA)
    from plasma import plugins
    sys.path.remove(sandbox.PLASMA)
    bad, top = [], sandbox.mkdtemp("tgf-")
    tn.write_json(os.path.join(top, "team.json"), {"checks": ["x"]})
    said = "apex tags: %s: %%s; run `plasma sync --apply --all`" % os.path.join(top, ".claude", "apex.json")
    own = os.path.join("config", "projects", "demo.claude.json")
    for label, why, want in (("a field of the project file", said % "project.protected_paths is 5, not a list", own),
                             ("a field of the shared file", said % "project.checks is 5, not a list", "team.json"),
                             ("a field outside `project`", said % "models is 5, not a table", own),
                             ("the catalogue", "apex tags: master:.github/tags.json: area:gate.paths: '**/.claude/apex.json' twice", None)):
        looked[0] += 1
        got = plugins._settings_fix(why, "demo", {"project_path": top, "shared": "team.json"})
        if (want is None) != (got is None) or (want and want not in got):
            bad.append("settings: %s: want %s, got %s" % (label, want, got))
    return bad


def case_exit_1():
    """The rule of make() on outputs written here: each refusal is the case the handoff sentence alone used to let through.
    Red on 410d3a76 (the rule was `1 with the handoff sentence`): the first three cases below were all tolerated, "FAIL exit 1: ... want a
    refusal, got None"."""
    hand = "the `instruction files` row of `plasma doctor demo` is a SKIP until the project has one\n"
    setup = "  apex setup      python exited 2: disk on fire\n"
    beyond = "! plasma project add: demo is registered, but plasma doctor demo fails: "
    bad = []
    for label, real, out, want in (
            ("real, doctor fails on `project` too", True, hand + setup + beyond + "FAIL  project   unreadable\n", True),
            ("real, a failed row that is not the setup", True, hand + "  sync           plasma sync --apply demo exited 1\n", True),
            ("toy, `generated` and another row fail", False, hand + beyond + "FAIL  generated   x | FAIL  project   y\n", True),
            ("real, a setup command that fails (control)", True, hand + setup, False),
            ("toy, `generated` alone (control)", False, hand + beyond + "FAIL  generated   the dry-run exits 1\n", False)):
        looked[0] += 1
        got = exit_1_cause(real, out)
        if bool(got) != want:
            bad.append("exit 1: %s: want a %s, got %s" % (label, "refusal" if want else "pass", got))
    return bad


def case_doctor_fails():
    """PR 489 review, point 3: plasma project add no longer filters the `instruction files` row out of the doctor's FAILs (that row is a SKIP for a
    fresh project now, so a FAIL there is a real one, e.g. an unreadable file). Red on 48e8d62c: "doctor_fails: an `instruction files` FAIL
    is hidden: [...]"."""
    sys.path.insert(0, sandbox.PLASMA)
    from plasma import new
    sys.path.remove(sandbox.PLASMA)
    looked[0] += 1
    out = "PASS  project   ok\nFAIL  " + "instruction files".ljust(22) + " read 0 instruction files in 1 project(s) (1 exist but none could be read)\nFAIL  " + "generated".ljust(22) + " x\n"
    got = new.doctor_fails(out)
    bad = []
    if len(got) != 2 or "instruction files" not in got[0]:
        bad.append("doctor_fails: an `instruction files` FAIL is hidden: %s" % got)
    return bad


def run_case(tag, fn, **kw):
    w = world(tag, **kw)
    try:
        return w.anchors_missing or fn(w)
    finally:
        w.close()


def main():
    failures = ["real: " + f for f in case_unit() + case_settings_fix() + case_exit_1() + case_doctor_fails()]
    for tag, fn, kw in (("tgabc", case_abc, {}), ("tgd", case_d, {}), ("tgr", case_repos, {}), ("tgs", case_repos_review, {}), ("tge", case_e, {"real": False})):
        failures += ["real: " + f for f in run_case(tag, fn, **kw)]
    if looked[0] < 20:
        failures.append("looked at %d cases, want at least 20" % looked[0])
    for f in failures:
        print("FAIL " + f)
    print("%d case(s), %d failure(s)" % (looked[0], len(failures)))
    sandbox.cleanup(bool(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
