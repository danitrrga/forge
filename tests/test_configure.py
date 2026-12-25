#!/usr/bin/env python3
"""`plasma list` (every project, one project) and `plasma config` by flags (plasma/configure.py, plasma/render.py's cards).

The world is a toy (tests/sandbox.py): an engine copy, a toy HOME with the skills toy-common, toy-a .. toy-e, and these projects:
`multi` (an extras row `@TOYSET`, `toy-c`; two profiles), `plain` (no extras row: its own skills_keep, a server, two options),
`profiled` (an extras row holding `toy-c`, and the profile `x`, whose row holds `toy-c` too), `bare` (no skills_keep: every global
skill) and `frozen-p`. Their files are behind the skill tables of config/plasma.json (`multi` lists no skill), as any project's are: the
layers are computed when a project is read, so what a project keeps is read with `plasma list NAME --json` (World.kept). `plasma sync
--apply --all` runs once before a case starts. Every command runs the copy's bin/plasma with only the toy HOME's environment.

Cases (the plan's control list of 4.4 U3b; (h), the screen, belongs to the second half):
  a  `plasma list` and `plasma list NAME`: the readable view and --json say the same, key by key.
  b  a common skill goes off through skill_keep.common_opt_out (plasma.json), never by editing the project's skills_keep, and project
     files that are behind the tables neither stop the change nor are rewritten by it; a skill in an extras row is removed from that
     row; a skill of a project with no row is removed from its own list. Seen failing while plasma config ran a script that wrote the
     layers into every project file: "FAIL b: plasma config plain --off skill:toy-common --apply exits 0 -- exit 1, stderr 'plasma config:
     sync_skill_keep.py --check exits 1 (plasma doctor's `skill keep` row) before this change, ...'".
  c  an unknown project, skill, server, set, option, type or profile is exit 2 naming the closest one and the list.
  f  the write rule: no terminal and no flag is a dry-run that changes no file; `--apply` and `--yes` write once; a file in another form is
     written whole in plasma's, said in one line; one with a key twice is refused.
  g  a skill that arrives through a set is refused (exit 2) with the tree intact and the two commands printed; each of them, run
     in a clean world, does what it says; a call with several flags in which one is refused writes none of them.
  i  `plasma config P @x --off skill:s` changes the profile's row and not the project's extras row.
  k  every printed undo, run as printed, restores the files; l  a server with a missing secret is refused; m  the last skills are
     not taken out; o  the rollback of the first file; differing  its own control; r  the screen's rows say where each skill comes from
     (seen failing with the origins read from the project file alone: "FAIL r: ... -- {'skill:toy-a': 'toy-a', ...");
     s  the skills of a project whose shared file sets `skills_keep` are refused, naming that file (seen failing: "FAIL s: --on
     skill:toy-b is exit 2, names the shared file and writes nothing -- exit 1, wrote: [...'plain.claude.json'..."), and so they are
     where there is no checkout to read it in (seen failing: "FAIL s: with no checkout ... -- exit 0, wrote: [...'plain.claude.json']").
  j  the rest of the refusals (a project that keeps every skill, a frozen project, a flag given on and off, a malformed TYPE:NAME,
     no flag and no terminal), `plasma list @` and `@NAME` as they were, and that no read changes a file.

Written first, run against master (3ecfca4), which has no `config` and no `plasma list` without @: 83 FAIL, among them
"a: plasma list lists the projects -- exit 2, stderr 'plasma list: no argument; it takes @ (this project's profiles) or @NAME (one
profile)'" and "b: plasma config plain --off skill:toy-common --apply exits 0 -- exit 2, stderr 'usage: plasma [-h] ... plasma:
error: argument cmd: invalid choice: 'config'...". Case j's pinned `plasma list @` text was taken from master before the change.
Negative controls, each a mutation made by hand in the engine, run once and not kept (the first message each produced):
  a  the readable card leaving out its last server -> "FAIL a: list, multi: the readable card and --json say the same -- human and
     json differ: servers"
  c  need() raising with no suggestion -> "FAIL c: config plain --off skill:toy-comon names the closest skill -- no suggestion in:
     plasma config: no skill 'toy-comon'"
  d  render.color_on() always true -> "FAIL d: no escape code into a pipe -- escape codes in piped output: '\x1b[1mbare\x1b[0m ..."
  k  skill_on doing nothing (and the verify step out) -> caught by case k ("FAIL k: ... after the undo every file is what it was")
  f  the write decision `go = yes` made `go = True` -> "FAIL f: and the world did not change -- dry-run wrote: ['plasma/config', ...]" and
     "FAIL f: in a terminal, n writes nothing -- wrote without asking: [...]"
  f  the staleness check of commit() out -> "FAIL f: a file changed while the owner decided is refused, exit 1, and not written over"
  g  plan() writing what it had applied before it re-raises a Refusal -> "FAIL g: a call with several flags in which one is refused
     writes none -- wrote despite refusal: exit 2; ['plasma/config', 'plasma/config/plasma.json']" (the first try passed: the refused
     flag was applied before any accepted one, so there was nothing to write; the case now puts toy-c before toy-a)
  i  cmd_config ignoring the @PROFILE -> "FAIL i: the project's extras row did not change -- profile change leaked to the project:
     {'multi.claude.json': ['@TOYSET', 'toy-c'], 'profiled.claude.json': ['toy-d']}"
Round of fixes after the review of the pull request (each assertion seen failing against 798896c, the merge of master into 84b5b22; 15 FAIL):
  k  every undo the command prints is RUN in the world and every file compared with before: "FAIL k: a set off and a skill of it on (the
     review's input): the printed undo `plasma config multi --on set:TOYSET --off skill:toy-b` runs -- exit 2: plasma config: skill
     'toy-b' of project 'multi' is kept after the change although it was asked off"; "FAIL k: a set off: after the undo every file is
     what it was -- differ: ['plasma.json']" (the set came back at the end of its row: `--on set:` now puts it after the sets there).
     The project file's `skills_keep` is compared sorted: a skill switched on again goes at the end of the project's own list.
  l  `--on server:X` with a missing secret: "FAIL l: ... is exit 2 and writes nothing -- exit 1, wrote: [...'plain.claude.json'...];
     plasma config: written, but plasma sync plain --apply exits 1"
  m  the last skills: "FAIL m: an extras row: taking out every skill is exit 2 and writes nothing -- exit 0, wrote: [...]"
  n  a file unreadable at the write: a traceback ending in `lib.Unreadable ... Permission denied: '@S@/<stack>/config/plasma.json'`
  o  the rollback of the first file (config/projects read-only, `--off set:TOYSET --on server:toy-two`): it passed at once, so its
     control is the rollback loop of _write taken out by hand: "FAIL o: both files are byte for byte as before -- differ: ['plasma.json']"
  differing  a card that lost its project name: "FAIL differing: a card that lost its project name is told apart" (the old check
     was "the name appears in the title", and the path contains the name).
Second round, after the external review (each assertion seen failing against fe9246a, 7 FAIL; messages cut):
  f  a row added to plasma.json while the owner decided, for a change written only to the project file: "FAIL f: a row added to
     plasma.json while the owner decided, ... is refused (exit 1) and nothing is written -- exit 0, project file changed"
  k  a project excluded from the common skills, row `@TOYSET`, `--off set:TOYSET --on skill:toy-b`: "FAIL k: the review's input: the
     printed undo `plasma config profiled --off skill:toy-b` runs -- exit 2: plasma config: project 'profiled' would be left with no
     skill at all"; the answer is now no command and the row as it was, by hand (checked against the file as it was, then put back
     by hand and compared). Control of the new sequence check: with `restores()` returning True at once, "FAIL k: the review's
     input: the printed undo `plasma config profiled --on set:TOYSET --off skill:toy-b` runs -- exit 2: ... is kept after the change
     although it was asked off" (5 FAIL)
  p  both writes failing (a driver makes lib.write_text raise ENOSPC): a traceback ending `OSError: [Errno 28] No space left on
     device` with no message; the message now names the file, the saved copy and the `cp` that puts it back (the copy is run)
  d  `plasma list` printing nothing: with `cards = ...; raise RuntimeError('boom')` planted, "FAIL d: plasma list into a pipe printed the
     cards (the check below has something to look at) -- plasma list did not print the cards: exit 1, stdout '', stderr 'Traceback"
     (the old check, "no escape code in out + err", passed on it)
"""
import hashlib
import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import sys

if os.name == "nt":
    print("NOT RUN, NOT ARMED: the cases use POSIX file modes and symbolic links, which Windows has not got")
    sys.exit(77)

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

failures = []
SKILLS = ("toy-common", "toy-a", "toy-b", "toy-c", "toy-d", "toy-e")
SETS = {"TOYSET": ["toy-a", "toy-b"], "SOLO": ["toy-e"]}
EXTRAS = {"multi.claude.json": ["@TOYSET", "toy-c"], "profiled.claude.json": ["toy-c", "toy-d"]}
REGISTRY = {"toy-echo": {"type": "stdio", "command": "toy-echo", "args": [], "env": {}},
            "toy-two": {"type": "stdio", "command": "toy-two", "args": [], "env": {}}}
DEFS = {"toy-b": {"description": "toy B", "color": "red", "skills": ["@TOYSET"], "plugins": ["p-def@m"], "server_kinds": ["analytics"],
                  "permissions": {"allow": ["Read"]}, "env": {"TOY_B": "1"}},
        "list": {"description": "named like the command", "color": "blue", "skills": ["toy-a"]},
        "x": {"description": "toy x", "color": "green", "skills": ["toy-a"]}}
PROJECTS = {
    "multi": {"skills_keep": [], "plugins_keep": ["p-def@m"], "servers": ["toy-echo"], "ui": True, "enableAllProjectMcpServers": True,
              "profiles": {"default": "code", "offered": {
                  "toy-b": {"skills": ["toy-c"], "plugins": ["toy-plugin@x"], "servers": {"analytics": "toy-echo"}}, "list": {}}}},
    "plain": {"skills_keep": ["toy-common", "toy-d"], "servers": ["toy-echo"], "ui": True, "command_guard": False},
    "profiled": {"skills_keep": [], "profiles": {"default": "code", "offered": {"x": {"skills": ["toy-c"]}}}},
    "bare": {},
    "frozen-p": {"frozen": True, "skills_keep": ["toy-common"]},
}


def check(name, ok, detail=""):
    if not ok:
        failures.append(name)
        print("FAIL %s -- %s" % (name, detail))


def read_json(p):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def write_json(p, doc):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


def read_text(p):
    with open(p, encoding="utf-8") as fh:
        return fh.read()


_WORLD_BASE = None


