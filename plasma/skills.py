"""Skills and plugins: which of them each project sees, for Claude Code and for Codex.

The global skills live in plasma's skills/ and reach ~/.claude/skills through relink_skills.py's
links; a project trims them, and the plugins, per project in <project>/.claude/settings.local.json
(write_settings_local). A project's own .claude/skills are Claude Code's alone until they are
linked into .agents/skills, the root Codex reads (mirror_for_codex)."""
import collections
import copy
import functools
import os
import re
import shlex
import sys

from plasma import gitblock, lib, mcp, owned, sysutil


def skill_dirs(path):
    """The skills under `path`: the folders (or links to one) that hold a SKILL.md, dot folders left out. A folder with none
    is no skill: Claude Code's own ~/.claude/skills/synced/ is a bucket of them."""
    return [d for d in os.listdir(path)
            if os.path.isfile(os.path.join(path, d, "SKILL.md")) and not d.startswith('.')] \
           if os.path.isdir(path) else []


def _walk(base, rel=(), seen=()):
    """[(group folders, name, path)] of every skill leaf under `base`: a folder (or a link to one) that holds a SKILL.md is a leaf and
    is not entered; one without is a group and is. `_` and `.` folders are left out. The flat layout is the same walk with no group."""
    out = []
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return out
    for d in names:
        path = os.path.join(base, d)
        if d.startswith(("_", ".")) or not os.path.isdir(path):
            continue
        if os.path.isfile(os.path.join(path, "SKILL.md")):
            out.append((rel, d, path))
            continue
        real = os.path.realpath(path)
        if real not in seen and len(rel) < 4:
            out += _walk(path, rel + (d,), seen + (real,))
    return out


def leaves(base):
    """({leaf name: its path}, [(name, first path, second path)] for each leaf name a second folder also holds): the skills under `base`,
    groups flattened. A group is only a folder; it is never a skill's name. The first path in sorted order keeps the name."""
    found, clashes = {}, []
    for _, name, path in _walk(base):
        if name in found:
            clashes.append((name, found[name], path))
        else:
            found[name] = path
    return found, clashes


def groups(base):
    """{group: [its leaf names]} for each folder of `base` that is a group, nested ones by their path (`marketing`, `marketing/seo`): a
    group holds every leaf below it. What `@group` in a project's skills means."""
    out = {}
    for rel, name, _ in _walk(base):
        for i in range(1, len(rel) + 1):
            out.setdefault("/".join(rel[:i]), []).append(name)
    return {g: sorted(set(n)) for g, n in out.items()}


def expand_groups(names, table):
    """`names` with each `@group` replaced by the leaves `table` (groups()) lists for it, in place and once; an unknown group stays as written, so
    the doctor's reference check names it."""
    out = []
    for n in names or []:
        out += table[n[1:]] if isinstance(n, str) and n.startswith("@") and n[1:] in table else [n]
    return list(dict.fromkeys(out))


def unknown_names(prof, here):
    """(line, elsewhere, none) for the names of `prof`'s skills_keep that nothing answers to: not `here` (the skills this project can meet), not a skill
    of skills/ that has no link yet, not one of a plugin the project lists. `line` names each `@group`, each name close to a real one (a typo) and, when
    no name of the project's own list resolves (`none`; layered() keeps that list in `_skills_written`, since a common skill or a plugin's always resolves),
    every one; `elsewhere` are the others, which may be skills of another machine that shares the config."""
    from plasma import plugins, suggest  # here, not at the top: plasma/plugins.py imports this module's neighbours
    base = os.path.join(lib.STACK, "skills")
    keep = [n for n in prof.get("skills_keep") or [] if n != "*"]
    known = set(here) | set(leaves(base)[0])
    for p in prof.get("plugins") or []:
        known.update((plugins.load(p)[0] or {}).get("skills") or [])
    lost = [n for n in keep if n not in known]
    own = [n for n in expand_groups(prof.get("_skills_written"), groups(base)) if n in keep] or keep
    none = bool(own) and set(own) <= set(lost) and "*" not in prof["skills_keep"]
    options = known | {"@" + g for g in groups(base)}
    near = {n: suggest.closest(n, [o for o in options if o.startswith("@") == n.startswith("@")]) for n in lost}
    said = [n for n in lost if none or near[n] or n.startswith("@")]
    line = "skills_keep names no skill or group of this machine: %s%s" % (
        ", ".join("'%s'%s" % (n, " (did you mean '%s'?)" % near[n] if near[n] else "") for n in said),
        "; the project's own list has no other name, so the skill switches stay as they were" if none else "") if said else ""
    return line, [n for n in lost if n not in said], none


@functools.lru_cache(maxsize=None)
def global_skills():
    """~/.claude/skills, read once per run rather than once per project (20 x ~140 stats)."""
    return frozenset(skill_dirs(os.path.join(lib.HOME, ".claude", "skills")))


@functools.lru_cache(maxsize=None)
def plugin_universe():
    """Every plugin ~/.claude/settings.json knows. Nothing in this run changes enabledPlugins."""
    return list(_user_plugins().keys())


def _user_plugins():
    """~/.claude/settings.json's enabledPlugins, {plugin: on}; {} when it has none."""
    return lib.read_json(os.path.join(lib.HOME, ".claude", "settings.json")).get("enabledPlugins") or {}


def _repo_root(path):
    """The directory holding path's .git, resolved, or None outside any repository."""
    g = lib.git_dir(path)[0]
    return os.path.realpath(os.path.dirname(g)) if g else None


def neighbour_skills(ppath):
    """The project skills of every other project nested with ppath in ONE git repository: an
    ancestor's, which Claude Code's startup walk loads (cwd up to the git root), and a
    descendant's, which a session meets once it reads a file under it. skillOverrides matches by
    name, project skills included, so these must be switched off too, or the outer project's skills reach
    the nested project and its skills reach the outer one. A project in no repository (~/dev) or in another
    repository is no neighbour, whatever its path says."""
    here = os.path.realpath(ppath)
    root = _repo_root(here)
    if root is None:
        return frozenset()
    found = set()
    for prof in lib.projects().values():
        if not prof.get("project_path"):
            continue
        other = os.path.realpath(prof["project_path"])
        if sysutil.same(other, here) or not (sysutil.is_inside(other, here) or sysutil.is_inside(here, other)):
            continue
        if _repo_root(other) == root:
            found.update(skill_dirs(os.path.join(prof["project_path"], ".claude", "skills")))
    return frozenset(found)


def _groups_ok(have):
    """Whether an event's value is a list of hook groups, each an object whose `hooks` is a list of
    objects: the only shape the merge and the guard's pruning trust enough to edit."""
    return isinstance(have, list) and all(
        isinstance(g, dict) and isinstance(g.get("hooks", []), list)
        and all(isinstance(h, dict) for h in g.get("hooks", [])) for g in have)


GUARD_SCRIPT = "guard_tool_use.py"
GUARD_TIMEOUT = 10  # the guard entry's own timeout in settings.local.json, and the doctor's probes'
# plasma's guards, each one PreToolUse entry it owns: (script in hooks/, the group's matcher or None,
# whether the project turns it on, its name in the summary line's "<name> on", its name in "<name>
# not merged" and "<name> entries removed N"). The command guard's second name, "guard", predates
# the table and the line is an API (cli.WOULD). The command guard is .apex/durable/command-guard-design.md;
# the worktree guard is research/21-para-forge/04-guarda-de-worktrees.md, and its matcher is every
# tool that writes.
GUARDS = (
    (GUARD_SCRIPT, None, lambda prof: bool(prof.get("command_guard")), "command guard", "guard"),
    ("worktree_guard.py", "Write|Edit|MultiEdit|NotebookEdit|Bash", lib.worktree_guard_on, "worktree guard",
     "worktree guard"),
)


def guard_command(name, script=GUARD_SCRIPT, root=None):
    """The one command a plasma guard runs as, for the project `name`: the command guard reads
    config/guard/<name>.json itself, the worktree guard config/projects/<name>.claude.json. `root` None is this checkout."""
    return lib.hook_command("python3", os.path.join(root or lib.ROOT, "hooks", script), "--project", name, isolate=True)


# What a guard's entry is when it can stop a call. The one definition: _own_guard writes it and the
# doctor's rows (cli.guard_problem, cli.worktree_guard_problem) compare against it.
def canonical_hook(command, timeout=GUARD_TIMEOUT):
    return dict({"type": "command"}, **lib.hook_fields(command), timeout=timeout)


def shell_words(line):
    """The words of a shell line, split as its system quotes them and without their quotes; [] when a quote is left open."""
    try:
        words = shlex.split(line, posix=not sysutil.WINDOWS)
    except ValueError:
        return []
    return [w[1:-1] if len(w) > 1 and w[0] == w[-1] and w[0] in "\"'" else w for w in words]


def _runs_plasma_guard(command, script=GUARD_SCRIPT):
    """Whether `command` runs plasma's own hooks/<script>, whatever its arguments. Another
    project's copy (a frozen project keeps one under .claude/hooks) and a relative path are not plasma's."""
    want = os.path.realpath(os.path.join(lib.ROOT, "hooks", script))
    if not isinstance(command, str):
        return False
    # an exec form's identity (lib.hook_line), or a shell line's words, and the line split on spaces
    words = lib.hook_parts(command) or shell_words(command) + command.split()
    def same(t):
        try:
            return sysutil.same(t, want)
        except ValueError:  # a path sysutil refuses (an alternate data stream, `x:y:$DATA`) is no guard of plasma's
            return False
    if any(os.path.isabs(t) and same(t) for t in words):
        return True
    # An unquoted shell line whose checkout path holds a space: the script's whole path, in either slash, between the line's ends
    # or spaces (plasma's, and not canonical: _own_hook replaces it).
    line = command.replace("\\", "/")
    flags = re.IGNORECASE if sysutil.WINDOWS or sys.platform == "darwin" else 0
    return any(re.search(r"(^|\s)%s(\s|$)" % re.escape(w.replace("\\", "/")), line, flags)
               for w in {want, os.path.join(lib.ROOT, "hooks", script)})


