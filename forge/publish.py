"""Keeping personal data out of the public history, and committing to the right one.

`forge lint` scans text for what must not be published. Four sources, one per
git moment: the staged files (pre-commit), a commit message file (commit-msg), a range of
commits (pre-push) and the whole engine tree (CI, the merge gate). With `--root DIR` the
files and commits are those of another repository (`--all` is then every file it tracks, the
engine's allowlist not applied) and the lists are still this checkout's two.

Two lists run together:
  * the public list, below: home paths, email addresses, private IPv4 ranges, tailnet host
    names, private-key headers, files over 1 MiB, font and image files (except the few in
    PUBLIC_ASSETS, pinned by path and sha256). It is in this file, so a stranger's checkout has it;
  * the private list, config/publish-deny.txt: one regular expression per line, names and
    addresses the owner of the checkout forbids. It is data and may be missing; a list that
    is there but holds no pattern, or an invalid one, is an error (exit 2), never a pass.

`forge commit` puts each changed path in the history that owns it, when the checkout has two:
the engine history (what the engine's .gitignore does not ignore) and the data history in
.forge-data.git (everything else, same work tree). With one history it is `git add` plus
`git commit`.

Exit codes: 0 clean, 1 hits (or nothing checked by --all), 2 the check could not run.
"""
import hashlib
import ipaddress
import os
import re
import subprocess
import tempfile
import sys

from forge import lib, sysutil

DENY = os.path.join("config", "publish-deny.txt")
ALLOWLIST = os.path.join("publish", "engine.gitignore")
DATA_GIT = ".forge-data.git"
MAX_BYTES = 1024 * 1024
ASSET_EXT = {".woff", ".woff2", ".ttf", ".otf", ".eot", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico",
             ".bmp", ".tif", ".tiff", ".avif", ".heic", ".svg"}
# The image files a person has looked at and found free of personal data, by repo-relative path and the
# sha256 of the bytes looked at. Only the extension rule is waived, and only for those exact bytes at that
# path: a changed byte fails again until someone looks again, and an SVG is still read line by line.
PUBLIC_ASSETS = {
    "docs/assets/banner.png": "2d41030c0b4da782a446eaca1a27056bb9222b89e3f829658376fe3a52c0c998",
    "docs/assets/banner-dark.png": "a8cb60d242cfeb49af95f186003dfb01a38d5e0a0b5551fc54d25444a2ca5f25",
    "docs/assets/social-preview.png": "212dc7ba8d3fc16fa4a69d03d7d5697fd6ef96211fbdcc2773345cb54e72a8b8",
    "docs/assets/fig-sync.png": "536d54b574de739727b78a7a9aa7b90d6d49db1876f2441517c5b7d688902011",
    "docs/assets/fig-sync-dark.png": "d8ed2a47fb7e32b87ba1abe436c6bd5b37143a64d1f9b5d1a0509d6d649d359a",
    "docs/assets/fig-trim.png": "68f616e2abdd1991087faf4548182fc122635234e06a80cc0d35b2a1461cff0a",
    "docs/assets/fig-trim-dark.png": "795a8e6dde77b7efc6dccf338a8f0aded697b47a4f6068163d390fa7f0d8bf76",
    "docs/assets/fig-bench.png": "9c4dfecd2307dfd37f2bd87f08fef07368f5cc9f2c58b23ad520853d239a93e5",
    "docs/assets/fig-bench-dark.png": "0c6552f887efd95af7b32aaa976ee805337eef27c9d1dc271a053fa51da0bee5",
}
# Where dates are data (a skill-bench task's calendar, its leap day, the upload times of a lockfile), not the record of a decision: in these files a
# private pattern that matches a bare ISO date is not applied. Every other private pattern still is.
DATED_DATA = ("benchmarks/skill-bench/tasks/", "repo-kit/skeleton/python-uv/uv.lock")
SAMPLE_DATE = "-".join(("2000", "01", "31"))  # joined, so this line holds no date
# The one home name that is documentation, not a person.
HOME_OK = {"user"}
# example.com and example.org are IANA documentation names (RFC 2606); example.test sits under the .test TLD that RFC 6761 reserves
# for tests and documentation. None of them can be a real address, which is why fixtures use them.
EMAIL_OK = ("example.com", "example.org", "example.test")
# The two public no-reply addresses, matched whole and nothing wider: the commit trailer's address and a
# GitHub no-reply `<digits>+<name>@`. Any other name at those hosts is an address like any other.
EMAIL_PUBLIC_RE = re.compile(r"noreply@anthropic\.com|[0-9]{1,20}\+[A-Za-z0-9-]{1,39}@users\.noreply\.github\.com",
                             re.IGNORECASE)
