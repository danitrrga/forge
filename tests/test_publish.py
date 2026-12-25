#!/usr/bin/env python3
"""`plasma lint`, the plain .gitignore, the end of the data history (no `plasma commit`, no second history) and the three
githooks. Every world is a toy repository built under TMPDIR: the hooks are only ever wired
(core.hooksPath) inside one, never in this checkout.

Every planted string is built by concatenation, so this file passes the public list itself (the
last case runs the list over it and over plasma/publish.py).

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
PLASMA = sandbox.PLASMA
sys.path.insert(0, PLASMA)
from plasma import publish as plasma_publish  # noqa: E402
from plasma import sysutil as plasma_sysutil  # noqa: E402

# The private list exists wherever the data does; a stranger's checkout has none, and then the cases that
# need it print NOT RUN instead of failing. config/projects/ alone is not the data: `plasma init` creates it in a
# stranger's checkout.
#
# A linked worktree never holds the private list (the engine's git ignores it), so its data is the main
# checkout's (plasma.publish.main_checkout).
def _has_data(root):
    return os.path.isdir(os.path.join(root, "config", "projects")) and os.path.exists(
        os.path.join(root, "config", "publish-deny.txt"))


DATA_ROOT = PLASMA
if not _has_data(PLASMA):
    _main = plasma_publish.main_checkout(PLASMA)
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


def plasma(root, *args):
    return run([sys.executable, os.path.join(root, "bin", "plasma")] + list(args), root)


GIT_C = ["-c", "commit.gpgsign=false", "-c", "init.defaultBranch=master", "-c", "maintenance.auto=false",
         "-c", "gc.auto=0"]


def g(root, *args):
    return run(["git", "-C", root] + GIT_C + list(args), root)


def git_out(root, *args):
    code, out = g(root, *args)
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


def toy(name, deny=False, hooks=False):
    """A toy checkout with the real bin/plasma, plasma/ package and githooks/ in it."""
    global _TOY_BASE
    if _TOY_BASE is None:
        base = os.path.join(TMP, "_toy_base")
        os.makedirs(os.path.join(base, "bin"))
        shutil.copy2(os.path.join(PLASMA, "bin", "plasma"), os.path.join(base, "bin", "plasma"))
        shutil.copytree(os.path.join(PLASMA, "plasma"), os.path.join(base, "plasma"), ignore=shutil.ignore_patterns("__pycache__"))
        if os.path.isdir(os.path.join(PLASMA, "githooks")):
            shutil.copytree(os.path.join(PLASMA, "githooks"), os.path.join(base, "githooks"))
        git_out(base, "init", "-q")
        _TOY_BASE = base
    _n[0] += 1
    root = os.path.join(TMP, "%s-%d" % (name, _n[0]))
    shutil.copytree(_TOY_BASE, root)
    if deny and os.path.exists(DENY):
        write(root, "config/publish-deny.txt", open(DENY, "rb").read())
    if hooks:
        git_out(root, "config", "core.hooksPath", "githooks")
    return root


def head(root):
    code, out = g(root, "rev-parse", "HEAD")
    return out.strip() if code == 0 else "0" * 40  # no commit yet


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
    # Every pattern runs in-process through plasma_publish.scan (the exact function `plasma lint` calls).
    for label, name, content, rule in PUBLIC_CASES:
        data = content if isinstance(content, bytes) else content.encode("utf-8")
        hits = plasma_publish.scan("docs/" + name, data, None)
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
            code, out = plasma(root, "lint", mode)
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
    code, out = plasma(root, "lint", "--all")
    has("the hit names its line", out, "a.txt:3 [home path]")
    # Nothing checked is a FAIL for --all (an empty tree means a wrong root), not for --staged.
    root = toy("pub-empty")
    code, out = plasma(root, "lint", "--all")
    want("--all over no file = exit", code, 1)
    has("--all over no file", out, "FAIL lint", "0 file(s)")
    code, out = plasma(root, "lint", "--staged")
    want("--staged over nothing staged = exit", code, 0)
    has("--staged over nothing staged", out, "PASS lint", "0 file(s)")
    code, out = plasma(root, "lint")
    want("no mode = exit", code, 2)
    # Direct public_hits checks for Windows drive-letter paths, uppercase tailnet hosts, and PGP private key blocks.
    want("public_hits, Windows Users path",
         plasma_publish.public_hits(WIN_USERS_DIR + "alice\\dev\\repo"),
         [("home path", WIN_USERS_DIR + "alice")])
    want("public_hits, lowercase Windows users path",
         plasma_publish.public_hits(WIN_USERS_LOW + "bob\\notes.md"),
         [("home path", WIN_USERS_LOW + "bob")])
    want("public_hits, JSON-escaped Windows Users path",
         plasma_publish.public_hits(WIN_USERS_ESC + "alice\\\\x"),
         [("home path", WIN_USERS_ESC + "alice")])
    want("public_hits, JSON-escaped lowercase Windows users path",
         plasma_publish.public_hits(WIN_USERS_LOW_ESC + "bob\\\\notes.md"),
         [("home path", WIN_USERS_LOW_ESC + "bob")])
    want("public_hits, JSON-escaped Windows home path",
         plasma_publish.public_hits(WIN_HOME_ESC + "alice\\\\repo"),
         [("home path", WIN_HOME_ESC + "alice")])
    want("public_hits, forward-slash lowercase Windows users path",
         plasma_publish.public_hits(WIN_USERS_LOW_FWD + "alice/dev"),
         [("home path", WIN_USERS_LOW_FWD + "alice")])
    want("public_hits, file URI lowercase Windows users path",
         plasma_publish.public_hits(WIN_USERS_URI_LOW + "alice/repo"),
         [("home path", j("c:/", "users/") + "alice")])
    want("public_hits, forward-slash Windows Users path reports once",
         plasma_publish.public_hits(WIN_USERS_FWD + "alice/dev"),
         [("home path", WIN_USERS_FWD + "alice")])
    want("public_hits, file URI Windows Users path reports once",
         plasma_publish.public_hits(WIN_USERS_URI_UP + "alice/repo"),
         [("home path", WIN_USERS_FWD + "alice")])
    want("public_hits, forward-slash Windows home path reports once",
         plasma_publish.public_hits(WIN_HOME_FWD + "bob"),
         [("home path", WIN_HOME_FWD + "bob")])
    want("public_hits, forward-slash Windows documentation name passes",
         plasma_publish.public_hits(WIN_USERS_FWD + "user"), [])
    want("public_hits, forward-slash Windows capitalized documentation name passes",
         plasma_publish.public_hits(WIN_USERS_FWD + "User"), [])
    want("public_hits, mixed-separator Windows Users path (backslash-slash)",
         plasma_publish.public_hits(WIN_USERS_MIX_BF + "alice/dev"),
         [("home path", WIN_USERS_MIX_BF + "alice")])
    want("public_hits, mixed-separator Windows Users path (slash-backslash)",
         plasma_publish.public_hits(WIN_USERS_MIX_FB + "alice\\dev"),
         [("home path", WIN_USERS_MIX_FB + "alice")])
    want("public_hits, mixed-separator Windows home path (backslash-slash)",
         plasma_publish.public_hits(WIN_HOME_MIX_BF + "bob"),
         [("home path", WIN_HOME_MIX_BF + "bob")])
    want("public_hits, mixed-separator Windows home path (slash-backslash)",
         plasma_publish.public_hits(WIN_HOME_MIX_FB + "bob"),
         [("home path", WIN_HOME_MIX_FB + "bob")])
    want("public_hits, mixed-separator Windows documentation name passes (backslash-slash)",
         plasma_publish.public_hits(WIN_USERS_MIX_BF + "user/dev"), [])
    want("public_hits, mixed-separator Windows capitalized documentation name passes (slash-backslash)",
         plasma_publish.public_hits(WIN_USERS_MIX_FB + "User\\dev"), [])
    want("public_hits, Unix /Users/ path reports once",
         plasma_publish.public_hits(USERS_DIR + "alice/dev"),
         [("home path", USERS_DIR + "alice")])
    want("public_hits, Unix /home/ path reports once",
         plasma_publish.public_hits(HOME_DIR + "alice/dev"),
         [("home path", HOME_DIR + "alice")])
    want("public_hits, uppercase tailnet host",
         plasma_publish.public_hits("mybox" + TS_NET_UPPER),
         [("tailnet host", "mybox" + TS_NET_UPPER)])
    want("public_hits, PGP private key block",
         plasma_publish.public_hits(PGP_KEY_HEAD),
         [("private key", PGP_KEY_HEAD)])
    want("public_hits, SSH2 encrypted private key",
         plasma_publish.public_hits(SSH2_KEY_HEAD),
         [("private key", SSH2_KEY_HEAD)])
    want("public_hits, GitHub /users/ REST URL passes",
         plasma_publish.public_hits("https://api.github.com/users/octocat"), [])
    want("public_hits, GET /users/me passes",
         plasma_publish.public_hits("GET /users/me HTTP/1.1"), [])
    # Negative control: with KEY_RE as "-----BEGIN [A-Z0-9 ]+-----|---- BEGIN SSH2 [A-Z ]+ ----" and the
    # `"PRIVATE KEY" in line` prefilter as `"BEGIN" in line`, each of the four public headers below fails, e.g.
    # "public_hits, PGP public key block passes = [('private key', '-----BEGIN PGP PUBLIC KEY BLOCK-----')], want []".
    want("public_hits, PGP public key block passes",
         plasma_publish.public_hits(j("-----BEGIN ", "PGP PUBLIC KEY BLOCK-----")), [])
    want("public_hits, PGP signature passes",
         plasma_publish.public_hits(j("-----BEGIN ", "PGP SIGNATURE-----")), [])
    want("public_hits, PGP message passes",
         plasma_publish.public_hits(j("-----BEGIN ", "PGP MESSAGE-----")), [])
    want("public_hits, SSH2 public key passes",
         plasma_publish.public_hits(j("---- BEGIN ", "SSH2 PUBLIC KEY ----")), [])


# --- 1b. a reviewed asset: an image or font file is refused by its extension, since its bytes cannot
# be read for personal data; publish.PUBLIC_ASSETS names the few a person has looked at, by path and
# sha256. Red before the pin existed: "the pinned bytes at the pinned path = [(0, 'binary asset',
# '.png')], want []".
def pinned_asset_cases():
    sys.path.insert(0, PLASMA)
    from plasma import publish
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


# --- 1b2. the website's written pages show made-up computers, and its lockfile holds random digests. Under apps/webpage, and for
# exactly those strings, they are no hit; anywhere else, any other name, date or digest, a real home folder and a key still are.
# Red before the allowances: "a sample home in a page of the site = ['home path'], want []"; red before they were narrowed to the
# file, the two dates and the one digest: "a sample date in another page = [], want ['private list']"; red before a sample had to be
# followed by its own path or owner: "still a hit in a page of the site: home that is an address = False, want True".
def site_cases():
    sys.path.insert(0, PLASMA)
    from plasma import publish
    import hashlib
    import re
    page, dates_page, other = "apps/webpage/src/content/docs/plasma/x.md", "apps/webpage/src/content/docs/plasma/commands.md", "docs/x.md"
    lock = "apps/webpage/pnpm-lock.yaml"
    rules = lambda path, text, deny=None: [r for _, r, _ in publish.scan(path, text.encode(), deny)]
    win = "C:" + "\\" + "Users" + "\\"
    ssh = "git" + "@" + "github.com"
    for what, text in (("home", "C:/" + "Users/ada/code"), ("Windows home", win + "you" + "\\x"), ("ssh address", ssh + ":you/stack.git")):
        want("a sample %s in a page of the site" % what, rules(page, text), [])
        want("the same %s outside the site" % what, len(rules(other, text)), 1)
        want("the same %s beside the pages of the site" % what, len(rules("apps/webpage/README.md", text)), 1)
    for where in (page, "apps/webpage/src/site.ts", lock):
        for what, text in (("Windows home", "C:/" + "Users/alice/code"), ("Unix home", "/" + "home/alice/code"),
                           ("Unix home with a sample name", "/" + "home/ada/code"), ("longer name", "C:/" + "Users/adam/code"),
                           ("name that begins like a sample", "C:/" + "Users/ada.smith/code")):
            want("a real %s in %s" % (what, where), rules(where, text), ["home path"])
        want("a real address in %s" % where, rules(where, "alice" + "@" + "github.com"), ["email"])
        want("a key in %s" % where, len(rules(where, "ghp_" + "a1B2" * 9)), 1)
        want("a private key in %s" % where, rules(where, "-----BEGIN " + "RSA PRIVATE KEY-----"), ["private key"])
    dated = [(1, re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}"))]
    for last in ("01", "31"):
        day = "-".join(("2026", "01", last))
        want("the sample date %s of the commands page" % last, rules(dates_page, day, dated), [])
        want("the same date %s in a timestamp of the commands page" % last, rules(dates_page, day + "T18:00:00Z", dated), [])
        want("a sample date in another page", rules(page, day, dated), ["private list"])
        want("a sample date outside the site", rules(other, day, dated), ["private list"])
    want("another date in the commands page", rules(dates_page, "-".join(("2026", "02", "01")), dated), ["private list"])
    # A sample is no cover for a longer real value: the home name must be followed by a path, the address by the made-up owner.
    for what, text in (("home that is an address", "C:/" + "Users/ada" + "@" + "realcorp.com"), ("home with a space", "C:/" + "Users/ada smith/x"),
                       ("short name of a home", "C:/" + "Users/ada~1/x"), ("home with a dash", "C:/" + "Users/ada-smith/x"),
                       ("home on another drive", "D:/" + "Users/ada/x"), ("another host", ssh + ".alice.net:you/x"),
                       ("another local part", "alice%" + ssh + ":you/x"), ("dashed local part", "x-" + ssh + ":you/x"),
                       ("home named like the address", "/" + "home/" + ssh + ":you/x"), ("another owner", ssh + ":alice/private.git"),
                       ("an owner that begins like the made-up one", ssh + ":youssef/x"), ("dotted local part", "x." + ssh + ":you/x"),
                       ("local part with a plus", "x+" + ssh + ":you/x"), ("a sample name in another case", "C:/" + "Users/Ada/x")):
        want("still a hit in a page of the site: %s" % what, bool(rules(page, text)), True)
    want("a sample home in the site's code", rules("apps/webpage/src/site.ts", "C:/" + "Users/ada/code"), ["home path"])
    for day in ("-".join(("2026", "01", "15")), "-".join(("2025", "01", "31")), "1" + "-".join(("2026", "01", "01")),
                "-".join(("2026", "01", "31")) + "1"):
        want("still a hit in the commands page: %s" % day, rules(dates_page, day, [(1, re.compile(day))]), ["private list"])
    word = [(1, re.compile("zzq", re.IGNORECASE))]
    value = "sha512-" + "A" * 40 + "zzq" + "A" * 43 + "=="
    digest = "    resolution: {integrity: %s}" % value
    saved = publish.SITE_DIGESTS if hasattr(publish, "SITE_DIGESTS") else set()
    try:
        publish.SITE_DIGESTS = {hashlib.sha256(value.encode()).hexdigest()}
        want("a word inside the pinned digest of the site's lockfile", rules(lock, digest, word), [])
        want("the word beside the pinned digest", rules(lock, digest + " zzq", word), ["private list"])
        want("the word inside another digest", rules(lock, digest.replace("A" * 43, "B" * 43), word), ["private list"])
        want("the pinned digest in another file", rules(other, digest, word), ["private list"])
    finally:
        publish.SITE_DIGESTS = saved


# --- 1c. text in UTF-16, which Windows PowerShell 5.1 writes with `>`
UTF16 = (("little endian, marked", b"\xff\xfe", "utf-16-le"), ("big endian, marked", b"\xfe\xff", "utf-16-be"),
         ("little endian", b"", "utf-16-le"), ("big endian", b"", "utf-16-be"))


def utf16_cases():
    """Every mode reads a text file in UTF-16, in both byte orders, with and without a byte order mark: the rule and the line are those of
    the same text in UTF-8. Controls: a clean one passes, and so does a binary file."""
    import re
    word = "zqx\u00f1v"
    deny = [(1, re.compile(word, re.IGNORECASE))]
    text = "clean \u2014 caf\u00e9\r\nin " + HOME_DIR + "alice/x\r\nkey " + j("gh", "p_", "Zq7" * 14) + "\r\nthe " + word.upper() + " word\r\n"
    rules = [(2, "home path"), (3, "GitHub token"), (4, "private list")]
    want("UTF-8 (control)", [h[:2] for h in plasma_publish.scan("a.md", text.encode(), deny)], rules)
    for label, mark, enc in UTF16:
        want("UTF-16, " + label, [h[:2] for h in plasma_publish.scan("a.md", mark + text.encode(enc), deny)], rules)
        want("UTF-16, %s, clean" % label, plasma_publish.scan("a.md", mark + "clean \u2014 caf\u00e9\r\nmore\r\n".encode(enc), deny), [])
    want("a binary file (control)", plasma_publish.scan("a.bin", bytes(range(256)) * 40, deny), [])
    # Text in UTF-8 with a NUL byte in it. Control, such bytes read as UTF-16 only: "UTF-8 with a NUL byte = [], want [(2, 'home path'), ...]".
    want("UTF-8 with a NUL byte", [h[:2] for h in plasma_publish.scan("a.md", b"\0" + text.encode(), deny)], rules)
    root = toy("utf16")
    write(root, "a.txt", "clean\n")
    commit_files(root, "one", "a.txt")
    first = head(root)
    data = b"\xff\xfe" + text.replace(word.upper(), "last").encode("utf-16-le")
    write(root, "b.md", data)
    git_out(root, "add", "b.md")
    write(root, "message", data)
    for mode, name in ((("--staged",), "b.md"), (("--all",), "b.md"), (("--message", os.path.join(root, "message")), "(message)")):
        code, out = plasma(root, "lint", *mode)
        want("UTF-16, lint %s = exit" % mode[0], code, 1)
        has("UTF-16, lint " + mode[0], out, name + ":2 [home path]", name + ":3 [GitHub token]", "FAIL lint: 2 hit(s)")
    git_out(root, "commit", "-q", "-m", "two")
    code, out = plasma(root, "lint", "--range", first + "..HEAD")
    want("UTF-16, lint --range = exit", code, 1)
    has("UTF-16, lint --range", out, ":b.md:2 [home path]", "FAIL lint: 2 hit(s)")


# --- 2. the private list
def private_cases():
    root = toy("deny")
    write(root, "config/publish-deny.txt", "# a comment\n\nsecret-word\n(?i)other\\d+\n")
    write(root, "a.txt", "has a Secret-Word inside\n")
    write(root, "b.txt", "has other42 inside\n")
    write(root, "c.txt", "a clean line\n")
    git_out(root, "add", "a.txt", "b.txt", "c.txt")
    code, out = plasma(root, "lint", "--all")
    want("private list, two files hit = exit", code, 1)
    has("private list", out, "a.txt:1 [private list]", "b.txt:1 [private list]", "3 file(s) checked", "2 pattern(s)")
    lacks("private list", out, "c.txt")
    # LICENSE is exempt from the private list only.
    write(root, "LICENSE", "Copyright (c) secret-word\n")
    write(root, "a.txt", "clean\n")
    write(root, "b.txt", "clean\n")
    git_out(root, "add", "a.txt", "b.txt", "LICENSE")
    code, out = plasma(root, "lint", "--all")
    want("LICENSE with a private word = exit", code, 0)
    write(root, "LICENSE", "Copyright (c) x\n" + HOME_DIR + "alice/x\n")
    git_out(root, "add", "LICENSE")
    code, out = plasma(root, "lint", "--all")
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
            ("a date outside the tasks", "plasma/x.py", "# decided " + day, True),
            ("a date in the benchmark's own docs", "benchmarks/skill-bench/SOURCES.md", "Researched " + day, True),
            ("a date under a look-alike directory", "benchmarks/skill-bench/tasks-old/x.txt", day, True),
            ("an upload time in the kit's lockfile", "repo-kit/skeleton/python-uv/uv.lock", 'upload-time = "' + day + 'T02:36:22Z"', False),
            ("a date in another kit file", "repo-kit/skeleton/python-uv/README.md", day, True),
            # A repository may keep apex's documents on its default branch (plasma's own are on apex-docs): a date there records a decision.
            ("a decision date in apex's documents", ".apex/adr/0001-x.md", "Owner, " + day + ": yes.", False),
            ("a private word in apex's documents", ".apex/project.md", "secret-word on " + day, True),
            ("a date under a look-alike .apex folder", ".apex-old/x.md", day, True),
            ("a date in a nested .apex folder", "repo-kit/.apex/x.md", day, True)):
        write(root, rel, line + "\n")
        git_out(root, "add", rel)
        code, out = plasma(root, "lint", "--all")
        want("dated data, %s = exit" % label, code, 1 if hits else 0)
        if hits:
            has("dated data, %s" % label, out, rel + ":1 [private list]")
        git_out(root, "rm", "-qf", "--", rel)
    # An allowed token is one exact string a project's file format requires (plasma/publish.py PRIVATE_ALLOW):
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
        code, out = plasma(root, "lint", "--all")
        want("private allow, %s = exit" % label, code, 1 if hits else 0)
        if hits:
            has("private allow, %s" % label, out, "a.txt:1 [private list]")
    # The allowance is for the private list only: the public list still runs over the line.
    write(root, "a.txt", marker + " " + HOME_DIR + "alice/x\n")
    git_out(root, "add", "a.txt")
    code, out = plasma(root, "lint", "--all")
    want("private allow, the public list still runs = exit", code, 1)
    has("private allow, the public list still runs", out, "a.txt:1 [home path]")
    # A broken list is an error, never a pass.
    root = toy("deny-bad")
    write(root, "a.txt", "clean\n")
    git_out(root, "add", "a.txt")
    for label, body, needle in (("an invalid pattern", "ok\n(unclosed\n", "publish-deny.txt:2"),
                                ("an empty list", "# only a comment\n\n", "no pattern")):
        write(root, "config/publish-deny.txt", body)
        code, out = plasma(root, "lint", "--all")
        want("%s = exit" % label, code, 2)
        has(label, out, needle)


# The engine's .gitignore is a plain ignore file: the credential, generated and cache lines and
# the folder of every plugin (a repository of its own, apex's nested at plugins/apex), and no allowlist that ignores the engine's own
# tracked files. The data history that the allowlist served is gone (the second git directory over this work tree).
# Red with the allowlist put back (`/*` first, the engine's files let in one by one):
#   FAIL tracked files that .gitignore ignores = ['install.sh', 'install.ps1', 'CONTRIBUTING.md', 'docs/agent-guide.md'], want []
# and with `/plugins/` taken out of the plain file:
#   FAIL ignored by .gitignore, plugins/apex = False, want True
# .apex/ is not tracked here (it is a worktree of the branch apex-docs), so its own .gitignore does not cover a checkout where that worktree
# is not set up: the two things that stay on the machine need a line each of this one. Red without them:
#   FAIL ignored by .gitignore, .apex/AGENTS.local.md = False, want True
#   FAIL ignored by .gitignore, .apex/milestones/v2/phases/06-identity/demo/a.png = False, want True
# The file is asked in a repository of its own: a set-up clone hides all of .apex/ in its .git/info/exclude. Red when asked in such a clone:
#   FAIL ignored by .gitignore, .apex/x.md = True, want False
DATA_HISTORY = j("forge", "-data")  # the name of the second history's folder (it kept its old name), never spelled in an engine file


def plain_gitignore_cases():
    root = toy("gitignore")
    shutil.copy2(os.path.join(PLASMA, ".gitignore"), os.path.join(root, ".gitignore"))

    def ignored(rel):
        return g(root, "check-ignore", "--no-index", "-q", rel)[0] == 0
    r = subprocess.run(["git", "-C", PLASMA, "ls-files", "-ci", "--exclude-standard", "-z"], capture_output=True, text=True)
    want("git ls-files -ci --exclude-standard = exit", r.returncode, 0)
    want("tracked files that .gitignore ignores", [f for f in r.stdout.split("\0") if f], [])
    with open(os.path.join(PLASMA, ".gitignore"), encoding="utf-8") as fh:
        lines = [l.strip() for l in fh if l.strip() and not l.startswith("#")]
    want(".gitignore: no allowlist line", [l for l in lines if l == "/*" or l.startswith("!")], [])
    want(".gitignore: no line for the second history", [l for l in lines if DATA_HISTORY in l], [])
    for rel in ("plugins/apex", "plugins/apex/plasma-plugin.json", ".apex/AGENTS.local.md",
                ".apex/milestones/v2/phases/06-identity/demo/a.png", "credentials/token.json", "config/" + "secrets.json",
                ".mcp.json", ".claude/settings.local.json", "tests/__pycache__/x.pyc"):
        want("ignored by .gitignore, %s" % rel, ignored(rel), True)
    for rel in ("README.md", "install.sh", "docs/agent-guide.md", "plasma/cli.py", "hooks/guard_tool_use.py", "repo-kit/kit.py",
                ".apex/x.md", ".apex/adr/0001-one-public-history.md"):
        want("ignored by .gitignore, %s" % rel, ignored(rel), False)


def lint_all_covers_every_tracked_file_cases():
    """`plasma lint --all` reads the tracked files and nothing else: no allowlist file of the engine's (publish/engine.gitignore)
    narrows it. Red with the allowlist branch of engine_files back:
        FAIL engine_files, a toy checkout with publish/engine.gitignore = ['a.txt', 'publish/engine.gitignore'], want [..., 'src/b.txt']"""
    root = toy("every-file")
    write(root, "publish/engine.gitignore", "/src/\n")
    write(root, "a.txt", "fine\n")
    write(root, "src/b.txt", "fine\n")
    git_out(root, "add", "a.txt", "src/b.txt", "publish/engine.gitignore")
    real = plasma_publish.lib.ROOT
    plasma_publish.lib.ROOT = root
    try:
        want("engine_files, a toy checkout with publish/engine.gitignore", sorted(plasma_publish.engine_files()),
             ["a.txt", "publish/engine.gitignore", "src/b.txt"])
    finally:
        plasma_publish.lib.ROOT = real
    code, out = plasma(root, "lint", "--all")
    want("lint --all, a toy checkout with publish/engine.gitignore = exit", code, 0)
    has("lint --all, a toy checkout with publish/engine.gitignore", out, "PASS lint: 3 file(s) checked")


def plasma_commit_gone_cases():
    """`plasma commit` is gone: the parser refuses it, the usage text does not describe it, and no engine file reads the data history.
    Red before the removal: "plasma commit is gone = exit, 0, want 2" (the command ran), "the usage text names plasma commit" and
    "engine files that name the second history = [...'plasma/cli.py:2349'...], want []"."""
    root = toy("nocommit")
    code, out = plasma(root, "commit", "-m", "x", "bin/plasma")
    want("plasma commit is gone = exit", code, 2)
    has("plasma commit is gone", out, "invalid choice")
    code, out = plasma(root, "--help")
    lacks("the usage text", out, "plasma commit", "history that owns")
    code, out = plasma(root, "help")
    lacks("the command line's own usage (plasma help)", out, "plasma commit", "history that owns")
    for name in ("cmd_commit", "DATA_GIT", "ALLOWLIST", "history", "route"):
        want("plasma.publish has no %s" % name, hasattr(plasma_publish, name), False)
    r = subprocess.run(["git", "-C", PLASMA, "grep", "-n", "-e", DATA_HISTORY, "--", "plasma", "bin", "scripts", "githooks", "tests", "hooks",
                        "repo-kit", ".gitignore"], capture_output=True, text=True)
    want("engine files that name the second history = exit", r.returncode, 1)
    want("engine files that name the second history", [":".join(l.split(":", 2)[:2]) for l in r.stdout.splitlines()], [])


def own_files_cases():
    """The new files are engine files: the public list, and the private list where it exists, pass them."""
    for deny in (False, True):
        if deny and not (HAVE_DATA and os.path.exists(DENY)):
            continue
        root = toy("own", deny=deny)
        for rel in ("plasma/publish.py", "tests/test_publish.py"):
            if not os.path.exists(os.path.join(PLASMA, rel)):
                failures.append("%s does not exist" % rel)
                return
            write(root, rel, open(os.path.join(PLASMA, rel), "rb").read())
        git_out(root, "add", "plasma/publish.py", "tests/test_publish.py")
        code, out = plasma(root, "lint", "--staged")
        want("plasma/publish.py and tests/test_publish.py, %s list = exit" % ("both" if deny else "public"), code, 0)
        if code:
            has("own files", out, "PASS")


# --- 4. range and message
class FakeRemote:
    """subprocess for plasma.publish, with a remote that advertises one commit; every other call is the real one."""
    TimeoutExpired, DEVNULL = subprocess.TimeoutExpired, subprocess.DEVNULL

    def __init__(self, sha):
        self.sha = sha

    def run(self, argv, **kw):
        if "ls-remote" in argv:
            return subprocess.CompletedProcess(argv, 0, self.sha + "\trefs/heads/x\n", "")
        return subprocess.run(argv, **kw)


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
    code, out = plasma(root, "lint", "--range", first + ".." + third)
    want("a planted address in a commit that a later one fixes = exit", code, 1)
    has("range", out, second[:7] + ":b.txt:1 [email]", "2 commit(s)")
    code, out = plasma(root, "lint", "--range", second + ".." + third)
    want("the same range starting after it = exit", code, 0)
    has("range after the plant", out, "PASS lint", "1 commit(s)")
    code, out = plasma(root, "lint", "--range", "0" * 40 + ".." + third)
    want("a new branch (all-zero remote) over the whole history = exit", code, 1)
    has("new branch", out, second[:7] + ":b.txt:1 [email]", "3 commit(s)")
    code, out = plasma(root, "lint", "--range", "nosuchrev.." + third)
    want("an unknown revision = exit", code, 2)
    # The commits themselves are read, not what a replace ref of the clone shows for one.
    remote = os.path.join(TMP, "range-remote-%d.git" % _n[0])
    run(["git", "init", "-q", "--bare", remote], TMP)
    git_out(root, "push", "-q", remote, first + ":refs/heads/master")
    for ref, by in ((second, git_out(root, "commit-tree", first + "^{tree}", "-p", first, "-m", "two")),
                    (third, git_out(root, "commit-tree", third + "^{tree}", "-p", first, "-m", "three")),
                    (git_out(root, "rev-parse", second + ":b.txt"), git_out(root, "rev-parse", third + ":b.txt"))):
        git_out(root, "replace", ref, by)
        for spec in (first + ".." + third, "remote:" + remote + ".." + third):
            code, out = plasma(root, "lint", "--range", spec)
            want("a replaced object, %s = exit" % spec[:6], code, 1)
            has("a replaced object", out, second[:7] + ":b.txt:1 [email]", "2 commit(s)")
        git_out(root, "replace", "-d", ref)
    # A commit of the remote that the clone knows only by a replace ref is not one it has.
    git_out(root, "update-ref", "refs/replace/" + "1" * 40, first)
    ask, plasma_publish.subprocess = plasma_publish.subprocess, FakeRemote("1" * 40)
    try:
        want("remote_has, a commit only a replace ref shows", plasma_publish.remote_has(remote, root=root), [])
    finally:
        plasma_publish.subprocess = ask
    git_out(root, "update-ref", "-d", "refs/replace/" + "1" * 40)
    # A message is scanned too.
    write(root, "c.txt", "x\n")
    commit_files(root, "fix for bob@" + j("acme", ".io") + " (note)", "c.txt")
    code, out = plasma(root, "lint", "--range", third + "..HEAD")
    want("a planted address in a message = exit", code, 1)
    has("range message", out, ":(message):1 [email]")
    mf = os.path.join(TMP, "msg")
    for label, text, rc in (("a clean message", "feat: x\n\n# Please enter the commit message\n# /ho" + "me/alice/x\n", 0),
                            ("a message with an address", "feat: x for bob@" + j("acme", ".io") + "\n", 1),
                            ("a message with a no-reply address", "Co-Authored-By: A <" + NOREPLY + ">\n", 0)):
        open(mf, "w").write(text)
        code, out = plasma(root, "lint", "--message", mf)
        want("%s = exit" % label, code, rc)
    code, out = plasma(root, "lint", "--message", os.path.join(TMP, "nofile"))
    want("a missing message file = exit", code, 2)


def merge_range_cases():
    """`lint --range` reads what a merge commit adds itself: a file typed while a conflict is resolved, one that neither side has, and of a
    merge of three the files that differ from every parent. A clean merge adds none, not even a file both sides changed.
    Controls: with no file listed for a merge, "a merge, typed text = exit = 0, want 1" and the same for a merge of three; with the files that
    differ from every parent for a merge of two as well, "a clean merge = exit = 1, want 0"."""
    root = toy("range-merge")
    planted, lines = "path " + HOME_DIR + "alice/x\n", "".join("line %d\n" % n for n in range(20))
    write(root, "both.txt", "top\n" + lines + "end\n")
    write(root, "conflict.txt", "one\n")
    commit_files(root, "base", "both.txt", "conflict.txt")
    git_out(root, "switch", "-q", "-c", "side")
    write(root, "both.txt", "top of side\n" + lines + "end\n")
    write(root, "conflict.txt", "side\n")
    commit_files(root, "side", "both.txt", "conflict.txt")
    side = head(root)
    git_out(root, "switch", "-q", "master")
    write(root, "both.txt", "top\n" + lines + planted)  # what the default branch holds already
    commit_files(root, "main", "both.txt")
    main = head(root)
    git_out(root, "switch", "-q", "side")
    git_out(root, "merge", "-q", "--no-edit", main)
    lint = lambda spec: plasma(root, "lint", "--range", spec)  # noqa: E731
    git_out(root, "update-ref", "refs/remotes/origin/master", main)
    git_out(root, "update-ref", "refs/remotes/origin/side", side)
    code, out = lint("0" * 40 + "..HEAD")
    want("a clean merge = exit", code, 0)
    has("a clean merge", out, "PASS lint: 1 file(s) checked", "1 commit(s)")  # its message
    # the same merge with a conflict in it
    git_out(root, "switch", "-q", "master")
    write(root, "conflict.txt", "main\n")
    commit_files(root, "main again", "conflict.txt")
    main = head(root)
    git_out(root, "update-ref", "refs/remotes/origin/master", main)
    git_out(root, "switch", "-q", "side")
    git_out(root, "reset", "-q", "--hard", side)
    g(root, "merge", "-q", "--no-edit", main)
    write(root, "conflict.txt", "side and main\n" + planted)
    write(root, "typed.txt", planted)
    commit_files(root, "merge", "conflict.txt", "typed.txt")
    want("a merge, typed text: its parents", len(git_out(root, "rev-parse", "HEAD^@").split()), 2)
    code, out = lint("0" * 40 + "..HEAD")
    want("a merge, typed text = exit", code, 1)
    has("a merge, typed text", out, ":conflict.txt:2 [home path]", ":typed.txt:1 [home path]", "FAIL lint: 2 hit(s)", "1 commit(s)")
    # a merge of three: git makes none again, so its files are those that differ from every parent
    tree = git_out(root, "rev-parse", "HEAD^{tree}")
    other = git_out(root, "commit-tree", side + "^{tree}", "-p", side, "-m", "other")
    git_out(root, "update-ref", "refs/remotes/origin/other", other)
    octopus = git_out(root, "commit-tree", tree, "-p", side, "-p", main, "-p", other, "-m", "three")
    code, out = lint("0" * 40 + ".." + octopus)
    want("a merge of three = exit", code, 1)
    has("a merge of three", out, ":conflict.txt:2 [home path]", ":typed.txt:1 [home path]", "1 commit(s)")


# --- 4a. the text of an issue, read before it is published
def issue_cases():
    """A text that could not really be checked is exit 2, never a pass. Red with the mode built on `--message` as it is: "issue, a home
    path in a heading = exit = 0, want 1", "issue, a clean text with a date = exit = 1, want 0", and "= exit = 0, want 2" for no private
    list, an empty, a blank and a UTF-16 file. Red before the command line had the option: "issue, a clean text with a date = exit = 2,
    want 0", argparse's "one of the arguments --staged --all --range --message is required"."""
    day = j("2026-03", "-09")
    listed = toy("issue")
    write(listed, "config/publish-deny.txt", "20\\d\\d-\\d\\d-\\d\\d\nsecret-word\n")
    unlisted = toy("issue-no-list")
    text = os.path.join(TMP, "issue.md")
    clean = "A title\n\n# Context\nSeen on " + day + ".\n"
    for label, root, data, rc, needle in (
            ("a home path in a heading", listed, "A title\n\n# In " + HOME_DIR + "alice/x\n", 1, ":3 [home path]"),
            ("a private word in a heading", listed, "A title\n\n## The secret-word\n", 1, ":3 [private list]"),
            ("a private word beside a date", listed, "A title\n\nsecret-word on " + day + "\n", 1, ":3 [private list]"),
            ("a clean text with a date", listed, clean, 0, "PASS lint: 1 file(s) checked"),
            ("no private list", unlisted, clean, 2, "NOT RUN, NOT ARMED"),
            ("an empty file", listed, "", 2, "empty"),
            ("a blank file", listed, " \n\t\n", 2, "empty"),
            ("a UTF-16 file", listed, clean.encode("utf-16"), 2, "not UTF-8"),
            ("a UTF-16 file without a byte order mark", listed, clean.encode("utf-16-le"), 2, "not UTF-8")):
        with open(text, "wb") as f:
            f.write(data if isinstance(data, bytes) else data.encode())
        code, out = plasma(root, "lint", "--issue", text)
        want("issue, %s = exit" % label, code, rc)
        has("issue, %s" % label, out, needle)
        if rc == 2:
            want("issue, %s, lines printed" % label, len(out.splitlines()), 1)
    # A token pasted with a log: the finding names its kind and its line, never the value, not even as the user part of an address.
    # Each value is joined here, so no secret scanner stops on this file. Red before the rule: "issue, GitHub token = exit = 0, want 1",
    # and the same for every kind; the token in a URL was "(issue):3 [email]" followed by the token itself.
    body = "Zq7" * 14
    for kind, before, token, after in (
            ("GitHub token", "", j("gh", "p_", body), ""),
            ("GitHub token", "", j("github", "_pat_", body), ""),
            ("GitHub token", "git clone https://", j("gh", "s_", body), "@github.com/o/r"),
            # After an escaped line end of a JSON log. Red before: "issue, GitHub token: output lacks 'FAIL (issue):3 [GitHub token]', got
            # 'FAIL (issue):3 [email] nghs_..." with the token in it.
            ("GitHub token", '{"log": "cloning\\n', j("gh", "s_", body), '@github.com/o/r"}'),
            ("Anthropic key", "key=", j("sk-", "ant-api03-", body), ""),
            ("OpenAI key", "key: ", j("sk-", "proj-", body), "."),
            ("OpenAI key", "", j("s", "k-", body), ""),
            ("AWS access key", '"', j("AK", "IA", body.upper()[:16]), '"'),
            ("Slack token", "", j("xo", "xb-1234567890-", body), "")):
        with open(text, "w") as f:
            f.write("A title\n\n" + before + token + after + "\n")
        code, out = plasma(listed, "lint", "--issue", text)
        want("issue, %s = exit" % kind, code, 1)
        has("issue, %s" % kind, out, "FAIL (issue):3 [%s]" % kind, "FAIL lint: 1 hit(s)")
        want("issue, %s, the value is printed" % kind, body[:6].lower() in out.lower(), False)
    with open(text, "w") as f:
        f.write("A title\n\nThe prefixes are " + ", ".join((j("gh", "p_"), j("sk-", "ant-"), j("AK", "IA"), j("xo", "xb-"))) + ".\n")
    want("issue, the bare prefixes = exit", plasma(listed, "lint", "--issue", text)[0], 0)
    code, out = plasma(listed, "lint", "--issue", os.path.join(TMP, "no-issue.md"))
    want("issue, a missing file = exit", code, 2)


