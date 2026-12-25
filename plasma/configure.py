"""See and change a project's configuration without asking an agent: `plasma list` (every project, one project) and
`plasma config [NAME] [@PROFILE] --on TYPE:NAME --off TYPE:NAME ...`.

Seeing: card() builds the short card (every project) and the full one (one project) as a dict, plasma/render.py draws it,
and `--json` prints the dict, so the two views say the same. `plasma list @` and `plasma list @NAME` are plasma/profiles.py's.

Changing: plan() applies the flags to in-memory copies of the two files that can hold the answer and returns what would
change; commit() writes it. A flag is `(op, type, name)`, op `on` or `off`, type one of TYPES. The rule that matters: a
change is written in the layer that owns the data. What a project keeps is its file's `skills_keep` with the tables of
config/plasma.json (skill_keep) on it, computed when the project is read (skills.layered) and never written back, so:

  a common skill (common_skills)       off -> skill_keep.common_opt_out[<project file>]       on -> taken out of it again
  a skill of the project's extras row  off -> removed from skill_keep.extras[<project file>]   on -> appended to it
  a skill of a project with no row     its own skills_keep
  a set                                `@NAME` in that row, or in the own skills_keep of a project with no row
  a skill that arrives through a set   (of the row, or of its own skills_keep) refused (exit 2) with the two commands that
                                       work: `--off set:NAME`, or that and `--on skill:X` for each other member
  a server and an option               the project file's own fields (`servers`, `ui`, `command_guard`, ...)
  with @PROFILE: `skill:` and `set:`   that profile's row, profiles.offered.<name>.skills of the project file

Nothing is written until every flag has been accepted (a Refusal leaves both files as they were); the write is one pass over
at most two files, undone from memory if the second fails (and, if putting the first back fails too, one message naming the file
and the copy of it saved in plasma's state folder); both files the plan was read from, written or not, are compared with what is on disk
just before it, so a change made while the owner decided is refused, not written over. After it the command runs `plasma sync NAME
--apply` (a profile row is read when a session starts, so it has none) and says which layer it touched and the commands that undo it,
in order (Plan.undo: each is tried against the state the one before leaves, with the checks a real run makes; where no order of commands restores the state it says
so and prints what each changed place held, to be put back by hand). A change that would leave `skills_keep: []`, or switch on a
server whose secret is missing, is a Refusal.

The screen (`plasma config [NAME] [@PROFILE]` with no flag, in a terminal): screen() builds the rows from a Plan that has applied
nothing, runs plasma/selector.py, and turns the rows that were toggled into the flags that would have toggled them; cmd_config
then hands those flags to change(), the code path of the flags, so the screen decides nothing and every refusal is the flags'."""
import copy
import itertools
import json
import os
import shlex
import sys
import time

from plasma import lib, mcp, plugins, profiles, render, selector, skills, suggest

TYPES = ("skill", "set", "server", "option")
ORDER = ("set", "skill", "server", "option")  # the order the flags are applied in: a set goes before the skills that were taken from it
OPTIONS = ("ui", "command_guard", "enableAllProjectMcpServers")
PLASMA_REL = "config/plasma.json"


class Refusal(Exception):
    """Something the owner asked that cannot be done as asked: exit 2, nothing written."""


class Failure(Exception):
    """Something that went wrong on plasma's side or in the files' state: exit 1."""


def _say(text="", err=False):
    print(text, file=sys.stderr if err else sys.stdout)


# ---- reading ---------------------------------------------------------------------------------------------------------------

def project_named(name, only_off=False):
    """(name, project dict) of the registry's project `name`; Refusal naming the closest one, or why the file cannot be read. With
    `only_off` (names are only taken out) a project whose extras row names a group that is gone is read as its file is written: that
    name in the row is what keeps plasma from reading it."""
    skipped = []
    known = lib.projects(skipped)
    if name in known:
        return name, known[name]
    why = lib.unreadable_projects(skipped).get(name)
    if why:
        row = (_skill_keep().get("extras") or {}).get(name + ".claude.json") or []
        as_written = lib.projects(raw=True)
        if only_off and name in as_written and any(i.startswith("@") and i[1:] not in _groups() for i in row):
            return name, lib.resolved(as_written[name])
        raise Refusal("project '%s' cannot be read (%s)" % (name, why))
    raise Refusal(suggest.message("project", name, known))


def project_here():
    """(name, project dict) of the folder's project, or Refusal."""
    found = profiles.project_here(os.getcwd())
    if not found:
        raise Refusal("%s is not inside a project of plasma's registry (a project file plasma cannot read is left out of it); "
                      "name one: plasma list" % os.getcwd())
    return found


def walk(doc, path):
    """(present, value) of `path` (a list of keys) in `doc`."""
    for key in path:
        if not isinstance(doc, dict) or key not in doc:
            return False, None
        doc = doc[key]
    return True, doc


def _skill_keep():
    return lib.settings().get("skill_keep") or {}


def _groups():
    """{group: [its skills]} for the group folders of skills/: what `@group` and `set:NAME` mean (plasma/skills.py groups)."""
    return skills.groups(os.path.join(lib.STACK, "skills"))


def installed_skills():
    """The global skills a project could keep: the skills of ~/.claude/skills (a folder with a SKILL.md, skills.skill_dirs)."""
    return set(skills.skill_dirs(os.path.join(lib.HOME, ".claude", "skills")))


def origins(name, prof, sk, written, brought=None):
    """{skill: sorted layers it comes from} for each skill the project file keeps, and each of `brought` (Plan.from_plugins); `written` is Plan.written's: `common`,
    `extras` (named in the row), `project` (named in the file's own list, for a project with no row), `set:NAME` (through a set of either),
    `plugin:NAME` (a plugin it lists brings it); `unsynced` when no layer explains it."""
    fn, extras, sets = name + ".claude.json", sk.get("extras") or {}, _groups()
    labels = {}
    for item in written:
        for n in skills.expand_groups([item], sets):
            labels.setdefault(n, set()).add("set:" + item[1:] if item.startswith("@") else "extras" if fn in extras else "project")
    if fn not in (sk.get("common_exclude") or []):
        opt = set((sk.get("common_opt_out") or {}).get(fn) or [])
        for n in sk.get("common_skills") or []:
            if n not in opt:
                labels.setdefault(n, set()).add("common")
    brought = brought or {}
    for n, (plugin, _) in brought.items():
        labels.setdefault(n, set()).add("plugin:" + plugin)
    return {n: sorted(labels.get(n) or ["unsynced"]) for n in [*(prof.get("skills_keep") or []), *brought] if n != "*"}


