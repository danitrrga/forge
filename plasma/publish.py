"""Keeping personal data out of the public history.

`plasma lint` scans text for what must not be published. Five sources, one per
git moment: the staged files (pre-commit), a commit message file (commit-msg), a range of
commits (pre-push) and the whole engine tree (CI, the merge gate); and the file with the text of
an issue, before it is published. With `--root DIR` the
files and commits are those of another repository (`--all` is then every file it tracks) and the
lists are still this checkout's two.

Two lists run together:
  * the public list, below: home paths, email addresses, private IPv4 ranges, tailnet host
    names, private-key headers, access tokens with a known prefix, files over 1 MiB, font and image files
    (except the few in PUBLIC_ASSETS, pinned by path and sha256). It is in this file, so a stranger's checkout has it;
  * the private list, config/publish-deny.txt: one regular expression per line, names and
    addresses the owner of the checkout forbids. It is data and may be missing; a list that
    is there but holds no pattern, or an invalid one, is an error (exit 2), never a pass.

Exit codes: 0 clean, 1 hits (or nothing checked by --all), 2 the check could not run. For the text of
an issue that includes no private list, and a file that is empty or not UTF-8 text.
"""
import hashlib
import ipaddress
import os
import re
import subprocess
import sys

from plasma import lib, sysutil

DENY = os.path.join("config", "publish-deny.txt")
MAX_BYTES = 1024 * 1024
ASSET_EXT = {".woff", ".woff2", ".ttf", ".otf", ".eot", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico",
             ".bmp", ".tif", ".tiff", ".avif", ".heic", ".svg"}