# --- 4b. --root: the guard scans another repository, with plasma's two lists
# Red against master, before `--root` existed (every case below): "plasma: error: unrecognized arguments: --root"
# (argparse, exit 2), so the planted home path was never reported and "clean repository = exit" read 2, not 0.
# Controls seen to fail on a mutant of the fix: with the allowlist applied to the other repository, "--root --all, the
# engine's allowlist not applied = exit = 0, want 1"; with the missing-directory check removed, "--root, a missing
# directory with --message = exit = 1, want 2".
def root_cases():
    word = j("zq", "xv-private")
    fg = toy("root-plasma")
    write(fg, "config/publish-deny.txt", word + "\n")
    other = os.path.join(TMP, "root-other-%d" % _n[0])
    os.makedirs(other)
    git_out(other, "init", "-q")
    # The other repository's own lists are not plasma's: its deny file and its (former) allowlist file do nothing.
    write(other, "config/publish-deny.txt", "own-secret\n")
    write(other, "publish/engine.gitignore", "/src/\n")
    write(other, "src/a.txt", "fine\n" + "path " + HOME_DIR + "alice/x\n")
    write(other, "src/b.txt", "the " + word.upper() + " word\n")
    write(other, "src/c.txt", "own-secret in the other repo's file\n")
    write(other, "untracked.txt", "path " + HOME_DIR + "bob/x\n")
    git_out(other, "add", "src/a.txt", "src/b.txt", "src/c.txt", "config/publish-deny.txt", "publish/engine.gitignore")
    code, out = plasma(fg, "lint", "--root", other, "--staged")
    want("--root --staged, a planted home path = exit", code, 1)
    has("--root --staged", out, "FAIL src/a.txt:2 [home path]", "FAIL src/b.txt:1 [private list]", "5 file(s) checked",
        "private list, 1 pattern(s)")
    lacks("--root --staged", out, "src/c.txt", "untracked.txt")
    code, out = plasma(fg, "lint", "--root", other, "--all")
    want("--root --all, the engine's allowlist not applied = exit", code, 1)
    has("--root --all", out, "src/a.txt:2 [home path]", "src/b.txt:1 [private list]", "5 file(s) checked")
    lacks("--root --all", out, "src/c.txt", "untracked.txt")
    # --range and --message: the commits of the other repository, the message file anywhere.
    git_out(other, "rm", "-q", "--cached", "src/c.txt")
    commit_files(other, "feat: a for bob@" + j("acme", ".io"), "src/a.txt", "src/b.txt")
    code, out = plasma(fg, "lint", "--root", other, "--range", "0" * 40 + ".." + head(other))
    want("--root --range = exit", code, 1)
    has("--root --range", out, ":src/a.txt:2 [home path]", ":(message):1 [email]", "1 commit(s)")
    mf = os.path.join(TMP, "root-msg")
    for label, text, rc in (("a clean message", "feat: x\n", 0), ("a message with the private word", "feat: " + word + "\n", 1),
                            ("a message with an address", "feat: bob@" + j("acme", ".io") + "\n", 1)):
        open(mf, "w").write(text)
        code, out = plasma(fg, "lint", "--root", other, "--message", mf)
        want("--root --message, %s = exit" % label, code, rc)
    # Controls: a clean repository passes and says how many files it looked at; an empty one is "0 file(s) checked", exit 1.
    clean = os.path.join(TMP, "root-clean-%d" % _n[0])
    os.makedirs(clean)
    git_out(clean, "init", "-q")
    write(clean, "a.txt", "clean\n")
    write(clean, "src/b.txt", "clean\n")
    git_out(clean, "add", "a.txt", "src/b.txt")
    for flag in ("--staged", "--all"):
        code, out = plasma(fg, "lint", "--root", clean, flag)
        want("--root, a clean repository %s = exit" % flag, code, 0)
        has("--root, a clean repository %s" % flag, out, "PASS lint: 2 file(s) checked", "private list, 1 pattern(s)")
    empty = os.path.join(TMP, "root-empty-%d" % _n[0])
    os.makedirs(empty)
    git_out(empty, "init", "-q")
    code, out = plasma(fg, "lint", "--root", empty, "--all")
    want("--root, an empty repository --all = exit", code, 1)
    has("--root, an empty repository --all", out, "FAIL lint: 0 file(s) checked")
    # A tracked file that becomes a link is read as what it holds, its target. Control, a change of type left out: "--root --staged, a file that
    # becomes a link = exit = 0, want 1".
    commit_files(clean, "one", "a.txt", "src/b.txt")
    write(clean, "target", HOME_DIR + "alice/x")
    git_out(clean, "update-index", "--cacheinfo", "120000," + git_out(clean, "hash-object", "-w", "target") + ",a.txt")
    code, out = plasma(fg, "lint", "--root", clean, "--staged")
    want("--root --staged, a file that becomes a link = exit", code, 1)
    has("--root --staged, a file that becomes a link", out, "a.txt:1 [home path]")
    git_out(clean, "commit", "-q", "-m", "two")
    code, out = plasma(fg, "lint", "--root", clean, "--range", "HEAD^..HEAD")
    want("--root --range, a file that becomes a link = exit", code, 1)
    has("--root --range, a file that becomes a link", out, "a.txt:1 [home path]")
    # Not a repository, or no such directory: the check could not run.
    notrepo = os.path.join(TMP, "root-notrepo")
    os.makedirs(notrepo)
    for label, d in (("a directory that is no repository", notrepo), ("a missing directory", os.path.join(TMP, "root-missing"))):
        code, out = plasma(fg, "lint", "--root", d, "--all")
        want("--root, %s = exit" % label, code, 2)
        has("--root, %s" % label, out, "plasma lint:")
        lacks("--root, %s" % label, out, "Traceback")
    code, out = plasma(fg, "lint", "--root", os.path.join(TMP, "root-missing"), "--message", mf)
    want("--root, a missing directory with --message = exit", code, 2)
    has("--root, a missing directory with --message", out, "plasma lint: --root")


