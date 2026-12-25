#!/usr/bin/env python3
"""install.sh and install.ps1, the scripts a person's own agent runs on a machine that has nothing of plasma (14.5/T1).

Each case runs the script in a toy HOME whose PATH holds only the tools the case gives it (tests/fakebin.py), the engine
cloned from a toy remote (a copy of this checkout) and mise "downloaded" by a fake `curl` (Windows: a stand-in for the
download function) that serves a toy archive. What each case wants:
  - git or Python missing, or a git that is there and does not run: one line, exit 1, nothing written; the line names the
    package manager's command on Linux (never sudo), `xcode-select --install` for git and Homebrew or python.org for Python on
    macOS, `winget install` when winget is there and the download page when it is not on Windows;
  - mise: the archive and its checksum are the system's and the processor's (Linux x64, macOS arm64 and x64, Windows x64), and
    the archive is checked before anything is unpacked (a wrong archive: exit 1, nothing installed); any other pair stops with
    a line that is true for that system;
  - the engine is cloned into ~/.plasma/engine, `plasma` resolves from ~/.local/bin (Linux and macOS a link; Windows plasma.cmd and an
    `sh` wrapper named plasma that tries python3, python and then `py -3`, each with -P), ~/.local/bin is put on PATH (Linux
    ~/.profile and ~/.bashrc, macOS ~/.zshrc alone, Windows the user PATH), `plasma --help` runs in each shell an agent types in, `plasma init` makes ~/stack; a second run changes nothing and says so;
    `plasma skills --apply` leaves plasma (and plasma.cmd) where they are; Windows without Developer Mode stops before cloning;
  - the mise version and the four SHA-256 values are those of .github/workflows/checks.yml: install.sh holds three of them,
    install.ps1 one, and a checksum that a script holds and checks.yml does not is a failure;
  - `git check-ignore -q install.sh install.ps1` exits 1;
  - Option B (D56): every next step the script prints for the agent passes hooks/guard_tool_use.py --project plasma of the
    toy engine (a run, never a shell write into ~/stack or ~/.plasma), and the closing line says other changes in the two
    homes are made with file tools from a session of the plasma project.

install.sh runs where `sh` and the tools of POSIX do; install.ps1 where Windows PowerShell does. A fake `uname` gives the
choices of each system on every system; the whole run of install.sh is the macOS one on a Mac and the Linux one elsewhere. What cannot run here
prints NOT RUN, NOT ARMED and the exit code is 77 only when nothing at all ran.

Red before the scripts (today):
  FAIL install.sh exists -- not found
  FAIL git check-ignore -q install.sh install.ps1 exits 1 -- got 0 (.gitignore:7:/*)
Red on the install.sh that was Linux-only and only looked git up:
  FAIL install.sh on Darwin arm64 fetches the pinned release archive -- got [], want ['https://github.com/jdx/mise/releases/...macos-arm64.tar.gz']
  FAIL install.sh on Linux x86_64 with a git that does not run: nothing written (it said `installed mise v2026.12.6 into ~/.local/bin`)
  FAIL install.sh on macOS, first run: ~/.zshrc holds the PATH line once -- got 0, want 1
Red against variants (each seen failing):
  one macOS checksum changed in install.sh: FAIL install.sh pins checks.yml's mise version and SHA-256 values, FAIL install.sh holds no SHA-256 but those
  a script without the Developer Mode check: FAIL install.ps1 Developer Mode off: want exit 1 naming Developer Mode, got 0
  a script that does not check the archive: FAIL install.sh wrong archive: want exit 1 on a wrong SHA-256, got 0
  ~/.plasma/engine/bin on PATH instead of the wrapper: FAIL Git Bash `plasma --help` exits 127 or fails on python3
  a closing step `cp ~/.plasma/engine/examples/plasma.json ~/stack/config/plasma.json`: FAIL next step refused by K4 for the plasma project
"""
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import threading
import zipfile
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fakebin  # noqa: E402
import sandbox  # noqa: E402

PLASMA = sandbox.PLASMA
WINDOWS = os.name == "nt"
SH_SCRIPT = os.path.join(PLASMA, "install.sh")
PS_SCRIPT = os.path.join(PLASMA, "install.ps1")
CHECKS = os.path.join(PLASMA, ".github", "workflows", "checks.yml")
SH = shutil.which("sh")
PS = shutil.which("powershell") or shutil.which("pwsh") if WINDOWS else None
GIT = shutil.which("git")
failures = []
notrun = []
looked = [0]
lock = threading.Lock()  # the cases of install.ps1 run in threads


def check(label, ok, detail=""):
    with lock:
        looked[0] += 1
    if not ok:
        failures.append("%s%s" % (label, " -- " + detail if detail else ""))


def want(label, got, expected):
    check(label, got == expected, "got %r, want %r" % (got, expected))


