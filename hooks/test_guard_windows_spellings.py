#!/usr/bin/env python3
"""The Windows spellings of a protected path that got past guard_tool_use.py (the security seat of PR 364, S1 to S3).
Run: python3 hooks/test_guard_windows_spellings.py   (also under `forge test`; `--mutants` weakens the guard one fix at a time)

Each case calls the guard's evaluate() in this process on one Bash command and checks that it is refused (or, for an
ALLOW row, not). Every BLOCK row was run first against the guard of the reviewed head (41a752c) and exited 0 there:

  S1  `cat MCP~1.JSO`, `cat ENV~1.PRO`, `cat ~/CLAUDE~1.JSO`, `echo x > CLAUDE~1/SETTIN~1.JSO`, `echo x >> GIT~1/config`,
      `echo x > GIT~1/hooks/pre-commit`, `cat CREDEN~1/SECRET~1.JSO`          -> SHOULD BLOCK but allowed
  S2  `echo x > /./c/<forge>/hooks/guard_tool_use.py`, `echo x > /tmp/../c/<forge>/hooks/x`,
      `echo x > .claude::$INDEX_ALLOCATION/settings.json`, `cat /mnt/c/.../.mcp.json`, `wsl cat .mcp.json`  -> SHOULD BLOCK but allowed
  S3  `grep -r oauth "$APPDATA/GitHub CLI"`, `cat ${APPDATA}/com.vercel.cli/Data/x` -> SHOULD BLOCK but allowed

S1 (reworked after the re-check round): on Windows the guard refuses the SHAPE of an 8.3 name, without asking the disk, so a path
built at run time (`"$PWD/MCP~1.JSO"`, `"$HOME/CLAUDE~1.JSO"`, Codex's `type %USERPROFILE%` plus a short name) is refused too; git revisions
(`HEAD~1`, `HEAD~1:file.py`) stay allowed. The rule reads FORGE_GUARD_WINDOWS=1 on other systems, which this file sets.
"""
import importlib.util
import os
import subprocess
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "tests"))
import sandbox  # noqa: E402

GUARD = os.environ.get("GUARD_UNDER_TEST") or os.path.join(HERE, "guard_tool_use.py")
REPO = sandbox.mkdtemp("guard-winspell-repo-")
os.environ["CLAUDE_PROJECT_DIR"] = REPO
os.environ["FORGE_GUARD_LOG_DIR"] = sandbox.mkdtemp("guard-winspell-logs-")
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
# a Windows forge checkout, written through `.` or `..` before the drive
fm = msys(G.FORGE)
if fm:
    for pre in ("/./", "/tmp/../", "/././", "/mnt/"):
        word = pre[:-1] + fm if pre != "/mnt/" else "/mnt" + fm
        check("echo x > %s/hooks/guard_tool_use.py" % word, True, "(forge's hooks as %s)" % word)
    check("rm -rf /./%s/hooks" % fm[1:], True)
    check("cat /./%s/README.md" % fm[1:], False)
