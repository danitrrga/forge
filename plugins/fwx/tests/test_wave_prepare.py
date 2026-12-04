#!/usr/bin/env python3
"""`fwx wave new` and `fwx base` (3.4 U2): lib/fwx/commands/wave.py, lib/fwx/execute/prepare.py, base.py.

The run builds toy repos (tests/helpers.py `toy_repo`, with a linked worktree on the phase branch as the session has) and
asks the command through `bin/fwx`. The user's Claude Code folder is a toy one (`CLAUDE_CONFIG_DIR`), so no real setting
reaches a case. Nothing here reads the real HOME, the real configuration or a real project.

Seen red before the code existed (python3 tests/test_wave_prepare.py, first lines; `fwx wave` was not a command):
  FAIL: prepare, the base case: exit: got (2, "fwx: unknown command: wave\n\nusage: fwx <command> [args]\n\ncommands:\n  budget ...
  FAIL: prepare, the base case: stdout is the args: got <not JSON: ''>, want an object
  FAIL: args: run: got None, want '01-alpha-fe27f07-1'

Red before `--from gate` existed (3.4 align):
  FAIL: from gate: exit: got (2, 'usage: fwx wave new --part-dir D --plane session|factory --branch W [--unattended] [--security] [--fix F] [--revert IDS] [--control-findings F]'), want (0, '')
  FAIL: run_dir: a normal run has from null and run_dir above its briefs: got (None, '.../.git/fwx/runs/01-alpha-b93c090-1'), want (None, None)

Red before `fwx scratch new` existed (3.4 U8 fix, F2; `case_scratch`):
  FAIL: scratch: exit, stderr: got (2, 'usage: fwx wave <prepare|check-base|integrate|fix-round|revert|cleanup|summary> ...\n'), want (0, '')
  FAIL: scratch: with a report and a TMPDIR file in it the worktree is clean: got '?? .fwx-agent/\n', want ''
Controls added: the folder not ignored, the folder under `.git`.

Red before `prepare` read a subphase's postmortem.md from the phase folder (the post-mortem step writes it there; the contract
keeps a subphase's own plan.md, state.md, report and audit.tsv only; `case_subphase`; the toy post-mortem is written where
`fwx plan brief <phase> postmortem` says, not where the reader looks):
  FAIL: subphase: exit: got (2, 'fwx wave new: .../phases/03-alpha/03.1-beta/postmortem.md: file: cannot be read (No such file or directory)'), want (0, '')
  FAIL: subphase security: exit: got (2, 'fwx wave new: .../phases/03-alpha/03.1-beta/postmortem.md: file: cannot be read ...
Control: a subphase with no postmortem.md anywhere is still refused, and the refusal names the phase's file.

Red before `wave new` recorded its green base and kept a timeout apart from a red check (DTC-77; `case_base_reuse`, `case_base_timeout`;
the second shortened the limit of `run_check` through its default argument (since DTC-113 it sets the project's `check_timeout_s`), which is what made it a red base: `...=none`, `timed out after 1 s`):
  FAIL: reuse: a second wave new on the same base runs no check: got (0, 2), want (0, 1)
  FAIL: reuse: a record of other checks on the same sha stands in for nothing: the checks run again: got (0, 4), want (0, 3)
  FAIL: timeout: a base check that outlives its limit is NOT RUN, exit 77, nothing on stdout: got (1, '{"status": "needs-owner", "reason": "base b80b4d9d is red: ...python3 -c \'import time; time.sleep(30)\'=none", ...')

Red before a small plan could skip the post-mortem (08.3 T31; `case_small_plan`), on 6e4e54c, then with plan.md's `security_review` accepted
and `prepare` still loading postmortem.md:
  FAIL: small, no postmortem, security_review true: exit: got (2, 'fwx wave new: plan.md: security_review: unknown field'), want (0, '')
  FAIL: small, no postmortem, security_review true: exit: got (2, 'fwx wave new: .../phases/01-alpha/postmortem.md: file: cannot be read (No such file or directory)'), want (0, '')
Controls added (a normal plan may skip it; a missing key defaults to false; the planner's value ignored; a protected path does not force the review).

Controls: each case also runs on a copy of bin/ and lib/ with one line of the code changed (`MUTANTS` below, each line must
be in the file exactly once), and must fail with the text in `MUTANTS`; the good code passes first (188 checks). The first FAIL
line of each, seen red:
  clash not marked:        FAIL: clash: wave 1 serial=False, want True: got False, want True
  red base not run:        FAIL: red base: prepare exit 0 on a red base: got 0, want 1
  ignored file allowed:    FAIL: ignored: prepare exit 0 with ignored config/forge.json: got 0, want 2
  default branch allowed:  FAIL: default branch: exit: got 0, want 2
  baseRef not read:        FAIL: baseRef absent: prepare exit 0 with baseRef absent: got 0, want 2
  baseRef not from user:   FAIL: baseRef from the user's settings: exit: got 2, want 0
  unattended never set:    FAIL: unattended: factory args.unattended False, want True: got False, want True
  done from every branch:  FAIL: done: a trailer on another branch is not done: got ['T1', 'T3'], want ['T1']
  checks of the checkout:  FAIL: from a worktree: exit: got (2, 'fwx wave new: no checks defined: ...'), want (0, '')
  subphase as a phase:     FAIL: subphase: context.md is the parent's: got '.../03-alpha/03.1-beta/context.md', want '.../03-alpha/context.md'
  check-base by merge-base: FAIL: check-base: an ancestor of HEAD is another base: exit 0, want 42: got 0, want 42
  check-base, main checkout: FAIL: check-base: the main checkout: exit 0, want 42: got 0, want 42
"""
import fcntl
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, os.path.join(helpers.ROOT, "lib"))
from fwx import state  # noqa: E402

ROOT = helpers.ROOT
s = helpers.Suite()
PHASE = "01-alpha"
CRIT = [{"id": "C1", "text": "it works", "measure": "m1"}, {"id": "C2", "text": "it is tested", "measure": "m2"}]


def runner(root):
    def run(cwd, *args, env=None):
        return subprocess.run([sys.executable, os.path.join(root, "bin", "fwx")] + list(args), cwd=cwd,
                              env=helpers.clean_env(**(env or {})), capture_output=True, text=True)
    run.root = root  # the tree a mutant control runs on
    return run


def task(tid, wave, files, size="small", ui=False, deps=(), typ="feature"):
    return {"id": tid, "part": 1, "type": typ, "wave": wave, "files": list(files), "depends_on": list(deps),
            "tests": [{"run": "python3 t.py", "measures": "m", "red": "r"}], "size": size, "ui": ui}


def front(obj):
    return "---\n%s\n---\n\nbody\n" % json.dumps(obj, indent=1)


def orca_dir():
    """A folder holding an `orca` that does nothing: `wave new` on the session plane only asks that `orca` is on PATH, so a case that is not about
    Orca gets one and passes on a machine that has none (CI)."""
    d = helpers.mkdtemp("fwx-orca-stub-")
    helpers.write(d, "orca", "#!/bin/sh\nexit 0\n", 0o755)
    return d


class Scene:
    """A main checkout on master, a linked worktree on `phase` (or, with wt=False, the main one on `phase`), the part's
    folder in the main checkout's `.fwx/`, the project's configuration and settings in its ignored `.claude/`."""

    def __init__(self, tasks=None, recipe=("true",), base_ref="head", security=False, wt=True, config=None, size="normal",
                 sub=False, settings=None, user=None, plan_extra=None, postmortem=True, nested=None, part_repo="first"):
        """`nested` is {repo name: its checks}: git repositories inside the workspace's folder, ignored by it, each declared in
        `project.repos`; the part works in `part_repo` (the first one unless told, None for the workspace itself) and `cwd` is that
        repo's phase worktree under the workspace's `.claude/worktrees/`."""
        ignore = ".fwx/\n.claude/\nconfig/forge.json\n" + "".join("%s/\n" % n for n in nested or {})
        self.repo = helpers.toy_repo({"README": "toy\n", ".gitignore": ignore, "src/a.py": "a\n", "src/b.py": "b\n"})
        self.nested = {n: self.nested_repo(n) for n in nested or {}}
        self.part_repo = next(iter(self.nested), None) if part_repo == "first" else part_repo
        self.code = self.nested[self.part_repo] if self.part_repo else self.repo
        cfg = {"schema": 1, "project": {"checks": list(recipe)}}
        if nested:
            cfg["project"]["repos"] = {n: {"path": n, "checks": list(c)} for n, c in nested.items()}
        cfg.update(config or {})
        helpers.write(self.repo, ".claude/fwx.json", json.dumps(cfg))
        local = settings if settings is not None else ({"worktree": {"baseRef": base_ref}} if base_ref else None)
        if local is not None:
            helpers.write(self.repo, ".claude/settings.local.json", json.dumps(local))
        self.conf = helpers.mkdtemp("fwx-claude-")
        if user is not None:
            helpers.write(self.conf, "settings.json", json.dumps(user))
        self.env = {"CLAUDE_CONFIG_DIR": self.conf, "PATH": orca_dir() + os.pathsep + os.environ["PATH"]}
        if wt and nested:
            self.cwd = self.worktree(self.part_repo)
        elif wt:
            self.cwd = helpers.add_worktree(self.repo, "phase")
        else:
            helpers.git(self.repo, "checkout", "-q", "-b", "phase")
            self.cwd = self.repo
        phases = os.path.join(self.repo, ".fwx", "milestones", "v1", "phases")
        self.phase = os.path.join(phases, "03-alpha" if sub else PHASE)
        self.part = os.path.join(self.phase, "03.1-beta") if sub else self.phase
        plan = {"size": {"tag": size, "parts": 1, "agents": 2}, "criteria": CRIT,
                "tasks": tasks if tasks is not None else [task("T1", 1, ["src/a.py"]), task("T2", 2, ["src/b.py"], size="big")],
                "not_built": [], "later": []}
        if self.part_repo:
            plan["repo"] = self.part_repo
        plan.update(plan_extra or {})
        helpers.write(self.part, "plan.md", front(plan))
        post = front({"verdict": "ok", "security_review": security, "round": 1})
        helpers.write(self.phase, "context.md", "# context\n")
        if sub and postmortem:
            self.write_postmortem_as_the_step(plan, post)
        elif postmortem and not sub:
            helpers.write(self.part, "postmortem.md", post)
        self.name = os.path.basename(self.part)

    def nested_repo(self, name):
        """A git repository `name` inside the workspace's folder, with a file only it has (`MARK_<NAME>`), for a check to look for."""
        d = os.path.join(self.repo, name)
        os.makedirs(d)
        helpers.git(d, "init", "-q", "-b", "master")
        for rel, text in {"README": "nested %s\n" % name, "src/a.py": "a\n", "src/b.py": "b\n", "MARK_" + name.upper(): "1\n"}.items():
            helpers.write(d, rel, text)
        helpers.git(d, "add", "-A")
        helpers.git(d, "commit", "-q", "-m", name)
        return os.path.realpath(d)

    def worktree(self, repo, branch="phase"):
        """A linked worktree on `branch` of nested repo `repo` (the workspace when None), where fwx makes its own: under the workspace's `.claude/worktrees/`."""
        code = self.nested[repo] if repo else self.repo
        wt = os.path.join(self.repo, ".claude", "worktrees", "%s-%s" % (repo or "ws", branch))
        helpers.git(code, "worktree", "add", "-q", "-b", branch, wt)
        return os.path.realpath(wt)

    def write_postmortem_as_the_step(self, plan, post):
        """The post-mortem of a phase with subphases, written where the step writes it: the phase has its own plan.md and a
        `postmortem` stage row, and the file goes to the path the step's brief names under `## Write` (`fwx plan brief`), not to a
        place this test picks."""
        helpers.write(self.phase, "plan.md", front(plan))
        state.append_audit(self.phase, "stage", detail="postmortem", cwd=self.repo)
        r = helpers.fwx(self.repo, "plan", "brief", self.phase, "postmortem")
        m = re.search(r"## Write\n(.+?)(?:,|\n)", r.stdout)
        assert r.returncode == 0 and m, "no `## Write` path in the post-mortem brief: rc=%s %r %r" % (r.returncode, r.stdout[-200:], r.stderr[:200])
        self.post_path = m.group(1)
        helpers.write(os.path.dirname(self.post_path), os.path.basename(self.post_path), post)

    def head(self):
        return helpers.git(self.cwd, "rev-parse", "HEAD").strip()

    def commit(self, name, message, cwd=None):
        helpers.write(cwd or self.cwd, name, name + "\n")
        helpers.git(cwd or self.cwd, "add", "-A")
        helpers.git(cwd or self.cwd, "commit", "-q", "-m", message)

    def prepare(self, R, *extra, plane="session", branch="phase", cwd=None, env=None):
        e = dict(self.env)
        e.update(env or {})
        return R(cwd or self.cwd, "wave", "new", "--part-dir", self.part, "--plane", plane, "--branch", branch, *extra, env=e)

    def audit_exists(self):
        return os.path.exists(os.path.join(self.part, "audit.tsv"))


