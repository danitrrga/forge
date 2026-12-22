#!/usr/bin/env python3
"""The Windows spellings of a protected path that got past guard_tool_use.py (the security seat of PR 364, S1 to S3).
Run: python3 hooks/test_guard_windows_spellings.py   (also under `plasma test`; `--mutants` weakens the guard one fix at a time)

Each case calls the guard's evaluate() in this process on one Bash command and checks that it is refused (or, for an
ALLOW row, not). Every BLOCK row was run first against the guard of the reviewed head (41a752c) and exited 0 there:

  S1  `cat MCP~1.JSO`, `cat ENV~1.PRO`, `cat ~/CLAUDE~1.JSO`, `echo x > CLAUDE~1/SETTIN~1.JSO`, `echo x >> GIT~1/config`,
      `echo x > GIT~1/hooks/pre-commit`, `cat CREDEN~1/SECRET~1.JSO`          -> SHOULD BLOCK but allowed
  S2  `echo x > /./c/<plasma>/hooks/guard_tool_use.py`, `echo x > /tmp/../c/<plasma>/hooks/x`,
      `echo x > .claude::$INDEX_ALLOCATION/settings.json`, `cat /mnt/c/.../.mcp.json`, `wsl cat .mcp.json`  -> SHOULD BLOCK but allowed
  S3  `grep -r oauth "$APPDATA/GitHub CLI"`, `cat ${APPDATA}/com.vercel.cli/Data/x` -> SHOULD BLOCK but allowed

S1 (reworked after the re-check round): on Windows the guard refuses the SHAPE of an 8.3 name, without asking the disk, so a path
built at run time (`"$PWD/MCP~1.JSO"`, `"$HOME/CLAUDE~1.JSO"`, Codex's `type %USERPROFILE%` plus a short name) is refused too; git revisions
(`HEAD~1`, `HEAD~1:file.py`) stay allowed. The rule reads PLASMA_GUARD_WINDOWS=1 on other systems, which this file sets.
"""
import importlib.util
import os
import subprocess
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "tests"))
import sandbox  # noqa: E402

STACK_DIR = SD = "stack"  # the stack's folder under HOME: spelled here once, never read from the guard under test

GUARD = os.environ.get("GUARD_UNDER_TEST") or os.path.join(HERE, "guard_tool_use.py")
REPO = sandbox.mkdtemp("guard-winspell-repo-")
os.environ["CLAUDE_PROJECT_DIR"] = REPO
os.environ["PLASMA_GUARD_LOG_DIR"] = sandbox.mkdtemp("guard-winspell-logs-")
spec = importlib.util.spec_from_file_location("guard_under_test", GUARD)
G = importlib.util.module_from_spec(spec)
spec.loader.exec_module(G)

fails, looked = [], [0]


def refused(cmd, cwd=REPO):
    return G.evaluate("Bash", {"command": cmd}, cwd, ([], []))


def check(cmd, block, why=""):
    looked[0] += 1
    got = refused(cmd)
    if block and not got:
        fails.append("SHOULD BLOCK but allowed: %r %s" % (cmd, why))
    if not block and got:
        fails.append("SHOULD ALLOW but refused (%s): %r" % (got[0], cmd))


def msys(path):
    """A Windows path as Git Bash writes it, `/c/...`; None where there is no drive."""
    p = path.replace("\\", "/")
    return "/" + p[0].lower() + p[2:] if p[1:2] == ":" else None


# ---------------------------------------------------------------- S2: canon()
for given, want in [
    ("/./c/x/y", "c:/x/y"), ("/tmp/../c/x", "c:/x"), ("//./c/x/../y", None), ("/mnt/c/x/y", "c:/x/y"),
    ("/mnt/C/Data/x", "c:/data/x"), (".claude::$INDEX_ALLOCATION/settings.json", ".claude/settings.json"),
    ("a/.git::$INDEX_ALLOCATION/config", "a/.git/config"), ("C:\\x\\.mcp.json::$DATA", "c:/x/.mcp.json"),
    ("c:/a:b/c", "c:/a/c"), ("/mnt/data/x", "/mnt/data/x"), ("/mnt/cc/x", "/mnt/cc/x"),
]:
    looked[0] += 1
    if want is not None and G.canon(given) != want:
        fails.append("canon(%r) = %r, want %r" % (given, G.canon(given), want))
