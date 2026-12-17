#!/usr/bin/env python3
"""12.5 T2: the `framework tags` row of `forge doctor` (forge/plugins.py tags_row, wired into both row tables of forge/cli.py).
For each framework project it asks the project's fwx (`fwx tags list --json`, forge never imports fwx) which catalogue is in force and says
how many tags and globs it looked at and how many protected_paths globs fwx still counts as area:protected. Runs in a toy world of
tests/test_new.py (World), once with the real plugins/fwx as the framework plugin (so the answer is the real fwx's) and once with World's
toy plugin, which has no bin/fwx.

Cases (a project made by `forge project add --plugin fwx --apply`, then committed on branch master):
  a  no catalogue committed: PASS naming fwx's default catalogue, the counts and the protected_paths globs.
  b  its own `.github/tags.json` committed (a copy of fwx's default catalogue): PASS naming it as the project's own.
  c  a catalogue with floor `huge`: FAIL naming the field, the value and the file to edit; `forge doctor` (no name) FAILs too, exit 1.
  d  no framework project, or the project's framework off: SKIP, NOT RUN, NOT ARMED, saying nothing was looked at.
  e  fwx missing from the plugin: SKIP, NOT RUN, NOT ARMED (neither a PASS nor a FAIL), the project named as not looked at.
Seen failing first, on the code before the row existed:
  FAIL real: a: want a PASS naming fwx's default catalogue ...: no `framework tags` row in forge doctor demo
  FAIL real: c: want a FAIL ...: no `framework tags` row in forge doctor demo (a planted catalogue with floor huge does not FAIL)
Controls (one line of forge/plugins.py tags_row changed in the world), seen when written, not run since the purge of inline mutants: the
FAIL branch taken out is caught by c; a row that PASSes with nothing looked at is caught by e."""
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402
import test_new as tn  # noqa: E402

REAL_FWX = os.path.join(sandbox.FORGE, "plugins", "fwx")
looked = [0]


def world(tag, real=True, mutate=()):
    """A toy world whose framework plugin, the one with a `catalogue` command, is the real plugins/fwx or (not real) a toy one without bin/fwx."""
    w = tn.World(tag, mutate=mutate)
    if real:
        shutil.copytree(REAL_FWX, w.path("plugins", "fwx"), ignore=shutil.ignore_patterns("__pycache__", "tests"))  # the installed plugin, in ~/.forge
        w.fw = "fwx"
    else:
        tn.write(os.path.join(w.plugin, "forge-plugin.json"), '{"harness": ["claude"], "catalogue": ["bin/fwx", "tags", "list", "--json"]}\n')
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


def make(w):
    """forge project add demo --team --plugin <the framework plugin> --apply (a team project: a plugin Claude Code loads turns on through plugins_keep only there) (exit 0, or the 1 it gives while the project has no CLAUDE.md yet: the
    setup prints its interview and the `instruction files` row fails until the owner's block is pasted; any other exit raises), then the
    project's first commit on `master`, the default branch fwx.json names (fwx reads the catalogue of a commit)."""
    code, out = w.forge("project", "add", "demo", "--template", "generic", "--team", "--plugin", w.fw, "--no-guard", "--no-guard-reason", "toy world", "--apply")
    p = w.project("demo")
    if code not in (0, 1) or (code == 1 and "`instruction files` row of `forge doctor demo` fails" not in out):
        raise AssertionError("forge project add demo --plugin %s --apply: exit %d, and not the one tolerated (1 with the interview for the project's "
                             "CLAUDE.md, whose `instruction files` row fails until it is written): %s" % (w.fw, code, tn.tail(out, 5)))
    if not os.path.isfile(w.path("config", "projects", "demo.claude.json")):
        raise AssertionError("forge project add demo --plugin %s --apply: exit %d: %s" % (w.fw, code, tn.tail(out, 5)))
    os.makedirs(os.path.join(p, ".github"), exist_ok=True)  # the project's own copy of fwx's default catalogue (nothing in forge writes it now)
    shutil.copy(os.path.join(REAL_FWX, "data", "tags.default.json"), os.path.join(p, ".github", "tags.json"))
    git(p, "checkout", "-q", "-B", "master")
    git(p, "add", "-A")
    git(p, "commit", "-q", "-m", "first")
    return p


def row(w, *args):
    """(the one `framework tags` row of forge doctor, or None; the exit code)."""
    code, out = w.forge("doctor", *args)
    rows = [l for l in out.splitlines() if "framework tags" in l and l.startswith(("PASS", "FAIL", "SKIP", "WARN"))]
    return (rows[0] if len(rows) == 1 else None), code


