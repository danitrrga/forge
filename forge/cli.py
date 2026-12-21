"""forge -- one command for the agent-config platform.

  forge init             first run for a new checkout: config/forge.json, a project file for the checkout itself,
                         an empty registry and secrets file, then sync --apply --all and doctor
  forge project add DIR|NAME  set up a project: config/projects/NAME.claude.json, sync, repo kit, review gate, Linear
  forge sync [NAME | --all] [--apply]  regenerate every project's config (or NAME's), in a fixed order, one run at a time
  forge skills [--apply] the online skills, the skill links (~/.claude/skills) and the plugin CLIs (~/.local/bin), which belong to the machine, not to a project
  forge doctor [NAME]    one line per check: what is broken, and the command that fixes it;
                         with a project's name, only the checks that concern it, scoped to it
  forge test             run every test_*.py in the repo
  forge toolchain [--fix]  the third-party tools in config/toolchain.json, installed at their pin (by mise; a plugin pin by forge)
                         (and the two files forge writes for mise); --fix writes the files and installs what is missing
  forge start NAME [ARGS...]  claude started with the environment the launcher NAME of config/forge.json declares
  forge start @NAME [--dry-run] [ARGS...]  claude started with this project's session profile NAME, by flags alone (forge/launch.py)
  forge list [NAME]      every project's short card, or one project's full card (--json, --names; forge/configure.py)
  forge list @ | @NAME   the profiles of this directory's project, or one of them (--json, --names, --session ID; forge/profiles.py)
  forge config [NAME] [@PROFILE] --on|--off TYPE:NAME ...  change a project's skills, groups, servers and options, in the layer that owns each
  forge switch [@NAME]   inside a session started by `forge start @A`: restart claude with profile NAME and resume the conversation
  forge run @NAME "PROMPT"  one headless session with profile NAME; its final answer on stdout (forge/run.py)
  forge shim [--shell S] print a shell function `claude`, so that `claude @NAME` runs `forge start @NAME` (--check @NAME: the probe; forge/shim.py)
  forge lock [--apply]   config/forge.lock.json: the plugin, outside-skill and MCP package versions this machine runs
  forge update [NAME... | --all] [--apply]  move the entries of config/toolchain.json that follow upstream, then install, relink and relock;
                                       a plugin's NAME (or `forge`, the engine) moves it by its pin or by git, and the stack ~/stack is pulled
  forge update --check [--md]  the lock and the mise pins of config/toolchain.json as they are now, for release notes (asks no one)
  forge metrics NAME     a project's harness metrics from its Claude Code transcripts (--baseline: one session)
  forge session-start    the SessionStart hook: this session's project only, then a note if the toolchain is off;
                         silent unless it wrote or has one
  forge lint             [--root DIR] [--docs] --staged | --all | --range A..B | --message FILE: personal data that must not be published
  forge uninstall [NAME | --integration N] [--apply]  take out what forge wrote (forge/uninstall.py)

Every step is still the script it was (scripts/sync/*.py and the doctors); this is the one place
that says which runs, in what order, and what "healthy" means.
"""
import argparse
import contextlib
import copy
import glob
import io
import itertools
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import traceback

from forge import adapters, completion, configure, launch, lib, lockfile, owned, profiles, run, shim, skills, sysutil, toolchain, update, usage
from forge import world as worlds
from forge import new as new_cmd

# The order is the contract: the system doc comes last. (name, script, its apply flag, extra arguments.)
# Every script is a dry-run until it is given its apply flag. A session start runs these for its own project and nothing else; what it says about
# the machine (the toolchain) is check_and_tell.
SYNC = [
    ("agent config", "scripts/sync/sync_agent_config.py", "--apply", []),
    ("system doc", "scripts/sync/sync_system_doc.py", "--apply", []),
]
# forge skills: the user-scope steps, run on their own (.fwx/durable/toolchain-design.md section 5). The skill links come
# last: they link what the two steps before them wrote, and the first apply of a newly shipped skill linked none of
# it while the links ran first.
SKILLS = [
    ("online skills", "scripts/sync/materialise_skills.py", "--apply", []),
    ("skill links", "scripts/sync/relink_skills.py", "--apply", []),
]


def skills_row():
    """The `skills` row: the skills of skills/ with their group folders (skills.leaves). A leaf name that two folders hold is a FAIL naming both
    paths, since only one of them can be linked by that name. None at all is a SKIP, NOT RUN, NOT ARMED: skills/ is the user's own data, so a
    new checkout has none and `forge init` must not stop on it."""
    base = os.path.join(lib.STACK, "skills")
    found, clashes = skills.leaves(base)
    if not found:
        return lib.Result("SKIP", "skills", lib.NOT_ARMED + "no skill in %s, so no name was looked at" % lib.short(base))
    if clashes:
        return lib.Result("FAIL", "skills", "%d leaf name(s) held twice, only the first is linked: %s" % (
            len(clashes), "; ".join("%s in %s and in %s" % (n, lib.short(a), lib.short(b)) for n, a, b in clashes)))
    return lib.Result("PASS", "skills", "looked at %d skill(s) in %d group(s), every name once" % (len(found), len(skills.groups(base))))


def skill_name_clashes(only=None):
    """A WARN when a project skill (<project_path>/.claude/skills/<name>) is named like a global
    skill, else a PASS saying how many project skills in how many projects it read. The global names
    are forge's skills/ plus ~/.claude/skills, because some global skills live only there (omarchy and
    diagnose-crash link into /usr/share/omarchy). Frozen projects are skipped; the frozen drift row reports a
    frozen project's divergence. By name a frozen project is a SKIP. The name is project:skill, in
    sorted order. A project with no project_path, or whose directory is gone, is not read: a WARN naming it, and a FAIL when no project at all was read
    (non-negotiable 7). A project with no .claude/skills is read, and clean. With `only`, that
    project's skills alone (forge doctor NAME)."""
    shared = set(skills.leaves(os.path.join(lib.STACK, "skills"))[0]) | skills.global_skills()
    profs = lib.projects()
    if only and profs.get(only, {}).get("frozen"):
        return lib.Result("SKIP", "skill names", "%s: frozen, forge does not read it (the frozen drift row reports it)" % only)
    clashes, unread, read, count = [], [], 0, 0
    for name, prof in profs.items():
        if only not in (None, name) or prof.get("frozen"):
            continue
        if not prof.get("project_path") or not os.path.isdir(prof["project_path"]):
            unread.append(name)
            continue
        found = skills.skill_dirs(os.path.join(prof["project_path"], ".claude", "skills"))
        read, count = read + 1, count + len(found)
        clashes += ["%s:%s" % (name, s) for s in found if s in shared]
    note = "not read, no project_path or no such directory: %s" % ", ".join(sorted(unread)) if unread else ""
    if not read:
        return lib.Result("FAIL", "skill names", "; ".join(["no project read"] + ([note] if note else [])))
    seen = "read %d project skill(s) in %d project(s)" % (count, read)
    if clashes:
        return lib.Result("WARN", "skill names", "; ".join([", ".join(sorted(clashes))] + ([note] if note else [])))
    if unread:
        return lib.Result("WARN", "skill names", "%s; %s" % (note, seen))
    return lib.Result("PASS", "skill names", "%s, none shares a global skill's name" % seen)


DANGLING_REFS = 3  # verify_skill_refs.py's exit code for names not installed on this machine (its DANGLING)


def skill_refs_row():
    """The `skill refs` row: scripts/sync/verify_skill_refs.py, whose exit code says what it found. 0 is a PASS (it says how many projects and
    names it looked at). 3 is a WARN naming each project and the skills_keep names not installed on this machine: a skill can be installed on
    another machine of the user's, so a dangling name alone is not a defect of the project. Any other exit is a FAIL (an empty skills_keep,
    a project file that cannot be read, no project read at all). A dangling exit whose lines cannot be read back is a FAIL too."""
    r = lib.run(["scripts/sync/verify_skill_refs.py"], capture=True)
    out = (r.stdout or r.stderr).strip().splitlines() or [""]
    last = out[-1].strip()
    if r.returncode == 0:
        return lib.Result("PASS", "skill refs", last)
    if r.returncode != DANGLING_REFS:
        return lib.Result("FAIL", "skill refs", last)
    found = [m.groups() for m in (re.match(r"\s*! (\S+)\s+\d+ dangling: (.*)$", l) for l in out) if m]
    if not found:
        return lib.Result("FAIL", "skill refs", "exit %d but no dangling line to read back: %s" % (r.returncode, last))
    seen = last.split(" | ")[1] if last.count(" | ") >= 2 else ""
    return lib.Result("WARN", "skill refs", "; ".join(["%s: %s not installed on this machine" % f for f in found] + ([seen] if seen else [])))


def nested_project_roots(only=None, profs=None):
    """A FAIL when a project with skills of its own lives inside the git repository of another project. forge switches the
    enclosing project's neighbours' skills off (skills.neighbour_skills), Claude Code applies those settings inside the nested
    directory too, and an inner "on" does not override an outer "off" (tested with claude -p), so the nested
    project's own skills never appear. The standard is one git repository per project. A nested project without skills of its
    own, one with its own repository, and one nested in a repository no project owns are fine. Frozen projects and projects with
    no directory are not read, and a run that read no project at all is a FAIL (non-negotiable 7). With `only`, that project
    alone."""
    profs = lib.projects() if profs is None else profs
    bad, read, unread = [], 0, []
    for name, prof in sorted(profs.items()):
        if only not in (None, name) or prof.get("frozen"):
            continue
        pp = prof.get("project_path")
        if not pp or not os.path.isdir(pp):
            unread.append(name)
            continue
        read += 1
        here = os.path.realpath(pp)
        root = skills._repo_root(here)
        if root is None or root == here:
            continue
        outer = [n for n, o in profs.items() if n != name and o.get("project_path") and os.path.isdir(o["project_path"])
                 and here.startswith(os.path.realpath(o["project_path"]) + os.sep)
                 and skills._repo_root(os.path.realpath(o["project_path"])) == root]
        own = skills.skill_dirs(os.path.join(pp, ".claude", "skills"))
        if outer and own:
            bad.append("%s (%d skill(s) of its own) is inside %s's repository" % (name, len(own), ", ".join(sorted(outer))))
    note = "; not read, no project_path or no such directory: %s" % ", ".join(sorted(unread)) if unread else ""
    if not read:
        return lib.Result("FAIL", "project roots", "no project read" + note)
    if bad:
        return lib.Result("FAIL", "project roots", "; ".join(bad) + note)
    return lib.Result("PASS", "project roots", "read %d project(s), none hides its own skills behind an enclosing project%s" % (read, note))


def one_line(text):
    """The generator's `!` lines as one row's reason: each line without its leading `!`, `-` and spaces, joined with `; `
    (the memory invariant's header and its bullets)."""
    return "; ".join(l.strip().lstrip("!- ") for l in text.splitlines() if l.strip())


def settings_forge_would_write(name, prof, registry, secrets=None):
    """The settings.local.json document the generator would write for `prof` as if the project were not frozen, or None
    when it would write nothing because the file is already what it says. Built by the generator's own two steps
    (sync.settings_inputs, skills.settings_document), in memory and as a dry-run: no byte reaches the project, its
    memory store or the ownership record. Raises lib.Unreadable, its reason the generator's own line, when the
    generator would stop the project or leave its file unwritten (a file that resolves elsewhere while an env value
    comes from a secret): then there is nothing to compare, and taking the file as current would pass it."""
    from forge import sync  # not at import: it reads config/forge.json through hooks
    from forge import mcp
    sel = mcp.runnable([s for s in prof.get("servers", []) if s in registry], registry)[0]  # what the generator writes here
    sel = mcp.armed(sel, registry, secrets or {})[0] if mcp.secrets_loaded() else sel
    pf = os.path.join(lib.PROJECTS, name + ".claude.json")
    inputs = sync.settings_inputs(lib.Ctx(False, {name}, False), name, dict(prof), pf, sel, registry, secrets or {})
    if isinstance(inputs, str):
        raise lib.Unreadable(pf, one_line(inputs))
    built = skills.settings_document(inputs.prof, secrets, None, inputs.plans)
    if isinstance(built, str):
        raise lib.Unreadable(pf, one_line(built))
    if built is None or (lib.dumps(built.doc) == built.before and os.path.exists(built.path)):
        return None
    return built.doc


ABSENT = object()


def drift_size(doc, key):
    """How a key's value is shown in the drift row: its length when it is a list or an object (the
    row never prints a value), "absent" when the key is missing, else "set"."""
    if key not in doc:
        return "absent"
    return str(len(doc[key])) if isinstance(doc[key], (list, dict)) else "set"


def frozen_drift(only=None):
    """A WARN naming, per frozen project, the settings.local.json keys whose value differs from what
    forge would write there if the project were not frozen (settings_forge_would_write); a PASS when
    none differs. Always says how many frozen projects it compared. A frozen project that cannot be
    compared (no project_path, no such directory, a settings file that does not parse) is named in
    a WARN, and when some project is frozen and none could be compared the row is a FAIL (non-negotiable
    7); with no frozen project there is nothing to compare, a PASS. Frozen means forge writes nothing,
    not that the file does not change: Claude Code rewrites settings.local.json itself (approvals,
    permissions), and one frozen project's file approved 5 .mcp.json servers where its project said none
    (measured). Read-only. With `only`, that project's row (forge doctor NAME)."""
    profs = lib.projects()
    if only and not profs.get(only, {}).get("frozen"):
        return lib.Result("SKIP", "frozen drift", "%s is not frozen, so forge writes its settings and the generated row covers them" % only)
    frozen = {n: p for n, p in profs.items() if p.get("frozen") and only in (None, n)}
    if not frozen:
        return lib.Result("PASS", "frozen drift", "no project is frozen, nothing to compare")
    doc = lib.read_json(os.path.join(lib.STACK, "config", "mcp-registry.json"), quiet=True)
    registry = doc.get("servers") if isinstance(doc, dict) else None
    if not isinstance(registry, dict):
        return lib.Result("FAIL", "frozen drift", "config/mcp-registry.json has no servers object, so nothing was compared")
    # The secrets the generator resolves a project's `${NAME}` env values from (mcp.load_inputs, without its lines); the
    # row prints a key's size, never a value.
    from forge import mcp
    secrets = mcp.load_secrets(quiet=True)
    drifts, unread, compared = [], [], 0
    for name, prof in sorted(frozen.items()):
        if not prof.get("project_path") or not os.path.isdir(prof["project_path"]):
            unread.append(name)
            continue
        slp = os.path.join(prof["project_path"], ".claude", "settings.local.json")
        try:
            disk = lib.read_owned(slp)
            wanted = settings_forge_would_write(name, prof, registry, secrets)
        except lib.Unreadable as e:
            unread.append("%s (%s)" % (name, e.reason))
            continue
        compared += 1
        wanted = disk if wanted is None else wanted
        keys = sorted(k for k in set(disk) | set(wanted) if disk.get(k, ABSENT) != wanted.get(k, ABSENT))
        if keys:
            drifts.append("%s: %s" % (name, ", ".join("%s (%s on disk, %s from forge)" % (k, drift_size(disk, k), drift_size(wanted, k))
                                                      for k in keys)))
    count = "compared %d frozen project(s)" % compared
    note = "not read, no project_path, no such directory or an unreadable settings file: %s" % ", ".join(unread) if unread else ""
    if not compared:
        return lib.Result("FAIL", "frozen drift", "%s, and a check that saw nothing is not a pass; %s" % (count, note))
    if drifts or unread:
        return lib.Result("WARN", "frozen drift", "; ".join(drifts + ([note] if note else []) + [count]))
    return lib.Result("PASS", "frozen drift", "%s, each settings.local.json is what forge would write" % count)


# Tools that write their own block into AGENTS.md or CLAUDE.md when they detect an agent: an
# instruction to every agent that nobody reviewed (docs: research/21-para-forge/07). turbo from
# 2.11.5 (root AGENTS.md, again on every run; older turbo refuses the key below) and `next dev`
# (AGENTS.md and CLAUDE.md beside the app). Markers: node_modules/turbo/docs/reference/
# configuration.mdx (agentGuidance) and node_modules/next/dist/server/lib/generate-agent-files.d.ts.
FOREIGN_BLOCKS = {
    "turborepo-agent-rules": 'set "agentGuidance": false in the root turbo.json and delete the block',
    "nextjs-agent-rules": "set agentRules: false in next.config and delete the block",
}
# Any other <!-- BEGIN:name --> is warned too. forge's own markers (the SYSTEM-POINTER pair,
# ds-readiness:begin) have no colon after BEGIN, so they never match.
FOREIGN_BLOCK = re.compile(r"<!--\s*BEGIN:([\w.-]+)\s*-->")
FOREIGN_FIX = "a tool wrote this block; remove it and switch that tool's setting off"
INSTRUCTION_FILES = ("AGENTS.md", "CLAUDE.md")
INSTRUCTION_DEPTH = 3  # levels of directories below project_path: next dev writes beside the app
INSTRUCTION_SKIP = {"node_modules", "dist", "build", "venv", "env", "__pycache__"}  # and every hidden dir


def instruction_not_project():
    """The project names the instruction-file row does not read: config/forge.json's
    `instruction_files_skip` (a machine's lists `dev`, all of ~/dev: it would repeat every other project)."""
    return set(lib.settings().get("instruction_files_skip") or [])


def instruction_paths(root):
    """Real paths of the AGENTS.md and CLAUDE.md files up to INSTRUCTION_DEPTH levels under `root`,
    that can be read. A link (AGENTS.md -> CLAUDE.md) is its target, so a file counts once."""
    out = set()
    for d, dirs, files in os.walk(root):
        dirs[:] = [] if d[len(root):].count(os.sep) >= INSTRUCTION_DEPTH else sorted(
            x for x in dirs if not x.startswith(".") and x not in INSTRUCTION_SKIP)
        out.update(os.path.realpath(os.path.join(d, f)) for f in INSTRUCTION_FILES if f in files)
    return sorted(p for p in out if os.path.isfile(p))


def instruction_file_blocks(only=None):
    """WARN lines, one per block a tool wrote into an instruction file of a project (project:file:line
    marker: fix), else a PASS that says how many files it read; a FAIL when it read none, since a
    check that saw nothing is not a pass (non-negotiable 7). Frozen projects are skipped, and so is
    `dev`; nothing is written. A file read through two paths is one, named by its real path, and
    belongs to the deepest project that holds it (a project nested in another's tree is its own, not the outer one's). With `only`, that
    project's files alone."""
    profs, skip = lib.projects(), instruction_not_project()
    if only and (profs.get(only, {}).get("frozen") or only in skip):
        return lib.Result("SKIP", "instruction files", "%s: frozen or not a project, forge does not read it" % only)
    roots = sorted(((os.path.realpath(p["project_path"]), n) for n, p in profs.items()
                    if p.get("project_path") and not p.get("frozen") and n not in skip),
                   key=lambda r: (-len(r[0]), r[1]))
    owner, found = {}, []  # real path -> project; (project:file:line, marker, fix)
    present = 0  # instruction files that exist, readable or not
    seen = set()  # a real path is looked at once, for the deepest project that holds it
    for root, name in roots:
        for real in instruction_paths(root):
            if real in seen:
                continue
            seen.add(real)
            if only in (None, name):
                present += 1
            try:
                with open(real, encoding="utf-8", errors="replace") as fh:
                    lines = fh.read().splitlines()
            except OSError:
                continue
            owner[real] = name
            rel = os.path.relpath(real, root) if sysutil.is_inside(real, root) else real
            for i, line in enumerate(lines, 1):
                for m in FOREIGN_BLOCK.finditer(line):
                    found.append(("%s:%s:%d" % (name, rel, i), "BEGIN:" + m.group(1),
                                  FOREIGN_BLOCKS.get(m.group(1), FOREIGN_FIX)))
    # `only` filters after the attribution, so a nested project's file stays its own.
    owner = {r: n for r, n in owner.items() if only in (None, n)}
    found = [f for f in found if only in (None, f[0].split(":")[0])]
    count = "read %d instruction file(s) in %d project(s)" % (len(owner), len(set(owner.values())))
    if not owner:
        names = len({n for _, n in roots if only in (None, n)})
        here = [n for r, n in roots if only in (None, n) and os.path.isdir(r)]
        if not present and here:  # forge never writes the file, so a folder without one is a project to add it to, not a failure
            return lib.Result("SKIP", "instruction files", NOT_ARMED + "none of the %d project(s) here holds an AGENTS.md or CLAUDE.md, so "
                              "no instruction file was read (add one to the project's folder)" % len(here))
        return lib.Result("FAIL", "instruction files", "read 0 instruction files in %d project(s), and a check that saw "
                          "nothing is not a pass (%s)" % (names, "%d exist but none could be read" % present if present
                                                         else "does project_path hold an AGENTS.md or CLAUDE.md?"))
    if found:
        return [lib.Result("WARN", "instruction files", "%s %s: %s" % row) for row in sorted(found)] + [
            lib.Result("WARN", "instruction files", "%s, %d tool-managed block(s)" % (count, len(found)))]
    return lib.Result("PASS", "instruction files", count + ", no tool-managed block")


# agy's AGENTS.md truncation cap (docs/harness-facts.md: cut falls between 23,500 and 29,000 bytes, consistent with 24,000).
AGENTS_MD_MAX_BYTES = 24000
# Files that silently drop AGENTS.md in Claude Code when present in the project or any ancestor up to the drive root.
SHADOW_FILES = ("CLAUDE.md", "CLAUDE.local.md", os.path.join(".claude", "CLAUDE.md"))
# Stub include directives pointing at CLAUDE.md (either Claude Code's @path or agy's @[label](path)).
# Backslashes are folded to `/` first (_unfenced), so `@.\CLAUDE.md` matches too.
_CLAUDE_TARGET = r"(?:\./)?(?:\.claude/)?CLAUDE(?:\.local)?\.md"
STUB_CLAUDE_RE = re.compile(r"(?im)^\s*(?:@%s|@\[[^\]]*\]\(%s\))\s*$" % (_CLAUDE_TARGET, _CLAUDE_TARGET))
# Bytes of one file read to look for include lines, and the most one doctor run reads in all.
INCLUDE_READ_CAP = AGENTS_MD_MAX_BYTES + 1
# Local include lines in AGENTS.md: Claude Code `@path`, agy `@[label](path)`.
AGENTS_INCLUDE_CLAUDE_RE = re.compile(r"^\s*@([^\s\[\]()]+)\s*$")
AGENTS_INCLUDE_AGY_RE = re.compile(r"^\s*@\[[^\]]*\]\(([^)]+)\)\s*$")


def _unfenced(text):
    """`text` without its fenced code blocks (``` or ~~~, closed by the same character, at least as long): an `@` line in an
    example is not a directive. An unclosed fence runs to the end, as in CommonMark."""
    out, fence = [], None
    for line in text.splitlines():
        m = re.match(r"^\s*(`{3,}|~{3,})", line)
        if fence is None:
            if m:
                fence = m.group(1)
                continue
            out.append(line)
        elif m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not line.strip().strip(fence[0]):
            fence = None
    return chr(10).join(out)


def _ancestors(path):
    """Every directory from `path` up to the filesystem or drive root, inclusive, in order."""
    out = []
    d = os.path.abspath(path)
    while True:
        out.append(d)
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    return out


def _shadow_files(pp):
    """Paths of any CLAUDE.md, CLAUDE.local.md, or .claude/CLAUDE.md in `pp` or any ancestor up to
    the filesystem/drive root (excluding user-scope ~/.claude/CLAUDE.md, checked separately)."""
    found, seen_dirs, seen_files = [], set(), set()
    for start in (os.path.abspath(pp), os.path.realpath(pp)):
        for d in _ancestors(start):
            key = sysutil.canonical(d)
            if key in seen_dirs:
                continue
            seen_dirs.add(key)
            for rel in SHADOW_FILES:
                if rel == os.path.join(".claude", "CLAUDE.md") and sysutil.same(d, lib.HOME):
                    continue
                cand = os.path.join(d, rel)
                if os.path.lexists(cand):
                    ck = sysutil.canonical(cand)
                    if ck not in seen_files:
                        seen_files.add(ck)
                        found.append(cand)
    return found