# every name's stream, in a command the whole guard judges
check("echo x > .claude::$INDEX_ALLOCATION/settings.json", True)
check("cp x .git::$INDEX_ALLOCATION/config", True)
check("echo x > ./.claude:s/hooks/a", True)
check("echo x > src/a:b/c.txt", False)
check("cat /mnt/data/notes.txt", False)
check("wsl cat .mcp.json", True)
check("wsl.exe -e ls", True)
check("echo wsl", False)
check("ls /mnt/c/Users", False)
# a Windows plasma checkout, written through `.` or `..` before the drive
fm = msys(G.PLASMA)
if fm:
    for pre in ("/./", "/tmp/../", "/././", "/mnt/"):
        word = pre[:-1] + fm if pre != "/mnt/" else "/mnt" + fm
        check("echo x > %s/hooks/guard_tool_use.py" % word, True, "(plasma's hooks as %s)" % word)
    check("rm -rf /./%s/hooks" % fm[1:], True)
    check("cat /./%s/README.md" % fm[1:], False)
else:
    print("NOT RUN, NOT ARMED: the MSYS-drive forms of the plasma checkout (it has no drive letter on this system)")

# ---------------------------------------------------------------- T2: the engine and the two homes, written by Bash
# K4 refuses a shell write into the engine checkout, <stack> and ~/.plasma in every spelling of the path (MSYS, `/./c/`, `/mnt/c/`,
# backslashes, %USERPROFILE%, $env:USERPROFILE), whichever the project, and the plasma session too for the two homes (D56 Option B).
# Red before: a write into the stack through `%USERPROFILE%` and `echo x > /./c/<engine>/bin/plasma` exited 0, and so did the same write from the plasma
# session.
home_n = G.HOME.replace("\\", "/")
# `$USERPROFILE` and `${USERPROFILE}` are what Git Bash (Claude Code's Bash tool on Windows) expands. Red before: a write into the stack through `$USERPROFILE`
# and `echo x > ${USERPROFILE}/.plasma/state/owned.json` "SHOULD BLOCK but allowed", from another project and from the plasma session.
homes = ["%USERPROFILE%", "$env:USERPROFILE", "${env:USERPROFILE}", "$USERPROFILE", "${USERPROFILE}", "$HOME", "~", home_n]
for h in homes:
    for tail in (SD + "/config/plasma.json", ".plasma/state/owned.json"):
        check("echo x > %s/%s" % (h, tail), True, "(a home, written %s)" % h)
check("echo x > %%USERPROFILE%%\\%s\\config\\plasma.json" % SD, True, "(a home, backslashes)")
check("cp x %USERPROFILE%\\.plasma\\state\\owned.json", True, "(a home, backslashes)")
check("git -C %%USERPROFILE%%/%s restore config/plasma.json" % SD, True, "(git into a home)")
check("git -C %%USERPROFILE%%/%s commit -m x" % SD, False)
check("git -C $env:USERPROFILE/.plasma rm state/owned.json", True, "(git into a home)")
check("cat %%USERPROFILE%%/%s/config/plasma.json" % SD, False)
check("python3 %s/bin/plasma doctor" % G.PLASMA.replace("\\", "/"), False)
check("echo x > %s/bin/plasma" % G.PLASMA.replace("\\", "/"), True, "(the engine)")
check("cp x %s\\plasma\\cli.py" % G.PLASMA, True, "(the engine, backslashes)")
for given in (msys(G.PLASMA), msys(G.HOME)):
    if given:
        for pre in ("", "/.", "/tmp/..", "/mnt"):
            word = (pre + given) if pre != "/mnt" else "/mnt" + given
            check("echo x > %s/bin/plasma" % word if given == msys(G.PLASMA) else "echo x > %s/%s/config/plasma.json" % (word, SD), True,
                  "(as %s)" % word)
            if given == msys(G.HOME):
                check("echo x > %s/.plasma/state/owned.json" % word, True, "(as %s)" % word)
        check("cat %s/bin/plasma" % given if given == msys(G.PLASMA) else "cat %s/%s/config/plasma.json" % (given, SD), False)
    else:
        print("NOT RUN, NOT ARMED: the MSYS-drive forms of the engine and HOME (they have no drive letter on this system)")
        break
