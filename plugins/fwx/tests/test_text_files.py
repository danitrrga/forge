#!/usr/bin/env python3
"""The `-file` twin of every fwx option that carries free text (lib/fwx/textopts.py): `--why-file PATH`, or `-` for stdin.

Free text pasted into a double-quoted `--why "..."` is run by the shell when it holds a backtick or `$(...)`. Each command
family below is run through `bin/fwx` on a toy repo with a text that holds a backtick, `$(touch PWNED)` and a double quote, given
by the twin (from a file, and from stdin): the text must land byte for byte in the written row (or the printed result) and no
PWNED file may appear. Giving both the option and its twin is exit 2 with one line on stderr. The control that PWNED is a real
tripwire: the same text pasted into a double-quoted argument of `sh -c` does create it.

Seen red before textopts.py existed (every `-file` option was an unknown option; FAIL lines in every family, the first of each shown):
  FAIL: stage --why-file FILE: exit 0: got (2, 'usage: fwx stage <dir> <stage> [--why TEXT]\\n'), want (0, '')
  FAIL: rounds --use-file FILE: exit 0: got (2, '', 'usage: fwx rounds <dir> [--use "<motive>" | --reset "<motive>"]\\n'), want (0, 'rounds 1/3', '')
  FAIL: decision new --decision-file/--why-file/--source-file/--rejected-file: exit 0: got (2, '', 'fwx decision new: the following arguments are required: --decision, --why (fwx decision new --help)\\n'), want (0, 'D1', '')
  FAIL: wave fix --why-file FILE: exit 0: got (2, 'usage: fwx wave fix --part-dir D --why TEXT [--run R]'), want (0, 'rounds 1/3')
  FAIL: wave report --line and --line-file: one line on stderr naming both options: 'usage: fwx wave report ...\\n'
Controls, each seen red on textopts.py with one line changed (51 checks on the good code):
  - the trailing newline is kept (5 failed):
      FAIL: wave fix --why-file FILE: the result: got 'a `b` $(touch PWNED) "c" -d\\n', want 'a `b` $(touch PWNED) "c" -d'
  - the option and its twin are both accepted (6 failed):
      FAIL: decision --decision and --decision-file: exit 2: got 0, want 2
  - two options read stdin (3 failed):
      FAIL: decision --why-file - --source-file -: exit 2 (stdin is one option's): got 0, want 2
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


def pwned(where):
    return [p for p in os.listdir(where) if p == "PWNED"] + [p for p in os.listdir(repo) if p == "PWNED"]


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


# ---- the tripwire is real ---------------------------------------------------------------------------------------------
import subprocess  # noqa: E402
box = helpers.mkdtemp("fwx-tripwire-")
subprocess.run(["sh", "-c", 'echo "%s" > /dev/null' % TEXT], cwd=box, capture_output=True)
s.ok("control: the same text in a double-quoted shell argument creates PWNED", os.path.exists(os.path.join(box, "PWNED")))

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
s.eq("stage: no PWNED", pwned(repo), [])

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
s.eq("rounds: no PWNED", pwned(repo), [])

# ---- fwx decision new -------------------------------------------------------------------------------------------------
dp = phase("04-d")
files = {k: tmpfile(v + "\n") for k, v in (("decision", "d " + TEXT), ("why", "w " + TEXT), ("source", "s " + TEXT), ("rejected", "r " + TEXT))}
r = helpers.fwx(repo, "decision", "new", "--phase", dp, "--support", "chosen", "--decision-file", files["decision"],
                "--why-file", files["why"], "--source-file", files["source"], "--rejected-file", files["rejected"])
s.eq("decision new --decision-file/--why-file/--source-file/--rejected-file: exit 0", (r.returncode, r.stdout.strip(), r.stderr), (0, "D1", ""))
got = state.read_rows(os.path.join(dp, "decisions.tsv"))
s.eq("decision new from files: the row", [(x["decision"], x["why"], x["source"], x["rejected"]) for x in got],
     [("d " + TEXT, "w " + TEXT, "s " + TEXT, "r " + TEXT)])
r = helpers.fwx(repo, "decision", "new", "--phase", dp, "--support", "chosen", "--decision", "plain", "--why-file", "-", input=DASH)
s.eq("decision new --why-file - (a text starting with a dash): exit 0", (r.returncode, r.stdout.strip(), r.stderr), (0, "D2", ""))
r2 = helpers.fwx(repo, "decision", "new", "--phase", dp, "--support", "chosen", "--decision", "plain", "--why=" + DASH)
s.eq("decision new --why=TEXT (the same text inline, for the comparison): exit 0", (r2.returncode, r2.stderr), (0, ""))
two = [(x["decision"], x["why"]) for x in state.read_rows(os.path.join(dp, "decisions.tsv"))][1:]
s.eq("decision new --why-file -: the row is the one the same text inline makes", two[0], two[1])
s.ok("decision new --why-file -: the row holds the text", DASH in two[0][1], repr(two[0]))
r = helpers.fwx(repo, "decision", "new", "--phase", dp, "--support", "chosen", "--decision", "x", "--decision-file", files["decision"], "--why", "w")
one_line("decision --decision and --decision-file", r)
r = helpers.fwx(repo, "decision", "new", "--phase", dp, "--support", "chosen", "--decision", "x", "--why", "w", "--source", "a", "--source-file", files["source"])
one_line("decision --source and --source-file", r)
r = helpers.fwx(repo, "decision", "new", "--phase", dp, "--support", "chosen", "--decision", "x", "--why-file", "-", "--source-file", "-", input="t")
s.eq("decision --why-file - --source-file -: exit 2 (stdin is one option's)", r.returncode, 2)
s.ok("decision --why-file - --source-file -: one line", len(r.stderr.strip().splitlines()) == 1 and "stdin" in r.stderr, repr(r.stderr))
s.eq("decision: the file holds three rows", len(state.read_rows(os.path.join(dp, "decisions.tsv"))), 3)
s.eq("decision: no PWNED", pwned(repo), [])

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
s.eq("wave fix: no PWNED", pwned(repo), [])

# ---- fwx wave report --line-file, wave findings --report-file / --verdicts-file ---------------------------------------------
# The line is an agent's reply (JSON in real use); a text that is not JSON is judged a missing report, and its text is not run.
r = helpers.fwx(repo, "wave", "report", "--part-dir", part, "--run", "r1", "--unit", "u1", "--plane", "session", "--line-file", tmpfile(TEXT + "\n"))
s.eq("wave report --line-file FILE: the line is read and judged, not a usage error",
     (r.returncode, "missing or is not one" in r.stdout, r.stderr), (0, True, ""))
r = helpers.fwx(repo, "wave", "findings", "--run", "r1", "--verdicts-file", tmpfile(TEXT + "\n"))
s.ok("wave findings --verdicts-file FILE: past the usage check, the run has no pass to read", r.returncode == 2 and "no review pass" in r.stderr, r.stderr)
r = helpers.fwx(repo, "wave", "findings", "--run", "r1", "--report-file", tmpfile(TEXT + "\n"))
s.ok("wave findings --report-file FILE: past the usage check, the run has no review call", r.returncode == 2 and "no `fwx wave review` call" in r.stderr, r.stderr)
r = helpers.fwx(repo, "wave", "report", "--part-dir", part, "--run", "r1", "--unit", "u1", "--plane", "session", "--line", "x", "--line-file", tmpfile("y"))
one_line("wave report --line and --line-file", r)
r = helpers.fwx(repo, "wave", "findings", "--run", "r1", "--verdicts", "x", "--verdicts-file", tmpfile("y"))
one_line("wave findings --verdicts and --verdicts-file", r)
r = helpers.fwx(repo, "wave", "findings", "--run", "r1", "--report", "x", "--report-file", tmpfile("y"))
one_line("wave findings --report and --report-file", r)
s.eq("wave report/findings: no PWNED", pwned(repo), [])

s.done()
