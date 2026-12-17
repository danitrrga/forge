"""Memory: which store a project remembers into.

claude-mem-lite is the memory. It keeps one store per project, and the store's path is derived here from the
project name, never declared (invariant). A memory mismatch blocks every write for its project."""
import os

from forge import lib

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


def invariant(ctx, prof, project_file):
    """The memory errors of one project, [] when it is consistent: a retired claude-mem grant, or a
    CLAUDE_MEM_DIR that disagrees with the derived one. Only a project that passes the first check
    gets derive_lite_env's changes (its env, its store directory)."""
    return check_retired_memory(prof, project_file) or derive_lite_env(ctx, prof, project_file)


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
