#!/usr/bin/env python3
"""`plasma doctor` off Linux: the one row of a feature that runs on Linux only for now (cli.LINUX_ONLY: the consent window) is a
SKIP row saying so, and its check never runs; on Linux it runs. Every other row runs everywhere, the `memory` and `profiles` rows
included (the memory row prints memory_doctor.py's own line: a toy world that grants no backend is NOT RUN, never the Linux-only SKIP).

The rows are stubbed with checks that FAIL, so a row that runs shows; sysutil.LINUX is set either way in-process.

Red before (no platform gate; native Windows or this file with sysutil.LINUX False):
  FAIL off Linux, row memory = 'FAIL', want 'SKIP'   (and toolchain, consent, profiles)
Red before the memory and profiles rows opened to Windows (cli.LINUX_ONLY held memory, consent, profiles):
  FAIL off Linux, the profiles row runs = 'SKIP', want 'FAIL'   and   FAIL off Linux, the memory row runs = 'SKIP', want 'FAIL'
  FAIL cli.LINUX_ONLY names the Linux-only rows = ['consent', 'memory', 'profiles'], want ['consent']
Red before resolve_codex_hook_source took a Windows absolute path (Windows CI job; `/`-only test of an absolute path):
  FAIL resolve_codex_hook_source of an existing C:\\ path = None, want the path   (and the C:/ spelling)
"""
import argparse
import contextlib
import io
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("doctor-platform-test-")
HOME = os.path.join(TOY, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)  # before the import: HOME-derived constants are computed there
for var in ("CLAUDE_PROJECT_DIR", "PLASMA_WRITE_LOG", "CODEX_HOME", "XDG_CONFIG_HOME"):
    os.environ.pop(var, None)
sys.argv = sys.argv[:1]
sys.path.insert(0, sandbox.PLASMA)
from plasma import lib, sysutil  # noqa: E402
lib.SETTINGS = os.path.join(TOY, "plasma.json")
with open(lib.SETTINGS, "w", encoding="utf-8") as fh:
    json.dump({"integrations": {k: False for k in lib.INTEGRATIONS}}, fh)
from plasma import cli  # noqa: E402

assert lib.HOME == HOME, "plasma/lib.py saw the real HOME"
sandbox.assert_toy_homes(lib, HOME)
failures, looked = [], [0]
EXPECT = ("consent",)  # the one row that stays Linux-only; toolchain, memory and profiles run everywhere


RUNS_EVERYWHERE = ("memory", "profiles", "toolchain", "owned")


def want(label, got, expected):
    looked[0] += 1
    if got != expected:
        failures.append("%s = %r, want %r" % (label, got, expected))


def run(linux):
    ran = []

    def failing(name):
        def row():
            ran.append(name)
            return lib.Result("FAIL", name, "the stub ran")
        return row
    rows = [(name, failing(name), "") for name in EXPECT + RUNS_EVERYWHERE]
    saved = cli.CHECKS, sysutil.LINUX
    cli.CHECKS, sysutil.LINUX = rows, linux
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            cli.cmd_doctor(argparse.Namespace(project=None))
    finally:
        cli.CHECKS, sysutil.LINUX = saved
    levels = {}
    for line in out.getvalue().splitlines():
        parts = line.split(None, 2)
        if len(parts) >= 2 and parts[0] in ("PASS", "WARN", "FAIL", "SKIP"):
            levels[parts[1]] = (parts[0], line)
    return levels, ran


def main():
    want("cli.LINUX_ONLY names the Linux-only rows", sorted(cli.LINUX_ONLY), sorted(EXPECT))
    # Seen failing: "FAIL the newcomer run's Linux-only rows are cli.LINUX_ONLY -- got ['consent', 'memory', 'profiles', 'toolchain'], want ['consent', 'memory', 'profiles']"
    # (CI Newcomer on macOS and Windows: "off Linux, doctor does not SKIP the Linux-only row(s) toolchain").
    sys.path.insert(0, os.path.join(sandbox.PLASMA, "scripts", "dev"))
    import newcomer  # noqa: E402
    want("the newcomer run's Linux-only rows are cli.LINUX_ONLY", sorted(newcomer.LINUX_ONLY_ROWS), sorted(cli.LINUX_ONLY))
    want("every Linux-only row is a row of the real doctor", sorted(n for n in cli.LINUX_ONLY if n not in [r[0] for r in cli.CHECKS]), [])
    levels, ran = run(linux=False)
    for name in EXPECT:
        want("off Linux, row %s" % name, levels.get(name, ("missing",))[0], "SKIP")
        line = levels.get(name, ("", ""))[1]
        want("off Linux, row %s says it is Linux-only and not looked at" % name,
             "NOT RUN, NOT ARMED" in line and "Linux-only" in line, True)
    want("off Linux, the Linux-only checks never ran", [n for n in ran if n in EXPECT], [])
    for name in RUNS_EVERYWHERE:
        want("off Linux, the %s row runs (control)" % name, levels.get(name, ("missing",))[0], "FAIL")
    levels, ran = run(linux=True)
    for name in EXPECT:
        want("on Linux, row %s runs (control)" % name, levels.get(name, ("missing",))[0], "FAIL")
    levels, ran = run(linux=False)
    want("this host's sysutil.LINUX", sysutil.LINUX, sys.platform.startswith("linux"))
    consent_rows()
    long_paths()
    memory_row()
    profiles_row()
    codex_hook_source()