def _world_base():
    """Static template for World(): engine copy + seed + static config + skills + an empty git repo.
    Copied once per World() so copy_engine, seed, make_skill and project git-init do not repeat."""
    global _WORLD_BASE
    if _WORLD_BASE is None:
        base = sandbox.mkdtemp("plasma-conf-base-")
        fg, hm, empty = os.path.join(base, "plasma"), os.path.join(base, "home"), os.path.join(base, "empty-repo")
        stack, machine = sandbox.stack_of(hm), os.path.join(hm, ".plasma")  # the toy <stack> and ~/.plasma, inside the toy HOME
        sandbox.copy_engine(fg)
        sandbox.seed(fg, stack=stack)
        for s in SKILLS:
            sandbox.make_skill(os.path.join(hm, ".claude", "skills"), s)
        cfg = os.path.join(stack, "config")
        doc = read_json(os.path.join(cfg, "plasma.json"))
        doc["integrations"] = {}
        doc.pop("codex_harness", None)
        for group, names in SETS.items():  # a set is a group folder of skills/
            for n in names:
                sandbox.make_skill(os.path.join(stack, "skills", group), n)
        doc["skill_keep"]["extras"] = EXTRAS
        write_json(os.path.join(cfg, "plasma.json"), doc)
        write_json(os.path.join(cfg, "mcp-registry.json"), {"servers": REGISTRY})
        for f in os.listdir(os.path.join(cfg, "projects")):
            os.remove(os.path.join(cfg, "projects", f))
        for name, d in DEFS.items():
            write_json(os.path.join(cfg, "profile-defs", name + ".json"), d)
        os.makedirs(os.path.join(machine, "credentials"))
        write_json(os.path.join(machine, "credentials", "secrets.json"), {})
        os.makedirs(empty)
        sandbox.git(empty, "init", "-q")
        _WORLD_BASE = base
    return _WORLD_BASE


class World:
    """An engine copy, a toy HOME and the five projects above; `mutate` is one text replacement (file, old, new) in the copy."""

    def __init__(self, mutate=None):
        base = _world_base()
        self.root = sandbox.mkdtemp("plasma-conf-")
        self.plasma, self.home = os.path.join(self.root, "plasma"), os.path.join(self.root, "home")
        shutil.copytree(os.path.join(base, "plasma"), self.plasma)
        shutil.copytree(os.path.join(base, "home"), self.home)
        self.stack, self.machine = sandbox.stack_of(self.home), os.path.join(self.home, ".plasma")
        if mutate:
            rel, old, new = mutate
            p = os.path.join(self.plasma, rel)
            text = read_text(p)
            assert text.count(old) == 1, "the control's anchor is not in %s" % rel
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(text.replace(old, new))
        cfg = os.path.join(self.stack, "config")
        empty = os.path.join(base, "empty-repo")
        for name, body in PROJECTS.items():
            write_json(os.path.join(cfg, "projects", name + ".claude.json"), dict(body, project=name, project_path=self.pp(name)))
            shutil.copytree(empty, self.pp(name))
        sandbox.git(self.plasma, "init", "-q")
        sandbox.git(self.plasma, "add", "-A")
        sandbox.git(self.plasma, "commit", "-q", "-m", "sandbox")
        code, out, err = self.plasma_cmd(["sync", "--apply", "--all"])
        assert code == 0, "the world's first sync failed: %s%s" % (out, err)

    def pp(self, name):
        return os.path.join(self.root, "projects", name)

    def env(self, **extra):
        # The toy HOME's own mise and xdg dirs (ORDERS 21), and nothing of the real environment.
        return sandbox.bare_env(self.home, self.root, MISE_DATA_DIR=os.path.join(self.home, ".local", "share", "mise"),
                                MISE_SYSTEM_CONFIG_DIR=os.path.join(self.home, ".config", "mise-system"), **extra)

    def plasma_cmd(self, args, cwd=None, **env):
        """(exit code, stdout, stderr) of bin/plasma `args`, the world's root written @S@."""
        r = subprocess.run([sys.executable, os.path.join(self.plasma, "bin", "plasma")] + list(args), cwd=cwd or self.plasma,
                           env=self.env(**env), capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
        return r.returncode, r.stdout.replace(self.root, "@S@"), r.stderr.replace(self.root, "@S@")

    def doc(self):
        return read_json(os.path.join(self.stack, "config", "plasma.json"))

    def proj(self, name):
        return read_json(os.path.join(self.stack, "config", "projects", name + ".claude.json"))

    def kept(self, name):
        """The skills project `name` keeps as plasma reads it: its file with the tables of config/plasma.json on it."""
        code, out, err = self.plasma_cmd(["list", name, "--json"])
        assert code == 0, "plasma list %s failed: %s%s" % (name, out, err)
        return json.loads(out)["skills"]

    def plasma_text(self):
        return read_text(os.path.join(self.stack, "config", "plasma.json"))

    def settings_hash(self, name):
        with open(os.path.join(self.pp(name), ".claude", "settings.local.json"), "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()

    def tree(self):
        return sandbox.manifest(self.root)


def changed(a, b):
    return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))


# ---- the two views ---------------------------------------------------------------------------------------------------------

def parse_card(text):
    """{label: value text} of a card's labelled lines, and the title line under the key `title`."""
    out = {}
    for line in text.splitlines():
        m = re.match(r"^  ([a-z-]+)\s{2,}(.*)$", line)
        if m:
            out[m.group(1)] = m.group(2)
        elif line and not line.startswith(" ") and "title" not in out:
            out["title"] = line
    return out


def items(text):
    return set() if text in ("none", "") else set(text.split(", "))


def differing(js, human):
    """The keys of one card (JSON) whose value the readable text does not say; [] when they say the same."""
    h, bad = parse_card(human), []
    for key, val in js.items():
        label = key.replace("_", "-")
        txt = h.get(label, "")
        if key == "project":
            ok = h.get("title", "").split("  ")[0] == val
        elif key == "path":
            ok = h.get("title", "").split("  ")[1:2] == [val]
        elif key == "frozen":
            ok = ("frozen" in h.get("title", "")) == val
        elif key == "origins":
            ok = True  # said inside the skills line
        elif key == "skills" and isinstance(val, int):
            ok = txt.split()[:1] == [str(val)]
        elif key == "skills":
            ok = {i.split(" (")[0] for i in items(txt)} == set(val) or (val == ["*"] and txt.startswith("*"))
            for name, origin in (js.get("origins") or {}).items():
                ok = ok and ("%s (%s)" % (name, ",".join(origin))) in txt
        elif key == "profiles":
            ok = (txt == "none") if val is None else items(txt) == {val["default"] + " (default)"} | set(val["offered"])
        elif key == "options":
            ok = all(("%s %s" % (k, {True: "on", False: "off", None: "unset"}[v])) in txt for k, v in val.items())
        elif isinstance(val, list):
            ok = {i.split(" (")[0] for i in items(txt)} == set(val)
        else:
            ok = False
        if not ok:
            bad.append(key)
    return bad


def case_differing():
    """differing() must tell a card that lost its project name, or its path, from one that has them."""
    js = {"project": "multi", "path": "/srv/projects/multi", "frozen": False}
    good = "multi  /srv/projects/multi"
    check("differing: a card that has its name and path is the same", differing(js, good) == [], differing(js, good))
    for label, human in (("its project name", "/srv/projects/multi"), ("its path", "multi  /srv/other"), ("both", "")):
        bad = differing(js, human)
        # Control: the old check ("the name appears in the title") passed all three of these; it fails with `a card that lost ...`.
        check("differing: a card that lost %s is told apart" % label, bad != [], "a card that lost %s says the same as the JSON" % label)


def case_a(w):
    code, out, err = w.plasma_cmd(["list"])
    check("a: plasma list lists the projects", code == 0 and all(n in out for n in PROJECTS), "exit %d, stdout %r, stderr %r" % (code, out, err))
    code, js_out, err = w.plasma_cmd(["list", "--json"])
    cards = json.loads(js_out) if code == 0 else None
    check("a: plasma list --json is one short card per project, by name", cards is not None and [c["project"] for c in cards] == sorted(PROJECTS),
          (code, js_out, err))
    code, names, err = w.plasma_cmd(["list", "--names"])
    check("a: plasma list --names is the names, one per line", code == 0 and names.split("\n") == sorted(PROJECTS) + [""], (code, names, err))
    if cards:
        blocks = out.strip("\n").split("\n\n")
        check("a: one block per project in the readable list", len(blocks) == len(cards), "%d blocks for %d cards" % (len(blocks), len(cards)))
        for card, block in zip(cards, blocks):
            # Control: a view that leaves a server out of one of the two (the readable one) fails with `human and json differ: servers`.
            bad = differing(card, block)
            check("a: list, %s: the readable card and --json say the same" % card["project"], not bad, "human and json differ: %s" % ", ".join(bad))
        by = {c["project"]: c for c in cards}
        check("a: the short card says what it must", by["plain"]["servers"] == ["toy-echo"] and by["plain"]["skills"] == 2
              and by["plain"]["options"] == {"ui": True, "command_guard": False, "enableAllProjectMcpServers": None}
              and by["multi"]["profiles"] == {"default": "code", "offered": ["toy-b", "list"]} and by["bare"]["profiles"] is None
              and by["frozen-p"]["frozen"] is True and by["bare"]["skills"] == "*", by)
    for name in PROJECTS:
        code, out, err = w.plasma_cmd(["list", name])
        code2, js_out, err2 = w.plasma_cmd(["list", name, "--json"])
        card = json.loads(js_out) if code2 == 0 else None
        check("a: plasma list %s exits 0 in both forms" % name, code == 0 and code2 == 0 and card is not None, (code, err, code2, err2))
        if card:
            bad = differing(card, out)
            check("a: list %s, the readable card and --json say the same" % name, not bad, "human and json differ: %s" % ", ".join(bad))
            check("a: the full card of %s names where each skill comes from" % name,
                  isinstance(card["skills"], list) and ("origins" in card) == (name != "bare"), card)
    code, js_out, err = w.plasma_cmd(["list", "multi", "--json"])
    card = json.loads(js_out)
    check("a: multi's skills and where they come from",
          card["origins"] == {"toy-a": ["set:TOYSET"], "toy-b": ["set:TOYSET"], "toy-c": ["extras"], "toy-common": ["common"]}
          and sorted(card["skills"]) == ["toy-a", "toy-b", "toy-c", "toy-common"], card)
    check("a: and its sets", card["sets"] == ["TOYSET"], card)
    code, js_out, err = w.plasma_cmd(["list", "plain", "--json"])
    card = json.loads(js_out)
    check("a: plain's skills: the common one and its own", card["origins"] == {"toy-common": ["common", "project"], "toy-d": ["project"]}, card)


# ---- b: the layer that owns the data ---------------------------------------------------------------------------------------