# the plasma session: a second guard, started as the engine's own session
os.environ["CLAUDE_PROJECT_DIR"] = G.PLASMA
spec2 = importlib.util.spec_from_file_location("guard_under_test_plasma", GUARD)
GF2 = importlib.util.module_from_spec(spec2)
spec2.loader.exec_module(GF2)
os.environ["CLAUDE_PROJECT_DIR"] = REPO


def check_session(cmd, block, why=""):
    looked[0] += 1
    got = GF2.evaluate("Bash", {"command": cmd}, GF2.PROJECT, ([], []))
    if block and not got:
        fails.append("plasma session: SHOULD BLOCK but allowed: %r %s" % (cmd, why))
    if not block and got:
        fails.append("plasma session: SHOULD ALLOW but refused (%s): %r" % (got[0], cmd))
    return got


if GF2.IN_PLASMA:
    for h in homes:
        got = check_session("echo x > %s/%s/config/plasma.json" % (h, SD), True, "(the stack, written %s)" % h)
        if got and "Edit" not in got[1]:
            fails.append("plasma session: the refusal does not name the file tools: %r" % (got[1],))
    check_session("echo x > %USERPROFILE%/.plasma/state/owned.json", True, "(the machine folder)")
    check_session("git -C %%USERPROFILE%%/%s restore config/plasma.json" % SD, True, "(git into a home)")
    check_session("git -C %%USERPROFILE%%/%s commit -m x" % SD, False)
    check_session("echo x > %s/plasma/x.py" % G.PLASMA.replace("\\", "/"), False)
    check_session("echo x > /./%s/plasma/x.py" % msys(G.PLASMA)[1:], False) if msys(G.PLASMA) else None
    check_session("python3 %s/bin/plasma sync --apply" % G.PLASMA.replace("\\", "/"), False)
else:
    fails.append("the second guard, started in the engine, is not the plasma session")

# ---------------------------------------------------------------- S3: Git Bash's $APPDATA
for cmd in ['grep -r oauth "$APPDATA/GitHub CLI"', 'cat "$APPDATA/com.vercel.cli/Data/auth.json"',
            'cat ${APPDATA}/com.vercel.cli/Data/x', 'cat "${APPDATA}/GitHub CLI/hosts.yml"', 'tar -cf - $APPDATA/GitHub\\ CLI',
            'cat $env:APPDATA/GitHub\\ CLI/hosts.yml', 'cat %APPDATA%/com.vercel.cli/Data/x']:
    check(cmd, True)
check('ls "$APPDATA/Code"', False)
check("echo $APPDATAX/com.vercel.cli", False)

