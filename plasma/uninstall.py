"""plasma uninstall: take out of this machine what plasma wrote, and nothing else.

What is plasma's comes from two places. The ownership record (plasma/owned.py) names each value a writer put
in a file, by its digest: a claim whose value is still exactly that is removed (an item from its list, a key
from its object, a hook entry, a file or link; a list, object, hook group or event it leaves empty goes with
it, and a settings.local.json or ~/.codex/hooks.json left as {} is deleted, never ~/.claude.json or
~/.claude/settings.json); one edited since is the user's, stays, and is named on a '  ! ' line. No value is
restored: a key plasma set falls back to Claude Code's default. The rest is plasma's by construction and needs
no claim: the links in ~/.claude/skills and $CODEX_HOME/skills that resolve into <plasma>/skills/ (never their
target), the commands of a plugin's bin/ in ~/.local/bin (plugins._ours), a project's .agents/skills links (skills.is_plasma_agents_link: own-skill links, extras into
<plasma>/skills/ and a listed plugin's skills, <plugins home>/<plugin>/skills/<name>), the guard entries of a settings.local.json
(skills._runs_plasma_guard), the copy of AGENT-SYSTEM.md and the pointer block sync_system_doc.py writes,
~/.cache/plasma/, this checkout's SessionStart row when the record does not hold it, and last the state
directory, the record with it.

Scopes: everything (the default), with plasma's SessionStart row second-to-last and the state directory last,
both only when nothing before them failed; `--integration N`, refused while N is on in config/plasma.json:
N's claims and what N has by construction; a project NAME (`plasma uninstall NAME`), refused unless the project is frozen or gone: what
lies under its project_path (a bots file's: in each folder below it) and the servers the record claims for it in ~/.claude.json, those of a
folder it was in before too. A dry-run unless --apply, and a dry-run writes
nothing at all; --apply writes through lib (lib.may_write) under lib.lock, ~/.claude.json only when nobody
wrote it since it was read. It never reads credentials/: it decides by digests.
An ownership record that cannot be read stops every scope (exit 1, the record stays for repair); no record at
all is "only what plasma makes by construction", and a whole uninstall that finds nothing says nothing is left
(exit 0). `plasma uninstall NAME` leaves every folder another project file resolves to, frozen or not, inside NAME's or the same
one (a line names that), and the user-scope files when NAME's folder is the home or above it; it is refused while a project file
cannot be read, since the folder it names is not known. A link where a
directory was (~/.cache/plasma, the state directory) is removed as a link; a settings.local.json or hooks.json
that is a link and is left empty is written through, never unlinked. In a settings.local.json that a link takes out of the project,
`plasma uninstall NAME` takes only the guard entries that name NAME: the file may be another project's.

Left in place and said: a .bak older than the record, a project's `.codex/` and `.agents/skills/` that plasma made
(they stay, empty and unnamed), and the checkout itself (the command that deletes it is printed, never run)."""
import collections
import json
import os
import re
import shlex
import shutil

from plasma import adapters, gitblock, hooks, lib, marketplace, mcp, owned, plugins, skills, sysutil, system_doc

USER_SETTINGS = os.path.join(lib.HOME, ".claude", "settings.json")
CLAUDE_JSON = os.path.join(lib.HOME, ".claude.json")
CODEX_HOOKS = os.path.join(lib.CODEX_HOME, "hooks.json")
CACHE = os.path.join(lib.HOME, ".cache", "plasma")
# Each harness's user-scope skill folder (plasma/adapters/), off or on: an uninstall takes plasma's links out of every one.
SKILL_DIRS = adapters.skill_dirs(only_active=False)
SLP = os.path.join(".claude", "settings.local.json")
# Antigravity's JSON files that plasma writes whole: left as {} by an uninstall they go, never its antigravity-cli/settings.json.
AGY_EMPTY_FILES = tuple(os.path.join(lib.HOME, ".gemini", "config", n) for n in ("skills.json", "hooks.json", "plugins.json"))
# What plasma writes for every project at once: never a project's, not even one whose folder is the home or above it.
USER_SCOPE = (CLAUDE_JSON, USER_SETTINGS, CODEX_HOOKS, os.path.join(lib.HOME, ".gemini"))
AGY_MCP_TAIL = os.sep + os.path.join(".agents", "mcp_config.json")


def _inside(p, d):
    return sysutil.is_inside(p, d)


def _clean_path(pp, *rel):
    """Whether `pp`/rel... is reached through no link or junction (not at any step below pp) and its real path lies inside pp's:
    only then may uninstall list or remove what is under it, since a link would send it outside the project."""
    p = pp
    for part in rel:
        p = os.path.join(p, part)
        if sysutil.is_link(p):
            return False
    return sysutil.leads_out(p, pp) is None


def _is_user_scope(path):
    """Whether `path` is one of USER_SCOPE or the .bak of one (lib.write_text puts it beside the real file)."""
    return any(_inside(path, u) or sysutil.same(path, os.path.realpath(u) + ".bak") for u in USER_SCOPE)


def _place(path, link=False):
    """Where what is claimed at `path` really is: the file a link leads to, or with `link` (a claim of the file or link itself) the link."""
    return os.path.join(os.path.realpath(os.path.dirname(path)), os.path.basename(path)) if link else os.path.realpath(path)


