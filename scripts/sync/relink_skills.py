#!/usr/bin/env python3
"""relink_skills.py — keep global skill dirs synced to the single source of truth.

Source of truth:  <stack>/skills/    (every global skill is FULLY written here; a folder without a SKILL.md is a
                  group (skills/web/defuddle) and its skills are linked flat, by their own name)
Mirrors (links):  ~/.claude/skills   (Claude Code — every skill in skills/, then each installed plasma
                  plugin's plugins/<name>/skills/<skill>; skills/ wins a name both hold)
                  $CODEX_HOME/skills (Codex CLI, ~/.codex/skills by default — ONLY
                  skill_keep.common_skills from config/plasma.json; per-project extras
                  reach Codex via <project>/.agents/skills/)
Plugin CLIs:      each entry of an installed plugin's bin/ is made reachable from ~/.local/bin (a symlink; on Windows a
                  <name>.cmd shim), so Antigravity and Codex find a bare `apex` the way Claude Code does by itself
                  (plasma/plugins.py bin_sync). A file there that plasma did not write is left alone.

Non-destructive & idempotent: only CREATES / REPOINTS symlinks and PRUNES
dangling ones and those that show a skill twice or where it is not wanted. Never deletes or overwrites real skill content. Safe to run repeatedly: it runs
from `plasma skills`, `plasma init` and `plasma update`. Run manually after adding a skill:  python relink_skills.py --apply (without --apply it only says what it would do)

Project-dependent technical skills do NOT live here — they belong in the
consuming project's .claude/skills (e.g. Tauri skills -> an-app/.claude/skills).

(Ported from relink_skills.ps1 for Linux: Windows junctions -> POSIX symlinks.)
"""
import os, sys
# Run as `python <this file>` the script's own folder is first on sys.path, so a stdlib-named file beside it would run in place of the stdlib's.
# `plasma` is loaded by path from ROOT: neither ROOT nor a `plasma` elsewhere on sys.path is ever imported.
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
if __name__ == "__main__":
    sys.path[:] = [p for p in sys.path if not (p and os.path.realpath(p) == os.path.dirname(os.path.realpath(__file__)))]
if "plasma" not in sys.modules:
    import importlib.util
    _spec = importlib.util.spec_from_file_location("plasma", os.path.join(ROOT, "plasma", "__init__.py"), submodule_search_locations=[os.path.join(ROOT, "plasma")])
    sys.modules["plasma"] = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(sys.modules["plasma"])
import errno  # noqa: E402

from plasma import adapters, lib, marketplace, plugins, skills, sysutil  # noqa: E402
HOME = lib.HOME
SRC = os.path.join(lib.STACK, "skills")


def skill_sources():
    """({leaf name: its folder}, [(name, first path, second path)] of each name two folders hold): the skills of skills/ with their group
    folders flattened, so skills/web/defuddle is linked as `defuddle` and `web` is never a skill. The first path in sorted order keeps the name."""
    return skills.leaves(SRC)


def skill_names():
    return list(skill_sources()[0])


def plugin_skills():
    """({skill: its folder} over the installed plugins (plasma/plugins.py), [one line per name two holders have], [the skills/ of each plugin
    Claude Code loads]). A plugin's skills are
    the folders of its skills/ (a plugin that plugins.plans() wires into Claude Code has none linked); skills/ of the checkout wins a name, and of two plugins the first by name does."""
    found, clashes, loaded = {}, [], []
    own = set(skill_names()) if os.path.isdir(SRC) else set()
    for plugin in plugins.installed():
        spec = plugins.load(plugin)[0]
        base = os.path.join(plugins.folder(plugin), "skills")
        if (spec is None or "claude" in spec["harness"]) and marketplace.plugin_name(plugins.folder(plugin))[0]:
            loaded.append(base)
            continue  # plugins.plans() wires it into Claude Code as <plugin>:<skill>; flat as well it would show twice, also while its file is refused
        for n in sorted(os.listdir(base)) if os.path.isdir(base) else []:
            path = os.path.join(base, n)
            if n.startswith(("_", ".")) or not os.path.isdir(path):
                continue
            if n in own:
                clashes.append("relink_skills: plugin %s's skill %s is not linked, skills/%s holds the name" % (plugin, n, n))
            elif n in found:
                clashes.append("relink_skills: plugin %s's skill %s is not linked, plugin %s holds the name" % (plugin, n, found[n][0]))
            else:
                found[n] = (plugin, path)
    return {n: path for n, (_, path) in found.items()}, clashes, loaded


