#!/usr/bin/env python3
"""A raw POSIX call outside the two system modules is refused before it lands.

forge/sysutil.py and plugins/fwx/lib/fwx/sysutil.py are where forge and fwx do what differs between Linux, Windows and macOS. This
lint reads every tracked Python file of the tree (a `.py`, or a file without one whose first line names python), except those two
modules, itself, the test files and skill-bench's task fixtures, and finds the calls that break on Windows: fcntl, pwd, killpg, os.kill(pid, 0), /proc,
signal.SIGHUP and SIGKILL, os.symlink, os.fchmod, chmod to 0600 or 0700, termios and tty, and a text-mode write (open, os.fdopen or
write_text, read over the whole call) without newline="" (CRLF on Windows); in forge/ alone, a path check by os.path.commonpath or
startswith(... os.sep) instead of sysutil.is_inside or sysutil.same (pathcmp).

Today's sites are listed in scripts/dev/posix_baseline.txt as `path kind count`. A file with more sites of a kind than its line
fails, naming each site's file and line; a line with more than the file holds fails too, asking to lower it: the baseline only
shrinks (parts 4 and 6 of phase 10 empty it, forge/launch.py stays until profiles are ported). Looking at zero files fails.

Usage: posix_calls.py --all [--root DIR] [--baseline FILE] [--write-baseline]
Exit 0 every site is in the baseline, 1 a site beyond it, a baseline line too high, or nothing looked at; 2 a usage error.
`--write-baseline` writes today's counts to the baseline file (for a part that removed sites) and exits 0.
"""
import argparse
import collections
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
BASELINE = os.path.join(HERE, "posix_baseline.txt")

EXEMPT = {"forge/sysutil.py", "plugins/fwx/lib/fwx/sysutil.py", "scripts/dev/posix_calls.py"}
TEST = re.compile(r"(^|/)tests/|(^|/)test_[^/]*$")
FIXTURES = "benchmarks/skill-bench/tasks/"  # the repos and oracles a skill-bench task hands an agent: the exercise, not forge's code

_MODE = r"""["'](?:[wax]\+?t?|r\+t?)["']"""  # a text mode that writes
KINDS = (
    ("fcntl", re.compile(r"^\s*(?:import\s+fcntl\b|from\s+fcntl\s+import\b)")),
    ("pwd", re.compile(r"^\s*(?:import\s+pwd\b|from\s+pwd\s+import\b)")),
    ("killpg", re.compile(r"\bkillpg\s*\(")),
    ("kill0", re.compile(r"\bos\.kill\s*\((?:[^,()]|\([^()]*\))+,\s*0\s*\)")),
    ("proc", re.compile(r"""["']/proc\b""")),
    ("sighup", re.compile(r"\bsignal\.SIGHUP\b")),
    ("sigkill", re.compile(r"\bsignal\.SIGKILL\b")),
    ("symlink", re.compile(r"\bos\.symlink\s*\(")),
    ("fchmod", re.compile(r"\bos\.fchmod\s*\(")),
    ("chmod600", re.compile(r"\bchmod\s*\(.*\b0o0?[67]00\b")),
    ("termios", re.compile(r"^\s*(?:import\s+(?:[\w.]+\s*,\s*)*(?:termios|tty)\b|from\s+(?:termios|tty)\s+import\b)")),
)
# In the engine (forge/) a path check goes through sysutil.is_inside or sysutil.same: os.path.commonpath and startswith(x + os.sep)
# compare paths as strings, which is wrong where the file system is case-blind (Windows, macOS) or spells a path two ways.
PATHCMP = ("pathcmp", re.compile(r"\bos\.path\.commonpath\s*\(|\.startswith\s*\([^)]*\bos\.sep\b"))
PATHCMP_SCOPE = "forge/"
# A text-mode write is read over the whole call, which may span lines: (fd)open( ... "w" ... ) or .write_text(. Only newline=""
# or newline="\n" outside a comment keeps LF on Windows; newline=None translates like no argument.
TEXT_CALL = re.compile(r"(?:\b(?:fd)?open|\.write_text)\s*\(")
TEXT_WRITE = re.compile(r"\b(?:fd)?open\s*\((?:[^()]|\([^()]*\))*?,\s*(?:mode\s*=\s*)?" + _MODE + r"|\.write_text\s*\(")
LF_ONLY = re.compile(r"""\bnewline\s*=\s*(?:""|''|"\\n"|'\\n')""")