def toy_stack():
    """The toy HOME's stack with a plasma.json (every integration off) and no project: the world a child process of this file reads."""
    cfg = os.path.join(sandbox.stack_of(HOME), "config")
    os.makedirs(os.path.join(cfg, "projects"), exist_ok=True)
    with open(os.path.join(cfg, "plasma.json"), "w", encoding="utf-8") as fh:
        json.dump({"integrations": {k: False for k in lib.INTEGRATIONS}}, fh)


def real_row(name):
    """The real doctor row `name`, run as cmd_doctor runs it with the platform faked as win32 (sysutil.LINUX False), by its lines."""
    rows = [r for r in cli.CHECKS if r[0] == name]
    want("cli.CHECKS has one row %s" % name, len(rows), 1)
    saved = cli.CHECKS, sysutil.LINUX
    cli.CHECKS, sysutil.LINUX = rows, False
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            cli.cmd_doctor(argparse.Namespace(project=None))
    finally:
        cli.CHECKS, sysutil.LINUX = saved
    return [l for l in out.getvalue().splitlines() if l.split(None, 1)[:1] and l.split()[0] in ("PASS", "WARN", "FAIL", "SKIP")]


def memory_row():
    """With the platform faked as win32 the memory row is memory_doctor.py's own line, and a toy world that grants no backend says
    NOT RUN, NOT ARMED (a SKIP row: neither a PASS nor a FAIL), not the Linux-only SKIP. Red before: the row was
    'SKIP memory NOT RUN, NOT ARMED: the memory checks is Linux-only for now, not looked at on win32'; with the row open but the
    doctor's last line kept as it was, 'PASS memory 0 unexpected failure(s), 0 warning(s), 0 known.' for a world that looked at nothing."""
    toy_stack()
    lines = real_row("memory")
    want("memory row, one line", len(lines), 1)
    line = lines[0] if lines else ""
    want("memory row of a world with no backend granted is a SKIP naming NOT RUN, NOT ARMED", line.startswith("SKIP") and "NOT RUN, NOT ARMED" in line, True)
    want("memory row is not the Linux-only SKIP", "Linux-only" in line, False)


def profiles_row():
    """The profiles row on win32: no project declares profiles, so its own SKIP (NOT RUN, NOT ARMED: no project declares profiles),
    not the Linux-only one, and no traceback. Red before: '... profiles is Linux-only for now, not looked at on win32'."""
    toy_stack()
    lines = real_row("profiles")
    want("profiles row, one line", len(lines), 1)
    line = lines[0] if lines else ""
    want("profiles row is its own SKIP (no project declares profiles)", line.startswith("SKIP") and "no project declares profiles" in line, True)
    want("profiles row is not the Linux-only SKIP", "Linux-only" in line, False)


def codex_hook_source():
    """memory_doctor.resolve_codex_hook_source takes a Windows absolute path, in both spellings. Runs where the file can exist under a
    C: path (the Windows CI job); the control (a missing absolute path is None) runs everywhere."""
    sys.path.insert(0, os.path.join(sandbox.PLASMA, "scripts", "sync"))
    import memory_doctor  # noqa: E402
    folder = os.path.join(TOY, "hooks")
    os.makedirs(folder)
    manifest = os.path.join(folder, "hooks.json")
    with open(manifest, "w", encoding="utf-8") as fh:
        fh.write("{}")
    missing = os.path.join(folder, "gone.json")
    want("resolve_codex_hook_source of a missing absolute path (control)", memory_doctor.resolve_codex_hook_source(missing), None)
    want("resolve_codex_hook_source of a missing absolute path, slashes (control)",
         memory_doctor.resolve_codex_hook_source(missing.replace("\\", "/")), None)
    want("resolve_codex_hook_source of a missing plugin form (control)", memory_doctor.resolve_codex_hook_source("nobody@nowhere:hooks.json"), None)
    if os.name != "nt":
        print("NOT RUN, NOT ARMED: no C:\\ path exists off Windows, so resolve_codex_hook_source of an existing one is not looked at on %s" % sys.platform)
        return
    for spelled in (manifest, manifest.replace("\\", "/")):
        want("resolve_codex_hook_source of an existing %s path" % ("C:/" if "/" in spelled else "C:\\"),
             memory_doctor.resolve_codex_hook_source(spelled), spelled)


