#!/usr/bin/env python3
"""Step 6 of .apex/durable/toolchain-design.md: `plasma update [NAME... | --all] [--apply]` (plasma/update.py) moves the
`track: latest` entries of config/toolchain.json, then installs, relinks and relocks.

The world is a toy under /tmp and nothing of this machine is reachable (DTC-57: `plasma toolchain --fix` in a toy world
once replaced the owner's real mise file through XDG_CONFIG_HOME): HOME, every XDG_* and MISE_* directory and
MISE_PYTHON_DEFAULT_PACKAGES_FILE point inside it, PATH holds only the toy `bin/` (a fake `mise`, `git` and `python3`,
each logging its argv and exiting 99 on one it does not expect), PyPI and the archives are a dict behind `update.fetch`,
and urllib's urlopen raises, so a build that reached the network fails. `world()` refuses to start when a path
plasma would write is outside the toy. `plasma skills` is a recorder (its real steps are scripts run from the checkout).

Written first and run against a plasma/update.py that did not exist: "plasma: error: argument command: invalid choice:
'update'" (every case). Each behaviour below was then broken once in the finished code and seen failing (14 mutations,
each put back):
  release-age guard dropped        "every mise latest ran with MISE_MINIMUM_RELEASE_AGE=0 from HOME = {('age=None', ...)}, want {('age=0', ...)}"
  not asked from HOME              the same case: "cwd=<the checkout>, want cwd=<the toy home>"
  frozen not skipped               "a frozen tool is skipped with its why = (False, True), want (True, False)"
  wheel check always true          "a pip library whose latest has no wheel for python 3.15 is held ... = (False, True), want (True, True)"
  python minor ignores new python  "python moving to 3.16: a cp316 wheel is enough ... = (['pip:native', 'skipped,', ...], False), want (['pip:native', '1.0.0', '->', '2.0.0'], True)"
  skills step always               "apply of a tool only: (exit, skills runs, lock written)" and the ordering case
  no stop at the first failure     "a failing toolchain --fix: exit 1 = 0, want 1"
  --apply with no scope allowed    "--apply with no NAME and no --all: (exit, manifest unchanged, nothing asked) = (0, False, ['mise latest ..."
  may_write ignored                "--apply where may_write refuses: (exit, manifest unchanged, nothing asked) = (1, False, ['mise latest python ..."
  pip verdict ignored              "a pip install that exits 0 and changes nothing is a failure, not a pass = (0, False, True), want (1, True, False)"
  archive path check removed       "a skill that moved upstream: held ... = (0, False, 'bbbb...', False), want (0, True, 'aaaa...', True)"
  checksum not written             "apply: the manifest is the old one with exactly those versions and that checksum, in the same format = ..."
  same commit downloads anyway     "archive at its newest commit: up to date, nothing downloaded = (1, False, ['https://github.com/o/toy-skills/archive/aaaa...tar.gz']), want (0, True, [])"
  downgrade allowed (never-downgrade fix)  "--apply leaves the held pins as they were and moves the others = (0, '1.9.9', '3.0.0-rc.1', '4.9.0', '26.1.0'), want (0, '2.0.0', '3.0.0', '5.0.0', '26.1.0')"
                                   and "a tool pinned newer than latest: held with both versions, not an update = (0, False, True), want (0, True, False)"
  The review fixes (G1, G2, G5) were written first and run against the code before them (22 FAIL), then each broken once more (6 mutations):
  G1 pip step in the old python    "python 3.15 -> 3.16: exit 0 = (1, '... No matching distribution found for PyYAML==6.0.1 native==2.0.0 ...stopped at `pip install ...", and
                                   "python 3.16: the installs ran in the new python = ['python3.15.2 -m pip install ...'], want ['python3.16.0 -m pip install ...']"
  G1 no check when python alone moves  "a patch bump of python alone, the new python lacks the pinned libraries: (exit, stopped at a pip step, lock not run) = (0, False, True), want (1, True, False)"
  G1 missing python dir ignored    "the new python's directory not found: exit 1 naming mise where, lock not run = (0, False, True), want (1, True, False)"
  G2 requires_python ignored       "requires_python '>=3.9,<3.15' on python 3.15.3: (held with the spec named, moved) = (False, True), want (True, False)"
  G5 any string is a version       "a bad mise latest: exit 1, a `!` line, the rest answered = (0, False, True), want (1, True, True)"
  G5 latest accepted               "mise latest printing 'latest': (exit, a `!` line, manifest untouched) = (0, False, True), want (1, True, True)"; before the fix a PyPI version of
                                   null or 3 raised "TypeError: expected string or bytes-like object" out of show()
"""
import contextlib
import functools
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from plasma import cli, lib, plugins, sysutil, toolchain, update  # noqa: E402
import sandbox  # noqa: E402
if sys.platform == "win32":  # it passes on macOS, so it runs there
    sandbox.not_run("the suite drives a fake mise, git and python3 as scripts on PATH, which Windows does not start")

failures = []
OLD, NEW = "a" * 40, "b" * 40
TOY_URL = "https://github.com/o/toy-skills/archive/{{ version }}.tar.gz"
OLD_SUM = "sha256:" + "0" * 64

MISE = """#!%(py)s
import json, os, sys
a = sys.argv[1:]
open(os.environ["FAKE_LOG"], "a").write("mise %%s | age=%%s | cwd=%%s\\n" %% (" ".join(a), os.environ.get("MISE_MINIMUM_RELEASE_AGE"), os.getcwd()))
state = os.environ["FAKE_MISE_STATE"]
if a[:1] == ["latest"] and len(a) == 2:
    got = json.loads(os.environ["FAKE_LATEST"]).get(a[1])
    if got is None:
        sys.stderr.write("mise ERROR no latest for %%s\\n" %% a[1])
        sys.exit(1)
    print(got)
    sys.exit(0)
if a[:1] == ["where"] and len(a) == 2:
    where = json.loads(os.environ.get("FAKE_WHERE", "{}")).get(a[1]) or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    print(where)
    sys.exit(0)
if a == ["ls", "--json"]:
    out = {}
    for h in json.load(open(state)):
        out.setdefault(h["name"], []).append({"version": h["version"], "installed": True, "active": False})
    print(json.dumps(out))
    sys.exit(0)
if a[:1] == ["install"] and len(a) > 1 and all("@" in x for x in a[1:]):
    open(os.environ["FAKE_LOG"], "a").write("mise-env GITHUB_TOKEN=%%s\\n" %% os.environ.get("GITHUB_TOKEN"))
    if os.environ.get("FAKE_MISE_INSTALL_FAIL"):
        sys.stderr.write("mise ERROR Failed to install tools: %%s\\n" %% " ".join(a[1:]))
        sys.exit(1)
    have = json.load(open(state))
    for spec in a[1:]:
        name, ver = spec.rsplit("@", 1)
        have.append({"name": name, "version": ver})
    json.dump(have, open(state, "w"))
    sys.exit(0)
sys.stderr.write("fake mise: unexpected argv %%r\\n" %% (a,))
sys.exit(99)
"""
GIT = """#!%(py)s
import json, os, sys
a = sys.argv[1:]
if a[:1] == ["ls-remote"]:  # before the call's own line, which stays the last of the log
    open(os.environ["FAKE_LOG"], "a").write("ls-remote-env GIT_DIR=%%s\\n" %% os.environ.get("GIT_DIR"))
open(os.environ["FAKE_LOG"], "a").write("git " + " ".join(a) + "\\n")
if len(a) == 3 and a[0] == "ls-remote" and a[2] == "HEAD":
    sha = json.loads(os.environ["FAKE_LS"]).get(a[1])
    if sha:
        print(sha + "\\tHEAD")
        sys.exit(0)
    sys.stderr.write("fatal: repository not found\\n")
    sys.exit(128)
# Only what the code under test runs in a repository of this world goes to the real git (-C <folder of the world> rev-parse | pull | log):
# a clone, a fetch or any other argv would leave the toy, so it is the fake's 99.
if os.environ.get("FAKE_REAL_GIT") and len(a) > 2 and a[0] == "-C" and a[2] in ("rev-parse", "pull", "log") and \\
        os.path.realpath(a[1]).startswith(os.path.realpath(os.environ["FAKE_WORLD"]) + os.sep):
    os.execv(os.environ["FAKE_REAL_GIT"], [os.environ["FAKE_REAL_GIT"]] + a)
sys.stderr.write("fake git: unexpected argv %%r\\n" %% (a,))
sys.exit(99)
"""
PY = """#!%(py)s
import json, os, sys
a = sys.argv[1:]
open(os.environ["FAKE_LOG"], "a").write("python3 " + " ".join(a) + "\\n")
state = os.environ["FAKE_PIP_STATE"]
if a == ["-m", "pip", "list", "--format=json", "--disable-pip-version-check"]:
    sys.stdout.write(open(state).read())
    sys.exit(0)
if a[:3] == ["-m", "pip", "install"] and "--upgrade" not in a and "-U" not in a:
    if not os.environ.get("FAKE_NOOP"):
        have = json.load(open(state))
        for spec in (x for x in a[3:] if not x.startswith("-")):
            name, ver = spec.split("==")
            have = [h for h in have if h["name"].lower() != name.lower()] + [{"name": name, "version": ver}]
        json.dump(have, open(state, "w"))
    sys.exit(0)
sys.stderr.write("fake python3: unexpected argv %%r\\n" %% (a,))
sys.exit(99)
"""