def common_skills(world=None):
    """The skill names Codex's global dir ($CODEX_HOME/skills) keeps: skill_keep.common_skills
    from config/plasma.json. Non-common skills reach Codex per project via <project>/.agents/skills/."""
    sk = (world.settings() if world else lib.settings()).get("skill_keep") or {}
    vals = sk.get("common_skills") or []
    return set(vals) if isinstance(vals, list) else set()


def _points_into(p, folder):
    """Whether symlink `p` points strictly inside `folder` (even if dangling)."""
    try:
        raw = os.readlink(p)
        target = raw if os.path.isabs(raw) else os.path.join(os.path.dirname(p), raw)
        return sysutil.is_inside(target, folder) and not sysutil.same(target, folder)
    except (OSError, ValueError):
        return False


def link_state(link, target):
    """What a run finds at `link`: "linked" to `target`, "missing" (no link, or one that goes elsewhere), or "blocked" by a real folder or file."""
    if os.path.islink(link):
        return "linked" if os.path.exists(link) and sysutil.same(link, target) else "missing"
    return "blocked" if os.path.exists(link) else "missing"


def unlinked():
    """([skill of skills/ with no link in Claude Code's folder], [path a real folder or file blocks]): what the doctor's `skills` row fails on.
    Both empty when that folder is itself a link, which main() leaves alone."""
    mirror = adapters.skill_dirs()["claude"]
    if os.path.islink(mirror):
        return [], []
    states = {n: link_state(os.path.join(mirror, n), path) for n, path in skill_sources()[0].items()}
    return [n for n, s in states.items() if s == "missing"], [os.path.join(mirror, n) for n, s in states.items() if s == "blocked"]


def drop_off_links(dry):
    """Take plasma's links out of the skill folder of each harness that is off, a folder that is itself a link left alone, and name them on a
    line. Returns whether one could not be taken out."""
    on, failed = adapters.skill_dirs(), False
    for agent, t in adapters.skill_dirs(only_active=False).items():
        if agent in on or os.path.islink(t):
            continue
        gone = []
        for n in skills.stack_skill_links(t):
            try:
                if not dry:
                    lib.unlink(os.path.join(t, n))
                gone.append(n)
            except OSError as e:
                failed = True
                print("! relink_skills: %s is off, and its link %s could not be removed (%s)" % (agent, os.path.join(t, n), e.strerror or e))
        if gone:
            print("relink_skills: %s is off, %d link(s) into skills/ %sremoved from %s: %s" % (
                agent, len(gone), "would be " if dry else "", lib.short(t), ", ".join(gone)))
    return failed