def card(name, prof, full=False):
    """The card of one project as a dict: the short one (name, path, frozen, servers, skills as a count, profiles, options) or,
    with `full`, the whole (skills as a list with `origins`, plugins, the sets it lists, what it opted out of)."""
    keep = prof.get("skills_keep")
    if keep is None and prof.get("plugins_keep"):
        keep = []  # trimming with no skill kept: the generator switches every global skill off, it does not keep them all
    every = keep is None or "*" in keep
    given = prof.get("profiles")
    out = {"project": name, "path": prof.get("project_path", ""), "frozen": bool(prof.get("frozen")),
           "servers": list(prof.get("servers", []))}
    if not full:
        out["skills"] = "*" if every else len(keep)
    else:
        sk, fn, p = _skill_keep(), name + ".claude.json", Plan(name, None)
        out["skills"] = ["*"] if every else list(keep)
        file = skills.expand_keep(skills.merged(p.proj, fn)[0])
        written = p.written(file)
        if not every:  # `prof` has the plugins' skills in its list already: the file tells the two apart
            out["origins"] = origins(name, file, sk, written, p.from_plugins())
        plugins = prof.get("plugins_keep")
        out["plugins"] = ["*"] if plugins is None else list(plugins)
        out["sets"] = [i[1:] for i in written if i.startswith("@")]
        out["opted_out"] = list((sk.get("common_opt_out") or {}).get(fn) or [])
    out["options"] = {k: prof.get(k) if isinstance(prof.get(k), bool) else None for k in OPTIONS}
    out["profiles"] = {"default": given["default"], "offered": list(given["offered"])} if isinstance(given, dict) else None
    return out


def cmd_list(a):
    """plasma list | plasma list NAME | plasma list @ | plasma list @NAME [--json] [--names] [--session ID]. `@` forms are
    profiles.cmd_list, untouched. Without an argument: a short card per project (or, --names, the names). With a project's
    name: its full card. Exit 0, or 2 for a project that does not exist, cannot be read, or a flag that does not go with it."""
    target = a.target
    if target is not None and target.startswith("@"):
        return profiles.cmd_list(a)
    if a.session:
        _say("plasma list: --session is for plasma list @", err=True)
        return 2
    skipped = []
    known = lib.projects(skipped)
    for fn, why in skipped:
        _say("plasma list: %s cannot be read (%s); left out" % (fn, why), err=True)
    if target is None:
        if a.names:
            for n in known:
                _say(n)
            return 0
        cards = [card(n, p) for n, p in known.items()]
        if a.json:
            _say(json.dumps(cards, indent=2, ensure_ascii=False))
        else:
            _say("\n\n".join("\n".join(render.card_lines(c, render.color_on())) for c in cards))
        return 0
    if a.names:
        _say("plasma list: --names is for plasma list (the projects' names) and plasma list @ (a project's profiles)", err=True)
        return 2
    if target not in known:
        why = lib.unreadable_projects(skipped).get(target)
        _say("plasma list: %s" % ("project '%s' cannot be read (%s)" % (target, why) if why else suggest.message("project", target, known)),
             err=True)
        return 2
    c = card(target, known[target], full=True)
    if a.json:
        _say(json.dumps(c, indent=2, ensure_ascii=False))
    else:
        _say("\n".join(render.card_lines(c, render.color_on()) + [
            "  edit       plasma config %s --off skill:X --on server:Y --off option:ui  (add @PROFILE for a profile's row; plasma config --help)" % target]))
    return 0


# ---- the flags -------------------------------------------------------------------------------------------------------------

def parse_flag(op, text):
    """`TYPE:NAME` as (op, type, name); Refusal saying the form when it is not one, or the closest type when it is a typo."""
    typ, sep, name = text.partition(":")
    if not sep or not typ or not name.strip():
        raise Refusal("--%s %r is not TYPE:NAME (the types are %s), for example --%s skill:grilling" % (op, text, ", ".join(TYPES), op))
    if typ not in TYPES:
        raise Refusal(suggest.message("type", typ, TYPES, " in --%s %s" % (op, text)))
    return op, typ, name


def command(project, profile, flags):
    """The command line of `flags`, a list of (op, type, name)."""
    return "plasma config %s%s %s" % (project, " @" + profile if profile else "", " ".join("--%s %s:%s" % f for f in flags))


def put_set(row, item):
    """`item` (`@NAME`) into `row` after the sets already there (at the front when there are none), so that taking a set out and
    putting it back, with the skills that were beside it, leaves the row as it was."""
    at = max([i for i, x in enumerate(row) if x.startswith("@")], default=-1) + 1
    row.insert(at, item)


# ---- the plan --------------------------------------------------------------------------------------------------------------

def _load(path):
    """(text, document) of a file plasma may edit; Failure when it is missing or not a JSON object."""
    try:
        text = lib.read_text(path)
    except lib.Unreadable as e:
        raise Failure("%s cannot be read (%s)" % (lib.short(path), e.reason))
    if text is None:
        raise Failure("%s does not exist" % lib.short(path))
    try:
        doc = json.loads(text)
    except ValueError as e:
        raise Failure("%s is not valid JSON (%s)" % (lib.short(path), e))
    if not isinstance(doc, dict):
        raise Failure("%s is not a JSON object" % lib.short(path))
    return text, doc


def whole_note(path, text):
    """The line that says a write of `path`, which holds the JSON `text`, writes the whole file because it is in another form than plasma's; ""
    when it is in that form. Failure for a key twice in one object: readers take the last one, so a write would delete the first."""
    def once(pairs):
        keys = [k for k, _ in pairs]
        twice = sorted({k for k in keys if keys.count(k) > 1})
        if twice:
            raise Failure("%s has %s twice in one object, and a write would delete the first; take one of them out, then run the command again" % (
                lib.short(path), ", ".join("`%s`" % k for k in twice)))
        return dict(pairs)
    if lib.dumps(json.loads(text, object_pairs_hook=once)) + "\n" == text:
        return ""
    return "%s is written whole in plasma's form (two spaces, one item per line)" % lib.short(path)