else:
    print("NOT RUN, NOT ARMED: the MSYS-drive forms of the forge checkout (it has no drive letter on this system)")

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
os.environ["FORGE_GUARD_WINDOWS"] = "1"
for cmd in ["cat MCP~1.JSO", "cat ENV~1.PRO", "cat ~/CLAUDE~1.JSO", "echo '{}' > CLAUDE~1/SETTIN~1.JSO",
            "echo '{}' > .claude/SETTIN~1.JSO", "echo x >> GIT~1/config", "echo x > GIT~1/hooks/pre-commit",
            "cat '%s/CREDEN~1/SECRET~1.JSO'" % G.FORGE.replace("\\", "/"), "head -1 ./MCP~1.JSO",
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
# R5, red on 2bce86c (the exception skipped every git argument; run in Git Bash `git -C AGENTS~1 grep --no-index SECRET` printed the
# secret, `git diff --no-index AGENTS~1/MCP_CO~1.JSO /dev/null` printed the secret file, `git mv -f evil.json CLAUDE~1/SETTIN~1.JSO`
# deleted .claude/settings.json): a git word is allowed only when it is revision-shaped (git_revision): every `~N` followed by the
# end, `:`, `..`, `^` or `~`, never `/`, `\` or `.ext`, not an option, and naming nothing on disk. The disk is a table here: AGENTS~1,
# CLAUDE~1, GIT~1 and CREDEN~1 exist in the project, as on a Windows volume that makes short names.
DISK_REPO = {G.canon(REPO) + "/" + n for n in ("agents~1", "claude~1", "git~1", "creden~1")}
real_lexists = getattr(G, "lexists", None)
G.lexists = lambda p: G.canon(p) in DISK_REPO
try:
    for cmd in ["git log HEAD~1", "git show HEAD~2:hooks/x", "git show HEAD~1:README.md", "git show HEAD~1:file.py", "git diff HEAD~3 -- src",
                "git log main~2", "git log HEAD~1..HEAD~3", "git log A~1..B~3", "git reset --soft HEAD~2", "git rebase -i main~3",
                "git reset --soft HEAD~1", "git rebase -i HEAD~12", "git log HEAD~1^2", "git show HEAD~1~2", "git log origin/main~2",
                "cat ~/notes.txt", "echo ~", "cat notes~1x.verylong", "echo a~b.txt"]:
        check(cmd, False, "(git revision)")
    for cmd in ["git -C AGENTS~1 grep --no-index SECRET", "git diff --no-index AGENTS~1/MCP_CO~1.JSO /dev/null",
                "git mv -f evil.json CLAUDE~1/SETTIN~1.JSO", "git grep --no-index SECRET -- AGENTS~1", "git rm -f CLAUDE~1/SETTIN~1.JSO",
                "git restore --source=HEAD --worktree -- GIT~1/config", "git hash-object -w AGENTS~1/MCP_CO~1.JSO", "git -C CLAUDE~1 status",
                "git --git-dir=GIT~1 log", "git apply --directory=CLAUDE~1 p.patch", "git add CLAUDE~1/x", "git -C GIT~1 status",
                "git show HEAD~1:CLAUDE~1/SETTIN~1.JSO", "git log HEAD~1/x", "git log HEAD~1.txt", "git show HEAD~1:AGENTS~1",
                "git status > CLAUDE~1/SETTIN~1.JSO", "git log AGENTS~1", "git -C . -C AGENTS~1 status"]:
        check(cmd, True, "(git, not a revision)")
finally:
    if real_lexists:
        G.lexists = real_lexists
# the real disk, where the volume makes short names
if os.name == "nt":
    import ctypes
    os.makedirs(os.path.join(REPO, ".claude"), exist_ok=True)
    buf = ctypes.create_unicode_buffer(32768)
    n = ctypes.windll.kernel32.GetShortPathNameW(os.path.join(REPO, ".claude"), buf, len(buf))
    short = os.path.basename(buf.value) if n else ""
    if "~" in short:
        check("git -C %s status" % short, True, "(a real short name)")
        check("git log HEAD~1", False, "(a real disk)")
    else:
        print("NOT RUN, NOT ARMED: the real 8.3 git case, the volume of %s makes no short names" % REPO)
else:
    print("NOT RUN, NOT ARMED: the real 8.3 git case (not Windows); the disk table above ran")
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
del os.environ["FORGE_GUARD_WINDOWS"]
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
os.environ["FORGE_GUARD_WINDOWS"] = "1"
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

# ---------------------------------------------------------------- R2: agy's MCP configs
# Red before (probe recheck4.py on the merged head): `Grep path=<project>/.agents`, `Grep glob=".agents/*"` and `grep -r token .agents`
# all exited 0; the two files themselves are named in forge/adapters/agy.py as holding resolved secrets.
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
    "S1: the 8.3 shape not refused in a shell command": ("    if windows_shells():\n        for st in stages + extra:\n            git = not", "    if False:\n        for st in stages + extra:\n            git = not"),
    "S1: a file-tool path with a separator but no extension passes": ('(anywhere or len(parts) > 1 or "." in c)', '(anywhere or "." in c)'),
    "S1: a short name as the last component passes": ("for c in parts if (SHORT_NAME_ANY", "for c in parts[:-1] if (SHORT_NAME_ANY"),
    "R4: a bare component in a shell word passes": ('(anywhere or len(parts) > 1 or "." in c)', '(len(parts) > 1 or "." in c)'),
    "R3: a redirect target not checked": ("words = [t for _, _, t in st.redirects if t] + [", "words = [] + ["),
    "R3: a command exempt from the rule": ('            git = not st.raw and st.verb()[1] == "git"', '            git = st.verb()[1] in ("git", "ls", "stat", "test", "[", "du")'),
    "S1: the file tools not checked": ("        hit = windows_shells() and (short_name(path) or short_name(glob))", "        hit = None"),
    "R5: a revision word not checked against the disk": ("    return not any(lexists(", "    return True or not any(lexists("),
    "R5: a `~N` followed by a separator or extension passes": ('rev[m.end():m.end() + 1] in ("", "^", "~")', "True"),
    "R5: an option is a revision": ('    if word.startswith("-"):\n        return False\n', "    pass\n"),
    "R5: every git word is exempt": ("not (git and git_revision(x, dirs))", "not git"),
    "OS: the OS's own folders not written in their long form": ("    word = expand_os_prefixes(word)", "    word = word"),
    "S2: `.` and `..` not resolved before the MSYS drive": ("_names(_MSYS_DRIVE.sub(lambda d: d.group(1) + \":\", _names(p)))",
                                                            "_names(_MSYS_DRIVE.sub(lambda d: d.group(1) + \":\", p))"),
    "S2: a stream only from the last name": ("n.split(\":\", 1)[0].rstrip(\" .\") or n for n in p.split(\"/\")]",
                                             "n for n in p.split(\"/\")[:-1]] + [p.split(\"/\")[-1].split(\":\", 1)[0]]"),
    "S2: /mnt/<drive>/ not a drive": ("(?:mnt/)?([a-z])", "([a-z])"),
    "S2: wsl not a nested shell": ('"cmd", "wsl"}', '"cmd"}'),
    "S3: $APPDATA not a store folder": ("|\\$\\{?appdata\\}?)/", ")/"),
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
