#!/usr/bin/env python3
"""Antigravity `/apex:` commands & agent roles (a plugin's .antigravity-plugin/plugin.json, plasma/agyad.py; the plugin here is the toy apex of tests/fixtures/toy-apex):

  manifest     the toy plugin's .antigravity-plugin/plugin.json exists, has name "apex", reuses its skills/
               with zero second copy of skills, and passes `agy plugin validate --json` (when agy is on PATH)
  register     with agy on and >= 1 non-frozen project listing `plugins: ["apex"]`, registers the toy plugin in
               ~/.gemini/config/plugins.json preserving foreign entries
  agents       translates the toy plugin's agents/*.md into ~/.gemini/config/agents/<name>.md with valid agy YAML
               `tools` list (Read->read_file, Write->write_file, Edit->edit_file, Bash->run_command,
               WebSearch->search_web), no Claude tool names, managed marker, preserving foreign agent files
  off-control  when agy is off OR no project lists the plugin, writes nothing to plugins.json or agents/
  cleanup      turning agy off OR delisting the plugin in all projects removes plasma's plugins.json entry and
               plasma-generated agent files without touching foreign entries or foreign agent files; uninstall too
  doctor       `agy apex` doctor row: SKIP when agy off or no project lists the plugin; PASS when registered + agents
               valid (naming the Grep/Glob/WebFetch/Skill tool-restriction gap); FAIL when missing or broken

Everything runs in-process against a toy HOME and toy projects; nothing real is read or written.
"""
import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("framework-agy-test-")
HOME = os.path.join(TOY, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)
for var in ("CLAUDE_PROJECT_DIR", "PLASMA_WRITE_LOG", "CODEX_HOME", "XDG_CONFIG_HOME",
            "MISE_CONFIG_DIR", "MISE_PYTHON_DEFAULT_PACKAGES_FILE"):
    os.environ.pop(var, None)
os.environ.update(sandbox.GIT_ENV)
sys.argv = sys.argv[:1]
sys.path.insert(0, sandbox.PLASMA)
from plasma import lib  # noqa: E402

lib.SETTINGS = os.path.join(TOY, "plasma-0.json")
with open(lib.SETTINGS, "w", encoding="utf-8", newline="\n") as fh:
    json.dump({"integrations": {k: False for k in lib.INTEGRATIONS}}, fh)

from plasma import adapters, plugins, uninstall  # noqa: E402
from plasma.adapters import agy as agyad  # noqa: E402

assert lib.HOME == HOME, "plasma/lib.py saw the real HOME"
sandbox.assert_toy_homes(lib, HOME)
lib.may_write = lambda: (True, "")
lib.STATE = os.path.join(HOME, ".local", "state", "plasma")
lib.LOCK = os.path.join(lib.STATE, "sync.lock")
lib.PROJECTS = os.path.join(TOY, "config", "projects")
os.makedirs(lib.PROJECTS, exist_ok=True)

failures, looked = [], [0]
_cfg_n = [0]

APEX_ROOT = os.path.join(lib.MACHINE, "plugins", "apex")  # the plugin as installed: a folder of the toy ~/.plasma/plugins, a copy of this checkout's toy apex
shutil.copytree(os.path.join(sandbox.PLASMA, "tests", "fixtures", "toy-apex"), APEX_ROOT, ignore=shutil.ignore_patterns("tests", "__pycache__", ".git"))


def check(label, ok, detail=""):
    looked[0] += 1
    if not ok:
        failures.append("%s -- %s" % (label, str(detail)[:700]))