class Plan:
    """The flags applied to copies of config/plasma.json and the project file: `items` is one record per flag (op, type, name,
    layer, changed), `plasma` and `proj` the documents as they would be, `texts` what was read."""

    def __init__(self, name, profile, docs=None):
        """The files are read; with `docs` ({"plasma": ..., "project": ...}) they are those documents instead, which is how undo()
        tries a command against a state that is not on disk."""
        self.name, self.profile, self.fn = name, profile, name + ".claude.json"
        self.before = None
        self.paths = {"plasma": lib.SETTINGS, "project": os.path.join(lib.PROJECTS, self.fn)}
        self.texts, self.docs = {}, {}
        for key, path in self.paths.items():
            if docs is None:
                self.texts[key], self.docs[key] = _load(path)
            else:
                self.texts[key], self.docs[key] = None, copy.deepcopy(docs[key])
        self.start = copy.deepcopy(self.docs)
        self.plasma, self.proj = self.docs["plasma"], self.docs["project"]
        self.items = []

    # -- what the tables say
    def sk(self):
        return self.plasma.get("skill_keep") or {}

    def table(self, key, default):
        """A table of skill_keep for writing: made when it is not there."""
        return self.plasma.setdefault("skill_keep", {}).setdefault(key, default)

    def row(self):
        return (self.sk().get("extras") or {}).get(self.fn)

    def listed(self):
        """The list a person wrote for this project, where `@NAME` is a set: its extras row, else the file's own skills_keep."""
        row = self.row()
        return (self.proj.get("skills_keep") or []) if row is None else row

    def written(self, prof):
        """listed(), or the list of the shared file when it has one: skills.layered keeps it in `prof` where it could read that file."""
        return self.listed() if self.row() is not None else prof.get("_skills_written") or self.listed()

    def relist(self, names):
        """Write `names` where listed() read them; the layer's name."""
        if self.row() is not None:
            self.table("extras", {})[self.fn] = names
            return "skill_keep.extras[%s] in %s" % (self.fn, PLASMA_REL)
        self.proj["skills_keep"] = names
        return "skills_keep in %s" % self.project_rel()

    def excluded(self):
        return self.fn in (self.sk().get("common_exclude") or [])

    def opted_out(self):
        return set((self.sk().get("common_opt_out") or {}).get(self.fn) or [])

    def kept(self):
        """The skills the project keeps given these tables and this file, or None for a project that keeps every global skill. Mirrors
        the layers of skills.resolve_lists (extras row, common union, opt-out), then opens the sets of the own list, as
        skills.expand_keep does: an opt-out does not reach a skill of such a set. A skill not installed here stays: it may be installed
        on another machine that shares config/ (the doctor's `skill refs` row names it)."""
        sk, sets, common = self.sk(), _groups(), self.sk().get("common_skills") or []
        own, row, opt, excluded = self.proj.get("skills_keep"), self.row(), self.opted_out(), self.excluded()
        if row is not None:
            names = [n for item in row for n in (sets.get(item[1:], []) if item.startswith("@") else [item])]
            if not excluded:
                names += [n for n in common if n not in opt]
        elif "*" in (own or []) or (own is None and not self.proj.get("plugins_keep")):
            return None
        else:
            names = list(own or [])  # no skills_keep and plugins_keep: the project gets the common skills
        if not excluded:
            names = [n for n in names if n not in opt] + [n for n in common if n not in opt]
        return set(skills.expand_groups(names, sets))

    def from_plugins(self):
        """{skill: (the plugin that keeps it on, the files whose `plugins` list that plugin)} for the project's own list and its shared
        file's: what plugins.merge adds to a project that keeps nothing. No flag changes these, so kept() leaves them out. Of two plugins
        the first by name has the skill, as in the skills folder."""
        team = (lib.shared_fields(self.proj)[0] or {}) if "shared" in self.proj else {}
        lists = {self.project_rel(): self.proj.get("plugins") or [], self.proj.get("shared"): team.get("plugins") or []}
        out = {}
        for plugin in sorted({n for names in lists.values() for n in names}):
            listed = " and ".join(f for f, names in lists.items() if plugin in names)
            for skill in plugins.merge({**self.proj, "skills_keep": []}, [plugin])["skills_keep"]:
                out.setdefault(skill, (plugin, listed))
        return out

    def still_on(self, name):
        """Why skill `name` is on whatever the flags say, or None when no plugin keeps it."""
        plugin, listed = self.from_plugins().get(name, (None, None))
        return "on anyway: plugin '%s' keeps it; `plugins` in %s lists the plugin" % (plugin, listed) if plugin else None

    def record(self, op, typ, name, layer="", changed=True, note=""):
        self.items.append({"op": op, "type": typ, "name": name, "layer": layer, "changed": changed, **({"note": note} if note else {})})

    def project_rel(self):
        return "config/projects/%s" % self.fn

    # -- the names that must exist
    def need(self, kind, name, options, where=""):
        if name not in options:
            raise Refusal(suggest.message(kind, name, options, where))

    def need_skill(self, name):
        self.need("skill", name, installed_skills(), " in %s" % lib.short(os.path.join(lib.HOME, ".claude", "skills")))

    def need_set(self, name):
        self.need("set", name, _groups(), " among the group folders of skills/")

    def need_members_installed(self, set_name):
        missing = sorted(set(_groups()[set_name]) - installed_skills())
        if missing:
            raise Refusal("set '%s' names skills that are not installed on this machine (%s): the project would keep them and they would do "
                          "nothing here. Install them first, or take them out of the set" % (set_name, ", ".join(missing)))

    # -- project-level flags
    def set_off(self, name):
        if "@" + name in self.listed():
            self.record("off", "set", name, self.relist([i for i in self.listed() if i != "@" + name]))
        else:
            self.need_set(name)
            self.record("off", "set", name, changed=False, note="not in this project's list")

    def set_on(self, name):
        self.need_set(name)
        if self.kept() is None:  # a list made here would switch every other skill off
            self.record("on", "set", name, changed=False, note="already kept")
            return
        self.need_members_installed(name)
        names = list(self.listed())
        if "@" + name in names:
            self.record("on", "set", name, changed=False, note="already in this project's list")
        else:
            put_set(names, "@" + name)
            self.record("on", "set", name, self.relist(names))

    def via_set(self, name, prefix=None, row=None):
        """The Refusal for a skill that arrives through a set: why, and the two commands that work."""
        prefix = prefix or "plasma config %s" % self.name
        row = self.listed() if row is None else row
        sets = _groups()
        carriers = [i[1:] for i in row if i.startswith("@") and name in sets.get(i[1:], [])]
        if not carriers:
            raise Refusal("skill '%s' of project '%s' is still kept after the change and arrives through no layer this command can edit" % (name, self.name))
        others = [n for c in carriers for n in sets[c] if n != name]
        off = prefix + "".join(" --off set:%s" % c for c in carriers)
        text = ["skill '%s' of project '%s' arrives through the set%s %s, so it cannot be switched off alone. Two commands work:" % (
            name, self.name, "s" if len(carriers) > 1 else "", ", ".join("'%s'" % c for c in carriers)),
            "  %s" % off, "      (the whole set goes)"]
        if others:
            text += ["  %s" % (off + "".join(" --on skill:%s" % n for n in dict.fromkeys(others))), "      (the set goes, its other members stay)"]
        else:
            text.append("(the skill is the set's only member, so the first is the one that works)")
        why = self.still_on(name)
        if why:
            text.append("after either the skill is %s" % why)
        raise Refusal("\n".join(text))

    def skill_off(self, name):
        kept = self.kept()
        if kept is None:
            raise Refusal("project '%s' keeps every global skill (%s), so one cannot be switched off alone" % (
                self.name, 'its skills_keep is ["*"]' if self.proj.get("skills_keep") else "it has no skills_keep list"))
        if name not in kept:
            self.need_skill(name)
            self.record("off", "skill", name, changed=False, note=self.still_on(name) or "already off")
            return
        common = name in (self.sk().get("common_skills") or []) and not self.excluded()
        named = name in self.listed()
        if common:
            self.table("common_opt_out", {}).setdefault(self.fn, []).append(name)
            layer = "skill_keep.common_opt_out[%s] in %s" % (self.fn, PLASMA_REL)
        else:
            layer = self.relist([i for i in self.listed() if i != name])
        if name in (self.kept() or ()):  # a skill that is common, or listed by name, beside the set has to go off there too
            self.via_set(name, "plasma config %s --off skill:%s" % (self.name, name) if common or named else None)
        self.record("off", "skill", name, layer, note=self.still_on(name))

    def skill_on(self, name):
        self.need_skill(name)
        kept = self.kept()
        if kept is None or name in kept:
            self.record("on", "skill", name, changed=False, note="already kept")
            return
        layer = ""
        if name in self.opted_out():
            opt = self.table("common_opt_out", {})
            opt[self.fn] = [n for n in opt[self.fn] if n != name]
            if not opt[self.fn]:
                del opt[self.fn]
            layer = "skill_keep.common_opt_out[%s] in %s" % (self.fn, PLASMA_REL)
        if name not in (self.kept() or ()):
            layer = self.relist(self.listed() + [name])
        self.record("on", "skill", name, layer, note=self.still_on(name))

    def registry(self):
        doc = lib.read_json(os.path.join(lib.STACK, "config", "mcp-registry.json"), quiet=True)
        servers = doc.get("servers") if isinstance(doc, dict) else None
        return servers if isinstance(servers, dict) else {}

    def server_off(self, name):
        listed = self.proj.get("servers", [])
        if name in listed:
            self.proj["servers"] = [s for s in listed if s != name]
            self.record("off", "server", name, "servers in %s" % self.project_rel())
        else:
            self.need("server", name, self.registry(), " in config/mcp-registry.json")
            self.record("off", "server", name, changed=False, note="not in this project's servers")

    def need_secrets(self, name):
        """Refusal when the registry entry of `name` names a secret that credentials/secrets.json lacks: a sync would leave
        the server out. The check is the generator's own (mcp.resolved_server); only names are read, never printed."""
        secrets = mcp.load_secrets(quiet=True)
        errors = []
        mcp.resolved_server(name, self.registry()[name], secrets, errors)
        if errors:
            raise Refusal("server '%s' cannot be switched on: %s. A sync of project '%s' leaves the server out until the secret is there. Put that secret in "
                          "credentials/secrets.json (name it there, never in the registry), or give "
                          "the registry entry another one" % (name, "; ".join(errors), self.name))

    def server_on(self, name):
        self.need("server", name, self.registry(), " in config/mcp-registry.json")
        listed = self.proj.get("servers", [])
        if name in listed:
            self.record("on", "server", name, changed=False, note="already in this project's servers")
        else:
            self.need_secrets(name)
            self.proj["servers"] = list(listed) + [name]
            self.record("on", "server", name, "servers in %s" % self.project_rel())

    def option(self, op, name):
        if name == "framework":
            raise Refusal('option:framework is gone: apex is a plugin, switched on by "plugins": ["apex"] in the project file (`plasma plugin list` says what is installed)')
        self.need("option", name, OPTIONS)
        now = self.proj.get(name) is True
        if now == (op == "on"):
            self.record(op, "option", name, changed=False, note="already %s" % op)
        else:
            self.proj[name] = op == "on"
            layer = "%s in %s" % (name, self.project_rel())
            self.record(op, "option", name, layer)

    # -- a profile's row
    def profile_row(self):
        return self.proj["profiles"]["offered"][self.profile]

    def resolved(self):
        try:
            return set(profiles.resolve(self.name, self.proj, self.profile)["skills_keep"])
        except profiles.ProfileError as e:
            raise Refusal(str(e))

    def resolved_or_none(self):
        """resolved(), or None for a profile that does not resolve: a name can be taken out of its row whatever else is wrong with it."""
        try:
            return self.resolved()
        except Refusal:
            return None

    def profile_where(self):
        return "profiles.offered.%s.skills in %s" % (self.profile, self.project_rel())

    def profile_set_off(self, name):
        skills = self.profile_row().get("skills", [])
        if "@" + name in skills:
            self.profile_row()["skills"] = [i for i in skills if i != "@" + name]
            self.record("off", "set", name, self.profile_where())
        elif "@" + name in profiles.definition(self.profile)["skills"]:
            raise Refusal("the set '%s' of profile '%s' comes from its definition, config/profile-defs/%s.json, which every project shares" % (name, self.profile, self.profile))
        else:
            self.need_set(name)
            self.record("off", "set", name, changed=False, note="not in this profile's row")

    def profile_set_on(self, name):
        self.need_set(name)
        self.need_members_installed(name)
        row, skills = self.profile_row(), self.profile_row().get("skills", [])
        if "@" + name in skills or "@" + name in profiles.definition(self.profile)["skills"]:
            self.record("on", "set", name, changed=False, note="already in this profile")
        else:
            row["skills"] = list(skills)
            put_set(row["skills"], "@" + name)
            self.record("on", "set", name, self.profile_where())

    def profile_skill_off(self, name):
        row = self.profile_row()
        if name not in row.get("skills", []) and name not in self.resolved():
            self.need_skill(name)
            self.record("off", "skill", name, changed=False, note=self.still_on(name) or "already off in this profile")
            return
        named = name in row.get("skills", [])
        row["skills"] = [i for i in row.get("skills", []) if i != name]
        if name in (self.resolved_or_none() or ()):
            sets = _groups()
            if any(i.startswith("@") and name in sets.get(i[1:], []) for i in row.get("skills", [])):
                self.via_set(name, "plasma config %s @%s%s" % (self.name, self.profile, " --off skill:" + name if named else ""), row["skills"])
            d = profiles.definition(self.profile)["skills"]
            if name in d or any(i.startswith("@") and name in sets.get(i[1:], []) for i in d):
                raise Refusal("skill '%s' arrives through the definition of profile '%s', config/profile-defs/%s.json, which every project shares; "
                              "edit that file to change it for all of them" % (name, self.profile, self.profile))
            why = self.still_on(name)
            if why:
                raise Refusal("skill '%s' of profile '%s' is %s" % (name, self.profile, why))
            raise Refusal("skill '%s' arrives through the common layer every profile starts from; switch it off for the whole project: "
                          "plasma config %s --off skill:%s" % (name, self.name, name))
        self.record("off", "skill", name, self.profile_where(), note=self.still_on(name))

    def profile_skill_on(self, name):
        self.need_skill(name)
        if name in self.resolved():
            self.record("on", "skill", name, changed=False, note=self.still_on(name) or "already in this profile")
            return
        row = self.profile_row()
        row["skills"] = list(row.get("skills", [])) + [name]
        self.record("on", "skill", name, self.profile_where(), note=self.still_on(name))

    # -- all of it
    def apply(self, changes):
        """Every flag, offs before ons (so `--off set:S --on skill:A` keeps A whatever the order on the line), sets before skills.
        Refusal for a flag given both ways, a name that does not exist, a flag that cannot be done."""
        both = sorted({(t, n) for o, t, n in changes if o == "on"} & {(t, n) for o, t, n in changes if o == "off"})
        if both:
            raise Refusal("%s:%s is given both --on and --off" % both[0])
        if self.proj.get("frozen"):
            raise Refusal("project '%s' is frozen: plasma writes nothing for it, so a change here would do nothing" % self.name)
        if "shared" in self.proj and not self.profile and any(t in ("skill", "set") for _, t, _ in changes):
            fields, why = lib.shared_fields(self.proj)
            if why:  # no checkout on this machine: written here, the list could be in both files
                raise Refusal("%s, and it may list the skills of project '%s': change them where its checkout is" % (why, self.name))
            if "skills_keep" in fields:  # the team's list is the whole list: the tables and the project file do not change it
                plugged = ["; skill '%s' is %s" % (n, self.still_on(n)) for o, t, n in changes if (o, t) == ("off", "skill") and self.still_on(n)]
                raise Refusal("the skills of project '%s' are listed in its shared file %s (skills_keep), the same for the whole team: "
                              "change them there%s" % (self.name, self.proj["shared"], "".join(plugged)))
        if self.profile:
            bad = [t for _, t, _ in changes if t not in ("skill", "set")]
            if bad:
                raise Refusal("%s is not a thing a profile has: a profile row holds skills and sets; servers and options belong to the "
                              "project (plasma config %s ...)" % (bad[0], self.name))
        self.before = None if self.profile else self.kept()
        todo = {"off": {"set": self.profile_set_off if self.profile else self.set_off,
                        "skill": self.profile_skill_off if self.profile else self.skill_off,
                        "server": self.server_off, "option": lambda n: self.option("off", n)},
                "on": {"set": self.profile_set_on if self.profile else self.set_on,
                       "skill": self.profile_skill_on if self.profile else self.skill_on,
                       "server": self.server_on, "option": lambda n: self.option("on", n)}}
        for op in ("off", "on"):
            for typ in ORDER:
                for o, t, n in changes:
                    if o == op and t == typ:
                        todo[op][typ](n)
        self.verify(changes)

    def verify(self, changes):
        """What was asked holds in what the tables now give, and the project file is still a valid one."""
        if self.profile:
            if self.items_changed():
                resolved = self.resolved() if any(o == "on" for o, _, _ in changes) else self.resolved_or_none()
                for o, t, n in changes:
                    if resolved is not None and t == "skill" and (n in resolved) != (o == "on"):
                        raise Refusal("skill '%s' of profile '%s' is %s after the change although it was asked %s" % (
                            n, self.profile, "kept" if n in resolved else "not kept", o))
        else:
            kept = self.kept()
            if self.before and kept is not None and not kept:  # `skills_keep: []` is an accident, never a choice
                raise Refusal("project '%s' would be left with no skill at all (skills_keep: [] switches every global skill off). Keep "
                              "at least one, or take the skills_keep key out of %s to keep every global skill" % (self.name, self.project_rel()))
            for o, t, n in changes:
                if t == "skill" and kept is not None and (n in kept) != (o == "on"):
                    raise Refusal("skill '%s' of project '%s' is %s after the change although it was asked %s" % (
                        n, self.name, "kept" if n in kept else "not kept", o))
        why = lib.project_error(self.proj)
        if why:
            raise Refusal("the project file would no longer be valid: %s" % why)

    def forward(self):
        """The flags that did something, in the order they were applied."""
        return [(i["op"], i["type"], i["name"]) for i in self.items if i["changed"]]

    def undo(self):
        """(commands, by_hand): the commands that put everything back, in the order to run them, each tried against the state the one
        before leaves (the same plan() and verify() a real run makes, on the documents as they would be), and the sequence is printed
        only if it ends with the tables and the kept skills as they were. The first that holds of: every changed flag turned round in
        one command; that, but a set that brings back a skill that is to go off in a second command; the other order; one flag at a
        time in every order (up to four flags). When none holds the commands are [] and `by_hand` says, for each place the plan changed, what it held before
        (places()): a printed command is never one that would be refused."""
        turned = [("on" if o == "off" else "off", t, n) for o, t, n in self.forward()]
        sets = _groups()
        skills_off = {n for o, t, n in turned if o == "off" and t == "skill"}
        late = [f for f in turned if f[:2] == ("on", "set") and skills_off & set(sets.get(f[2], []))]
        first = [f for f in turned if f not in late]
        tries = [[turned], [first, late], [late, first]]
        if len(turned) <= 4:
            tries += [[[f] for f in order] for order in itertools.permutations(turned)]
        seen = []
        for groups in tries:
            groups = [g for g in groups if g]
            if groups and groups not in seen:
                seen.append(groups)
                if self.restores(groups):
                    return [command(self.name, self.profile, g) for g in groups], []
        return [], self.places()

    def restores(self, groups):
        """Whether running `groups` (lists of flags), one command after the other, from the state this plan leaves ends where the plan
        began: plasma.json as it was, the project file as it was but for `skills_keep`, and (without a profile) the same skills kept."""
        docs = {"plasma": self.plasma, "project": self.proj}
        for group in groups:
            step = Plan(self.name, self.profile, docs)
            try:
                step.apply(group)
            except (Refusal, profiles.ProfileError):
                return False
            docs = step.docs
        end = Plan(self.name, self.profile, docs)
        same = docs["plasma"] == self.start["plasma"] and (
            {k: v for k, v in docs["project"].items() if k != "skills_keep"} == {k: v for k, v in self.start["project"].items() if k != "skills_keep"})
        return same and (self.profile is not None or end.kept() == self.before)

    def places(self):
        """One record per place this plan changed that undo() can name: {"where", "file", "path", "was", "absent"}, `was` the value it
        held before (and `absent` when the key was not there). The rows of the tables for this project, the project file's own
        keys (a profile: its row)."""
        out = []

        def add(file, path, doc, where):
            was = walk(doc, path)
            now = walk(self.docs["plasma" if file == PLASMA_REL else "project"], path)
            if was != now:
                out.append({"where": "%s in %s" % (where, file), "file": file, "path": path, "was": was[1], "absent": not was[0]})
        for table in ("extras", "common_opt_out"):
            add(PLASMA_REL, ["skill_keep", table, self.fn], self.start["plasma"], "skill_keep.%s[%s]" % (table, self.fn))
        if self.profile:
            path = ["profiles", "offered", self.profile, "skills"]
            add(self.project_rel(), path, self.start["project"], ".".join(path))
        else:
            for key in sorted(set(self.start["project"]) | set(self.proj)):
                add(self.project_rel(), [key], self.start["project"], key)
        return out

    def items_changed(self):
        return any(i["changed"] for i in self.items)

    def changed_files(self):
        """The keys of the files whose document differs from what was read: `plasma` first, then `project`."""
        return [k for k in ("plasma", "project") if self.docs[k] != self.start[k]]


