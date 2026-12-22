#!/usr/bin/env python3
"""`plasma config NAME --on option:framework` and `--off option:framework` are gone (14.1/T6): apex is a plugin, switched on by listing
`plugins: ["apex"]` in the project file, so the old option is refused with the line that says so, and nothing is written.

The world is a toy (tests/sandbox.py): an engine copy, a toy HOME, plasma.json from examples/ and the projects `demo` and `fixed`. Every
command runs the copy's bin/plasma with no terminal.

Cases:
  a  `--on option:framework` (dry-run and --apply) exits 2 naming `"plugins": ["apex"]` and changes no file; so does `--off`.
  b  `--names` does not list option:framework, and the options that remain (ui) still switch on: the refusal is of this one only.
  c  a misspelling (option:framwork) is the generic refusal naming the options there are.

Seen failing first, written before plasma/configure.py refused the option by name (the option was still served): "FAIL a: --on option:framework
exits 2 -- exit 0" and "FAIL a: --on option:framework names plugins: apex -- ...". The refusal taken out of plasma/configure.py (option() falling to
`need`) is caught by a and by b ("--names ... option:framework", with the option back in OPTIONS).
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

failures = []
n_checks = [0]


def check(label, ok, detail=""):
    n_checks[0] += 1
    if not ok:
        failures.append("%s -- %s" % (label, detail))
        print("FAIL %s -- %s" % (label, detail))


def read_json(p):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def write_json(p, doc):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, indent=2)
        fh.write("\n")


PROJECTS = {"demo": {}, "fixed": {"plugins": ["apex"], "plugins_keep": ["only@mk"]}}


_BASE = None


def _base():
    global _BASE
    if _BASE is None:
        base = sandbox.mkdtemp("conf-fw-base-")
        eng, empty = os.path.join(base, "plasma"), os.path.join(base, "empty-repo")
        sandbox.copy_engine(eng)
        sandbox.git(eng, "init", "-q")
        sandbox.git(eng, "add", "-A")
        sandbox.git(eng, "commit", "-q", "-m", "engine")
        os.makedirs(empty)
        sandbox.git(empty, "init", "-q")
        _BASE = base
    return _BASE


class World:
    def __init__(self, mutate=()):
        base = _base()
        self.top = sandbox.mkdtemp("conf-fw-")
        self.root, self.home = os.path.join(self.top, "plasma"), os.path.join(self.top, "home")
        self.tmp, self.logs = os.path.join(self.top, "tmp"), os.path.join(self.top, "log")
        for d in (self.home, os.path.join(self.home, ".claude"), self.tmp, self.logs):
            os.makedirs(d)
        shutil.copytree(os.path.join(base, "plasma"), self.root)
        for rel, old, new in mutate:
            p = os.path.join(self.root, rel)
            with open(p, encoding="utf-8") as fh:
                text = fh.read()
            assert text.count(old) == 1, "the control's anchor is not in %s: %r" % (rel, old)
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(text.replace(old, new))
        self.stack, self.machine = sandbox.stack_of(self.home), os.path.join(self.home, ".plasma")  # the toy <stack> and ~/.plasma
        cfg = os.path.join(self.stack, "config")
        os.makedirs(os.path.join(cfg, "projects"))
        doc = read_json(os.path.join(self.root, "examples", "plasma.json"))
        doc.pop("projects_dir", None)
        doc["integrations"] = {}
        doc["skill_keep"]["common_plugins"] = ["common@mk"]
        doc["skill_keep"]["common_skills"] = ["toy-common"]  # case b: a project that gets plugins_keep also keeps these (DTC-155)
        sandbox.make_skill(os.path.join(self.home, ".claude", "skills"), "toy-common")
        write_json(os.path.join(cfg, "plasma.json"), doc)
        write_json(os.path.join(self.home, ".claude", "settings.json"), {"enabledPlugins": {"mine@mk": True, "off@mk": False}})
        for name in ("mcp-registry.json", "gateway.json"):
            with open(os.path.join(self.root, "examples", name), encoding="utf-8") as fh, open(os.path.join(cfg, name), "w", encoding="utf-8") as out:
                out.write(fh.read())
        os.makedirs(os.path.join(self.machine, "credentials"), mode=0o700)
        write_json(os.path.join(self.machine, "credentials", "secrets.json"), {})
        with open(os.path.join(self.root, "examples", "AGENT-SYSTEM.md"), encoding="utf-8") as fh, \
                open(os.path.join(cfg, "AGENT-SYSTEM.md"), "w", encoding="utf-8") as out:
            out.write(fh.read())
        empty = os.path.join(base, "empty-repo")
        for name, body in PROJECTS.items():
            write_json(os.path.join(cfg, "projects", name + ".claude.json"), dict(body, project=name, project_path=self.pp(name)))
            shutil.copytree(empty, self.pp(name))
        bin_dir = sandbox.stub_claude(os.path.join(self.top, "bin"), os.path.join(self.logs, "claude.log"))
        self.env = sandbox.bare_env(self.home, self.tmp, bin_dir, PLASMA_WRITE_LOG=os.path.join(self.logs, "writes.log"),
                                    GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
                                    GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")

    def pp(self, name):
        return os.path.join(self.top, "projects", name)

    def pfile(self, name):
        return os.path.join(self.stack, "config", "projects", name + ".claude.json")

    def proj(self, name):
        return read_json(self.pfile(name))

    def plasma(self, *args):
        r = subprocess.run([sys.executable, os.path.join(self.root, "bin", "plasma")] + list(args), cwd=self.root, env=self.env,
                           capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL)
        return r.returncode, r.stdout.replace(self.top, "@W@"), r.stderr.replace(self.top, "@W@")

    def fingerprint(self):
        h = hashlib.sha256()
        for base in (os.path.join(self.stack, "config"), self.pp("demo"), self.pp("fixed")):
            for d, dirs, files in os.walk(base):
                dirs[:] = sorted(x for x in dirs if x != ".git")
                for f in sorted(files):
                    p = os.path.join(d, f)
                    h.update(p.encode())
                    if os.path.isfile(p):
                        with open(p, "rb") as fh:
                            h.update(fh.read())
        return h.hexdigest()


def case_a(w):
    before = w.fingerprint()
    for args in (("demo", "--on", "option:framework"), ("demo", "--on", "option:framework", "--apply"), ("fixed", "--off", "option:framework", "--apply")):
        code, out, err = w.plasma("config", *args)
        check("a: plasma config %s exits 2" % " ".join(args), code == 2, "exit %d, stdout %r, stderr %r" % (code, out.strip()[-200:], err.strip()[:300]))
        check("a: plasma config %s names plugins: apex" % " ".join(args), '"plugins": ["apex"]' in err, err.strip()[:300])
    check("a: no file changed", w.fingerprint() == before, "files changed")


def case_b(w):
    code, out, err = w.plasma("config", "--names")
    check("b: --names exits 0 and does not list option:framework", code == 0 and "option:framework" not in out, out)
    code, out, err = w.plasma("config", "demo", "--on", "option:ui")
    check("b: control, the options that remain still switch on (option:ui dry-run exits 0)", code == 0 and "option:ui" in out, "exit %d %s" % (code, err.strip()[:300]))


def case_c(w):
    code, out, err = w.plasma("config", "demo", "--on", "option:framwork")
    check("c: a misspelling is exit 2 naming an option there is", code == 2 and "no option" in err and "command_guard" in err, "exit %d, %s" % (code, err.strip()[:300]))


def attempt(fn, *args):
    try:
        fn(*args)
    except Exception as e:  # noqa: BLE001
        check("%s ran to its end" % fn.__name__, False, "%s: %s" % (type(e).__name__, e))


def main():
    w = World()
    # Read-only cases first, then disjoint project mutations (fixed, nokeep, demo+kept); case_g gets a fresh demo.
    for fn in (case_a, case_b, case_c):
        attempt(fn, w)
    sandbox.cleanup()
    if failures:
        print("%d FAIL" % len(failures))
        return 1
    print("test_config_framework: ok (%d checks)" % n_checks[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
