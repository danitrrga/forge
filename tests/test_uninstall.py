#!/usr/bin/env python3
"""`plasma uninstall` (plasma/uninstall.py) and the doctor's `owned` row over every claim kind.

Each world is W/plasma (an engine copy plus tests/fixtures/config, one toy skill, one project `app`), W/home
and W/projects/app (a repository with a .gitignore line and a CLAUDE.md of its own), side by side, the shape
lib.may_write allows a toy HOME to write. Codex and codex_harness are on, GSD is off;
systemctl is a logging stub. `plasma sync --all --apply` builds what plasma writes, and then, by hand: a user
hook in ~/.claude/settings.json, a user allow rule and an edited env in app's settings.local.json; the
.gitignore line `node_modules/` and ~/.claude/settings.json.bak were there before the sync. Nothing real is
read or written, and no secret exists in the world.

Assertions:
  the doctor row: PASS over a record holding .gitignore lines, a config.toml, a link and .bak files; WARN
  naming settings.local.json ["env"] (never its value) after the hand edit;
  a dry-run changes no byte (manifest of home and projects, mtimes included) and says how much it looked at;
  `app` (a live project) is refused, exit 1, writing nothing;
  `--apply`: every claim of the record is gone but the edited env, which is named on a '  ! ' line; the
  by-construction items are gone (skill links in both mirrors, the .agents link, the guard entry, the copy of
  AGENT-SYSTEM.md, the pointer block, ~/.cache/plasma, the state dir), the claimed
  ~/.claude.json.bak too; the four hand things stay, and so does ~/.gsd/defaults.json (GSD's, not plasma's); the keys of
  ~/.claude.json plasma never claimed are byte-identical; the old .bak is listed and kept; a link into another tree
  stays; the output names no GSD command and ends with the command that deletes the checkout.
Negative controls, run every time, each in a world of its own:
  removable() made to ignore the digest (in the world's copy of plasma/owned.py): the edited env is deleted,
  and the env check of the main world would have failed;
  owned.json removed: the claim part says NOT RUN, NOT ARMED and the by-construction count is above 0;
  a world where nothing ran: a whole uninstall says nothing is left of plasma, exit 0; --integration consent there is
  still FAIL, looked at zero, exit 1.
The round-11 findings each have a world of their own below the main one, every comment
quoting what was seen on 34c191b: 23 of 89 checks red on that code.

Seen failing on 2af06d1 (this file as it is), 28 of 44 checks: "doctor right after the sync: PASS over every
claim kind -- WARN could not read: .../projects/app/.gitignore (.../projects/app/.gitignore unreadable
(Expecting value: line 1 column 1 (char 0)))" (the row read every claimed file as JSON), and every uninstall
call: "exit 2: plasma: error: argument cmd: invalid choice: 'uninstall' (choose from 'sync', 'doctor', ...)".
Mutations of plasma/uninstall.py, each put back from a copy, and the checks that went red: commit() writing in a
dry-run (2: "dry-run: not a byte changed", "the refusals wrote nothing"); every link in ~/.claude/skills taken
for plasma's (2: "a skill link into another tree stays", and the empty world's FAIL, which then found one);
an edited claim removed like an intact one (3: the env checks)."""
import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402
CAN_LINK = sandbox._sysutil().can_symlink()  # the sync that builds each world links skills (Windows: Developer Mode)

TOP = sandbox.mkdtemp("uninstall-test-")
sandbox.set_home(os.path.join(TOP, "nohome"))  # before the import: nothing here may see the real HOME
sys.path.insert(0, sandbox.PLASMA)
from plasma import lib, owned, system_doc  # noqa: E402  (owned.current only: it reads the files a claim names)

failures, n_checks = [], [0]
USER_HOOK = "node /opt/toy/mine.js"
USER_RULE = "Bash(mine:*)"
FOREIGN = "elsewhere-skill"


def check(label, ok, detail=""):
    n_checks[0] += 1
    if not ok:
        failures.append(label)
        print("FAIL", label, "--", str(detail)[:1500])


def read(p):
    with open(p, encoding="utf-8", newline="") as fh:  # the bytes as they are: plasma writes LF
        return fh.read()


def load(p):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def write_json(p, doc):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as fh:  # LF, as plasma writes: Windows text mode would write CRLF
        json.dump(doc, fh, indent=2)


def write(p, text):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def commands(doc):
    """Every hook command identity (lib.hook_line) in a settings document."""
    out = []
    for groups in (doc.get("hooks") or {}).values():
        for g in groups:
            out += [lib.hook_line(h) for h in g.get("hooks", [])]
    return out


# --- Part 8 council round: the cases that need no symbolic link (Windows without Developer Mode runs these, then says NOT RUN for the
# worlds below). They run in a child process inside a seeded toy checkout (plasma/uninstall.py reads config/ at import, and lib.may_write
# lets a toy checkout under a toy HOME write). A link at .agents, .agents/skills or .claude is an NTFS junction on Windows (no privilege
# needed, and os.path.islink() is False for it) and a symlink elsewhere. Each was seen failing on 6f088c5; the lines are quoted.
CHILD = r'''
import json, os, sys
root, work, can_link = sys.argv[1], sys.argv[2], sys.argv[3] == "1"
sys.path.insert(0, root)
from plasma import lib, skills, system_doc, uninstall


def check(label, ok, detail=""):
    print("RESULT\t%d\t%s\t%s" % (bool(ok), label, str(detail).replace("\n", " ")[:1200]))


def write(p, text):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def load(p):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def link_dir(target, link):
    if sys.platform == "win32":
        import _winapi
        _winapi.CreateJunction(os.path.abspath(target), link)
    else:
        os.symlink(target, link)


def unlink_dir(link):
    if sys.platform == "win32":
        os.rmdir(link)  # a junction goes with rmdir, its target stays
    else:
        os.unlink(link)


plasma_skills = os.path.join(work, "fs", "skills")
os.makedirs(plasma_skills)
real = skills.is_plasma_agents_link
skills.is_plasma_agents_link = lambda link, name=None, fs=None: True  # every entry would be plasma's, where links cannot be made
# B2 / part 7 B1: <project>/.agents and <project>/.agents/skills as a link out of the project.
# Red on 6f088c5: the loop listed the victim directory (the part 7 review: removed_count=1 on a symlinked .agents); here
# "AttributeError: module 'plasma.uninstall' has no attribute '_agents_links'" is the red of the extracted function.
for what in ("agents", "agents-skills"):
    pp, victim = os.path.join(work, "e-" + what, "proj"), os.path.join(work, "e-" + what, "victim")
    write(os.path.join(victim, "skills" if what == "agents" else "", "x"), "mine\n")
    os.makedirs(pp)
    if what == "agents":
        link_dir(victim, os.path.join(pp, ".agents"))
    else:
        os.makedirs(os.path.join(pp, ".agents"))
        link_dir(victim, os.path.join(pp, ".agents", "skills"))
    run = uninstall.Run(False)
    n = uninstall._agents_links(run, pp, plasma_skills)
    check("%s as a link to another tree: nothing of it is queued" % what, n == 0 and not run.files, (n, sorted(run.files)))
pp = os.path.join(work, "e-real", "proj")
write(os.path.join(pp, ".agents", "skills", "x"), "mine\n")
run = uninstall.Run(False)
n = uninstall._agents_links(run, pp, plasma_skills)
check("a real .agents/skills is listed (control: the guard is not a blanket refusal)", n == 1 and len(run.files) == 1, (n, sorted(run.files)))
skills.is_plasma_agents_link = real

# B2: <project>/.claude as a link: its copy of AGENT-SYSTEM.md is not read or removed.
# Red on 6f088c5, Windows junction: "FAIL .claude as a link to another tree: nothing under it is queued -- (1, ['.../victim/AGENT-SYSTEM.md'])".
canon = open(system_doc.CANON, encoding="utf-8", newline="").read()
pp, victim = os.path.join(work, "e-claude", "proj"), os.path.join(work, "e-claude", "victim")
write(os.path.join(victim, "AGENT-SYSTEM.md"), system_doc.BANNERS[0] + canon)
os.makedirs(pp)
link_dir(victim, os.path.join(pp, ".claude"))
run = uninstall.Run(False)
n = uninstall._project_files(run, pp)
under = [p for p in run.files if os.sep + ".claude" in p]
check(".claude as a link to another tree: nothing under it is queued", n == 0 and not under, (n, under))
unlink_dir(os.path.join(pp, ".claude"))
write(os.path.join(pp, ".claude", "AGENT-SYSTEM.md"), system_doc.BANNERS[0] + canon)
run = uninstall.Run(False)
n = uninstall._project_files(run, pp)
check("the doc copy in a real .claude is queued (control)", n >= 1 and os.path.join(pp, ".claude", "AGENT-SYSTEM.md") in run.files, (n, sorted(run.files)))

# NIT-2: the pointer block taken out of a CRLF file leaves CRLF throughout.
# Red on 6f088c5: "FAIL CRLF AGENTS.md: the pointer block goes and CRLF stays throughout -- '# title\r\n\r\n\n\r\n\r\n# tail\r\n'".
pp = os.path.join(work, "e-crlf", "proj")
write(os.path.join(pp, "AGENTS.md"), "# title\r\n\r\n" + system_doc.BEGIN + "\nbody\n" + system_doc.END + "\r\n\r\n# tail\r\n")
run = uninstall.Run(False)
uninstall._project_files(run, pp)
got = run.files.get(os.path.join(pp, "AGENTS.md"), {}).get("doc")
check("CRLF AGENTS.md: the pointer block goes and CRLF stays throughout", got == "# title\r\n\r\n# tail\r\n", repr(got))

# SF4 (part 7): `{}` left behind for agy.
# Red on 6f088c5: "FAIL emptied agy json: the four plasma wrote whole are gone ... -- {'skills.json': True, 'hooks.json': True, 'plugins.json': True, 'mcp_config.json': True, 'settings.json': True}".
cfgdir = os.path.join(lib.HOME, ".gemini", "config")
files = {n: os.path.join(cfgdir, n) for n in ("skills.json", "hooks.json", "plugins.json")}
files["mcp_config.json"] = os.path.join(work, "projects", "app", ".agents", "mcp_config.json")
files["settings.json"] = os.path.join(lib.HOME, ".gemini", "antigravity-cli", "settings.json")
for f in files.values():
    write(f, '{"a": 1}\n')
run = uninstall.Run(True)
for f in files.values():
    run.json(f).clear()
run.commit()
left = {n: os.path.lexists(f) for n, f in files.items()}
check("emptied agy json: the four plasma wrote whole are gone, antigravity-cli/settings.json stays as {}",
      not any(left[n] for n in ("skills.json", "hooks.json", "plugins.json", "mcp_config.json")) and left["settings.json"]
      and load(files["settings.json"]) == {}, (left, run.failed))
if can_link:
    shared = os.path.join(work, "shared-skills.json")
    write(shared, '{"a": 1}\n')
    os.symlink(shared, files["skills.json"])
    run = uninstall.Run(True)
    run.json(files["skills.json"]).clear()
    run.commit()
    check("an emptied agy json that is a symlink is written through, never unlinked",
          os.path.islink(files["skills.json"]) and load(shared) == {}, (os.path.lexists(files["skills.json"]), load(shared)))
'''


