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

Delivery per harness (14.3 T1), seen red before the change:
  FAIL: no text of skills, playbooks, agents or templates names ${CLAUDE_PLUGIN_ROOT}: 30 lines in 14 files name it: agents/demo.md:36, ...
  FAIL: fwx path playbooks/orchestrating.md: exit code: got 2, want 0   (`fwx path` is an unknown verb)
  FAIL: agents/render.py exists
  FAIL: `/fwx:` appears in skills, playbooks, agents and templates only on a line that says `Claude Code`: 28 lines, first ['playbooks/orchestrating.md:1', ...]
  FAIL: the manifest's harness lists claude, codex and agy: got ['agy', 'claude'], want ['agy', 'claude', 'codex']
  FAIL: bin/fwx --help with a planted bin/re.py: it was not imported: got ['bin-re'], want []   (and bin/importlib.py, bin/json.py)
  FAIL: bin/fwx phase list with a planted lib/argparse.py: it was not imported: got ['lib-argparse'], want []   (and lib/json.py)
  FAIL: the shim runs bin/fwx with -P under a python3 that accepts it: [['.../bin/fwx', '--help']]
Not red on the head, kept as a guard: a shadowing `fwx` on PYTHONPATH (the head's insert(0, LIB) wins over it; an append would not).
Orchestrating from any harness (14.3 T2), seen red before the change (the worker checks sit under `if agent_cmd:` and ran only after it):
  FAIL: agent is a known object: fwx.commands.agent loads: No module named 'fwx.commands.agent'
  FAIL: agent is a row of routes
  FAIL: head's launch line in Claude Code names the Agent tool and the agent type: got ''   (and Codex, agy, agy inside Claude Code, no variable: got '')
Controls in this file: every planted module runs when its folder is on sys.path; the variable scan and the `/fwx:` scan flag a fixture;
the renderer refuses an unknown harness and a source with no description; `fwx path` refuses a missing file, an escape, an absolute path.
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

# ---- delivery per harness (14.3 T1): no Claude-only variable, `fwx path`, one neutral agent source, the `/fwx:` text, the manifest ------
import importlib.util  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import tomllib  # noqa: E402

PLUGIN_DIRS = ("skills", "playbooks", "agents", "templates")


def plugin_texts(root=helpers.ROOT):
    """{relative path: text} of every file under the dirs a harness loads as instructions."""
    out = {}
    for d in PLUGIN_DIRS:
        for base, _dirs, files in os.walk(os.path.join(root, d)):
            for f in files:
                p = os.path.join(base, f)
                try:
                    out[os.path.relpath(p, root).replace(os.sep, "/")] = open(p, encoding="utf-8").read()
                except UnicodeDecodeError:
                    pass  # a binary asset names no variable
    return out


def lines_with(texts, needle):
    return ["%s:%d" % (rel, n) for rel, t in sorted(texts.items()) for n, ln in enumerate(t.splitlines(), 1) if needle(ln)]


texts = plugin_texts()
s.ok("the plugin text read is not empty (%d files)" % len(texts), len(texts) > 40)
named = lines_with(texts, lambda ln: "CLAUDE_PLUGIN_ROOT" in ln)
files_named = {x.split(":")[0] for x in named}
s.ok("no text of skills, playbooks, agents or templates names ${CLAUDE_PLUGIN_ROOT}", not named,
     "%d lines in %d files name it: %s" % (len(named), len(files_named), ", ".join(named[:3])))
s.ok("control: the same scan finds the variable in a fixture text", lines_with({"a.md": "x ${CLAUDE_PLUGIN_ROOT}/y\n"}, lambda ln: "CLAUDE_PLUGIN_ROOT" in ln) == ["a.md:1"])

# `fwx path FILE` prints where a plugin file is, with no harness variable set (cwd is another folder, as in a project's session)
run = helpers.inproc_runner()
elsewhere = helpers.mkdtemp("fwx-path-")
r = run(elsewhere, "path", "playbooks/orchestrating.md")
s.eq("fwx path playbooks/orchestrating.md: exit code (stderr %r)" % r.stderr[-200:], r.returncode, 0)
printed = r.stdout.strip()
s.ok("fwx path prints the absolute path of a file that exists", os.path.isabs(printed) and os.path.isfile(printed), "printed %r" % printed)
s.ok("fwx path prints the plugin's own file", printed and os.path.samefile(printed, os.path.join(helpers.ROOT, "playbooks", "orchestrating.md")))
for label, args, code in (("a file the plugin lacks", ["playbooks/nosuch.md"], 1), ("a path out of the plugin", ["../lib/fwx/__init__.py"], 2),
                          ("an absolute path", [os.path.join(helpers.ROOT, "NOTICE")], 2), ("no argument", [], 2), ("two arguments", ["NOTICE", "README.md"], 2)):
    r = run(elsewhere, "path", *args)
    s.eq("fwx path with %s: exit code (stdout %r)" % (label, r.stdout[:80]), r.returncode, code)
    s.ok("fwx path with %s prints no path" % label, not r.stdout.strip())
# every path a text tells the agent to resolve with `fwx path` exists in the plugin
asked = set()
for rel, t in texts.items():
    asked.update(re.findall(r"fwx path ([A-Za-z0-9_./-]+)", t))
asked = {a for a in asked if "/" in a or "." in a}
s.ok("the texts ask `fwx path` for files (%d distinct)" % len(asked), len(asked) >= 10, "found %d" % len(asked))
for a in sorted(asked):
    r = run(elsewhere, "path", a)
    s.ok("`fwx path %s` of a text resolves" % a, r.returncode == 0 and os.path.isfile(r.stdout.strip()), "rc %d, stderr %r" % (r.returncode, r.stderr[-120:]))

# the 12 agents: one neutral source each, rendered for Claude Code, agy and Codex
render_py = os.path.join(helpers.ROOT, "agents", "render.py")
s.ok("agents/render.py exists", os.path.isfile(render_py))
if os.path.isfile(render_py):
    spec = importlib.util.spec_from_file_location("fwx_agents_render", render_py)
    render = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(render)
    roles = sorted(f[:-3] for f in os.listdir(os.path.join(helpers.ROOT, "agents")) if f.endswith(".md"))
    s.eq("the agents folder holds 12 roles, one source file each", len(roles), 12)
    AGY_TOOLS = {"Read": "read_file", "Write": "write_file", "Edit": "edit_file", "Bash": "run_command", "WebSearch": "search_web"}
    for role in roles:
        src = open(os.path.join(helpers.ROOT, "agents", role + ".md"), encoding="utf-8").read()
        head, body = re.match(r"---\n(.*?)\n---\n(.*)\Z", src, re.S).groups()
        meta = dict(ln.split(": ", 1) for ln in head.splitlines())
        s.eq("%s: Claude's form keeps `tools:` and `color:` of the source" % role, render.render(src, "claude"), src)
        agy = render.render(src, "agy")
        want_tools = [AGY_TOOLS[t] for t in meta["tools"].split(", ") if t in AGY_TOOLS]
        got_tools = re.findall(r"^  - (\S+)$", agy.split("\n---\n")[0], re.M)
        s.eq("%s: agy's tools are the mapped names of the neutral ones" % role, got_tools, want_tools)
        s.ok("%s: agy's form has no `color:`, keeps the name and the body" % role, "color:" not in agy.split("\n---\n")[0] and "name: %s\n" % role in agy and body.strip() in agy)
        cx = tomllib.loads(render.render(src, "codex"))
        s.eq("%s: Codex's TOML has name, description and the body as developer_instructions" % role,
             cx, {"name": role, "description": meta["description"], "developer_instructions": body.strip() + "\n"})
    for label, call in (("an unknown harness", lambda: render.render("---\nname: a\ndescription: d\ntools: Read\ncolor: red\n---\nbody\n", "kimi")),
                        ("a source with no description", lambda: render.render("---\nname: a\ntools: Read\n---\nbody\n", "codex"))):
        try:
            call()
            s.ok("control: %s is refused" % label, False, "it rendered")
        except ValueError as e:
            s.ok("control: %s is refused with a ValueError" % label, bool(str(e)))

# `/fwx:<skill>` is a Claude Code command: text elsewhere names the skill; a line that writes the slash form says where it works
slash = lines_with(texts, lambda ln: "/fwx:" in ln and "Claude Code" not in ln)
s.ok("`/fwx:` appears in skills, playbooks, agents and templates only on a line that says `Claude Code`", not slash, "%d lines, first %s" % (len(slash), slash[:3]))
s.ok("control: the same scan flags a bare slash command and passes a qualified one",
     lines_with({"a.md": "type /fwx:execute\nin Claude Code type /fwx:execute\n"}, lambda ln: "/fwx:" in ln and "Claude Code" not in ln) == ["a.md:1"])

# the manifest: one harness list, read by forge's adapters
manifest = json.load(open(os.path.join(helpers.ROOT, "forge-plugin.json"), encoding="utf-8"))
s.eq("the manifest's harness lists claude, codex and agy", sorted(manifest.get("harness", [])), ["agy", "claude", "codex"])

# ---- bin/fwx: neither bin/ nor lib/ is on sys.path, and the fwx package is the one beside it (DTC-378) --------------------------
shadow = helpers.mkdtemp("fwx-shadow-")
plugin = os.path.join(shadow, "plugin")
os.makedirs(os.path.join(plugin, "bin"))
shutil.copy(os.path.join(helpers.ROOT, "bin", "fwx"), os.path.join(plugin, "bin", "fwx"))
shutil.copytree(os.path.join(helpers.ROOT, "lib"), os.path.join(plugin, "lib"), ignore=shutil.ignore_patterns("__pycache__"))
marks = os.path.join(shadow, "marks")
os.makedirs(marks)
planted = (("bin", "re"), ("bin", "importlib"), ("bin", "json"), ("lib", "argparse"), ("lib", "json"), ("site", "fwx"))
site = os.path.join(shadow, "site-packages")  # PYTHONPATH: where a `pip install`ed fwx would sit
toy = helpers.toy_repo()


def plant(where, mod):
    """One planted module at a time: each raises on import, so two together would hide the second behind the first."""
    code = "import os\nopen(os.path.join(os.environ['FWX_MARKS'], %r), 'w').close()\nraise ImportError('planted %s')\n" % ("%s-%s" % (where, mod), mod)
    if where == "site":
        return helpers.write(site, "fwx/__init__.py", code)
    return helpers.write(plugin, "%s/%s.py" % (where, mod), code)


for where, mod in planted:
    path = plant(where, mod)
    # control: the plant fires when its folder is on sys.path (an empty `fired` below means not imported, not an inert plant)
    folder = {"bin": os.path.join(plugin, "bin"), "lib": os.path.join(plugin, "lib"), "site": site}[where]
    subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import %s" % mod, folder], capture_output=True, env=helpers.clean_env(FWX_MARKS=marks))
    s.eq("control: a planted %s/%s.py runs when its folder is on sys.path" % (where, mod), sorted(os.listdir(marks)), ["%s-%s" % (where, mod)])
    os.remove(os.path.join(marks, "%s-%s" % (where, mod)))
    for label, args, py_flags in (("--help", ["--help"], []), ("model executor small", ["model", "executor", "small"], []), ("phase list", ["phase", "list"], []), ("--help under python -P", ["--help"], ["-P"])):
        r = subprocess.run([sys.executable] + py_flags + [os.path.join(plugin, "bin", "fwx")] + args, cwd=toy, capture_output=True, text=True,
                           env=helpers.clean_env(FWX_MARKS=marks, PYTHONPATH=site))
        fired = sorted(os.listdir(marks))
        s.eq("bin/fwx %s with a planted %s/%s.py: it was not imported" % (label, where, mod), fired, [])
        s.eq("bin/fwx %s with a planted %s/%s.py still runs: exit code (stderr %r)" % (label, where, mod, r.stderr[-160:]), r.returncode, 0)
        for f in fired:
            os.remove(os.path.join(marks, f))
    os.remove(path)
# the POSIX shim passes -P to a Python that knows it, and runs without it on one that does not
sh = shutil.which("sh")
entry = os.path.join(helpers.ROOT, "bin", "fwx")
if not sh:
    helpers.not_run_case("the shim's -P", "no sh on PATH")
else:
    def shim_run(reject_p):
        d = helpers.mkdtemp("fwx-shim-")
        path = helpers.git_tools(d)
        log = os.path.join(d, "calls.txt")
        helpers.stub(d, "python3", "import subprocess, sys\nopen(%r, 'a').write(' '.join(sys.argv[1:]) + '\\n')\n"
                     "if %r and '-P' in sys.argv[1:]:\n    sys.exit(2)\nsys.exit(subprocess.call([%r] + sys.argv[1:]))\n" % (log, reject_p, sys.executable))
        r = subprocess.run([sh, entry, "--help"], capture_output=True, text=True, env=helpers.clean_env(PATH=path))
        calls = open(log).read().splitlines() if os.path.exists(log) else []
        return r, [c.split() for c in calls if "--help" in c]
    r, runs = shim_run(False)
    s.ok("the shim runs bin/fwx with -P under a python3 that accepts it: %s (rc %d, stderr %r)" % (runs, r.returncode, r.stderr[-120:]),
         r.returncode == 0 and runs and runs[-1][0] == "-P" and runs[-1][1:] == [entry, "--help"])
    r, runs = shim_run(True)
    s.ok("the shim runs bin/fwx without -P under a python3 that rejects it: %s (rc %d, stderr %r)" % (runs, r.returncode, r.stderr[-120:]),
         r.returncode == 0 and runs and runs[-1] == [entry, "--help"])

# ---- fwx agent start|wait: an orchestrator on any harness launches a role's agent as an Orca worker (14.3 T2) -------------------------------
import contextlib  # noqa: E402
import io  # noqa: E402

try:
    agent_cmd = importlib.import_module("fwx.commands.agent")
except ImportError as e:
    agent_cmd = None
    s.ok("agent is a known object: fwx.commands.agent loads", False, "%s" % e)
s.ok("agent is a row of routes", any(r[0] in ("agent start", "agent wait") for r in __import__("fwx.routes", fromlist=["ROWS"]).ROWS))


class FakeOrca:
    """`orca.call` as the real `orca ... --json` answers it: the argv is recorded, the spec file read before the command returns (the
    caller deletes it), and worker-show answers `running` until `settle` calls have been made."""

    def __init__(self, final="succeeded", reply="done /w/.fwx-agent/r/T1/report.json commits=1", settle=2):
        self.calls, self.specs, self.shows, self.final, self.reply, self.settle = [], [], 0, final, reply, settle

    def __call__(self, *args, timeout=120):
        args = list(args)
        self.calls.append(args)
        a = args[:2]
        result = {}
        if a == ["terminal", "show"]:
            result = {"terminal": {"connected": True}}
        elif a == ["terminal", "create"]:
            result = {"terminal": {"handle": "term-made"}}
        elif a == ["orchestration", "run-create"]:
            result = {"runId": "run_1"}
        elif a == ["orchestration", "worker-start"]:
            with open(args[args.index("--spec-file") + 1], encoding="utf-8") as f:
                self.specs.append(f.read())
            result = {"dispatchId": "d-1"}
        elif a == ["orchestration", "worker-show"]:
            self.shows += 1
            result = {"state": "running" if self.shows < self.settle else self.final}
        elif a == ["orchestration", "worker-read"]:
            result = {"transcript": {"messages": [{"role": "assistant", "blocks": [{"type": "text", "text": self.reply}]}], "limited": False}}
        return subprocess.CompletedProcess(["orca"] + args, 0, json.dumps({"ok": True, "result": result}), "")

    def of(self, *head):
        return [c for c in self.calls if c[:len(head)] == list(head)]


def agent_run(fake, cfg, *argv, term="term-own"):
    """(exit code, stdout) of `fwx agent <argv>` in a toy repo holding `cfg`, with Orca faked and `term` as the terminal handle ('' for none)."""
    repo = with_file(cfg)
    helpers.write(repo, "brief.md", "# Brief: do the thing\n")
    out, saved, cwd = io.StringIO(), dict(os.environ), os.getcwd()
    os.environ["FWX_AGENT_POLL_S"] = "0"
    os.environ.pop("ORCA_TERMINAL_HANDLE", None)
    if term:
        os.environ["ORCA_TERMINAL_HANDLE"] = term
    real = orca.call
    orca.call = fake
    os.chdir(repo)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = agent_cmd.main([w.replace("<brief>", os.path.join(repo, "brief.md")) for w in argv])
    finally:
        os.chdir(cwd)
        orca.call = real
        os.environ.clear()
        os.environ.update(saved)
    return code, out.getvalue()


if agent_cmd:
    exec_body = orca.agent_body("executor")
    fake = FakeOrca()
    code, out = agent_run(fake, {"schema": 1, "models": {"executor": sizes("opus")}}, "start", "executor", "--size", "big", "--brief", "<brief>")
    s.eq("agent start executor: exit code", code, 0)
    start = (fake.of("orchestration", "worker-start") or [[]])[0]
    s.eq("agent start executor: the configured agent and model reach worker-start", start[start.index("--agent"):start.index("--agent") + 4] if "--agent" in start else start,
         ["--agent", "claude", "--model", "opus"])
    s.ok("agent start: the worker is started in the caller's worktree", any(w.startswith("path:") for w in start), "%s" % start)
    s.ok("agent start: the spec holds the body of agents/executor.md", fake.specs and exec_body in fake.specs[0])
    s.ok("agent start: the spec names the brief", fake.specs and "brief.md" in fake.specs[0])
    s.ok("agent start: the spec carries no front matter of the agent file", fake.specs and "color:" not in fake.specs[0])
    try:
        info = json.loads(out)
    except ValueError:
        info = {}
    s.eq("agent start prints the dispatch and the run", [info.get("dispatch"), info.get("run")], ["d-1", "run_1"])
    s.ok("agent start from the caller's own terminal makes none", not fake.of("terminal", "create"))
    s.ok("the spec file is gone once the worker started", fake.calls and not os.path.exists(start[start.index("--spec-file") + 1]))

    fake = FakeOrca()
    agent_run(fake, {"schema": 1, "agents": {"reviewer": "antigravity"}, "models": {"reviewer": sizes("gemini-4-neon-high")}}, "start", "reviewer", "--brief", "<brief>")
    start = (fake.of("orchestration", "worker-start") or [[]])[0]
    s.eq("agent start reviewer: the role's agent is antigravity, its model the configured one",
         start[start.index("--agent"):start.index("--agent") + 4] if "--agent" in start else start, ["--agent", "antigravity", "--model", "gemini-4-neon-high"])

    fake = FakeOrca()
    code, out = agent_run(fake, {"schema": 1}, "start", "executor", "--brief", "<brief>", term="")
    s.eq("agent start with no terminal of its own: a terminal is made and named as the sender", [len(fake.of("terminal", "create")), json.loads(out).get("terminal") if out.strip() else None], [1, "term-made"])

    fake = FakeOrca()
    code, out = agent_run(fake, {"schema": 1}, "wait", "d-1")
    s.eq("agent wait: returns 0 once the worker succeeded", code, 0)
    s.eq("agent wait: asked until the worker settled", len(fake.of("orchestration", "worker-show")), 2)
    s.ok("agent wait prints the worker's reply line", "report.json commits=1" in out, out)
    fake = FakeOrca(final="failed")
    code, out = agent_run(fake, {"schema": 1}, "wait", "d-1")
    s.eq("agent wait: a worker that failed exits 1", code, 1)
    fake = FakeOrca()
    code, out = agent_run(fake, {"schema": 1}, "wait", "d-1", "--close", "term-made")
    s.eq("agent wait --close closes the terminal start made", fake.of("terminal", "close"), [["terminal", "close", "--terminal", "term-made", "--json"]])
    # controls: what the command refuses
    for label, argv in (("an unknown role", ["start", "boss", "--brief", "<brief>"]), ("no brief", ["start", "executor"]), ("a brief that is no file", ["start", "executor", "--brief", "/no/such/brief.md"]),
                        ("an unknown size", ["start", "executor", "--size", "huge", "--brief", "<brief>"]), ("no verb", []), ("wait with no dispatch", ["wait"])):
        fake = FakeOrca()
        code, out = agent_run(fake, {"schema": 1}, *argv)
        s.eq("control: agent %s is refused with exit 2" % label, code, 2)
        s.ok("control: agent %s starts no worker" % label, not fake.of("orchestration", "worker-start"))

# `fwx plan brief --head` names the launch for the harness: the Agent tool in Claude Code, `fwx agent start` anywhere else
from fwx import plan_step  # noqa: E402

phase_repo = with_file({"schema": 1})
phase = os.path.join(phase_repo, ".fwx", "milestones", "v1", "phases", "01-thing")
helpers.write(phase, "context.md", "# context\n")
helpers.write(phase_repo, ".fwx/PROJECT.md", "# project\n")
state.append_audit(phase, "stage", detail="premortem", cwd=phase_repo)


def head_of(*vars):
    saved = dict(os.environ)
    for k in ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "ANTIGRAVITY_CONVERSATION_ID"):
        os.environ.pop(k, None)
    for v in vars:
        os.environ[v] = "x-1"
    try:
        return plan_step.head(phase, "premortem")
    finally:
        os.environ.clear()
        os.environ.update(saved)