def main(argv=None, world=None):
    # A dry-run until --apply, like every generator.
    ctx = lib.context(sys.argv[1:] if argv is None else argv)
    if not ctx.globals:
        return 0  # user-scope files; a SessionStart outside plasma leaves them alone
    dry = not ctx.apply
    off_failed = drop_off_links(dry)
    bin_lines, bin_failed = plugins.bin_sync(not dry)  # printed after the skill lines; its own SKIP is its silence when no plugin has a bin/
    own, dups = skill_sources() if os.path.isdir(SRC) else ({}, [])
    names = list(own)
    extra, clashes, loaded = plugin_skills()
    clashes = ["relink_skills: skill %s is in %s and in %s, only the first is linked" % (n, a, b) for n, a, b in dups] + clashes
    # A mirror that exists is still pruned with no skill left: its links to skills/ that were removed would dangle.
    if not names and not extra and not any(os.path.lexists(t) and not os.path.islink(t) for t in adapters.skill_dirs().values()):
        # A checkout with no skills/ (a stranger's, before it has any) or none in it: no mirror is
        # made and no link is touched. Said, so a run that did nothing is not mistaken for one that
        # linked everything.
        print("relink_skills: SKIP -- %s, so there is nothing to link" %
              ("skills/ holds no skill" if os.path.isdir(SRC) else "no skills/ directory"))
        print("\n".join(bin_lines)) if bin_lines else None
        return 1 if bin_failed or off_failed else 0
    for line in clashes:
        print(line)
    created = pruned = 0
    blocked = []
    # A link that cannot be made, repointed or pruned (a read-only or full mirror) is named here
    # and the run goes on: the first one once ended it with a traceback, leaving the
    # other skills and the other mirror undone.
    failed = []

    def fail(p, e):
        failed.append("%s (%s)" % (p, e.strerror or e))

    skipped_targets = []
    common = None
    # Each harness's skill folder (plasma/adapters/), an optional one's only while it is on (config/plasma.json): off, it is not made,
    # and drop_off_links has emptied it of plasma's. Codex's global dir holds only skill_keep.common_skills; Claude's holds every skill in skills/.
    for agent, t in adapters.skill_dirs().items():
        trim_to_common = agent == "codex"
        if trim_to_common:
            if common is None:
                common = common_skills(world)
            sources = {n: own[n] for n in names if n in common}
        else:
            sources = {**extra, **own}
        target_names = list(sources)
        target_set = set(target_names)
        if os.path.islink(t):
            # t is supposed to be a real directory this script owns and fully controls the
            # contents of (create/repoint/prune symlinks freely). If it's ACTUALLY a symlink
            # -- pointing anywhere, including a perfectly legitimate spot someone set up on
            # purpose -- the prune loop below would delete dangling links living in whatever
            # directory that symlink resolves to, not in a mirror plasma created. Found by
            # adversarial testing. Refuse rather than guess.
            skipped_targets.append(t)
            continue
        if not target_names and not os.path.lexists(t):
            continue
        if not dry:
            try:
                os.makedirs(t, exist_ok=True)
            except OSError as e:
                fail(t, e)
                continue
        elif os.path.lexists(t) and not os.path.isdir(t):
            # What the apply's makedirs raises on a file there, named the same way.
            fail(t, FileExistsError(errno.EEXIST, os.strerror(errno.EEXIST)))
            continue
        # A dry-run over a mirror that does not exist yet goes on: every link below counts as
        # created and the listdir finds nothing to prune. An attack round found that it
        # skipped the mirror before counting, so a fresh HOME or a new CODEX_HOME previewed as
        # nothing to do while the apply made every link.

        # A link counted as repointed is not also pruned: a dangling one named after a current
        # skill is repointed, and only the dry-run, which leaves it dangling, then counted it again
        # as pruned (found in an attack round). A repoint that failed is not in here, so the
        # prune still tries it, as before.
        repointed = set()
        for n in target_names:
            link = os.path.join(t, n)
            target = sources[n]
            try:
                state = link_state(link, target)
                if state == "linked":
                    continue
                if os.path.islink(link):
                    if not dry:
                        lib.replace_symlink(target, link)
                    created += 1
                    repointed.add(n)
                elif state == "blocked":
                    # A REAL dir/file with this name exists in the mirror — a skill
                    # authored in the wrong place. Don't auto-destroy; surface it.
                    blocked.append(link)
                else:
                    if not dry:
                        lib.symlink(target, link)
                    created += 1
            except OSError as e:
                fail(link, e)

        # Prune dangling symlinks: ones we manage (into SRC, source skill removed) AND
        # any other dead link sitting in the mirror (e.g. links from before a repo split into the
        # old skills directory, which no longer exists) — a broken link is never useful
        # regardless of what it used to point to.
        # For Codex (trimmed to common_skills), also prune stale plasma-owned symlinks pointing
        # into SRC for non-common skills, never touching real dirs/files or foreign symlinks.
        # For Claude Code, also the flat links into the skills/ of a plugin it loads by itself: each skill would show twice.
        try:
            entries = os.listdir(t)
        except FileNotFoundError:
            entries = []
        except OSError as e:
            fail(t, e)
            entries = []
        for d in entries:
            p = os.path.join(t, d)
            if d in repointed or not os.path.islink(p):
                continue
            dangling = not os.path.exists(p)
            stale = d not in target_set and any(_points_into(p, f) for f in ([SRC] if trim_to_common else loaded if agent == "claude" else []))
            if dangling or stale:
                try:
                    if not dry:
                        lib.unlink(p)
                    pruned += 1
                except OSError as e:
                    fail(p, e)

    if not names and not extra and not (pruned or blocked or skipped_targets or failed):
        print("relink_skills: SKIP -- %s, so there is nothing to link" %
              ("skills/ holds no skill" if os.path.isdir(SRC) else "no skills/ directory"))
    if created or pruned or blocked or skipped_targets or failed:
        # A leading '!' exactly when the run exits 1: plasma/sync.py agent_config's exit rule, which
        # plasma/cli.py's CHANGED shows at session start.
        msg = "%srelink_skills: %d skills | %d %slinked, %d %spruned" % (
            "! " if failed else "", len(names), created, "would be " if dry else "", pruned,
            "would be " if dry else "")
        if blocked:
            msg += " | BLOCKED(real dir in mirror): " + ", ".join(blocked)
        if skipped_targets:
            msg += " | SKIPPED(target is a symlink, not managed): " + ", ".join(skipped_targets)
        if failed:
            msg += " | FAILED: " + ", ".join(failed)
        print(msg)
    if bin_lines:
        print("\n".join(bin_lines))
    return 1 if failed or bin_failed or off_failed else 0


if __name__ == "__main__":
    sys.exit(main())