def standalone_cases():
    w = os.path.join(TOP, "standalone")
    root, home = os.path.join(w, "plasma"), os.path.join(w, "home")
    os.makedirs(home)
    sandbox.copy_engine(root)
    sandbox.seed(root, stack=sandbox.stack_of(home))  # the toy <stack>: config/ is the stack's
    r = subprocess.run([sys.executable, "-c", CHILD, root, os.path.join(w, "work"), "1" if CAN_LINK else "0"], cwd=root,
                       env=sandbox.bare_env(home, os.path.join(w, "tmp")), capture_output=True, text=True, timeout=300)
    rows = [l.split("\t", 3) for l in r.stdout.splitlines() if l.startswith("RESULT\t")]
    check("the link-free cases ran (looked at %d)" % len(rows), len(rows) >= 7 and r.returncode == 0, (r.returncode, r.stderr[-800:]))
    for _, ok, label, detail in rows:
        check(label, ok == "1", detail)
    if not CAN_LINK:
        print("NOT RUN, NOT ARMED: an emptied agy json that is a symlink (no symbolic link here; Windows needs Developer Mode)")


standalone_cases()
if not CAN_LINK:
    print("%d checks, %d failed (the part that needs no symbolic link)" % (n_checks[0], len(failures)))
    sandbox.cleanup(bool(failures))
    if failures:
        sys.exit(1)
    sandbox.not_run("this system refuses symbolic links, so the worlds below, which sync with links, did not run "
                    "(Windows: turn on Developer Mode in Settings > System > For developers)")


_WORLD_BASE = None


def _world_base():
    """Static engine + seeded config + app git repo template, copied per World so copy_engine, seed and app git-init run once."""
    global _WORLD_BASE
    if _WORLD_BASE is None:
        base = os.path.join(TOP, "_base")
        root, app = os.path.join(base, "plasma"), os.path.join(base, "app")
        stack, machine = os.path.join(base, "stack"), os.path.join(base, "machine")  # a World's <stack> and ~/.plasma
        os.makedirs(app)
        sandbox.copy_engine(root)
        sandbox.seed(root, stack=stack)
        write(os.path.join(stack, "skills", "toy-common", "SKILL.md"), "---\nname: toy-common\ndescription: stub\n---\n")
        cfg_p = os.path.join(stack, "config", "plasma.json")
        cfg = load(cfg_p)
        cfg["integrations"] = {"codex": True, "gsd": False}
        cfg["codex_harness"] = True
        write_json(cfg_p, cfg)
        projects = os.path.join(stack, "config", "projects")
        for n in os.listdir(projects):
            os.remove(os.path.join(projects, n))
        write_json(os.path.join(machine, "credentials", "secrets.json"), {})
        write(os.path.join(app, ".claude", "skills", "x", "SKILL.md"), "---\nname: x\ndescription: stub\n---\n")
        write(os.path.join(app, ".gitignore"), "node_modules/\n")
        write(os.path.join(app, "AGENTS.md"), "# app\n")
        sandbox.git(app, "init", "-q")
        _WORLD_BASE = base
    return _WORLD_BASE


class World:
    def __init__(self, tag, sync=True):
        base = _world_base()
        self.top = os.path.join(TOP, tag)
        self.root, self.home, self.app = (os.path.join(self.top, d) for d in ("plasma", "home", os.path.join("projects", "app")))
        self.tmp = os.path.join(self.top, "tmp")
        self.stack, self.machine = sandbox.stack_of(self.home), os.path.join(self.home, ".plasma")  # lib.STACK and lib.MACHINE
        for d in (self.home, os.path.dirname(self.app), self.tmp):
            os.makedirs(d)
        shutil.copytree(os.path.join(base, "plasma"), self.root)
        shutil.copytree(os.path.join(base, "stack"), self.stack)
        shutil.copytree(os.path.join(base, "machine"), self.machine)
        shutil.copytree(os.path.join(base, "app"), self.app)
        write_json(os.path.join(self.stack, "config", "projects", "app.claude.json"), {
            "project": "app", "project_path": self.app, "servers": ["toy-echo"],
            "env": {"TOY": "1"}, "permissions": {"allow": ["Bash(toy:*)"]}, "skills_keep": ["toy-common"],
            "plugins_keep": [], "command_guard": True})
        sandbox.git(self.root, "init", "-q")
        sandbox.git(self.root, "add", "-A")
        sandbox.git(self.root, "commit", "-q", "-m", "world")
        # Things plasma did not write and that must survive: ~/.claude.json's own keys, a settings.json.bak from
        # before the record, a skill link into another tree.
        write_json(self.cj, {"numStartups": 3, "projects": {"/srv/toy/elsewhere": {"allowedTools": [], "mcpServers": {"theirs": {"command": "x"}}}}})
        write_json(self.settings, {"theme": "dark"})
        write(self.settings + ".bak", "{}")
        os.makedirs(os.path.join(self.top, FOREIGN))
        os.makedirs(os.path.join(self.home, ".claude", "skills"))
        sandbox.link(os.path.join(self.top, FOREIGN), os.path.join(self.home, ".claude", "skills", FOREIGN))
        bin_dir = sandbox.stub_systemctl(os.path.join(self.top, "bin"), os.path.join(self.top, "systemctl.log"))
        self.env = sandbox.bare_env(self.home, self.tmp, bin_dir)
        if sync:
            # What an older plasma left in the world, put there by hand: a defaults file of GSD's own, which uninstall no
            # longer knows (it stays), and a staging cache under ~/.cache/plasma (it goes with the directory).
            write(os.path.join(self.home, ".gsd", "defaults.json"), "{}\n")
            write(os.path.join(self.home, ".cache", "plasma", "stage", "x"), "staged\n")
            code, out = self.plasma("sync", "--all", "--apply")
            check("%s: the sync builds the world" % tag, code == 0 and os.path.exists(self.registry), sandbox.tail(out, 6))

    cfg = property(lambda self: os.path.join(self.stack, "config", "plasma.json"))
    cj = property(lambda self: os.path.join(self.home, ".claude.json"))
    settings = property(lambda self: os.path.join(self.home, ".claude", "settings.json"))
    codex_hooks = property(lambda self: os.path.join(self.home, ".codex", "hooks.json"))
    slp = property(lambda self: os.path.join(self.app, ".claude", "settings.local.json"))
    registry = property(lambda self: os.path.join(self.machine, "state", "owned.json"))

    def plasma(self, *args):
        r = subprocess.run([sys.executable, os.path.join(self.root, "bin", "plasma")] + list(args), cwd=self.root,
                           env=self.env, capture_output=True, text=True, timeout=600)
        return r.returncode, r.stdout + r.stderr

    def doctor_row(self):
        """(level, detail) of cli.owned_row, run in the world's checkout under its HOME."""
        code = ("import sys; sys.path.insert(0, %r)\nfrom plasma import cli\nr = cli.owned_row()\nprint(r.level)\nprint(r.detail)"
                % self.root)
        r = subprocess.run([sys.executable, "-c", code], cwd=self.root, env=self.env, capture_output=True, text=True, timeout=120)
        lines = r.stdout.splitlines()
        return (lines[0], "\n".join(lines[1:])) if lines else ("NONE", r.stderr[-800:])

    def manifest(self):
        return sandbox.manifest(self.top, ("home", "projects"))

    def set_integration(self, name, on):
        cfg = load(self.cfg)
        cfg["integrations"][name] = on
        write_json(self.cfg, cfg)

    def hand_edits(self):
        s = load(self.settings)
        s["hooks"].setdefault("UserPromptSubmit", []).append({"hooks": [{"type": "command", "command": USER_HOOK}]})
        write_json(self.settings, s)
        sl = load(self.slp)
        sl["permissions"]["allow"].append(USER_RULE)
        sl["env"]["TOY"] = "9"
        write_json(self.slp, sl)


def looked(out):
    """(claims, by-construction items) from the line every run prints, or None."""
    m = re.search(r"looked at (\d+) claim\(s\) and (\d+) item\(s\)", out)
    return (int(m.group(1)), int(m.group(2))) if m else None


def claims_left(world, before):
    """The claims of `before` (the registry's {file: [claim]}) still found in their file, as (file, at)."""
    out = []
    for f, cs in before.items():
        for c in cs:
            try:
                found, _ = owned.current(f, c)
            except Exception as e:  # an unreadable file: the claim is not known to be gone
                found = repr(e)
            if found:
                out.append((f.replace(world.top, "W"), json.dumps(c["at"])))
    return out


# ---------------------------------------------------------------- the main world
w = World("main")
level, detail = w.doctor_row()
check("doctor right after the sync: PASS over every claim kind -- %s %s" % (level, detail),
      level == "PASS" and re.search(r"\d+ claim\(s\) in \d+ file\(s\)", detail), detail)
kinds = {c["kind"] for cs in load(w.registry)["claims"].values() for c in cs}
lines = [f for f, cs in load(w.registry)["claims"].items() if any(c["at"][:1] == ["line"] for c in cs)]
check("control: the record holds .gitignore lines and file claims -- kinds %s, line files %s" % (sorted(kinds), lines),
      "file" in kinds and any(f.endswith(".gitignore") for f in lines))

w.hand_edits()
level, detail = w.doctor_row()
check("doctor after a hand edit of a claimed key: WARN naming the file and [\"env\"] -- %s %s" % (level, detail),
      level == "WARN" and "settings.local.json" in detail and '["env"]' in detail, detail)
check("the WARN names no value", '"9"' not in detail and "TOY" not in detail, detail)

# A command plasma linked into ~/.local/bin for a plugin (its shim names the plugin), and one of the person's own.
SHIM, OWN_CMD = (os.path.join(w.home, ".local", "bin", n) for n in ("toyfw.cmd", "mine.cmd"))
write(SHIM, "@echo off\nrem plasma plugin cli shim: toyfw (written by `plasma skills`, removed with the plugin)\n")
write(OWN_CMD, "@echo mine\n")

# A dry-run writes nothing at all.
before = w.manifest()
code, out = w.plasma("uninstall")
check("dry-run: exit 0 -- exit %d: %s" % (code, sandbox.tail(out, 4)), code == 0, out)
diff = sorted(k for k in set(before) | set(w.manifest()) if before.get(k) != w.manifest().get(k))
check("dry-run: not a byte changed -- %s" % diff[:8], not diff)
seen = looked(out)
check("dry-run: says how many claims and by-construction items it looked at -- %r" % (seen,),
      seen is not None and seen[0] > 0 and seen[1] > 0, out)

# Refusals.
code, out = w.plasma("uninstall", "app", "--apply")
check("NAME of a live project: refused, exit 1 -- exit %d: %s" % (code, sandbox.tail(out, 2)), code == 1 and "!" in out, out)
diff = sorted(k for k in set(before) | set(w.manifest()) if before.get(k) != w.manifest().get(k))
check("the refusals wrote nothing -- %s" % diff[:8], not diff)