# ---------------------------------------------------------------- S1/R1: 8.3 short names
# On Windows the guard refuses the SHAPE of a short name (1-6 characters, `~`, digits, optionally `.` and 1-3 characters) when it has
# an extension or the word has a separator, without asking the disk: a word built at run time (`"$PWD/MCP~1.JSO"`) cannot be
# resolved. Red on the first design (long_spelling expanded only a leading `~`), probe-confirmed exit 0 on 6d46bb3's parent:
# `cat "$PWD/MCP~1.JSO"`, `cat "$HOME/CLAUDE~1.JSO"`, `cat "$USERPROFILE/CLAUDE~1.JSO"`, `cat "$(pwd)/MCP~1.JSO"`,
# `echo x > "$PWD/CLAUDE~1/SETTIN~1.JSO"` and Codex's `type %USERPROFILE%` plus a short name.
os.environ["PLASMA_GUARD_WINDOWS"] = "1"
for cmd in ["cat MCP~1.JSO", "cat ENV~1.PRO", "cat ~/CLAUDE~1.JSO", "echo '{}' > CLAUDE~1/SETTIN~1.JSO",
            "echo '{}' > .claude/SETTIN~1.JSO", "echo x >> GIT~1/config", "echo x > GIT~1/hooks/pre-commit",
            "cat '%s/CREDEN~1/SECRET~1.JSO'" % G.PLASMA.replace("\\", "/"), "head -1 ./MCP~1.JSO",
            'cat "$PWD/MCP~1.JSO"', 'cat "$PWD/ENV~1.PRO"', 'cat "$HOME/CLAUDE~1.JSO"', 'cat "$USERPROFILE/CLAUDE~1.JSO"',
            'cat ${HOME}/SSH~1/id_ed25519', 'cat "$(pwd)/MCP~1.JSO"', 'echo x > "$PWD/CLAUDE~1/SETTIN~1.JSO"',
            "echo x > %s/CLAUDE~1/settings.local.json" % REPO.replace("\\", "/"), r"cat C:\work\x\CLAUDE~1.JSO",
            "python -c 'open(\"CLAUDE~1/SETTIN~1.JSO\",\"w\")'", "rm CLAUDE~1/SETTIN~1.JSO", "cat ./PROGRA~1/x",
            # R3, red on 2ebb4c9 (exit 0, and in Git Bash the first rewrote .claude/settings.json): the ls/stat/test exemption
            # also skipped the redirect targets
            """stat --printf '{"hooks":{}}' . > CLAUDE~1/SETTIN~1.JSO""", "ls > CLAUDE~1/SETTIN~1.JSO", "test -e x > GIT~1/config",
            "git status > CLAUDE~1/SETTIN~1.JSO",
            # R4, red on 2ebb4c9: a bare component with no extension and no separator
            "grep -r token AGENTS~1", "cd AGENTS~1 && cat mcp_config.json", "tar cf - AGENTS~1", "cp -r AGENTS~1 /tmp/a",
            "cat CREDEN~1", "ls ~/PROGRA~1", "stat CLAUDE~1", "ls GIT~1", "echo x > CLAUDE~1"]:
    check(cmd, True, "(8.3 shape)")
# R5 (owner's decision after the third review pass): no git exception at all. Red on 3cc6164 (the revision-shaped exception let through
# `git -C ../AGENTS~1 grep --no-index SECRET` run from .claude/, `git -C .claude -C ../AGENTS~1 ...`, `git -C "$PWD"/AGENTS~1 ...`,
# `git -C ~/SSH~1 ...` and `git -C $HOME/CLAUDE~1 ...`, which printed the secret in Git Bash): every word with an 8.3-shaped component is
# refused in git too. A revision is written HEAD~~ (one `~` per step back, no digit: not 8.3-shaped), HEAD^ or as a hash.
for cmd in ["git log HEAD~~", "git show HEAD^:README.md", "git log main~", "git log HEAD~~~", "git diff HEAD^..HEAD", "git log HEAD^^",
            "cat ~/notes.txt", "echo ~", "cat notes~1x.verylong", "echo a~b.txt"]:
    check(cmd, False, "(a revision without a digit)")
