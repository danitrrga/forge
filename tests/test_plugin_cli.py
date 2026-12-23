#!/usr/bin/env python3
"""14.3 C3: a plasma plugin's `bin/` is on PATH for every harness, not only Claude Code (plasma/plugins.py bin_plan and bin_sync, called by
scripts/sync/relink_skills.py i.e. `plasma skills`; the `plugin cli` row of `plasma doctor`, plasma/cli.py plugin_cli_row).

Claude Code puts an enabled plugin's `bin/` on its own PATH; Antigravity and Codex do not, and apex's skills call a bare `apex`. So
`plasma skills` makes each entry of each installed plugin's `bin/` reachable from `~/.local/bin`: a symlink on Linux and macOS; on Windows,
for an entry with a `.cmd` beside it, a `<name>.cmd` shim that calls the plugin's `.cmd` by the path through the plugin folder's link.
Dry-run until apply. It never overwrites a file it did not write (a symlink into the plugins home, or a shim carrying the marker line), and
removes only what it wrote, for a plugin that is gone.

In-process, in a toy world: lib.HOME is a toy folder, the plugins are real folders of its ~/.plasma/plugins, PATH is set per case.
The Windows shape runs with plugins._windows faked where this is not Windows (the shim is text there); on Windows the shim is also
run through cmd.exe, which checks that the arguments and the exit code pass through. The POSIX shape needs symbolic links.

Fix round 3: a link in ~/.local/bin is plasma's only when its own name is the file it names (an alias under another name survives an apply);
the case-blind `taken` key is tested (real Windows: toyc.cmd renamed Toyc.cmd keeps its shim); the temp file of a shim is created exclusively
(a link planted at its name is not written through); a PATH entry that sysutil cannot read (a ':' in its tail on Windows) is skipped, and PATH
is not read at all with the gate off.

Fix round 2 (a second review): a bin/ entry whose name is not a plain command name, or that is a symlink leaving the plugin's folder, is refused
and named; the row searches PATH's absolute folders only (never the current folder, which Windows searches first; quoted entries read
as the folder), so CWD = ~/.local/bin does not fake a PASS and CWD = the plugin's bin/ does not fake a FAIL; a plugin with nothing
reachable still prints what it left out, and the row says so; every plugin folder here is a symlink to its checkout, as ~/.plasma/plugins/apex
is, so a link or shim naming the real path instead of plugins/<name> is caught.

Fix round 1 (PR review, each seen red first, the lines are in the commit message): the step and the row only run with a non-Claude harness on
(agy or codex: Claude Code carries a plugin's bin/ on its own PATH); a shim never writes through a link (a symlink at the shim's name
into the plugin's bin/ was written through, so the plugin's own .cmd was overwritten); the shim is one batch layer (the plugin's .cmd
text with %~dp0 made the plugins-home path), run through a real cmd.exe with ^ & % and quotes in the arguments; the plugin's own bin/ on
PATH neither counts as the link nor hides a missing one; an entry whose name already resolves elsewhere on PATH is refused, never shadowed;
a symlink is plasma's only when it names exactly <plugins>/<name>/bin/<file>; a stale link or shim is rewritten; `.cmd` files are no
entries on POSIX; Windows names are compared case-blind.

Seen failing first, on the code before the step existed (every case, the first ones):
  AttributeError: module 'plasma.plugins' has no attribute '_windows'   (the first call of the suite's sync())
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
for var in ("CLAUDE_PROJECT_DIR", "PLASMA_WRITE_LOG", "XDG_CONFIG_HOME"):
    os.environ.pop(var, None)
os.environ.update(sandbox.GIT_ENV)
import json  # noqa: E402
import shutil  # noqa: E402
from plasma import cli, lib, plugins, sysutil  # noqa: E402

assert lib.HOME == HOME, "plasma/lib.py saw the real HOME"
sandbox.assert_toy_homes(lib, HOME)

failures = []
NOT_RUN = []
REAL_WINDOWS = os.name == "nt"
HOST_GIT = shutil.which("git")  # before the cases set PATH
BIN = os.path.join(HOME, ".local", "bin")
SYMLINKS = sysutil.can_symlink()
EMPTY = os.path.join(TOY, "empty")
CMD_TEXT = '@echo off\r\nsetlocal\r\n"%s" "%%~dp0toyc" %%*\r\nexit /b %%errorlevel%%\r\n' % sys.executable  # what apex.cmd does, in short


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


def plugin(name, entries=(), cmds=(), cmd_text=None):
    """~/.plasma/plugins/<name> with a plasma-plugin.json, bin/<entry> for each of `entries` and bin/<entry>.cmd (`cmd_text`, else CMD_TEXT) for each of `cmds`.
    Where symbolic links work the folder is a link to a checkout elsewhere, as ~/.plasma/plugins/apex is (`plasma plugin add`): what plasma writes must name
    the plugins/<name> path, never the real one."""
    root = os.path.join(lib.MACHINE, "plugins", name)
    if SYMLINKS:
        real = os.path.join(TOY, "checkouts", name)
        os.makedirs(real, exist_ok=True)
        os.makedirs(os.path.dirname(root), exist_ok=True)
        sysutil.symlink(real, root)
    write(os.path.join(root, "plasma-plugin.json"), '{"harness": ["claude"]}\n')
    for e in entries:
        write(os.path.join(root, "bin", e), "#!/usr/bin/env python3\n", 0o755)
    for e in cmds:
        write(os.path.join(root, "bin", e + ".cmd"), cmd_text or CMD_TEXT)
    return root


def integrations(**on):
    """config/plasma.json of the toy world: these integrations (agy and codex default off), read afresh by lib.on."""
    lib.SETTINGS = os.path.join(lib.STACK, "config", "plasma.json")
    write(lib.SETTINGS, json.dumps({"integrations": dict({"codex": False, "agy": False, "consent": False}, **on)}))
    lib.settings.cache_clear()


def remove_plugin(name):
    """The plugin `name` gone: its link (or folder) and its checkout."""
    root = os.path.join(lib.MACHINE, "plugins", name)
    if os.path.islink(root):
        try:
            os.unlink(root)
        except OSError:
            os.rmdir(root)  # a Windows directory link
    shutil.rmtree(root, ignore_errors=True)
    shutil.rmtree(os.path.join(TOY, "checkouts", name), ignore_errors=True)


def reset():
    """No plugin, no ~/.local, PATH holding one empty folder (so no command of the host is found), agy on."""
    plugs = os.path.join(lib.MACHINE, "plugins")
    for n in os.listdir(plugs) if os.path.isdir(plugs) else []:
        remove_plugin(n)
    for d in (plugs, os.path.join(HOME, ".local"), os.path.join(TOY, "checkouts")):
        shutil.rmtree(d, ignore_errors=True)
    os.makedirs(EMPTY, exist_ok=True)
    set_path(EMPTY)
    integrations(agy=True)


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


def plugin_bin(name="toy"):
    return os.path.join(lib.MACHINE, "plugins", name, "bin")


def bytes_of(path):
    with open(path, "rb") as fh:
        return fh.read()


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
    check("posix G4: the plugin folder is a link, and the link names plugins/<name>, not the real path", os.path.islink(os.path.join(lib.MACHINE, "plugins", "toy")) and
          "checkouts" not in os.readlink(os.path.join(BIN, "toyc")), os.readlink(os.path.join(BIN, "toyc")))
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
    check("posix control: the row FAILs on a foreign file", r.level == "FAIL" and "not plasma's" in r.detail, (r.level, r.detail))

    # control: an uninstalled plugin's link is removed, a foreign link beside it stays; a plugin's removed entry goes too
    reset()
    plugin("gone", entries=("gonec",))
    plugin("kept", entries=("keptc", "dropped"))
    sync(True, windows=False)
    os.symlink(os.path.join(TOY, "elsewhere"), os.path.join(BIN, "foreign"))
    remove_plugin("gone")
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

    # N8: a .cmd file is no entry on POSIX
    reset()
    plugin("toy", entries=("toyc",), cmds=("toyc",))
    sync(True, windows=False)
    check("posix: a .cmd file of bin/ is no entry", listing() == ["toyc"], listing())

    # N5: a symlink is plasma's only when it names exactly <plugins>/<name>/bin/<file>
    reset()
    plugin("toy", entries=("toyc", "other"))
    os.makedirs(BIN)
    os.symlink(os.path.join(lib.MACHINE, "plugins", "toy", "plasma-plugin.json"), os.path.join(BIN, "toyc"))  # into the plugins home, not into a bin/
    os.symlink(os.path.join(plugin_bin(), "sub", "other"), os.path.join(BIN, "other"))  # deeper than bin/<file>
    lines, failed = sync(True, windows=False)
    check("posix control N5: a symlink into the plugins home that is not bin/<file> is left alone", target(os.path.join(BIN, "toyc")).endswith("plasma-plugin.json") and
          target(os.path.join(BIN, "other")).endswith(sysutil.canonical(os.path.join("bin", "sub", "other"))) and sum("left alone" in l for l in lines) == 2, (lines, listing()))

    # N7: a link of plasma's naming an old source is rewritten
    reset()
    plugin("toy", entries=("toyc",))
    os.makedirs(BIN)
    os.symlink(os.path.join(plugin_bin("gone"), "toyc"), os.path.join(BIN, "toyc"))  # plasma's link of a plugin that is gone, the same command
    lines, failed = sync(False, windows=False)
    check("posix update: a dry-run says it would link and leaves the old link", any("would be linked" in l for l in acts(lines)) and target(os.path.join(BIN, "toyc")).endswith(sysutil.canonical(os.path.join("gone", "bin", "toyc"))), lines)
    lines, failed = sync(True, windows=False)
    check("posix update: a link of plasma's naming an old source is rewritten", not failed and target(os.path.join(BIN, "toyc")) == sysutil.canonical(os.path.join(plugin_bin(), "toyc")), lines)

    # C1: a link of the person's own naming a plugin's file under another name is no plasma link: an apply leaves it
    reset()
    plugin("toy", entries=("toyc",))
    sync(True, windows=False)
    os.symlink(os.path.join(plugin_bin(), "toyc"), os.path.join(BIN, "toyc-dev"))
    lines, failed = sync(False, windows=False)
    check("posix C1: a dry-run does not say it would remove an alias under another name", not any("removed" in l for l in acts(lines)), lines)
    lines, failed = sync(True, windows=False)
    check("posix C1 control: an alias link under another name survives an apply", listing() == ["toyc", "toyc-dev"] and not failed, (lines, listing()))

# --- Windows shape (faked where this is not Windows) -------------------------------------------------------------------------------
reset()
root = plugin("toy", entries=("toyc", "bare"), cmds=("toyc", "solo"))  # toyc with a .cmd beside it, bare without, solo only a .cmd
lines, failed = sync(False, windows=True)
check("windows: a dry-run says it would write the shims and writes nothing", not failed and len([l for l in acts(lines) if "would be linked" in l]) == 4 and not os.path.lexists(BIN), (lines, failed))
lines, failed = sync(True, windows=True)
# #456: Git Bash runs no .cmd by its bare name, so each sh script of bin/ also gets an extensionless sh shim. Seen failing before the sh shim:
#   FAIL windows: apply writes a .cmd shim per .cmd and an sh shim per sh script ... ['solo.cmd', 'toyc.cmd']
check("windows: apply writes a .cmd shim per .cmd and an sh shim per sh script (Git Bash), so an entry without a .cmd is still reachable there",
      not failed and listing() == ["bare", "solo.cmd", "toyc", "toyc.cmd"], (lines, listing()))
check("windows: an entry without a .cmd is said to be reachable from Git Bash only", any("bare" in l and "no .cmd" in l and "Git Bash only" in l for l in lines), lines)
sh_shim = open(os.path.join(BIN, "toyc"), newline="").read() if os.path.isfile(os.path.join(BIN, "toyc")) else ""
check("windows: the sh shim execs the plugin's script by the path through its link, forward slashes, LF lines, with the marker line",
      sh_shim == "#!/bin/sh\n# %s: toy (written by `plasma skills`, removed with the plugin)\nexec '%s' \"$@\"\n" % (plugins.BIN_MARK, (plugin_bin() + "/toyc").replace("\\", "/"))
      and "checkouts" not in sh_shim, sh_shim)
real_windows, plugins._windows = plugins._windows, (lambda: True)  # as sync(windows=True) fakes it
try:
    owner = plugins._ours(os.path.join(BIN, "toyc"))
finally:
    plugins._windows = real_windows
check("windows: the sh shim is plasma's own (removed with the plugin)", owner == "toy", owner)
shim = open(os.path.join(BIN, "toyc.cmd"), newline="").read() if os.path.isfile(os.path.join(BIN, "toyc.cmd")) else ""
here = plugin_bin() + "\\"
check("windows G4: the shim names plugins/<name>, not the real path of a linked plugin folder", "checkouts" not in shim, shim)
check("windows: the shim is the plugin's .cmd text, %~dp0 made the plugin folder's bin\\ (by the path through its link), with the marker line",
      shim == "@echo off\r\nrem %s: toy (written by `plasma skills`, removed with the plugin)\r\n%s" % (plugins.BIN_MARK, CMD_TEXT.replace("%~dp0", here)) and "%~dp0" not in shim, shim)
lines, failed = sync(True, windows=True)
check("windows: a second apply writes nothing", any("0 linked" in l for l in lines) and not failed, lines)

# N7: a shim of plasma's with an old body is rewritten
with open(os.path.join(BIN, "toyc.cmd"), "wb") as fh:
    fh.write(b"@echo off\r\nrem %s: toy (old)\r\n@echo old\r\n" % plugins.BIN_MARK.encode())
lines, failed = sync(False, windows=True)
check("windows update: a dry-run says it would link and leaves the old shim", any("would be linked" in l for l in acts(lines)) and b"@echo old" in bytes_of(os.path.join(BIN, "toyc.cmd")), lines)
lines, failed = sync(True, windows=True)
check("windows update: a shim of plasma's with an old body is rewritten", not failed and b"@echo old" not in bytes_of(os.path.join(BIN, "toyc.cmd")), lines)

# N6: a % in the plugin folder's path is doubled in the shim
real_machine = lib.MACHINE
lib.MACHINE = os.path.join(TOY, "100%", ".plasma")
try:
    plugin("pct", cmds=("toyc",))
    lines, failed = sync(True, windows=True)
    pct = open(os.path.join(BIN, "toyc.cmd"), newline="").read() if os.path.isfile(os.path.join(BIN, "toyc.cmd")) else ""
    check("windows N6: a % in the path of the plugin folder is doubled in the shim", "100%%" in pct and "100%\\" not in pct.replace("100%%", ""), (lines, pct))
finally:
    lib.MACHINE = real_machine

# N2: a .cmd that locates itself by anything but %~dp0 is refused, named
reset()
plugin("toy", cmds=("toyc",), cmd_text="@echo off\r\ncall \"%~f0\" x\r\n")
plugin("ok", cmds=("okc",))
lines, failed = sync(True, windows=True)
check("windows N2: a .cmd that locates itself otherwise is refused and named, the others are linked", listing() == ["okc.cmd"] and any("toy" in l and "locates itself" in l for l in lines) and not failed, (lines, listing()))
r = row(windows=True)
check("windows N2: the row FAILs naming it", r.level == "FAIL" and "locates itself" in r.detail, (r.level, r.detail))

# N1: a symlink at the shim's name into the plugin's bin/ is replaced, never written through
if SYMLINKS:
    reset()
    root = plugin("toy", cmds=("toyc",))
    plugin_cmd = os.path.join(root, "bin", "toyc.cmd")
    before = bytes_of(plugin_cmd)
    os.makedirs(BIN)
    os.symlink(plugin_cmd, os.path.join(BIN, "toyc.cmd"))
    lines, failed = sync(True, windows=True)
    check("windows N1: the plugin's own .cmd is byte-identical after an apply over a link to it", bytes_of(plugin_cmd) == before and not failed, lines)
    check("windows N1: the link itself became the shim", not os.path.islink(os.path.join(BIN, "toyc.cmd")) and plugins.BIN_MARK.encode() in bytes_of(os.path.join(BIN, "toyc.cmd")), lines)
    # a dangling one of the same form raises nothing and the other entries are still linked
    reset()
    plugin("toy", cmds=("toyc", "other"))
    os.makedirs(BIN)
    os.symlink(os.path.join(plugin_bin("gone"), "toyc.cmd"), os.path.join(BIN, "toyc.cmd"))  # plasma's form, its plugin gone: dangling
    try:
        lines, failed = sync(True, windows=True)
        raised = None
    except Exception as e:  # noqa: BLE001
        lines, failed, raised = [], True, e
    check("windows N1: a dangling link of that form raises nothing and every entry is linked", raised is None and not failed and listing() == ["other.cmd", "toyc.cmd"] and
          not os.path.islink(os.path.join(BIN, "toyc.cmd")), (raised, lines, listing()))
else:
    NOT_RUN.append("windows N1 (a symlink at the shim's name): this system refuses symbolic links")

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
remove_plugin("gone")
lines, failed = sync(False, windows=True)
check("windows: a dry-run says it would remove and removes nothing", any("would be removed" in l for l in lines) and "gonec.cmd" in listing(), (lines, listing()))
lines, failed = sync(True, windows=True)
check("windows control: an uninstalled plugin's shim is removed, a foreign one kept", listing() == ["keptc.cmd", "mine.cmd"] and not failed, (lines, listing()))

# C1 (windows shape): an alias link under another name survives; C3: the temp file of a shim is created exclusively
if SYMLINKS:
    reset()
    plugin("toy", cmds=("toyc",))
    sync(True, windows=True)
    os.symlink(os.path.join(plugin_bin(), "toyc.cmd"), os.path.join(BIN, "toyc-dev.cmd"))
    lines, failed = sync(True, windows=True)
    check("windows C1 control: an alias link under another name survives an apply", listing() == ["toyc-dev.cmd", "toyc.cmd"] and not failed, (lines, listing()))
    reset()
    plugin("toy", cmds=("toyc",))
    victim = os.path.join(TOY, "victim")
    write(victim, "victim\n")
    os.makedirs(BIN)
    os.symlink(victim, os.path.join(BIN, "toyc.cmd.tmp.%d" % os.getpid()))  # a link planted at the temp name of the shim
    lines, failed = sync(True, windows=True)
    check("windows C3: a link planted at the shim's temp name is not written through", open(victim, newline="").read() == "victim\n" and not failed and
          plugins.BIN_MARK.encode() in bytes_of(os.path.join(BIN, "toyc.cmd")), (lines, open(victim, newline="").read()))
else:
    NOT_RUN.append("windows C1 and C3 (links): this system refuses symbolic links")

if REAL_WINDOWS:
    # C2: the taken-names table is case-blind: the same entry renamed in case keeps its shim
    reset()
    root = plugin("toy", cmds=("toyc",))
    sync(True)
    os.rename(os.path.join(root, "bin", "toyc.cmd"), os.path.join(root, "bin", "Toyc.cmd"))
    lines, failed = sync(False)
    check("windows C2: a dry-run after the entry was renamed in case says nothing would be removed", not any("removed" in l for l in acts(lines)) and not failed, lines)
    lines, failed = sync(True)
    check("windows C2: an apply after the entry was renamed in case keeps the shim", os.path.isfile(os.path.join(BIN, "toyc.cmd")) and not failed, (lines, listing()))
    # C4: a PATH entry sysutil cannot read (a ':' in its tail) is skipped, and PATH is not read with the gate off
    reset()
    plugin("toy", cmds=("toyc",))
    sync(True)
    set_path("C:\\nowhere:ads", BIN)
    try:
        r = row()
        raised = None
    except ValueError as e:
        r, raised = None, e
    check("windows C4: the row skips a PATH entry with ':' in its tail", raised is None and r.level == "PASS", (raised, r))
    integrations()
    try:
        lines, failed = sync(True)
        raised = None
    except ValueError as e:
        lines, raised = [], e
    check("windows C4: with the gate off the step does not read PATH", raised is None, raised)
else:
    NOT_RUN.append("windows C2 and C4 (case-blind names, a ':' in a PATH entry): not Windows")

# the shim, run by cmd.exe: arguments and the exit code pass through, one batch layer (N2)
if REAL_WINDOWS:
    reset()
    root = plugin("toy", cmds=("toyc",))
    write(os.path.join(root, "bin", "toyc"), "import sys, json\nprint(json.dumps(sys.argv[1:]))\nsys.exit(7)\n")
    sync(True)
    marker = os.path.join(TOY, "injected")
    env = dict(os.environ, TOY_VAR="boom")
    tails = ['a "b c"', "plain 50%% %TOY_VAR% x", '"q ^ & x" "p|q" r', "a^^^&cd.^^^>" + marker, '"say ""hi""" ^^^^ z', 'a^&b "c^d" %%PATH%%']

    def run_tail(path, tail):
        if os.path.exists(marker):
            os.remove(marker)
        p = subprocess.run('cmd /c ""%s" %s"' % (path, tail), capture_output=True, text=True, env=env)
        return p.returncode, p.stdout, p.stderr, os.path.exists(marker)

    for tail in tails:
        direct, shimmed = run_tail(os.path.join(root, "bin", "toyc.cmd"), tail), run_tail(os.path.join(BIN, "toyc.cmd"), tail)
        check("windows: the shim gives python what the plugin's own .cmd gives it, exit code too: %s" % tail, direct == shimmed and (shimmed[0] == 7 or tail.startswith("a^&b")), (direct, shimmed))  # the last tail is a command cmd itself rejects: the same failure both ways