def plan(name, profile, changes):
    """The Plan of `changes` ((op, type, name) tuples) on project `name` (and its profile `profile`, or None). Refusal when
    something cannot be done as asked; nothing is written either way."""
    p = Plan(name, profile)
    p.apply(changes)
    return p


# ---- writing ---------------------------------------------------------------------------------------------------------------

def _run_tail(r):
    """The `!` lines of a sync that failed, which say why; its last three lines when it printed none."""
    lines = ((r.stdout or "") + (r.stderr or "")).strip().splitlines()
    return " | ".join(l.strip() for l in [l for l in lines if lib.BANG.match(l)] or lines[-3:]) or "no output"


def commit(p, undo):
    """Write what `p` changed and run `plasma sync` on the project. Returns {"written": [paths], "sync": {step: exit code},
    "left_out": [the sync's line for each server switched on here that it left out on this machine]}.
    Failure (exit 1) when a file is not what the plan read (nothing written), when the second file cannot be written (the first is put back), or when the sync fails after the write
    (the change stands; `undo` is the command that reverses it). change() has asked may_write() before it comes here."""
    keys = p.changed_files()
    result = {"written": [], "sync": {}, "left_out": []}
    try:
        with lib.lock():
            _write(p, keys, result)
    except TimeoutError as e:
        raise Failure(str(e))
    if not p.profile:  # a profile row is read when a session starts: nothing is generated from it
        r = lib.run(["bin/plasma", "sync", p.name, "--apply"], capture=True)
        result["sync"]["agent config"] = r.returncode
        if r.returncode:
            raise Failure("written, but plasma sync %s --apply exits %d (%s); undo with: %s" % (p.name, r.returncode, _run_tail(r), undo))
        turned_on = tuple("server %s left out" % n for o, t, n in p.forward() if (o, t) == ("on", "server"))
        result["left_out"] = [l.strip() for l in r.stdout.splitlines() if l.strip().startswith(turned_on)]
    return result