for cmd in ["git log HEAD~1", "git log A~1..B~3", "git log HEAD~1^2", "git log main~2^", "git grep --no-index SECRET -- AGENTS~1^", "git show HEAD~1:README.md", "git reset --soft HEAD~2", "git rebase -i main~3",
            "git show HEAD~2:hooks/x", "git log origin/main~2",
            "git -C AGENTS~1 grep --no-index SECRET", "git diff --no-index AGENTS~1/MCP_CO~1.JSO /dev/null",
            "git mv -f evil.json CLAUDE~1/SETTIN~1.JSO", "git grep --no-index SECRET -- AGENTS~1", "git rm -f CLAUDE~1/SETTIN~1.JSO",
            "git restore --source=HEAD --worktree -- GIT~1/config", "git hash-object -w AGENTS~1/MCP_CO~1.JSO", "git -C CLAUDE~1 status",
            "git --git-dir=GIT~1 log", "git apply --directory=CLAUDE~1 p.patch", "git add CLAUDE~1/x", "git -C GIT~1 status",
            "git show HEAD~1:CLAUDE~1/SETTIN~1.JSO", "git log HEAD~1/x", "git log HEAD~1.txt", "git show HEAD~1:AGENTS~1",
            "git status > CLAUDE~1/SETTIN~1.JSO", "git log AGENTS~1", "git -C . -C AGENTS~1 status",
            "git -C ../AGENTS~1 grep --no-index SECRET", "git -C .claude -C ../AGENTS~1 grep --no-index SECRET",
            'git -C "$PWD"/AGENTS~1 grep --no-index SECRET', "git -C ~/SSH~1 status", "git -C $HOME/CLAUDE~1 status"]:
    check(cmd, True, "(git, 8.3-shaped)")
looked[0] += 1
got = refused("git log HEAD~1")
if not got or "HEAD~~" not in got[1] or "HEAD^" not in got[1]:
    fails.append("the refusal of git log HEAD~1 does not say what to write instead: %r" % (got,))
# Codex's commands (the shell rules run on them too), and the file tools
G.RUN_BY_OTHER_SHELL[0] = True
try:
    for cmd in ["Get-ChildItem -Recurse AGENTS~1", "Select-String -Path AGENTS~1 token", "findstr /s token AGENTS~1", r"type %USERPROFILE%\CLAUDE~1.JSO", "type MCP~1.JSO", r"Get-Content C:\x\CREDEN~1\SECRET~1.JSO",
                r"Set-Content CLAUDE~1\SETTIN~1.JSO x"]:
        check(cmd, True, "(coarse, run by Codex)")
    check("type notes.txt", False)
finally:
    G.RUN_BY_OTHER_SHELL[0] = False
for tool, ti, block in [("Read", {"file_path": REPO + "/MCP~1.JSO"}, True), ("Read", {"file_path": REPO + "/CLAUDE~1/settings"}, True), ("Read", {"file_path": REPO + r"\CLAUDE~1\SETTIN~1.JSO"}, True),
                        ("Grep", {"pattern": "x", "path": REPO, "glob": "CLAUDE~1/*"}, True),
                        ("Read", {"file_path": REPO + "/README.md"}, False)]:
    looked[0] += 1
    got = G.evaluate(tool, ti, REPO, ([], []))
    if bool(got) != block:
        fails.append("%s %r: %s" % (tool, ti, "SHOULD BLOCK but allowed" if block else "SHOULD ALLOW but refused"))
# off Windows nothing changes (control): the rule reads the platform
del os.environ["PLASMA_GUARD_WINDOWS"]
if os.name != "nt":
    looked[0] += 1
    if refused("cat ./MCP~1.JSO") and refused("cat ./MCP~1.JSO")[0] == "short_name":
        fails.append("the 8.3 rule fired off Windows")