def _holds(sl, ours):
    """Whether the file's hooks hold an entry whose command `ours` accepts."""
    hooks = sl.get("hooks")
    return isinstance(hooks, dict) and any(
        _groups_ok(have) and any(ours(lib.hook_line(h)) for g in have for h in g.get("hooks", []))
        for have in hooks.values())


def _wrote_guard(command, name, script):
    """Whether plasma wrote `command` as the project `name`'s guard: this checkout, or one the machine ran from before. That one's entry
    has guard_command's exact form with a full path into a checkout that is there or is gone; its program is not compared, since it is
    the Python that wrote it. Any other entry is the project's, above all its own copy of the guard."""
    if _runs_plasma_guard(command, script):
        return True
    split = lib.hook_parts if sysutil.WINDOWS else shell_words
    words = isinstance(command, str) and split(command) or []
    if len(words) < 3 or not os.path.isabs(words[2]) or not sysutil.WINDOWS and command != shlex.join(words):
        return False
    root = os.path.dirname(os.path.dirname(words[2]))
    return words[1:] == split(guard_command(name, script, root))[1:] and (
        os.path.isfile(os.path.join(root, "bin", "plasma")) or not os.path.exists(root))


def _has_plasma_guard(sl, name):
    return _holds(sl, lambda cmd: any(_wrote_guard(cmd, name, row[0]) for row in GUARDS))


def _own_guard(sl, prof, row):
    """plasma owns every hook entry that runs one of its guards (.apex/durable/command-guard-design.md), another
    checkout's included (_wrote_guard), one GUARDS row per call. With the row's project line on, the file ends with exactly one: the
    canonical PreToolUse group, the row's matcher (none for the command guard), timeout 10; any
    other that runs the guard goes, whichever event, matcher or argument. Without it every one
    goes, except a command the project's own `hooks` block declares (one project's, until it
    moved to the line). Entries that do not run the guard are never touched. Runs after the
    `hooks` merge, so what the merge appended is judged too. Returns the summary text."""
    script, matcher, is_on, label, short = row
    return _own_hook(sl, prof, lambda cmd: _wrote_guard(cmd, prof.get("project"), script), "PreToolUse",
                     canonical_hook(guard_command(prof.get("project"), script)), matcher, is_on(prof), label, short)


def _own_hook(sl, prof, ours, want_event, entry, matcher, on, label, short):
    """_own_guard's ownership, for any one entry plasma owns in the file: every hook whose command
    `ours` accepts is plasma's. On, the file ends with exactly one, `entry` in a `want_event` group
    with `matcher`, the first one whose command is entry's kept whatever its timeout or type; off,
    only a command the project's own `hooks` declares stays. Returns the summary text."""
    hooks = sl.get("hooks")
    if hooks is not None and not isinstance(hooks, dict):
        return ", %s not merged (the file's hooks is not an object)" % short if on else ""
    hooks = hooks if hooks is not None else {}
    canon = lib.hook_line(entry)
    declared = {lib.hook_line(h) for groups in (prof.get("hooks") or {}).values()
                for g in groups for h in g.get("hooks", [])}
    removed, seen = 0, False
    for event in list(hooks):
        have = hooks[event]
        if not _groups_ok(have):
            continue
        out = []
        for g in have:
            kept = []
            for h in g.get("hooks", []):
                cmd = lib.hook_line(h)
                if ours(cmd):
                    # On, only the first canonical entry of the wanted event, in a group with the
                    # row's matcher, stays; off, what the project declares.
                    if on:
                        stays = cmd == canon and event == want_event and g.get("matcher") == matcher and not seen
                        seen = seen or stays
                    else:
                        stays = cmd in declared
                    if not stays:
                        removed += 1
                        continue
                kept.append(h)
            if len(kept) == len(g.get("hooks", [])):
                out.append(g)
            elif kept:
                out.append(dict(g, hooks=kept))
        if out != have:
            if out:
                hooks[event] = out
            else:
                del hooks[event]
    summary = ""
    if on and not seen:
        have = hooks.get(want_event, [])
        if not _groups_ok(have):
            summary = ", %s not merged (%s is not a list of hook groups)" % (short, want_event)
        else:
            group = {"matcher": matcher} if matcher else {}
            group["hooks"] = [dict(entry)]
            hooks[want_event] = have + [group]
    if on and not summary:
        summary = ", %s on" % label
    if removed:
        summary += ", %s entries removed %d" % (short, removed)
    if hooks:
        sl["hooks"] = hooks
    elif removed:
        sl.pop("hooks", None)    # emptied by this run: the file is what it was before the guard
    return summary


def _claims(prof, written=()):
    """What plasma puts in settings.local.json because the project declares it, as owned claims: each
    permissions allow/deny/ask rule and additionalDirectories entry (located by the string itself), each
    hook entry of the project's `hooks` (located by event and command). Owner: the project's name.
    `written` is what the run wrote besides, as (kind, at, value, owner or None for the project): the keys
    (skillOverrides, enabledPlugins, env, permissions.<k>, the mcpjson ones) and plasma's per-project hook
    rows, claimed only when this run wrote them. Identities are unique, so a rule listed twice is one
    claim, and a project's own claim of a hook row comes before the row's."""
    owner, now = prof.get("project") or "", {}

    def add(kind, at, value, who=None):
        now.setdefault((kind, tuple(at)), owned.claim(kind, at, value, who or owner))

    perms = prof.get("permissions")
    for k in ("allow", "deny", "ask", "additionalDirectories"):
        for v in perms.get(k) if isinstance(perms, dict) and isinstance(perms.get(k), list) else ():
            if isinstance(v, str):
                add("item", ["permissions", k, v], v)
    hooks = prof.get("hooks")
    for event, groups in (hooks.items() if isinstance(hooks, dict) else ()):
        for g in groups if isinstance(groups, list) else ():
            for h in g.get("hooks", []) if isinstance(g, dict) and isinstance(g.get("hooks", []), list) else ():
                if lib.hook_line(h) is not None:
                    add("hook", ["hooks", event, lib.hook_line(h)], h)
    for kind, at, value, who in written:
        add(kind, at, value, who)
    return list(now.values())


def _prune_item(sl, c):
    """Take the element claim `c` names out of its list, when it is still exactly what plasma wrote.
    Returns 1 for an element removed, else 0. A list or object this run empties goes with it."""
    _, key, value = c["at"]
    perms = sl.get("permissions")
    have = perms.get(key) if isinstance(perms, dict) else None
    if not isinstance(have, list) or value not in have or not owned.removable(c, value):
        return 0
    perms[key] = [v for v in have if v != value]
    if not perms[key]:
        del perms[key]
    if not perms:
        del sl["permissions"]
    return 1


def _prune_hook(sl, c, slp_short):
    """Take the hook entry claim `c` names out of the file's hooks, when unchanged; an edited one stays
    and is named on one '  ! ' line. Returns 1 for an entry removed, else 0. A group, an event and the
    `hooks` key this run empties go with it."""
    _, event, command = c["at"]
    hooks = sl.get("hooks")
    have = hooks.get(event) if isinstance(hooks, dict) else None
    if not _groups_ok(have):
        return 0
    for g in have:
        for h in g.get("hooks", []):
            if lib.hook_line(h) != command:
                continue
            if not owned.removable(c, h):
                print("  ! %s: hook %s (%s) was edited by hand, left in place" % (slp_short, command, event))
                return 0
            g["hooks"].remove(h)
            if not g["hooks"]:
                have.remove(g)
            if not have:
                del hooks[event]
            if not hooks:
                del sl["hooks"]
            return 1
    return 0


def _prune_row(sl, c, slp_short):
    """Take the row claim `c` names out of its object (extraKnownMarketplaces, or enabledPlugins), when unchanged; an edited one
    stays and is named on one '  ! ' line. Returns 1 for one removed, else 0. An object this empties goes with it."""
    table, key = c["at"]
    have = sl.get(table)
    if not isinstance(have, dict) or key not in have:
        return 0
    if not owned.removable(c, have[key]):
        print("  ! %s: %s.%s was edited by hand, left in place" % (slp_short, table, key))
        return 0
    del have[key]
    if not have:
        del sl[table]
    return 1


def _prune_base_ref(sl, c, slp_short):
    """Take the claim of worktree.baseRef out of the file's `worktree`, when unchanged; an edited one stays and is
    named on one '  ! ' line. Returns 1 for one removed, else 0. An object this empties goes with it."""
    have = sl.get("worktree")
    if not isinstance(have, dict) or "baseRef" not in have:
        return 0
    if not owned.removable(c, have["baseRef"]):
        print("  ! %s: worktree.baseRef was edited by hand, left in place" % slp_short)
        return 0
    del have["baseRef"]
    if not have:
        del sl["worktree"]
    return 1


def _prune_key(sl, c, slp_short):
    """Take the top-level key claim `c` names out of the file, when unchanged; an edited one stays and is named on one '  ! '
    line. Returns 1 for one removed, else 0."""
    key, = c["at"]
    if key not in sl:
        return 0
    if not owned.removable(c, sl[key]):
        print("  ! %s: %s was edited by hand, left in place" % (slp_short, key))
        return 0
    del sl[key]
    return 1