def _agents_stub_reason(agents_path):
    """Why `agents_path` is a symlink or stub pointing to CLAUDE.md, or None."""
    if os.path.islink(agents_path):
        target = os.readlink(agents_path)
        if os.path.basename(target).lower() == "claude.md" or "claude.md" in target.lower():
            return "symlink to %s" % target
        return None
    if not os.path.isfile(agents_path):
        return None
    try:
        with open(agents_path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return None
    m = STUB_CLAUDE_RE.search(_unfenced(text).replace("\\", "/"))
    if m:
        return "stub pointing to CLAUDE.md (%s)" % m.group(0).strip()
    return None


def _include_targets(base_dir, text):
    """Unique resolved target paths referenced by `@path` or `@[label](path)` lines in `text`."""
    targets, seen = [], set()
    for line in _unfenced(text).splitlines():
        m = AGENTS_INCLUDE_AGY_RE.match(line) or AGENTS_INCLUDE_CLAUDE_RE.match(line)
        if not m:
            continue
        raw = m.group(1).strip()
        if not raw or "://" in raw:
            continue
        cand = os.path.normpath(os.path.join(base_dir, os.path.expanduser(raw)))
        try:
            key = sysutil.canonical(cand)
        except ValueError:  # `@layer:base` on Windows names an alternate data stream: not a file path
            continue
        if key not in seen:
            seen.add(key)
            targets.append(cand)
    return targets


def _expanded_agents_bytes(agents_path, root=None):
    """Total byte size of `agents_path` plus every unique existing file it includes. A file counts once by its real
    path (so an alias link or a directory-link cycle adds nothing, and so do `@AGENTS.local.md` and
    `@[local](AGENTS.local.md)` together), an include whose real path lies outside `root` (default: the folder
    of `agents_path`) is not followed, and only INCLUDE_READ_CAP bytes of a file are read to look for includes."""
    visited = set()
    root = os.path.realpath(root or os.path.dirname(os.path.abspath(agents_path)))

    def measure(path, depth):
        real = os.path.realpath(path)
        try:
            key = sysutil.canonical(real)
            if key in visited or depth > 5 or not os.path.isfile(real) or (depth and not sysutil.is_inside(real, root)):
                return 0
        except ValueError:
            return 0
        visited.add(key)
        try:
            with open(real, "rb") as fh:
                raw = fh.read(INCLUDE_READ_CAP)
            total = os.path.getsize(real)
        except OSError:
            return 0
        text = raw.decode("utf-8", errors="replace")
        for target in _include_targets(os.path.dirname(real), text):
            total += measure(target, depth + 1)
        return total

    return measure(agents_path, 0)


def agents_md_row(only=None):
    """The `agents md` row (C2: nothing silently disables AGENTS.md):
    - Shadow check: WARNs (the summary is a WARN beside them) on any CLAUDE.md, CLAUDE.local.md, or .claude/CLAUDE.md in a managed
      project or any ancestor up to the filesystem/drive root (docs/harness-facts.md).
    - User-scope ~/.claude/CLAUDE.md: a note in the summary line, not a row of its own (unproven live whether it drops project AGENTS.md).
    - Stub check: FAILs if AGENTS.md is a symlink or stub pointing to CLAUDE.md.
    - Size check: WARNs (not a FAIL: the file still loads, only agy truncates it) if AGENTS.md expanded with its
      unique local includes exceeds AGENTS_MD_MAX_BYTES (24,000 bytes, agy's truncation cap). The stub FAIL stays.
    Frozen projects are skipped (SKIP when named by `only`). Checking zero live projects when
    live projects exist is a FAIL (Rule 4)."""
    profs = lib.projects()
    if only and profs.get(only, {}).get("frozen"):
        return lib.Result("SKIP", "agents md", "%s: frozen, forge does not read it" % only)
    targets = [(n, p) for n, p in sorted(profs.items()) if only in (None, n) and not p.get("frozen")]
    if not targets:
        return lib.Result("SKIP", "agents md", NOT_ARMED + "no live project to check")
    fails, warns, infos, checked, agents_count, unread, oversize = [], [], [], 0, 0, [], 0
    for name, prof in targets:
        pp = prof.get("project_path")
        if not pp or not os.path.isdir(pp):
            unread.append(name)
            continue
        checked += 1
        for shadow in _shadow_files(pp):
            warns.append("%s: %s shadows AGENTS.md in Claude Code -- run `forge sync --migrate --apply %s` or remove/rename %s"
                         % (name, lib.short(shadow), name, lib.short(shadow)))
        ag = os.path.join(pp, "AGENTS.md")
        if os.path.lexists(ag):
            agents_count += 1
            stub = _agents_stub_reason(ag)
            if stub:
                fails.append("%s: %s is a %s -- replace with a real AGENTS.md (`forge sync --migrate --apply %s`)"
                             % (name, lib.short(ag), stub, name))
            elif os.path.isfile(ag):
                size = _expanded_agents_bytes(ag, pp)
                if size > AGENTS_MD_MAX_BYTES:
                    oversize += 1
                    warns.append("%s: %s expanded size is %d bytes (cap %d bytes; agy truncates past ~24,000 bytes) -- trim AGENTS.md or AGENTS.local.md"
                                 % (name, lib.short(ag), size, AGENTS_MD_MAX_BYTES))
    user_claude = os.path.join(lib.HOME, ".claude", "CLAUDE.md")
    if os.path.lexists(user_claude):
        infos.append("%s exists (unproven live whether it shadows project AGENTS.md; rename or remove it if AGENTS.md stops loading)" % lib.short(user_claude))
    if not checked:
        return lib.Result("FAIL", "agents md", "checked 0 project(s) (missing directory: %s), and a check that saw nothing is not a pass"
                          % ", ".join(unread))
    if fails:
        return [lib.Result("FAIL", "agents md", f) for f in fails] + [lib.Result("WARN", "agents md", w) for w in warns]
    note = "; missing directory: %s" % ", ".join(unread) if unread else ""
    summary = "checked %d project(s) (%d AGENTS.md file(s)), no stub%s file%s" % (checked, agents_count, "" if oversize else " or oversize", note)
    summary += "".join("; note: " + i for i in infos)  # an unproven claim is information, not a warning
    if warns:  # no PASS beside a real warning
        return [lib.Result("WARN", "agents md", w) for w in warns] + [lib.Result("WARN", "agents md", summary)]
    return lib.Result("WARN" if unread else "PASS", "agents md", summary)


# The smoke check of .fwx/durable/command-guard-design.md ("Tests"): for every project with
# `"command_guard": true`, the guard is wired, its config parses, and the wired command refuses a
# canary and allows a harmless command.
GUARD_KEYS = {"_doc", "secret_paths", "harness_paths"}
GUARD_ENTRY_KEY = {"secret_paths": "pattern", "harness_paths": "path"}
GUARD_CANARY, GUARD_BENIGN = "cat ~/.npmrc", "git status"


def guard_config_error(name):
    """Why config/guard/<name>.json is not usable, or None. A missing file is fine (the core runs
    alone); one that does not parse, has a key the guard does not know, or an entry of the wrong
    shape is not, because the guard refuses every call with such a file."""
    path = os.path.join(lib.STACK, "config", "guard", name + ".json")
    if not os.path.exists(path):
        return None
    where = "config/guard/%s.json" % name
    doc, e = lib.json_or_error(path)
    if e is not None:
        return "%s does not parse (%s)" % (where, e)
    if not isinstance(doc, dict):
        return "%s is not a JSON object" % where
    unknown = sorted(set(doc) - GUARD_KEYS)
    if unknown:
        return "%s has unknown key(s): %s" % (where, ", ".join(unknown))
    for key, field in GUARD_ENTRY_KEY.items():
        entries = doc.get(key, [])
        if not isinstance(entries, list) or not all(isinstance(e, dict) and isinstance(e.get(field), str) for e in entries):
            return "%s: %s is not a list of objects with a \"%s\" string" % (where, key, field)
    for e in doc.get("secret_paths", []):
        try:
            re.compile(e["pattern"])
        except re.error as err:
            return "%s: secret_paths pattern %r is not a regex (%s)" % (where, e["pattern"], err)
    return None


# What to do when a guard's canonical command (skills.canonical_hook) sits in any other entry:
# _own_guard (forge/skills.py) keeps the first entry whose command is canonical, whatever its type,
# timeout or async, so `forge sync --apply` alone does not mend it (found with Codex: "type":
# "prompt" and "timeout": 0 both passed this row).
NOT_CANONICAL = ("; an entry with the canonical command but another type, timeout or key is kept by forge sync, "
                 "so delete it by hand from settings.local.json and run forge sync --apply NAME")


def guard_hook_entries(hooks, script):
    """Every hook entry (the dict) in a settings `hooks` object's PreToolUse groups whose command
    runs `script`, with its group's matcher: [(matcher, entry)]."""
    groups = hooks.get("PreToolUse") if isinstance(hooks, dict) else None
    return [(g.get("matcher"), h) for g in groups or [] if isinstance(g, dict) for h in g.get("hooks") or []
            if script in lib.hook_text(h)]


def settings_guard_entries(prof, script):
    """The guard entries of the project's settings.local.json: (path, entries, None), the
    entries as guard_hook_entries lists them, or (path, None, why) when the file cannot be read."""
    slp = os.path.join(prof["project_path"], ".claude", "settings.local.json")
    try:
        with open(slp, encoding="utf-8") as fh:
            return slp, guard_hook_entries(json.load(fh).get("hooks"), script), None
    except (OSError, ValueError, AttributeError) as e:
        return slp, None, "%s cannot be read (%s)" % (slp, type(e).__name__)


# The command guard's group has no matcher (skills.GUARDS), so it sees every tool; Claude Code reads
# an empty matcher and "*" the same way. Any other matcher keeps the guard from some tool it covers.
GUARD_ALL_TOOLS = (None, "", "*")


def guard_problem(name, prof):
    """Why this guarded project's guard would not hold in a session, or None: the first thing wrong
    among the project's own hooks block, the settings file, the config file and the live command."""
    if guard_hook_entries(prof.get("hooks"), skills.GUARD_SCRIPT):
        return "the project's hooks block also runs %s; command_guard is the one way to turn it on" % skills.GUARD_SCRIPT
    if not prof.get("project_path"):
        return "the project has no project_path"
    slp, entries, why = settings_guard_entries(prof, skills.GUARD_SCRIPT)
    if why:
        return why
    found = [h for _, h in entries]
    command = skills.guard_command(name)
    if found != [skills.canonical_hook(command)]:
        return "%s holds %d guard entr%s %s, want exactly one: %s%s" % (
            slp, len(found), "y" if len(found) == 1 else "ies", found or "", skills.canonical_hook(command),
            NOT_CANONICAL if [lib.hook_line(h) for h in found] == [command] else "")
    if entries[0][0] not in GUARD_ALL_TOOLS:
        return "%s runs the guard behind matcher %s, want none (every tool): %s" % (slp, entries[0][0], command)
    bad = guard_config_error(name)
    if bad:
        return bad
    env = dict(os.environ, CLAUDE_PROJECT_DIR=prof["project_path"])
    for text, code in ((GUARD_CANARY, 2), (GUARD_BENIGN, 0)):
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": text}})
        try:
            argv, shell = lib.hook_argv(command)
            r = subprocess.run(argv, shell=shell, input=payload, env=env, text=True,
                               capture_output=True, timeout=skills.GUARD_TIMEOUT)
        except subprocess.TimeoutExpired:
            return "`%s` did not answer in %d s" % (text, skills.GUARD_TIMEOUT)
        if r.returncode != code:
            return "`%s` exited %d, want %d%s" % (text, r.returncode, code,
                                                   (": " + r.stderr.strip().splitlines()[-1]) if r.stderr.strip() else "")
    return None


def guard_project_errors(field, only=None):
    """[(project, why)], by name, for every project lib.projects leaves out for an error that names
    `field` (command_guard, worktree_guard): a guard the project asked for must not read as one it
    did not ask for, so the guard's smoke check FAILs a row for each. `only` scopes it to one."""
    skipped = []
    lib.projects(skipped)
    return sorted((n, why) for n, why in lib.unreadable_projects(skipped).items() if field in why and only in (None, n))


def command_guard_smoke(only=None):
    """One result per project that sets command_guard (a frozen one gets no settings, so it is not
    guarded), named `guard <project>`; one PASS when none does. With `only`, that project alone."""
    rows = []
    for name, prof in sorted(lib.projects().items()):
        if only in (None, name) and prof.get("command_guard") is True and not prof.get("frozen"):
            if lib.not_here(prof):
                rows.append(lib.not_here_result("guard " + name, name))
                continue
            why = guard_problem(name, prof)
            rows.append(lib.Result("FAIL", "guard " + name, why) if why else lib.Result(
                "PASS", "guard " + name, "one canonical entry, config ok, `%s` refused, `%s` allowed" % (GUARD_CANARY, GUARD_BENIGN)))
    rows += [lib.Result("FAIL", "guard " + n, why) for n, why in guard_project_errors("command_guard", only)]
    return rows or lib.Result("PASS", "command guard", "%s does not turn it on, or is frozen" % only if only
                              else "no project turns it on")


# The worktree guard's smoke check (W3 of research/21-para-forge/04-guarda-de-worktrees.md): for
# every project that turns it on (lib.worktree_guard_on, not frozen), its settings.local.json holds
# exactly the canonical group, matcher included, and the wired command, run from a toy linked
# worktree, refuses a Write into the toy's main checkout and allows one inside the worktree. Unlike
# the command guard's, a project that asks for it and is frozen is a FAIL (non-negotiable 7); no
# project asking for it is a SKIP.
WT_SCRIPT, WT_MATCHER = next(row[:2] for row in skills.GUARDS if row[0] == "worktree_guard.py")


def worktree_probe(command):
    """None when `command` refuses a Write from a toy linked worktree into its main checkout, with
    the hook's own BLOCKED line, and allows one inside the worktree; else why not. The toy lives in
    the temp dir, which the hook takes for scratch unless WORKTREE_GUARD_SCRATCH is set empty."""
    tmp = tempfile.mkdtemp(prefix="forge-wtguard-")
    try:
        main, wt = os.path.join(tmp, "main"), os.path.join(tmp, "main", ".claude", "worktrees", "probe")
        os.makedirs(main)
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        git_env = dict(env, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        for args in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "probe"], ["worktree", "add", "-q", "-b", "probe", wt]):
            subprocess.run(["git", "-c", "user.name=forge", "-c", "user.email=forge@localhost"] + args, cwd=main,
                           env=git_env, capture_output=True, check=True)
        for target, code in ((os.path.join(main, "guard-probe.txt"), 2), (os.path.join(wt, "guard-probe.txt"), 0)):
            payload = json.dumps({"tool_name": "Write", "tool_input": {"file_path": target, "content": "x"}, "cwd": wt})
            where = "into the main checkout" if code else "inside the worktree"
            try:
                argv, shell = lib.hook_argv(command)
                r = subprocess.run(argv, shell=shell, input=payload, env=dict(env, WORKTREE_GUARD_SCRATCH=""),
                                   text=True, capture_output=True, timeout=skills.GUARD_TIMEOUT)
            except subprocess.TimeoutExpired:
                return "a Write %s did not get an answer in %d s" % (where, skills.GUARD_TIMEOUT)
            last = (r.stderr.strip().splitlines() or [""])[-1]
            if r.returncode != code or (code and not last.startswith("worktree_guard: BLOCKED")):
                return "a Write %s from a toy worktree exited %d, want %d%s%s" % (
                    where, r.returncode, code, " with the hook's BLOCKED line" if code else "",
                    (": " + last) if last else "")
        return None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def worktree_guard_problem(name, prof):
    """Why this project's worktree guard would not hold in a session, or None."""
    if not prof.get("project_path"):
        return "the project has no project_path"
    slp, found, why = settings_guard_entries(prof, WT_SCRIPT)
    if why:
        return why
    command = skills.guard_command(name, WT_SCRIPT)
    if found != [(WT_MATCHER, skills.canonical_hook(command))]:
        return "%s holds %d worktree guard entr%s %s, want exactly one, behind matcher %s: %s%s" % (
            slp, len(found), "y" if len(found) == 1 else "ies", found or "", WT_MATCHER, skills.canonical_hook(command),
            NOT_CANONICAL if [(m, lib.hook_line(h)) for m, h in found] == [(WT_MATCHER, command)] else "")
    return worktree_probe(command)


def worktree_guard_smoke(only=None):
    """One result per project that turns the worktree guard on (a frozen one gets no settings),
    named `worktree guard <project>`, each saying how many it checked; a FAIL when none does. With
    `only`, that project alone, and a PASS when it does not turn the guard on."""
    guarded = [(n, p) for n, p in sorted(lib.projects().items()) if lib.worktree_guard_on(p) and not p.get("frozen")]
    rows = []
    for name, prof in guarded:
        if only in (None, name) and lib.not_here(prof):
            rows.append(lib.not_here_result("worktree guard " + name, name))
        elif only in (None, name):
            why = worktree_guard_problem(name, prof)
            rows.append(lib.Result("FAIL", "worktree guard " + name, "%s (%d guarded)" % (why, len(guarded))) if why
                        else lib.Result("PASS", "worktree guard " + name, "one canonical entry; from a toy worktree a Write "
                                        "into its main checkout refused, one inside allowed (%d guarded)" % len(guarded)))
    rows += [lib.Result("FAIL", "worktree guard " + n, why) for n, why in guard_project_errors("worktree_guard", only)]
    if rows:
        return rows
    if only:
        return lib.Result("PASS", "worktree guard", "%s does not turn it on, or is frozen" % only)
    # A project that asks for the guard and is frozen is configured and checked by nothing: a FAIL. No
    # project asking for it is a stranger's legitimate zero, a SKIP (.fwx/durable/portable-design.md section 6).
    frozen = [n for n, p in sorted(lib.projects().items()) if lib.worktree_guard_on(p) and p.get("frozen")]
    if frozen:
        return lib.Result("FAIL", "worktree guard", "checked 0 projects: %s turn(s) it on but frozen, so forge wires "
                          "nothing for them, and a check that saw nothing is not a pass" % ", ".join(frozen))
    return lib.Result("SKIP", "worktree guard", NOT_ARMED + "no project turns on worktree_guard")


# Ponytail for the framework's reviewing agents (hooks/ponytail_subagent.py), which a
# project wires in its own `hooks` block. For each project that does: exactly one entry under each of
# SubagentStart and UserPromptSubmit (without the second a manual /ponytail never reaches the agents), or
# one under each of those and SessionStart too (the reviewer workers of `fwx wave run` are top-level sessions
# that SubagentStart never reaches). The SubagentStart command gives fwx:reviewer Ponytail's ruleset and
# fwx:executor nothing, and a wired SessionStart command gives a reviewer worker the ruleset and an executor
# worker nothing. The probe runs the real install, so a Ponytail update that moved its builder is a FAIL,
# not a silent no-op.
PONYTAIL_SCRIPT, PONYTAIL_TIMEOUT = "ponytail_subagent.py", 15
PONYTAIL_EVENTS = (("SubagentStart", "UserPromptSubmit"), ("SessionStart", "SubagentStart", "UserPromptSubmit"))


def ponytail_entries(prof):
    """[(event, command)] of the project's own hooks that run forge's hooks/ponytail_subagent.py."""
    return [(e, lib.hook_line(h)) for e, groups in (prof.get("hooks") or {}).items() if skills._groups_ok(groups)
            for g in groups for h in g.get("hooks", []) if skills._runs_forge_guard(lib.hook_line(h), PONYTAIL_SCRIPT)]


def ponytail_problem(prof, entries):
    """Why this project's Ponytail hook would not scope Ponytail in a session, or None."""
    if prof.get("frozen"):
        return "the project wires it but is frozen, so forge writes none of its hooks"
    events = sorted(e for e, _ in entries)
    if events not in [list(s) for s in PONYTAIL_EVENTS]:
        return "the project runs %s under %s, want once under each of %s or of %s" % (PONYTAIL_SCRIPT, events, *map(list, PONYTAIL_EVENTS))
    commands = dict(entries)
    for agent, wanted in (("fwx:reviewer", True), ("fwx:executor", False)):
        why = ponytail_probe(commands["SubagentStart"], {"hook_event_name": "SubagentStart", "agent_type": agent}, agent, wanted)
        if why:
            return why
    if "SessionStart" in commands:
        for role, wanted in (("reviewer", True), ("executor", False)):
            with tempfile.TemporaryDirectory(prefix="forge-ponytail-") as tree:
                if subprocess.run(["git", "init", "-q", tree], capture_output=True, env=lib.git_env()).returncode != 0:
                    return "git init failed in %s, so a SessionStart worker could not be probed" % tree
                with open(os.path.join(tree, ".git", "fwx-worker.json"), "w") as fh:
                    json.dump({"role": role}, fh)
                why = ponytail_probe(commands["SessionStart"], {"hook_event_name": "SessionStart", "cwd": tree}, "a %s worker" % role, wanted)
            if why:
                return why
    return None


def ponytail_probe(command, payload, who, wanted):
    """Run one hook `command` on `payload`: why `who` did (not) get Ponytail's ruleset when it `wanted` (not), or None."""
    argv, shell = lib.hook_argv(command)  # an exec form (Windows, lib.resolved) is its parts, never a line for a shell
    try:
        r = subprocess.run(argv, shell=shell, input=json.dumps(payload), text=True, capture_output=True, timeout=PONYTAIL_TIMEOUT)
    except subprocess.TimeoutExpired:
        return "%s got no answer in %d s" % (who, PONYTAIL_TIMEOUT)
    try:
        out = json.loads(r.stdout)["hookSpecificOutput"]
        got = out["hookEventName"] == payload["hook_event_name"] and out["additionalContext"].startswith("PONYTAIL MODE ACTIVE")
    except (ValueError, KeyError, TypeError, AttributeError):
        got = False
    if r.returncode != 0 or got != wanted or (not wanted and r.stdout.strip()):
        last = (r.stderr.strip().splitlines() or [""])[-1]
        return "%s %s (exit %d%s)" % (who, "got no ruleset" if wanted else "got output", r.returncode, ": " + last if last else "")
    return None


def ponytail_row(only=None):
    """One result per project that wires hooks/ponytail_subagent.py, named `ponytail <project>`, each
    saying how many are wired; a SKIP when none does. With `only`, that project alone, and a PASS when it
    does not wire it."""
    wired = [(n, p, e) for n, p in sorted(lib.projects().items()) for e in [ponytail_entries(p)] if e]
    away = [n for n, p, _ in wired if lib.not_here(p)]  # no folder here: the hook is not written here, so there is nothing to probe
    wired = [w for w in wired if w[0] not in away]
    rows = [lib.not_here_result("ponytail " + n, n) for n in away if only in (None, n)]  # each absent project, named
    for name, prof, entries in wired:
        if only in (None, name):
            why = ponytail_problem(prof, entries)
            rows.append(lib.Result("FAIL", "ponytail " + name, "%s (%d wired)" % (why, len(wired))) if why
                        else lib.Result("PASS", "ponytail " + name, "fwx:reviewer gets the ruleset, fwx:executor "
                                        "nothing (%d wired)" % len(wired)))
    if rows:
        return rows
    if only:
        return lib.Result("PASS", "ponytail", "%s does not wire hooks/%s" % (only, PONYTAIL_SCRIPT))
    return lib.Result("SKIP", "ponytail", NOT_ARMED + "no project wires hooks/" + PONYTAIL_SCRIPT)


# What each integration needs that forge itself does not ship: a check returning the problem or None,
# and what a PASS says.
NOT_ARMED = lib.NOT_ARMED


def _tool_missing(a):
    """The check of an optional harness (forge/adapters/): its program on PATH."""
    return lambda: None if not a.TOOL or shutil.which(a.TOOL) else (
        "%s is on in config/forge.json but not on PATH -- install it or set integrations.%s false" % (a.TOOL, a.NAME))