def _session_start(entry):
    """Whether hook entry `entry` (or a claim's identity, a string) runs this checkout's `plasma session-start`, with whatever else
    it says, as a shell line or an exec form (lib.session_start_roots, the rule lib.installed_root reads too)."""
    if isinstance(entry, str):
        entry = lib.hook_fields(entry)
    return (lib.hook_line(entry) is not None
            and any(os.path.isfile(os.path.join(r, "bin", "plasma")) and sysutil.same(r, lib.ROOT)
                    for r in lib.session_start_roots(entry["command"], entry.get("args")) if r))


def _session_row():
    """The command of the SessionStart row this checkout writes (hooks.USER_HOOKS), byte for byte."""
    return next((row[1] for row in hooks.USER_HOOKS if row[3] == "plasma session-start"), None)


def _session_rows():
    """The row of _session_row and its spelling before `-P`, which a machine updated and not yet synced still holds."""
    row = _session_row()
    return {row, hooks._PRE_P.get(row)} - {None}


def _get(doc, path):
    for k in path:
        doc = doc[k]
    return doc


def _prune(doc, path):
    """Take out the list or object at `path` while this run has left it empty, and each parent it empties in
    turn; the document itself stays (the caller decides about the file)."""
    while path:
        node = _get(doc, path)
        if not isinstance(node, (dict, list)) or node:
            return
        del _get(doc, path[:-1])[path[-1]]
        path = path[:-1]


def _drop_entries(doc, event, drop):
    """Take out of doc["hooks"][event] every entry for which drop(group, entry) holds; a group, the event and
    `hooks` left empty go with them. Returns how many went."""
    n = hooks.strip_if(doc["hooks"], event, doc["hooks"][event], drop)
    if n:
        _prune(doc, ["hooks"])  # strip_if has already deleted an event it emptied
    return n


def _drop_hooks(doc, drop):
    """_drop_entries over every event that is a list."""
    events = doc.get("hooks")
    if not isinstance(events, dict):
        return 0
    return sum(_drop_entries(doc, event, drop) for event in list(events) if isinstance(events.get(event), list))


class Run:
    """One uninstall: what it loaded, what it will write, what it said. Every file is read once, changed in
    memory and written (or deleted) once, at commit: `files` holds it under the first spelling of its path met (a project
    reached through a link has its files on record under the link and under the real folder)."""

    def __init__(self, apply):
        self.apply, self.files, self.failed, self.changes = apply, {}, False, []
        self.spelling = {}
        self.unwritten = set()  # the files commit had to leave as they were: their claims stay on record
        self.state_after_lock = False  # Windows: the state folder and its lock go once the lock is let go

    def say(self, line):
        print(line, flush=True)

    def fail(self, line):
        self.failed = True
        self.say("  ! " + line)

    def verb(self, what):
        return what if self.apply else "would " + what

    def key(self, path, link=False):
        """The spelling `files` holds `path` under (`link` as for _place)."""
        return self.spelling.setdefault(sysutil.canonical(_place(path, link)), path)

    def json(self, path):
        """The JSON object at `path`, loaded once, or None when there is none; lib.Unreadable for one that
        cannot be read, which is never written."""
        path = self.key(path)
        if path not in self.files:
            mtime = os.stat(path).st_mtime_ns if os.path.exists(path) else None
            doc = lib.read_owned(path, None)
            self.files[path] = {"kind": "json", "doc": doc, "was": lib.dumps(doc), "mtime": mtime}
        return self.files[path]["doc"]

    def text(self, path):
        path = self.key(path)
        if path not in self.files:
            text = lib.read_text(path)
            self.files[path] = {"kind": "text", "doc": text, "was": text}
        return self.files[path]["doc"]

    def set_text(self, path, text):
        self.files[self.key(path)]["doc"] = text

    def delete(self, path, tree=False):
        self.files[self.key(path, link=True)] = {"kind": "tree" if tree else "delete"}

    def commit(self):
        """Write or delete every file changed in memory; nothing for a dry-run. Returns nothing: a file that
        could not be written is a '!' line and the run fails."""
        files, self.files = self.files, {}
        if not self.apply:
            return
        for path, f in files.items():
            if f["kind"] == "tree":
                if os.path.islink(path):  # a link to a directory goes as a link, its target stays
                    lib.unlink(path)
                    self.changes.append(("unlink", path))
                elif os.path.isdir(path):
                    try:
                        lib.check_store_write(path, link=False)
                        shutil.rmtree(path)
                    except OSError as e:
                        self.fail("%s could not be removed (%s)" % (lib.short(path), e))
                        continue
                    lib.record("rmtree", path)
                    self.changes.append(("rmtree", path))
                continue
            if f["kind"] != "delete" and (f["doc"] is None or (lib.dumps(f["doc"]) if f["kind"] == "json" else f["doc"]) == f["was"]):
                continue  # not changed by this run
            # Left empty by this run: a settings.local.json or ~/.codex/hooks.json at {}, a text file with nothing in it.
            emptied = (f["doc"] == {} and (path.endswith(os.sep + SLP) or path == CODEX_HOOKS or path in AGY_EMPTY_FILES
                                           or path.endswith(AGY_MCP_TAIL)) if f["kind"] == "json"
                       else f["kind"] == "text" and not f["doc"].strip())
            if f["kind"] == "delete" or (emptied and not os.path.islink(path)):  # an emptied link is written through
                if os.path.lexists(path):
                    lib.unlink(path)
                    self.changes.append(("unlink", path))
                continue
            if f["kind"] == "json":
                if path == CLAUDE_JSON and os.path.exists(path) and os.stat(path).st_mtime_ns != f["mtime"]:
                    # Every open Claude Code session writes this file too (mcp.ClaudeJson.commit's rule).
                    self.fail("%s changed by another process while uninstalling; not written, run it again" % lib.short(path))
                    self.unwritten.add(path)
                    continue
                lib.write_json(path, f["doc"], mode="keep")
            else:
                lib.write_text(path, f["doc"], mode="keep")
            self.changes.append(("wrote", path))