# settings_document's document: the file's path, the document, the file as it was read (lib.dumps), the claims to
# record (plasma/owned.py), the summary line, and how many env values came from the secrets.
Settings = collections.namedtuple("Settings", "path doc before claims summary from_secrets")


def settings_document(prof, secrets=None, errors=None, plans=()):
    """What <project>/.claude/settings.local.json should hold, built in memory and written nowhere (write_settings_local
    writes it; the frozen drift row of `plasma doctor` compares it): everything the project says goes there, merged
    into the file. For a claude project carrying `plugins_keep` and/or `skills_keep`, that is:
      * enabledPlugins -- the full map (kept=True, rest=False) while `plugins_keep` is non-empty, and
        for a project with `plugins_keep` [] that lists a Claude Code plugin, which is untrimmed: the user scope's map as it is, the
        plugin on. Without `plugins_keep` the map is the person's: plasma takes it out only when its record claims it whole, and writes
        only the row of each listed plugin (Claude Code merges the map by key across its settings files).
      * skillOverrides -- every user-global standalone skill, and every project skill of an
        ancestor or nested project in the same git repository (neighbour_skills), set to
        "off", EXCEPT the project's own .claude/skills/ names AND any in `skills_keep` (an
        allowlist of global skills to keep available in this project; empty -> hide them all).
      * permissions -- union-merged from the project's `permissions` key, if present.
      * env -- session environment variables from the project's `env` key, if present.
        Claude Code passes these to the session AND to every subprocess it spawns, so this
        is the supported way to give plugin hooks (which get no env of their own) per-project
        configuration -- see the comment at the env block below.
      * claudeMdExcludes -- the project's `claude_md_excludes` (paths or globs of CLAUDE.md files it must not load),
        written whole; taken out again once the project stops declaring it, if still what plasma wrote.
      * hooks -- the project's `hooks` ({event: [group, ...]}) appended to the file's, never
        removing anything: a command already in that event is not added again, and a hook written
        by hand beside it stays. How a project's own plasma hooks reach that project only.
      * command guard -- `command_guard: true` adds plasma's guard as one PreToolUse entry, and
        plasma owns every entry that runs hooks/guard_tool_use.py: others go, and all go when the
        line is absent, except what the project's own `hooks` declares (_own_guard).
      * worktree guard -- `worktree_guard` (lib.worktree_guard_on) does the same for
        hooks/worktree_guard.py, its group behind the matcher of every writing tool (GUARDS).
      * plans -- the Plans of plasma/plugins.py (each plugin the project lists that Claude Code loads: `.plugin`, `.name`, `.source`
        and `.worktrees`): the plugin is switched on in enabledPlugins and its marketplace declared under extraKnownMarketplaces, each
        an owned claim of its own, so delisting the plugin takes out its marketplace key and, without `plugins_keep`, its row (an edited
        one stays and is named). A plan with `worktrees` sets worktree.baseRef to "head", also
        an owned claim: without it a worktree starts from origin's default branch, not from the checkout's HEAD, and the
        plugin's wave refuses to run.
    Returns a Settings; the `NOT written` line when the file is a link elsewhere and secrets would go into it; or None if
    the project carries none of those keys and the
    file holds none of the three written only while declared (skillOverrides, enabledPlugins, env),
    which go when the project stops declaring them (enabledPlugins only when the record claims it whole, as above). A bots
    file can declare neither skillOverrides nor env, so there both are the folder's own and stay, but for what the record claims
    from a project file the folder had before.

    TRIMMING vs PASS-THROUGH (fixed): `skillOverrides` is written only when the
    project asks to be trimmed (`plugins_keep` and/or `skills_keep`). `permissions` and `env`
    are independent pass-throughs and now work on their own. Before this, an UNTRIMMED project
    (one project) that declared permissions/env had them silently dropped -- and the obvious
    workaround (adding an empty `skills_keep` to make the guard pass) would have turned
    trimming ON and hidden all ~136 global skills from that project."""
    keep = prof.get("plugins_keep")
    skills_keep = set(prof.get("skills_keep") or [])
    trim = bool(keep) or "skills_keep" in prof
    # skills_keep ["*"] -- keep EVERY global skill while still trimming plugins. plasma needs
    # exactly this: it pins plugins_keep (to hold the memory plugin off) but authors every
    # global skill, so it must see the whole surface. Without the wildcard, plugins_keep alone
    # switched trimming on and an absent skills_keep hid all 68 globals in the repo that owns
    # them. Listing them one by one would go stale the moment a new skill is authored here.
    all_skills = "*" in skills_keep
    ppath = prof["project_path"]
    slp = os.path.join(ppath, ".claude", "settings.local.json")
    prof_env = prof.get("env")
    refs = {k: v for k, v in prof_env.items() if isinstance(v, str) and mcp.VARRE.search(v)} if prof_env else {}
    got = mcp.resolve_secrets(refs, secrets or {}, [], "") if refs else {}
    from_secrets = len(got)
    if from_secrets:
        # lib.write_text replaces a link's target, so a planted settings.local.json link, or a
        # .claude that is one, would send the resolved secrets wherever it points (write_codex_project_mcp).
        where = os.path.realpath(slp)
        if where != os.path.join(os.path.realpath(ppath), ".claude", "settings.local.json"):
            return "   ! overrides -> %s NOT written: it resolves to %s" % (lib.short(slp), lib.short(where))
    declared = (trim or plans or prof.get("permissions") or prof.get("env") or prof.get("hooks") or prof.get("command_guard")
                or prof.get("worktree_guard") or prof.get("mcpjson_approved") is not None or prof.get("mcpjson_disabled") is not None
                or prof.get("enableAllProjectMcpServers") is not None or prof.get("claude_md_excludes") is not None)
    # A project that declares none of it still owns the keys written only while declared: read
    # the file, and leave early only when it holds none of them. Returning first, as it once did,
    # kept a stale skillOverrides hiding skills in a project that had stopped trimming.
    sl = lib.read_owned(slp)
    # What the last run recorded for this file (plasma/owned.py): a project that dropped everything it
    # declared still has leftovers to prune, so a record keeps the run going.
    prev, warn = owned.previous(slp)
    if warn:
        print(warn)
    if not declared and not prev and not any(k in sl for k in ("skillOverrides", "enabledPlugins", "env")) \
            and not _has_plasma_guard(sl, prof.get("project")):
        return None
    on_machine = global_skills() | neighbour_skills(ppath)
    proj_skills = set(skill_dirs(os.path.join(ppath, ".claude", "skills")))
    overrides = ({} if all_skills
                 else {s: "off" for s in sorted(on_machine - proj_skills - skills_keep)})
    # with no global skill here nothing goes off, whatever the list says
    lost, elsewhere, none_known = unknown_names(prof, on_machine | proj_skills) if on_machine else ("", [], False)
    if lost and errors is not None:
        errors.append(lost)

    sl_before = lib.dumps(sl)
    written = []  # what this run writes into the file besides the project's lists and hooks: _claims
    pl_summary = "plugins unchanged"
    removed = []
    untrimmed_fw = bool(plans) and not keep  # untrimmed, as it is without a plugin, plus the plugins it lists
    whole = any(c["at"] == ["enabledPlugins"] for c in prev)  # the last run wrote the map whole, so all of it is plasma's
    if keep is None and plans:
        if whole:
            sl.pop("enabledPlugins", None)
        have = sl.get("enabledPlugins")
        if have is None or isinstance(have, dict):
            sl["enabledPlugins"] = have = have or {}  # the key may be there and null
            for pl in plans:
                have[pl.plugin] = True
                written.append(("key", ["enabledPlugins", pl.plugin], True, None))
            pl_summary = "plugin %s on, the others as they were" % ", ".join(pl.plugin for pl in plans)
        elif errors is not None:
            errors.append("%s: enabledPlugins is not an object, left alone" % lib.short(slp))
    elif keep or untrimmed_fw:
        if untrimmed_fw:  # listing a plugin never turns another off
            enabled = {p: v is True for p, v in _user_plugins().items()}
        else:
            enabled = {p: (p in keep) for p in plugin_universe()}
        for p in keep:               # keep entries not in the current universe -> still enable
            enabled.setdefault(p, True)
        for pl in plans:
            enabled[pl.plugin] = True
        sl["enabledPlugins"] = enabled
        written.append(("key", ["enabledPlugins"], enabled, None))
        for pl in plans:
            written.append(("key", ["enabledPlugins", pl.plugin], True, None))
        pl_summary = "plugins %d/%d on%s" % (sum(1 for v in enabled.values() if v), len(enabled),
                                             " (the user scope's, untrimmed, and %s)" % ", ".join(pl.plugin for pl in plans) if untrimmed_fw else "")
    elif (whole or keep is not None) and sl.pop("enabledPlugins", None) is not None:
        # Written whole only while `plugins_keep` asks for it, like env: left behind, the map from
        # the last trimmed run keeps every plugin it switched off, off.
        removed.append("enabledPlugins")
        pl_summary = "plugins untrimmed"
    market_summary = ""
    for pl in plans:
        # The marketplace's declaration, in the form `claude plugin marketplace add --scope local` writes.
        have = sl.get("extraKnownMarketplaces")
        if have is None or isinstance(have, dict):
            decl = {"source": copy.deepcopy(pl.source)}
            sl["extraKnownMarketplaces"] = dict(have or {}, **{pl.name: decl})
            written.append(("key", ["extraKnownMarketplaces", pl.name], decl, None))
            market_summary += ", marketplace %s" % pl.name
        elif errors is not None:
            errors.append("%s: extraKnownMarketplaces is not an object, left alone" % lib.short(slp))
    if any(pl.worktrees for pl in plans):
        have = sl.get("worktree")
        if have is None or isinstance(have, dict):
            sl["worktree"] = dict(have or {}, baseRef="head")
            written.append(("key", ["worktree", "baseRef"], "head", None))
            market_summary += ", worktree.baseRef head"
        elif errors is not None:
            errors.append("%s: worktree is not an object, left alone" % lib.short(slp))
    if none_known:
        pass  # a list of wrong names would switch every skill off: what the file has stays, with its claim (carried forward below)
    elif trim and not all_skills:
        sl["skillOverrides"] = overrides
        written.append(("key", ["skillOverrides"], overrides, None))
    elif not lib.is_bots(prof) and sl.pop("skillOverrides", None) is not None and not trim:  # a bots file: as for env below
        # Under the wildcard, dropped silently as it always was: writing an empty map is harmless,
        # but a STALE one left from before would keep every skill off. Absent == all available.
        # Untrimmed, the same stale map hid the skills of a project that stopped trimming.
        removed.append("skillOverrides")

    # claudeMdExcludes: the list of CLAUDE.md files the project must not load (a nested project and the folder above it),
    # written whole from `claude_md_excludes`. Claimed like the keys above, and taken out by the prune loop below once the
    # project stops declaring it, while it is still what plasma wrote: left behind it would keep hiding a file.
    excludes = prof.get("claude_md_excludes")
    excludes_summary = ""
    if excludes is not None:
        sl["claudeMdExcludes"] = list(excludes)
        written.append(("key", ["claudeMdExcludes"], sl["claudeMdExcludes"], None))
        excludes_summary = ", CLAUDE.md excludes %d" % len(excludes)

    # permissions pass-through (ADR-010): persist a per-project
    # permission allowlist via the project so it survives SessionStart, instead of hand-editing
    # settings.local.json (which AGENT-SYSTEM.md forbids). Union-merge allow/deny/ask so
    # CLI-approved permissions and repeated runs never duplicate or clobber; any other
    # permission key (e.g. defaultMode) overwrites. Projects without "permissions" are untouched.
    perm_summary = ""
    perms = prof.get("permissions")
    unmerged = set()  # the permissions keys left alone because the file's shape is wrong: claimed as nothing
    if perms:
        cur = sl.get("permissions") or {}
        if not isinstance(cur, dict):
            # Hand-edited into a shape Claude Code rejects too: not ours to fix, named, and the rest goes on.
            unmerged = set(perms)
            perm_summary = ", permissions not merged (the file's is not an object)"
            if errors is not None:
                errors.append("%s: permissions is not an object, left alone" % lib.short(slp))
        else:
            for k in ("allow", "deny", "ask"):
                if perms.get(k):
                    if not isinstance(cur.get(k) or [], list):
                        unmerged.add(k)
                        if errors is not None:
                            errors.append("%s: permissions.%s is not a list, left alone" % (lib.short(slp), k))
                        continue
                    cur[k] = union(cur.get(k), perms[k])
            for k, v in perms.items():
                if k == "additionalDirectories" and isinstance(v, list) and isinstance(cur.get(k) or [], list):
                    # Union, like allow/deny/ask: a directory added by hand, or by another plasma step that
                    # claimed it, stays; claimed element by element (_claims), so only plasma's own go when stale.
                    cur[k] = union(cur.get(k), v)
                elif k not in ("allow", "deny", "ask"):
                    cur[k] = v
                    if k != "additionalDirectories":  # a list, claimed element by element (_claims)
                        written.append(("key", ["permissions", k], v, None))
            sl["permissions"] = cur
            allow = cur.get("allow")
            perm_summary = ", perms allow %d" % (len(allow) if isinstance(allow, list) else 0)

    # env pass-through (project memory/plugin routing). Claude Code applies settings `env` to every
    # session AND to the subprocesses it spawns -- which is how plugin hooks inherit it, and how
    # claude-mem-lite's hooks find CLAUDE_MEM_DIR. Plugin hooks are invoked with no environment of
    # their own, so without this they fall back to one shared default store (the failure that
    # sent claude-mem's capture into another project's store for months). Whole-key overwrite is
    # intentional: stale memory variables must disappear when dropped from the project -- which is
    # how the retired CLAUDE_MEM_DATA_DIR / CLAUDE_MEM_WORKER_PORT left every project when claude-mem was retired.
    env_summary = ""
    if prof_env:
        # Sorted, not insertion-ordered: CLAUDE_MEM_DIR is derived and appended by
        # derive_lite_env(), so insertion order would depend on whether a project happened to
        # declare it and where. Sorting makes the output a function of the content alone.
        #
        # A ${NAME} in a value is a secret, resolved above from the same secrets the
        # MCP servers' env is (mcp.resolve_secrets), never copied as text: the project's sessions
        # get the real value in their environment. A NAME the secrets lack is an error and the
        # key is not written, so a session never sees the literal "${NAME}" as a password. The
        # line only counts them; a value is never printed.
        for k in refs:
            if k not in got and errors is not None:
                errors += ["env %s -> secret %s is EMPTY/missing" % (k, var) for var in mcp.fill(refs[k], secrets or {})[1]]
        sl["env"] = {k: got.get(k, prof_env[k]) for k in sorted(prof_env) if k not in refs or k in got}
        env_summary = ", env %d%s" % (len(prof_env), " (%d from secrets)" % from_secrets if from_secrets else "")
        written.append(("key", ["env"], sl["env"], None))  # only its digest is kept (owned.claim): it holds secrets
    elif not lib.is_bots(prof) and sl.pop("env", None) is not None:  # a bots file may not set it: the folder's is its own
        # The key is generator-owned in both directions: a project with no env gets none. Only
        # overwriting when the project had one left a project capturing into a retired
        # claude-mem store for days after it stopped declaring it (found in use).
        env_summary = ", env removed"

    # hooks pass-through (T4): one project's guard, audit and skill-tracking
    # hooks were written by hand into this git-ignored file, so a fresh machine never got them, and
    # at user scope they would have run in every project. Appending only, like permissions: removing
    # an entry is a hand edit of project and file. The file's own hooks (that project's two cache
    # refreshers) are never ours to touch, so the key is merged into, not replaced.
    hooks_summary = ""
    prof_hooks = prof.get("hooks")
    if prof_hooks:
        cur = sl.get("hooks")
        if cur is not None and not isinstance(cur, dict):
            hooks_summary = ", hooks not merged (the file's is not an object)"
        else:
            cur = sl["hooks"] = cur if cur is not None else {}
            merged, skipped = 0, []
            for event, groups in prof_hooks.items():
                have = cur.get(event, [])
                # Not ours to fix: a hand-corrupted event (not a list, a group that is not an object
                # or whose `hooks` is not a list of objects: _groups_ok) stays as the file has it, and the
                # line names it. Dedupe by command cannot be trusted over such an entry (round 8).
                if not _groups_ok(have):
                    skipped.append(event)
                    continue
                present = {lib.hook_line(h) for g in have for h in g.get("hooks", [])}
                for g in groups:
                    new = [h for h in g.get("hooks", []) if lib.hook_line(h) not in present]
                    if new:
                        have.append(dict(g, hooks=new))
                        present.update(lib.hook_line(h) for h in new)
                cur[event] = have
                merged += sum(len(g.get("hooks", [])) for g in groups)
            hooks_summary = ", hooks %d" % merged + "".join(
                ", %s not merged (the file's is not a list of hook groups)" % e for e in skipped)

    # The command guard (T2 of .apex/durable/command-guard-design.md) and the worktree guard: plasma owns
    # every entry that runs one of its guards, which the append-only merge above could never remove.
    for row in GUARDS:
        hooks_summary += _own_guard(sl, prof, row)
    unguarded = [label for script, _, is_on, label, _ in GUARDS if is_on(prof) and not _holds(sl, lambda cmd: _runs_plasma_guard(cmd, script))]
    if unguarded and errors is not None:
        errors.append("%s: hooks has the wrong shape, left alone, so there is no %s" % (lib.short(slp), " and no ".join(unguarded)))

    # What the project declared last time and no longer does goes, if it is still what plasma wrote: plasma
    # cannot tell its leftovers from the user's in-session approvals in the same lists, so only an element
    # it claimed (plasma/owned.py) is ever removed, and only unchanged. A hook entry edited since stays and
    # is named. With no record nothing is stale. Runs after both merges, so a rule still declared stays.
    claim_prof = dict(prof, permissions={k: v for k, v in perms.items() if k not in unmerged}) if unmerged else prof
    now = _claims(claim_prof, written)
    slp_short = lib.short(slp)
    pruned = 0
    for c in owned.stale(prev, now):  # a `key` claim is not pruned: those keys already go by declaration, above
        if c["kind"] == "item" and len(c["at"]) == 3 and c["at"][0] == "permissions":
            pruned += _prune_item(sl, c)
        elif c["kind"] == "hook" and len(c["at"]) == 3 and c["at"][0] == "hooks":
            pruned += _prune_hook(sl, c, slp_short)
        elif c["kind"] == "key" and len(c["at"]) == 2 and (c["at"][0] == "extraKnownMarketplaces" or (c["at"][0] == "enabledPlugins" and keep is None)):
            pruned += _prune_row(sl, c, slp_short)
        elif c["kind"] == "key" and c["at"] == ["worktree", "baseRef"]:
            pruned += _prune_base_ref(sl, c, slp_short)
        elif c["kind"] == "key" and (c["at"] == ["claudeMdExcludes"] or lib.is_bots(prof) and c["at"] in (["env"], ["skillOverrides"])):
            pruned += _prune_key(sl, c, slp_short)  # below a bots folder: of the project file the folder had before
    pruned_summary = (", pruned %d" % pruned if pruned else "") + market_summary

    # .mcp.json approval, owned by the project when it declares `mcpjson_approved` (the list) or
    # `enableAllProjectMcpServers` (that key alone, with or without a list). Claude Code
    # reads enableAllProjectMcpServers and enabledMcpjsonServers from settings.local.json, and
    # the generator once wrote them only into ~/.claude.json -- so whatever a session
    # had once approved in-session stayed approved. One project's file said
    # enableAllProjectMcpServers true and approved a server (one that writes to a real
    # account, meant for a single project only) and a retired claude-mem entry, while its
    # project said false. With the key declared, the list is written whole (never merged) and
    # the project's enableAllProjectMcpServers lands here too. Registry servers need no entry:
    # they are local scope in ~/.claude.json, not .mcp.json servers. .mcp.json itself is never
    # read -- it can hold tokens, and the list is the project's decision, not the file's.
    #
    # Approval alone does not keep a server out. Measured on 2.1.280 in print mode,
    # which is how an unattended agent runs: a .mcp.json server with enableAllProjectMcpServers
    # false and an empty approved list still started (init status "pending"), exactly as with no
    # keys at all; only disabledMcpjsonServers kept it out (init listed no server). So a project
    # can also name servers in `mcpjson_disabled`, written whole into disabledMcpjsonServers.
    mcp_summary = ""
    approved = prof.get("mcpjson_approved")
    if prof.get("enableAllProjectMcpServers") is not None:
        sl["enableAllProjectMcpServers"] = prof["enableAllProjectMcpServers"]
        written.append(("key", ["enableAllProjectMcpServers"], sl["enableAllProjectMcpServers"], None))
    if approved is not None:
        sl["enabledMcpjsonServers"] = list(approved)
        written.append(("key", ["enabledMcpjsonServers"], sl["enabledMcpjsonServers"], None))
        mcp_summary = ", .mcp.json approved %d%s" % (
            len(approved), "" if sl.get("enableAllProjectMcpServers") is not True else " (ALL: on)")
    elif sl.get("enableAllProjectMcpServers") is True:
        mcp_summary = ", .mcp.json (ALL: on)"
    disabled = prof.get("mcpjson_disabled")
    if disabled is not None:
        sl["disabledMcpjsonServers"] = list(disabled)
        written.append(("key", ["disabledMcpjsonServers"], sl["disabledMcpjsonServers"], None))
        mcp_summary += ", .mcp.json disabled %d" % len(disabled)

    now = _claims(claim_prof, written)  # again, now that the .mcp.json keys are written too
    # A key plasma wrote and the project stopped declaring may stay in the file (the .mcp.json keys and the
    # permissions keys are never taken out), so its claim is carried forward while the file still holds exactly
    # what plasma wrote; an edited or removed one is the user's and drops out. The claim of the whole enabledPlugins map ends here:
    # the map it was for is gone, and one that happens to equal it holds the rows of the listed plugins alone.
    now += [c for c in owned.stale(prev, now) if c["kind"] == "key" and c["at"] != ["enabledPlugins"] and owned.unchanged(slp, c, sl)]
    skill_summary = ("%s, skills %s, kept-global %s%s"
                     % (pl_summary, "left as they were" if none_known else "off %d" % len(overrides), "ALL (*)" if all_skills else len(skills_keep),
                        ", not on this machine: %s" % " ".join(elsewhere) if elsewhere else "")
                     if trim else "%s, skills untrimmed" % pl_summary if untrimmed_fw else "untrimmed (pass-through only)")
    removed_summary = ", %s removed" % " and ".join(removed) if removed else ""
    summary = "overrides -> %s (%s%s%s%s%s%s%s)" % (
        slp_short, skill_summary, removed_summary, perm_summary, env_summary, hooks_summary, mcp_summary + excludes_summary,
        pruned_summary)
    return Settings(slp, sl, sl_before, now, summary, from_secrets)