else:
    NOT_RUN.append("the shim run through cmd.exe (not Windows): the shim's text is checked, its arguments and exit code are not")

# #456: the sh shim, run by Git Bash by its bare name (as Claude Code's Bash tool runs `apex`): arguments and the exit code pass through.
# Seen failing before the sh shim: "bash: toyc: command not found" (exit 127).
GIT_BASH = None
if REAL_WINDOWS and HOST_GIT:
    up = os.path.dirname(HOST_GIT)
    for _ in range(4):
        for rel in (("bin",), ("usr", "bin")):
            if GIT_BASH is None and os.path.isfile(os.path.join(up, *rel, "bash.exe")):
                GIT_BASH = os.path.join(up, *rel, "bash.exe")
        up = os.path.dirname(up)
if GIT_BASH:
    reset()
    root = plugin("toy", cmds=("toyc",))
    write(os.path.join(root, "bin", "toyc"), "#!/bin/sh\nprintf '%s|' \"$@\"\nexit 7\n")
    sync(True)
    p = subprocess.run([GIT_BASH, "-c", "PATH=\"$(cygpath -u '%s'):/usr/bin\"; toyc a 'b c' \"\\$HOME\"" % BIN], capture_output=True, text=True)
    check("windows: Git Bash runs the sh shim by its bare name, arguments and exit code through", (p.returncode, p.stdout) == (7, "a|b c|$HOME|"), (p.returncode, p.stdout, p.stderr))
