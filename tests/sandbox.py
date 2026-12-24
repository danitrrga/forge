"""What the tests that build their own world share: a copy of this checkout or a few of its
files, a toy HOME's pieces, an empty network namespace, and temp dirs that do not outlive the run.
Each helper is the strongest of the copies the suites used to carry.

The name does not match `*test_*.py`, so `plasma test` never runs it; the suites import it.
A suite under skills/ is also reached through the ~/.claude/skills links, so it finds this file
through a realpath-derived root, never an abspath one (that would be ~/.claude)."""
import atexit
import contextlib
import hashlib
import importlib.util
import json
import os
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile

PLASMA = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
# In a plasma worktree both are untracked links to master's real secrets and memory stores.
NEVER_COPY = {"credentials", "data"}
# Top-level entries copy_checkout skips by default (bulky ones no suite reads); callers add to it with `|`.
ASSETS = set()
GIT_ENV = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
UNSHARE = ("unshare", "-rn")
# Run inside the namespace under test, with the port of a listener the parent holds on the host's loopback:
# an empty network namespace cannot reach it, the host's own can.
PROBE = ("import socket, sys\ntry:\n    socket.create_connection(('127.0.0.1', int(sys.argv[1])), timeout=0.2)\n"
         "    print('reachable')\nexcept OSError:\n    print('unreachable')")
_made = []
KEEP_ENV = "PLASMA_TEST_KEEP"


def keeping():
    """Whether the run was asked to keep its temp dirs for a look: PLASMA_TEST_KEEP=1 in the environment. Off
    by default: /tmp is RAM on this machine, and a test that leaves a folder there, passing or failing, is a bug
    in that test (ORDERS 14). Before this, a failing run kept every dir it made (14 `plasma-s0-*` of ~115 MB per
    failing test_sync_fixture run, 71 of them at once) and a crashed or killed run kept them without a word."""
    return os.environ.get(KEEP_ENV) == "1"


def _tmp_outside_checkout():
    """A suite run directly (`python3 tests/test_x.py`) with TMPDIR inside a git checkout (`apex scratch new` puts it in the worktree) builds
    its toy worlds inside that checkout and fails falsely, e.g. `FAIL plasma test outside a git repository = (False, 1, False, True), want
    (True, 1, True, True)`, 34 failures over 405 cases in test_lib.py (DTC-124). `plasma test` already hands its children a TMPDIR outside any
    checkout; this does the same for a direct run, with the same function (testgroup.private_tmp), at the first `import sandbox`, before any
    tempfile call, and removes the folder when the process ends (unless PLASMA_TEST_KEEP=1, when it keeps the folder and prints where it is)."""
    # Loaded by path from plasma/tmpscope.py (stdlib only): `import plasma` here would put the package in sys.modules and change which `plasma`
    # a suite that imports plasma.hooks from a seeded copy of the engine gets (hooks/test_guard_tool_use.py, "config/plasma.json missing").
    spec = importlib.util.spec_from_file_location("plasma_tmpscope", os.path.join(PLASMA, "plasma", "tmpscope.py"))
    tmpscope = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tmpscope)
    stack = contextlib.ExitStack()
    env = stack.enter_context(tmpscope.private_tmp(os.environ, keep=keeping))
    if env.get("TMPDIR") != os.environ.get("TMPDIR"):
        made = os.path.realpath(env["TMPDIR"])
        os.environ["TMPDIR"] = made
        tempfile.tempdir = None  # tempfile cached the old one

        def _release_tmp():
            if keeping():
                print("kept (TMPDIR outside checkout):", made)
            stack.close()

        atexit.register(_release_tmp)
    else:
        stack.close()


_tmp_outside_checkout()


