"""A toy harness for tests/test_adapters.py, copied as toy.py into the forge/adapters/ of a world's copy of the engine, never into
this checkout. It keeps forge/adapters/base.py's contract and writes one file per project and one at user scope, each named by
`files()`. It leaves OPTIONAL to its default (True): sync calls it only while config/forge.json switches `toy` on. The name
does not match `*test_*.py`, so `forge test` never runs it."""
import os

TOOL = "toy-harness-cli"
CAPABILITIES = {"skills": True, "mcp": True, "hooks": "no: the toy harness runs no hooks", "deny": "no: the toy harness has no deny rules",
                "instructions": True}


def detect():
    import shutil
    from forge import lib
    found = shutil.which(TOOL)
    return lib.Result("PASS" if found else "SKIP", "toy", found or "not on PATH: the toy harness stays off")


def skill_dir():
    from forge import lib
    return os.path.join(lib.HOME, ".toy", "skills")


def user_file():
    from forge import lib
    return os.path.join(lib.HOME, ".toy", "settings.json")


def project_file(pp):
    return os.path.join(pp, ".toy", "servers.json")


def _write(ctx, path, doc, what):
    from forge import lib
    if ctx.apply:
        lib.write_json(path, doc)
    return "   %s -> %s%s" % (what, lib.short(path), "" if ctx.apply else " (would write)")


def start(ctx, load):
    """Marks that sync started it (tests/test_adapters.py: an optional adapter that is off is never started)."""
    from forge import lib
    with open(os.path.join(lib.HOME, "toy-started"), "w", encoding="utf-8") as fh:
        fh.write("started\n")


def sync_project(p):
    return [_write(p.ctx, project_file(p.prof["project_path"]), {"servers": p.sel}, "toy servers")]


def sync_user(ctx):
    return [_write(ctx, user_file(), {"toy": True}, "toy settings")]


def _row():
    from forge import lib
    if not lib.on("toy"):
        return lib.Result("SKIP", "toy files", lib.NOT_ARMED + "toy is off in config/forge.json")
    there = os.path.isfile(user_file())
    return lib.Result("PASS" if there else "FAIL", "toy files", "%s %s" % (user_file(), "is there" if there else "is missing"))


def doctor_rows():
    return [("toy files", _row, "forge sync --apply --all")]


def uninstall(run, scope):
    from forge import lib
    if not scope.has("whole", "toy"):
        return 0
    found = [p for p in [user_file()] + [project_file(pp) for pp in scope.ppaths] if os.path.isfile(p)]
    for p in found:
        run.delete(p)
        run.say("   %s -> %s" % (lib.short(p), run.verb("remove")))
    return len(found)
