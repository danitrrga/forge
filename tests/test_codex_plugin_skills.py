#!/usr/bin/env python3
"""A plugin a project lists reaches Codex (and agy where it reads the folder) through <project>/.agents/skills (DTC-212).

skills.mirror_for_codex linked only the project's own .claude/skills and its skill_keep extras from plasma's skills/. A plugin the
project lists (`plugins`) brings skills the project never kept by name (they live in the plugin's skills/, not in plasma's), so
`/apex` was missing from every Codex session of a project that lists apex. Now each listed plugin's skills/<skill> is linked as
<project>/.agents/skills/<skill> -> <HOME>/.plasma/plugins/<plugin>/skills/<skill> (the plugins home path, the link and not the
folder it points at), and the link goes when the plugin is no longer listed.

Runs in-process against a toy HOME, toy plugins and toy projects (symbolic links: exits 77 where the system refuses them).

Seen failing on 9c7a13b6 (this file as first committed against the commit before it), 14 of its 23 checks red; the first ones:
  FAIL a listed plugin's skill is linked into .agents/skills -- ... (alpha missing)
  FAIL ... the link target is the plugins home path -- None
  FAIL a user's own skill (skills/) wins a name the plugin holds -- ...
  FAIL an unlisted plugin's link is removed
The controls that pass there on purpose: a project that lists no plugin gets none (nothing created), a plugin whose harness is claude
only adds nothing, a dry-run writes nothing, a foreign link and a real folder are left alone and named.

Round 1 checks, seen failing on eae08fde's skills.py (10 of 40 red):
  S1 FAIL a plugin's `deploy` does not take the name of the user's own `Deploy`: it keeps its own link -- (['deploy', 'other-skill'], ...)
     FAIL ... and a second sync flips nothing -- (3 skill(s), ~2)
     FAIL ... two plugins' names that differ only in case: one link, the first plugin's -- ['shared']
  S3/S4 FAIL a listed plugin production_error refuses: `!` names it and the reason  /  ... its existing links are not pruned that run -- []
     FAIL a listed plugin load() refuses: `!` names it and the reason  /  ... its links stay while the manifest is broken -- []
  (the `_internal`, look-alike-link and tightened second-apply checks pass on eae08fde, which already had that behaviour; each is seen
  red against a mutant of the code, listed in the round's commit message.)
Round 2 (refusals): a listed plugin that is not installed is a note, not a `!`, and its links stay; a claude-only plugin adds no line.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

sandbox.need_symlinks()
TOP = sandbox.mkdtemp("codex-plugin-skills-")
HOME = os.path.join(TOP, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)  # before importing plasma: HOME-derived constants are computed at import
for _var in ("CLAUDE_PROJECT_DIR", "PLASMA_WRITE_LOG", "CODEX_HOME", "XDG_CONFIG_HOME"):
    os.environ.pop(_var, None)
os.environ.update(sandbox.GIT_ENV)
sys.path.insert(0, sandbox.PLASMA)
from plasma import lib, skills  # noqa: E402

assert lib.HOME == HOME, "plasma/lib.py saw the real HOME"
sandbox.assert_toy_homes(lib, HOME)

failures = []
n_checks = [0]


def check(label, ok, detail=""):
    n_checks[0] += 1
    if not ok:
        failures.append("%s -- %s" % (label, str(detail)[:1000]))


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


# The toy stack: plasma's own skills/ holds `mine` and `extra-b`.
STACK = os.path.join(TOP, "stack")
for n in ("mine", "extra-b"):
    sandbox.make_skill(os.path.join(STACK, "skills"), n)
CFG = os.path.join(STACK, "config", "plasma.json")
write(CFG, json.dumps({"integrations": {"codex": True}, "skill_keep": {"common_skills": []}}))
lib.ROOT = lib.STACK = STACK
lib.SETTINGS = CFG
lib.settings.cache_clear()

PLUGINS = os.path.join(lib.MACHINE, "plugins")


def plugin(name, skill_names, harness=("claude", "codex", "agy"), as_link=True, **manifest):
    """plugins/<name> in the toy machine folder: a link to a real folder elsewhere (as `plasma plugin add` makes it), holding skills/."""
    real = os.path.join(TOP, "real-plugins", name)
    write(os.path.join(real, "plasma-plugin.json"), json.dumps(dict(manifest, **({"harness": list(harness)} if harness else {}))))
    for s in skill_names:
        sandbox.make_skill(os.path.join(real, "skills"), s)
    os.makedirs(PLUGINS, exist_ok=True)
    if as_link:
        os.symlink(real, os.path.join(PLUGINS, name), target_is_directory=True)
    return real


def link_target(plugin_name, skill):
    return os.path.join(PLUGINS, plugin_name, "skills", skill)


def project(tag, plugins=(), own=()):
    p = os.path.join(TOP, "projects", tag)
    for n in own:
        sandbox.make_skill(os.path.join(p, ".claude", "skills"), n)
    os.makedirs(p, exist_ok=True)
    sandbox.git(p, "init", "-q")
    write(os.path.join(p, ".gitignore"), ".agents/\n")
    return p


def prof(p, plugins=(), **keys):
    return dict({"project": os.path.basename(p), "project_path": p, "plugins": list(plugins)}, **keys)


def mirror(p, plugins=(), apply=True, **keys):
    return skills.mirror_for_codex(lib.Ctx(apply, None, False), prof(p, plugins, **keys))


def agents(p):
    d = os.path.join(p, ".agents", "skills")
    return sorted(os.listdir(d)) if os.path.isdir(d) else []


def raw(p, name):
    link = os.path.join(p, ".agents", "skills", name)
    # Windows answers a readlink with its device prefix (backslash backslash ? backslash); the target as made is the text without it
    return os.readlink(link).removeprefix("\\\\?\\") if os.path.islink(link) else None


plugin("apex", ["alpha", "beta", "mine", "_internal"])  # `mine` is also a skill of plasma's own skills/
plugin("other", ["gamma"])
plugin("claude-only", ["delta"], harness=("claude",))
plugin("bare", ["epsilon"], harness=())  # a skills-only plugin: no harness said

# 1. A listed plugin's skills are linked through the plugins home path; the user's own skills/ wins `mine`.
p1 = project("lists-apex")
line = mirror(p1, ["apex"])
check("a listed plugin's skill is linked into .agents/skills", agents(p1) == ["alpha", "beta"], (agents(p1), line))
check("... the link target is the plugins home path (the link, not the real folder)",
      raw(p1, "alpha") == link_target("apex", "alpha") and raw(p1, "beta") == link_target("apex", "beta"),
      (raw(p1, "alpha"), link_target("apex", "alpha")))
check("... and it resolves to the skill's SKILL.md", os.path.isfile(os.path.join(p1, ".agents", "skills", "alpha", "SKILL.md")))
check("a user's own skill (skills/) wins a name the plugin holds", "mine" not in agents(p1) and "mine" in line, (agents(p1), line))
check("the line counts the plugin's skills", "2 skill(s), +2" in line and line.lstrip().startswith("codex sees"), line)
again = mirror(p1, ["apex"])
check("a second apply is already current: it counts the skills and says nothing was created, repointed or removed",
      "(2 skill(s))" in again and not any(m in again for m in (", +", ", ~", ", -", "[dry-run]")), again)
check("a plugin's `_internal` skill is not linked", "_internal" not in agents(p1), agents(p1))

# 2. Negative controls: no plugin listed, or one that is not installed, or one with no skills for Codex.
p2 = project("lists-none")
check("a project that lists no plugin gets none", mirror(p2, []) == "" and agents(p2) == [] and not os.path.exists(os.path.join(p2, ".agents")),
      agents(p2))
p3 = project("lists-missing")
line3 = mirror(p3, ["nope"])
check("a listed plugin that is not installed links nothing and says so in a note, not a `!` (the doctor FAILs for it)",
      agents(p3) == [] and "nope" in line3 and "not installed" in line3 and "!" not in line3, (line3, agents(p3)))
p4 = project("lists-claude-only")
check("a plugin whose harness names neither codex nor agy adds nothing", mirror(p4, ["claude-only"]) == "" and agents(p4) == [], agents(p4))
p5 = project("lists-bare")
mirror(p5, ["bare"])
check("a skills-only plugin (no harness said) is linked", agents(p5) == ["epsilon"], agents(p5))

# 3. The project's own skill wins a name the plugin holds too.
p6 = project("own-wins", own=["alpha"])
mirror(p6, ["apex"])
check("a project's own skill wins a plugin's name (the relative link to .claude/skills stays)",
      raw(p6, "alpha") == skills._agents_link("alpha") and agents(p6) == ["alpha", "beta"], (raw(p6, "alpha"), agents(p6)))

# 4. Two plugins: both linked; a name both hold goes to the first by name.
plugin("zeta", ["gamma", "eta"])
p7 = project("two-plugins")
mirror(p7, ["zeta", "other"])
check("two listed plugins are both linked, the first by name wins a shared name",
      agents(p7) == ["eta", "gamma"] and raw(p7, "gamma") == link_target("other", "gamma"), (agents(p7), raw(p7, "gamma")))

# 5. Unlisting removes the plugin's links and only those; a foreign link, a real folder and the project's own link stay.
p8 = project("unlist", own=["own-s"])
mirror(p8, ["apex", "other"])
foreign_target = os.path.join(TOP, "elsewhere")
sandbox.make_skill(foreign_target, "foreign")
os.symlink(os.path.join(foreign_target, "foreign"), os.path.join(p8, ".agents", "skills", "foreign"), target_is_directory=True)
write(os.path.join(p8, ".agents", "skills", "realdir", "SKILL.md"), "x\n")
# a link that is under the plugins home but not <plugin>/skills/<its own name>: not plasma's
os.symlink(link_target("apex", "beta"), os.path.join(p8, ".agents", "skills", "renamed"), target_is_directory=True)
before = agents(p8)
check("setup: the links are there", {"alpha", "beta", "gamma", "own-s", "foreign", "realdir", "renamed"} <= set(before), before)
dry = mirror(p8, ["apex"], apply=False)
check("a dry-run says what it would remove and removes nothing", "-1" in dry and "[dry-run]" in dry and "gamma" in agents(p8), (dry, agents(p8)))
mirror(p8, ["apex"])
after = agents(p8)
check("an unlisted plugin's links are removed", "gamma" not in after, after)
check("... a listed plugin's links stay", "alpha" in after and "beta" in after, after)
check("... a foreign link, a real folder, a link under another name and the project's own link are left",
      {"foreign", "realdir", "renamed", "own-s"} <= set(after), after)
mirror(p8, [])
after = agents(p8)
check("a project that lists no plugin any more loses them all", "alpha" not in after and "beta" not in after, after)
check("... the rest still stands", {"foreign", "realdir", "renamed", "own-s"} <= set(after), after)

# 6. A link into the plugins home whose plugin was uninstalled (dangling) is pruned once nothing lists it.
p9 = project("uninstalled")
real_gone = plugin("gone", ["omega"])
mirror(p9, ["gone"])
check("setup: a link to a plugin that is installed", agents(p9) == ["omega"], agents(p9))
os.unlink(os.path.join(PLUGINS, "gone"))
mirror(p9, [])
check("a dangling link into the plugins home is removed", agents(p9) == [], agents(p9))

# 7. A dry-run writes nothing.
p10 = project("dry")
line = mirror(p10, ["apex"], apply=False)
check("a dry-run links nothing and says so", "[dry-run]" in line and "+2" in line and not os.path.exists(os.path.join(p10, ".agents")), line)

# 7b. A plugin that is installed and listed but not for Codex and agy (harness: claude) is no refusal, however its manifest fares otherwise:
# a `!` makes the SessionStart sync exit 1 while codex or agy is on, for a plugin that never reaches .agents/skills.
plugin("claude-prod", ["ship2"], harness=("claude",), permissions_file="permissions.json")
write(os.path.join(PLUGINS, "claude-prod", "permissions.json"),
      json.dumps({"schema": 1, "allow": [{"rule": "Bash(git push:*)", "roles": ["r"]}]}))
p18 = project("claude-only-refused")
check("a claude-only plugin that production_error would refuse adds no line at all",
      mirror(p18, ["claude-prod"], production={"commands": ["git push"]}) == "" and agents(p18) == [], agents(p18))

# 7c. A link the user made by hand with the name of a plugin's skill is theirs: it stays, is not repointed, and is named on the line.
p19 = project("hand-link")
os.makedirs(os.path.join(p19, ".agents", "skills"))
mine_target = os.path.join(TOP, "elsewhere", "alpha")
sandbox.make_skill(os.path.join(TOP, "elsewhere"), "alpha")
os.symlink(mine_target, os.path.join(p19, ".agents", "skills", "alpha"), target_is_directory=True)
line19 = mirror(p19, ["apex"])
check("a hand-made link named after a plugin's skill is left alone, not repointed", raw(p19, "alpha") == mine_target, raw(p19, "alpha"))
check("... and named on the line as the user's; the plugin's other skill is linked",
      "alpha" in line19.split("unowned, left alone:")[-1] and "unowned" in line19 and raw(p19, "beta") == link_target("apex", "beta"), line19)
mirror(p19, ["apex"])
check("... a second sync keeps it", raw(p19, "alpha") == mine_target, raw(p19, "alpha"))

# 7d. A plugin renaming `Deploy` to `deploy`: one entry on NTFS and APFS, so the link is not unlinked as stale (forced fold: a case-sensitive host too).
real_ren = plugin("ren", ["Deploy"])
p21 = project("renamed")
host_key, skills._name_key = skills._name_key, str.casefold
mirror(p21, ["ren"])
os.rename(os.path.join(real_ren, "skills", "Deploy"), os.path.join(real_ren, "skills", "tmp-ren"))
os.rename(os.path.join(real_ren, "skills", "tmp-ren"), os.path.join(real_ren, "skills", "deploy"))
mirror(p21, ["ren"])
check("a plugin's skill renamed in case only keeps a link (not pruned until the next sync)",
      [a for a in agents(p21) if a.casefold() == "deploy"] != [], agents(p21))
skills._name_key = host_key

# 8. Ownership is lexical: is_plasma_agents_link knows a link of the plugins home even where its target resolves outside plasma.
check("is_plasma_agents_link: a link to <plugins home>/<plugin>/skills/<name> is plasma's",
      skills.is_plasma_agents_link(os.path.join(p1, ".agents", "skills", "alpha"), "alpha"), raw(p1, "alpha"))

# 9. Foreign links that look a little like a plugin's are left alone (the shape is exactly <plugins>/<plugin>/skills/<own name>).
real_apex = os.path.join(TOP, "real-plugins", "apex")
os.makedirs(os.path.join(real_apex, "skills", "beta", "extra"))
os.makedirs(os.path.join(real_apex, "docs", "beta"))
p11 = project("look-alikes")
os.makedirs(os.path.join(p11, ".agents", "skills"))
too_deep = os.path.join(p11, ".agents", "skills", "beta")  # <plugin>/skills/beta/extra: its name matches, one level too deep
os.symlink(os.path.join(PLUGINS, "apex", "skills", "beta", "extra"), too_deep, target_is_directory=True)
other_folder = os.path.join(p11, ".agents", "skills", "beta2")  # <plugin>/docs/beta2 would be the shape with `docs` for `skills`
os.makedirs(os.path.join(real_apex, "docs", "beta2"))
os.symlink(os.path.join(PLUGINS, "apex", "docs", "beta2"), other_folder, target_is_directory=True)
check("is_plasma_agents_link: <plugin>/skills/<name>/extra is not plasma's", not skills.is_plasma_agents_link(too_deep, "beta"), "")
check("is_plasma_agents_link: <plugin>/docs/<name> is not plasma's", not skills.is_plasma_agents_link(other_folder, "beta2"), "")
mirror(p11, [])
check("a sync leaves both look-alike links alone", {"beta", "beta2"} <= set(agents(p11)), agents(p11))

# 10. A name that differs only in case is one entry on NTFS and APFS: the user's own skill keeps its link, the plugin's loses the name.
# The fold is skills._name_key, this host's own (casefolded on Windows and macOS); forced here so a case-sensitive host runs it too.
check("this host's own _name_key folds case exactly where its file system does (NTFS, APFS)",
      (skills._name_key("Deploy") == skills._name_key("deploy")) == (sys.platform in ("win32", "darwin")),
      (skills._name_key("Deploy"), skills._name_key("deploy")))
plugin("cased", ["deploy", "other-skill"])
p12h = project("case-host", own=["Deploy"])
mirror(p12h, ["cased"])
folds = sys.platform in ("win32", "darwin")
check("on this host's own fold the user's `Deploy` keeps its link, and `deploy` is linked only where the names differ",
      raw(p12h, "Deploy") == skills._agents_link("Deploy") and (("deploy" in agents(p12h)) == (not folds)), (agents(p12h), raw(p12h, "Deploy")))
host_name_key, skills._name_key = skills._name_key, str.casefold
p12 = project("case", own=["Deploy"])
line12 = mirror(p12, ["cased"])
check("a plugin's `deploy` does not take the name of the user's own `Deploy`: it keeps its own link",
      raw(p12, "Deploy") == skills._agents_link("Deploy") and "deploy" not in [a for a in agents(p12) if a != "Deploy"], (agents(p12), raw(p12, "Deploy")))
check("... the case-only clash is named as lost, and the plugin's other skill is linked",
      "deploy" in line12.split("|")[-1] and "other-skill" in agents(p12), line12)
again12 = mirror(p12, ["cased"])
check("... and a second sync flips nothing", "(2 skill(s))" in again12 and not any(m in again12 for m in (", +", ", ~", ", -")), again12)
plugin("c1", ["SHARED"])
plugin("c2", ["Shared"])
plugin("c3", ["shared"])
p13 = project("case2b")
mirror(p13, ["c1", "c2", "c3"])
check("... two plugins' names that differ only in case: one link, the first plugin's", agents(p13) == ["SHARED"] and raw(p13, "SHARED") == link_target("c1", "SHARED"), (agents(p13), raw(p13, "SHARED")))
skills._name_key = host_name_key

# 11. A listed plugin that load() or production_error() refuses: said with a `!`, and the links it already has stay.
plugin("prod", ["ship"], permissions_file="permissions.json")
write(os.path.join(PLUGINS, "prod", "permissions.json"),
      json.dumps({"schema": 1, "allow": [{"rule": "Bash(git push:*)", "roles": ["r"]}]}))
p14 = project("prod-ok")
mirror(p14, ["prod"])
check("setup: a plugin whose permissions file overlaps no production command is linked", agents(p14) == ["ship"], agents(p14))
refused = mirror(p14, ["prod"], production={"commands": ["git push"]})
check("a listed plugin production_error refuses: `!` names it and the reason", "!" in refused and "prod" in refused and "production command" in refused, refused)
check("... its existing links are not pruned that run", agents(p14) == ["ship"], agents(p14))
p15 = project("prod-fresh")
refused = mirror(p15, ["prod"], production={"commands": ["git push"]})
check("... and a project with no links yet gets none", agents(p15) == [] and "!" in refused, (agents(p15), refused))
check("... an installed plugin with a codex or agy harness is the `!` case: the line starts with `!` and names the plugin",
      refused.lstrip().startswith("!") and "prod" in refused, refused)
mirror(p14, [])
check("... unlisted, the plugin's links go as usual", agents(p14) == [], agents(p14))
p16 = project("broken")
plugin("brk", ["keepme"])
mirror(p16, ["brk"])
write(os.path.join(PLUGINS, "brk", "plasma-plugin.json"), "{ not json")
refused = mirror(p16, ["brk"])
check("a listed plugin load() refuses: `!` names it and the reason", "!" in refused and "brk" in refused and "not valid JSON" in refused, refused)
check("... its links stay while the manifest is broken", agents(p16) == ["keepme"], agents(p16))
write(os.path.join(PLUGINS, "brk", "plasma-plugin.json"), "{}")
check("... and a repaired manifest is quiet again", "!" not in mirror(p16, ["brk"]), agents(p16))
p20 = project("went-missing")
plugin("vanish", ["fleeting"])
mirror(p20, ["vanish"])
os.unlink(os.path.join(PLUGINS, "vanish"))
gone = mirror(p20, ["vanish"])
check("a listed plugin that went missing: a note and no `!`", "vanish" in gone and "not installed" in gone and "!" not in gone, gone)
check("... its links are kept that run", agents(p20) == ["fleeting"], agents(p20))
mirror(p20, [])
check("... and removed once it is no longer listed", agents(p20) == [], agents(p20))
p17 = project("broken-other", own=["own-s"])
mirror(p17, ["other"])
write(os.path.join(PLUGINS, "brk", "plasma-plugin.json"), "{ not json")
mirror(p17, ["brk"])
check("... a broken plugin keeps only its own links: another plugin's, unlisted, are removed", "gamma" not in agents(p17), agents(p17))

print("test_codex_plugin_skills: %d checks, %d failures" % (n_checks[0], len(failures)))
for f in failures:
    print("FAIL", f)
sandbox.cleanup(bool(failures))
sys.exit(1 if failures else 0)