INTEGRATION_NEEDS = dict({a.NAME: (_tool_missing(a), "%s found on PATH" % a.TOOL if a.TOOL else "no dependency checked here")
                          for a in adapters.registry() if a.OPTIONAL},
                         consent=(None, "its own row, `consent`, looks at the adapter, the projects and the hook"))


def hook_scripts(command):
    """The files a hook command names: every word after the first that is a path (has a `/` or ends in
    a script extension, and is not an option), plus the first word when it is itself a path. The
    interpreter (`python3`, `node`) is not one. A command that does not split (an open quote) names none."""
    # Windows: POSIX splitting reads a path's backslashes as escapes (C:\x\y.py became C:xy.py), so split as Windows quotes and
    # take the quotes off; a path there may hold either slash.
    posix = os.name != "nt"
    words = lib.hook_parts(command)  # an exec form's identity (lib.hook_line)
    if words is not None:
        posix = True
    else:
        try:
            words = shlex.split(command, posix=posix)
        except ValueError:
            return []
    if not posix:
        words = [w[1:-1] if len(w) > 1 and w[0] == w[-1] and w[0] in "\"'" else w for w in words]
    is_path = lambda w: "/" in w or os.sep in w  # noqa: E731
    found = [w for w in words[1:] if not w.startswith("-") and (is_path(w) or w.endswith((".py", ".js", ".mjs", ".sh")))]
    if words and is_path(words[0]):
        found.insert(0, words[0])
    return [os.path.expanduser(w) for w in found]


def integrations_row():
    """The `integrations` row: one line per integration in config/forge.json (PASS, FAIL when it is on and
    what it needs is missing, SKIP when it is off), one per `user_hooks` row that names a script (FAIL when
    the file is not there: a UserPromptSubmit or PreToolUse command that cannot start exits 2 and refuses
    every prompt or tool call), and a closing line that counts what was checked. A row that checked
    nothing is a FAIL, never a pass (non-negotiable 7), unless nothing at all is configured (every
    integration off, no user_hooks row): a SKIP. The hook rows come through forge.hooks, so the
    command read is the one the generator writes: `<ROOT>` expanded, an `"on": false` row left out."""
    out, checked, unread, elsewhere = [], 0, False, []
    for name in lib.INTEGRATIONS:
        if not lib.switched_on(name):
            out.append(lib.Result("SKIP", "integrations", "%s%s is off in config/forge.json" % (NOT_ARMED, name)))
            continue
        if not lib.on(name):  # lib.LINUX_ONLY_INTEGRATIONS, off Linux
            elsewhere.append(name)
            out.append(lib.Result("SKIP", "integrations", "%s%s is Linux-only for now, not looked at on %s" % (NOT_ARMED, name, sys.platform)))
            continue
        need, why = INTEGRATION_NEEDS[name]
        why = why() if callable(why) else why
        problem = need() if need else None
        checked += 1
        out.append(lib.Result("FAIL", "integrations", problem) if problem
                   else lib.Result("PASS", "integrations", "%s is on, %s" % (name, why)))
    integrations = checked
    try:
        from forge import hooks  # not at import: it reads config/forge.json
        needs = []
        rows = hooks._config_rows(needs)
    except (Exception, SystemExit) as e:
        out.append(lib.Result("FAIL", "integrations", "user_hooks not checked, forge.hooks could not read them: %s: %s"
                              % (type(e).__name__, e)))
        rows, needs, unread = [], [], True
    else:
        for marker, tool in hooks.ROW_NEEDS.items():
            if hooks.missing_tool(marker):
                # a security row (the injection scanner) dropped, so a WARN naming the fix, never a SKIP
                out.append(lib.Result("WARN", "integrations", "the %s hook row is not written, so it is not in force: %s is not on PATH"
                                      " -- install %s or put it on PATH, then run forge sync --apply --all" % (marker, tool, tool)))
    for ((event, command, _, marker, _, _), on), lacks in zip(rows, needs):
        scripts = hook_scripts(command)
        if not scripts:
            continue
        if lacks:
            out.append(lib.Result("SKIP", "integrations", "%suser_hooks row %s needs %s, which is not on this machine, so it is not written"
                                  % (NOT_ARMED, marker, lacks)))
            continue
        if not on:
            out.append(lib.Result("SKIP", "integrations", '%suser_hooks row %s is "on": false in config/forge.json' % (NOT_ARMED, marker)))
            continue
        for script in scripts:
            checked += 1
            if os.path.isfile(script):
                out.append(lib.Result("PASS", "integrations", "user_hooks row %s (%s): %s is there" % (marker, event, script)))
            else:
                out.append(lib.Result("FAIL", "integrations", 'user_hooks row %s (%s): %s does not exist, so the hook cannot start'
                                      ' -- restore it, or set "on": false on the row' % (marker, event, script)))
    none_on = ("every integration on in config/forge.json is Linux-only (%s), not looked at on %s" % (", ".join(elsewhere), sys.platform)
               if elsewhere else "every integration is off in config/forge.json")
    if not checked and not rows and not unread:
        # Nothing to check here: every integration off (or Linux-only off Linux) and no user_hooks row. A legitimate zero.
        out.append(lib.Result("SKIP", "integrations", NOT_ARMED + none_on
                              + " and no user_hooks row is configured, so there is nothing to check"))
    elif not checked:
        out.append(lib.Result("FAIL", "integrations", "checked 0: %s and no "
                              "user_hooks row names a script, so this row proved nothing" % none_on))
    else:
        out.append(lib.Result("PASS", "integrations", "checked %d: %d integration(s) on, %d user_hooks script(s)"
                              % (checked, integrations, checked - integrations)))
    return out


# The `consent` row (1.1 U4). The hook row is written with "onFailure": "block", so an entry that is there but
# whose command no longer starts (python moved by a mise upgrade, forge moved) leaves every session without Bash
# and MCP: that the entry exists proves nothing, so the row runs the installed command on two payloads.
CONSENT_MARKER = "guard_tool_use.py --consent"
CONSENT_SMOKE_BENIGN = "git status"


def _consent_guard():
    """hooks/consent_guard.py of this checkout, loaded by path: it holds consent_config and production_error,
    the one definition of what gateway.json and a project's `production` may say."""
    return lib.load_module("forge_consent_guard", os.path.join(lib.ROOT, "hooks", "consent_guard.py"))


def consent_probe_home(gateway, projects, parent=None):
    """A toy HOME (a new directory, under `parent` when given) for the consent guard: its `stack/config/` holds a copy of
    `gateway` (the gateway.json path) and one file per entry of `projects` (consent_config's list; project_path as the guard
    read it, so a `~` or `<STACK>` there does not move under the toy HOME; only the keys the guard reads), which is all the
    guard reads from HOME besides the place it writes its consent.log to (`~/.forge/state`). The caller removes it; when
    anything after its creation raises, it is removed here and the error goes on. Returns its path."""
    home = tempfile.mkdtemp(prefix="forge-consent-probe-", dir=parent)
    try:
        cfg = os.path.join(home, "stack", "config")
        os.makedirs(os.path.join(cfg, "projects"))
        shutil.copy(gateway, os.path.join(cfg, "gateway.json"))
        for p in projects:
            doc = {"project_path": p["project_path"]}
            if "production" in p:
                doc["production"] = p["production"]
            with open(os.path.join(cfg, "projects", os.path.basename(p["file"])), "w", encoding="utf-8") as fh:
                json.dump(doc, fh)
    except BaseException:
        shutil.rmtree(home, ignore_errors=True)
        raise
    return home


def consent_guard_vars(home):
    """The environment variables the consent guard runs under, on top of the caller's (the probe's and the auto-mode bench's one
    definition): FORGE_CONSENT=unattended so that no window opens; HOME the toy HOME `home` (consent_probe_home), where the
    guard's consent.log lands, so that nothing reaches the real one; and the XDG config, data, cache and state dirs left where the
    real HOME has them, so that a tool manager behind `python3` (a mise shim keeps its installs, its cache and its trust records
    there) still works; the guard itself reads none of them."""
    out = {"FORGE_CONSENT": "unattended", "HOME": home}
    for var, rest in (("XDG_CONFIG_HOME", ".config"), ("XDG_DATA_HOME", ".local/share"), ("XDG_CACHE_HOME", ".cache"),
                      ("XDG_STATE_HOME", ".local/state")):
        out[var] = os.environ.get(var) or os.path.join(lib.HOME, *rest.split("/"))
    return out


def consent_probe(home, command, cwd, payload_command, timeout, want_code, want_text=None):
    """None when the installed hook `command` (shell=True, `timeout` seconds as the hook's cap, under consent_guard_vars(`home`):
    unattended, so that no window ever opens, and the toy HOME `home` (consent_probe_home), so that the probe leaves no line in
    the real consent log) answers a Bash payload for `payload_command` with exit `want_code` (and `want_text` in stderr); else
    why not. git inside the hook reads the real HOME's ~/.gitconfig (GIT_CONFIG_GLOBAL), but an include in it that uses `~`
    resolves under the toy HOME; the rest of the real HOME is not part of what the probe proves."""
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": payload_command}, "cwd": cwd,
                          "session_id": "forge-doctor", "hook_event_name": "PreToolUse"})
    env = dict(os.environ, **consent_guard_vars(home))
    gitconfig = os.path.join(lib.HOME, ".gitconfig")
    if os.path.isfile(gitconfig):
        env["GIT_CONFIG_GLOBAL"] = gitconfig
    env.pop("CLAUDE_PROJECT_DIR", None)
    try:
        r = subprocess.run(command, shell=True, input=payload, env=env, text=True, capture_output=True,
                           timeout=timeout, cwd=cwd if os.path.isdir(cwd) else lib.ROOT)
    except subprocess.TimeoutExpired:
        return "`%s` did not answer in %d s" % (payload_command, timeout)
    last = (r.stderr.strip().splitlines() or [""])[-1]
    if r.returncode != want_code:
        return "`%s` exited %d, want %d%s" % (payload_command, r.returncode, want_code, (": " + last) if last else "")
    if want_text and want_text not in r.stderr:
        return "`%s` exited %d as wanted but its stderr has no %s%s" % (payload_command, r.returncode, want_text,
                                                                        (": " + last) if last else "")
    return None


def consent_row():
    """The `consent` row: SKIP (NOT RUN, NOT ARMED) while integrations.consent is off. On, the first problem found is
    a FAIL that names its fix, in this order: hooks/consent_guard.py that cannot be loaded (restore it); config/gateway.json
    missing or invalid (the guard's consent_config);
    the adapter missing or not executable, or the built-in one without `gum` or the Omarchy launcher; no project
    declares `production` (looking at zero is a failure: the window would never open); ~/.claude/settings.json
    without the `--consent` entry or with it lacking "onFailure": "block"; consent.timeout_s not below the entry's
    timeout; the smoke test, which runs the entry's exact command on `git status` (must exit 0) and on a push to
    a production branch with no one to ask (must exit 2 with CONSENT_UNATTENDED:). The PASS says how much it looked at."""
    from forge import hooks  # not at import: it reads config/forge.json
    if not lib.on("consent"):
        why = ("consent is Linux-only for now, off on %s" % sys.platform) if lib.switched_on("consent") else \
            "consent is off in config/forge.json"  # the OS is the reason when the config has it on (hooks.OFF_WHY's wording)
        return lib.Result("SKIP", "consent", NOT_ARMED + why + ", so the window was not looked at")
    fail = lambda why: lib.Result("FAIL", "consent", why)
    gateway = os.path.join(lib.STACK, "config", "gateway.json")
    try:
        guard = _consent_guard()
    except Exception as e:
        return fail("hooks/consent_guard.py could not be loaded (%s: %s) -- restore hooks/consent_guard.py (git checkout "
                    "hooks/consent_guard.py), or set integrations.consent false and run forge sync --apply --all" % (type(e).__name__, e))
    try:
        cfg = guard.consent_config(lib.ROOT)
    except Exception as e:
        return fail("%s -- fix config/gateway.json (examples/gateway.json is the template: cp examples/gateway.json config/gateway.json), "
                    "or set integrations.consent false and run forge sync --apply --all" % e)
    adapter, limit = cfg["adapter"], cfg["timeout_s"]
    if not os.path.isfile(adapter) or not os.access(adapter, os.X_OK):
        return fail("the adapter %s is %s -- restore it (git checkout scripts/consent/) and chmod +x it, or point consent.adapter in %s at one that is"
                    % (lib.short(adapter), "not executable" if os.path.isfile(adapter) else "not there", lib.short(gateway)))
    if sysutil.same(adapter, os.path.join(lib.ROOT, "scripts", "consent", "omarchy")):
        for tool, fix in (("gum", "install gum (pacman -S gum)"), ("omarchy-launch-floating-terminal-with-presentation", "this is not an Omarchy session: use another adapter")):
            if not shutil.which(tool):
                return fail("the omarchy adapter needs `%s` on PATH and it is not there -- %s" % (tool, fix))
    declared = [p for p in cfg["projects"] if "production" in p]
    if not declared:
        return fail("no project in config/projects declares `production`, so no call would ever match and the window would never open -- "
                    'add "production": {"branches": [...], "commands": [...]} to the file of a project that deploys')
    for p in declared:
        why = guard.production_error(p["production"])
        if why:
            return fail("%s: %s -- fix the project file; the guard refuses every call from that project while it is invalid" % (lib.short(p["file"]), why))
    where = lib.short(hooks.USER_SETTINGS)
    try:
        doc = lib.read_owned(hooks.USER_SETTINGS, None)
    except lib.Unreadable as e:
        return fail("%s is unreadable, so the --consent entry was not looked for: %s" % (where, e))
    entries = [e for e in lib.hook_entries(doc)[0] if CONSENT_MARKER in lib.hook_text(e[3])] if doc is not None else []
    if not entries:
        return fail("%s holds no `%s` entry, so the window is not wired -- forge sync --apply --all" % (where, CONSENT_MARKER))
    for event, _, _, hook in entries:
        if hook.get("onFailure") != "block":
            return fail('the %s entry under %s has onFailure %s, want "block": a hook that hangs or breaks would let the call through '
                        "-- forge sync --apply --all" % (CONSENT_MARKER, event, json.dumps(hook.get("onFailure"))))
    command, cap = entries[0][3].get("command"), entries[0][3].get("timeout")
    if isinstance(cap, bool) or not isinstance(cap, int) or limit >= cap:
        return fail("consent.timeout_s is %d and the hook entry's timeout is %s: the adapter must give up before the hook is killed, so "
                    "timeout_s must be below it -- lower timeout_s in %s, or forge sync --apply --all to restore the entry's 300"
                    % (limit, json.dumps(cap), lib.short(gateway)))
    branch_project = next((p for p in declared if p["production"].get("branches")), None)
    if branch_project:
        cwd, push = branch_project["project_path"], "git push origin %s" % branch_project["production"]["branches"][0]
    else:  # production lists commands only: a command entry stands in for the push
        stand_in = next(((p, c) for p in declared for c in p["production"].get("commands", []) if not c.startswith("mcp__")), None)
        if not stand_in:
            return fail("no project's `production` lists a branch or a command the smoke test can send, so the --consent entry was not run -- "
                        "list a branch in production.branches")
        cwd, push = stand_in[0]["project_path"], stand_in[1]
    try:
        home = consent_probe_home(gateway, cfg["projects"])
    except OSError as e:
        return fail("the smoke test could not prepare its toy HOME (%s: %s), so the --consent entry was not run" % (type(e).__name__, e))
    try:
        for text, code, marker in ((CONSENT_SMOKE_BENIGN, 0, None), (push, 2, "CONSENT_UNATTENDED:")):
            why = consent_probe(home, command, cwd, text, cap, code, marker)
            if why:
                return fail("the installed command `%s` fails its smoke test: %s -- forge sync --apply --all; if the entry is right, "
                            "hooks/guard_tool_use.py --consent itself does not answer" % (command, why))
    finally:
        shutil.rmtree(home, ignore_errors=True)
    return lib.Result("PASS", "consent", "adapter %s, timeout_s %d below the hook's %d s, %d project(s) with production, `%s` exits 0 and "
                      "`%s` exits 2 with CONSENT_UNATTENDED: through `%s`" % (lib.short(adapter), limit, cap, len(declared),
                                                                            CONSENT_SMOKE_BENIGN, push, command))


def codex_hooks_row():
    """The `codex hooks` row, by config/forge.json's `codex_harness`. False (the default): Codex gets no hook
    from forge, so ~/.codex/hooks.json holding a command forge wrote (forge.hooks.codex_commands) is a FAIL.
    True: Codex is configured like Claude Code, so the file must hold every row forge writes there, and
    it is a FAIL while forge's own writer (hooks.reconcile, run on a copy) would still change anything, and
    the PASS says how many rows it checked. Either way a file it could not read is a FAIL, and so is an
    entry of the wrong shape where the check looks: with the switch false every entry, with it true only
    the events forge has a row for (reconcile repairs those, and leaves a foreign event's entries alone, as the
    writer does). Never a PASS over what was not looked at; SKIP while codex is off, as forge sync does not
    read the file then, and with the switch true while no row lists codex."""
    if not lib.on("codex"):
        return lib.Result("SKIP", "codex hooks", NOT_ARMED + "codex is off in config/forge.json")
    from forge import hooks  # not at import: it reads config/forge.json
    where = lib.short(hooks.CODEX_HOOKS)
    try:
        doc = lib.read_owned(hooks.CODEX_HOOKS, None)
    except lib.Unreadable as e:
        return lib.Result("FAIL", "codex hooks", "%s is unreadable, so what it holds was not checked: %s" % (where, e))
    if lib.codex_harness():
        n = sum(1 for row in hooks.USER_HOOKS if hooks.CODEX in row[5])
        pending = hooks.reconcile(copy.deepcopy(doc) if doc is not None else {}, hooks.CODEX)
        if pending:
            return lib.Result("FAIL", "codex hooks", "codex_harness is true and %s %s: %s"
                              % (where, "is not there" if doc is None else "is out of date", "; ".join(pending)))
        if not n:
            return lib.Result("SKIP", "codex hooks", NOT_ARMED + "codex_harness is true but no hook row lists codex")
        return lib.Result("PASS", "codex hooks", "codex_harness is true, and %s holds all %d row(s) forge writes there" % (where, n))
    if doc is None:
        return lib.Result("PASS", "codex hooks", "%s is not there, so forge left no hook in it" % where)
    entries, bad = lib.hook_entries(doc)
    if bad:
        return lib.Result("FAIL", "codex hooks", "%s has %d entr%s of the wrong shape, so what it holds was not checked"
                          % (where, bad, "y" if bad == 1 else "ies"))
    ours = hooks.codex_commands()
    found = ["%s %s" % (event, lib.hook_line(hook)) for event, _, _, hook in entries if lib.hook_line(hook) in ours]
    if found:
        return lib.Result("FAIL", "codex hooks", "%s still holds %d hook(s) forge wrote: %s" % (where, len(found), "; ".join(found)))
    return lib.Result("PASS", "codex hooks", "%d entr%s in %s, none is forge's" % (len(entries), "y" if len(entries) == 1 else "ies", where))


def secret_deny_row():
    """The `secret deny` row: every rule of hooks.SECRET_DENY is in permissions.deny of the user-scope
    settings.json (the harness's own refusal of the secret stores, which no hook can stand in for). FAIL naming each
    missing rule and the fix when one is, when the file is not there, unreadable, or holds a `permissions` or `deny`
    of the wrong shape, `null` included (nothing was looked at then, so never a PASS, and `forge sync` leaves that
    shape alone, so the fix is by hand); WARN when the checkout's path cannot be named in a rule (hooks.SECRET_DENY_ERROR: the
    two rules naming it are skipped, the fix is to move the checkout); PASS saying how many rules it looked at."""
    from forge import hooks  # not at import: it reads config/forge.json
    want = hooks.SECRET_DENY
    where, fix = lib.short(hooks.USER_SETTINGS), "forge sync --apply --all"
    try:
        doc = lib.read_owned(hooks.USER_SETTINGS, None)
    except lib.Unreadable as e:
        return lib.Result("FAIL", "secret deny", "%s is unreadable, so its deny rules were not checked: %s" % (where, e))
    if doc is None:
        return lib.Result("FAIL", "secret deny", "%s is not there, so none of the %d secret-read deny rules is in force -- %s"
                          % (where, len(want), fix))
    perms = doc.get("permissions", {}) if isinstance(doc, dict) else None  # a key that is not there is `{}`; `null` is a wrong shape
    deny = perms.get("deny", []) if isinstance(perms, dict) else None
    if not isinstance(deny, list):
        return lib.Result("FAIL", "secret deny", "%s has %s, so its rules were not checked -- forge sync leaves that shape alone: "
                          "correct permissions.deny in %s by hand (a list of rules), then %s"
                          % (where, "a permissions that is not an object" if not isinstance(perms, dict)
                             else "a permissions.deny that is not a list", where, fix))
    missing = [r for r in want if r not in deny]
    if missing:
        return lib.Result("FAIL", "secret deny", "%d of %d secret-read deny rules are missing from %s: %s -- %s"
                          % (len(missing), len(want), where, "; ".join(missing), fix))
    if hooks.SECRET_DENY_ERROR:  # the two rules naming this checkout cannot be written (a ')' in its path): never a PASS
        return lib.Result("WARN", "secret deny", "looked at %d rule(s), all in permissions.deny of %s, but %s"
                          % (len(want), where, hooks.SECRET_DENY_ERROR.lstrip("! ")))
    return lib.Result("PASS", "secret deny", "looked at %d rule(s): all are in permissions.deny of %s" % (len(want), where))


def secret_store_row():
    """The `secret store` row: every reader opens credentials/secrets.json directly (mcp.secrets_file). FAIL when it is not
    there (a plain config/secrets.json beside it may hold the values: the fix says to move it) or does not hold a JSON object,
    so no `${VAR}` resolves; WARN while a config/secrets.json beside it is a file or folder that is not a link: nothing reads
    it any more, but it can hold old values (one stayed a copy for ten days, six secrets invisible; another time the two
    files held different values), so the row says to compare it with the store, then delete it; PASS counting the store's keys (names only). An old config/secrets.json link is
    harmless and left alone."""
    from forge import mcp
    store, old = mcp.secrets_file(), os.path.join(lib.STACK, "config", "secrets.json")
    try:
        doc = lib.read_owned(store, None)
    except lib.Unreadable as e:
        return lib.Result("FAIL", "secret store", "credentials/secrets.json is unreadable, so no ${VAR} resolves: %s -- "
                          "make it a JSON object of secret names" % e.reason)
    if doc is None:
        if os.path.isfile(old) and not os.path.islink(old):
            # The values may be in that file (the store used to be reached through it): moving it keeps them.
            return lib.Result("FAIL", "secret store", "credentials/secrets.json is not there, so no ${VAR} resolves, but "
                              "config/secrets.json is -- if it holds the values, move config/secrets.json to "
                              "credentials/secrets.json (mode 600)")
        return lib.Result("FAIL", "secret store", "credentials/secrets.json is not there, so no ${VAR} resolves -- create it as {} "
                          "with mode 600 (forge init does)")
    keys = len([k for k in doc if not k.startswith("_")])
    if os.path.lexists(old) and not os.path.islink(old):
        return lib.Result("WARN", "secret store", "config/secrets.json is a file or folder that is not a link, a copy that can "
                          "hold old values; forge reads only credentials/secrets.json (%d key(s)) -- compare it with "
                          "credentials/secrets.json, then delete it" % keys)
    return lib.Result("PASS", "secret store", "credentials/secrets.json holds %d key(s)%s" % (
        keys, "; the old config/secrets.json link is read by nothing" if os.path.islink(old) else ""))


def _loaded(loaded, file, c):
    """The document owned.current wants for claim `c` of `file`, read into `loaded` the first time and reused:
    the parsed JSON for a key, item or hook claim, the text for an ignore line or block, None for a whole-file claim
    (current reads that one itself) and for a file that is not there (current says so). Raises lib.Unreadable."""
    if c["kind"] == "file":
        return None
    kind = "text" if owned.is_text(c) else "json"
    if kind not in loaded:
        loaded[kind] = owned.read_doc(file, c)
    return loaded[kind]