# The whole uninstall.
reg = load(w.registry)["claims"]
cj_before = load(w.cj)
check("control: the SessionStart row and the claimed ~/.claude.json.bak are there",
      any("bin/plasma session-start" in lib.hook_text(lib.hook_fields(c)) for c in commands(load(w.settings))) and os.path.exists(w.cj + ".bak"))
code, out = w.plasma("uninstall", "--apply")
check("apply: exit 0 -- exit %d: %s" % (code, sandbox.tail(out, 6)), code == 0, out)
left = claims_left(w, reg)
check("apply: every claim is gone but the edited env -- %s" % left, left == [(os.path.join("W", "projects", "app", ".claude", "settings.local.json"), '["env"]')], out)
check("apply: the edited env is named on a '  ! ' line", any(l.startswith("  ! ") and "settings.local.json" in l and '["env"]' in l
                                                           for l in out.splitlines()), out)
sl = load(w.slp) if os.path.exists(w.slp) else {}
check("apply: the edited env stays as the user left it -- %r" % sl.get("env"), (sl.get("env") or {}).get("TOY") == "9")  # the layers (common_env) are in the file too: the user's edit is the one value that matters
check("apply: the user's allow rule stays, plasma's goes -- %r" % sl.get("permissions"),
      sl.get("permissions") == {"allow": [USER_RULE]})
check("apply: the guard entry is out of settings.local.json -- %r" % sl.get("hooks"), "hooks" not in sl)
s = load(w.settings)
check("apply: the user's hook stays, every plasma row goes, the SessionStart row too -- %r" % commands(s), commands(s) == [USER_HOOK])
check("apply: settings.json keeps its own keys, plasma's go -- %r" % sorted(s), sorted(s) == ["hooks", "theme"])
check("apply: ~/.codex/hooks.json, left {}, is deleted", not os.path.exists(w.codex_hooks))
check("apply: the old settings.json.bak stays", read(w.settings + ".bak") == "{}")
check("apply: the old .bak is listed with its path", os.path.join("~", ".claude", "settings.json.bak") in out, out)
check("apply: the claimed ~/.claude.json.bak is deleted", not os.path.exists(w.cj + ".bak"))
cj = load(w.cj)
check("apply: ~/.claude.json keys plasma never claimed are byte-identical",
      json.dumps(cj.get("numStartups")) == json.dumps(cj_before.get("numStartups"))
      and json.dumps(cj["projects"].get("/srv/toy/elsewhere")) == json.dumps(cj_before["projects"]["/srv/toy/elsewhere"])
      and sorted(cj) == sorted(cj_before), cj)
check("apply: the .gitignore keeps the line that predates plasma, alone", read(os.path.join(w.app, ".gitignore")) == "node_modules/\n",
      read(os.path.join(w.app, ".gitignore")))
check("apply: AGENTS.md is what it was before the pointer", read(os.path.join(w.app, "AGENTS.md")) == "# app\n",
      read(os.path.join(w.app, "AGENTS.md")))
gone = {"~/.claude/skills/toy-common": os.path.join(w.home, ".claude", "skills", "toy-common"),
        "~/.codex/skills/toy-common": os.path.join(w.home, ".codex", "skills", "toy-common"),
        "app/.agents/skills/x": os.path.join(w.app, ".agents", "skills", "x"),
        "app/.claude/AGENT-SYSTEM.md": os.path.join(w.app, ".claude", "AGENT-SYSTEM.md"),
        "app/.codex/config.toml": os.path.join(w.app, ".codex", "config.toml"),
        "~/.cache/plasma": os.path.join(w.home, ".cache", "plasma"),
        "~/.plasma/state": os.path.join(w.machine, "state")}
check("apply: every by-construction item is gone -- left %s" % [k for k, p in gone.items() if os.path.lexists(p)],
      not any(os.path.lexists(p) for p in gone.values()))
# Red before: "FAIL apply: a plugin's command that plasma linked is gone, the person's own stays -- (True, True)".
check("apply: a plugin's command that plasma linked is gone, the person's own stays", (os.path.exists(SHIM), os.path.exists(OWN_CMD)) == (False, True),
      (os.path.exists(SHIM), os.path.exists(OWN_CMD)))
check("apply: a skill link into another tree stays", os.path.islink(os.path.join(w.home, ".claude", "skills", FOREIGN)))
check("apply: the target of plasma's skill links stays", os.path.isfile(os.path.join(w.stack, "skills", "toy-common", "SKILL.md")))
# GSD is not plasma's to uninstall any more. Red on the code that still knew it: "apply: ~/.gsd/defaults.json stays and the
# output names no GSD command" with the file gone and the output ending "GSD's agents and engine stay installed in
# ~/.claude; to remove them: npx @opengsd/gsd-core@latest --claude --global --uninstall".
check("apply: ~/.gsd/defaults.json stays and the output names no GSD command",
      os.path.isfile(os.path.join(w.home, ".gsd", "defaults.json")) and "gsd" not in out.lower(), out)
check("apply: the output ends with the command that deletes the checkout, never run",
      ("Remove-Item -Recurse -Force -LiteralPath '%s'" if os.name == "nt" else "rm -rf %s") % w.root in out.strip().splitlines()[-1] and os.path.isdir(w.root), sandbox.tail(out, 2))

# ---------------------------------------------------------------- round-11 findings
BEGIN_MARK = "<!-- BEGIN PLASMA-SYSTEM-POINTER (managed by sync_system_doc.py) -->"
END_MARK = "<!-- END PLASMA-SYSTEM-POINTER -->"


def settings_rows(w, event="SessionStart"):
    return [lib.hook_line(h) for g in (load(w.settings).get("hooks") or {}).get(event, []) for h in g.get("hooks", [])]


def bang_lines(out, *words):
    return [l for l in out.splitlines() if l.startswith("  ! ") and all(x in l for x in words)]


# F1 and F4: uninstall NAME on a frozen parent leaves a live project nested under NAME's project_path alone.
# Red on 34c191b: the dry-run listed '.../projects/app/sub/.claude/settings.local.json -> would remove 3 claim(s)'
# and `app --apply` deleted sub's settings.local.json and .codex/config.toml.
w = World("nested")
sub = os.path.join(w.app, "sub")
write(os.path.join(sub, "AGENTS.md"), "# sub\n")
sandbox.git(sub, "init", "-q")
write_json(os.path.join(w.stack, "config", "projects", "sub.claude.json"), {
    "project": "sub", "project_path": sub, "servers": ["toy-echo"], "env": {"SUB_FLAG": "1"},
    "permissions": {"allow": ["Bash(sub-only-rule)"]}, "skills_keep": ["toy-common"], "plugins_keep": [], "command_guard": True})
code, out = w.plasma("sync", "--all", "--apply")
check("nested: the sync builds both projects", code == 0 and os.path.isfile(os.path.join(sub, ".claude", "settings.local.json")), sandbox.tail(out, 6))
sub_files = sorted(f for f in load(w.registry)["claims"] if f.startswith(sub + os.sep))
check("control: the record holds claims under the nested project -- %s" % [f.replace(w.top, "W") for f in sub_files], len(sub_files) >= 2)
sub_manifest = {k: v for k, v in w.manifest().items() if k.startswith("projects/app/sub")}
prof = load(os.path.join(w.stack, "config", "projects", "app.claude.json"))
prof["frozen"] = True
write_json(os.path.join(w.stack, "config", "projects", "app.claude.json"), prof)
code, out = w.plasma("uninstall", "app")
# The dry-run must have run: its exit 0 and its header, or a crash (or a parse error) with no "app/sub" in its text passes.
# Seen passing with the dry-run of `uninstall NAME` replaced by a printed 'boom' and exit 1 (96 checks, 0 failed); now red:
# "nested: the dry-run of app exits 0 and prints its plan -- exit 1: boom".
check("nested: the dry-run of app exits 0 and prints its plan -- exit %d: %s" % (code, sandbox.tail(out, 2)),
      code == 0 and "plasma uninstall: project app (dry-run" in out, out)
check("nested: the dry-run of app names nothing under the nested project -- %s"
      % [l for l in out.splitlines() if "app/sub" in l][:3], "app/sub" not in out, out)
code, out = w.plasma("uninstall", "app", "--apply")
check("nested: app --apply exits 0 -- exit %d: %s" % (code, sandbox.tail(out, 3)), code == 0, out)
after = {k: v for k, v in w.manifest().items() if k.startswith("projects/app/sub")}
check("nested: not a byte under the nested live project changed -- %s" % sorted(k for k in set(sub_manifest) | set(after) if sub_manifest.get(k) != after.get(k))[:6],
      sub_manifest == after)
check("nested: the nested project's claims stay in the record", all(f in load(w.registry)["claims"] for f in sub_files))
check("nested: the project's own settings.local.json is gone (control: the run did something)", not os.path.exists(w.slp))

# On Windows Claude Code keeps a folder under two keys, `C:/x` and its drive-letter twin `c:/x`, and the sync writes the
# project's servers (resolved secrets with them) into both (plasma/mcp.py drive_twin). Uninstalling the project takes
# them out of both. Red before the scope named the twin (both reviewers of PR 425): "twin: uninstall app --apply took
# the servers out of the drive-letter twin too -- ['toy-py']".
if os.name == "nt":
    w = World("twin", sync=False)
    key = os.path.normpath(w.app).replace("\\", "/")
    twin = key[0].swapcase() + key[1:]
    doc = load(w.cj)
    doc["projects"][twin] = {"hasTrustDialogAccepted": True}
    write_json(w.cj, doc)
    reg = load(os.path.join(w.stack, "config", "mcp-registry.json"))  # toy-echo's program is not on Windows: one that is
    reg["servers"]["toy-py"] = {"command": sys.executable, "args": ["-c", "pass"]}
    write_json(os.path.join(w.stack, "config", "mcp-registry.json"), reg)
    prof = load(os.path.join(w.stack, "config", "projects", "app.claude.json"))
    prof["servers"] = ["toy-py"]
    write_json(os.path.join(w.stack, "config", "projects", "app.claude.json"), prof)
    code, out = w.plasma("sync", "--all", "--apply")
    check("twin: the sync gives the twin the project's servers -- %s" % sandbox.tail(out, 4),
          code == 0 and "toy-py" in (load(w.cj)["projects"].get(twin) or {}).get("mcpServers", {}))
    prof = load(os.path.join(w.stack, "config", "projects", "app.claude.json"))
    prof["frozen"] = True
    write_json(os.path.join(w.stack, "config", "projects", "app.claude.json"), prof)
    code, out = w.plasma("uninstall", "app", "--apply")
    left = sorted((load(w.cj)["projects"].get(twin) or {}).get("mcpServers") or {})
    check("twin: uninstall app --apply took the servers out of the drive-letter twin too -- %s" % left,
          code == 0 and left == [] and "toy-py" not in (load(w.cj)["projects"].get(key) or {}).get("mcpServers", {}), sandbox.tail(out, 4))
    check("twin: Claude Code's own trust in the twin stays", (load(w.cj)["projects"].get(twin) or {}).get("hasTrustDialogAccepted") is True)