def tracked(root):
    """The tracked files of `root` the lint reads, relative with forward slashes."""
    r = subprocess.run(["git", "-C", root, "ls-files", "-z"], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit("posix_calls: git ls-files failed in %s: %s" % (root, r.stderr.strip()))
    out = []
    for rel in r.stdout.split("\0"):
        if not rel or rel in EXEMPT or TEST.search(rel) or rel.startswith(FIXTURES):
            continue
        if rel.endswith(".py") or ("." not in os.path.basename(rel) and _python_shebang(os.path.join(root, rel))):
            out.append(rel)
    return out


def _python_shebang(path):
    try:
        with open(path, "rb") as f:
            first = f.readline(200)
    except OSError:
        return False
    return first.startswith(b"#!") and b"python" in first


def scan(root, files):
    """{(path, kind): [(line number, text)]} of every site."""
    found = collections.defaultdict(list)
    for rel in files:
        try:
            with open(os.path.join(root, rel), encoding="utf-8", errors="replace") as f:
                lines = f.read().splitlines()
        except OSError:
            continue
        for n, line in enumerate(lines, 1):
            if line.lstrip().startswith("#"):
                continue
            for kind, rx in KINDS + ((PATHCMP,) if rel.startswith(PATHCMP_SCOPE) else ()):
                if rx.search(line):
                    found[(rel, kind)].append((n, line.strip()))
            if TEXT_CALL.search(line):
                call = _call(lines, n - 1)
                if TEXT_WRITE.search(call) and not LF_ONLY.search(call):
                    found[(rel, "textwrite")].append((n, line.strip()))
    return found


def _code(line):
    """`line` without its comment (a `#` outside a string)."""
    quote = None
    for i, c in enumerate(line):
        if quote:
            if c == quote:
                quote = None
        elif c in "'\"":
            quote = c
        elif c == "#":
            return line[:i]
    return line


def _call(lines, i, most=8):
    """The code of line `i` and the lines after it until its parentheses close (at most `most` lines), comments removed."""
    out, depth = [], 0
    for line in lines[i:i + most]:
        code = _code(line)
        out.append(code)
        depth += code.count("(") - code.count(")")
        if depth <= 0:
            break
    return " ".join(out)


def read_baseline(path):
    base = {}
    if not os.path.exists(path):
        return base
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.split("#", 1)[0].strip()
            if line:
                rel, kind, count = line.split()
                base[(rel, kind)] = int(count)
    return base


def compare(found, base):
    """The lines that make the run fail: sites beyond the baseline, baseline lines too high."""
    out = []
    for key in sorted(set(found) | set(base)):
        rel, kind = key
        have, allowed = len(found.get(key, ())), base.get(key, 0)
        if have > allowed:
            out.append("%s has %d %s site(s), the baseline allows %d; use forge/sysutil.py or plugins/fwx/lib/fwx/sysutil.py:"
                       % (rel, have, kind, allowed))
            out += ["  %s:%d: %s: %s" % (rel, n, kind, text) for n, text in found[key]]
        elif have < allowed:
            out.append("%s %s: the baseline lists %d, the file has %d: lower the line (the baseline only shrinks)"
                       % (rel, kind, allowed, have))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--all", action="store_true", required=True, help="read every tracked file")
    ap.add_argument("--root", default=ROOT)
    ap.add_argument("--baseline", default=BASELINE)
    ap.add_argument("--write-baseline", action="store_true")
    a = ap.parse_args(argv)
    files = tracked(a.root)
    found = scan(a.root, files)
    if a.write_baseline:
        with open(a.baseline, "w", encoding="utf-8", newline="") as f:
            f.write("# path kind count: the raw POSIX sites scripts/dev/posix_calls.py allows today. It only shrinks.\n")
            for (rel, kind), sites in sorted(found.items()):
                f.write("%s %s %d\n" % (rel, kind, len(sites)))
        print("posix_calls: wrote %d line(s) to %s" % (len(found), a.baseline))
        return 0
    problems = compare(found, read_baseline(a.baseline))
    for line in problems:
        print(line)
    sites = sum(len(v) for v in found.values())
    print("posix_calls: %d files looked at, %d site(s), %d problem line(s)" % (len(files), sites, len(problems)))
    if not files:
        print("FAIL: 0 files looked at: nothing proves there is no raw POSIX call")
        return 1
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