else:
    NOT_RUN.append("the sh shim run by Git Bash (not Windows, or no Git Bash beside git)")

# --- `plasma skills` itself: scripts/sync/relink_skills.py calls the step, also when the checkout holds no skill ------------------------
import contextlib  # noqa: E402
import io  # noqa: E402
reset()
plugin("toy", cmds=("toyc",) if REAL_WINDOWS else (), entries=() if REAL_WINDOWS else ("toyc",))
if REAL_WINDOWS or SYMLINKS:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        mod = lib.load_module("relink_skills_under_test", os.path.join(sandbox.PLASMA, "scripts", "sync", "relink_skills.py"))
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
    check("row %s: FAILs naming `plasma skills --apply` when the link was never made" % shape, r.level == "FAIL" and "plasma skills --apply" in r.detail, (r.level, r.detail))
    sync(True, windows=windows)
    r = row(windows=windows)
    check("row %s control: FAILs naming the folder when ~/.local/bin is not on PATH" % shape, r.level == "FAIL" and "not on PATH" in r.detail and "~" in r.detail, (r.level, r.detail))
    set_path(os.path.join(TOY, "elsewhere"), BIN)
    r = row(windows=windows)
    name = "toyc.cmd" if windows else "toyc"
    if REAL_WINDOWS == windows or not windows and not REAL_WINDOWS:
        check("row %s: PASSes and says how many it looked at" % shape, r.level == "PASS" and ("2 entries" if windows else "1 entry") in r.detail and "1 plugin" in r.detail
              and ("1 as Git Bash finds" in r.detail) == windows, (r.level, r.detail))
    else:
        NOT_RUN.append("row %s PASS: shutil.which on this system does not find a %s" % (shape, "shim" if windows else "link"))
    # another toyc earlier on PATH
    other = sandbox.fake_tool(os.path.join(TOY, "first"), "toyc")
    set_path(os.path.join(TOY, "first"), BIN)
    r = row(windows=windows)
    if REAL_WINDOWS == windows:
        check("row %s control: FAILs naming what it resolves to when another toyc is first on PATH" % shape, r.level == "FAIL" and "first" in r.detail, (r.level, r.detail))