# A project reached through a link has its servers under the real path (plasma/mcp.py project_key), and uninstalling it takes them out
# of there. Red with the scope naming the path as written only: "linked: uninstall app --apply took the servers out -- ['toy-py']".
w = World("linked", sync=False)
moved = w.app + "-real"
os.rename(w.app, moved)
if os.name == "nt":  # a junction needs no Developer Mode
    import _winapi
    _winapi.CreateJunction(moved, w.app)
else:
    os.symlink(moved, w.app)
key = moved.replace("\\", "/")
reg = load(os.path.join(w.stack, "config", "mcp-registry.json"))
reg["servers"]["toy-py"] = {"command": sys.executable, "args": ["-c", "pass"]}
write_json(os.path.join(w.stack, "config", "mcp-registry.json"), reg)
pf = os.path.join(w.stack, "config", "projects", "app.claude.json")
write_json(pf, dict(load(pf), servers=["toy-py"]))
code, out = w.plasma("sync", "--all", "--apply")
check("linked: the sync writes the servers under the real path -- %s" % sandbox.tail(out, 4),
      code == 0 and "toy-py" in (load(w.cj)["projects"].get(key) or {}).get("mcpServers", {}))
write_json(pf, dict(load(pf), frozen=True))
code, out = w.plasma("uninstall", "app", "--apply")
left = sorted((load(w.cj)["projects"].get(key) or {}).get("mcpServers") or {})
check("linked: uninstall app --apply took the servers out -- %s" % left, code == 0 and left == [], sandbox.tail(out, 4))


def resynced():
    """app synced again and frozen: its servers are back under the real path."""
    write_json(pf, dict(load(pf), frozen=False))
    code, out = w.plasma("sync", "--all", "--apply")
    check("control: the servers are back under the real path", code == 0 and "toy-py" in load(w.cj)["projects"][key]["mcpServers"], sandbox.tail(out, 4))
    write_json(pf, dict(load(pf), frozen=True))


# The link is gone since the last sync: the record still says where the servers are. Red with the keys read from the folders as they
# are now: "unlinked: uninstall app --apply took the servers out -- ['toy-py']". Its files cannot be reached by the link: they stay on record,
# the run says so and ends with exit 1, and once the link is back they go. Red with their claims dropped as already gone: "unlinked: the
# files stay on record, a line says why and the exit is 1 -- exit 0 [] 0 claim(s)" and "unlinked: with the link back, its settings go -- exit 0 True".
resynced()
os.rmdir(w.app) if os.name == "nt" else os.unlink(w.app)
code, out = w.plasma("uninstall", "app", "--apply")
left = sorted((load(w.cj)["projects"].get(key) or {}).get("mcpServers") or {})
check("unlinked: uninstall app --apply took the servers out -- %s" % left, left == [], sandbox.tail(out, 4))
named = [l for l in out.splitlines() if l.startswith("  ! ") and lib.short(w.app) in l and "is not there" in l]
kept = [f for f in load(w.registry)["claims"] if f.startswith(w.app + os.sep)]
check("unlinked: the files stay on record, a line says why and the exit is 1 -- exit %d %s %d claim(s)" % (code, named, len(kept)),
      code == 1 and len(named) == 1 and os.path.join(w.app, ".claude", "settings.local.json") in kept, out)
_winapi.CreateJunction(moved, w.app) if os.name == "nt" else os.symlink(moved, w.app)
code, out = w.plasma("uninstall", "app", "--apply")
check("unlinked: with the link back, its settings go -- exit %d %s" % (code, os.path.exists(w.slp)), code == 0 and not os.path.exists(w.slp), out)

# Another project is in that folder: the servers under its key are its own. Red with the shared key taken: "shared: uninstall app
# --apply left the other project's servers -- []".
resynced()
other = os.path.join(w.stack, "config", "projects", "other.claude.json")
write_json(other, {"project": "other", "project_path": moved, "servers": ["toy-py"], "frozen": True})
code, out = w.plasma("uninstall", "app", "--apply")
left = sorted((load(w.cj)["projects"].get(key) or {}).get("mcpServers") or {})
check("shared: uninstall app --apply left the other project's servers -- %s" % left, code == 0 and left == ["toy-py"], sandbox.tail(out, 4))
# Red with the shared key skipped without a word: "shared: and a line names them -- []".
named = [l for l in out.splitlines() if "servers left under" in l]
check("shared: and a line names them -- %s" % named, len(named) == 1 and key in named[0] and "toy-py" in named[0] and "another project" in named[0])
os.remove(other)

# A project file without its `project` field goes by the file's name. Red with the claims of such a project owned by "":
# "unnamed: uninstall app --apply took the servers out -- ['toy-py']".
write_json(pf, {k: v for k, v in load(pf).items() if k not in ("project", "command_guard", "worktree_guard")})
resynced()
code, out = w.plasma("uninstall", "app", "--apply")
left = sorted((load(w.cj)["projects"].get(key) or {}).get("mcpServers") or {})
check("unnamed: uninstall app --apply took the servers out -- %s" % left, code == 0 and left == [], sandbox.tail(out, 4))

# An earlier plasma recorded such a project's servers with the owner "", and a frozen project is not synced again: those under its own
# key are its own, those under any other key nobody's to take. Red with the owner's name alone asked: "unnamed, older record: uninstall
# app --apply took its own servers out alone -- [['toy-py'], ['toy-py']]".
resynced()
elsewhere = key + "-elsewhere"
doc, rec = load(w.cj), load(w.registry)
doc["projects"][elsewhere] = {"mcpServers": {"toy-py": doc["projects"][key]["mcpServers"]["toy-py"]}}
mine = [dict(c, owner="") for c in rec["claims"][w.cj] if c.get("part") == "mcp:" + key]
rec["claims"][w.cj] = [c for c in rec["claims"][w.cj] if c.get("part") != "mcp:" + key] + mine + [
    dict(c, part="mcp:" + elsewhere, at=["projects", elsewhere, "mcpServers", "toy-py"]) for c in mine]
write_json(w.cj, doc)
write_json(w.registry, rec)
code, out = w.plasma("uninstall", "app", "--apply")
left = [sorted((load(w.cj)["projects"].get(k) or {}).get("mcpServers") or {}) for k in (key, elsewhere)]
check("unnamed, older record: uninstall app --apply took its own servers out alone -- %s" % left,
      code == 0 and len(mine) == 1 and left == [[], ["toy-py"]], sandbox.tail(out, 4))

# ---------------------------------------------------------------- another project is there
def link_dir(target, link):
    if os.name == "nt":  # a junction needs no Developer Mode
        import _winapi
        _winapi.CreateJunction(target, link)
    else:
        os.symlink(target, link)


def project(w, name, path=None, **fields):
    """Writes the project file of `name` (its fields so far and `fields`), or deletes it with no path and no fields."""
    f = os.path.join(w.stack, "config", "projects", name + ".claude.json")
    if path is None and not fields:
        os.remove(f)
        return
    base = load(f) if os.path.exists(f) else {"project": name, "servers": ["toy-py"], "env": {"TOY": "1"}, "skills_keep": ["toy-common"],
                                              "plugins_keep": [], "command_guard": True}
    write_json(f, dict(base, **dict({"project_path": path} if path else {}, **fields)))


def shared_world(tag):
    """A World whose app has a server that runs on every system, not synced yet."""
    w = World(tag, sync=False)
    reg_file = os.path.join(w.stack, "config", "mcp-registry.json")
    reg = load(reg_file)
    reg["servers"]["toy-py"] = {"command": sys.executable, "args": ["-c", "pass"]}
    write_json(reg_file, reg)
    project(w, "app", servers=["toy-py"])
    return w


def folder(w, name):
    d = os.path.join(w.top, "projects", name)
    shutil.copytree(w.app, d)
    return d


def sync(w, label):
    code, out = w.plasma("sync", "--all", "--apply")
    check("%s: the sync writes the projects" % label, code == 0, sandbox.tail(out, 6))


def contents(w, d):
    """What a project at the real folder `d` has: {file: its bytes, or a link's target}, its ~/.claude.json entry under "servers"."""
    out = {"servers": (load(w.cj)["projects"].get(d.replace("\\", "/")) or {}).get("mcpServers")}
    for top, dirs, names in os.walk(d):
        for p in (os.path.join(top, n) for n in dirs + names):
            if os.path.islink(p):
                out[os.path.relpath(p, d)] = os.readlink(p)
            elif os.path.isfile(p):
                with open(p, "rb") as fh:
                    out[os.path.relpath(p, d)] = fh.read()
    return out


def differ(a, b):
    return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))


SETTINGS = os.path.join(".claude", "settings.local.json")

# Two projects in one real folder, one through a link: each is left whole by the other's uninstall, and once the other is no project the
# folder is the one's own again (its files are on record under the link and the real folder: with each spelling loaded apart, the last one
# written brought settings back, red as "with other gone, uninstall app takes the settings"). Red on 9e5c0a2: "shared folder: uninstall app leaves what is other's too -- ['.agents\\skills\\x',
# '.claude\\AGENT-SYSTEM.md', '.claude\\settings.local.json', ..., '.git\\info\\exclude', '.gitignore', 'AGENTS.md']", the same with the names
# swapped, and "one line says other is there -- exit 0 []".
w = shared_world("shared-folder")
real = w.app + "-real"
os.rename(w.app, real)
link_dir(real, w.app)
project(w, "other", real)
sync(w, "shared folder")
project(w, "app", frozen=True)
project(w, "other", frozen=True)
had = contents(w, real)
check("control: the shared folder has settings and servers to lose", SETTINGS in had and had["servers"], sorted(had))
for name, there in (("app", "other"), ("other", "app")):
    code, out = w.plasma("uninstall", name, "--apply")
    now = contents(w, real)
    check("shared folder: uninstall %s leaves what is %s's too -- %s" % (name, there, differ(had, now)), had == now, sandbox.tail(out, 12))
    named = [l for l in out.splitlines() if "is left as it is" in l]
    check("shared folder: uninstall %s ends cleanly and one line says %s is there -- exit %d %s" % (name, there, code, named),
          code == 0 and len(named) == 1 and there in named[0], out)
# A project file that cannot be read names no folder, so nobody can say what is that project's.
# Red on 9e5c0a2: "unreadable other project: uninstall app is refused and names its file -- exit 0 [...]".
other_file = os.path.join(w.stack, "config", "projects", "other.claude.json")
text = read(other_file)
write(other_file, text[:-3])
code, out = w.plasma("uninstall", "app", "--apply")
now = contents(w, real)
check("unreadable other project: uninstall app is refused and names its file -- exit %d %s" % (code, differ(had, now)),
      code == 1 and had == now and bang_lines(out, "other.claude.json"), out)
os.remove(other_file)
code, out = w.plasma("uninstall", "app", "--apply")
now = contents(w, real)
check("shared folder, control: with other gone, uninstall app takes the settings -- exit %d %s" % (code, now.get(SETTINGS)),
      code == 0 and SETTINGS not in now, out)  # the servers are on record as other's, whose sync wrote them last
# Red before: "shared folder: a line says whose the servers left are -- []".
named = [l for l in out.splitlines() if "servers left under" in l]
check("shared folder: a line says whose the servers left are -- %s" % named,
      now["servers"] and len(named) == 1 and "toy-py" in named[0] and "on record as other's" in named[0], out)

