"""Claude Code, the harness forge always configures: ~/.claude.json's project keys and MCP servers (with the relocations of
config/project-relocations.json), each project's .claude/settings.local.json (skills and plugins trimmed, its hooks, env and deny
rules, the framework's part and forge's write deny), and ~/.claude/settings.json's hooks, defaults and secret deny rules. What only
Claude Code has (profiles, the framework, claudeMdExcludes, relocations) stays here, not in the adapter contract."""
import os

TITLE = "Claude Code"
TOOL = "claude"
ORDER = 0
CAPABILITIES = {"skills": True, "mcp": True, "hooks": True, "deny": True, "instructions": True}

# The run's ~/.claude.json, opened by start() and written by finish(): every project's key is one document.
_run = {}


def detect():
    import shutil
    from forge import lib
    found = shutil.which(TOOL)
    return lib.Result("PASS" if found else "WARN", "claude", found or "not on PATH: install Claude Code to use what forge writes")


def skill_dir():
    from forge import lib
    return os.path.join(lib.HOME, ".claude", "skills")


def start(ctx, load):
    """Open ~/.claude.json (its chmod line prints here), then the relocations, then move the keys of the relocated projects."""
    from forge import mcp, sync
    cj = _run["cj"] = mcp.ClaudeJson.open(ctx)
    # Relocated repositories need an explicit migration because unrelated Claude project keys are intentionally preserved. This
    # is canonical/configured here rather than hand-editing the generated ~/.claude.json.
    relocations = sync.load_relocations(sync.CFG)
    cj.relocate(ctx, load(), relocations)


def sync_project(p):
    """The project's ~/.claude.json key and settings.local.json, then the framework's lines. Stopped when its inputs fail (the
    memory invariant, the framework's permissions lint, forge's write deny): then nothing is written for the project."""
    from forge import framework, lib, skills, sync
    ctx, prof = p.ctx, p.prof
    inputs = sync.settings_inputs(ctx, p.name, prof, p.pf, p.sel, p.registry, p.secrets)
    if isinstance(inputs, str):
        from forge.adapters.base import Stopped
        return Stopped([inputs])
    out = []
    fw, fp, denied = inputs.fw, inputs.fp, inputs.denied
    deny_lines = sync._deny_lines(prof, denied)

    _run["cj"].project(prof, p.sel, p.registry, p.secrets, p.errors)
    out += ["   ! " + e for e in p.errors]

    env_errors = []
    # settings.local.json carries part of what the framework wants (the plugin's enabledPlugins entry, its marketplace,
    # LINEAR_API_KEY, its permissions); the framework's own lines come after.
    settings_ok = True
    try:
        ov = skills.write_settings_local(ctx, inputs.prof, p.secrets, env_errors, inputs.hooks, inputs.framework)
    except lib.Unreadable as e:
        ov, settings_ok = sync._unreadable(e), False
    if ov:
        out.append(ov)
    out += ["   ! " + e for e in env_errors]
    if settings_ok:
        out += [*fp.lines, *deny_lines]
        out += list(framework.write(ctx, prof, fw, p.name, p.secrets))
    return out


def finish(ctx):
    from forge import lib, sync
    out = ["== ~/.claude.json (MCP servers, every project) =="]
    try:
        out.append(_run.pop("cj").commit(ctx))
    except lib.Unreadable as e:
        out.append(sync._unreadable(e))
    return out + [""]


def sync_user(ctx):
    from forge import hooks
    return [hooks.write_user_settings(ctx)]


def doctor_rows():
    return []


def uninstall(run, scope):
    return 0