def root_env_cases():
    """`lint --root DIR` reads DIR whatever repository the environment names, and its staged files from the index git hands a hook: `git commit
    PATH` commits from a temporary one. Without --root the variables of a hook hold.
    Controls: with the whole environment kept, "--root --range with another GIT_DIR = exit = 2, want 1"; with GIT_INDEX_FILE dropped too,
    "a commit of one path, the other staged = (exit, moved) = (1, False), want (0, True)"."""
    root, other = toy("root-env"), toy("root-env-other")
    write(root, "a.txt", "path " + HOME_DIR + "alice/x\n")
    commit_files(root, "one", "a.txt")
    write(other, "b.txt", "clean\n")
    commit_files(other, "two", "b.txt")
    env = dict(ENV, GIT_DIR=os.path.join(other, ".git"), GIT_WORK_TREE=other)
    script = [sys.executable, os.path.join(root, "bin", "plasma"), "lint"]
    for mode in (("--range", "0" * 40 + ".." + head(root)), ("--all",)):
        code, out = run(script + ["--root", root] + list(mode), other, env)
        want("--root %s with another GIT_DIR = exit" % mode[0], code, 1)
        has("--root %s with another GIT_DIR" % mode[0], out, "a.txt:1 [home path]")
    code, out = run(script + ["--range", "0" * 40 + ".." + head(other)], other, env)
    want("--range without --root, the repository of GIT_DIR = exit", code, 0)
    has("--range without --root, the repository of GIT_DIR", out, "PASS lint", "1 commit(s)")
    # the hook: what is staged and not committed is not read, and what is committed is
    git_out(root, "config", "core.hooksPath", "githooks")
    write(root, "staged.txt", "path " + HOME_DIR + "bob/x\n")
    write(root, "named.txt", "clean\n")
    git_out(root, "add", "staged.txt", "named.txt")
    for label, name, moves in (("a commit of one path, the other staged", "named.txt", True), ("a commit of the other path", "staged.txt", False)):
        before = head(root)
        code, out = g(root, "commit", "-q", "-m", "x", name)
        want(label + " = (exit, moved)", (code, head(root) != before), (0 if moves else 1, moves))
        has(label, out, "PASS lint: 1 file(s) checked" if moves else "staged.txt:1 [home path]")