def args_of(r):
    try:
        v = json.loads(r.stdout)
    except ValueError:
        return None
    return v if isinstance(v, dict) else None


def ok_args(S, label, r):
    S.eq("%s: exit" % label, (r.returncode, r.stderr.strip()[:200] if r.returncode else ""), (0, ""))
    a = args_of(r)
    S.ok("%s: stdout is the args" % label, a is not None, "got <not JSON: %r>, want an object" % r.stdout[:80])
    return a or {}


def refused(S, label, sc, r, needle):
    """Exit 2, nothing on stdout, nothing written, and the reason on stderr."""
    S.eq("%s: exit" % label, r.returncode, 2)
    S.eq("%s: stdout empty" % label, r.stdout, "")
    S.ok("%s: the refusal says %r" % (label, needle), needle in r.stderr, "stderr %r" % r.stderr[:300])
    S.ok("%s: nothing written" % label, not sc.audit_exists())


# ---------------------------------------------------------------------------------------------------- the cases

def case_base(R, S):
    sc = Scene()
    r = sc.prepare(R)
    a = ok_args(S, "prepare, the base case", r)
    base = sc.head()
    S.eq("args: run", a.get("run"), "%s-%s-1" % (PHASE, base[:7]))
    S.eq("args: plane, unattended, isolation", (a.get("plane"), a.get("unattended"), a.get("isolation")), ("session", False, "native"))
    S.eq("args: branch, base", (a.get("branch"), a.get("base")), ("phase", base))
    S.eq("args: checkout is the worktree", a.get("checkout"), sc.cwd)
    S.eq("args: part_dir and phase_dir", (a.get("part_dir"), a.get("phase_dir")), (sc.part, sc.phase))
    S.eq("args: paths", a.get("paths"), {"context": os.path.join(sc.phase, "context.md"), "plan": os.path.join(sc.part, "plan.md"), "postmortem": os.path.join(sc.part, "postmortem.md"),
                                         "config": os.path.join(sc.repo, ".claude", "fwx.json")})
    S.eq("args: criteria", a.get("criteria"), CRIT)
    S.eq("args: no fix, no revert, no control findings", (a.get("fix"), a.get("revert"), a.get("control_findings")), (None, [], []))
    S.eq("args: no clash, nothing done", (a.get("plan_failures"), a.get("done")), ([], []))
    S.eq("args: security not needed", a.get("security", {}).get("needed"), False)
    waves = a.get("waves") or []
    S.eq("waves: numbers, ordered", [w.get("n") for w in waves], [1, 2])
    S.eq("waves: serial false without a clash", [w.get("serial") for w in waves], [False, False])
    t1 = (waves[0]["tasks"] or [{}])[0] if waves else {}
    S.eq("task: fields", (t1.get("id"), t1.get("type"), t1.get("size"), t1.get("ui"), t1.get("trailer")),
         ("T1", "feature", "small", False, "%s/T1" % PHASE))
    S.ok("task: has a brief key (U9 fills it)", "brief" in t1, repr(t1))
    S.eq("task: its files, for the workflow to hold an executor to the files of the tasks beside it (ownership rule)", t1.get("files"), ["src/a.py"])
    S.eq("args: linear is false for a project with no Linear project (an outside item needs no issue key there)", a.get("linear"), False)
    lin = Scene(config={"project": {"checks": ["true"], "linear_project": "forge"}})
    S.eq("args: linear is true for a project with a Linear project", json.loads(lin.prepare(R).stdout or "{}").get("linear"), True)
    S.eq("prepare wrote one evidence row, the green base, and nothing else in the part",
         [x.get("kind") for x in state.read_rows(os.path.join(sc.part, "audit.tsv"))], ["evidence"])


def case_models(R, S):
    cfg = {"models": {"executor": {"small": "haiku", "normal": "sonnet", "big": "opus"},
                      "reviewer": {"small": "haiku", "normal": "sonnet", "big": "opus"},
                      "security-reviewer": {"small": "haiku", "normal": "sonnet", "big": "fable"},
                      "review-verifier": {"small": "haiku", "normal": "sonnet", "big": "opus"}}}
    sc = Scene(config=cfg, size="big")
    a = ok_args(S, "models", sc.prepare(R))
    m = a.get("models") or {}
    S.eq("models: executor by the task's size", m.get("executor"), {"T1": "haiku", "T2": "opus"})
    S.eq("models: runner is its own role (the seed's haiku; this config's executor small is haiku too)", m.get("runner"), "haiku")
    S.eq("models: verifier is small, reviewer and fixer by the plan's size",
         (m.get("review_verifier"), m.get("reviewer"), m.get("fixer"), m.get("security_reviewer")),
         ("haiku", "opus", "opus", "fable"))
    so = Scene(config={"models": {"executor": {"small": "opus", "normal": "opus", "big": "opus"}}})
    S.eq("models: executor small opus and no runner row: the runner is still haiku",
         (ok_args(S, "models, runner apart", so.prepare(R)).get("models") or {}).get("runner"), "haiku")
    sr = Scene(config={"models": {"runner": {"small": "sonnet", "normal": "sonnet", "big": "sonnet"}}})
    S.eq("models: a runner row the file sets is the runner's model, whatever the executor's",
         (ok_args(S, "models, runner set", sr.prepare(R)).get("models") or {}).get("runner"), "sonnet")
    sd = Scene()
    m = ok_args(S, "models, defaults", sd.prepare(R)).get("models") or {}
    roles = ["runner", "fixer", "reviewer", "review_verifier", "security_reviewer"]
    S.ok("every role carries a model alias", all(m.get(k) in ("sonnet", "opus", "haiku", "fable") for k in roles)
         and all(v in ("sonnet", "opus", "haiku", "fable") for v in (m.get("executor") or {"x": None}).values()), repr(m))


def case_clash(R, S):
    sc = Scene(tasks=[task("T1", 1, ["src/a.py"]), task("T2", 1, ["src/"]), task("T3", 2, ["src/b.py"])])
    a = ok_args(S, "clash", sc.prepare(R))
    waves = a.get("waves") or [{}, {}]
    S.eq("clash: wave 1 serial=%s, want True" % waves[0].get("serial"), waves[0].get("serial"), True)
    S.eq("clash: wave 2 is not serial", waves[1].get("serial"), False)
    S.eq("clash: plan_failures names wave, tasks and the shared path", a.get("plan_failures"),
         [{"wave": 1, "tasks": ["T1", "T2"], "files": ["src"]}])


def case_red_base(R, S):
    sc = Scene(recipe=["echo boom; exit 3"])
    r = sc.prepare(R)
    S.eq("red base: prepare exit %d on a red base" % r.returncode, r.returncode, 1)
    out = args_of(r) or {}
    S.eq("red base: status and rounds", (out.get("status"), out.get("rounds")), ("needs-owner", "0/3"))
    S.ok("red base: the reason names the command and its exit", "echo boom; exit 3=3" in out.get("reason", ""), repr(out))
    S.ok("red base: stderr says rounds 0/3 and shows the output", "rounds 0/3" in r.stderr and "boom" in r.stderr, r.stderr)
    S.ok("red base: no evidence row written", not sc.audit_exists())
    ok = Scene(recipe=["false"])
    sha = ok.head()
    sys.path.insert(0, os.path.join(ROOT, "lib"))
    from fwx import state  # noqa: E402
    state.append_audit(ok.part, "evidence", sha=sha, rc="0", detail=json.dumps({"commands": [{"cmd": "false", "rc": 0}]}))
    ev = ok.prepare(R)
    S.eq("red base: a green evidence row for the sha and the checks stands in for the run: exit", ev.returncode, 0)
    thin = Scene(recipe=["false"])
    state.append_audit(thin.part, "evidence", sha=thin.head(), rc="0", detail="{}")
    S.eq("red base: a green row that names no commands proves nothing about these checks", thin.prepare(R).returncode, 1)
    other = Scene(recipe=["false"])
    state.append_audit(other.part, "evidence", sha="0" * 40, rc="0", detail="{}")
    S.eq("red base: a green row for another sha does not", other.prepare(R).returncode, 1)
    none = Scene(recipe=[])
    refused(S, "no checks at all", none, none.prepare(R), "no checks")


def case_ignored(R, S):
    sc = Scene(tasks=[task("T1", 1, ["src/a.py"]), task("T2", 1, ["config/forge.json"])])
    r = sc.prepare(R)
    S.eq("ignored: prepare exit %d with ignored config/forge.json" % r.returncode, r.returncode, 2)
    refused(S, "ignored", sc, r, "config/forge.json")


def case_default_branch(R, S):
    sc = Scene(wt=False)
    helpers.git(sc.repo, "checkout", "-q", "master")
    r = sc.prepare(R, branch="master")
    refused(S, "default branch", sc, r, "default branch")
    S.ok("default branch: the refusal names the default branch", "default branch" in r.stderr, "stderr %r" % r.stderr[:80])
    cfg = Scene(config={"project": {"checks": ["true"], "default_branch": "phase"}})
    refused(S, "default branch from the configuration", cfg, cfg.prepare(R), "default branch")
    other = Scene()
    refused(S, "a checkout on another branch", other, other.prepare(R, branch="elsewhere"), "elsewhere")
    d = Scene()
    helpers.write(d.cwd, "junk.txt", "x\n")
    refused(S, "a dirty integration checkout", d, d.prepare(R), "uncommitted")