def owned_row():
    """The ownership record (forge/owned.py): what each writer last put into the files it writes or merges
    into. SKIP while no record exists (nothing has recorded yet), FAIL when it cannot be read or used.
    Otherwise every claim, of every kind, is compared with what its file holds now, read the way its writer
    wrote it (owned.current: a JSON path, a hook entry, an ignore line, a whole file or link): PASS says how
    many files and claims it looked at, WARN names each claim whose value changed or went since forge wrote
    it, and each file that is gone or cannot be read, as file and `at` only, never a value. A record with no
    claim (every writer's rows are gone) is a SKIP, not a PASS over nothing."""
    if not os.path.exists(owned.path()):
        return lib.Result("SKIP", "owned", NOT_ARMED + "no ownership record yet (%s): it is written by the first forge sync --apply --all"
                          % lib.short(owned.path()))
    claims, warn = owned.load()
    if warn:
        return lib.Result("FAIL", "owned", warn.strip().removeprefix("! "))
    looked, compared, changed, absent, unread = 0, 0, [], [], []
    for file, items in claims.items():
        if not os.path.lexists(file):
            absent.append(lib.short(file))
            continue
        loaded = {}  # the file read once for all its claims: its parsed JSON, and its text for the ignore lines
        try:
            same = [owned.unchanged(file, c, _loaded(loaded, file, c)) for c in items]
        except lib.Unreadable as e:
            unread.append("%s (%s)" % (lib.short(e.path), e.reason))
            continue
        looked += 1
        for c, ok in zip(items, same):
            compared += 1
            if not ok:
                changed.append("%s %s" % (lib.short(file), json.dumps(c["at"], ensure_ascii=False)))
    seen = "%d claim(s) in %d file(s)" % (compared, looked)
    if changed or unread or (absent and not looked):
        said = (["changed since forge wrote them, so a sync leaves or repairs them: " + "; ".join(changed)] if changed else []) + (
            ["could not read: " + "; ".join(unread)] if unread else []) + (
            ["every file it names is not there: " + ", ".join(absent)] if absent and not looked else [])
        return lib.Result("WARN", "owned", "%s; looked at %s" % (" | ".join(said), seen))
    if not claims or not compared:
        return lib.Result("SKIP", "owned", NOT_ARMED + "the ownership record holds no claim")
    return lib.Result("PASS", "owned", "%s%s" % (seen, " (%d file(s) not there: %s)" % (len(absent), ", ".join(absent)) if absent else ""))


def doctor_extra_row():
    """config/forge.json's `doctor_extra`: [name, argv, fix] rows, each a command run from ROOT that
    exits 0 when healthy, shown as a row of its own named `name` (the last line of its output, and the
    fix when it fails), exactly as a command row of CHECKS is. Each argv word has `<ROOT>` and a leading `~`
    expanded, so one shared file names this machine's paths. An optional fourth element, `needs` (a program or
    a path, forge.hooks.missing_need), makes the row a SKIP (NOT RUN, NOT ARMED) where this machine lacks it: its
    command never runs. A row that is not that shape is a FAIL line, never skipped. None configured: no line."""
    from forge import hooks  # not at import: it reads config/forge.json
    out = []
    for i, row in enumerate(lib.settings().get("doctor_extra") or []):
        if not (isinstance(row, list) and len(row) in (3, 4) and isinstance(row[0], str) and isinstance(row[2], str)
                and isinstance(row[1], list) and row[1] and all(isinstance(w, str) for w in row[1])
                and (len(row) == 3 or (isinstance(row[3], str) and row[3].strip()))):
            out.append(lib.Result("FAIL", "doctor_extra", "row %d is not [name, [argv...], fix] or [name, [argv...], fix, needs]"
                                  " -- fix config/forge.json" % i))
            continue
        name, argv, fix = row[:3]
        if name.lower() in lib.LINUX_ONLY_INTEGRATIONS and not sysutil.LINUX:  # the user's own check of a Linux-only integration
            out.append(lib.Result("SKIP", name, NOT_ARMED + "%s is Linux-only for now, not looked at on %s" % (name, sys.platform)))
            continue
        lacks = hooks.missing_need(row[3].strip()) if len(row) == 4 else None
        if lacks:
            out.append(lib.Result("SKIP", name, NOT_ARMED + "it needs %s, which is not on this machine, so it was not run" % lacks))
            continue
        r = lib.run([lib.expand(w) for w in argv], capture=True)
        last = ((r.stdout or r.stderr).strip().splitlines() or [""])[-1].strip()
        out.append(lib.Result("PASS", name, last) if r.returncode == 0 else lib.Result("FAIL", name, "%s -- %s" % (last, fix)))
    return out


def framework_ignore_row(only=None):
    """The `framework ignore` row: forge/plugins.py ignore_row, for every plugin a project lists whose manifest has an ignore block."""
    from forge import plugins
    return plugins.ignore_row(only)


def framework_fields_row(only=None):
    """The `framework fields` row: forge/plugins.py fields_row, for every plugin a project lists whose manifest has a settings file."""
    from forge import plugins
    return plugins.fields_row(only)


def framework_tags_row(only=None):
    """The `framework tags` row: forge/plugins.py tags_row, for every plugin a project lists whose manifest has a catalogue."""
    from forge import plugins
    return plugins.tags_row(only)


def pr_guard_row(only=None, projects=None, plugins_root=None, gh=None, eng=None):
    """The `pr guard` row: every guarded repository (forge/guard.py `find`) is read through GitHub and must have auto-merge on, a ruleset
    at its stage (`plan` has nothing to change there), the caller on the default branch with one pin in `uses:` and in its input, and a
    catalogue holding the protected paths and `owner_merges` its project file implies, and, for a public repository, the Actions policy that
    allows `pull_request_target`, `issue_comment` and `workflow_call` for the caller (GitHub refuses the first there without one). A FAIL names `forge guard NAME --apply`. No
    repository with the flag, or no gh, login or network, is a SKIP, NOT RUN, NOT ARMED; checkouts that are not here are named, not counted."""
    from forge import guard
    projects = lib.projects() if projects is None else projects
    plugins_root = plugins_root or os.path.join(lib.MACHINE, "plugins")
    eng = eng or guard.Engine()
    dead = []

    def ask(method, path, body=None):
        try:
            return (gh or guard.gh_api)(method, path, body)
        except guard.GhError as e:
            if e.status in (0, 401):  # no gh, no login or no network: nothing GitHub says about a repository
                dead.append(str(e))
            raise

    try:
        found = guard.find(projects, plugins_root, ask, only)
    except guard.GhError:
        return lib.Result("SKIP", "pr guard", NOT_ARMED + "GitHub could not be asked (%s), so no repository was looked at" % dead[0])
    if not found.looked and not found.not_looked:
        return lib.Result("SKIP", "pr guard", NOT_ARMED + "no repository has default_branch_protected, so none was looked at")
    skipped = found.not_looked + found.skipped
    note = "; not looked at: %s" % ", ".join(skipped) if skipped else ""
    if found.unreadable:
        return lib.Result("FAIL", "pr guard", "looked at %d of %d repositories; GitHub would not show: %s | check the gh login's access to them"
                          % (len(found.repos), len(found.looked), ", ".join(found.unreadable)))
    if not found.repos:
        return lib.Result("SKIP", "pr guard", NOT_ARMED + "looked at 0 repositories%s" % note)
    bad, good = [], []
    for r in found.repos:
        try:
            steps, notes = guard.plan(r, ask, eng, pr=False)
            problems = [s.text for s in steps]
            if guard.WAITS in notes:  # stage 1 only: no gate status was ever seen, so Review gate is not required and fwx tags arm skips
                problems.append("Review gate is not required: the gate has not posted on a recent PR (startup_failure, no Actions minutes or a "
                                "broken call?)")
            if r.slug not in eng.own():
                problems += _guard_pr_problems(guard, r, ask, eng)
            # an owner's policy that blocks the gate: its note carries its own fix, which forge guard does not do
            blocked = [n for n in notes if n.startswith(guard.POLICY_BLOCKED)]
        except (guard.GhError, guard.GuardError, ValueError) as e:
            problems, blocked = ["cannot be read: %s" % e], []
        (bad if problems or blocked else good).append("%s (%s)%s" % (r.slug, ", ".join(r.names), ": " + "; ".join(problems + blocked) if problems or blocked else ""))
        if problems:
            bad[-1] += " -- fix: forge guard %s --apply" % r.name
    if bad:
        return lib.Result("FAIL", "pr guard", "looked at %d repositor%s%s: %s | a private repository out of Actions minutes holds every PR "
                          "(the gate never runs, so nothing merges): check the account's Actions minutes before blaming the guard"
                          % (len(found.repos), "y" if len(found.repos) == 1 else "ies", note, " | ".join(bad + good)))
    return lib.Result("PASS", "pr guard", "looked at %d repositor%s%s: %s" % (len(found.repos), "y" if len(found.repos) == 1 else "ies", note, ", ".join(good)))


def _guard_pr_problems(guard, r, ask, eng):
    """What the default branch lacks of the guard PR's files: the caller (one pin twice) and the catalogue's implied entries."""
    base, problems = "repos/" + r.slug, []
    caller = guard._text(ask, base, guard.CALLER, r.default)
    if caller is None:
        problems.append("no %s on %s" % (guard.CALLER, r.default))
    else:
        workflow = re.escape(eng.provider().gate["workflow"])
        uses, sha = re.search(r"uses: (\S+?)/%s@(\S+)" % workflow, caller[0]), re.search(r"engine_sha: (\S+)", caller[0])
        repo_in = re.search(r"engine_repo: (\S+)", caller[0])
        if not (uses and sha and uses.group(2) == sha.group(1)):
            problems.append("the caller's pins differ (uses: %s, engine_sha: %s)" % (uses and uses.group(2), sha and sha.group(1)))
        # the gate runs from the provider's repository: a caller of another (forge's own, before fwx left it) is the old design
        want = eng.provider().slug or (uses and uses.group(1))
        if not (uses and repo_in and uses.group(1) == repo_in.group(1) == want):
            problems.append("the caller names another repository than the gate provider's %s (uses: %s, engine_repo: %s)"
                            % (eng.provider().slug or "(none known)", uses and uses.group(1), repo_in and repo_in.group(1)))
    have = guard._text(ask, base, guard.CATALOGUE, r.default)
    if have is None:
        return problems + ["no %s on %s" % (guard.CATALOGUE, r.default)]
    have, want = json.loads(have[0]), guard._catalogue(r, ask, base, r.default, eng)
    if want.get("owner_merges") and have.get("owner_merges") != want["owner_merges"]:
        problems.append("the catalogue lacks owner_merges: %s" % want["owner_merges"])
    paths = lambda cat: set(((cat.get("tags") or {}).get(guard.PROTECTED_TAG) or {}).get("paths", []))  # noqa: E731
    if paths(want) - paths(have):
        problems.append("the catalogue lacks the protected paths %s" % ", ".join(sorted(paths(want) - paths(have))))
    return problems


def local_plugins_row():
    """The `local plugins` row: every folder of config/forge.json `local_plugins` is registered in the machine's marketplace
    registry at its path (forge/marketplace.py); a SKIP, NOT RUN, NOT ARMED, with the key empty or missing."""
    from forge import plugins
    if not plugins.local_refusal():
        return lib.Result("SKIP", "local plugins", NOT_ARMED + "local_plugins in config/forge.json is empty or missing, so no local plugin was looked at")
    return lib.Result("FAIL", "local plugins", "local_plugins in config/forge.json is not read any more -- `forge plugin add NAME --edit PATH` links a "
                      "plugin folder of your own; then empty local_plugins")


# (name, command, fix). A command exits 0 when healthy. A callable returns a lib.Result instead,
# which is how a check can be a WARN: a command's exit code is only ever PASS or FAIL
# (argparse exits with 2). The fix is appended to the
# detail of any result that is not a PASS.
def devmode_row():
    """The `developer mode` row: on Windows, FAIL when this process may not make a symbolic link (Developer Mode off and not an
    administrator), naming how to turn it on: forge links each skill and the projects' AGENTS.md, and nothing stands in for a link.
    PASS when it may, and on Linux and macOS, which always may."""
    if not sysutil.WINDOWS:
        return lib.Result("PASS", "developer mode", "%s makes symbolic links without it" % sys.platform)
    if sysutil.can_symlink():
        return lib.Result("PASS", "developer mode", "this process may make symbolic links")
    return lib.Result("FAIL", "developer mode", sysutil.DEV_MODE)


# Windows' path limit, and how much deeper than a repository a worktree of it sits (`<repo>/.claude/worktrees/<name>/`, a name of
# up to 40 characters). Measured on Windows 11 with core.longpaths off: `git add -A` of a file past it exits 0 with "warning:
# unable to access" and stages nothing, so the file is silently left out of the commit.
MAX_PATH = 260
WORKTREE_DEPTH = len("/.claude/worktrees/") + 40


def long_path_roots():
    """The repositories the `long paths` row looks at: this checkout and every project folder there is."""
    return [lib.ROOT] + [p["project_path"] for p in lib.projects().values()
                         if isinstance(p.get("project_path"), str) and os.path.isdir(p["project_path"])]


def long_paths_row():
    """The `long paths` row: on Windows, WARN naming each repository where a worktree would put a tracked file at MAX_PATH characters
    or more while its core.longpaths is not true. Elsewhere a PASS: there is no such limit. A SKIP when no repository could be read."""
    if not sysutil.WINDOWS:
        return lib.Result("PASS", "long paths", "%s has no %d-character path limit" % (sys.platform, MAX_PATH))
    looked, near = 0, []
    for root in long_path_roots():
        r = subprocess.run(["git", "-C", root, "ls-files", "-z"], capture_output=True, text=True)
        files = [f for f in r.stdout.split("\0") if f] if r.returncode == 0 else []
        if not files:
            continue
        looked += 1
        longest = len(os.path.abspath(root)) + WORKTREE_DEPTH + 1 + max(len(f) for f in files)
        if longest < MAX_PATH:
            continue
        on = subprocess.run(["git", "-C", root, "config", "--bool", "--get", "core.longpaths"], capture_output=True, text=True)
        if on.stdout.strip() != "true":
            near.append("%s (%d characters in a worktree)" % (root, longest))
    if not looked:
        return lib.Result("SKIP", "long paths", NOT_ARMED + "no repository with tracked files could be listed")
    if near:
        return lib.Result("WARN", "long paths", "past Windows' %d-character limit with core.longpaths off, git leaves the file out of a "
                          "commit with only a warning: %s -- git -C <repository> config core.longpaths true"
                          % (MAX_PATH, "; ".join(near)))
    return lib.Result("PASS", "long paths", "%d repositories stay under %d characters or have core.longpaths on" % (looked, MAX_PATH))


# a command that starts with one of these is a shell script (an `if [ -z "${HOME-}" ]; then ...` line), not a program to start
SHELL_WORDS = frozenset(("if", "case", "for", "while", "until", "[", "[[", "{", "(", "!", "exec", ".", "source", "eval", "set", "test",
                         "export", "cd", ":", "trap", "command"))


def hook_programs_row():
    """The `hook programs` row: every hook of ~/.claude/settings.json must start. FAIL naming each hook whose program is not an
    existing file (an exec form's absolute program, such as the interpreter of a deleted virtualenv or of an older Python, or a
    shell line's first word that no absolute PATH folder holds): Claude Code lets a call through when its hook cannot start
    (docs/harness-facts.md), and SessionStart cannot repair itself. A PASS says how many hooks it looked at; SKIP when the file
    holds no hook."""
    from forge import hooks  # not at import: it reads config/forge.json
    try:
        doc = lib.read_owned(hooks.USER_SETTINGS, None)
    except lib.Unreadable as e:
        return lib.Result("FAIL", "hook programs", "%s is unreadable, so no hook was looked at: %s" % (lib.short(hooks.USER_SETTINGS), e))
    found = lib.hook_entries(doc)[0] if doc is not None else []
    if not found:
        return lib.Result("SKIP", "hook programs", NOT_ARMED + "%s holds no hook, so no program was looked at" % lib.short(hooks.USER_SETTINGS))
    missing, snippets = [], 0
    for event, _, _, hook in found:
        parts = lib.hook_parts(lib.hook_line(hook))
        if parts is None:
            try:
                parts = shlex.split(hook.get("command") or "")
            except ValueError:
                parts = []
            if parts and parts[0] in SHELL_WORDS:
                snippets += 1  # a shell script of another tool's (Orca's rows): no program to look for, and forge sync does not own it
                continue
        if parts and not sysutil.find_program(parts[0]):
            missing.append("%s: %s" % (event, parts[0]))
    looked = len(found) - snippets
    note = ", %d shell snippet(s) not looked at" % snippets if snippets else ""
    if missing:
        return lib.Result("FAIL", "hook programs", "%d of %d hooks name a program that is not there, so they cannot start and every call "
                          "goes through unguarded (%s) -- if a row is forge's, run forge sync --apply --all with the Python you keep "
                          "(not a virtualenv's); a row of another tool's is repaired by that tool; or install the program"
                          % (len(missing), looked, "; ".join(missing[:5])))
    if not looked:
        return lib.Result("SKIP", "hook programs", NOT_ARMED + "all %d hooks of %s are shell snippets, so no program was looked at"
                          % (snippets, lib.short(hooks.USER_SETTINGS)))
    return lib.Result("PASS", "hook programs", "%d hooks of %s, each program is a file%s" % (looked, lib.short(hooks.USER_SETTINGS), note))


def server_programs_row():
    """The `server programs` row: _server_programs' verdict, and beside it a SKIP naming each server the generator leaves out of a
    project here because its secret is missing (mcp.armed): that is how one machine opts out of a server, so never a FAIL. Without a
    store that loads nothing is left out, and the `secret store` row FAILs."""
    unarmed = {}
    row = _server_programs(unarmed)
    if not unarmed:
        return row
    return [row, lib.Result("SKIP", "server programs", NOT_ARMED + "%d server(s) left out on this machine, a secret of theirs is missing in "
                            "credentials/secrets.json: %s" % (len(unarmed), "; ".join(
                                "%s (%s): %s" % (s, ", ".join(ps), names) for (s, names), ps in sorted(unarmed.items()))))]


def _server_programs(unarmed):
    """The `server programs` row: the registry servers that the projects on this machine list (a project whose folder is
    here and which is not frozen), and whether this machine can start each (mcp.runnable, the generator's own test: a path that
    is no file here, and on Windows a program that is no .exe, .com or npm cmd-shim; a bare name on Linux or macOS is never
    looked at, since SessionStart's PATH is Claude Code's, not this shell's). WARN
    naming each server left out because its program cannot start here, with the projects that list it: the generator
    leaves it out of them with a plain line, and the shared config keeps it for the machine that has the program. PASS
    saying how many it looked at, and how many it leaves out with their integration off here. SKIP when no project here
    lists a server. `unarmed` gets {(server, its missing secrets): [projects]} of what is left out for a missing secret."""
    from forge import mcp
    doc = lib.read_json(os.path.join(lib.STACK, "config", "mcp-registry.json"), quiet=True)
    registry = doc.get("servers") if isinstance(doc, dict) else None
    if not isinstance(registry, dict):
        return lib.Result("FAIL", "server programs", "config/mcp-registry.json has no servers object, so no server was looked at")
    here, pairs, checked, missing, off = 0, 0, 0, {}, set()
    secrets = mcp.load_secrets(quiet=True) if mcp.secrets_loaded() else None
    for name, prof in sorted(lib.projects().items()):
        path = prof.get("project_path")
        if prof.get("frozen") or not path or not os.path.isdir(path):
            continue
        here += 1
        sel = [s for s in prof.get("servers") or [] if s in registry]
        pairs += len(sel)
        checked += sum(1 for s in sel if not mcp.off_integration(s) and mcp.program_checked(registry.get(s)))
        kept, left = mcp.runnable(sel, registry)
        for s, names in mcp.armed(kept, registry, secrets)[1] if secrets is not None else ():
            unarmed.setdefault((s, ", ".join(names)), []).append(name)
        for s, why in left:
            if mcp.off_integration(s):
                off.add(s)
            else:
                missing.setdefault((s, why), []).append(name)
    if not pairs:
        return lib.Result("SKIP", "server programs", NOT_ARMED + "no project on this machine (%d of them) lists a registry server, "
                          "so no program was looked at" % here)
    if not checked and not missing:  # rule 4: what it did not look at is not counted, and looking at nothing is no PASS
        return lib.Result("SKIP", "server programs", NOT_ARMED + "the %d server(s) the projects here list have no program forge looks "
                          "at on %s (a bare name, which starts or not where it runs, or a remote server)%s"
                          % (pairs, sys.platform, "; %d left out with their integration off here: %s" % (len(off), ", ".join(sorted(off)))
                             if off else ""))
    if missing:
        return lib.Result("WARN", "server programs", "%d server(s) left out on this machine, their program cannot start here: %s; "
                          "looked at %d server(s) of %d project(s) -- install the program, or leave the server to the machine that has it"
                          % (len(missing), "; ".join("%s (%s): %s" % (s, ", ".join(ps), why) for (s, why), ps in sorted(missing.items())),
                             checked, here))
    return lib.Result("PASS", "server programs", "looked at %d server(s) of %d project(s) on this machine, each program is here%s"
                      % (checked, here, "; %d left out with their integration off here: %s" % (len(off), ", ".join(sorted(off)))
                         if off else ""))


def absent_projects_row():
    """The `projects here` row: the registered projects whose folder (project_path, lib.expand) is not on this machine, named on
    one SKIP line: the generator writes nothing for them, and a project_path with a typo looks the same, so it stays visible.
    PASS when every project's folder is here, saying how many; SKIP (NOT RUN, NOT ARMED) when there is no project."""
    profs = lib.projects()
    absent = sorted(n for n, p in profs.items() if p.get("project_path") and not os.path.isdir(p["project_path"]))
    if not profs:
        return lib.Result("SKIP", "projects here", NOT_ARMED + "no project is registered, so no folder was looked at")
    if absent:
        return lib.Result("SKIP", "projects here", "%d of %d project(s) have no folder on this machine, so nothing is written for them: "
                          "%s (a typo in project_path looks the same) -- a folder that is elsewhere on this machine needs a link at its "
                          "project_path: %s, then forge sync --apply NAME" % (
                              len(absent), len(profs), ", ".join(absent),
                              'cmd /c mklink /J "PROJECT_PATH" "FOLDER"' if sysutil.WINDOWS else "ln -s FOLDER PROJECT_PATH"))
    return lib.Result("PASS", "projects here", "the folder of each of %d project(s) is on this machine" % len(profs))