# N3: the plugin's own bin/ on PATH (Claude Code does it) neither counts as the link nor hides a missing one
host = REAL_WINDOWS or SYMLINKS  # the host's shape: a link that shutil.which finds is a .cmd on Windows, a symlink elsewhere
if host:
    reset()
    plugin("toy", entries=("toyc",), cmds=("toyc",) if REAL_WINDOWS else ())
    sync(True)
    set_path(plugin_bin(), BIN)
    r = row()
    check("row N3: the plugin's own bin/ ahead of ~/.local/bin on PATH still PASSes through the link", r.level == "PASS", (r.level, r.detail))
    set_path(plugin_bin())
    r = row()
    check("row N3 control: the plugin's own bin/ alone on PATH is a FAIL", r.level == "FAIL" and "not on PATH" in r.detail, (r.level, r.detail))
else:
    NOT_RUN.append("row N3: no link a PATH search finds on this system")

# N4: an entry whose name already resolves elsewhere on PATH is refused, named, never shadowed
for shape, windows in (("posix", False), ("windows", True)):
    if shape == "posix" and not SYMLINKS:
        continue
    reset()
    plugin("toy", entries=("toyc", "fine"), cmds=("toyc", "fine") if windows else ())
    sandbox.fake_tool(os.path.join(TOY, "usr-bin"), "toyc")
    set_path(os.path.join(TOY, "usr-bin"), EMPTY)
    lines, failed = sync(False, windows=windows)
    check("shadow %s: a dry-run names the entry and what it would shadow" % shape, any("toyc" in l and "already resolves" in l and "usr-bin" in l for l in lines), lines)
    lines, failed = sync(True, windows=windows)
    # on real Windows the other toyc is a .cmd, which Git Bash does not find: its sh shim is made; a faked Windows finds the other by its bare name
    shadowed = (["fine", "fine.cmd", "toyc"] if REAL_WINDOWS else ["fine", "fine.cmd"]) if windows else ["fine"]
    check("shadow %s control: a name found elsewhere on PATH is not linked, the others are" % shape, listing() == shadowed and not failed, (lines, listing()))
    set_path(os.path.join(TOY, "usr-bin"), BIN)
    r = row(windows=windows)
    check("shadow %s: the row FAILs naming it" % shape, r.level == "FAIL" and "already resolves" in r.detail and "toyc" in r.detail, (r.level, r.detail))
    os.remove(os.path.join(TOY, "usr-bin", "toyc.cmd" if REAL_WINDOWS else "toyc"))
    lines, failed = sync(True, windows=windows)
    check("shadow %s: with the other gone the entry is linked" % shape, listing() == (["fine", "fine.cmd", "toyc", "toyc.cmd"] if windows else ["fine", "toyc"]), (lines, listing()))

