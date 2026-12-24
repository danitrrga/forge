"""Memory: which store a project remembers into.

claude-mem-lite is the memory. It keeps one store per project, and the store's path is derived here from the
project name, never declared (invariant). A project may instead (or also, which the doctor refuses) name Hindsight in its `memory`
field. A memory mismatch blocks every write for its project."""
import os

from plasma import lib, sysutil

ROOT = lib.ROOT

# claude-mem-lite is a plugin, not a registry server: it brings its own hooks and its own MCP
# server, and the only thing it takes from the outside is where to put the database. So a
# project opts in by listing the plugin, and the directory is DERIVED from the project name
# rather than restated: a per-project store named by hand in two places is how 235 claude-mem
# observations spent four months in the wrong database. The path must be absolute; the package rejects a relative one loudly and
# a missing one silently resolves to the single shared default.
LITE_PLUGIN = "claude-mem-lite@sdsrss"
LITE_ROOT = os.path.join(lib.MACHINE, "data", "memory-lite")

# claude-mem (thedotmack) was retired: every project uses claude-mem-lite. Its stores stay on disk under data/memory/ as an archive.
# A project that grants either half again would bring back a worker per store and capture hooks
# in every session, so it is refused rather than quietly wired.
RETIRED_MEMORY = {"server_prefix": "claude-mem", "plugin": "claude-mem@thedotmack"}


# Hindsight is a project's `memory` field ({"backend": "hindsight", "url", "bank", "token"?}, lib.MEMORY_KEYS). plasma installs and starts nothing: a
# machine runs a project's Hindsight when its client is staged (the npm package, by INSTALL), and the server and the rows are written together or
# not at all. The rows are the package's own, per project; its SessionStart hook stays warded (hooks.HOOK_WARDS).
HINDSIGHT = "hindsight"  # the backend's name, and the registry's server
HINDSIGHT_INSTALL = "npx @vectorize-io/hindsight-coding-agents install claude-code"
# Said beside that command: the installer registers its server for the whole account, which a sync clears (mcp.py), and the project's own server is
# the registry's. The package has no option that leaves the registration out.
HINDSIGHT_NEXT = ("then describe the server `hindsight` in config/mcp-registry.json; the next plasma sync takes out the one the installer registers for "
                  "every project (its line says `moved the user-scope MCP servers ...`), which is intended")
HINDSIGHT_ROWS = (("UserPromptSubmit", "claude-hook.js", 30), ("Stop", "claude-stop-hook.js", 60))  # (event, script of dist/, timeout)


def doctor_command(*args):
    """The command line of scripts/sync/memory_doctor.py, the detailed check of the `memory` row, as a person types it in any folder and, on
    Windows, in either shell."""
    script = os.path.join(lib.ROOT, "scripts", "sync", "memory_doctor.py").replace(os.sep, "/")
    return " ".join(["python" if sysutil.WINDOWS else "python3", '"%s"' % script if " " in script else script, *args])


def hindsight_dist():
    return os.path.join(lib.HOME, ".hindsight", "coding-agents", "dist")


def hindsight_of(prof):
    """The `memory` field of a project that names Hindsight, else None."""
    mem = prof.get("memory")
    return mem if isinstance(mem, dict) and mem.get("backend") == HINDSIGHT else None


def client_staged():
    """Whether this machine runs Hindsight projects: the client's hook is staged. The one answer the server join and the rows both ask."""
    return os.path.isfile(os.path.join(hindsight_dist(), HINDSIGHT_ROWS[0][1]))


def hindsight_hooks():
    """[(event, script, timeout, the row's identity)] of the client's two rows. FileNotFoundError where `node` is on no PATH folder (Windows)."""
    return [(event, script, timeout, lib.hook_command("node", os.path.join(hindsight_dist(), script))) for event, script, timeout in HINDSIGHT_ROWS]


def with_server(prof):
    """`prof` with the server `hindsight` in its `servers` when its memory field names Hindsight and the client is staged here."""
    if hindsight_of(prof) is None or not client_staged() or HINDSIGHT in prof.get("servers", []):
        return prof
    return dict(prof, servers=list(prof.get("servers", [])) + [HINDSIGHT])