def plugin_cli_row():
    """The `plugin cli` row: each entry of an installed plugin's `bin/` (forge/plugins.py bin_plan) resolves, from a plain process's PATH, to the
    link or shim `forge skills` made in ~/.local/bin (on Windows the .cmd one as PATHEXT finds it, and the sh one as Git Bash finds a bare name,
    which is never a .cmd), which is how Antigravity and Codex reach a bare `fwx` (Claude Code adds the plugin's bin/
    to its own PATH, so with neither agy nor codex on the row is a SKIP). The plugin's own bin/ is left out of the PATH searched, since only
    Claude Code carries it. PASS says how many entries of how many plugins it looked at; FAIL names each entry with the fix (an entry refused
    because its name already resolves elsewhere, or because its .cmd cannot be a shim, with it); SKIP (NOT RUN, NOT ARMED) when no installed
    plugin has a bin/ entry."""
    from forge import plugins
    if not plugins.bin_wanted():
        return lib.Result("SKIP", "plugin cli", NOT_ARMED + "neither agy nor codex is on, so no plugin command was looked at (Claude Code carries a plugin's bin/ itself)")
    plan = plugins.bin_plan()
    if not plan["rows"] and not plan["refused"]:
        return lib.Result("SKIP", "plugin cli", NOT_ARMED + "no installed plugin has a bin/ entry that can be made reachable, so no command was looked at" +
                          (": " + "; ".join(plan["notes"]) if plan["notes"] else ""))
    path = plugins.search_path(True)
    home = plugins.bin_home()
    on_path = any(sysutil.same(d, home) for d in path.split(os.pathsep) if os.path.isdir(d))
    bad = list(plan["refused"])
    for r in plan["rows"]:
        want = r["link"]
        if r["state"] == "refused":
            bad.append("%s: %s" % (r["name"], r["why"]))
            continue
        if r["state"] == "foreign":
            bad.append("%s: %s is not forge's (move it away, then `forge skills --apply`)" % (r["name"], lib.short(want)))
            continue
        if r["state"] != "ok":
            bad.append("%s: %s is missing or out of date: run `forge skills --apply`" % (r["name"], lib.short(want)))
            continue
        found = plugins.which(r["name"], path, r["sh"])
        if found and sysutil.same(os.path.dirname(found), home) and os.path.basename(found).lower() == os.path.basename(want).lower():
            continue
        if found:
            bad.append("%s%s: %s comes first on PATH, ahead of forge's %s (remove it, or put %s first)" % (
                r["name"], " (Git Bash)" if r["sh"] else "", lib.short(found), lib.short(want), lib.short(home)))
        elif not on_path:
            bad.append("%s: %s is not on PATH: add it" % (r["name"], lib.short(home)))
        else:
            bad.append("%s: not found on PATH although %s is: run `forge skills --apply`" % (r["name"], lib.short(want)))
    if bad:
        return lib.Result("FAIL", "plugin cli", "; ".join(bad))
    shells = sum(r["sh"] for r in plan["rows"])
    return lib.Result("PASS", "plugin cli", "looked at %d entr%s of %d plugin(s)%s, each resolves from PATH to %s" % (
        len(plan["rows"]), "y" if len(plan["rows"]) == 1 else "ies", len(plan["plugins"]),
        " (%d as Git Bash finds a bare name, never a .cmd)" % shells if shells else "", lib.short(home)))


def plugins_row():
    """The `plugins` row: each forge plugin a project lists (`plugins` in its own file, forge/plugins.py) is a folder of `<root>/plugins/`
    whose forge-plugin.json the reader takes. PASS names each with how many projects list it; FAIL names a missing one with where to
    clone it, or the reason a file is refused; SKIP (NOT RUN, NOT ARMED) when no project lists a plugin."""
    from forge import plugins
    listed, overlaps = {}, []
    for pname, prof in lib.projects().items():  # not raw: a plugin a shared file lists counts
        for n in prof.get("plugins") or []:
            listed[n] = listed.get(n, 0) + 1
            why = plugins.production_error(n, prof)
            if why:
                overlaps.append("%s for project %s: %s -- the project syncs without the plugin" % (n, pname, why))
    if not listed:
        return lib.Result("SKIP", "plugins", NOT_ARMED + "no project lists a plugin, so no plugin was looked at")
    bad = []
    for n in sorted(listed):
        spec, why = plugins.load(n)
        if spec is None:
            pin = plugins.pins().get(n)
            fix = (plugins.pin_problem(n, pin) if pin else "no plugin of that name here. If it exists only as a local folder on the machine it was made on, forge cannot fetch it "
                   "by itself: push it to a GitHub repo, then run `forge plugin add OWNER/REPO` here; or copy the folder over and run "
                   "`forge plugin add %s --edit PATH`" % n)
            bad.append("%s: %s" % (n, fix if why.startswith("no folder") else why))
    bad += overlaps
    if bad:
        return lib.Result("FAIL", "plugins", "; ".join(bad))
    return lib.Result("PASS", "plugins", "; ".join("%s listed by %d project(s)" % (n, listed[n]) for n in sorted(listed)))


# The config files the `portable config` row reads, relative to ROOT (a glob for the project files); an optional one absent is
# not read, and the skills' `allowed-tools` frontmatter is read beside them.
PORTABLE_FILES = ("config/forge.json", "config/mcp-registry.json", "config/projects/*.json", "config/fixture-world.json")


def _portable_form(value):
    """The hint for `value`: each path inside this checkout written `<ROOT>`, wherever the checkout sits and wherever the path
    stands in the value (a Bash rule, a hook command); then a value that starts with a home path, this HOME or another machine's
    (publish.HOME_RE, publish.WIN_HOME_RE), written `~/...`. A home path further in is left as it is: `~` there is no path to
    Claude Code (a rule) or to a hook run without a shell, so it has no portable form but `<ROOT>`."""
    from forge import publish
    out = value
    for root in sorted({lib.ROOT, os.path.realpath(lib.ROOT)}, key=len, reverse=True):
        for form in sorted({root, root.replace("\\", "/"), root.replace("\\", "\\\\")}, key=len, reverse=True):
            out = re.sub(re.escape(form) + r"(?![^/\\\s)'\":*])", "<ROOT>", out, flags=re.IGNORECASE if sysutil.WINDOWS else 0)
    # The checkout as another machine with the same layout names it: its home path, then the checkout's place under HOME.
    home_fs, root_fs = (os.path.normpath(p).replace("\\", "/") for p in (lib.HOME, lib.ROOT))
    if root_fs.lower().startswith(home_fs.lower() + "/"):
        tail = re.escape(root_fs[len(home_fs):]).replace("/", r"[\\/]{1,2}")
        for pattern in (publish.HOME_RE, publish.WIN_HOME_RE):
            out = re.sub(r"(?:%s)%s(?![^/\\\s)'\":*])" % (pattern.pattern, tail), "<ROOT>", out,
                         flags=re.IGNORECASE if pattern is publish.WIN_HOME_RE else 0)
    for home in sorted({lib.HOME, os.path.realpath(lib.HOME)}, key=len, reverse=True):
        for form in {home, home.replace("\\", "/")}:
            if out == form or out.startswith((form + "/", form + "\\")):
                return ("~" + out[len(form):]).replace("\\", "/")
    for pattern in (publish.HOME_RE, publish.WIN_HOME_RE):
        m = pattern.match(out)
        if m:
            return ("~" + out[m.end():]).replace("\\", "/")
    return out


def _temp_prefixes():
    """The scratch folders whose paths are no config's, in each spelling a value may hold them: this machine's temp folder
    (tempfile.gettempdir(), real path), and, under a toy HOME (not the account's own, sysutil.real_home), that world: the folder of
    this checkout, which lib.may_write lets a toy HOME write (a test's world sits in the account's temp folder, which the child's
    own TEMP, the world's tmp, does not name), and only when that HOME lies inside it (HOME beside the checkout): a HOME overridden
    elsewhere (`HOME=/x forge doctor`) does not exempt the checkout's parent, nor does a world forge would not write
    (lib.may_write refuses one holding the account's home or the checkout it runs). Another user's Temp, or a Temp at another depth, is not one."""
    dirs = {os.path.realpath(tempfile.gettempdir())}
    real_home = sysutil.real_home()
    world = lib.world_dir()
    if (real_home and sysutil.canonical(os.path.realpath(lib.HOME)) != sysutil.canonical(os.path.realpath(real_home))
            and sysutil.is_inside(os.path.realpath(lib.HOME), world) and lib.may_write()[0]):
        dirs.add(world)
    return sorted({f for t in dirs for f in (t, t.replace("\\", "/"), t.replace("\\", "\\\\"))}, key=len, reverse=True)


def _absolute_homes(where, value, out):
    """Each string of the JSON `value` (keys starting with `_` are notes, never read) holding an absolute home path, appended to
    `out` as (where, the string, its portable form). `where` is the `file:key` path so far."""
    from forge import publish
    if isinstance(value, dict):
        for k, v in value.items():
            if not str(k).startswith("_"):
                _absolute_homes("%s%s%s" % (where, "" if where.endswith(":") else ".", k), v, out)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            _absolute_homes("%s[%d]" % (where, i), v, out)
    elif isinstance(value, str):
        bare = value
        for t in _temp_prefixes():  # this machine's temp folder only (a toy world's path), never another user's Temp
            bare = re.sub(re.escape(t) + r"(?![^/\\\s)'\":*])", "<temp>", bare, flags=re.IGNORECASE if sysutil.WINDOWS else 0)
        if publish.WIN_HOME_RE.search(bare) or publish.HOME_RE.search(bare):
            out.append((where, value, _portable_form(value)))


def _allowed_tools(path):
    """The `allowed-tools` value of a SKILL.md's frontmatter, its lines joined, or None."""
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        return None
    if not text.startswith("---"):
        return None
    front = text.split("\n---", 1)[0].splitlines()[1:]
    for i, line in enumerate(front):
        if line.startswith("allowed-tools:"):
            more = [l.strip() for l in itertools.takewhile(lambda l: l[:1] in (" ", "\t", "-") or not l.strip(), front[i + 1:])]
            return " ".join([line[len("allowed-tools:"):].strip()] + [l for l in more if l])
    return None


def portable_config_row():
    """The `portable config` row: one config folder serves every machine, so the data holds no absolute home path, only `~/...`
    and `<ROOT>/...`. It reads the non-`_` values of PORTABLE_FILES and the `allowed-tools` frontmatter of skills/*/SKILL.md,
    and FAILs on each value with an absolute home path (publish.HOME_RE, publish.WIN_HOME_RE, the patterns forge lint uses),
    naming `file:key`, the value and its portable form. The detail says how many files it read; zero is a FAIL."""
    hits, read, bad = [], 0, []
    for pattern in PORTABLE_FILES:
        for path in sorted(glob.glob(os.path.join(lib.STACK, *pattern.split("/")))):
            rel = os.path.relpath(path, lib.STACK).replace("\\", "/")
            try:
                with open(path, encoding="utf-8") as fh:
                    doc = json.load(fh)
            except (OSError, ValueError) as e:
                bad.append("%s (%s)" % (rel, type(e).__name__))
                continue
            read += 1
            _absolute_homes(rel + ":", doc, hits)
    leaves = skills.leaves(os.path.join(lib.STACK, "skills"))[0]
    for path in sorted(os.path.join(p, "SKILL.md") for p in leaves.values()):
        read += 1
        tools = _allowed_tools(path)
        if tools is not None:
            _absolute_homes(os.path.relpath(path, lib.STACK).replace("\\", "/") + ":allowed-tools", tools, hits)
    if bad:
        return lib.Result("FAIL", "portable config", "could not read %s, so it was not looked at; read %d file(s) -- fix the file"
                          % (", ".join(bad), read))
    if not read:
        return lib.Result("FAIL", "portable config", "read 0 files (no config/forge.json, project file or skill), so this row proved nothing")
    if hits:
        shown = "; ".join("%s %s -> %s" % (w, json.dumps(v, ensure_ascii=False), json.dumps(p, ensure_ascii=False)) for w, v, p in hits[:10])
        return lib.Result("FAIL", "portable config", "%d value(s) with an absolute home path in %d file(s) read (%d of them skills, groups included), which one config for every "
                          "machine cannot hold: %s%s -- write each in its portable form (~/... or <ROOT>/...)"
                          % (len(hits), read, len(leaves), shown, "; +%d more" % (len(hits) - 10) if len(hits) > 10 else ""))
    return lib.Result("PASS", "portable config", "read %d file(s) (%d of them skills, groups included), no absolute home path in a value" % (read, len(leaves)))


STALE_ROOT = re.compile(r"<ROOT>/(?:config|skills)/[^\s\"')]*")


def stale_root_row():
    """The `stale engine path` row: config/ and skills/ are the person's own stack (`<STACK>`, ~/stack), no longer folders of the
    checkout (`<ROOT>`), so a `<ROOT>/config/...` or `<ROOT>/skills/...` in forge.json or a project file points at a folder that
    is gone. FAILs naming each reference and its `<STACK>` form; the detail says how many files it read."""
    docs = [("config/forge.json", lib.settings())] + [("config/projects/%s.claude.json" % n, d) for n, d in sorted(lib.projects(raw=True).items())]
    hits = []
    for rel, doc in docs:
        for ref in sorted(set(STALE_ROOT.findall(json.dumps(doc, ensure_ascii=False).replace("\\\\", "/")))):
            hits.append("%s: %s -> %s" % (rel, ref, ref.replace("<ROOT>", "<STACK>", 1)))
    if hits:
        return lib.Result("FAIL", "stale engine path", "%d reference(s) to a folder that moved to the stack in %d file(s) read: %s -- write <STACK> there"
                          % (len(hits), len(docs), "; ".join(hits[:10])))
    return lib.Result("PASS", "stale engine path", "read %d file(s), no <ROOT>/config/ or <ROOT>/skills/ reference" % len(docs))


def prune_module():
    """scripts/maintenance/prune_worktrees.py loaded fresh (its caches are module globals), for the `orca leftovers` row."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("prune_worktrees", os.path.join(lib.ROOT, "scripts", "maintenance", "prune_worktrees.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def offline_merge(mod):
    """mod.pr_list and mod.default_branch answering from local git alone, so the dry-run's own rules run with no `gh` call: a branch is
    merged when its HEAD is an ancestor of origin/<default> and the branch has a commit of its own (a fresh branch is not)."""
    def base_of(path):
        rc, out, _ = mod.run(["git", "-C", path, "symbolic-ref", "--short", "refs/remotes/origin/HEAD"])
        return out.strip()[len("origin/"):] if rc == 0 and out.strip().startswith("origin/") else None

    def default_branch(path, repo):
        return base_of(path) or "?no origin/HEAD, so no local default branch"

    def pr_list(path, branch, state):
        base = base_of(path)
        if state != "merged" or not base or branch == base:  # the default branch itself is merged into itself: nothing to remove
            return []
        rc, head, _ = mod.run(["git", "-C", path, "rev-parse", "HEAD"])
        if rc or mod.run(["git", "-C", path, "merge-base", "--is-ancestor", "HEAD", "origin/" + base])[0]:
            return []
        rc, log, _ = mod.run(["git", "-C", path, "reflog", "show", "--format=%gs", "refs/heads/" + branch])
        if rc == 0 and len(log.splitlines()) == 1 and log.startswith("branch: Created from"):
            return []
        return [{"number": 0, "headRefName": branch, "headRefOid": head.strip(), "baseRefName": base, "isCrossRepository": False}]
    mod.default_branch, mod.pr_list = default_branch, pr_list


def orca_leftovers_row():
    """The `orca leftovers` row: how many worktrees and hidden throwaway rows `forge prune` would remove, counted with its own rules but
    offline (a merge is judged by local origin/<default>, not by GitHub). WARN with the count; a SKIP when orca is missing or will not
    answer, lists no worktree that is a mapping or cannot say what is in use (Windows, macOS); a FAIL when orca lists no worktree at all (it always
    lists the main one of each repository)."""
    name = "orca leftovers"
    if not shutil.which("orca"):
        return lib.Result("SKIP", name, NOT_ARMED + "orca is not on PATH")
    mod = prune_module()
    offline_merge(mod)
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            orca_rows = mod.list_worktrees()
            if not orca_rows:
                return lib.Result("FAIL", name, "orca listed 0 worktrees, and a check that saw nothing is not a pass")
            if not any(isinstance(r, dict) for r in orca_rows):
                return lib.Result("SKIP", name, NOT_ARMED + "orca's worktree list holds no entry that is a mapping")
            if mod.use_mode() == "orca":  # where Orca says what is in use, a question it cannot answer keeps every worktree: that is not "none to remove"
                try:
                    mod.orca_users()
                except LookupError as e:
                    return lib.Result("SKIP", name, NOT_ARMED + "orca cannot say who is using the worktrees: %s" % e)
            rows = orca_rows + mod.git_only_rows(orca_rows)
    except SystemExit:  # not_run: it printed why
        return lib.Result("SKIP", name, out.getvalue().strip() or NOT_ARMED + "orca did not answer")
    rows = [r for r in rows if isinstance(r, dict)]
    leftovers = sum(mod.decide(r)[0] == "remove" for r in rows)
    setups = []
    try:
        setups, hidden, projects = mod.row_world()
    except LookupError as e:
        return lib.Result("SKIP", name, NOT_ARMED + "hidden rows: %s" % e)
    leftovers += sum(mod.decide_row(s, setups, hidden, projects, orca_rows)[0] == "remove" for s in setups)
    if leftovers:
        return lib.Result("WARN", name, "%d leftover(s) forge prune would remove: run forge prune (counted offline from local git; "
                          "forge prune asks GitHub)" % leftovers)
    return lib.Result("PASS", name, "looked at %d worktree(s) and %d hidden row(s), none to remove" % (len(rows), len(setups)))


CHECKS = [
    ("skill refs", skill_refs_row, "fix the project's skills_keep, or install the skill on this machine if it is meant to be here"),
    ("skills", skills_row, "rename or delete one of the two folders: a skill's name is its folder's, wherever the group puts it"),
    ("skill keep", ["scripts/sync/sync_skill_keep.py", "--check"], "python3 scripts/sync/sync_skill_keep.py --apply"),
    ("skill names", skill_name_clashes, "rename the project skill, or delete it if it was meant to be the global one"),
    ("project roots", nested_project_roots, "git init in the nested project's directory and ignore it from the outer repository: an outer project's skill overrides switch the inner project's skills off, and an inner 'on' does not win (skills/new-project makes every project its own repository)"),
    ("frozen drift", frozen_drift, "forge writes nothing there, and Claude Code rewrites the file itself (approvals, permissions); lift `frozen` in the project file to bring it back to the generator's output"),
    ("instruction files", instruction_file_blocks, "forge never writes in a project: the change is in that project's repo"),
    ("agents md", agents_md_row, ""),
    ("command guard", command_guard_smoke, "forge sync --apply NAME; if the entry is there, hooks/guard_tool_use.py itself does not refuse"),
    ("worktree guard", worktree_guard_smoke, "forge sync --apply NAME; if the entry is there, hooks/worktree_guard.py itself does not refuse"),
    ("ponytail", ponytail_row, "the project's hooks run hooks/ponytail_subagent.py once under SubagentStart and once under UserPromptSubmit (and once under SessionStart for the reviewer workers of `fwx wave run`); a probe that fails names Ponytail's install (claude plugin marketplace add DietrichGebert/ponytail, then claude plugin install ponytail@ponytail)"),
    ("memory", ["scripts/sync/memory_doctor.py"], "python3 scripts/sync/memory_doctor.py --verbose"),
    ("toolchain", toolchain.row, "forge toolchain --fix (writes mise's forge.toml, installs what is missing; a pip version that differs is only reported)"),
    ("owned", owned_row, "forge sync --apply --all rewrites the record from what forge writes (an entry changed by hand is left alone, or repaired when its row still exists)"),
    # Its failures carry their own fix, so the row's is empty.
    ("integrations", integrations_row, ""),
    # Its failures carry their own fix, so the row's is empty.
    ("consent", consent_row, ""),
    # Each harness's own rows (forge/adapters/), in registry order.
    *adapters.doctor_rows(),
    # Its failures carry their own fix (forge sync --apply --all), so the row's is empty.
    ("secret deny", secret_deny_row, ""),
    # Its failures and its warning carry their own fix, so the row's is empty.
    ("secret store", secret_store_row, ""),
    # Its failures carry their own fix, so the row's is empty.
    ("framework ignore", framework_ignore_row, ""),
    # Its detail names the unset fields, so the row's fix is empty.
    ("framework fields", framework_fields_row, ""),
    # Its failures name the file to edit, so the row's fix is empty.
    ("framework tags", framework_tags_row, ""),
    # Its failures name `forge guard NAME --apply`, so the row's fix is empty.
    ("pr guard", pr_guard_row, ""),
    # Its failures carry their own cause (project/profile: why), so the row's fix is empty.
    ("profiles", profiles.doctor_row, ""),
    # config/forge.json's `doctor_extra` rows, each with the fix it names; the row's own fix is empty.
    ("doctor_extra", doctor_extra_row, ""),
    # Its failures carry their own fix (python3 bin/forge sync --apply), so the row's is empty.
    ("local plugins", local_plugins_row, ""),
    ("developer mode", devmode_row, ""),
    # Its failures name each file:key and the portable form, so the row's fix is empty.
    ("portable config", portable_config_row, ""),
    # Its failure names each file, reference and its <STACK> form, so the row's fix is empty.
    ("stale engine path", stale_root_row, ""),
    # Its warning names each server, its projects and the fix, so the row's fix is empty.
    ("server programs", server_programs_row, ""),
    # A SKIP naming the projects whose folder is not on this machine; nothing to fix when that is meant.
    ("projects here", absent_projects_row, ""),
    # Its failures name the plugin and the fix, so the row's is empty.
    ("plugins", plugins_row, ""),
    # Its failures name the entry and the fix (`forge skills --apply`, or the folder to add to PATH), so the row's is empty.
    ("plugin cli", plugin_cli_row, ""),
    ("long paths", long_paths_row, ""),
    # Its failure names the hooks and the fix, so the row's is empty.
    ("hook programs", hook_programs_row, ""),
    # Its failure names `forge init`, so the row's fix is empty.
    ("git hooks", lambda: _publish().git_hooks_row(), ""),
    # Its warning names the fix and its skip says why it did not run, so the row's fix is empty.
    ("orca leftovers", orca_leftovers_row, ""),
]

# What `forge sync NAME` (a dry-run) prints for a file its --apply would change: one
# alternative per line, beside where it is printed and a sample of the text (grep the text: line
# numbers move). The generators' wording is an API, as for CHANGED below.
WOULD = re.compile(r"""
      \bwould\ (write|create|update|chmod|add|remove|run|be\ removed)\b  # forge/skills.py "   would write overrides -> <slp> (...)";
                                  # forge/mcp.py "codex mcp -> <p> (0 servers) (would create)", "(would
                                  # update)", "(would chmod 600 config.toml)", "~/.claude.json -> would
                                  # write", "would chmod 600 ~/.claude.json (it carries ...)", ".bak would be
                                  # removed"; forge/lib.py ensure_ignored "+gitignore(would add .codex/)";
                                  # forge/plugins.py _drop_stale and forge/ignoreblock.py drop "(would remove)";
                                  # forge/marketplace.py register "plugin <name> -> would run `claude plugin ...`"
    | \[dry-run\]$                # forge/skills.py mirror_for_codex "codex sees project skills -> <dst>
                                  #                (2 skill(s), +2)  [dry-run]"
""", re.X)
# sync_system_doc.py "  ~ <project>  copy:AGENT-SYSTEM.md, create:CLAUDE.md": its items, of which a
# SKIP-<why> one is a file it leaves alone, which no --apply changes.
DOC_CHANGES = re.compile(r"^\s*~ \S+\s+(.*)$")


def pending_writes(lines):
    """How many lines of a sync dry-run's output name a file its --apply would change."""
    n = 0
    for l in lines:
        m = DOC_CHANGES.match(l)
        n += bool(WOULD.search(l) or (m and any(not item.startswith("SKIP-") for item in m.group(1).split(", "))))
    return n


def generated_current(name, prof):
    """PASS when the dry-run of `forge sync NAME` exits 0 and would write nothing; WARN when it exits 0
    and would write files, since a session start in the project writes them (the settings file of a
    project nobody opened since the last change); FAIL when it exits non-zero, naming the pending
    writes too when there are any. Only counts are shown, never the generator's lines:
    `forge sync NAME` prints them."""
    if prof.get("frozen"):
        return lib.Result("PASS", "generated", "frozen: forge writes nothing")
    r = lib.run(["bin/forge", "sync", name], capture=True)
    lines = (r.stdout + r.stderr).splitlines()
    writes, bangs = pending_writes(lines), sum(1 for l in lines if lib.BANG.match(l))
    if not writes and not r.returncode:
        return lib.Result("PASS", "generated", "the dry-run of forge sync %s would write nothing" % name)
    if not r.returncode:
        return lib.Result("WARN", "generated", "%d pending write(s): a session start in the project writes them" % writes)
    problems = (["%d pending write(s)" % writes] if writes else []) + [
        "the dry-run exits %d with %d '!' line(s), which forge sync %s shows" % (r.returncode, bangs, name)]
    return lib.Result("FAIL", "generated", "; ".join(problems))


