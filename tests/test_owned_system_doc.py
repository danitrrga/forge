#!/usr/bin/env python3
"""scripts/sync/sync_system_doc.py records what it created in the ownership record (plasma/owned.py),
so `plasma uninstall` can remove it:

  C12 the `.claude/AGENT-SYSTEM.md` (and `AGENTS.local.md`, when present) line it adds to a
      project's .gitignore: an item at ["line", <line>] of that file, part "system-doc", owner
      "core", claimed only when plasma added the line, and kept on later runs while it is still
      there; a line that was already there is never claimed.
  AGENTS.md is a real file (no `AGENTS.md -> CLAUDE.md` symlink): its pointer block and the copied
  .claude/AGENT-SYSTEM.md are recognisable by markers/content and need no claim. Any stale
  pre-migration symlink claim on AGENTS.md is cleared on apply (and left untouched in dry-run).

The script is imported in-process over a toy HOME, toy projects (git repositories) and a toy projects
directory, with the module's CTX set per case; lib.may_write() is stubbed to allow, because this checkout may
be a linked worktree, which never writes. A dry-run records nothing, and a repo-owned project (plasma writes
nothing git tracks there) and a directory under no git record nothing either."""
import contextlib
import io
import json
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("owned-system-doc-test-")
HOME = os.path.join(TOY, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)  # before the import: lib.STATE is computed there
for var in ("CLAUDE_PROJECT_DIR", "PLASMA_WRITE_LOG", "XDG_CONFIG_HOME"):
    os.environ.pop(var, None)
os.environ.update(sandbox.GIT_ENV)
sys.argv = [sys.argv[0]]  # the script reads its own flags at import
sys.path.insert(0, sandbox.PLASMA)
sys.path.insert(0, os.path.join(sandbox.PLASMA, "scripts", "sync"))
from plasma import lib, owned, sysutil  # noqa: E402

assert lib.HOME == HOME, "plasma/lib.py saw the real HOME"
sandbox.assert_toy_homes(lib, HOME)
lib.may_write = lambda: (True, "")
import sync_system_doc as sd  # noqa: E402

DOC = os.path.join(TOY, "AGENT-SYSTEM.md")
shutil.copy(os.path.join(sandbox.PLASMA, "tests", "fixtures", "config", "AGENT-SYSTEM.md"), DOC)
sd.CANON = DOC
lib.PROJECTS = os.path.join(TOY, "projects")
os.makedirs(lib.PROJECTS)
lib.SETTINGS = os.path.join(TOY, "plasma.json")  # lib.projects() reads the skill_keep table: the toy has an empty one
with open(lib.SETTINGS, "w", encoding="utf-8", newline="\n") as _fh:
    _fh.write("{}\n")
LINE = ".claude/AGENT-SYSTEM.md"
LOCAL_LINE = "AGENTS.local.md"
failures, n_checks, n_proj = [], [0], [0]


def check(label, ok, detail=""):
    n_checks[0] += 1
    if not ok:
        failures.append(label)
        print("FAIL", label, "--", str(detail)[:500])