def git(cwd, *args):
    """git in cwd with no user or system config, no hooks and no signing: the user's own
    settings (status.renames, core.quotePath, a hooks template) must not decide what a test sees.
    No automatic maintenance either: git 2.55 repacks a commit of ~1000 loose objects (a sandbox's
    whole checkout) in a detached background process, which wrote .git/info/refs and
    .git/objects/info/packs into a sandbox while rmtree was deleting it -- test_sync_fixture failed
    one run in three with "OSError: [Errno 39] Directory not empty: .../plasma/.git"."""
    return subprocess.run(["git", "-C", cwd, "-c", "user.email=t@t", "-c", "user.name=t",
                           "-c", "init.defaultBranch=master", "-c", "core.hooksPath=/dev/null",
                           "-c", "commit.gpgsign=false", "-c", "maintenance.auto=false",
                           "-c", "gc.auto=0"] + list(args),
                          env=dict(os.environ, **GIT_ENV), capture_output=True, text=True, check=True).stdout


def make_skill(parent, name):
    """The skill folder parent/name with a SKILL.md: a folder without one is no skill (plasma/skills.py skill_dirs)."""
    d = os.path.join(parent, name)
    os.makedirs(d)
    with open(os.path.join(d, "SKILL.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("---\nname: %s\ndescription: toy\n---\n" % name)
    return d


def mkdtemp(prefix):
    """A temp dir removed when the process ends however it ends (cleanup(), a normal exit, an uncaught exception,
    sys.exit, SIGTERM), unless PLASMA_TEST_KEEP=1. SIGKILL and os._exit skip it: a caller that must os._exit calls
    cleanup() first. Until a fix test_rotate_secret.py left 14 per run and test_security_audit.py 13, never
    removed: one day /tmp held 642 rotate-test-* dirs, each a partial plasma checkout."""
    d = os.path.realpath(tempfile.mkdtemp(prefix=prefix))
    _made.append(d)
    return d


def toy_measure_store(tmp):
    """The secret store the measurement scripts read their login token from (scripts/bench/measure_login.py), as a toy file with a FAKE
    value, and PLASMA_SECRETS_FILE in this process' environment pointing at it, so a test that runs `skill_bench.py run` or
    `auto_mode.py run` on a stand-in `claude` starts: without the key those scripts refuse to start a session. Returns the path."""
    p = os.path.join(tmp, "toy-secrets.json")
    with open(p, "w") as fh:
        json.dump({"PLASMA_MEASURE_OAUTH_TOKEN": "tok-FAKE-toy-store-0123456789"}, fh)
    os.environ["PLASMA_SECRETS_FILE"] = p
    return p


def rmtree(d):
    """shutil.rmtree that also removes what a test made read-only (a 0500 directory refuses its own files'
    removal) and a dir that is already gone."""
    def writable(func, p, exc):
        if isinstance(exc, FileNotFoundError):
            return
        os.chmod(os.path.dirname(p), 0o700)
        os.chmod(p, 0o700)
        func(p)
    if sys.version_info >= (3, 12):  # onerror is deprecated there
        shutil.rmtree(d, onexc=writable)
    else:
        shutil.rmtree(d, onerror=lambda f, p, e: writable(f, p, e[1]))


def cleanup(failed=False, label="kept:"):
    """Remove every mkdtemp() dir, whether the run passed or not (`failed` is accepted for the callers that
    pass it and changes nothing). With PLASMA_TEST_KEEP=1 they are printed instead, so they can be looked at.
    Pops each dir, so a thread that made one meanwhile (the guard suite's pool) is not skipped."""
    if keeping():
        if _made:
            print(label, " ".join(_made))
        del _made[:]
        return
    while _made:
        rmtree(_made.pop())


@atexit.register
def _unfinished():  # a suite that crashed or exited before cleanup()
    if _made:
        if keeping():
            print("kept (the run did not finish):", " ".join(_made))
            return
        cleanup()


def _on_sigterm(signum, frame):
    sys.exit(128 + signum)  # a SystemExit, so atexit runs: a timeout's `kill` must not leave the world behind


if signal.getsignal(signal.SIGTERM) == signal.SIG_DFL:
    signal.signal(signal.SIGTERM, _on_sigterm)


PROFILE_VARS = ("HOME", "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "APPDATA", "LOCALAPPDATA")


def set_home(home):
    """This process's home is `home`, before a suite imports plasma (lib.HOME and every constant derived from it are computed
    there): HOME and, since Windows reads the home from USERPROFILE (then HOMEDRIVE and HOMEPATH) and a program's settings from
    APPDATA and LOCALAPPDATA, those too, as bare_env sets them. Setting HOME alone reaches the real profile on Windows."""
    env = bare_env(home, tempfile.gettempdir())
    for var in PROFILE_VARS:
        os.environ[var] = env[var]


def assert_toy_homes(lib, home):
    """A suite that imported plasma stops here when lib.HOME is not `home`, or lib.STACK (the stack) or lib.MACHINE (the machine
    folder ~/.plasma, where credentials/ lives) lies outside it: a real home would be read, or written."""
    for name in ("HOME", "STACK", "MACHINE"):
        where = os.path.realpath(getattr(lib, name))
        assert name == "HOME" and where == os.path.realpath(home) or name != "HOME" and where.startswith(os.path.realpath(home) + os.sep), \
            "lib.%s = %s is not the toy HOME %s or under it: plasma/lib.py saw the real HOME" % (name, getattr(lib, name), home)


def bare_env(home, tmp, bin_dir=None, **extra):
    """An environment built from nothing: no CLAUDE_PROJECT_DIR, which scopes every generator to
    one project, and no DBUS_SESSION_BUS_ADDRESS or XDG_RUNTIME_DIR, since a network namespace
    does not stop a unix socket to the real bus. `bin_dir` (stub_systemctl's) goes first on PATH.
    XDG_CONFIG_HOME, XDG_DATA_HOME, XDG_CACHE_HOME and MISE_CONFIG_DIR are the toy HOME's own, under `home`: a
    toy HOME is not a toy world while a real one can still be named by the environment (toolchain.mise_file
    replaced the real mise file from a toy HOME that kept the real XDG_CONFIG_HOME). Windows reads the home from
    USERPROFILE (then HOMEDRIVE and HOMEPATH) and a program's settings from APPDATA and LOCALAPPDATA, so those are
    the toy HOME's too, and they follow a HOME given in `extra`; TEMP and TMP, Windows' temp folder, are `tmp` as TMPDIR
    is; SYSTEMROOT is kept, without it a Windows child has no sockets (tests/test_sandbox_env.py). `extra` wins."""
    path = os.environ.get("PATH", "/usr/bin:/bin")
    profile = extra.get("HOME", home)
    drive, rest = os.path.splitdrive(profile)
    e = {"HOME": home, "PATH": bin_dir + os.pathsep + path if bin_dir else path,
         "LANG": "C.UTF-8", "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1", "TMPDIR": tmp, "TEMP": tmp, "TMP": tmp,
         "XDG_CONFIG_HOME": os.path.join(home, ".config"), "XDG_DATA_HOME": os.path.join(home, ".local", "share"),
         "XDG_CACHE_HOME": os.path.join(home, ".cache"), "MISE_CONFIG_DIR": os.path.join(home, ".config", "mise"),
         "USERPROFILE": profile, "HOMEDRIVE": drive, "HOMEPATH": rest,
         "APPDATA": os.path.join(profile, "AppData", "Roaming"), "LOCALAPPDATA": os.path.join(profile, "AppData", "Local")}
    if "SYSTEMROOT" in os.environ:
        e["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
    e.update(GIT_ENV)
    e.update(extra)
    return e


def stub_systemctl(bin_dir, log):
    """A systemctl that only appends its argv to `log`: a run that asks `systemctl --user` about a
    unit would get the real one's answer for this machine's session, not the toy world's."""
    os.makedirs(bin_dir, exist_ok=True)
    p = os.path.join(bin_dir, "systemctl")
    with open(p, "w") as f:
        f.write('#!/bin/sh\necho "$@" >> %s\n' % log)
    os.chmod(p, 0o755)
    return bin_dir


CLAUDE_STUB = """#!%s
import json, os, sys
a = sys.argv[1:]
with open(%r, "a") as f:
    f.write(" ".join(a) + "\\n")
if a[:3] == ["plugin", "marketplace", "add"] and len(a) > 3:
    with open(os.path.join(a[3], ".claude-plugin", "marketplace.json")) as f:
        name = json.load(f)["name"]
    reg = os.path.join(os.environ["HOME"], ".claude", "plugins", "known_marketplaces.json")
    os.makedirs(os.path.dirname(reg), exist_ok=True)
    try:
        with open(reg) as f:
            doc = json.load(f)
    except OSError:
        doc = {}
    doc[name] = {"source": {"source": "directory", "path": a[3]}}
    with open(reg, "w") as f:
        json.dump(doc, f)
    sys.exit(0)
sys.stderr.write("stub claude: not a command the toy world knows\\n")
sys.exit(2)
"""


def stub_claude(bin_dir, log):
    """A `claude` that only appends its argv to `log` and, for `plugin marketplace add PATH`, records PATH in the toy
    HOME's known_marketplaces.json as the real one does: the framework step of the generator runs that command
    while the registry lacks the marketplace, and the real claude would act on this machine. Any other
    subcommand exits 2. Not on PATH ahead of the real one, a test would run the real claude."""
    import fakebin  # beside this file; a .py and a .cmd on Windows, which runs no shebang script (the real claude.exe was found)
    fakebin.script(bin_dir, "claude", CLAUDE_STUB % (sys.executable, log))
    return bin_dir


def unshare_ok(ns=UNSHARE):
    """(whether `ns` gives an empty network namespace, what the probe said). It proves a loopback
    listener the host holds unreachable from inside, not merely that unshare ran."""
    try:
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(1)
            r = subprocess.run(list(ns) + [sys.executable, "-c", PROBE, str(listener.getsockname()[1])],
                               capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)
    return r.stdout.strip() == "unreachable", (r.stdout + r.stderr).strip()


def mini_root(root, *scripts, stack=None):
    """A toy checkout at root: plasma/__init__.py, plasma/lib.py (every writer's guard) and plasma/sysutil.py (which lib imports), plasma/gitblock.py (which
    plasma/owned.py imports, and a toy that copies owned.py needs), plasma/memory.py (which lib._with_plugins imports), plasma/skills.py with plasma/mcp.py and plasma/owned.py, plasma/plugins.py with plasma/marketplace.py (relink_skills.py links the plugins' skills unless plugins.plans() wires them), the adapter registry plasma/adapters/ (lib reads
    lib.INTEGRATIONS from it) and each of `scripts`, a path relative to this checkout, at the same path. The empty config/plasma.json
    is the stack's (`stack`, the toy HOME's: lib.settings() reads it there); root/config/ when none is given, which only a world
    whose lib.STACK is that root reads."""
    adapters = [os.path.join("plasma", "adapters", n) for n in sorted(os.listdir(os.path.join(PLASMA, "plasma", "adapters")))
                if n.endswith(".py")]
    for rel in adapters + [os.path.join("plasma", "__init__.py"), os.path.join("plasma", "lib.py"), os.path.join("plasma", "sysutil.py"),
                os.path.join("plasma", "gitblock.py"), os.path.join("plasma", "owned.py"), os.path.join("plasma", "memory.py"),
                os.path.join("plasma", "mcp.py"), os.path.join("plasma", "skills.py"), os.path.join("plasma", "plugins.py"),
                os.path.join("plasma", "marketplace.py")] + list(scripts):
        os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
        shutil.copy(os.path.join(PLASMA, rel), os.path.join(root, rel))
    cfg = os.path.join(stack or root, "config", "plasma.json")  # lib.settings() exits without it, and plugins.cross reads it: an empty one, a test's own wins
    if not os.path.exists(cfg):
        os.makedirs(os.path.dirname(cfg), exist_ok=True)
        with open(cfg, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("{}\n")
    return root


def _copy_files(rels, dst, left_out):
    """Each of `rels` (paths under this checkout) into dst, less the top-level directories in
    `left_out`. A link that resolves outside the checkout is refused, not dropped: copied, it
    would reach the real file from inside the sandbox, and dropped, the copy would silently differ."""
    for rel in dict.fromkeys(rels):
        src, out = os.path.join(PLASMA, rel), os.path.join(dst, rel)
        if rel.split("/")[0] in left_out or not os.path.lexists(src):
            continue  # not lexists: deleted on disk, not yet in git
        os.makedirs(os.path.dirname(out), exist_ok=True)
        if os.path.islink(src):
            if not os.path.realpath(src).startswith(PLASMA + os.sep):
                sys.exit("refusing to copy %s: it links outside the checkout" % rel)
            os.symlink(os.readlink(src), out)
        else:
            shutil.copy2(src, out)


_LS_CACHE = {}


def ls_files(*args):
    """`git ls-files -z *args` of this checkout, as one sorted list of paths."""
    key = tuple(args)
    if key not in _LS_CACHE:
        r = subprocess.run(["git", "-C", PLASMA, "ls-files", "-z"] + list(args),
                           env=dict(os.environ, **GIT_ENV), capture_output=True, text=True, check=True)
        _LS_CACHE[key] = sorted({f for f in r.stdout.split("\0") if f and f.split("/")[0] != ".git"})
    return list(_LS_CACHE[key])


def copy_checkout(dst, untracked=True, skip=ASSETS):
    """This checkout as it is on disk into dst: its tracked files (ls_files), plus with `untracked` the ones git does not
    ignore (uncommitted work), less the top-level directories in `skip`. credentials/ and data/ are never copied."""
    files = ls_files("--cached", *(["--others", "--exclude-standard"] if untracked else []))
    _copy_files(files, dst, NEVER_COPY | set(skip))


# Left out of a copy_engine world unless the suite names them in `trees`, for speed, not safety: about 85% of the
# tracked files (the skill-bench tasks, the suites and their fixtures, the docs), which
# no world reads. Each World copied all of them and some then git-committed them. A world that reads one passes it:
# copy_engine(dst, trees=("docs",)).
# apps/ (the website) is no engine file. With it in a toy world, tests/test_profiles.py died reading the world as text:
# "UnicodeDecodeError: 'utf-8' codec can't decode byte 0x89 in position 0: invalid start byte".
SPARE = {"apps", "benchmarks", "docs", "plugins", "tests"}


def copy_engine(dst, trees=()):
    """The engine files only, as they are on disk: what git tracks, less the SPARE trees not named in `trees`. No config/plasma.json,
    no projects, no skills/: those are the stack's (`seed(dst, stack=...)`). Not a git repo: a suite that needs one runs `git init`
    itself."""
    copy_checkout(dst, untracked=False, skip=SPARE - set(trees))


TOY_GATE_SECTION = {"workflow": ".github/workflows/review-gate.yml", "script": "gate/review_gate.py", "catalogue": "data/tags.default.json", "lib": "lib"}


def toy_gate(dst):
    """A gate provider's plugin folder at `dst`: the toy tree of tests/fixtures/toy-gate (a reusable workflow, a gate script, a default
    catalogue and the catalogue code of a package of its own) and a manifest whose only key is the `gate` section."""
    shutil.copytree(os.path.join(PLASMA, "tests", "fixtures", "toy-gate"), dst, ignore=shutil.ignore_patterns("__pycache__"))
    with open(os.path.join(dst, "plasma-plugin.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"gate": TOY_GATE_SECTION}) + "\n")
    return dst


def seed(dst, stack=None):
    """Gives a copy a world to run in, from fixtures and never from this machine's data: examples/
    into dst/examples/ and tests/fixtures/config/ into the stack's config/ (`stack`, the toy HOME's; dst/config/ when none is
    given, the one-folder shape), AGENT-SYSTEM.md among them, where the engine looks for it. Files already there are overwritten."""
    for src, out in (("examples", os.path.join(dst, "examples")),
                     (os.path.join("tests", "fixtures", "config"), os.path.join(stack or dst, "config"))):
        base = os.path.join(PLASMA, src)
        for d, _, files in os.walk(base):
            for n in files:
                rel = os.path.relpath(os.path.join(d, n), base)
                target = os.path.join(out, rel)
                os.makedirs(os.path.dirname(target), exist_ok=True)
                shutil.copy2(os.path.join(d, n), target)


def manifest(root, tops=("",), skip=(), mask=False):
    """{path under root: (type, mode, sha256 or link target, mtime_ns)} for each of `tops` (paths
    relative to root), .git and the paths in `skip` left out. With `mask` the root is written @S@
    in contents and link targets, so two sandboxes compare equal."""
    out = {}
    for top in tops:
        for d, dirs, files in os.walk(os.path.join(root, top)):
            dirs[:] = [x for x in dirs if x != ".git"]
            for n in dirs + files:
                p = os.path.join(d, n)
                if p in skip:
                    continue
                st = os.lstat(p)
                rel = os.path.relpath(p, root)
                mode = "%o" % (st.st_mode & 0o7777)
                if stat.S_ISLNK(st.st_mode):
                    target = os.readlink(p)
                    out[rel] = ("l", "", masked(target, root, "@S@") if mask else target, st.st_mtime_ns)
                elif stat.S_ISDIR(st.st_mode):
                    out[rel] = ("d", mode, "", st.st_mtime_ns)
                else:
                    with open(p, "rb") as f:
                        body = f.read()
                    out[rel] = ("f", mode, hashlib.sha256(masked(body, root, "@S@") if mask else body).hexdigest(),
                                st.st_mtime_ns)
    return out


def masked(text, root, to):
    """`text` (str or bytes) with `root` written `to` in every spelling a file or an output holds it in: as is, and on Windows
    also with forward slashes (a ~/.claude.json key), JSON-escaped (doubled backslashes) and in a permission rule's form
    (//c/..., sysutil.rule_path). One spelling on POSIX."""
    forms = {root, root.replace("\\", "/"), root.replace("\\", "\\\\")}
    if root[1:2] == ":":
        forms.add("//" + root[0].lower() + root[2:].replace("\\", "/"))
    forms = sorted(forms, key=len, reverse=True)
    if isinstance(text, bytes):
        forms, to = [f.encode() for f in forms], to.encode()
    for f in forms:
        text = text.replace(f, to)
    return text


def stack_of(home):
    """The stack's folder of the toy HOME `home`, where lib.STACK names it: the one place a toy world spells it."""
    return os.path.join(home, "stack")


def homes(root, home):
    """The two homes of a toy world whose `root` (an engine copy) still holds config/, skills/, credentials/ and data/ as the one-folder
    shape did: config/ and skills/ move to the stack, credentials/ and data/ to the machine folder `<home>/.plasma`, which is
    where lib.STACK and lib.MACHINE name them. What is not there is left out. Returns (stack, machine)."""
    stack, machine = stack_of(home), os.path.join(home, ".plasma")
    for homedir, names in ((stack, ("config", "skills")), (machine, ("credentials", "data"))):
        for n in names:
            src = os.path.join(root, n)
            if os.path.lexists(src):
                os.makedirs(homedir, exist_ok=True)
                shutil.move(src, os.path.join(homedir, n))
    return stack, machine


def installed_settings(home, *roots, hooks=None, **top):
    """home's ~/.claude/settings.json with a SessionStart hook that runs each root's bin/plasma, in
    the form of plasma/hooks.py's USER_HOOKS row, which lib.installed_root() parses. `hooks`
    adds other events, `top` other top-level keys. Returns the file's path."""
    p = os.path.join(home, ".claude", "settings.json")
    groups = [{"hooks": [{"type": "command", "command": "python3 %s/bin/plasma session-start || printf '%%s\\n' x" % r}]}
              for r in roots]
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        json.dump(dict({"hooks": dict({"SessionStart": groups}, **(hooks or {}))}, **top), f)
    return p


# Runs argv[1] as __main__ with io.open and builtins.open (separate names) patched: the first file
# opened for writing whose name starts with PREFIX (any, when None) gets half its text, then the
# process is SIGKILLed, so the write itself dies. os.fdopen goes through io.open too. os.open is
# patched to remember each descriptor's path: a writer that opens by fd (io.open(os.open(...)),
# as lib.write_text's _create does) hands io.open a number, and a filter on str(file) never
# matched it -- the kill never fired, and the test said so only because it checks that it did.
_KILL_MID_WRITE = """import builtins, io, os, runpy, signal, sys
real_open, real_os_open, fd_path = io.open, os.open, {}
def os_open(path, flags, *a, **k):
    fd = real_os_open(path, flags, *a, **k)
    fd_path[fd] = os.fsdecode(path)
    return fd
class HalfThenDie:
    def __init__(self, fh): self.fh = fh
    def __enter__(self): return self
    def __exit__(self, *a): return self.fh.__exit__(*a)
    def __getattr__(self, n): return getattr(self.fh, n)
    def write(self, text):
        self.fh.write(text[:len(text) // 2]); self.fh.flush()
        os.kill(os.getpid(), signal.SIGKILL)
def patched(file, mode="r", *a, **k):
    fh = real_open(file, mode, *a, **k)
    name = fd_path.get(file, "") if isinstance(file, int) else os.fsdecode(file)
    hit = "w" in mode and (PREFIX is None or os.path.basename(name).startswith(PREFIX))
    return HalfThenDie(fh) if hit else fh
io.open = builtins.open = patched
os.open = os_open
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""


def deliberate_kill(where):
    """Say, on stdout, that this test kills a process on purpose (a hang it checks for): `plasma test`'s rerun of a file that a system SIGKILL cut
    (plasma/testgroup.py `killed`) ignores the -9 texts of a file that printed this line. apex's own tests/helpers.py has the same function for
    the plugin's tests, which cannot import this module."""
    print("DELIBERATE-KILL: %s" % where, flush=True)


def kill_mid_write(prefix=None):
    """The `python3 -c` wrapper above, for files whose basename starts with `prefix`. The wrapper SIGKILLs its own child mid-write, on purpose."""
    deliberate_kill("kill_mid_write")
    return "PREFIX = %r\n" % prefix + _KILL_MID_WRITE


def tail(out, n=3):
    return " | ".join(out.strip().splitlines()[-n:])


def not_run(reason):
    """A suite that cannot run on this system says so and exits 77 (neither a pass nor a fail): the feature it tests is kept
    to Linux (or to POSIX), or a tool it drives has no form here."""
    print("NOT RUN, NOT ARMED: " + reason)
    sys.exit(77)


def fake_tool(bin_dir, name, body="#!/bin/sh\n"):
    """An executable `name` in `bin_dir` that shutil.which finds: `body` (a shell script) with mode 755 on POSIX, `name`.cmd (which
    PATHEXT finds; its body is a no-op) on Windows. Returns its path."""
    os.makedirs(bin_dir, exist_ok=True)
    if sys.platform == "win32":
        path = os.path.join(bin_dir, name + ".cmd")
        text = "@exit /b 0\r\n"
    else:
        path = os.path.join(bin_dir, name)
        text = body
    with open(path, "w", newline="") as fh:
        fh.write(text)
    os.chmod(path, 0o755)
    return path


def _sysutil():
    if PLASMA not in sys.path:
        sys.path.insert(0, PLASMA)
    from plasma import sysutil
    return sysutil


def need_symlinks():
    """A suite that makes symbolic links exits 77 where the system refuses them (Windows without Developer Mode); with them on, a
    refusal later is a failure, not a skip."""
    if not _sysutil().can_symlink():
        not_run("this system refuses symbolic links (Windows: turn on Developer Mode in Settings > System > For developers)")


def link_tool(bin_dir, name, target):
    """`name` in `bin_dir` is a symbolic link to the program `target`, which a PATH search finds (`name`.exe on Windows). Returns the
    link's path."""
    os.makedirs(bin_dir, exist_ok=True)
    path = os.path.join(bin_dir, name + (".exe" if sys.platform == "win32" else ""))
    _sysutil().symlink(target, path)
    return path


def link(target, path):
    """A symbolic link `path` to `target`, through sysutil.symlink (the one place that says how to turn Developer Mode on)."""
    _sysutil().symlink(target, path)


def link_dir(target, path):
    """A directory link `path` to `target`: a symlink, or on Windows an NTFS junction (no privilege needed, os.path.islink() is False for it)."""
    if sys.platform == "win32":
        import _winapi
        _winapi.CreateJunction(os.path.abspath(target), path)
    else:
        os.symlink(target, path)
