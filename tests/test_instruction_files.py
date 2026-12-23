#!/usr/bin/env python3
"""Phase 10 part 8 (T2): AGENTS.md / AGENTS.local.md layout, migration (`--migrate`), and uninstall.

Checks:
  1. `plasma sync --migrate` (and `scripts/sync/sync_system_doc.py --migrate`) is a dry-run by default:
     writes nothing, reports pending renames/unlinks/includes/gitignore.
  2. Rule 1 (`lib.may_write()`): a refused `--migrate --apply` writes nothing and prints MODE: DRY-RUN.
  3. `--migrate --apply` migrates managed projects (including non-git ~/dev and git repos):
     - removes old `AGENTS.md -> CLAUDE.md` symlink (when present) and drops its ownership claim;
     - renames `CLAUDE.md` -> `AGENTS.md` (real file) and `CLAUDE.local.md` -> `AGENTS.local.md`;
     - writes the pointer block and BOTH include lines (`@AGENTS.local.md`, `@[local](AGENTS.local.md)`) once;
     - ensures `.claude/AGENT-SYSTEM.md` and `AGENTS.local.md` are ignored in `.gitignore` (git repos only);
     - leaves frozen and repo-owned (`writes_tracked_files: false`) projects untouched.
  4. Idempotency: a second `--migrate --apply` makes 0 changes and never duplicates include lines.
  5. No-clobber safety: if real `CLAUDE.md` and real `AGENTS.md` both exist, or both `CLAUDE.local.md`
     and `AGENTS.local.md` exist, or `AGENTS.md` is a symlink to another file, migration refuses (exit 1,
     `!` line) and leaves every file byte-identical.
  6. Normal `sync_system_doc.py --apply` on a fresh project writes a real `AGENTS.md` (no `CLAUDE.md`,
     no `AGENTS.md -> CLAUDE.md` symlink), working even without symlink privileges.
  7. `plasma uninstall --apply` strips plasma's pointer block from a migrated project's `AGENTS.md`
     (keeping user text and include lines) AND from an unmigrated project's `CLAUDE.md`.

Red-first output before implementation (recorded on base 2c951cf):
  FAIL dry-run migrate exits 0 -- (2, "... plasma: error: unrecognized arguments: --migrate")
  FAIL dev: CLAUDE.md renamed to real AGENTS.md (not symlink) -- (True, False)
  FAIL fresh normal sync creates real AGENTS.md and no CLAUDE.md -- (0, "... create:CLAUDE.md, SKIP-agents-md(not linked: ...):AGENTS.md ...")
  FAIL uninstall setup: migrated project synced -- (0, "... create:CLAUDE.md, SKIP-agents-md(non-plasma content):AGENTS.md ...")
"""
import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

sys.path.insert(0, sandbox.PLASMA)
from plasma import owned, sysutil  # noqa: E402

SCRIPT = os.path.join("scripts", "sync", "sync_system_doc.py")
INCLUDE_CLAUDE = "@AGENTS.local.md"
INCLUDE_AGY = "@[local](AGENTS.local.md)"

failures, n_checks = [], [0]


def check(label, ok, detail=""):
    n_checks[0] += 1
    if not ok:
        failures.append(label)
        print("FAIL", label, "--", str(detail)[:600])


def read(p):
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8", newline="") as fh:
        return fh.read()


def write(p, text):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def write_json(p, doc):
    write(p, json.dumps(doc, indent=2) + "\n")


def run_cmd(argv, cwd, env):
    r = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True, timeout=120)
    return r.returncode, r.stdout + r.stderr


def make_world(tag):
    top = sandbox.mkdtemp("inst-files-%s-" % tag)
    root = os.path.join(top, "plasma")
    home = os.path.join(top, "home")
    dev = os.path.join(top, "dev")
    tmp = os.path.join(top, "tmp")
    for d in (home, dev, tmp):
        os.makedirs(d)
    sandbox.copy_engine(root)
    stack, machine = sandbox.stack_of(home), os.path.join(home, ".plasma")  # lib.STACK and lib.MACHINE of the toy HOME
    sandbox.seed(root, stack=stack)
    cfg_path = os.path.join(stack, "config", "plasma.json")
    cfg = json.loads(read(cfg_path))
    cfg["integrations"] = {k: False for k in cfg.get("integrations", {})}
    cfg["codex_harness"] = False
    write_json(cfg_path, cfg)
    pdir = os.path.join(stack, "config", "projects")
    for f in os.listdir(pdir):
        os.remove(os.path.join(pdir, f))
    write_json(os.path.join(machine, "credentials", "secrets.json"), {})
    sandbox.git(root, "init", "-q")
    sandbox.git(root, "add", "-A")
    sandbox.git(root, "commit", "-q", "-m", "world")
    sandbox.installed_settings(home, root)
    env = sandbox.bare_env(home, tmp)
    return top, root, home, dev, env