LOCAL_SETTINGS = ".claude/settings.local.json"  # as git and .worktreeinclude spell it


def worktree_include_state(ppath):
    """Where <ppath>/.worktreeinclude stands: None when `ppath` is not the top of a main checkout, "has" with the line LOCAL_SETTINGS in it,
    "link" or "tracked" for one without it that is not plasma's to write, "lacks" for any other. Raises lib.Unreadable."""
    if not os.path.isdir(os.path.join(ppath, ".git")):  # a linked worktree's is a file
        return None
    path = os.path.join(ppath, ".worktreeinclude")
    text = lib.read_text(path)
    if text is not None and LOCAL_SETTINGS in (l.strip() for l in text.splitlines()):
        return "has"
    return "link" if os.path.islink(path) else "tracked" if lib.git_tracks(ppath, ".worktreeinclude") else "lacks"


def worktree_include(ctx, prof, windows=None):
    """On Windows (`windows` None is this host) the project's main checkout names its settings file in .worktreeinclude, whose files Orca and
    Claude Code copy into each new worktree before an agent starts there, and the clone's exclude file hides that copy, whoever wrote the
    line. Returns the line to print, None when there is nothing to say."""
    ppath = prof["project_path"]
    state = worktree_include_state(ppath) if (sysutil.WINDOWS if windows is None else windows) else None
    if state not in ("lacks", "has"):
        return None
    path, owner = os.path.join(ppath, ".worktreeinclude"), prof.get("project") or ""
    text = lib.read_text(path)
    # The clone's exclude file counts in every worktree; a .gitignore that hides the settings file only from the commit that has it.
    hide = [(LOCAL_SETTINGS + "*", "settings-local")] + ([(".worktreeinclude", "worktree-include")] if text is None else [])
    for entry, part in hide:
        added = lib._exclude_entry(ctx.apply, ppath, entry)
        if added is None:
            return "   ! %s: %s cannot be added to the clone's .git/info/exclude" % (
                ".worktreeinclude NOT written" if state == "lacks" else "a new worktree may show its settings file as untracked", entry)
        owned.claim_ignore_line(ctx.apply, ppath, entry, added, True, part, owner)
    if state == "has":
        return None
    if ctx.apply:
        lib.write_text(path, gitblock.append(text or "", [LOCAL_SETTINGS]), mode=None if text is None else "keep")
        owned.record(path, [owned.claim("item", ["line", LOCAL_SETTINGS], LOCAL_SETTINGS, owner)], True, part="worktree-include")
    return "   %s.worktreeinclude (+%s)" % ("" if ctx.apply else "would write ", LOCAL_SETTINGS)


