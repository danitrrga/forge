#!/usr/bin/env python3
"""14.3 C3: a forge plugin's `bin/` is on PATH for every harness, not only Claude Code (forge/plugins.py bin_plan and bin_sync, called by
scripts/sync/relink_skills.py i.e. `forge skills`; the `plugin cli` row of `forge doctor`, forge/cli.py plugin_cli_row).

Claude Code puts an enabled plugin's `bin/` on its own PATH; Antigravity and Codex do not, and fwx's skills call a bare `fwx`. So
`forge skills` makes each entry of each installed plugin's `bin/` reachable from `~/.local/bin`: a symlink on Linux and macOS; on Windows,
for an entry with a `.cmd` beside it, a `<name>.cmd` shim that calls the plugin's `.cmd` by the path through the plugin folder's link.
Dry-run until apply. It never overwrites a file it did not write (a symlink into the plugins home, or a shim carrying the marker line), and
removes only what it wrote, for a plugin that is gone.

In-process, in a toy world: lib.HOME is a toy folder, the plugins are real folders of its ~/.forge/plugins, PATH is set per case.
The Windows shape runs with plugins._windows faked where this is not Windows (the shim is text there); on Windows the shim is also
run through cmd.exe, which checks that the arguments and the exit code pass through. The POSIX shape needs symbolic links.

Seen failing first, on the code before the step existed (every case, the first ones):
  AttributeError: module 'forge.plugins' has no attribute '_windows'   (the first call of the suite's sync())
Negative controls are cases here: a foreign file in ~/.local/bin is left alone (posix and windows), an uninstalled plugin's link or shim is
removed and a foreign one beside it is kept, the row FAILs when ~/.local/bin is not on PATH and when the link was never made, and SKIPs
(NOT RUN, NOT ARMED) with no plugin `bin/`."""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("plugin-cli-test-")
HOME = os.path.join(TOY, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)
for var in ("CLAUDE_PROJECT_DIR", "FORGE_WRITE_LOG", "XDG_CONFIG_HOME"):
    os.environ.pop(var, None)
os.environ.update(sandbox.GIT_ENV)
from forge import cli, lib, plugins, sysutil  # noqa: E402

assert lib.HOME == HOME, "forge/lib.py saw the real HOME"
sandbox.assert_toy_homes(lib, HOME)

failures = []
NOT_RUN = []
REAL_WINDOWS = os.name == "nt"
BIN = os.path.join(HOME, ".local", "bin")
SYMLINKS = sysutil.can_symlink()


def check(label, ok, detail=""):
    if not ok:
        failures.append(label)
        print("FAIL", label, "--", str(detail)[:700])