VPY = """#!%(py)s
import json, os, sys
a = sys.argv[1:]
open(os.environ["FAKE_LOG"], "a").write("python%(ver)s " + " ".join(a) + "\\n")
state = %(state)r
if a[:3] == ["-m", "pip", "list"]:
    sys.stdout.write(open(state).read())
    sys.exit(0)
if a[:3] == ["-m", "pip", "install"] and "--upgrade" not in a:
    specs = [x for x in a[3:] if not x.startswith("-")]
    if any(x in %(reject)r for x in specs):
        sys.stderr.write("ERROR: No matching distribution found for %%s\\n" %% " ".join(specs))
        sys.exit(1)
    have = json.load(open(state))
    for spec in specs:
        name, ver = spec.split("==")
        have = [h for h in have if h["name"].lower() != name.lower()] + [{"name": name, "version": ver}]
    json.dump(have, open(state, "w"))
    sys.exit(0)
sys.exit(99)
"""


def want(label, got, expected):
    if got != expected:
        failures.append("%s = %r, want %r" % (label, got, expected))


def tool(name, version, **k):
    return dict({"name": name, "version": version, "why": "toy " + name}, **k)


def doc_base():
    return {
        "tools": [
            tool("node", "26.0.0"),
            tool("python", "3.15.2"),
            tool("npm:frozen-tool", "1.0.0", track="frozen", why="the build that ships a skill, so it moves with that skill and not with plasma update"),
            tool("npm:same-tool", "1.0.0"),
            tool("aqua:toy/browser", "0.1.0", when={"integration": "agy"}),
            tool("http:toy-skills", OLD, track="latest", options={"url": TOY_URL, "checksum": OLD_SUM}),
        ],
        "pip": [tool("PyYAML", "6.0.0"), tool("native", "1.0.0"), tool("requests", "2.0.0")],
        "skills": [{"name": "alpha", "source": "http:toy-skills", "path": "skills/eng/alpha", "repo": "https://github.com/o/toy-skills",
                    "license_file": "LICENSE", "why": "toy"}],
    }


OLD_PY = {"3.15.2": [("PyYAML", "6.0.0"), ("native", "1.0.0"), ("requests", "2.0.0")]}  # the old python of a bump and its libraries
LATEST = {"node": "26.1.0", "python": "3.15.3", "npm:same-tool": "1.0.0", "npm:frozen-tool": "9.9.9"}


def archive(sha, paths=("skills/eng/alpha/SKILL.md", "LICENSE")):
    return _archive(sha, tuple(paths))


@functools.lru_cache(maxsize=None)
def _archive(sha, paths):
    """Built once per (sha, paths): the gzip header carries the time, so two builds a second apart have different checksums."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for p in paths:
            data = ("content of %s at %s" % (p, sha)).encode()
            info = tarfile.TarInfo("toy-skills-%s/%s" % (sha, p))
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def pypi(version, *files):
    return json.dumps({"info": {"version": version}, "urls": [{"filename": f, "packagetype": "bdist_wheel" if f.endswith(".whl") else "sdist"}
                                                              for f in files]}).encode()


def pypi_req(version, req, *files):
    """PyPI's answer with `requires_python` on the release and on each file, as it carries it."""
    return json.dumps({"info": {"version": version, "requires_python": req},
                       "urls": [{"filename": f, "packagetype": "bdist_wheel", "requires_python": req} for f in files]}).encode()


def web(sha=NEW, paths=("skills/eng/alpha/SKILL.md", "LICENSE")):
    return {update.PYPI % "PyYAML": pypi("6.0.1", "PyYAML-6.0.1-py3-none-any.whl", "PyYAML-6.0.1.tar.gz"),
            update.PYPI % "native": pypi("2.0.0", "native-2.0.0-cp314-cp314-manylinux_2_28_%s.whl" % update.ARCH, "native-2.0.0.tar.gz"),
            update.PYPI % "requests": pypi("2.0.0", "requests-2.0.0-py3-none-any.whl"),
            TOY_URL.replace("{{ version }}", sha): archive(sha, paths)}


