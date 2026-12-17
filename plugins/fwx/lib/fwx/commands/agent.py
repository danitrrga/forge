"""Run a role's agent as an Orca worker from any harness: fwx agent start|wait.

`start <role> --brief FILE [--size S] [--agent A --model M] [--worktree PATH] [--title T]` starts the agent `.claude/fwx.json` names for the
role (`agents`, default claude) with the model of the role at the size (`--size`, default normal), in `--worktree` (default: the checkout the
command runs in) with the body of `agents/<role>.md` and the brief as its spec: a worker has no `subagent_type`, so this is what Claude
Code's `Agent` tool does for a session that is not Claude Code. `--agent` and `--model` together replace what the configuration says (the
owner's `model: <name>` for a critique); the model is checked against the agent's names as the configuration is. It prints one JSON object,
`{dispatch, run, terminal}`: `terminal` is there only when no terminal of the caller's own could be the sender and one was made, to be passed
to `wait --close`. Exit 0, 2 for a usage error, an unknown role or a configuration that cannot be used, 1 when Orca refused.

`wait <dispatch> [--timeout S] [--close TERMINAL]` returns once the worker settled and prints `{state, line}`, `line` being the last reply line
of the worker: exit 0 for `succeeded`, 1 for `failed` or `stopped` or an Orca that stopped answering, 124 past `--timeout`. `--close` closes the
terminal `start` made, once the worker settled. The poll pauses FWX_AGENT_POLL_S seconds (default 5).
"""
import json
import os
import sys
import tempfile
import time

from fwx import config
from fwx.execute import orca
from fwx.execute.base import WaveError, git
from fwx.util import env_seconds

START_USAGE = ("usage: fwx agent start <role> --brief FILE [--size small|normal|big] [--agent A --model M] [--worktree PATH] [--title TEXT]\n"
               "  roles: %s\n" % ", ".join(config.ROLES))
WAIT_USAGE = "usage: fwx agent wait <dispatch> [--timeout SECONDS] [--close TERMINAL]\n"
END = ("When your work is done, send `worker_done` as the Orca preamble above asks (`orca orchestration send --type worker_done`) first, "
       "then end your turn with ONLY the reply line your standing orders give and nothing after it.")


def _parse(argv, valued):
    """(positionals, {option: value}) or None when an option is unknown or lacks its value."""
    pos, got, i = [], {}, 0
    while i < len(argv):
        if argv[i] in valued:
            if i + 1 >= len(argv):
                return None
            got[argv[i]] = argv[i + 1]
            i += 2
        elif argv[i].startswith("-"):
            return None
        else:
            pos.append(argv[i])
            i += 1
    return pos, got


def _seat(cfg, role, got):
    """(agent, model): the configured ones, or the pair given on the command line (both, and the model must fit the agent)."""
    size = got.get("--size", "normal")
    if ("--agent" in got) != ("--model" in got):
        raise config.ConfigError("--agent and --model go together: a model belongs to one agent")
    if "--agent" not in got:
        return config.agent(cfg, role), config.model(cfg, role, size)
    config.agent(cfg, role)  # the role is checked
    agent, model = got["--agent"], got["--model"]
    if agent not in config.AGENTS:
        raise config.ConfigError("unknown agent %r (agents: %s)" % (agent, ", ".join(config.AGENTS)))
    what, fits = config.AGENTS[agent]
    if not fits(model):
        raise config.ConfigError("--model %r is not %s, which agent %s takes" % (model, what, agent))
    return agent, model


def _spec(role, brief):
    return "%s\n\nYour brief is %s. Read it first and follow it.\n\n%s\n" % (orca.agent_body(role), brief, END)


def start(argv):
    parsed = _parse(argv, ("--brief", "--size", "--agent", "--model", "--worktree", "--title"))
    if parsed is None or len(parsed[0]) != 1 or "--brief" not in parsed[1]:
        sys.stderr.write(START_USAGE)
        return 2
    (role,), got = parsed
    brief = os.path.abspath(got["--brief"])
    if not os.path.isfile(brief):
        sys.stderr.write("fwx agent: the brief %s is not a file\n" % got["--brief"])
        return 2
    try:
        cfg = config.load()
        agent, model = _seat(cfg, role, got)
        spec = _spec(role, brief)
        top = os.path.realpath(got["--worktree"]) if "--worktree" in got else None
        if top is None:
            r = git(os.getcwd(), "rev-parse", "--show-toplevel")
            if r.returncode:
                raise config.ConfigError("not in a git repository: pass --worktree")
            top = os.path.realpath(r.stdout.strip())
    except (config.ConfigError, WaveError) as e:
        sys.stderr.write("fwx agent: %s\n" % e)
        return 2
    made, sender = None, orca.own_terminal()
    fd, spec_file = tempfile.mkstemp(prefix="fwx-agent-", suffix=".md")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(spec)
        if sender is None:
            made = sender = orca.terminal_create(top, "fwx agent %s" % role)
        run = orca.run_create("fwx agent %s" % role, sender)
        dispatch = orca.start(run, spec_file, model, top, sender, title=got.get("--title") or "fwx %s" % role, agent=agent)
    except orca.OrcaError as e:
        if made:
            _close(made)
        sys.stderr.write("fwx agent: %s\n" % e)
        return 1
    finally:
        os.remove(spec_file)
    print(json.dumps(dict({"dispatch": dispatch, "run": run}, **({"terminal": made} if made else {}))))
    return 0


def _close(terminal):
    try:
        orca.terminal_close(terminal)
    except orca.OrcaError:
        pass


def wait(argv):
    parsed = _parse(argv, ("--timeout", "--close"))
    if parsed is None or len(parsed[0]) != 1:
        sys.stderr.write(WAIT_USAGE)
        return 2
    (dispatch,), got = parsed
    try:
        limit = float(got["--timeout"]) if "--timeout" in got else None
    except ValueError:
        sys.stderr.write(WAIT_USAGE)
        return 2
    pause, deadline = env_seconds("FWX_AGENT_POLL_S", 5.0), None if limit is None else time.monotonic() + limit
    try:
        while True:
            state = orca.show(dispatch).get("state")
            if state in orca.SETTLED:
                break
            if deadline is not None and time.monotonic() >= deadline:
                sys.stderr.write("fwx agent: the worker %s is still running after %s s\n" % (dispatch, got["--timeout"]))
                return 124
            time.sleep(pause)
        line = orca.last_text(dispatch)
    except orca.OrcaError as e:
        sys.stderr.write("fwx agent: %s\n" % e)
        return 1
    if "--close" in got:
        _close(got["--close"])
    print(json.dumps({"state": state, "line": line}))
    return 0 if state == "succeeded" else 1


def main(argv):
    if argv[:1] == ["start"]:
        return start(argv[1:])
    if argv[:1] == ["wait"]:
        return wait(argv[1:])
    sys.stderr.write("usage: fwx agent <start|wait> ...\n")
    return 2