def _folders(prof, profs):
    """Where the setup of project file `prof` is: its project_path and, for a bots file, each folder below that has it too."""
    return {os.path.normpath(p) for p in [prof["project_path"], *lib.setup_folders(prof, profs)[0]]} if prof.get("project_path") else set()


class Scope:
    """Which claims and which by-construction items a run takes: everything, an integration's, a project's."""

    def __init__(self, a, claims):
        self.integration, self.project = a.integration, a.project
        self.whole = not (a.integration or a.project)
        self.name = "integration " + a.integration if a.integration else "project " + a.project if a.project else "everything"
        self.refusal = None
        skipped = []
        profs = lib.projects(skipped)
        if a.integration and lib.on(a.integration):
            self.refusal = "%s is on in config/plasma.json: set it false first" % a.integration
        prof = profs.get(a.project) if a.project else None
        # Who owns an ignore block of this project: its claims carry the project's `project` (else its name).
        self.owners = {a.project, (prof or {}).get("project") or a.project} if a.project else set()
        if prof is not None and not prof.get("frozen"):
            self.refusal = ("%s is a live project, which the next plasma sync writes again: set \"frozen\": true in "
                            "config/projects/%s.claude.json, or delete it, first" % (a.project, a.project))
        on_claude = (claims or {}).get(CLAUDE_JSON, [])
        if a.project and prof is None:  # gone: its paths are where its claims are
            keys = set(mcp.recorded(on_claude, {a.project}, []))
            dirs = {os.path.dirname(os.path.dirname(f)) for f, cs in (claims or {}).items()
                    if f.endswith(os.sep + SLP) and any(c["owner"] == a.project for c in cs)}
            ppaths = sorted(keys) + sorted(dirs)
        else:
            try:
                ppaths = sorted(set().union(*(_folders(p, profs) for p in ([prof] if a.project else profs.values()))))
            except OSError as e:
                ppaths = []
                self.refusal = "%s cannot be listed (%s), so what plasma wrote below it is not known" % (lib.short(e.filename), e.strerror)
        if a.project and not ppaths and not self.refusal:
            self.refusal = "%s: no project with a project_path and no claim of it in the record" % a.project
        if a.project and skipped:
            self.refusal = "%s: the folder that project file names is not known, so neither is what is that project's: repair it first" % (
                ", ".join("config/projects/%s could not be read (%s)" % x for x in skipped))
        # A folder another project resolves to is that project's: none of it is in scope, and `shared` ({folder: its projects}) names it.
        self.others = {n: os.path.realpath(p["project_path"]) for n, p in profs.items()
                       if n != a.project and p.get("project_path")} if a.project else {}
        there = {p: sorted(n for n, o in self.others.items() if sysutil.same(o, p)) for p in ppaths}
        self.shared = {os.path.realpath(p): names for p, names in there.items() if names}
        # One spelling per real folder, the last: a gone project's files are on record under the spelling of `dirs`, not of `keys`.
        self.ppaths = list({sysutil.canonical(os.path.realpath(p)): p for p in ppaths if not there[p]}.values())
        self.real = [os.path.realpath(p) for p in self.ppaths]
        # Its servers are where the record says, an old folder's key included, less a key another project resolves to now.
        keys = set(mcp.recorded(on_claude, self.owners, ppaths))
        free = mcp.not_in_use(keys, [p for n, p in profs.items() if n != a.project])
        self.keys, self.kept = {"mcp:" + k for k in free}, sorted(keys.difference(free)) if a.project else []

    def has(self, *what):
        """Whether a by-construction item belonging to any of `what` (whole, codex, project) is in scope."""
        return (self.whole and "whole" in what) or (self.integration in what) or (bool(self.project) and "project" in what)

    def theirs(self, path, link=False):
        """Whether `path` is another project's: of the project folders it lies in, the deepest is another's (`link` as for _place)."""
        d = os.path.dirname(_place(path, link))
        mine = [p for p in self.real if _inside(d, p)]
        return any(_inside(d, o) and not any(_inside(p, o) for p in mine) for o in self.others.values())

    def under(self, path, link=False):
        d = os.path.dirname(_place(path, link))
        return any(_inside(d, p) for p in self.real) and not self.theirs(path, link) and not _is_user_scope(path)

    def _takes(self, file, c):
        if self.whole:
            return True
        if self.project:
            if owned.is_block(c):
                # An ignore block: the owner's, in the project's own .gitignore or in the .git/info/exclude of the repository
                # the project sits in or of one below it (a file shared with its other projects, whose own blocks stay: the tag names the folder).
                if os.path.basename(file) != "exclude":
                    return c["owner"] in self.owners and self.under(file)
                repo = os.path.realpath(os.path.dirname(os.path.dirname(os.path.dirname(file))))  # like self.real: git prints a Windows path with `/`
                return (c["owner"] in self.owners and (any(_inside(p, repo) for p in self.real) or self.under(file))
                        and not self.theirs(os.path.join(repo, owned.block_tag(c), "x")))
            if os.path.basename(file) == "exclude" and owned.is_line(c):
                # An ignore line in a repository's .git/info/exclude: the owner's, like a block (the file is shared with the repository's
                # other projects, whose own lines stay, a nested one's included).
                repo = os.path.realpath(os.path.dirname(os.path.dirname(os.path.dirname(file))))
                named = os.path.join(repo, str(c["at"][1]).strip("/").replace("/", os.sep), "x")
                if c["owner"] in self.owners:
                    return (any(_inside(p, repo) for p in self.real) or self.under(file)) and not self.theirs(named)
                # An integration's line (/.codex/, /.agents/: the owner is codex or agy): by the folder the line names, which
                # must lie under this project and not under a nested one.
                return self.under(named)
            return self.under(file, link=c["kind"] == "file") or (file == CLAUDE_JSON and c.get("part") in self.keys)
        # A row that several integrations share goes with the last of them: it is taken by any of them, only when none of
        # the others is still on (its claim names whichever was on when it was written).
        names = hooks.claim_integrations(c)
        if self.integration in names:
            return not any(lib.on(n) for n in names if n != self.integration)
        return c["owner"] == self.integration or (self.integration == "codex" and (file == CODEX_HOOKS or c.get("part") == "skills"))

    def select(self, claims):
        """[(file, claim)] in scope, in the record's order. A claimed .bak goes with its file when every claim of
        that file is in scope (a project's: when it lies under the project)."""
        out = [(f, c) for f, cs in claims.items() for c in cs if c.get("part") != "bak" and self._takes(f, c)]
        taken = collections.Counter(f for f, _ in out)
        for f, cs in claims.items():
            for c in cs:
                if c.get("part") != "bak":
                    continue
                base = f[:-len(".bak")]
                if _holds_user_servers(f):  # the user's own servers from before plasma: never deleted, named in the report
                    continue
                whole_file = base in claims and taken.get(base) == sum(1 for x in claims[base] if x.get("part") != "bak")
                if self.whole or (self.under(f, link=True) if self.project else whole_file and taken.get(base)):
                    out.append((f, c))
        return out


