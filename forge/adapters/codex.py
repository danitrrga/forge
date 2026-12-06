"""Codex, an optional harness (integrations.codex). With `codex_harness` true it is configured like Claude Code (its hook rows in
~/.codex/hooks.json, each project's MCP servers in .codex/config.toml); false, forge writes neither and takes out what it wrote.
Each project's skills reach it as links in .agents/skills either way."""
import os

TITLE = "Codex"
OPTIONAL = True
TOOL = "codex"
ORDER = 10
CAPABILITIES = {"skills": "no: every global skill, forge does not trim Codex's per project yet",
                "mcp": "only with codex_harness true in config/forge.json (.codex/config.toml)",
                "hooks": "only with codex_harness true in config/forge.json (~/.codex/hooks.json)",
                "deny": "no: forge renders no native deny rules for Codex yet",
                "instructions": "no: AGENTS.md only, no AGENTS.local.md"}


def detect():
    import shutil
    from forge import lib
    found = shutil.which(TOOL)
    return lib.Result("PASS" if found else "SKIP", "codex", found or "not on PATH: Codex's config stays off")


def skill_dir():
    from forge import lib
    return os.path.join(lib.CODEX_HOME, "skills")


def sync_project(p):
    """Codex's lines for one project: nothing while ~/.claude.json's step reported an error for it."""
    from forge import lib, mcp, skills, sync
    if p.errors:
        return []
    out = []
    try:
        if lib.codex_harness():
            cx = mcp.write_codex_project_mcp(p.ctx, p.prof, p.sel, p.registry, p.secrets, p.errors)
        else:
            # `codex_harness` off: no MCP server for Codex, and forge's own are taken out.
            cx = mcp.drop_codex_project_mcp(p.ctx, p.prof, p.registry, p.errors)
        if cx:
            out.append(cx)
        ms = skills.mirror_for_codex(p.ctx, p.prof)
    except lib.Unreadable as e:  # the project's .gitignore, which both consult
        ms = sync._unreadable(e, "nothing written under .codex/ or .agents/")
    if ms:
        out.append(ms)
    out += ["   ! " + e for e in p.errors]
    return out


def off_project(p):
    """Codex off (config/forge.json integrations.codex): no .codex/, no .agents/ links and no ignore line for either."""
    from forge import hooks
    return [] if p.errors else [hooks._not_run("codex mcp, project skills", "codex")]


def off_user(ctx):
    from forge import hooks
    return [hooks.write_codex_hooks(ctx)]  # says NOT RUN itself, and reads nothing, while codex is off


def sync_user(ctx):
    from forge import hooks
    return [hooks.write_codex_hooks(ctx)]


def doctor_rows():
    from forge import cli
    return [("codex hooks", cli.codex_hooks_row, "forge sync --apply --all brings ~/.codex/hooks.json in line with codex_harness "
             "(forge's rows in with it true, out with it false); a file that does not parse is Codex's own to repair")]


def uninstall(run, scope):
    """A project's .agents/skills links forge made (skills._agents_link): Codex's by construction."""
    from forge import lib, skills
    n = 0
    if not scope.has("whole", "codex", "project"):
        return n
    for pp in scope.ppaths:
        d = os.path.join(pp, ".agents", "skills")
        links = [x for x in (sorted(os.listdir(d)) if os.path.isdir(d) else [])
                 if os.path.islink(os.path.join(d, x)) and os.readlink(os.path.join(d, x)) == skills._agents_link(x)]
        for x in links:
            run.delete(os.path.join(d, x))
        if links:
            run.say("   %s -> %s %d link(s)" % (lib.short(d), run.verb("remove"), len(links)))
        n += len(links)
    return n