# 10/8, 172.16/12, 192.168/16 and 100.64/10, as (address, prefix length): this file is scanned
# too, and a dotted literal here would be a hit.
PRIVATE_NETS = [ipaddress.IPv4Network(n) for n in ((10 << 24, 8), ((172 << 24) | (16 << 16), 12),
                                                    ((192 << 24) | (168 << 16), 16), ((100 << 24) | (64 << 16), 10))]
# Every quantifier that can meet a long line is bounded: a minified file is one line of megabytes.
# A user name starts with a letter, a digit or an underscore: `/home/.claude` is a toy path, not a person.
# Exclude a preceding drive letter (`C:/Users/...`) so Windows drive paths report once via WIN_HOME_RE.
HOME_RE = re.compile(r"(?<![A-Za-z]:)/(?:home|Users)/([A-Za-z0-9_][A-Za-z0-9._-]{0,63})")
# Drive-letter Windows home paths match case-insensitively across single/JSON-escaped backslashes and forward slashes;
# Unix `/users/` stays excluded to avoid REST URL false positives.
WIN_HOME_RE = re.compile(r"[A-Za-z]:(?:\\{1,2}|/)(?:Users|home)(?:\\{1,2}|/)([A-Za-z0-9_][A-Za-z0-9._-]{0,63})", re.IGNORECASE)
# The local part must hold a letter or digit: a bare "-" (a diff marker) before @functools.lru_cache is a decorator, not an address.
EMAIL_RE = re.compile(r"(?=[A-Za-z0-9._%+-]{0,63}[A-Za-z0-9])[A-Za-z0-9._%+-]{1,64}@([A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63}){0,8}\.[A-Za-z]{2,24})")
IPV4_RE = re.compile(r"(?<![\w.])\d{1,3}(?:\.\d{1,3}){3}(?![\w]|\.\d)")
TAILNET_RE = re.compile(r"[A-Za-z0-9.-]{0,253}\.ts\.net(?![A-Za-z0-9-])", re.IGNORECASE)
KEY_RE = re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----|---- BEGIN SSH2 (?:ENCRYPTED )?PRIVATE KEY ----")
# Exact technical tokens the private list does not apply to: one string a file format requires, with the
# reason. The token is taken out of the line, case-sensitively and only where it stands alone (not inside a
# longer word or name), before the private list runs; the same word anywhere else is still a hit, and the
# public list never sees this. Not a place for a name or a date: those are renamed or removed.
PRIVATE_ALLOW = {
    "LIFEOS-SYSTEM-POINTER": "the old begin and end marker, still read to migrate files written before the rename",
}
ALLOW_RE = re.compile("(?<![\\w-])(?:%s)(?![\\w-])" % "|".join(re.escape(t) for t in PRIVATE_ALLOW))


class CheckError(Exception):
    """The check could not run: the caller exits 2, so a broken check is never a pass."""