def case_abc(w):
    bad = []
    p = make(w)
    own = os.path.join(p, ".github", "tags.json")
    git(p, "rm", "-q", ".github/tags.json")
    git(p, "commit", "-q", "-m", "no catalogue")
    default = tn.read_json(os.path.join(REAL_FWX, "data", "tags.default.json"))
    looked[0] += 1
    r, _ = row(w, "demo")
    if not r or not r.startswith("PASS") or "fwx's default catalogue" not in r or "looked at 1 project(s)" not in r \
            or "%d tag(s)" % len(default["tags"]) not in r or "protected_paths glob(s) in forge's project file" not in r:
        bad.append("a: want a PASS naming fwx's default catalogue, its tag count and the protected_paths globs: %s"
                   % (r or "no `framework tags` row in forge doctor demo"))
    git(p, "checkout", "-q", "HEAD~1", "--", ".github/tags.json")
    git(p, "commit", "-q", "-m", "own catalogue")
    looked[0] += 1
    r, _ = row(w, "demo")
    if not r or not r.startswith("PASS") or "its own catalogue (master:.github/tags.json)" not in r:
        bad.append("b: want a PASS naming the project's own catalogue: %s" % (r or "no `framework tags` row in forge doctor demo"))
    doc = tn.read_json(own)
    doc["tags"]["area:docs"]["floor"] = "huge"
    tn.write_json(own, doc)
    git(p, "commit", "-q", "-am", "broken floor")
    looked[0] += 1
    r, _ = row(w, "demo")
    if not r or not r.startswith("FAIL") or "area:docs.floor" not in r or "huge" not in r or ".github" not in r or "edit and commit" not in r or " on master" not in r:
        bad.append("c: want a FAIL naming the field, the value and the file to edit: %s"
                   % (r or "no `framework tags` row in forge doctor demo (a planted catalogue with floor huge does not FAIL)"))
    # g: bytes that are no UTF-8 crash fwx: any exit that is not a named not-run cause is a FAIL, never a SKIP (rule 4)
    with open(own, "wb") as fh:
        fh.write(b"\xff")
    git(p, "commit", "-q", "-am", "binary catalogue")
    looked[0] += 1
    r, _ = row(w, "demo")
    if not r or not r.startswith("FAIL") or "demo" not in r:
        bad.append("g: a catalogue fwx crashes on: want a FAIL naming demo and fwx's reason: %s" % r)
    tn.write_json(own, doc)
    git(p, "commit", "-q", "-am", "broken floor again")
    looked[0] += 1
    r, code = row(w)
    if not r or not r.startswith("FAIL") or code != 1:
        bad.append("c: forge doctor (no name): want the FAIL row and exit 1, got %s, exit %d" % (r, code))
    return bad


def case_d(w):
    bad = []
    looked[0] += 1
    r, _ = row(w)
    if not r or not r.startswith("SKIP") or "NOT RUN, NOT ARMED" not in r or "no catalogue was looked at" not in r:
        bad.append("d: no framework project: want SKIP, NOT RUN, NOT ARMED, nothing looked at: %s" % r)
    code, out = w.forge("project", "add", "plain", "--template", "generic", "--no-guard", "--no-guard-reason", "toy world", "--apply")
    looked[0] += 1
    r, _ = row(w, "plain")
    if code != 0 or not r or not r.startswith("SKIP") or "plain has framework off" not in r:
        bad.append("d: a project with the framework off: want a SKIP naming it (new exit %d): %s" % (code, r))
    return bad


def case_e(w):
    make(w)
    looked[0] += 1
    r, _ = row(w, "demo")
    if not r or not r.startswith("SKIP") or "NOT RUN, NOT ARMED" not in r or "looked at 0 of 1" not in r or "demo (NOT RUN" not in r:
        return ["e: fwx missing: want SKIP, NOT RUN, NOT ARMED, demo not looked at: %s" % r]
    return []


def case_unit():
    """The process fwx runs in: NoDefaultCurrentDirectoryInExePath=1 in its environment (a git.exe planted in a project's root is not run
    from there on Windows), and the reason shown is fwx's own `fwx tags:` line, not the usage tail under it."""
    sys.path.insert(0, sandbox.FORGE)
    from forge import plugins
    bad, seen = [], {}
    top = sandbox.mkdtemp("tgu-")
    root = os.path.join(top, "root")
    plug = os.path.join(root, "plugins", "unitfw")
    os.makedirs(os.path.join(plug, "bin"))
    open(os.path.join(plug, "bin", "fwx"), "w").close()
    with open(os.path.join(plug, "forge-plugin.json"), "w") as fh:
        fh.write('{"catalogue": ["bin/fwx", "tags", "list", "--json"]}')
    saved_machine = plugins.lib.MACHINE
    plugins.lib.MACHINE = root  # the plugins are the machine folder's

    def fake(argv, **kw):
        seen.update(kw)
        return subprocess.CompletedProcess(argv, 2, "", "fwx tags: no project.default_branch configured: say which ref\nusage: fwx tags list [--base REF]\n")
    real, real_root = plugins.subprocess.run, saved_machine
    plugins.subprocess.run = fake
    try:
        res = plugins._catalogue("unitfw", top)
    finally:
        plugins.subprocess.run = real
        plugins.lib.MACHINE = real_root
        sys.path.remove(sandbox.FORGE)
    looked[0] += 1
    if (seen.get("env") or {}).get("NoDefaultCurrentDirectoryInExePath") != "1":
        bad.append("unit: fwx runs without NoDefaultCurrentDirectoryInExePath=1 in its environment")
    if "default_branch" not in str(res) or "usage:" in str(res):
        bad.append("unit: the reason is not fwx's `fwx tags:` line: %s" % (res,))
    return bad


def run_case(tag, fn, **kw):
    w = world(tag, **kw)
    try:
        return w.anchors_missing or fn(w)
    finally:
        w.close()


def main():
    failures = ["real: " + f for f in case_unit()]
    for tag, fn, kw in (("tgabc", case_abc, {}), ("tgd", case_d, {}), ("tge", case_e, {"real": False})):
        failures += ["real: " + f for f in run_case(tag, fn, **kw)]
    if looked[0] < 8:
        failures.append("looked at %d cases, want at least 8" % looked[0])
    for f in failures:
        print("FAIL " + f)
    print("%d case(s), %d failure(s)" % (looked[0], len(failures)))
    sandbox.cleanup(bool(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