def _saved(p, keys):
    """{key: path} of a copy, in plasma's state folder, of what each file that is not the last to be written holds now: if putting a
    file back fails, that copy is what restores it. Failure (nothing written yet) when a copy cannot be made."""
    stamp, copies = "%s-%d" % (time.strftime("%Y%m%dT%H%M%S"), os.getpid()), {}
    if len(keys) < 2:  # one write is atomic: there is no first file to put back
        return copies
    try:
        os.makedirs(lib.STATE, exist_ok=True)
        for k in keys[:-1]:
            copies[k] = os.path.join(lib.STATE, "config-restore-%s-%s" % (stamp, os.path.basename(p.paths[k])))
            lib.write_text(copies[k], p.texts[k], mode=0o600)
    except OSError as e:
        _forget(copies.values())
        raise Failure("cannot save a copy of %s before writing it (%s); nothing was written" % (
            ", ".join(lib.short(p.paths[k]) for k in keys[:-1]), e))
    return copies


def _forget(paths):
    for path in paths:
        try:
            os.remove(path)
        except OSError:
            pass


def _write(p, keys, result):
    """The writes of commit(), under the sync lock."""
    for k in p.paths:  # every document the plan was read from, not only the ones written: a table it decided from may have changed
        try:
            now = lib.read_text(p.paths[k])
        except lib.Unreadable as e:
            raise Failure("%s cannot be read now (%s); nothing was written" % (lib.short(p.paths[k]), e.reason))
        if now != p.texts[k]:
            raise Failure("the configuration changed while the plan was made (%s is not what the plan read); nothing was written. "
                          "Run the command again" % lib.short(p.paths[k]))
    copies = _saved(p, keys)
    done = []
    try:
        for k in keys:
            lib.write_text(p.paths[k], lib.dumps(p.docs[k]) + "\n", mode="keep")
            done.append(k)
    except Exception as e:
        stuck = []
        for k in done:
            try:
                lib.write_text(p.paths[k], p.texts[k], mode="keep")
            except Exception as why:  # noqa: BLE001 (the disk that refused the write may refuse this too)
                stuck.append((k, why))
        what = "could not write %s (%s)" % (lib.short(p.paths[keys[len(done)]]), e)
        if stuck:  # the copies are the way back: keep them and say so
            _forget(c for k, c in copies.items() if k not in dict(stuck))
            raise Failure("%s, and putting back %s failed too, so %s changed and should not be. Its original content is saved: %s" % (
                what, ", ".join("%s (%s)" % (lib.short(p.paths[k]), why) for k, why in stuck),
                "this file is" if len(stuck) == 1 else "these files are",
                "; ".join("put it back with: cp %s %s" % (shlex.quote(copies[k]), shlex.quote(p.paths[k])) for k, _ in stuck)))
        _forget(copies.values())
        raise Failure("%s; %s" % (what, "the earlier file was put back" if done else "nothing was changed"))
    _forget(copies.values())
    result["written"] = [lib.short(p.paths[k]) for k in keys]


