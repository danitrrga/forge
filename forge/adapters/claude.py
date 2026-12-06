"""Claude Code, the harness forge always configures."""
import os

TITLE = "Claude Code"
TOOL = "claude"
ORDER = 0
CAPABILITIES = {"skills": True, "mcp": True, "hooks": True, "deny": True, "instructions": True}


def detect():
    import shutil
    from forge import lib
    found = shutil.which(TOOL)
    return lib.Result("PASS" if found else "WARN", "claude", found or "not on PATH: install Claude Code to use what forge writes")


def skill_dir():
    from forge import lib
    return os.path.join(lib.HOME, ".claude", "skills")


def sync_project(p):
    return []


def sync_user(ctx):
    return []


def doctor_rows():
    return []


def uninstall(run, scope):
    return 0
