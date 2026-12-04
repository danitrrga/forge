#!/usr/bin/env python3
"""The `-file` twin of every fwx option that carries free text (lib/fwx/textopts.py): `--why-file PATH`, or `-` for stdin.

Free text pasted into a double-quoted `--why "..."` is run by the shell when it holds a backtick or `$(...)`: in `sh -c 'echo "a $(touch PWNED)"'`
the file PWNED is made. These tests call `bin/fwx` with an argv list and no shell, so what they can show is the other half: a text with a
backtick, `$(touch PWNED)` and a double quote, given by the twin from a file and from stdin, lands as written in the row (or the printed
result) of each family (stage, rounds, wave fix). Giving both the option and its twin is exit 2 with one line on stderr.

Seen red before textopts.py existed (every `-file` option was an unknown option; FAIL lines in every family, the first of each shown):
  FAIL: stage --why-file FILE: exit 0: got (2, 'usage: fwx stage <dir> <stage> [--why TEXT]\\n'), want (0, '')
  FAIL: rounds --use-file FILE: exit 0: got (2, '', 'usage: fwx rounds <dir> [--use "<motive>" | --reset "<motive>"]\\n'), want (0, 'rounds 1/3', '')
  FAIL: wave fix --why-file FILE: exit 0: got (2, 'usage: fwx wave fix --part-dir D --why TEXT [--run R]'), want (0, 'rounds 1/3')
Controls, each seen red on textopts.py with one line changed:
  - the trailing newline is kept:
      FAIL: wave fix --why-file FILE: the result: got 'a `b` $(touch PWNED) "c" -d\\n', want 'a `b` $(touch PWNED) "c" -d'
  - the option and its twin are both accepted:
      FAIL: rounds --use and --use-file: exit 2: got 0, want 2
  - two options read stdin:
      FAIL: rounds --use-file - --reset-file -: exit 2 (stdin is one option's): got 0, want 2
  - a BOM and a CRLF are kept (the section "a file from Windows or an editor with a BOM" below has the lines)
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

ROOT = helpers.ROOT
sys.path.insert(0, os.path.join(ROOT, "lib"))
s = helpers.Suite()
from fwx import state  # noqa: E402

TEXT = 'a `b` $(touch PWNED) "c" -d'  # a leading-dash word inside, and a quote
DASH = '-x `y` $(touch PWNED) "z"'    # the whole text starts with a dash: an option parser must not take it for an option
repo = helpers.toy_repo({"README": "toy\n", ".gitignore": ".fwx/\n", ".claude/fwx.json": '{"schema": 1}\n'})
_n = [0]




def tmpfile(text):
    _n[0] += 1
    p = helpers.write(repo, ".tmp-text-%d" % _n[0], text)
    return p if isinstance(p, str) else os.path.join(repo, ".tmp-text-%d" % _n[0])


def phase(slug):
    d = os.path.join(repo, ".fwx", "milestones", "v1", "phases", slug)
    os.makedirs(d)
    return d


def rows(d, kind=None):
    return [r for r in state.read_rows(state.phase_paths(d)["audit"]) if kind is None or r["kind"] == kind]


def one_line(label, r):
    s.eq("%s: exit 2" % label, r.returncode, 2)
    s.ok("%s: one line on stderr naming both options" % label,
         len(r.stderr.strip().splitlines()) == 1 and "exclude each other" in r.stderr, repr(r.stderr))


# ---- fwx stage --why-file ---------------------------------------------------------------------------------------------
st1, st2, st3 = phase("01-a"), phase("02-b"), phase("03-c")
r = helpers.fwx(repo, "stage", st1, "premortem", "--why-file", tmpfile(TEXT + "\n"))
s.eq("stage --why-file FILE: exit 0", (r.returncode, r.stderr), (0, ""))
s.eq("stage --why-file FILE: the row (one trailing newline dropped, the rest as written)",
     [(x["kind"], x["detail"]) for x in rows(st1)], [("stage", "premortem " + TEXT)])
r = helpers.fwx(repo, "stage", st2, "premortem", "--why-file", "-", input=TEXT + "\n")
s.eq("stage --why-file -: exit 0", (r.returncode, r.stderr), (0, ""))
s.eq("stage --why-file -: the row", [x["detail"] for x in rows(st2)], ["premortem " + TEXT])
r = helpers.fwx(repo, "stage", st3, "premortem", "--why", "x", "--why-file", tmpfile("y"))
one_line("stage --why and --why-file", r)
s.eq("stage --why and --why-file: no row written", rows(st3), [])
r = helpers.fwx(repo, "stage", st3, "premortem", "--why-file", os.path.join(repo, "nowhere"))
s.eq("stage --why-file of a missing file: exit 2", r.returncode, 2)
s.ok("stage --why-file of a missing file: one line", len(r.stderr.strip().splitlines()) == 1 and "cannot read" in r.stderr, repr(r.stderr))

# ---- fwx rounds --use-file / --reset-file -----------------------------------------------------------------------------
job = os.path.join(repo, ".fwx", "factory", "KEY-1")
os.makedirs(job)
r = helpers.fwx(repo, "rounds", job, "--use-file", tmpfile(TEXT + "\n"))
s.eq("rounds --use-file FILE: exit 0", (r.returncode, r.stdout.strip(), r.stderr), (0, "rounds 1/3", ""))
r = helpers.fwx(repo, "rounds", job, "--reset-file", "-", input=DASH + "\n")
s.eq("rounds --reset-file - (a text starting with a dash): exit 0", (r.returncode, r.stdout.strip(), r.stderr), (0, "rounds 0/3", ""))
s.eq("rounds: the rows", [x["detail"] for x in rows(job, "round")], ["use " + TEXT, "reset " + DASH])
r = helpers.fwx(repo, "rounds", job, "--use", "x", "--use-file", tmpfile("y"))
one_line("rounds --use and --use-file", r)
r = helpers.fwx(repo, "rounds", job, "--use-file", tmpfile("y"), "--reset-file", tmpfile("z"))
s.eq("rounds --use-file and --reset-file together: exit 2 (they exclude each other)", r.returncode, 2)
r = helpers.fwx(repo, "rounds", job, "--use-file", tmpfile("\n"))
s.eq("rounds --use-file of an empty text: exit 2 (a motive is needed)", r.returncode, 2)
s.eq("rounds: the rows are still two", len(rows(job, "round")), 2)

# Two options that both read stdin: stdin is one option's (the check moved here from `decision new`, which is gone; `rounds` has two text options).
r = helpers.fwx(repo, "rounds", job, "--use-file", "-", "--reset-file", "-", input="t")
s.eq("rounds --use-file - --reset-file -: exit 2 (stdin is one option's)", r.returncode, 2)
s.ok("rounds --use-file - --reset-file -: one line", len(r.stderr.strip().splitlines()) == 1 and "stdin" in r.stderr, repr(r.stderr))
s.eq("rounds: the rows are still two after both", len(rows(job, "round")), 2)

# ---- fwx wave fix --why-file ------------------------------------------------------------------------------------------
part = phase("05-e")
r = helpers.fwx(repo, "wave", "fix", "--part-dir", part, "--why-file", tmpfile(TEXT + "\n"))
s.eq("wave fix --why-file FILE: exit 0", (r.returncode, r.stderr.strip()), (0, "rounds 1/3"))
s.eq("wave fix --why-file FILE: the result", json.loads(r.stdout).get("why") if r.stdout.strip() else None, TEXT)
s.eq("wave fix --why-file FILE: the round row", [x["detail"] for x in rows(part, "round")], ["use " + TEXT])
r = helpers.fwx(repo, "wave", "fix", "--part-dir", part, "--why-file", "-", input=DASH + "\n\n")
s.eq("wave fix --why-file - (a text starting with a dash, two newlines): only one newline dropped",
     json.loads(r.stdout).get("why") if r.stdout.strip() else None, DASH + "\n")
r = helpers.fwx(repo, "wave", "fix", "--part-dir", part, "--why", "x", "--why-file", tmpfile("y"))
one_line("wave fix --why and --why-file", r)

# ---- a file from Windows or an editor with a BOM ---------------------------------------------------------------------------
# A CRLF file and a file that starts with a BOM land without the `\r` and without the BOM. Seen red before the helper read `utf-8-sig`
# and took `\r?\n` off the end:
#   FAIL: wave fix --why-file of a CRLF file: the result: got 'a `b` $(touch PWNED) "c" -d\r', want 'a `b` $(touch PWNED) "c" -d'
#   FAIL: wave fix --why-file of a BOM file: the result: got '\ufeffa `b` $(touch PWNED) "c" -d', want 'a `b` $(touch PWNED) "c" -d'
for label, raw in (("a CRLF file", (TEXT + "\r\n").encode()), ("a BOM file", b"\xef\xbb\xbf" + TEXT.encode() + b"\n")):
    _n[0] += 1
    fp = os.path.join(repo, ".tmp-bytes-%d" % _n[0])
    with open(fp, "wb") as fh:
        fh.write(raw)
    r = helpers.fwx(repo, "wave", "fix", "--part-dir", part, "--why-file", fp)
    s.eq("wave fix --why-file of %s: the result" % label, json.loads(r.stdout).get("why") if r.stdout.strip() else None, TEXT)
r = helpers.fwx(repo, "wave", "fix", "--part-dir", part, "--why-file", "-", input=(TEXT + "\r\n").encode().decode())
s.eq("wave fix --why-file - of a CRLF text: the result", json.loads(r.stdout).get("why") if r.stdout.strip() else None, TEXT)

# ---- a text over 1 MiB ------------------------------------------------------------------------------------------------
# The helper read the whole file or stdin into memory. Exactly 1 MiB is read; one byte more is exit 2 with one line. Seen red before the cap:
#   FAIL: stage --why-file of 1 MiB + 1 byte (a file): exit 2 and one line: got (0, []), want (2, ['fwx stage: text over 1 MiB'])   (and the same for stdin)
MIB = 1024 * 1024
_big = [0]
for label, n in (("1 MiB", MIB), ("1 MiB + 1 byte", MIB + 1)):
    fp = tmpfile("a" * n)
    _big[0] += 2
    r = helpers.fwx(repo, "stage", phase("%02d-big" % _big[0]), "premortem", "--why-file", fp)
    r2 = helpers.fwx(repo, "stage", phase("%02d-big" % (_big[0] + 1)), "premortem", "--why-file", "-", input="a" * n)
    for how, res in (("a file", r), ("stdin", r2)):
        if n <= MIB:
            s.eq("stage --why-file of %s (%s): exit 0" % (label, how), (res.returncode, res.stderr), (0, ""))
        else:
            s.eq("stage --why-file of %s (%s): exit 2 and one line" % (label, how),
                 (res.returncode, res.stderr.strip().splitlines()), (2, ["fwx stage: text over 1 MiB"]))

s.done()