# A project that is gone was in two folders: the one a live project has now stays whole, the other is cleaned.
# Red on 9e5c0a2: "gone project: the folder a live project has now is left whole -- exit 0 ['.agents\\skills\\x', '.claude\\AGENT-SYSTEM.md',
# '.claude\\settings.local.json', ...]".
w = shared_world("gone")
first, real, via = folder(w, "first"), folder(w, "second"), os.path.join(w.top, "projects", "via")
link_dir(real, via)
project(w, "app", first)
sync(w, "gone, first folder")
project(w, "app", via)
sync(w, "gone, second folder")
project(w, "app")
project(w, "other", real)
sync(w, "gone, the live project")
had = contents(w, real)
check("control: the gone project's folders have settings and the live one servers", SETTINGS in had and had["servers"] and SETTINGS in contents(w, first))
code, out = w.plasma("uninstall", "app", "--apply")
now = contents(w, real)
check("gone project: the folder a live project has now is left whole -- exit %d %s" % (code, differ(had, now)), code == 0 and had == now, out)
now = contents(w, first)
left = [n for n in (SETTINGS, os.path.join(".claude", "AGENT-SYSTEM.md")) if n in now]
check("gone project, control: its own folder is cleaned -- %s" % left, not left and "BEGIN PLASMA" not in now["AGENTS.md"].decode(), out)

# A gone project's folder is on record twice, as its files' path and as its servers' key: it is cleaned once, whole.
# Red on 9e5c0a2, where the second spelling wrote back what the first had removed: "gone project alone in its folder: its settings and
# servers go -- exit 0 b'{ "skillOverrides": {}, "permissions": {"deny": [...]}, "env": {...} }'".
solo = folder(w, "solo")
project(w, "solo", solo)
sync(w, "gone, a project alone in its folder")
check("control: it has settings and servers to lose", SETTINGS in contents(w, solo) and contents(w, solo)["servers"])
project(w, "solo")
code, solo_out = w.plasma("uninstall", "solo", "--apply")
now = contents(w, solo)
check("gone project alone in its folder: its settings and servers go -- exit %d %s" % (code, now.get(SETTINGS)),
      code == 0 and SETTINGS not in now and not now["servers"], solo_out)

# The same for one reached through a link, on record under the link and under the real folder: each item is named and counted once.
# Red on a477fe1: "gone project solo: its link, guard entry, system document and pointer block are named and counted once -- [3, 1, 2, 1] of 8
# lines, (13, 8)", and the same for "linked".
linked = os.path.join(w.top, "projects", "linked")
link_dir(folder(w, "linked-real"), linked)
project(w, "linked", linked)
sync(w, "gone, a project reached through a link")
project(w, "linked")
code, linked_out = w.plasma("uninstall", "linked", "--apply")
for name, text in (("solo", solo_out), ("linked", linked_out)):
    made = [l for l in text.partition("== made by construction ==")[2].splitlines() if "-> remove" in l]
    named = [sum(what in l for l in made) for what in ("skills -> remove 1 link", "1 guard entry", "AGENT-SYSTEM.md", "the pointer block")]
    check("gone project %s: its link, guard entry, system document and pointer block are named and counted once -- %s of %d lines, %s"
          % (name, named, len(made), looked(text)), named == [1] * 4 and len(made) == 4 and looked(text)[1] == 4, text)

# Another process writes ~/.claude.json between uninstall's read and its write, as any open Claude Code session does: the file is not
# written, so its claims stay on record and the second run, which the first one asks for, still knows the servers.
# Red on a477fe1: "its claims alone stay on record -- []" and "the second run takes the servers -- exit 1 ['toy-py']", refused with "busy: no
# project with a project_path and no claim of it in the record".
busy = folder(w, "busy")
project(w, "busy", busy)
sync(w, "gone, a project whose ~/.claude.json is in use")
project(w, "busy")
driver = r"""
import argparse, os, sys
sys.path.insert(0, %r)
from plasma import uninstall
commit = uninstall.Run.commit
def raced(run):
    os.utime(%r, ns=(10**18, 10**18))
    commit(run)
uninstall.Run.commit = raced
sys.exit(uninstall.main(argparse.Namespace(integration=None, project="busy", apply=True)))
""" % (w.root, w.cj)
r = subprocess.run([sys.executable, "-c", driver], cwd=w.root, env=w.env, capture_output=True, text=True, timeout=600)
now = contents(w, busy)
check("~/.claude.json in use, control: the first run fails, asks for another, leaves the servers and takes the files -- exit %d" % r.returncode,
      r.returncode == 1 and bang_lines(r.stdout, ".claude.json", "run it again") and now["servers"] and SETTINGS not in now, r.stdout + r.stderr)
left = [f for f, cs in load(w.registry)["claims"].items() if any(c["owner"] == "busy" for c in cs)]
check("~/.claude.json in use: its claims alone stay on record -- %s" % [os.path.basename(f) for f in left], left == [w.cj])
code, out = w.plasma("uninstall", "busy", "--apply")
now = contents(w, busy)
check("~/.claude.json in use: the second run takes the servers -- exit %d %s" % (code, sorted(now["servers"] or {})), code == 0 and not now["servers"], out)

# Two folders of one repository share its .git/info/exclude: the line of the folder a frozen project has now stays, the gone project's own
# goes. Red with the owner's lines taken whatever folder they name: "one repository: ... -- exit 0 ['/b/.claude/settings.local.json*']".
mono = folder(w, "mono")
a, b = os.path.join(mono, "a"), os.path.join(mono, "b")
for name, d in (("mover", b), ("mover", a)):
    write(os.path.join(d, "AGENTS.md"), "# part\n")
    project(w, name, d)
    sync(w, "one repository, %s" % os.path.basename(d))
project(w, "mover")
project(w, "stays", b, frozen=True)
exclude = os.path.join(mono, ".git", "info", "exclude")
had, lines = contents(w, b), read(exclude).splitlines()
check("control: the repository's exclude file has a line of each folder -- %s" % lines, all(any(l.startswith(p) for l in lines) for p in ("/a/", "/b/")))
code, out = w.plasma("uninstall", "mover", "--apply")
gone_lines = sorted(set(lines) - set(read(exclude).splitlines()))
check("one repository: the frozen project's folder and ignore lines stay -- exit %d %s" % (code, differ(had, contents(w, b)) + [l for l in gone_lines if l.startswith("/b/")]),
      code == 0 and had == contents(w, b) and not any(l.startswith("/b/") for l in gone_lines), out)
check("one repository, control: the gone project's settings and ignore line go -- %s" % gone_lines,
      SETTINGS not in contents(w, a) and any(l.startswith("/a/") for l in gone_lines), out)

# A project at the home folder, or above it: the user-scope files under it are every project's.
# Red on 9e5c0a2: "project at the home folder: the user-scope files and app's stay -- exit 0 ['.claude.json', '.claude.json.bak',
# '.claude\\settings.json', '.codex\\hooks.json', '.gemini\\antigravity-cli\\settings.json', ..., 'app servers']", and above it: "no user-scope
# file is in the plan -- exit 0 ['   ~\\.claude.json -> would remove 2 claim(s)', '   ~\\.claude\\settings.json -> would remove 32 claim(s)', ...]".
w = shared_world("home-project")
w.set_integration("agy", True)
project(w, "top", w.home)
sync(w, "home project")
project(w, "top", frozen=True)


def user_scope():
    """The user-scope files plasma writes, ~/.claude.json less the home project's own entry, and app's files."""
    out = {"app " + k: v for k, v in contents(w, w.app).items()}
    for p in [w.settings, w.settings + ".bak", w.codex_hooks, w.cj + ".bak"] + [
            os.path.join(d, n) for d, _, ns in os.walk(os.path.join(w.home, ".gemini")) for n in ns]:
        out[os.path.relpath(p, w.home)] = read(p) if os.path.exists(p) else None
    doc = load(w.cj)
    doc["projects"].pop(w.home.replace("\\", "/"), None)
    out[".claude.json"] = doc
    return out


had = user_scope()
check("control: the user-scope files are there -- %s" % sorted(k for k in had if not k.startswith("app ")),
      all(had[k] for k in (os.path.join(".claude", "settings.json"), os.path.join(".codex", "hooks.json"), ".claude.json.bak"))
      and any(k.startswith(".gemini") for k in had) and SETTINGS in contents(w, w.home))
# Above the home folder a toy HOME may not write (lib.may_write), so the plan of the dry-run answers.
project(w, "top", w.top)
code, out = w.plasma("uninstall", "top")
planned = [l for l in out.splitlines() if "would remove" in l]
wrong = [l for l in planned if re.search(r"settings\.json|hooks\.json|\.gemini|\.claude\.json", l)
         and not l.endswith(".claude.json -> would remove 1 claim(s)")]  # its own server; app's is the second
check("project above the home folder: no user-scope file is in the plan -- exit %d %s" % (code, wrong), code == 0 and planned and not wrong, out)
project(w, "top", w.home)
code, out = w.plasma("uninstall", "top", "--apply")
now = user_scope()
check("project at the home folder: the user-scope files and app's stay -- exit %d %s" % (code, differ(had, now)), code == 0 and had == now, out)
now = contents(w, w.home)
check("project at the home folder, control: its own settings and servers go", SETTINGS not in now and not now["servers"], out)

# A settings.local.json that is a link is judged by the file it leads to: another project's stays whole, the user's own loses only the guard
# entry that names the project, one inside the project is emptied, and the links plasma made (.agents/skills, whose targets are outside) go
# as before.
# Seen failing with a file judged by the folder of its link: "settings linked to another project's: uninstall second leaves that project whole
# -- exit 0 ['.claude\\settings.local.json']". The user's own is kept by _is_user_scope too; with that off as well: "settings linked to the
# user's own: uninstall touser takes its guard entry alone -- exit 0 ['skillOverrides']". With every guard entry of a linked file taken, the
# first fails the same way; with none taken: "uninstall touser takes its guard entry alone -- exit 0 ['hooks']".
if CAN_LINK:
    w = shared_world("linked-settings")
    ends = {n: folder(w, n) for n in ("second", "touser", "within")}
    for n, d in ends.items():
        project(w, n, d)
    sync(w, "linked settings")
    for n in ["app"] + list(ends):
        project(w, n, frozen=True)
    slps = {n: os.path.join(d, SETTINGS) for n, d in ends.items()}
    user = dict(load(slps["touser"]), **load(w.settings))  # the user's file holds the same values, so only its place tells them apart
    guarded = user["hooks"].get("PreToolUse", []) + load(slps["touser"])["hooks"]["PreToolUse"]
    write_json(w.settings, dict(user, hooks=dict(user["hooks"], PreToolUse=guarded)))
    inner = os.path.join(ends["within"], "settings-of-mine.json")
    shutil.copy(slps["within"], inner)
    for target, at in ((w.slp, slps["second"]), (w.settings, slps["touser"]), (inner, slps["within"])):
        os.remove(at)
        sandbox.link(target, at)
    skill = os.path.join(".agents", "skills")
    made = {n: [k for k in contents(w, d) if k.startswith(skill + os.sep)] for n, d in [("app", w.app)] + list(ends.items())}
    had = contents(w, w.app)
    check("linked settings, control: app has deny rules to lose, each project a skill link -- %s" % made,
          load(w.slp)["permissions"]["deny"] and all(made.values()))
    code, out = w.plasma("uninstall", "second", "--apply")
    now = contents(w, w.app)
    check("settings linked to another project's: uninstall second leaves that project whole -- exit %d %s" % (code, differ(had, now)), code == 0 and had == now, out)
    code, out = w.plasma("uninstall", "touser", "--apply")
    now = load(w.settings)
    check("settings linked to the user's own: uninstall touser takes its guard entry alone -- exit %d %s" % (code, differ(user, now)), code == 0 and user == now, out)
    code, out = w.plasma("uninstall", "within", "--apply")
    check("settings linked to a file of the same project, control: its values go -- exit %d %s" % (code, load(inner)), code == 0 and load(inner) == {}, out)
    left = [k for n, d in ends.items() for k in contents(w, d) if k.startswith(skill + os.sep)]
    check("linked settings, control: the skill links plasma made in the three projects go -- %s" % left, not left)
    # app's file is on record under second's link too, and holds a rule only app's claims name: both spellings are one file, written once.
    # Seen failing with each spelling a file of its own: "uninstall app takes its values -- exit 0 {'permissions': {'allow':
    # ['Bash(toy:*)']}, 'hooks': {'PreToolUse': [...]}}".
    code, out = w.plasma("uninstall", "app", "--apply")
    now = load(w.slp) if os.path.exists(w.slp) else {}
    check("settings another project links to: uninstall app takes its values -- exit %d %s" % (code, now), code == 0 and now == {}, out)
