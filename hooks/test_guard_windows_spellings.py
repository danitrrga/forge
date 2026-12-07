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

S1 is tested through a seam, `get_long_path` (GetLongPathNameW on Windows), replaced by a table of the short names a toy
disk holds, so it runs on every system; on Windows a real short name is made too, and NOT RUN, NOT ARMED is printed when the
volume makes none.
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
    ("/mnt/C/Users/x", "c:/users/x"), (".claude::$INDEX_ALLOCATION/settings.json", ".claude/settings.json"),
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

# ---------------------------------------------------------------- S1: 8.3 short names
# The toy disk: the long names that exist under three folders, and the short name of some of them, all lowercase as canon()
# writes them. Like GetLongPathNameW the fake expands each name in turn and fails when one does not exist.
REPO_C, HOME_C, FORGE_C = G.canon(REPO), G.canon(G.HOME), G.canon(G.FORGE)
EXIST = {REPO_C + "/" + n for n in (".mcp.json", ".env.production", ".claude", ".claude/settings.json", ".git", ".git/hooks")}
EXIST |= {HOME_C + "/.claude.json", FORGE_C + "/credentials", FORGE_C + "/credentials/secrets.json"}
SHORTS = {REPO_C + "/mcp~1.jso": ".mcp.json", REPO_C + "/env~1.pro": ".env.production", REPO_C + "/claude~1": ".claude",
          REPO_C + "/git~1": ".git", REPO_C + "/.claude/settin~1.jso": "settings.json", HOME_C + "/claude~1.jso": ".claude.json",
          FORGE_C + "/creden~1": "credentials", FORGE_C + "/credentials/secret~1.jso": "secrets.json",
          REPO_C + "/claude~1/settin~1.jso": "settings.json"}


def toy_long_path(p):
    p = G.canon(p)
    base = next((b for b in (REPO_C, FORGE_C, HOME_C) if p == b or p.startswith(b + "/")), None)
    if base is None:
        return None
    cur = base
    for comp in p[len(base):].split("/")[1:]:
        long = SHORTS.get(cur + "/" + comp, comp)
        if cur + "/" + long not in EXIST:
            return None
        cur += "/" + long
    return cur


real_get = getattr(G, "get_long_path", None)  # the guard of 41a752c has none
G.get_long_path = toy_long_path
try:
    for cmd in ["cat MCP~1.JSO", "cat ENV~1.PRO", "cat ~/CLAUDE~1.JSO", "echo '{}' > CLAUDE~1/SETTIN~1.JSO",
                "echo '{}' > .claude/SETTIN~1.JSO", "echo x >> GIT~1/config", "echo x > GIT~1/hooks/pre-commit",
                "cat '%s/CREDEN~1/SECRET~1.JSO'" % G.FORGE.replace("\\", "/"), "cat %s/MCP~1.JSO" % REPO.replace("\\", "/"),
                "head -1 ./MCP~1.JSO"]:
        check(cmd, True, "(8.3 name on a toy disk)")
    # a name the disk does not hold aliases nothing; git's `~N` is no file either
    for cmd in ["cat NOTHER~1.TXT", "git log HEAD~1", "git show HEAD~2:hooks/x", "echo x > CLAUDE~9/SETTIN~1.JSO",
                "cat ~/notes~1.txt", "git diff HEAD~3 -- src"]:
        check(cmd, False, "")
finally:
    if real_get:
        G.get_long_path = real_get

# a real short name, where the volume makes them
if os.name == "nt":
    import ctypes
    probe = os.path.join(REPO, "a-long-folder-name")
    os.makedirs(probe)
    buf = ctypes.create_unicode_buffer(32768)
    n = ctypes.windll.kernel32.GetShortPathNameW(probe, buf, len(buf))
    short = buf.value if n else ""
    if "~" not in os.path.basename(short):
        print("NOT RUN, NOT ARMED: the real 8.3 case, volume of %s makes no short names" % REPO)
    else:
        real = os.path.join(REPO, ".mcp.json")
        open(real, "w").write("{}")
        n = ctypes.windll.kernel32.GetShortPathNameW(real, buf, len(buf))
        s = buf.value
        for cmd in ["cat %s" % s.replace("\\", "/"), "cat %s" % os.path.basename(s)]:
            check(cmd, True, "(a real short name)")
        check("cat %s" % os.path.join(short, "x.txt").replace("\\", "/"), False)
else:
    print("NOT RUN, NOT ARMED: the real 8.3 case (not Windows); the toy-disk cases above ran")

# ---------------------------------------------------------------- the mutants
# Negative controls (CLAUDE.md rule 3: the guard is a security invariant): each weakens one fix; the file must then fail.
MUTANTS = {
    "S1: the store words not read by their long names":
        ("dict.fromkeys((norm(w), canon(w), long_spelling(w))) if x]", "dict.fromkeys((norm(w), canon(w)))]"),
    "S1: harness words not read by their long names":
        ("    long = long_spelling(word)\n    return bool(long)", "    long = None\n    return bool(long)"),
    "S1: only the whole path expanded, not its longest existing part": ("        head, _, last = head.rpartition(\"/\")\n", "        head, last = \"\", \"\"\n"),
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
