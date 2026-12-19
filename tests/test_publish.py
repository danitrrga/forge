#!/usr/bin/env python3
"""`forge lint`, `forge commit`, the allowlist in publish/engine.gitignore and the three
githooks. Every world is a toy repository built under TMPDIR: the hooks are only ever wired
(core.hooksPath) inside one, never in this checkout.

Every planted string is built by concatenation, so this file passes the public list itself (the
last case runs the list over it and over forge/publish.py).

Red messages are quoted in the commit that added this file.
"""
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sandbox  # noqa: E402

failures = []
notrun = []
FORGE = sandbox.FORGE
sys.path.insert(0, FORGE)
from forge import publish as forge_publish  # noqa: E402
from forge import sysutil as forge_sysutil  # noqa: E402

# The two private files exist wherever the data does; a stranger's checkout has neither, and then
# the cases that need them print NOT RUN instead of failing. config/projects/ alone is not the
# data: `forge init` creates it in a stranger's checkout (red there before, M1: "FAIL
# config/publish-deny.txt does not exist", "FAIL publish/engine.gitignore does not exist"). Either
# file present is the data, so a checkout that lost one of them still fails on that one.
#
# A linked worktree never holds the private files (the engine's git ignores them), so a PR that changes
# .gitignore was never compared with publish/engine.gitignore until after the merge (DTC-132, twice). The
# data is then the main checkout's (forge.publish.main_checkout), and the comparison is the main checkout's
# copy against the WORKTREE's .gitignore. Red before, with a line planted in the worktree's .gitignore that the
# main checkout's copy lacks:
#   NOT RUN allowlist cases (no data on this machine)
# and after:
#   FAIL publish/engine.gitignore is the engine's .gitignore, line for line (- copy, + .gitignore) = ["-# docs/: the README's images only; the rest of docs/ is the checkout owner's (forge init writes docs/AGENT-SYSTEM.md).", "+# docs/: the README's images only; the rest of docs/ is the checkout owner's.", '+/planted-drift-line'], want []
# (the first two entries are drift that already existed: the copy never got the comment edit of the system-doc move.)
def _has_data(root):
    return os.path.isdir(os.path.join(root, "config", "projects")) and (
        os.path.exists(os.path.join(root, "config", "publish-deny.txt"))
        or os.path.exists(os.path.join(root, "publish", "engine.gitignore")))


DATA_ROOT = FORGE
if not _has_data(FORGE):
    _main = forge_publish.main_checkout(FORGE)
    if _main and _has_data(_main):
        DATA_ROOT = _main
DENY = os.path.join(DATA_ROOT, "config", "publish-deny.txt")
HAVE_DATA = _has_data(DATA_ROOT)


def want(label, got, expected):
    if got != expected:
        failures.append("%s = %r, want %r" % (label, got, expected))


def has(label, text, *needles):
    for n in needles:
        if n not in text:
            failures.append("%s: output lacks %r, got %r" % (label, n, text[-400:]))


def lacks(label, text, *needles):
    for n in needles:
        if n in text:
            failures.append("%s: output has %r, got %r" % (label, n, text[-400:]))


def j(*parts):
    return "".join(parts)


HOME_DIR = j("/ho", "me/")
USERS_DIR = j("/Us", "ers/")
WIN_USERS_DIR = j("C:\\", "Users\\")
WIN_USERS_LOW = j("D:\\", "users\\")
WIN_HOME_DIR = j("C:\\", "home\\")
WIN_USERS_ESC = j("C:\\\\", "Users\\\\")
WIN_USERS_LOW_ESC = j("D:\\\\", "users\\\\")
WIN_HOME_ESC = j("C:\\\\", "home\\\\")
WIN_USERS_FWD = j("C:/", "Users/")
WIN_USERS_LOW_FWD = j("C:/", "users/")
WIN_USERS_URI_LOW = j("file:///c:/", "users/")
WIN_USERS_URI_UP = j("file:///C:/", "Users/")
WIN_HOME_FWD = j("D:/", "home/")
WIN_USERS_MIX_BF = j("C:\\", "Users/")
WIN_USERS_MIX_FB = j("C:/", "Users\\")
WIN_HOME_MIX_BF = j("D:\\", "home/")
WIN_HOME_MIX_FB = j("D:/", "home\\")
TS_NET = j(".ts", ".net")
TS_NET_UPPER = j(".TS", ".NET")
KEY_HEAD = j("-----BEGIN ", "RSA PRIVATE KEY-----")
PGP_KEY_HEAD = j("-----BEGIN ", "PGP PRIVATE KEY BLOCK-----")
SSH2_KEY_HEAD = j("---- BEGIN ", "SSH2 ENCRYPTED PRIVATE KEY ----")
NOREPLY = j("12345+someone@users", ".noreply.github.com")

TMP = sandbox.mkdtemp("publish-test-")
HOME = os.path.join(TMP, "home")
os.makedirs(HOME)
IDENT = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
ENV = sandbox.bare_env(HOME, TMP, **IDENT)
_n = [0]