def case_b():
    w = World()
    row0 = w.doc()["skill_keep"]["extras"]["multi.claude.json"]
    files = {n: w.proj(n) for n in PROJECTS}
    check("b: (control) a project's file is behind the tables", files["multi"]["skills_keep"] == [] and "toy-common" in w.kept("multi"), files["multi"])
    code, out, err = w.plasma_cmd(["config", "plain", "--off", "skill:toy-common", "--apply"])
    check("b: plasma config plain --off skill:toy-common --apply exits 0", code == 0, "exit %d, stderr %r, stdout %r" % (code, err, out))
    doc = w.doc()
    check("b: the opt-out is in plasma.json", doc["skill_keep"]["common_opt_out"].get("plain.claude.json") == ["toy-common"],
          doc["skill_keep"]["common_opt_out"])
    check("b: the project no longer keeps it, and keeps the rest", w.kept("plain") == ["toy-d"], w.kept("plain"))
    check("b: no project file was written", {n: w.proj(n) for n in PROJECTS} == files, [n for n in PROJECTS if w.proj(n) != files[n]])
    check("b: it said which layer it touched and the command that undoes it", "common_opt_out" in out and "plasma config plain --on skill:toy-common" in out, out)
    # A skill in an extras row: removed from the row (not opted out); a project with no row: its own list.
    code, out, err = w.plasma_cmd(["config", "multi", "--off", "skill:toy-c", "--apply"])
    doc = w.doc()
    check("b: a skill of an extras row is removed from the row", code == 0 and doc["skill_keep"]["extras"]["multi.claude.json"] == ["@TOYSET"]
          and "multi.claude.json" not in doc["skill_keep"]["common_opt_out"] and "toy-c" not in w.kept("multi"),
          (code, err, doc["skill_keep"]["extras"]["multi.claude.json"], w.kept("multi")))
    w.plasma_cmd(["config", "plain", "--on", "skill:toy-common", "--apply"])  # (toy-d is now the project's last skill: case m)
    code, out, err = w.plasma_cmd(["config", "plain", "--off", "skill:toy-d", "--apply"])
    check("b: a skill of a project with no row is removed from its own list", code == 0 and "toy-d" not in w.proj("plain")["skills_keep"],
          (code, err, w.proj("plain")["skills_keep"]))
    check("b: and plasma.json did not take it", "toy-d" not in json.dumps(w.doc()["skill_keep"]["common_opt_out"]), w.doc()["skill_keep"]["common_opt_out"])
    code, out, err = w.plasma_cmd(["config", "multi", "--on", "skill:toy-c", "--apply"])
    check("b: --on puts a skill back where it came from", code == 0 and w.doc()["skill_keep"]["extras"]["multi.claude.json"] == row0[:1] + ["toy-c"],
          (code, err, w.doc()["skill_keep"]["extras"]["multi.claude.json"]))
    return w


# ---- c: names that do not exist --------------------------------------------------------------------------------------------

def case_c(w):
    cases = (
        (["list", "mult"], "project", "multi"),
        (["config", "mult", "--off", "skill:toy-a"], "project", "multi"),
        (["config", "plain", "--off", "skill:toy-comon"], "skill", "toy-common"),
        (["config", "plain", "--on", "skill:toy-dd"], "skill", "toy-d"),
        (["config", "plain", "--on", "server:toy-ech"], "server", "toy-echo"),
        (["config", "plain", "--off", "server:toy-tw"], "server", "toy-two"),
        (["config", "multi", "--off", "set:TOYSE"], "set", "TOYSET"),
        (["config", "plain", "--off", "option:ui2"], "option", "ui"),
        (["config", "plain", "--off", "skil:toy-a"], "type", "skill"),
        (["config", "profiled", "@xx", "--off", "skill:toy-c"], "profile", "@x"),
    )
    for args, kind, near in cases:
        code, out, err = w.plasma_cmd(args)
        # Control: a message with no suggestion fails with `no suggestion in: <message>`.
        check("c: %s is exit 2" % " ".join(args), code == 2 and out == "", "exit %d, stdout %r, stderr %r" % (code, out, err))
        check("c: %s names the closest %s" % (" ".join(args), kind), ("did you mean '%s'?" % near) in err and "There are:" in err,
              "no suggestion in: %s" % err)
    code, out, err = w.plasma_cmd(["config", "plain", "--off", "skill:zzzz"])
    check("c: a name that is near nothing has no suggestion, and still the list", code == 2 and "did you mean" not in err and "There are:" in err, (code, err))


# ---- f: the write rule -----------------------------------------------------------------------------------------------------

def case_f():
    w = World()
    # A write that cannot be done (a checkout that may not write) is refused before anything is changed: a toy that makes may_write say no.
    code, out, err = w.plasma_cmd(["config", "plain", "--off", "skill:toy-d", "--apply"], HOME=w.home, XDG_CONFIG_HOME="/nonexistent-outside")
    check("f: a toy world whose environment points outside it writes nothing", code == 1 and w.proj("plain")["skills_keep"] == ["toy-common", "toy-d"]
          and "nothing written" in out + err, (code, out, err))
    flags = ["config", "plain", "--off", "skill:toy-common", "--off", "server:toy-echo", "--on", "option:command_guard"]
    before = w.tree()
    code, out, err = w.plasma_cmd(flags)
    check("f: no terminal and no --apply is exit 0 and says dry-run", code == 0 and "dry-run" in out and "--apply" in out, (code, out, err))
    check("f: and shows the equivalent command", "plasma config plain" in out and "--off skill:toy-common" in out, out)
    # Control: a version that writes in the dry-run fails with `dry-run wrote`.
    check("f: and the world did not change", w.tree() == before, "dry-run wrote: %s" % changed(before, w.tree()))
    code, out, err = w.plasma_cmd(flags + ["--apply"])
    after = w.tree()
    check("f: --apply writes", code == 0 and w.proj("plain")["servers"] == [] and w.proj("plain")["command_guard"] is True
          and w.doc()["skill_keep"]["common_opt_out"].get("plain.claude.json") == ["toy-common"], (code, out, err))
    code, out, err = w.plasma_cmd(flags + ["--apply"])
    check("f: the same call again changes nothing and says so", code == 0 and "nothing to change" in out and w.tree() == after,
          (code, out, err, changed(after, w.tree())))
    code, out, err = w.plasma_cmd(["config", "multi", "--off", "skill:toy-c", "--yes"])
    check("f: --yes writes too", code == 0 and "toy-c" not in w.kept("multi"), (code, out, err))
    # A file edited by hand (here its list on one line) is written whole in plasma's form, and the plan says so. Seen failing: "FAIL f: a project
    # file in another form: the dry-run says it is written whole -- (1, '', 'plasma config: ... is not in the form plasma writes it ...".
    path, doc = os.path.join(w.stack, "config", "projects", "plain.claude.json"), w.proj("plain")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    before = w.tree()
    code, out, err = w.plasma_cmd(["config", "plain", "--off", "option:ui"])
    said = [l for l in out.splitlines() if "written whole in plasma's form" in l]
    check("f: a project file in another form: the dry-run says it is written whole", code == 0 and len(said) == 1 and "plain.claude.json" in said[0]
          and w.tree() == before, (code, out, err))
    code, out, err = w.plasma_cmd(["config", "plain", "--off", "option:ui", "--apply"])
    check("f: and --apply writes it in plasma's form", code == 0 and read_text(path) == json.dumps(dict(doc, ui=False), indent=2, ensure_ascii=False) + "\n",
          (code, out, err, read_text(path)))
    code, out, err = w.plasma_cmd(["config", "plain", "--on", "option:ui"])
    check("f: a file in plasma's form gets no such line", code == 0 and "written whole" not in out, (code, out, err))
    # A key twice in one object: JSON readers take the last, so a write would delete the first. Refused, for `config` and for `new`. Control: with the
    # check out, "FAIL f: a key twice in the project file is refused, naming it, and nothing is written -- (0, ...".
    twice = '{"servers": ["toy-two"], ' + json.dumps(w.proj("plain"))[1:]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(twice)
    before = w.tree()
    for args in (["config", "plain", "--on", "option:ui", "--apply"], ["new", "@y", "--skills", "toy-a", "--server", "none", "--apply"]):
        code, out, err = w.plasma_cmd(args, cwd=w.pp("plain"))
        check("f: a key twice in the project file is refused, naming it, and nothing is written", code == 1 and "`servers` twice" in out + err
              and w.tree() == before, (args[0], code, out, err, changed(before, w.tree())))
    # Seen failing: "FAIL f: plasma new @y takes a file in another form, and says so -- (1, '! plasma new: ... is not in the form plasma writes it".
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    code, out, err = w.plasma_cmd(["new", "@y", "--skills", "toy-a", "--server", "none", "--apply"], cwd=w.pp("plain"))
    check("f: plasma new @y takes a file in another form, and says so", code == 0 and out.count("written whole in plasma's form") == 1
          and read_text(path) == json.dumps(w.proj("plain"), indent=2, ensure_ascii=False) + "\n", (code, out, err))


# ---- g: a skill that arrives through a set ---------------------------------------------------------------------------------

def case_g():
    w = World()
    before = w.tree()
    args = ["config", "multi", "--off", "skill:toy-a", "--apply"]
    code, out, err = w.plasma_cmd(args)
    check("g: a skill from a set is exit 2", code == 2 and out == "", (code, out, err))
    check("g: it names the set", "TOYSET" in err and "toy-a" in err, err)
    check("g: the tree is intact", w.tree() == before, "wrote despite refusal: %s" % changed(before, w.tree()))
    cmds = [l.strip() for l in err.splitlines() if l.strip().startswith("plasma config ")]
    check("g: the two commands that work are printed", len(cmds) == 2 and cmds[0] == "plasma config multi --off set:TOYSET"
          and cmds[1] == "plasma config multi --off set:TOYSET --on skill:toy-b", cmds)
    # A refused flag among accepted ones writes none of them (toy-c is accepted and applied first, toy-a refused after it).
    before = w.tree()
    code, out, err = w.plasma_cmd(["config", "multi", "--off", "server:toy-echo", "--off", "skill:toy-c", "--off", "skill:toy-a", "--apply"])
    # Control: a version that writes the first flag before refusing the second fails with `wrote despite refusal`.
    check("g: a call with several flags in which one is refused writes none", code == 2 and w.tree() == before,
          "wrote despite refusal: exit %d; %s" % (code, changed(before, w.tree())))
    code, out, err = w.plasma_cmd(["config", "multi", "--off", "skill:toy-a", "--off", "set:TOYSET", "--apply"])
    check("g: ... but with the set switched off in the same call the skill goes", code == 0 and "toy-a" not in w.kept("multi"),
          (code, out, err))
    for i, cmd in enumerate(cmds):
        c = World()
        argv = shlex.split(cmd)[1:] + ["--apply"]
        code, out, err = c.plasma_cmd(argv)
        kept = c.kept("multi")
        check("g: printed command %d runs" % (i + 1), code == 0, (cmd, code, out, err))
        check("g: printed command %d: toy-a is off in what is resolved" % (i + 1), "toy-a" not in kept, kept)
        if i == 0:
            check("g: printed command 1: the whole set is off, the rest stays", "toy-b" not in kept and "toy-c" in kept and "toy-common" in kept, kept)
        else:
            check("g: printed command 2: the others of the set stay", "toy-b" in kept and "toy-c" in kept and "toy-common" in kept, kept)
    # A skill that arrives through a set but is also a common skill goes off through the opt-out: no refusal.
    # (SOLO is not in multi's row, so `--on set:SOLO` adds it; its one member has no other member: the first command is the only one.)
    c = World()
    code, out, err = c.plasma_cmd(["config", "multi", "--on", "set:SOLO", "--apply"])
    check("g: --on set:NAME adds @NAME to the row", code == 0 and c.doc()["skill_keep"]["extras"]["multi.claude.json"] == ["@TOYSET", "@SOLO", "toy-c"]
          and "toy-e" in c.kept("multi"), (code, err, c.doc()["skill_keep"]["extras"]["multi.claude.json"]))
    code, out, err = c.plasma_cmd(["config", "multi", "--off", "skill:toy-e"])
    check("g: a one-member set: one command", code == 2 and len([l for l in err.splitlines() if l.strip().startswith("plasma config ")]) == 1, (code, err))