def _found(run, file, c):
    """owned.current over the run's loaded copy of `file`."""
    if c["kind"] == "file":
        if run.key(file, link=True) in run.files:  # already deleted by this run
            return False, None
        return owned.current(file, c)
    if owned.is_text(c):
        text = run.text(file)
        return (False, None) if text is None else owned.current(file, c, text)
    doc = run.json(file)
    return (False, None) if doc is None else owned.current(file, c, doc)


def _take_out(run, file, c):
    """Remove claim `c`, found and unchanged (a block: found with its markers whole), from the run's copy of `file`."""
    kind, at = c["kind"], c["at"]
    if kind == "file":
        run.delete(file)
    elif owned.is_block(c):
        run.set_text(file, gitblock.without(run.text(file), owned.block_tag(c)))
    elif owned.is_line(c):
        lines = run.text(file).splitlines(keepends=True)
        run.set_text(file, "".join(l for l in lines if l.strip() != at[1]))
    elif kind == "hook":
        doc = run.json(file)
        event, matcher, cmd = owned.hook_site(at)
        _drop_entries(doc, event, lambda g, h: lib.hook_line(h) == cmd and (matcher is owned.ANY or g.get("matcher") == matcher)
                      and owned.removable(c, h))
    else:
        doc = run.json(file)
        parent = _get(doc, at[:-1])
        if kind == "item":
            parent[:] = [v for v in parent if v != at[-1]]
        else:
            del parent[at[-1]]
        _prune(doc, at[:-1])


def _claims(run, chosen):
    """Take out every claim of `chosen` whose value is unchanged; name each edited one. Returns the claims
    handled (removed, edited or already gone), which leave the record."""
    handled, by_file = [], {}
    for f, c in chosen:
        by_file.setdefault(f, []).append(c)
    for f, cs in by_file.items():
        removed = gone = 0
        try:
            for c in cs:
                found, value = _found(run, f, c)
                if not found:
                    gone += 1
                elif not owned.block_removable(c, value):
                    run.say("  ! %s %s was edited, left in place" % (lib.short(f), json.dumps(c["at"], ensure_ascii=False)))
                else:
                    _take_out(run, f, c)
                    removed += 1
                handled.append((f, c))
        except lib.Unreadable as e:
            run.fail("%s could not be read (%s): its claims are left in place" % (lib.short(f), e.reason))
            continue
        if removed or gone:
            run.say("   %s -> %s %d claim(s)%s" % (lib.short(f), run.verb("remove"), removed,
                                                   ", %d already gone" % gone if gone else ""))
    return handled


def _agents_links(run, pp, plasma_skills):
    """Queue the plasma-owned links of <pp>/.agents/skills not already queued, never through a link or junction at .agents or
    .agents/skills (a link there leads outside the project, and what is listed there is not the project's). Returns how many."""
    d = os.path.join(pp, ".agents", "skills")
    if not os.path.isdir(d) or not _clean_path(pp, ".agents", "skills"):
        return 0
    links = [os.path.join(d, x) for x in sorted(os.listdir(d))
             if os.path.join(d, x) not in run.files
             and skills.is_plasma_agents_link(os.path.join(d, x), x, plasma_skills)]
    for p in links:
        run.delete(p)
    if links:
        run.say("   %s -> %s %d link(s) plasma made" % (lib.short(d), run.verb("remove"), len(links)))
    return len(links)


