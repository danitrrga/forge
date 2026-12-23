#!/usr/bin/env python3
"""`plasma prune` and the `orca leftovers` row of `plasma doctor`.

`plasma prune [--apply]` runs scripts/maintenance/prune_worktrees.py and returns its exit code; --apply is refused outside the installed
checkout (rule 1), which the refusal case's toy HOME names as another checkout. The row counts what the dry-run would remove without a `gh` call (a merge is judged by
local ancestry of origin/<default>), so it is fast and works offline. Every world is a toy git repository with an `origin`, worktrees
under <toy home>/orca/workspaces/<repo>/, a fake `orca` answering from a JSON fixture and a fake `gh` that logs its calls and fails.
Nothing of this machine's orca, gh, HOME or repos is read, and nothing is removed.

Seen failing first, against plasma/cli.py without the command and the row:
  FAIL plasma prune: exit 2, "plasma: error: argument cmd: invalid choice: 'prune'"
  FAIL doctor: no 'orca leftovers' row in the output
Negative controls (each put back afterwards): the row counting a branch with no commit of its own makes `fresh` a leftover ("two merged
worktrees: the count and the fix -- 3 leftover(s) ..."); --apply not passed on makes "plasma prune --apply: argv = [[...prune_worktrees.py]],
want [[..., '--apply']]" and the refusal case fail."""
import argparse
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

ROOT = sandbox.PLASMA
sys.path.insert(0, ROOT)
failures = []


def want(label, got, expected):
    if got != expected:
        failures.append("%s = %r, want %r" % (label, got, expected))


def check(label, ok, detail=""):
    if not ok:
        failures.append("%s%s" % (label, " -- " + detail if detail else ""))


FAKE_ORCA = """#!%(py)s
import json, os, sys
d = os.environ["FAKE_DIR"]
args = sys.argv[1:]
with open(os.path.join(d, "orca.log"), "a") as f:
    f.write(json.dumps(args) + "\\n")
fx = json.load(open(os.path.join(d, "fixture.json")))
key = {("worktree", "list"): "worktrees", ("repo", "list"): "repos", ("project", "setups"): "setups",
       ("project", "list"): "projects", ("terminal", "list"): "terminals", ("orchestration", "worker-list"): "workers"}.get(tuple(args[:2]))
if key is None:
    sys.stderr.write("fake orca: unexpected %%r\\n" %% (args,))
    sys.exit(2)
if key in fx.get("fail", []):
    sys.stderr.write("fake orca: %%s is down\\n" %% key)
    sys.exit(1)
print(json.dumps({"id": "x", "ok": True, "result": dict({key: fx.get(key, []), "scope": {"run": None, "source": "all"}}, **fx.get("extra", {}).get(key, {}))}))  # the scope receipt of worker-list
"""

FAKE_GH = """#!%(py)s
import json, os, sys
with open(os.path.join(os.environ["FAKE_DIR"], "gh.log"), "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\\n")
sys.stderr.write("gh: no network\\n")
sys.exit(1)
"""

GIT_ENV = dict(sandbox.GIT_ENV, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.test", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.test")