# ---- k: every printed undo works when run as printed -----------------------------------------------------------------------

def snapshot(w, name):
    """The files an undo must restore, as text. The order of the project file's `skills_keep` is not compared (a skill switched on
    again goes at its end, whatever its place was); the rows of plasma.json are."""
    proj = json.loads(read_text(os.path.join(w.stack, "config", "projects", name + ".claude.json")))
    if isinstance(proj.get("skills_keep"), list):
        proj["skills_keep"] = sorted(proj["skills_keep"])
    return {"plasma.json": w.plasma_text(), "project file": json.dumps(proj, indent=2), "settings.local.json": w.settings_hash(name)}


def case_k():
    cases = (
        ("a common skill", ["plain"], [], ["--off", "skill:toy-common"]),
        ("a skill of an extras row", ["multi"], [], ["--off", "skill:toy-c"]),
        ("a skill of a project's own list", ["plain"], [], ["--off", "skill:toy-d"]),
        ("a skill put on", ["plain"], [], ["--on", "skill:toy-a"]),
        ("a server and an option off", ["plain"], [], ["--off", "server:toy-echo", "--off", "option:ui"]),
        ("a server and an option on", ["plain"], [], ["--on", "server:toy-two", "--on", "option:command_guard"]),
        ("a set off", ["multi"], [], ["--off", "set:TOYSET"]),
        ("a set on", ["multi"], [], ["--on", "set:SOLO"]),
        ("a set off and a skill of it on (the review's input)", ["multi"], [], ["--off", "set:TOYSET", "--on", "skill:toy-b"]),
        ("a set and one of its skills off", ["multi"], [], ["--off", "skill:toy-a", "--off", "set:TOYSET"]),
        ("a profile's skill off", ["profiled", "@x"], [], ["--off", "skill:toy-c"]),
        ("a profile's skill on", ["profiled", "@x"], [], ["--on", "skill:toy-b"]),
        ("a profile's set off and a skill of it on", ["profiled", "@x"], [["profiled", "@x", "--on", "set:TOYSET"]],
         ["--off", "set:TOYSET", "--on", "skill:toy-b"]),
    )
    w = World()
    for label, target, setup, flags in cases:
        for step in setup:
            code, out, err = w.plasma_cmd(["config"] + step + ["--apply"])
            assert code == 0, "the setup of %s failed: %s%s" % (label, out, err)
        _, restored = check_undo(label, w, target, flags)
        if not restored:
            w = World()
    case_k_excluded()


def walk(doc, path):
    """(present, value) of `path` (a list of keys) in `doc`."""
    for key in path:
        if not isinstance(doc, dict) or key not in doc:
            return False, None
        doc = doc[key]
    return True, doc


def check_undo(label, w, target, flags):
    """Run `plasma config TARGET FLAGS --apply --json`, then every undo it printed as printed; every file is then what it was. Where it
    printed no command and said `by hand` (no order of commands restores the row), the places it names are checked against the
    files as they were, and put back by hand (the file edited as the line says) the files are what they were too. Returns the doc."""
    name = target[0]
    before = snapshot(w, name)
    docs0 = {"config/plasma.json": json.loads(before["plasma.json"]), "config/projects/%s.claude.json" % name: w.proj(name)}
    code, out, err = w.plasma_cmd(["config"] + target + flags + ["--apply", "--json"])
    mid = snapshot(w, name)
    check("k: %s: the change exits 0 and changes a file" % label, code == 0 and mid != before, (code, out, err))
    if len(target) == 1 and any(f.startswith(("skill:", "set:")) for f in flags):
        check("k: %s: settings.local.json changed before the undo (the control of the undo)" % label,
              mid["settings.local.json"] != before["settings.local.json"], "settings.local.json did not change")
    doc = json.loads(out) if code == 0 else {}
    cmds, by_hand = doc.get("undo") or [], doc.get("undo_by_hand") or []
    check("k: %s: an undo is printed (commands, or the places to put back by hand)" % label, bool(cmds) != bool(by_hand), (cmds, by_hand))
    for cmd in cmds:
        code, out2, err2 = w.plasma_cmd(shlex.split(cmd)[1:] + ["--apply"])
        # Control: the old undo (every flag flipped in one command) exits 2 here with `skill 'toy-b' of project 'multi' is kept
        # after the change although it was asked off`.
        check("k: %s: the printed undo `%s` runs" % (label, cmd), code == 0, "exit %d: %s%s" % (code, out2, err2))
    if by_hand:
        check("k: %s: the by-hand line says so in the readable output" % label, "by hand" in err and all(b["where"] in err for b in by_hand), err)
        for b in by_hand:
            present, was = walk(docs0[b["file"]], b["path"])
            check("k: %s: `%s` names the row as it was" % (label, b["where"]), present == (not b["absent"]) and (not present or was == b["was"]),
                  "printed %r (absent %r), the file had %r (present %r)" % (b["was"], b["absent"], was, present))
            target_doc = json.loads(read_text(os.path.join(w.stack, b["file"])))
            node = target_doc
            for key in b["path"][:-1]:
                node = node[key]
            if b["absent"]:
                node.pop(b["path"][-1], None)
            else:
                node[b["path"][-1]] = b["was"]
            write_json(os.path.join(w.stack, b["file"]), target_doc)
        code, out3, err3 = w.plasma_cmd(["sync", name, "--apply"])
        check("k: %s: put back by hand, plasma sync runs" % label, code == 0, (out3, err3))
    after = snapshot(w, name)
    restored = after == before
    check("k: %s: after the undo every file is what it was" % label, restored, "differ: %s" % changed(before, after))
    return doc, restored


def case_k_excluded():
    """The review's input: a project excluded from the common skills, extras `["@TOYSET"]` (toy-a, toy-b), and no other skill that
    would keep the first undo command valid. `--off set:TOYSET --on skill:toy-b` leaves toy-b alone, and the first undo command,
    `--off skill:toy-b`, leaves no skill and is refused; the second would bring the set back with toy-b in it. No order of the two
    works, so the answer is `by hand` and the row as it was. Control, against fe9246a: "FAIL k: the review's input: the printed undo
    `plasma config profiled --off skill:toy-b` runs -- exit 2: plasma config: project 'profiled' would be left with no skill at all"."""
    w = World()
    doc = w.doc()
    doc["skill_keep"]["common_exclude"] = ["profiled.claude.json"]
    doc["skill_keep"]["extras"]["profiled.claude.json"] = ["@TOYSET"]
    write_json(os.path.join(w.stack, "config", "plasma.json"), doc)
    code, out, err = w.plasma_cmd(["sync", "--apply", "--all"])
    assert code == 0, "the setup of the excluded project failed: %s%s" % (out, err)
    assert sorted(w.kept("profiled")) == ["toy-a", "toy-b"], w.kept("profiled")
    got, _ = check_undo("the review's input", w, ["profiled"], ["--off", "set:TOYSET", "--on", "skill:toy-b"])
    check("k: the review's input: no command is printed, since none works", not got.get("undo") and len(got.get("undo_by_hand") or []) == 1, got)
    # The same project with a second skill that stays: the first command is valid, so an undo that runs is printed (no `by hand`).
    doc = w.doc()
    doc["skill_keep"]["common_exclude"] = ["profiled.claude.json"]
    doc["skill_keep"]["extras"]["profiled.claude.json"] = ["@TOYSET", "toy-c"]
    write_json(os.path.join(w.stack, "config", "plasma.json"), doc)
    code, out, err = w.plasma_cmd(["sync", "--apply", "--all"])
    assert code == 0, "the setup failed: %s%s" % (out, err)
    got, _ = check_undo("with another skill kept", w, ["profiled"], ["--off", "set:TOYSET", "--on", "skill:toy-b"])
    check("k: with another skill kept an undo that runs is printed, not `by hand`", bool(got.get("undo")) and not got.get("undo_by_hand"), got)


# ---- l: a server whose secret is missing -----------------------------------------------------------------------------------

def case_l():
    w = World()
    reg = dict(REGISTRY, **{"toy-sec": {"type": "stdio", "command": "toy-sec", "args": [], "env": {"K": "${NOPE_MISSING_SECRET}"}}})
    write_json(os.path.join(w.stack, "config", "mcp-registry.json"), {"servers": reg})
    before = w.tree()
    code, out, err = w.plasma_cmd(["config", "plain", "--on", "server:toy-sec", "--apply"])
    # Control: before the fix this wrote the project file and then failed with `written, but plasma sync plain --apply exits 1`.
    check("l: --on server:X whose registry entry names a missing secret is exit 2 and writes nothing",
          code == 2 and w.tree() == before, "exit %d, wrote: %s; %s%s" % (code, changed(before, w.tree()), out, err))
    check("l: it names the secret variable and where secrets live", "NOPE_MISSING_SECRET" in err and "credentials/secrets.json" in err, err)
    # A sync goes on without such a server. Seen failing: "FAIL l: it says a sync leaves the server out -- ... Every sync of project 'plain' would stop on it".
    check("l: it says a sync leaves the server out", "leaves the server out" in err and "stop" not in err, err)
    # The control of the check itself: with the secret there (a toy value), the same call goes through. The world has no
    # config/secrets.json: configure and the generator read credentials/secrets.json directly. Red on master, which read only
    # the link: the world's first sync stopped, "AssertionError: the world's first sync failed: ... !! config/secrets.json is
    # missing, so no secret resolves.".
    write_json(os.path.join(w.machine, "credentials", "secrets.json"), {"NOPE_MISSING_SECRET": "toy-not-a-secret"})
    code, out, err = w.plasma_cmd(["config", "plain", "--on", "server:toy-sec", "--apply"])
    check("l: with the secret in credentials/secrets.json the same call writes", code == 0 and "toy-sec" in w.proj("plain")["servers"], (code, out, err))
    check("l: and no output carries the value", "toy-not-a-secret" not in out + err, "the secret's value was printed")
    # A server whose program is not on this machine is written in the project file and left out by the sync: the sync's own line is passed on. Seen
    # failing: "FAIL l: a server the sync leaves out here is named with the sync's line -- (0, '... synced: agent config\n', '')".
    reg["toy-gone"] = {"type": "stdio", "command": "/nonexistent/toy-gone", "args": [], "env": {}}
    write_json(os.path.join(w.stack, "config", "mcp-registry.json"), {"servers": reg})
    code, out, err = w.plasma_cmd(["config", "plain", "--on", "server:toy-gone", "--apply"])
    said = [l for l in w.plasma_cmd(["sync", "plain"])[1].splitlines() if "server toy-gone left out here: " in l]
    check("l: a server the sync leaves out here is named with the sync's line", code == 0 and len(said) == 1 and said[0].strip() in out, (code, out, err, said))
    code, out, err = w.plasma_cmd(["config", "plain", "--on", "server:toy-two", "--apply"])
    check("l: another server's change does not repeat it", code == 0 and "left out" not in out, (code, out, err))
    # The sync after the write fails: the message quotes the sync's `!` line, which says why, not its last lines. Seen
    # failing: "FAIL l: a sync that fails is quoted by its ! line -- ... exits 1 (0 change(s) applied. |  | plasma sync: failed -- agent config)".
    path = os.path.join(w.stack, "config", "projects", "plain.claude.json")
    write_json(path, dict(w.proj("plain"), skills_keep=w.proj("plain")["skills_keep"] + ["@nope"]))
    code, out, err = w.plasma_cmd(["config", "plain", "--off", "server:toy-two", "--apply"])
    check("l: a sync that fails is quoted by its ! line", code == 1 and "'@nope'" in err and "INCOMPLETE" not in err, (code, out, err))