class World:
    n = 0

    def __init__(self, tmp, name, doc=None, with_mise=True):
        World.n += 1
        self.base = os.path.join(tmp, "%s-%d" % (name, World.n))
        b = self.base
        for d in ("home", "bin", "root/config", "xdg/config", "xdg/data", "xdg/state", "xdg/cache", "mise-config", "mise-data", "mise-cache", "mise-state"):
            os.makedirs(os.path.join(b, d), exist_ok=True)
        for n, body in (("mise", MISE), ("git", GIT), ("python3", PY)):
            if n == "mise" and not with_mise:
                continue
            with open(os.path.join(b, "bin", n), "w") as fh:
                fh.write(body % {"py": sys.executable})
            os.chmod(os.path.join(b, "bin", n), 0o755)
        self.home, self.root = os.path.join(b, "home"), os.path.join(b, "root")
        self.manifest = os.path.join(self.root, "config", "toolchain.json")
        self.log = os.path.join(b, "calls.log")
        self.mise_state, self.pip_state = os.path.join(b, "mise-state.json"), os.path.join(b, "pip-state.json")
        self.doc = doc if doc is not None else doc_base()
        self.write_manifest(self.doc)
        open(self.log, "w").close()
        json.dump([{"name": e["name"], "version": e["version"]} for e in self.doc["tools"] if "when" not in e], open(self.mise_state, "w"))
        json.dump([{"name": e["name"], "version": e["version"]} for e in self.doc["pip"]], open(self.pip_state, "w"))
        self.mise_file = os.path.join(b, "mise-config", "conf.d", "plasma.toml")
        self.pip_file = os.path.join(b, "default-python-packages")
        for p, text in ((self.mise_file, toolchain.render_mise([e for e in self.doc["tools"] if "when" not in e and not e.get("plugin")])),
                        (self.pip_file, toolchain.render_pips(self.doc["pip"]))):
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w") as fh:
                fh.write(text)
        os.makedirs(os.path.join(self.home, ".claude", "plugins"))
        with open(os.path.join(self.home, ".claude", "plugins", "installed_plugins.json"), "w") as fh:
            json.dump({"plugins": {"toy@market": [{"version": "1.2.3", "lastUpdated": "t1"}]}}, fh)
        with open(os.path.join(b, "plasma.json"), "w") as fh:
            json.dump({"integrations": {"agy": False}}, fh)
        self.lock_file = os.path.join(self.root, "config", "plasma.lock.json")
        self.env = {"HOME": self.home, "PATH": os.path.join(b, "bin"), "XDG_CONFIG_HOME": os.path.join(b, "xdg/config"),
                    "XDG_DATA_HOME": os.path.join(b, "xdg/data"), "XDG_STATE_HOME": os.path.join(b, "xdg/state"),
                    "XDG_CACHE_HOME": os.path.join(b, "xdg/cache"), "MISE_CONFIG_DIR": os.path.join(b, "mise-config"),
                    "MISE_DATA_DIR": os.path.join(b, "mise-data"), "MISE_CACHE_DIR": os.path.join(b, "mise-cache"),
                    "MISE_STATE_DIR": os.path.join(b, "mise-state"), "MISE_PYTHON_DEFAULT_PACKAGES_FILE": self.pip_file,
                    "PIP_REQUIRE_VIRTUALENV": "1", "FAKE_LOG": self.log, "FAKE_MISE_STATE": self.mise_state,
                    "FAKE_PIP_STATE": self.pip_state, "FAKE_LATEST": json.dumps(LATEST), "FAKE_LS": json.dumps({"https://github.com/o/toy-skills": NEW})}

    def install_pythons(self, held, reject=()):
        """Each of `held` ({version: [(pip name, version)]}) as installs/python/<version>/bin/python3 with its own packages.
        The first is the old python on PATH (the toy bin/python3 is removed: only a prefix that mise names is the new
        one); `reject` are the specs the 3.15 interpreters refuse (a wheel built for another minor). Returns {version: state}."""
        os.remove(os.path.join(self.base, "bin", "python3"))
        states = {}
        for i, (ver, pkgs) in enumerate(held.items()):
            d = os.path.join(self.base, "installs", "python", ver, "bin")
            os.makedirs(d)
            states[ver] = os.path.join(self.base, "pip-%s.json" % ver)
            json.dump([{"name": n, "version": v} for n, v in pkgs], open(states[ver], "w"))
            with open(os.path.join(d, "python3"), "w") as fh:
                fh.write(VPY % {"py": sys.executable, "ver": ver, "state": states[ver], "reject": [x for x in reject if ver.startswith("3.15")]})
            os.chmod(os.path.join(d, "python3"), 0o755)
            if i == 0:
                self.env["PATH"] = d + os.pathsep + os.path.join(self.base, "bin")
        self.env["FAKE_WHERE"] = json.dumps({"python@%s" % v: os.path.join(self.base, "installs", "python", v) for v in held})
        return states

    def write_manifest(self, doc):
        with open(self.manifest, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")

    def read(self, p):
        with open(p, encoding="utf-8") as fh:
            return fh.read()

    def calls(self):
        return self.read(self.log).splitlines()

    engine = None  # the folder lib.ROOT is while a run goes on, when the case holds the engine apart from the stack

    def run(self, *argv, may_write=(True, ""), web_pages=None, skills_exit=0, win32=False, **env):
        """(exit code, output, {"fetched": urls, "skills": [what a `plasma skills --apply` saw]}) of cli.main(argv) in this process, in this world."""
        e = dict(self.env, **env)
        saved = {k: os.environ.get(k) for k in e}
        keep = (lib.ROOT, lib.HOME, lib.STACK, lib.SETTINGS, lib.may_write, toolchain.MANIFEST, update.fetch, cli.cmd_skills, urllib.request.urlopen,
                lib.MACHINE, sysutil.LINUX, sysutil.WINDOWS, plugins._get, sysutil.which)
        pages = web() if web_pages is None else web_pages
        seen = {"fetched": [], "skills": [], "downloads": []}

        def fake_download(url, token):
            """plugins._get: a pin's archive, plasma's own download (no mise); FAKE_DOWNLOAD_FAIL makes GitHub answer 500."""
            seen["downloads"].append((url, token))
            if os.environ.get("FAKE_DOWNLOAD_FAIL"):
                raise urllib.error.HTTPError(url, 500, "Server Error", {}, None)
            return archive(url.rsplit("/", 1)[1].split(".")[0], ("plasma-plugin.json",))

        def host_which(*a, **k):
            """sysutil.which as this host has it: PATH and the stand-ins are the host's under win32 too (as in tests/test_launch.py)."""
            sysutil.WINDOWS = False
            try:
                return keep[-1](*a, **k)
            finally:
                sysutil.WINDOWS = win32

        def fake_fetch(url):
            seen["fetched"].append(url)
            if url not in pages:
                raise OSError("no network in tests: %s" % url)
            return pages[url]

        def fake_skills(a):
            seen["skills"].append({"apply": a.apply, "installed": any(" install " in " %s " % l for l in self.calls()), "locked": os.path.exists(self.lock_file)})
            return skills_exit

        def no_network(*a, **k):
            raise AssertionError("urlopen reached in a test: %r" % (a,))

        # self.root holds config/ (the toolchain manifest, the lock): it is the toy stack, lib.STACK
        lib.ROOT, lib.HOME, lib.STACK, lib.SETTINGS, toolchain.MANIFEST = self.engine or self.root, self.home, self.root, os.path.join(self.base, "plasma.json"), self.manifest
        lib.MACHINE = os.path.join(self.home, ".plasma")
        # Both set, never the host's: left real, every pip case failed on macOS: "FAIL dry-run: a pip library with a wheel moves =
        # ['pip:PyYAML', 'skipped,', 'NOT', 'RUN,'], want ['pip:PyYAML', '6.0.0', '->', '6.0.1']".
        sysutil.LINUX, sysutil.WINDOWS = not win32, win32
        lib.settings.cache_clear()
        lib.may_write = lambda: may_write
        update.fetch, cli.cmd_skills, urllib.request.urlopen = fake_fetch, fake_skills, no_network
        plugins._get, sysutil.which = fake_download, host_which
        os.environ.update(e)
        out = io.StringIO()
        try:
            # DTC-57: refuse to start when a path plasma would write is outside the toy world
            for p in (toolchain.mise_file(), toolchain.pip_file(), toolchain.MANIFEST, lockfile_path()):
                if not os.path.realpath(p).startswith(os.path.realpath(self.base) + os.sep):
                    raise SystemExit("test world escapes: %s is outside %s" % (p, self.base))
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                try:
                    code = cli.main(list(argv))
                except SystemExit as ex:
                    code = ex.code
                except Exception as ex:
                    code = "raised %s: %s" % (type(ex).__name__, ex)
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            (lib.ROOT, lib.HOME, lib.STACK, lib.SETTINGS, lib.may_write, toolchain.MANIFEST, update.fetch, cli.cmd_skills, urllib.request.urlopen,
             lib.MACHINE, sysutil.LINUX, sysutil.WINDOWS, plugins._get, sysutil.which) = keep
            lib.settings.cache_clear()
        return code, out.getvalue(), seen


def lockfile_path():
    from plasma import lockfile
    return lockfile.path()


def errline(out, label):
    """Whether an error line (`!`) names `label` (show() puts no space after the longest label of a run: a follow-up)."""
    return any(l.startswith("!") and label in l for l in out.splitlines())


def line(out, label):
    return next((l for l in out.splitlines() if l.lstrip("! ").startswith(label + " ")), "")


def wheel_cases():
    ok = update.wheel_ok
    arch = "x86_64"
    for name, minor, good in (("a-1-py3-none-any.whl", 15, True), ("a-1-py2.py3-none-any.whl", 15, True), ("a-1-py312-none-any.whl", 15, True),
                              ("a-1-py316-none-any.whl", 15, False), ("a-1-cp315-cp315-manylinux_2_28_x86_64.whl", 15, True),
                              ("a-1-cp314-cp314-manylinux_2_28_x86_64.whl", 15, False),
                              ("a-1-cp39-abi3-manylinux2014_x86_64.whl", 15, True), ("a-1-cp316-abi3-manylinux2014_x86_64.whl", 15, False),
                              ("a-1-cp315-cp315t-manylinux_2_28_x86_64.whl", 15, False),
                              ("a-1-cp315-cp315-musllinux_1_2_x86_64.whl", 15, False),
                              ("a-1-cp315-cp315-manylinux_2_28_aarch64.whl", 15, False), ("a-1-cp315-cp315-win_amd64.whl", 15, False),
                              ("a-1.tar.gz", 15, False), ("a-1-py3-none-any.whl.metadata", 15, False)):
        want("wheel_ok(%s, 3.%d)" % (name, minor), ok(name, minor, arch), good)


def cases(tmp):
    # no manifest: NOT RUN, NOT ARMED, exit 0 (a checkout that pins nothing)
    w = World(tmp, "none")
    os.remove(w.manifest)
    code, out, _ = w.run("update")
    want("no config/toolchain.json: (exit, NOT RUN line)", (code, "NOT RUN, NOT ARMED" in out), (0, True))

    # dry-run: one line per entry, nothing written, nothing installed
    w = World(tmp, "dry")
    before = w.read(w.manifest)
    code, out, seen = w.run("update")
    want("dry-run: exit 0", code, 0)
    want("dry-run: a changed tool", line(out, "node").split(), ["node", "26.0.0", "->", "26.1.0", "latest"])
    want("dry-run: an unchanged tool says so", "(up to date)" in line(out, "npm:same-tool"), True)
    want("dry-run: a frozen tool is skipped with its why", ("skipped, frozen: the build that ships a skill" in line(out, "npm:frozen-tool"), "9.9.9" in out), (True, False))
    want("dry-run: a tool whose integration is off is skipped with the reason", "skipped, the integration agy is not on" in line(out, "aqua:toy/browser"), True)
    want("dry-run: an archive moves to the newest commit", line(out, "http:toy-skills").split()[:5], ["http:toy-skills", "aaaaaaaaaaaa", "->", "bbbbbbbbbbbb", "latest"])
    want("dry-run: a pip library with a wheel moves", line(out, "pip:PyYAML").split()[:4], ["pip:PyYAML", "6.0.0", "->", "6.0.1"])
    want("dry-run: a pip library whose latest has no wheel for python 3.15 is held, naming the reason",
         ("skipped, held at 1.0.0: 2.0.0 has no wheel for python 3.15" in line(out, "pip:native"), "pip:native" in out), (True, True))
    want("dry-run: summary", "4 to update, 2 up to date, 3 skipped, 0 could not be asked" in out, True)
    want("dry-run: manifest, files and installs untouched", (w.read(w.manifest) == before, [l for l in w.calls() if " install " in l], os.path.exists(w.lock_file)), (True, [], False))
    # mise latest is asked from HOME with the release-age guard off; git only for ls-remote
    latest = [l for l in w.calls() if l.startswith("mise latest")]
    want("dry-run: mise latest asked for node, python and the same/frozen-free tools only",
         sorted(l.split(" | ")[0] for l in latest), ["mise latest node", "mise latest npm:same-tool", "mise latest python"])
    want("dry-run: every mise latest ran with MISE_MINIMUM_RELEASE_AGE=0 from HOME",
         {tuple(l.split(" | ")[1:]) for l in latest}, {("age=0", "cwd=%s" % os.path.realpath(w.home))})
    want("dry-run: git ls-remote asked for the repository's HEAD", [l for l in w.calls() if l.startswith("git")], ["git ls-remote https://github.com/o/toy-skills HEAD"])
    # a git hook's GIT_DIR must not aim the ls-remote at another repository's config.
    # Red on 410d3a76 (WSL): "dry-run: ls-remote ran without the hook's GIT_DIR (two runs, both asked) = ['ls-remote-env GIT_DIR=None', 'ls-remote-env GIT_DIR=<decoy>/.git'], want ['ls-remote-env GIT_DIR=None', 'ls-remote-env GIT_DIR=None']"
    # (the same GIT_DIR reached git ls-remote of an archive, and of plasma plugin add/update, through the caller's environment).
    w.run("update", GIT_DIR=os.path.join(w.base, "decoy", ".git"))
    want("dry-run: ls-remote ran without the hook's GIT_DIR (two runs, both asked)",
         [l for l in w.calls() if l.startswith("ls-remote-env")], ["ls-remote-env GIT_DIR=None"] * 2)
    want("dry-run: the archive was downloaded once, PyPI asked for the three libraries",
         sorted(seen["fetched"]), sorted([TOY_URL.replace("{{ version }}", NEW)] + [update.PYPI % n for n in ("PyYAML", "native", "requests")]))

    # scoping
    code, out, _ = w.run("update", "node")
    want("NAME: only that entry", [l.split()[0] for l in out.splitlines() if "->" in l], ["node"])
    for given in ("pip:PyYAML", "PyYAML"):
        code, out, _ = w.run("update", given)
        want("NAME %s: the pip library" % given, [l.split()[0] for l in out.splitlines() if "->" in l], ["pip:PyYAML"])
    code, out, _ = w.run("update", "npm:frozen-tool")
    want("a frozen entry named is still skipped", (code, "skipped, frozen" in out, "->" in out), (0, True, False))
    code, out, _ = w.run("update", "nope", "node")
    want("an unknown NAME: exit 1 naming it and the known ones", (code, "unknown nope" in out, "known: node" in out), (1, True, True))
    code, out, _ = w.run("update", "node", "--all")
    want("NAME with --all is refused", code, 1)

    # --apply needs a scope, and may_write: both refuse before anything is asked or written
    for label, argv, kw in (("--apply with no NAME and no --all", ("update", "--apply"), {}),
                            ("--apply where may_write refuses", ("update", "--all", "--apply"), {"may_write": (False, "plasma: toy refusal -- nothing written")})):
        w = World(tmp, "refused")
        before = w.read(w.manifest)
        code, out, seen = w.run(*argv, **kw)
        want("%s: (exit, manifest unchanged, nothing asked)" % label, (code, w.read(w.manifest) == before, w.calls(), seen["fetched"]), (1, True, [], []))
        want("%s: says why" % label, ("name the entries" in out) or ("toy refusal" in out), True)

    # --apply --all: the file, then toolchain --fix (ONE mise install), the pip install, skills, lock, in that order
    w = World(tmp, "apply")
    code, out, seen = w.run("update", "--all", "--apply")
    want("apply: exit 0", (code, out[-300:]) if code else code, 0)
    want_doc = doc_base()
    want_doc["tools"][0]["version"], want_doc["tools"][1]["version"] = "26.1.0", "3.15.3"
    want_doc["tools"][5]["version"] = NEW
    want_doc["tools"][5]["options"]["checksum"] = "sha256:" + hashlib.sha256(archive(NEW)).hexdigest()
    want_doc["pip"][0]["version"] = "6.0.1"
    want("apply: the manifest is the old one with exactly those versions and that checksum, in the same format",
         w.read(w.manifest), json.dumps(want_doc, indent=2, ensure_ascii=False) + "\n")
    installs = [l for l in w.calls() if l.startswith("mise install")]
    want("apply: ONE mise install of the three moved tools", installs and [l.split(" | ")[0] for l in installs], ["mise install node@26.1.0 python@3.15.3 http:toy-skills@" + NEW])
    want("apply: the pip library installed at its exact pin, no --upgrade",
         [l for l in w.calls() if l.startswith("python3 -m pip install")], ["python3 -m pip install --disable-pip-version-check PyYAML==6.0.1"])
    want("apply: the files plasma writes follow the new manifest",
         (w.read(w.mise_file), w.read(w.pip_file)), (toolchain.render_mise([e for e in want_doc["tools"] if "when" not in e]), toolchain.render_pips(want_doc["pip"])))
    want("apply: skills --apply ran once, after the install and before the lock", seen["skills"], [{"apply": True, "installed": True, "locked": False}])
    want("apply: the lock was written", os.path.exists(w.lock_file) and json.loads(w.read(w.lock_file)).get("plugins"), {"toy@market": {"version": "1.2.3"}})

    # no archive moved: plasma skills is not run
    w = World(tmp, "noarchive")
    code, out, seen = w.run("update", "node", "--apply")
    want("apply of a tool only: (exit, skills runs, lock written)", (code, seen["skills"], os.path.exists(w.lock_file)), (0, [], True))
    want("apply of one tool: the other pins are untouched", json.loads(w.read(w.manifest))["tools"][1]["version"], "3.15.2")

    # the first failing step stops the run, the file is already written, the rest is named
    w = World(tmp, "stop")
    code, out, seen = w.run("update", "--all", "--apply", FAKE_MISE_INSTALL_FAIL="1")
    want("a failing toolchain --fix: exit 1", code, 1)
    want("a failing toolchain --fix: skills and lock did not run", (seen["skills"], os.path.exists(w.lock_file)), ([], False))
    want("a failing toolchain --fix: says where it stopped and what to run from there",
         ("stopped at `plasma toolchain --fix`" in out, "plasma skills --apply; plasma lock --apply" in out, "already holds the new pins" in out), (True, True, True))
    want("a failing toolchain --fix: the manifest holds the new pins", json.loads(w.read(w.manifest))["tools"][0]["version"], "26.1.0")
    w = World(tmp, "pipstuck")
    code, out, seen = w.run("update", "pip:PyYAML", "--apply", FAKE_NOOP="1")
    want("a pip install that exits 0 and changes nothing is a failure, not a pass", (code, "stopped at `pip install PyYAML==6.0.1`" in out, os.path.exists(w.lock_file)), (1, True, False))
    w = World(tmp, "skillsfail")
    code, out, seen = w.run("update", "--all", "--apply", skills_exit=1)
    want("a failing plasma skills: exit 1, lock not run, named", (code, os.path.exists(w.lock_file), "stopped at `plasma skills --apply`" in out), (1, False, True))

    # an entry that cannot be asked is a `!` line and exit 1, the others are still answered
    w = World(tmp, "error")
    code, out, _ = w.run("update", FAKE_LATEST=json.dumps(dict(LATEST, **{"npm:same-tool": "not a version"})))
    want("a bad mise latest: exit 1, a `!` line, the rest answered", (code, line(out, "npm:same-tool").startswith("!"), "26.1.0" in out), (1, True, True))
    code, out, _ = w.run("update", FAKE_LATEST=json.dumps({"node": "26.1.0"}))
    want("mise latest failing for an entry: its stderr is named", (code, "`mise latest python` failed (exit 1)" in out), (1, True))
    code, out, _ = w.run("update", web_pages={})
    want("no PyPI answer: exit 1, a `!` line for the library", (code, line(out, "pip:PyYAML").startswith("!")), (1, True))

    # archives: the same commit downloads nothing; a skill that moved upstream is held and the manifest keeps its pin
    w = World(tmp, "samecommit")
    code, out, seen = w.run("update", "http:toy-skills", FAKE_LS=json.dumps({"https://github.com/o/toy-skills": OLD}))
    want("archive at its newest commit: up to date, nothing downloaded", (code, "(up to date)" in out, seen["fetched"]), (0, True, []))
    code, out, seen = w.run("update", "http:toy-skills", "--apply", web_pages=web(paths=("skills/eng/other/SKILL.md", "LICENSE")))
    want("a skill that moved upstream: held with its name, exit 0, nothing written",
         (code, "skipped, held at aaaaaaaaaaaa: skills/eng/alpha (alpha) no longer in commit bbbbbbbbbbbb" in out, json.loads(w.read(w.manifest))["tools"][5]["version"], w.calls()[-1].startswith("git")),
         (0, True, OLD, True))
    code, out, _ = w.run("update", "http:toy-skills", FAKE_LS=json.dumps({}))
    want("git ls-remote failing: exit 1 naming it", (code, "`git ls-remote https://github.com/o/toy-skills HEAD` failed (exit 128)" in out), (1, True))

    # never downgrade: a pin newer than upstream's latest is held and left out of --apply (an archive's commit is never "older")
    doc = doc_base()
    doc["tools"].append(tool("npm:ahead-tool", "2.0.0"))
    doc["tools"].append(tool("npm:rc-tool", "3.0.0"))
    doc["pip"].append(tool("ahead", "5.0.0"))
    w = World(tmp, "ahead", doc)
    pages = web()
    pages[update.PYPI % "ahead"] = pypi("4.9.0", "ahead-4.9.0-py3-none-any.whl")
    latest = json.dumps(dict(LATEST, **{"npm:ahead-tool": "1.9.9", "npm:rc-tool": "3.0.0-rc.1"}))
    code, out, _ = w.run("update", web_pages=pages, FAKE_LATEST=latest)
    want("a tool pinned newer than latest: held with both versions, not an update",
         (code, "skipped, held: pin 2.0.0 is newer than upstream's latest 1.9.9" in line(out, "npm:ahead-tool"), "->" in line(out, "npm:ahead-tool")), (0, True, False))
    want("a pre-release latest is older than the release pinned", "held: pin 3.0.0 is newer than upstream's latest 3.0.0-rc.1" in line(out, "npm:rc-tool"), True)
    want("a pip library pinned newer than latest: held", "held: pin 5.0.0 is newer than upstream's latest 4.9.0" in line(out, "pip:ahead"), True)
    want("the entries that are behind still update", ("->" in line(out, "node"), "->" in line(out, "pip:PyYAML")), (True, True))
    code, out, _ = w.run("update", "--all", "--apply", web_pages=pages, FAKE_LATEST=latest)
    pins = {e["name"]: e["version"] for k in ("tools", "pip") for e in json.loads(w.read(w.manifest))[k]}
    want("--apply leaves the held pins as they were and moves the others",
         (code, pins["npm:ahead-tool"], pins["npm:rc-tool"], pins["ahead"], pins["node"]), (0, "2.0.0", "3.0.0", "5.0.0", "26.1.0"))
    # argv only: the logged cwd is this world's home, whose path holds "ahead". Red before: "--apply never installs a held entry =
    # ['mise install node@26.1.0 python@3.15.3 http:toy-skills@bbbb... | age=None | cwd=/tmp/update-test-.../ahead-12/home'], want []"
    installs = [c.split(" | ")[0] for c in w.calls() if c.startswith(("mise install", "python3 -m pip install"))]
    want("--apply installed the moved entries (so the held-entry check below looked at something)",
         ("node@26.1.0" in " ".join(installs), "PyYAML==6.0.1" in " ".join(installs)), (True, True))
    want("--apply never installs a held entry", [c for c in installs if "ahead" in c or "rc-tool" in c], [])
    for older, newer in (("1.9.9", "2.0.0"), ("2.0.0-rc.1", "2.0.0"), ("1.0", "1.0.1"), ("2026.9.1", "2026.10.26"), ("0.9", "0.10"), ("1.0.0a1", "1.0.0"),
                         ("2.0.0", "2.0.0.post1"), ("1.0", "1.0.post1"), ("2.0.0.post1", "2.0.0.post2"), ("2.0.0.post1", "2.0.1"), ("2.0.0rc1", "2.0.0.post1")):
        want("version order %s < %s" % (older, newer), (update.older(older, newer), update.older(newer, older)), (True, False))
    for same in (("1.0", "1.0.0"), ("26.13.1", "26.13.1")):
        want("version order %s is not older than %s either way" % same, (update.older(same[0], same[1]), update.older(same[1], same[0])), (False, False))

    # a post-release is newer than its release: a pin on one is never "moved" back to the release (a downgrade), and a
    # release pin does move to its post-release
    doc = doc_base()
    doc["pip"].append(tool("postpinned", "2.0.0.post1"))
    doc["pip"].append(tool("postbehind", "2.0.0"))
    w = World(tmp, "post", doc)
    pages = web()
    pages[update.PYPI % "postpinned"] = pypi("2.0.0", "postpinned-2.0.0-py3-none-any.whl")
    pages[update.PYPI % "postbehind"] = pypi("2.0.0.post1", "postbehind-2.0.0.post1-py3-none-any.whl")
    code, out, _ = w.run("update", "pip:postpinned", "pip:postbehind", web_pages=pages)
    want("a pin on a post-release is held, not moved back to the release",
         ("held: pin 2.0.0.post1 is newer than upstream's latest 2.0.0" in line(out, "pip:postpinned"), "->" in line(out, "pip:postpinned")), (True, False))
    want("a release pin moves to its post-release", ("->" in line(out, "pip:postbehind"), "skipped" in line(out, "pip:postbehind")), (True, False))

    # an upstream answer that is no version is an error row and never reaches the manifest (G5)
    w = World(tmp, "badlatest")
    before = w.read(w.manifest)
    for given in ("latest", "Latest", "1.0 2.0", "-1"):
        code, out, _ = w.run("update", "node", "--apply", FAKE_LATEST=json.dumps(dict(LATEST, node=given)))
        want("mise latest printing %r: (exit, a `!` line, manifest untouched)" % given, (code, errline(out, "node"), w.read(w.manifest) == before), (1, True, True))
    for given in (None, "", "  ", "latest", 3, ["1.0"]):
        pages = web()
        pages[update.PYPI % "PyYAML"] = pypi(given, "PyYAML-6.0.1-py3-none-any.whl")
        code, out, _ = w.run("update", "pip:PyYAML", "--apply", web_pages=pages)
        want("PyPI answering version %r: (exit, a `!` line, manifest untouched)" % (given,), (code, errline(out, "pip:PyYAML"), w.read(w.manifest) == before), (1, True, True))
    pages = web()
    pages[update.PYPI % "PyYAML"] = b'{"info": {}, "urls": []}'
    code, out, _ = w.run("update", "pip:PyYAML", web_pages=pages)
    want("PyPI answering no version at all: exit 1 and a `!` line", (code, errline(out, "pip:PyYAML")), (1, True))

    # requires_python of the release decides too, not only the wheel's filename (G2)
    for spec, target, good in ((">=3.9,<3.15", (3, 15, 2), False), (">=3.16", (3, 15, 2), False), (">=3.16", (3, 16, 0), True),
                               ("!=3.15.*", (3, 15, 2), False), ("!=3.15.*", (3, 16, 0), True), ("~=3.14.0", (3, 15, 2), False),
                               ("~=3.14", (3, 15, 2), True), (">=3.10", (3, 15, 2), True), ("==3.15.*", (3, 15, 2), True),
                               ("<3.15.3", (3, 15, 2), True), (None, (3, 15, 2), True), ("", (3, 15, 2), True),
                               (">=3.9, <4", (3, 15, 2), True), ("nonsense", (3, 15, 2), False), (">=3.x", (3, 15, 2), False)):
        want("requires_python_ok(%r, %r)" % (spec, target), update.requires_python_ok(spec, target), good)
    w = World(tmp, "reqpy")
    for spec, python, held in ((">=3.9,<3.15", "3.15.3", True), (">=3.16", "3.15.3", True), (">=3.16", "3.16.0", False), ("!=3.15.*", "3.15.3", True)):
        pages = web()
        pages[update.PYPI % "PyYAML"] = pypi_req("6.0.1", spec, "PyYAML-6.0.1-py3-none-any.whl")
        code, out, _ = w.run("update", "python", "pip:PyYAML", web_pages=pages, FAKE_LATEST=json.dumps(dict(LATEST, python=python)))
        got = line(out, "pip:PyYAML")
        want("requires_python %r on python %s: (held with the spec named, moved)" % (spec, python),
             ("held at 6.0.0" in got and "requires python %s" % spec in got, "->" in got), (True, False) if held else (False, True))

    # when python itself moves, the pip installs and the check run with the NEW python, not the one first on PATH (G1)
    w = World(tmp, "pybump")
    states = w.install_pythons(dict(OLD_PY, **{"3.16.0": [("requests", "2.0.0")]}), reject=("native==2.0.0",))
    pages = web()
    pages[update.PYPI % "native"] = pypi("2.0.0", "native-2.0.0-cp316-cp316-manylinux_2_28_%s.whl" % update.ARCH)
    code, out, seen = w.run("update", "--all", "--apply", web_pages=pages, FAKE_LATEST=json.dumps(dict(LATEST, python="3.16.0")))
    want("python 3.15 -> 3.16: exit 0", (code, out[-400:]) if code else code, 0)
    want("python 3.16: the installs ran in the new python, in one call",
         [l for l in w.calls() if "pip install" in l], ["python3.16.0 -m pip install --disable-pip-version-check PyYAML==6.0.1 native==2.0.0"])
    want("python 3.16: the new python holds the pinned libraries",
         sorted((h["name"], h["version"]) for h in json.load(open(states["3.16.0"]))), [("PyYAML", "6.0.1"), ("native", "2.0.0"), ("requests", "2.0.0")])
    want("python 3.16: skills and lock still ran after it", (len(seen["skills"]), os.path.exists(w.lock_file)), (1, True))
    for label, argv in (("a patch bump, the new python lacks the pinned libraries, a library updates", ("python", "pip:PyYAML")),
                        ("a patch bump of python alone, the new python lacks the pinned libraries", ("python",))):
        w = World(tmp, "pypatch")
        w.install_pythons(dict(OLD_PY, **{"3.15.3": []}))
        code, out, seen = w.run("update", *argv, "--apply", FAKE_LATEST=json.dumps(dict(LATEST, python="3.15.3")))
        stopped = out.split("stopped at `")[-1].split("`")[0] if "stopped at `" in out else ""
        want("%s: (exit, stopped at a pip step, lock not run)" % label, (code, "pip" in stopped, os.path.exists(w.lock_file)), (1, True, False))
    w = World(tmp, "pyok")
    w.install_pythons(dict(OLD_PY, **{"3.15.3": OLD_PY["3.15.2"]}))
    code, out, _ = w.run("update", "python", "--apply", FAKE_LATEST=json.dumps(dict(LATEST, python="3.15.3")))
    want("a patch bump of python alone, the new python holds the pins: exit 0 and the check ran in it",
         (code, any(l.startswith("python3.15.3 -m pip list") for l in w.calls())), (0, True))
    w = World(tmp, "pymissing")
    w.install_pythons(dict(OLD_PY, **{"3.15.3": []}))
    code, out, seen = w.run("update", "python", "--apply", FAKE_LATEST=json.dumps(dict(LATEST, python="3.15.3")),
                            FAKE_WHERE=json.dumps({"python@3.15.3": "/nonexistent/python"}))
    want("the new python's directory not found: exit 1 naming mise where, lock not run", (code, "mise where" in out, os.path.exists(w.lock_file)), (1, True, False))

    # a python minor bump decides which wheels a library needs
    doc = doc_base()
    doc["pip"].append(tool("two", "1.0.0"))
    w = World(tmp, "minor", doc)
    pages = web()
    pages[update.PYPI % "native"] = pypi("2.0.0", "native-2.0.0-cp316-cp316-manylinux_2_28_%s.whl" % update.ARCH)
    pages[update.PYPI % "two"] = pypi("2.0.0", "two-2.0.0-cp315-cp315-manylinux_2_28_%s.whl" % update.ARCH)
    code, out, _ = w.run("update", web_pages=pages, FAKE_LATEST=json.dumps(dict(LATEST, python="3.16.0")))
    want("python moving to 3.16: a cp316 wheel is enough, a cp315 one is held",
         (line(out, "pip:native").split()[:4], "held at 1.0.0: 2.0.0 has no wheel for python 3.16" in line(out, "pip:two")),
         (["pip:native", "1.0.0", "->", "2.0.0"], True))
    code, out, _ = w.run("update", "pip:native", "pip:two", web_pages=pages, FAKE_LATEST=json.dumps(dict(LATEST, python="3.16.0")))
    want("python not in the scope: the pinned 3.15 decides", (line(out, "pip:native").startswith("pip:native") and "held" in line(out, "pip:native"), "->" in line(out, "pip:two")), (True, True))

    # no mise on PATH: the tool rows say NOT RUN, NOT ARMED and the exit is 1, never a pass
    w = World(tmp, "nomise", with_mise=False)
    code, out, _ = w.run("update")
    want("no mise: exit 1 and NOT RUN, NOT ARMED on the tools", (code, "NOT RUN, NOT ARMED: mise is not on PATH" in line(out, "node")), (1, True))

    # --check prints the pins and asks no one (the output itself is tested in test_lockfile.py); it refuses a scope, --apply, and --md alone.
    # Control: with the refusal lines of cmd() removed these printed (0, ...) / a dry-run listing instead of the `!` line.
    w = World(tmp, "check", doc)
    for argv in (["update", "--check", "--apply"], ["update", "--check", "node"], ["update", "--check", "--all"], ["update", "--md"]):
        code, out, seen = w.run(*argv)
        want("%s: refused with a `!` line, nothing asked" % " ".join(argv), (code, out.startswith("! plasma update"), [c for c in w.calls() if "latest" in c], seen["fetched"]), (1, True, [], []))


REAL_GIT = shutil.which("git")
GITENV = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="toy", GIT_AUTHOR_EMAIL="toy@example.test",
              GIT_COMMITTER_NAME="toy", GIT_COMMITTER_EMAIL="toy@example.test")
