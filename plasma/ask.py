"""The questions of `plasma new @NAME`, in the owner's order, and what each answer becomes.

  1 groups, skills  the group folders of skills/ (each with its members), then the final list of skills, which is the groups' members
                  edited by adding and removing; `--groups` (`--sets` is the old name) or `--skills` alone answers both, and so does the
                  pair
  2 servers       the MCP servers of config/mcp-registry.json (an account server is `<service>-<project>`)

Each question is a flag: --groups (--sets), --skills (the final list, replacing what the groups give), --server. `none` is the explicit
empty answer. A flag asks nothing; a question whose flag is absent is asked only in a terminal and never with --yes, so the same data by
flags or by answers writes the same files. Where nothing is asked (no terminal, or --yes), one question flag makes the other question need
its flag (`none` is an answer), and the error names what is missing. `@NAME:` in front of a value names the profile it is for, and replaces
the value without it. An answer is validated whole, before the first write, with every problem named.

The rules on what must exist are plasma/configure.py's (`Plan`), on documents that are not on disk yet. The row is built here and not by
`Plan`, which edits a profile through its definition on disk: this one may not exist yet.

What is written is not here: plasma/new.py writes it (all or nothing)."""
import copy
import os
import sys

from plasma import configure, lib, profiles, selector, skills

DEFAULT_LABEL = "default"  # the label of the project's own lists when a project offers profiles (profiles.default)
NONE = "none"


class Cancelled(Exception):
    """The owner ended a question (Esc), or the recorded answers of a test ran out."""


class Asker:
    """The questions' transport. `keys` (a list with one list of key names per question) replaces the terminal in a test; without it the
    terminal is asked. `interactive` says whether anything may be asked at all."""

    def __init__(self, keys=None, interactive=None):
        self.keys = None if keys is None else list(keys)
        self.interactive = (sys.stdin.isatty() and sys.stdout.isatty()) if interactive is None else interactive

    def pick(self, qid, title, rows):
        """The ids switched on after the owner went through `rows` ((id, label, on)): the starting ones, changed as asked."""
        if self.keys is not None:
            if not self.keys:
                raise Cancelled("the recorded keys ran out at the question %s" % qid)
            changes = selector.run([(title, rows)], keys=self.keys.pop(0))
        else:
            changes = selector.run([(title, rows)])
        if changes is None:
            raise Cancelled("cancelled at the question %s" % qid)
        return [key for key, _, on in rows if changes.get(key, on)]


def make_asker():
    """The asker `plasma new` uses. A function so a test replaces it with one that holds recorded answers."""
    return Asker()


# ---- the flags ---------------------------------------------------------------------------------------------------------------

def _names(text):
    return [t.strip() for t in text.split(",")]


def parse_scoped(flag, occurrences, problems):
    """{scope: [values]} of a repeatable flag whose value may start `@PROFILE:`. The scope None is the unscoped one. `none` is [].
    None when the flag was not given."""
    if not occurrences:
        return None
    out = {}
    for text in occurrences:
        scope = None
        if text.startswith("@"):
            head, sep, text = text.partition(":")
            if not sep or not head[1:]:
                problems.append("%s %s: a scoped value is written @PROFILE:VALUE" % (flag, head + sep + text))
                continue
            scope = head[1:]
        values = _names(text)
        if "" in values:
            problems.append("%s: an empty name in %r" % (flag, text))
            continue
        out.setdefault(scope, [])
        out[scope] += [] if values == [NONE] else values
    return out


class Flags:
    """What the command line answered: None where a flag was not given."""

    def __init__(self, a, problems):
        self.sets = parse_scoped("--sets", getattr(a, "sets", None), problems)
        self.skills = parse_scoped("--skills", getattr(a, "skills", None), problems)
        self.servers = parse_scoped("--server", getattr(a, "server", None), problems)

    def of(self, table, scope):
        """What `table` (sets, skills or servers) says for one scope: its own value, else the unscoped one, else None."""
        if table is None:
            return None
        return table[scope] if scope in table else table.get(None)


# ---- the context -------------------------------------------------------------------------------------------------------------