# ---- m: the last skills --------------------------------------------------------------------------------------------------------

def case_m():
    w = World()
    for label, name, first, rest in (("an extras row", "profiled", ["skill:toy-common"], ["skill:toy-c", "skill:toy-d"]),
                                     ("a project's own list", "plain", [], ["skill:toy-common", "skill:toy-d"])):
        for f in first:
            code, out, err = w.plasma_cmd(["config", name, "--off", f, "--apply"])
            assert code == 0, "the setup of %s failed: %s%s" % (label, out, err)
        before = w.tree()
        code, out, err = w.plasma_cmd(["config", name] + [a for f in rest for a in ("--off", f)] + ["--apply"])
        # Control: before the fix this was exit 0 and wrote `skills_keep: []`.
        check("m: %s: taking out every skill is exit 2 and writes nothing" % label, code == 2 and w.tree() == before,
              "exit %d, wrote: %s; %s%s" % (code, changed(before, w.tree()), out, err))
        check("m: %s: and says the project would have no skill at all" % label, "no skill at all" in err and "skills_keep" in err, err)
        code, out, err = w.plasma_cmd(["config", name, "--off", rest[0], "--apply"])
        check("m: %s: all but the last one still goes" % label, code == 0, (code, out, err))


# ---- o: a write that goes wrong --------------------------------------------------------------------------------------

def case_o():
    w = World()
    projects = os.path.join(w.stack, "config", "projects")
    before = {"plasma.json": w.plasma_text(), "project": read_text(os.path.join(projects, "multi.claude.json"))}
    os.chmod(projects, 0o555)  # the second file (the project's) cannot be replaced; the first (plasma.json) was written
    try:
        code, out, err = w.plasma_cmd(["config", "multi", "--off", "set:TOYSET", "--on", "server:toy-two", "--apply"])
    finally:
        os.chmod(projects, 0o755)
    after = {"plasma.json": w.plasma_text(), "project": read_text(os.path.join(projects, "multi.claude.json"))}
    # Control: with the rollback of `_write` taken out, plasma.json keeps the change: "FAIL o: ... plasma.json differs".
    check("o: the second write failing is exit 1 and says the earlier file was put back", code == 1 and "the earlier file was put back" in err, (code, out, err))
    check("o: both files are byte for byte as before", after == before, "differ: %s" % [k for k in before if before[k] != after[k]])


# A write that fails is made by a driver that runs configure.change() in the world's engine copy with lib.write_text failing for
# the named file (ENOSPC, the review's example: the larger original does not fit back). FAULT `second`: the project's file
# cannot be written; `restore`: the same, and plasma.json cannot be put back; `first`: plasma.json cannot be written.
FAULT_DRIVER = """import os, sys
root, fault = sys.argv[1], sys.argv[2]
sys.path.insert(0, root)
from plasma import configure, lib
real, calls = lib.write_text, {}
def fake(path, text, *a, **kw):
    name = os.path.basename(path)
    calls[name] = calls.get(name, 0) + 1
    if (name == "multi.claude.json" and fault in ("second", "restore")) or (name == "plasma.json" and (
            fault == "first" or (fault == "restore" and calls[name] == 2))):
        raise OSError(28, "No space left on device")
    return real(path, text, *a, **kw)
lib.write_text = fake
sys.exit(configure.change("multi", None, [("off", "set", "TOYSET"), ("on", "server", "toy-two")], yes=True))
"""


def case_p():
    """A write that fails is one message and exit 1, also when putting the first file back fails: the message names the original
    error, the file that is changed and should not be, and the saved copy of what it held, with the command that puts it back.
    Control, against fe9246a: `restore` ends in a traceback ending `OSError: [Errno 28] No space left on device` (exit 1, no message)."""
    w = World()
    driver = os.path.join(w.root, "fault_driver.py")
    with open(driver, "w", encoding="utf-8") as fh:
        fh.write(FAULT_DRIVER)
    for fault in ("first", "second", "restore"):
        projects = os.path.join(w.stack, "config", "projects")
        before = {"plasma.json": w.plasma_text(), "project": read_text(os.path.join(projects, "multi.claude.json"))}
        r = subprocess.run([sys.executable, driver, w.plasma, fault], cwd=w.plasma, env=w.env(), capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=120)
        err = r.stderr.replace(w.root, "@S@")
        after = {"plasma.json": w.plasma_text(), "project": read_text(os.path.join(projects, "multi.claude.json"))}
        leftovers = [f for f in os.listdir(os.path.join(w.machine, "state")) if f.startswith("config-restore")]
        check("p: %s: one message, exit 1, no traceback" % fault, r.returncode == 1 and "Traceback" not in err and err.count("plasma config:") == 1,
              "exit %d; %s" % (r.returncode, err))
        check("p: %s: it names the original error" % fault, "No space left on device" in err, err)
        if fault == "restore":
            m = re.search(r"cp (\S+config-restore\S+) (\S+plasma\.json)", err)
            check("p: restore: it names the file that is changed, its saved copy and the command that puts it back", bool(m)
                  and "config/plasma.json" in err and "multi.claude.json" in err, err)
            check("p: restore: plasma.json is in fact changed and the project's file is not", after["plasma.json"] != before["plasma.json"]
                  and after["project"] == before["project"], "after: %s" % [k for k in before if before[k] != after[k]])
            if m:
                src, dst = (g.replace("@S@", w.root) for g in m.groups())
                check("p: restore: the saved copy holds what plasma.json held", os.path.isfile(src) and read_text(src) == before["plasma.json"],
                      "saved copy %s" % src)
                check("p: restore: the saved copy is in plasma's state folder", os.path.dirname(src) == os.path.join(w.machine, "state"), src)
                with open(src, encoding="utf-8") as fin, open(dst, "w", encoding="utf-8") as fout:  # the command it prints, done
                    fout.write(fin.read())
                check("p: restore: the printed command puts plasma.json back", w.plasma_text() == before["plasma.json"], "differ")
            check("p: restore: the saved copy is kept (it is the only one)", len(leftovers) == 1, leftovers)
        else:
            check("p: %s: both files are byte for byte as before" % fault, after == before, "differ: %s" % [k for k in before if before[k] != after[k]])
            check("p: %s: no saved copy is left behind" % fault, not leftovers, leftovers)
            check("p: %s: it says what happened to the files" % fault,
                  ("the earlier file was put back" if fault == "second" else "nothing was changed") in err, err)


# ---- i: a profile's row ----------------------------------------------------------------------------------------------------

def case_i():
    w = World()
    extras0 = w.doc()["skill_keep"]["extras"]["profiled.claude.json"]
    before = w.proj("profiled")
    code, out, err = w.plasma_cmd(["config", "profiled", "@x", "--off", "skill:toy-c", "--apply"])
    after = w.proj("profiled")
    check("i: plasma config P @x --off skill:s exits 0", code == 0, (code, out, err))
    check("i: the profile's row lost the skill", after["profiles"]["offered"]["x"].get("skills", []) == [], after["profiles"])
    # Control: a version that writes in extras fails with `profile change leaked to the project`.
    check("i: the project's extras row did not change", w.doc()["skill_keep"]["extras"]["profiled.claude.json"] == extras0
          and sorted(after["skills_keep"]) == sorted(before["skills_keep"]), "profile change leaked to the project: %s" % w.doc()["skill_keep"]["extras"])
    code, js, err = w.plasma_cmd(["list", "@x", "--json"], cwd=w.pp("profiled"))
    check("i: the profile resolves without it", code == 0 and "toy-c" not in json.loads(js)["skills_keep"] and "toy-a" in json.loads(js)["skills_keep"], (code, js, err))
    code, out, err = w.plasma_cmd(["config", "profiled", "@x", "--off", "skill:toy-a", "--apply"])
    check("i: a skill that comes from the profile's definition is refused (exit 2) and says where from",
          code == 2 and "config/profile-defs/x.json" in err, (code, err))
    code, out, err = w.plasma_cmd(["config", "profiled", "@x", "--on", "skill:toy-b", "--apply"])
    check("i: --on adds it to the row", code == 0 and w.proj("profiled")["profiles"]["offered"]["x"]["skills"] == ["toy-b"], (code, err, w.proj("profiled")["profiles"]))
    code, out, err = w.plasma_cmd(["config", "profiled", "@x", "--off", "option:ui", "--apply"])
    check("i: an option is the project's: refused for a profile", code == 2 and "option" in err, (code, err))
    # From the project's folder, `plasma config @x` is the same.
    code, out, err = w.plasma_cmd(["config", "@x", "--off", "skill:toy-b", "--apply"], cwd=w.pp("profiled"))
    check("i: plasma config @x from the project's folder", code == 0 and w.proj("profiled")["profiles"]["offered"]["x"].get("skills", []) == [], (code, out, err))