def write_settings_local(ctx, prof, secrets=None, errors=None, plans=()):
    """Owns <project>/.claude/settings.local.json: writes settings_document's document there and records its claims
    (plasma/owned.py). Returns a one-line summary string, or what settings_document returns instead of a document; the `NOT written`
    line too when a link takes the file out of the project, since lib.write_text replaces a link's target."""
    built = settings_document(prof, secrets, errors, plans)
    if not isinstance(built, Settings):
        return built
    slp, sl, sl_before, now, summary, from_secrets = built
    where = sysutil.leads_out(slp, prof["project_path"])
    if where:
        return "   ! overrides -> %s NOT written: it resolves to %s" % (lib.short(slp), lib.short(where))
    keep_bak = False
    if ctx.apply:
        # Generated, with resolved secrets in it, and its once-ever .bak would be untracked in the project too (#485, #461: apex verify
        # refuses a dirty tree): ONE line in the clone's own .git/info/exclude covers both, for every project (a tracked .gitignore is
        # never edited for them). Where git cannot be made to ignore them (an unreadable .gitignore, an unwritable exclude), the file is
        # still written and no .bak is.
        entry = LOCAL_SETTINGS + "*"
        try:
            keep_bak, gi = lib.ensure_ignored(True, prof["project_path"], entry, True)
            owned.claim_ignore_line(True, prof["project_path"], entry, gi, True, "settings-local", prof.get("project") or "")
        except lib.Unreadable:
            keep_bak = False
    # The file carries resolved secrets from here on, so it is 0600 (mcp.loose_secrets, the rule
    # ~/.claude.json follows): set when written, and corrected when the content is current but the
    # mode is not, since Claude Code rewrites this file too.
    loose = [os.path.basename(p) for p in mcp.loose_secrets(slp)] if from_secrets else []
    if lib.dumps(sl) == sl_before and os.path.exists(slp):
        if not loose:
            owned.record(slp, now, ctx.apply)
            return "   %s (already current)" % summary
        if ctx.apply:
            for p in mcp.loose_secrets(slp):
                lib.chmod(p, 0o600)
        owned.record(slp, now, ctx.apply)
        return "   %s (content current, %schmod 600 %s)" % (summary, "" if ctx.apply else "would ", ", ".join(loose))
    if ctx.apply:
        lib.write_json(slp, sl, mode=0o600 if from_secrets else ("keep" if os.path.exists(slp) else None), backup=keep_bak)
        owned.record(slp, now, ctx.apply)
        return "   " + summary
    return "   would write " + summary


# Capability gap for harnesses (Codex, agy) whose global skills cannot be hidden per project:
# common_skills live globally and each project's extras are symlinked into .agents/skills/,
# so common_opt_out and common_exclude cannot hide a global skill from a single project.
from plasma import adapters as _adapters  # noqa: E402
SHARED_SKILL_GAP = _adapters.get("codex").CAPABILITIES["skills"]