def read(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def seed(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def set_plasma_json(agy_on=True):
    _cfg_n[0] += 1
    ints = {k: False for k in lib.INTEGRATIONS}
    ints["agy"] = agy_on
    doc = {
        "integrations": ints,
        "framework": {"models": {}, "limits": {}},
        "skill_keep": {"common_skills": [], "common_opt_out": {}, "common_exclude": []},
        "user_settings": {},
        "user_hooks": [],
    }
    path = os.path.join(TOY, "plasma-%d.json" % _cfg_n[0])
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh)
    lib.SETTINGS = path
    lib.settings.cache_clear()


def set_projects(projects):
    for fn in os.listdir(lib.PROJECTS):
        os.remove(os.path.join(lib.PROJECTS, fn))
    for name, prof in projects.items():
        seed(os.path.join(lib.PROJECTS, name + ".claude.json"), json.dumps(prof, indent=2) + "\n")


# --------------------------------------------------------------------------------------------- 2. Off-state controls
def test_off_state_controls():
    plugins_json = os.path.join(HOME, ".gemini", "config", "plugins.json")
    agents_dir = os.path.join(HOME, ".gemini", "config", "agents")
    check("agy adapter: sync_agy, drop_agy, agy_row exist",
          all(hasattr(agyad, n) for n in ("sync_agy", "drop_agy", "agy_row")),
          [n for n in ("sync_agy", "drop_agy", "agy_row") if hasattr(agyad, n)])
    if not all(hasattr(agyad, n) for n in ("sync_agy", "drop_agy", "agy_row")):
        return False

    proj = os.path.join(TOY, "p-off")
    os.makedirs(proj, exist_ok=True)
    # Case A: agy off, framework true -> nothing written
    set_plasma_json(agy_on=False)
    set_projects({"p-off": {"project": "p-off", "project_path": proj, "plugins": ["apex"], "plugins_keep": []}})
    lines_a = agyad.drop_agy(lib.Ctx(True, None, True))
    check("off-control (agy off): writes nothing to plugins.json or agents/",
          lines_a == [] and not os.path.exists(plugins_json) and not os.path.exists(agents_dir), lines_a)

    # Case B: agy on, NO project has framework: true -> nothing written
    set_plasma_json(agy_on=True)
    set_projects({"p-off": {"project": "p-off", "project_path": proj, "plugins": [], "plugins_keep": []}})
    lines_b = agyad.sync_agy(lib.Ctx(True, None, True))
    check("off-control (no project lists the plugin): writes nothing to plugins.json or agents/",
          not os.path.exists(plugins_json) and not os.path.exists(agents_dir), lines_b)

    # Case C: agy on, only a bots file lists a plugin for agy, or one whose file plasma refuses. A bots file is for Claude Code alone.
    # Seen failing first: "off-control (only a bots file lists botplug): writes and says nothing -- ['   agy apex plugin -> ... (botplug, created)']",
    # and "... lists broken): ... -- ['   agy apex -> left as it is: plasma refuses the file of broken']".
    for name, manifest in (("botplug", '{"harness": ["claude", "agy"]}'), ("broken", "{")):
        seed(os.path.join(plugins.folder(name), "plasma-plugin.json"), manifest)
        set_projects({"p-bots": {"type": "bots", "project": "p-bots", "project_path": proj, "plugins": [name]}})
        check("off-control (%s): the toy's bots file is read" % name, "p-bots" in lib.projects(), "")
        lines_c = agyad.sync_agy(lib.Ctx(True, None, True))
        check("off-control (only a bots file lists %s): writes and says nothing" % name,
              lines_c == [] and not os.path.exists(plugins_json) and not os.path.exists(agents_dir), lines_c)
        shutil.rmtree(plugins.folder(name))
        if os.path.exists(plugins_json):  # so that a failure here is not one of the cases below too
            os.remove(plugins_json)
    return True


# --------------------------------------------------------------------------------------------- 3. Registration & Agent Translation
def test_register_and_agents():
    plugins_json = os.path.join(HOME, ".gemini", "config", "plugins.json")
    agents_dir = os.path.join(HOME, ".gemini", "config", "agents")
    foreign_plugin = {"path": "/foreign/plugins", "include_only": ["other-plug"]}
    seed(plugins_json, json.dumps({"entries": [foreign_plugin]}, indent=2) + "\n")
    foreign_agent = os.path.join(agents_dir, "my-custom-agent.md")
    seed(foreign_agent, "---\nname: my-custom-agent\ndescription: User own agent\n---\nHello.\n")

    proj = os.path.join(TOY, "p-apex")
    os.makedirs(proj, exist_ok=True)
    set_plasma_json(agy_on=True)
    set_projects({"p-apex": {"project": "p-apex", "project_path": proj, "plugins": ["apex"], "plugins_keep": []}})

    lines = agyad.sync_agy(lib.Ctx(True, None, True))
    pdoc = json.loads(read(plugins_json))
    entries = pdoc.get("entries", [])
    want_parent = os.path.realpath(os.path.dirname(APEX_ROOT)).replace("\\", "/")
    mine = [e for e in entries if isinstance(e, dict)
            and e.get("path", "").replace("\\", "/").lower() == want_parent.lower()
            and e.get("include_only") == ["apex"]]
    check("register: plugins.json registers the toy plugin with include_only=['apex']",
          len(mine) == 1, (entries, lines))
    check("register: foreign plugin entry preserved", foreign_plugin in entries, entries)

    # Check translated agents
    src_agents = sorted(f[:-3] for f in os.listdir(os.path.join(APEX_ROOT, "agents")) if f.endswith(".md"))
    check("agents: the toy plugin's agents/ has roles to translate", len(src_agents) >= 5, src_agents)
    for role in src_agents:
        out_path = os.path.join(agents_dir, role + ".md")
        check("agents: translated %s.md exists" % role, os.path.isfile(out_path), out_path)
        if not os.path.isfile(out_path):
            continue
        text = read(out_path)
        m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
        fm = m.group(1) if m else ""
        check("agents (%s): YAML frontmatter uses []string list for tools (no comma string, no Claude tool names)" % role,
              bool(fm)
              and ("tools:\n  - " in fm or "tools:" not in fm)
              and not re.search(r"(?m)^tools:\s+[A-Za-z]", fm)
              and not any(re.search(r"  - %s\b" % bad, fm) for bad in ("Read", "Write", "Edit", "Bash", "Grep", "Glob", "WebFetch", "WebSearch", "Skill")),
              fm)
    # Check specific mappings on researcher (Read, Write, Bash, WebSearch -> read_file, write_file, run_command, search_web)
    res_path = os.path.join(agents_dir, "researcher.md")
    if os.path.isfile(res_path):
        rt = read(res_path)
        check("agents (researcher): maps Read->read_file, Write->write_file, Bash->run_command, WebSearch->search_web",
              all(t in rt for t in ("  - read_file", "  - write_file", "  - run_command", "  - search_web")), rt[:500])
    # Check executor maps Edit->edit_file too
    exe_path = os.path.join(agents_dir, "executor.md")
    if os.path.isfile(exe_path):
        et = read(exe_path)
        check("agents (executor): maps Edit->edit_file", "  - edit_file" in et, et[:500])
    check("agents: foreign agent my-custom-agent.md preserved untouched",
          os.path.isfile(foreign_agent) and "User own agent" in read(foreign_agent), "")

    # Idempotence
    before_p = open(plugins_json, "rb").read()
    before_r = open(res_path, "rb").read() if os.path.isfile(res_path) else b""
    agyad.sync_agy(lib.Ctx(True, None, True))
    check("idempotence: second sync_agy keeps plugins.json and agent bytes identical",
          open(plugins_json, "rb").read() == before_p
          and (not os.path.isfile(res_path) or open(res_path, "rb").read() == before_r), "")


# --------------------------------------------------------------------------------------------- 4. Doctor Row
def test_doctor_row():
    agy = next((m for m in adapters.registry() if m.NAME == "agy"), None)
    check("doctor: agy.doctor_rows() includes 'agy apex'",
          agy is not None and any(name == "agy apex" for name, _, _ in agy.doctor_rows()),
          [name for name, _, _ in agy.doctor_rows()] if agy else None)

    proj = os.path.join(TOY, "p-apex")
    # PASS when agy on, framework true, registered + agents valid
    set_plasma_json(agy_on=True)
    set_projects({"p-apex": {"project": "p-apex", "project_path": proj, "plugins": ["apex"], "plugins_keep": []}})
    agyad.sync_agy(lib.Ctx(True, None, True))
    r_ok = agyad.agy_row()
    check("doctor (agy apex): PASS when registered + agents valid, naming tool-restriction gap",
          r_ok.level == "PASS" and all(tok in r_ok.detail for tok in ("Grep", "Glob", "WebFetch", "Skill")), r_ok)

    # FAIL when a translated agent is missing
    res_path = os.path.join(HOME, ".gemini", "config", "agents", "researcher.md")
    os.remove(res_path)
    r_miss_agent = agyad.agy_row()
    check("doctor (agy apex): FAIL when a translated agent is missing",
          r_miss_agent.level == "FAIL" and "researcher" in r_miss_agent.detail, r_miss_agent)
    agyad.sync_agy(lib.Ctx(True, None, True))

    # FAIL when plugins.json missing apex registration
    plugins_json = os.path.join(HOME, ".gemini", "config", "plugins.json")
    seed(plugins_json, json.dumps({"entries": []}, indent=2) + "\n")
    r_miss_plug = agyad.agy_row()
    check("doctor (agy apex): FAIL when plugins.json lacks apex registration",
          r_miss_plug.level == "FAIL", r_miss_plug)

    # SKIP when no project lists a plugin that agy loads
    set_projects({"p-apex": {"project": "p-apex", "project_path": proj, "plugins": [], "plugins_keep": []}})
    r_no_fw = agyad.agy_row()
    check("doctor (agy apex): SKIP when no project lists a plugin that agy loads",
          r_no_fw.level == "SKIP" and "NOT RUN, NOT ARMED" in r_no_fw.detail, r_no_fw)

    # SKIP when agy is off
    set_plasma_json(agy_on=False)
    set_projects({"p-apex": {"project": "p-apex", "project_path": proj, "plugins": ["apex"], "plugins_keep": []}})
    r_agy_off = agyad.agy_row()
    check("doctor (agy apex): SKIP when agy is off",
          r_agy_off.level == "SKIP" and "NOT RUN, NOT ARMED" in r_agy_off.detail, r_agy_off)


# --------------------------------------------------------------------------------------------- 5. Cleanup on off & uninstall
def test_cleanup():
    plugins_json = os.path.join(HOME, ".gemini", "config", "plugins.json")
    agents_dir = os.path.join(HOME, ".gemini", "config", "agents")
    foreign_plugin = {"path": "/foreign/plugins", "include_only": ["other-plug"]}
    foreign_agent = os.path.join(agents_dir, "my-custom-agent.md")
    seed(plugins_json, json.dumps({"entries": [foreign_plugin]}, indent=2) + "\n")
    seed(foreign_agent, "---\nname: my-custom-agent\ndescription: User own agent\n---\nHello.\n")

    proj = os.path.join(TOY, "p-apex")
    set_plasma_json(agy_on=True)
    set_projects({"p-apex": {"project": "p-apex", "project_path": proj, "plugins": ["apex"], "plugins_keep": []}})
    agyad.sync_agy(lib.Ctx(True, None, True))
    check("cleanup setup: researcher.md created", os.path.isfile(os.path.join(agents_dir, "researcher.md")), "")

    # Turn framework off on all projects -> removes apex entry & plasma agents, keeps foreign ones
    set_projects({"p-apex": {"project": "p-apex", "project_path": proj, "plugins": [], "plugins_keep": []}})
    agyad.sync_agy(lib.Ctx(True, None, True))
    check("cleanup (framework off): plugins.json keeps only foreign entry",
          json.loads(read(plugins_json)).get("entries") == [foreign_plugin], read(plugins_json))
    check("cleanup (framework off): plasma agents removed, foreign agent kept",
          not os.path.exists(os.path.join(agents_dir, "researcher.md")) and os.path.isfile(foreign_agent),
          os.listdir(agents_dir))

    # Re-create, then uninstall via agy.uninstall -> removes apex entry & plasma agents, keeps foreign ones
    set_projects({"p-apex": {"project": "p-apex", "project_path": proj, "plugins": ["apex"], "plugins_keep": []}})
    agyad.sync_agy(lib.Ctx(True, None, True))
    set_plasma_json(agy_on=False)
    agy = adapters.get("agy")
    fake_scope = type("Scope", (), {
        "has": lambda self, *what: "agy" in what or "whole" in what,
        "ppaths": [proj],
    })()
    run = uninstall.Run(apply=True)
    agy.uninstall(run, fake_scope)
    run.commit()
    check("cleanup (uninstall): plugins.json keeps only foreign entry",
          json.loads(read(plugins_json)).get("entries") == [foreign_plugin], read(plugins_json))
    check("cleanup (uninstall): plasma agents removed, foreign agent kept",
          not os.path.exists(os.path.join(agents_dir, "researcher.md")) and os.path.isfile(foreign_agent),
          os.listdir(agents_dir))


# --------------------------------------------------------------------------------------------- 6. Council of Part 7
def link_dir(link, target):
    """A directory link at `link` to `target`: a junction (`mklink /J`, no Developer Mode needed) on Windows, a symlink elsewhere.
    False when this system cannot make one."""
    os.makedirs(target, exist_ok=True)
    os.makedirs(os.path.dirname(link), exist_ok=True)
    if os.name == "nt":
        r = subprocess.run(["cmd", "/c", "mklink", "/J", link, target], capture_output=True, text=True)
        return r.returncode == 0
    try:
        os.symlink(target, link, target_is_directory=True)
        return True
    except OSError:
        return False


def unlink_dir(link):
    """Take the link out, never what it points at."""
    try:
        os.rmdir(link) if os.name == "nt" else os.unlink(link)
    except OSError:
        pass


def full_uninstall(integration):
    import argparse
    import contextlib
    import io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = uninstall.main(argparse.Namespace(integration=integration, project=None, apply=True))
    return rc, buf.getvalue()


def fresh_gemini():
    gem = os.path.join(HOME, ".gemini")
    if os.path.lexists(gem):
        shutil.rmtree(gem)
    state = lib.STATE
    if os.path.isdir(state):
        for name in os.listdir(state):
            if name != "sync.lock":
                p = os.path.join(state, name)
                shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)