def _by_construction(run, scope):
    """What plasma made that needs no claim, in scope. Returns how many items it found."""
    n = 0
    plasma_skills = os.path.realpath(os.path.join(lib.STACK, "skills"))
    for agent, d in SKILL_DIRS.items():
        if not scope.has("whole", agent):
            continue
        links = [os.path.join(d, x) for x in skills.stack_skill_links(d)]
        for p in links:
            run.delete(p)
        if links:
            run.say("   %s -> %s %d link(s) into plasma's skills/" % (lib.short(d), run.verb("remove"), len(links)))
        n += len(links)
    for a in adapters.registry():  # each harness's own by-construction items (a project's .agents/skills links are Codex's)
        n += a.uninstall(run, scope)
    # Widen .agents/skills cleanup to cover skill_keep extras (links into plasma's skills/), a listed plugin's
    # skills (links into the plugins home) and any plasma-owned .agents/skills links not already queued by an adapter, leaving unowned real
    # directories/files and foreign symlinks untouched.
    if scope.has("whole", "codex", "project") or (scope.integration == "agy" and not lib.on("codex")):
        for pp in scope.ppaths:
            n += _agents_links(run, pp, plasma_skills)
    for pp in scope.ppaths:
        if not scope.has("whole", "project"):
            continue
        n += _project_files(run, pp, scope.owners)
    if scope.whole and os.path.isdir(CACHE):
        n += 1
        run.delete(CACHE, tree=True)
        run.say("   %s -> %s" % (lib.short(CACHE), run.verb("remove")))
    d = plugins.bin_home()
    if scope.whole and os.path.isdir(d):
        try:
            names = sorted(os.listdir(d))
        except OSError as e:
            names = []
            run.fail("%s could not be read (%s), so the commands plasma linked there stay" % (lib.short(d), e.strerror))
        links = [p for p in (os.path.join(d, x) for x in names) if plugins._ours(p)]
        for p in links:
            run.delete(p)
        if links:
            run.say("   %s -> %s %d command(s) plasma linked for a plugin" % (lib.short(d), run.verb("remove"), len(links)))
        n += len(links)
    return n


def _read(p):
    with open(p, encoding="utf-8", newline="") as fh:
        return fh.read()


def _guard_project(entry):
    """The NAME of a guard entry's `--project NAME` (skills.guard_command), or None."""
    line = lib.hook_line(entry)
    words = lib.hook_parts(line) or skills.shell_words(line) or line.split()
    return dict(zip(words, words[1:])).get("--project")


def _project_files(run, pp, owners=()):
    """A project's guard entries, its copy of AGENT-SYSTEM.md and its pointer block. Returns how many it found. `owners`: the names of the
    one project a run is for (Scope.owners), empty in a run for everything."""
    n = 0
    slp = os.path.join(pp, SLP)
    claude_ok = _clean_path(pp, ".claude")
    if not claude_ok and os.path.lexists(os.path.join(pp, ".claude")):
        run.say("  ! %s is a link or leads outside the project, left alone: nothing under it is read or removed" % lib.short(os.path.join(pp, ".claude")))
    try:
        doc = run.json(slp) if claude_ok else None
    except lib.Unreadable as e:
        run.fail("%s could not be read (%s): its guard entries are left in place" % (lib.short(slp), e.reason))
        doc = None
    if doc is not None:
        scripts = [row[0] for row in skills.GUARDS]
        shared = owners and sysutil.leads_out(slp, pp)  # the file may be another project's too

        def ours(g, h):
            if not any(skills._runs_plasma_guard(lib.hook_line(h), s) for s in scripts):
                return False
            name = _guard_project(h)
            if not shared or name in owners:
                return True
            run.say("  ! %s: a guard entry of %s left in place, the file is a link to %s"
                    % (lib.short(slp), "project " + name if name else "no named project", lib.short(shared)))
            return False
        k = _drop_hooks(doc, ours)
        if k:
            run.say("   %s -> %s %d guard entry(ies)" % (lib.short(slp), run.verb("remove"), k))
        n += k
    copy = os.path.join(pp, ".claude", "AGENT-SYSTEM.md")
    if claude_ok and os.path.lexists(copy):
        n += 1
        try:
            text = system_doc.doc_text(_read(system_doc.CANON))
            ours = not os.path.islink(copy) and any(lib.holds(copy, b + text) for b in system_doc.BANNERS)
        except (OSError, UnicodeDecodeError) as e:
            run.fail("%s left in place: %s cannot be read (%s), so the copy cannot be compared" % (lib.short(copy), lib.short(system_doc.CANON), e))
        else:
            if ours:
                run.delete(copy)
                run.say("   %s -> %s" % (lib.short(copy), run.verb("remove")))
            else:
                run.say("  ! %s is not the copy plasma writes, left in place" % lib.short(copy))
    for fname in ("AGENTS.md", "CLAUDE.md"):
        md = os.path.join(pp, fname)
        try:
            text = None if sysutil.is_link(md) or not _clean_path(pp, fname) else run.text(md)
        except lib.Unreadable:
            text = None
        if text is not None and system_doc.has_marker(text):
            n += 1
            if system_doc.marker_error(text):  # plasma writes exactly one pair
                run.say("  ! %s: the markers are not one BEGIN then one END, left in place" % lib.short(md))
            else:
                b, e = system_doc.block_span(text)[:2]
                nl = "\r\n" if "\r\n" in text else "\n"  # the file's own line end, so a CRLF file stays CRLF throughout
                head, tail = text[:b].rstrip("\r\n"), text[e:].lstrip("\r\n")
                new = head + (nl * 2 if head and tail else nl if head else "") + tail
                run.set_text(md, new)
                run.say("   %s -> %s the pointer block%s" % (lib.short(md), run.verb("remove"),
                                                           "; the file is left empty and goes" if not new.strip() else ""))
    return n