# The image files a person has looked at and found free of personal data, by repo-relative path and the
# sha256 of the bytes looked at. Only the extension rule is waived, and only for those exact bytes at that
# path: a changed byte fails again until someone looks again, and an SVG is still read line by line.
PUBLIC_ASSETS = {
    "docs/assets/banner.png": "61823a789e9234f6f914ca36adfce9d46101eac6e60cf154687df614aa666baf",
    "docs/assets/fig-bench.png": "9c4dfecd2307dfd37f2bd87f08fef07368f5cc9f2c58b23ad520853d239a93e5",
    "docs/assets/fig-bench-dark.png": "0c6552f887efd95af7b32aaa976ee805337eef27c9d1dc271a053fa51da0bee5",
    # The website: its own logo, its icons, the picture of a shared link, and the Geist fonts (their licence stands beside them).
    "apps/webpage/public/favicon.png": "a752b453fb474d2d947f672e0eb2d173ef8599022e2315f95828f7b93ef7d793",
    "apps/webpage/public/logo-small.webp": "c56b4ac5fd2dd202f5629834ff0af5d67fb55ddd6bf47e3784bf23cb1714a56e",
    "apps/webpage/public/share.jpg": "f716b134e1379519f30080ad249d0e171531d081d91d5d780eba58f2140daba6",
    "apps/webpage/public/touch-icon.png": "a676cd25f826043238d4ba26b3c2ccca1ff972cfccc95b9ff51af93ef2f514c9",
    "apps/webpage/src/design-system/fonts/geist-latin-wght-normal.woff2": "19f9c92546aa300c312235e3125af1b81394d8db9a4bc4a425cd5b641d2d54e1",
    "apps/webpage/src/design-system/fonts/geist-mono-latin-wght-normal.woff2": "684ad5b531f81d43c1e8c7038262d5db7cdc1f68006e04d6c7769efa8d33c8cc",
    # The website of Apex, in the apps/webpage of its own repository, which these hooks also read: its logo, its icons and the picture of a shared link.
    "apps/webpage/public/apex/favicon.png": "360b141f61a7971956cf84a15e4090d6e4e5ab963a440738960ebd97c5c3b059",
    "apps/webpage/public/apex/logo-small.webp": "33b3b4272cf31237c235d17cced4680b4bf7272d4d72debeac976f81d79b392e",
    "apps/webpage/public/apex/share.jpg": "8d56df4001a0d8d83d92ec436063b900c079f938202d34cd411975279d385633",
    "apps/webpage/public/apex/touch-icon.png": "2daaaf4c426dc4f0598ca6e4e28e918654e9479dd68fd98e605327e8f1e1095c",
    # The tree in the README of Apex, drawn by `pnpm readme-tree` in its apps/webpage: a row changes each time the picture is drawn anew.
    "docs/tree-narrow.svg": "745f58a736c0e538acfd6e1b885f08603e2ad602dadbc1436c1f57cefcdfa3ec",
    "docs/tree-wide.svg": "23da8461d793c8949d2ea56e6cdfbe7b389a798dbd812ce6936c573d628b52f3",
}
# Where dates are data (a skill-bench task's calendar, its leap day, the upload times of a lockfile, apex's documents, whose dates record its
# decisions as the docs branch's mode allows): in these files a private pattern that matches a bare ISO date is not applied. Every other
# private pattern still is. `.apex/` is for a repository that keeps them on its default branch and runs these hooks (`lint --root`): plasma's
# own are on the branch apex-docs, which the hooks lint with `--docs`.
DATED_DATA = ("benchmarks/skill-bench/tasks/", "repo-kit/skeleton/python-uv/uv.lock", ".apex/")
# The website (apps/webpage). Its written pages show made-up computers: in them only, these two home folders, each followed by a
# path, and the clone address of the made-up owner `you` are no hit of the public rules. One page prints two sample dates. Its
# lockfile holds a digest for each package, random text that a private word can turn up in: a digest looked at is pinned by its
# own sha256, since written here it would be a hit.
SITE_DOCS = "apps/webpage/src/content/docs/"
SITE_SAMPLE_RE = re.compile(r"C:[/\\]Users[/\\](?:ada|you)(?=[/\\])|(?<![\w.+%/-])git@github\.com(?=:you/)")
SITE_DATES_PAGE = SITE_DOCS + "plasma/commands.md"
SITE_DATE_RE = re.compile(r"(?<!\d)2026-01-(?:01|31)(?!\d)")
SITE_LOCK = "apps/webpage/pnpm-lock.yaml"
SITE_DIGESTS = {"b3da2e21fcc5bd5e29f104d1d5095d887a836a26b523617fbea3f6c09b485bc2"}
LOCK_DIGEST_RE = re.compile(r"integrity: (sha512-[A-Za-z0-9+/]{86}==)")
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
# Access tokens, by the prefix their issuer gives them. Only the kind is reported: the value is taken out of the line before the other
# rules read it, since one of them would print it (a token before `@github.com` has the shape of an address).
# No letter or digit stands before one, except that of an escape (`\n`, `\t`): a JSON log holds its line ends that way.
TOKEN_RES = {kind: re.compile(r"(?<!(?<!\\)[A-Za-z0-9])" + shape) for kind, shape in {
    "GitHub token": r"(?:gh[pousr]|github_pat)_[A-Za-z0-9_.-]{36,2000}",
    "Anthropic key": r"sk-ant-[A-Za-z0-9_-]{20,2000}",
    "OpenAI key": r"sk-(?:(?:proj|svcacct|admin)-[A-Za-z0-9_-]{20,2000}|[A-Za-z0-9]{32,2000})",
    "AWS access key": r"(?:AKIA|ASIA)[A-Z0-9]{16}(?![A-Za-z0-9])",
    "Slack token": r"(?:xox[a-z]|xapp)-[A-Za-z0-9-]{10,2000}",
}.items()}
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
    must name a holder. A file under DATED_DATA, or any file with `docs` (the docs branch's mode and an issue's: their
    text holds dates), is exempt from its date patterns only. Bytes with a NUL are read as UTF-16 in both byte orders
    (Windows PowerShell 5.1 writes it with `>`), and as UTF-8 without the NULs: what is read the wrong way, as a binary file is, gives
    characters no rule matches. A hit that two readings give counts once."""
    out = []
    if os.path.splitext(path)[1].lower() in ASSET_EXT and PUBLIC_ASSETS.get(path) != hashlib.sha256(data).hexdigest():
        out.append((0, "binary asset", os.path.splitext(path)[1].lower()))
    if len(data) > MAX_BYTES:
        out.append((0, "size", "%d bytes" % len(data)))
    private = None if path == "LICENSE" else deny
    if private and (docs or path.startswith(DATED_DATA)):
        private = [(n, pat) for n, pat in private if not pat.search(SAMPLE_DATE)]
    texts = [data.replace(b"\0", b"").decode("utf-8", "replace")]
    texts += [data.decode(enc, "replace") for enc in ("utf-16-le", "utf-16-be") if b"\0" in data]
    for n, line in (numbered for text in texts for numbered in enumerate(text.splitlines(), 1)):
        for kind, pat in TOKEN_RES.items():
            line, found = pat.subn(" ", line)
            if found:
                out.append((n, kind, "(the value is not shown)"))
        for rule, text in public_hits(SITE_SAMPLE_RE.sub(" ", line) if path.startswith(SITE_DOCS) else line):
            out.append((n, rule, text))
        checked = ALLOW_RE.sub(" ", line) if private else line
        if path == SITE_DATES_PAGE:
            checked = SITE_DATE_RE.sub(" ", checked)
        if path == SITE_LOCK:
            checked = LOCK_DIGEST_RE.sub(lambda m: " " if hashlib.sha256(m[1].encode()).hexdigest() in SITE_DIGESTS else m[0], checked)
        for _, pat in private or ():
            m = pat.search(checked)
            if m:  # one private hit per line is enough to name it
                out.append((n, "private list", m.group(0)))
                break
    return list(dict.fromkeys(out))


def git(args, check=True, binary=False, root=None, input=None, index=False):
    """git in `root`, whatever repository the environment names, else in this checkout or the one a hook's environment names. It reads the
    objects themselves and not what a replace ref shows for them."""
    env = lib.git_env() if root else dict(os.environ)
    if root and index and "GIT_INDEX_FILE" in os.environ:
        env["GIT_INDEX_FILE"] = os.environ["GIT_INDEX_FILE"]
    r = subprocess.run(["git", "-C", root or lib.ROOT] + args, capture_output=True, text=not binary, input=input,
                       env=dict(env, GIT_NO_REPLACE_OBJECTS="1"))
    if check and r.returncode:
        err = r.stderr if not binary else r.stderr.decode("utf-8", "replace")
        raise CheckError("git %s: %s" % (" ".join(args[:3]), err.strip()))
    return r.stdout


def raw_entries(out):
    """[(mode, blob sha, path)] of the files that the commit holds, from git's `--raw -z` output; an entry begins with one colon per parent."""
    toks, ents, i = out.split("\0"), [], 0
    while i + 1 < len(toks):
        if toks[i].startswith(":"):
            f = toks[i].lstrip(":").split()
            parents = toks[i].count(":")
            if f[parents] not in ("000000", "160000"):  # gone, or a submodule: no blob to read
                ents.append((f[parents], f[2 * parents + 1], toks[i + 1]))
            i += 2
        else:
            i += 1
    return ents