def skill_trim_gaps(skill_keep=None):
    """Projects whose common_opt_out (on a common skill) or common_exclude cannot be enforced in
    harnesses without per-project global-skill hiding (Codex, agy): returns
    {"common_opt_out": {project_file: [skills]}, "common_exclude": [project_file]}."""
    sk = (lib.settings().get("skill_keep") or {}) if skill_keep is None else (skill_keep or {})
    common = set(sk.get("common_skills") or [])
    opt_out = {}
    for fn, names in sorted((sk.get("common_opt_out") or {}).items()):
        hit = sorted(n for n in (names or []) if n in common)
        if hit:
            opt_out[fn] = hit
    exclude = sorted(sk.get("common_exclude") or [])
    return {"common_opt_out": opt_out, "common_exclude": exclude}


def _agents_link(name):
    """The target of our link .agents/skills/<name> for a project's own skill: relative, so a clone
    of the repo anywhere still resolves. The create check and the prune check both ask this, so they
    cannot drift."""
    return os.path.join("..", "..", ".claude", "skills", name)


def _extra_link(name, plasma_skills=None):
    """The target of our link .agents/skills/<name> for a skill_keep extra: the skill in plasma's skills/, wherever its group folder puts it."""
    root = plasma_skills or os.path.join(lib.STACK, "skills")
    return leaves(root)[0].get(name) or os.path.join(root, name)


def stack_skill_links(folder):
    """The names in `folder`, a harness's user-scope skill folder, that are links leading into the stack's skills/ (one to a skill that is gone
    included): plasma's. None in a folder that is not there."""
    root = os.path.realpath(os.path.join(lib.STACK, "skills"))
    names = sorted(os.listdir(folder)) if os.path.isdir(folder) else []
    return [n for n in names if os.path.islink(os.path.join(folder, n)) and sysutil.is_inside(os.path.realpath(os.path.join(folder, n)), root)]


def is_plasma_agents_link(link, name=None, plasma_skills=None):
    """Whether `link` (in <project>/.agents/skills/<name>) is a symlink plasma owns: the relative link to the
    project's own .claude/skills/<name> (_agents_link); a link whose target lies strictly inside plasma's skills/
    (a skill_keep extra); or a link whose target, as written, is <plugins home>/<plugin>/skills/<name> with
    <name> the link's own name (a listed plugin's skill, _plugin_link_owner; a hand-made link of exactly that
    shape counts as plasma's, claimed by its shape). Real directories, regular files and foreign symlinks are never plasma's."""
    if not os.path.islink(link):
        return False
    name = name or os.path.basename(link)
    try:
        raw = os.readlink(link)
    except OSError:
        return False
    if raw == _agents_link(name) or os.path.normpath(raw) == os.path.normpath(_agents_link(name)):
        return True
    root = plasma_skills or os.path.join(lib.STACK, "skills")
    try:
        target = raw if os.path.isabs(raw) else os.path.join(os.path.dirname(link), raw)
        return (sysutil.is_inside(target, root) and not sysutil.same(target, root)) or _is_plugin_link(target, name)
    except (OSError, ValueError):
        return False


def _plugin_skill_path(plugin, name):
    """Where plugin `plugin`'s skill `name` is linked from: <HOME>/.plasma/plugins/<plugin>/skills/<name>, the plugins home path (the
    link `plasma plugin add` made, never the folder it points at, which a pin moves)."""
    return os.path.join(lib.MACHINE, "plugins", plugin, "skills", name)


def _plugin_link_owner(target, name):
    """The plugin (its folder's name, in this host's spelling) of a link whose `target`, as written, is <plugins home>/<plugin>/skills/<name>:
    the one shape _plugin_skill_path makes; None for any other target. Compared as written, never resolved: the plugin's folder is a
    link, and a plugin that is no longer installed (its link gone) is still ours to remove. A link into the plugins home under another
    skill's name, in another folder of the plugin or deeper is somebody else's. A hand-made link of exactly this shape counts as plasma's.
    Case is folded as _name_key folds it (this host's file system: Windows and macOS, not Linux), the path and the name by one rule."""
    root, got = (sysutil.canonical(x).split(os.sep) for x in (os.path.join(lib.MACHINE, "plugins"), target))
    if got[:len(root)] != root:  # whole components, not a string prefix
        return None
    parts = got[len(root):]
    return parts[0] if len(parts) == 3 and parts[1] == "skills" and parts[2] == _name_key(name) else None


def _is_plugin_link(target, name):
    return _plugin_link_owner(target, name) is not None


def _name_key(name):
    """`name` as this host's file system compares skill names: `Deploy` and `deploy` are one entry in .agents/skills on NTFS and APFS (case
    folded, as sysutil.canonical does for a path there), two on ext4."""
    try:
        return sysutil.canonical(name)
    except ValueError:
        return name.casefold()


def agents_skills_dir(ppath):
    """Return `(dst, error)` for `<ppath>/.agents/skills`, refusing any symlink or junction at `.agents`
    or `.agents/skills`, any non-directory there, or any resolved path outside `os.path.realpath(ppath)`.
    `error` is None when safe (whether the directory exists yet or not); otherwise a short reason string."""
    real_pp = os.path.realpath(ppath)
    agents = os.path.join(ppath, ".agents")
    dst = os.path.join(agents, "skills")
    for sub, where in ((".agents", agents), (os.path.join(".agents", "skills"), dst)):
        if not os.path.lexists(where):
            continue
        if sysutil.is_link(where):
            return dst, "%s is a symlink or junction" % sub
        if not os.path.isdir(where):
            return dst, "%s is not a directory" % sub
        expected = os.path.join(real_pp, sub)
        if not sysutil.same(where, expected) or not sysutil.is_inside(where, real_pp):
            return dst, "%s resolves outside the project (%s)" % (sub, lib.short(os.path.realpath(where)))
    expected_dst = os.path.join(real_pp, ".agents", "skills")
    if not sysutil.same(dst, expected_dst) or not sysutil.is_inside(dst, real_pp):
        return dst, ".agents/skills resolves outside the project (%s)" % lib.short(os.path.realpath(dst))
    return dst, None


def plasma_agents_links(ppath, plasma_skills=None):
    """Return `(link_names, error)` of plasma-owned symlinks inside `<ppath>/.agents/skills`, refusing
    symlinks/junctions or escapes at `.agents` or `.agents/skills` via `agents_skills_dir`. Shared by
    `mirror_for_codex` and `codex.uninstall`."""
    dst, err = agents_skills_dir(ppath)
    if err is not None:
        return [], err
    if not os.path.isdir(dst):
        return [], None
    root = plasma_skills or os.path.join(lib.STACK, "skills")
    return [x for x in sorted(os.listdir(dst)) if is_plasma_agents_link(os.path.join(dst, x), x, root)], None


def project_extra_skills(prof, skill_keep=None, plasma_skills=None):
    """The global skills in plasma's skills/ that `prof` keeps beyond skill_keep.common_skills
    (and beyond its own .claude/skills/), to symlink into <project>/.agents/skills/.
    Untrimmed projects (no skills_keep key) get none; skills_keep ["*"] keeps every non-common
    plasma skill."""
    keep = prof.get("skills_keep")
    if not keep:
        return []
    root = plasma_skills or os.path.join(lib.STACK, "skills")
    available = set(leaves(root)[0])
    if not available:
        return []
    sk = (lib.settings().get("skill_keep") or {}) if skill_keep is None else (skill_keep or {})
    common = set(sk.get("common_skills") or [])
    ppath = prof.get("project_path")
    own = set(skill_dirs(os.path.join(ppath, ".claude", "skills"))) if ppath else set()
    if "*" in keep:
        return sorted(available - common - own)
    return sorted(s for s in set(keep) if s not in common and s not in own and s in available)


def plugin_skills_for_codex(prof, taken):
    """({skill: its link target}, [skill names kept out], [(plugin, why) it is refused], [plugins not installed]) of the plugins `prof`
    lists: each skill folder of <plugins home>/<plugin>/skills/ that Codex and agy (which read the same <project>/.agents/skills) should
    see there. A plugin that is installed but whose manifest load() refuses, or that production_error refuses while its `harness` names
    codex or agy (as plugins.merge), is in the third list and adds nothing; one that has no folder is in the fourth (the doctor's
    `plugins` row FAILs for it) and adds nothing. A manifest naming a `harness` with neither `codex` nor `agy` adds nothing and is
    no refusal, tested before production_error: it never reaches .agents/skills. No `harness` is a skills-only plugin, linked as
    relink_skills.py links it for Claude Code. A name in `taken` (the project's own skills and extras, and
    every skill of plasma's skills/) is the user's and wins, as `plasma skills` has it; of two plugins the first by name keeps a name.
    Names are compared as the file system does (_name_key): a case-only difference is the same name. The second list names what lost."""
    from plasma import plugins  # here, not at the top: plasma/plugins.py imports this module's neighbours
    found, lost, refused, missing = {}, [], [], []
    held = {_name_key(n) for n in taken}
    for plugin in sorted(set(prof.get("plugins") or [])):
        spec, why = plugins.load(plugin)
        if spec is None:
            if os.path.isdir(plugins.folder(plugin)):
                refused.append((plugin, why))
            else:
                missing.append(plugin)
            continue
        if spec["harness"] and not {"codex", "agy"} & set(spec["harness"]):
            continue
        why = plugins.production_error(plugin, prof)
        if why:
            refused.append((plugin, why))
            continue
        base = os.path.join(plugins.folder(plugin), "skills")
        for name in sorted(skill_dirs(base)):
            if name.startswith("_"):
                continue
            if _name_key(name) in held:
                lost.append(name)
            else:
                held.add(_name_key(name))
                found[name] = _plugin_skill_path(plugin, name)
    return found, lost, refused, missing