# --- 6. the hooks, only in toy repositories
def hook_cases():
    real = os.path.join(PLASMA, "githooks")
    for name in ("pre-commit", "commit-msg", "pre-push"):
        p = os.path.join(real, name)
        want("githooks/%s is an executable file" % name, os.path.isfile(p) and os.access(p, os.X_OK), True)
    root = toy("hooks")
    write(root, ".gitignore", "/config/\n__pycache__/\n")
    write(root, "config/projects/a.claude.json", "{}\n")
    git_out(root, "add", "-A")
    code, out = g(root, "commit", "-q", "-m", "seed")
    want("hooks: seed = exit", code, 0)
    git_out(root, "config", "core.hooksPath", "githooks")
    if os.path.isdir(os.path.join(root, "githooks")):
        # A Windows copy cannot carry the executable bit (git records 100644 for every file added there), so what is asserted
        # there is what this checkout's repository records, which a POSIX clone of it gets as executable files.
        modes = git_out(PLASMA if plasma_sysutil.WINDOWS else root, "ls-files", "-s", "githooks")
        want("hooks: modes in the index", sorted(l.split()[0] for l in modes.splitlines()), ["100755"] * len(os.listdir(os.path.join(root, "githooks"))))
    # pre-commit: a clean engine commit passes through the hook ...
    write(root, "plasma/extra.py", "X = 1\n")
    git_out(root, "add", "plasma/extra.py")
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
        write(root, "plasma/extra.py", "# " + text)
        git_out(root, "add", "plasma/extra.py")
        before = head(root)
        code, out = g(root, "commit", "-q", "-m", "x")
        want("pre-commit, %s = (exit, moved)" % label, (code, head(root) != before), (rc, rc == 0))
        if rc:
            has("pre-commit, %s" % label, out, "plasma/extra.py:1 [email]", "FAIL lint")
        else:
            has("pre-commit, %s" % label, out, "PASS lint")
    # commit-msg: the same patterns over the message.
    write(root, "plasma/extra.py", "X = 3\n")
    git_out(root, "add", "plasma/extra.py")
    before = head(root)
    code, out = g(root, "commit", "-q", "-m", "fix for bob@" + j("acme", ".io"))
    want("commit-msg, a planted address = (exit, moved)", (code, head(root) != before), (1, False))
    has("commit-msg, a planted address", out, "(message):1 [email]")
    code, out = g(root, "commit", "-q", "-m", "fix for " + NOREPLY)
    want("commit-msg, the no-reply form = (exit, moved)", (code, head(root) != before), (0, True))
    # The standard trailer must not be refused as an address.
    write(root, "plasma/extra.py", "X = 4\n")
    git_out(root, "add", "plasma/extra.py")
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
    write(root, "plasma/leak.py", "# " + HOME_DIR + "alice/dev\n")
    git_out(root, "add", "plasma/leak.py")
    code, out = g(root, "commit", "-q", "--no-verify", "-m", "leak")
    want("pre-push, setup: --no-verify commit = exit", code, 0)
    leaked = head(root)
    code, out = g(root, "push", "-q", "origin", "master")
    want("pre-push, a planted home path = exit", code, 1)
    has("pre-push, a planted home path", out, leaked[:7] + ":plasma/leak.py:1 [home path]")
    want("pre-push, the remote did not move", run(["git", "--git-dir", remote, "rev-parse", "master"], TMP)[1].strip(), pushed)
    # A later commit that deletes the file does not unpublish it: the range still holds it.
    os.remove(os.path.join(root, "plasma", "leak.py"))
    git_out(root, "add", "-A", "--", "plasma/leak.py")
    g(root, "commit", "-q", "-m", "remove it")
    code, out = g(root, "push", "-q", "origin", "master")
    want("pre-push, the leak removed by a later commit = exit", code, 1)
    # A branch with no remote counterpart: the whole branch is the range.
    code, out = g(root, "push", "-q", "origin", "master:fresh")
    want("pre-push, a new remote branch = exit", code, 1)
    has("pre-push, a new remote branch", out, "plasma/leak.py:1 [home path]")
    # Deleting a remote branch is not scanned.
    run(["git", "--git-dir", remote, "branch", "gone", pushed], TMP)
    code, out = g(root, "push", "-q", "origin", ":gone")
    want("pre-push, a branch deletion = exit", code, 0)
    # A hook that cannot find bin/plasma says so, in its own words, and refuses.
    os.rename(os.path.join(root, "bin", "plasma"), os.path.join(root, "bin", "plasma.off"))
    write(root, "plasma/extra.py", "X = 4\n")
    git_out(root, "add", "plasma/extra.py")
    before = head(root)
    code, out = g(root, "commit", "-q", "-m", "no plasma")
    want("pre-commit, bin/plasma missing = (exit, moved)", (code, head(root) != before), (1, False))
    has("pre-commit, bin/plasma missing", out, "pre-commit: refused", "bin/plasma")