def _holds_user_servers(bak):
    """Whether `bak` is the once-ever .bak of ~/.claude.json and holds top-level (user-scope) mcpServers: the user's own, from before
    plasma, which a sync clears. An uninstall never deletes it."""
    if os.path.realpath(bak) != os.path.realpath(CLAUDE_JSON) + ".bak":
        return False
    doc = lib.read_json(bak, quiet=True)
    return isinstance(doc, dict) and bool(doc.get("mcpServers"))


def _old_baks(scope, claims):
    """The .bak files beside what plasma writes with a once-ever backup that the record does not claim."""
    bases = []
    if scope.has("whole"):
        bases += [CLAUDE_JSON, USER_SETTINGS]
    if scope.has("whole", "codex"):
        bases.append(CODEX_HOOKS)
    for pp in scope.ppaths:
        if scope.has("whole", "project"):
            bases.append(os.path.join(pp, SLP))
        if scope.has("whole", "codex", "project"):
            bases.append(os.path.join(pp, ".codex", "config.toml"))
    claimed = {f for f, cs in (claims or {}).items() if any(c.get("part") == "bak" for c in cs)}
    out = []
    for b in bases:
        bak = os.path.realpath(b) + ".bak"
        if os.path.lexists(bak) and bak not in claimed and bak not in out:
            out.append(bak)
    return out


def _last(run, scope, deferred):
    """plasma's SessionStart row in ~/.claude/settings.json: through its claim when the record holds it, else by
    its exact command; a row that runs plasma's session-start with anything changed is the user's, and named.
    Returns how many items it found by construction (0 or 1)."""
    if deferred:
        _claims(run, deferred)
    try:
        doc = run.json(USER_SETTINGS)
    except lib.Unreadable as e:
        if not deferred:  # the claims above named it
            run.fail("%s could not be read (%s): plasma's SessionStart row is left in place" % (lib.short(USER_SETTINGS), e.reason))
        return 0
    rows = _session_rows()
    k = 0 if deferred or doc is None or not rows else _drop_hooks(doc, lambda g, h: lib.hook_line(h) in rows)
    if k:
        run.say("   %s -> %s plasma's SessionStart row" % (lib.short(USER_SETTINGS), run.verb("remove")))
    if doc is not None and any(_session_start(h) for *_, h in lib.hook_entries(doc)[0]):
        run.say("  ! %s: a SessionStart row that runs plasma's session-start was edited, left in place" % lib.short(USER_SETTINGS))
    run.commit()
    return 1 if k else 0


def _record():
    """(claims, warning): the ownership record's claims, None when there is no record to go by."""
    claims, warn = owned.load()
    return (None if warn or not os.path.exists(owned.path()) else claims), warn


def _plan(a):
    """(scope, claims, lines): what the record and the arguments allow, and the '!' lines that stop the run."""
    claims, warn = _record()
    scope = Scope(a, claims)
    if scope.refusal:
        return scope, claims, ["  ! " + scope.refusal]
    if warn:  # nothing is known of what plasma wrote: the record stays for repair, not deleted with the state directory
        return scope, claims, [warn, "  ! the record is kept: repair it, or delete it to uninstall only what plasma makes by construction"]
    return scope, claims, []


def main(a):
    """plasma uninstall [NAME | --integration N] [--apply]: 0, or 1 on a FAIL or a refusal."""
    scope, claims, stop = _plan(a)
    print("plasma uninstall: %s (%s)" % (scope.name, "APPLY" if a.apply else "dry-run: nothing is written; --apply removes"), flush=True)
    if not stop and a.apply:
        ok, why = lib.may_write()
        stop = [] if ok else ["  ! " + why]
    if stop:
        print("\n".join(stop))
        return 1
    run = Run(a.apply)
    had_state = os.path.isdir(lib.STATE)  # before lib.lock, which makes it
    if not a.apply:
        return _uninstall(run, scope, claims, had_state)
    with lib.lock():
        scope, claims, stop = _plan(a)  # the record as a sync that ran before the lock left it
        if stop:
            print("\n".join(stop))
            return 1
        rc = _uninstall(run, scope, claims, had_state)
    if run.state_after_lock:
        try:
            os.remove(lib.LOCK)
            os.rmdir(lib.STATE)
        except OSError as e:
            print("  ! %s could not be removed (%s)" % (lib.short(lib.STATE), e), flush=True)
            return 1
        lib.record("rmtree", lib.STATE)
    return rc


def _unreached(run, scope, chosen):
    """The claims of `chosen` that are files of a project's folder that is not there, each folder named on a '!' line: the folder may be a link that
    is gone, with the files still where it led, so "already gone" is not known and the claims stay on record. Only for a project NAME: a whole
    uninstall ends the record anyway."""
    out = []
    for pp in scope.ppaths if scope.project else ():
        here = [] if os.path.isdir(pp) else [(f, c) for f, c in chosen if _inside(f, pp)]
        if here:
            run.fail("%s is not there: what plasma wrote in it stays on record (%d claim(s)). If it was a link, make it again and run this again"
                     % (lib.short(pp), len(here)))
            out += here
    return out