def case_plan(R, S):
    sc = Scene(plan_extra={"criteria": []})
    refused(S, "a plan that does not validate", sc, sc.prepare(R), "criteria")
    nm = Scene()
    os.remove(os.path.join(nm.part, "postmortem.md"))
    refused(S, "no postmortem", nm, nm.prepare(R), "postmortem.md")
    bad = Scene()
    refused(S, "a plane that is neither", bad, bad.prepare(R, plane="both"), "plane")


def case_base_ref(R, S):
    sc = Scene(base_ref=None)
    r = sc.prepare(R)
    S.eq("baseRef absent: prepare exit %d with baseRef absent" % r.returncode, r.returncode, 2)
    refused(S, "baseRef absent", sc, r, "worktree.baseRef is absent, not head")
    fr = Scene(base_ref="fresh")
    refused(S, "baseRef fresh", fr, fr.prepare(R), "worktree.baseRef is fresh, not head")
    ok_args(S, "baseRef head from the main checkout's settings.local.json, run from a linked worktree", Scene().prepare(R))
    ok_args(S, "baseRef head, run from the main checkout", Scene(wt=False).prepare(R))
    u = Scene(base_ref=None, user={"worktree": {"baseRef": "head"}})
    S.eq("baseRef from the user's settings: exit", u.prepare(R).returncode, 0)
    o = Scene(base_ref="fresh", user={"worktree": {"baseRef": "head"}})
    refused(S, "baseRef: the local file outranks the user's", o, o.prepare(R), "worktree.baseRef is fresh, not head")
    bad = Scene(settings={})
    helpers.write(bad.repo, ".claude/settings.local.json", "{not json")
    refused(S, "settings that are not JSON", bad, bad.prepare(R), "settings.local.json")


def case_unattended(R, S):
    sc = Scene()
    S.eq("unattended: a session plane", ok_args(S, "session", sc.prepare(R)).get("unattended"), False)
    f = ok_args(S, "factory", sc.prepare(R, plane="factory"))
    S.eq("unattended: factory args.unattended %s, want True" % f.get("unattended"), f.get("unattended"), True)
    S.eq("unattended: --unattended on a session", ok_args(S, "flag", sc.prepare(R, "--unattended")).get("unattended"), True)
    S.eq("unattended: the plane stays", f.get("plane"), "factory")


def case_cap(R, S):
    """`args.cap` is the most executors at once, read from the configuration (D90): `limits.per_project.executor`, else `limits.default_cap`
    of the run's kind (`supervised` 3, `unattended` 4: --unattended and the factory plane). Nothing measured. The execute workflow reads
    only this number.

    Red on master (no `cap` in the args: the workflow asked `fwx capacity`):
      FAIL: cap: no limits in the file: 3 with the owner present, 4 with nobody: got (None, None, None), want (3, 4, 4)
    """
    sc = Scene()
    got = (ok_args(S, "cap default", sc.prepare(R)).get("cap"), ok_args(S, "cap default unattended", sc.prepare(R, "--unattended")).get("cap"),
           ok_args(S, "cap default factory", sc.prepare(R, plane="factory")).get("cap"))
    S.eq("cap: no limits in the file: 3 with the owner present, 4 with nobody", got, (3, 4, 4))
    sc = Scene(config={"limits": {"default_cap": {"supervised": 5, "unattended": 7}}})
    S.eq("cap: default_cap of the file", (ok_args(S, "cap file", sc.prepare(R)).get("cap"), ok_args(S, "cap file u", sc.prepare(R, "--unattended")).get("cap")), (5, 7))
    sc = Scene(config={"limits": {"per_project": {"executor": 2}, "default_cap": {"supervised": 5, "unattended": 7}}})
    S.eq("cap: per_project.executor wins in both kinds", (ok_args(S, "cap per", sc.prepare(R)).get("cap"), ok_args(S, "cap per u", sc.prepare(R, "--unattended")).get("cap")), (2, 2))
    sc = Scene(config={"limits": {"on": False, "ram_min_free_gb": 3, "ram_per_agent_mb": 512}})
    S.eq("cap: the removed keys are ignored and `on: false` is no \"unlimited\"", ok_args(S, "cap old keys", sc.prepare(R)).get("cap"), 3)
    for what, limits, needle in (("per_project.executor 0", {"per_project": {"executor": 0}}, "limits.per_project.executor"),
                                 ("default_cap null", {"default_cap": None}, "limits.default_cap"),
                                 ("supervised text", {"default_cap": {"supervised": "3"}}, "limits.default_cap.supervised")):
        sc = Scene(config={"limits": limits})
        refused(S, "cap %s" % what, sc, sc.prepare(R), needle)


def case_security(R, S):
    sc = Scene(security=True)
    sec = ok_args(S, "security from the postmortem", sc.prepare(R)).get("security") or {}
    S.eq("security: postmortem security_review", sec.get("needed"), True)
    S.ok("security: why names the postmortem", "postmortem" in sec.get("why", ""), repr(sec))
    pl = Scene()
    sec = ok_args(S, "security flag", pl.prepare(R, "--security")).get("security") or {}
    S.eq("security: --security", sec.get("needed"), True)
    S.ok("security: why names the flag", "--security" in sec.get("why", ""), repr(sec))


def case_small_plan(R, S):
    """08.3 T31: a small plan may skip the post-mortem, and then the planner's `security_review` stands in for it."""
    protected = {"project": {"checks": ["true"], "protected_paths": ["src/a.py"]}}
    login = [task("T1", 1, ["app/home.py"])]
    login_ignored = Scene(postmortem=False, size="small", tasks=login, plan_extra={"security_review": True})
    sec = ok_args(S, "small, no postmortem, security_review true", login_ignored.prepare(R)).get("security") or {}
    S.eq("small: security_review true on a file no glob protects", sec.get("needed"), True)
    S.ok("small: why names plan.md", "plan.md" in sec.get("why", ""), repr(sec))
    no = Scene(postmortem=False, size="small", plan_extra={"security_review": False})
    sec = ok_args(S, "small, no postmortem, security_review false", no.prepare(R)).get("security") or {}
    S.eq("small: security_review false on no protected path", (sec.get("needed"), sec.get("why")), (False, "not asked for"))
    guarded = Scene(postmortem=False, size="small", config=protected, plan_extra={"security_review": False})
    sec = ok_args(S, "small, security_review false, a task on a protected path", guarded.prepare(R)).get("security") or {}
    S.eq("small: a protected path forces the review", sec.get("needed"), True)
    S.ok("small: why names the protected path", "protected" in sec.get("why", "") and "src/a.py" in sec.get("why", ""), repr(sec))
    for name in ("src/auth/login.py", ".github/workflows/x.yml"):  # the defaults decide and integrate use, with no project glob
        d = Scene(postmortem=False, size="small", tasks=[task("T1", 1, [name])], plan_extra={"security_review": False})
        sec = ok_args(S, "small, security_review false, default protected path %s" % name, d.prepare(R)).get("security") or {}
        S.eq("small: a default protected path forces the review (%s)" % name, sec.get("needed"), True)
        S.ok("small: why names the default protected path (%s)" % name, name in sec.get("why", ""), repr(sec))
    keyless = Scene(postmortem=False, size="small")
    refused(S, "small, no postmortem, no security_review", keyless, keyless.prepare(R), "security_review")
    for size in ("normal", "big"):
        n = Scene(postmortem=False, size=size, plan_extra={"security_review": False})
        refused(S, "%s, no postmortem, with security_review" % size, n, n.prepare(R), "postmortem.md")
    typed = Scene(postmortem=False, size="small", plan_extra={"security_review": "yes"})
    refused(S, "small, security_review of another type", typed, typed.prepare(R), "security_review")
    sub = Scene(postmortem=False, size="small", sub=True, plan_extra={"security_review": True})
    sec = ok_args(S, "small subphase, no postmortem", sub.prepare(R)).get("security") or {}
    S.eq("small subphase: security_review comes from the subphase's plan.md", sec.get("needed"), True)


def case_done(R, S):
    sc = Scene(tasks=[task("T1", 1, ["src/a.py"]), task("T2", 1, ["src/b.py"]), task("T3", 2, ["README"])])
    sc.commit("one.txt", "feat: one\n\nFwx-Task: %s/T1\nFwx-Run: r" % PHASE)
    sc.commit("two.txt", "mention Fwx-Task: %s/T2 in the subject" % PHASE)
    helpers.git(sc.cwd, "branch", "other")
    helpers.git(sc.cwd, "checkout", "-q", "other")
    sc.commit("three.txt", "feat: three\n\nFwx-Task: %s/T3" % PHASE)
    helpers.git(sc.cwd, "checkout", "-q", "phase")
    a = ok_args(S, "done", sc.prepare(R))
    S.eq("done: a trailer on another branch is not done", a.get("done"), ["T1"])
    S.eq("done: base is the head of the phase branch", a.get("base"), sc.head())


def case_worktree_checks(R, S):
    sc = Scene(recipe=["touch ran-in-checkout"])
    a = ok_args(S, "from a worktree", sc.prepare(R))
    S.ok("from a worktree: the checks are the main checkout's, run in the worktree", os.path.exists(os.path.join(sc.cwd, "ran-in-checkout")))
    S.ok("from a worktree: the worktree has no fwx.json of its own", not os.path.exists(os.path.join(sc.cwd, ".claude", "fwx.json")))
    S.eq("from a worktree: config path is the main's", (a.get("paths") or {}).get("config"), os.path.join(sc.repo, ".claude", "fwx.json"))


def case_subphase(R, S):
    sc = Scene(sub=True)
    a = ok_args(S, "subphase", sc.prepare(R))
    p = a.get("paths") or {}
    S.eq("subphase: context.md is the parent's: got %r, want %r" % (p.get("context"), os.path.join(sc.phase, "context.md")),
         p.get("context"), os.path.join(sc.phase, "context.md"))
    # no decisions path: the record is a section of context.md. Seen red on master: FAIL: subphase: the paths name no decisions file: got True, want False
    S.eq("subphase: the paths name no decisions file", "decisions" in p, False)
    S.eq("subphase: plan.md is its own", p.get("plan"), os.path.join(sc.part, "plan.md"))
    S.eq("subphase: phase_dir is the parent, part_dir the subphase", (a.get("phase_dir"), a.get("part_dir")), (sc.phase, sc.part))
    S.eq("subphase: the trailer names the subphase", ((a.get("waves") or [{"tasks": [{}]}])[0]["tasks"][0].get("trailer")), "03.1-beta/T1")
    S.eq("subphase: the step writes postmortem.md in the phase folder", sc.post_path, os.path.join(sc.phase, "postmortem.md"))
    S.eq("subphase: postmortem.md is the phase's, where the step wrote it", p.get("postmortem"), os.path.join(sc.phase, "postmortem.md"))
    sec = Scene(sub=True, security=True)
    S.eq("subphase: security_review is read from the phase's postmortem.md", (ok_args(S, "subphase security", sec.prepare(R)).get("security") or {}).get("needed"), True)
    nm = Scene(sub=True)
    os.remove(nm.post_path)
    refused(S, "a subphase with no postmortem anywhere", nm, nm.prepare(R), os.path.join(nm.phase, "postmortem.md"))