def add_project(root, name, path, **extra):
    os.makedirs(path, exist_ok=True)
    stack = sandbox.stack_of(os.path.join(os.path.dirname(root), "home"))  # make_world's toy <stack>
    write_json(os.path.join(stack, "config", "projects", name + ".claude.json"),
               dict({"project": name, "project_path": path}, **extra))


def main():
    # --- 1. Main migration world: dev (non-git parent), app (git repo), plain (no symlink), frozen, repo-owned
    top, root, home, dev, env = make_world("migrate")
    app = os.path.join(dev, "Projects", "app")
    plain = os.path.join(dev, "Projects", "plain")
    frozen = os.path.join(dev, "Projects", "frozen-app")
    repo_owned = os.path.join(dev, "Projects", "repo-owned")

    for name, path, extra in (
        ("dev", dev, {}),
        ("app", app, {}),
        ("plain", plain, {}),
        ("frozen-app", frozen, {"frozen": True}),
        ("repo-owned", repo_owned, {"writes_tracked_files": False}),
    ):
        add_project(root, name, path, **extra)
        if name != "dev":
            sandbox.git(path, "init", "-q")

    write(os.path.join(dev, "CLAUDE.md"), "# dev root rules\n")
    write(os.path.join(dev, "CLAUDE.local.md"), "# dev personal notes\n")
    write(os.path.join(app, "CLAUDE.md"), "# app rules\n")
    write(os.path.join(app, "CLAUDE.local.md"), "# app personal notes\n")
    write(os.path.join(app, ".gitignore"), "node_modules/\n")
    if sysutil.can_symlink():
        os.symlink("CLAUDE.md", os.path.join(dev, "AGENTS.md"))
        os.symlink("CLAUDE.md", os.path.join(app, "AGENTS.md"))
    write(os.path.join(plain, "CLAUDE.md"), "# plain rules\n")
    write(os.path.join(frozen, "CLAUDE.md"), "# frozen rules\n")
    write(os.path.join(repo_owned, "CLAUDE.md"), "# repo-owned rules\n")
    write(os.path.join(repo_owned, ".gitignore"), ".claude/AGENT-SYSTEM.md\n")

    plasma_bin = os.path.join(root, "bin", "plasma")
    before = sandbox.manifest(dev)

    # Dry-run: must write nothing
    rc, out = run_cmd([sys.executable, plasma_bin, "sync", "--migrate", "--all"], root, env)
    check("dry-run migrate exits 0", rc == 0, (rc, out[-500:]))
    check("dry-run migrate writes nothing on disk", sandbox.manifest(dev) == before, "dev changed in dry-run")
    check("dry-run migrate names pending rename", "rename-claude-md" in out and "rename-claude-local" in out, out[-600:])

    # Refused --apply (Rule 1: different checkout installed)
    other = os.path.join(top, "other-plasma")
    write(os.path.join(other, "bin", "plasma"), "")
    sandbox.installed_settings(home, other)
    rc_ref, out_ref = run_cmd([sys.executable, os.path.join(root, SCRIPT), "--migrate", "--all", "--apply"], root, env)
    check("refused --migrate --apply writes nothing and says DRY-RUN",
          sandbox.manifest(dev) == before and "MODE: DRY-RUN" in out_ref, (rc_ref, out_ref[-400:]))
    sandbox.installed_settings(home, root)

    # Apply via `plasma sync --migrate --all --apply`
    frozen_before = sandbox.manifest(frozen)
    repo_before = read(os.path.join(repo_owned, "CLAUDE.md"))
    rc, out = run_cmd([sys.executable, plasma_bin, "sync", "--migrate", "--all", "--apply"], root, env)
    check("migrate --apply exits 0", rc == 0, (rc, out[-600:]))

    # dev (non-git parent doc -> ~/dev/AGENTS.md)
    dev_ag = os.path.join(dev, "AGENTS.md")
    dev_loc = os.path.join(dev, "AGENTS.local.md")
    dev_text = read(dev_ag) or ""
    check("dev: CLAUDE.md renamed to real AGENTS.md (not symlink)",
          not os.path.lexists(os.path.join(dev, "CLAUDE.md")) and os.path.isfile(dev_ag) and not os.path.islink(dev_ag),
          (os.path.lexists(os.path.join(dev, "CLAUDE.md")), os.path.islink(dev_ag)))
    check("dev: CLAUDE.local.md renamed to AGENTS.local.md with content kept",
          not os.path.lexists(os.path.join(dev, "CLAUDE.local.md")) and read(dev_loc) == "# dev personal notes\n",
          read(dev_loc))
    check("dev: AGENTS.md keeps user text, pointer with frozen note, and both include lines once",
          "# dev root rules" in dev_text and "frozen-app" in dev_text
          and dev_text.splitlines().count(INCLUDE_CLAUDE) == 1
          and dev_text.splitlines().count(INCLUDE_AGY) == 1, dev_text)
    check("dev (non-git): no .gitignore created", not os.path.exists(os.path.join(dev, ".gitignore")), "created .gitignore")

    # app (git repo)
    app_ag = os.path.join(app, "AGENTS.md")
    app_loc = os.path.join(app, "AGENTS.local.md")
    app_text = read(app_ag) or ""
    app_gi = (read(os.path.join(app, ".gitignore")) or "").splitlines()
    check("app: CLAUDE.md renamed to real AGENTS.md (not symlink)",
          not os.path.lexists(os.path.join(app, "CLAUDE.md")) and os.path.isfile(app_ag) and not os.path.islink(app_ag),
          (os.path.lexists(os.path.join(app, "CLAUDE.md")), os.path.islink(app_ag)))
    check("app: CLAUDE.local.md renamed to AGENTS.local.md",
          not os.path.lexists(os.path.join(app, "CLAUDE.local.md")) and read(app_loc) == "# app personal notes\n",
          read(app_loc))
    check("app: AGENTS.md keeps user text, pointer block, and both include lines once",
          "# app rules" in app_text and "PLASMA-SYSTEM-POINTER" in app_text
          and app_text.splitlines().count(INCLUDE_CLAUDE) == 1
          and app_text.splitlines().count(INCLUDE_AGY) == 1, app_text)
    check("app: .gitignore ignores .claude/AGENT-SYSTEM.md and AGENTS.local.md and keeps node_modules/",
          "node_modules/" in app_gi and ".claude/AGENT-SYSTEM.md" in app_gi and "AGENTS.local.md" in app_gi, app_gi)

    # plain (no symlink, no CLAUDE.local.md)
    plain_ag = os.path.join(plain, "AGENTS.md")
    plain_text = read(plain_ag) or ""
    plain_gi = (read(os.path.join(plain, ".gitignore")) or "").splitlines()
    check("plain: CLAUDE.md renamed to real AGENTS.md with includes and AGENTS.local.md gitignored",
          not os.path.lexists(os.path.join(plain, "CLAUDE.md")) and os.path.isfile(plain_ag)
          and plain_text.splitlines().count(INCLUDE_CLAUDE) == 1
          and plain_text.splitlines().count(INCLUDE_AGY) == 1
          and "AGENTS.local.md" in plain_gi, (plain_text, plain_gi))

    # frozen and repo-owned untouched
    check("frozen project untouched by migrate", sandbox.manifest(frozen) == frozen_before, "frozen changed")
    check("repo-owned project CLAUDE.md untouched by migrate",
          read(os.path.join(repo_owned, "CLAUDE.md")) == repo_before
          and not os.path.lexists(os.path.join(repo_owned, "AGENTS.md")), "repo-owned changed")

    # Idempotency: second migrate --apply is a no-op
    snap_after = sandbox.manifest(dev)
    rc2, out2 = run_cmd([sys.executable, plasma_bin, "sync", "--migrate", "--all", "--apply"], root, env)
    check("second migrate --apply exits 0 with 0 changes and identical files",
          rc2 == 0 and "0 change(s) applied." in out2 and sandbox.manifest(dev) == snap_after, (rc2, out2[-400:]))

    # --- 2. Conflict / no-clobber safety
    top2, root2, home2, dev2, env2 = make_world("conflicts")
    both_md = os.path.join(dev2, "both-md")
    both_loc = os.path.join(dev2, "both-loc")
    add_project(root2, "both-md", both_md)
    add_project(root2, "both-loc", both_loc)
    sandbox.git(both_md, "init", "-q")
    sandbox.git(both_loc, "init", "-q")
    write(os.path.join(both_md, "CLAUDE.md"), "# claude version\n")
    write(os.path.join(both_md, "AGENTS.md"), "# existing agents version\n")
    write(os.path.join(both_loc, "AGENTS.md"), "# agents\n")
    write(os.path.join(both_loc, "CLAUDE.local.md"), "# claude local\n")
    write(os.path.join(both_loc, "AGENTS.local.md"), "# existing agents local\n")
    rc_c, out_c = run_cmd([sys.executable, os.path.join(root2, SCRIPT), "--migrate", "--all", "--apply"], root2, env2)
    check("conflict: exits 1 and refuses to clobber existing AGENTS.md or AGENTS.local.md",
          rc_c == 1 and "both-md" in out_c and "both-loc" in out_c
          and read(os.path.join(both_md, "AGENTS.md")) == "# existing agents version\n"
          and read(os.path.join(both_md, "CLAUDE.md")) == "# claude version\n"
          and read(os.path.join(both_loc, "AGENTS.local.md")) == "# existing agents local\n"
          and read(os.path.join(both_loc, "CLAUDE.local.md")) == "# claude local\n", (rc_c, out_c[-600:]))

    if sysutil.can_symlink():
        foreign = os.path.join(dev2, "foreign-link")
        add_project(root2, "foreign-link", foreign)
        sandbox.git(foreign, "init", "-q")
        write(os.path.join(foreign, "OTHER.md"), "# other\n")
        write(os.path.join(foreign, "CLAUDE.md"), "# claude\n")
        os.symlink("OTHER.md", os.path.join(foreign, "AGENTS.md"))
        rc_f, out_f = run_cmd([sys.executable, os.path.join(root2, SCRIPT), "--migrate", "--project", "foreign-link", "--apply"], root2, env2)
        check("conflict: foreign AGENTS.md symlink is refused and kept",
              rc_f == 1 and os.path.islink(os.path.join(foreign, "AGENTS.md"))
              and os.readlink(os.path.join(foreign, "AGENTS.md")) == "OTHER.md", (rc_f, out_f[-400:]))

    # --- 3. Fresh project via normal sync_system_doc.py: creates real AGENTS.md, no CLAUDE.md, no symlink
    top3, root3, home3, dev3, env3 = make_world("fresh-sync")
    fresh = os.path.join(dev3, "fresh")
    add_project(root3, "fresh", fresh)
    sandbox.git(fresh, "init", "-q")
    rc_s, out_s = run_cmd([sys.executable, os.path.join(root3, SCRIPT), "--all", "--apply"], root3, env3)
    check("fresh normal sync creates real AGENTS.md and no CLAUDE.md",
          rc_s == 0 and os.path.isfile(os.path.join(fresh, "AGENTS.md"))
          and not os.path.islink(os.path.join(fresh, "AGENTS.md"))
          and not os.path.lexists(os.path.join(fresh, "CLAUDE.md")), (rc_s, out_s[-400:]))

    # --- 4. Uninstall strips pointer block from BOTH migrated AGENTS.md AND unmigrated CLAUDE.md
    top4, root4, home4, dev4, env4 = make_world("uninstall-both")
    mig = os.path.join(dev4, "migrated")
    unmig = os.path.join(dev4, "unmigrated")
    add_project(root4, "migrated", mig)
    add_project(root4, "unmigrated", unmig)
    sandbox.git(mig, "init", "-q")
    sandbox.git(unmig, "init", "-q")
    write(os.path.join(mig, "AGENTS.md"), "# migrated rules\n")
    rc_u0, out_u0 = run_cmd([sys.executable, os.path.join(root4, SCRIPT), "--migrate", "--project", "migrated", "--apply"], root4, env4)
    check("uninstall setup: migrated project synced",
          rc_u0 == 0 and "PLASMA-SYSTEM-POINTER" in (read(os.path.join(mig, "AGENTS.md")) or ""), (rc_u0, out_u0[-400:]))
    # Seed unmigrated CLAUDE.md holding the exact pointer block (copied from migrated AGENTS.md)
    mig_text = read(os.path.join(mig, "AGENTS.md")) or ""
    b_idx = mig_text.index("<!-- BEGIN PLASMA-SYSTEM-POINTER")
    e_idx = mig_text.index("<!-- END PLASMA-SYSTEM-POINTER -->") + len("<!-- END PLASMA-SYSTEM-POINTER -->")
    block = mig_text[b_idx:e_idx]
    write(os.path.join(unmig, "CLAUDE.md"), "# unmigrated rules\n\n" + block + "\n")
    rc_u, out_u = run_cmd([sys.executable, os.path.join(root4, "bin", "plasma"), "uninstall", "--apply"], root4, env4)
    mig_after = read(os.path.join(mig, "AGENTS.md")) or ""
    unmig_after = read(os.path.join(unmig, "CLAUDE.md")) or ""
    check("uninstall removes pointer block from migrated AGENTS.md while keeping user text and includes",
          rc_u == 0 and "PLASMA-SYSTEM-POINTER" not in mig_after and "# migrated rules" in mig_after
          and INCLUDE_CLAUDE in mig_after and INCLUDE_AGY in mig_after, (rc_u, mig_after, out_u[-500:]))
    check("uninstall removes pointer block from unmigrated CLAUDE.md while keeping user text",
          "PLASMA-SYSTEM-POINTER" not in unmig_after and unmig_after == "# unmigrated rules\n", (unmig_after, out_u[-500:]))

    # --- 5. A checkout with core.symlinks=false holds a symlink git tracks as a plain file, and `git add` keeps the link's mode: the
    # pointer written into it was committed as a link whose target is the whole document. plasma writes nothing there and names the
    # repair, which is run here as printed. With core.symlinks=true git records the real file, so plasma writes it (the control).
    top5, root5, home5, dev5, env5 = make_world("tracked-link")

    def symlinks(value):  # above every config file, so neither this machine nor what `git init` wrote decides
        return dict(env5, GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.symlinks", GIT_CONFIG_VALUE_0=value)

    def git5(path, *args):
        return run_cmd(["git", "-C", path] + list(args), path, symlinks("false"))

    def sync5(name, value, *args):
        return run_cmd([sys.executable, os.path.join(root5, SCRIPT), "--project", name, "--apply"] + list(args), root5, symlinks(value))

    def tracked_link(name, committed, on_disk, staged=None, ignored=False):
        path = os.path.join(dev5, name)
        agents = os.path.join(path, "AGENTS.md")
        add_project(root5, name, path)
        sandbox.git(path, "init", "-q")
        write(agents, committed)
        blob = sandbox.git(path, "hash-object", "-w", "AGENTS.md").strip()
        sandbox.git(path, "update-index", "--add", "--cacheinfo", "120000,%s,AGENTS.md" % blob)
        sandbox.git(path, "commit", "-q", "-m", "a tracked link")
        if staged:
            write(agents, staged)
            git5(path, "add", "AGENTS.md")
        os.remove(agents)
        if on_disk is not None:
            write(agents, on_disk)
        write(os.path.join(path, "CLAUDE.md"), "# claude\n")
        if ignored:
            write(os.path.join(path, ".gitignore"), "AGENTS.md\n")
        return path

    # The git commands are read from the message. Red on dda5a19a, whose repair for the last three was `git rm AGENTS.md` and a migration:
    # "error: the following file has local modifications" for a stand-in an editor had ended with a newline.
    doc = "# rules\n"
    for name, committed, on_disk, staged in (("document", doc, doc, None), ("document-staged", doc, doc, "# rules, staged\n"),
                                             ("stand-in", "CLAUDE.md", "CLAUDE.md\n", None), ("missing", doc, None, None),
                                             ("missing-staged", "CLAUDE.md", None, doc), ("ignored", doc, doc, None)):
        path = tracked_link(name, committed, on_disk, staged, ignored=name == "ignored")
        agents = os.path.join(path, "AGENTS.md")
        for args, want_rc in (((), 0), (("--migrate",), 1)):
            rc, out = sync5(name, "false", *args)
            check("tracked link, %s%s: AGENTS.md and CLAUDE.md left alone, the reason said" % (name, " --migrate" if args else ""),
                  rc == want_rc and read(agents) == on_disk and read(os.path.join(path, "CLAUDE.md")) == "# claude\n"
                  and "git tracks it as a symlink" in out, (rc, out[-500:]))
        printed = re.findall("`git ([^`]+)`", out)
        if on_disk != doc:  # the step the message leaves to the reader
            write(agents, doc)
        steps = [git5(path, *c.split()) for c in printed]
        repaired = read(agents)
        steps += [sync5(name, "false"), git5(path, "add", "AGENTS.md")]
        mode = git5(path, "ls-files", "-s", "--", "AGENTS.md")[1]
        check("tracked link, %s: the printed repair makes it a real file, keeps its text, and the sync writes it" % name,
              len(printed) == 2 and all(rc == 0 for rc, _ in steps) and repaired == doc and mode.startswith("100644 ")
              and (read(agents) or "").startswith(doc) and "PLASMA-SYSTEM-POINTER" in read(agents), (printed, mode, repaired, steps))
    path = tracked_link("links-on", doc, doc)
    rc, out = sync5("links-on", "true")
    check("tracked link with core.symlinks=true: the real file that replaced it gets the pointer",
          rc == 0 and "PLASMA-SYSTEM-POINTER" in (read(os.path.join(path, "AGENTS.md")) or ""), (rc, out[-400:]))

    print("%d checks, %d failed" % (n_checks[0], len(failures)))
    sandbox.cleanup(bool(failures))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