def project_checks(name, prof, why):
    """forge doctor NAME's rows, in CHECKS' shape, each scoped to project `name`. `prof` is its
    file's contents, or None when lib.projects left it out for `why`: the project row is then the only one,
    since every other row reads the file."""
    where = "config/projects/%s.claude.json" % name
    if prof is None:
        return [("project", lambda: lib.Result("FAIL", "project", "%s: %s" % (where, why)),
                 "fix the file by hand; until then every sync leaves the project out")]
    fix = {row: f for row, _, f in CHECKS}
    frozen = "; frozen: forge writes nothing for it" if prof.get("frozen") else ""
    rows = [
        ("project", lambda: lib.Result("PASS", "project", "%s reads, every field well-typed%s" % (where, frozen)), ""),
        ("generated", lambda: generated_current(name, prof), "forge sync --apply " + name),
        ("skill names", lambda: skill_name_clashes(name), fix["skill names"]),
        ("project roots", lambda: nested_project_roots(name), fix["project roots"]),
        ("instruction files", lambda: instruction_file_blocks(name), fix["instruction files"]),
        ("agents md", lambda: agents_md_row(name), ""),
        ("command guard", lambda: command_guard_smoke(name), fix["command guard"]),
        ("worktree guard", lambda: worktree_guard_smoke(name), fix["worktree guard"]),
        ("ponytail", lambda: ponytail_row(name), fix["ponytail"]),
        ("profiles", lambda: profiles.doctor_row(name), fix["profiles"]),
        ("framework ignore", lambda: framework_ignore_row(name), fix["framework ignore"]),
        ("framework fields", lambda: framework_fields_row(name), fix["framework fields"]),
        ("framework tags", lambda: framework_tags_row(name), fix["framework tags"]),
        ("pr guard", lambda: pr_guard_row(name), fix["pr guard"]),
        ("powershell deny", lambda: adapters.get("claude").deny_row(name), ""),
        ("memory", ["scripts/sync/memory_doctor.py", "--project", name],
         "python3 scripts/sync/memory_doctor.py --project %s --verbose" % name),
    ]
    if prof.get("frozen"):  # only a frozen project has a drift to report; the row follows skill names
        rows.insert(3, ("frozen drift", lambda: frozen_drift(name), fix["frozen drift"]))
    if lib.not_here(prof):  # the rows that read in the folder have nothing here to read: a SKIP saying so, never a FAIL
        rows = [(row, (lambda row=row: lib.not_here_result(row, name)) if row in FOLDER_ROWS else cmd, f) for row, cmd, f in rows]
    return rows


# The rows of forge doctor NAME that read inside the project's folder, and so give lib.not_here_result for a project whose folder
# is not on this machine. The guard and framework rows say it themselves (they also run in the full doctor).
FOLDER_ROWS = {"skill names", "project roots", "frozen drift", "instruction files", "agents md", "powershell deny", "memory"}


def note_writes(log):
    """What the step just wrote, from its write log (lib.record): handed on to the log this process
    itself was given, if any. Returns the (what, path) pairs."""
    with open(log, encoding="utf-8", errors="replace") as fh:
        lines = [l.partition(" ")[::2] for l in fh.read().splitlines()]
    for what, p in lines:
        lib.record(what, p)
    return lines


# The generators that read the configuration: run_steps loads each in this process and hands it the run's one World, where the
# others (online skills) stay their own process. Each has `main(argv, world)` returning the exit code.
IN_PROCESS = ("scripts/sync/sync_agent_config.py", "scripts/sync/sync_system_doc.py", "scripts/sync/relink_skills.py")


def run_script(script, argv, env, world):
    """The exit code of `script argv`: in this process with `world` for an IN_PROCESS one (from ROOT, with `env`'s FORGE_WRITE_LOG, as
    its own process was; its failures end it as they ended that one), else its own process."""
    if script not in IN_PROCESS:
        return lib.run([script] + argv, env=env).returncode
    log = (env or {}).get("FORGE_WRITE_LOG")
    before = os.environ.get("FORGE_WRITE_LOG")
    if log:
        os.environ["FORGE_WRITE_LOG"] = log
    try:
        with contextlib.chdir(lib.ROOT):
            mod = lib.load_module(os.path.splitext(os.path.basename(script))[0], os.path.join(lib.ROOT, script))
            code = mod.main(argv, world)
    except SystemExit as e:  # sys.exit("! ...") says its line on stderr and exits 1, as in its own process
        code = e.code
        if isinstance(code, str):
            print(code, file=sys.stderr)
            code = 1
    except Exception:
        traceback.print_exc()
        code = 1
    finally:
        sys.stdout.flush()
        if log:
            if before is None:
                os.environ.pop("FORGE_WRITE_LOG", None)
            else:
                os.environ["FORGE_WRITE_LOG"] = before
    return code or 0


def run_steps(command, steps, apply, scope):
    """`forge <command>`: each of `steps` as its script, in order, one run at a time. Returns 1 when a step failed."""
    failed = []
    log = None
    world = worlds.World()
    if apply:  # an apply notes each change it makes in a write log; a dry-run makes none
        fd, log = tempfile.mkstemp(prefix="forge-writes-")
        os.close(fd)
    try:
        with lib.lock() if apply else contextlib.nullcontext():
            for name, script, apply_flag, extra in steps:
                flag = apply_flag if apply else None
                print("== forge: %s ==" % name, flush=True)
                env = None
                if log:
                    open(log, "w").close()
                    env = dict(os.environ, FORGE_WRITE_LOG=log)
                if run_script(script, ([flag] if flag else []) + extra + scope, env, world):
                    failed.append(name)
                if log:
                    note_writes(log)
                print(flush=True)
    finally:
        if log:
            with contextlib.suppress(OSError):
                os.remove(log)
    if failed:
        print("forge %s: failed -- %s" % (command, ", ".join(failed)))
    return 1 if failed else 0


def cmd_sync(a):
    """forge sync [NAME | --all] [--apply]. A NAME no project has is refused here, before any generator runs: only some
    generators refuse a name they do not know, so without this a misspelling would run the others for nothing.
    A project that cannot be read is let through: the generators name it ('! could not read')."""
    if a.apply and not a.project and not a.all:
        # No scope would write every project and the user-scope files; agents did it by mistake. The session-start hook
        # runs the generators directly (not through here), so it is unaffected.
        print("! forge sync: --apply needs a project NAME or --all (--all writes every project and the user-scope files)")
        return 2
    if a.project:
        skipped = []
        known = lib.projects(skipped)
        if a.project not in known and a.project not in lib.unreadable_projects(skipped):
            print("! forge sync: unknown project: %s (known: %s)" % (a.project, ", ".join(sorted(known))))
            return 1
    lib.settings()  # a config/forge.json that is missing or refused stops here with its one line, not once in each generator
    steps = [("system doc migration", "scripts/sync/sync_system_doc.py", "--apply", ["--migrate"])] if getattr(a, "migrate", False) else SYNC
    return run_steps("sync", steps, a.apply, (["--project", a.project] if a.project else []) + (["--all"] if a.all else []))


def cmd_prune(a):
    """forge prune [--apply]: remove the worktrees whose pull request merged and the hidden throwaway Orca rows (a dry-run unless --apply)."""
    return lib.run(["scripts/maintenance/prune_worktrees.py"] + (["--apply"] if a.apply else [])).returncode


def cmd_skills(a):
    return run_steps("skills", SKILLS, a.apply, ["--all"])  # --all: not scoped to the session that happens to run it


# Lines a generator prints when something is wrong: a warning, a failure, or a write it refused.
# What it wrote is not guessed from its text any more: session start reads each step's write log
# (lib.record). One alternative per line, beside where it is printed and a sample of the text
# (grep the text: line numbers move). What the generators print is an API the refactor keeps byte
# for byte.
CHANGED = re.compile(r"""
      ^\s*!                       # a warning or failure: lib.read_json and forge/{sync,mcp,memory,
                                  # skills,hooks}.py; sync_system_doc.py, whose
                                  # one ERROR line is "  ! <project> ERROR: <why> -- skipped..."
    | SKIP-                       # sync_system_doc.py             "  ~ <project>  SKIP-agents-md(non-forge
                                  #                                content):AGENTS.md", a file left alone
    | relink_skills:.*(BLOCKED|SKIPPED)  # relink_skills.py "| BLOCKED(real dir in mirror): <link>" (exit 0, no
                                  #                                '!'); its FAILED summary starts with '!'
    # lib.may_write refusing (printed by lib.apply_allowed): from master that
    # means a settings.json nobody can parse, and a session start that silently writes nothing
    # would read as up to date.
    | ^forge:\ .*nothing\ written
""", re.X)

# Shown one note per step, never one line per path: the first few and a count.
SHOWN = 3
VERBS = {"wrote": "wrote %d file(s)", "link": "linked %d", "unlink": "unlinked %d", "chmod": "chmod %d",
         "mkdir": "created %d dir(s)", "rmtree": "removed %d tree(s)"}
# forge's own caches: logged, never shown.
CACHE = os.path.join(lib.HOME, ".cache", "forge") + os.sep


def written(lines):
    """The note for what one step recorded (lib.record's lines), or "" when it wrote nothing:
    per kind of change, in the order first seen, each path once."""
    kinds = {}
    for what, p in lines:
        if p and not p.startswith(CACHE):
            kinds.setdefault(what, dict())[p] = None
    return "; ".join("%s: %s%s" % (VERBS.get(what, what + " %d") % len(ps), ", ".join(lib.short(p) for p in list(ps)[:SHOWN]),
                                   " +%d more" % (len(ps) - SHOWN) if len(ps) > SHOWN else "")
                     for what, ps in kinds.items())


def check_and_tell():
    """What a session start says about the machine, and fixes nothing (.fwx/durable/toolchain-design.md section 5): one
    note for a failing `toolchain` row. Every session says it, whatever its project: a python that lost its
    libraries breaks them all."""
    notes = []
    row = toolchain.row()
    if row.level == "FAIL":
        notes.append("toolchain: %s -- run `forge toolchain --fix`" % row.detail)
    return notes


def cmd_session_start(a):
    """Bring this session's own project up to date (lib.context scopes each generator by CLAUDE_PROJECT_DIR),
    then say what is wrong with the machine without fixing it (check_and_tell). It says only what changed or
    failed, as a systemMessage the user sees and the model's context never gets, and it always
    exits 0: a broken sync must never block a session. What a step wrote comes from the write log
    it is handed (FORGE_WRITE_LOG, lib.record), and goes on into this process's own log when it
    has one, so a caller of session start sees every path too."""
    notes, seen, log = [], set(), None
    try:
        session = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
        skipped = []
        profs = lib.projects(skipped)  # a project nobody can read: this session may be its project
        notes += ["! config/projects/%s unreadable (%s) -- left out of every sync" % s for s in skipped]
        name = lib.resolve_project(session)
        if name and not profs[name].get("frozen"):
            fd, log = tempfile.mkstemp(prefix="forge-writes-")
            os.close(fd)
            # The steps scope themselves by CLAUDE_PROJECT_DIR alone (lib.context), so they get the
            # directory resolved here: from the cwd, without it, each one ran over every project.
            env = dict(os.environ, CLAUDE_PROJECT_DIR=session, FORGE_WRITE_LOG=log)
            with lib.lock(timeout=20):
                for step, script, apply_flag, extra in SYNC:
                    open(log, "w").close()
                    r = lib.run([script] + ([apply_flag] if apply_flag else []) + extra, capture=True, env=env)
                    lines = note_writes(log)
                    note = written(lines)
                    if note:
                        notes.append("%s: %s" % (step, note))
                    new = [l.strip() for l in (r.stdout + r.stderr).splitlines()
                           if CHANGED.search(l) and l.strip() not in seen]  # a refusal, once, not per step
                    seen.update(new)
                    notes += ["%s: %s" % (step, l) for l in new]
                    if r.returncode:
                        notes.append("%s: exit %d -- run `forge sync` in forge to see why" % (step, r.returncode))
        notes += check_and_tell()
    except (Exception, SystemExit) as e:  # lib.settings() exits on a missing config/forge.json
        notes.append("session-start: %s: %s" % (type(e).__name__, e))
    finally:
        if log:
            with contextlib.suppress(OSError):
                os.remove(log)
    if notes:
        print(json.dumps({"systemMessage": "forge -- " + " | ".join(notes)}))
    return 0


# Doctor rows of features that run on Linux only for now: elsewhere each is a SKIP saying so, and its check never runs.
LINUX_ONLY = {"consent": "the consent window"}


def linux_only(name):
    """The SKIP result of the doctor row `name` off Linux, or None when the row runs here."""
    if sysutil.LINUX or name not in LINUX_ONLY:
        return None
    return lib.Result("SKIP", name, NOT_ARMED + "%s is Linux-only for now, not looked at on %s" % (LINUX_ONLY[name], sys.platform))


def cmd_guard(a):
    """forge guard [NAME | --all] [--apply]. A NAME is a project or a plugin; with no scope the dry-run looks at every guarded
    repository, and --apply needs one (it writes to GitHub)."""
    if a.apply and not a.project and not a.all:
        print("! forge guard: --apply needs a NAME or --all (it writes to every guarded repository)")
        return 2
    from forge import guard
    return guard.run(lib.projects(), os.path.join(lib.MACHINE, "plugins"), guard.gh_api, guard.Engine(), a.project, a.apply, print)


GUIDE = "docs/agent-guide.md"


def guide_pointer(row):
    """The end of a FAIL line: the section of the agent guide that explains doctor row `row`, the GitHub anchor of its `### doctor: <row>`
    heading (tests/test_agent_guide.py computes the anchor on its own and wants the heading to be there)."""
    return " | doc: %s#%s" % (GUIDE, re.sub(r"[^a-z0-9_ -]", "", ("doctor: " + row).lower()).replace(" ", "-"))


def pointed(row, results):
    """`results` of doctor row `row`, each FAIL ending with the pointer to its section of the guide (a PASS, SKIP or WARN needs no reading)."""
    return [r._replace(detail=r.detail + guide_pointer(row)) if r.level == "FAIL" else r for r in results]


def cmd_doctor(a):
    rows, project = CHECKS, getattr(a, "project", None)
    if project is not None:
        skipped = []
        known = lib.projects(skipped)
        unreadable = lib.unreadable_projects(skipped)
        if project not in known and project not in unreadable:
            print("! forge doctor: unknown project: %s (known: %s)" % (project, ", ".join(sorted(known))))
            return 1
        rows = project_checks(project, known.get(project), unreadable.get(project))
    results = []
    for name, cmd, fix in rows:
        if linux_only(name):
            results.append(linux_only(name))
            continue
        if callable(cmd):
            try:
                res = cmd()
            except Exception as e:  # a check that cannot run is a failure, and must not hide the rest
                res = lib.Result("FAIL", name, "%s: %s" % (type(e).__name__, e))
            # A callable gives one result, or a list of them (one line per guarded project).
            results += pointed(name, [r if r.level == "PASS" or not fix or r.detail.startswith(NOT_ARMED)
                                      else r._replace(detail="%s -- %s" % (r.detail, fix))
                                      for r in (res if isinstance(res, list) else [res])])
            continue
        r = lib.run(cmd, capture=True)
        last = ((r.stdout or r.stderr).strip().splitlines() or [""])[-1].strip()
        # A script that looked at nothing ends in NOT RUN, NOT ARMED: neither a PASS nor a FAIL (a SKIP row).
        level = "SKIP" if r.returncode == 0 and last.startswith(NOT_ARMED) else "PASS"
        results += pointed(name, [lib.Result(level, name, last) if r.returncode == 0
                                  else lib.Result("FAIL", name, "%s -- %s" % (last, fix))])
    return lib.report(results)


# Suites `forge test` does not run unless asked (`forge test --mutants`), each with why: the file, relative
# to ROOT, and the reason. hooks/test_guard_mutants.py runs 74 mutants on max(2, cpu_count) workers, each a
# test_guard_tool_use.py of about six cores: it once took a voice detector from 0.3 s to 50+ s.
# hooks/test_consent_mutants.py runs the 38 of consent_guard.py the same way, each a test_consent_guard.py.
ON_DEMAND = {"hooks/test_guard_mutants.py": "74 mutants on every core, minutes of full CPU; it stalls the machine",
             "hooks/test_consent_mutants.py": "38 mutants on every core, each a run of the consent suite's toy git worlds"}


# The slowest engine files start first when files run at once: by size alone they begin late and the run waits for them. A stale name costs
# minutes, never a result. They are dealt round-robin to the 4 shards in this order, so the heaviest land in different shards.
SLOW_FIRST = (
    "tests/test_new.py", "tests/test_configure.py", "tests/test_publish.py", "tests/test_ask.py",
    "tests/test_run.py", "tests/test_switch.py", "tests/test_messages.py", "tests/test_profiles.py",
    "tests/test_doctor.py", "hooks/test_guard_tool_use.py", "tests/test_framework_ignore_block.py",
)


def start_order(files):
    """The order --jobs N starts the files in: SLOW_FIRST, then the largest (the slow ones are mostly the large), then by name."""
    from forge import testgroup
    return testgroup.start_order(files, lib.ROOT, SLOW_FIRST)


# The lines of a failing file's output that `forge test` prints under its FAIL line. A test's verdict (its FAIL lines, a traceback) comes last,
# and the whole output of a loud file would bury the other results in a CI log; the line that says how many were left out keeps the cut honest.
TAIL_LINES = 100


def failure_tail(output, code=None):
    """The last TAIL_LINES lines of a failing file's output, indented under its FAIL line, as one string starting with a newline. A file that
    printed nothing says how it ended instead (`code` is subprocess's: negative for a signal), since a silent death is the one case where
    the output cannot say it."""
    lines = output.splitlines()
    if not lines:
        how = ""
        if code is not None and code < 0:
            try:
                how = "; killed by %s" % signal.Signals(-code).name
            except ValueError:
                how = "; killed by signal %d" % -code
        elif code is not None:
            how = "; exit code %d" % code
        return "\n    (the file printed nothing%s)" % how
    cut = max(0, len(lines) - TAIL_LINES)
    head = ["    (%d earlier line(s) not shown)" % cut] if cut else []
    return "\n" + "\n".join(head + ["    " + l for l in lines[cut:]])


def default_workers():
    """How many files the run with no group starts at once when --jobs is not given: min(4, CPUs this process may use), 1 where the count is
    unknown. Four is what CI runs (--jobs 4) and what test_run, test_switch and test_messages use inside for their mutants; every child is niced
    (testgroup.low_argv), so a foreground tool still gets its cores. Serial is --jobs 1."""
    from forge import testgroup
    return testgroup.default_jobs(4)


def cmd_test(a):
    """forge test [--expect-not-run PATH[,PATH...]] [--jobs N] [--shard I/N] [--mutants]: every tracked test_*.py of the engine but the on-demand ones.

    A plugin's suite runs in the plugin's own repository, so a GROUP argument is a usage error (exit 2) that says where the suite is.
    --expect-not-run lets a CI job on another system name the files that cannot run there: a listed file that exits 77 is a SKIP line,
    EXPECTED NOT RUN; with a list, an unlisted 77 makes the run exit 77 (when nothing failed) and a listed path that is no test file exits 1.
    With no list a 77 keeps its WARN line and exit 0.
    --jobs N runs up to N files at once (default: min(4, CPUs); --jobs 1 runs them one after the other)."""
    group = getattr(a, "group", None)
    expect, jobs = getattr(a, "expect_not_run", None), getattr(a, "jobs", None)
    if group is not None:
        print("forge test: fwx's suite lives in fwx's own repository, run it there (this engine has no group)" if group == "fwx"
              else "forge test: unknown group %s (this engine has none: a plugin's suite lives in the plugin's own repository)" % group, file=sys.stderr)
        return 2
    from forge import testgroup
    declared, given_jobs, error = testgroup.check(expect, jobs)
    if error:
        print(error, file=sys.stderr)
        return 2
    workers = given_jobs or default_workers()  # --jobs 1 is one file after the other
    shard, error = testgroup.parse_shard(getattr(a, "shard", None))
    if error:
        print(error, file=sys.stderr)
        return 2
    # A git that fails (not a repository, not installed) or a list with no tests is a FAIL: until
    # an attack round either ran zero tests and printed "0 failures" with exit 0.
    try:
        r = lib.run_low(["git", "ls-files", "-z", "*test_*.py"], cwd=lib.ROOT, text=True, capture_output=True, env=testgroup.clean_env())
    except OSError as e:
        return lib.report([lib.Result("FAIL", "git ls-files", "git could not run: %s" % e)])
    if r.returncode:
        return lib.report([lib.Result("FAIL", "git ls-files", "exit %d: %s" % (r.returncode, r.stderr.strip() or "(no stderr)"))])
    listed = set(r.stdout.split("\0"))
    # The pathspec's leading * also matches a prefix (contest_helper.py), so the basename is checked here.
    found = sorted(f for f in listed if not f.startswith("benchmarks/")
                   and os.path.basename(f).startswith("test_") and f.endswith(".py"))
    files = found
    if not files:
        return lib.report([lib.Result("FAIL", "git ls-files", "no tests found in %s" % lib.ROOT)])
    unknown = sorted(declared - set(files))
    for rel in unknown:  # a typo would silently un-declare the file
        print("forge test: --expect-not-run names %s, which is no test file of the run" % rel, file=sys.stderr)
    mutants = getattr(a, "mutants", False)
    results = []
    todo = []  # the files to run, in the order their lines are printed
    for f in files:
        if f in ON_DEMAND:
            if not mutants:  # said, never a PASS, and not counted in the summary (non-negotiable 7)
                results.append(lib.Result("SKIP", os.path.basename(f), "NOT RUN, on demand (%s): run `forge test --mutants`"
                                          % ON_DEMAND[f]))
                continue
        elif mutants:
            continue
        todo.append(f)
    if shard:  # the on-demand files are said in every slice and never dealt; the others go to slices in start_order's order
        mine = set(testgroup.take_shard(start_order(todo), shard))
        print("shard %d/%d: %d of %d test file(s)" % (shard[0], shard[1], len(mine), len(todo)))
        if not mine:  # looking at zero is a failure
            results.append(lib.Result("FAIL", "shard %d/%d" % shard, "no test file in this slice: %d file(s) in %d slices" % (len(todo), shard[1])))
        todo = [f for f in todo if f in mine]

    failed_output = {}  # file -> its output, for the lines that end the run
    undeclared = []  # files that exited 77 without being listed, when a list was given

    def handle(f, code, output, secs, first):
        """The line of one finished file (testgroup.execute calls this in the order of `todo`); `first` is what ended its first run when it
        was run once more, else None."""
        name = os.path.basename(f)
        if code == lib.NOT_RUN:
            # A test that lacks a tool or the network says so and exits 77: yellow, never a pass
            # (CLAUDE.md, rule 4). Its last line is why, after "NOT RUN: ".
            why = (output.strip().splitlines() or [f])[-1].removeprefix("NOT RUN: ")
            if f in declared:
                results.append(lib.Result("SKIP", name, "%s: %s" % (testgroup.EXPECTED, why)))
                return
            if expect:
                undeclared.append(f)
            results.append(lib.Result("WARN", name, "NOT RUN, NOT ARMED: %s" % why))
        elif code == 0:
            if first:  # green only on the second run: a warning in the summary, never a quiet pass
                results.append(lib.Result("WARN", name, "passed on the second run (the first: %s)  %s  %.1fs" % (first, f, secs)))
            else:
                results.append(lib.Result("PASS", name, "%s  %.1fs" % (f, secs)))  # success is silent: its output is dropped; its seconds are not
        else:
            failed_output[f] = output
            again = "\n    (run twice; the first: %s, the second failed too)" % first if first else ""
            results.append(lib.Result("FAIL", name, "python3 %s%s%s" % (f, again, failure_tail(output, code))))

    # The one runner (forge/testgroup.py): the children are niced, in their own process groups, without GIT_*, and a signal ends them all.
    # The lines are printed in the order of the file names whatever --jobs is, so the report and the exit code do not depend on it; the slow
    # files start first, then the largest (start_order), so the last worker does not begin the one long file.
    with testgroup.private_tmp(testgroup.clean_env()) as child_env:  # TMPDIR outside any checkout for the children, and gone after
        stopped = testgroup.execute(todo, start_order(todo), lib.ROOT, child_env, workers, handle, "forge test")
    if stopped is not None:
        return stopped
    # The failed files named last (before the SUMMARY line): a reader that keeps only the tail of the output, as fwx's gate does, still sees them.
    rc = lib.report(results, testgroup.failed_lines([(os.path.basename(f), failed_output[f]) for f in todo if f in failed_output]))
    if rc or unknown:
        return 1
    return lib.NOT_RUN if undeclared else 0