def case_gone():
    """A skill, a set or a server that is no longer here goes out of the list that names it: of a profile's row (whose profile does not
    resolve while it is there), of an extras row, of a project's own list. A name that is gone and stands in no list is refused.
    Seen failing: "FAIL gone: config profiled @x --off skill:older-skill -- exit 2, ... plasma config: profile 'x' of project 'profiled':
    unknown skill 'old-skill' (no folder of that name in ~\\.claude\\skills)", "FAIL gone: config plain --off set:OLDSET -- exit 2, ...
    plasma config: no set 'OLDSET' among the group folders of skills/" and "FAIL gone: config profiled --off set:OLDSET -- exit 2, ...
    plasma config: project 'profiled' cannot be read (config/plasma.json skill_keep.extras[profiled.claude.json] names @OLDSET, ..."."""
    w = World()
    gone = ["old-skill", "older-skill", "@OLDSET"]
    cfg = os.path.join(w.stack, "config")
    profiled, plain, doc = w.proj("profiled"), w.proj("plain"), w.doc()
    profiled["profiles"]["offered"]["x"]["skills"] = gone + ["toy-c"]
    plain["skills_keep"] += gone
    plain["servers"].append("old-server")
    doc["skill_keep"]["extras"]["profiled.claude.json"] += gone
    write_json(os.path.join(cfg, "projects", "profiled.claude.json"), profiled)
    write_json(os.path.join(cfg, "projects", "plain.claude.json"), plain)
    write_json(os.path.join(cfg, "plasma.json"), doc)
    lists = {("profiled",): lambda: w.doc()["skill_keep"]["extras"]["profiled.claude.json"],
             ("profiled", "@x"): lambda: w.proj("profiled")["profiles"]["offered"]["x"]["skills"],
             ("plain",): lambda: w.proj("plain")["skills_keep"]}
    for target, now in lists.items():
        for typ, name in (("skill", "nowhere"), ("set", "NOWHERE")):
            code, out, err = w.plasma_cmd(["config", *target, "--off", "%s:%s" % (typ, name), "--apply"])
            check("gone: control: %s is in no list of %s: refused" % (name, " ".join(target)), code == 2 and "1 change(s)" not in out, (code, out, err))
        for flag, item in (("skill:old-skill", "old-skill"), ("set:OLDSET", "@OLDSET"), ("skill:older-skill", "older-skill")):
            want = [i for i in now() if i != item]
            code, out, err = w.plasma_cmd(["config", *target, "--off", flag, "--apply"])
            # exit 1 is the sync that runs after the write, while another name of the world is gone
            check("gone: config %s --off %s" % (" ".join(target), flag), code in (0, 1) and now() == want,
                  "exit %d, the list %s, want %s: %s%s" % (code, now(), want, out, err))
    code, out, err = w.plasma_cmd(["config", "plain", "--off", "server:old-server", "--apply"])
    check("gone: config plain --off server:old-server, the last name that is gone", code == 0 and w.proj("plain")["servers"] == ["toy-echo"], (code, out, err))
    code, js, err = w.plasma_cmd(["list", "@x", "--json"], cwd=w.pp("profiled"))
    check("gone: the profile resolves once its last gone name is out", code == 0 and "toy-c" in json.loads(js)["skills_keep"], (code, js, err))


# ---- j: the rest -----------------------------------------------------------------------------------------------------------

# What master (3ecfca4) printed for these two, taken from it before plasma list changed, byte for byte.
LIST_AT = ("project multi: 3 profile(s), the default is code\n"
           "  code         the project file as it is\n"
           "  toy-b  red   toy B\n"
           "  list   blue  named like the command\n")
CARD_TOY_B = ("profile toy-b of project multi\n"
              "  description   toy B\n"
              "  color         red\n"
              "  skills_keep   toy-a, toy-b, toy-c, toy-common\n"
              "  plugins_keep  p-def@m, toy-plugin@x\n"
              "  servers       toy-echo\n"
              "  permissions   {\"allow\": [\"Read\"]}\n"
              "  env           {\"MCPORTER_CONFIG\": \"@S@/home/.config/mcporter/mcporter.json\", \"TOY_B\": \"1\", \"TOY_ENV\": \"1\"}\n"
              "differs from the default (the project file as it is):\n"
              "  plugins_keep  +toy-plugin@x\n"
              "  permissions   +allow:Read\n"
              "  env           +TOY_B=1\n")


def case_j(w):
    before = w.tree()
    code, out, err = w.plasma_cmd(["config", "bare", "--off", "skill:toy-a"])
    check("j: a project that keeps every skill refuses --off skill", code == 2 and "every global skill" in err, (code, err))
    code, out, err = w.plasma_cmd(["config", "bare", "--on", "skill:toy-a"])
    check("j: and --on is nothing to do", code == 0 and "nothing to change" in out, (code, out, err))
    # The help's first example, on a project that has no list, as a new one has none. Seen failing: "FAIL j: ... -- (2, ... keeps every global skill".
    example = re.search(r"plasma (config myapp --.*)", w.plasma_cmd(["config", "--help"])[1]).group(1).split()
    code, out, err = w.plasma_cmd([example[0], "bare"] + example[2:])
    check("j: the first example of plasma config --help works on a new project", code == 0 and "1 change(s)" in out, (example, code, out, err))
    code, out, err = w.plasma_cmd(["config", "frozen-p", "--off", "skill:toy-common"])
    check("j: a frozen project is refused", code == 2 and "frozen" in err, (code, err))
    code, out, err = w.plasma_cmd(["config", "plain", "--off", "skill:toy-d", "--on", "skill:toy-d"])
    check("j: a flag given on and off is refused", code == 2 and "both" in err, (code, err))
    for bad in ("toy-d", "skill:", ":toy-d"):
        code, out, err = w.plasma_cmd(["config", "plain", "--off", bad])
        check("j: --off %r is exit 2 and says the form" % bad, code == 2 and "TYPE:NAME" in err, (code, err))
    code, out, err = w.plasma_cmd(["config", "plain"])
    check("j: no flag and no terminal is exit 2 naming plasma list NAME", code == 2 and "plasma list plain" in err, (code, err))
    code, out, err = w.plasma_cmd(["config"], cwd=w.pp("plain"))
    check("j: the project of the folder is the default, and the same refusal", code == 2 and "plasma list plain" in err, (code, err))
    code, out, err = w.plasma_cmd(["config", "--off", "skill:toy-d"], cwd=w.root)
    check("j: a folder that is no project is exit 2", code == 2 and "not inside a project" in err, (code, err))
    code, out, err = w.plasma_cmd(["config", "plain", "multi", "--off", "skill:toy-d"])
    check("j: two projects are refused", code == 2, (code, err))
    code, out, err = w.plasma_cmd(["list", "plain", "--names"])
    check("j: --names with a project is exit 2", code == 2, (code, out, err))
    code, out, err = w.plasma_cmd(["list", "plain", "--session", "abc"])
    check("j: --session with a project is exit 2", code == 2, (code, out, err))
    # plasma list @ and @NAME are what master printed: the profiles of the folder's project, byte for byte.
    code, out, err = w.plasma_cmd(["list", "@"], cwd=w.pp("multi"))
    check("j: plasma list @ is what master printed", (code, out, err) == (0, LIST_AT, ""), (code, out, err))
    code, out, err = w.plasma_cmd(["list", "@toy-b"], cwd=w.pp("multi"))
    check("j: plasma list @toy-b is what master printed", (code, out, err) == (0, CARD_TOY_B, ""), (code, out, err))
    code, out, err = w.plasma_cmd(["list", "@", "--json"], cwd=w.pp("multi"))
    check("j: plasma list @ --json is what master printed", code == 0 and [r["name"] for r in json.loads(out)] == ["code", "toy-b", "list"], (code, out, err))
    check("j: no read changed a file of the world", w.tree() == before, "changed: %s" % changed(before, w.tree()))
    # A list that is `["*"]` is a list: seen failing with "... keeps every global skill (it has no skills_keep list), so one ...".
    write_json(os.path.join(w.stack, "config", "projects", "bare.claude.json"), dict(w.proj("bare"), skills_keep=["*"]))
    code, out, err = w.plasma_cmd(["config", "bare", "--off", "skill:toy-a"])
    check("j: a list of `*` is not called no list", code == 2 and "every global skill" in err and '["*"]' in err and "no skills_keep" not in err, (code, err))


def attempt(fn, *args):
    """A case that raised (a missing key after a command that failed) is one FAIL naming it, not a traceback that hides the others."""
    try:
        fn(*args)
    except Exception as e:  # noqa: BLE001
        check("%s ran to its end" % fn.__name__, False, "%s: %s" % (type(e).__name__, e))


def case_q():
    """DTC-155: a project with plugins_keep and no skills_keep is trimmed with nothing kept (the generator hides every global skill), so its
    card counts 0 skills and not `*`. Seen failing before the fix: "FAIL q: plugins_keep and no skills_keep: the card shows no skill kept -- card skills = '*', want 0"."""
    from plasma import configure
    card = configure.card("t", {"plugins_keep": ["p@m"]})
    check("q: plugins_keep and no skills_keep: the card shows no skill kept", card["skills"] == 0, "card skills = %r, want 0" % (card["skills"],))
    check("q: a project with neither key still keeps every skill", configure.card("t", {})["skills"] == "*", configure.card("t", {}))


def case_s():
    """`skills_keep` in the team's shared file is the project's whole list, so neither the project file nor the tables can change it."""
    w = World()
    path = os.path.join(w.stack, "config", "projects", "plain.claude.json")
    doc = dict(w.proj("plain"), shared="team.json", plugins_keep=["p-def@m"])
    del doc["skills_keep"]
    write_json(path, doc)
    write_json(os.path.join(w.pp("plain"), "team.json"), {"skills_keep": ["toy-a"]})
    check("s: (control) the project keeps the shared list", w.kept("plain") == ["toy-a"], w.kept("plain"))
    before = w.tree()
    for flags in (["--on", "skill:toy-b"], ["--off", "skill:toy-a"], ["--off", "skill:toy-common"]):
        code, out, err = w.plasma_cmd(["config", "plain"] + flags + ["--apply"])
        check("s: %s is exit 2, names the shared file and writes nothing" % " ".join(flags), code == 2 and "team.json" in err and w.tree() == before,
              "exit %d, wrote: %s; %s%s" % (code, changed(before, w.tree()), out, err))
    code, out, err = w.plasma_cmd(["config", "plain", "--off", "option:ui", "--apply"])
    check("s: a field the shared file does not set is still changed", code == 0 and w.proj("plain")["ui"] is False, (code, out, err))
    shutil.move(w.pp("plain"), w.pp("plain") + "-elsewhere")  # the checkout is not on this machine: what the shared file lists is not known
    before = w.tree()
    code, out, err = w.plasma_cmd(["config", "plain", "--on", "skill:toy-b", "--apply"])
    check("s: with no checkout to read the shared file in, --on skill:toy-b is exit 2, names the file and writes nothing",
          code == 2 and "team.json cannot be read" in err and w.tree() == before, "exit %d, wrote: %s; %s%s" % (code, changed(before, w.tree()), out, err))


SECTIONS_DRIVER = """import json, sys
sys.path.insert(0, sys.argv[1])
from plasma import configure
print(json.dumps([[title, rows] for title, rows in configure.sections(sys.argv[2], sys.argv[3] or None)]))
"""
KEYS_DRIVER = """import json, sys
sys.path.insert(0, sys.argv[1])
from plasma import configure
print(json.dumps(configure.screen(sys.argv[2], None, keys=json.loads(sys.argv[3]))))
"""