class Context:
    """What the questions are about: the project's name and its file as they are, the skill groups and the registry; `draft` checks what a
    name must be (configure.Plan's rules)."""

    def __init__(self, name, plasma, proj):
        self.name, self.proj = name, proj
        self.draft = configure.Plan(name, None, {"plasma": plasma, "project": proj})
        self.defs_read = {}  # {profile: its definition} for the existing definition the answers were checked against (apply fills it)
        self.sets = skills.groups(os.path.join(lib.STACK, "skills"))  # the folders of skills/ a project can name with `@group`
        self.installed = sorted(configure.installed_skills())
        self.registry = sorted(self.draft.registry())
        others = [n for n in lib.projects() if n != name]
        self.owner = {s: o for s in self.registry for o in [owner_of(s, name, others)] if o}  # an account server of another project

    def server_rows(self, kinds=None):
        """The servers worth asking about: not another project's account server."""
        out = []
        for s in self.registry:
            if s in self.owner:
                continue
            if kinds is not None and kind_of(s, self.name) not in kinds:
                continue
            out.append(s)
        return out


def owner_of(server, project, others):
    """The other project whose account server `server` (`<service>-<project>`) is, or None. A project's own is its own, and when the
    names of two projects both end the server's, the longer is the owner: hero does not take vercel-el-hero, which is el-hero's."""
    named = [o for o in [project] + list(others) if server.endswith("-" + o) and len(server) > len(o) + 1]
    if not named:
        return None
    best = max(named, key=len)
    return None if best == project else best


def kind_of(server, project):
    """The kind of MCP server a profile definition lists for `server`: the service of an account server `<service>-<project>`, else
    the server's own name."""
    suffix = "-" + project
    return server[:-len(suffix)] if server.endswith(suffix) and len(server) > len(suffix) else server


# ---- the answers -------------------------------------------------------------------------------------------------------------

def lists_answered(flags, scope):
    """Whether the flags answer the skills question of `scope` (`--sets`, `--skills` or both)."""
    return flags.of(flags.sets, scope) is not None or flags.of(flags.skills, scope) is not None


def ask_lists(ctx, asker, scope, flags, definition_kinds, interactive):
    """The list questions of profile `scope`, each only when its flag is absent: {"sets", "skills", "servers"}, `skills` None when the
    final list is the sets' members as they are."""
    given_sets, given_skills, given_servers = flags.of(flags.sets, scope), flags.of(flags.skills, scope), flags.of(flags.servers, scope)
    label = "profile @%s: " % scope
    sets, skills, servers = given_sets, given_skills, given_servers
    if interactive and not lists_answered(flags, scope):  # the two questions, or none of them
        rows = [(s, "%s: %s" % (s, ", ".join(ctx.sets[s])), False) for s in ctx.sets]
        sets = asker.pick("sets", label + "skills, by groups (folders of skills/)", rows)
        members = {n for s in sets or [] for n in ctx.sets.get(s, [])}
        skills = asker.pick("skills", label + "the final list of skills (the sets' members are on; add and remove)",
                            [(n, n, n in members) for n in ctx.installed])
    if servers is None and interactive:
        rows = ctx.server_rows(definition_kinds)
        servers = asker.pick("servers", label + "MCP servers (an account server is <service>-<project>)", [(s, s, False) for s in rows])
    return {"sets": sets or [], "skills": skills, "servers": servers or []}


def gather(a, ctx, asker, profile):
    """(the answers of ask_lists for the one profile `plasma new @NAME` makes, or None, problems). Asks what the flags did not answer, in
    the owner's order, only when `asker.interactive` and `a.yes` is not given; never writes."""
    problems = []
    flags = Flags(a, problems)
    ask_on = asker.interactive and not a.yes
    for table, flag in ((flags.sets, "--sets"), (flags.skills, "--skills"), (flags.servers, "--server")):
        for scope in (table or {}):
            if scope not in (None, profile):
                problems.append("%s @%s: that is not the profile of this run (@%s)" % (flag, scope, profile))
    if any(t is not None for t in (flags.sets, flags.skills, flags.servers)) and not ask_on:
        missing = [] if lists_answered(flags, profile) else ["--sets or --skills"]  # nothing will be asked: each question needs its flag
        if flags.of(flags.servers, profile) is None:
            missing.append("--server")
        if missing:
            problems.append("nothing is asked here, and one question has its flag, so each needs its flag (none is an answer): missing %s"
                            % ", ".join(missing))
    if problems:
        return None, problems
    try:
        existing = definition_or_none(profile)
    except profiles.ProfileError as e:
        return None, [str(e)]
    return ask_lists(ctx, asker, profile, flags, None if existing is None else set(existing["server_kinds"]), ask_on), []


# ---- applying the answers to the documents ----------------------------------------------------------------------------------

def refusal_text(e):
    return str(e).replace("\n", " ")