PIN_OLD, PIN_NEW = "c" * 40, "d" * 40
KEY = "toy-key-not-a-secret"


def git(cwd, *args):
    """The real git, in a toy repository (setup and what a case reads back; the command under test reaches a fake whose other calls pass through)."""
    r = subprocess.run([REAL_GIT, "-C", cwd] + list(args), capture_output=True, text=True, env=GITENV)
    if r.returncode:
        raise SystemExit("test setup: git %s in %s: %s" % (" ".join(args), cwd, r.stderr.strip()))
    return r.stdout.strip()


def tracked(w, path):
    """`path` (a folder of this world) becomes a clone of a bare origin of its own, upstream set; returns the origin."""
    origin = path + "-origin.git"
    git(path, "init", "-q", "-b", "main")
    git(path, "add", "-A")
    git(path, "commit", "-q", "-m", "first")
    git(os.path.dirname(path), "clone", "-q", "--bare", path, origin)
    git(path, "remote", "add", "origin", origin)
    git(path, "fetch", "-q", "origin")
    git(path, "branch", "-q", "-u", "origin/main")
    return origin


def push(origin, name, text, subject):
    """A commit that exists upstream and not in the clone."""
    other = origin + "-other"
    git(os.path.dirname(origin), "clone", "-q", origin, other)
    with open(os.path.join(other, name), "w") as fh:
        fh.write(text)
    git(other, "add", "-A")
    git(other, "commit", "-q", "-m", subject)
    git(other, "push", "-q", "origin", "HEAD:main")
    shutil.rmtree(other)