def _ask(prompt):
    """True on a `y` or `yes` typed in the terminal; anything else, an empty line and the input ending included, is no."""
    sys.stderr.write(prompt)
    sys.stderr.flush()
    try:
        answer = sys.stdin.readline()
    except (OSError, ValueError):
        return False
    return answer.strip().lower() in ("y", "yes")


def has_terminal():
    return sys.stdin.isatty() and sys.stdout.isatty()


def change(name, profile, changes, yes=False, as_json=False):
    """The core of `plasma config`: apply `changes` (a list of (op, type, name)) to project `name` (profile `profile` or None) and
    print what happened. In a terminal it asks [y/N] unless `yes`; without one it is a dry-run unless `yes`. Returns the exit
    code: 0 done, dry-run or nothing to change; 2 a Refusal (nothing written); 1 a Failure."""
    try:
        p = plan(name, profile, changes)
        changed = [i for i in p.items if i["changed"]]
        undo, by_hand = p.undo() if changed else ([], [])
        doc = {"project": name, "profile": profile, "changes": p.items, "command": command(name, profile, p.forward()) if changed else None,
               "undo": undo or None, "undo_by_hand": by_hand or None, "applied": False, "written": [], "sync": {}}
        out = (lambda text="": _say(text, err=as_json))
        if not changed:
            out("plasma config %s: nothing to change (%s)" % (name, "; ".join("%s:%s %s" % (i["type"], i["name"], i["note"]) for i in p.items)))
        else:
            out("plasma config %s%s: %d change(s)" % (name, " @" + profile if profile else "", len(changed)))
            for i in p.items:
                said = "; ".join(filter(None, (i["layer"], i.get("note")))) if i["changed"] else "no change (%s)" % i["note"]
                out("  %-3s %-28s %s" % (i["op"], "%s:%s" % (i["type"], i["name"]), said))
            for note in filter(None, [whole_note(p.paths[k], p.texts[k]) for k in p.changed_files()]):
                out("  %s" % note)
            out("command: %s" % doc["command"])
            for k, cmd in enumerate(undo):
                out("%s    %s" % ("undo:" if k == 0 else "then:", cmd))
            if by_hand:
                out("no command undoes this (every sequence plasma tried is refused); put it back by hand:")
                for b in by_hand:
                    out("  %s: %s" % (b["where"], "was not there" if b["absent"] else "was " + json.dumps(b["was"], ensure_ascii=False)))
            go = yes
            if yes or has_terminal():  # asked before the question, so a `y` is never answered with a refusal
                ok, why = lib.may_write()
                if not ok:
                    raise Failure(why)
            if not go and has_terminal():
                go = _ask("write these changes? [y/N] ")
            elif not go:
                out("dry-run: nothing written; add --apply (or --yes) to write")
            if go:
                res = commit(p, " && ".join(undo) if undo else "no command does; by hand: " + "; ".join(
                    "%s %s" % (b["where"], "was not there" if b["absent"] else "was " + json.dumps(b["was"], ensure_ascii=False)) for b in by_hand))
                doc.update(applied=True, written=res["written"], sync=res["sync"])
                out("written: %s" % ", ".join(res["written"]))
                if res["sync"]:
                    out("synced: %s" % ", ".join(res["sync"]))
                for line in res["left_out"]:
                    out("  %s" % line)
            elif has_terminal():
                out("nothing written")
        if as_json:
            _say(json.dumps(doc, indent=2, ensure_ascii=False))
        return 0
    except (Refusal, profiles.ProfileError) as e:  # a profile that cannot be resolved is the owner's data, not a bug
        _say("plasma config: %s" % e, err=True)
        return 2
    except Failure as e:
        _say("plasma config: %s" % e, err=True)
        return 1