def screen_of(w, name, arg="", driver=SECTIONS_DRIVER):
    """[(title, [(row id, label, ticked)])] of the `plasma config NAME` screen (`arg`: of that profile); with KEYS_DRIVER the flags that the
    key names in `arg` (a JSON list) give."""
    r = subprocess.run([sys.executable, "-c", driver, w.plasma, name, arg], cwd=w.plasma, env=w.env(), capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, timeout=120)
    if r.returncode:
        raise AssertionError("the screen of %s: %s" % (name, r.stderr[-400:]))
    return json.loads(r.stdout)


def case_r(w):
    """The rows of the `plasma config multi` screen name the layer each kept skill comes from, though the project file lists none of them."""
    rows = {row[0]: row[1] for _, section in screen_of(w, "multi") for row in section}
    want = {"skill:toy-a": "toy-a  (set:TOYSET)", "skill:toy-c": "toy-c  (extras)", "skill:toy-common": "toy-common  (common)", "skill:toy-d": "toy-d"}
    got = {k: rows.get(k) for k in want}
    check("r: the screen's rows say where each skill comes from", got == want, got)


def case_t():
    """The screen of a project whose shared file lists its skills ticks that list, and no set of the project's own row, and names the file;
    where the file cannot be read it says so. Seen failing: "FAIL t: the ticks are the shared list's (['toy-d'])" and "FAIL t: a title over
    the skills names the shared file (['toy-d'])", the same with a set in the list, and "... that the shared file cannot be read"."""
    w = World()
    path = os.path.join(w.stack, "config", "projects", "multi.claude.json")
    doc = dict(w.proj("multi"), shared="team.json")
    doc.pop("skills_keep", None)
    write_json(path, doc)
    team = os.path.join(w.pp("multi"), "team.json")

    def shown():
        """(the ticked skills and sets, the titles over skills) of the screen."""
        out = screen_of(w, "multi")
        return (sorted(r[0] for _, rows in out for r in rows if r[2] and r[0].startswith(("skill:", "set:"))),
                [title for title, rows in out if rows and rows[0][0].startswith("skill:")])
    for listed, want in ((["toy-d"], ["skill:toy-d"]), (["@TOYSET"], ["set:TOYSET", "skill:toy-a", "skill:toy-b"])):
        write_json(team, {"skills_keep": listed})
        on, titles = shown()
        check("t: the ticks are the shared list's (%s)" % listed, on == want, on)
        check("t: a title over the skills names the shared file (%s)" % listed, any("team.json" in t for t in titles), titles)
    write_json(team, {"checks": ["true"]})
    on, titles = shown()
    check("t: (control) a shared file that lists no skill leaves the ticks of the project's own row",
          "skill:toy-common" in on and "set:TOYSET" in on and not any("team.json" in t for t in titles), (on, titles))
    os.remove(team)
    check("t: a title over the skills says that the shared file cannot be read", any("team.json cannot be read" in t for t in shown()[1]), shown()[1])


def case_u():
    """The skills that a project's plugins bring (its own `plugins` and those of its shared file) are ticked as the sync leaves them, under a
    heading that names the plugin and the file that lists it; a toggle there is dropped, and `--off` names the plugin. Seen failing: "FAIL u: the ticks are
    the skills the sync leaves on -- ticked ['toy-a', 'toy-b', 'toy-c', 'toy-common'], want ['team-plug', 'toy-a', 'toy-b', 'toy-c',
    'toy-common', 'toy-e', 'toy-plug']" and "FAIL u: multi --off skill:toy-plug says that the plugin keeps it on -- (0, 'plasma config
    multi: nothing to change (skill:toy-plug already off)"."""
    w = World()
    linked = os.path.join(w.home, ".claude", "skills")
    for plugin, brings in (("toy", ["toy-plug", "toy-e"]), ("team", ["team-plug"]), ("unlisted", ["unlisted-plug"])):
        write_json(os.path.join(w.machine, "plugins", plugin, "plasma-plugin.json"), {"skills": brings})
        for n in set(brings) - set(SKILLS):  # toy-e is the person's too: the set SOLO of their skills/
            sandbox.make_skill(linked, n)
    write_json(os.path.join(w.pp("multi"), "team.json"), {"plugins": ["team"]})
    for name, more in (("multi", {"plugins": ["toy"], "shared": "team.json"}), ("bare", {"plugins": ["toy"]})):
        write_json(os.path.join(w.stack, "config", "projects", name + ".claude.json"), dict(w.proj(name), **more))
    code, out, err = w.plasma_cmd(["sync", "multi", "--apply"])
    off = read_json(os.path.join(w.pp("multi"), ".claude", "settings.local.json"))["skillOverrides"]
    want = sorted(set(os.listdir(linked)) - set(off))
    check("u: (control) the sync leaves the plugins' skills on and an unlisted plugin's off",
          code == 0 and {"toy-plug", "toy-e", "team-plug"} <= set(want) and "unlisted-plug" in off, (code, out, err, off))

    def ticked(sections):
        return sorted(n for _, rows in sections for key, _, on in rows for n in [key.partition(":")[2]] if on and n in os.listdir(linked))

    def under(sections, plugin):
        return [(title, [label for _, label, _ in rows]) for title, rows in sections if "plugin " + plugin in title]
    shown = screen_of(w, "multi")
    check("u: the ticks are the skills the sync leaves on", ticked(shown) == want, "ticked %s, want %s" % (ticked(shown), want))
    for plugin, skill, listed in (("toy", "toy-plug", "config/projects/multi.claude.json"), ("team", "team-plug", "team.json")):
        got = under(shown, plugin)
        check("u: a heading names the plugin %s and the file that lists it, over its skill alone" % plugin,
              len(got) == 1 and listed in got[0][0] and got[0][1] == [skill], got)
    rows = [r for _, section in shown for r in section]
    check("u: a skill that the person's own skills/ holds stays an ordinary row", "skill:toy-e" in [r[0] for r in rows], rows)
    for skill, flags in (("toy-plug", []), ("toy-d", [["on", "skill", "toy-d"]])):  # toy-d is the control: an ordinary row that is off
        at = [r[1] for r in rows].index(skill)
        got = screen_of(w, "multi", json.dumps(["down"] * at + ["space", "enter"]), KEYS_DRIVER)
        check("u: a toggle of %s gives the flags %s" % (skill, flags), got == flags, got)
    before = w.tree()
    for skill, plugin in (("toy-plug", "toy"), ("toy-e", "toy"), ("team-plug", "team")):
        for target in (["multi"], ["multi", "@toy-b"]):
            code, out, err = w.plasma_cmd(["config"] + target + ["--off", "skill:" + skill, "--apply"])
            check("u: %s --off skill:%s says that the plugin keeps it on" % (" ".join(target), skill),
                  "already off" not in out and "plugin '%s'" % plugin in out + err, (code, out, err))
    code, out, err = w.plasma_cmd(["config", "multi", "--off", "skill:unlisted-plug", "--apply"])
    check("u: (control) a skill that no listed plugin brings is already off", code == 0 and "already off" in out, (code, out, err))
    check("u: none of them wrote a file", w.tree() == before, changed(before, w.tree()))
    shown = screen_of(w, "multi", "toy-b")
    check("u: the screen of a profile ticks them under the same headings",
          {"toy-plug", "team-plug", "toy-e"} <= set(ticked(shown)) and [len(under(shown, p)) for p in ("toy", "team")] == [1, 1], shown)
    shown = screen_of(w, "bare")
    check("u: a project that keeps every global skill has no such heading: taking the plugin out of its list switches nothing off",
          not under(shown, "toy") and ticked(shown) == sorted(os.listdir(linked)), shown)
    case_u_both()


def case_u_both():
    """A skill that a plugin brings and a layer of the project keeps too: `--off` takes it out of the layer, `--on` writes it there, and
    both say which plugin keeps it on anyway, with the sync's result as the control. Seen failing: "FAIL u: multi --off skill:toy-c changes its
    layer and says that the plugin keeps it on -- (0, 'plasma config multi: 1 change(s)\\n  off skill:toy-c  skill_keep.extras[...] in
    config/plasma.json\\n..."."""
    w = World()
    write_json(os.path.join(w.machine, "plugins", "both", "plasma-plugin.json"), {"skills": ["toy-a", "toy-c", "toy-common", "toy-d"]})
    write_json(os.path.join(w.pp("profiled"), "team.json"), {"plugins": ["both"]})
    for name, more in (("multi", {"plugins": ["both"]}), ("plain", {"plugins": ["both"]}), ("profiled", {"shared": "team.json"})):
        write_json(os.path.join(w.stack, "config", "projects", name + ".claude.json"), dict(w.proj(name), **more))
    case_u_origins(w)
    code, out, err = w.plasma_cmd(["sync", "--apply", "--all"])
    assert code == 0, "the sync of the plugin's world failed: %s%s" % (out, err)

    def files(name):
        paths = [os.path.join(w.stack, "config", "plasma.json"), os.path.join(w.stack, "config", "projects", name + ".claude.json"),
                 os.path.join(w.pp(name), ".claude", "settings.local.json")]
        return [pathlib.Path(p).read_bytes() for p in paths]
    # The rows of --on and the undo, seen failing where --on of a plugin's skill wrote nothing: "FAIL u: multi --off skill:toy-c: the printed undo
    # is a command and restores the files byte for byte -- (None, ['skill_keep.extras[multi.claude.json] in config/plasma.json'], ..."
    for target, op, skill, layer in ((["multi"], "--off", "toy-c", "extras"), (["multi"], "--off", "toy-common", "common_opt_out"),
                                     (["plain"], "--off", "toy-d", "skills_keep"), (["profiled", "@x"], "--off", "toy-c", "profiles.offered.x.skills"),
                                     (["multi"], "--on", "toy-d", "extras"), (["plain"], "--on", "toy-a", "skills_keep"),
                                     (["profiled", "@x"], "--on", "toy-d", "profiles.offered.x.skills")):
        label = "%s %s skill:%s" % (" ".join(target), op, skill)
        before = files(target[0])
        code, out, err = w.plasma_cmd(["config"] + target + [op, "skill:" + skill, "--apply", "--json"])
        check("u: %s changes its layer and says that the plugin keeps it on" % label,
              code == 0 and "1 change(s)" in err and layer in err and "on anyway: plugin 'both' keeps it" in err and files(target[0]) != before,
              (code, out, err))
        if len(target) == 1:
            off = read_json(os.path.join(w.pp(target[0]), ".claude", "settings.local.json"))["skillOverrides"]
            check("u: (control) %s: the sync leaves it on" % label, skill not in off, off)
        doc = json.loads(out) if code == 0 else {}
        ran = [w.plasma_cmd(shlex.split(cmd)[1:] + ["--apply"]) for cmd in doc.get("undo") or []]
        check("u: %s: the printed undo is a command and restores the files byte for byte" % label,
              bool(ran) and all(r[0] == 0 for r in ran) and files(target[0]) == before,
              (doc.get("undo"), [b["where"] for b in doc.get("undo_by_hand") or []], ran))
    code, out, err = w.plasma_cmd(["config", "multi", "--off", "skill:toy-a"])
    check("u: the refusal of a set's skill names the plugin that keeps it too", code == 2 and "set:TOYSET" in err and "plugin 'both'" in err, (code, out, err))
    # Seen failing: "FAIL u: where the shared file lists the skills, --off of a plugin's skill names the plugin too -- (2, '', "plasma config: the
    # skills of project 'bare' are listed in its shared file team.json (skills_keep), the same for the whole team: change them there\\n")"
    write_json(os.path.join(w.pp("bare"), "team.json"), {"plugins": ["both"], "skills_keep": ["toy-b"]})
    write_json(os.path.join(w.stack, "config", "projects", "bare.claude.json"), dict(w.proj("bare"), shared="team.json"))
    code, out, err = w.plasma_cmd(["config", "bare", "--off", "skill:toy-c"])
    check("u: where the shared file lists the skills, --off of a plugin's skill names the plugin too",
          code == 2 and "team.json (skills_keep)" in err and "skill 'toy-c' is on anyway: plugin 'both'" in err, (code, out, err))
    code, out, err = w.plasma_cmd(["config", "bare", "--off", "skill:toy-b"])
    check("u: (control) and of a skill that no plugin brings names none", code == 2 and "plugin" not in err, (code, out, err))