# the gate: a non-Claude harness on (agy or codex), else nothing is written and the row is a SKIP
for shape, windows in (("posix", False), ("windows", True)):
    if shape == "posix" and not SYMLINKS:
        continue
    for on in ({"agy": True}, {"codex": True}):
        reset()
        integrations(**on)
        plugin("toy", entries=("toyc",), cmds=("toyc",) if windows else ())
        lines, failed = sync(True, windows=windows)
        check("gate %s: with %s on the step links" % (shape, ", ".join(on)), bool(listing()) and not failed, (lines, listing()))
    reset()
    integrations(agy=True)
    plugin("toy", entries=("toyc",), cmds=("toyc",) if windows else ())
    sync(True, windows=windows)
    write(os.path.join(BIN, "mine"), "mine\n")
    integrations()  # every integration off
    lines, failed = sync(True, windows=windows)
    check("gate %s control: with none on the step removes its own and leaves the foreign file, and says why" % shape,
          not failed and listing() == ["mine"], (lines, listing()))
    shutil.rmtree(BIN)
    lines, failed = sync(True, windows=windows)
    check("gate %s control: with none on the step writes nothing (not even ~/.local/bin)" % shape, not os.path.lexists(BIN) and not failed and any("NOT RUN, NOT ARMED" in l for l in lines), (lines, listing()))
    r = row(windows=windows)
    check("gate %s: with none on the row is a SKIP, NOT RUN, NOT ARMED, naming the integrations" % shape, r.level == "SKIP" and "NOT RUN, NOT ARMED" in r.detail and "agy" in r.detail and "codex" in r.detail, (r.level, r.detail))