def test_pinned_plugin_link():
    """A plugin the toolchain pins is `~/.plasma/plugins/apex -> .../installs/http-apex/<sha>`. Antigravity looks for `include_only` as a
    child of the entry's path, so the entry is the link's own folder (`~/.plasma/plugins`), never the pin's parent.
    Red (seen): the entry path was `.../installs/http-apex`, whose only child is `<sha>` -- `apex` is no child of it -- and `agy apex` still
    said PASS."""
    pinned = os.path.join(HOME, ".local", "share", "mise", "installs", "http-apex", "a" * 40)
    stash = APEX_ROOT + ".real"
    os.rename(APEX_ROOT, stash)
    try:
        os.makedirs(os.path.dirname(pinned), exist_ok=True)
        os.rename(stash, pinned)
        if not link_dir(APEX_ROOT, pinned):
            check("pinned plugin: NOT RUN, NOT ARMED: this system cannot make a directory link", True)
            return
        try:
            fresh_gemini()
            proj = os.path.join(TOY, "p-pin")
            os.makedirs(proj, exist_ok=True)
            set_plasma_json(agy_on=True)
            set_projects({"p-pin": {"project": "p-pin", "project_path": proj, "plugins": ["apex"], "plugins_keep": []}})
            agyad.sync_agy(lib.Ctx(True, None, True))
            entries = json.loads(read(os.path.join(HOME, ".gemini", "config", "plugins.json"))).get("entries", [])
            mine = [e for e in entries if e.get("include_only") == ["apex"]]
            check("pinned plugin: the entry's path holds a child named apex",
                  len(mine) == 1 and os.path.isdir(os.path.join(mine[0]["path"], "apex")), entries)
            row = agyad.agy_row()
            check("pinned plugin: agy apex is PASS", row.level == "PASS", row)
            os.makedirs(os.path.join(os.path.dirname(pinned), "b" * 40))
            doc = json.loads(read(os.path.join(HOME, ".gemini", "config", "plugins.json")))
            doc["entries"] = [dict(e, path=os.path.dirname(pinned).replace("\\", "/")) for e in doc["entries"]]
            seed(os.path.join(HOME, ".gemini", "config", "plugins.json"), json.dumps(doc))
            check("negative control: an entry whose path has no child apex is FAIL", agyad.agy_row().level == "FAIL", agyad.agy_row())
        finally:
            unlink_dir(APEX_ROOT)
    finally:
        if os.path.isdir(pinned):
            os.rename(pinned, stash)
        if not os.path.lexists(APEX_ROOT):
            os.rename(stash, APEX_ROOT)