def _others_servers(run, scope, claims):
    """Say which servers of this project's folder stay because the record holds them as another project's, the one synced last there."""
    mine = {os.path.normcase(k): k for pp in (scope.ppaths if scope.project else ()) for k in (mcp.written_key(pp), mcp.project_key(pp))}
    doc, left = lib.read_json(CLAUDE_JSON, quiet=True) or {} if mine else {}, {}
    for c in (claims or {}).get(CLAUDE_JSON, []):
        key = os.path.normcase(c.get("part", "").removeprefix("mcp:"))
        if key in mine and c["owner"] and c["owner"] not in scope.owners and owned.unchanged(CLAUDE_JSON, c, doc):
            left.setdefault((mine[key], c["owner"]), set()).add(c["at"][-1])
    for (key, owner), names in left.items():
        run.say("   servers left under %s: %s (on record as %s's: with no project file naming this folder, `plasma uninstall %s` takes them out)"
                % (key, ", ".join(sorted(names)), owner, owner))


def _uninstall(run, scope, claims, had_state):
    if claims is None:
        run.say("== claims == NOT RUN, NOT ARMED: no ownership record (%s); only what plasma makes by construction"
                % lib.short(owned.path()))
        chosen = []
    else:
        run.say("== claims (%s) ==" % lib.short(owned.path()))
        chosen = scope.select(claims)
    deferred = [(f, c) for f, c in chosen
                if scope.whole and f == USER_SETTINGS and c["kind"] == "hook" and _session_start(c["at"][-1])]
    unreached = _unreached(run, scope, chosen)
    handled = _claims(run, [x for x in chosen if x not in deferred and x not in unreached])
    doc = lib.read_json(CLAUDE_JSON, quiet=True) or {} if scope.kept else {}
    for k in scope.kept:
        left = sorted(c["at"][-1] for c in claims[CLAUDE_JSON] if c.get("part") == "mcp:" + k and owned.unchanged(CLAUDE_JSON, c, doc))
        if left:
            run.say("   servers left under %s: %s (another project is there now)" % (k, ", ".join(left)))
    _others_servers(run, scope, claims)
    for d, names in scope.shared.items():
        run.say("   %s is left as it is: it is the folder of %s too" % (lib.short(d), ", ".join(names)))
    run.say("== made by construction ==")
    items = _by_construction(run, scope)
    run.commit()
    if claims is not None and not (scope.whole and not run.failed) and handled and run.apply:
        gone = {id(c) for f, c in handled if run.key(f) not in run.unwritten}
        for f in dict.fromkeys(f for f, _ in handled):
            owned.record(f, [c for c in claims[f] if id(c) not in gone], True)
    if scope.whole and run.failed:
        run.say("  ! plasma's SessionStart row and %s stay while something above failed: run it again once that is fixed"
                % lib.short(lib.STATE))
    elif scope.whole:
        run.say("== last ==")
        items += _last(run, scope, deferred) + had_state
    if scope.whole and not run.failed and os.path.isdir(lib.STATE):
        if sysutil.WINDOWS and run.apply:
            # Windows deletes no file a process holds open, and this run holds the lock in the folder: everything else goes
            # now, the lock and the folder once the lock is let go (main).
            for name in os.listdir(lib.STATE):
                child = os.path.join(lib.STATE, name)
                if child != lib.LOCK:
                    run.delete(child, tree=os.path.isdir(child) and not os.path.islink(child))
            run.state_after_lock = True
        else:
            run.delete(lib.STATE, tree=True)
        if had_state:  # else the run's own lock made it
            run.say("   %s -> %s" % (lib.short(lib.STATE), run.verb("remove")))
        run.commit()
    baks = _old_baks(scope, claims)
    if baks:
        run.say(".bak files older than the record, left in place:")
        for b in baks:
            run.say("   " + lib.short(b))
    held = [f for f, cs in (claims or {}).items() if any(c.get("part") == "bak" for c in cs) and _holds_user_servers(f)]
    if held and scope.has("whole"):
        have = os.path.exists(mcp.user_scope_copy())
        run.say("kept, it holds your user-scope MCP servers from before plasma%s:" % (" (a copy of them is in %s)" % lib.short(mcp.user_scope_copy()) if have else ""))
        for b in held:
            run.say("   " + lib.short(b))
    run.say("looked at %d claim(s) and %d item(s) plasma made by construction" % (len(chosen), items))
    servers = [] if scope.integration else _unrecorded_servers(scope, claims)
    if claims is None and not items and not scope.shared:  # shared: nothing of its own to look at, the line above says whose the folder is
        if not scope.whole or run.failed:
            run.say("FAIL: looked at zero: no ownership record and nothing plasma made by construction")
            run.failed = True
        elif not servers:
            run.say("nothing left of plasma on this machine: no ownership record, no state directory, nothing made by construction")
    found = servers + (_leftovers() if scope.whole else [])
    if found:
        run.say("Left in place (plasma never removes these; each with its command, run by hand%s):" % IN_SHELL)
        for where, what, cmd in found:
            run.say("   %s  %s: %s" % (where, what, cmd))
    if scope.whole:
        run.say("To delete the plasma checkout itself (never run by plasma)%s: %s" % (IN_SHELL, _remove_command(lib.ROOT)))
    return 1 if run.failed else 0


IN_SHELL = ", in PowerShell" if sysutil.WINDOWS else ""


def _remove_command(path):
    """The command that deletes `path` and nothing else, for the shell IN_SHELL names: on Windows `rm -rf C:\\...` fails in PowerShell and does nothing
    in Git Bash. PowerShell reads [ and ] as a pattern without -LiteralPath, and ends a quoted text at the curly single quotes too."""
    if sysutil.WINDOWS:
        return "Remove-Item -Recurse -Force -LiteralPath '%s'" % re.sub("(['\u2018-\u201b])", r"\1\1", path)
    return "rm -rf %s" % shlex.quote(path)