def final_skills(ctx, target):
    """The final list of skills of one scope, sorted: `skills` as given, else the members of the sets."""
    if target["skills"] is not None:
        return sorted(set(target["skills"]))
    return sorted({n for s in target["sets"] for n in ctx.sets.get(s, [])})


def skill_items(ctx, target):
    """([the sets to name as `@SET`], [the skills to name]) of one scope: a chosen set whose every member is in the final list stays
    a set, and the rest of the final list is named. The same function for flags and for answers, so the same data gives the same row."""
    final = final_skills(ctx, target)
    whole = [s for s in ctx.sets if s in target["sets"] and set(ctx.sets[s]) <= set(final)]
    covered = {n for s in whole for n in ctx.sets[s]}
    return whole, [n for n in final if n not in covered]


def profile_row(ctx, scope, target, kinds, problems):
    """(the project's row for profile `scope`, whether the definition needs `server_kinds` of the row's servers). The names are
    checked with configure.Plan's rules (what must exist), written as the profile's row holds them."""
    draft = ctx.draft
    whole, names = skill_items(ctx, target)
    for s in target["sets"]:
        try:
            draft.need_set(s)
            draft.need_members_installed(s)
        except configure.Refusal as e:
            problems.append("profile @%s: %s" % (scope, refusal_text(e)))
    for n in final_skills(ctx, target):
        try:
            draft.need_skill(n)
        except configure.Refusal as e:
            problems.append("profile @%s: %s" % (scope, refusal_text(e)))
    row = {}
    if whole or names:
        row["skills"] = ["@" + s for s in whole] + names
    assigned = {}
    for s in sorted(set(target["servers"])):
        try:
            draft.need("server", s, draft.registry(), " in config/mcp-registry.json")
            draft.need_secrets(s)
        except configure.Refusal as e:
            problems.append("profile @%s: %s" % (scope, refusal_text(e)))
            continue
        if s in ctx.owner:
            problems.append("profile @%s: server '%s' is the account server of project %s" % (scope, s, ctx.owner[s]))
        else:
            kind = kind_of(s, ctx.name)
            if kind in assigned:
                problems.append("profile @%s: servers '%s' and '%s' are both the kind '%s'" % (scope, assigned[kind], s, kind))
            elif kinds is not None and kind not in kinds:
                problems.append("profile @%s: server '%s' is the kind '%s', and its definition lists %s" % (
                    scope, s, kind, ", ".join(sorted(kinds)) or "no kind"))
            else:
                assigned[kind] = s
    if kinds is not None:
        for kind in sorted(kinds - set(assigned)):
            problems.append("profile @%s: its definition needs a server of the kind '%s' (--server @%s:%s)" % (
                scope, kind, scope, "<server>"))
    if assigned:
        row["servers"] = assigned
    return row


def definition_or_none(name):
    """The definition of profile `name`, None when there is none yet; ProfileError when the file is there and wrong."""
    return profiles.definition(name) if os.path.exists(profiles.definition_path(name)) else None


def apply(ctx, scope, target):
    """The answers `target` of profile `scope` as (the project's row, new_definitions, problems): `new_definitions` is {scope: the
    definition to write}, empty when the profile has one. Nothing is written."""
    problems, new_defs = [], {}
    try:
        existing = definition_or_none(scope)
    except profiles.ProfileError as e:
        return {}, {}, [str(e)]
    if existing is not None:
        ctx.defs_read[scope] = copy.deepcopy(existing)
    row = profile_row(ctx, scope, target, set(existing["server_kinds"]) if existing is not None else None, problems)
    if existing is None:
        new_defs[scope] = {"description": "", "color": "", "skills": [], "plugins": [],
                           "server_kinds": sorted(row.get("servers", {})), "permissions": {}, "env": {}}
    if not problems:
        check_resolves(ctx, scope, row, new_defs, problems)
    return row, new_defs, problems


def check_resolves(ctx, scope, row, new_defs, problems):
    """The profile as it will be (its definition, the one on disk or the new one, and its row in the project's file) goes through
    profiles.resolve: one that does not resolve, or resolves to nothing, is a problem with the reason resolve gives."""
    given = ctx.proj.get("profiles") if isinstance(ctx.proj.get("profiles"), dict) else {"default": DEFAULT_LABEL, "offered": {}}
    prof = dict(ctx.proj, profiles={"default": given["default"], "offered": {**given["offered"], scope: row}})
    with profiles.pending_definitions(new_defs):
        _, why = profiles.unresolved(ctx.name, prof, scope)
    if why:
        problems.append("profile @%s: %s" % (scope, why))