def write(path, text, mode=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    if mode:
        os.chmod(path, mode)


def plugin(name, entries=(), cmds=()):
    """~/.forge/plugins/<name> with a forge-plugin.json, bin/<entry> for each of `entries` and bin/<entry>.cmd for each of `cmds`."""
    root = os.path.join(lib.MACHINE, "plugins", name)
    write(os.path.join(root, "forge-plugin.json"), '{"harness": ["claude"]}\n')
    for e in entries:
        write(os.path.join(root, "bin", e), "#!/usr/bin/env python3\n", 0o755)
    for e in cmds:
        write(os.path.join(root, "bin", e + ".cmd"), "@exit /b 0\r\n")
    return root


def reset():
    import shutil
    for d in (os.path.join(lib.MACHINE, "plugins"), os.path.join(HOME, ".local")):
        shutil.rmtree(d, ignore_errors=True)


def set_path(*dirs):
    os.environ["PATH"] = os.pathsep.join(dirs)


def sync(apply, windows=None):
    """(lines, failed) of plugins.bin_sync, with plugins._windows faked to `windows` when it is not None."""
    real = plugins._windows
    if windows is not None:
        plugins._windows = lambda: windows
    try:
        return plugins.bin_sync(apply)
    finally:
        plugins._windows = real


def row(windows=None):
    real = plugins._windows
    if windows is not None:
        plugins._windows = lambda: windows
    try:
        return cli.plugin_cli_row()
    finally:
        plugins._windows = real


def acts(lines):
    """The lines that name one entry (not the notes, not the summary)."""
    return [l for l in lines if l.startswith("relink_skills: plugin cli ") and " plugin(s) |" not in l]


def target(link):
    return sysutil.canonical(os.readlink(link))


def listing():
    return sorted(os.listdir(BIN)) if os.path.isdir(BIN) else []


# --- POSIX shape -------------------------------------------------------------------------------------------------------------------
if not SYMLINKS:
    NOT_RUN.append("the POSIX shape (symbolic links): this system refuses them (Windows: turn on Developer Mode)")
else:
    reset()
    root = plugin("toy", entries=("toyc", "other"))
    lines, failed = sync(False, windows=False)
    check("posix: a dry-run says it would link and writes nothing", not failed and len(acts(lines)) == 2 and all("would be linked" in l for l in acts(lines)) and not os.path.lexists(BIN),
          (lines, failed, listing()))
    lines, failed = sync(True, windows=False)
    check("posix: apply links each entry", not failed and listing() == ["other", "toyc"], (lines, failed, listing()))
    check("posix: the link points through the plugin folder", os.path.islink(os.path.join(BIN, "toyc")) and
          target(os.path.join(BIN, "toyc")) == sysutil.canonical(os.path.join(lib.MACHINE, "plugins", "toy", "bin", "toyc")), os.readlink(os.path.join(BIN, "toyc")))
    lines, failed = sync(True, windows=False)
    check("posix: a second apply changes nothing and says so", not failed and not acts(lines) and any("2 entries of 1 plugin(s) | 0 linked, 0 removed" in l for l in lines), lines)

    # control: a foreign file in ~/.local/bin is left alone, and said
    reset()
    plugin("toy", entries=("toyc", "other"))
    write(os.path.join(BIN, "toyc"), "my own program\n")
    os.symlink(os.path.join(TOY, "elsewhere"), os.path.join(BIN, "other"))  # a symlink that does not point into the plugins home
    lines, failed = sync(True, windows=False)
    check("posix control: a foreign file is left alone", open(os.path.join(BIN, "toyc")).read() == "my own program\n", lines)
    check("posix control: a foreign symlink is left alone", target(os.path.join(BIN, "other")) == sysutil.canonical(os.path.join(TOY, "elsewhere")), lines)
    check("posix control: each foreign file is said and skipped", sum("left alone" in l for l in lines) == 2 and not failed, (lines, failed))
    set_path(BIN)
    r = row(windows=False)
    check("posix control: the row FAILs on a foreign file", r.level == "FAIL" and "not forge's" in r.detail, (r.level, r.detail))

    # control: an uninstalled plugin's link is removed, a foreign link beside it stays; a plugin's removed entry goes too
    reset()
    plugin("gone", entries=("gonec",))
    plugin("kept", entries=("keptc", "dropped"))
    sync(True, windows=False)
    os.symlink(os.path.join(TOY, "elsewhere"), os.path.join(BIN, "foreign"))
    import shutil
    shutil.rmtree(os.path.join(lib.MACHINE, "plugins", "gone"))
    os.remove(os.path.join(lib.MACHINE, "plugins", "kept", "bin", "dropped"))
    lines, failed = sync(False, windows=False)
    check("posix: a dry-run says it would remove and removes nothing", sum("would be removed" in l for l in acts(lines)) == 2 and "gonec" in listing(), (lines, listing()))
    lines, failed = sync(True, windows=False)
    check("posix control: an uninstalled plugin's link is removed, a foreign one kept", listing() == ["foreign", "keptc"] and not failed, (lines, listing()))

    # a repoint: ours, aimed elsewhere inside the plugins home
    reset()
    plugin("toy", entries=("toyc",))
    plugin("old", entries=("toyc",))
    os.makedirs(BIN)
    os.symlink(os.path.join(lib.MACHINE, "plugins", "old", "bin", "toyc"), os.path.join(BIN, "toyc"))
    lines, failed = sync(True, windows=False)
    check("posix: two plugins holding one name: the first by name keeps it, the other is said", target(os.path.join(BIN, "toyc")).endswith(sysutil.canonical(os.path.join("old", "bin", "toyc"))) and
          any("old" in l and "holds" in l for l in lines), lines)

# --- Windows shape (faked where this is not Windows) -------------------------------------------------------------------------------
reset()
root = plugin("toy", entries=("toyc", "bare"), cmds=("toyc", "solo"))  # toyc with a .cmd beside it, bare without, solo only a .cmd
lines, failed = sync(False, windows=True)
check("windows: a dry-run says it would write the shims and writes nothing", not failed and len([l for l in acts(lines) if "would be linked" in l]) == 2 and not os.path.lexists(BIN), (lines, failed))
lines, failed = sync(True, windows=True)
check("windows: apply writes a .cmd for an entry with a .cmd and for a lone .cmd, none for one without", not failed and listing() == ["solo.cmd", "toyc.cmd"], (lines, listing()))
check("windows: an entry without a .cmd is said", any("bare" in l and "no .cmd" in l for l in lines), lines)
shim = open(os.path.join(BIN, "toyc.cmd"), newline="").read() if os.path.isfile(os.path.join(BIN, "toyc.cmd")) else ""
want = os.path.join(lib.MACHINE, "plugins", "toy", "bin", "toyc.cmd")
check("windows: the shim calls the .cmd by the path through the plugin folder, with %*", '"%s" %%*' % want in shim and plugins.BIN_MARK in shim, shim)
lines, failed = sync(True, windows=True)
check("windows: a second apply writes nothing", any("0 linked" in l for l in lines) and not failed, lines)

# control: a foreign .cmd is left alone
reset()
plugin("toy", cmds=("toyc",))
write(os.path.join(BIN, "toyc.cmd"), "@echo my own\r\n")
lines, failed = sync(True, windows=True)
check("windows control: a foreign .cmd is left alone and said", open(os.path.join(BIN, "toyc.cmd"), newline="").read() == "@echo my own\r\n" and any("left alone" in l for l in lines) and not failed, lines)

# control: an uninstalled plugin's shim is removed, a foreign .cmd beside it stays
reset()
plugin("gone", cmds=("gonec",))
plugin("kept", cmds=("keptc",))
sync(True, windows=True)
write(os.path.join(BIN, "mine.cmd"), "@echo mine\r\n")
import shutil  # noqa: E402
shutil.rmtree(os.path.join(lib.MACHINE, "plugins", "gone"))
lines, failed = sync(False, windows=True)
check("windows: a dry-run says it would remove and removes nothing", any("would be removed" in l for l in lines) and "gonec.cmd" in listing(), (lines, listing()))
lines, failed = sync(True, windows=True)
check("windows control: an uninstalled plugin's shim is removed, a foreign one kept", listing() == ["keptc.cmd", "mine.cmd"] and not failed, (lines, listing()))

# the shim, run by cmd.exe: arguments and the exit code pass through
if REAL_WINDOWS:
    reset()
    root = plugin("toy")
    write(os.path.join(root, "bin", "toyc"), "x")
    write(os.path.join(root, "bin", "toyc.cmd"), "@echo off\r\necho args: %*\r\nexit /b 7\r\n")
    sync(True)
    p = subprocess.run(["cmd", "/c", os.path.join(BIN, "toyc.cmd"), "a", "b c"], capture_output=True, text=True)
    check("windows: the shim passes the arguments and the exit code through cmd.exe", p.returncode == 7 and 'args: a "b c"' in p.stdout, (p.returncode, p.stdout, p.stderr))
else:
    NOT_RUN.append("the shim run through cmd.exe (not Windows): the shim's text is checked, its exit code is not")

# --- `forge skills` itself: scripts/sync/relink_skills.py calls the step, also when the checkout holds no skill ------------------------
import contextlib  # noqa: E402
import io  # noqa: E402
reset()
plugin("toy", cmds=("toyc",) if REAL_WINDOWS else (), entries=() if REAL_WINDOWS else ("toyc",))
if REAL_WINDOWS or SYMLINKS:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        mod = lib.load_module("relink_skills_under_test", os.path.join(sandbox.FORGE, "scripts", "sync", "relink_skills.py"))
        code = mod.main(["--all"])
    check("relink_skills dry-run: names the entry it would link and exits 0", code == 0 and "plugin cli toy" in out.getvalue() and "would be linked" in out.getvalue() and not os.path.lexists(BIN), (code, out.getvalue()))

# --- the row -----------------------------------------------------------------------------------------------------------------------
reset()
r = row()
check("row: no plugin with a bin/ is a SKIP, NOT RUN, NOT ARMED", r.level == "SKIP" and "NOT RUN, NOT ARMED" in r.detail, (r.level, r.detail))
plugin("empty")
r = row()
check("row: a plugin without a bin/ is a SKIP too", r.level == "SKIP", (r.level, r.detail))

for shape, windows in (("posix", False), ("windows", True)):
    if shape == "posix" and not SYMLINKS:
        continue
    reset()
    plugin("toy", entries=("toyc",), cmds=("toyc",) if windows else ())
    set_path(os.path.join(TOY, "elsewhere"))
    r = row(windows=windows)
    check("row %s: FAILs naming `forge skills --apply` when the link was never made" % shape, r.level == "FAIL" and "forge skills --apply" in r.detail, (r.level, r.detail))
    sync(True, windows=windows)
    r = row(windows=windows)
    check("row %s control: FAILs naming the folder when ~/.local/bin is not on PATH" % shape, r.level == "FAIL" and "not on PATH" in r.detail and "~" in r.detail, (r.level, r.detail))
    set_path(os.path.join(TOY, "elsewhere"), BIN)
    r = row(windows=windows)
    name = "toyc.cmd" if windows else "toyc"
    if REAL_WINDOWS == windows or not windows and not REAL_WINDOWS:
        check("row %s: PASSes and says how many it looked at" % shape, r.level == "PASS" and "1 entry" in r.detail and "1 plugin" in r.detail, (r.level, r.detail))
    else:
        NOT_RUN.append("row %s PASS: shutil.which on this system does not find a %s" % (shape, "shim" if windows else "link"))
    # another toyc earlier on PATH
    other = sandbox.fake_tool(os.path.join(TOY, "first"), "toyc")
    set_path(os.path.join(TOY, "first"), BIN)
    r = row(windows=windows)
    if REAL_WINDOWS == windows:
        check("row %s control: FAILs naming what it resolves to when another toyc is first on PATH" % shape, r.level == "FAIL" and "first" in r.detail, (r.level, r.detail))

# the plugin's own bin/ on PATH (Claude Code does it) does not hide a missing link
reset()
plugin("toy", entries=("toyc",), cmds=("toyc",))
set_path(os.path.join(lib.MACHINE, "plugins", "toy", "bin"), BIN)
r = row()
check("row: the plugin's own bin/ on PATH does not count as the link", r.level == "FAIL", (r.level, r.detail))

if NOT_RUN:
    print("NOT RUN, NOT ARMED:", "; ".join(NOT_RUN))
sandbox.cleanup(bool(failures))
print("FAIL: %d check(s) failed" % len(failures) if failures else "ok")
sys.exit(1 if failures else 0)