def project(repo=True, gitignore=None, agents=None, agents_local=None, link=None, **keys):
    """A toy project with its project file; returns (name, directory)."""
    n_proj[0] += 1
    name = "p%d" % n_proj[0]
    d = os.path.join(TOY, "projects", name)
    os.makedirs(d)
    if repo:
        sandbox.git(d, "init", "-q")
    for fname, text in ((".gitignore", gitignore), ("AGENTS.md", agents), ("AGENTS.local.md", agents_local)):
        if text is not None:
            with open(os.path.join(d, fname), "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
    if link is not None:
        os.symlink(link, os.path.join(d, "AGENTS.md"))
    with open(os.path.join(lib.PROJECTS, name + ".claude.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(dict({"project_path": d}, **keys), fh)
    return name, d


def run(name, apply=True):
    sd.CTX = lib.Ctx(apply, {name}, False)
    sd.MIGRATE = False
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = sd.main()
    return code, out.getvalue()


def raw():
    return open(owned.path(), encoding="utf-8").read() if os.path.exists(owned.path()) else ""


def mtime():
    return os.stat(owned.path()).st_mtime_ns if os.path.exists(owned.path()) else None


def drop_registry():
    if os.path.exists(owned.path()):
        os.remove(owned.path())


def claims(file, part="system-doc"):
    return owned.previous(file, part)[0]


def shape(cs):
    return [(c["kind"], c["at"], c["owner"], c["part"]) for c in cs]


LINE_CLAIM = [("item", ["line", LINE], "core", "system-doc")]
BOTH_LINES = [("item", ["line", LINE], "core", "system-doc"), ("item", ["line", LOCAL_LINE], "core", "system-doc")]

# 1. a fresh project: plasma adds the ignore line and creates a real AGENTS.md (no CLAUDE.md, no symlink), claiming only the ignore line.
drop_registry()
n1, d1 = project()
gi1, ag1 = os.path.join(d1, ".gitignore"), os.path.join(d1, "AGENTS.md")
code, out = run(n1)
check("control: the run exits 0 and made the line and a real AGENTS.md (no CLAUDE.md)",
      code == 0 and LINE in open(gi1, encoding="utf-8").read().split()
      and os.path.isfile(ag1) and not os.path.islink(ag1)
      and not os.path.lexists(os.path.join(d1, "CLAUDE.md")), (code, out))
check("C12: the added ignore line is claimed on .gitignore", shape(claims(gi1)) == LINE_CLAIM, claims(gi1))
check("C12: the claim is the hash of the line", claims(gi1) and claims(gi1)[0]["sum"] == owned.digest(LINE), claims(gi1))
check("AGENTS.md is a real file and needs no file claim", claims(ag1) == [], claims(ag1))
before, stamp = raw(), mtime()
time.sleep(0.05)  # the file system's clock is coarse: a rewrite within a tick would keep the mtime
code, out = run(n1)
check("control: a second run changes nothing", "0 change(s)" in out, out)
check("C12: the line stays claimed on a second apply (it was not added again)", shape(claims(gi1)) == LINE_CLAIM, claims(gi1))
check("a second apply that changes nothing leaves the record's bytes and mtime",
      raw() != "" and raw() == before and mtime() == stamp, "rewritten")

# 2. everything already there before plasma: nothing is claimed.
drop_registry()
n2, d2 = project(gitignore="%s\n" % LINE, agents="# mine\n")
code, out = run(n2)
check("control: the pointer block was appended to AGENTS.md, so plasma did run here", "append-pointer:AGENTS.md" in out, out)
check("C12: an ignore line that was already there is not claimed", claims(os.path.join(d2, ".gitignore")) == [], raw())
code, out = run(n2)
check("C12: nor on a second apply", raw() == "", raw())

# 3. project with AGENTS.local.md: both ignore lines are added and claimed on .gitignore.
drop_registry()
n3, d3 = project(agents="# mine\n", agents_local="# local\n")
gi3 = os.path.join(d3, ".gitignore")
code, out = run(n3)
check("AGENTS.local.md ignore line is added and claimed beside AGENT-SYSTEM.md",
      code == 0 and shape(claims(gi3)) == BOTH_LINES, (code, out, claims(gi3)))

# 4. a stale pre-migration symlink claim on AGENTS.md is cleared on apply, left alone in dry-run.
drop_registry()
n4, d4 = project(gitignore="%s\n" % LINE, agents="# migrated\n")
ag4 = os.path.join(d4, "AGENTS.md")
owned.record(ag4, [owned.claim("file", [], "symlink:CLAUDE.md", "core")], True, "system-doc")
before = raw()
run(n4, apply=False)
check("dry-run leaves a stale pre-migration AGENTS.md claim untouched", before != "" and raw() == before, raw())
run(n4, apply=True)
check("apply clears a stale pre-migration symlink claim once AGENTS.md is a real file", claims(ag4) == [], raw())

# 5. a dry-run claims nothing for a fresh project.
drop_registry()
n5, d5 = project()
code, out = run(n5, apply=False)
check("control: the dry-run says it would change things and wrote nothing",
      "would apply" in out and not os.path.exists(os.path.join(d5, ".gitignore")), out)
check("C12: a dry-run records nothing", not os.path.exists(owned.path()), raw())

# 6. a repo-owned project (writes_tracked_files false) and a non-git directory claim nothing.
drop_registry()
n6, d6 = project(gitignore="keep/\n", writes_tracked_files=False)
run(n6)
check("C12: a repo-owned project claims nothing", raw() == "", raw())
n7, d7 = project(repo=False)
run(n7)
check("C12: a directory under no git has no .gitignore and claims nothing",
      not os.path.exists(os.path.join(d7, ".gitignore")) and raw() == "", raw())

# 7. the claimed line goes out of the file (the user rewrote .gitignore): the script puts it back and claims it again.
drop_registry()
n8, d8 = project()
gi8 = os.path.join(d8, ".gitignore")
run(n8)
with open(gi8, "w", encoding="utf-8", newline="\n") as fh:
    fh.write("other/\n")
run(n8)
check("C12: a line the user removed and plasma put back is claimed again",
      LINE in open(gi8, encoding="utf-8").read().split() and shape(claims(gi8)) == LINE_CLAIM, (open(gi8).read(), claims(gi8)))

# 8. symlinked AGENTS.md is refused (when the OS allows symlinks).
if sysutil.can_symlink():
    drop_registry()
    n9, d9 = project(gitignore="%s\n" % LINE, link="CLAUDE.md")
    with open(os.path.join(d9, "CLAUDE.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# target\n")
    code, out = run(n9)
    check("symlinked AGENTS.md is refused without writing through",
          code == 0 and "SKIP-agents-md(a symlink" in out
          and open(os.path.join(d9, "CLAUDE.md"), encoding="utf-8").read() == "# target\n", out)

print("%d checks, %d failed" % (n_checks[0], len(failures)))
sandbox.cleanup(bool(failures))
sys.exit(1 if failures else 0)
