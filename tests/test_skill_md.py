#!/usr/bin/env python3
"""A skill is a folder with a SKILL.md: skills.skill_dirs counts only those, and configure.installed_skills
calls it instead of walking ~/.claude/skills on its own.

Claude Code writes its own bucket `~/.claude/skills/synced/` (a folder of skills, with no SKILL.md of its own),
so the walk that counted every folder wrote `"synced": "off"` into each project's settings.local.json, a skill
that does not exist, and offered it to `forge configure` as a skill a project could keep.

Red on master (3240207, run in a toy HOME holding `real` and `real-link` with a SKILL.md, `synced` and `empty`
without one, and the dot folder `.hidden`; configure.installed_skills there walked the folders itself and so also listed '.hidden'):
  FAIL skill_dirs counted the folders without a SKILL.md: ['empty', 'real', 'real-link', 'synced']
  FAIL global_skills counted the folders without a SKILL.md: ['empty', 'real', 'real-link', 'synced']
  FAIL configure.installed_skills counted the folders without a SKILL.md: ['.hidden', 'empty', 'real', 'real-link', 'synced']
  FAIL a project's skill folders: ['own', 'not-a-skill']
  FAIL a project's skillOverrides switched off a folder that is no skill: ['empty', 'real', 'real-link', 'synced']
  5 failure(s) over 6 checks (exit 1)
scripts/sync/test_sync_skill_keep.py holds the same rule for sync_skill_keep.py (a bare folder and a dot folder named in
common_skills are refused), so `forge config` and the script agree.
Negative controls: the folders with a SKILL.md (a real folder, and a link to one, which is what relink_skills
makes) are still counted, so a fix that counted nothing fails the same checks; a project's own
.claude/skills/<name>/SKILL.md stays on, and a project folder without a SKILL.md is no project skill.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("skill-md-test-")
HOME = os.path.join(TOY, "home")
sandbox.set_home(HOME)  # before the import: HOME-derived constants are computed there
for var in ("CLAUDE_PROJECT_DIR", "FORGE_WRITE_LOG", "XDG_CONFIG_HOME"):
    os.environ.pop(var, None)
os.environ.update(sandbox.GIT_ENV)
sys.argv = sys.argv[:1]
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from forge import configure, lib, skills  # noqa: E402

assert lib.HOME == HOME, "forge/lib.py saw the real HOME"
sandbox.assert_toy_homes(lib, HOME)
lib.PROJECTS = os.path.join(TOY, "projects")  # read at call time by lib.projects()
os.makedirs(lib.PROJECTS)
lib.SETTINGS = os.path.join(TOY, "forge.json")  # lib.projects() reads the skill_keep table: the toy has an empty one
with open(lib.SETTINGS, "w", encoding="utf-8", newline="\n") as _fh:
    _fh.write("{}\n")
CTX = lib.context([])._replace(apply=True)

failures = []
n_checks = 0


def check(ok, msg):
    global n_checks
    n_checks += 1
    if not ok:
        failures.append(msg)


def skill(parent, name, with_md=True):
    d = os.path.join(parent, name)
    os.makedirs(d)
    if with_md:
        with open(os.path.join(d, "SKILL.md"), "w") as f:
            f.write("---\nname: %s\n---\n" % name)
    return d


GLOBAL = os.path.join(HOME, ".claude", "skills")
os.makedirs(GLOBAL)
skill(GLOBAL, "real")
os.makedirs(os.path.join(TOY, "forge-skills"))
target = skill(os.path.join(TOY, "forge-skills"), "linked-target")
try:
    os.symlink(target, os.path.join(GLOBAL, "real-link"), target_is_directory=True)
except OSError:
    skill(GLOBAL, "real-link")  # a platform with no symlink right: a second real folder says the same
skill(GLOBAL, "synced", with_md=False)    # Claude Code's own bucket
skill(GLOBAL, "empty", with_md=False)
skill(GLOBAL, ".hidden")                  # a dot folder was never a skill

WANT = ["real", "real-link"]
check(sorted(skills.skill_dirs(GLOBAL)) == WANT,
      "skill_dirs counted the folders without a SKILL.md: %r" % sorted(skills.skill_dirs(GLOBAL)))
check(sorted(skills.global_skills()) == WANT,
      "global_skills counted the folders without a SKILL.md: %r" % sorted(skills.global_skills()))
check(sorted(configure.installed_skills()) == WANT,
      "configure.installed_skills counted the folders without a SKILL.md: %r" % sorted(configure.installed_skills()))
check(skills.skill_dirs(os.path.join(TOY, "nowhere")) == [], "a missing directory is no skills")

PP = os.path.join(TOY, "proj")
os.makedirs(PP)
sandbox.git(PP, "init", "-q")
skill(os.path.join(PP, ".claude", "skills"), "own")
skill(os.path.join(PP, ".claude", "skills"), "not-a-skill", with_md=False)
check(skills.skill_dirs(os.path.join(PP, ".claude", "skills")) == ["own"],
      "a project's skill folders: %r" % skills.skill_dirs(os.path.join(PP, ".claude", "skills")))

prof = {"project_path": PP, "skills_keep": []}
with open(os.path.join(lib.PROJECTS, "proj.claude.json"), "w") as f:
    json.dump(prof, f)
assert skills.write_settings_local(CTX, prof), "write_settings_local wrote nothing"
with open(os.path.join(PP, ".claude", "settings.local.json")) as f:
    off = sorted(k for k, v in (json.load(f).get("skillOverrides") or {}).items() if v == "off")
check(off == WANT, "a project's skillOverrides switched off a folder that is no skill: %r" % off)

for msg in failures:
    print("FAIL", msg)
print("%d failure(s) over %d checks" % (len(failures), n_checks))
sandbox.cleanup(failures)
sys.exit(1 if failures else 0)