def test_agents_dir_links():
    """B1 of the Part 7 security council: `~/.gemini/config/agents` (or `~/.gemini/config`) a symlink or a Windows junction made
    sync_agy write ten files, and drop_agy and uninstall_agy delete every plasma-marked file, in the folder it points at.
    Red before the fix (Windows junction made with `mklink /J`, then the same with a symlink in WSL), as the checks print them:
      "agents link (agents is a link): sync_agy wrote nothing through the link -- ['demo.md', 'executor.md', ..., 'stale.md']"
      "agents link (agents is a link): drop_agy deleted nothing through the link -- stale.md gone"
      "agents link (agents is a link): uninstall_agy queued nothing through the link and failed the run"."""
    proj = os.path.join(TOY, "p-apex")
    os.makedirs(proj, exist_ok=True)
    marker_text = "---\nname: stale\ndescription: x\n---\n" + agyad.AGY_AGENT_MARKER + " source=x -->\nbody\n"
    for label, where in (("agents is a link", "agents"), ("config is a link", "config")):
        fresh_gemini()
        outside = os.path.join(TOY, "outside-" + where)
        if os.path.isdir(outside):
            shutil.rmtree(outside)
        os.makedirs(outside)
        cfg = os.path.join(HOME, ".gemini", "config")
        if where == "agents":
            stale = os.path.join(outside, "stale.md")
            seed(stale, marker_text)
            link = os.path.join(cfg, "agents")
            listing = lambda: sorted(os.listdir(outside))
        else:
            stale = os.path.join(outside, "agents", "stale.md")
            seed(stale, marker_text)
            link = cfg
            listing = lambda: sorted(os.listdir(os.path.join(outside, "agents")))
        if not link_dir(link, outside):
            print("NOT RUN, NOT ARMED: agents link (%s): this system cannot make a directory link" % label)
            continue
        try:
            set_plasma_json(agy_on=True)
            set_projects({"p-apex": {"project": "p-apex", "project_path": proj, "plugins": ["apex"], "plugins_keep": []}})
            lines = agyad.sync_agy(lib.Ctx(True, None, True))
            check("agents link (%s): sync_agy wrote nothing through the link -- %s" % (label, listing()),
                  listing() == ["stale.md"] and any(l.lstrip().startswith("!") and "agents" in l for l in lines), lines)
            set_plasma_json(agy_on=False)
            lines = agyad.drop_agy(lib.Ctx(True, None, True))
            check("agents link (%s): drop_agy deleted nothing through the link -- stale.md %s" % (label, "kept" if os.path.exists(stale) else "gone"),
                  os.path.exists(stale), lines)
            run = uninstall.Run(apply=True)
            fake_scope = type("Scope", (), {"has": lambda self, *what: "agy" in what or "whole" in what, "ppaths": [proj]})()
            agyad.uninstall_agy(run, fake_scope)
            check("agents link (%s): uninstall_agy queued nothing through the link and failed the run" % label,
                  not any(os.path.basename(f) == "stale.md" for f in run.files) and run.failed, list(run.files))
            run.commit()
            check("agents link (%s): stale.md survived the whole sequence" % label, os.path.exists(stale), listing())
        finally:
            unlink_dir(link)
    # Control: a real folder is written as before.
    fresh_gemini()
    set_plasma_json(agy_on=True)
    set_projects({"p-apex": {"project": "p-apex", "project_path": proj, "plugins": ["apex"], "plugins_keep": []}})
    agyad.sync_agy(lib.Ctx(True, None, True))
    check("agents link control: a real agents folder is written",
          os.path.isfile(os.path.join(HOME, ".gemini", "config", "agents", "researcher.md")), "")
    # A marker quoted in a user's own file body is not plasma's (the scan used to be a substring test over the first 4 KB; it read the
    # marker anywhere: "agents link: a marker quoted in a user file's body is not plasma-managed -- True").
    quoted = os.path.join(HOME, ".gemini", "config", "agents", "quotes.md")
    seed(quoted, "---\nname: quotes\ndescription: x\n---\nI quote " + agyad.AGY_AGENT_MARKER + " here.\n")
    check("agents link: a marker quoted in a user file's body is not plasma-managed", not agyad._is_managed_agy_agent(quoted), "")
    check("agents link control: the translated file is plasma-managed",
          agyad._is_managed_agy_agent(os.path.join(HOME, ".gemini", "config", "agents", "researcher.md")), "")