def public_hits(line):
    """[(rule, matched text)] for one line, by the public list."""
    out = []
    low = line.lower()
    if "/home/" in line or "/Users/" in line:
        for m in HOME_RE.finditer(line):
            if m.group(1) not in HOME_OK:
                out.append(("home path", m.group(0)))
    if ":" in line and ("\\users" in low or "/users" in low or "\\home" in low or "/home" in low):
        for m in WIN_HOME_RE.finditer(line):
            if m.group(1).lower() not in HOME_OK:
                out.append(("home path", m.group(0)))
    if "@" in line:
        for m in EMAIL_RE.finditer(line):
            d = m.group(1).lower()
            if not EMAIL_PUBLIC_RE.fullmatch(m.group(0)) and not any(d == ok or d.endswith("." + ok) for ok in EMAIL_OK):
                out.append(("email", m.group(0)))
    if "." in line:
        for m in IPV4_RE.finditer(line):
            try:
                ip = ipaddress.ip_address(m.group(0))
            except ValueError:
                continue
            if any(ip in net for net in PRIVATE_NETS):
                out.append(("private ip", m.group(0)))
    if "ts.net" in low:
        for m in TAILNET_RE.finditer(line):
            out.append(("tailnet host", m.group(0)))
    if "PRIVATE KEY" in line:
        for m in KEY_RE.finditer(line):
            out.append(("private key", m.group(0)))
    return out


# What a git hook exports and a git call with -C must not inherit: git would take them over the -C repository.
GIT_LOCATION_ENV = ("GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX", "GIT_NAMESPACE",
                    "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES")


def main_checkout(root):
    """The main working tree of the repository `root` is a linked worktree of, else None (`root` is not a linked
    worktree, or the repository is bare and has no main tree). The common git dir's `core.worktree` names it
    when set (a submodule's git dir under .git/modules); otherwise the parent of a common dir called `.git`.
    Git records nothing else: after `git init --separate-git-dir` the main tree is known only to the `.git`
    file inside it, and `git worktree list` then reports the git dir itself as the main tree. A linked worktree
    of that layout cannot find its main tree and so cannot read the private list: that raises CheckError, never
    a None the caller would take for "no private list". The inherited GIT_DIR and friends (a git hook sets
    them) would make git ignore -C, so they are taken out of the environment."""
    env = {k: v for k, v in os.environ.items() if k not in GIT_LOCATION_ENV}
    try:
        r = subprocess.run(["git", "-C", root, "rev-parse", "--git-dir", "--git-common-dir"],
                           capture_output=True, text=True, env=env)
        lines = r.stdout.split("\n") if r.returncode == 0 else []
        if len(lines) < 2 or not lines[0] or not lines[1]:
            return None
        gitdir, common = (os.path.abspath(os.path.join(root, x)) for x in lines[:2])
        if sysutil.same(gitdir, common):
            return None
        cfg = ["git", "config", "--file", os.path.join(common, "config")]
        bare = subprocess.run(cfg + ["--bool", "--get", "core.bare"], capture_output=True, text=True, env=env).stdout.strip()
        wt = subprocess.run(cfg + ["--get", "core.worktree"], capture_output=True, text=True, env=env).stdout.strip()
    except OSError:
        return None
    if bare == "true":  # --bool turns yes, on and 1 into true
        return None
    if wt:
        main = os.path.abspath(os.path.join(common, wt))
    elif os.path.basename(common) == ".git":
        main = os.path.dirname(common)
    else:
        raise CheckError("%s is a linked worktree whose main checkout cannot be found (a checkout made with "
                         "`git init --separate-git-dir` leaves no record of it), so the private list cannot be "
                         "read: run the check from the main checkout" % root)
    return None if sysutil.same(main, root) else main