# G1: an entry whose name is not a plain command name, or that is a symlink leaving the plugin's folder, is refused and named
for shape, windows in (("posix", False), ("windows", True)):
    if not SYMLINKS:
        continue
    reset()
    root = plugin("toy", entries=("fine", "-dash", "has space"), cmds=("fine", "-dash", "has space") if windows else ())
    outside = os.path.join(TOY, "outside-file")
    write(outside, "#!/bin/sh\n" if not windows else "@exit /b 0\r\n")
    os.symlink(outside, os.path.join(root, "bin", "esc.cmd" if windows else "esc"))
    if windows:
        os.symlink(outside, os.path.join(root, "bin", "esc"))
    lines, failed = sync(True, windows=windows)
    have = listing()
    check("names %s: only the plain, inside entry is linked" % shape, have == (["fine", "fine.cmd"] if windows else ["fine"]) and not failed, (lines, have))
    check("names %s: each refused entry is named" % shape, all(any(n in l and "not made reachable" in l for l in lines) for n in ("-dash", "has space", "esc")), lines)
    set_path(BIN)
    r = row(windows=windows)
    check("names %s: the row FAILs naming them" % shape, r.level == "FAIL" and "esc" in r.detail and "-dash" in r.detail, (r.level, r.detail))

# G3: a plugin with nothing reachable still says what it left out, and the row says so
reset()
plugin("toy")  # on Windows an entry that is neither a .cmd nor an sh script, with no .cmd beside it: nothing is reachable
write(os.path.join(plugin_bin(), "bare.ps1"), "Write-Output bare\r\n")
lines, failed = sync(True, windows=True)
check("notes: a plugin with nothing reachable still prints what it left out", any("bare" in l and "no .cmd" in l for l in lines) and not failed, lines)
r = row(windows=True)
check("notes: the row is a SKIP naming what was left out, NOT RUN, NOT ARMED", r.level == "SKIP" and "NOT RUN, NOT ARMED" in r.detail and "bare" in r.detail and "no .cmd" in r.detail, (r.level, r.detail))