def derive_hindsight(prof, project_file):
    """The rows and the connection of a project whose memory field names Hindsight, put into `prof` as its own `hooks` and `env`
    (the way derive_lite_env puts CLAUDE_MEM_DIR), so settings.local.json holds and owns them claim by claim. Nothing where the client is
    not staged: one line says what to run. An env key the project states itself with another value is an error, not an overwrite."""
    mem = hindsight_of(prof)
    if mem is None:
        return []
    where = os.path.basename(project_file)
    if not client_staged():
        if not prof.get("frozen"):  # a frozen project is not synced: the doctor's drift row builds this too, and prints nothing
            print("   hindsight -> %sthe client is not staged on this machine, so no server and no hooks were written -- run `%s`, %s"
                  % (lib.NOT_ARMED, HINDSIGHT_INSTALL, HINDSIGHT_NEXT))
        return []
    if not sysutil.find_program("node"):
        return ["%s: its Hindsight hooks run `node`, which is on no PATH folder -- install it" % where]
    rows = hindsight_hooks()
    want = {"HINDSIGHT_API_URL": mem["url"], "HINDSIGHT_BANK_ID": mem["bank"], "HINDSIGHT_AUTO_INJECT": "recall", "HINDSIGHT_RETAIN_SESSIONS": "true"}
    if "token" in mem:
        want["HINDSIGHT_API_TOKEN"] = mem["token"]
    env = dict(prof.get("env") or {})
    errs = ["%s declares %s = %s but its memory field says %s -- remove the line from the project" % (where, k, env[k], v)
            for k, v in want.items() if k in env and env[k] != v]
    if errs:
        return errs
    prof["env"] = dict(env, **want)
    hooks = {event: list(groups) for event, groups in (prof.get("hooks") or {}).items()}
    for event, script, timeout, line in rows:
        hooks.setdefault(event, []).append({"hooks": [dict(type="command", timeout=timeout, **lib.hook_fields(line))]})
    prof["hooks"] = hooks
    return []


def invariant(ctx, prof, project_file):
    """The memory errors of one project, [] when it is consistent: a retired claude-mem grant, or a
    CLAUDE_MEM_DIR that disagrees with the derived one. Only a project that passes the first check
    gets derive_lite_env's changes (its env, its store directory), and then derive_hindsight's."""
    return check_retired_memory(prof, project_file) or derive_lite_env(ctx, prof, project_file) or derive_hindsight(prof, project_file)


def check_retired_memory(prof, project_file):
    where = os.path.basename(project_file)
    errs = ["%s grants retired claude-mem server %s -- drop it from `servers`" % (where, s)
            for s in prof.get("servers", []) if s.startswith(RETIRED_MEMORY["server_prefix"])]
    if RETIRED_MEMORY["plugin"] in (prof.get("plugins_keep") or []):
        errs.append("%s keeps retired plugin %s -- drop it from `plugins_keep`"
                    % (where, RETIRED_MEMORY["plugin"]))
    return errs


def lite_store_name(prof, default=None):
    """The directory name, under LITE_ROOT, of the store this project writes to: its own project
    name (`default` when the project dict does not carry one), or the one named by `memory_lite_store`, or "" when that key is malformed.

    The key exists so projects that are one body of work can remember into ONE store: the Omarchy
    plugins are separate git repositories (each is published on its own), so they cannot be one
    project, but a lesson from one is a lesson for the next. It names another project's store, so
    the path is still derived and never typed, and claude-mem-lite's own cross-project search
    (MEM_CROSS_PROJECT_BOOST, set in the project's env) is what lets one project read what the
    others wrote: the plugin scopes a row to the project it came from, and sharing the file only
    makes the rows visible to each other's searches."""
    store = prof.get("memory_lite_store")
    if store is None:
        return prof["project"] if default is None else default
    ok = isinstance(store, str) and store and store[0].isalnum() \
        and all(c.isalnum() or c == "-" for c in store)
    return store if ok else ""


def derive_lite_env(ctx, prof, project_file):
    """Give a project that enables claude-mem-lite its store directory.

    Derived from the project name (or from `memory_lite_store`, see lite_store_name), never
    declared: see LITE_ROOT. A project that states the
    key itself is an error rather than a silent overwrite -- two answers to one question is the
    failure this generator exists to prevent.

    The directory is created here too. The package writes its database on first use and would
    otherwise create whatever path it is handed at whatever moment a hook first fires, which
    puts the one irreversible step (the schema migration) somewhere nobody is watching."""
    errs = []
    where = os.path.basename(project_file)
    if LITE_PLUGIN not in (prof.get("plugins_keep") or []):
        return errs
    store = lite_store_name(prof)
    if not store:
        return ["%s: memory_lite_store must be a project-name slug (letters, digits, hyphens), got %r"
                % (where, prof.get("memory_lite_store"))]
    want = os.path.join(LITE_ROOT, store)
    env = dict(prof.get("env") or {})
    got = env.get("CLAUDE_MEM_DIR")
    if got is not None and got != want:
        errs.append("%s declares CLAUDE_MEM_DIR = %s but the project name says %s -- remove "
                    "the line from the project. The generator will not choose between them."
                    % (where, got, want))
        return errs
    env["CLAUDE_MEM_DIR"] = want
    prof["env"] = env
    if ctx.apply:
        lib.makedirs(want)
    return errs