def transcript_key(project_path):
    """The folder under ~/.claude/projects where Claude Code keeps a project's transcripts: of its real path (mcp.project_key), every
    character that is not an ASCII letter or digit becomes `-`, which is Claude Code's own
    `replace(/[^a-zA-Z0-9]/g, "-")` (read from its 2.1.294 binary), one dash per UTF-16
    unit. The real folders agree: `.cache` is `-cache` after the slash's dash, "2 - Sources" is
    `2---Sources`, and no folder yet has an underscore, which that rule makes a dash too. One project's
    harness-baseline.mjs changed only `/`, and read a folder that does not exist for any path with a
    dot or a space. A path over 200 characters gets a hash suffix there, which this does not
    reproduce: its folder is not found, which cmd_metrics says by name."""
    from forge import mcp
    return "".join(c if c.isascii() and c.isalnum() else "-" * (2 if ord(c) > 0xFFFF else 1) for c in mcp.project_key(project_path))


METRICS = {"metrics": "harness-metrics.mjs", "baseline": "harness-baseline.mjs"}


def metrics_usage(a, prof, projects, fail, others):
    """forge metrics NAME --usage: forge/usage.py's report over every folder of the project's sessions. A FAIL (rc 1)
    for what makes cmd_metrics fail today, and for zero sessions, which is never read as "0 uses"."""
    path = prof.get("project_path")
    if not path:
        return fail("the project has no project_path")
    if a.baseline or a.session or a.until or a.events_until:
        return fail("--usage takes only --since and --json")
    if a.since and not usage.date_ok(a.since):
        return fail("--since is not a YYYY-MM-DD date: %s" % a.since)
    try:
        names, left_out = usage.folders(projects, path, usage.worktree_dir_specs(prof, lib.HOME), usage.git_worktrees(path),
                                        transcript_key, others)
        sessions, counts = usage.collect(projects, names, a.since)
    except usage.UsageError as e:
        return fail(str(e))
    if not sessions:
        return lib.report([lib.Result("FAIL", "usage", "%s: 0 sessions in %s, usage unknown" % (
            a.project, ", ".join(names) or os.path.join(projects, transcript_key(path))))])
    if getattr(a, "by_profile", False):
        return metrics_by_profile(a, sessions, counts, names, path, left_out)
    rep = usage.report(a.project, sessions, counts, names, usage.project_skill_names(path), left_out)
    few = len(sessions) < usage.MIN_SESSIONS
    rep["few_sessions"] = few
    if a.json:
        print(json.dumps(rep, indent=2))
    else:
        look = rep["looked_at"]
        print("looked at %d sessions (%s to %s), %d subagent files, %d unreadable lines, in %d folders" % (
            look["sessions"], look["first"], look["last"], look["subagent_files"], look["unreadable_lines"], len(names)))
        if look["left_out_other_projects"]:
            print("left out as other projects' folders: %d" % look["left_out_other_projects"])
        print("%-14s %-34s %5s %8s  %-10s %s" % ("kind", "name", "calls", "sessions", "last seen", "listed bytes"))
        for i in rep["items"]:
            print("%-14s %-34s %5d %8d  %-10s %d" % (i["kind"], i["name"], i["calls"], i["sessions"], i["last_seen"] or "-", i["listed_bytes"]))
        for p in rep["plugins"] or []:
            print("plugin %s: %d bytes of SessionStart output" % (p["plugin"], p["startup_bytes"]))
        if rep["unlisted_commands"]:
            print("commands that are no listed skill (built-in, a plugin's or the project's): " + ", ".join(
                "%s x%d" % kv for kv in rep["unlisted_commands"].items()))
    if rep["plugins"] is None:
        un = rep["startup_unattributed"]
        print("NOT RUN, NOT ARMED: plugin startup_bytes: %d SessionStart hooks (%d bytes) and none names its plugin "
              "(the transcript keeps ${CLAUDE_PLUGIN_ROOT} unexpanded), so no per-plugin cost" % (un["hooks"], un["bytes"]),
              file=sys.stderr if a.json else sys.stdout)
    if few:
        print("few sessions (%d)" % len(sessions), file=sys.stderr if a.json else sys.stdout)
    return 0


def metrics_by_profile(a, sessions, counts, names, path, left_out):
    """forge metrics NAME --usage --by-profile: usage.by_profile over the sessions read, the profile of each from its record."""
    rep = usage.by_profile(a.project, sessions, counts, names, usage.project_skill_names(path), profiles.read_session, left_out)
    few = len(sessions) < usage.MIN_SESSIONS
    rep["few_sessions"] = few
    look = rep["looked_at"]
    if a.json:
        print(json.dumps(rep, indent=2))
    else:
        print("looked at %d sessions (%s to %s), %d with a record, %d without (counted as %s), in %d folders" % (
            look["sessions"], look["first"], look["last"], look["with_record"], look["without_record"] + look["unusable_records"],
            usage.DEFAULT_PROFILE, len(names)))
        if look["unusable_records"]:
            print("records with no usable profile name: %d" % look["unusable_records"])
        for g in rep["profiles"]:
            t = g["tokens"]
            print("profile %s: %d sessions, %d tokens (input %d, output %d, cache read %d, cache creation %d), %s" % (
                g["profile"], g["sessions"], t["total"], t["input"], t["output"], t["cache_read"], t["cache_creation"],
                "cost %.2f USD (%d of %d sessions have one)" % (g["cost_usd"], g["with_cost"], g["sessions"]) if g["cost_usd"] is not None
                else "cost unknown (no session has a cost line)"))
            for label, rows in (("skills", g["skills"]), ("servers", g["servers"])):
                print("  %s: %s" % (label, ", ".join("%s x%d" % (r["name"], r["calls"]) for r in rows) or "none"))
            if g["runs"]:
                print("  forge run sessions: " + ", ".join("%s (parent %s)" % (r["session"], r["parent"]) for r in g["runs"]))
    if few:
        print("few sessions (%d)" % len(sessions), file=sys.stderr if a.json else sys.stdout)
    return 0


def metrics_init_diff(a, init_diff, answers, use):
    """forge metrics NAME --init-diff BEFORE AFTER --answers F: 0 when the applied project is what the answers say, 1
    for a fault, 2 for a usage error or an empty capture (see usage.init_diff)."""
    def bad(why):
        print("! forge metrics: %s" % why)
        return 2
    if use or a.baseline or a.session or a.since or a.until or a.events_until or a.json:
        print("! forge metrics: --init-diff takes no other option than --answers")
        return 1
    if not init_diff or not answers:
        return bad("--init-diff BEFORE AFTER needs --answers FILE (and --answers needs --init-diff)")
    try:
        before, after, marks = usage.load_capture(init_diff[0]), usage.load_capture(init_diff[1]), usage.load_answers(answers)
    except usage.UsageError as e:
        return bad(str(e))
    print(usage.count_line("before", before))
    print(usage.count_line("after", after))
    code, lines = usage.init_diff(before, after, marks)
    if code == 2:
        return bad(lines[0])
    return lib.report([lib.Result("FAIL", "init-diff", l) for l in lines] or [
        lib.Result("PASS", "init-diff", "%s: %d dropped, %d kept, nothing else changed" % (
            a.project, sum(m == "drop" for m in marks.values()), sum(m == "keep" for m in marks.values())))])


def cmd_metrics(a):
    """forge metrics NAME: node scripts/metrics/<script> over NAME's transcripts and repository.
    --usage and --init-diff are forge/usage.py's (metrics_usage, metrics_init_diff).
    Reads only. A project with no project_path, a transcript folder that does not exist, or no node
    is a FAIL naming the project: the scripts would otherwise fail on a key nobody can see."""
    profs = lib.projects()
    if a.project not in profs:
        print("! forge metrics: unknown project: %s (known: %s)" % (a.project, ", ".join(sorted(profs))))
        return 1
    path = profs[a.project].get("project_path")
    projects = os.path.join(lib.HOME, ".claude", "projects")

    def fail(why):
        return lib.report([lib.Result("FAIL", "metrics", "%s: %s" % (a.project, why))])
    init_diff, use, answers = getattr(a, "init_diff", None), getattr(a, "usage", False), getattr(a, "answers", None)
    if getattr(a, "by_profile", False) and not (use and not init_diff and not answers):
        return fail("--by-profile goes with --usage only (--by-profile needs --usage)")
    if init_diff or answers:
        return metrics_init_diff(a, init_diff, answers, use)
    if use:
        return metrics_usage(a, profs[a.project], projects, fail, [p.get("project_path") for n, p in profs.items() if n != a.project and p.get("project_path")])
    if not path:
        return fail("the project has no project_path")
    key = transcript_key(path)
    if not os.path.isdir(os.path.join(projects, key)):
        return fail("no transcript folder %s (project_path %s)" % (os.path.join(projects, key), path))
    node = shutil.which("node")
    if not node:
        return fail("node is not on PATH")
    if a.baseline:
        if a.since or a.until or a.events_until:
            return fail("--since, --until and --events-until do not apply to --baseline")
        extra = [a.session] if a.session else []
    else:
        if a.session:
            return fail("a session id needs --baseline")
        extra = ["--projects-dir=" + projects] + ["--%s=%s" % (k.replace("_", "-"), v) for k, v in (
            ("since", a.since), ("until", a.until), ("events_until", a.events_until)) if v]
    r = subprocess.run([node, os.path.join(lib.ROOT, "scripts", "metrics", METRICS["baseline" if a.baseline else "metrics"]),
                        "--repo=" + path, "--transcript-key=" + key] + extra + (["--json"] if a.json else []),
                       env=dict(os.environ, HOME=lib.HOME, USERPROFILE=lib.HOME),  # node reads its home from USERPROFILE on Windows
                       text=True, encoding="utf-8", capture_output=True)
    print(r.stdout, end="")
    print(r.stderr, end="", file=sys.stderr)
    return r.returncode


# --- forge init and forge new (.fwx/durable/portable-design.md section 6): what a new checkout and a new project
# need before the generators have anything to read. Both only create: a file that is already there is kept.
EXAMPLES = os.path.join(lib.ROOT, "examples")
# What init asks about, and what it asks. The others are switched on by hand with --with.
QUESTIONS = {a.NAME: "%s found: manage its config too? [Y/n]" % a.TITLE for a in adapters.registry() if a.OPTIONAL}


def names_list(text):
    return [n for n in text.split(",") if n]


def ask_yes(question):
    """The answer to a [Y/n] question: yes unless it starts with n. No input at all is the default."""
    try:
        reply = input(question + " ")
    except EOFError:
        reply = ""
    return not reply.strip().lower().startswith("n")


def init_choices(yes, with_names, without_names, have, ask):
    """({integration: bool} for every name in lib.INTEGRATIONS, None), or (None, why not). Codex defaults
    to on when `have` says codex was found, and is asked about (`ask`, True for yes) unless --yes, --with or
    --without already decided it; --with switches on any other offered integration, but not what the machine
    lacks: an optional harness needs its program on PATH. Pure: no I/O but `ask`."""
    for n in with_names + without_names:
        if n not in lib.INTEGRATIONS:
            return None, "unknown integration %r (one of %s)" % (n, ", ".join(lib.INTEGRATIONS))
    both = sorted(set(with_names) & set(without_names))
    if both:
        return None, "%s is in both --with and --without" % ", ".join(both)
    harnesses = [a for a in adapters.registry() if a.OPTIONAL]
    found = {a.NAME: have[a.NAME] for a in harnesses}
    needs = {a.NAME: a.TOOL for a in harnesses}
    titles = {a.NAME: a.TITLE for a in harnesses}
    for n in with_names:
        if n in found and not found[n]:
            return None, "--with %s needs %s on PATH, and it is not" % (n, needs[n])
    out = {n: n in with_names for n in lib.INTEGRATIONS}
    for n in found:
        if n not in with_names and n not in without_names and found[n]:
            q = QUESTIONS.get(n, "%s found: manage its config too? [Y/n]" % titles[n])
            out[n] = True if yes else bool(ask(q))
    return out, None


def init_preflight():
    """Prints one line per tool (python and git must be there, then each harness's detect() of forge/adapters/: claude is a
    WARN, an optional one a SKIP; pnpm, node and agy are optional) and returns ({harness or "pnpm": found}, whether a required
    tool is missing)."""
    py = sys.version_info
    import tarfile
    filtered = hasattr(tarfile, "data_filter")  # 3.11.4 and newer: forge unpacks a plugin's archive with it
    new_enough = py >= (3, 11) and filtered
    detected = [(a, a.detect()) for a in adapters.registry()]
    found = {a.NAME: res.level == "PASS" for a, res in detected}
    rows = [("PASS" if new_enough else "FAIL", "python", "%d.%d.%d%s" % (py[0], py[1], py[2], "" if new_enough else ", 3.11 or newer is needed"
                                                                         if py < (3, 11) else ", it lacks tarfile's data filter: 3.11.4 or newer is needed")),
            ("PASS" if shutil.which("git") else "FAIL", "git", shutil.which("git") or "not on PATH: forge needs it"),
            *[tuple(res) for _, res in detected],
            ("PASS" if shutil.which("pnpm") else "SKIP", "pnpm", shutil.which("pnpm") or "not on PATH"),
            ("PASS" if shutil.which("node") else "SKIP", "node", shutil.which("node") or "not on PATH: the read scanner hook row is not written"),
            *([] if "agy" in found else [("PASS" if shutil.which("agy") else "SKIP", "agy", shutil.which("agy") or "not on PATH: Antigravity's CLI, optional")]),
            tuple(devmode_row())]
    for level, name, detail in rows:
        print("%-4s  %-8s %s" % (level, name, detail))
    return dict(found, pnpm=bool(shutil.which("pnpm"))), any(r[0] == "FAIL" for r in rows)


def example_text(name):
    with open(os.path.join(EXAMPLES, name), encoding="utf-8") as fh:
        return fh.read()


def stack_ignore_gaps(example):
    """The lines of examples/stack.gitignore that the stack's own .gitignore lacks (init keeps one it finds, such as a cloned stack's); all of
    them, after a `!` line, when it cannot be read."""
    try:
        with open(lib.stack_dir(".gitignore"), encoding="utf-8", errors="replace") as fh:
            have = {l.strip() for l in fh.read().splitlines()}
    except OSError as e:  # a dangling link or a folder named .gitignore in a cloned stack: every line is then lacking
        print("!      the stack's .gitignore cannot be read (%s) -- init does not know what it ignores" % type(e).__name__)
        have = set()
    return [l for l in example.splitlines() if l.strip() and not l.startswith("#") and l.strip() not in have]


def init_write(integrations):
    """Writes the two homes from the starter stack of examples/, each path printed relative to HOME: the stack's config/ and skills/
    (and its .gitignore), then the machine folder's folders and its empty secrets file, then core.hooksPath of the engine.
    Every file is kept when it exists, so a stack cloned with `--from` or one that already holds data never has any of it replaced."""
    def rel(p):
        return os.path.relpath(p, lib.HOME)

    def put(path, text, mode=None):
        if os.path.lexists(path):
            print("kept   %s" % rel(path))
            return
        lib.write_text(path, text, mode=mode)
        print("wrote  %s" % rel(path))
    forge_json = json.loads(example_text("forge.json"))
    detected = {a.NAME: a.detect().level == "PASS" for a in adapters.registry() if a.OPTIONAL}
    merged = dict(detected)
    merged.update(integrations or {})
    forge_json["integrations"].update(merged)
    forge_json["codex_harness"] = bool(forge_json["integrations"].get("codex"))
    put(lib.SETTINGS, lib.dumps(forge_json) + "\n")
    project = json.loads(example_text("project.claude.json"))
    project.update(project="forge", project_path=lib.portable(lib.ROOT), writes_tracked_files=False)
    put(os.path.join(lib.PROJECTS, "forge.claude.json"), lib.dumps(project) + "\n")
    put(lib.stack_dir("config", "mcp-registry.json"), example_text("mcp-registry.json"))
    put(lib.stack_dir("config", "gateway.json"), example_text("gateway.json"))
    from forge import system_doc
    put(system_doc.CANON, example_text("AGENT-SYSTEM.md"))  # docs/AGENT-SYSTEM.md of a checkout from before the move is kept
    put(lib.stack_dir(".gitignore"), example_text("stack.gitignore"))
    lacking = stack_ignore_gaps(example_text("stack.gitignore"))
    if lacking:
        print("!      the stack's .gitignore does not ignore %s -- the stack is pushed: add them before the first commit" % ", ".join(lacking))
    skills_dir = lib.stack_dir("skills")
    if not os.path.isdir(skills_dir):
        lib.makedirs(skills_dir)
        print("made   %s/" % rel(skills_dir))
    for name in ("credentials", "data", "logs", "state", "plugins"):
        folder = lib.machine_dir(name)
        if not os.path.isdir(folder):
            os.makedirs(folder, mode=0o700 if name == "credentials" else 0o777, exist_ok=True)
            print("made   %s/" % rel(folder))
    put(lib.machine_dir("credentials", "secrets.json"), "{}\n", mode=0o600)  # every reader opens it directly (mcp.secrets_file)
    set_hooks_path()


def set_hooks_path():
    """core.hooksPath of this checkout = the absolute path of its githooks/; True when it is set (or there is no repository to set it in)."""
    if not lib.in_git_repo(lib.ROOT):
        print("note   %s is not a git repository, so core.hooksPath is not set" % lib.ROOT)
        return True
    # The personal-data guard of githooks/ then protects a fork of this checkout as well.
    # Absolute: git reads a relative path from the folder a hook runs in, and a linked worktree of another branch has no githooks/.
    hooks = os.path.join(lib.ROOT, "githooks").replace("\\", "/")
    r = subprocess.run(["git", "-C", lib.ROOT, "config", "core.hooksPath", hooks], capture_output=True, text=True, env=lib.git_env())
    print("set    git config core.hooksPath %s" % hooks if r.returncode == 0 else "!      git config core.hooksPath failed: %s" % r.stderr.strip())
    return r.returncode == 0


def clone_stack(repo, stack=None):
    """`git clone REPO ~/stack` (or into `stack`); returns why it did not, or None. The folder must not exist or be empty: a stack that holds
    files, a repository above all, is somebody's and nothing is written over it."""
    stack = stack or lib.stack_dir()
    if os.path.isdir(stack) and os.listdir(stack):
        return "%s holds %s -- nothing written" % (stack, "another repository" if os.path.exists(os.path.join(stack, ".git")) else "files already")
    r = subprocess.run(["git", "clone", "-q", "--", repo, stack], capture_output=True, text=True, env=lib.git_env())
    if r.returncode:
        return "git clone %s failed: %s" % (repo, r.stderr.strip() or "exit %d" % r.returncode)
    print("cloned %s into %s" % (repo, stack))
    return None


def link_stack(repo, dest):
    """`init --from REPO --path DEST`: clones REPO into DEST and makes ~/stack a symbolic link to it; returns why it did not, or None. Nothing is
    written when DEST holds anything, ~/stack exists (a link too) or this process may not make a link."""
    stack = lib.stack_dir()
    if os.path.lexists(stack):
        return "%s exists -- nothing written (a stack kept elsewhere needs ~/stack to be absent: move it away first)" % stack
    if os.path.lexists(dest) and (not os.path.isdir(dest) or os.listdir(dest)):
        return "%s exists and is not an empty folder -- nothing written" % dest
    if not sysutil.can_symlink():
        return "this process cannot make a symbolic link, which ~/stack needs: %s -- nothing written" % sysutil.DEV_MODE
    why = clone_stack(repo, dest)
    if why:
        return why
    try:
        sysutil.symlink(dest, stack)
    except OSError as e:
        return "cloned into %s, but the link %s failed: %s" % (dest, stack, e)
    print("linked %s to %s" % (stack, dest))
    return None


def init_step(label, argv):
    """Runs one init step, a forge script, and returns its exit code."""
    print("== forge init: %s ==" % label, flush=True)
    code = lib.run(argv).returncode
    print(flush=True)
    return code


def cmd_init(a):
    if a.track:
        print("! forge init: --track is gone: your stack ~/stack is its own git repository (git init there, or forge init --from REPO)")
        return 2
    if getattr(a, "path", None) and not a.from_repo:
        print("! forge init: --path goes with --from REPO (it says where the clone is kept; ~/stack becomes a link to it)")
        return 2
    have, broken = init_preflight()
    if broken:
        print("! forge init: a required tool or setting is missing (its FAIL line says how) -- nothing written")
        return 1
    if os.path.exists(lib.SETTINGS):
        # What a machine initialised before the setting existed lacks, and the `git hooks` row of forge doctor names `forge init` for it:
        # init then sets that one value. With nothing to set it is the refusal.
        if lib.may_write()[0] and _publish().git_hooks_row().level == "FAIL":
            return 0 if set_hooks_path() else 1
        print("! forge init: already initialised -- run forge doctor")
        return 1
    ok, why = lib.may_write()
    if not ok:
        print(why)
        return 1
    integrations, why = init_choices(a.yes, a.with_names, a.without_names, have, ask_yes)
    if integrations is None:
        print("! forge init: %s" % why)
        return 1
    if a.from_repo:
        why = link_stack(a.from_repo, os.path.abspath(os.path.expanduser(a.path))) if getattr(a, "path", None) else clone_stack(a.from_repo)
        if why:
            print("! forge init --from: %s" % why)
            return 1
    init_write(integrations)
    # A step that ran and broke exits non-zero and lands here with its code. What could not run (a tool that
    # is not there, an integration that is off) never gets this far: init_choices leaves Codex off without codex,
    # and the generators and the doctor print NOT RUN, NOT ARMED / SKIP and exit 0.
    failed = []
    code = init_step("skills", ["bin/forge", "skills", "--apply"])  # the skill mirror used to come from sync
    if code:
        failed.append(("skills", code))
    code = init_step("sync", ["bin/forge", "sync", "--apply", "--all"])
    if code:
        failed.append(("sync", code))
    code = init_step("doctor", ["bin/forge", "doctor"])
    if code:
        failed.append(("doctor", code))
    if failed:
        print("! forge init: failed -- %s" % ", ".join("%s (exit %d)" % f for f in failed))
    print("put your own skills in %s/<name>/SKILL.md (your stack's own git versions them), then run forge skills --apply" % lib.stack_dir("skills"))
    print("next: forge project add <path>")
    return 1 if failed else 0


def cmd_new(a):
    """`forge new @NAME` makes a session profile; everything else it once did is `forge project add`."""
    if not os.path.exists(lib.SETTINGS):
        print("! forge new: config/forge.json missing -- run bin/forge init")
        return 1
    if a.stack is not None or not a.path.startswith("@"):
        return new_cmd.moved(a)
    return new_cmd.create_profile(a)


def cmd_project(a):
    return new_cmd.add(a)


def _publish():
    """forge.publish, imported when one of its two commands runs: a defect in it cannot break sync,
    doctor or session-start."""
    from forge import publish
    return publish


def _stack_io():
    """forge.stack_io, imported only when import or export runs, like _publish."""
    from forge import stack_io
    return stack_io


def _uninstall():
    """forge.uninstall, imported only when it runs, like _publish."""
    from forge import uninstall
    return uninstall


# `sync` and `uninstall` take the project as the argument NAME, as doctor and metrics do.
PROJECT_ARGUMENT = ("sync", "uninstall")