# G2: the row searches PATH's absolute folders only: the current folder is never searched (Windows searches it first), a quoted PATH entry is its folder
host = REAL_WINDOWS or SYMLINKS
if host:
    os.environ.pop("NoDefaultCurrentDirectoryInExePath", None)
    here = os.getcwd()
    try:
        reset()
        plugin("toy", entries=("toyc",), cmds=("toyc",) if REAL_WINDOWS else ())
        sync(True)
        set_path(EMPTY)
        os.chdir(BIN)
        r = row()
        check("row G2: CWD = ~/.local/bin with that folder off PATH is a FAIL, not a PASS", r.level == "FAIL" and "not on PATH" in r.detail, (r.level, r.detail))
        set_path(BIN)
        os.chdir(plugin_bin())
        r = row()
        check("row G2: CWD = the plugin's bin/ with ~/.local/bin on PATH is a PASS, not a FAIL", r.level == "PASS", (r.level, r.detail))
        if REAL_WINDOWS:
            os.chdir(here)
            set_path('"%s"' % plugin_bin(), '"%s"' % BIN)
            r = row()
            check("row G2: quoted PATH entries are read as their folders (the plugin's own bin/ is left out)", r.level == "PASS", (r.level, r.detail))
    finally:
        os.chdir(here)
else:
    NOT_RUN.append("row G2: no link a PATH search finds on this system")

if NOT_RUN:
    print("NOT RUN, NOT ARMED:", "; ".join(NOT_RUN))
sandbox.cleanup(bool(failures))
print("FAIL: %d check(s) failed" % len(failures) if failures else "ok")
sys.exit(1 if failures else 0)