def plugin_world(tmp, name, pinned=True, linked=False, pips=False):
    """A toy stack whose toolchain.json pins plugin apex at PIN_OLD (or, `linked`, links it to a folder of the person's own), the install
    of PIN_OLD behind plugins/apex, the secret store holding KEY, and upstream's newest commit PIN_NEW."""
    d = doc_base() if not pips else {"tools": [], "pip": [tool("PyYAML", "6.0.0")]}
    if pinned:
        d["tools"].append(plugins.pin_entry("apex", "o/apex", PIN_OLD))
    w = World(tmp, name, d)
    w.env["FAKE_REAL_GIT"], w.env["FAKE_WORLD"] = REAL_GIT, w.base
    # the old pin as mise installed it before plasma unpacked pins itself (<installs>/http-apex/<commit>); the new one is where plasma unpacks it
    old, new = os.path.join(w.base, "installs", "http-apex", PIN_OLD), os.path.join(w.home, ".plasma", "data", "plugins", "apex", PIN_NEW)
    os.makedirs(old)
    plug = os.path.join(w.home, ".plasma", "plugins")
    os.makedirs(plug)
    mine = os.path.join(w.base, "mine")
    os.makedirs(mine)
    if pinned or linked:
        os.symlink(old if pinned else mine, os.path.join(plug, "apex"))
    os.makedirs(os.path.join(w.home, ".plasma", "credentials"))
    with open(os.path.join(w.home, ".plasma", "credentials", "secrets.json"), "w") as fh:
        json.dump({"GITHUB_TOKEN": KEY}, fh)
    w.link, w.old, w.new, w.mine = os.path.join(plug, "apex"), old, new, mine
    w.env["FAKE_LS"] = json.dumps({"https://github.com/o/apex.git": PIN_NEW})
    return w


