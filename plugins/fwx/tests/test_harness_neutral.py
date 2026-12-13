#!/usr/bin/env python3
"""The fwx CLI serves Claude Code, Codex and agy alike: a role's worker runs the agent `.claude/fwx.json` names for it (`agents`,
default `claude`, so a file without the key behaves as before), its model is checked against that agent's names, `wave run` passes the
agent to `orca worker-start`, and the session id is read from the harness's own variable (agy: ANTIGRAVITY_CONVERSATION_ID, probed live;
Codex: CODEX_THREAD_ID, from its docs, unproven live; Claude Code: CLAUDE_CODE_SESSION_ID) or the explicit argument.

Orca is faked at its one seam, `orca.call` (every `orca` command fwx runs goes through it): the argv is recorded and a JSON envelope
answered, as the real `orca` prints it.

Seen red before the change:
  FAIL: a role configured antigravity loads: raised ConfigError: ...models.executor.small is 'gemini-4-neon-high', not a model alias (sonnet, opus, haiku, fable)...
  FAIL: orca.start passes the agent: raised TypeError: start() got an unexpected keyword argument 'agent'
  FAIL: wave run's launch starts the role's agent: got ['--agent', 'claude', '--model', 'gemini-4-neon-high'], want ['--agent', 'antigravity', ...]
  FAIL: agy's ANTIGRAVITY_CONVERSATION_ID is the session id: got None, want 'agy-1'
  FAIL: the no-session error names every harness, not Claude Code alone: got 'no session id: pass one or run inside Claude Code (CLAUDE_CODE_SESSION_ID)'
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, os.path.join(helpers.ROOT, "lib"))
from fwx import config, state  # noqa: E402
from fwx.execute import orca, run as run_mod, spawn  # noqa: E402

s = helpers.Suite()
for k in ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "ANTIGRAVITY_CONVERSATION_ID"):
    os.environ.pop(k, None)


def with_file(cfg):
    repo = helpers.toy_repo()
    helpers.write(repo, config.FILE, json.dumps(cfg))
    return repo


def loads(label, cfg):
    try:
        return config.load(with_file(cfg))
    except config.ConfigError as e:
        s.ok("%s: raised ConfigError: %s" % (label, e), False)
        return None


def refused(label, cfg, needle):
    try:
        config.load(with_file(cfg))
        s.ok("%s: refused" % label, False, "it loaded")
    except config.ConfigError as e:
        s.ok("%s: refused naming %r" % (label, needle), needle in str(e), str(e))


agent_of = getattr(config, "agent", lambda c, r: None)  # absent before the change: the checks fail instead of the file


def sizes(name):
    return {z: name for z in config.SIZES}


# ---- the agent of a role and its model -------------------------------------------------------------------------------
cfg = loads("a role configured antigravity loads", {"schema": 1, "agents": {"executor": "antigravity"}, "models": {"executor": sizes("gemini-4-neon-high")}})
if cfg:
    s.eq("config.agent: the configured role", agent_of(cfg, "executor"), "antigravity")
    s.eq("config.agent: a role with no entry is claude", agent_of(cfg, "reviewer"), "claude")
cfg = loads("a file without `agents` loads as before", {"schema": 1, "models": {"executor": sizes("opus")}})
if cfg:
    s.eq("config.agent with no `agents` key: claude", agent_of(cfg, "executor"), "claude")
loads("a role configured codex with a Codex model loads", {"schema": 1, "agents": {"reviewer": "codex"}, "models": {"reviewer": sizes("gpt-5.5-codex")}})
refused("an antigravity role with a Claude alias", {"schema": 1, "agents": {"executor": "antigravity"}, "models": {"executor": sizes("sonnet")}}, "'sonnet'")
refused("a claude role with an agy model", {"schema": 1, "models": {"executor": sizes("gemini-4-neon-high")}}, "'gemini-4-neon-high'")
refused("a codex role with an agy model", {"schema": 1, "agents": {"executor": "codex"}, "models": {"executor": sizes("gemini-4-neon-high")}}, "codex")
refused("an unknown agent", {"schema": 1, "agents": {"executor": "kimi"}}, "'kimi'")
for label, bad_agent in (("list", ["claude"]), ("dict", {"a": 1}), ("int", 123)):
    refused("a non-string agent (%s)" % label, {"schema": 1, "agents": {"executor": bad_agent}}, "agents.executor")
for bad_codex in ("gpt-", "codex-", "gpt-.", "codex-."):
    refused("a malformed Codex model %r" % bad_codex, {"schema": 1, "agents": {"reviewer": "codex"}, "models": {"reviewer": sizes(bad_codex)}}, bad_codex)
refused("an agent for an unknown role", {"schema": 1, "agents": {"boss": "claude"}}, "'boss'")
refused("an antigravity role whose default model stays a Claude alias", {"schema": 1, "agents": {"planner": "antigravity"}}, "planner")

# ---- orca worker-start carries the agent -----------------------------------------------------------------------------
calls = []


def fake_call(*args, timeout=120):
    calls.append(list(args))
    return subprocess.CompletedProcess(["orca"] + list(args), 0, json.dumps({"ok": True, "result": {"dispatchId": "d-1"}}), "")


real_call = orca.call
orca.call = fake_call
try:
    try:
        orca.start("run-1", "spec.md", "gemini-4-neon-high", "/wt", "term-1", agent="antigravity")
        start = [c for c in calls if c[:2] == ["orchestration", "worker-start"]][-1]
        s.eq("orca.start passes the agent and the model", start[start.index("--agent"):start.index("--agent") + 4],
             ["--agent", "antigravity", "--model", "gemini-4-neon-high"])
    except TypeError as e:
        s.ok("orca.start passes the agent: raised TypeError: %s" % e, False)

    # wave run's launch: the role's agent from the run's arguments reaches worker-start; a state without `agents` (a run resumed from
    # before) starts claude
    for label, args, want in (("wave run's launch starts the role's agent", {"agents": {"executor": "antigravity"}}, "antigravity"),
                              ("a run whose arguments carry no agents starts claude", {}, "claude")):
        del calls[:]
        r = run_mod.Run.__new__(run_mod.Run)
        r.args, r.counts, r.st = args, {}, {"workers": {}, "worktrees": [], "terminal": "term-1"}
        r.top = r.main = r.repo = helpers.mkdtemp("fwx-launch-")
        r.run, r.part, r.orca_run = "run-1", "/p/10.6-x", "orca-run-1"
        r._check_sender = r.save = lambda *a: None
        r.note = lambda *a: None
        r.spec = lambda job, k: "spec.md"
        real_spawn, real_prep, real_list = spawn.create, orca.prepare_worker, orca.worktree_list
        spawn.create = lambda st, save, **k: {"path": k["main"]}  # the worktree's maker is spawn's, tested in test_spawn.py
        orca.prepare_worker, orca.worktree_list = (lambda *a, **k: None), (lambda *a, **k: [])
        try:
            r.launch(run_mod.Job("T1", "executor", "gemini-4-neon-high", "brief", "abc", None, branch=True))
        finally:
            spawn.create, orca.prepare_worker, orca.worktree_list = real_spawn, real_prep, real_list
        start = [c for c in calls if c[:2] == ["orchestration", "worker-start"]][-1]
        s.eq(label, start[start.index("--agent"):start.index("--agent") + 4], ["--agent", want, "--model", "gemini-4-neon-high"])
finally:
    orca.call = real_call

# ---- prepare puts each launched role's agent in the run's arguments --------------------------------------------------
src = open(os.path.join(helpers.ROOT, "lib", "fwx", "execute", "prepare.py"), encoding="utf-8").read()
s.ok("prepare writes `agents` beside `models` in the run's arguments", '"agents": {' in src and "config.agent(cfg" in src)

# ---- the session id --------------------------------------------------------------------------------------------------
for var, val in (("ANTIGRAVITY_CONVERSATION_ID", "agy-1"), ("CODEX_THREAD_ID", "codex-1"), ("CLAUDE_CODE_SESSION_ID", "cc-1")):
    os.environ[var] = val
    try:
        s.eq("%s is the session id" % var, state.session_id(), val)
    finally:
        os.environ.pop(var)
os.environ["CLAUDE_CODE_SESSION_ID"], os.environ["ANTIGRAVITY_CONVERSATION_ID"] = "cc-outer", "agy-inner"
try:
    # agy started from a Claude Code terminal inherits CLAUDE_CODE_SESSION_ID (seen live): the innermost harness's variable wins
    s.eq("in agy started from Claude Code, agy's own id", state.session_id(), "agy-inner")
    s.eq("an explicit id wins over every variable", state.session_id("given-1"), "given-1")
finally:
    os.environ.pop("CLAUDE_CODE_SESSION_ID")
    os.environ.pop("ANTIGRAVITY_CONVERSATION_ID")
try:
    state.write_session(helpers.toy_repo())
    s.ok("no session id: write_session refuses", False)
except state.StateError as e:
    msg = str(e)
    s.ok("the no-session error names every harness, not Claude Code alone", all(w in msg for w in ("Claude Code", "Codex", "agy")), "got %r" % msg)

helpers.cleanup()
s.done()