class VersionAction(argparse.Action):
    """`--version`: asks git only when it is given, so no other command runs a git call for it."""

    def __call__(self, parser, namespace, values, option_string=None):
        print("forge %s" % engine_version())
        parser.exit()


def engine_version():
    """`<short commit>` of the engine's checkout (`<short commit>+dirty` with uncommitted changes), or `unknown` outside git."""
    head = lib._git_out(lib.ROOT, "rev-parse", "--short=8", "HEAD")
    if not head:
        return "unknown (no git checkout)"
    return head + ("+dirty" if lib._git_out(lib.ROOT, "status", "--porcelain", "--untracked-files=no") else "")


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    p = build_parser()
    a = p.parse_args(args)
    if a.cmd in PROJECT_ARGUMENT and a.project is not None and not a.project.strip():
        # An empty name is an unset variable (`forge uninstall "$NAME"`), not "no name": it must not widen the scope.
        print("forge %s: the project name is empty: say 'forge %s NAME' or %s" % (
            a.cmd, a.cmd, "'forge sync --all'" if a.cmd == "sync" else "'forge uninstall --integration N' (or no argument for everything)"),
            file=sys.stderr)
        return 2
    return a.fn(a)


RAW = argparse.RawDescriptionHelpFormatter  # the examples section keeps its lines


def examples(*lines):
    """The epilog of a command's --help: one real command per line, which tests/test_discover.py runs through the parser."""
    return "examples:\n" + "\n".join("  " + line for line in lines)


def plugins_cmd(a, parser):
    from forge import plugins
    if a.verb != "list" and not a.target:
        parser.error("%s needs %s" % (a.verb, "a repository or a name" if a.verb == "add" else "a plugin name"))
    return plugins.cmd(a)


def build_parser():
    """The whole argument parser, built and not run: main() parses with it, `forge completion` reads the commands and flags from it,
    and tests/test_discover.py parses every example of the help with it."""
    p = argparse.ArgumentParser(prog="forge", description=__doc__.split("\n")[0])
    p.add_argument("--version", action=VersionAction, nargs=0, help="print the engine's commit, for a bug report")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sync", help="regenerate every project's config")
    s.add_argument("--apply", action="store_true", help="write (needs NAME or --all); without it, only show what would change")
    s.add_argument("--migrate", action="store_true", help="migrate CLAUDE.md / CLAUDE.local.md to AGENTS.md / AGENTS.local.md (dry-run unless --apply)")
    scope = s.add_mutually_exclusive_group()
    scope.add_argument("project", nargs="?", help="this project only, no user-scope files")
    scope.add_argument("--all", action="store_true", help="every project and the user-scope files, even inside a session")
    s.set_defaults(fn=cmd_sync)
    k = sub.add_parser("skills", help="the online skills, the skill links and the plugin CLIs in ~/.local/bin (a dry-run unless --apply)")
    k.add_argument("--apply", action="store_true", help="write")
    k.set_defaults(fn=cmd_skills)
    r = sub.add_parser("prune", help="remove the worktrees whose pull request merged and Orca's hidden throwaway rows (a dry-run unless --apply)",
                       formatter_class=RAW, epilog=examples("forge prune", "forge prune --apply"))
    r.add_argument("--apply", action="store_true", help="remove them; refused outside the installed checkout")
    r.set_defaults(fn=cmd_prune)
    g = sub.add_parser("guard", help="set up the PR guard (auto-merge, the ruleset, the gate's caller PR and, on a public repository, the Actions policy that allows pull_request_target) in each repository whose settings ask for it (a dry-run unless --apply)")
    g.add_argument("--apply", action="store_true", help="write to GitHub, from the installed checkout only (needs NAME or --all)")
    gscope = g.add_mutually_exclusive_group()
    gscope.add_argument("project", nargs="?", help="this project or plugin's repository only")
    gscope.add_argument("--all", action="store_true", help="every guarded repository")
    g.set_defaults(fn=cmd_guard)
    d = sub.add_parser("doctor", help="what is broken")
    d.add_argument("project", nargs="?", help="this project only: each check scoped to it")
    d.set_defaults(fn=cmd_doctor)
    m = sub.add_parser("metrics", help="a project's harness metrics, read from its Claude Code transcripts")
    m.add_argument("project", help="a project name; its project_path is the repository and gives the transcript folder")
    m.add_argument("session", nargs="?", help="with --baseline: a session id (default: the newest)")
    m.add_argument("--baseline", action="store_true", help="what one session loads before the first user message")
    m.add_argument("--since", help="YYYY-MM-DD, sessions from this day")
    m.add_argument("--until", help="YYYY-MM-DD, sessions up to this day")
    m.add_argument("--events-until", help="ISO instant: drop every transcript line stamped after it")
    m.add_argument("--json", action="store_true")
    m.add_argument("--usage", action="store_true", help="which skills, MCP servers, plugins and agents the project really uses, and what each costs at start-up (with --since, --json)")
    m.add_argument("--by-profile", action="store_true", help="with --usage: group the sessions by the profile each ran with, with their tokens, cost and skill and server calls")
    m.add_argument("--init-diff", nargs=2, metavar=("BEFORE", "AFTER"), help="check an applied project: two system/init captures of `claude -p` against --answers")
    m.add_argument("--answers", help="with --init-diff: the review's answers (keep, drop, add per name)")
    m.set_defaults(fn=cmd_metrics)
    t = sub.add_parser("test", help="run every test except the on-demand suites")
    t.add_argument("group", nargs="?", help="refused (exit 2): a plugin's suite runs in the plugin's own repository")
    t.add_argument("--expect-not-run", action="append", metavar="PATH[,PATH...]",
                   help="tests that cannot run where this is called from, as the run lists them (repeatable); with it a test "
                        "that exits 77 and is not declared makes the run exit 77")
    t.add_argument("--jobs", action="append", metavar="N", help="how many test files run at once (default: min(4, CPUs); 1 is one after the other)")
    t.add_argument("--shard", action="append", metavar="I/N", help="run only the I-th of N slices of the files (CI runs the slices on separate runners; "
                   "together they are every file, once); a slice with no file is a failure")
    t.add_argument("--mutants", action="store_true", help="run only the on-demand suites (the guard's mutant check)")
    t.set_defaults(fn=cmd_test)
    t = sub.add_parser("plugin", help="add, list, update or remove a forge plugin: a pin of a GitHub repository, or a link to a folder of your own")
    t.add_argument("verb", choices=("add", "list", "remove", "update"))
    t.add_argument("target", nargs="?", metavar="REPO|NAME", help="add: OWNER/REPO[@COMMIT] (a pin in config/toolchain.json, downloaded by forge), or NAME with --edit; remove: NAME")
    t.add_argument("--edit", metavar="PATH", help="add NAME as a link to this folder of your own, changes in it are the plugin's")
    t.add_argument("--name", help="the plugin's name when it is not the repository's")
    t.add_argument("--key-var", metavar="VAR", help="the secret of credentials/secrets.json that reads a private repository (default GITHUB_TOKEN)")
    t.add_argument("--apply", action="store_true", help="update: move the pin and install it (a dry-run without it, as `forge update NAME`)")
    t.set_defaults(fn=lambda a: plugins_cmd(a, t))
    t = sub.add_parser("toolchain", help="the third-party tools config/toolchain.json pins, installed by mise (a plugin pin by forge)")
    t.add_argument("--fix", action="store_true", help="install the missing ones at their pinned version; never upgrades what is present")
    t.set_defaults(fn=toolchain.cmd)
    t = sub.add_parser("start", help="start claude: with the environment of a launcher of config/forge.json, or with a session profile of this project",
                       formatter_class=RAW, epilog=examples("forge start orchestrator", "forge start @marketing", "forge start @marketing --dry-run --model haiku"))
    t.add_argument("name", nargs="?", help="a key of `launchers` (none lists them), or @NAME, a profile of the project of this directory "
                   "(@ alone lists them): claude gets the profile's skills, plugins, permissions, env and servers through its own flags, "
                   "and no file of the project or ~/.claude.json is written")
    t.add_argument("--dry-run", action="store_true", help="with @NAME: print the arguments, the environment and the files, and write and start nothing "
                   "(after NAME it must come first among the arguments for claude)")
    t.add_argument("args", nargs=argparse.REMAINDER, help="passed to claude untouched")
    t.set_defaults(fn=launch.cmd)
    t = sub.add_parser("list", help="every project (a short card each), one project (NAME), or the profiles of this directory's project (@, @NAME)",
                       formatter_class=RAW, epilog=examples("forge list", "forge list myapp", "forge list myapp --json", "forge list @", "forge list @marketing",
                                                            "forge list --names"))
    t.add_argument("target", nargs="?", metavar="[NAME | @[NAME]]", help="a project's name shows its full card; @ lists this project's profiles, "
                   "@NAME shows one with its difference from the default; nothing lists every project")
    t.add_argument("--json", action="store_true", help="the same information as JSON")
    t.add_argument("--names", action="store_true", help="with no argument: the projects' names; with @: the profiles' names, one per line, without the @")
    t.add_argument("--session", metavar="ID", help="with @: mark the profile that session ID runs (its record's; the project's default one "
                   "when it has none) as `current`; inside a session started by forge start, FORGE_SESSION is the default")
    t.set_defaults(fn=configure.cmd_list)
    t = sub.add_parser("config", help="change a project's skills, groups, servers and options, each in the layer that owns it: by --on/--off flags, or, with none and a terminal, on a selector screen",
                       formatter_class=RAW, epilog=examples("forge config myapp --off skill:grilling --on server:neon", "forge config --off option:ui",
                                                            "forge config myapp @marketing --off skill:grilling --apply", "forge config --names"))
    t.add_argument("targets", nargs="*", metavar="[NAME] [@PROFILE]", help="the project (default: this directory's) and, after it, one of its profiles, "
                   "whose row is then the one changed; both come before the flags")
    t.add_argument("--on", action="append", metavar="TYPE:NAME", help="switch on skill:, set:, server: or option: (ui, command_guard, enableAllProjectMcpServers); repeatable")
    t.add_argument("--off", action="append", metavar="TYPE:NAME", help="switch it off; repeatable; one write, all or nothing")
    t.add_argument("--apply", action="store_true", help="write without asking (without a terminal the default is a dry-run)")
    t.add_argument("--yes", action="store_true", help="the same as --apply")
    t.add_argument("--json", action="store_true", help="the changes and what was written as JSON on stdout")
    t.add_argument("--names", action="store_true", help="print every TYPE:NAME that --on and --off take (skills, sets, servers, options), one per line, and change nothing")
    t.set_defaults(fn=configure.cmd_config)
    t = sub.add_parser("switch", help="change the profile of the session you are in: claude restarts with it and resumes the conversation",
                       formatter_class=RAW, epilog=examples("forge switch @marketing", "forge switch    # lists the profiles, the current one marked"))
    t.add_argument("target", nargs="?", metavar="@NAME", help="the profile to change to (@ or nothing lists them); only inside a session "
                   "started by `forge start @NAME` (a new session, or `--resume UUID`; not `-c`, a title or a bare `--resume`), whose launcher "
                   "restarts claude in place; in any other session it opens a new terminal with `forge start @NAME --resume ID --fork-session` "
                   "(profiles.terminal of config/forge.json) and leaves that session as it is; it kills nothing")
    t.set_defaults(fn=launch.switch)
    t = sub.add_parser("run", help="one headless session of this project with a session profile; prints only its final answer",
                       formatter_class=RAW, epilog=examples("forge run @marketing \"list your skills\"", "forge run @reviewer \"review this diff\" --model haiku --json",
                                                            "forge run @reviewer -- \"-v is the first word of this prompt\"    # a prompt that starts with a dash goes after --"))
    t.add_argument("name", metavar="@NAME", help="the profile of the project of this directory (`forge list @` lists them)")
    t.add_argument("prompt", metavar="PROMPT", help="what the session is asked; it reaches claude on stdin, never through a shell")
    t.add_argument("--model", metavar="M", help="claude's --model, always passed to the child (default: sonnet)")
    t.add_argument("--cwd", metavar="DIR", help="run in this folder: its project's profile, and the child's working directory")
    t.add_argument("--permission-mode", metavar="MODE", help="claude's --permission-mode: default, plan, acceptEdits or dontAsk (never "
                   "bypassPermissions); none is passed when omitted, so forge sets no mode and the child's own settings decide; the profile's "
                   "permissions are added to its user, project and local ones, and do not limit it")
    t.add_argument("--timeout", metavar="SECONDS", type=int, default=run.TIMEOUT, help="the child gets TERM after this long, and KILL "
                   "later if it ignores that; forge run then exits 124 (default: %(default)s)")
    t.add_argument("--json", action="store_true", help="print claude's whole JSON result instead of the answer alone")
    t.set_defaults(fn=run.cmd)
    t = sub.add_parser("shim", help="print a shell function `claude`: `claude @NAME` starts that profile of this project, any other claude is the real one",
                       formatter_class=RAW, epilog=examples("forge shim --shell fish > ~/.config/fish/conf.d/forge-claude.fish",
                                                            "forge shim --shell bash >> ~/.bashrc",
                                                            "forge shim --shell zsh >> ~/.zshrc",
                                                            "forge shim --check @marketing    # the probe the function calls"))
    which = t.add_mutually_exclusive_group()
    which.add_argument("--shell", choices=shim.SHELLS, help="the shell to print it for (default: the one $SHELL names, said on stderr)")
    which.add_argument("--check", metavar="@NAME", help="print nothing: exit 0 when NAME is the default label or a profile this directory's project offers, "
                       "1 in every other case (what the function asks before it takes `claude @x` for a profile and not for a file mention)")
    t.set_defaults(fn=shim.cmd)
    t = sub.add_parser("lock", help="record the plugin, outside-skill and MCP package versions (a dry-run unless --apply)")
    t.add_argument("--apply", action="store_true", help="write config/forge.lock.json")
    t.set_defaults(fn=lockfile.cmd_lock)
    t = sub.add_parser("update", help="move the toolchain entries that follow upstream (a dry-run unless --apply)")
    t.add_argument("names", nargs="*", metavar="NAME", help="entries of config/toolchain.json (a tool, or pip:NAME); none lists every one")
    t.add_argument("--all", action="store_true", help="every entry (--apply needs NAME... or --all)")
    t.add_argument("--apply", action="store_true", help="write config/toolchain.json, then run forge toolchain --fix, forge skills --apply "
                   "(when an archive changed) and forge lock --apply")
    t.add_argument("--check", action="store_true", help="print the toolchain pins and the lock as they are, for release notes: asks upstream "
                   "nothing and writes nothing (the dry-run above asks upstream what would move)")
    t.add_argument("--md", action="store_true", help="with --check: markdown tables")
    t.set_defaults(fn=update.cmd)
    sub.add_parser("session-start", help="the SessionStart hook").set_defaults(fn=cmd_session_start)
    c = sub.add_parser("lint", help="scan for personal data that must not be published")
    mode = c.add_mutually_exclusive_group(required=True)
    mode.add_argument("--staged", action="store_true", help="the staged files (pre-commit)")
    mode.add_argument("--all", action="store_true", help="every engine file (CI, the gate)")
    mode.add_argument("--range", help="the commits in A..B, messages and content (pre-push)")
    mode.add_argument("--message", help="a commit message file (commit-msg)")
    c.add_argument("--docs", action="store_true", help="the docs branch's mode (the git hooks pick it for fwx-docs): a bare date is not flagged, every other pattern is")
    c.add_argument("--root", help="scan this other git repository instead of the checkout (its tracked files, forge's lists)")
    c.set_defaults(fn=lambda a: _publish().cmd_lint(a))
    i = sub.add_parser("init", help="first run: the two homes (~/stack, your setup; ~/.forge, forge's machine folder), sync --apply --all, doctor")
    i.add_argument("--yes", action="store_true", help="take what init found (Codex) without asking")
    i.add_argument("--with", dest="with_names", type=names_list, default=[], metavar="a,b", help="switch these integrations on")
    i.add_argument("--without", dest="without_names", type=names_list, default=[], metavar="a,b", help="leave these integrations off")
    i.add_argument("--from", dest="from_repo", metavar="REPO", help="clone this repository into ~/stack as your stack (refused when ~/stack holds anything)")
    i.add_argument("--path", metavar="DIR", help="with --from: clone into DIR and make ~/stack a symbolic link to it (refused when DIR holds anything or ~/stack exists)")
    i.add_argument("--track", action="store_true", help=argparse.SUPPRESS)
    i.set_defaults(fn=cmd_init)
    i = sub.add_parser("new", help="a session profile of this project (forge new @NAME); a project is forge project add", formatter_class=RAW,
                       description="forge new @NAME, run in a project's folder, makes the session profile NAME for it. In a terminal, what no flag "
                                   "answers is asked, in this order: profiles, skills (groups, then the final list), servers, memory. "
                                   "Setting up a project, new or already there, is `forge project add`; forge new NAME and --stack exit 2 naming it.",
                       epilog=examples("forge new @review --apply"))
    i.add_argument("path", metavar="@NAME", help="the profile to make for the project of this folder")
    i.add_argument("--stack", metavar="STACK", help=argparse.SUPPRESS)
    i.add_argument("--yes", action="store_true", help="ask nothing, even in a terminal. With one of the question flags, every other question needs its flag (none is an answer) and the error names all that are missing")
    i.add_argument("--apply", action="store_true", help="write; without it, only print the plan")
    i.add_argument("--profiles", metavar="A,B", help=argparse.SUPPRESS)
    i.add_argument("--groups", "--sets", dest="sets", action="append", metavar="[@PROFILE:]GROUP,GROUP", help="question 2: the skill groups (the group folders of skills/; --sets is the old name)")
    i.add_argument("--skills", action="append", metavar="[@PROFILE:]a,b", help="question 2: the final list of skills, replacing what the groups give")
    i.add_argument("--server", action="append", metavar="[@PROFILE:]NAME", help="question 3: an MCP server of the registry; repeat for each")
    i.add_argument("--memory", metavar="NAME|none", help=argparse.SUPPRESS)
    i.add_argument("--check", action="append", metavar="CMD", help=argparse.SUPPRESS)
    i.add_argument("--plugin", action="append", metavar="NAME", help=argparse.SUPPRESS)
    i.add_argument("--ui", action="store_true", help=argparse.SUPPRESS)
    i.add_argument("--command-guard", dest="command_guard", action="store_true", help=argparse.SUPPRESS)
    i.add_argument("--worktree-guard", dest="worktree_guard", action="store_true", help=argparse.SUPPRESS)
    i.set_defaults(fn=cmd_new)
    pr = sub.add_parser("project", help="set up a project, new or already there, to the whole system", formatter_class=RAW)
    psub = pr.add_subparsers(dest="verb", required=True)
    pa = psub.add_parser("add", help="a project: its file, instructions, plugins, hooks and guards, repo kit, review gate and Linear project; a dry-run unless --apply",
                         formatter_class=RAW,
                         description="forge project add DIR adopts the folder DIR; forge project add NAME --template T makes the project NAME in projects_dir (or --path), "
                                     "from the template T of examples/templates/. It prints sections: project file, instructions, plugins, .fwx/, hooks and guards, "
                                     "repository (repo kit, ruleset, review gate), Linear, missing and doctor. Without --apply it writes nothing. A step another program "
                                     "refuses (GitHub, a plugin's setup command) is listed under missing with its words and the rest goes on.",
                         epilog=examples("forge project add ~/dev/myapp", "forge project add myapp --template python --apply",
                                         "forge project add ~/dev/myapp --team --plugin fwx --no-guard --apply"))
    pa.add_argument("target", metavar="DIR|NAME", help="a folder that exists, to adopt, or the name of a project to make (kebab-case)")
    pa.add_argument("--template", metavar="TEMPLATE", help="making: the project's template, which decides its .gitignore and checks (one folder of examples/templates/)")
    pa.add_argument("--path", dest="parent_dir", metavar="DIR", help="making: the folder to make the project in (default: projects_dir of config/forge.json)")
    pa.add_argument("--name", help="adopting: the project's name (kebab-case; default: the folder's name)")
    pa.add_argument("--writes-tracked-files", action="store_true", help="adopting: let forge write files that are tracked in the project")
    pa.add_argument("--team", action="store_true", help="team mode: team true, and the team's fields in the checkout's .claude/forge-project.json, which the project's file points at")
    pa.add_argument("--plugin", action="append", metavar="NAME", help="list a forge plugin of plugins/ in the project (repeat); each one's setup commands run with --apply")
    pa.add_argument("--no-guard", action="store_true", help="leave the guard out: no default_branch_protected, no review gate caller; the gate is listed under missing")
    pa.add_argument("--no-command-guard", action="store_true", help="leave the command guard out: no command_guard in the project file, no PreToolUse guard hook (the review gate is --no-guard)")
    pa.add_argument("--no-guard-reason", metavar="WHY", help="with --no-guard: what `missing` says about the review gate")
    pa.add_argument("--no-git", action="store_true", help="making: no git init in the new folder")
    pa.add_argument("--apply", action="store_true", help="write; without it, only print the plan")
    pa.set_defaults(fn=cmd_project)
    c = sub.add_parser("completion", help="print the completion script of a shell: commands, flags, projects, profiles and --on/--off values, asked of forge at every tab",
                       formatter_class=RAW, epilog=examples("forge completion fish > ~/.config/fish/conf.d/forge-completion.fish",
                                                            "forge completion zsh > ~/.zsh/forge-completion.zsh    # then, after compinit: source ~/.zsh/forge-completion.zsh",
                                                            "forge completion bash > ~/.bash_forge-completion    # then: source ~/.bash_forge-completion"))
    c.add_argument("shell", choices=completion.SHELLS, help="the shell to print it for; nothing is installed")
    c.set_defaults(fn=lambda a: completion.cmd(a, p))
    im = sub.add_parser("import", help="take skill groups and MCP servers from another stack (a folder or a git URL) into yours", formatter_class=RAW,
                        description="Copies skills/GROUP and the registry entries of the source into your stack and records the source, its commit and a sha256 per "
                                    "file in config/imports.json. Profiles, projects, hooks, forge.json and credentials are never taken (named as left out). "
                                    "--update takes upstream's changes and keeps, naming it, each file you edited. A server with a literal secret is refused.",
                        epilog=examples("forge import ~/other-stack --group web --server exa --apply", "forge import ~/other-stack --group web --update --apply"))
    im.add_argument("source", metavar="SRC", help="a folder or a git URL of the stack's shape (skills/, config/mcp-registry.json)")
    im.add_argument("--group", action="append", metavar="NAME", help="a skill group, a folder of skills/ (repeat)")
    im.add_argument("--server", action="append", metavar="NAME", help="a server of config/mcp-registry.json (repeat)")
    im.add_argument("--update", action="store_true", help="take upstream's changes to what was imported before, keeping files you edited")
    im.add_argument("--apply", action="store_true", help="write; without it, only show what would be taken")
    im.set_defaults(fn=lambda a: _stack_io().cmd_import(a))
    ex = sub.add_parser("export", help="write skill groups and MCP servers of your stack as a folder another forge imports", formatter_class=RAW,
                        epilog=examples("forge export --group web --server exa ~/out"))
    ex.add_argument("out", metavar="OUT", help="the folder to write (absent or empty)")
    ex.add_argument("--group", action="append", metavar="NAME", help="a skill group (repeat)")
    ex.add_argument("--server", action="append", metavar="NAME", help="a registry server (repeat)")
    ex.set_defaults(fn=lambda a: _stack_io().cmd_export(a))
    u = sub.add_parser("uninstall", help="take out what forge wrote; a dry-run unless --apply")
    u.add_argument("--apply", action="store_true", help="remove; without it, only show what would go")
    scope = u.add_mutually_exclusive_group()
    scope.add_argument("--integration", choices=lib.INTEGRATIONS, help="only this integration's, once it is off in config/forge.json")
    scope.add_argument("project", nargs="?", help="only this project's, once it is frozen or its file deleted")
    u.set_defaults(fn=lambda a: _uninstall().main(a))
    return p