def git(cwd, *args):
    r = subprocess.run(["git", "-C", cwd] + list(args), env=dict(os.environ, **GIT_ENV), capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("git %s: %s" % (" ".join(args), r.stderr))
    return r.stdout.strip()


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def write_exe(path, text):
    if sys.platform == "win32":
        put(path + ".py", text)
        put(path + ".cmd", '@"%s" "%%~dp0%s.py" %%*\r\n' % (sys.executable, os.path.basename(path)))
        return
    put(path, text)
    os.chmod(path, 0o755)


def world(merged=2, hidden_row=False, orca_empty=False, on_default=False):
    """A toy repo with an origin; `merged` worktrees whose commit origin/main contains, `fresh` (no commit of its own), `open1` (a commit
    main lacks) and `dirty` (merged, with an untracked file). Returns the dict the cases read."""
    top = sandbox.mkdtemp("plasma-prune-")
    origin, repo = os.path.join(top, "origin.git"), os.path.join(top, "repo")
    os.makedirs(origin)
    git(origin, "init", "-q", "--bare", "-b", "main")
    os.makedirs(repo)
    git(repo, "init", "-q", "-b", "main")
    git(repo, "remote", "add", "origin", origin)
    put(os.path.join(repo, "a.txt"), "a\n")
    git(repo, "add", "a.txt")
    git(repo, "commit", "-q", "-m", "root")
    git(repo, "push", "-q", "origin", "main")
    git(repo, "remote", "set-head", "origin", "main")
    ws = os.path.join(top, "orca", "workspaces", "repo")
    names = ["merged%d" % i for i in range(merged)] + ["fresh", "open1", "dirty"]
    wt = {}
    for n in names:
        wt[n] = os.path.join(ws, n)
        git(repo, "worktree", "add", "-q", "-b", "feat/" + n, wt[n])
        if n not in ("fresh",):
            put(os.path.join(wt[n], n + ".txt"), n + "\n")
            git(wt[n], "add", n + ".txt")
            git(wt[n], "commit", "-q", "-m", n)
    for n in names:
        if n.startswith("merged") or n == "dirty":
            git(repo, "merge", "-q", "--no-edit", "feat/" + n)
    git(repo, "push", "-q", "origin", "main")
    put(os.path.join(wt["dirty"], "scratch.txt"), "work\n")
    rows = [{"id": "r::main", "path": repo, "isMainWorktree": True, "branch": "refs/heads/main"}]
    rows += [{"id": "r::" + n, "path": p, "isMainWorktree": False, "branch": "refs/heads/feat/" + n} for n, p in wt.items()]
    if on_default:  # a clean linked worktree on the default branch itself (the main checkout stepped off it): at origin/main, never a merged feature branch
        git(repo, "checkout", "-q", "--detach")
        wt["onmain"] = os.path.join(ws, "onmain")
        git(repo, "worktree", "add", "-q", wt["onmain"], "main")
        rows.append({"id": "r::onmain", "path": wt["onmain"], "isMainWorktree": False, "branch": "refs/heads/main"})
    repos = [{"id": "r1", "path": repo, "displayName": "repo", "kind": "git"}]
    fixture = {"worktrees": [] if orca_empty else rows, "repos": repos}
    if hidden_row:
        gone = os.path.join(top, "tmp", "apex-live-abc", "toy-repo")
        fixture["repos"].append({"id": "t1", "path": gone, "displayName": "toy-repo", "kind": "git", "hiddenAt": 1})
        fixture["setups"] = [{"id": "t1", "projectId": "repo:t1", "repoId": "t1", "path": gone, "setupMethod": "legacy-repo"}]
        fixture["projects"] = [{"id": "repo:t1", "sourceRepoIds": ["t1"]}]
    fake = os.path.join(top, "fake")
    write_exe(os.path.join(fake, "orca"), FAKE_ORCA % {"py": sys.executable})
    write_exe(os.path.join(fake, "gh"), FAKE_GH % {"py": sys.executable})
    put(os.path.join(fake, "fixture.json"), json.dumps(fixture))
    return {"top": top, "fake": fake, "repo": repo, "wt": wt}


def env_of(w, path=None, orca_mode=False):
    env = dict(os.environ, **GIT_ENV)
    env.update(HOME=w["top"], USERPROFILE=w["top"], FAKE_DIR=w["fake"], PYTHONIOENCODING="utf-8")
    env["PATH"] = path if path is not None else w["fake"] + os.pathsep + os.environ.get("PATH", "")
    for var in ("PRUNE_WORKTREES_TEST", "PRUNE_WORKTREES_PROC", "PRUNE_WORKTREES_PLATFORM"):
        env.pop(var, None)
    if orca_mode:  # what Windows and macOS do natively: Orca says what is in use, not /proc
        env.update(PRUNE_WORKTREES_TEST="1", PRUNE_WORKTREES_PLATFORM="win32")
    return env


def calls(w, name):
    p = os.path.join(w["fake"], name)
    if not os.path.exists(p):
        return []
    with open(p) as fh:
        return [json.loads(line) for line in fh if line.strip()]


ROW = ("import json, sys\nsys.path.insert(0, %r)\nfrom plasma import cli\nr = cli.orca_leftovers_row()\n"
       "print(json.dumps([r.level, r.name, r.detail]))\n" % ROOT)


def row(w, path=None, orca_mode=False):
    """(level, name, detail) the row answers in a fresh process with the toy HOME and PATH; ('raised', stderr tail, '') when it does not."""
    r = subprocess.run([sys.executable, "-c", ROW], env=env_of(w, path, orca_mode), capture_output=True, text=True, timeout=120, cwd=w["top"])
    if r.returncode:
        return ("raised", r.stderr.strip().splitlines()[-1:] or [""], "")
    return tuple(json.loads(r.stdout.strip().splitlines()[-1]))


def run_plasma(w, *args):
    r = subprocess.run([sys.executable, os.path.join(ROOT, "bin", "plasma")] + list(args), env=env_of(w), capture_output=True, text=True,
                       timeout=120, cwd=w["top"])
    return r.returncode, r.stdout, r.stderr


# -- plasma prune ----------------------------------------------------------------------------------------------------------
# The dry run reaches the script (a toy world: two merged worktrees by gh's word are not asked of this fake gh, which fails, so each is
# `keep ...: gh pr list ... failed`), and says how many worktrees it looked at: the count is the world's.
w = world()
code, out, err = run_plasma(w, "prune")
want("plasma prune: exit code with a gh that fails every call", code, 0)
check("plasma prune: the script's summary reaches the output", "looked at 6 worktree(s): 0 to remove, 6 kept" in out, "stdout=%r stderr=%r" % (out[-300:], err[-300:]))
# --apply from a checkout that is not the installed one is refused by lib.may_write: exit 1, orca never called. The toy HOME's
# settings.json names another checkout, so the refusal is the world's and not the machine's: a self-contained copy under a toy HOME
# that names none may write (prune_worktrees.py's docstring), and a plain clone on a Linux or macOS machine with no plasma installed
# exited 0 here and called orca (DTC-312: "exit code = 0, want 1", seen on macOS CI and in a plain clone in WSL).
w2 = world()
other = os.path.join(w2["top"], "other-plasma")
put(os.path.join(other, "bin", "plasma"), "")
sandbox.installed_settings(w2["top"], other)
code, out, err = run_plasma(w2, "prune", "--apply")
want("plasma prune --apply outside the installed checkout: exit code", code, 1)
want("plasma prune --apply refused: orca calls", calls(w2, "orca.log"), [])

# The command hands over its flag and the script's exit code, whatever it is.
from plasma import cli, lib  # noqa: E402

if not hasattr(cli, "cmd_prune"):
    failures.append("plasma prune: cli has no cmd_prune")
else:
    for apply, code_in in ((False, 0), (True, 1), (False, 77)):
        seen = []
        real_run = lib.run
        lib.run = lambda argv, **kw: (seen.append(argv), subprocess.CompletedProcess(argv, code_in))[1]
        try:
            got = cli.cmd_prune(argparse.Namespace(apply=apply))
        finally:
            lib.run = real_run
        want("plasma prune%s: argv" % (" --apply" if apply else ""), seen, [["scripts/maintenance/prune_worktrees.py"] + (["--apply"] if apply else [])])
        want("plasma prune%s: the script's exit code %d is the command's" % (" --apply" if apply else "", code_in), got, code_in)
    parsed = cli.build_parser().parse_args(["prune", "--apply"])
    check("the parser has `prune --apply`", getattr(parsed, "apply", None) is True and parsed.fn is cli.cmd_prune)

# -- the `orca leftovers` row ---------------------------------------------------------------------------------------------
w = world(merged=2)
lvl, name, detail = row(w)
want("two merged worktrees: level and name", (lvl, name), ("WARN", "orca leftovers"))
check("two merged worktrees: the count and the fix", detail.startswith("2 leftover(s) plasma prune would remove: run plasma prune"), detail)
want("the row made no gh call", calls(w, "gh.log"), [])
check("the row asked orca for the worktrees", ["worktree", "list", "--json"] in calls(w, "orca.log"))
check("the row removed nothing", all(a[:2] != ["worktree", "rm"] for a in calls(w, "orca.log")))

w = world(merged=0)  # main, fresh, open1, and dirty (merged but with an untracked file): nothing to remove
lvl, name, detail = row(w)
want("a clean world", (lvl, name, detail), ("PASS", "orca leftovers", "looked at 4 worktree(s) and 0 hidden row(s), none to remove"))

# Seen failing first (the offline merge test took the default branch's own worktree for a merged branch):
#   FAIL a clean worktree on the default branch itself is not a leftover -- got WARN '1 leftover(s) plasma prune would remove: ...'
w = world(merged=0, on_default=True)
lvl, name, detail = row(w)
check("a clean worktree on the default branch itself is not a leftover", lvl == "PASS" and "looked at 5 worktree(s)" in detail, "%s %s" % (lvl, detail))

w = world(merged=1, hidden_row=True)
lvl, name, detail = row(w)
check("one merged worktree and one hidden throwaway row: 2 leftovers", lvl == "WARN" and detail.startswith("2 leftover(s) plasma prune would remove"),
      "%s %s" % (lvl, detail))

w = world(merged=2)
empty = os.path.join(w["top"], "empty")
os.makedirs(empty)
lvl, name, detail = row(w, path=empty)
want("no orca on PATH: level", lvl, "SKIP")
check("no orca on PATH: says NOT RUN, NOT ARMED", detail == "NOT RUN, NOT ARMED: orca is not on PATH", detail)

w = world(orca_empty=True)
lvl, name, detail = row(w)
want("orca lists zero worktrees: level", lvl, "FAIL")
check("orca lists zero worktrees: says why", "0 worktrees" in detail, detail)

# Where Orca says what is in use (Windows, macOS), a question it cannot answer is not a pass: every worktree would be kept, and "none to remove" would be false.
# Seen failing first: FAIL terminal list fails: level PASS, want SKIP (got "looked at 4 worktree(s) and 0 hidden row(s), none to remove")
w = world(merged=2)
lvl, name, detail = row(w, orca_mode=True)
want("orca mode, everything answers: level", lvl, "WARN")  # negative control: the world has leftovers when Orca can say
for label, fixture in (("terminal list fails", {"fail": ["terminals"]}),
                       ("worker list fails", {"fail": ["workers"]}),
                       ("terminal list is cut short", {"extra": {"terminals": {"truncated": True, "totalCount": 9}}}),
                       ("worktree list holds no entry that is a mapping", {"worktrees": ["x", 3]})):
    w = world(merged=2)
    fx_path = os.path.join(w["fake"], "fixture.json")
    with open(fx_path) as fh:
        fx = json.load(fh)
    fx.update(fixture)
    put(fx_path, json.dumps(fx))
    lvl, name, detail = row(w, orca_mode=True)
    want("%s: level" % label, lvl, "SKIP")
    check("%s: says NOT RUN, NOT ARMED and why" % label, detail.startswith("NOT RUN, NOT ARMED: ") and len(detail) > len("NOT RUN, NOT ARMED: "), detail)

# The row is in the doctor's list, after the machine rows.
check("cli.CHECKS has the orca leftovers row", any(n == "orca leftovers" for n, _, _ in cli.CHECKS))

if failures:
    for f in failures:
        print("FAIL " + f)
    sys.exit(1)
print("OK: plasma prune (dry-run, refused apply, flag and exit code) and the orca leftovers row (WARN, PASS, hidden row, SKIP, FAIL)")
