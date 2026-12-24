#!/usr/bin/env python3
"""sync_system_doc.py on a toy world: plasma/ (lib, the script, the canonical doc, projects), home/
and projects/ side by side, each project a git repo.

- A plain project gets the doc copy, the .gitignore line and the CLAUDE.md pointer.
- A project whose .gitignore is a symlink gets no doc: git does not read a symlinked .gitignore,
  so the copy would land un-ignored (ensure_ignored's contract: nothing under the entry when it
  answers False). Seen failing on a58e21f: "symlinked .gitignore: the doc was
  written True, the link kept True, lines ['  ~ toy  copy:AGENT-SYSTEM.md, SKIP-gitignore(a
  symlink, which git does not read):.gitignore, ...']" -- the copy ran before the ignore check.
- A frozen project gets nothing, with its repo-owned CLAUDE.md byte-identical. With
  the frozen skip disabled it gets the doc: "the frozen project was written".
- An --apply refused by lib.may_write (the toy settings.json names another checkout) writes
  nothing and says it is a dry-run.
- A malformed project (`{broken`, `null`, a list) is named once and skipped; the good projects'
  output is byte-identical to a world without it, and the toy still gets its doc. The dry-run and
  the apply each exit 1 for the '!' lines (the exit rule, see run()); they exited 0 before the fix.
  Seen failing before the fix, every project json.loaded unguarded:
  "malformed projects: exit 1, 0
  '! could not read' line(s), good output unchanged False, doc False: ... json.decoder.
  JSONDecodeError: Expecting property name enclosed in double quotes: line 1 column 2 (char 1)".
- A CLAUDE.md that is a symlink (here to a real AGENTS.md holding the user's own rules), or a
  hard link to AGENTS.md, is not written through: the pointer and AGENTS.md steps are skipped
  with a SKIP-claude-md entry, the same in the dry-run and the apply. Seen failing on b6222aa:
  "CLAUDE.md -> AGENTS.md: AGENTS.md a link True, text None, CLAUDE.md -> 'AGENTS.md',
  dry '  ~ toy  copy:AGENT-SYSTEM.md, gitignore:.gitignore, append-pointer:CLAUDE.md,
  SKIP-agents-md(non-plasma content):AGENTS.md', apply '  ~ toy  copy:AGENT-SYSTEM.md,
  gitignore:.gitignore, append-pointer:CLAUDE.md, agents-md-symlink:AGENTS.md'" -- the pointer
  landed in the real AGENTS.md, which was then replaced by a link to CLAUDE.md, a loop; and
  "hard-linked CLAUDE.md: text '# my rules\\n', one inode False, dry ... apply ..." -- the write
  split the pair, and CLAUDE.md alone got the pointer.
- A doc copy that holds the wanted text with CRLF line ends, or with a stray non-UTF-8 byte, is
  reported as `copy` and rewritten. Seen failing on a78637a, the copy compared in text
  mode: "CRLF doc copy: exit 0, rewritten False, dry '  = toy                  up to date'" and
  "non-UTF-8 doc copy: exit 0, rewritten False, dry \"  ! toy                  ERROR: 'utf-8' codec
  can't decode byte 0xff in position 0: invalid start byte -- skipped, other projects unaffected\"".
- Two projects that name one project_path both run, and a project is tagged and scoped by its file
  name, not its `project` field. Seen failing on a78637a, projects keyed by path with
  the field as the name: "two projects, one project_path: exit 0, lines ['  ~ toy2 ...']: ...
  managed projects: 2 (1 repo-owned)" (the last project won), and "project whose project field is
  not its file name: exit 0: ... managed projects: 2 (1 repo-owned) | | | 0 change(s) would apply."
  (`--project toy` scoped the run to a project named `other`, so to nothing).
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))), "tests"))
import sandbox  # noqa: E402
from sandbox import tail  # noqa: E402

SCRIPT = os.path.join("scripts", "sync", "sync_system_doc.py")
DOC = os.path.join(".claude", "AGENT-SYSTEM.md")
BEGIN = re.search(r'^BEGIN = "(.*)"$', open(os.path.join(sandbox.PLASMA, "plasma", "system_doc.py"), encoding="utf-8").read(), re.M).group(1)
NOTE = "IMPORTANT USER NOTE: never commit the staging database.\n"
# CLAUDE.md files whose BEGIN marker is not plasma's block: quoted in prose, or an orphan on a line of its own.
STRAY = {"stray-prose": "# app\n\nplasma puts its block between %s markers.\n\n" % BEGIN + NOTE,
         "stray-orphan": "# app\n\n%s\n\n" % BEGIN + NOTE}
VERDICT_CMD = "pnpm verdict <dir>"
PLUGIN_TEXT = "Use <PLUGIN>/run.py to make the toy, then <PLUGIN:alt>/x.py."
VERDICT_BAD = {"verdict-bad-int": 5, "verdict-bad-empty": "", "verdict-bad-blank": "  ", "verdict-bad-null": None}
BAD = {"broken.claude.json": "{broken", "null.claude.json": "null", "list.claude.json": "[1]"}


CAN_SYMLINK = sandbox._sysutil().can_symlink()  # False on Windows without Developer Mode; junctions still work there


def link_dir(target, link):
    """A directory link: a symlink, or on Windows an NTFS junction (no privilege needed; os.path.islink() is False for it)."""
    if sys.platform == "win32":
        import _winapi
        _winapi.CreateJunction(os.path.abspath(target), link)
    else:
        os.symlink(target, link)


def not_run(what):
    print("NOT RUN, NOT ARMED: %s (no symbolic link here; Windows needs Developer Mode)" % what)


def write(p, text):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)


def world(case):
    t = sandbox.mkdtemp("sysdoc-test-")
    WORLDS[t] = case
    root, home, projects = (os.path.join(t, d) for d in ("plasma", "home", "projects"))
    stack = sandbox.stack_of(home)  # config/ is the stack's (lib.STACK), under the toy HOME
    sandbox.mini_root(root, SCRIPT, os.path.join("plasma", "owned.py"), os.path.join("plasma", "system_doc.py"), os.path.join("plasma", "plugins.py"), stack=stack)  # the script claims what it creates
    # The canonical doc is the fixture's, never this checkout's config/AGENT-SYSTEM.md, which a copy_engine copy lacks:
    # red before, on a copy_engine copy in a toy HOME (M1), "FileNotFoundError: [Errno 2] No such
    # file or directory: '.../docs/AGENT-SYSTEM.md'" (its path before it moved to config/) from mini_root's copy. The cases compare copies of it with
    # the doc they wrote, never with its text.
    os.makedirs(os.path.join(stack, "config"), exist_ok=True)
    shutil.copy(os.path.join(sandbox.PLASMA, "tests", "fixtures", "config", "AGENT-SYSTEM.md"), os.path.join(stack, "config", "AGENT-SYSTEM.md"))
    os.makedirs(home, exist_ok=True)
    for name, extra in (("toy", {}), ("portal", {"frozen": True, "writes_tracked_files": False})):
        pp = os.path.join(projects, name)
        os.makedirs(pp)
        sandbox.git(pp, "init", "-q")
        write(os.path.join(stack, "config", "projects", name + ".claude.json"),
              json.dumps(dict({"project": name, "project_path": pp}, **extra)))
    if case in ("ui", "ui-no-design", "no-ui-with-design") or case.startswith(("verdict", "no-ui-verdict")):
        prof = {"project": "toy", "project_path": os.path.join(projects, "toy")}
        if case != "no-ui-with-design" and not case.startswith("no-ui-verdict"):
            prof["ui"] = True
        if case.startswith(("verdict", "no-ui-verdict")):
            prof["verdict_command"] = VERDICT_BAD.get(case, VERDICT_CMD)
        write(os.path.join(stack, "config", "projects", "toy.claude.json"), json.dumps(prof))
        if case not in ("ui-no-design", "verdict-no-design"):   # the tool the generic paragraph names exists in this checkout; a stranger's has none
            write(os.path.join(root, "scripts", "design", "design.py"), "")
    if case in ("plugin", "plugin-unlisted", "plugin-ui"):
        prof = {"project": "toy", "project_path": os.path.join(projects, "toy")}
        if case != "plugin-unlisted":
            prof["plugins"] = ["toy"]
        if case == "plugin-ui":
            prof["ui"] = True
        write(os.path.join(stack, "config", "projects", "toy.claude.json"), json.dumps(prof))
        write(os.path.join(home, ".plasma", "plugins", "toy", "plasma-plugin.json"), json.dumps({"instructions": PLUGIN_TEXT}))
        write(os.path.join(root, "scripts", "design", "design.py"), "")
    write(os.path.join(projects, "portal", "AGENTS.md"), "# portal, owned by its repo\n")
    # Its own .gitignore covers the doc, so unfrozen it WOULD get a copy: the freeze check can fail.
    write(os.path.join(projects, "portal", ".gitignore"), ".claude/AGENT-SYSTEM.md\n")
    if case in ("claude-link", "doc-link"):
        outside = os.path.join(t, "outside")
        write(os.path.join(outside, "AGENT-SYSTEM.md"), "VICTIM\n")
        if case == "claude-link":
            link_dir(outside, os.path.join(projects, "toy", ".claude"))
        else:
            os.makedirs(os.path.join(projects, "toy", ".claude"))
            os.symlink(os.path.join(outside, "AGENT-SYSTEM.md"), os.path.join(projects, "toy", ".claude", "AGENT-SYSTEM.md"))
    elif case in ("migrate-gi-symlink", "migrate-gi-ok"):
        write(os.path.join(projects, "toy", "CLAUDE.local.md"), "# local\n")
        write(os.path.join(t, "shared-gitignore"), "node_modules/\n")
        if case == "migrate-gi-symlink":
            os.symlink(os.path.join(t, "shared-gitignore"), os.path.join(projects, "toy", ".gitignore"))
    elif case == "migrate-stale-claim":
        write(os.path.join(projects, "toy", "AGENTS.md"), "# mine\n")
    elif case == "gitignore-symlink":
        write(os.path.join(t, "shared-gitignore"), "node_modules/\n")
        os.symlink(os.path.join(t, "shared-gitignore"), os.path.join(projects, "toy", ".gitignore"))
    elif case == "malformed":
        for name, text in BAD.items():
            write(os.path.join(stack, "config", "projects", name), text)
    elif case == "agents-symlink":
        write(os.path.join(projects, "toy", "CLAUDE.md"), "# my rules\n")
        os.symlink("CLAUDE.md", os.path.join(projects, "toy", "AGENTS.md"))
    elif case == "agents-hardlink":
        write(os.path.join(projects, "toy", "CLAUDE.md"), "# my rules\n")
        os.link(os.path.join(projects, "toy", "CLAUDE.md"), os.path.join(projects, "toy", "AGENTS.md"))
    elif case in STRAY:
        write(os.path.join(projects, "toy", "AGENTS.md"), STRAY[case])
    elif case == "refused":
        write(os.path.join(t, "other", "bin", "plasma"), "")
        sandbox.installed_settings(home, os.path.join(t, "other"))
    elif case == "shared-path":
        write(os.path.join(stack, "config", "projects", "toy2.claude.json"),
              json.dumps({"project": "toy2", "project_path": os.path.join(projects, "toy")}))
    elif case == "renamed":
        write(os.path.join(stack, "config", "projects", "toy.claude.json"),
              json.dumps({"project": "other", "project_path": os.path.join(projects, "toy")}))
    return t


def text(p):
    """p's content, or None when it cannot be read (a link loop raises ELOOP)."""
    try:
        with open(p, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


END_LINE = re.search(r'^END = "(.*)"$', open(os.path.join(sandbox.PLASMA, "plasma", "system_doc.py"), encoding="utf-8").read(), re.M).group(1)


def toy_line(t, out):
    """The toy project's line, the verb that differs between a dry-run and an apply left out."""
    return [l.replace(t, "<toy>") for l in out.splitlines() if l.startswith("  ~ toy ") or l.startswith("  = toy ")]


def snapshot(d):
    out = {}
    for base, dirs, files in os.walk(d):
        dirs[:] = [x for x in dirs if x != ".git"]
        for n in files:
            p = os.path.join(base, n)
            with open(p, "rb") as f:
                out[os.path.relpath(p, d)] = hashlib.sha256(f.read()).hexdigest()
    return out


BANG = re.compile(r"(?m)^\s*!")
RULE = []  # runs that broke the exit rule, reported as failures by main()
WORLDS = {}  # toy root -> its case name


def run(t, *args):
    """The script over every project, or over the one a --project in `args` names (it wins over --all).
    Every run is held to plasma/sync.py agent_config's exit rule, which this step keeps too: a line
    whose first non-space character is '!' means exit 1, and no other line does. Red on 0ad2214,
    whose main() always returned None: "exit rule: malformed: exit 0, first '!' line
    '  ! could not read <stack>/config/projects/broken.claude.json: Expecting property name
    enclosed in double quotes: line 1 column 2 (char 1)'", the same for the malformed --apply."""
    r = subprocess.run([sys.executable, os.path.join(t, "plasma", SCRIPT), "--all"] + list(args), cwd=t,
                       env=sandbox.bare_env(os.path.join(t, "home"), t), capture_output=True, text=True, timeout=120)
    out = r.stdout + r.stderr
    bang = BANG.search(out)
    if bool(bang) != (r.returncode != 0):
        RULE.append("exit rule: %s%s: exit %d, %s" % (
            WORLDS.get(t, "?"), "".join(" " + a for a in args), r.returncode,
            "first '!' line %r" % out[bang.start():].lstrip("\n").splitlines()[0].replace(t, "<t>") if bang
            else "no '!' line"))
    return r.returncode, out


def main():
    failures = []
    projects = lambda t: os.path.join(t, "projects")

    t = world("plain")
    before = snapshot(os.path.join(projects(t), "portal"))
    rc, out = run(t, "--apply")
    toy = os.path.join(projects(t), "toy")
    gi = open(os.path.join(toy, ".gitignore")).read() if os.path.exists(os.path.join(toy, ".gitignore")) else ""
    if rc or not os.path.isfile(os.path.join(toy, DOC)) or ".claude/AGENT-SYSTEM.md" not in gi.splitlines() \
            or not os.path.isfile(os.path.join(toy, "AGENTS.md")) or os.path.islink(os.path.join(toy, "AGENTS.md")) \
            or os.path.lexists(os.path.join(toy, "CLAUDE.md")):
        failures.append("plain project: exit %d, doc %s, .gitignore %r: %s"
                        % (rc, os.path.isfile(os.path.join(toy, DOC)), gi, tail(out)))
    if snapshot(os.path.join(projects(t), "portal")) != before:
        failures.append("the frozen project was written: %s" % tail(out))

    # B4 of the part 8 council: this case and the agents-symlink one made raw symlinks, so the suite died with
    # "OSError: [WinError 1314] A required privilege is not held by the client" (exit 1) on Windows without Developer Mode.
    if CAN_SYMLINK:
        t = world("gitignore-symlink")
        rc, out = run(t, "--apply")
        toy = os.path.join(projects(t), "toy")
        lines = [l for l in out.splitlines() if " toy " in l]
        if os.path.exists(os.path.join(toy, DOC)) or not os.path.islink(os.path.join(toy, ".gitignore")) \
                or open(os.path.join(t, "shared-gitignore")).read() != "node_modules/\n":
            failures.append("symlinked .gitignore: the doc was written %s, the link kept %s, lines %r"
                            % (os.path.exists(os.path.join(toy, DOC)), os.path.islink(os.path.join(toy, ".gitignore")), lines))
    else:
        not_run("symlinked .gitignore")

    t = world("refused")
    before = snapshot(projects(t))
    rc, out = run(t, "--apply")
    if snapshot(projects(t)) != before or "MODE: DRY-RUN" not in out or "would apply" not in out:
        failures.append("refused apply: projects changed %s: %s" % (snapshot(projects(t)) != before, tail(out)))

    # The good projects' output must not move: compared, with the '!' lines dropped, to a plain world's.
    plain = world("plain")
    _, plain_out = run(plain)
    t = world("malformed")
    rc, out = run(t)
    named = [l for l in out.splitlines() if l.startswith("  ! could not read ")]
    same = [l for l in out.replace(t, "@T@").splitlines() if not l.startswith("  ! could not read ")] \
        == plain_out.replace(plain, "@T@").splitlines()
    rc_apply, out_apply = run(t, "--apply")
    doc = os.path.isfile(os.path.join(projects(t), "toy", DOC))
    if (rc, rc_apply) != (1, 1) or sorted(os.path.basename(l.split(": ")[0].split()[-1]) for l in named) != sorted(BAD) \
            or not same or not doc:
        failures.append("malformed projects: exit %d and %d, %d '! could not read' line(s), good output unchanged %s, "
                        "doc %s: %s" % (rc, rc_apply, len(named), same, doc, tail(out + out_apply)))

    # AGENTS.md -> CLAUDE.md: nothing is written through the link, and the dry-run says what the
    # apply does. The doc copy and the .gitignore line do not depend on AGENTS.md and still happen.
    if CAN_SYMLINK:
        t = world("agents-symlink")
        toy = os.path.join(projects(t), "toy")
        _, dry = run(t)
        rc, out = run(t, "--apply")
        agents, claude = os.path.join(toy, "AGENTS.md"), os.path.join(toy, "CLAUDE.md")
        link = os.readlink(agents) if os.path.islink(agents) else None
        ok = (not rc and not os.path.islink(claude) and text(claude) == "# my rules\n" and link == "CLAUDE.md"
              and toy_line(t, dry) == toy_line(t, out) and os.path.isfile(os.path.join(toy, DOC))
              and any("SKIP-agents-md(a symlink" in l for l in toy_line(t, out)))
        if not ok:
            failures.append("AGENTS.md -> CLAUDE.md: CLAUDE.md a link %s, text %r, AGENTS.md -> %r, dry %r, apply %r"
                            % (os.path.islink(claude), text(claude), link, " ".join(toy_line(t, dry)),
                               " ".join(toy_line(t, out))))
    else:
        not_run("AGENTS.md -> CLAUDE.md")

    # Windows without Developer Mode: AGENTS.md is now a real file (no symlink), so the project gets its
    # real AGENTS.md and exits 0 even when can_symlink() is False.
    t = world("plain")
    with open(os.path.join(t, "plasma", "plasma", "sysutil.py"), "a", encoding="utf-8") as fh:
        fh.write("\n\ndef can_symlink():\n    return False\n\n\ndef symlink(target, link):\n    raise SymlinkError(DEV_MODE)\n")
    toy = os.path.join(projects(t), "toy")
    _, dry = run(t)
    rc, out = run(t, "--apply")
    if rc or not os.path.isfile(os.path.join(toy, "AGENTS.md")) or os.path.islink(os.path.join(toy, "AGENTS.md")) \
            or os.path.lexists(os.path.join(toy, "CLAUDE.md")):
        failures.append("no symlink privilege: exit %d, AGENTS.md %s, dry %r, apply %r"
                        % (rc, os.path.isfile(os.path.join(toy, "AGENTS.md")), " ".join(toy_line(t, dry)), tail(out)))

    # The same file under two names without a symlink: a hard link. Writing AGENTS.md through a
    # temp file and a rename splits the pair; the SKIP keeps them one file.
    t = world("agents-hardlink")
    toy = os.path.join(projects(t), "toy")
    _, dry = run(t)
    rc, out = run(t, "--apply")
    agents, claude = os.path.join(toy, "AGENTS.md"), os.path.join(toy, "CLAUDE.md")
    one = os.path.samefile(agents, claude)
    if rc or not one or text(claude) != "# my rules\n" or toy_line(t, dry) != toy_line(t, out) \
            or not any("SKIP-agents-md(the same file as CLAUDE.md)" in l for l in toy_line(t, out)):
        failures.append("hard-linked AGENTS.md: text %r, one inode %s, dry %r, apply %r"
                        % (text(claude), one, " ".join(toy_line(t, dry)), " ".join(toy_line(t, out))))

    # A doc copy that differs from the wanted text only in its bytes is rewritten: CRLF line ends
    # (read in text mode they compared equal), and a stray non-UTF-8 byte (the read raised).
    for what, damage in (("CRLF", lambda b: b.replace(b"\n", b"\r\n")), ("non-UTF-8", lambda b: b"\xff" + b)):
        t = world("plain")
        run(t, "--apply")
        doc_path = os.path.join(projects(t), "toy", DOC)
        with open(doc_path, "rb") as f:
            good = f.read()
        with open(doc_path, "wb") as f:
            f.write(damage(good))
        _, dry = run(t)
        rc, out = run(t, "--apply")
        with open(doc_path, "rb") as f:
            now = f.read()
        if rc or not any("copy:AGENT-SYSTEM.md" in l for l in toy_line(t, dry)) or now != good:
            failures.append("%s doc copy: exit %d, rewritten %s, dry %r"
                            % (what, rc, now == good, " ".join(l for l in dry.splitlines() if " toy " in l)))

    # Two projects naming one directory both run; one path used to key a dict and the last one won.
    t = world("shared-path")
    rc, out = run(t)
    lines = [l for l in out.splitlines() if l.startswith("  ~ toy ") or l.startswith("  ~ toy2 ")]
    if rc or len(lines) != 2 or "managed projects: 3 (1 repo-owned)" not in out:
        failures.append("two projects, one project_path: exit %d, lines %r: %s" % (rc, lines, tail(out, 25)))

    # A project is named by its file, as --project and the session scope name it, not by its field.
    t = world("renamed")
    rc, out = run(t, "--project", "toy")
    if rc or not any(l.startswith("  ~ toy ") for l in out.splitlines()) or " other " in out:
        failures.append("project whose project field is not its file name: exit %d: %s" % (rc, tail(out, 25)))

    # A CLAUDE.md with a BEGIN that opens no block (quoted in prose, or an orphan) keeps every byte of the
    # user's text through two syncs, and is named on a '  ! ' line: ensure_pointer replaced from the first BEGIN
    # to the first END, so the second sync took the user's note with it. Red on 34c191b: see the commit body.
    # The control: one complete pair around the user's text is still replaced in place, the text outside kept.
    for case in sorted(STRAY):
        t = world(case)
        toy = os.path.join(projects(t), "toy", "AGENTS.md")
        _, dry = run(t)
        run(t, "--apply")
        rc, out = run(t, "--apply")
        got = text(toy)
        named = [l for l in out.splitlines() if l.startswith("  !") and "AGENTS.md" in l]
        dry_says = any(l.startswith("  !") and "AGENTS.md" in l for l in dry.splitlines())
        if got != STRAY[case] or not named or not rc or not dry_says:
            failures.append("%s: file unchanged after 2 --apply %s, '  ! ' line naming AGENTS.md %s, exit %d, "
                            "dry-run says it %s, got %r" % (case, got == STRAY[case], bool(named), rc, dry_says, got))
    t = world("plain")
    toy = os.path.join(projects(t), "toy", "AGENTS.md")
    run(t, "--apply")
    block = text(toy)
    write(toy, "# mine\n\n" + block.replace("Shared agent-config system", "Old title") + "\n" + NOTE)
    rc, out = run(t, "--apply")
    got = text(toy)
    if rc or got != "# mine\n\n" + block + "\n" + NOTE:
        failures.append("one complete pair is replaced in place, the text around it kept: exit %d, got %r" % (rc, got))

    # The pointer block was fenced by LIFEOS-SYSTEM-POINTER before it was renamed PLASMA-SYSTEM-POINTER. A file that
    # still carries the old pair gets it replaced by the new pair on the next sync: one block, the user's text outside
    # untouched, and the sync after that writes nothing. A file with one old and one new block is an error, named,
    # left byte-identical. Red before the migration (old markers unknown, the block appended beside them):
    # "old marker pair migrated: exit 0, got '# mine\n\n<!-- BEGIN LIFEOS-SYSTEM-POINTER ...' (two blocks)".
    _src = open(os.path.join(sandbox.PLASMA, "plasma", "system_doc.py"), encoding="utf-8").read()
    OLD_B, OLD_E = (re.search(r'^%s = "(.*)"$' % n, _src, re.M).group(1) for n in ("OLD_BEGIN", "OLD_END"))
    t = world("plain")
    toy = os.path.join(projects(t), "toy", "AGENTS.md")
    run(t, "--apply")
    block = text(toy)
    old_block = block.replace(BEGIN, OLD_B).replace(END_LINE, OLD_E).replace("Shared agent-config system", "Old title")
    if OLD_B == BEGIN or OLD_E == END_LINE or BEGIN not in block:
        failures.append("old marker control: the old markers equal the new, or the block lacks BEGIN")
    write(toy, "# mine\n\n" + old_block + "\n" + NOTE)
    rc, out = run(t, "--apply")
    got = text(toy)
    if rc or got != "# mine\n\n" + block + "\n" + NOTE or OLD_B in (got or ""):
        failures.append("old marker pair migrated: exit %d, got %r" % (rc, got))
    rc, out = run(t, "--apply")
    if rc or "0 change(s) applied." not in out or text(toy) != got:
        failures.append("the sync after the migration is not a no-op: exit %d, %s" % (rc, tail(out)))
    mixed = "# mine\n\n" + old_block + "\n" + NOTE + "\n" + block
    write(toy, mixed)
    rc, out = run(t, "--apply")
    named = [l for l in out.splitlines() if l.startswith("  !") and "AGENTS.md" in l]
    if text(toy) != mixed or not named or not rc:
        failures.append("one old and one new block: file unchanged %s, '  ! ' line naming AGENTS.md %s, exit %d"
                        % (text(toy) == mixed, bool(named), rc))

    # The verdict paragraph belongs to a project's own `verdict_command` or to a plugin's instructions, never to this checkout's
    # scripts/design/design.py: a `ui` project with neither gets no paragraph even where the checkout has the script, and its block
    # is the plain project's, byte for byte.
    # Red on the code that read design.py: "a ui project without a plugin gets no paragraph: ... naming <t>/plasma/scripts/design/design.py verdict".
    t = world("plain")
    run(t, "--apply")
    plain_block = (text(os.path.join(projects(t), "toy", "AGENTS.md")) or "").replace(t.replace("\\", "/"), "<T>")
    for case in ("ui", "ui-no-design", "no-ui-with-design"):
        t = world(case)
        rc, out = run(t, "--apply")
        got = text(os.path.join(projects(t), "toy", "AGENTS.md")) or ""
        if rc or "verdict page" in got or got.replace(t.replace("\\", "/"), "<T>") != plain_block:
            failures.append("a ui project without a plugin gets no paragraph (%s): exit %d, got %r" % (case, rc, got[-400:]))

    # A listed plugin's `instructions` go in the pointer block, `<PLUGIN>` written as the plugin folder in its home form (~/.plasma/plugins/<name>);
    # a project that does not list it gets none. Red before the code: "plugin paragraph in the pointer: got ''".
    # `<PLUGIN:alt>` is the machine folder of the other plugin: red (seen) the paragraph said <ROOT>/plugins/alt/x.py.
    for case, want in (("plugin", True), ("plugin-unlisted", False), ("plugin-ui", True)):
        t = world(case)
        rc, out = run(t, "--apply")
        got = text(os.path.join(projects(t), "toy", "AGENTS.md")) or ""
        para = "\n" + PLUGIN_TEXT.replace("<PLUGIN>", "~/.plasma/plugins/toy").replace("<PLUGIN:alt>", "~/.plasma/plugins/alt") + "\n"
        has = (para + END_LINE) in got
        if rc or has != want or "<PLUGIN>" in got or "design.py" in got:
            failures.append("%s: plugin paragraph in the pointer present %s (want %s), exit %d: %r" % (case, has, want, rc, got[-400:]))
        if want:
            rc, out = run(t, "--apply")
            if rc or "0 change(s) applied." not in out:
                failures.append("%s: a second --apply is not a no-op: exit %d, %s" % (case, rc, tail(out)))
            # While plasma refuses the plugin's file its paragraph stays, as what the sync wrote does. Red before: "plugin: the plugin's file is
            # refused: its paragraph is gone, ~ toy  update-pointer:AGENTS.md".
            write(os.path.join(t, "home", ".plasma", "plugins", "toy", "plasma-plugin.json"), json.dumps({"instructions": PLUGIN_TEXT, "surprise": 1}))
            rc, out = run(t, "--apply")
            if (text(os.path.join(projects(t), "toy", "AGENTS.md")) or "") != got:
                failures.append("%s: the plugin's file is refused: its paragraph is gone, %s" % (case, tail(out)))

    # A project's own `verdict_command` is the whole verdict paragraph: it names that command and no plasma path, and needs nothing from
    # this checkout. Red on the paragraph that still said "use it, not plasma's `design.py verdict`".
    own = ("\n**A UI change that needs a choice from the owner** (variants to compare, review findings to triage, changed "
           "screenshots to accept) goes on a verdict page, never into a chat question. In this project the command is `pnpm verdict <dir>`: "
           "use it; this file describes how it is used. End your message with the `xdg-open` line it prints.\n")
    for case in ("verdict", "verdict-no-design"):
        t = world(case)
        rc, out = run(t, "--apply")
        got = text(os.path.join(projects(t), "toy", "AGENTS.md")) or ""
        if rc or not got.endswith(own + END_LINE + "\n") or got.count("verdict page") != 1:
            failures.append("%s: ui + verdict_command: exit %d, the block does not end with the project's own paragraph: %r"
                            % (case, rc, got[-700:]))
        if "scripts/design" in got or "plasma/" in got.split("## Shared agent-config system")[-1].split("**A UI change")[-1]:
            failures.append("%s: the project's own paragraph names a plasma path: %r" % (case, got[-700:]))
        rc, out = run(t, "--apply")
        if rc or "0 change(s) applied." not in out:
            failures.append("%s: a second --apply is not a no-op: exit %d, %s" % (case, rc, tail(out)))
    # With a plugin whose instructions hold a verdict paragraph too, the project gets one, its own, and keeps the plugin's other
    # paragraphs byte for byte; without a `verdict_command` the plugin's text is whole (the control).
    generic = "**A UI change that needs a choice from the owner** goes on a verdict page: run `<PLUGIN>/toy.py verdict`."
    for case, field, rest in (("verdict", {"verdict_command": VERDICT_CMD}, PLUGIN_TEXT), ("ui", {}, PLUGIN_TEXT),
                              ("verdict", {"verdict_command": VERDICT_CMD}, "")):
        t = world(case)
        write(os.path.join(sandbox.stack_of(os.path.join(t, "home")), "config", "projects", "toy.claude.json"), json.dumps(
            dict({"project": "toy", "project_path": os.path.join(projects(t), "toy"), "ui": True, "plugins": ["toy"]}, **field)))
        write(os.path.join(t, "home", ".plasma", "plugins", "toy", "plasma-plugin.json"),
              json.dumps({"instructions": generic + "\n\n" + rest}))
        rc, out = run(t, "--apply")
        got = text(os.path.join(projects(t), "toy", "AGENTS.md")) or ""
        want = (own if field else "\n" + generic + "\n") + ("\n" + rest + "\n" if rest else "")
        want = want.replace("<PLUGIN>", "~/.plasma/plugins/toy").replace("<PLUGIN:alt>", "~/.plasma/plugins/alt") + END_LINE + "\n"
        if rc or got.count("**A UI change") != 1 or not got.endswith(want):
            failures.append("%s + a plugin's verdict paragraph: exit %d, %d verdict paragraphs (want 1), the block ends %r, want %r"
                            % (case, rc, got.count("**A UI change"), got[-len(want):], want))
    t = world("no-ui-verdict")   # the paragraph is for ui projects only
    rc, out = run(t, "--apply")
    got = text(os.path.join(projects(t), "toy", "AGENTS.md")) or ""
    if rc or "A UI change" in got:
        failures.append("verdict_command without ui: exit %d, a paragraph was written: %r" % (rc, got[-500:]))
    # A block without a paragraph gains the project's own in place once the project gets the field, then stable.
    t = world("ui")
    run(t, "--apply")
    toy_md = os.path.join(projects(t), "toy", "AGENTS.md")
    write(toy_md, "# mine\n\n" + (text(toy_md) or "") + "\n" + NOTE)
    bare_block = text(toy_md)
    write(os.path.join(sandbox.stack_of(os.path.join(t, "home")), "config", "projects", "toy.claude.json"), json.dumps(
        {"project": "toy", "project_path": os.path.join(projects(t), "toy"), "ui": True, "verdict_command": VERDICT_CMD}))
    rc, out = run(t, "--apply")
    got = text(toy_md) or ""
    if rc or got != bare_block.replace(END_LINE, own + END_LINE, 1) or own not in got or not got.endswith(NOTE):
        failures.append("a block without a paragraph does not gain by the project's own: exit %d, got %r" % (rc, got[-800:]))
    rc, out = run(t, "--apply")
    if rc or "0 change(s) applied." not in out or text(toy_md) != got:
        failures.append("the second --apply after the replacement is not a no-op: exit %d, %s" % (rc, tail(out)))
    # A bad verdict_command is that project's error (lib.project_error): named, the project left out, no traceback.
    for case, why in (("verdict-bad-int", "verdict_command is not a string"), ("verdict-bad-null", "verdict_command is not a string"),
                      ("verdict-bad-empty", "verdict_command is empty"), ("verdict-bad-blank", "verdict_command is empty")):
        t = world(case)
        rc, out = run(t, "--apply")
        got = text(os.path.join(projects(t), "toy", "AGENTS.md"))
        if why not in out or "Traceback" in out or not rc or got is not None:
            failures.append("%s: want '%s', exit 1, no traceback, no AGENTS.md for that project: exit %d, AGENTS.md %r, %s"
                            % (case, why, rc, got and got[-200:], tail(out)))

    # B1 of the part 8 council: <project>/.claude as a link (a symlink, or an NTFS junction, which needs no privilege and for which
    # os.path.islink() is False) or the doc copy as a symlink was written through, overwriting a file outside the project.
    # Red on 6f088c5: "claude-link: exit 0, victim overwritten True, ... '<!-- GENERATED -- DO NOT EDIT'" (junction on Windows, symlink on POSIX).
    for case, victim_rel in (("claude-link", "AGENT-SYSTEM.md"), ("doc-link", "AGENT-SYSTEM.md")):
        if case == "doc-link" and not CAN_SYMLINK:
            not_run("the doc copy as a symlink")
            continue
        t = world(case)
        victim = os.path.join(t, "outside", victim_rel)
        _, dry = run(t)
        rc, out = run(t, "--apply")
        if text(victim) != "VICTIM\n" or not any("SKIP-doc" in l for l in toy_line(t, out)) or toy_line(t, dry) != toy_line(t, out):
            failures.append("%s: the file outside the project holds %r (want 'VICTIM\\n'), SKIP-doc named %s, dry %r, apply %r"
                            % (case, text(victim), any("SKIP-doc" in l for l in toy_line(t, out)),
                               " ".join(toy_line(t, dry)), " ".join(toy_line(t, out))))
    # Control: the same world with a plain directory still gets its copy.
    t = world("plain")
    run(t, "--apply")
    if not os.path.isfile(os.path.join(projects(t), "toy", DOC)):
        failures.append("B1 control: a plain .claude directory got no copy")

    # SF2 of the part 8 council: `--migrate --apply` renamed CLAUDE.local.md to AGENTS.local.md and only then found .gitignore a
    # symlink, so AGENTS.local.md was left un-ignored with exit 0. Now nothing is renamed and the exit is 1.
    # Red on 6f088c5: "migrate with a symlinked .gitignore: exit 0, CLAUDE.local.md kept False, AGENTS.local.md made True".
    if CAN_SYMLINK:
        t = world("migrate-gi-symlink")
        toy = os.path.join(projects(t), "toy")
        rc_dry, out_dry = run(t, "--migrate")
        rc, out = run(t, "--migrate", "--apply")
        if not rc or not rc_dry or not os.path.isfile(os.path.join(toy, "CLAUDE.local.md")) \
                or os.path.lexists(os.path.join(toy, "AGENTS.local.md")) \
                or open(os.path.join(t, "shared-gitignore")).read() != "node_modules/\n":
            failures.append("migrate with a symlinked .gitignore: exit %d (dry %d), CLAUDE.local.md kept %s, AGENTS.local.md made %s: %s"
                            % (rc, rc_dry, os.path.isfile(os.path.join(toy, "CLAUDE.local.md")),
                               os.path.lexists(os.path.join(toy, "AGENTS.local.md")), tail(out)))
    else:
        not_run("migrate with a symlinked .gitignore")
    # Control: with a real .gitignore the same migration renames the file and ignores it.
    t = world("migrate-gi-ok")
    toy = os.path.join(projects(t), "toy")
    rc, out = run(t, "--migrate", "--apply")
    gi = text(os.path.join(toy, ".gitignore")) or ""
    if rc or not os.path.isfile(os.path.join(toy, "AGENTS.local.md")) or os.path.lexists(os.path.join(toy, "CLAUDE.local.md")) \
            or "AGENTS.local.md" not in gi.splitlines():
        failures.append("migrate control: exit %d, .gitignore %r: %s" % (rc, gi, tail(out)))

    # SF2, second part (NIT-1): a stale ownership claim on a symlink AGENTS.md is cleared by `--migrate --apply` once AGENTS.md
    # is a real file. Red on 6f088c5: "migrate stale claim: the claim on AGENTS.md is still held".
    t = world("migrate-stale-claim")
    toy = os.path.join(projects(t), "toy")
    agents = os.path.join(toy, "AGENTS.md")
    stub = "import sys; sys.path.insert(0, %r); from plasma import owned; " % os.path.join(t, "plasma")
    env = sandbox.bare_env(os.path.join(t, "home"), t)

    def py(code):
        r = subprocess.run([sys.executable, "-c", stub + code], cwd=t, env=env, capture_output=True, text=True, timeout=60)
        return r.stdout.strip() + r.stderr.strip()
    py("owned.record(%r, [owned.claim('file', ['x'], 'old', 'toy')], True, 'system-doc')" % agents)
    held_before = py("print(len(owned.previous(%r, 'system-doc')[0]))" % agents)
    rc, out = run(t, "--migrate", "--apply")
    held_after = py("print(len(owned.previous(%r, 'system-doc')[0]))" % agents)
    if held_before != "1" or held_after != "0" or rc:
        failures.append("migrate stale claim: claims on AGENTS.md before %r, after %r, exit %d: %s" % (held_before, held_after, rc, tail(out)))

    failures += RULE
    for msg in failures:
        print("FAIL", msg)
    print("%d failure(s) over 28 cases" % len(failures))
    sandbox.cleanup(failures)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