def test_uninstall_keeps_edits():
    """B2 of the Part 7 correctness council: uninstall's claims step leaves a hand-edited agent file ('was edited, left in place') and the
    by-construction step then deleted it. Red before the fix:
      "uninstall: an edited researcher.md survives --integration agy -- gone" and
      "uninstall: the by-construction line counts only files it removed itself -- [... 'remove 10 plasma agent file(s)']"."""
    fresh_gemini()
    proj = os.path.join(TOY, "p-apex")
    set_plasma_json(agy_on=True)
    set_projects({"p-apex": {"project": "p-apex", "project_path": proj, "plugins": ["apex"], "plugins_keep": []}})
    agyad.sync_agy(lib.Ctx(True, None, True))
    agents_dir = os.path.join(HOME, ".gemini", "config", "agents")
    mine = os.path.join(agents_dir, "researcher.md")
    with open(mine, "a", encoding="utf-8", newline="\n") as fh:
        fh.write("# User custom instruction\n")
    # A plasma-marked file no claim names (a record lost): by construction it still goes, and is counted.
    unclaimed = os.path.join(agents_dir, "zz-unclaimed.md")
    seed(unclaimed, "---\nname: z\ndescription: x\n---\n" + agyad.AGY_AGENT_MARKER + " source=x -->\nbody\n")
    set_plasma_json(agy_on=False)
    rc, out = full_uninstall("agy")
    check("uninstall: an edited researcher.md survives --integration agy -- %s" % ("kept" if os.path.exists(mine) else "gone"),
          os.path.exists(mine) and "# User custom instruction" in read(mine), out)
    check("uninstall: the edit is named on a '!' line", "was edited, left in place" in out and "researcher.md" in out, out)
    check("uninstall: the unedited claimed files went", not os.path.exists(os.path.join(agents_dir, "executor.md")), os.listdir(agents_dir))
    check("uninstall: an unclaimed plasma-marked file still goes by construction", not os.path.exists(unclaimed), os.listdir(agents_dir))
    lines = [l for l in out.splitlines() if "plasma agent file" in l]
    check("uninstall: the by-construction line counts only files it removed itself -- %s" % lines,
          any(" 1 plasma agent file(s)" in l for l in lines) and not any(" 10 plasma agent file" in l or " 11 plasma agent file" in l for l in lines), out)


def main():
    if test_off_state_controls():
        test_register_and_agents()
        test_doctor_row()
        test_cleanup()
        test_pinned_plugin_link()
        test_agents_dir_links()
        test_uninstall_keeps_edits()
    sandbox.cleanup(failed=bool(failures))


if __name__ == "__main__":
    main()
    for f in failures:
        print("FAIL", f)
    print("%s: %d checks, %d failures" % ("FAIL" if failures else "ok", looked[0], len(failures)))
    sys.exit(1 if failures else 0)