def _holds(path, text):
    """Whether the file `path` can be read and holds `text`."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return text in fh.read()
    except OSError:
        return False


def _user_path():
    """The user PATH Windows keeps for this account, "" when there is none."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            return os.path.expandvars(str(winreg.QueryValueEx(key, "Path")[0]))
    except OSError:
        return ""


def _unrecorded_servers(scope, claims):
    """_leftovers' rows for the servers in a project's entry of ~/.claude.json that have the name of a registry server and are on no record (it went
    with a ~/.plasma deleted by hand): plasma's or the person's own, so named, never removed. Only the name: the definition can hold a secret."""
    registry = (lib.read_json(os.path.join(lib.STACK, "config", "mcp-registry.json"), quiet=True) or {}).get("servers") or {}
    entries = (lib.read_json(CLAUDE_JSON, quiet=True) or {}).get("projects") or {}
    known = {tuple(c["at"]) for c in (claims or {}).get(CLAUDE_JSON, [])}
    out = []
    for pp in scope.ppaths:
        for key in dict.fromkeys((mcp.project_key(pp), mcp.written_key(pp))):
            for name in sorted((entries.get(key) or {}).get("mcpServers") or {}):
                if name in registry and ("projects", key, "mcpServers", name) not in known:
                    out.append(("server %s of %s in ~/.claude.json" % (name, lib.short(pp)), "it has the name of a server of your registry and is not on plasma's "
                                "record, so it may be your own; it can hold an old secret", "in that folder, claude mcp remove -s local %s" % name))
    return out


def _leftovers():
    """[(where, what, command)] of what plasma made once and an uninstall does not remove, each with its own command (never run by plasma): what install.sh or install.ps1
    made in ~/.local/bin and on PATH, the marketplaces of the plugins, the toolchain files, the person's own data. Only what is there is named."""
    home = lib.HOME
    found = []
    bin_home = plugins.bin_home()
    link = os.path.join(bin_home, "plasma")
    if os.path.islink(link):
        found.append((lib.short(link), "install.sh's link to the engine (it dangles once the checkout is gone)", _remove_command(link)))
    if sysutil.WINDOWS:
        for name, mark, what in (("plasma.cmd", r".plasma\engine\bin\plasma.cmd", "cmd and PowerShell"),
                                 ("plasma", "# plasma for Git Bash, written by install.ps1", "Git Bash")):
            if _holds(os.path.join(bin_home, name), mark):
                found.append((lib.short(os.path.join(bin_home, name)), "install.ps1's `plasma` for %s" % what, _remove_command(os.path.join(bin_home, name))))
        if any(d and os.path.normcase(os.path.normpath(d)) == os.path.normcase(bin_home) for d in _user_path().split(";")):
            found.append(("your user PATH", "holds %s, which install.ps1 adds (other tools use that folder too)" % lib.short(bin_home),
                          "take it out in Windows Settings, \"Edit environment variables for your account\""))
    mise = os.path.join(bin_home, "mise.exe" if sysutil.WINDOWS else "mise")
    if os.path.lexists(mise):
        found.append((lib.short(mise), "mise, which the install script puts there when you have none (it may be your own mise: plasma cannot tell)", _remove_command(mise)))
    for name in (".profile", ".bashrc", ".zshrc"):
        rc = os.path.join(home, name)
        if _holds(rc, "plasma: ~/.local/bin on PATH"):
            found.append((lib.short(rc), "install.sh's PATH block (two lines headed `# plasma: ~/.local/bin on PATH`)", "edit it and delete those two lines"))
    plugins_dir = os.path.join(lib.MACHINE, "plugins")
    known = lib.read_json(os.path.join(home, ".claude", "plugins", "known_marketplaces.json"), quiet=True)
    for name in sorted(known) if isinstance(known, dict) else ():
        folder = marketplace.registry_path(name)
        if folder and sysutil.same(os.path.dirname(folder), plugins_dir):
            found.append(("marketplace %s" % name, "Claude Code's entry for the plugin folder %s" % lib.short(folder), "claude plugin marketplace remove %s" % name))
    for path, what in ((os.path.join(home, ".config", "mise", "conf.d", "plasma.toml"), "the toolchain plasma.toml of mise (`plasma toolchain --fix` wrote it)"),
                       (os.path.join(home, ".default-python-packages"), "mise's default python packages (check it before removing: it may hold your own)")):
        if os.path.lexists(path):
            found.append((lib.short(path), what, _remove_command(path)))
    share = os.environ.get("LOCALAPPDATA") or os.path.join(home, "AppData", "Local") if sysutil.WINDOWS else os.path.join(home, ".local", "share")
    installs = os.path.join(share, "mise", "installs")
    try:
        names = sorted(os.listdir(installs))
    except OSError:  # not there, or not to be read
        names = []
    for path in (os.path.join(installs, n) for n in names if n.startswith("http-")):
        found.append((lib.short(path), "a mise `http:` install: a plugin's from an older plasma, or your own", _remove_command(path)))
    for path, what in ((plugins_dir, "the plugins you added"),
                       (os.path.join(lib.MACHINE, "credentials"), "your credentials"),
                       (os.path.join(lib.MACHINE, "data"), "your data"),
                       (os.path.join(lib.MACHINE, "logs"), "logs"),
                       (lib.STACK, "your stack: config and skills (a git repository of your own, perhaps)")):
        if os.path.lexists(path):
            found.append((lib.short(path), what, _remove_command(path)))
    return found