def consent_rows():
    """Consent stays Linux-only: off Linux its integrations line and a doctor_extra row named after it (the owner's) are SKIPs saying
    so, and the row's command never runs. Red before (Sonnet's review of 10.4, when the case ran for the memory integration that has since been removed): the integrations line read PASS and the doctor_extra
    row FAIL, its command run."""
    marker = os.path.join(TOY, "extra-ran")
    doc = {"integrations": dict({k: False for k in lib.INTEGRATIONS}, consent=True),
           "doctor_extra": [["consent", ["-c", "open(%r, 'w').close(); raise SystemExit(1)" % marker], "fix it"]]}
    with open(lib.SETTINGS, "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    lib.settings.cache_clear()
    saved = sysutil.LINUX
    try:
        for linux in (False, True):
            sysutil.LINUX = linux
            if os.path.exists(marker):
                os.remove(marker)
            lines = [r for r in cli.integrations_row() if "consent" in r.detail.split(" ", 6)[:6] or r.detail.startswith(cli.NOT_ARMED + "consent")]
            extra = cli.doctor_extra_row()
            if not linux:
                want("off Linux, the consent integrations line", [(r.level, "Linux-only" in r.detail and r.detail.startswith(cli.NOT_ARMED))
                                                                      for r in lines], [("SKIP", True)])
                want("off Linux, the doctor_extra row named consent", [(r.level, r.name, "Linux-only" in r.detail) for r in extra],
                     [("SKIP", "consent", True)])
                want("off Linux, the doctor_extra command never ran", os.path.exists(marker), False)
            else:
                want("on Linux, the doctor_extra row named consent runs (control)", ([r.level for r in extra], os.path.exists(marker)),
                     (["FAIL"], True))
    finally:
        sysutil.LINUX = saved
        with open(lib.SETTINGS, "w", encoding="utf-8") as fh:
            json.dump({"integrations": {k: False for k in lib.INTEGRATIONS}}, fh)
        lib.settings.cache_clear()


def long_paths():
    """The `long paths` row: on Windows a repository whose worktree would put a tracked file at MAX_PATH (260) characters or more
    WARNs while core.longpaths is off. Probed on Windows 11 (LongPathsEnabled 0, Git for Windows 2.56.1): with core.longpaths off,
    `git add -A` of a file at a 300-character path exits 0 with "warning: unable to access" and stages nothing; with it on, the file
    is staged. MAX_PATH is lowered here so a short toy repository reaches it on every system; core.longpaths is given per process
    through GIT_CONFIG_COUNT, no config file is written. Red before (no such row): FAIL cli has a long paths row = False."""
    want("cli has a long paths row", any(name == "long paths" for name, _, _ in cli.CHECKS), True)
    row = getattr(cli, "long_paths_row", None)
    if row is None:
        return
    repo = os.path.join(TOY, "repo")
    os.makedirs(os.path.join(repo, "sub"))
    with open(os.path.join(repo, "sub", "file.txt"), "w", encoding="utf-8") as fh:
        fh.write("x\n")
    env = dict(sandbox.GIT_ENV)
    subprocess.run(["git", "init", "-q", repo], env=dict(os.environ, **env), check=True)
    subprocess.run(["git", "-C", repo, "add", "-A"], env=dict(os.environ, **env), check=True)
    saved = sysutil.WINDOWS, cli.MAX_PATH, cli.long_path_roots, dict(os.environ)
    cli.long_path_roots = lambda: [repo]
    try:
        os.environ.update(env)
        for windows, limit, longpaths, level in ((True, 20, None, "WARN"), (True, 20, "true", "PASS"), (True, 10000, None, "PASS"),
                                                 (False, 20, None, "PASS")):
            sysutil.WINDOWS, cli.MAX_PATH = windows, limit
            for k in ("GIT_CONFIG_COUNT", "GIT_CONFIG_KEY_0", "GIT_CONFIG_VALUE_0"):
                os.environ.pop(k, None)
            if longpaths:
                os.environ.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.longpaths", GIT_CONFIG_VALUE_0=longpaths)
            r = row()
            label = "long paths, %s, limit %d, core.longpaths %s" % ("Windows" if windows else "elsewhere", limit, longpaths)
            want(label, r.level, level)
            if level == "WARN":
                want(label + ": names the repository and the fix", repo in r.detail and "core.longpaths true" in r.detail, True)
    finally:
        sysutil.WINDOWS, cli.MAX_PATH, cli.long_path_roots = saved[:3]
        os.environ.clear()
        os.environ.update(saved[3])


if __name__ == "__main__":
    try:
        main()
    finally:
        sandbox.cleanup(bool(failures))
    for f in failures:
        print("FAIL", f)
    print("test_doctor_platform: %d checks, %d failures" % (looked[0], len(failures)))
    sys.exit(1 if failures else 0)