for vars_, harness in ((("CLAUDE_CODE_SESSION_ID",), "Claude Code"), (("CODEX_THREAD_ID",), "Codex"), (("ANTIGRAVITY_CONVERSATION_ID",), "agy"), ((), "no harness variable"),
                       # agy started from a Claude Code terminal inherits CLAUDE_CODE_SESSION_ID: the innermost harness decides, as for the session id
                       (("CLAUDE_CODE_SESSION_ID", "ANTIGRAVITY_CONVERSATION_ID"), "agy inside Claude Code")):
    got = head_of(*vars_)
    launch = got.get("launch") or ""
    if harness == "Claude Code":
        s.ok("head's launch line in %s names the Agent tool and the agent type" % harness, "Agent tool" in launch and "fwx:pre-mortem" in launch and "fwx agent start" not in launch, "got %r" % launch)
    else:
        s.ok("head's launch line in %s names `fwx agent start` and the role" % harness, "fwx agent start pre-mortem" in launch and "Agent tool" not in launch, "got %r" % launch)
    s.ok("head in %s keeps agent, model and round" % harness, {"agent", "model", "round"} <= set(got), "got %s" % sorted(got))
# the texts an orchestrator reads say how a session without the `Agent` tool launches (they name the command; the command is tested above)
for rel in ("playbooks/orchestrating.md", "skills/premortem/SKILL.md", "skills/premortem/references/another-model.md", "skills/discuss/SKILL.md", "skills/catch-up/SKILL.md"):
    s.ok("%s names `fwx agent start`" % rel, "fwx agent start" in texts.get(rel, ""))
# a role whose configured agent is not claude is never the `Agent` tool's, even in Claude Code
other_repo = with_file({"schema": 1, "agents": {"pre-mortem": "antigravity"}, "models": {"pre-mortem": sizes("gemini-4-neon-high")}})
other_phase = os.path.join(other_repo, ".fwx", "milestones", "v1", "phases", "01-thing")
helpers.write(other_phase, "context.md", "# context\n")
helpers.write(other_repo, ".fwx/PROJECT.md", "# project\n")
state.append_audit(other_phase, "stage", detail="premortem", cwd=other_repo)
os.environ["CLAUDE_CODE_SESSION_ID"] = "cc-1"
try:
    other = plan_step.head(other_phase, "premortem")
finally:
    os.environ.pop("CLAUDE_CODE_SESSION_ID")
s.ok("head in Claude Code for a role configured antigravity names `fwx agent start`", "fwx agent start pre-mortem" in other["launch"] and other["model"] == "gemini-4-neon-high", "got %r" % other)
s.ok("control: the Agent launch line is not the worker line", head_of("CLAUDE_CODE_SESSION_ID").get("launch") != head_of("CODEX_THREAD_ID").get("launch"))

helpers.cleanup()
s.done()