def posix_scan_cases():
    """pre-commit runs the scan beside the hook over the tree being committed, with that tree's own baseline, when a .py or another file
    the scan reads is staged there and the tree holds a scan. The hook lives in the main checkout and the commits are made in a linked
    worktree, as on a real machine."""
    scan = "scripts/dev/posix_calls.py"
    main = toy("posix-main")
    write(main, scan, open(os.path.join(PLASMA, scan), "rb").read())
    git_out(main, "add", "-A")
    run([sys.executable, scan, "--all", "--write-baseline"], main)
    git_out(main, "add", "-A")
    git_out(main, "commit", "-q", "-m", "base")
    hooks = os.path.join(main, "githooks")
    git_out(main, "config", "core.hooksPath", hooks)
    tree = os.path.join(TMP, "posix-tree-%d" % _n[0])
    git_out(main, "worktree", "add", "-q", "-b", "wt", tree)
    other = os.path.join(TMP, "posix-other-%d" % _n[0])
    git_out(TMP, "init", "-q", other)
    git_out(other, "config", "core.hooksPath", hooks)

    def commit(label, root, rel, text, code, *needles):
        """Stages `rel` (deleted when `text` is None), commits through the hook and checks the exit code, HEAD and the output."""
        if text is None:
            os.remove(os.path.join(root, rel))
        else:
            write(root, rel, text)
        git_out(root, "add", "-A", "--", rel)
        before = head(root)
        got, out = g(root, "commit", "-q", "-m", "x")
        want("posix scan, %s = (exit, moved)" % label, (got, head(root) != before), (code, code == 0))
        has("posix scan, " + label, out, *needles)
        return out

    raw = "import fcntl\n"
    write(main, "plasma/only_main.py", raw)
    git_out(main, "add", "plasma/only_main.py")
    out = commit("a raw call only in the hook's checkout", tree, "plasma/ok.py", "X = 1\n", 0, "posix_calls:")
    lacks("posix scan, a raw call only in the hook's checkout", out, "only_main.py")
    # Red before the hook ran the scan: "posix scan, a raw call in the tree being committed = (exit, moved) = (0, True), want (1, False)".
    out = commit("a raw call in the tree being committed", tree, "plasma/raw.py", raw, 1, "plasma/raw.py:1: fcntl", "pre-commit: refused", "unstaged changes count")
    lacks("posix scan, a raw call in the tree being committed", out, "only_main.py")
    git_out(tree, "commit", "-q", "--no-verify", "-m", "raw")
    out = commit("only a .md staged", tree, "notes.md", "text\n", 0, "PASS lint")
    lacks("posix scan, only a .md staged", out, "posix_calls:")
    run([sys.executable, scan, "--all", "--write-baseline"], tree)
    git_out(tree, "add", "scripts/dev/posix_baseline.txt")
    commit("a raw call the tree's own baseline lists", tree, "plasma/ok.py", "X = 2\n", 0, "posix_calls:")
    commit("a .py deleted and its baseline line kept", tree, "plasma/raw.py", None, 1, "plasma/raw.py fcntl", "lower the line")
    git_out(tree, "commit", "-q", "--no-verify", "-m", "raw gone")
    baseline = "scripts/dev/posix_baseline.txt"
    with open(os.path.join(tree, baseline), encoding="utf-8") as f:
        kept = f.read()
    # Red while only a staged .py started the scan: "posix scan, the baseline alone, a line too high = (exit, moved) = (0, True), want (1, False)".
    commit("the baseline alone, a line too high", tree, baseline, kept + "# note\n", 1, "plasma/raw.py fcntl", "lower the line")
    commit("the baseline alone, the line lowered", tree, baseline, kept.replace("plasma/raw.py fcntl 1\n", ""), 0, "posix_calls:")
    # Red while the hook ran the tree's own script: "posix scan, the tree's own scan ran = True, want False".
    commit("the tree's own scan changed", tree, scan, "open('posix-marker', 'w').close()\n", 0, "posix_calls:")
    want("posix scan, the tree's own scan ran", os.path.exists(os.path.join(tree, "posix-marker")), False)
    os.remove(os.path.join(main, scan))
    commit("no scan beside the hook", tree, "plasma/ok.py", "X = 3\n", 1, "pre-commit: refused", "posix_calls.py is missing")
    out = commit("a repository that is not the engine", other, "raw.py", raw, 0, "PASS lint")
    lacks("posix scan, a repository that is not the engine", out, "posix_calls")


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
        git_out(main, "add", "bin", "plasma", "githooks")
        git_out(main, "commit", "-q", "-m", "base")
        tree = os.path.join(TMP, "linked-%d" % _n[0])
        git_out(main, "worktree", "add", "-q", "-b", "wt", tree)
        if os.path.exists(os.path.join(tree, "config", "publish-deny.txt")):
            failures.append("worktree case: the linked worktree holds the deny file itself, the case proves nothing")
        write(tree, "a.txt", "has a %s inside\n" % word)
        git_out(tree, "add", "a.txt")
        code, out = plasma(tree, "lint", "--staged")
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
        return plasma(tree, "lint", "--message", os.path.join(tree, "msg.txt"))

    def commit_base(main):
        git_out(main, "add", "bin", "plasma", "githooks")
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
    # and "output lacks '(public list)', got 'plasma lint: ... linked worktree whose main checkout cannot be found'".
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
    code, out = run([sys.executable, os.path.join(plain, "bin", "plasma"), "lint", "--message", os.path.join(plain, "msg.txt")],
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
        code, out = plasma(main, "lint", "--message", os.path.join(main, "msg.txt"))
        want("deny file %s = exit" % label, code, 2)
        has("deny file %s" % label, out, "plasma lint:", *needles)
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
    git_out(root, "add", "bin", "plasma", "githooks")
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
    has("a tip git cannot list", out, "plasma lint: git rev-list", "pre-push: refused")
    lacks("a tip git cannot list", out, "PASS", "no new commit")


def docs_push_cases():
    """The docs branch's push check (14.5/T5, DTC-383 U5). `core.hooksPath` was the relative `githooks`, which git reads from the folder
    a hook runs in: a linked worktree whose branch has no githooks/ (the .apex/ worktree of apex-docs) ran no hook, and a planted name
    went through. The path is now absolute, the hook finds bin/plasma from its own folder (a worktree has none), and the ref
    apex-docs lints in docs mode: a bare date is not flagged there and nowhere else; every other pattern still is.
    Red before, with the absolute path but the old hook: "docs push: a clean commit = exit = 1, want 0" and the output
    "pre-push: refused: <worktree>/bin/plasma is missing or neither python3 nor python runs"; with that fixed but no docs mode:
    "docs push: a bare date in a file and a message = exit = 1, want 0" with "[private list]"; with the relative path: "docs push: a
    planted name = exit = 0, want 1" (the hook never ran). Controls held before and after: the planted name, home path and address,
    and a bare date in an engine branch or pushed to another ref, are refused."""
    word = j("zq", "xv-docs")
    date = j("2026-", "12-", "19")
    root = toy("docs-push")
    write(root, "config/publish-deny.txt", word + "\n" + j("\\b\\d{4}-\\d{2}", "-\\d{2}\\b") + "\n")
    path, ENV["PATH"] = ENV["PATH"], fake_scanners("docs-push-scanners") + os.pathsep + ENV["PATH"]
    try:
        _docs_push(root, word, date)
    finally:
        ENV["PATH"] = path


def _docs_push(root, word, date):
    remote = os.path.join(TMP, "docs-push-remote-%d.git" % _n[0])
    run(["git", "init", "-q", "--bare", remote], TMP)
    git_out(root, "add", "bin", "plasma", "githooks")
    git_out(root, "commit", "-q", "-m", "base")
    git_out(root, "remote", "add", "origin", remote)
    git_out(root, "push", "-q", "origin", "master")
    git_out(root, "config", "core.hooksPath", os.path.join(root, "githooks"))
    wt = os.path.join(TMP, "docs-push-wt-%d" % _n[0])
    git_out(root, "worktree", "add", "-q", "-b", "apex-docs", wt, "master")
    git_out(wt, "rm", "-rq", "bin", "plasma", "githooks")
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
    code, out = g(wt, "push", "origin", "apex-docs")
    want("docs push: a clean commit = exit", code, 0)
    has("docs push: a clean commit (the hook ran from the worktree)", out, "PASS lint")
    add(wt, "notes/c.md", "decided on %s\n" % date, "docs: decided on %s" % date)
    code, out = g(wt, "push", "origin", "apex-docs")
    want("docs push: a bare date in a file and a message = exit", code, 0)
    has("docs push: a bare date", out, "PASS lint")
    want("docs push: the date arrived", tip("apex-docs"), head(wt))
    pushed = tip("apex-docs")
    for label, text, rule in (("a planted name", "about " + word + "\n", "[private list]"),
                              ("a home path", "# " + HOME_DIR + "alice/dev\n", "[home path]"),
                              ("an address", "mail bob@" + j("acme", ".io") + "\n", "[email]")):
        add(wt, "notes/d.md", text, "docs: more")
        code, out = g(wt, "push", "origin", "apex-docs")
        want("docs push: %s = exit" % label, code, 1)
        has("docs push: %s" % label, out, "notes/d.md:1 " + rule, "pre-push: refused")
        want("docs push: %s: the remote did not move" % label, tip("apex-docs"), pushed)
        git_out(wt, "reset", "-q", "--hard", pushed)
    # the date is exempt for the ref apex-docs only
    add(wt, "notes/e.md", "decided on %s\n" % date, "docs: again")
    code, out = g(wt, "push", "origin", "apex-docs:other")
    want("docs push: a bare date pushed to another ref = exit", code, 1)
    has("docs push: a bare date pushed to another ref", out, "notes/e.md:1 [private list]")
    git_out(wt, "reset", "-q", "--hard", pushed)
    git_out(root, "checkout", "-q", "-b", "feat")
    add(root, "plasma/dated.py", "# decided on %s\n" % date, "feat: dated")
    code, out = g(root, "push", "origin", "feat")
    want("docs push: a bare date in an engine commit = exit", code, 1)
    has("docs push: a bare date in an engine commit", out, "plasma/dated.py:1 [private list]")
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


# A gitleaks for what the hook decides: it takes the words and flags of the real 8.30.1's `git` and `stdin` and refuses any other. As the
# real one does, `git` skips some files by name, knows a rule tied to a file type (a Kubernetes secret in .yaml) and prints an error of its
# git but exits 0; `stdin` takes a tar mark at byte 257 or a disk image's at 32769 for a binary file, reads nothing and says so. The real `stdin` reads in pieces of 100 kB that
# end at a blank line, and may cut a token where there is none: this one sees a token only when a blank line follows its own. LOG keeps each
# call; MODE (a file) makes it fail to run, its git fail, or its `stdin` read nothing.
FAKE_GITLEAKS = r"""#!/bin/sh
here=$(dirname "$0")
echo "$*" >> "$here/LOG"
[ "$(cat "$here/MODE")" != missing ] || exit 127
[ "$1" != version ] || { echo 8.30.1; exit 0; }
word=$1
[ "$word" = git ] || [ "$word" = stdin ] || { echo "unknown command $word"; exit 126; }
shift
report=/dev/null
while [ $# -gt 0 ]; do
    case $word$1 in
        *--redact|*--verbose|*--no-banner|*--no-color|*--ignore-gitleaks-allow) ;;
        *--config) config=$2; shift ;;
        *--gitleaks-ignore-path) [ -d "$2" ] || exit 126; shift ;;
        *--report-format) [ "$2" = json ] || exit 126; shift ;;
        *--report-path) report=$2; shift ;;
        git--log-opts=*) opts=${1#--log-opts=} ;;
        git[!-]*) dir=$1 ;;
        *) echo "unknown argument $1"; exit 126 ;;
    esac
    shift
done
[ -f "$config" ] || { echo "no config $config"; exit 1; }
hits=
if [ "$word" = git ]; then
    [ "$(cat "$here/MODE")" != giterror ] || { echo "ERR [git] fatal: bad object"; echo "no leaks found"; exit 0; }
    case $opts in *" ") echo "ERR [git] fatal: ambiguous argument ''"; exit 0 ;; esac
    git -C "$dir" log -p -U0 $opts > "$here/patch" || { echo "ERR [git] fatal"; exit 0; }
    hits=$(awk '/^diff --git /{file=$NF} file ~ /(\.pdf|package-lock\.json|\.gitleaks\.toml)$/{next}
        /^\+.*glpat-[0-9A-Za-z]/ || (file ~ /\.yaml$/ && /^\+kind: Secret/){print NR + 1}' "$here/patch")
else
    cat > "$here/input"
    size=$(wc -c < "$here/input" | tr -d ' ')
    for mark in 257:ustar 32769:CD001; do
        [ "$(dd if="$here/input" bs=1 skip="${mark%:*}" count=5 2>/dev/null | tr -d '\0')" != "${mark#*:}" ] || size=0
    done
    [ "$(cat "$here/MODE")" != nothing ] || size=0
    echo "INF scanned ~$size bytes"
    [ "$size" = 0 ] ||
        hits=$(grep -n -A1 "glpat""-[0-9A-Za-z]\{20\}" "$here/input" | sed -n 's/^\([0-9]*\)-$/\1/p')
fi
! grep -q allowlists "$config" || hits=
for n in $hits; do echo "  \"StartLine\": $((n - 1)),"; done > "$report"
[ -z "$hits" ] || { echo "leaks found: $(echo "$hits" | wc -l | tr -d ' ')"; exit 1; }
echo "no leaks found"
"""


def real_gitleaks():
    """The gitleaks of this machine, on PATH or already installed by mise (nothing is downloaded), or None."""
    found = shutil.which("gitleaks")
    if not found and shutil.which("mise"):
        r = subprocess.run(["mise", "where", "gitleaks@8.30.1"], capture_output=True, text=True, cwd=TMP)
        found = shutil.which("gitleaks", path=r.stdout.strip()) if r.returncode == 0 else None
    return found


def fake_scanners(name):
    """A folder for the front of PATH with the stand-in gitleaks and a mise that starts nothing: the real mise would download in a toy HOME."""
    tools = os.path.join(TMP, name)
    write(tools, "gitleaks", FAKE_GITLEAKS, 0o755)
    write(tools, "mise", "#!/bin/sh\nexit 1\n", 0o755)
    write(tools, "MODE", "run")
    write(tools, "LOG", "")
    return tools


def docs_secrets_cases():
    """A push to the docs branch, which has no pull request and so no CI, scans the commits the destination lacks with gitleaks.
    Red before the scan was in the hook, with the stand-in and with the real gitleaks: "docs secrets, real: a token in a first push = exit =
    0, want 1"; the pushes after it then failed on the history that one had left on the remote.
    Red while the hook ran `gitleaks git`, with the real one: "docs secrets, real: a token in shot.pdf = exit = 0, want 1", and the same for
    package-lock.json, .gitleaks.toml, a file name, a commit message, a root commit with log.showRoot off, colors always on and an octopus
    merge. Red while it ran `gitleaks stdin` alone, the same line for: a secret only a file type tells, a replaced commit, a tar mark in a
    message. Red while only the exit code of `gitleaks stdin` was read: a disk image's mark in a message, a text pass that reads nothing, a
    grep that cannot count, a grep that cannot look for [git]."""
    # A GitLab token: gitleaks knows it and `plasma lint`, which the same hook runs, does not. Red with a GitHub one, which the lint refuses
    # whatever .gitleaks.toml says: "docs secrets, stand-in: a token the engine's .gitleaks.toml allows = exit = 1, want 0".
    token = j("gl", "pat-", "x7Kq2mVb9RtLw4ZsYc6N")
    tools = fake_scanners("scanners")
    kinds = [("stand-in", tools)]
    real = real_gitleaks()
    if real:
        wrapped = os.path.join(TMP, "scanners-real")
        write(wrapped, "gitleaks", '#!/bin/sh\nexec "%s" "$@"\n' % real.replace("\\", "/"), 0o755)
        write(wrapped, "mise", "#!/bin/sh\nexit 1\n", 0o755)
        kinds.append(("real", wrapped))
    else:
        notrun.append("docs secrets with the real gitleaks: none on PATH or installed by mise, only the stand-in was used")
    path = ENV["PATH"]
    try:
        for kind, folder in kinds:
            ENV["PATH"] = folder + os.pathsep + path
            _docs_secrets(kind, tools, token)
    finally:
        ENV["PATH"] = path


def ci_local_cases(name, root, wt, good, token, commit):
    """githooks/ci-local reads the commits after its base as the push to the docs branch does. Its other steps start nothing here."""
    script = os.path.join(root, "githooks", "ci-local").replace("\\", "/")

    def scan(what, code_wanted, *needles):
        code, out = run(["sh", "-c", 'python3() { :; }; mise() { case "$*" in *gitleaks*) shift 4; gitleaks "$@" ;; esac; }; . "$0"', script, good], wt)
        want(name("ci-local, " + what + " = exit"), code, code_wanted)
        has(name("ci-local, " + what), out, *needles)
        lacks(name("ci-local, " + what), out, token)
        git_out(wt, "reset", "-q", "--hard", good)

    def message(text):
        git_out(wt, "-c", "core.hooksPath=" + os.devnull, "commit", "-q", "--allow-empty", "-m", "docs: x", "-m", text)

    commit(wt, "notes/c.md", "clean\n")
    message("clean")
    scan("clean commits (control)", 0, "commits in range: 2", "no leaks found", "ci-local: all checks passed")
    message("key " + token)
    scan("a token in a commit message", 1, "leaks found: 1", "in commit ", "ci-local: FAILED")
    commit(wt, "package-lock.json", "# key %s\n" % token)
    scan("a token in package-lock.json", 1, "leaks found: 1", "in commit ")
    git_out(root, "config", "color.diff", "always")
    commit(wt, "notes/c.md", "key %s\n" % token)
    scan("a token, colors always on", 1, "leaks found: 1")
    git_out(root, "config", "--unset", "color.diff")
    commit(wt, "notes/c.md", "key %s\n" % token)
    shown = head(wt)
    git_out(wt, "replace", shown, git_out(wt, "commit-tree", good + "^{tree}", "-p", good, "-m", "docs: x"))
    scan("a replaced commit", 1, "leaks found: 1", "in commit " + shown)
    git_out(wt, "replace", "-d", shown)
    sides = [git_out(wt, "commit-tree", good + "^{tree}", "-p", good, "-m", "docs: " + side) for side in ("one", "two")]
    octopus = git_out(wt, "commit-tree", good + "^{tree}", "-p", good, "-p", sides[0], "-p", sides[1], "-m", "docs: three")
    git_out(wt, "reset", "-q", "--hard", octopus)
    scan("a merge of three", 1, "ci-local: refused: commit %s merges more than two" % octopus)


def _docs_secrets(kind, tools, token):
    root = toy("docs-secrets")
    remote = os.path.join(TMP, "docs-secrets-%d.git" % _n[0])
    run(["git", "init", "-q", "--bare", remote], TMP)
    git_out(root, "add", "bin", "plasma", "githooks")
    git_out(root, "commit", "-q", "-m", "base")
    git_out(root, "remote", "add", "origin", remote)
    git_out(root, "config", "core.hooksPath", os.path.join(root, "githooks"))
    # as `apex docs branch` makes it: a branch with no commit of the default one, in a worktree at .apex/
    first = git_out(root, "commit-tree", git_out(root, "mktree"), "-m", "docs: start")
    git_out(root, "branch", "apex-docs", first)
    wt = os.path.join(root, ".apex")
    git_out(root, "worktree", "add", "-q", wt, "apex-docs")

    def name(what):
        return "docs secrets, %s: %s" % (kind, what)

    def commit(where, rel, text):
        write(where, rel, text)
        git_out(where, "add", rel)
        git_out(where, "-c", "core.hooksPath=" + os.devnull, "commit", "-q", "-m", "docs: x")

    def tip():
        return run(["git", "--git-dir", remote, "rev-parse", "--verify", "-q", "apex-docs"], TMP)[1].strip()

    def push(what, code_wanted, *needles):
        before = tip()
        code, out = g(wt, "push", "origin", "apex-docs")
        want(name(what) + " = exit", code, code_wanted)
        has(name(what), out, *needles)
        lacks(name(what), out, token)
        want(name(what) + ": the remote", tip(), before if code_wanted else head(wt))
        if code_wanted and before and tip() != before:  # let through: put back, so that the cases after it are judged on their own
            run(["git", "--git-dir", remote, "update-ref", "refs/heads/apex-docs", before], TMP)

    def refused(what, *needles):
        """The push is refused naming the commit at the tip, which is then taken back."""
        push(what, 1, "leaks found: ", "pre-push: refused: gitleaks", "in commit " + head(wt), *needles)
        git_out(wt, "reset", "-q", "--hard", "HEAD~1")

    # The root commit, with a setting of the person's that leaves its patch out.
    git_out(root, "config", "log.showRoot", "false")
    write(wt, "notes/r.md", "key %s\n" % token)
    git_out(wt, "add", "notes/r.md")
    lone = git_out(wt, "commit-tree", git_out(wt, "write-tree"), "-m", "docs: root")
    code, out = g(wt, "push", "origin", lone + ":refs/heads/apex-docs")
    want(name("a token in the root commit, log.showRoot off = exit"), code, 1)
    has(name("a token in the root commit, log.showRoot off"), out, "in commit " + lone)
    run(["git", "--git-dir", remote, "update-ref", "-d", "refs/heads/apex-docs"], TMP)  # a red run leaves it there
    git_out(root, "config", "--unset", "log.showRoot")
    git_out(wt, "reset", "-q", "--hard", first)
    # A first push: nothing of the branch is on the remote, so every commit is read, the first one too.
    commit(wt, "notes/a.md", "key %s\n" % token)
    push("a token in a first push", 1, "leaks found: 1", "pre-push: refused: gitleaks")
    git_out(wt, "reset", "-q", "--hard", first)
    commit(wt, "notes/a.md", "clean\n")
    push("a clean first push", 0, "PASS gitleaks: 2 commit(s)")
    commit(wt, "notes/b.md", "clean too\n")
    push("a clean document", 0, "PASS gitleaks: 1 commit(s)")
    commit(wt, "notes/u.md", b"\xff\xfe" + "clean\r\n".encode("utf-16-le"))
    push("a clean document in UTF-16", 0, "PASS gitleaks: 1 commit(s)")
    good = head(wt)
    commit(wt, "notes/c.md", "key %s\n" % token)
    push("a token", 1, "leaks found: 1", "pre-push: refused: gitleaks")
    commit(wt, "notes/c.md", "no key\n")
    push("a token a later commit takes out", 1, "leaks found: 1", "pre-push: refused: gitleaks")
    git_out(wt, "reset", "-q", "--hard", good)
    # What the push publishes besides plain documents: files gitleaks skips by name, the names themselves and the messages.
    for rel in ("shot.pdf", "package-lock.json", ".gitleaks.toml"):
        commit(wt, rel, "# key %s\n" % token)
        refused("a token in " + rel)
    commit(wt, "notes/%s.md" % token, "clean\n")
    refused("a token in a file name")
    git_out(wt, "-c", "core.hooksPath=" + os.devnull, "commit", "-q", "--allow-empty", "-m", "docs: x", "-m", "key " + token)
    refused("a token in a commit message")
    git_out(root, "config", "color.diff", "always")
    commit(wt, "notes/c.md", "key %s\n" % token)
    refused("a token, colors always on")
    git_out(root, "config", "--unset", "color.diff")
    for label, mark, enc in (UTF16[0], UTF16[3]):  # each byte order once: a push takes seconds
        commit(wt, "notes/u.md", mark + ("first\r\nkey %s\r\nlast\r\n" % token).encode(enc))
        refused("a token in UTF-16, " + label)
    # a rule of gitleaks that is tied to a file type needs the file
    commit(wt, "s.yaml", "apiVersion: v1\nkind: Secret\nmetadata:\n  name: x\ndata:\n  foo: %s\n" % j("c3VwZXItc2Vj", "cmV0LXZhbHVlLTEyMw=="))
    push("a secret only a file type tells", 1, "leaks found: 1", "pre-push: refused: gitleaks")
    git_out(wt, "reset", "-q", "--hard", good)
    # the push sends the commit itself, not the one a replace ref shows in its place
    commit(wt, "notes/c.md", "key %s\n" % token)
    git_out(wt, "replace", "HEAD", git_out(wt, "commit-tree", "HEAD~1^{tree}", "-p", "HEAD~1", "-m", "docs: x"))
    push("a replaced commit", 1, "leaks found: ", "in commit " + head(wt))
    git_out(wt, "replace", "-d", "HEAD")
    git_out(wt, "reset", "-q", "--hard", good)
    # `ustar` at byte 257 marks a tar file and CD001 at byte 32769 a disk image, which gitleaks does not read: a message that puts one there
    # in the text (blank lines included), with no blanks in front of it and with 1024
    for what, mark, byte in (("a tar mark", "ustar", 257), ("a disk image's mark", "CD001", 32769 - 1024)):
        write(wt, "shot.pdf", "key %s\n" % token)
        git_out(wt, "add", "shot.pdf")
        write(TMP, "message", "x" * 10 + mark)
        git_out(wt, "-c", "core.hooksPath=" + os.devnull, "commit", "-q", "-F", os.path.join(TMP, "message"))
        at = g(wt, "log", "-1", "--format=fuller", "--no-decorate")[1].replace("\n", "\n\n").index(mark)
        write(TMP, "message", "x" * (10 + byte - at) + mark)
        git_out(wt, "-c", "core.hooksPath=" + os.devnull, "commit", "-q", "--amend", "-F", os.path.join(TMP, "message"))
        refused(what + " in a message")
    # A grep that fails says neither "no new commit" nor "no error of git", and a tr that fails leaves no text to read.
    # Each is a function in the toy's hook: Git for Windows puts its own folder before PATH in a hook, so a program there is not the one called.
    commit(wt, "notes/c.md", "clean\n")
    with open(os.path.join(root, "githooks", "pre-push")) as fh:
        hook = fh.read()
    for tool, what, words, needle in (("grep", "count", "-c ^[0-9a-f]", "could not count"),
                                      ("grep", "look for [git]", "[git] ", "gitleaks found a secret or did not"),
                                      ("tr", "take out the NUL bytes", "-d", "could not take the NUL bytes out")):
        broken = "#!/bin/sh\n%s() { case \"$*\" in *'%s'*) return 2 ;; esac; command %s \"$@\"; }\n" % (tool, words, tool)
        write(root, "githooks/pre-push", (broken + hook).encode(), 0o755)
        push("a %s that cannot %s" % (tool, what), 1, "pre-push: refused: " + needle)
    write(root, "githooks/pre-push", hook.encode(), 0o755)
    git_out(wt, "reset", "-q", "--hard", good)
    ci_local_cases(name, root, wt, good, token, commit)
    # git shows no patch of what a merge of three adds itself
    write(wt, "notes/o.md", "key %s\n" % token)
    git_out(wt, "add", "notes/o.md")
    sides = [git_out(wt, "commit-tree", "HEAD^{tree}", "-p", "HEAD", "-m", "docs: " + side) for side in ("one", "two")]
    octopus = git_out(wt, "commit-tree", git_out(wt, "write-tree"), "-p", "HEAD", "-p", sides[0], "-p", sides[1], "-m", "docs: three")
    git_out(wt, "reset", "-q", "--hard", octopus)
    push("a merge of three", 1, "pre-push: refused: commit %s merges more than two" % octopus)
    git_out(wt, "reset", "-q", "--hard", good)
    # A commit git cannot read is not a clean one.
    commit(wt, "notes/c.md", "lost %s\n" % kind)
    blob = git_out(wt, "rev-parse", "HEAD:notes/c.md")
    lost = os.path.join(root, ".git", "objects", blob[:2], blob[2:])
    os.chmod(lost, 0o600)
    os.unlink(lost)
    push("a commit git cannot read", 1, "pre-push: refused: git could not")
    git_out(wt, "reset", "-q", "--hard", good)
    # The pushed branch cannot clear itself: its own rules, ignore file and inline mark are not read; the engine's rules are.
    allow = "[extend]\nuseDefault = true\n[[allowlists]]\nregexes = ['gl" + "pat-']\n"
    commit(wt, ".gitleaks.toml", allow)
    commit(wt, "notes/d.md", "key %s gitleaks:allow\n" % token)
    push("a token the branch's own .gitleaks.toml allows", 1, "leaks found: 1")
    write(root, ".gitleaks.toml", allow)
    push("a token the engine's .gitleaks.toml allows", 0, "PASS gitleaks")
    os.unlink(os.path.join(root, ".gitleaks.toml"))
    # What the remote has is not read again: the token above is there now.
    commit(wt, "notes/e.md", "clean\n")
    push("a clean document after it", 0, "PASS gitleaks: 1 commit(s)")
    git_out(wt, "rm", "-q", "notes/d.md")
    commit(wt, "notes/e.md", "clean again\n")
    push("a commit that takes out what the remote has", 0, "PASS gitleaks: 1 commit(s)")
    if kind != "stand-in":
        return
    commit(wt, "notes/f.md", "clean\n")
    write(tools, "MODE", "missing")
    push("no gitleaks", 1, "pre-push: refused: neither", "install gitleaks")
    write(tools, "MODE", "run")
    # mise comes first, at the pinned version
    write(tools, "mise", '#!/bin/sh\n[ "$1 $2 $3 $4" = "x gitleaks@8.30.1 -- gitleaks" ] || exit 126\nshift 4\n'
          'echo mise >> "$(dirname "$0")/LOG"\nexec "$(dirname "$0")/gitleaks" "$@"\n', 0o755)
    write(tools, "LOG", "")
    push("gitleaks from mise", 0, "PASS gitleaks: 1 commit(s)")
    with open(os.path.join(tools, "LOG")) as fh:
        has(name("gitleaks from mise, its calls"), fh.read(), "mise\nversion\nmise\ngit --redact", "mise\nstdin --redact")
    commit(wt, "notes/f.md", "more\n")
    write(tools, "MODE", "giterror")
    push("an error of gitleaks' git", 1, "[git] fatal", "pre-push: refused: gitleaks")
    write(tools, "MODE", "nothing")
    push("a text pass that reads nothing", 1, "scanned ~0 bytes", "pre-push: refused: gitleaks")
    write(tools, "MODE", "run")
    # Any other ref, a token in it or not, starts no gitleaks.
    write(tools, "LOG", "")
    commit(root, "a.txt", "key %s\n" % token)
    code, out = g(root, "push", "origin", "master")
    want(name("another ref = exit"), code, 0)
    with open(os.path.join(tools, "LOG")) as fh:
        want(name("another ref, the calls of gitleaks"), fh.read(), "")


def hooks_path_row_cases():
    """The doctor's `git hooks` row (14.5/T5): FAIL on the checkout's own repository when core.hooksPath is unset, relative or
    another folder, naming `plasma init`; PASS on the checkout's own githooks in either spelling git keeps (slashes or backslashes),
    saying what it looked at; SKIP, NOT RUN, NOT ARMED, outside a git repository. Red before: "AttributeError: module 'plasma.publish'
    has no attribute 'git_hooks_row'"."""
    root = toy("hooks-row")
    own = os.path.join(root, "githooks")
    spellings = [("slashes", own.replace("\\", "/")), ("backslashes", own.replace("/", "\\") if plasma_sysutil.WINDOWS else own)]
    cases = [("unset", None, "FAIL"), ("relative", "githooks", "FAIL"), ("another folder", os.path.join(TMP, "elsewhere"), "FAIL")]
    cases += [("the checkout's, " + label, value, "PASS") for label, value in spellings]
    for label, value, level in cases:
        if value is None:
            run(["git", "-C", root, "config", "--unset", "core.hooksPath"], root)
        else:
            git_out(root, "config", "core.hooksPath", value)
        r = plasma_publish.git_hooks_row(root)
        want("git hooks row, %s = (level, name)" % label, (r.level, r.name), (level, "git hooks"))
        if level == "FAIL":
            has("git hooks row, %s" % label, r.detail, "plasma init")
        else:
            has("git hooks row, %s" % label, r.detail, "looked at")
    bare = os.path.join(TMP, "hooks-row-nogit")
    os.makedirs(bare)
    r = plasma_publish.git_hooks_row(bare)
    want("git hooks row, not a repository = level", r.level, "SKIP")
    has("git hooks row, not a repository", r.detail, "NOT RUN, NOT ARMED")


def remote_has_env_cases():
    """DTC-383 U5: a git hook's environment can carry GIT_DIR, which makes git ignore `-C`; `remote_has` takes the repository
    variables out of the environment for both calls. Red before: "remote_has with GIT_DIR at another repository = [], want
    ['<sha>']" (cat-file looked in the decoy, which lacks the commit)."""
    target = toy("remote-has")
    git_out(target, "add", "bin", "plasma")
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
        want("remote_has without GIT_DIR (control)", plasma_publish.remote_has(remote, root=target), [sha])
        os.environ["GIT_DIR"] = os.path.join(decoy, ".git")
        want("remote_has with GIT_DIR at another repository", plasma_publish.remote_has(remote, root=target), [sha])
    finally:
        if old is None:
            os.environ.pop("GIT_DIR", None)
        else:
            os.environ["GIT_DIR"] = old


def main():
    public_cases()
    pinned_asset_cases()
    site_cases()
    utf16_cases()
    private_cases()
    worktree_cases()
    worktree_layout_cases()
    plain_gitignore_cases()
    lint_all_covers_every_tracked_file_cases()
    plasma_commit_gone_cases()
    own_files_cases()
    range_cases()
    merge_range_cases()
    issue_cases()
    root_cases()
    root_env_cases()
    hook_cases()
    posix_scan_cases()
    push_scope_cases()
    docs_push_cases()
    docs_secrets_cases()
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