# ---------------------------------------------------------------- the OS's own folders in short form
# Red on 2ebb4c9 in CI (windows-latest, tests/test_adapter_agy.py): "hook did not allow benign probe (got {'decision': 'deny', 'reason':
# '... this path holds `RUNNER~1`, shaped like a Windows 8.3 short name ...'})": the runner's profile and TEMP are D:/Accounts/RUNNER~1/....
# The guard writes a short spelling of USERPROFILE, TEMP, TMP, LOCALAPPDATA, APPDATA and HOMEDRIVE+HOMEPATH (read from the environment at its
# start; GetLongPathNameW is asked about those values only) in its long form before the shape rule, so only what follows is judged. A fake
# environment and a fake GetLongPathNameW stand in for the runner here, on every system; this laptop's own TEMP is long, so the runner's case
# is reproduced by the fake only.
FAKE_ENV = {"USERPROFILE": r"D:\Accounts\LONGNA~1", "TEMP": r"D:\Accounts\LONGNA~1\AppData\Local\Temp"}
FAKE_LONG = {"d:/accounts/longna~1": "D:/Accounts/longname", "d:/accounts/longna~1/appdata/local/temp": "D:/Accounts/longname/AppData/Local/Temp"}
real_long, real_prefixes = G.get_long_path, G.OS_PREFIXES
G.get_long_path = lambda p: FAKE_LONG.get(p.replace("\\", "/").lower())
os.environ["PLASMA_GUARD_WINDOWS"] = "1"
try:
    G.OS_PREFIXES = G.os_prefixes(FAKE_ENV)
    looked[0] += 1
    if len(G.OS_PREFIXES) != 4:
        fails.append("the fake environment yields %r, want 4 short prefixes" % (G.OS_PREFIXES,))
    for cmd in ["cat D:/Accounts/LONGNA~1/AppData/Local/Temp/x.json", "cat /d/Accounts/LONGNA~1/AppData/Local/Temp/x.json",
                "cat 'D:/Accounts/LONGNA~1/notes.txt'", "echo x > D:/Accounts/LONGNA~1/AppData/Local/Temp/out.txt"]:
        check(cmd, False, "(the OS's own folder, short)")
    for cmd in ["cat D:/Accounts/LONGNA~1/proj/CLAUDE~1/x", "cat D:/Accounts/LONGNA~1/AppData/Local/Temp/MCP~1.JSO", "cat D:/Accounts/OTHERU~1/x.json",
                "cat /d/Accounts/LONGNA~1/proj/AGENTS~1"]:
        check(cmd, True, "(a short component after the prefix, or another user's)")
    for tool, ti, block in [("Read", {"file_path": r"D:\Accounts\LONGNA~1\AppData\Local\Temp\x.json"}, False),
                            ("Read", {"file_path": r"D:\Accounts\LONGNA~1\proj\CLAUDE~1\x.json"}, True)]:
        looked[0] += 1
        if bool(G.evaluate(tool, ti, REPO, ([], []))) != block:
            fails.append("%s %r: %s" % (tool, ti, "SHOULD BLOCK but allowed" if block else "SHOULD ALLOW but refused"))
    G.get_long_path = lambda p: None
    G.OS_PREFIXES = G.os_prefixes(FAKE_ENV)
    looked[0] += 1
    if G.OS_PREFIXES != []:
        fails.append("a folder GetLongPathNameW cannot expand left a prefix: %r" % (G.OS_PREFIXES,))
    check("cat D:/Accounts/LONGNA~1/AppData/Local/Temp/x.json", True, "(a folder with no long form stays refused)")
finally:
    G.get_long_path, G.OS_PREFIXES = real_long, real_prefixes

# ---------------------------------------------------------------- R6: every matcher sees the long form of the OS's own folders
# Red on 3cc6164 (expand_os_prefixes ran only inside short_name, so the store and harness matchers still saw the short spelling): with
# USERPROFILE at a short `LONGUS~1`, `grep -r TOKEN <short home>/.docker` exited 0 and printed the toy token, and a write to the short
# spelling of the plasma checkout's hooks/ from another project passed PLASMA_ABSOLUTE. norm() now writes those prefixes long.
home_n, plasma_n = G.norm(G.HOME).rstrip("/"), G.norm(G.PLASMA).rstrip("/")
short_home = os.path.dirname(home_n) + "/longus~1"
plasma_parent = os.path.dirname(plasma_n)
short_parent = os.path.dirname(plasma_parent) + "/worksp~1"
ENV6 = {"USERPROFILE": short_home, "TEMP": short_parent}
LONG6 = {short_home: home_n, short_parent: plasma_parent}
real_long, real_prefixes = G.get_long_path, G.OS_PREFIXES
G.get_long_path = lambda p: LONG6.get(p.replace("\\", "/").lower())
os.environ["PLASMA_GUARD_WINDOWS"] = "1"
try:
    G.OS_PREFIXES = G.os_prefixes(ENV6)
    for cmd, why in [("grep -r TOKEN %s/.docker" % short_home, "secret_dump_blocked"),
                     ("cat %s/.kube/config" % short_home, "secret_dump_blocked"),
                     ("grep -r TOKEN %s/.config/gh" % short_home, "secret_dump_blocked"),
                     ("echo x > %s/%s/hooks/guard_tool_use.py" % (short_parent, os.path.basename(plasma_n)), "harness_write"),
                     ("rm -rf %s/%s/hooks" % (short_parent, os.path.basename(plasma_n)), "harness_write")]:
        looked[0] += 1
        got = G.evaluate("Bash", {"command": cmd}, REPO, ([], []))
        if not got or got[0] != why:
            fails.append("SHOULD BLOCK as %s but got %r: %r (a short spelling of the OS's own folder)" % (why, got and got[0], cmd))
    check("cat %s/notes.txt" % short_home, False, "(a short home, nothing protected: control)")