# ---- the screen ------------------------------------------------------------------------------------------------------------

NEW_PROFILE_ROW = "profile:+new"  # not a profile name: a name is kebab-case
CANCELLED = "plasma config: cancelled, nothing was written"
NO_CHOICE = "plasma config: nothing was changed, nothing was written"


def _skill_rows(p, on, groups, label):
    """The skill rows: one group per set of `groups` (the sets that bring skills here), then every other installed skill, then one group per
    plugin that keeps skills on here. A row is `skill:NAME`, on when `on` (None: every skill is) or a plugin holds it; a skill in two
    groups is in the first only. A plugin's row is `plugin:SKILL`, read-only (screen() drops a toggle); a name that the person's own
    skills/ holds too is theirs and stays a `skill:` row."""
    sets, have, seen, out = _groups(), installed_skills(), set(), []
    by_plugin = {}
    if on is not None:  # where every skill is on, a plugin switches none on
        brought = p.from_plugins()
        on = on | set(brought)
        for n in sorted(have & set(brought) - set(skills.leaves(os.path.join(lib.STACK, "skills"))[0])):
            by_plugin.setdefault(brought[n], []).append(n)
            seen.add(n)
    for g in groups:
        members = [n for n in sets.get(g, []) if n in have and n not in seen]
        seen.update(members)
        if members:
            out.append(("skills from set %s" % g, [("skill:" + n, label(n), on is None or n in on) for n in members]))
    rest = sorted(have - seen)
    out.append(("skills" if not out else "other skills", [("skill:" + n, label(n), on is None or n in on) for n in rest]))
    for (plugin, listed), names in sorted(by_plugin.items()):
        out.append(("skills from plugin %s (`plugins` in %s lists it: change it there)" % (plugin, listed),
                    [("plugin:" + n, label(n), True) for n in names]))
    return out


