#!/usr/bin/env python3
"""`forge doctor` off Linux: the rows of the features that run on Linux only for now (cli.LINUX_ONLY: the memory checks, the
consent window, profiles) are SKIP rows saying so, and their checks never run; on Linux they run.
Every other row runs everywhere.

The rows are stubbed with checks that FAIL, so a row that runs shows; sysutil.LINUX is set either way in-process.

Red before (no platform gate; native Windows or this file with sysutil.LINUX False):
  FAIL off Linux, row memory = 'FAIL', want 'SKIP'   (and toolchain, consent, profiles)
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
for var in ("CLAUDE_PROJECT_DIR", "FORGE_WRITE_LOG", "CODEX_HOME", "XDG_CONFIG_HOME"):
    os.environ.pop(var, None)
sys.argv = sys.argv[:1]
sys.path.insert(0, sandbox.FORGE)
from forge import lib, sysutil  # noqa: E402
lib.SETTINGS = os.path.join(TOY, "forge.json")
with open(lib.SETTINGS, "w", encoding="utf-8") as fh:
    json.dump({"integrations": {k: False for k in lib.INTEGRATIONS}}, fh)
from forge import cli  # noqa: E402

assert lib.HOME == HOME, "forge/lib.py saw the real HOME"
sandbox.assert_toy_homes(lib, HOME)
failures, looked = [], [0]
EXPECT = ("memory", "consent", "profiles")  # the toolchain runs everywhere: its pins say which OS they are for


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
    rows = [(name, failing(name), "") for name in EXPECT + ("toolchain", "owned")]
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
    sys.path.insert(0, os.path.join(sandbox.FORGE, "scripts", "dev"))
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
    want("off Linux, another row still runs (control)", levels.get("owned", ("missing",))[0], "FAIL")
    levels, ran = run(linux=True)
    for name in EXPECT:
        want("on Linux, row %s runs (control)" % name, levels.get(name, ("missing",))[0], "FAIL")
    levels, ran = run(linux=False)
    want("off Linux, the toolchain row runs (it was a SKIP 'set up on Linux and macOS only')", levels.get("toolchain", ("missing",))[0], "FAIL")
    want("this host's sysutil.LINUX", sysutil.LINUX, sys.platform.startswith("linux"))
    consent_rows()
    long_paths()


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