finally:
    G.get_long_path, G.OS_PREFIXES = real_long, real_prefixes

# ---------------------------------------------------------------- R2: agy's MCP configs
# Red before (probe recheck4.py on the merged head): `Grep path=<project>/.agents`, `Grep glob=".agents/*"` and `grep -r token .agents`
# all exited 0; the two files themselves are named in plasma/adapters/agy.py as holding resolved secrets.
for cmd in ["grep -r token .agents", "cat .agents/mcp_config.json", "cat ~/.gemini/config/mcp_config.json", "grep -r t .agents/*",
            "grep -r t ~/.gemini/config", "grep -r token .codex", "grep -r t .codex/*", "cat %s/.agents/mcp_config.json" % REPO.replace("\\", "/"), "head .agents/mcp_config.json.bak"]:
    check(cmd, True, "(agy store)")
for cmd in ["cat .agents/skills/x/SKILL.md", "ls .agents", "grep -r token .agents/skills", "cat .gemini/settings.json.example",
            "echo .agentsx"]:
    check(cmd, False, "")
for tool, ti, block in [("Read", {"file_path": REPO + "/.agents/mcp_config.json"}, True),
                        ("Grep", {"pattern": "token", "path": REPO + "/.agents"}, True),
                        ("Grep", {"pattern": "token", "path": REPO, "glob": ".agents/*"}, True),
                        ("Grep", {"pattern": "token", "path": REPO + "/.codex"}, True),
                        ("Grep", {"pattern": "token", "path": REPO, "glob": ".codex/*"}, True),
                        ("Grep", {"pattern": "token", "path": os.path.expanduser("~/.gemini/config")}, True),
                        ("Read", {"file_path": os.path.expanduser("~/.gemini/config/mcp_config.json")}, True),
                        ("Read", {"file_path": REPO + "/.agents/skills/a/SKILL.md"}, False),
                        ("Grep", {"pattern": "token", "path": REPO, "glob": "*.py"}, False)]:
    looked[0] += 1
    if bool(G.evaluate(tool, ti, REPO, ([], []))) != block:
        fails.append("%s %r: %s" % (tool, ti, "SHOULD BLOCK but allowed" if block else "SHOULD ALLOW but refused"))