def load_deny(root):
    """The private list as [(line number, compiled pattern)], None when the file is not there. A linked
    worktree has no private files of its own, so it reads the main checkout's; the engine has none at all (config/ is the
    stack's): the last place is the stack's own `config/publish-deny.txt`."""
    p = os.path.join(root, DENY)
    if not os.path.exists(p):
        main = main_checkout(root)
        p = os.path.join(main, DENY) if main else p
    if not os.path.exists(p):
        p = os.path.join(lib.STACK, DENY)
    if not os.path.exists(p):
        return None
    pats = []
    try:
        with open(p, encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                try:
                    pats.append((n, re.compile(line, re.IGNORECASE)))
                except (re.error, OverflowError) as e:
                    raise CheckError("%s:%d: invalid pattern %r: %s" % (DENY, n, line, e))
    except UnicodeDecodeError as e:
        raise CheckError("%s is not UTF-8: %s" % (DENY, e))
    if not pats:
        raise CheckError("%s has no pattern: an empty list checks nothing" % DENY)
    return pats


def scan(path, data, deny, docs=False):
    """[(line or 0, rule, text)] for one file's bytes. LICENSE is exempt from the private list: it
    must name a holder. A file under DATED_DATA, or any file with `docs` (the docs branch's mode: its text records
    decisions by date), is exempt from its date patterns only."""
    out = []
    if os.path.splitext(path)[1].lower() in ASSET_EXT and PUBLIC_ASSETS.get(path) != hashlib.sha256(data).hexdigest():
        out.append((0, "binary asset", os.path.splitext(path)[1].lower()))
    if len(data) > MAX_BYTES:
        out.append((0, "size", "%d bytes" % len(data)))
    if b"\0" in data:
        return out
    private = None if path == "LICENSE" else deny
    if private and (docs or path.startswith(DATED_DATA)):
        private = [(n, pat) for n, pat in private if not pat.search(SAMPLE_DATE)]
    for n, line in enumerate(data.decode("utf-8", "replace").splitlines(), 1):
        for rule, text in public_hits(line):
            out.append((n, rule, text))
        checked = ALLOW_RE.sub(" ", line) if private else line
        for _, pat in private or ():
            m = pat.search(checked)
            if m:  # one private hit per line is enough to name it
                out.append((n, "private list", m.group(0)))
                break
    return out


def git(args, check=True, binary=False, root=None, input=None):
    """git in `root`, else in this checkout."""
    r = subprocess.run(["git", "-C", root or lib.ROOT] + args, capture_output=True, text=not binary, input=input)
    if check and r.returncode:
        err = r.stderr if not binary else r.stderr.decode("utf-8", "replace")
        raise CheckError("git %s: %s" % (" ".join(args[:3]), err.strip()))
    return r.stdout


def raw_entries(out):
    """[(mode, blob sha, path)] from `git diff --raw -z` or `git diff-tree --raw -z` output."""
    toks, ents, i = out.split("\0"), [], 0
    while i + 1 < len(toks):
        if toks[i].startswith(":"):
            f = toks[i][1:].split()
            if f[1] != "160000":
                ents.append((f[1], f[3], toks[i + 1]))
            i += 2
        else:
            i += 1
    return ents


def nul_list(out):
    return [p for p in out.split("\0") if p]


def engine_files(root=None):
    """The files lint --all covers. With one history that holds everything (before the split),
    the allowlist picks the engine's; with two, the engine history tracks the engine and nothing else.
    Another repository (`root`) has no allowlist of forge's: every file it tracks."""
    files = nul_list(git(["ls-files", "-c", "-z"], root=root))
    if root:
        return files
    allow = os.path.join(lib.ROOT, ALLOWLIST)
    if os.path.exists(allow) and not os.path.isdir(os.path.join(lib.ROOT, DATA_GIT)):
        out = set(nul_list(git(["ls-files", "-c", "-i", "-z", "--exclude-from=" + allow])))
        files = [f for f in files if f not in out]
    return files


def source_staged(root=None):
    return [("", p, ("blob", sha)) for _, sha, p in raw_entries(git(["diff", "--cached", "--raw", "-z", "--no-renames",
                                                                      "--diff-filter=ACMR"], root=root))], 0


def source_all(root=None):
    items = []
    for p in engine_files(root):
        full = os.path.join(root or lib.ROOT, p)
        if os.path.islink(full):
            items.append(("", p, ("bytes", os.readlink(full).encode())))
        elif os.path.isfile(full):
            items.append(("", p, ("file", full)))
    return items, 0


def remote_has(url, root=None):
    """The commits the remote at `url` advertises right now, that this repository also has: what the destination
    holds. A tracking ref says what some remote had at the last fetch, under a name another remote's refspec or a
    changed URL can share, so it is no proof of what the destination has. A remote git cannot read in time (no
    URL, unreachable, no terminal for a password) is [], so more is scanned, never less."""
    if not url:
        return []
    try:
        r = subprocess.run(["git", "-C", root or lib.ROOT, "ls-remote", "--", url], capture_output=True, text=True, timeout=60,
                           stdin=subprocess.DEVNULL, env=lib.git_env(GIT_TERMINAL_PROMPT="0"))
    except (OSError, subprocess.TimeoutExpired):
        return []
    if r.returncode:
        return []
    shas = sorted({l.split("\t")[0] for l in r.stdout.splitlines() if "\t" in l})
    if not shas:
        return []
    c = subprocess.run(["git", "-C", root or lib.ROOT, "cat-file", "--batch-check=%(objecttype) %(objectname)"],
                       input="\n".join(shas) + "\n", capture_output=True, text=True, env=lib.git_env())
    return sorted({l.split()[1] for l in c.stdout.splitlines() if l.split()[:1] in (["commit"], ["tag"])})


def source_range(spec, root=None):
    """The commits of `spec`: A..B as git reads it; `0...TIP` (an all-zero left side), TIP not reachable from any
    remote-tracking ref; `remote:URL..TIP` (the pre-push form), TIP not reachable from anything the remote at URL
    advertises (see remote_has)."""
    m = re.match(r"^0+\.\.(.+)$", spec)
    args = [m.group(1), "--not", "--remotes"] if m else [spec]
    m = re.match(r"^remote:(.*)\.\.([^.]+)$", spec)
    stdin = None
    if m:
        url, tip = m.groups()
        args = ["--stdin"]
        stdin = "\n".join([tip] + ["^" + h for h in remote_has(url, root)]) + "\n"
    revs = git(["rev-list", "--reverse"] + args, root=root, input=stdin).split()
    items = []
    for c in revs:
        tag = c[:7]
        items.append((tag, "(message)", ("bytes", git(["log", "-1", "--format=%B", c], binary=True, root=root))))
        for _, sha, p in raw_entries(git(["diff-tree", "-r", "--raw", "-z", "--no-renames", "--no-commit-id", "--root",
                                          "--diff-filter=ACMR", c], root=root)):
            items.append((tag, p, ("blob", sha)))
    return items, len(revs)


def source_message(path):
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError as e:
        raise CheckError("cannot read the message file: %s" % e)
    # git strips the comment lines; keep their line numbers.
    lines = [b"" if l.startswith(b"#") else l for l in data.split(b"\n")]
    return [("", "(message)", ("bytes", b"\n".join(lines)))], 0


def read(src, root=None):
    kind, v = src
    if kind == "bytes":
        return v
    if kind == "file":
        with open(v, "rb") as f:
            return f.read()
    return git(["cat-file", "blob", v], binary=True, root=root)


def git_hooks_row(root=None):
    """The `git hooks` row: the repository's core.hooksPath is the absolute path of the checkout's own githooks. A relative path
    is read from the folder a hook runs in, so a linked worktree whose branch has no githooks/ (the docs branch's `.fwx/`) ran no
    hook at all, and a path to another folder runs another checkout's. A linked worktree of the repository expects the main
    checkout's folder, where `forge init` wrote it into the shared config. SKIP (NOT RUN, NOT ARMED) outside a git repository."""
    root = root or lib.ROOT
    if not lib.in_git_repo(root):
        return lib.Result("SKIP", "git hooks", lib.NOT_ARMED + "%s is not a git repository, so no core.hooksPath was looked at" % root)
    try:
        top = main_checkout(root) or root
    except CheckError:
        top = root
    want = os.path.join(top, "githooks")
    r = subprocess.run(["git", "-C", root, "config", "--get", "core.hooksPath"], capture_output=True, text=True, env=lib.git_env())
    have = r.stdout.strip()
    if not have:
        why = "core.hooksPath is not set"
    elif not os.path.isabs(have):
        why = "core.hooksPath is the relative %s, which git reads from the folder a hook runs in" % have
    elif not sysutil.same(have, want):
        why = "core.hooksPath is %s, not this checkout's githooks" % have
    else:
        return lib.Result("PASS", "git hooks", "looked at core.hooksPath of %s: %s" % (root, have))
    return lib.Result("FAIL", "git hooks", "%s, so a worktree without githooks/ (the docs branch's) runs no personal-data check: "
                      "run forge init, which sets it to %s" % (why, want))


def cmd_lint(a):
    try:
        # --root: another repository's files and commits, scanned with this checkout's two lists.
        root = os.path.abspath(a.root) if a.root else None
        if root and not os.path.isdir(root):
            raise CheckError("--root %s is not a directory" % a.root)
        deny = load_deny(lib.ROOT)
        if a.staged:
            items, ncommits = source_staged(root)
        elif a.all:
            items, ncommits = source_all(root)
        elif a.message:
            items, ncommits = source_message(a.message)
        else:
            items, ncommits = source_range(a.range, root)
        cache, hits, bad_files = {}, [], set()
        for tag, path, src in items:
            key = (src[1], path) if src[0] == "blob" else None  # a range names one blob in many commits
            found = cache.get(key) if key else None
            if found is None:
                found = scan(path, read(src, root), deny, docs=a.docs)
                if key:
                    cache[key] = found
            label = (tag + ":" if tag else "") + path
            for n, rule, text in found:
                hits.append("FAIL %s%s [%s] %s" % (label, ":%d" % n if n else "", rule, text[:80]))
                bad_files.add(label)
    except CheckError as e:
        print("forge lint: %s" % e, file=sys.stderr)
        return 2
    except OSError as e:
        print("forge lint: %s" % e, file=sys.stderr)
        return 2
    lists = "public list" + (" + private list, %d pattern(s)" % len(deny) if deny else "")
    where = ", %d commit(s)" % ncommits if a.range else ""
    for h in hits:
        print(h)
    if hits:
        print("FAIL lint: %d hit(s) in %d of %d file(s) checked (%s%s)" % (len(hits), len(bad_files), len(items), lists, where))
        return 1
    if a.all and not items:
        print("FAIL lint: 0 file(s) checked: an empty tree means a wrong root (%s)" % lists)
        return 1
    print("PASS lint: %d file(s) checked (%s%s)" % (len(items), lists, where))
    if a.range and not ncommits:
        print("lint: no new commit in the range, so nothing was scanned (a range that cannot be listed is exit 2, not this)")
    return 0


# --- forge commit

def history(data, literal=True):
    """The argv prefix of one history: the engine's, or the data history over the same work tree.
    Literal pathspecs, except for check-ignore, which refuses the option."""
    lit = ["--literal-pathspecs"] if literal else []
    if data:
        return ["git"] + lit + ["--git-dir", os.path.join(lib.ROOT, DATA_GIT), "--work-tree", lib.ROOT]
    return ["git"] + lit + ["-C", lib.ROOT]


def run(argv, stdin=None):
    # UTF-8 both ways, never the locale's code page (cp1252 on Windows): git writes paths and reads a pathspec file as UTF-8.
    # surrogateescape keeps a path that is not UTF-8 (Linux allows any bytes) the same str that os.path gets.
    return subprocess.run(argv, cwd=lib.ROOT, input=stdin, capture_output=True, encoding="utf-8", errors="surrogateescape")


def pathspec_stdin(paths):
    """(the argv tail, the stdin) that hand `paths` to git through --pathspec-from-file, NUL-separated, never on the command
    line: Windows' limit is 32,767 characters and a list of 27,390 paths ended in WinError 206 (DTC-175).
    --pathspec-from-file needs git 2.25 or newer."""
    return ["--pathspec-from-file=-", "--pathspec-file-nul"], "".join(p + "\0" for p in paths)


def status_paths(data, paths):
    """[(XY, path)] of one history's changes, untracked files included, the git directories never.

    The data history shares its work tree with the engine, so the engine's allowlist .gitignore
    applies to it too: `/*` hides every untracked data file from its `git status`. Its untracked files
    are listed from its own info/exclude alone, and `git add` needs -f for them (see commit_side)."""
    pathspec = ["--"] + paths if paths else []
    r = run(history(data) + ["status", "--porcelain=v1", "-z", "--no-renames",
                             "--untracked-files=no" if data else "--untracked-files=all"] + pathspec)
    if r.returncode:
        raise CheckError("git status failed: %s" % r.stderr.strip())
    entries = [(e[:2], e[3:]) for e in nul_list(r.stdout)]
    if data:
        exclude = os.path.join(lib.ROOT, DATA_GIT, "info", "exclude")
        r = run(history(True) + ["ls-files", "-o", "-z"] + (["--exclude-from=" + exclude] if os.path.exists(exclude) else [])
                + pathspec)
        if r.returncode:
            raise CheckError("git ls-files failed: %s" % r.stderr.strip())
        entries += [("??", p) for p in nul_list(r.stdout)]
    return [(xy, p) for xy, p in entries if p not in (".git", DATA_GIT) and not p.startswith((".git/", DATA_GIT + "/"))]


def route(paths, two):
    """({engine paths}, {data paths}, {untracked data paths}, how many untracked data files were left out) for the changed
    paths. With no path named (--all) the data side is what its own status shows, its tracked changes: an untracked file
    the engine ignores goes in only when a named path covers it (DTC-175: --all once swept in 27,390 of them)."""
    eng = status_paths(False, paths)
    if not two:
        return {p for _, p in eng}, set(), set(), 0
    tracked = set(nul_list(run(history(False) + ["ls-files", "-z"]).stdout))
    cand, untracked, gone, left = {p for _, p in eng}, set(), set(), 0
    for xy, p in status_paths(True, paths):
        if p not in tracked:
            if xy == "??" and not paths:
                left += p not in cand  # in cand: a new engine file, which the engine's status shows
                continue
            cand.add(p)
            if xy == "??":
                untracked.add(p)
            elif not os.path.lexists(os.path.join(lib.ROOT, p)):
                gone.add(p)  # deleted, and only the data history tracks it: the engine has nothing to commit
    ordered = sorted(cand)
    if not ordered:
        return set(), set(), set(), left
    r = run(history(False, literal=False) + ["check-ignore", "--no-index", "-z", "--stdin"], "\0".join(ordered) + "\0")
    if r.returncode not in (0, 1):  # 1 is "none ignored"
        raise CheckError("git check-ignore failed: %s" % r.stderr.strip())
    ignored = set(nul_list(r.stdout)) | gone
    # A path the data history tracks is private whatever the engine ignores, unless the engine tracks it too or the working
    # .gitignore un-ignores what the committed one ignored (a publish in progress).
    data_tracked = set(nul_list(run(history(True) + ["ls-files", "-z"]).stdout))
    held = [p for p in ordered if p in data_tracked and p not in tracked and p not in ignored]
    ignored |= set(held) - published_now(held)
    return {p for p in ordered if p not in ignored}, {p for p in ordered if p in ignored}, untracked & ignored, left


def published_now(paths):
    """The `paths` that the engine's committed .gitignore ignores and its working copy no longer does: a path the person is
    publishing by un-ignoring it. With no committed .gitignore (or it ignores none of them) the set is empty."""
    r = run(history(False) + ["show", "HEAD:.gitignore"])
    if r.returncode or not paths:
        return set()
    fd, rules = tempfile.mkstemp(prefix="forge-ignore-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(r.stdout)
        # no pathspec: the paths on the command line ended in WinError 206 (DTC-175) and ls-files has no --pathspec-from-file
        r = run(history(False) + ["ls-files", "-o", "-i", "-z", "--exclude-from=" + rules])
    finally:
        os.unlink(rules)
    if r.returncode:
        raise CheckError("git ls-files failed: %s" % r.stderr.strip())
    return set(nul_list(r.stdout)) & set(paths)


def commit_side(name, data, paths, msg):
    """Stage and commit `paths` in one history. (exit code, line to print)."""
    # -f on the data side: the engine's .gitignore, shared through the work tree, ignores these paths.
    # A path already removed with `git rm` is gone from disk and index: `add` has nothing to match, `commit --only` takes it.
    present = [p for p in paths if os.path.lexists(os.path.join(lib.ROOT, p))]
    add = ["add", "-A"] + (["-f"] if data else []), present
    for argv, names in ([add] if present else []) + [(["commit", "-q", "-m", msg, "--only"], paths)]:
        tail, stdin = pathspec_stdin(names)
        r = run(history(data) + argv + tail, stdin)
        if r.returncode:
            return 1, "forge commit: the %s commit failed:\n%s" % (name, (r.stdout + r.stderr).rstrip())
    short = run(history(data) + ["rev-parse", "--short", "HEAD"]).stdout.strip()
    return 0, "%-8s %s  %d file(s)" % (name, short, len(paths))


def cmd_commit(a):
    # A path the output's code page cannot spell (cp1252 into a pipe on Windows) is escaped, not a crash after the commit.
    for stream in (sys.stdout, sys.stderr):
        getattr(stream, "reconfigure", lambda **k: None)(errors="backslashreplace")
    if not a.paths and not a.all:
        print("forge commit: name the paths to commit, or pass --all for every change", file=sys.stderr)
        return 2
    paths = []
    for p in a.paths:
        # As written, not resolved: a tracked link inside the checkout is the checkout's, wherever it points.
        if not sysutil.is_inside(os.path.abspath(p), os.path.abspath(lib.ROOT), pathmod=os.path):
            print("forge commit: %s is outside the checkout (%s)" % (p, lib.ROOT), file=sys.stderr)
            return 2
        paths.append(os.path.relpath(os.path.abspath(p), lib.ROOT))
    two = os.path.isdir(os.path.join(lib.ROOT, DATA_GIT))
    # A path on disk, in an index or in a HEAD is a real one (a clean tracked path is "nothing to commit"); a typo is not.
    for rel in paths:
        if os.path.lexists(os.path.join(lib.ROOT, rel)) or any(
                run(history(d) + argv + ["--", rel]).stdout.strip() for d in ((False, True) if two else (False,))
                for argv in (["ls-files"], ["ls-tree", "HEAD"])):
            continue
        print("forge commit: %s matches no file and no tracked path" % rel, file=sys.stderr)
        return 2
    try:
        eng, priv, fresh, left = route(paths, two)
    except CheckError as e:
        print("forge commit: %s" % e, file=sys.stderr)
        return 2
    if left:
        print("note: --all left out %d untracked file(s) of the private history; name a path to commit a new file" % left)
    if not eng and not priv:
        print("nothing to commit")
        return 0
    # The engine first: a hook that refuses its message or content stops everything, before the
    # data history has moved.
    for name, data, group in (("engine", False, sorted(eng)), ("private", True, sorted(priv))):
        if group:
            code, line = commit_side(name, data, group, a.message)
            print(line)
            if code:
                return code
    if fresh:  # one line, not one per file: for the private folders (.fwx/, docs/, skills/) private is the point
        first = sorted(fresh)[0]
        top = first.split("/")[0]
        print("note: %d new file(s) went to the private history; to publish one, add its line to .gitignore, as !/%s%s" % (
            len(fresh), first, "" if "/" not in first else " (under an ignored directory, !/%s/ and /%s/* first)" % (top, top)))
    return 0