def norm(w, out):
    return out.replace(w.base, "<world>")


def pin_version(w):
    return next(t["version"] for t in json.load(open(w.manifest)).get("tools", []) if t.get("plugin") == "apex")


def fake_git_cases(tmp):
    """The fake git hands the real one only `-C <folder of the world> rev-parse|pull|log`; anything else is its 99, so a regression that ran
    `git clone https://...` or a fetch could not reach a network. Red on 23b4453b (every unexpected argv went to the real git):
    "fake git: a clone of an https URL: exit = 128, want 99" (the real git tried to resolve the host)."""
    w = plugin_world(tmp, "fakegit")
    repo = os.path.join(w.base, "somerepo")
    os.makedirs(repo)
    git(repo, "init", "-q", "-b", "main")
    fake = os.path.join(w.base, "bin", "git")
    env = dict(w.env)
    outside = os.path.join(os.path.dirname(w.base), "outside-repo")
    os.makedirs(outside, exist_ok=True)
    git(outside, "init", "-q", "-b", "main")
    for label, argv, rc in (("a clone of an https URL", ["clone", "https://example.test/o/r.git", os.path.join(w.base, "c")], 99),
                            ("a fetch in the world", ["-C", repo, "fetch", "origin"], 99),
                            ("a pull outside the world", ["-C", outside, "pull", "--ff-only"], 99),
                            ("a rev-parse in the world (control: it passes through)", ["-C", repo, "rev-parse", "--git-dir"], 0)):
        r = subprocess.run([fake] + argv, env=env, capture_output=True, text=True)
        want("fake git: %s: exit" % label, r.returncode, rc)