else:
    print("NOT RUN, NOT ARMED: this system refuses symbolic links, so no settings.local.json that is a link was tested")

# F2: an unreadable record is refused, and the record and the state directory stay for repair.
# Red on 34c191b: exit 0 for --apply; '! could not read .../owned.json ... nothing will be removed', then
# '~/.plasma/state -> remove', owned.json gone and every claimed value left in place.
w = World("badrec")
raw = read(w.registry)
write(w.registry, raw[:len(raw) // 2])
code, out = w.plasma("uninstall")
check("unreadable record, dry-run: exit 1 -- exit %d: %s" % (code, sandbox.tail(out, 3)), code == 1, out)
code, out = w.plasma("uninstall", "--apply")
check("unreadable record, --apply: exit 1 -- exit %d: %s" % (code, sandbox.tail(out, 3)), code == 1 and bang_lines(out, "owned.json"), out)
check("unreadable record, --apply: the record and the state directory stay",
      os.path.exists(w.registry) and read(w.registry) == raw[:len(raw) // 2])
check("unreadable record, --apply: the SessionStart row and claimed values stay",
      any("bin/plasma session-start" in lib.hook_text(lib.hook_fields(r)) for r in settings_rows(w)) and os.path.exists(w.slp) and os.path.exists(w.codex_hooks))

# F3: a settings.local.json or hooks.json that is a link and is left empty keeps its link; the emptied document is
# written through it. Red on 34c191b: both links gone (islink False) and plasma's rows left in the targets.
w = World("links")
dots = os.path.join(w.top, "dotfiles")
os.makedirs(dots)
for src, name in ((w.codex_hooks, "hooks.json"), (w.slp, "settings.local.json")):
    shutil.move(src, os.path.join(dots, name))
    sandbox.link(os.path.join(dots, name), src)
code, out = w.plasma("uninstall", "--apply")
check("linked json: exit 0 -- exit %d: %s" % (code, sandbox.tail(out, 3)), code == 0, out)
check("linked json: both links are still links -- %s" % [os.path.islink(p) for p in (w.codex_hooks, w.slp)],
      os.path.islink(w.codex_hooks) and os.path.islink(w.slp))
check("linked json: the targets hold no plasma row, and are {} -- %s" % [read(os.path.join(dots, n)) for n in ("hooks.json", "settings.local.json")],
      all(load(os.path.join(dots, n)) == {} for n in ("hooks.json", "settings.local.json")))

# Two projects, the first one's settings.local.json a link to the second one's: uninstalling the first takes out the guard entries that name
# it (the exec form and a shell line, the name quoted or not) and leaves the second's, named on a line; a run for everything takes them all,
# and a file that is no such link loses every guard entry whatever name it carries. Red when every guard entry of the file went:
# "FAIL shared settings: uninstall app --apply leaves the second project's guard entry alone -- []", and on Windows when a name kept its
# quotes: "FAIL shared settings: uninstall app --apply leaves the second project's guard entry alone -- ['second', '"app"']".
w = World("shared-settings", sync=False)
second = os.path.join(w.top, "projects", "second")
os.makedirs(second)
second_slp = os.path.join(second, ".claude", "settings.local.json")
pfs = [os.path.join(w.stack, "config", "projects", n + ".claude.json") for n in ("app", "second")]
write_json(pfs[1], {"project": "second", "project_path": second, "servers": [], "command_guard": True})
code, out = w.plasma("sync", "--all", "--apply")
check("shared settings: the sync builds both projects", code == 0 and os.path.isfile(second_slp), sandbox.tail(out, 6))
for pf in pfs:
    write_json(pf, dict(load(pf), frozen=True))
script = os.path.join(w.root, "hooks", "guard_tool_use.py")


def guards():
    """The guard entries left in the second project's file, each by the name after its --project."""
    doc = load(second_slp) if os.path.exists(second_slp) else {}
    return [lib.hook_text(lib.hook_fields(c)).split()[-1] for c in commands(doc) if "guard_tool_use.py" in c]


sl = load(second_slp)
sl["hooks"]["PreToolUse"] += load(w.slp)["hooks"]["PreToolUse"] + [
    {"hooks": [{"type": "command", "command": line % script}]} for line in ("python3 %s --project app", 'python3 %s --project "app"')]
write_json(second_slp, sl)
os.remove(w.slp)
sandbox.link(second_slp, w.slp)
check("shared settings: the file holds an entry of each project (control) -- %s" % guards(), guards() == ["second", "app", "app", '"app"'])
code, out = w.plasma("uninstall", "app", "--apply")
check("shared settings: uninstall app --apply leaves the second project's guard entry alone -- %s" % guards(), code == 0 and guards() == ["second"], sandbox.tail(out, 6))
check("shared settings: a line says the entry was left and whose it is", len(bang_lines(out, "settings.local.json", "guard entry", "second")) == 1, out)
write_json(second_slp, sl)
code, out = w.plasma("uninstall", "second", "--apply")
check("shared settings: uninstall second --apply takes every guard entry of its own file (control) -- %s" % guards(), code == 0 and guards() == [], sandbox.tail(out, 6))
write_json(second_slp, sl)
code, out = w.plasma("uninstall", "--apply")
check("shared settings: uninstall --apply takes both projects' guard entries (control) -- %s" % guards(), code == 0 and guards() == [], sandbox.tail(out, 6))

# F5 and F7: SessionStart. An edited row of plasma's is named and never removed, by this run or the next; a user hook
# whose command only starts like plasma's is not plasma's. Red on 34c191b: no '!' line, the row deleted by the
# second run; and 'session-start-audit' deleted with no record.
w = World("edited")
s = load(w.settings)
row = next(h for g in s["hooks"]["SessionStart"] for h in g["hooks"] if "bin/plasma session-start" in lib.hook_text(h))
if "args" in row:
    row["args"] = row["args"] + ["--mine"]
else:
    row["command"] += " ; echo mine-after-plasma"
mine = lib.hook_line(row)
write_json(w.settings, s)
code, out = w.plasma("uninstall", "--apply")
check("edited SessionStart row: exit 0 -- exit %d: %s" % (code, sandbox.tail(out, 3)), code == 0, out)
check("edited SessionStart row: named on a '  ! ' line -- %s" % sandbox.tail(out, 8), bang_lines(out, "SessionStart", "edited"), out)
check("edited SessionStart row: left in place", mine in settings_rows(w), settings_rows(w))
code, out = w.plasma("uninstall", "--apply")
check("edited SessionStart row: the next uninstall leaves it too -- %s" % settings_rows(w), mine in settings_rows(w), out)

w = World("prefix")
os.remove(w.registry)
s = load(w.settings)
audit = "python3 %s/bin/plasma session-start-audit" % w.root
s["hooks"]["SessionStart"][0]["hooks"].append({"type": "command", "command": audit})
write_json(w.settings, s)
code, out = w.plasma("uninstall", "--apply")
rows = settings_rows(w)
check("user hook that only starts like plasma's row, no record: stays -- %s" % rows, audit in rows, out)
check("control: plasma's own row goes with no record -- %s" % rows,
      not any(r != audit and "bin/plasma session-start" in lib.hook_text(lib.hook_fields(r)) for r in rows), rows)

# T4 of 14.4: plasma now writes its python rows `python3 -P ...`. A machine that updated plasma and has not synced yet still holds the
# session-start row before `-P`: uninstall takes it out too (it is plasma's, by the record or by construction) and names nothing; a
# row a person edited is still left in place (the "edited" world above, control). Red before (uninstall removes only the exact
# current command): "pre--P row, no record: gone -- ...", "! ~/.claude/settings.json: a SessionStart row that runs plasma's
# session-start was edited, left in place" and the old row stays.
def before_p(w, claim_too):
    """Put the SessionStart row in ~/.claude/settings.json back to its spelling before `-P` (and, with `claim_too`, the record's claim of it:
    what a plasma that predates `-P` recorded). Returns the old row's identity."""
    s = load(w.settings)
    row = next(h for g in s["hooks"]["SessionStart"] for h in g["hooks"] if "bin/plasma session-start" in lib.hook_text(h))
    new = lib.hook_line(row)
    if "args" in row:
        row["args"] = [a for a in row["args"] if a != "-P"]
    else:
        row["command"] = row["command"].replace(" -P ", " ", 1)
    old = lib.hook_line(row)
    write_json(w.settings, s)
    if claim_too:
        reg = load(w.registry)
        moved = 0
        for cs in reg["claims"].values():
            for c in cs:
                if c["kind"] == "hook" and c["at"][-1] == new:
                    c["at"][-1], c["sum"] = old, owned.digest(row)
                    moved += 1
        write_json(w.registry, reg)
        check("control: the record's claim moved to the old spelling -- %d" % moved, moved == 1)
    check("control: the row is now the one before -P -- %r" % old, old != new and "-P" not in old.replace("\\", "/").split(), old)
    return old


for tag, claim_too in (("with its claim", True), ("no record", False)):
    w = World("beforep-%s" % tag.replace(" ", "-"))
    old = before_p(w, claim_too)
    if not claim_too:
        os.remove(w.registry)
    code, out = w.plasma("uninstall", "--apply")
    check("pre--P row, %s: exit 0 -- exit %d: %s" % (tag, code, sandbox.tail(out, 3)), code == 0, out)
    check("pre--P row, %s: gone -- %s" % (tag, settings_rows(w)), old not in settings_rows(w), out)
    check("pre--P row, %s: no 'edited, left in place' line -- %s" % (tag, bang_lines(out, "SessionStart", "edited")),
          not bang_lines(out, "SessionStart", "edited"), out)

# F6 and F8: the pointer block is plasma's pair only when AGENTS.md holds exactly one BEGIN and one END, BEGIN first;
# otherwise the file is left and named. Red on 34c191b: A: 'IMPORTANT USER NOTE' deleted and the sentence cut;
# B: the first pair removed, the second pair left unnamed.
w = World("markers")
md = os.path.join(w.app, "AGENTS.md")
synced = read(md)
block = synced[synced.index(BEGIN_MARK):synced.index(END_MARK) + len(END_MARK)]
check("control: the synced AGENTS.md holds plasma's block", block.startswith(BEGIN_MARK) and block.endswith(END_MARK))
quoted = "# app\n\nplasma puts its block between %s markers.\n\nIMPORTANT USER NOTE: never commit the staging database.\n\n%s\n" % (BEGIN_MARK, block)
write(md, quoted)
code, out = w.plasma("uninstall", "--apply")
check("a stray BEGIN before plasma's block: AGENTS.md untouched and named -- %r" % read(md)[:120],
      read(md) == quoted and bang_lines(out, "AGENTS.md"), out)
twice = "%s\n\nMY NOTES\n\n%s\n" % (block, block)
write(md, twice)
code, out = w.plasma("uninstall", "--apply")
check("a block pasted twice: AGENTS.md untouched and named -- %r" % read(md)[:120], read(md) == twice and bang_lines(out, "AGENTS.md"), out)

# Unmigrated CLAUDE.md still holding plasma's pointer block: uninstall removes it too and leaves the user's text.
w = World("unmigrated-claude-md")
cmd = os.path.join(w.app, "CLAUDE.md")
write(cmd, "# unmigrated app\n\n%s\n" % block)
code, out = w.plasma("uninstall", "--apply")
check("unmigrated CLAUDE.md: pointer block goes, user text stays -- %r" % read(cmd)[:120],
      code == 0 and read(cmd) == "# unmigrated app\n", out)

# A pointer block fenced by the old LIFEOS-SYSTEM-POINTER pair (written before the rename to PLASMA-SYSTEM-POINTER) is
# removed like the new one, the user's text kept; an old and a new block in one file is left and named.
# Red before uninstall knew the old pair: the old block stayed in the file.
w = World("oldmarkers")
md = os.path.join(w.app, "AGENTS.md")
synced = read(md)
block = synced[synced.index(BEGIN_MARK):synced.index(END_MARK) + len(END_MARK)]
OLD_BEGIN, OLD_END = system_doc.OLD_BEGIN, system_doc.OLD_END
old_block = block.replace(BEGIN_MARK, OLD_BEGIN).replace(END_MARK, OLD_END)
check("control: the old block differs from the new", old_block != block and OLD_BEGIN in old_block and BEGIN_MARK not in old_block)
write(md, "# app\n\nMY NOTES\n\n%s\n" % old_block)
code, out = w.plasma("uninstall", "--apply")
check("old markers: the block goes, the user's text stays -- %r" % read(md)[:120],
      read(md) == "# app\n\nMY NOTES\n", out)
w = World("oldmarkers-mixed")
md = os.path.join(w.app, "AGENTS.md")
synced = read(md)
block = synced[synced.index(BEGIN_MARK):synced.index(END_MARK) + len(END_MARK)]
mixed = "%s\n\nMY NOTES\n\n%s\n" % (block.replace(BEGIN_MARK, OLD_BEGIN).replace(END_MARK, OLD_END), block)
write(md, mixed)
code, out = w.plasma("uninstall", "--apply")
check("one old and one new block: AGENTS.md untouched and named -- %r" % read(md)[:120], read(md) == mixed and bang_lines(out, "AGENTS.md"), out)

# F9: the canonical config/AGENT-SYSTEM.md is missing. Red on 34c191b: 'Traceback ... FileNotFoundError' in both runs.
w = World("nodoc")
os.rename(os.path.join(w.stack, "config", "AGENT-SYSTEM.md"), os.path.join(w.top, "AGENT-SYSTEM.md.aside"))
for args in ((), ("--apply",)):
    code, out = w.plasma("uninstall", *args)
    check("canonical doc missing %s: no traceback, a '  ! ' line, exit 1 -- exit %d: %s" % (args, code, sandbox.tail(out, 3)),
          "Traceback" not in out and code == 1 and bang_lines(out, "AGENT-SYSTEM.md"), out)
check("canonical doc missing: the project's copy stays", os.path.isfile(os.path.join(w.app, ".claude", "AGENT-SYSTEM.md")))
# The same for one that is not UTF-8 (Codex's review). Red before its fix: 'UnicodeDecodeError' traceback.
with open(os.path.join(w.stack, "config", "AGENT-SYSTEM.md"), "wb") as fh:
    fh.write(b"\xff\xfe not utf-8")
code, out = w.plasma("uninstall")
check("canonical doc not UTF-8: no traceback, a '  ! ' line, exit 1 -- exit %d: %s" % (code, sandbox.tail(out, 3)),
      "Traceback" not in out and code == 1 and bang_lines(out, "AGENT-SYSTEM.md"), out)

# A project frozen before the canonical doc moved from docs/ to config/ keeps a copy whose banner names docs/AGENT-SYSTEM.md (the
# sync never rewrites a frozen project); that copy is still plasma's, so uninstall removes it (Gemini's review of PR 281).
# Seen failing on 4246928: "FAIL a copy whose banner names docs/AGENT-SYSTEM.md is removed" ("104 checks, 1 failed").
w = World("olddocbanner")
copy = os.path.join(w.app, ".claude", "AGENT-SYSTEM.md")
synced = read(copy)
check("olddocbanner: the synced copy's banner names config/AGENT-SYSTEM.md", "/config/AGENT-SYSTEM.md by " in synced, synced[:200])
# a frozen copy's banner names the checkout's docs/ (what the engine's other banner, system_doc.BANNERS, holds), not the stack's config/
stack_fs, root_fs = w.stack.replace("\\", "/"), w.root.replace("\\", "/")
write(copy, synced.replace("from %s/config/AGENT-SYSTEM.md by " % stack_fs, "from %s/docs/AGENT-SYSTEM.md by " % root_fs, 1))
check("olddocbanner: the copy now names the checkout's docs/", "%s/docs/AGENT-SYSTEM.md by " % root_fs in read(copy), read(copy)[:200])
code, out = w.plasma("uninstall", "--apply")
check("a copy whose banner names docs/AGENT-SYSTEM.md is removed -- %s" % sandbox.tail(out, 3), not os.path.lexists(copy), out)

# A copy the user edited is not plasma's: uninstall leaves it and names it (Gemini's re-check of PR 281: no check held this).
# Seen failing on the mutant "ours = True": "FAIL an edited copy of AGENT-SYSTEM.md stays and is named" (106 checks, 1 failed).
w = World("editedcopy")
copy = os.path.join(w.app, ".claude", "AGENT-SYSTEM.md")
write(copy, read(copy) + "MY NOTE\n")
code, out = w.plasma("uninstall", "--apply")
check("an edited copy of AGENT-SYSTEM.md stays and is named -- %s" % sandbox.tail(out, 3),
      os.path.isfile(copy) and read(copy).endswith("MY NOTE\n") and bang_lines(out, "AGENT-SYSTEM.md"), out)

# F11 and F17: ~/.cache/plasma and ~/.plasma/state as links are removed as links, their targets kept.
# Red on 34c191b: 'OSError: Cannot call rmtree on a symbolic link', exit 1, the SessionStart row and the record left.
w = World("symdirs")
cache, state = os.path.join(w.home, ".cache", "plasma"), os.path.dirname(w.registry)
elsewhere = os.path.join(w.top, "elsewhere")
os.makedirs(elsewhere)
for d, n in ((cache, "cache"), (state, "state")):
    shutil.move(d, os.path.join(elsewhere, n))
    sandbox.link(os.path.join(elsewhere, n), d)
code, out = w.plasma("uninstall", "--apply")
check("symlinked cache and state dirs: no traceback, exit 0 -- exit %d: %s" % (code, sandbox.tail(out, 3)), "Traceback" not in out and code == 0, out)
check("symlinked cache and state dirs: the links are gone -- %s" % [os.path.lexists(d) for d in (cache, state)],
      not os.path.lexists(cache) and not os.path.lexists(state))
check("symlinked cache and state dirs: their targets stay", all(os.path.isdir(os.path.join(elsewhere, n)) for n in ("cache", "state")))
check("symlinked cache and state dirs: the SessionStart row is gone", not settings_rows(w))

# F12: a second whole uninstall finds nothing left of plasma: exit 0, no FAIL, the state directory not made and unmade.
# Red on 34c191b: exit 1, 'FAIL: looked at zero: no ownership record and nothing plasma made by construction' and
# '~/.plasma/state -> remove' printed for the directory the run's own lock made.
w = World("twice")
code, out = w.plasma("uninstall", "--apply")
code, out = w.plasma("uninstall", "--apply")
check("second whole uninstall: exit 0, nothing left of plasma -- exit %d: %s" % (code, sandbox.tail(out, 4)),
      code == 0 and "nothing left of plasma" in out and "FAIL" not in out, out)
check("second whole uninstall: no line for the state directory, and none left",
      ".plasma/state ->" not in out and not os.path.lexists(os.path.dirname(w.registry)), out)

# F18: the record is read under lib.lock. The driver stands for a sync that recorded a claim just before uninstall got
# the lock. Red on 34c191b: extra.txt is still there, its claim missing from the record uninstall read before the lock.
w = World("race")
extra = os.path.join(w.home, "extra.txt")
write(extra, "plasma wrote this\n")
driver = r"""
import argparse, contextlib, sys
sys.path.insert(0, %r)
from plasma import lib, owned, uninstall
orig = lib.lock
@contextlib.contextmanager
def racing(*a, **k):
    with orig(*a, **k):
        owned.record(%r, [owned.claim("file", [], "plasma wrote this\n", "core")], True)
        yield
lib.lock = racing
sys.exit(uninstall.main(argparse.Namespace(integration=None, project=None, apply=True)))
""" % (w.root, extra)
r = subprocess.run([sys.executable, "-c", driver], cwd=w.root, env=w.env, capture_output=True, text=True, timeout=600)
check("race: exit 0 -- exit %d: %s" % (r.returncode, sandbox.tail(r.stdout + r.stderr, 3)), r.returncode == 0, r.stdout + r.stderr)
check("race: a claim recorded before the lock was taken is removed", not os.path.exists(extra), r.stdout)

# ---------------------------------------------------------------- negative controls
# removable() ignoring the digest: the edited env goes, which the main world's check catches.
m = World("mutant")
m.hand_edits()
src = os.path.join(m.root, "plasma", "owned.py")
text = read(src)
anchor = '    return digest(current_value) == c["sum"]\n'
check("control: the removable() anchor occurs once", text.count(anchor) == 1)
write(src, text.replace(anchor, "    return True\n"))
code, out = m.plasma("uninstall", "--apply")
sl = load(m.slp) if os.path.exists(m.slp) else {}
check("control: removable() ignoring the digest deletes the edited env (red for the main world) -- env %r" % sl.get("env"),
      "env" not in sl, out)

# No record: the claim part is NOT RUN, NOT ARMED, the by-construction part still runs and counts.
n = World("norecord")
os.remove(n.registry)
code, out = n.plasma("uninstall")
seen = looked(out)
check("no record: the claim part says NOT RUN, NOT ARMED -- %s" % sandbox.tail(out, 4), "NOT RUN, NOT ARMED" in out, out)
check("no record: the by-construction count is above 0, exit 0 -- exit %d, %r" % (code, seen),
      code == 0 and seen is not None and seen[1] > 0, out)

# Nothing there: a whole uninstall says so and exits 0; a scoped one that looked at zero is still a FAIL.
def unquoted(out):
    """argparse quotes the choices from Python 3.13 on (`choose from 'codex', ...`) and not before (3.12 on the CI runner, 3.15 here):
    the choice that was refused keeps its quotes, the list of the valid ones is compared without them. Red on the 3.12 runner before:
    "FAIL --integration caveman: argparse refuses it, exit 2 -- exit 2: ... invalid choice: 'caveman' (choose from codex, agy, consent)"."""
    return re.sub(r"(choose from )(.*)\)", lambda m: m.group(1) + m.group(2).replace("'", "") + ")", out)


e = World("empty", sync=False)
code, out = e.plasma("uninstall")
check("an empty world, whole: exit 0, nothing left of plasma -- exit %d: %s" % (code, sandbox.tail(out, 3)),
      code == 0 and "nothing left of plasma" in out and "FAIL" not in out, out)
# Retired integrations (caveman, gsd, mempalace) are no longer valid choices; the exact choices list pins all three are absent.
# Red with "caveman" put back in lib.INTEGRATIONS: "exit 1: looked at 0 claim(s) and 0 item(s) plasma made by construction | FAIL: looked at zero".
# D5: gsd is no longer an integration either. On 987388c it was a valid choice and this command exited 1 with "looked at zero", so this check read
# "FAIL --integration gsd: argparse refuses it, exit 2 -- exit 1: ... looked at zero".
# MemPalace is retired: no longer a choice either. Red on 70059b8 (a valid choice): the command exits 1 with "looked at zero", so this check read
# "FAIL --integration mempalace: argparse refuses it, exit 2 -- exit 1: ... looked at zero".
code, out = e.plasma("uninstall", "--integration", "caveman")
check("--integration caveman: argparse refuses it, exit 2 -- exit %d: %s" % (code, sandbox.tail(out, 2)),
      code == 2 and "invalid choice: 'caveman' (choose from codex, agy, consent)" in unquoted(out), out)
code, out = e.plasma("uninstall", "--integration", "consent")
check("an empty world, --integration consent: FAIL, looked at zero, exit 1 -- exit %d: %s" % (code, sandbox.tail(out, 3)),
      code == 1 and "FAIL" in out and "looked at zero" in out, out)

# The user's own user-scope MCP servers (top-level mcpServers of ~/.claude.json) that the first sync clears: a copy is kept outside
# ~/.plasma/state, and an uninstall deletes neither the copy nor the .bak that holds them. Red before: "FAIL user-scope servers: a copy is kept
# -- False" and "FAIL uninstall keeps the .bak that holds the user's servers -- False" (the .bak was deleted, the servers gone for good).
u = World("userscope", sync=False)
write_json(u.cj, {"numStartups": 3, "mcpServers": {"mine": {"type": "stdio", "command": "echo"}}, "projects": {}})
code, out = u.plasma("sync", "--all", "--apply")
copy = os.path.join(u.machine, "credentials", "user-scope-mcp-servers.json")
check("user-scope servers: a copy is kept in ~/.plasma/credentials", os.path.exists(copy) and "mine" in (load(copy) if os.path.exists(copy) else {}), out)
check("user-scope servers: the sync names where the copy is", "user-scope-mcp-servers.json" in out, out)
check("user-scope servers: cleared from ~/.claude.json, as before", not load(u.cj).get("mcpServers"))
code, out = u.plasma("uninstall", "--apply")
check("uninstall keeps the .bak that holds the user's servers", os.path.exists(u.cj + ".bak") and "mine" in (load(u.cj + ".bak") or {}).get("mcpServers", {}), out)
check("uninstall keeps the copy of the user's servers", os.path.exists(copy))
check("uninstall says it kept the .bak", "kept, it holds your user-scope MCP servers" in out, out)

# PR 496 review. (1) The copy holds inline secrets, so the guard must refuse a Read of it: it lives under ~/.plasma/credentials.
# Seen failing at the PR head (copy in ~/.plasma/data): the guard answered rc 0 to a Read of it.
where = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, %r)\nfrom plasma import mcp\nprint(mcp.user_scope_copy())" % u.root], cwd=u.root, env=u.env,
                       capture_output=True, text=True).stdout.strip()  # the path the engine writes, whatever it is
p = subprocess.run([sys.executable, os.path.join(u.root, "hooks", "guard_tool_use.py")], capture_output=True, text=True, env=dict(u.env, HOME=u.home, USERPROFILE=u.home),
                   input=json.dumps({"tool_name": "Read", "tool_input": {"file_path": where}, "cwd": u.app}))
check("user-scope copy: the guard blocks a Read of %s -- rc %s %s" % (where, p.returncode, p.stderr[-200:]), where and p.returncode == 2)
if os.name == "posix":
    check("user-scope copy: mode 600", os.stat(copy).st_mode & 0o777 == 0o600, oct(os.stat(copy).st_mode))
# (3) a machine whose .bak holds the servers but that has no copy (installed before the copy existed): no "(a copy of them is in" clause.
# Seen failing at the PR head: the clause named a file that does not exist.
m = World("nocopy", sync=False)
write_json(m.cj, {"numStartups": 3, "mcpServers": {"mine": {"type": "stdio", "command": "echo"}}, "projects": {}})
code, out = m.plasma("sync", "--all", "--apply")
os.remove(os.path.join(m.machine, "credentials", "user-scope-mcp-servers.json"))
code, out = m.plasma("uninstall", "--apply")
check("uninstall without a copy: kept line printed, no clause naming a missing copy", "kept, it holds your user-scope MCP servers" in out and "a copy of them is in" not in out, out)
# (2) a malformed copy is not overwritten, the run says so, and the user-scope servers are not cleared.
# Seen failing at the PR head: the copy became {"mine": ...} (earlier servers lost) and ~/.claude.json lost its mcpServers.
b = World("badcopy", sync=False)
bad = os.path.join(b.machine, "credentials", "user-scope-mcp-servers.json")
os.makedirs(os.path.dirname(bad), exist_ok=True)
write(bad, "{not json")
write_json(b.cj, {"numStartups": 3, "mcpServers": {"mine": {"type": "stdio", "command": "echo"}}, "projects": {}})
code, out = b.plasma("sync", "--all", "--apply")
check("malformed copy: left untouched", open(bad, encoding="utf-8").read() == "{not json", open(bad, encoding="utf-8").read())
check("malformed copy: a ! line names the file", any(l.lstrip().startswith("!") and "user-scope-mcp-servers.json" in l for l in out.splitlines()), out)
check("malformed copy: the user-scope servers are not cleared", "mine" in (load(b.cj).get("mcpServers") or {}), load(b.cj))
# a dry-run writes no copy
d = World("dryrun", sync=False)
write_json(d.cj, {"numStartups": 3, "mcpServers": {"mine": {"type": "stdio", "command": "echo"}}, "projects": {}})
code, out = d.plasma("sync", "--all")
check("dry-run: no copy written", not os.path.exists(os.path.join(d.machine, "credentials", "user-scope-mcp-servers.json")), out)

# A folder of a mise `http:` install may be a person's own tool, and on Windows mise keeps them under %LOCALAPPDATA%. Red before:
# "a mise http: install is named as maybe one's own -- []" on Windows, and with "a plugin's install by mise" elsewhere.
u = World("mise-http", sync=False)
os.makedirs(os.path.join(u.home, *(("AppData", "Local") if os.name == "nt" else (".local", "share")), "mise", "installs", "http-toytool"))
code, out = u.plasma("uninstall")
named = [l for l in out.splitlines() if "http-toytool" in l]
check("a mise http: install is named as maybe one's own -- %s" % named, len(named) == 1 and "or your own" in named[0], out)

# ~/.plasma deleted by hand and the record with it: a server of the stack's registry in a project's entry of ~/.claude.json is on no record, so
# it stays, and the list of what stays names it with its command, never its value. Red before: "lost record: the server that stays is named
# with its command -- []".
w = shared_world("lost-record")
reg_file = os.path.join(w.stack, "config", "mcp-registry.json")
reg = load(reg_file)
reg["servers"]["toy-sec"] = {"command": sys.executable, "args": ["-c", "pass"], "env": {"TOKEN": "${TOY_TOKEN}"}}
write_json(reg_file, reg)
store = os.path.join(w.machine, "credentials", "secrets.json")
write_json(store, {"TOY_TOKEN": "fake-old-value"})
project(w, "app", servers=["toy-py", "toy-sec"])
sync(w, "lost record")
code, out = w.plasma("uninstall")
check("lost record: with the record there, nothing is named (control)", code == 0 and "claude mcp remove" not in out, sandbox.tail(out, 8))
project(w, "app", frozen=True)
shutil.rmtree(w.machine)
write_json(store, {})
doc = load(w.cj)
doc["projects"][w.app.replace("\\", "/")]["mcpServers"]["mine"] = {"command": "x"}
write_json(w.cj, doc)
# An integration's uninstall is not about the projects' servers, so it names none. Red before: "FAIL lost record: --integration names no
# project's server -- ... server toy-py of ... claude mcp remove -s local toy-py".
w.set_integration("codex", False)
code, out = w.plasma("uninstall", "--integration", "codex")
check("lost record: --integration names no project's server", "looked at" in out and "claude mcp remove" not in out, out)
# The last two find nothing else of plasma, and name the servers all the same. Red before: "FAIL lost record: the server that stays is named
# with its command -- []" for the project, and "FAIL lost record: with a server named, it is not said that nothing is left".
for args in (["uninstall", "app"], ["uninstall", "--apply"], ["uninstall", "app"], ["uninstall"]):
    code, out = w.plasma(*args)
    named = [l for l in out.splitlines() if "claude mcp remove -s local" in l]
    check("lost record: the server that stays is named with its command -- %s" % named,
          [l.split("remove -s local ")[1] for l in named] == ["toy-py", "toy-sec"] and all(lib.short(w.app) in l for l in named), out)
    check("lost record: no value and no server of another name is printed", "fake-old-value" not in out and "mine" not in out, out)
    check("lost record: with a server named, it is not said that nothing is left", "nothing left of plasma" not in out, out)
check("lost record: what is not on record is not removed",
      sorted(load(w.cj)["projects"][w.app.replace("\\", "/")]["mcpServers"]) == ["mine", "toy-py", "toy-sec"])

print("%d checks, %d failed" % (n_checks[0], len(failures)))
sandbox.cleanup(bool(failures))
sys.exit(1 if failures else 0)