def run(argv, cwd, env=None):
    try:
        r = subprocess.run(argv, cwd=cwd, env=env or ENV, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
    except subprocess.TimeoutExpired:
        return 124, "timed out after 60 s: %s" % " ".join(argv[:6])
    return r.returncode, r.stdout + r.stderr


def forge(root, *args):
    return run([sys.executable, os.path.join(root, "bin", "forge")] + list(args), root)


GIT_C = ["-c", "commit.gpgsign=false", "-c", "init.defaultBranch=master", "-c", "maintenance.auto=false",
         "-c", "gc.auto=0"]


def g(root, *args, data=False):
    base = ["git", "--git-dir", os.path.join(root, ".forge-data.git"), "--work-tree", root] if data else ["git", "-C", root]
    return run(base + GIT_C + list(args), root)


def git_out(root, *args, data=False):
    code, out = g(root, *args, data=data)
    if code:
        failures.append("setup: git %s failed: %s" % (" ".join(args), out[-300:]))
    return out.strip()


def write(root, rel, text, mode=None):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w" if isinstance(text, str) else "wb") as f:
        f.write(text)
    if mode:
        os.chmod(p, mode)


_TOY_BASE = None


def toy(name, overlay=False, deny=False, hooks=False):
    """A toy checkout with the real bin/forge, forge/ package and githooks/ in it. With `overlay`: an
    engine history that tracks what its allowlist un-ignores, and a data history beside it."""
    global _TOY_BASE
    if _TOY_BASE is None:
        base = os.path.join(TMP, "_toy_base")
        os.makedirs(os.path.join(base, "bin"))
        shutil.copy2(os.path.join(FORGE, "bin", "forge"), os.path.join(base, "bin", "forge"))
        shutil.copytree(os.path.join(FORGE, "forge"), os.path.join(base, "forge"), ignore=shutil.ignore_patterns("__pycache__"))
        if os.path.isdir(os.path.join(FORGE, "githooks")):
            shutil.copytree(os.path.join(FORGE, "githooks"), os.path.join(base, "githooks"))
        git_out(base, "init", "-q")
        _TOY_BASE = base
    _n[0] += 1
    root = os.path.join(TMP, "%s-%d" % (name, _n[0]))
    shutil.copytree(_TOY_BASE, root)
    if deny and os.path.exists(DENY):
        write(root, "config/publish-deny.txt", open(DENY, "rb").read())
    if overlay:
        write(root, ".gitignore", "/*\n!/bin/\n!/forge/\n!/githooks/\n!/.gitignore\n/.forge-data.git\n__pycache__/\n")
        data = os.path.join(root, ".forge-data.git")
        run(["git", "--git-dir", data, "init", "-q"], root)
        run(["git", "--git-dir", data, "config", "core.worktree", root], root)
        run(["git", "--git-dir", data, "config", "status.showUntrackedFiles", "no"], root)
        write(root, ".forge-data.git/info/exclude", "/.git\n/.forge-data.git\n/bin\n/forge\n/githooks\n/.gitignore\n")
    if hooks:
        git_out(root, "config", "core.hooksPath", "githooks")
    return root


def head(root, data=False):
    code, out = g(root, "rev-parse", "HEAD", data=data)
    return out.strip() if code == 0 else "0" * 40  # no commit yet


def files_of(root, rev="HEAD", data=False):
    code, out = g(root, "show", "--name-only", "--format=", rev, data=data)
    return sorted(out.split()) if code == 0 else ["git failed: " + out.strip()[:80]]


def dirty(root):
    """(the engine's uncommitted lines, the data history's). The data history shares the work tree
    with the engine's allowlist .gitignore, which hides its untracked files from its own status, so
    those are listed from its info/exclude alone."""
    eng = g(root, "status", "--porcelain", "--untracked-files=all")[1].splitlines()
    data = g(root, "status", "--porcelain", "--untracked-files=no", data=True)[1].splitlines()
    excl = os.path.join(root, ".forge-data.git", "info", "exclude")
    data += ["?? " + p for p in g(root, "ls-files", "-o", "--exclude-from=" + excl, data=True)[1].split()
             if not p.startswith(".forge-data.git/")]
    return eng, data


def commit_files(root, msg, *files):
    git_out(root, "add", "-A", "--", *files)
    return g(root, "commit", "-q", "-m", msg)


# --- 1. the public patterns, each seen failing on a planted string and passing on its allowed form
PUBLIC_CASES = [
    # (label, file name, content, expected rule or None)
    ("home path", "a.txt", "x = " + HOME_DIR + "alice/dev\n", "home path"),
    ("home path, a macOS home", "a.txt", "x = " + USERS_DIR + "bob/dev\n", "home path"),
    ("home path, the documentation name passes", "a.txt", "x = " + HOME_DIR + "user/dev\n", None),
    # A user name starts with a letter, a digit or an underscore: a dot directory right under the home root is a toy path.
    ("home path, a dot directory under the root is not a user", "a.txt", "x = " + HOME_DIR + ".claude/skills " + HOME_DIR + ".codex\n", None),
    ("home path, a user's own dot directory still hits", "a.txt", "x = " + HOME_DIR + "alice/.claude/skills\n", "home path"),
    ("home path, a user name that starts with an underscore still hits", "a.txt", "x = " + HOME_DIR + "_svc/dev\n", "home path"),
    # Windows drive-letter home paths hit case-insensitively; lowercase `/users/` REST paths stay allowed.
    # Red against 56030b2 before the fix (34 failures): each of the Windows Users/users/home, uppercase
    # tailnet, and PGP private key block cases exited 0 with "PASS lint: 1 file(s) checked (public list)"
    # under --all and --staged, and direct public_hits() returned [].
    ("home path, a Windows Users path", "a.txt", "x = " + WIN_USERS_DIR + "alice\\dev\\repo\n", "home path"),
    ("home path, a lowercase Windows users path", "a.txt", "x = " + WIN_USERS_LOW + "bob\\notes.md\n", "home path"),
    ("home path, a Windows home path", "a.txt", "x = " + WIN_HOME_DIR + "alice\\dev\n", "home path"),
    ("home path, a JSON-escaped Windows Users path", "a.txt", 'x = "' + WIN_USERS_ESC + 'alice\\\\x"\n', "home path"),
    ("home path, a JSON-escaped lowercase Windows users path", "a.txt", 'x = "' + WIN_USERS_LOW_ESC + 'bob\\\\notes.md"\n', "home path"),
    ("home path, a JSON-escaped Windows home path", "a.txt", 'x = "' + WIN_HOME_ESC + 'alice\\\\repo"\n', "home path"),
    ("home path, a forward-slash lowercase Windows users path", "a.txt", "x = " + WIN_USERS_LOW_FWD + "alice/dev\n", "home path"),
    ("home path, a file URI lowercase Windows users path", "a.txt", WIN_USERS_URI_LOW + "alice/repo\n", "home path"),
    ("home path, a forward-slash Windows home path", "a.txt", "x = " + WIN_HOME_FWD + "bob/dev\n", "home path"),
    # Red against 4f47dca before widening the WIN_HOME_RE pre-check (28 failures): the four mixed-separator
    # Windows paths exited 0 ("PASS lint: 1 file(s) checked (public list)") under --all/--staged and public_hits() = [].
    ("home path, a mixed-separator Windows Users path (backslash-slash)", "a.txt", "x = " + WIN_USERS_MIX_BF + "alice/dev\n", "home path"),
    ("home path, a mixed-separator Windows Users path (slash-backslash)", "a.txt", "x = " + WIN_USERS_MIX_FB + "alice\\dev\n", "home path"),
    ("home path, a mixed-separator Windows home path (backslash-slash)", "a.txt", "x = " + WIN_HOME_MIX_BF + "bob\n", "home path"),
    ("home path, a mixed-separator Windows home path (slash-backslash)", "a.txt", "x = " + WIN_HOME_MIX_FB + "bob\n", "home path"),
    ("home path, a Windows documentation name passes", "a.txt", "x = " + WIN_USERS_DIR + "user\\dev\n", None),
    ("home path, a Windows capitalized documentation name passes", "a.txt", "x = " + WIN_USERS_DIR + "User\\dev\n", None),
    ("home path, a JSON-escaped Windows documentation name passes", "a.txt", 'x = "' + WIN_USERS_ESC + 'user\\\\dev"\n', None),
    ("home path, a forward-slash Windows documentation name passes", "a.txt", "x = " + WIN_USERS_FWD + "user/dev\n", None),
    ("home path, a forward-slash Windows capitalized documentation name passes", "a.txt", "x = " + WIN_USERS_FWD + "User/dev\n", None),
    ("home path, a mixed-separator Windows documentation name passes (backslash-slash)", "a.txt", "x = " + WIN_USERS_MIX_BF + "user/dev\n", None),
    ("home path, a mixed-separator Windows capitalized documentation name passes (slash-backslash)", "a.txt", "x = " + WIN_USERS_MIX_FB + "User\\dev\n", None),
    ("home path, a Windows dot directory passes", "a.txt", "x = " + WIN_USERS_DIR + ".claude\\skills\n", None),
    ("home path, a JSON-escaped Windows dot directory passes", "a.txt", 'x = "' + WIN_USERS_ESC + '.claude\\\\skills"\n', None),
    ("home path, a lowercase /users/ REST URL passes", "a.txt", "https://api.github.com/users/octocat\n", None),
    ("home path, a lowercase /users/ HTTP path passes", "a.txt", "GET /users/me HTTP/1.1\n", None),
    ("home path, lowercase /users/ beside an allowed home path passes", "a.txt", HOME_DIR + "user/dev https://api.github.com/users/octocat\n", None),
    ("email", "a.txt", "mail bob@" + j("acme", ".io") + " now\n", "email"),
    ("email, the no-reply form passes", "a.txt", "mail " + NOREPLY + " now\n", None),
    ("email, the trailer's no-reply address passes", "a.txt", "Co-Authored-By: Claude Sonnet <noreply@" + j("anthropic", ".com") + ">\n", None),
    ("email, a no-reply name without the digits is refused", "a.txt", "mail someone@" + j("users", ".noreply.github.com") + "\n", "email"),
    ("email, a subdomain of the no-reply host is refused", "a.txt", "mail 12345+x@a." + j("users", ".noreply.github.com") + "\n", "email"),
    ("email, another name at the anthropic domain is refused", "a.txt", "mail bob@" + j("anthropic", ".com") + "\n", "email"),
    ("email, a longer local part before noreply is refused", "a.txt", "mail xnoreply@" + j("anthropic", ".com") + "\n", "email"),
    ("email, noreply at another domain is refused", "a.txt", "mail noreply@" + j("acme", ".io") + "\n", "email"),
    ("email, the anthropic address with a suffix domain is refused", "a.txt", "mail noreply@" + j("anthropic", ".com.acme.io") + "\n", "email"),
    ("email, example.com passes", "a.txt", "mail bob@" + j("example", ".com") + "\n", None),
    ("email, example.org passes", "a.txt", "mail bob@" + j("example", ".org") + "\n", None),
    ("email, example.test passes (RFC 6761 reserves .test)", "a.txt", "mail bob@" + j("example", ".test") + "\n", None),
    ("email, a subdomain of example.test passes", "a.txt", "mail bob@mail." + j("example", ".test") + "\n", None),
    ("email, another .test domain is refused (only example.test is a documentation name)", "a.txt", "mail bob@" + j("acme", ".test") + "\n", "email"),
    ("email, example.test as a suffix of another name is refused", "a.txt", "mail bob@" + j("notexample", ".test") + "\n", "email"),
    ("email, a Python decorator after a diff minus is no address", "a.txt", "-@functools.lru_cache(maxsize=1)\n", None),
    ("email, a decorator on its own line is no address", "a.txt", "@functools.lru_cache\n", None),
    ("email, a real-looking name is still refused after the decorator rule", "a.txt", "mail -bob@" + j("acme", ".io") + "\n", "email"),
    ("email, localhost passes", "a.txt", "mail bob@" + j("local", "host") + "\n", None),
    ("ipv4 10/8", "a.txt", "host " + j("10.", "1.2.3") + "\n", "private ip"),
    ("ipv4 172.16/12", "a.txt", "host " + j("172.", "16.0.9") + "\n", "private ip"),
    ("ipv4 172.16/12, upper edge", "a.txt", "host " + j("172.", "31.255.1") + "\n", "private ip"),
    ("ipv4, 172.32 passes", "a.txt", "host " + j("172.", "32.0.1") + "\n", None),
    ("ipv4 192.168/16", "a.txt", "host " + j("192.", "168.0.10") + "\n", "private ip"),
    ("ipv4 100.64/10", "a.txt", "host " + j("100.", "64.0.1") + "\n", "private ip"),
    ("ipv4 100.64/10, upper edge", "a.txt", "host " + j("100.", "127.9.9") + "\n", "private ip"),
    ("ipv4, 100.128 passes", "a.txt", "host " + j("100.", "128.0.1") + "\n", None),
    ("ipv4, the documentation range passes", "a.txt", "host " + j("192.", "0.2.1") + " and " + j("198.", "51.100.1") + "\n", None),
    ("ipv4, a three-part version passes", "a.txt", "v " + j("10.", "1.2") + "\n", None),
    ("ipv4, a longer dotted number passes", "a.txt", "v " + j("1.1", "0.1.2.3") + "\n", None),
    ("tailnet name", "a.txt", "ssh box.tail1234" + TS_NET + " now\n", "tailnet host"),
    ("tailnet name, upper case", "a.txt", "ssh mybox" + TS_NET_UPPER + " now\n", "tailnet host"),
    ("tailnet name, ts.network passes", "a.txt", "ssh box.ts" + ".network now\n", None),
    ("tailnet name, upper case TS.NETWORK passes", "a.txt", "ssh MYBOX.TS" + ".NETWORK now\n", None),
    ("private key header", "a.txt", KEY_HEAD + "\nabc\n", "private key"),
    ("private key header, PGP block", "a.txt", PGP_KEY_HEAD + "\nabc\n", "private key"),
    ("private key header, SSH2 encrypted", "a.txt", SSH2_KEY_HEAD + "\nabc\n", "private key"),
    ("private key, a public key header passes", "a.txt", j("-----BEGIN ", "PUBLIC KEY-----") + "\n", None),
    ("private key, a PGP public key block passes", "a.txt", j("-----BEGIN ", "PGP PUBLIC KEY BLOCK-----") + "\n", None),
    ("private key, a PGP signature block passes", "a.txt", j("-----BEGIN ", "PGP SIGNATURE-----") + "\n", None),
    ("private key, a PGP message block passes", "a.txt", j("-----BEGIN ", "PGP MESSAGE-----") + "\n", None),
    ("private key, an SSH2 public key header passes", "a.txt", j("---- BEGIN ", "SSH2 PUBLIC KEY ----") + "\n", None),
    ("a file over 1 MiB", "big.txt", "a" * (1024 * 1024 + 1), "size"),
    ("a file of exactly 1 MiB passes", "ok.txt", "a" * (1024 * 1024), None),
    ("font extension", "f.woff2", b"\x00\x01", "binary asset"),
    ("image extension", "i.png", b"\x89PNG", "binary asset"),
    ("image extension, upper case", "i.JPG", b"\xff\xd8", "binary asset"),
    ("a text extension passes", "t.md", "plain\n", None),
]


def public_cases():
    # Every pattern runs in-process through forge_publish.scan (the exact function `forge lint` calls).
    for label, name, content, rule in PUBLIC_CASES:
        data = content if isinstance(content, bytes) else content.encode("utf-8")
        hits = forge_publish.scan("docs/" + name, data, None)
        if rule is None:
            want("%s, scan" % label, hits, [])
        else:
            want("%s, scan rules" % label, sorted({r for _, r, _ in hits}), [rule])
    # Representative end-to-end CLI checks (`--all` and `--staged`) covering text hit, clean text,
    # binary asset, and >1 MiB size limit.
    root = toy("pub")
    for label, name, content, rule in (
            ("home path", "a.txt", "x = " + HOME_DIR + "alice/dev\n", "home path"),
            ("a text extension passes", "t.md", "plain\n", None),
            ("font extension", "f.woff2", b"\x00\x01", "binary asset"),
            ("a file over 1 MiB", "big.txt", "a" * (1024 * 1024 + 1), "size")):
        write(root, "docs/" + name, content)
        git_out(root, "add", "docs/" + name)
        for mode in ("--all", "--staged"):
            code, out = forge(root, "lint", mode)
            want("%s, %s = exit" % (label, mode), code, 0 if rule is None else 1)
            if rule:
                has("%s, %s" % (label, mode), out, "docs/" + name, "[" + rule + "]")
            else:
                has("%s, %s" % (label, mode), out, "PASS lint")
        git_out(root, "rm", "-qf", "--", "docs/" + name)
    # A file is named with its line.
    root = toy("pub-line")
    write(root, "a.txt", "ok\nok\n" + HOME_DIR + "alice/x\n")
    git_out(root, "add", "a.txt")
    code, out = forge(root, "lint", "--all")
    has("the hit names its line", out, "a.txt:3 [home path]")
    # Nothing checked is a FAIL for --all (an empty tree means a wrong root), not for --staged.
    root = toy("pub-empty")
    code, out = forge(root, "lint", "--all")
    want("--all over no file = exit", code, 1)
    has("--all over no file", out, "FAIL lint", "0 file(s)")
    code, out = forge(root, "lint", "--staged")
    want("--staged over nothing staged = exit", code, 0)
    has("--staged over nothing staged", out, "PASS lint", "0 file(s)")
    code, out = forge(root, "lint")
    want("no mode = exit", code, 2)
    # Direct public_hits checks for Windows drive-letter paths, uppercase tailnet hosts, and PGP private key blocks.
    want("public_hits, Windows Users path",
         forge_publish.public_hits(WIN_USERS_DIR + "alice\\dev\\repo"),
         [("home path", WIN_USERS_DIR + "alice")])
    want("public_hits, lowercase Windows users path",
         forge_publish.public_hits(WIN_USERS_LOW + "bob\\notes.md"),
         [("home path", WIN_USERS_LOW + "bob")])
    want("public_hits, JSON-escaped Windows Users path",
         forge_publish.public_hits(WIN_USERS_ESC + "alice\\\\x"),
         [("home path", WIN_USERS_ESC + "alice")])
    want("public_hits, JSON-escaped lowercase Windows users path",
         forge_publish.public_hits(WIN_USERS_LOW_ESC + "bob\\\\notes.md"),
         [("home path", WIN_USERS_LOW_ESC + "bob")])
    want("public_hits, JSON-escaped Windows home path",
         forge_publish.public_hits(WIN_HOME_ESC + "alice\\\\repo"),
         [("home path", WIN_HOME_ESC + "alice")])
    want("public_hits, forward-slash lowercase Windows users path",
         forge_publish.public_hits(WIN_USERS_LOW_FWD + "alice/dev"),
         [("home path", WIN_USERS_LOW_FWD + "alice")])
    want("public_hits, file URI lowercase Windows users path",
         forge_publish.public_hits(WIN_USERS_URI_LOW + "alice/repo"),
         [("home path", j("c:/", "users/") + "alice")])
    want("public_hits, forward-slash Windows Users path reports once",
         forge_publish.public_hits(WIN_USERS_FWD + "alice/dev"),
         [("home path", WIN_USERS_FWD + "alice")])
    want("public_hits, file URI Windows Users path reports once",
         forge_publish.public_hits(WIN_USERS_URI_UP + "alice/repo"),
         [("home path", WIN_USERS_FWD + "alice")])
    want("public_hits, forward-slash Windows home path reports once",
         forge_publish.public_hits(WIN_HOME_FWD + "bob"),
         [("home path", WIN_HOME_FWD + "bob")])
    want("public_hits, forward-slash Windows documentation name passes",
         forge_publish.public_hits(WIN_USERS_FWD + "user"), [])
    want("public_hits, forward-slash Windows capitalized documentation name passes",
         forge_publish.public_hits(WIN_USERS_FWD + "User"), [])
    want("public_hits, mixed-separator Windows Users path (backslash-slash)",
         forge_publish.public_hits(WIN_USERS_MIX_BF + "alice/dev"),
         [("home path", WIN_USERS_MIX_BF + "alice")])
    want("public_hits, mixed-separator Windows Users path (slash-backslash)",
         forge_publish.public_hits(WIN_USERS_MIX_FB + "alice\\dev"),
         [("home path", WIN_USERS_MIX_FB + "alice")])
    want("public_hits, mixed-separator Windows home path (backslash-slash)",
         forge_publish.public_hits(WIN_HOME_MIX_BF + "bob"),
         [("home path", WIN_HOME_MIX_BF + "bob")])
    want("public_hits, mixed-separator Windows home path (slash-backslash)",
         forge_publish.public_hits(WIN_HOME_MIX_FB + "bob"),
         [("home path", WIN_HOME_MIX_FB + "bob")])
    want("public_hits, mixed-separator Windows documentation name passes (backslash-slash)",
         forge_publish.public_hits(WIN_USERS_MIX_BF + "user/dev"), [])
    want("public_hits, mixed-separator Windows capitalized documentation name passes (slash-backslash)",
         forge_publish.public_hits(WIN_USERS_MIX_FB + "User\\dev"), [])
    want("public_hits, Unix /Users/ path reports once",
         forge_publish.public_hits(USERS_DIR + "alice/dev"),
         [("home path", USERS_DIR + "alice")])
    want("public_hits, Unix /home/ path reports once",
         forge_publish.public_hits(HOME_DIR + "alice/dev"),
         [("home path", HOME_DIR + "alice")])
    want("public_hits, uppercase tailnet host",
         forge_publish.public_hits("mybox" + TS_NET_UPPER),
         [("tailnet host", "mybox" + TS_NET_UPPER)])
    want("public_hits, PGP private key block",
         forge_publish.public_hits(PGP_KEY_HEAD),
         [("private key", PGP_KEY_HEAD)])
    want("public_hits, SSH2 encrypted private key",
         forge_publish.public_hits(SSH2_KEY_HEAD),
         [("private key", SSH2_KEY_HEAD)])
    want("public_hits, GitHub /users/ REST URL passes",
         forge_publish.public_hits("https://api.github.com/users/octocat"), [])
    want("public_hits, GET /users/me passes",
         forge_publish.public_hits("GET /users/me HTTP/1.1"), [])
    # Negative control: with KEY_RE as "-----BEGIN [A-Z0-9 ]+-----|---- BEGIN SSH2 [A-Z ]+ ----" and the
    # `"PRIVATE KEY" in line` prefilter as `"BEGIN" in line`, each of the four public headers below fails, e.g.
    # "public_hits, PGP public key block passes = [('private key', '-----BEGIN PGP PUBLIC KEY BLOCK-----')], want []".
    want("public_hits, PGP public key block passes",
         forge_publish.public_hits(j("-----BEGIN ", "PGP PUBLIC KEY BLOCK-----")), [])
    want("public_hits, PGP signature passes",
         forge_publish.public_hits(j("-----BEGIN ", "PGP SIGNATURE-----")), [])
    want("public_hits, PGP message passes",
         forge_publish.public_hits(j("-----BEGIN ", "PGP MESSAGE-----")), [])
    want("public_hits, SSH2 public key passes",
         forge_publish.public_hits(j("---- BEGIN ", "SSH2 PUBLIC KEY ----")), [])


# --- 1b. a reviewed asset: an image or font file is refused by its extension, since its bytes cannot
# be read for personal data; publish.PUBLIC_ASSETS names the few a person has looked at, by path and
# sha256. Red before the pin existed: "the pinned bytes at the pinned path = [(0, 'binary asset',
# '.png')], want []".
def pinned_asset_cases():
    sys.path.insert(0, FORGE)
    from forge import publish
    import hashlib
    data = b"\x89PNG reviewed"
    saved = dict(getattr(publish, "PUBLIC_ASSETS", {}))
    try:
        publish.PUBLIC_ASSETS = {"docs/assets/x.png": hashlib.sha256(data).hexdigest()}
        want("the pinned bytes at the pinned path", publish.scan("docs/assets/x.png", data, None), [])
        want("one changed byte at the pinned path", publish.scan("docs/assets/x.png", data + b"!", None),
             [(0, "binary asset", ".png")])
        want("the pinned bytes at another path", publish.scan("docs/assets/y.png", data, None),
             [(0, "binary asset", ".png")])
        # A pinned text asset (an SVG) is still read line by line: the pin waives the extension rule only.
        svg = ("<svg><text>" + HOME_DIR + "alice</text></svg>\n").encode()
        publish.PUBLIC_ASSETS = {"docs/assets/x.svg": hashlib.sha256(svg).hexdigest()}
        want("a pinned SVG is still scanned", [r for _, r, _ in publish.scan("docs/assets/x.svg", svg, None)], ["home path"])
    finally:
        publish.PUBLIC_ASSETS = saved


# --- 2. the private list
def private_cases():
    root = toy("deny")
    write(root, "config/publish-deny.txt", "# a comment\n\nsecret-word\n(?i)other\\d+\n")
    write(root, "a.txt", "has a Secret-Word inside\n")
    write(root, "b.txt", "has other42 inside\n")
    write(root, "c.txt", "a clean line\n")
    git_out(root, "add", "a.txt", "b.txt", "c.txt")
    code, out = forge(root, "lint", "--all")
    want("private list, two files hit = exit", code, 1)
    has("private list", out, "a.txt:1 [private list]", "b.txt:1 [private list]", "3 file(s) checked", "2 pattern(s)")
    lacks("private list", out, "c.txt")
    # LICENSE is exempt from the private list only.
    write(root, "LICENSE", "Copyright (c) secret-word\n")
    write(root, "a.txt", "clean\n")
    write(root, "b.txt", "clean\n")
    git_out(root, "add", "a.txt", "b.txt", "LICENSE")
    code, out = forge(root, "lint", "--all")
    want("LICENSE with a private word = exit", code, 0)
    write(root, "LICENSE", "Copyright (c) x\n" + HOME_DIR + "alice/x\n")
    git_out(root, "add", "LICENSE")
    code, out = forge(root, "lint", "--all")
    want("LICENSE with a public hit = exit", code, 1)
    has("LICENSE with a public hit", out, "LICENSE:2 [home path]")
    # A skill-bench task holds dates as data (a calendar, a leap day): in its files a private pattern that matches a bare
    # ISO date is not applied. Every other private pattern still is, and a date anywhere else is still refused.
    task, day = "benchmarks/skill-bench/tasks/t-01/repo/cal.txt", j("2026-03", "-09")
    root = toy("deny-dated")
    write(root, "config/publish-deny.txt", "20\\d\\d-\\d\\d-\\d\\d\nsecret-word\n")
    for label, rel, line, hits in (
            ("a date in a task file", task, day + " 09:00", False),
            ("a private word in a task file", task, "secret-word on " + day, True),
            ("a date outside the tasks", "forge/x.py", "# decided " + day, True),
            ("a date in the benchmark's own docs", "benchmarks/skill-bench/SOURCES.md", "Researched " + day, True),
            ("a date under a look-alike directory", "benchmarks/skill-bench/tasks-old/x.txt", day, True),
            ("an upload time in the kit's lockfile", "repo-kit/skeleton/python-uv/uv.lock", 'upload-time = "' + day + 'T02:36:22Z"', False),
            ("a date in another kit file", "repo-kit/skeleton/python-uv/README.md", day, True)):
        write(root, rel, line + "\n")
        git_out(root, "add", rel)
        code, out = forge(root, "lint", "--all")
        want("dated data, %s = exit" % label, code, 1 if hits else 0)
        if hits:
            has("dated data, %s" % label, out, rel + ":1 [private list]")
        git_out(root, "rm", "-qf", "--", rel)
    # An allowed token is one exact string a project's file format requires (forge/publish.py PRIVATE_ALLOW):
    # it passes the private list where it stands alone, and the same word anywhere else is still refused.
    marker = j("LIFE", "OS-SYSTEM-POINTER")
    word = j("Life", "OS")
    root = toy("deny-allow")
    write(root, "config/publish-deny.txt", word.lower() + "\n")
    for label, line, hits in (
            ("the allowed token alone", "<!-- BEGIN %s (managed) -->" % marker, False),
            ("the allowed token twice on a line", "%s %s" % (marker, marker), False),
            ("the bare name", "the %s vault" % word, True),
            ("the allowed token and the bare name on one line", "%s then %s" % (marker, word), True),
            ("the allowed token in lower case", marker.lower(), True),
            ("the allowed token as the start of a longer name", marker + "-2", True),
            ("the allowed token as the end of a longer name", "X" + marker, True)):
        write(root, "a.txt", line + "\n")
        git_out(root, "add", "a.txt")
        code, out = forge(root, "lint", "--all")
        want("private allow, %s = exit" % label, code, 1 if hits else 0)
        if hits:
            has("private allow, %s" % label, out, "a.txt:1 [private list]")
    # The allowance is for the private list only: the public list still runs over the line.
    write(root, "a.txt", marker + " " + HOME_DIR + "alice/x\n")
    git_out(root, "add", "a.txt")
    code, out = forge(root, "lint", "--all")
    want("private allow, the public list still runs = exit", code, 1)
    has("private allow, the public list still runs", out, "a.txt:1 [home path]")
    # A broken list is an error, never a pass.
    root = toy("deny-bad")
    write(root, "a.txt", "clean\n")
    git_out(root, "add", "a.txt")
    for label, body, needle in (("an invalid pattern", "ok\n(unclosed\n", "publish-deny.txt:2"),
                                ("an empty list", "# only a comment\n\n", "no pattern")):
        write(root, "config/publish-deny.txt", body)
        code, out = forge(root, "lint", "--all")
        want("%s = exit" % label, code, 2)
        has(label, out, needle)


# The public files of the Windows and macOS phase, let in one by one before they exist, so the part that adds one can
# commit it; the merge gate beside them stays private. Read against the worktree's .gitignore. Red with the lines missing:
#   FAIL ignored by .gitignore, of the phase's public paths = ['.gitattributes', 'docs/harness-facts.md', ...], want []
HARNESS_DOCS = ("docs/harness-facts.md", "docs/harness-support.md")
PHASE_PUBLIC = (".gitattributes", "AGENTS.md") + HARNESS_DOCS + tuple(
    "scripts/dev/" + f for f in ("dryrun_cmp.py", "posix_calls.py", "posix_baseline.txt", "support_table.py", "live_check.py"))
PHASE_PRIVATE = ("scripts/dev/gate.py", "CLAUDE.md")


# The engine's .gitignore (a plain ignore file, no allowlist copy of it) keeps the private paths out of the
# public history. Seen red with `!/config/ !/skills/ !/docs/ !/design/` appended to .gitignore:
#   FAIL not ignored by .gitignore, of the private paths = ['skills/x/SKILL.md', 'design/taste/README.md'], want []
PRIVATE_PATHS = ("config/mcp-registry.json", "config/forge.json", "config/projects/x.claude.json", "skills/x/SKILL.md",
                 "docs/portable-design.md", "design/taste/README.md", "credentials/secrets.json", "CLAUDE.local.md", ".fwx/x.md")


def allowlist_cases():
    def ignored(rel):
        r = subprocess.run(["git", "-C", FORGE, "check-ignore", "--no-index", "-q", rel], capture_output=True)
        return r.returncode == 0
    want("not ignored by .gitignore, of the private paths", [p for p in PRIVATE_PATHS if not ignored(p)], [])


def phase_paths_cases():
    def ignored(rel):
        r = subprocess.run(["git", "-C", FORGE, "check-ignore", "--no-index", "-q", rel], capture_output=True)
        return r.returncode == 0
    want("ignored by .gitignore, of the phase's public paths", [p for p in PHASE_PUBLIC if ignored(p)], [])
    want("not ignored by .gitignore, of the private paths beside them", [p for p in PHASE_PRIVATE if not ignored(p)], [])


def own_files_cases():
    """The new files are engine files: the public list, and the private list where it exists, pass them."""
    for deny in (False, True):
        if deny and not (HAVE_DATA and os.path.exists(DENY)):
            continue
        root = toy("own", deny=deny)
        for rel in ("forge/publish.py", "tests/test_publish.py"):
            if not os.path.exists(os.path.join(FORGE, rel)):
                failures.append("%s does not exist" % rel)
                return
            write(root, rel, open(os.path.join(FORGE, rel), "rb").read())
        git_out(root, "add", "forge/publish.py", "tests/test_publish.py")
        code, out = forge(root, "lint", "--staged")
        want("forge/publish.py and tests/test_publish.py, %s list = exit" % ("both" if deny else "public"), code, 0)
        if code:
            has("own files", out, "PASS")


# --- 4. range and message
def range_cases():
    root = toy("range")
    write(root, "a.txt", "clean\n")
    commit_files(root, "one", "a.txt")
    first = head(root)
    write(root, "b.txt", "mail bob@" + j("acme", ".io") + "\n")
    commit_files(root, "two", "b.txt")
    second = head(root)
    write(root, "b.txt", "clean again\n")
    commit_files(root, "three", "b.txt")
    third = head(root)
    code, out = forge(root, "lint", "--range", first + ".." + third)
    want("a planted address in a commit that a later one fixes = exit", code, 1)
    has("range", out, second[:7] + ":b.txt:1 [email]", "2 commit(s)")
    code, out = forge(root, "lint", "--range", second + ".." + third)
    want("the same range starting after it = exit", code, 0)
    has("range after the plant", out, "PASS lint", "1 commit(s)")
    code, out = forge(root, "lint", "--range", "0" * 40 + ".." + third)
    want("a new branch (all-zero remote) over the whole history = exit", code, 1)
    has("new branch", out, second[:7] + ":b.txt:1 [email]", "3 commit(s)")
    code, out = forge(root, "lint", "--range", "nosuchrev.." + third)
    want("an unknown revision = exit", code, 2)
    # A message is scanned too.
    write(root, "c.txt", "x\n")
    commit_files(root, "fix for bob@" + j("acme", ".io") + " (note)", "c.txt")
    code, out = forge(root, "lint", "--range", third + "..HEAD")
    want("a planted address in a message = exit", code, 1)
    has("range message", out, ":(message):1 [email]")
    mf = os.path.join(TMP, "msg")
    for label, text, rc in (("a clean message", "feat: x\n\n# Please enter the commit message\n# /ho" + "me/alice/x\n", 0),
                            ("a message with an address", "feat: x for bob@" + j("acme", ".io") + "\n", 1),
                            ("a message with a no-reply address", "Co-Authored-By: A <" + NOREPLY + ">\n", 0)):
        open(mf, "w").write(text)
        code, out = forge(root, "lint", "--message", mf)
        want("%s = exit" % label, code, rc)
    code, out = forge(root, "lint", "--message", os.path.join(TMP, "nofile"))
    want("a missing message file = exit", code, 2)


# --- 4b. --root: the guard scans another repository, with forge's two lists
# Red against master, before `--root` existed (every case below): "forge: error: unrecognized arguments: --root"
# (argparse, exit 2), so the planted home path was never reported and "clean repository = exit" read 2, not 0.
# Controls seen to fail on a mutant of the fix: with the allowlist applied to the other repository, "--root --all, the
# engine's allowlist not applied = exit = 0, want 1"; with the missing-directory check removed, "--root, a missing
# directory with --message = exit = 1, want 2".
def root_cases():
    word = j("zq", "xv-private")
    fg = toy("root-forge")
    write(fg, "config/publish-deny.txt", word + "\n")
    # The engine's allowlist hides src/ from the engine's own --all; it must not hide the other repository's src/.
    write(fg, "publish/engine.gitignore", "/src/\n")
    other = os.path.join(TMP, "root-other-%d" % _n[0])
    os.makedirs(other)
    git_out(other, "init", "-q")
    # The other repository's own lists are not forge's: its deny file and its allowlist do nothing.
    write(other, "config/publish-deny.txt", "own-secret\n")
    write(other, "publish/engine.gitignore", "/src/\n")
    write(other, "src/a.txt", "fine\n" + "path " + HOME_DIR + "alice/x\n")
    write(other, "src/b.txt", "the " + word.upper() + " word\n")
    write(other, "src/c.txt", "own-secret in the other repo's file\n")
    write(other, "untracked.txt", "path " + HOME_DIR + "bob/x\n")
    git_out(other, "add", "src/a.txt", "src/b.txt", "src/c.txt", "config/publish-deny.txt", "publish/engine.gitignore")
    code, out = forge(fg, "lint", "--root", other, "--staged")
    want("--root --staged, a planted home path = exit", code, 1)
    has("--root --staged", out, "FAIL src/a.txt:2 [home path]", "FAIL src/b.txt:1 [private list]", "5 file(s) checked",
        "private list, 1 pattern(s)")
    lacks("--root --staged", out, "src/c.txt", "untracked.txt")
    code, out = forge(fg, "lint", "--root", other, "--all")
    want("--root --all, the engine's allowlist not applied = exit", code, 1)
    has("--root --all", out, "src/a.txt:2 [home path]", "src/b.txt:1 [private list]", "5 file(s) checked")
    lacks("--root --all", out, "src/c.txt", "untracked.txt")
    # --range and --message: the commits of the other repository, the message file anywhere.
    git_out(other, "rm", "-q", "--cached", "src/c.txt")
    commit_files(other, "feat: a for bob@" + j("acme", ".io"), "src/a.txt", "src/b.txt")
    code, out = forge(fg, "lint", "--root", other, "--range", "0" * 40 + ".." + head(other))
    want("--root --range = exit", code, 1)
    has("--root --range", out, ":src/a.txt:2 [home path]", ":(message):1 [email]", "1 commit(s)")
    mf = os.path.join(TMP, "root-msg")
    for label, text, rc in (("a clean message", "feat: x\n", 0), ("a message with the private word", "feat: " + word + "\n", 1),
                            ("a message with an address", "feat: bob@" + j("acme", ".io") + "\n", 1)):
        open(mf, "w").write(text)
        code, out = forge(fg, "lint", "--root", other, "--message", mf)
        want("--root --message, %s = exit" % label, code, rc)
    # Controls: a clean repository passes and says how many files it looked at; an empty one is "0 file(s) checked", exit 1.
    clean = os.path.join(TMP, "root-clean-%d" % _n[0])
    os.makedirs(clean)
    git_out(clean, "init", "-q")
    write(clean, "a.txt", "clean\n")
    write(clean, "src/b.txt", "clean\n")
    git_out(clean, "add", "a.txt", "src/b.txt")
    for flag in ("--staged", "--all"):
        code, out = forge(fg, "lint", "--root", clean, flag)
        want("--root, a clean repository %s = exit" % flag, code, 0)
        has("--root, a clean repository %s" % flag, out, "PASS lint: 2 file(s) checked", "private list, 1 pattern(s)")
    empty = os.path.join(TMP, "root-empty-%d" % _n[0])
    os.makedirs(empty)
    git_out(empty, "init", "-q")
    code, out = forge(fg, "lint", "--root", empty, "--all")
    want("--root, an empty repository --all = exit", code, 1)
    has("--root, an empty repository --all", out, "FAIL lint: 0 file(s) checked")
    # Not a repository, or no such directory: the check could not run.
    notrepo = os.path.join(TMP, "root-notrepo")
    os.makedirs(notrepo)
    for label, d in (("a directory that is no repository", notrepo), ("a missing directory", os.path.join(TMP, "root-missing"))):
        code, out = forge(fg, "lint", "--root", d, "--all")
        want("--root, %s = exit" % label, code, 2)
        has("--root, %s" % label, out, "forge lint:")
        lacks("--root, %s" % label, out, "Traceback")
    code, out = forge(fg, "lint", "--root", os.path.join(TMP, "root-missing"), "--message", mf)
    want("--root, a missing directory with --message = exit", code, 2)
    has("--root, a missing directory with --message", out, "forge lint: --root")


# --- 5. forge commit
def commit_cases():
    root = toy("overlay", overlay=True)
    write(root, "config/projects/a.claude.json", "{}\n")
    write(root, "notes.txt", "n\n")
    # The seed names the root: --all takes no untracked data file (DTC-175, below), naming a path does.
    code, out = forge(root, "commit", "-m", "seed", ".")
    want("seed = exit", code, 0)
    git_out(root, "config", "core.hooksPath", "githooks")
    # forge/ and its packages (forge/adapters/): every .py file under it.
    engine = [".gitignore", "bin/forge"] + sorted(os.path.relpath(os.path.join(d, f), FORGE).replace(os.sep, "/")
                                                  for d, _, fs in os.walk(os.path.join(FORGE, "forge")) for f in fs if f.endswith(".py"))
    if os.path.isdir(os.path.join(root, "githooks")):
        engine += ["githooks/" + f for f in os.listdir(os.path.join(root, "githooks"))]
    want("seed: engine files", files_of(root), sorted(engine))
    want("seed: data files", files_of(root, data=True), ["config/projects/a.claude.json", "notes.txt"])
    want("seed: nothing from either git directory in the data history",
         [f for f in files_of(root, data=True) if f.startswith((".git/", ".forge-data.git/"))], [])
    want("seed: a second run has nothing to commit = exit", forge(root, "commit", "--all", "-m", "again")[0], 0)
    # The routing: one change in each history, and a new file outside the allowlist.
    # --all commits what the two statuses show (the data history's hides its untracked files, status.showUntrackedFiles=no)
    # and leaves a new data file out, counted in a note: on a real checkout it swept in every untracked file the engine
    # ignores (27,390 paths on one machine, a `git add` too long for Windows' command line). Red before the change (DTC-175):
    # "mixed: data files = ['config/projects/a.claude.json', 'notes/new.md'], want ['config/projects/a.claude.json']".
    e0, d0 = head(root), head(root, data=True)
    write(root, "forge/extra.py", "X = 1\n")
    write(root, "config/projects/a.claude.json", '{"a": 1}\n')
    write(root, "notes/new.md", "new\n")
    code, out = forge(root, "commit", "--all", "-m", "mixed change")
    want("mixed change = exit", code, 0)
    want("mixed: engine files", files_of(root), ["forge/extra.py"])
    want("mixed: data files", files_of(root, data=True), ["config/projects/a.claude.json"])
    want("mixed: both histories grew by one", (g(root, "rev-list", "--count", e0 + "..HEAD")[1].strip(),
                                               g(root, "rev-list", "--count", d0 + "..HEAD", data=True)[1].strip()), ("1", "1"))
    want("mixed: one message", (g(root, "log", "-1", "--format=%s")[1].strip(), g(root, "log", "-1", "--format=%s", data=True)[1].strip()),
         ("mixed change", "mixed change"))
    has("mixed: both hashes", out, head(root)[:7], head(root, data=True)[:7])
    has("mixed: the new data file is counted, not committed", out,
        "note: --all left out 1 untracked file(s) of the private history; name a path to commit a new file")
    lacks("mixed: a tracked data file is not announced", out, "config/projects/a.claude.json went")
    want("mixed: only the new data file is left", dirty(root), ([], ["?? notes/new.md"]))
    # Named, the new files go in, with ONE private-by-default line for all of them (a heal's plan.md and status.md printed a
    # note each, noise on every commit where private is the point). Red before the change:
    #   "mixed: one private-by-default line for two new files: output lacks 'note: 2 new file(s) went to the private history; ...'"
    write(root, "notes/two.md", "two\n")
    code, out = forge(root, "commit", "-m", "new note", "notes/new.md", "notes/two.md")
    want("a new data file named = exit", code, 0)
    want("a new data file named: data files", files_of(root, data=True), ["notes/new.md", "notes/two.md"])
    has("mixed: one private-by-default line for two new files", out,
        "note: 2 new file(s) went to the private history; to publish one, add its line to .gitignore, as !/notes/new.md "
        "(under an ignored directory, !/notes/ and /notes/* first)")
    want("mixed: the note is one line", sum(1 for x in out.splitlines() if x.startswith("note:")), 1)
    # review o-1: almost every private file is nested, and `!/<path>` alone re-includes nothing under `/*`. Red before:
    #   FAIL mixed: one private-by-default line for two new files: output lacks '... as !/notes/new.md (under an ignored directory ...'
    # A top-level file needs no directory clause.
    write(root, "top.md", "top\n")
    code, out = forge(root, "commit", "-m", "top note", "top.md")
    want("a new top-level data file = exit", code, 0)
    has("a top-level file: its line", out, "note: 1 new file(s) went to the private history; to publish one, add its line to .gitignore, as !/top.md")
    lacks("a top-level file: no directory clause", out, "under an ignored directory")
    want("mixed: nothing left in either", dirty(root), ([], []))
    # Named paths narrow the set.
    write(root, "forge/extra.py", "X = 2\n")
    write(root, "config/projects/a.claude.json", '{"a": 2}\n')
    write(root, "notes.txt", "changed\n")
    code, out = forge(root, "commit", "-m", "only one", "notes.txt")
    want("named path = exit", code, 0)
    want("named path: data files", files_of(root, data=True), ["notes.txt"])
    want("named path: the engine did not move", files_of(root), ["forge/extra.py"])
    want("named path: the other changes stay", dirty(root), ([" M forge/extra.py"], [" M config/projects/a.claude.json"]))
    # A path outside the checkout is refused.
    code, out = forge(root, "commit", "-m", "x", "/etc/hostname")
    want("a path outside the checkout = exit", code, 2)
    # A deletion in each history.
    os.remove(os.path.join(root, "forge", "extra.py"))
    os.remove(os.path.join(root, "notes.txt"))
    code, out = forge(root, "commit", "-m", "deletions", "forge/extra.py", "notes.txt")
    want("deletions = exit", code, 0)
    want("deletions: files", (files_of(root), files_of(root, data=True)), (["forge/extra.py"], ["notes.txt"]))
    # A path removed with `git rm` (the deletion already staged, the file gone from disk) is committed too.
    # Red before the change: "git rm: engine = exit: got 1, want 0" with "fatal: pathspec 'forge/gone.py' did not
    # match any files" (the plain `git add -A -- path` has nothing to match), and the same for the data history.
    write(root, "forge/gone.py", "G = 1\n")
    write(root, "gone.txt", "g\n")
    want("git rm: seed = exit", forge(root, "commit", "-m", "to remove", "forge/gone.py", "gone.txt")[0], 0)
    git_out(root, "rm", "-q", "--", "forge/gone.py")
    git_out(root, "rm", "-q", "--", "gone.txt", data=True)
    code, out = forge(root, "commit", "-m", "git rm engine", "forge/gone.py")
    want("git rm: engine = exit", code, 0)
    want("git rm: engine files", files_of(root), ["forge/gone.py"])
    want("git rm: the removed engine file is gone from HEAD", g(root, "ls-tree", "-r", "--name-only", "HEAD")[1].split().count("forge/gone.py"), 0)
    code, out = forge(root, "commit", "-m", "git rm data", "gone.txt")
    want("git rm: data = exit", code, 0)
    want("git rm: data files", files_of(root, data=True), ["gone.txt"])
    want("git rm: the removed data file is gone from HEAD", g(root, "ls-tree", "-r", "--name-only", "HEAD", data=True)[1].split().count("gone.txt"), 0)
    # The git directories are never routed, even with no exclude line for them.
    root = toy("overlay-noexclude", overlay=True)
    write(root, ".forge-data.git/info/exclude", "/bin\n/forge\n/githooks\n/.gitignore\n")
    write(root, "n.txt", "n\n")
    code, out = forge(root, "commit", "-m", "seed", ".")
    want("no exclude lines: data files", files_of(root, data=True), ["n.txt"])
    # Without a second history it is plain add and commit.
    root = toy("single")
    write(root, "a.txt", "a\n")
    write(root, "forge/x.py", "x\n")
    code, out = forge(root, "commit", "--all", "-m", "single")
    want("single history = exit", code, 0)
    want("single history: one commit with everything", [f for f in files_of(root) if f in ("a.txt", "forge/x.py")], ["a.txt", "forge/x.py"])
    lacks("single history", out, "private history")
    write(root, "a.txt", "b\n")
    write(root, "forge/x.py", "y\n")
    code, out = forge(root, "commit", "-m", "named", "a.txt")
    want("single history, named path: files", files_of(root), ["a.txt"])
    # Nothing to commit, and a missing message.
    code, out = forge(root, "commit", "-m", "named too", "a.txt")
    want("nothing to commit = exit", code, 0)
    has("nothing to commit", out, "nothing to commit")
    code, out = forge(root, "commit")
    want("no message = exit", code, 2)
    # No path and no --all must not sweep every change into a commit (a 31-file commit once did).
    # Red before the change: "no paths, no --all = exit: got 0, want 2".
    write(root, "forge/swept.py", "X = 2\n")
    e1, d1 = head(root), head(root, data=True)
    code, out = forge(root, "commit", "-m", "no paths")
    want("no paths, no --all = exit", code, 2)
    has("no paths, no --all", out, "--all")
    want("no paths, no --all = neither history moved", (head(root), head(root, data=True)), (e1, d1))


# --- 5b. forge commit, edge cases found by attack round E1
def commit_edge_cases():
    # Red before the change, each message from the unfixed code:
    #  E1-4: "tracked by both histories, then deleted: --all = exit: got 1, want 0" with "the engine commit failed:
    #        error: pathspec 'config/p.json' did not match any file(s) known to git", and the data history keeps " D config/p.json".
    #  E1-5 (git rm --cached, file on disk) and E1-6 (file replaced by a directory) are not fixed here: `commit --only`
    #  re-adds a named path from disk, so it can take neither removal ("nothing to commit"; "unable to index file").
    #  E1-7: "a typo in a named path = exit: got 0, want 2" (it printed "nothing to commit").
    root = toy("edge", overlay=True)
    write(root, "config/p.json", "{}\n")
    write(root, "keep.txt", "k\n")
    write(root, "notes.txt", "n\n")
    want("edge: seed = exit", forge(root, "commit", "-m", "seed", ".")[0], 0)
    # E1-4: a path both histories track, then deleted. The ignore hint tells users to un-ignore it.
    with open(os.path.join(root, ".gitignore"), "a") as f:
        f.write("!/config/\n!/config/p.json\n")
    write(root, "config/p.json", '{"a": 1}\n')
    want("both histories: publish = exit", forge(root, "commit", "-m", "publish", "config/p.json", ".gitignore")[0], 0)
    want("both histories: the engine took both files", files_of(root), [".gitignore", "config/p.json"])
    os.remove(os.path.join(root, "config", "p.json"))
    want("both histories: rm = exit", forge(root, "commit", "-m", "rm", "config/p.json")[0], 0)
    code, out = forge(root, "commit", "--all", "-m", "again")
    want("tracked by both histories, then deleted: --all = exit", code, 0)
    lacks("tracked by both histories, then deleted", out, "failed")
    want("tracked by both histories, then deleted: data status", dirty(root)[1], [])
    # E1-7: a typo in a named path is an error; a clean tracked path stays "nothing to commit".
    os.remove(os.path.join(root, "notes.txt"))
    e0, d0 = head(root), head(root, data=True)
    code, out = forge(root, "commit", "-m", "x", "notes.txy")
    want("a typo in a named path = exit", code, 2)
    has("a typo in a named path", out, "forge commit: notes.txy matches no file and no tracked path")
    want("a typo in a named path: neither history moved", (head(root), head(root, data=True)), (e0, d0))
    code, out = forge(root, "commit", "-m", "x", "notes.txt")
    want("a real deletion named correctly = exit", code, 0)
    want("a real deletion named correctly: files", files_of(root, data=True), ["notes.txt"])
    code, out = forge(root, "commit", "-m", "x", "keep.txt")
    want("a clean tracked path = exit", code, 0)
    has("a clean tracked path", out, "nothing to commit")


# --- 6. the hooks, only in toy repositories
def hook_cases():
    real = os.path.join(FORGE, "githooks")
    for name in ("pre-commit", "commit-msg", "pre-push"):
        p = os.path.join(real, name)
        want("githooks/%s is an executable file" % name, os.path.isfile(p) and os.access(p, os.X_OK), True)
    root = toy("hooks", overlay=True)
    write(root, "config/projects/a.claude.json", "{}\n")
    code, out = forge(root, "commit", "-m", "seed", ".")
    want("hooks: seed = exit", code, 0)
    git_out(root, "config", "core.hooksPath", "githooks")
    if os.path.isdir(os.path.join(root, "githooks")):
        # A Windows copy cannot carry the executable bit (git records 100644 for every file added there), so what is asserted
        # there is what this checkout's repository records, which a POSIX clone of it gets as executable files.
        modes = git_out(FORGE if forge_sysutil.WINDOWS else root, "ls-files", "-s", "githooks")
        want("hooks: modes in the index", sorted(l.split()[0] for l in modes.splitlines()), ["100755"] * len(os.listdir(os.path.join(root, "githooks"))))
    # pre-commit: a clean engine commit passes through the hook ...
    write(root, "forge/extra.py", "X = 1\n")
    git_out(root, "add", "forge/extra.py")
    before = head(root)
    code, out = g(root, "commit", "-q", "-m", "clean")
    want("pre-commit, a clean commit = (exit, moved)", (code, head(root) != before), (0, True))
    # ... and a data path added with -f is refused, by the hook's own words.
    write(root, "config/projects/a.claude.json", '{"a": 1}\n')
    git_out(root, "add", "-f", "config/projects/a.claude.json")
    before = head(root)
    code, out = g(root, "commit", "-q", "-m", "data")
    want("pre-commit, a data path added with -f = (exit, moved)", (code, head(root) != before), (1, False))
    has("pre-commit, a data path added with -f", out, "pre-commit: refused", "config/projects/a.claude.json", "ignored by .gitignore")
    git_out(root, "reset", "-q")
    # pre-commit runs lint: a planted address is refused with the finding, a no-reply form passes.
    for label, text, rc in (("a planted address", "mail bob@" + j("acme", ".io") + "\n", 1), ("its no-reply form", "mail " + NOREPLY + "\n", 0)):
        write(root, "forge/extra.py", "# " + text)
        git_out(root, "add", "forge/extra.py")
        before = head(root)
        code, out = g(root, "commit", "-q", "-m", "x")
        want("pre-commit, %s = (exit, moved)" % label, (code, head(root) != before), (rc, rc == 0))
        if rc:
            has("pre-commit, %s" % label, out, "forge/extra.py:1 [email]", "FAIL lint")
        else:
            has("pre-commit, %s" % label, out, "PASS lint")
    # commit-msg: the same patterns over the message.
    write(root, "forge/extra.py", "X = 3\n")
    git_out(root, "add", "forge/extra.py")
    before = head(root)
    code, out = g(root, "commit", "-q", "-m", "fix for bob@" + j("acme", ".io"))
    want("commit-msg, a planted address = (exit, moved)", (code, head(root) != before), (1, False))
    has("commit-msg, a planted address", out, "(message):1 [email]")
    code, out = g(root, "commit", "-q", "-m", "fix for " + NOREPLY)
    want("commit-msg, the no-reply form = (exit, moved)", (code, head(root) != before), (0, True))
    # The standard trailer must not be refused as an address.
    write(root, "forge/extra.py", "X = 4\n")
    git_out(root, "add", "forge/extra.py")
    before = head(root)
    code, out = g(root, "commit", "-q", "-m", "x\n\nCo-Authored-By: Claude Sonnet <noreply@" + j("anthropic", ".com") + ">")
    want("commit-msg, the standard trailer = (exit, moved)", (code, head(root) != before), (0, True))
    # pre-push: a commit made with --no-verify is caught on the way out; clean history goes.
    remote = os.path.join(TMP, "remote.git")
    run(["git", "init", "-q", "--bare", remote], TMP)
    git_out(root, "remote", "add", "origin", remote)
    code, out = g(root, "push", "-q", "origin", "master")
    want("pre-push, a clean history = exit", code, 0)
    pushed = run(["git", "--git-dir", remote, "rev-parse", "master"], TMP)[1].strip()
    want("pre-push, a clean history arrived", pushed, head(root))
    write(root, "forge/leak.py", "# " + HOME_DIR + "alice/dev\n")
    git_out(root, "add", "forge/leak.py")
    code, out = g(root, "commit", "-q", "--no-verify", "-m", "leak")
    want("pre-push, setup: --no-verify commit = exit", code, 0)
    leaked = head(root)
    code, out = g(root, "push", "-q", "origin", "master")
    want("pre-push, a planted home path = exit", code, 1)
    has("pre-push, a planted home path", out, leaked[:7] + ":forge/leak.py:1 [home path]")
    want("pre-push, the remote did not move", run(["git", "--git-dir", remote, "rev-parse", "master"], TMP)[1].strip(), pushed)
    # A later commit that deletes the file does not unpublish it: the range still holds it.
    os.remove(os.path.join(root, "forge", "leak.py"))
    git_out(root, "add", "-A", "--", "forge/leak.py")
    g(root, "commit", "-q", "-m", "remove it")
    code, out = g(root, "push", "-q", "origin", "master")
    want("pre-push, the leak removed by a later commit = exit", code, 1)
    # A branch with no remote counterpart: the whole branch is the range.
    code, out = g(root, "push", "-q", "origin", "master:fresh")
    want("pre-push, a new remote branch = exit", code, 1)
    has("pre-push, a new remote branch", out, "forge/leak.py:1 [home path]")
    # Deleting a remote branch is not scanned.
    run(["git", "--git-dir", remote, "branch", "gone", pushed], TMP)
    code, out = g(root, "push", "-q", "origin", ":gone")
    want("pre-push, a branch deletion = exit", code, 0)
    # A hook that cannot find bin/forge says so, in its own words, and refuses.
    os.rename(os.path.join(root, "bin", "forge"), os.path.join(root, "bin", "forge.off"))
    write(root, "forge/extra.py", "X = 4\n")
    git_out(root, "add", "forge/extra.py")
    before = head(root)
    code, out = g(root, "commit", "-q", "-m", "no forge")
    want("pre-commit, bin/forge missing = (exit, moved)", (code, head(root) != before), (1, False))
    has("pre-commit, bin/forge missing", out, "pre-commit: refused", "bin/forge")


def worktree_cases():
    """A linked worktree has no config/publish-deny.txt of its own (private files exist only in the main
    checkout), so the list is read from the main checkout `git rev-parse --git-common-dir` names. Red before
    the fallback: "private list, staged file in a linked worktree = exit = 0, want 1" and "output lacks
    'a.txt:1 [private list]', got 'PASS check-public: 1 file(s) checked (public list)'"."""
    word = j("secret", "-word")
    for label, deny_in_main in (("main has a list", True), ("main has no list", False)):
        main = toy("deny-main")
        if deny_in_main:
            write(main, "config/publish-deny.txt", word + "\n")
        # the deny file stays untracked, as in the real checkout: the worktree must not get it from git
        git_out(main, "add", "bin", "forge", "githooks")
        git_out(main, "commit", "-q", "-m", "base")
        tree = os.path.join(TMP, "linked-%d" % _n[0])
        git_out(main, "worktree", "add", "-q", "-b", "wt", tree)
        if os.path.exists(os.path.join(tree, "config", "publish-deny.txt")):
            failures.append("worktree case: the linked worktree holds the deny file itself, the case proves nothing")
        write(tree, "a.txt", "has a %s inside\n" % word)
        git_out(tree, "add", "a.txt")
        code, out = forge(tree, "lint", "--staged")
        if deny_in_main:
            want("private list, staged file in a linked worktree = exit", code, 1)
            has("private list in a linked worktree", out, "a.txt:1 [private list]", "1 pattern(s)")
        else:
            # no list anywhere: None as before, no crash, the public list alone
            want("no list in the main checkout, linked worktree = exit", code, 0)
            has("no list in the main checkout, linked worktree", out, "PASS lint: 1 file(s) checked (public list)")
            lacks("no list in the main checkout, linked worktree", out, "private list")


def worktree_layout_cases():
    """The main checkout of a linked worktree is found from the common git dir's `core.worktree` when it is
    set (a submodule), else from a common dir called `.git`. Red before core.worktree was read, quoted:
    "submodule layout, linked worktree = exit = 0, want 1" and "output lacks '[private list]', got 'PASS
    check-public: 1 file(s) checked (public list)'". A deny file that is not UTF-8 was exit 1 with a
    UnicodeDecodeError traceback, one with `a{` and a 20-digit count exit 1 with an OverflowError traceback;
    both want exit 2.
    After `git init --separate-git-dir` neither the git dir nor its config names the main tree (no core.worktree;
    `git worktree list` reports the git dir itself as the main tree), so a linked worktree of such a checkout
    cannot find the main's list: the check refuses (E1-1)."""
    word = j("secret", "-word")

    def check_message(tree, text):
        write(tree, "msg.txt", text + "\n")
        return forge(tree, "lint", "--message", os.path.join(tree, "msg.txt"))

    def commit_base(main):
        git_out(main, "add", "bin", "forge", "githooks")
        git_out(main, "commit", "-q", "-m", "base")

    # control: a plain checkout, git dir `.git` inside it
    main = toy("plain-main")
    write(main, "config/publish-deny.txt", word + "\n")
    commit_base(main)
    tree = os.path.join(TMP, "linked-%d" % _n[0])
    git_out(main, "worktree", "add", "-q", "-b", "wt", tree)
    code, out = check_message(tree, "a %s inside" % word)
    want("plain layout, linked worktree = exit", code, 1)
    has("plain layout, linked worktree", out, "[private list]")

    # a submodule: its git dir is <super>/.git/modules/sub, named otherwise, and carries core.worktree
    sub_src = toy("sub-src")
    commit_base(sub_src)
    sup = toy("super")
    write(sup, "README", "x\n")
    git_out(sup, "add", "README")
    git_out(sup, "commit", "-q", "-m", "base")
    git_out(sup, "-c", "protocol.file.allow=always", "submodule", "add", "-q", sub_src, "sub")
    sub = os.path.join(sup, "sub")
    write(sub, "config/publish-deny.txt", word + "\n")
    tree = os.path.join(TMP, "linked-%d" % _n[0])
    git_out(sub, "worktree", "add", "-q", "-b", "wt", tree)
    code, out = check_message(tree, "a %s inside" % word)
    want("submodule layout, linked worktree = exit", code, 1)
    has("submodule layout, linked worktree", out, "[private list]")

    # E1-1: a linked worktree of a --separate-git-dir checkout cannot find the main tree, so it cannot read the
    # private list. Red before the fix, quoted: "separate-git-dir layout, linked worktree, a private word = exit
    # = 0, want 2" and "...: output lacks 'main checkout', got 'PASS lint: 1 file(s) checked (public list)\n'"
    # (the same message FAILs in the main checkout, exit 1). It must fail closed: exit 2 (CheckError) naming the
    # problem, never the public list.
    main = toy("sep-main")
    write(main, "config/publish-deny.txt", word + "\n")
    commit_base(main)
    gd = os.path.join(TMP, "sep-gd-%d" % _n[0])
    git_out(main, "init", "-q", "--separate-git-dir", gd)
    code, out = check_message(main, "a %s inside" % word)
    want("separate-git-dir layout, the main checkout = exit", code, 1)
    has("separate-git-dir layout, the main checkout", out, "[private list]")
    tree = os.path.join(TMP, "linked-%d" % _n[0])
    git_out(main, "worktree", "add", "-q", "-b", "wt", tree)
    for label, text in (("a private word", "a %s inside" % word), ("a clean message", "clean")):
        code, out = check_message(tree, text)
        want("separate-git-dir layout, linked worktree, %s = exit" % label, code, 2)
        has("separate-git-dir layout, linked worktree, %s" % label, out, "main checkout", "run the check from the main checkout")
        lacks("separate-git-dir layout, linked worktree, %s" % label, out, "PASS")

    # control: a worktree whose main checkout is found, and has no list, stays the public list
    main = toy("nolist-main")
    commit_base(main)
    tree = os.path.join(TMP, "linked-%d" % _n[0])
    git_out(main, "worktree", "add", "-q", "-b", "wt", tree)
    code, out = check_message(tree, "clean")
    want("linked worktree, main found without a list = exit", code, 0)
    has("linked worktree, main found without a list", out, "PASS lint", "(public list)")

    # control: a linked worktree of a standard bare clone has no main checkout to read and no list: still the
    # public list (a CheckError here would ask for a main checkout that does not exist)
    src = toy("bare-src")
    commit_base(src)
    bare = os.path.join(TMP, "bare-%d.git" % _n[0])
    git_out(src, "clone", "-q", "--bare", src, bare)
    tree = os.path.join(TMP, "linked-%d" % _n[0])
    git_out(bare, "worktree", "add", "-q", tree, "master")
    code, out = check_message(tree, "clean")
    want("bare clone, linked worktree = exit", code, 0)
    has("bare clone, linked worktree", out, "PASS lint", "(public list)")

    # core.bare is a git boolean: `yes` is as true as `true` (red before --bool: "bare clone with core.bare=yes,
    # linked worktree = exit = 2, want 0")
    git_out(bare, "config", "core.bare", "yes")
    code, out = check_message(tree, "clean")
    want("bare clone with core.bare=yes, linked worktree = exit", code, 0)
    has("bare clone with core.bare=yes, linked worktree", out, "PASS lint", "(public list)")

    # E1-1, inherited GIT_DIR: a git hook of one repo exports GIT_DIR and friends, and git then ignores -C. A
    # plain checkout with no list, checked from such a hook, is still the public list. Red with the first fix
    # (exit 2 on the rev-parse of the leaked git dir): "inherited GIT_DIR, plain checkout = exit = 2, want 0"
    # and "output lacks '(public list)', got 'forge lint: ... linked worktree whose main checkout cannot be found'".
    other = toy("leak-other")
    write(other, "config/publish-deny.txt", word + "\n")
    commit_base(other)
    git_out(other, "init", "-q", "--separate-git-dir", os.path.join(TMP, "leak-gd-%d" % _n[0]))
    other_tree = os.path.join(TMP, "linked-%d" % _n[0])
    git_out(other, "worktree", "add", "-q", "-b", "wt", other_tree)
    plain = toy("leak-plain")
    commit_base(plain)
    write(plain, "msg.txt", "clean\n")
    leaked = dict(ENV, GIT_DIR=git_out(other_tree, "rev-parse", "--absolute-git-dir"), GIT_WORK_TREE=other_tree)
    code, out = run([sys.executable, os.path.join(plain, "bin", "forge"), "lint", "--message", os.path.join(plain, "msg.txt")],
                    plain, env=leaked)
    want("inherited GIT_DIR, plain checkout = exit", code, 0)
    has("inherited GIT_DIR, plain checkout", out, "(public list)")

    # control: a stranger's checkout with no data at all (not a worktree) stays the public list
    main = toy("stranger")
    commit_base(main)
    code, out = check_message(main, "clean")
    want("no list, not a worktree = exit", code, 0)
    has("no list, not a worktree", out, "(public list)")

    # E1-3: an invalid list is exit 2 with the file named, never a traceback
    for label, raw, needles in (("not UTF-8", b"ok\n\xff\xfe\n", ("publish-deny.txt",)),
                                ("overflowing repeat count", b"a{99999999999999999999}\n", ("publish-deny.txt:1",))):
        main = toy("bad-deny")
        write(main, "config/publish-deny.txt", raw)
        write(main, "msg.txt", "clean\n")
        code, out = forge(main, "lint", "--message", os.path.join(main, "msg.txt"))
        want("deny file %s = exit" % label, code, 2)
        has("deny file %s" % label, out, "forge lint:", *needles)
        lacks("deny file %s" % label, out, "Traceback")


def push_scope_cases():
    """The pre-push guard scans the commits this push adds to the remote: reachable from the pushed tip and
    from no remote-tracking ref, for a new branch and for an existing one alike. Before, an existing branch
    scanned `remote_sha..local_sha`, so a branch that merged the default branch in re-scanned every commit
    already public there. Red before the fix (case 1, an existing branch that merged the default branch, one
    of whose commit messages is already public there): "push of an existing branch that merged the default
    branch = exit = 1, want 0", the output "FAIL 0dbfba5:(message):1 [private list] zqxv-private ... 3 commit(s)"
    (the old range held the public commit; the fix scans 2), and "the merge arrived = '401b8ea...', want
    'a2e0bdd...'" (the push was refused). Case 4: "a branch at an already-public commit: output lacks 'no new
    commit', got 'PASS check-public: 0 file(s) checked (... 0 commit(s))'".
    Controls that held before and after: a new commit whose message, and one whose content, matches the
    private list is refused on an existing branch and on a new one."""
    word = j("zq", "xv-private")
    root = toy("push-scope")
    write(root, "config/publish-deny.txt", word + "\n")  # the toy private list, untracked as in the real checkout
    remote = os.path.join(TMP, "push-scope-remote-%d.git" % _n[0])
    run(["git", "init", "-q", "--bare", remote], TMP)
    git_out(root, "add", "bin", "forge", "githooks")
    git_out(root, "commit", "-q", "-m", "base")
    git_out(root, "remote", "add", "origin", remote)
    nohook = ["-c", "core.hooksPath=" + os.devnull]  # setup pushes only: the guard is what is under test below
    git_out(root, *(nohook + ["push", "-q", "origin", "master"]))
    git_out(root, "config", "core.hooksPath", "githooks")

    def tip(branch):
        return run(["git", "--git-dir", remote, "rev-parse", "--verify", "-q", branch], TMP)[1].strip()

    def add(rel, text, msg):
        write(root, rel, text)
        git_out(root, "add", rel)
        git_out(root, "commit", "-q", "--no-verify", "-m", msg)  # the guard under test is the push's

    # 1. an existing branch merges the default branch, whose commits (one with the word in its message) are public
    git_out(root, "checkout", "-q", "-b", "feat")
    add("feat1.txt", "clean\n", "feat: one")
    code, out = g(root, "push", "-q", "origin", "feat")
    want("push of a new branch with a clean commit = exit", code, 0)
    git_out(root, "checkout", "-q", "master")
    add("m1.txt", "clean\n", "note about " + word + " in a message")
    git_out(root, *(nohook + ["push", "-q", "origin", "master"]))
    git_out(root, "checkout", "-q", "feat")
    add("feat2.txt", "clean\n", "feat: two")
    git_out(root, "merge", "-q", "--no-edit", "master")
    merged = head(root)
    code, out = g(root, "push", "origin", "feat")
    want("push of an existing branch that merged the default branch = exit", code, 0)
    has("push of an existing branch that merged the default branch", out, "PASS lint", "2 commit(s)")
    lacks("push of an existing branch that merged the default branch", out, "[private list]")
    want("the merge arrived", tip("feat"), merged)

    # 2. an existing branch, one new commit that matches the list: refused, the remote does not move
    git_out(root, "checkout", "-q", "-b", "ex", "master")
    add("ex1.txt", "clean\n", "ex: one")
    code, out = g(root, "push", "-q", "origin", "ex")
    want("existing-branch setup push = exit", code, 0)
    pushed = tip("ex")
    add("ex2.txt", "clean\n", "ex: a " + word + " message")
    code, out = g(root, "push", "origin", "ex")
    want("existing branch, a new commit with the word in its message = exit", code, 1)
    has("existing branch, a new commit with the word in its message", out, ":(message):1 [private list]", "1 commit(s)")
    want("existing branch, message: the remote did not move", tip("ex"), pushed)
    git_out(root, "reset", "-q", "--hard", pushed)
    add("ex3.txt", "has " + word + " inside\n", "ex: three")
    code, out = g(root, "push", "origin", "ex")
    want("existing branch, a new commit with the word in a file = exit", code, 1)
    has("existing branch, a new commit with the word in a file", out, ":ex3.txt:1 [private list]")
    want("existing branch, content: the remote did not move", tip("ex"), pushed)
    git_out(root, "reset", "-q", "--hard", pushed)
    add("ex4.txt", "clean\n", "ex: four")
    code, out = g(root, "push", "origin", "ex")
    want("existing branch, a new clean commit = exit", code, 0)

    # 3. a new remote branch: clean passes, dirty is refused (unchanged)
    add("nb1.txt", "clean\n", "nb: one")
    code, out = g(root, "push", "origin", "ex:nb-clean")
    want("new remote branch, clean = exit", code, 0)
    add("nb2.txt", "has " + word + " inside\n", "nb: two")
    code, out = g(root, "push", "origin", "ex:nb-dirty")
    want("new remote branch, dirty = exit", code, 1)
    has("new remote branch, dirty", out, ":nb2.txt:1 [private list]")
    want("new remote branch, dirty: it was not created", tip("nb-dirty"), "")
    git_out(root, "reset", "-q", "--hard", "HEAD~1")

    # 5. a commit that only a PRIVATE remote has is not public: pushing it to the public remote scans it
    # Red before the fix (CodeRabbit on the PR): "two remotes, existing branch, a commit the other remote has = exit
    # = 0, want 1" and the same for a new branch: `--not --remotes` took the other remote's tracking ref as public.
    priv = os.path.join(TMP, "push-scope-private-%d.git" % _n[0])
    run(["git", "init", "-q", "--bare", priv], TMP)
    git_out(root, "remote", "add", "priv", priv)
    git_out(root, "checkout", "-q", "-b", "shared", "master")
    add("sh1.txt", "clean\n", "shared: one")
    code, out = g(root, "push", "-q", "origin", "shared")
    want("two remotes, setup: the public branch exists = exit", code, 0)
    add("sh2.txt", "has " + word + " inside\n", "shared: two")
    git_out(root, *(nohook + ["push", "-q", "priv", "shared"]))  # only the private remote may have it
    code, out = g(root, "push", "origin", "shared")
    want("two remotes, existing branch, a commit the other remote has = exit", code, 1)
    has("two remotes, existing branch", out, ":sh2.txt:1 [private list]", "1 commit(s)")
    code, out = g(root, "push", "origin", "shared:shared-new")
    want("two remotes, new branch, a commit the other remote has = exit", code, 1)
    has("two remotes, new branch", out, ":sh2.txt:1 [private list]")
    code, out = g(root, "push", "priv", "shared:shared-again")  # control: the remote that has it scans nothing new
    want("two remotes, pushing to the remote that already has the commit = exit", code, 0)
    has("two remotes, the remote that already has it", out, "0 commit(s)", "no new commit")
    # 6. tracking refs are a record of what a remote had, not of what the destination has now. Red before the fix
    # (CodeRabbit, second round): "remote with a fetch refspec under the pushed-to remote's namespace = exit = 0, want 1"
    # (the remote `pv` writes refs/remotes/origin/pv/*, which `--remotes=origin` took for origin's) and "remote whose URL
    # changed to an empty repository = exit = 0, want 1" (the stale tracking ref still excluded the commit).
    pv = os.path.join(TMP, "push-scope-ns-%d.git" % _n[0])
    run(["git", "init", "-q", "--bare", pv], TMP)
    git_out(root, "remote", "add", "pv", pv)
    git_out(root, "config", "remote.pv.fetch", "+refs/heads/*:refs/remotes/origin/pv/*")  # git refuses the name origin/pv itself
    git_out(root, "checkout", "-q", "-b", "ns", "master")
    add("ns1.txt", "clean\n", "ns: one")
    code, out = g(root, "push", "-q", "origin", "ns")
    want("namespace case, setup: the public branch exists = exit", code, 0)
    add("ns2.txt", "has " + word + " inside\n", "ns: two")
    git_out(root, *(nohook + ["push", "-q", "pv", "ns"]))
    code, out = g(root, "push", "origin", "ns")
    want("remote with a fetch refspec under the pushed-to remote's namespace = exit", code, 1)
    has("remote with a fetch refspec under the pushed-to remote's namespace", out, ":ns2.txt:1 [private list]")
    git_out(root, "checkout", "-q", "-b", "mv", "master")
    old = os.path.join(TMP, "push-scope-old-%d.git" % _n[0])
    empty = os.path.join(TMP, "push-scope-empty-%d.git" % _n[0])
    for d in (old, empty):
        run(["git", "init", "-q", "--bare", d], TMP)
    git_out(root, "remote", "add", "moved", old)
    add("mv1.txt", "has " + word + " inside\n", "mv: one")
    git_out(root, *(nohook + ["push", "-q", "moved", "mv"]))  # the tracking ref refs/remotes/moved/mv now exists
    git_out(root, "remote", "set-url", "moved", empty)
    code, out = g(root, "push", "moved", "mv")
    want("remote whose URL changed to an empty repository = exit", code, 1)
    has("remote whose URL changed to an empty repository", out, ":mv1.txt:1 [private list]")
    want("remote whose URL changed: the empty repository got nothing", run(["git", "--git-dir", empty, "for-each-ref"], TMP)[1], "")
    # A destination git cannot read (an unreachable URL), or none, excludes nothing: over-scans, never under-scans.
    for label, url in (("an unreachable URL", os.path.join(TMP, "no-such-remote")), ("no URL", "")):
        r = subprocess.run(["sh", os.path.join(root, "githooks", "pre-push"), "x", url], cwd=root, env=ENV, capture_output=True,
                           text=True, input="refs/heads/shared %s refs/heads/shared %s\n" % (head(root), "0" * 40), timeout=60)
        want("destination, %s = exit" % label, r.returncode, 1)
        has("destination, %s" % label, r.stdout + r.stderr, ":mv1.txt:1 [private list]")
    git_out(root, "reset", "-q", "--hard", "HEAD~1")

    # 4. no new commit is reported as zero and passes; a range that cannot be computed fails closed
    code, out = g(root, "push", "origin", "master:ptr")
    want("a branch at an already-public commit = exit", code, 0)
    has("a branch at an already-public commit", out, "PASS lint", "0 commit(s)", "no new commit")
    r = subprocess.run(["sh", os.path.join(root, "githooks", "pre-push")], cwd=root, env=ENV, capture_output=True, text=True,
                       input="refs/heads/x %s refs/heads/x %s\n" % ("1" * 40, "0" * 40), timeout=60)
    out = r.stdout + r.stderr
    want("a tip git cannot list = exit (fail closed)", r.returncode != 0, True)
    has("a tip git cannot list", out, "forge lint: git rev-list", "pre-push: refused")
    lacks("a tip git cannot list", out, "PASS", "no new commit")


def docs_push_cases():
    """The docs branch's push check (14.5/T5, DTC-383 U5). `core.hooksPath` was the relative `githooks`, which git reads from the folder
    a hook runs in: a linked worktree whose branch has no githooks/ (the .fwx/ worktree of fwx-docs) ran no hook, and a planted name
    went through. The path is now absolute, the hook finds bin/forge from its own folder (a worktree has none), and the ref
    fwx-docs lints in docs mode: a bare date is not flagged there and nowhere else; every other pattern still is.
    Red before, with the absolute path but the old hook: "docs push: a clean commit = exit = 1, want 0" and the output
    "pre-push: refused: <worktree>/bin/forge is missing or neither python3 nor python runs"; with that fixed but no docs mode:
    "docs push: a bare date in a file and a message = exit = 1, want 0" with "[private list]"; with the relative path: "docs push: a
    planted name = exit = 0, want 1" (the hook never ran). Controls held before and after: the planted name, home path and address,
    and a bare date in an engine branch or pushed to another ref, are refused."""
    word = j("zq", "xv-docs")
    date = j("2026-", "12-", "19")
    root = toy("docs-push")
    write(root, "config/publish-deny.txt", word + "\n" + j("\\b\\d{4}-\\d{2}", "-\\d{2}\\b") + "\n")
    remote = os.path.join(TMP, "docs-push-remote-%d.git" % _n[0])
    run(["git", "init", "-q", "--bare", remote], TMP)
    git_out(root, "add", "bin", "forge", "githooks")
    git_out(root, "commit", "-q", "-m", "base")
    git_out(root, "remote", "add", "origin", remote)
    git_out(root, "push", "-q", "origin", "master")
    git_out(root, "config", "core.hooksPath", os.path.join(root, "githooks"))
    wt = os.path.join(TMP, "docs-push-wt-%d" % _n[0])
    git_out(root, "worktree", "add", "-q", "-b", "fwx-docs", wt, "master")
    git_out(wt, "rm", "-rq", "bin", "forge", "githooks")
    write(wt, "notes/a.md", "clean\n")
    git_out(wt, "add", "notes/a.md")
    git_out(wt, "-c", "core.hooksPath=" + os.devnull, "commit", "-q", "-m", "docs: base")
    want("docs push: the docs branch holds no githooks/", os.path.exists(os.path.join(wt, "githooks")), False)

    def tip(branch):
        return run(["git", "--git-dir", remote, "rev-parse", "--verify", "-q", branch], TMP)[1].strip()

    def add(where, rel, text, msg, hooks=False):
        write(where, rel, text)
        git_out(where, "add", rel)
        skip = [] if hooks else ["-c", "core.hooksPath=" + os.devnull]  # a setup commit: the guard under test is the push's
        return g(where, *(skip + ["commit", "-q", "-m", msg]))

    add(wt, "notes/b.md", "clean too\n", "docs: clean")
    code, out = g(wt, "push", "origin", "fwx-docs")
    want("docs push: a clean commit = exit", code, 0)
    has("docs push: a clean commit (the hook ran from the worktree)", out, "PASS lint")
    add(wt, "notes/c.md", "decided on %s\n" % date, "docs: decided on %s" % date)
    code, out = g(wt, "push", "origin", "fwx-docs")
    want("docs push: a bare date in a file and a message = exit", code, 0)
    has("docs push: a bare date", out, "PASS lint")
    want("docs push: the date arrived", tip("fwx-docs"), head(wt))
    pushed = tip("fwx-docs")
    for label, text, rule in (("a planted name", "about " + word + "\n", "[private list]"),
                              ("a home path", "# " + HOME_DIR + "alice/dev\n", "[home path]"),
                              ("an address", "mail bob@" + j("acme", ".io") + "\n", "[email]")):
        add(wt, "notes/d.md", text, "docs: more")
        code, out = g(wt, "push", "origin", "fwx-docs")
        want("docs push: %s = exit" % label, code, 1)
        has("docs push: %s" % label, out, "notes/d.md:1 " + rule, "pre-push: refused")
        want("docs push: %s: the remote did not move" % label, tip("fwx-docs"), pushed)
        git_out(wt, "reset", "-q", "--hard", pushed)
    # the date is exempt for the ref fwx-docs only
    add(wt, "notes/e.md", "decided on %s\n" % date, "docs: again")
    code, out = g(wt, "push", "origin", "fwx-docs:other")
    want("docs push: a bare date pushed to another ref = exit", code, 1)
    has("docs push: a bare date pushed to another ref", out, "notes/e.md:1 [private list]")
    git_out(wt, "reset", "-q", "--hard", pushed)
    git_out(root, "checkout", "-q", "-b", "feat")
    add(root, "forge/dated.py", "# decided on %s\n" % date, "feat: dated")
    code, out = g(root, "push", "origin", "feat")
    want("docs push: a bare date in an engine commit = exit", code, 1)
    has("docs push: a bare date in an engine commit", out, "forge/dated.py:1 [private list]")
    want("docs push: an engine commit with a date: the remote did not move", tip("feat"), "")
    # the worktree's own commit hooks run too (the same absolute path): the docs branch takes a date, a name is refused
    code, out = add(wt, "notes/f.md", "decided on %s\n" % date, "docs: decided on %s" % date, hooks=True)
    want("docs commit: a bare date in a file and a message = exit", code, 0)
    code, out = add(wt, "notes/g.md", "about " + word + "\n", "docs: name", hooks=True)
    want("docs commit: a planted name = exit", code, 1)
    has("docs commit: a planted name", out, "notes/g.md:1 [private list]", "pre-commit: refused")
    git_out(wt, "reset", "-q", "--hard", "HEAD")
    code, out = add(wt, "notes/h.md", "clean\n", "docs: about " + word, hooks=True)
    want("docs commit: a planted name in the message = exit", code, 1)
    has("docs commit: a planted name in the message", out, "(message):1 [private list]", "commit-msg: refused")


def hooks_path_row_cases():
    """The doctor's `git hooks` row (14.5/T5): FAIL on the checkout's own repository when core.hooksPath is unset, relative or
    another folder, naming `forge init`; PASS on the checkout's own githooks in either spelling git keeps (slashes or backslashes),
    saying what it looked at; SKIP, NOT RUN, NOT ARMED, outside a git repository. Red before: "AttributeError: module 'forge.publish'
    has no attribute 'git_hooks_row'"."""
    root = toy("hooks-row")
    own = os.path.join(root, "githooks")
    spellings = [("slashes", own.replace("\\", "/")), ("backslashes", own.replace("/", "\\") if forge_sysutil.WINDOWS else own)]
    cases = [("unset", None, "FAIL"), ("relative", "githooks", "FAIL"), ("another folder", os.path.join(TMP, "elsewhere"), "FAIL")]
    cases += [("the checkout's, " + label, value, "PASS") for label, value in spellings]
    for label, value, level in cases:
        if value is None:
            run(["git", "-C", root, "config", "--unset", "core.hooksPath"], root)
        else:
            git_out(root, "config", "core.hooksPath", value)
        r = forge_publish.git_hooks_row(root)
        want("git hooks row, %s = (level, name)" % label, (r.level, r.name), (level, "git hooks"))
        if level == "FAIL":
            has("git hooks row, %s" % label, r.detail, "forge init")
        else:
            has("git hooks row, %s" % label, r.detail, "looked at")
    bare = os.path.join(TMP, "hooks-row-nogit")
    os.makedirs(bare)
    r = forge_publish.git_hooks_row(bare)
    want("git hooks row, not a repository = level", r.level, "SKIP")
    has("git hooks row, not a repository", r.detail, "NOT RUN, NOT ARMED")


def remote_has_env_cases():
    """DTC-383 U5: a git hook's environment can carry GIT_DIR, which makes git ignore `-C`; `remote_has` takes the repository
    variables out of the environment for both calls. Red before: "remote_has with GIT_DIR at another repository = [], want
    ['<sha>']" (cat-file looked in the decoy, which lacks the commit)."""
    target = toy("remote-has")
    git_out(target, "add", "bin", "forge")
    git_out(target, "commit", "-q", "-m", "base")
    remote = os.path.join(TMP, "remote-has-%d.git" % _n[0])
    run(["git", "init", "-q", "--bare", remote], TMP)
    git_out(target, "push", "-q", remote, "master")
    sha = head(target)
    decoy = os.path.join(TMP, "remote-has-decoy-%d" % _n[0])
    os.makedirs(decoy)
    run(["git", "init", "-q"], decoy)
    old = os.environ.get("GIT_DIR")
    try:
        os.environ.pop("GIT_DIR", None)
        want("remote_has without GIT_DIR (control)", forge_publish.remote_has(remote, root=target), [sha])
        os.environ["GIT_DIR"] = os.path.join(decoy, ".git")
        want("remote_has with GIT_DIR at another repository", forge_publish.remote_has(remote, root=target), [sha])
    finally:
        if old is None:
            os.environ.pop("GIT_DIR", None)
        else:
            os.environ["GIT_DIR"] = old


def commit_long_cases():
    """A commit of many paths hands them to `git add` and `git commit` through --pathspec-from-file on stdin, never on the
    command line: Windows' limit is 32,767 characters and a list of 27,390 paths ended in WinError 206 (DTC-175). The trace
    case is red on every system, the commit itself only where the line is too long. Red before the change: "long list: add
    and commit read the paths from stdin = [False, False], want [True, True]" and, in WSL, "long list: no git command line
    holds the paths = [100073, 100088], want []"; on Windows also "long list = exit = 1, want 0" with "FileNotFoundError:
    [WinError 206] The filename or extension is too long"."""
    root = toy("long", overlay=True)
    want("long list: seed = exit", forge(root, "commit", "-m", "seed", ".")[0], 0)
    names = ["notes/a-folder-with-a-rather-long-name-to-fill-the-line/file-%04d-with-some-padding-in-its-name.txt" % i
             for i in range(1000)]
    for n in names:
        write(root, n, "x\n")
    trace = os.path.join(TMP, "long-trace.txt")
    code, out = run([sys.executable, os.path.join(root, "bin", "forge"), "commit", "-m", "many", "notes"], root,
                    env=dict(ENV, GIT_TRACE=trace))
    want("long list = exit", code, 0)
    want("long list: every file in the data commit", len(files_of(root, data=True)), len(names))
    lines = [l for l in (open(trace, errors="replace").read().splitlines() if os.path.exists(trace) else [])
             if "built-in: git " in l and any(" %s " % c in l for c in ("add", "commit"))]
    got = [any("--pathspec-from-file=-" in l for l in lines if " %s " % c in l) for c in ("add", "commit")]
    want("long list: add and commit read the paths from stdin", got, [True, True])
    want("long list: no git command line holds the paths", [len(l) for l in lines if len(l) > 2000], [])
    # Non-ASCII paths: git reads the stdin pathspec as UTF-8 and writes paths as UTF-8, whatever the locale's code page
    # (cp1252 on Windows); one name is outside cp1252, and the UTF-8 of U+015D holds 0x9D, a byte cp1252 cannot decode.
    # forge runs here without the sandbox's PYTHONUTF8=1, as a user's shell runs it. Only a code page that is not UTF-8
    # shows the fault, so it is red on Windows and passes either way on a UTF-8 Linux. Red before the change, on
    # Windows: "non-ASCII named paths = exit = (1, '... publish.py", line 249, in nul_list ... AttributeError: 'NoneType'
    # object has no attribute 'split''), want (0, '')" (cp1252 could not decode git's output) and "non-ASCII named paths:
    # in the data commit = [the 1000 notes of the commit before], want [...]"; with git read and written as UTF-8 but the
    # note printed in cp1252: "UnicodeEncodeError: 'charmap' codec can't encode character 'ŝ'", after the commit.
    uni = ["notes/ñ.md", "notes/日本.md", "notes/ŝ.md"]
    for n in uni:
        write(root, n, "x\n")
    r = subprocess.run([sys.executable, os.path.join(root, "bin", "forge"), "commit", "-m", "non-ascii"] + uni, cwd=root,
                       env={k: v for k, v in ENV.items() if k != "PYTHONUTF8"}, capture_output=True, timeout=60,
                       stdin=subprocess.DEVNULL)
    want("non-ASCII named paths = exit", (r.returncode, r.stderr.decode("utf-8", "replace")[-200:] if r.returncode else ""), (0, ""))
    r = subprocess.run(["git", "--git-dir", os.path.join(root, ".forge-data.git"), "--work-tree", root, "-c", "core.quotePath=false",
                        "show", "-z", "--name-only", "--format=", "HEAD"], cwd=root, env=ENV, capture_output=True, timeout=60)
    want("non-ASCII named paths: in the data commit", sorted(n for n in r.stdout.decode("utf-8", "replace").split("\0") if n),
         sorted(uni))


# --- 5c. forge commit and the layout of `.fwx/`
def published_now_cases():
    """published_now (a path the working .gitignore un-ignores that the committed one ignores) never puts the paths on a git
    command line, and a failing git is an error, not "nothing is being published", which turns the hold on the private paths off.
    `git ls-files` has no --pathspec-from-file, so the paths are not handed over at all: the list git gives is cut down here.
    Red before the change: "published_now: no git command line holds a path = ['pub/file-...'], want []" and "published_now: a failing
    git ls-files raises CheckError = 'returned set()', want 'CheckError'"."""
    root = toy("pubnow")
    write(root, ".gitignore", "/pub/\n")
    git_out(root, "add", "-A", "--", ".gitignore")
    git_out(root, "commit", "-q", "-m", "ignore pub")
    write(root, ".gitignore", "")
    names = ["pub/file-%04d-with-a-name-long-enough-to-show-on-a-line.txt" % i for i in range(20)]
    for n in names:
        write(root, n, "x\n")
    real_run, real_root, seen = forge_publish.run, forge_publish.lib.ROOT, []
    forge_publish.lib.ROOT = root

    def spy(argv, stdin=None):
        seen.append(argv)
        return real_run(argv, stdin)

    def failing(argv, stdin=None):
        r = real_run(argv, stdin)
        return subprocess.CompletedProcess(argv, 128, "", "fatal: boom") if "ls-files" in argv else r

    try:
        forge_publish.run = spy
        want("published_now: the un-ignored paths", sorted(forge_publish.published_now(names + ["other.txt"])), sorted(names))
        want("published_now: no git command line holds a path", [a for argv in seen for a in argv if a in names], [])
        forge_publish.run = failing
        try:
            got = "returned %r" % (forge_publish.published_now(names),)
        except forge_publish.CheckError as e:
            got = "CheckError" if "ls-files" in str(e) else "CheckError without ls-files: %s" % e
        want("published_now: a failing git ls-files raises CheckError", got, "CheckError")
    finally:
        forge_publish.run, forge_publish.lib.ROOT = real_run, real_root


def data_tracked_cases():
    """The data history tracks a file the engine's .gitignore does not ignore (the engine's ignore file is a short denylist
    while both histories share one work tree): forge commit routes it to the data history, never the public one."""
    root = toy("tracked", overlay=True)
    write(root, ".gitignore", "/config/\n/.forge-data.git\n__pycache__/\n")
    write(root, "scripts/backup/run.py", "A = 1\n")
    git_out(root, "add", "-f", "scripts/backup/run.py", data=True)
    git_out(root, "commit", "-q", "-m", "seed", data=True)
    write(root, "scripts/backup/run.py", "A = 2\n")
    e0, d0 = head(root), head(root, data=True)
    code, out = forge(root, "commit", "-m", "tracked private", "scripts/backup/run.py")
    want("a data-tracked path the engine does not ignore = exit", code, 0)
    want("a data-tracked path the engine does not ignore: the data history moved", head(root, data=True) != d0, True)
    want("a data-tracked path the engine does not ignore: the engine did not move", head(root), e0)


def main():
    public_cases()
    pinned_asset_cases()
    private_cases()
    worktree_cases()
    worktree_layout_cases()
    allowlist_cases()
    phase_paths_cases()
    own_files_cases()
    range_cases()
    root_cases()
    commit_cases()
    data_tracked_cases()
    commit_edge_cases()
    commit_long_cases()
    published_now_cases()
    hook_cases()
    push_scope_cases()
    docs_push_cases()
    hooks_path_row_cases()
    remote_has_env_cases()
    for msg in failures:
        print("FAIL", msg)
    for msg in notrun:
        print("NOT RUN", msg)
    print("%d failure(s)" % len(failures))
    sandbox.cleanup(failures)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