def nul_list(out):
    return [p for p in out.split("\0") if p]


def engine_files(root=None):
    """The files lint --all covers: every file git tracks in `root`, or in this checkout."""
    return nul_list(git(["ls-files", "-c", "-z"], root=root))


def source_staged(root=None):
    # index: `git commit PATH` hands its hook a temporary one that holds PATH alone, and pre-commit names the root
    return [("", p, ("blob", sha)) for _, sha, p in raw_entries(git(["diff", "--cached", "--raw", "-z", "--no-renames"], root=root, index=True))], 0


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
                       input="\n".join(shas) + "\n", capture_output=True, text=True, env=lib.git_env(GIT_NO_REPLACE_OBJECTS="1"))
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
    revs = git(["rev-list", "--reverse", "--parents"] + args, root=root, input=stdin).splitlines()
    items = []
    for c, *parents in (r.split() for r in revs):
        tag = c[:7]
        items.append((tag, "(message)", ("bytes", git(["log", "-1", "--format=%B", c], binary=True, root=root))))
        # Of a merge, what it adds itself and not what came clean from a parent: git makes a merge of two again and compares. A merge of more
        # it does not make again: there, the files that differ from every parent.
        how = (["show", "--remerge-diff", "--format=", "--no-show-signature", "--no-abbrev"] if len(parents) == 2 else
               ["diff-tree", "-c", "-r", "--no-commit-id", "--root"])
        for _, sha, p in raw_entries(git(how + ["--raw", "-z", "--no-renames", c], root=root)):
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


def source_issue(path):
    """The text of an issue as it is: a line that starts with `#` is a heading there, not a comment git drops."""
    data = read(("file", path))
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = "\0"
    if "\0" in text:  # UTF-16 without a byte order mark can be valid UTF-8
        raise CheckError("%s is not UTF-8 text, so it was not checked" % path)
    if not text.strip():
        raise CheckError("%s is empty, so nothing was checked" % path)
    return [("", "(issue)", ("bytes", data))], 0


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
    is read from the folder a hook runs in, so a linked worktree whose branch has no githooks/ (the docs branch's `.apex/`) ran no
    hook at all, and a path to another folder runs another checkout's. A linked worktree of the repository expects the main
    checkout's folder, where `plasma init` wrote it into the shared config. SKIP (NOT RUN, NOT ARMED) outside a git repository."""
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
                      "run plasma init, which sets it to %s" % (why, want))


def cmd_lint(a):
    try:
        # --root: another repository's files and commits, scanned with this checkout's two lists.
        root = os.path.abspath(a.root) if a.root else None
        if root and not os.path.isdir(root):
            raise CheckError("--root %s is not a directory" % a.root)
        deny = load_deny(lib.ROOT)
        if a.issue is not None and deny is None:
            raise CheckError(lib.NOT_ARMED + "no private list (%s), so the issue text was not checked" % DENY)
        if a.staged:
            items, ncommits = source_staged(root)
        elif a.all:
            items, ncommits = source_all(root)
        elif a.message:
            items, ncommits = source_message(a.message)
        elif a.issue is not None:
            items, ncommits = source_issue(a.issue)
        else:
            items, ncommits = source_range(a.range, root)
        cache, hits, bad_files = {}, [], set()
        for tag, path, src in items:
            key = (src[1], path) if src[0] == "blob" else None  # a range names one blob in many commits
            found = cache.get(key) if key else None
            if found is None:
                found = scan(path, read(src, root), deny, docs=a.docs or a.issue is not None)
                if key:
                    cache[key] = found
            label = (tag + ":" if tag else "") + path
            for n, rule, text in found:
                hits.append("FAIL %s%s [%s] %s" % (label, ":%d" % n if n else "", rule, text[:80]))
                bad_files.add(label)
    except CheckError as e:
        print("plasma lint: %s" % e, file=sys.stderr)
        return 2
    except OSError as e:
        print("plasma lint: %s" % e, file=sys.stderr)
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