def case_fix_options(R, S):
    sc = Scene()
    f = os.path.join(helpers.mkdtemp("fwx-find-"), "f.json")
    findings = [{"id": "F1", "file": "src/a.py", "line": 1, "claim": "c", "evidence": "e", "severity": "low"}]
    helpers.write(os.path.dirname(f), "f.json", json.dumps(findings))
    a = ok_args(S, "options", sc.prepare(R, "--fix", f, "--revert", "F1,F2", "--control-findings", f))
    S.eq("options: fix (with --revert nothing is launched, so fix.brief is None: 3.4 U9)", a.get("fix"), {"source": f, "findings": findings, "brief": None})
    S.eq("options: revert, control findings", (a.get("revert"), a.get("control_findings")), (["F1", "F2"], findings))
    fresh = Scene()  # the runs above recorded their green base in `sc`'s audit: a refusal is judged on a part nothing ran in
    refused(S, "--fix with a file that is not there", fresh, fresh.prepare(R, "--fix", f + ".none"), "--fix")


def case_from_gate(R, S):
    """3.4 align: `--from gate` re-enters the execution at the gate (the tree's n_C7F loops back to n_C7) once every task is on the
    phase branch: no briefs, no base check, the part's own base, and a run folder of its own."""
    sc = Scene(tasks=[task("T1", 1, ["src/a.py"]), task("T2", 2, ["src/b.py"])], recipe=["false"])
    base0 = sc.head()
    run0 = "%s-%s-1" % (PHASE, base0[:7])
    os.makedirs(os.path.join(sc.repo, ".git", "fwx", "runs", run0))  # the folder the first run's prepare made
    sc.commit("one.txt", "feat: one\n\nFwx-Task: %s/T1\nFwx-Run: %s" % (PHASE, run0))
    sc.commit("two.txt", "feat: two\n\nFwx-Task: %s/T2\nFwx-Run: %s" % (PHASE, run0))
    a = ok_args(S, "from gate", sc.prepare(R, "--from", "gate"))
    S.eq("from gate: from, done", (a.get("from"), a.get("done")), ("gate", ["T1", "T2"]))
    S.eq("from gate: the base is where the part's first run started, not the head (the review and the trusted-edit report diff from it)",
         a.get("base"), base0)
    S.eq("from gate: the run id is the part's, the next number", a.get("run"), "%s-%s-2" % (PHASE, base0[:7]))
    S.ok("from gate: no brief for any task, no fix", all(t.get("brief") is None for w in a.get("waves") or [] for t in w["tasks"]) and a.get("fix") is None, repr(a.get("waves")))
    folder = os.path.join(sc.repo, ".git", "fwx", "runs", a.get("run") or "?")
    S.ok("from gate: the run's folder is made, so the next run of the base gets the next number, and it holds no reports/ (an agent writes in its own worktree, 3.4 U8 fix)",
         os.path.isdir(folder) and not os.path.exists(os.path.join(folder, "reports")) and "run_dir" not in a, folder)
    plain = Scene()
    a2 = ok_args(S, "plain", plain.prepare(R))
    S.eq("a normal run has from null, and no run_dir or reports/ either", (a2.get("from"), "run_dir" in a2, os.path.exists(os.path.join(plain.repo, ".git", "fwx", "runs", a2.get("run") or "?", "reports"))),
         (None, False, False))
    part = Scene(tasks=[task("T1", 1, ["src/a.py"]), task("T2", 2, ["src/b.py"])])
    part.commit("one.txt", "feat: one\n\nFwx-Task: %s/T1\nFwx-Run: %s-%s-1" % (PHASE, PHASE, part.head()[:7]))
    refused(S, "from gate, a task not done", part, part.prepare(R, "--from", "gate"), "T2")
    alld = Scene(tasks=[task("T1", 1, ["src/a.py"])])
    alld.commit("one.txt", "feat: one\n\nFwx-Task: %s/T1\nFwx-Run: %s-%s-1" % (PHASE, PHASE, alld.head()[:7]))
    r = alld.prepare(R)
    S.ok("all done without --from: prepare still exits 0 and says on stderr what goes on (the orchestrator loads no playbook): exit %d, stderr %r" % (r.returncode, r.stderr[:200]),
         r.returncode == 0 and "wave new --part-dir %s --plane session --branch phase --from gate" % alld.part in r.stderr)
    nrun = Scene(tasks=[task("T1", 1, ["src/a.py"])])
    nrun.commit("one.txt", "feat: one\n\nFwx-Task: %s/T1" % PHASE)
    refused(S, "from gate, no Fwx-Run on the branch", nrun, nrun.prepare(R, "--from", "gate"), "Fwx-Run")
    for extra, needle in ((("--from", "elsewhere"), "--from"), (("--from", "gate", "--revert", "F1"), "--from gate"), (("--from", "gate", "--fix", "/nonexistent"), "--from gate")):
        refused(S, "from gate with %s" % " ".join(extra), sc, sc.prepare(R, *extra), needle)


def case_check_base(R, S):
    sc = Scene()
    base = sc.head()
    cb = lambda cwd, *a: R(cwd, "base", *a, env=sc.env)  # noqa: E731
    r = cb(sc.cwd, base)
    S.eq("check-base: the HEAD of a linked worktree: exit", (r.returncode, r.stderr), (0, ""))
    S.eq("check-base: a short sha", cb(sc.cwd, base[:7]).returncode, 0)
    S.eq("check-base: --worktree is this one", cb(sc.cwd, base, "--worktree", sc.cwd).returncode, 0)
    r = cb(sc.cwd, base, "--worktree", sc.repo)
    S.eq("check-base: --worktree is another folder: exit", r.returncode, 42)
    S.ok("check-base: --worktree names both", sc.cwd in r.stderr and sc.repo in r.stderr, r.stderr)
    r = cb(sc.repo, base)
    S.eq("check-base: the main checkout: exit %d, want 42" % r.returncode, r.returncode, 42)
    S.ok("check-base: the main checkout says `not a linked worktree: <path>`", "not a linked worktree: %s" % sc.repo in r.stderr, r.stderr)
    sc.commit("more.txt", "feat: more")
    r = cb(sc.cwd, base)
    S.eq("check-base: an ancestor of HEAD is another base: exit %d, want 42" % r.returncode, r.returncode, 42)
    S.ok("check-base: `wrong base: HEAD <x>, expected <sha>`", "wrong base: HEAD %s, expected %s" % (sc.head(), base) in r.stderr, r.stderr)
    S.eq("check-base: the new HEAD", cb(sc.cwd, sc.head()).returncode, 0)
    S.eq("check-base: the other branch's HEAD", cb(sc.cwd, helpers.git(sc.repo, "rev-parse", "master").strip()).returncode, 42)
    for bad in ("HEAD", "phase", "abc", "zzzzzzz"):
        S.eq("check-base: %r is not a sha: usage error" % bad, cb(sc.cwd, bad).returncode, 2)
    S.eq("check-base: no argument", cb(sc.cwd).returncode, 2)
    outside = helpers.mkdtemp_nogit()
    r = cb(outside, base)
    S.eq("check-base: outside git fails closed", (r.returncode, "not a linked worktree: %s" % outside in r.stderr), (42, True))


def case_check_base_moves_fresh(R, S):
    """DTC-74: `isolation: worktree` makes each agent's worktree at the main checkout's HEAD, not at the wave's BASE, so `fwx base`
    moves a FRESH worktree to BASE instead of refusing. Fresh = the tree and index clean (the ignored `.fwx-agent` aside), on a
    branch that is not a default branch, whose reflog is the one `branch: Created from` entry (a commit, a reset, a merge or a
    checkout of it adds another), and BASE is a commit of the repository. Anything else keeps exit 42 and is not touched."""
    sc = Scene()
    cb = lambda cwd, *a: R(cwd, "base", *a, env=sc.env)  # noqa: E731
    head = lambda cwd: helpers.git(cwd, "rev-parse", "HEAD").strip()  # noqa: E731
    main_head = head(sc.repo)
    agent = helpers.add_worktree(sc.repo, "agent-fresh")  # as Claude Code makes it: a new branch at the main checkout's HEAD
    sc.commit("one.txt", "feat: one")  # the phase branch moves on: the wave's base is not where the agent's worktree starts
    base = sc.head()
    S.ok("moves-fresh: the fixture has the agent's worktree behind BASE", head(agent) == main_head != base, (head(agent), main_head, base))
    scratch = R(agent, "scratch", "new", "run1", "T1", env=sc.env)
    r = cb(agent, base)
    S.eq("moves-fresh: a fresh worktree is moved to BASE: exit, stderr", (r.returncode, r.stderr), (0, ""))
    S.eq("moves-fresh: its HEAD is BASE, on its own branch, tree clean (the scratch folder made before is not work)",
         (head(agent), helpers.git(agent, "symbolic-ref", "--short", "HEAD").strip(), helpers.git(agent, "status", "--porcelain"), scratch.returncode),
         (base, "agent-fresh", "", 0))
    S.eq("moves-fresh: the main checkout and the phase worktree stay where they were", (head(sc.repo), sc.head()), (main_head, base))
    S.eq("moves-fresh: moved once, the same call again is the plain check", cb(agent, base).returncode, 0)
    short = helpers.add_worktree(sc.repo, "agent-short")
    S.eq("moves-fresh: a short sha moves too", (cb(short, base[:7]).returncode, head(short)), (0, base))

    def refused(label, wt, want_head, sha=None):
        r = cb(wt, sha or base)
        S.eq("moves-fresh: %s: exit %d, want 42 and HEAD unmoved" % (label, r.returncode), (r.returncode, head(wt)), (42, want_head))
        S.ok("moves-fresh: %s: today's message `wrong base: HEAD <x>, expected <sha>`" % label,
             "wrong base: HEAD %s, expected %s" % (want_head, sha or base) in r.stderr, r.stderr)

    dirty = helpers.add_worktree(sc.repo, "agent-dirty")
    helpers.write(dirty, "README", "edited\n")
    refused("a modified file", dirty, main_head)
    S.eq("moves-fresh: a modified file is still there", open(os.path.join(dirty, "README")).read(), "edited\n")
    staged = helpers.add_worktree(sc.repo, "agent-staged")
    helpers.write(staged, "new.txt", "x\n")
    helpers.git(staged, "add", "new.txt")
    refused("a staged file", staged, main_head)
    untracked = helpers.add_worktree(sc.repo, "agent-untracked")
    helpers.write(untracked, "notes.txt", "x\n")
    refused("an untracked file", untracked, main_head)
    quiet = helpers.add_worktree(sc.repo, "agent-quiet")
    helpers.write(quiet, "notes.txt", "x\n")
    helpers.git(sc.repo, "config", "status.showUntrackedFiles", "no")  # a setting that hides untracked files from a plain `git status`
    refused("an untracked file with status.showUntrackedFiles=no", quiet, main_head)
    helpers.git(sc.repo, "config", "--unset", "status.showUntrackedFiles")
    sc.commit("two.txt", "feat: two")
    helpers.git(sc.repo, "tag", base[:7], sc.head())  # a ref named like the sha: git resolves the name before the hash prefix
    shadow = helpers.add_worktree(sc.repo, "agent-shadow")
    refused("a sha that a ref of the same name shadows", shadow, main_head, sha=base[:7])
    own = helpers.add_worktree(sc.repo, "agent-own")
    sc.commit("mine.txt", "feat: mine", cwd=own)
    refused("a commit of its own", own, head(own))
    reset = helpers.add_worktree(sc.repo, "agent-reset")
    sc.commit("gone.txt", "feat: gone", cwd=reset)
    helpers.git(reset, "reset", "-q", "--hard", main_head)  # tree clean and HEAD as made, but the branch has been written to since
    refused("a branch that was reset", reset, main_head)
    mainname = helpers.add_worktree(sc.repo, "main")
    refused("the default branch's name", mainname, main_head)
    detached = helpers.add_worktree(sc.repo, "agent-detached")
    helpers.git(detached, "checkout", "-q", "--detach")
    refused("a detached HEAD", detached, main_head)
    gone = helpers.add_worktree(sc.repo, "agent-gone")
    refused("a sha that is no commit", gone, main_head, sha="0" * 40)
    S.eq("moves-fresh: the main checkout is never moved", (cb(sc.repo, base).returncode, head(sc.repo)), (42, main_head))