def plugin_cases(tmp):
    # a pin moves: both spellings run one implementation, so each prints the same lines
    seen = {}
    for spelling in (("update", "apex", "--apply"), ("plugin", "update", "apex", "--apply")):
        w = plugin_world(tmp, "pin")
        code, out, fetched = w.run(*spelling)
        url = "https://github.com/o/apex/archive/%s.tar.gz" % PIN_NEW
        seen[spelling[0]] = (code, norm(w, out))
        label = " ".join(spelling)
        want("%s: exit 0" % label, code, 0)
        want("%s: the pin is the upstream's newest commit" % label, pin_version(w), PIN_NEW)
        want("%s: plasma downloaded the new pin itself, the key as its bearer token as at plugin add, and no mise install ran" % label,
             (fetched["downloads"], [l for l in w.calls() if l.startswith("mise install")]), ([(url, KEY)], []))
        want("%s: the link follows the new install" % label, os.path.realpath(w.link), os.path.realpath(w.new))
        want("%s: no toolchain entry was asked and nothing was fetched" % label, ([l for l in w.calls() if l.startswith("mise latest")], fetched["fetched"]), ([], []))
        want("%s: the line says what moved" % label, "plugin apex: %s -> %s" % (PIN_OLD[:7], PIN_NEW[:7]) in out, True)
        want("%s: the manifest keeps the header and the url (the key is not written)" % label, (KEY in w.read(w.manifest), "{{ env.GITHUB_TOKEN | default(value='') }}" in w.read(w.manifest)), (False, True))
        want("%s: the key is not in what it printed" % label, KEY in out, False)
    want("update apex and plugin update apex print the same lines", seen["update"], seen["plugin"])

    # a dry-run writes nothing and says what it would do
    w = plugin_world(tmp, "pindry")
    before = w.read(w.manifest)
    code, out, _ = w.run("update", "apex")
    want("dry-run: (exit, manifest unchanged, no install, link unchanged, says would move)",
         (code, w.read(w.manifest) == before, [l for l in w.calls() if "install" in l] + _["downloads"], os.path.realpath(w.link) == os.path.realpath(w.old), "would move" in out), (0, True, [], True, True))

    # the pin is already the newest: nothing installs
    w = plugin_world(tmp, "pinsame")
    code, out, _ = w.run("update", "apex", "--apply", FAKE_LS=json.dumps({"https://github.com/o/apex.git": PIN_OLD}))
    want("pin at upstream's newest: (exit, up to date, no install)", (code, "plugin apex: up to date at %s" % PIN_OLD[:7] in out, [l for l in w.calls() if "install" in l]), (0, True, []))

    # an install that fails leaves the old pin and the old link: nothing half moved
    w = plugin_world(tmp, "pinfail")
    before = w.read(w.manifest)
    code, out, _ = w.run("update", "apex", "--apply", FAKE_DOWNLOAD_FAIL="1")
    want("failed install: (exit, a `!` line, the pin is back, the link is the old one)",
         (code, errline(out, "plugin apex"), pin_version(w), os.path.realpath(w.link) == os.path.realpath(w.old)), (1, True, PIN_OLD, True))
    want("failed install: the key is not in what it printed", KEY in out, False)

    # a checkout lib.may_write refuses (a linked worktree, a copy) moves nothing: the pin, the install, the link, the engine and the stack
    # are the person's real ones. Control (seen): with the may_write check of update.plugin_part removed, "plasma update apex --apply, may_write
    # refuses: no mise install, ls-remote or pull, nothing fetched = (['git ls-remote https://github.com/o/apex.git HEAD', 'mise install http:apex@dddd...',
    # 'git -C <world>/root pull --ff-only'], []), want ([], [])" (6 failures over the three spellings).
    for spelling in (("update", "apex", "--apply"), ("plugin", "update", "apex", "--apply"), ("update", "plasma", "--apply")):
        w = plugin_world(tmp, "refused")
        eng = os.path.join(w.home, ".plasma", "engine")
        os.makedirs(eng)
        with open(os.path.join(eng, "README"), "w") as fh:
            fh.write("one\n")
        eng_origin, stack_origin = tracked(w, eng), tracked(w, w.root)
        push(eng_origin, "NEWS", "two\n", "engine: second")
        push(stack_origin, "note.txt", "new\n", "stack: second")
        w.engine = eng
        before = (w.read(w.manifest), os.path.realpath(w.link), git(eng, "rev-parse", "HEAD"), git(w.root, "rev-parse", "HEAD"))
        refusal = "plasma: toy refusal -- nothing written"
        code, out, seen = w.run(*spelling, may_write=(False, refusal))
        after = (w.read(w.manifest), os.path.realpath(w.link), git(eng, "rev-parse", "HEAD"), git(w.root, "rev-parse", "HEAD"))
        label = "plasma %s, may_write refuses" % " ".join(spelling)
        want("%s: (exit, refusal printed, manifest, link and both HEADs unchanged)" % label, (code, refusal in out, after), (1, True, before))
        want("%s: no mise install, ls-remote or pull, nothing fetched" % label,
             ([l for l in w.calls() if "install" in l or "ls-remote" in l or " pull" in l], seen["fetched"] + seen["downloads"]), ([], []))

    # a linked (--edit) plugin is left alone with one line
    w = plugin_world(tmp, "linked", pinned=False, linked=True)
    code, out, _ = w.run("update", "apex", "--apply")
    said = [l for l in out.splitlines() if l.startswith("plugin apex")]
    want("linked plugin: (exit, one line naming the link, left alone, no install or ls-remote, link unchanged)",
         (code, len(said), all(x in " ".join(said) for x in ("linked", "left alone", "--edit")), [l for l in w.calls() if "install" in l or "ls-remote" in l],
          os.path.realpath(w.link) == os.path.realpath(w.mine)), (0, 1, True, [], True))

    # the engine is plugin zero: a clone under ~/.plasma moves by git; the checkout of a developer (not under ~/.plasma) is left alone
    w = plugin_world(tmp, "engine")
    eng = os.path.join(w.home, ".plasma", "engine")
    os.makedirs(eng)
    with open(os.path.join(eng, "README"), "w") as fh:
        fh.write("one\n")
    origin = tracked(w, eng)
    push(origin, "NEWS", "two\n", "engine: second")
    w.engine = eng
    code, out, _ = w.run("update", "plasma", "--apply")
    want("engine clone: (exit, the new file arrived, the line names the commit that came in)",
         (code, os.path.exists(os.path.join(eng, "NEWS")), "engine: pulled 1 commit(s)" in out and "engine: second" in out), (0, True, True))
    want("engine clone: a second run is up to date", ("engine: up to date" in w.run("update", "plasma", "--apply")[1]), True)
    w = plugin_world(tmp, "engine-dev")
    code, out, _ = w.run("update", "plasma", "--apply")
    want("a checkout that is no clone under ~/.plasma: (exit, one line saying so, no pull)",
         (code, len([l for l in out.splitlines() if l.startswith("engine")]), "not a git clone under ~/.plasma" in out, [l for l in w.calls() if " pull" in l]), (0, 1, True, []))

    # win32: the engine's git move and the pin moves run, the pip libraries are a SKIP naming Linux wheels only
    w = plugin_world(tmp, "win", pips=True)
    eng = os.path.join(w.home, ".plasma", "engine")
    os.makedirs(eng)
    with open(os.path.join(eng, "README"), "w") as fh:
        fh.write("one\n")
    origin = tracked(w, eng)
    push(origin, "NEWS", "two\n", "engine: second")
    w.engine = eng
    code, out, seen_win = w.run("update", "--all", "--apply", win32=True)
    pip_line = line(out, "pip:PyYAML")
    want("win32 --all: (exit, pin moved, engine pulled, link follows)",
         (code, pin_version(w), os.path.exists(os.path.join(eng, "NEWS")), os.path.realpath(w.link) == os.path.realpath(w.new)), (0, PIN_NEW, True, True))
    want("win32 --all: the pip libraries are a SKIP that names Linux wheels only, PyPI is not asked",
         ("NOT RUN, NOT ARMED" in pip_line and "Linux wheels only" in pip_line, [u for u in seen_win["fetched"] if "pypi" in u]), (True, []))

    # the stack: `git pull --ff-only` in <stack>, what came in printed; no repository: one line; no fast-forward: nothing changes and what to run
    w = plugin_world(tmp, "stack")
    origin = tracked(w, w.root)
    push(origin, "skills-note.txt", "new\n", "stack: a skill added elsewhere")
    head = git(w.root, "rev-parse", "HEAD")
    code, out, _ = w.run("update", "apex", "--apply")
    want("stack behind its origin: (exit, the commit arrived, the line says how many and which)",
         (code, git(w.root, "rev-parse", "HEAD") != head, "stack: pulled 1 commit(s)" in out and "stack: a skill added elsewhere" in out), (0, True, True))
    w = plugin_world(tmp, "stackdry")
    origin = tracked(w, w.root)
    push(origin, "skills-note.txt", "new\n", "stack: later")
    head = git(w.root, "rev-parse", "HEAD")
    code, out, _ = w.run("update", "apex")
    want("dry-run leaves the stack behind", (code, git(w.root, "rev-parse", "HEAD") == head, [l for l in w.calls() if " pull" in l]), (0, True, []))
    w = plugin_world(tmp, "norepo")
    code, out, _ = w.run("update", "apex", "--apply")
    said = [l for l in out.splitlines() if l.startswith("stack")]
    want("the stack is no repository: (exit, one line saying the stack is not tracked)", (code, len(said), "not tracked" in " ".join(said)), (0, 1, True))
    # a git hook's GIT_DIR (or a session started from one) must not aim the pulls at another repository.
    # Red on 23b4453b: "stack pulled under a decoy's GIT_DIR: (exit, stack HEAD moved, decoy HEAD unchanged) = (1, False, True), want (0, True, True)"
    # (the pull ran in the decoy, which has no upstream: "cannot be fast-forwarded").
    for what in ("stack", "engine"):
        w = plugin_world(tmp, what + "-gitdir")
        if what == "engine":
            repo = os.path.join(w.home, ".plasma", "engine")
            os.makedirs(repo)
            with open(os.path.join(repo, "README"), "w") as fh:
                fh.write("one\n")
            w.engine = repo
        else:
            repo = w.root
        origin = tracked(w, repo)
        push(origin, "NEWS", "two\n", "%s: second" % what)
        decoy = os.path.join(w.base, "decoy")
        os.makedirs(decoy)
        git(decoy, "init", "-q", "-b", "main")
        with open(os.path.join(decoy, "d.txt"), "w") as fh:
            fh.write("decoy\n")
        git(decoy, "add", "-A")
        git(decoy, "commit", "-q", "-m", "decoy")
        head, decoy_head = git(repo, "rev-parse", "HEAD"), git(decoy, "rev-parse", "HEAD")
        code, out, _ = w.run("update", "plasma" if what == "engine" else "apex", "--apply", GIT_DIR=os.path.join(decoy, ".git"))
        want("%s pulled under a decoy's GIT_DIR: (exit, %s HEAD moved, decoy HEAD unchanged)" % (what, what),
             (code, git(repo, "rev-parse", "HEAD") != head, git(decoy, "rev-parse", "HEAD") == decoy_head), (0, True, True))

    for how in ("local commit", "local edit"):
        w = plugin_world(tmp, "stack-" + how.replace(" ", ""))
        with open(os.path.join(w.root, "config", "note.txt"), "w") as fh:
            fh.write("base\n")
        origin = tracked(w, w.root)
        push(origin, "config/note.txt", "upstream\n", "stack: upstream edit")
        with open(os.path.join(w.root, "config", "note.txt"), "w") as fh:
            fh.write("mine\n")
        if how == "local commit":
            git(w.root, "commit", "-q", "-am", "local")
        head = git(w.root, "rev-parse", "HEAD")
        code, out, _ = w.run("update", "apex", "--apply")
        want("stack with a %s in the way: (exit, HEAD and file as they were, a `!` line saying so and what to run)" % how,
             (code, git(w.root, "rev-parse", "HEAD") == head, w.read(os.path.join(w.root, "config", "note.txt")), errline(out, "stack"), "git -C" in out and "cannot be fast-forwarded" in out),
             (1, True, "mine\n", True, True))



def main():
    tmp = sandbox.mkdtemp("update-test-")
    wheel_cases()
    cases(tmp)
    fake_git_cases(tmp)
    plugin_cases(tmp)
    for msg in failures:
        print("FAIL", msg)
    print("%d failure(s)" % len(failures))
    sandbox.cleanup(failures)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