def case_u_origins(w):
    """In case_u_both's world: `plasma list NAME` says `plugin:NAME` for a skill that a plugin brings, beside the project's own layers.
    Seen failing: "FAIL u: list multi says which skills a plugin brings, beside the project's own layers -- {..., 'toy-d': ['unsynced']}"."""
    def listed(name):
        code, out, err = w.plasma_cmd(["list", name, "--json"])
        return json.loads(out)["origins"] if code == 0 else (code, out, err)
    both = "plugin:both"
    want = {"multi": {"toy-a": [both, "set:TOYSET"], "toy-b": ["set:TOYSET"], "toy-c": ["extras", both], "toy-common": ["common", both], "toy-d": [both]},
            "plain": {"toy-a": [both], "toy-c": [both], "toy-common": ["common", both, "project"], "toy-d": [both, "project"]}}
    for name in sorted(want):
        got = listed(name)
        check("u: list %s says which skills a plugin brings, beside the project's own layers" % name, got == want[name], got)
    code, out, err = w.plasma_cmd(["list", "multi"])
    check("u: and so does the readable card", "toy-d (plugin:both)" in out, (code, out, err))
    team = os.path.join(w.pp("profiled"), "team.json")
    write_json(team, {"plugins": ["both"], "skills_keep": ["toy-e"]})
    write_json(os.path.join(w.stack, "config", "projects", "profiled.claude.json"), {k: v for k, v in w.proj("profiled").items() if k != "skills_keep"})
    got = listed("profiled")
    check("u: (control) `unsynced` stays for a skill that no layer explains", got["toy-e"] == ["unsynced"] and got["toy-a"] == [both], got)
    write_json(team, {"plugins": ["both"]})


# ---- own: a set in the project's own skills_keep --------------------------------------------------------------------------

def own_world(keep, common=()):
    """A World whose project `plain` (no extras row) keeps `keep`, with `common` added to the common skills; synced."""
    w = World()
    write_json(os.path.join(w.stack, "config", "projects", "plain.claude.json"), dict(w.proj("plain"), skills_keep=keep))
    if common:
        doc = w.doc()
        doc["skill_keep"]["common_skills"] += common
        write_json(os.path.join(w.stack, "config", "plasma.json"), doc)
    code, out, err = w.plasma_cmd(["sync", "plain", "--apply"])
    assert code == 0, (out, err)
    return w


def case_own():
    """Seen failing: "FAIL own: a skill that a set of the own list keeps on is refused (common []) -- (0, 'plasma config plain: nothing to
    change (skill:toy-a already off)..."; "FAIL own: --on of a skill the set keeps on changes nothing -- (0, 'plasma config plain: 1
    change(s)..."; "FAIL own: the screen ticks the set and its skills -- {'set:TOYSET': [False, 'TOYSET'], 'skill:toy-a': [False, 'toy-a']}"."""
    for common in ([], ["toy-a"]):  # a set's skill that is a common one too: the printed commands opt it out as well
        w = own_world(["@TOYSET", "toy-d"], common)
        before = w.tree()
        code, out, err = w.plasma_cmd(["config", "plain", "--off", "skill:toy-a", "--apply"])
        check("own: a skill that a set of the own list keeps on is refused (common %s)" % common,
              code == 2 and "'TOYSET'" in err and w.tree() == before, (code, out, err))
        cmds = [l.strip() for l in err.splitlines() if l.strip().startswith("plasma config ")]
        check("own: two commands that work are printed (common %s)" % common, len(cmds) == 2, err)
        for cmd in cmds[1:]:
            code, out, err = w.plasma_cmd(shlex.split(cmd)[1:] + ["--apply"])
            kept = w.kept("plain")
            check("own: `%s` takes the skill off and leaves the others" % cmd, code == 0 and "toy-a" not in kept and {"toy-b", "toy-d"} <= set(kept),
                  (code, out, err, kept))
    w = own_world(["@TOYSET", "toy-d"])
    before = w.tree()
    code, out, err = w.plasma_cmd(["config", "plain", "--on", "skill:toy-a", "--apply"])
    check("own: --on of a skill the set keeps on changes nothing", code == 0 and "already kept" in out and w.tree() == before, (code, out, err))
    rows = {r[0]: [r[2], r[1]] for _, section in screen_of(w, "plain") for r in section if r[0] in ("set:TOYSET", "skill:toy-a")}
    check("own: the screen ticks the set and its skills", rows == {"set:TOYSET": [True, "TOYSET"], "skill:toy-a": [True, "toy-a  (set:TOYSET)"]}, rows)
    code, out, err = w.plasma_cmd(["list", "plain", "--json"])
    card = json.loads(out)
    check("own: plasma list names the set", card["sets"] == ["TOYSET"] and card["origins"]["toy-a"] == ["set:TOYSET"], card)


def case_own_on():
    """Seen failing: "FAIL own: --on set:NAME writes @NAME into the own list -- (2, '', "plasma config: project 'plain' has no
    skill_keep.extras row in config/plasma.json, so there is no row to add the set 'TOYSET' to...", the same for a project that keeps
    every skill, and for --off "k: own: a set off: an undo is printed as a command -- None"."""
    w = World()
    doc, _ = check_undo("own: a set on", w, ["plain"], ["--on", "set:TOYSET"])
    check("k: own: a set on: the undo is a command", doc.get("undo") == ["plasma config plain --off set:TOYSET"], doc)
    code, out, err = w.plasma_cmd(["config", "plain", "--on", "set:TOYSET", "--apply"])
    check("own: --on set:NAME writes @NAME into the own list", code == 0 and w.proj("plain")["skills_keep"] == ["@TOYSET", "toy-common", "toy-d"]
          and {"toy-a", "toy-b"} <= set(w.kept("plain")), (code, out, err, w.proj("plain")))
    doc, _ = check_undo("own: a set off", w, ["plain"], ["--off", "set:TOYSET"])
    check("k: own: a set off: an undo is printed as a command", doc.get("undo") == ["plasma config plain --on set:TOYSET"], doc.get("undo"))
    before = w.tree()
    code, out, err = w.plasma_cmd(["config", "bare", "--on", "set:TOYSET", "--apply"])
    check("own: a project that keeps every skill has the set, and gets no list", code == 0 and "already kept" in out and w.tree() == before, (code, out, err))


def case_own_named():
    """A skill listed by name beside a set that brings it: the first printed command takes both out, in a project and in a profile's row.
    Seen failing: "FAIL own: `plasma config plain --off set:TOYSET` takes the skill off -- (0, ..., ['toy-a', 'toy-d', 'toy-common'])", and
    the same for `plasma config profiled @x --off set:SOLO`."""
    w = own_world(["@TOYSET", "toy-a", "toy-d"])
    doc = w.proj("profiled")
    doc["profiles"]["offered"]["x"]["skills"] = ["@SOLO", "toy-e"]
    write_json(os.path.join(w.stack, "config", "projects", "profiled.claude.json"), doc)
    for target, skill in ((["plain"], "toy-a"), (["profiled", "@x"], "toy-e")):
        code, out, err = w.plasma_cmd(["config"] + target + ["--off", "skill:" + skill, "--apply"])
        cmds = [l.strip() for l in err.splitlines() if l.strip().startswith("plasma config ")]
        check("own: %s: a skill listed by name and through a set is refused with commands" % target, code == 2 and cmds, (code, out, err))
        for cmd in cmds[:1]:
            code, out, err = w.plasma_cmd(shlex.split(cmd)[1:] + ["--apply"])
            left = w.kept("plain") if target == ["plain"] else w.proj("profiled")["profiles"]["offered"]["x"]["skills"]
            check("own: `%s` takes the skill off" % cmd, code == 0 and skill not in left, (code, out, err, left))


def case_own_shared():
    """The own list of a project whose shared file cannot be read here still explains its skills. Seen failing: "FAIL own: with no
    checkout to read the shared file in, the own list is the origin -- (0, '... "toy-d": ["unsynced"]..."; "FAIL own: a set of
    the shared file's list is in the card's sets as in its origins -- {... 'origins': {'toy-a': ['set:TOYSET'], ...}, 'sets': []...}"."""
    w = World()
    write_json(os.path.join(w.stack, "config", "projects", "plain.claude.json"), dict(w.proj("plain"), shared="team.json"))
    shutil.move(w.pp("plain"), w.pp("plain") + "-elsewhere")
    code, out, err = w.plasma_cmd(["list", "plain", "--json"])
    check("own: with no checkout to read the shared file in, the own list is the origin",
          code == 0 and json.loads(out)["origins"] == {"toy-common": ["common", "project"], "toy-d": ["project"]}, (code, out, err))
    write_json(os.path.join(w.pp("bare"), "team.json"), {"skills_keep": ["@TOYSET"]})
    write_json(os.path.join(w.stack, "config", "projects", "bare.claude.json"), dict(w.proj("bare"), shared="team.json"))
    code, out, err = w.plasma_cmd(["list", "bare", "--json"])
    card = json.loads(out)
    check("own: a set of the shared file's list is in the card's sets as in its origins",
          card["sets"] == ["TOYSET"] and card["origins"]["toy-a"] == ["set:TOYSET"], card)


def main():
    w = World()
    for fn in (case_a, case_c, case_j, case_r):
        attempt(fn, w)
    for fn in (case_differing, case_b, case_f, case_g, case_own, case_own_on, case_own_named, case_own_shared, case_i, case_gone, case_k, case_l, case_m, case_o, case_p, case_q, case_s, case_t, case_u):
        attempt(fn)
    sandbox.cleanup()
    if failures:
        print("%d FAIL" % len(failures))
        return 1
    print("test_configure: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