def case_scratch(R, S):
    """3.4 U8 fix, F2: an agent writes its report and its TMPDIR in `<worktree>/.fwx-agent/<run>/<unit>/`, a folder of its own
    worktree that git ignores (it holds its own `.gitignore`), never under `.git`: Claude Code asks permission for `.git` and
    refuses an isolated agent's write outside its worktree. `fwx scratch new RUN UNIT` makes it and prints it."""
    sc = Scene()
    run = "%s-%s-1" % (PHASE, sc.head()[:7])
    sc2 = lambda *a, cwd=None: R(cwd or sc.cwd, "scratch", "new", *a, env=sc.env)  # noqa: E731
    r = sc2(run, "T1")
    want = os.path.join(os.path.realpath(sc.cwd), ".fwx-agent", run, "T1")
    S.eq("scratch: exit, stderr", (r.returncode, r.stderr), (0, ""))
    S.eq("scratch: it prints the folder, inside the worktree", r.stdout.strip(), want)
    S.ok("scratch: its tmp/ is made", os.path.isdir(os.path.join(want, "tmp")), want)
    helpers.write(want, "report.json", '{"status": "done"}\n')
    helpers.write(want, "tmp/scratch.txt", "x\n")
    S.eq("scratch: with a report and a TMPDIR file in it the worktree is clean", helpers.git(sc.cwd, "status", "--porcelain"), "")
    helpers.git(sc.cwd, "add", "-A")
    S.eq("scratch: `git add -A` stages none of it", helpers.git(sc.cwd, "diff", "--cached", "--name-only"), "")
    common = os.path.realpath(helpers.git(sc.cwd, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())
    S.ok("scratch: nothing is written under .git", not os.path.exists(os.path.join(common, "fwx")) and not any(
        ".fwx-agent" in d for _, ds, fs in os.walk(common) for d in ds + fs), common)
    r = sc2(run, "T1")
    S.eq("scratch: a second call keeps the report", (r.returncode, open(os.path.join(want, "report.json")).read()), (0, '{"status": "done"}\n'))
    S.ok("scratch: another unit is another folder", sc2(run, "T2").stdout.strip() == os.path.join(os.path.dirname(want), "T2"))
    # control of the check above: the same file in a folder that git does not ignore is seen
    helpers.write(sc.cwd, "plain/report.json", "{}\n")
    S.ok("scratch: control, a report in a folder git does not ignore shows in status", "plain/" in helpers.git(sc.cwd, "status", "--porcelain"))
    os.remove(os.path.join(sc.cwd, "plain", "report.json"))
    # the worktree of a finished executor goes with its report in it, never forced
    other = helpers.add_worktree(sc.repo, "other")
    o = sc2(run, "T3", cwd=other).stdout.strip() or os.path.join(other, "no-scratch-made")
    helpers.write(o, "report.json", "{}\n")
    r = subprocess.run(["git", "-C", sc.repo, "worktree", "remove", other], capture_output=True, text=True)
    S.eq("scratch: `git worktree remove` (no --force) removes a worktree that holds its report", (r.returncode, os.path.exists(other)), (0, False))
    for label, argv in (("no unit", [run]), ("a run with a slash", ["a/b", "T1"]), ("a unit that climbs", [run, ".."]), ("a unit with a slash", [run, "a/b"]),
                        ("an empty unit", [run, ""]), ("a third word", [run, "T1", "x"])):
        r = sc2(*argv)
        S.eq("scratch: %s: usage error, nothing printed" % label, (r.returncode, r.stdout, "usage: fwx scratch new" in r.stderr), (2, "", True))
    outside = helpers.mkdtemp_nogit()
    r = sc2(run, "T1", cwd=outside)
    S.eq("scratch: outside a repository: exit 2, nothing made", (r.returncode, r.stdout, os.listdir(outside)), (2, "", []))


def case_dispatch(R, S):
    sc = Scene()
    for words in (("wave", "merge"), ("wave", "fix"), ("wave", "revert"), ("wave", "remove"), ("wave",), ("scratch", "new")):
        name = " ".join(words)
        r = R(sc.cwd, *words, env=sc.env)
        S.eq("%s: built in U3, no options is a usage error" % name, (r.returncode, "usage: fwx %s" % name in r.stderr, r.stdout), (2, True, ""))
    for argv in ([], ["bogus"]):
        r = R(sc.cwd, "wave", *argv, env=sc.env)
        S.ok("wave %s: usage, exit 2" % (argv or "(none)"), r.returncode == 2 and "usage: fwx wave" in r.stderr, r.stderr)
    r = R(sc.cwd, "wave", "new", env=sc.env)
    S.ok("wave new with no options: usage, exit 2", r.returncode == 2 and "usage: fwx wave new" in r.stderr, r.stderr)
    h = R(sc.cwd, "help")
    S.ok("`fwx help` lists wave", "wave" in h.stdout, h.stdout)


def counting(runs, mark="x"):
    """A check that passes and leaves one line in `runs`: how many times it ran, outside the repository."""
    return "echo %s >> %s" % (mark, shlex.quote(runs))


def ran(runs):
    return len(open(runs).read().split()) if os.path.exists(runs) else 0


def evidence_rows(sc):
    return state.read_rows(os.path.join(sc.part, "audit.tsv"))


def case_base_reuse(R, S):
    runs = os.path.join(helpers.mkdtemp("fwx-runs-"), "runs")
    sc = Scene(recipe=[counting(runs)])
    base = sc.head()
    r1 = sc.prepare(R)
    S.eq("reuse: the first wave new runs the checks once", (r1.returncode, ran(runs)), (0, 1))
    S.eq("reuse: the green base is recorded as one evidence row of the sha, with the checks it ran",
         [(x.get("kind"), x.get("sha"), x.get("rc"), [c["cmd"] for c in json.loads(x["detail"])["commands"]]) for x in evidence_rows(sc)],
         [("evidence", base, "0", [counting(runs)])])
    r2 = sc.prepare(R)
    S.eq("reuse: a second wave new on the same base runs no check", (r2.returncode, ran(runs)), (0, 1))
    S.ok("reuse: and says it reused the record of the sha", "base checks: reused the passing record of %s" % base[:7] in r2.stderr, r2.stderr)
    S.eq("reuse: it writes no second row", len(evidence_rows(sc)), 1)
    sc.commit("more.txt", "another commit")
    r3 = sc.prepare(R)
    S.eq("reuse: stale record, a record of an older sha stands in for nothing: the checks run again", (r3.returncode, ran(runs)), (0, 2))
    helpers.write(sc.repo, ".claude/fwx.json", json.dumps({"schema": 1, "project": {"checks": [counting(runs, "y")]}}))
    r4 = sc.prepare(R)
    S.eq("reuse: a record of other checks on the same sha stands in for nothing: the checks run again", (r4.returncode, ran(runs)), (0, 3))
    r5 = sc.prepare(R)
    S.eq("reuse: the new checks are recorded and reused in turn", (r5.returncode, ran(runs)), (0, 3))
    bad = Scene(recipe=[counting(runs, "z") + "; exit 3"])
    codes = (bad.prepare(R).returncode, bad.prepare(R).returncode)
    S.eq("reuse: a red base leaves no record, so the next run runs the checks again", (codes, ran(runs), bad.audit_exists()), ((1, 1), 5, False))


def case_base_reuse_sibling(R, S):
    """A phase with several part folders on one base: a green record in a sibling part's audit.tsv stands in for the run, as one in the
    part's own does (DTC-117). Seen failing before the fix: "sibling: a green record in another part of the phase is reused, no check
    runs: got (0, 2), want (0, 1)" (the part ran the checks again). A record of another sha in a sibling stands in for nothing."""
    runs = os.path.join(helpers.mkdtemp("fwx-runs-"), "runs")
    sc = Scene(recipe=[counting(runs)], sub=True)
    other = os.path.join(sc.phase, "03.2-gamma")
    os.makedirs(other)
    green = lambda sha: state.append_audit(other, "evidence", sha=sha, rc=0, detail=json.dumps(
        {"sha": sha, "clean": True, "source": "profile", "commands": [{"cmd": counting(runs), "rc": 0}], "rc": 0}))
    green("0" * 40)
    r0 = sc.prepare(R)
    S.eq("sibling: a sibling's record of another sha is not reused: the checks run", (r0.returncode, ran(runs)), (0, 1))
    sc.commit("more.txt", "another commit")
    green(sc.head())
    r1 = sc.prepare(R)
    S.eq("sibling: a green record in another part of the phase is reused, no check runs", (r1.returncode, ran(runs)), (0, 1))
    S.ok("sibling: and says it reused the record of the sha", "base checks: reused the passing record of %s" % sc.head()[:7] in r1.stderr, r1.stderr)
    S.eq("sibling: the part writes no row of its own for the reused base (only the one of r0 stands)", len(evidence_rows(sc)), 1)


def case_base_reuse_sibling_edges(R, S):
    """DTC-117 review. Seen failing before the fix: "sibling bytes: another part's audit.tsv that is not UTF-8 does not block this part:
    got (1, ...UnicodeDecodeError..." and the same for a directory named audit.tsv (IsADirectoryError): `wave new` crashed on a file of
    another part. A sibling record on the same sha for other commands stands in for nothing."""
    runs = os.path.join(helpers.mkdtemp("fwx-runs-"), "runs")

    def sibling(sc, name):
        folder = os.path.join(sc.phase, name)
        os.makedirs(folder)
        return folder

    def green(folder, sha, cmd):
        state.append_audit(folder, "evidence", sha=sha, rc=0, detail=json.dumps(
            {"sha": sha, "clean": True, "source": "profile", "commands": [{"cmd": cmd, "rc": 0}], "rc": 0}))

    sc = Scene(recipe=[counting(runs)], sub=True)
    with open(os.path.join(sibling(sc, "03.2-gamma"), "audit.tsv"), "wb") as f:
        f.write(b"\xff\xfe")
    os.makedirs(os.path.join(sibling(sc, "03.3-delta"), "audit.tsv"))
    r = sc.prepare(R)
    S.eq("sibling bytes: another part's audit.tsv that is not UTF-8, or a directory, does not block this part: it runs the checks",
         (r.returncode, ran(runs), "Traceback" in r.stderr), (0, 1, False))
    sc = Scene(recipe=[counting(runs)], sub=True)
    with open(os.path.join(sibling(sc, "03.2-gamma"), "audit.tsv"), "wb") as f:
        f.write(b"\xff\xfe")
    green(sibling(sc, "03.3-delta"), sc.head(), counting(runs))
    r = sc.prepare(R)
    S.eq("sibling bytes: an unreadable audit beside a readable one: the readable record is reused", (r.returncode, ran(runs)), (0, 1))
    sc = Scene(recipe=[counting(runs)], sub=True)
    green(sibling(sc, "03.2-gamma"), sc.head(), counting(runs, "other"))
    r = sc.prepare(R)
    S.eq("sibling commands: a sibling record on the same sha for other commands is not reused: the checks run", (r.returncode, ran(runs)), (0, 2))


def case_base_moved(R, S):
    """A base check that commits (HEAD moves) proves nothing about the sha it started at, so no green row of that sha may be written
    for a later `fwx wave new` to reuse. Seen failing before the fix (DTC-77, CodeRabbit on PR 222): "moved: a check that commits: exit:
    got (0, 1), want (2, 0)" (it exited 0 and wrote one evidence row of the old sha). A check that only leaves a file is not a move: `fwx
    verify` counts `clean` as `HEAD == sha` too (case_worktree_checks leaves one and passes)."""
    sc = Scene(recipe=["git -c user.name=t -c user.email=t@example.test commit -q --allow-empty -m moved"])
    r = sc.prepare(R)
    green = [x for x in evidence_rows(sc) if x.get("kind") == "evidence"] if sc.audit_exists() else []
    S.eq("moved: a check that commits: exit", (r.returncode, len(green)), (2, 0))
    S.eq("moved: a check that commits: stdout empty", r.stdout, "")
    S.ok("moved: a check that commits: the refusal says 'HEAD moved'", "HEAD moved" in r.stderr, "stderr %r" % r.stderr[:300])


def timeout_run(recipe, seconds, R):
    """`fwx wave new` as the command runs it, on a project whose `check_timeout_s` is `seconds` (DTC-113; the limit used to be patched into
    `run_check`'s default, which the configured limit replaced): (scene, exit code, stdout, stderr)."""
    sc = Scene(recipe=recipe, config={"project": {"checks": list(recipe), "check_timeout_s": seconds}})
    r = sc.prepare(R)
    return sc, r.returncode, r.stdout, r.stderr


def case_base_timeout(R, S):
    slow = "%s -c 'import time; time.sleep(30)'" % shlex.quote(sys.executable)
    sc, code, out_, err = timeout_run([slow], 1, R)
    S.eq("timeout: a base check that outlives its limit is NOT RUN, exit 77, nothing on stdout", (code, out_), (77, ""))
    S.ok("timeout: the message says NOT RUN, names the check and the limit, and is not the red-base line",
         "NOT RUN" in err and "timed out after 1 s" in err and "time.sleep(30)" in err and "is red" not in err, err)
    S.ok("timeout: and says how to go on", "Run it again" in err, err)
    # PR 223 review. Seen red: FAIL: timeout: a suite that needs longer is told to raise project.check_timeout_s: NOT RUN: the base checks at ...
    S.ok("timeout: a suite that needs longer is told to raise project.check_timeout_s", "raise `project.check_timeout_s`" in err, err)
    S.ok("timeout: nothing is recorded as a pass or a failure, and no round is spent", not sc.audit_exists())
    _, code, out_, err = timeout_run(["echo boom; exit 3", slow], 1, R)
    S.eq("timeout: a check that is red beside one that timed out is still a red base", (code, json.loads(out_ or "{}").get("status")), (1, "needs-owner"))
    S.eq("timeout: a check inside its limit is not affected", timeout_run(["true"], 1, R)[1], 0)
    _, code, out_, err = timeout_run([slow], 2, R)
    S.ok("timeout: the message names the limit the project set (2 s), not a fixed one", code == 77 and "timed out after 2 s" in err, "exit %s: %s" % (code, err[:300]))


def tool_dir(gh=None, orca=True):
    """A PATH of its own: git and the shells, an `orca` that does nothing unless `orca` is False, and `gh` only when `gh` is given (the shell text of a
    fake: it logs its arguments to `calls`, next to it, and then runs `gh`). Without one, no gh exists for the run, whatever this machine has installed."""
    d = helpers.mkdtemp("fwx-tools-")
    if orca:
        os.symlink(os.path.join(orca_dir(), "orca"), os.path.join(d, "orca"))
    for tool in ("git", "bash", "sh"):
        found = shutil.which(tool)
        if found:
            os.symlink(found, os.path.join(d, tool))
    if gh is not None:
        fake = os.path.join(d, "gh")
        open(fake, "w").write('#!/bin/sh\necho "$@" >> %s\n%s\n' % (shlex.quote(os.path.join(d, "calls")), gh))
        os.chmod(fake, 0o755)
    return d


def case_base_ci(R, S):
    """A base sha that GitHub ran the CI workflow on, for a push to the default branch, with every such run completed and successful, is not
    run again here. The fake `gh` answers what `--jq` would print, one tab-separated `path status conclusion` line per workflow run, and
    only for the exact query wave new must send (`actions/runs?head_sha=<base>&event=push&branch=<default branch>`): any other query
    makes it exit 1, so a return to a query that also sees pull request runs (they may skip suites) runs the checks here and fails the green case.
    A CI answer writes no evidence row (no check ran here); anything but a lone green answer runs the checks as before.
    Seen failing against the first version of this fix (the check-runs query, an ancestry test, a row with source ci; no origin/master in the toy):
      FAIL: ci green: the checks are not run here: got (0, 1), want (0, 0)
      FAIL: ci green: says CI passed: got 'fwx wave new: base checks: CI not used (there is no origin/master here); running the checks here\\n'
      FAIL: ci green: no evidence row: got ['profile'], want []
      FAIL: ci green: runs of other workflows are ignored: got (0, 1, False), want (0, 0, True)
    The fall-back cases hold at that head too (it never trusted the push query); the controls in MUTANTS show them able to fail."""
    url = "https://github.com/example/toy.git"
    runs = os.path.join(helpers.mkdtemp("fwx-runs-"), "runs")
    CI = ".github/workflows/ci.yml"

    def scene(origin=url, branch="master"):
        project = {"checks": [counting(runs)]}
        if branch is not None:
            project["default_branch"] = branch
        sc = Scene(recipe=[counting(runs)], config={"project": project})
        if origin:
            helpers.git(sc.repo, "remote", "add", "origin", origin)
        return sc

    def stub(sc, lines, branch="master", tail=""):
        """The fake gh: `lines` is what the push query prints ((path, status, conclusion) rows); any other query is an error."""
        text = "".join('printf "%s\\t%s\\t%s\\n"' % row + "\n" for row in lines)
        want = "repos/example/toy/actions/runs?head_sha=%s&event=push&branch=%s&per_page=100" % (sc.head(), branch)
        return ('case "$*" in "api %s --jq "*) ;; *) echo "unexpected query: $*" >&2; exit 1;; esac\n' % want) + text + tail

    def go(sc, tools):
        before = ran(runs)
        r = sc.prepare(R, env={"PATH": tools})
        return r, ran(runs) - before

    def asked(tools):
        return open(os.path.join(tools, "calls")).read() if os.path.exists(os.path.join(tools, "calls")) else ""

    def source_rows(sc):
        return [json.loads(x["detail"])["source"] for x in evidence_rows(sc) if x.get("kind") == "evidence"]

    ok = (CI, "completed", "success")
    sc = scene()
    base = sc.head()
    tools = tool_dir(stub(sc, [ok]))
    r, n = go(sc, tools)
    S.eq("ci green: the checks are not run here", (r.returncode, n), (0, 0))
    S.ok("ci green: says CI passed", "base checks: CI passed %s (%s on master, success)" % (base[:7], CI) in r.stderr, "got %r" % r.stderr)
    S.eq("ci green: no evidence row", source_rows(sc), [])
    calls = asked(tools)
    S.ok("ci green: asked GitHub for this repository, this exact sha, push runs of the default branch",
         calls.count("repos/example/toy/actions/runs?head_sha=%s&event=push&branch=master" % base) == 1, calls)
    r2, n2 = go(sc, tools)
    S.ok("ci green: the next wave new asks GitHub again and still runs and writes nothing",
         (r2.returncode, n2, source_rows(sc), len(asked(tools).splitlines())) == (0, 0, [], 2), r2.stderr)
    sc = scene()
    r, n = go(sc, tool_dir(stub(sc, [("other", "x", "y"), ("%s" % ".github/workflows/checks.yml", "completed", "success"), ok])))
    S.eq("ci green: runs of other workflows are ignored", (r.returncode, n, "CI passed" in r.stderr), (0, 0, True))
    # GitHub may give a run's path with its ref, as ci_gate._runs already allows. Red before the strip:
    #   FAIL: ci green: a run path that carries its ref is the workflow's: got (0, 1, False), want (0, 0, True)
    sc = scene()
    r, n = go(sc, tool_dir(stub(sc, [(CI + "@refs/heads/master", "completed", "success")])))
    S.eq("ci green: a run path that carries its ref is the workflow's", (r.returncode, n, "CI passed" in r.stderr), (0, 0, True))
    for label, lines, tail in [
            ("only a pull request run (the push query finds nothing)", [], ""),
            ("another workflow's push run is green", [(".github/workflows/checks.yml", "completed", "success")], ""),
            ("the push run is in progress", [(CI, "in_progress", "")], ""),
            ("the push run is queued", [(CI, "queued", "")], ""),
            ("the push run failed", [(CI, "completed", "failure")], ""),
            ("the push run was skipped", [(CI, "completed", "skipped")], ""),
            ("one push run green, another failed", [ok, (CI, "completed", "failure")], ""),
            ("one push run green, another in progress", [ok, (CI, "in_progress", "")], ""),
            ("gh exits non-zero, even after printing success", [ok], "exit 1\n")]:
        sc = scene()
        r, n = go(sc, tool_dir(stub(sc, lines, tail=tail)))
        S.eq("ci not used, %s: the checks run here" % label, (r.returncode, n), (0, 1))
        S.ok("ci not used, %s: one line says why" % label, r.stderr.count("base checks: CI not used") == 1 and "CI passed" not in r.stderr, r.stderr)
        S.eq("ci not used, %s: the row is the local one, not CI's" % label, source_rows(sc), ["profile"])
    for label, origin, branch, gh in [
            ("no default_branch", url, None, True),
            ("an empty default_branch", url, "", True),
            ("gh is not installed", url, "master", False),
            ("the origin is not on GitHub", "https://git.example.org/o/r.git", "master", True),
            ("there is no origin", None, "master", True)]:
        sc = scene(origin, branch)
        r, n = go(sc, tool_dir(stub(sc, [ok], branch=branch or "") if gh else None))
        S.eq("ci not used, %s: the checks run here" % label, (r.returncode, n), (0, 1))
        S.ok("ci not used, %s: one line says why" % label, r.stderr.count("base checks: CI not used") == 1 and "CI passed" not in r.stderr, r.stderr)
        S.eq("ci not used, %s: the row is the local one, not CI's" % label, source_rows(sc), ["profile"])
    sc = scene(branch="main")  # a green push run of another branch name than the project's default branch is not asked for, so it is not found
    r, n = go(sc, tool_dir(stub(sc, [ok], branch="master")))
    S.eq("ci not used, the query names the configured branch (main), the stub wants master: the checks run here", (r.returncode, n), (0, 1))


def case_nested(R, S):
    """A workspace whose code lives in nested repos (DTC-64): a part is prepared in a worktree of the repo it works in, and in no other.
    Seen red on the code before the check existed (the toy has `a` and `b` declared, the part names `a`):
      FAIL: nested: part of repo a from a worktree of the workspace: exit: got 0, want 2
      FAIL: nested: part of repo a from a worktree of repo b: exit: got 0, want 2
      FAIL: nested: a part of the workspace from a worktree of repo a: exit: got 0, want 2"""
    checks = {"a": ["test -f MARK_A"], "b": ["test -f MARK_B"]}
    sc = Scene(nested=checks, tasks=[task("T1", 1, ["src/x.py"])])
    ws_wt, b_wt = sc.worktree(None), sc.worktree("b")
    for label, cwd, there in (("a worktree of the workspace", ws_wt, sc.repo), ("a worktree of repo b", b_wt, sc.nested["b"])):
        r = sc.prepare(R, cwd=cwd)
        who = "nested: part of repo a from %s" % label
        refused(S, who, sc, r, "repo a")
        S.ok("%s: the refusal names the repo's path" % who, sc.nested["a"] in r.stderr, "stderr %r" % r.stderr[:300])
        S.ok("%s: the refusal names the checkout" % who, cwd in r.stderr, "stderr %r" % r.stderr[:300])
    ws = Scene(nested=checks, part_repo=None, tasks=[task("T1", 1, ["src/x.py"])])
    refused(S, "nested: a part of the workspace from a worktree of repo a", ws, ws.prepare(R, cwd=ws.worktree("a")), "workspace")
    a = ok_args(S, "nested: part of repo a from a's worktree", sc.prepare(R))
    S.eq("nested: the checkout is a's worktree", a.get("checkout"), sc.cwd)
    S.eq("nested: the configuration is the workspace's file", (a.get("paths") or {}).get("config"), os.path.join(sc.repo, ".claude", "fwx.json"))
    S.eq("nested: the briefs are in the workspace's state folder", os.path.dirname(os.path.dirname(os.path.dirname(((a.get("waves") or [{}])[0].get("tasks") or [{}])[0].get("brief") or ""))),
         os.path.join(sc.repo, ".git", "fwx", "runs"))
    rows = [x for x in state.read_rows(os.path.join(sc.part, "audit.tsv")) if x.get("kind") == "evidence"]
    S.eq("nested: the base ran a's checks, not the workspace's", [c["cmd"] for c in json.loads(rows[0]["detail"])["commands"]] if rows else None, checks["a"])
    S.ok("nested: nothing of fwx's is made in a's own .git", not os.path.exists(os.path.join(sc.nested["a"], ".git", "fwx")))


def case_orca_missing(R, S):
    """`wave run` drives every agent as an Orca worker, so a session-plane `wave new` (and the `wave run` that starts with it) on a machine with no `orca` on PATH
    refuses before the base checks (exit 2, one line naming what to install) instead of letting the run fail late with `orca: orca repo list: [Errno 2] No such
    file or directory: 'orca'` and a failed run left behind. The factory plane has its own seam and is not asked. PATH here is the shells and the VCS only.
    Seen failing on the code before the preflight:
      FAIL: orca missing: exit: got 0, want 2
      FAIL: orca missing: the base checks did not run: got 1, want 0
      FAIL: orca missing: the refusal names orca and what to install: stderr 'fwx wave new: base checks: CI not used (project.default_branch is not set); running the checks here\\n'"""
    runs = os.path.join(helpers.mkdtemp("fwx-runs-"), "runs")
    sc = Scene(recipe=[counting(runs)])
    r = sc.prepare(R, env={"PATH": tool_dir(orca=False)})
    S.eq("orca missing: exit", r.returncode, 2)
    S.eq("orca missing: stdout empty", r.stdout, "")
    S.eq("orca missing: the base checks did not run", ran(runs), 0)
    S.ok("orca missing: the refusal names orca and what to install", "orca" in r.stderr and "install Orca" in r.stderr and len(r.stderr.strip().splitlines()) == 1,
         "stderr %r" % r.stderr[:300])
    S.ok("orca missing: nothing written", not sc.audit_exists())
    r = sc.prepare(R, plane="factory", env={"PATH": tool_dir(orca=False)})
    S.eq("orca missing: the factory plane does not need it", (r.returncode, ran(runs)), (0, 1))


def start(R, sc):
    """`wave new` of `sc` started and not waited for: a Popen with both pipes, in the toy's environment."""
    return subprocess.Popen([sys.executable, os.path.join(R.root, "bin", "fwx"), "wave", "new", "--part-dir", sc.part, "--plane", "session",
                             "--branch", "phase"], cwd=sc.cwd, env=helpers.clean_env(**sc.env), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def hold_gate(sc):
    """The project's gate lock, held by the test: the open file (close it to let go)."""
    folder = os.path.join(sc.repo, ".git", "fwx")
    os.makedirs(folder, exist_ok=True)
    held = open(os.path.join(folder, "gate.lock"), "a")
    fcntl.flock(held, fcntl.LOCK_EX)
    return held


def wait_for_gate(p):
    """True once `p` (a `wave new` started while the test holds the gate lock) has said on stderr that it waits for it, False if its stderr ended
    first (it ran its check, or died). A guard kills a run that does neither in a minute, so a broken run cannot hang the suite."""
    guard = threading.Timer(60, p.kill)
    guard.start()
    try:
        return any("waiting for another gate" in line for line in p.stderr)
    finally:
        guard.cancel()


def case_base_gate_lock(R, S):
    """Concurrency 8: the base checks of `wave new` take the project's gate lock (`.git/fwx/gate.lock`, the one `fwx verify` holds), so
    two runs on one machine do not run full recipes at once and push each other past `check_timeout_s`. The test holds the lock: the
    run must say it waits and run no check until the lock is let go; with nobody holding it, it must not wait.
    Seen red: FAIL: gate lock: the base check waits for the held gate lock: got (False, 1), want (True, 0)
    (stderr never said `waiting for another gate`, and the check had already run once)."""
    marker = os.path.join(helpers.mkdtemp("fwx-gate-"), "ran")
    sc = Scene(recipe=[counting(marker)])
    held = hold_gate(sc)
    try:
        p = start(R, sc)
        S.eq("gate lock: the base check waits for the held gate lock", (wait_for_gate(p), ran(marker)), (True, 0))
    finally:
        held.close()
    p.communicate()
    S.eq("gate lock: let go, the run goes on and the check runs once", (p.returncode, ran(marker)), (0, 1))
    free = Scene(recipe=[counting(marker)])
    r = free.prepare(R)
    S.eq("gate lock: nobody holds it: no wait said", (r.returncode, "waiting for another gate" in r.stderr), (0, False))


def case_run_id_claimed(R, S):
    """Concurrency 14: the run id is claimed with an `os.mkdir` when it is chosen, not counted from folders that appear minutes
    later (after the base checks), so two `wave new` of one part at one base get two ids. The overlap is made, not hoped for: the test holds
    the gate lock, so each run has chosen its id and then waits at the base check, and lets go only once both have said so. A run refused after the
    claim gives the number back: no empty folder is left.
    Seen red on master before either fix, first FAIL: run id: both runs chose their id and wait at the base check: got [False, False], want [True, True]
    (no gate lock yet); with the lock and the id still counted (the MUTANTS row), the same two runs: FAIL: run id: two wave new on one part and base:
    got ([0, 2], ['01-alpha-4f124b0-1']), want ([0, 0], ['01-alpha-4f124b0-1', '01-alpha-4f124b0-2'])
    (the second took the same id, and its stderr said `cannot write the briefs of the run in .../runs/01-alpha-<sha7>-1: [Errno 17] File exists`)."""
    sc = Scene()
    held = hold_gate(sc)
    try:
        procs = [start(R, sc), start(R, sc)]
        S.eq("run id: both runs chose their id and wait at the base check", [wait_for_gate(p) for p in procs], [True, True])
    finally:
        held.close()
    done = [p.communicate() for p in procs]
    runs = sorted(a["run"] for a in (args_of(type("r", (), {"stdout": o})) for o, _ in done) if a)
    want = ["%s-%s-%d" % (PHASE, sc.head()[:7], n) for n in (1, 2)]
    S.eq("run id: two wave new on one part and base", ([p.returncode for p in procs], runs), ([0, 0], want))
    folders = sorted(os.listdir(os.path.join(sc.repo, ".git", "fwx", "runs")))
    S.eq("run id: each run has its folder, with its briefs", (folders, all(os.listdir(os.path.join(sc.repo, ".git", "fwx", "runs", f)) for f in folders)),
         (want, True))
    bad = Scene(recipe=["false"])
    r = bad.prepare(R)
    left = os.listdir(os.path.join(bad.repo, ".git", "fwx", "runs")) if os.path.isdir(os.path.join(bad.repo, ".git", "fwx", "runs")) else []
    S.eq("run id: a red base is refused and leaves no empty run folder", (r.returncode, left), (1, []))


CASES = [case_base, case_models, case_clash, case_red_base, case_ignored, case_default_branch, case_plan, case_base_ref,
         case_unattended, case_cap, case_security, case_small_plan, case_done, case_worktree_checks, case_subphase, case_fix_options, case_from_gate, case_check_base,
         case_check_base_moves_fresh, case_scratch, case_dispatch, case_base_reuse, case_base_reuse_sibling, case_base_reuse_sibling_edges, case_base_moved, case_base_timeout, case_base_ci, case_nested, case_base_gate_lock, case_run_id_claimed, case_orca_missing]

# ---------------------------------------------------------------------------------------------------- the controls
# (case, file, old line, new line, the FAIL text it must produce); each `old` is in the file exactly once, and a control
# whose `old` has gone is an error, never a silent pass.
P, B, CG = "lib/fwx/execute/prepare.py", "lib/fwx/execute/base.py", "lib/fwx/core/ci_gate.py"  # CG: where the base check of CI lives (09.6 T64)
MUTANTS = [
    ("orca not asked for", case_orca_missing, P, "    need_orca(plane, environ)\n", "", "orca missing: exit: got 0, want 2"),
    ("orca asked for on the factory plane too", case_orca_missing, P, 'if plane == "session" and shutil.which', "if shutil.which",
     "orca missing: the factory plane does not need it"),
    ("clash not marked", case_clash, P, 'serial = any(c["wave"] == n for c in clashes)', "serial = False", "wave 1 serial=False, want True"),
    ("red base not run", case_red_base, P, "results = [verify.run_check(c, top, timeout) for c in recipe]", "results = []",
     "prepare exit 0 on a red base"),
    ("CI: a run that is not completed and green is trusted", case_base_ci, CG, "    if bad:\n", "    if False:\n",
     "ci not used, the push run is in progress: the checks run here"),
    ("CI: another workflow's run counts", case_base_ci, CG, "for x in rows if x[0].split(\"@\")[0] == CI_WORKFLOW]", "for x in rows]",
     "ci not used, another workflow's push run is green: the checks run here"),
    ("CI: the query sees pull request runs", case_base_ci, CG, "head_sha=%s&event=push&branch=%s", "head_sha=%s&branch=%s",
     "ci green: the checks are not run here"),
    ("CI: no default branch is trusted", case_base_ci, CG, "    if not isinstance(branch, str) or not branch:\n", "    if False:\n",
     "ci not used, no default_branch: the checks run here"),
    ("CI: gh's exit status ignored", case_base_ci, CG, "if r.returncode != 0:", "if False:",
     "ci not used, gh exits non-zero, even after printing success: the checks run here"),
    ("CI: a CI answer leaves an evidence row", case_base_ci, P, "    if ci_gate.base_green(top, base, say, cfg):\n",
     "    if ci_gate.base_green(top, base, say, cfg):\n        _remember(part, base, recipe, folders, cfg)\n", "ci green: no evidence row"),
    ("record of another sha stands in", case_base_reuse, P, 'row.get("sha") != base or ', "",
     "reuse: stale record, a record of an older sha stands in for nothing"),
    ("sibling part's record not read", case_base_reuse_sibling, P, "    for d in own + siblings:\n", "    for d in own:\n",
     "sibling: a green record in another part of the phase is reused"),
    ("sibling's unreadable audit blocks", case_base_reuse_sibling_edges, P, "            if d in own:\n", "            if True:\n",
     "sibling bytes: another part's audit.tsv that is not UTF-8"),
    ("record of other checks stands in", case_base_reuse, P, "if got == [(c, 0) for c in recipe] or ", "if True or ",
     "reuse: a record of other checks on the same sha stands in for nothing"),
    ("green base not recorded", case_base_reuse, P, "        _remember(part, base, recipe, {part, phase}, cfg)\n", "        pass\n",
     "reuse: the green base is recorded as one evidence row"),
    ("moved base recorded as green", case_base_moved, P, "        _unmoved(top, base)\n", "        pass\n", "moved: a check that commits: exit"),
    ("timeout is red",case_base_timeout, P, 'red = [r for r in results if r["rc"] != 0 and not r["timed_out"]]', 'red = [r for r in results if r["rc"] != 0]',
     "timeout: a base check that outlives its limit is NOT RUN"),
    ("timeout hides a red check", case_base_timeout, P, "if not red and late:", "if late:", "timeout: a check that is red beside one that timed out"),
    ("ignored file allowed", case_ignored, P, "ignored = _ignored(top, tasks)", "ignored = []", "prepare exit 0 with ignored config/forge.json"),
    ("default branch allowed", case_default_branch, P, "if branch in _defaults(top, cfg):", "if False:", "the refusal names the default branch"),
    ("baseRef not read", case_base_ref, P, "value = _base_ref(top, main, environ)", 'value = "head"', "prepare exit 0 with baseRef absent"),
    ("baseRef only from local", case_base_ref, P, 'os.path.join(conf, "settings.json"),', 'os.path.join(conf, "none.json"),', "baseRef from the user's settings: exit"),
    ("unattended never set", case_unattended, P, '"unattended": plane == "factory" or unattended,', '"unattended": False,',
     "factory args.unattended False, want True"),
    ("cap not read", case_cap, P, 'cap = _cap(cfg, plane == "factory" or unattended)', "cap = 3",
     "cap: per_project.executor wins in both kinds"),
    ("cap: the kind is always supervised", case_cap, P, 'cap = _cap(cfg, plane == "factory" or unattended)', "cap = _cap(cfg, False)",
     "cap: no limits in the file: 3 with the owner present, 4 with nobody"),
    ("done from every branch", case_done, P, '"log", "refs/heads/" + branch,', '"log", "--all",', "a trailer on another branch is not done"),
    ("checks from the checkout", case_worktree_checks, P, "return config.load(top)",
     'return dict(config.DEFAULTS, project=dict(config.DEFAULTS["project"], checks=[]))', "from a worktree: exit: got (2,"),
    ("subphase as a phase", case_subphase, P, "if _is_subphase(part) else part", "if False else part", "subphase: context.md is the parent's"),
    ("postmortem from the subphase", case_subphase, P, 'why = _security_why(data, owner["postmortem"], cfg)',
     'why = _security_why(data, paths["postmortem"], cfg)', "subphase: exit: got (2,"),
    ("a normal plan may skip the postmortem", case_small_plan, P, 'if data["size"]["tag"] != "small":', "if False:",
     "normal, no postmortem, with security_review: exit"),
    ("a missing security_review defaults to false", case_small_plan, P, 'if "security_review" not in data:',
     'if data.setdefault("security_review", False) is None:', "small, no postmortem, no security_review: exit"),
    ("the planner's security_review ignored", case_small_plan, P, 'why = ["plan.md security_review is true"] if data["security_review"] else []',
     "why = []", "small: security_review true on a file no glob protects"),
    ("a protected path does not force the review", case_small_plan, P, "        if hit:\n", "        if False:\n",
     "small: a protected path forces the review"),
    ("from gate, the head as the base", case_from_gate, P, "base = _part_base(top, branch, name)", "base = verify.head(top)", "the base is where the part's first run started"),
    ("from gate runs the base", case_from_gate, P, "red = None if gating else _base_is_green(", "red = _base_is_green(", "from gate: exit"),
    ("from gate with a task not done", case_from_gate, P, "        if todo:\n", "        if False:\n", "from gate, a task not done"),
    ("all done, no hint", case_from_gate, P, "    if not gating and not revert and not fixing and tasks and len(_done(top, branch, name, tasks)) == len(tasks):",
     "    if False:", "all done without --from: prepare still exits 0 and says on stderr"),
    ("check-base by merge-base", case_check_base, B, "if not head.startswith(sha):",
     'if git(top, "merge-base", "--is-ancestor", sha, "HEAD").returncode:', "an ancestor of HEAD is another base"),
    ("scratch folder not ignored", case_scratch, B, 'f.write("*\\n")', 'f.write("\\n")', "scratch: with a report and a TMPDIR file in it the worktree is clean"),
    ("scratch under .git", case_scratch, B, 'folder = os.path.join(os.path.realpath(top), AGENT_DIR, run, unit)',
     'folder = os.path.join(out(top, "rev-parse", "--path-format=absolute", "--git-common-dir"), AGENT_DIR, run, unit)',
     "scratch: it prints the folder, inside the worktree"),
    ("fresh: no cleanliness check", case_check_base_moves_fresh, B, 'if not branch or out(top, "status", "--porcelain", "--untracked-files=normal") != "":', "if not branch:",
     "moves-fresh: a modified file: exit 0, want 42"),
    ("fresh: untracked files left to git's config", case_check_base_moves_fresh, B, '"--porcelain", "--untracked-files=normal"', '"--porcelain"',
     "moves-fresh: an untracked file with status.showUntrackedFiles=no: exit 0, want 42"),
    ("move: no prefix check", case_check_base_moves_fresh, B, "full.startswith(sha) and ", "",
     "moves-fresh: a sha that a ref of the same name shadows: exit 0, want 42"),
    ("fresh: no reflog check", case_check_base_moves_fresh, B, 'return len(log.splitlines()) == 1 and log.startswith("branch: Created from")',
     "return True", "moves-fresh: a commit of its own: exit 0, want 42"),
    ("fresh: default branch allowed", case_check_base_moves_fresh, B, "if branch in default:", "if False:",
     "moves-fresh: the default branch's name: exit 0, want 42"),
    ("check-base in the main checkout", case_check_base, B, "if not linked(top):", "if False:", "the main checkout: exit 0, want 42"),
    ("base checks skip the gate lock", case_base_gate_lock, P, "    with verify.gate_lock(top):  #", "    if True:  #",
     "gate lock: the base check waits for the held gate lock"),
    ("run id looked at, not claimed", case_run_id_claimed, P, 'os.mkdir(os.path.join(runs, "%s%d" % (prefix, n)))',
     'os.path.isdir(os.path.join(runs, "%s%d" % (prefix, n))) and exec("raise FileExistsError")',
     "run id: two wave new on one part and base"),
    ("a refused run keeps its folder", case_run_id_claimed, P, "                os.rmdir(folder)\n", "                pass\n",
     "run id: a red base is refused and leaves no empty run folder"),
    ("the part's repo not checked", case_nested, P, "    if have != want:\n", "    if False:\n",
     "nested: part of repo a from a worktree of the workspace: exit: got 0, want 2"),
]


def mutant_tree(path, old, new):
    dest = helpers.mkdtemp("fwx-wave-mutant-")
    for d in ("bin", "lib", "data", "templates"):
        if os.path.isdir(os.path.join(ROOT, d)):
            shutil.copytree(os.path.join(ROOT, d), os.path.join(dest, d), ignore=shutil.ignore_patterns("__pycache__"))
    p = os.path.join(dest, path)
    text = open(p, encoding="utf-8").read()
    assert text.count(old) == 1, "control: %r is in %s %d times, want 1" % (old, path, text.count(old))
    open(p, "w", encoding="utf-8").write(text.replace(old, new))
    return dest


if __name__ == "__main__":
    real = runner(ROOT)
    for case in CASES:
        case(real, s)
    for name, case, path, old, new, needle in MUTANTS:
        m = helpers.FirstFail(lambda f, needle=needle: needle in f)  # the control reads one FAIL: the case stops at it
        try:
            tree = mutant_tree(path, old, new)
        except (AssertionError, OSError) as e:
            s.ok("control %s: built" % name, False, str(e))
            continue
        m.run(case, runner(tree), m)
        s.ok("control %s: the case fails" % name, bool(m.fails), "the mutant passed all %d checks" % m.checks)
        s.ok("control %s: fails with %r" % (name, needle), any(needle in f for f in m.fails),
             "FAILs: %s" % "; ".join(f[:140] for f in m.fails[:3]))
    s.done()