def _link_owner(link):
    """The plugin whose skill the symlink `link` (in .agents/skills) is made for, by _plugin_link_owner; None for any other link."""
    try:
        raw = os.readlink(link)
    except OSError:
        return None
    return _plugin_link_owner(raw if os.path.isabs(raw) else os.path.join(os.path.dirname(link), raw), os.path.basename(link))


def mirror_for_codex(ctx, prof):
    """The line of `_mirror` and, for each listed plugin that is installed and load() or production_error refuses (a codex or agy
    plugin), a `!` line saying why; for one that is not installed, a plain note. Their links in .agents/skills stay that run (a manifest
    broken, or a plugin gone, for a moment must not take /apex out of every project)."""
    refused, missing = [], []
    line = _mirror(ctx, prof, refused, missing)
    notes = ["   ! codex sees project skills -> plugin %s is listed but refused (%s): its links in .agents/skills are kept" % (n, why) for n, why in refused]
    notes += ["   codex sees project skills -> plugin %s is listed but not installed here (`plasma plugin add`): its links in .agents/skills are kept" % n
              for n in missing]
    return "\n".join(x for x in [line] + notes if x)


def _mirror(ctx, prof, refused, missing):
    """Make a project's OWN skills, its skill_keep EXTRAS and the skills of the plugins it lists visible to
    Codex (and agy), not just to Claude Code.

    Project-local skills live in <project>/.claude/skills; global skills beyond common_skills
    selected in `prof["skills_keep"]` live in <plasma>/skills/; a listed plugin's live in its own
    skills/ (plugin_skills_for_codex, linked through the plugins home path). All are linked into
    <project>/.agents/skills/<name> as real symbolic links via sysutil.symlink on every OS (no
    copies, no junctions; on Windows without Developer Mode, sysutil.SymlinkError is reported
    cleanly without crashing unrelated steps).

    Non-destructive and idempotent, same contract as relink_skills.py: only CREATES and REPOINTS
    symlinks, and PRUNES a link of ours whose skill is gone or dropped from skills_keep. An unowned
    real directory or regular file in .agents/skills is NEVER replaced -- it stays untouched and is
    named in the output.
    """
    ppath = prof["project_path"]  # sync.py skips a project without one before calling this
    src = os.path.join(ppath, ".claude", "skills")
    # A skill is a directory holding a SKILL.md. This skips the loose notes that sit beside
    # them (README-VENDOR-POLICY.md, AUDIT-SYNTHESIS.md) and any
    # half-made directory that would show up in Codex's listing as a broken entry.
    own = sorted(skill_dirs(src)) if os.path.isdir(src) else []
    plasma_skills = os.path.join(lib.STACK, "skills")
    extras = project_extra_skills(prof, plasma_skills=plasma_skills)
    # {name: (link target string, resolved source path for sysutil.same)}
    wanted = {name: (_agents_link(name), os.path.join(src, name)) for name in own}
    for name in extras:
        target = _extra_link(name, plasma_skills)
        wanted[name] = (target, target)
    # The plugins the project lists: their skills live in the plugin's folder, not in skills/, so no skills_keep names them.
    mine = set(wanted) | set(leaves(plasma_skills)[0]) if os.path.isdir(plasma_skills) else set(wanted)
    plugin_wanted, plugin_lost, refused_now, missing_now = plugin_skills_for_codex(prof, mine)
    refused.extend(refused_now)
    missing.extend(missing_now)
    kept_owners = {_name_key(n) for n in [n for n, _ in refused_now] + missing_now}
    for name, target in plugin_wanted.items():
        wanted[name] = (target, target)

    dst, dst_err = agents_skills_dir(ppath)
    if dst_err is not None:
        if wanted or "symlink or junction" in dst_err or "outside" in dst_err:
            return "   ! codex sees project skills -> %s NOT linked (%s)" % (lib.short(dst), dst_err)
        return ""
    if not wanted and not os.path.isdir(dst):
        return ""
    # These links are a generated artifact, regenerated every SessionStart, and the
    # Claude/Codex duality they serve is one machine's setup -- a teammate cloning the repo
    # neither needs them nor should meet them in a diff. So .agents/ is git-ignored the same
    # way .codex/ is, EXCEPT where the directory already carries tracked content: the vault's
    # hand-made links (the three tutor ones, left after Copilot's six were removed)
    # are committed on purpose, and an ignore line there would be a
    # lie about a tracked path. `git ls-files` decides, so a project that starts tracking them
    # later stops getting the line. Asked once, before any link: where git would not ignore
    # them, none is made.
    gi = ""
    if wanted and not lib.gitignore_has(ppath, ".agents/") and not lib.git_tracks(ppath, ".agents"):
        ignored, gi = lib.ensure_ignored(ctx.apply, ppath, ".agents/", lib.repo_owns_tracked_files(prof))
        if not ignored:
            return "   ! codex sees project skills -> %s NOT linked%s" % (lib.short(dst), gi)
    if wanted or os.path.isdir(dst):
        owned.claim_ignore_line(ctx.apply, ppath, ".agents/", gi, lib.repo_owns_tracked_files(prof), "skills",
                                prof.get("project") or "")
    created, repointed, pruned, blocked, failed = [], [], [], [], []
    dev_mode_err = None
    existing = set(os.listdir(dst)) if (os.path.isdir(dst) and not os.path.islink(dst)) else set()

    for name in sorted(wanted):
        want, resolve_want = wanted[name]
        link = os.path.join(dst, name)
        if os.path.islink(link):
            if os.readlink(link) == want:
                continue
            # An existing link that already lands on the SAME skill is left exactly as it is,
            # spelling and all. The vault reached .agents/skills first, by hand,
            # with absolute links straight to the copilot sources; .claude/skills/<name> there
            # links to those same directories, so repointing would churn thirteen correct links
            # (three now) to say the same thing a different way.
            if os.path.exists(link) and sysutil.same(link, resolve_want):
                continue
            # A link the user made by hand with the name of a plugin's skill is theirs, as a real folder is: left alone and named.
            if name in plugin_wanted and not is_plasma_agents_link(link, name, plasma_skills):
                blocked.append(name)
                continue
            if not ctx.apply:
                repointed.append(name)
                continue
            try:
                lib.replace_symlink(want, link)
                repointed.append(name)
            except sysutil.SymlinkError as e:
                dev_mode_err = str(e)
                break
            except OSError as e:
                failed.append("%s (%s)" % (name, e.strerror or e))
            continue
        if os.path.lexists(link):
            # An unowned real directory or regular file -- someone else's, leave it untouched and name it.
            blocked.append(name)
            continue
        if not ctx.apply:
            created.append(name)
            continue
        try:
            if not os.path.isdir(dst):
                os.makedirs(dst, exist_ok=True)
            lib.symlink(want, link)
            created.append(name)
        except sysutil.SymlinkError as e:
            dev_mode_err = str(e)
            break
        except OSError as e:
            failed.append("%s (%s)" % (name, e.strerror or e))

    # Prune only OUR links: a symlink into ../../.claude/skills or plasma's skills/ that is no longer wanted.
    wanted_keys = {_name_key(n) for n in wanted}  # `Deploy` and `deploy` are one entry on NTFS and APFS
    for name in sorted(existing):
        if _name_key(name) in wanted_keys:
            continue
        link = os.path.join(dst, name)
        if not is_plasma_agents_link(link, name, plasma_skills):
            continue
        if kept_owners and _link_owner(link) in kept_owners:
            continue
        if ctx.apply:
            try:
                lib.unlink(link)
            except OSError as e:
                failed.append("%s (%s)" % (name, e.strerror or e))
                continue
        pruned.append(name)

    if dev_mode_err is not None:
        return "   ! codex sees project skills -> %s NOT linked (%s)" % (lib.short(dst), dev_mode_err)
    if not wanted and not pruned and not blocked and not failed:
        return ""
    parts = []
    if created:
        parts.append("+%d" % len(created))
    if repointed:
        parts.append("~%d" % len(repointed))
    if pruned:
        parts.append("-%d" % len(pruned))
    state = " ".join(parts) if parts else "already current"
    blocked_note = (" | unowned, left alone: %s" % ", ".join(blocked)) if blocked else ""
    lost_note = (" | plugin skill(s) not linked, the name is the user's or another plugin's: %s" % ", ".join(sorted(set(plugin_lost)))) if plugin_lost else ""
    line = "   codex sees project skills -> %s (%d skill(s)%s)%s%s%s%s" % (
        lib.short(dst), len(wanted),
        "" if state == "already current" else ", " + state,
        gi,
        blocked_note,
        lost_note,
        "" if ctx.apply or (state == "already current" and not gi) else "  [dry-run]",
    )
    if failed:
        return line + "\n   ! codex sees project skills -> FAILED: " + ", ".join(failed)
    return line


def recorded_agents_links(prof):
    """(the links of plasma's shape in the project's .agents/skills, whether the record says plasma ignored .agents/ there). The shape
    alone does not say who made them: a person who links a project's skills by hand makes the same link."""
    ppath = prof["project_path"]
    links = plasma_agents_links(ppath)[0]
    if not links:
        return [], False
    file, line = (lib.exclude_site(ppath, ".agents/") or (None, None)) if lib.repo_owns_tracked_files(prof) else (os.path.join(ppath, ".gitignore"), ".agents/")
    return links, any(c["at"] == ["line", line] for c in owned.previous(file)[0])