def sections(name, profile):
    """The screen's rows as selector sections for project `name` (or its profile `profile`). Refusal/Failure/ProfileError when the
    state cannot be read; nothing is applied, and nothing here decides what a toggle may do (change() does)."""
    p = Plan(name, profile)
    sets = sorted(_groups())
    if profile:
        carried = [i[1:] for i in p.profile_row().get("skills", []) + profiles.definition(profile)["skills"] if i.startswith("@")]
        out = _skill_rows(p, p.resolved(), carried, lambda n: n)
        out.append(("sets", [("set:" + s, s, s in carried) for s in sets]))
        return out
    team, note = lib.shared_fields(p.proj) if "shared" in p.proj else ({}, None)
    row, on = p.listed(), p.kept()
    if team and "skills_keep" in team:  # the team's list is the whole list, and apply() refuses a change of it
        row, note = team["skills_keep"], "%s lists them: change them there" % p.proj["shared"]
        on = None if "*" in row else set(skills.expand_keep(team)["skills_keep"])
    carried = [i[1:] for i in row if i.startswith("@")]
    file = skills.expand_keep(skills.layered(p.proj, p.fn))
    origin = origins(name, file, p.sk(), p.written(file))
    out = _skill_rows(p, on, carried, lambda n: "%s  (%s)" % (n, ",".join(origin[n])) if n in origin else n)
    if note:
        out[0] = ("%s (%s)" % (out[0][0], note), out[0][1])
    out.append(("sets", [("set:" + s, s, s in carried) for s in sets]))
    listed = p.proj.get("servers", [])
    out.append(("servers", [("server:" + s, s, s in listed) for s in sorted(set(p.registry()) | set(listed))]))
    out.append(("options", [("option:" + o, o, p.proj.get(o) is True) for o in OPTIONS]))
    given = p.proj.get("profiles")
    offered = given["offered"] if isinstance(given, dict) else {}
    # The rows of the offered profiles are read-only (a toggle of them is dropped, the command is the way in). The first row is the one that
    # does something: toggled, it asks a name and the questions of `plasma new @NAME` once the screen is closed. It goes first so the offered
    # profiles stay the last rows.
    out.append(("profiles (open one with its command, or add one)", [(NEW_PROFILE_ROW, "new profile  (toggle it, then Enter: asks its name and its questions)", False)]
                + [("profile:" + n, "@%s  plasma config %s @%s" % (n, name, n), False) for n in offered]))
    return out


def screen(name, profile, keys=None):
    """Open the key selector on project `name` (or its profile) and return the flags that turn the toggled rows round, as a list of
    (op, type, name); [] when nothing was toggled; None when the owner cancelled. `keys` is for tests (recorded key names)."""
    got = selector.run(sections(name, profile), keys=keys)
    if got is None:
        return None
    flags = []
    for row, now in got.items():
        typ, _, item = row.partition(":")
        if row == NEW_PROFILE_ROW:
            flags.append(("on", "profile", "+new"))
        elif typ in TYPES:
            flags.append(("on" if now else "off", typ, item))
    return flags


def new_profile(name, prof):
    """The screen's "new profile" row: asks the profile's name, then runs `plasma new @NAME` for the project (its questions, its plan, its
    confirmation) from the project's folder. The exit code of that."""
    import argparse
    from plasma import new as new_cmd  # plasma/new.py imports this module
    folder = prof.get("project_path", "")
    if not os.path.isdir(folder):
        _say("plasma config: the folder of project %s (%s) does not exist, so plasma new @NAME cannot run there" % (name, folder), err=True)
        return 2
    try:
        text = input("name of the new profile of %s: " % name).strip()
    except EOFError:
        _say(CANCELLED, err=True)
        return 0
    except KeyboardInterrupt:
        _say("plasma config: interrupted (Ctrl-C), nothing was written", err=True)
        return 130
    args = argparse.Namespace(path="@" + text, yes=False, apply=False, sets=None, skills=None, server=None)
    here = os.getcwd()
    try:
        os.chdir(folder)
        return new_cmd.create_profile(args)
    finally:
        os.chdir(here)


def value_names():
    """Every TYPE:NAME that --on and --off take, one per entry: the installed skills, the sets, the registry's servers and the options.
    What `plasma completion` asks at a tab; it reads files and writes none."""
    doc = lib.read_json(os.path.join(lib.STACK, "config", "mcp-registry.json"), quiet=True)
    servers = doc.get("servers") if isinstance(doc, dict) else None
    names = {"skill": installed_skills(), "set": set(_groups()),
             "server": set(servers) if isinstance(servers, dict) else set(), "option": set(OPTIONS)}
    return ["%s:%s" % (t, n) for t in ORDER for n in sorted(names[t])]


def cmd_config(a):
    """plasma config [NAME] [@PROFILE] [--on TYPE:NAME]... [--off TYPE:NAME]... [--apply | --yes] [--json]. With no flag, in a terminal,
    the key-selector screen builds the flags (exit 0 when it is cancelled or nothing was toggled); without a terminal, or on Windows, exit 2.
    `--names` prints the values of --on and --off and does nothing else."""
    if a.names:
        for line in value_names():
            _say(line)
        return 0
    try:
        names = [t for t in a.targets if not t.startswith("@")]
        ats = [t for t in a.targets if t.startswith("@")]
        if len(names) > 1 or len(ats) > 1:
            raise Refusal("at most one project and one @PROFILE: %s" % " ".join(a.targets))
        changes = [parse_flag("on", t) for t in a.on or []] + [parse_flag("off", t) for t in a.off or []]
        name, prof = project_named(names[0], changes and all(o == "off" for o, _, _ in changes)) if names else project_here()
        profile = None
        if ats:
            try:
                label = profiles.parse_at(ats[0])
            except ValueError as e:
                raise Refusal(str(e))
            given = prof.get("profiles")
            if not isinstance(given, dict):
                raise Refusal("project '%s' has no profiles" % name)
            known = [given["default"]] + list(given["offered"])
            if label not in known:
                raise Refusal(suggest.message("profile", "@" + label, ["@" + n for n in known], " in project '%s'" % name))
            profile = None if label == given["default"] else label  # the default is the project file as it is
        if not changes:
            if not has_terminal():
                raise Refusal("nothing to change: give --on TYPE:NAME or --off TYPE:NAME (the types are %s); `plasma list %s` shows what there is" % (
                    ", ".join(TYPES), name))
            changes = screen(name, profile)
            if not changes:
                _say(NO_CHOICE if changes == [] else CANCELLED)
                return 0
            if ("on", "profile", "+new") in changes:  # the screen's own row: not a flag of change()
                changes = [c for c in changes if c[1] != "profile"]
                if changes:
                    code = change(name, profile, changes, yes=a.apply or a.yes, as_json=a.json)
                    if code:
                        return code
                return new_profile(name, prof)
    except (Refusal, profiles.ProfileError, selector.NotMade) as e:
        _say("plasma config: %s" % e, err=True)
        return 2
    except Failure as e:
        _say("plasma config: %s" % e, err=True)
        return 1
    return change(name, profile, changes, yes=a.apply or a.yes, as_json=a.json)