def read(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def lines_of(text):
    return [l for l in text.splitlines() if l.strip()]


# ---------------------------------------------------------------- the pin: checks.yml, install.sh, install.ps1
def pins():
    """The mise versions of checks.yml and {archive: SHA-256}, the archive read from the comment line above each checksum."""
    yml = read(CHECKS)
    versions = set(re.findall(r"MISE_VERSION: (v\S+)", yml))
    shas = dict(re.findall(r"mise-<version>-([\w-]+)\.(?:tar\.gz|zip)\b[^\n]*\n\s+MISE_SHA256\w*: ([0-9a-f]{64})\b", yml))
    return versions, shas


def script_pins():
    """{script: (version, {archive: SHA-256})}; a script that is not there reads as None."""
    out = {}
    for name, path, ver, sha in (("install.sh", SH_SCRIPT, r'^MISE_VERSION="(v[^"]+)"', r'^MISE_SHA256_(\w+)="([0-9a-f]{64})"'),
                                 ("install.ps1", PS_SCRIPT, r"^\$MiseVersion = '(v[^']+)'", r"^\$Mise(Sha256) = '([0-9a-f]{64})'")):
        if not os.path.exists(path):
            out[name] = None
            continue
        text = read(path)
        v = re.search(ver, text, re.M)
        out[name] = (v and v.group(1), {"windows-x64" if k == "Sha256" else k.lower().replace("_", "-"): s for k, s in re.findall(sha, text, re.M)})
    return out


def test_pins():
    versions, shas = pins()
    check("checks.yml names one mise version and the SHA-256 of each archive", len(versions) == 1 and sorted(shas) == ["linux-x64", "macos-arm64", "macos-x64", "windows-x64"],
          "got %r %r" % (versions, shas))
    got = script_pins()
    for name, path, archives in (("install.sh", SH_SCRIPT, ("linux-x64", "macos-arm64", "macos-x64")), ("install.ps1", PS_SCRIPT, ("windows-x64",))):
        want("%s pins checks.yml's mise version and SHA-256 values" % name, got[name], (next(iter(versions), None), {a: shas.get(a) for a in archives}))
        # by value too: a checksum under a name script_pins does not know would be compared with nothing
        held = re.findall(r"\b[0-9a-f]{64}\b", read(path)) if os.path.exists(path) else []
        want("%s holds no SHA-256 but those" % name, sorted(held), sorted(str(shas.get(a)) for a in archives))


def test_not_ignored():
    for name in ("install.sh", "install.ps1"):  # `-q` takes one path: with two, git exits 128
        r = subprocess.run(["git", "check-ignore", "-q", name], cwd=PLASMA, capture_output=True, text=True, env=dict(os.environ, **sandbox.GIT_ENV))
        if r.returncode == 128:
            notrun.append("git check-ignore: this is not a git checkout")
            return
        want("git check-ignore -q %s exits 1 (not ignored)" % name, r.returncode, 1)
    want("install.sh and install.ps1 exist", (os.path.exists(SH_SCRIPT), os.path.exists(PS_SCRIPT)), (True, True))


# ---------------------------------------------------------------- the toy remote and the toy archive
_remote = []


def toy_remote():
    """A git repository holding a copy of this checkout: what the scripts clone as the engine's default branch."""
    if _remote:
        return _remote[0]
    base = sandbox.mkdtemp("install-remote-")
    root = os.path.join(base, "engine")
    sandbox.copy_engine(root)
    sandbox.git(root, "init", "-q")
    sandbox.git(root, "add", "-A")
    sandbox.git(root, "update-index", "--chmod=+x", "bin/plasma")
    sandbox.git(root, "commit", "-q", "-m", "engine")
    _remote.append(root)
    return root


def mise_archive(dst, windows):
    """A toy mise release archive at dst; returns its SHA-256."""
    body = b"#!/bin/sh\necho 2026.12.6 linux-x64\n"
    if windows:
        with zipfile.ZipFile(dst, "w") as z:
            z.writestr("mise/bin/mise.exe", b"MZ toy")
    else:
        with tarfile.open(dst, "w:gz") as t:
            info = tarfile.TarInfo("mise/bin/mise")
            info.size, info.mode = len(body), 0o755
            t.addfile(info, io.BytesIO(body))
    with open(dst, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def with_pin(new_sha, dst):
    """A copy of install.sh whose every pinned SHA-256 is `new_sha`: the toy archive cannot have the real release's hash."""
    text, n = re.subn(r"\b[0-9a-f]{64}\b", new_sha, read(SH_SCRIPT))
    check("install.sh holds a SHA-256 to replace", n > 0, "found none")
    with open(dst, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    return dst


# ---------------------------------------------------------------- install.sh
# gzip: GNU tar runs it as a child for `tar xzf`; on Linux the toy PATH holds only these links, so without it the unpack fails
# (red in CI shard 1/4: "tar (child): gzip: Cannot exec: No such file or directory", "install.sh: could not unpack the mise archive").
# On Windows the toy PATH is the tools' folders, which hold gzip anyway, so the failure cannot be reproduced there.
SH_TOOLS = ("sh", "uname", "mkdir", "ln", "rm", "mv", "cp", "cat", "grep", "sed", "tr", "dirname", "basename", "sha256sum", "shasum",
            "tar", "gzip", "chmod", "touch", "head", "readlink", "env", "mktemp", "wc", "cut", "id", "python3", "git")
FAKE_CURL = """import os, shutil, sys
a = sys.argv[1:]
with open(os.environ["FAKE_CURL_LOG"], "a") as fh:
    fh.write(a[-1] + "\\n")
if os.environ.get("FAKE_ARCHIVE"):
    shutil.copy(os.environ["FAKE_ARCHIVE"], a[a.index("-o") + 1])
else:
    open(a[a.index("-o") + 1], "w").write("not an archive\\n")
"""
FAKE_UNAME = """import os, sys
print(os.environ["FAKE_UNAME"].split()["-m" in sys.argv])
"""


def sh_fake(bin_dir, name, source):
    """A command `name` that a POSIX shell runs, Git Bash on Windows included (fakebin.script's .cmd is not one): an `sh` wrapper over
    a Python program."""
    py = os.path.join(bin_dir, name + ".py")
    with open(py, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(source)
    sh_exec(bin_dir, name, '"%s"' % py.replace("\\", "/"))


def sh_exec(bin_dir, name, tail=""):
    """`name` in bin_dir: an `sh` script that runs this interpreter on `tail` and the arguments."""
    wrapper = os.path.join(bin_dir, name)
    with open(wrapper, "w", encoding="utf-8", newline="\n") as fh:
        fh.write('#!/bin/sh\nexec "%s" %s "$@"\n' % (sys.executable.replace("\\", "/"), tail))
    os.chmod(wrapper, 0o755)


class ShWorld:
    """A toy HOME and a PATH of only the given tools. `uname` is a fake when the case names a system and processor, else the
    machine's own; Git Bash reports MINGW, so on Windows it is always a fake, that says Linux x86_64 by default, and python3 a wrapper over this interpreter (a stock Windows has none): that runs install.sh's Linux path there."""

    def __init__(self, tag, tools=SH_TOOLS, uname="", extra=()):
        self.top = sandbox.mkdtemp("install-%s-" % tag)
        self.home = os.path.join(self.top, "home")
        self.bin = os.path.join(self.top, "bin")
        self.tmp = os.path.join(self.top, "tmp")
        self.log = os.path.join(self.top, "curl.log")
        for d in (self.home, self.tmp):
            os.makedirs(d)
        fake = ("uname",) if WINDOWS or uname else ()
        have = [t for t in tools if t not in fake and not (WINDOWS and t == "python3") and shutil.which(t)]
        path = fakebin.path_with(self.bin, tuple(have))
        sh_fake(self.bin, "curl", FAKE_CURL)
        if fake:
            sh_fake(self.bin, "uname", FAKE_UNAME)
        if WINDOWS and "python3" in tools:
            sh_exec(self.bin, "python3")
        for name, source in dict(extra).items():
            sh_fake(self.bin, name, source)
        self.env = sandbox.bare_env(self.home, self.tmp, PATH=path, PLASMA_INSTALL_REPO=toy_remote(), FAKE_CURL_LOG=self.log,
                                    GIT_TERMINAL_PROMPT="0", MSYS="winsymlinks:nativestrict", FAKE_UNAME=uname or "Linux x86_64")

    def run(self, *args, script=SH_SCRIPT, archive=None):
        env = dict(self.env)
        if archive:
            env["FAKE_ARCHIVE"] = archive
        r = subprocess.run([SH, script] + list(args), cwd=self.top, env=env, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=900)
        return r.returncode, r.stdout + r.stderr

    def path(self, *parts):
        return os.path.join(self.home, *parts)

    def untouched(self):
        return not os.listdir(self.home)


def one_line_stop(label, world, out, rc, *needles, forbid=("sudo",)):
    want(label + ": exit code", rc, 1)
    check(label + ": one line", len(lines_of(out)) == 1, "got %r" % out)
    for n in needles:
        check(label + ": the line names %r" % n, n in out, "got %r" % out)
    for n in forbid:
        check(label + ": the line has no %r" % n, n not in out, "got %r" % out)
    check(label + ": nothing written", world.untouched())


def next_steps(out):
    """The commands the closing lines give the agent: every line that starts with two spaces, with its placeholders filled."""
    steps = [m.group(1) for m in re.finditer(r"^  (\S.*?)\s*$", out[out.rfind("next steps"):], re.M)]
    return [s.replace("<owner>", "acme").replace("<profile>", "work").replace("<dir>", "/tmp/app") for s in steps]


def guard_rc(world, cmd):
    """The exit code of the toy engine's K4 guard, run as the plasma project, for the Bash command `cmd`: 0 passes, 2 refuses."""
    engine = world.path(".plasma", "engine")
    env = dict(world.env, CLAUDE_PROJECT_DIR=engine, PLASMA_GUARD_LOG_DIR=os.path.join(world.top, "guardlog"))
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": engine})
    r = subprocess.run([sys.executable, os.path.join(engine, "hooks", "guard_tool_use.py"), "--project", "plasma"], input=payload.encode(),
                       env=env, capture_output=True, timeout=60)
    return r.returncode, r.stderr.decode("utf-8", "replace")


def check_option_b(label, world, out):
    """Option B (D56): the agent's next steps are runs of plasma that the guard passes; the last line names the file tools."""
    guard_dir = world.path(".plasma", "engine")
    sandbox_stack = sandbox.stack_of(world.home)
    os.makedirs(os.path.join(sandbox_stack, "config", "guard"), exist_ok=True)
    with open(os.path.join(sandbox_stack, "config", "guard", "plasma.json"), "w", encoding="utf-8") as fh:
        json.dump({"_doc": "toy", "secret_paths": [], "harness_paths": []}, fh)
    steps = next_steps(out)
    want(label + ": the next steps", [" ".join(s.split(" ")[:2]) for s in steps], ["plasma plugin", "plasma project", "plasma doctor"])
    for s in steps:
        rc, err = guard_rc(world, s)
        check(label + ": next step `%s` passes K4 as the plasma project" % s, rc == 0, "rc %s: %s" % (rc, err.strip()[:200]))
        check(label + ": next step `%s` is no shell write" % s, not re.search(r"[<>]|\b(cp|mv|tee|rm|sed|touch|mkdir)\b", s))
    bad = "cp ~/.plasma/engine/examples/plasma.json ~/stack/config/plasma.json"
    rc, _ = guard_rc(world, bad)
    check(label + ": control: `%s` is refused by K4" % bad, rc == 2, "rc %s" % rc)
    last = lines_of(out)[-1] if lines_of(out) else ""
    for n in ("file tools", "plasma project", "~/.plasma/engine"):
        check(label + ": the closing line names %r" % n, n in last, "got %r" % last)
    check(label + ": guard folder is the toy engine", os.path.isfile(os.path.join(guard_dir, "hooks", "guard_tool_use.py")))


def test_sh_systems():
    """What install.sh chooses for each system and processor, and what it says when a tool is missing there, through a fake `uname`."""
    versions, shas = pins()
    for uname, archive in (("Linux x86_64", "linux-x64"), ("Darwin arm64", "macos-arm64"), ("Darwin x86_64", "macos-x64")):
        # the fake curl serves a wrong archive: the checksum stops it before anything is unpacked, and the line names the pin compared
        w = ShWorld("pick", uname=uname)
        rc, out = w.run()
        one_line_stop("install.sh on %s, a wrong archive" % uname, w, out, rc, "want %s " % shas.get(archive))
        version = next(iter(versions), "?")
        want("install.sh on %s fetches the pinned release archive" % uname, lines_of(read(w.log)) if os.path.exists(w.log) else [],
             ["https://github.com/jdx/mise/releases/download/%s/mise-%s-%s.tar.gz" % (version, version, archive)])
    for uname, needles in (("Linux aarch64", ("Linux", "x64 only", "aarch64")), ("Darwin ppc", ("macOS", "arm64 and x64", "ppc")),
                           ("FreeBSD amd64", ("Linux and macOS", "FreeBSD"))):
        w = ShWorld("other", uname=uname)
        rc, out = w.run()
        one_line_stop("install.sh on %s" % uname, w, out, rc, *needles)
    nogit = [t for t in SH_TOOLS if t != "git"]
    nopy = [t for t in SH_TOOLS if t != "python3"]
    # what Apple's /usr/bin/git answers without the Command Line Tools (seen on a runner with them moved away): there, but exit 1
    stub = "import sys\nsys.exit('xcode-select: note: No developer tools were found, requesting install.')\n"
    for label, uname, tools, extra, needle in (
            ("without git", "Linux x86_64", nogit, {"apt-get": ""}, "apt install git"),
            ("with a git that does not run", "Linux x86_64", nogit, {"apt-get": "", "git": stub}, "apt install git"),
            ("with a git that does not run", "Darwin arm64", nogit, {"git": stub}, "xcode-select --install"),
            ("without python3", "Linux x86_64", nopy, {"dnf": ""}, "dnf install python3"),
            ("without python3, Homebrew there", "Darwin arm64", nopy, {"brew": ""}, "brew install python3"),
            ("without python3 or Homebrew", "Darwin arm64", nopy, {}, "https://www.python.org/downloads/")):
        w = ShWorld("missing", tools=tools, uname=uname, extra=extra)
        archive = os.path.join(w.top, "mise.tar.gz")  # the right one: only the missing tool can stop the run
        script = with_pin(mise_archive(archive, windows=False), os.path.join(w.top, "install.sh"))
        rc, out = w.run(script=script, archive=archive)
        one_line_stop("install.sh on %s %s" % (uname, label), w, out, rc, needle)
    # shasum where sha256sum is missing; on Windows the toy PATH holds Git Bash's whole folder, so sha256sum cannot be taken out
    if WINDOWS or not shutil.which("shasum"):
        notrun.append("install.sh without sha256sum: %s" % ("the toy PATH always holds it on Windows" if WINDOWS else "no shasum on this machine"))
    else:
        w = ShWorld("shasum", tools=[t for t in SH_TOOLS if t != "sha256sum"], uname="Darwin arm64")
        rc, out = w.run()
        one_line_stop("install.sh without sha256sum", w, out, rc, "SHA-256 is %s," % hashlib.sha256(b"not an archive\n").hexdigest())


# A Python before 3.11: it runs every program and exits with an error on -P.
OLD_PYTHON = "import sys\nsys.exit(2 if '-P' in sys.argv else 0)\n"


def planted_tarfile(label, world):
    """Puts a `tarfile.py` in the folder the installer runs from; returns the file it writes when a Python there imports it. The control:
    a Python started there without -P does."""
    with open(os.path.join(world.top, "tarfile.py"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write('open("tarfile-ran", "w").close()\ndata_filter = None\n')
    marker = os.path.join(world.top, "tarfile-ran")
    subprocess.run([sys.executable, "-c", "import tarfile"], cwd=world.top, env=world.env, timeout=60)
    check(label + ": control: a Python started there without -P runs it", os.path.exists(marker))
    if os.path.exists(marker):
        os.remove(marker)
    return marker


def test_sh_probe():
    """The Python probe of install.sh imports nothing from the folder it runs from, and a Python that does not know -P is too old.
    Seen failing on the probe without -P: "FAIL install.sh, a tarfile.py in the folder it runs from: not run -- the probe ran it" and
    "FAIL install.sh with a Python that does not know -P: the line names 'Python 3.11.4 or newer is missing: ...' -- got 'install.sh: mise archive: ...'"."""
    label = "install.sh, a tarfile.py in the folder it runs from"
    w = ShWorld("probe")
    marker = planted_tarfile(label, w)
    rc, out = w.run()
    # the wrong archive stops the run, and only a run that passed the probe gets that far
    one_line_stop(label + ": past the probe", w, out, rc, "mise archive: SHA-256")
    check(label + ": not run", not os.path.exists(marker), "the probe ran it")
    w = ShWorld("oldpy", tools=[t for t in SH_TOOLS if t != "python3"], uname="Linux x86_64", extra={"apt-get": "", "python3": OLD_PYTHON})
    rc, out = w.run()
    one_line_stop("install.sh with a Python that does not know -P", w, out, rc, "Python 3.11.4 or newer is missing: run `apt install python3`")


def test_sh_stop_names_the_way():
    """A run that stops at a failing plasma init, or plasma doctor on a rerun, says how a session without ~/.local/bin on PATH reaches plasma.
    Seen failing when only the end of a finished run said it: "FAIL install.sh, plasma init fails: says once how this session reaches plasma
    -- got 0, want 1", and the same for "plasma doctor fails on a rerun"."""
    w = ShWorld("stops", extra={"mise": ""})
    for label, args, stopped in (("plasma init fails", ("--from", os.path.join(w.top, "no-such-repo")), "plasma init failed"),
                                 ("plasma doctor fails on a rerun", (), "plasma doctor fails")):
        rc, out = w.run(*args)
        check("install.sh, %s: exit 1 naming it" % label, rc == 1 and stopped in out, "got %s %r" % (rc, out[-400:]))
        want("install.sh, %s: says once how this session reaches plasma" % label, out.count("run it by its path: ~/.local/bin/plasma"), 1)
        os.makedirs(w.path("stack", "config"), exist_ok=True)
        with open(w.path("stack", "config", "plasma.json"), "w", encoding="utf-8") as fh:
            fh.write("not JSON")  # the stack the rerun finds, which plasma doctor refuses


def test_sh_macos_shell_file():
    """On macOS the PATH line goes into ~/.zshrc alone, made when missing; a second run keeps it."""
    w = ShWorld("zshrc", uname="Darwin arm64")
    with open(w.path(".bashrc"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# the person's own\n")
    archive = os.path.join(w.top, "mise.tar.gz")
    script = with_pin(mise_archive(archive, windows=False), os.path.join(w.top, "install.sh"))
    for run in ("first", "second"):
        rc, out = w.run(script=script, archive=archive)
        want("install.sh on macOS, %s run: exit code (%s)" % (run, out[-300:]), rc, 0)
        zshrc = read(w.path(".zshrc")) if os.path.exists(w.path(".zshrc")) else ""
        want("install.sh on macOS, %s run: ~/.zshrc holds the PATH line once" % run, zshrc.count('\nexport PATH="$HOME/.local/bin:$PATH"\n'), 1)
        check("install.sh on macOS, %s run: ~/.bashrc and ~/.profile are left alone" % run,
              read(w.path(".bashrc")) == "# the person's own\n" and not os.path.lexists(w.path(".profile")))
    check("install.sh on macOS, second run says nothing changed", "nothing changed" in out, out[-300:])


def test_sh():
    # the whole run, from a copy of the script whose pin is the toy archive's
    w = ShWorld("full")
    archive = os.path.join(w.top, "mise.tar.gz")
    script = with_pin(mise_archive(archive, windows=False), os.path.join(w.top, "install.sh"))
    person, made = (".zshrc", ()) if sys.platform == "darwin" else (".bashrc", (".profile",))
    with open(w.path(person), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# the person's own\n")
    rc, out = w.run(script=script, archive=archive)
    want("install.sh: exit code (%s)" % out[-400:], rc, 0)
    # an interactive bash reads ~/.bashrc and no ~/.profile, and the agent that ran the script keeps its PATH until it restarts.
    # Seen failing before: "FAIL install.sh: ~/.local/bin is put on PATH in ~/.bashrc too" and "... says how this session reaches plasma".
    rc_text = read(w.path(person))
    check("install.sh: ~/.local/bin is put on PATH in ~/%s, after the person's own lines" % person, rc_text.startswith("# the person's own\n") and ".local/bin" in rc_text, rc_text)
    check("install.sh: says how this session reaches plasma before a restart", "run it by its path: ~/.local/bin/plasma" in out, out[-500:])
    engine = w.path(".plasma", "engine")
    check("install.sh: the engine is cloned at ~/.plasma/engine", os.path.isfile(os.path.join(engine, "bin", "plasma")) and os.path.isdir(os.path.join(engine, ".git")))
    link = w.path(".local", "bin", "plasma")
    check("install.sh: ~/.local/bin/plasma is a link to the engine's bin/plasma", os.path.islink(link) and os.path.realpath(link) == os.path.realpath(os.path.join(engine, "bin", "plasma")))
    check("install.sh: mise is in ~/.local/bin", os.path.isfile(w.path(".local", "bin", "mise")))
    check("install.sh: the stack is made at ~/stack", os.path.isfile(os.path.join(sandbox.stack_of(w.home), "config", "plasma.json")))
    want("install.sh: the shell files it made", tuple(n for n in (".profile", ".bashrc", ".zshrc") if n != person and os.path.exists(w.path(n))), made)
    for name in made:
        check("install.sh: ~/.local/bin is put on PATH in ~/%s" % name, ".local/bin" in read(w.path(name)))
    for script_path in (SH_SCRIPT, PS_SCRIPT):
        code = [l for l in read(script_path).splitlines() if not l.lstrip().startswith("#")] if os.path.exists(script_path) else []
        check("%s does not install Claude Code" % os.path.basename(script_path), not any("claude" in l.lower() for l in code))
    check_option_b("install.sh", w, out)
    # a second run changes nothing and says so
    # plasma doctor, which the second run ends with, appends to ~/.plasma/logs: that is its journal, not a change of the setup
    skip = (w.path(".plasma", "state"), w.path(".plasma", "logs"), w.path(".plasma", "logs", "alerts.jsonl"))
    before = sandbox.manifest(w.home, skip=skip, mask=True)
    rc2, out2 = w.run(script=script, archive=archive)
    want("install.sh second run: exit code (%s)" % out2[-300:], rc2, 0)
    check("install.sh second run says nothing changed", "nothing changed" in out2, "got %r" % out2[-300:])
    after = sandbox.manifest(w.home, skip=skip, mask=True)
    check("install.sh second run: no file of the home differs", before == after, "differs: %s" % sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))[:5])
    # a stack whose setup is broken is not "already installed": the run ends with plasma doctor's verdict (#462). Red before:
    # "FAIL install.sh third run, a FAIL in plasma doctor: exit 0 ... nothing changed: plasma is already installed".
    secrets = w.path(".plasma", "credentials", "secrets.json")
    if os.path.exists(secrets):
        os.remove(secrets)
        rc3, out3 = w.run(script=script, archive=archive)
        check("install.sh third run, a FAIL in plasma doctor: exit non-zero (%s)" % out3[-300:], rc3 != 0 and "plasma doctor fails" in out3, "got %s" % rc3)
        check("install.sh third run, a FAIL in plasma doctor: no claim that all is well", "plasma is already installed" not in out3 and "next steps" not in out3,
              " | ".join(l for l in out3.splitlines() if "plasma is already installed" in l or "next steps" in l))
    else:
        check("install.sh: the toy world has credentials/secrets.json (control for the third run)", False, "no file at %s" % secrets)
    # plasma skills --apply writes plugin shims into ~/.local/bin and leaves plasma alone
    r = subprocess.run([SH, "-c", "plasma skills --apply"], env=dict(w.env, PATH=os.pathsep.join([os.path.dirname(link), w.env["PATH"]])), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    check("install.sh: `plasma skills --apply` runs through the link (rc %s)" % r.returncode, r.returncode == 0, (r.stdout + r.stderr)[-300:])
    check("install.sh: `plasma skills --apply` leaves the plasma link in place", os.path.islink(link))


def test_sh_kept_mise():
    """#472: a mise that is already there is kept, and a version other than the pin is said so (the pin was not applied).
    Each case puts a fake mise on PATH (and/or in ~/.local/bin), runs install.sh and reads the lines it prints.
    Seen failing on master's install.sh: no note at all (it printed only `mise is already installed (...), kept`), and on the
    first draft of the note (`mise --version || bin/mise --version | head -n 1`: `|` binds tighter than `||`, and a substring
    match): the multi-line, broken-PATH-mise and pin-as-prefix cases."""
    pin = next(iter(pins()[0]), "v0")
    bare = pin.lstrip("v")
    older = "2026.12.0"
    longer = bare + "0"  # the pin as a prefix of another version: a substring match would take it for the pin

    def case(label, path_mise, bin_mise, want_note, want_in=(), want_not_in=()):
        w = ShWorld("mise")
        for where, body in ((w.bin, path_mise), (w.path(".local", "bin"), bin_mise)):
            if body is None:
                continue
            os.makedirs(where, exist_ok=True)
            with open(os.path.join(where, "mise"), "w", encoding="utf-8", newline="\n") as fh:
                fh.write("#!/bin/sh\n" + body)
            os.chmod(os.path.join(where, "mise"), 0o755)
        rc, out = w.run()
        want("install.sh kept mise, %s: exit code" % label, rc, 0)
        notes = [l for l in lines_of(out) if "note:" in l]
        check("install.sh kept mise, %s: %s" % (label, "one note, naming the pin" if want_note else "no note"),
              (len(notes) == 1 and pin in notes[0]) if want_note else not notes, "got %r" % out[:600])
        for n in want_in:
            check("install.sh kept mise, %s: the note names %r" % (label, n), any(n in l for l in notes), "got %r" % notes)
        for n in want_not_in:
            check("install.sh kept mise, %s: the output does not name %r" % (label, n), n not in out, "got %r" % out[:600])

    one = lambda v: "echo '%s linux-x64'\n" % v
    case("older, one line", one(older), None, True, want_in=(older,))
    case("older, multi-line with an update banner naming the pin", "echo '%s linux-x64'\necho 'update available: %s'\n" % (older, bare), None, True,
         want_in=(older,), want_not_in=("update available",))
    case("the pin, with an extra line", "echo '%s linux-x64'\necho 'extra line'\n" % bare, None, False, want_not_in=("extra line",))
    case("the pin", one(bare), None, False)
    case("pin as a prefix (%s vs %s)" % (bare, longer), one(longer), None, True, want_in=(longer,))
    # a PATH mise that fails: the kept binary is still the PATH one, so the note must not borrow ~/.local/bin/mise's version
    case("broken PATH mise, good ~/.local/bin/mise", "exit 1\n", one(bare), True, want_in=("unknown",))


# ---------------------------------------------------------------- install.ps1 (Windows)
# Every case that runs Install-Plasma stubs what reaches past the toy home: the user PATH in the registry (Save-UserPath, Get-UserPath)
# and the host's Smart App Control state, which decides whether mise is fetched at all. A case's own body overrides these. PR 458 review
# (Neon): the badsum case stubbed neither, so on a host with Smart App Control on it skipped the checksum, ran to the end and wrote its
# temp folder into the real HKCU Path.
PS_PREAMBLE = """. '%(script)s' -Source
function Save-UserPath($dir) {}
function Get-UserPath { '' }
function Get-SmartAppControl { 0 }
"""


def real_user_path():
    """The real HKCU Path value and its type (Windows), or None."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            return winreg.QueryValueEx(k, "Path")
    except (ImportError, OSError):
        return None


def restore_user_path(saved):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, "Path", 0, saved[1], saved[0])


class PsWorld:
    def __init__(self, tag, git=True, python=True, winget=False):
        self.top = sandbox.mkdtemp("install-ps-%s-" % tag)
        self.home = os.path.join(self.top, "home")
        self.bin = os.path.join(self.top, "bin")
        self.tmp = os.path.join(self.top, "tmp")
        self.log = os.path.join(self.top, "dl.log")
        for d in (self.home, self.tmp, self.bin):
            os.makedirs(d)
        system = os.environ.get("SystemRoot", r"C:\Windows")
        dirs = [self.bin, os.path.join(system, "System32"), os.path.join(system, "System32", "WindowsPowerShell", "v1.0")]
        self.git_root = None
        if git:
            exe = shutil.which("git")
            self.git_root = os.path.dirname(os.path.dirname(exe))
            self.bash = None
            up = os.path.dirname(exe)
            for _ in range(4):  # the same walk as install.ps1's Find-GitBash: Git for Windows (bin) or MSYS2 (usr\\bin)
                for rel in (("bin",), ("usr", "bin")):
                    if self.bash is None and os.path.exists(os.path.join(up, *rel, "bash.exe")):
                        self.bash = os.path.join(up, *rel, "bash.exe")
                up = os.path.dirname(up)
            dirs += [os.path.dirname(exe)] + ([os.path.dirname(self.bash)] if self.bash else [])
        if python:
            dirs.append(os.path.dirname(sys.executable))
        if winget:
            fakebin.script(self.bin, "winget", "")
        self.env = sandbox.bare_env(self.home, self.tmp, PATH=os.pathsep.join(dirs), PLASMA_INSTALL_REPO=toy_remote(),
                                    GIT_TERMINAL_PROMPT="0", PROCESSOR_ARCHITECTURE="AMD64")
        self.env["SYSTEMROOT"] = system
        for var in ("PATHEXT", "COMSPEC", "WINDIR"):  # a Windows program needs them to find .exe and .cmd files and to run a batch file
            if var in os.environ:
                self.env[var] = os.environ[var]

    def path(self, *parts):
        return os.path.join(self.home, *parts)

    def untouched(self):
        return not os.path.lexists(self.path(".local")) and not os.path.lexists(self.path(".plasma")) and not os.path.lexists(self.path("stack"))

    def run(self, body="", args=(), script=PS_SCRIPT, env=None, source=False):
        """Runs the script, or with `source` dot-sources it, runs `body` (overrides of its functions) and then Install-Plasma."""
        if source:
            driver = os.path.join(self.top, "driver.ps1")
            with open(driver, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(PS_PREAMBLE % {"script": script} + body + "\nInstall-Plasma @args\n")
            script, args = driver, ()
        r = subprocess.run([PS, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", script] + list(args), cwd=self.top,
                           env=env or self.env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
        return r.returncode, r.stdout + r.stderr


def git_bash(world):
    return world.bash


def test_ps():
    if not os.path.exists(PS_SCRIPT):
        check("install.ps1 exists", False, "not found")
        return
    if not (WINDOWS and PS and GIT):
        notrun.append("install.ps1: Windows PowerShell and Git for Windows are needed")
        return
    saved = real_user_path()
    try:
        # Each group has toy homes of its own. On a CI runner every start of PowerShell indexes the runner's modules, about 20 s of one core,
        # and one after another these cases took most of the Windows job's time: three groups run at once.
        toy_remote()  # made once, before the groups that share it
        with ThreadPoolExecutor(max_workers=3) as pool:
            for done in [pool.submit(group) for group in (ps_missing, ps_full, ps_stops, ps_refusals, ps_probe)]:
                crash = done.exception()
                if crash:  # each one is said, and the other groups still run
                    failures.append("the suite crashed: %s: %s" % (type(crash).__name__, crash))
    finally:
        # control: no case may change the real user PATH; one that did is a FAIL, and the value is put back
        after = real_user_path()
        check("install.ps1 cases leave the real user PATH as it was", after == saved,
              "new entries: %s" % sorted(set((after or ("",))[0].split(";")) - set((saved or ("",))[0].split(";"))))
        if saved is not None and after != saved:
            restore_user_path(saved)


def ps_probe():
    """Test-Python311 alone, on the cases of test_sh_probe: `exit` ends the driver before Install-Plasma.
    Seen failing on the probe without -P: "FAIL install.ps1, a tarfile.py in the folder it runs from: not run -- the probe ran it" and
    "FAIL install.ps1 with a Python that does not know -P: the probe -- got (0, 'probe: True'), want (0, 'probe: False')"."""
    body = '"probe: $(Test-Python311)"\nexit 0\n'
    label = "install.ps1, a tarfile.py in the folder it runs from"
    w = PsWorld("probe")
    marker = planted_tarfile(label, w)
    rc, out = w.run(body, source=True)
    want(label + ": the probe", (rc, out.strip()), (0, "probe: True"))
    check(label + ": not run", not os.path.exists(marker), "the probe ran it")
    w = PsWorld("oldpy", python=False)
    fakebin.script(w.bin, "python", OLD_PYTHON)
    rc, out = w.run(body, source=True)
    want("install.ps1 with a Python that does not know -P: the probe", (rc, out.strip()), (0, "probe: False"))


def ps_missing():
    """A tool or a system that install.ps1 cannot do without."""
    w = PsWorld("nogit", git=False, python=True)
    rc, out = w.run()
    one_line_stop("install.ps1 without git or winget", w, out, rc, "https://git-scm.com/download/win", forbid=("winget",))
    w = PsWorld("nogit-winget", git=False, python=True, winget=True)
    rc, out = w.run()
    one_line_stop("install.ps1 without git, winget there", w, out, rc, "winget install --id Git.Git -e", forbid=())
    w = PsWorld("nopy", python=False)
    rc, out = w.run()
    one_line_stop("install.ps1 without python or winget", w, out, rc, "https://www.python.org/downloads/", forbid=("winget",))
    w = PsWorld("nopy-winget", python=False, winget=True)
    rc, out = w.run()
    one_line_stop("install.ps1 without python, winget there", w, out, rc, "winget install --id Python.Python.3.12 -e", forbid=())
    w = PsWorld("arm")
    rc, out = w.run(env=dict(w.env, PROCESSOR_ARCHITECTURE="ARM64", PROCESSOR_ARCHITEW6432="ARM64"))
    one_line_stop("install.ps1 on ARM64", w, out, rc, "x64", forbid=())


def ps_stops():
    """Developer Mode off, a wrong archive, Smart App Control on."""
    # Developer Mode off: stops before cloning with the line that turns it on
    w = PsWorld("devmode")
    rc, out = w.run("function Test-DeveloperMode { $false }", source=True)
    check("install.ps1 Developer Mode off: want exit 1 naming Developer Mode, got %s %r" % (rc, out[-200:]), rc == 1 and "Developer Mode" in out)
    check("install.ps1 Developer Mode off: nothing cloned", not os.path.lexists(w.path(".plasma", "engine")))
    # a wrong archive
    wrong = os.path.join(w.top, "wrong.zip")
    with open(wrong, "w") as fh:
        fh.write("not an archive")
    w = PsWorld("badsum")
    body = ("function Get-Download($url, $out) { Add-Content '%s' $url; Copy-Item '%s' $out }\n" % (w.log, wrong))
    rc, out = w.run(body, source=True)
    check("install.ps1 wrong archive: want exit 1 on a wrong SHA-256, got %s %r" % (rc, out[-200:]), rc == 1 and "SHA-256" in out)
    check("install.ps1 wrong archive: nothing installed", not os.path.lexists(w.path(".local", "bin", "mise.exe")) and not os.path.lexists(w.path(".plasma")))
    # #454: Smart App Control on blocks mise.exe (not signed): the install leaves mise out, says why, and goes on; nothing is downloaded.
    # Seen failing before the check existed: "FAIL install.ps1 Smart App Control on: ... rc 0, mise.exe there=True, downloads=[mise url]".
    w = PsWorld("sac")
    archive = os.path.join(w.top, "mise.zip")
    sha = mise_archive(archive, windows=True)
    body = ("function Get-Download($url, $out) { Add-Content '%s' $url; Copy-Item '%s' $out }\n"
            "function Save-UserPath($dir) {}\nfunction Get-UserPath { '' }\n"
            "function Get-SmartAppControl { 1 }\n"
            "$MiseSha256 = '%s'\n" % (w.log, archive, sha))
    rc, out = w.run(body, source=True)
    downloads = read(w.log).split() if os.path.exists(w.log) else []
    check("install.ps1 Smart App Control on: exit 0, says why mise is left out, no mise.exe, nothing downloaded",
          rc == 0 and "Smart App Control is on" in out and not os.path.lexists(w.path(".local", "bin", "mise.exe")) and downloads == [],
          "rc %s, mise.exe there=%s, downloads=%s, out=%r" % (rc, os.path.lexists(w.path(".local", "bin", "mise.exe")), downloads, out[-400:]))
    check("install.ps1 Smart App Control on: the engine and plasma are still installed",
          os.path.isfile(w.path(".plasma", "engine", "bin", "plasma")) and os.path.isfile(w.path(".local", "bin", "plasma.cmd")))


def ps_full():
    """The whole run, a second and a third one, and plasma in each shell."""
    w = PsWorld("full")
    archive = os.path.join(w.top, "mise.zip")
    sha = mise_archive(archive, windows=True)
    userpath = os.path.join(w.top, "userpath.txt")
    body = ("function Get-Download($url, $out) { Copy-Item '%s' $out }\n"
            "function Save-UserPath($dir) { Add-Content '%s' $dir }\n"
            "function Get-UserPath { if (Test-Path '%s') { (Get-Content '%s') -join ';' } else { '' } }\n"
            "function Get-SmartAppControl { 0 }\n"
            "$MiseSha256 = '%s'\n" % (archive, userpath, userpath, userpath, sha))
    rc, out = w.run(body, source=True)
    want("install.ps1: exit code (%s)" % out[-500:], rc, 0)
    # the agent that ran it started before ~/.local/bin was on PATH: the output says how to reach plasma until it restarts.
    # Seen failing before the line existed: "FAIL install.ps1: says how this session reaches plasma before a restart".
    check("install.ps1: says how this session reaches plasma before a restart", "~/.local/bin/plasma in Git Bash" in out and "plasma.cmd in PowerShell" in out, out[-600:])
    engine = w.path(".plasma", "engine")
    check("install.ps1: the engine is cloned at ~/.plasma/engine", os.path.isfile(os.path.join(engine, "bin", "plasma")))
    bin_home = w.path(".local", "bin")
    for name in ("plasma.cmd", "plasma", "mise.exe"):
        check("install.ps1: ~/.local/bin/%s is there" % name, os.path.isfile(os.path.join(bin_home, name)))
    if os.path.isfile(os.path.join(bin_home, "plasma")):
        wrapper = read(os.path.join(bin_home, "plasma"))
        check("install.ps1: the sh wrapper has LF lines and a shebang", wrapper.startswith("#!/bin/sh\n") and "\r" not in wrapper)
        order = [wrapper.find(w_) for w_ in ("for c in python3 python", '"$c" -P -c', 'exec "$c" -P', "py -3 -P -c", "py -3 -P")]
        check("install.ps1: the wrapper probes -P and >= 3.11 for python3, python, then py -3",
              order == sorted(order) and -1 not in order and "sys.version_info < (3, 11)" in wrapper, "got %r" % wrapper)
    check("install.ps1: ~/.local/bin is put on the user PATH", os.path.exists(userpath) and bin_home.lower() in read(userpath).lower())
    check("install.ps1: the stack is made at ~/stack", os.path.isfile(os.path.join(sandbox.stack_of(w.home), "config", "plasma.json")))
    # plasma resolves in each shell an agent types in, on a PATH that holds no python3
    path = os.pathsep.join([bin_home, w.env["PATH"]])
    env = dict(w.env, PATH=path)
    if shutil.which("python3", path=path):
        notrun.append("install.ps1: the Python's folder holds a python3 (%s), so a PATH without one is not tested" % shutil.which("python3", path=path))
    r = subprocess.run([git_bash(w), "-c", "plasma --help"], cwd=w.top, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    check("Git Bash `plasma --help` prints the usage (exit %s, %r)" % (r.returncode, (r.stdout + r.stderr)[-200:]), r.returncode == 0 and "usage" in (r.stdout + r.stderr).lower())
    # a pre-3.11 python3 stub (accepts -c, rejects -P) on PATH ahead of real python: the wrapper skips it instead of crashing on -P
    old_py = os.path.join(w.top, "oldpy")
    os.makedirs(old_py)
    with open(os.path.join(old_py, "python3"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write('#!/bin/sh\nfor a in "$@"; do [ "$a" = "-P" ] && exit 2; done\nexit 0\n')
    r = subprocess.run([git_bash(w), "-c", "plasma --help"], cwd=w.top, env=dict(env, PATH=os.pathsep.join([bin_home, old_py, w.env["PATH"]])),
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    check("Git Bash wrapper skips a pre-3.11 python3 that rejects -P", r.returncode == 0 and "usage" in (r.stdout + r.stderr).lower(),
          "exit %s: %r" % (r.returncode, (r.stdout + r.stderr)[-200:]))
    r = subprocess.run([PS, "-NoProfile", "-Command", "plasma --help"], cwd=w.top, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    check("PowerShell `plasma --help` prints the usage (exit %s, %r)" % (r.returncode, (r.stdout + r.stderr)[-200:]), r.returncode == 0 and "usage" in (r.stdout + r.stderr).lower())
    check_option_b("install.ps1", w, out)
    # the logs: plasma doctor's journal, as in install.sh's second run
    skip = (w.path(".plasma", "state"), w.path(".plasma", "logs"), w.path(".plasma", "logs", "alerts.jsonl"))
    before = sandbox.manifest(w.home, skip=skip, mask=True)
    rc2, out2 = w.run(body, source=True)
    want("install.ps1 second run: exit code (%s)" % out2[-300:], rc2, 0)
    check("install.ps1 second run says nothing changed", "nothing changed" in out2, "got %r" % out2[-300:])
    after = sandbox.manifest(w.home, skip=skip, mask=True)
    check("install.ps1 second run: no file of the home differs", before == after, "differs: %s" % sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))[:5])
    # a stack whose setup is broken is not "already installed", as in install.sh's third run (#462). Red before:
    # "FAIL install.ps1 third run, a FAIL in plasma doctor: exit 1 ... got 0" and "... no claim that all is well -- install.ps1: nothing changed: plasma is already installed".
    secrets = w.path(".plasma", "credentials", "secrets.json")
    check("install.ps1: the toy world has credentials/secrets.json (control for the third run)", os.path.isfile(secrets), "no file at %s" % secrets)
    if os.path.isfile(secrets):
        os.remove(secrets)
        rc3, out3 = w.run(body, source=True)
        check("install.ps1 third run, a FAIL in plasma doctor: exit 1 (%s)" % out3[-300:], rc3 == 1 and "plasma doctor fails" in out3, "got %s" % rc3)
        want("install.ps1 third run, a FAIL in plasma doctor: says once how this session reaches plasma", out3.count("plasma.cmd in PowerShell"), 1)
        check("install.ps1 third run, a FAIL in plasma doctor: no claim that all is well", "plasma is already installed" not in out3 and "next steps" not in out3,
              " | ".join(l for l in out3.splitlines() if "plasma is already installed" in l or "next steps" in l))
    r = subprocess.run([os.path.join(bin_home, "plasma.cmd"), "skills", "--apply"], env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    check("install.ps1: `plasma skills --apply` runs (rc %s)" % r.returncode, r.returncode == 0, (r.stdout + r.stderr)[-300:])
    check("install.ps1: `plasma skills --apply` leaves plasma and plasma.cmd in place", all(os.path.isfile(os.path.join(bin_home, n)) for n in ("plasma", "plasma.cmd")))


def ps_refusals():
    """A plasma init that fails, and a plasma in ~/.local/bin that is not the engine's."""
    w = PsWorld("noinit")
    os.makedirs(w.path(".local", "bin"))
    with open(w.path(".local", "bin", "mise.exe"), "wb") as fh:
        fh.write(b"MZ toy")
    rc, out = w.run("Install-Plasma -From '%s'\n" % os.path.join(w.top, "no-such-repo"), source=True)
    check("install.ps1, plasma init fails: exit 1 naming it", rc == 1 and "plasma init failed" in out, "got %s %r" % (rc, out[-400:]))
    want("install.ps1, plasma init fails: says once how this session reaches plasma", out.count("plasma.cmd in PowerShell"), 1)
    # an existing foreign ~/.local/bin/plasma or plasma.cmd is refused and kept untouched, as install.sh does
    for foreign, marker in (("plasma", "foreign-sh-tool\n"), ("plasma.cmd", "@echo foreign-cmd-tool\r\n")):
        wf = PsWorld("foreign-" + foreign.replace(".", "-"))
        os.makedirs(wf.path(".local", "bin"), exist_ok=True)
        with open(wf.path(".local", "bin", "mise.exe"), "wb") as fh:
            fh.write(b"MZ toy")
        target = wf.path(".local", "bin", foreign)
        with open(target, "w", encoding="utf-8", newline="") as fh:
            fh.write(marker)
        rcf, outf = wf.run("function Save-UserPath($dir) {}\nfunction Get-UserPath { '' }\n", source=True)
        check("install.ps1 refuses to overwrite foreign ~/.local/bin/%s" % foreign,
              rcf == 1 and "not the engine's" in outf and read(target) == marker,
              "rc %s, kept=%s, out=%r" % (rcf, read(target) == marker, outf[-250:]))


try:
    test_pins()
    test_not_ignored()
    if SH and GIT:
        test_sh_systems()
        test_sh_probe()
        test_sh_stop_names_the_way()
        test_sh_macos_shell_file()
        test_sh()
        test_sh_kept_mise()
    else:
        notrun.append("install.sh: no sh or git on this machine")
    test_ps()
except Exception as e:  # a crash is a failure with the ones found before it printed
    failures.append("the suite crashed: %s: %s" % (type(e).__name__, e))
sandbox.cleanup(bool(failures))
for n in notrun:
    print("NOT RUN, NOT ARMED: %s" % n)
if failures:
    for f in failures:
        print("FAIL %s" % f)
    sys.exit(1)
if not looked[0]:
    print("FAIL looked at nothing")
    sys.exit(1)
print("ok: %d checks over install.sh and install.ps1%s" % (looked[0], "; " + str(len(notrun)) + " not run" if notrun else ""))
sys.exit(0)