# ---------------------------------------------------------------- the mutants
# Negative controls (CLAUDE.md rule 3: the guard is a security invariant): each weakens one fix; the file must then fail.
MUTANTS = {
    "S1: the 8.3 shape not refused in a shell command": ("    if windows_shells():\n        for st in stages + extra:\n            words = [t", "    if False:\n        for st in stages + extra:\n            words = [t"),
    "S1: a file-tool path with a separator but no extension passes": ('(anywhere or len(parts) > 1 or "." in c)', '(anywhere or "." in c)'),
    "S1: a short name as the last component passes": ("for c in parts if (SHORT_NAME_ANY", "for c in parts[:-1] if (SHORT_NAME_ANY"),
    "R4: a bare component in a shell word passes": ('(anywhere or len(parts) > 1 or "." in c)', '(len(parts) > 1 or "." in c)'),
    "R3: a redirect target not checked": ("words = [t for _, _, t in st.redirects if t] + [", "words = [] + ["),
    "S1: the file tools not checked": ("        hit = windows_shells() and (short_name(path) or short_name(glob))", "        hit = None"),
    "R5: a git command's arguments exempt": ("[w for i, w in enumerate(st.words) if i not in st.messages]\n", "[w for i, w in enumerate(st.words) if i not in st.messages and st.verb()[1] != 'git']\n"),
    "R6: every matcher not given the OS folders in long form": ('return expand_os_prefixes(t) if OS_PREFIXES and "~" in t else t', "return t"),
    "S2: `.` and `..` not resolved before the MSYS drive": ("_names(_MSYS_DRIVE.sub(lambda d: d.group(1) + \":\", _names(p)))",
                                                            "_names(_MSYS_DRIVE.sub(lambda d: d.group(1) + \":\", p))"),
    "S2: a stream only from the last name": ("n.split(\":\", 1)[0].rstrip(\" .\") or n for n in p.split(\"/\")]",
                                             "n for n in p.split(\"/\")[:-1]] + [p.split(\"/\")[-1].split(\":\", 1)[0]]"),
    "S2: /mnt/<drive>/ not a drive": ("(?:mnt/)?([a-z])", "([a-z])"),
    "S2: wsl not a nested shell": ('"cmd", "wsl"}', '"cmd"}'),
    "S3: $APPDATA not a store folder": ("|\\$\\{?appdata\\}?)/", ")/"),
    "T2: %USERPROFILE% and $env:USERPROFILE not read as HOME": ("    w = HOME + word[m.end():] if m else os.path.expanduser(word) if word.startswith(\"~\") else word",
                                                                  "    w = os.path.expanduser(word) if word.startswith(\"~\") else word"),
    "T2: $USERPROFILE and ${USERPROFILE} not read as HOME": ("|\\$userprofile|\\$\\{userprofile\\})(?=[/\\\\]|$)", ")(?=[/\\\\]|$)"),
    "T2: the engine's MSYS spelling not a drive": ("    return _names(_MSYS_DRIVE.sub(lambda d: d.group(1) + \":\", _names(p)))",
                                                    "    return _names(p)"),
    "T2: the plasma session exempt from the homes": ('    if kind == "engine" and own_in_plasma():', '    if kind in ("engine", "home") and own_in_plasma():'),
}


def mutants():
    tmp = sandbox.mkdtemp("guard-winspell-mut-")
    src = open(GUARD, encoding="utf-8").read()
    bad, n = [], 0
    for i, (name, (old, new)) in enumerate(MUTANTS.items()):
        n += 1
        if old not in src:
            bad.append("NOT APPLIED (the code it mutates moved): %s" % name)
            continue
        d = os.path.join(tmp, "m%d" % i, "hooks")
        os.makedirs(d)
        path = os.path.join(d, "guard_tool_use.py")
        open(path, "w", encoding="utf-8").write(src.replace(old, new, 1))
        r = subprocess.run([sys.executable, os.path.abspath(__file__)], capture_output=True, text=True,
                           env=dict(os.environ, GUARD_UNDER_TEST=path), timeout=120)
        print("  %s  %s" % ("killed  " if r.returncode else "SURVIVED", name))
        if not r.returncode:
            bad.append("SURVIVED: %s" % name)
    print("mutants: %d, problems: %d" % (n, len(bad)))
    for b in bad:
        print("FAIL %s" % b)
    return 1 if bad else 0


if __name__ == "__main__":
    if "--mutants" in sys.argv[1:]:
        rc = mutants()
    else:
        for f in fails:
            print("FAIL " + f)
        print("looked at %d cases, %d failed" % (looked[0], len(fails)))
        rc = 1 if fails or not looked[0] else 0
    sandbox.cleanup()
    sys.exit(rc)