def drop_agents_links(ctx, prof, links):
    """Take `links` out of the project's .agents/skills, once no harness that reads it is on; returns the line that says so."""
    dst, failed = os.path.join(prof["project_path"], ".agents", "skills"), []
    for name in links if ctx.apply else []:
        try:
            lib.unlink(os.path.join(dst, name))
        except OSError as e:
            failed.append("%s (%s)" % (name, e.strerror or e))
    line = "   codex sees project skills -> %s (codex off: %d link(s) of plasma's) (%s)" % (
        lib.short(dst), len(links), "removed" if ctx.apply else "would remove")
    return line + ("\n   ! codex sees project skills -> FAILED: " + ", ".join(failed) if failed else "")


# ---- the layers every project's lists start from (config/plasma.json skill_keep) -------------------------------------
# One pure resolver, which layered (every project, when it is read) and profiles.resolve call. The tables are
# data (skill_keep, see .apex/durable/portable-design.md section 4). Order is output: the unions append in list order, so nothing
# here sorts. `~` in a common_env value is written as it is (read as this HOME's), and `@NAME` in an extras row is the group folder NAME of skills/ (its leaves), in place.

def union(existing, additions):
    """Order-preserving union: keep what's there, append what's missing. An entry may be of any type: a hand-edited settings file can
    hold an object or a list where a rule belongs, which no set or dict takes."""
    out = []
    for v in [*(existing or []), *additions]:
        if v not in out:
            out.append(v)
    return out


def expand_extras(rows, table):
    """{project file: names} with each `@group` replaced by the leaves `table` (groups(): {group: names}) lists for it. A group no folder
    answers to is a ValueError: left as it is, `@group` would be written into a project as a skill."""
    out = {}
    for fn, row in rows.items():
        names = []
        for n in row:
            if n.startswith("@"):
                if n[1:] not in table:
                    raise ValueError("config/plasma.json skill_keep.extras[%s] names %s, which is no group folder of skills/" % (fn, n))
                names += table[n[1:]]
            else:
                names.append(n)
        out[fn] = names
    return out


def _opt_out(skill_keep, fn):
    return set((skill_keep.get("common_opt_out") or {}).get(fn) or [])


def _common_names(skill_keep, fn, key):
    """The names of one common table this project takes: all of them minus its common_opt_out entry."""
    out = _opt_out(skill_keep, fn)
    return [n for n in (skill_keep.get(key) or []) if n not in out]


def _strip_opted_out(skill_keep, fn, d, key):
    """An opt-out is authoritative: a name it lists is removed from the project too, so taking a common name out is one
    edit in plasma.json rather than an edit there plus one in the project."""
    out = _opt_out(skill_keep, fn)
    cur = d.get(key)
    if not out or not isinstance(cur, list):
        return []
    kept = [n for n in cur if n not in out]
    if kept == cur:
        return []
    d[key] = kept
    return ["%s -%s (COMMON_OPT_OUT)" % (key, sorted(set(cur) - set(kept)))]


def _apply_common_plugins(skill_keep, fn, d):
    """Union common_plugins into one project's plugins_keep. Separate from _apply_common on purpose: this layer
    ignores common_exclude."""
    if "plugins_keep" not in d:
        return []
    changes = _strip_opted_out(skill_keep, fn, d, "plugins_keep")
    want = union(d["plugins_keep"], _common_names(skill_keep, fn, "common_plugins"))
    if want == d["plugins_keep"]:
        return changes
    added = sorted(set(want) - set(d["plugins_keep"]))
    d["plugins_keep"] = want
    return changes + ["plugins +%s" % added]


def _apply_common(skill_keep, fn, d):
    """Union common_skills / common_permissions / common_env into one project dict. Returns a list of human-readable
    change descriptions (empty = already in sync)."""
    if fn in (skill_keep.get("common_exclude") or []):
        return []
    changes = []

    # skills -- trimmed projects only. A ["*"] project already keeps every global skill, so unioning names into it adds
    # churn and no capability. A project that trims plugins but has no skills_keep would get every global skill switched
    # off (an empty allowlist is trimming on), so it gets the common skills as its list.
    if d.get("plugins_keep") and "skills_keep" not in d and lib.common_skills_for(fn, skill_keep):
        d["skills_keep"] = lib.common_skills_for(fn, skill_keep)
        changes.append("skills_keep = %s (plugins_keep without skills_keep)" % d["skills_keep"])
    elif "skills_keep" in d and "*" not in (d["skills_keep"] or []):
        changes += _strip_opted_out(skill_keep, fn, d, "skills_keep")
        want = union(d["skills_keep"], _common_names(skill_keep, fn, "common_skills"))
        if want != d["skills_keep"]:
            changes.append("skills +%s" % sorted(set(want) - set(d["skills_keep"])))
            d["skills_keep"] = want

    perms = d.setdefault("permissions", collections.OrderedDict())
    want = union(perms.get("allow"), (skill_keep.get("common_permissions") or {"allow": []})["allow"])
    if want != (perms.get("allow") or []):
        changes.append("perms +%d" % len(set(want) - set(perms.get("allow") or [])))
        perms["allow"] = want
    if not d["permissions"]:
        del d["permissions"]

    env = d.setdefault("env", collections.OrderedDict())
    opted_out = _opt_out(skill_keep, fn)
    # A value is written as config/plasma.json has it: `~` stays `~`, and lib.resolved makes it this machine's path on read. Expanded
    # here, each machine wrote its own HOME into every project file and undid the other's.
    for k, v in (skill_keep.get("common_env") or {}).items():
        if k in opted_out:  # authoritative, as _strip_opted_out is for the lists: not added, removed
            if k in env:
                del env[k]
                changes.append("env -%s (COMMON_OPT_OUT)" % k)
        elif env.get(k) != v:
            changes.append("env %s" % k)
            env[k] = v
    if not d["env"]:
        del d["env"]

    return changes


def resolve_lists(prof, skill_keep, fn, extras=True, table=None):
    """(lists, notes): `prof` (a project file's dict, not changed) with the layers of `skill_keep` on it, and one
    human-readable note for each thing a layer changed. `fn` is the project file's name (NAME.claude.json), the key of
    the per-project rows. Pure: it reads nothing from disk and writes nothing.
      1. extras         per-project skills_keep, a full replace for the projects listed in it (`extras=False` leaves it
                        out: a profile of a project has its own skills, not the project's row)
      2. common         skills, permissions and env, union-merged into every project but common_exclude
      3. common plugins plugins every trimmed project keeps on, no exclude
      (the file access of a plasma plugin a project lists is no layer of this table: lib.projects reads it from the plugin's file)"""
    skill_keep = skill_keep or {}  # config/plasma.json without the table
    d = copy.deepcopy(prof)
    notes = []
    rows = skill_keep.get("extras") or {}
    if extras and fn in rows:
        if table is None:  # the folders are read only when a row names one
            table = groups(os.path.join(lib.STACK, "skills")) if any(n.startswith("@") for n in rows[fn]) else {}
        # common_skills folded in HERE too: this branch full-replaces skills_keep, so leaving them to the union below
        # would strip and re-add them every run (a rewrite on each invocation instead of a clean no-op).
        want = sorted(expand_extras({fn: rows[fn]}, table)[fn])
        if fn not in (skill_keep.get("common_exclude") or []):
            want = union(want, _common_names(skill_keep, fn, "common_skills"))
        old = d.get("skills_keep", [])
        if sorted(old) != sorted(want):
            add = sorted(set(want) - set(old))
            rem = sorted(set(old) - set(want))
            notes.append("extras +%s -%s" % (add or "[]", rem or "[]"))
            d["skills_keep"] = want
    notes += _apply_common(skill_keep, fn, d)
    notes += _apply_common_plugins(skill_keep, fn, d)
    return d, notes


def layered(prof, fn):
    """`prof` (a project file's dict, as written) with the layers of config/plasma.json's skill_keep on it, computed here at every load and
    never written back. A project with a shared file is resolved with the fields that file sets and only its own keys keep the result:
    a key the shared file sets is the team's, whole (the shared file's merge overrides it afterwards). `_skills_written` is the list a person
    wrote for this project (its extras row, else its skills_keep), before the common skills joined it: unknown_names reads it.
    A bots file comes back as it is: it takes nothing from a project, the common tables included."""
    if lib.is_bots(prof):
        return prof
    shared, why = lib.shared_fields(prof) if "shared" in prof else (None, None)
    if why:  # a refused shared file: the loader names why, on the project as it is written
        return prof
    shared = shared or {}
    shared = {k: v for k, v in shared.items() if k != "plugins"}  # the member's own plugins add to the team's (lib.with_shared)
    table, written = lib.settings().get("skill_keep") or {}, {**prof, **shared}
    d, _ = resolve_lists(written, table, fn)
    own = (table.get("extras") or {}).get(fn) or written.get("skills_keep")
    if own:
        d["_skills_written"] = own
    return {k: v for k, v in d.items() if k not in shared}


def merged(prof, fn):
    """(`prof` with the layers of layered() and the fields of its shared file, None), or (`prof`, why not): its extras row names a
    group no folder answers to (expand_extras), or the shared file is refused (lib.with_shared)."""
    try:
        return lib.with_shared(layered(prof, fn))
    except ValueError as e:
        return prof, str(e)


def expand_keep(prof):
    """`prof` with each `@group` of its skills_keep replaced by the skills of that folder of skills/. Not changed when it names none."""
    keep = prof.get("skills_keep") if isinstance(prof, dict) else None  # a project file that is no JSON object reaches here unread: project_error names it
    if not isinstance(keep, list) or not any(isinstance(n, str) and n.startswith("@") for n in keep):
        return prof
    return {**prof, "skills_keep": expand_groups(keep, groups(os.path.join(lib.STACK, "skills")))}
