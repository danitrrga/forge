#!/usr/bin/env python3
"""forge's repo kit: CI, git hooks, Dependabot and the PR template, copied into a repo once.

A scaffold, not an update channel (the owner's decision on what a kit propagates): it is run when a project is created, and from then on the project owns every file it wrote.
Nothing records which kit a repo took and nothing brings a later kit change to it.

  kit.py init --into DIR --runtime node|python [--with ADDON]    a new repo: the kit, a minimal project (when the
                                                   repo has none), its first commit, the hook
  kit.py render --into DIR --runtime node|python [--with ADDON]  the working tree's kit into DIR (a git repo)
        [--package-manager npm]                    node's variant with npm (one package-lock.json) instead of
                                                   pnpm; it has no skeleton, so `init` refuses it and `render` is its way in
  kit.py deps                                      install the packages the design-tokens add-on's own test runs against

An add-on (--with, repeatable) is an optional set of files a project opts into, under addons/NAME/
of the design plugin (~/.forge/plugins/design/addons/, a repository of its own) and published at the
same relative path: design-tokens is the design-token lint (ESLint, Tailwind
v4). `render` and `init` refuse a path the repo already has (a file, a
dangling symlink, a directory), naming it, and write nothing. design-tokens also adds a design-lint
job to ci.yml, inside the needs of "All checks" (addons/design-tokens/ci/, spliced in by
add_ci_jobs). Without --with nothing here differs from a kit with no add-ons.

The design, and why each file is what it is, is docs/repo-template-design.md."""
import argparse
import hashlib
import io
import os
import re
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile

KIT = os.path.dirname(os.path.realpath(__file__))
FORGE = os.path.dirname(KIT)
FILES = os.path.join(KIT, "files")
sys.path.insert(0, FORGE)
from forge import lib  # noqa: E402  (NOT_RUN)
# The add-ons live in the design plugin, a repository of its own cloned into the machine's plugins/ (`forge plugin add`).
ADDONS_DIR = lib.machine_dir("plugins", "design", "addons")
TOKEN = "__DEFAULT_BRANCH__"
BRANCH_OK = re.compile(r"[A-Za-z0-9._/-]+\Z")
# Add-ons a project may opt into with --with, one directory each under addons/.
ADDONS = ("design-tokens",)
# The runtimes an add-on works with. design-tokens' design-lint job runs `pnpm install
# --frozen-lockfile` and ESLint over the project's own package.json and eslint config, which a python
# repo has none of: rendered there the job could never go green, so the combination is refused.
ADDON_RUNTIMES = {"design-tokens": ("node",)}
# The variants an add-on works with, when the runtime alone does not say: the design-lint job's
# `pnpm install --frozen-lockfile` has no lockfile to read in a node-npm repo.
ADDON_VARIANTS = {"design-tokens": ("node-pnpm",)}
# Directories under an add-on that are forge's own and never published into a repo: a package.json
# there would land at the project's root. `ci` holds the job the add-on adds to ci.yml.
ADDON_FORGE_ONLY = {"design-tokens": ("lint-deps", "ci")}
# The ci.yml the kit renders, and the job each add-on adds to it: addons/NAME/ci/JOB.yml is spliced
# in before `all-checks` and JOB joins its `needs`, so the one required check covers it. Without
# the add-on ci.yml is the kit's text, byte for byte.
CI = ".github/workflows/ci.yml"
ADDON_CI_JOBS = {"design-tokens": "design-lint"}
# What the add-on's own test links its toy repo's node_modules to: lint-deps' packages, installed
# by pnpm at the lockfile's versions into a forge-owned cache, so forge depends on no project.
LINT_DEPS = os.path.join(ADDONS_DIR, "design-tokens", "lint-deps")
LINT_NEEDED = ("eslint", "eslint-plugin-tailwindcss", "tailwindcss")
REGISTRY = ("registry.npmjs.org", 443)
# The exit code of a run that could not happen (no pnpm, no registry): `forge test` shows a WARN.
NOT_RUN = lib.NOT_RUN
LEFTHOOK_INSTALL = ["mise", "x", "lefthook@2.1.17", "--", "lefthook", "install"]
# What `init` adds so the first CI run has a project to test: skeleton/<variant>/, written once into
# the first commit and never again (it is not under files/, so render never sees it). Without
# it checks.yml's `uv sync --locked` / `pnpm run test` fail on a repo with no project file (found
# by a live test). A job that skips itself ends green, which non-negotiable 7 forbids,
# so the project is written instead. Skipped when the repo already holds the file named here.
SKELETON = os.path.join(KIT, "skeleton")
SKELETON_GUARD = {"python-uv": "pyproject.toml", "node-pnpm": "package.json"}
GITIGNORE = ".gitignore"
# The package manager each runtime uses; together they name the variant directory under files/.
PACKAGE_MANAGER = {"node": "pnpm", "python": "uv"}

# Where each copied file came from: published path under files/ -> (the source project's path, the last
# commit of it that changed the file). Every one was read at one commit of that project with `git show`,
# with its owner's permission to copy its code once for everything.
ORIGIN = {
    "common/lefthook.yml": ("lefthook.yml", "012ab3cc"),
    "common/.github/workflows/ci.yml": (".github/workflows/ci.yml", "a64b8c98"),
    "common/.github/zizmor.yml": (".github/zizmor.yml", "82c4f978"),
    "common/.github/PULL_REQUEST_TEMPLATE.md": (".github/PULL_REQUEST_TEMPLATE.md", "83c2d0e5"),
    "common/.github/ISSUE_TEMPLATE/ticket.yml": (".github/ISSUE_TEMPLATE/ticket.yml", "56d0029e"),
    "node-pnpm/.github/dependabot.yml": (".github/dependabot.yml", "caaa062c"),
    "python-uv/.github/dependabot.yml": (".github/dependabot.yml", "caaa062c"),
    "node-pnpm/pnpm-workspace.yaml": ("pnpm-workspace.yaml", "a64b8c98"),
    # The pnpm entry's shape and grouping, with the pnpm-only comment replaced.
    "node-npm/.github/dependabot.yml": (".github/dependabot.yml", "caaa062c"),
}
# Written for the kit, from no file of the source project.
FORGE_AUTHORED = {
    "node-npm/.github/workflows/checks.yml",
    "node-pnpm/.github/workflows/checks.yml",
    "python-uv/.github/workflows/checks.yml",
    "python-uv/uv.toml",
}

# Where each add-on file came from: add-on -> published path -> (the source project's path, the last
# commit of it that changed the file), read with its owner's permission to copy its code once for
# everything. rules.mjs joins two files of it, trimmed to three of their rules; the two tests keep
# the cases of those rules, the phantom test reading its token from the CSS (the source wrote one).
ADDON_ORIGIN = {
    "design-tokens": {
        "tools/design-lint/rules.mjs": ("apps/web/tools/design-rules.mjs + eslint-plugin-design.mjs", "9b83d280"),
        "tools/design-lint/rules.test.mjs": ("apps/web/tools/eslint-plugin-design.test.mjs", "9b83d280"),
        "tools/design-lint/phantom.test.mjs": ("apps/web/tools/phantom-class.test.mjs", "574fecb1"),
        "tools/design-lint/config.mjs": ("apps/web/eslint.config.mjs (the phantom-class block)", "620f5d87"),
    },
}
ADDON_AUTHORED = {"design-tokens": {"tools/design-lint/inspect.mjs"}}


def check_addon_runtimes(runtime, addons):
    """Exit when an add-on does not work with `runtime`, before anything is written."""
    bad = sorted(a for a in set(addons) if runtime not in ADDON_RUNTIMES.get(a, (runtime,)))
    if bad:
        sys.exit("%s needs --runtime %s (its design-lint job runs pnpm and ESLint over the project's own "
                 "package.json and eslint config); a %s repo cannot take it -- drop --with %s -- nothing written"
                 % (", ".join(bad), "|".join(ADDON_RUNTIMES[bad[0]]), runtime, bad[0]))


def variants():
    """The variant directories under files/, apart from common: what --runtime and --package-manager choose from."""
    return sorted(d for d in os.listdir(FILES) if d != "common" and os.path.isdir(os.path.join(FILES, d)))


def variant(runtime, package_manager=None):
    """The variant directory's name, or exit naming the valid ones when files/ has none for that pair."""
    name = "%s-%s" % (runtime, package_manager or PACKAGE_MANAGER[runtime])
    if name not in variants():
        sys.exit("no variant %s in repo-kit/files; valid: %s" % (name, ", ".join(variants())))
    return name


def check_addon_variant(var, addons):
    """Exit when an add-on does not work with variant `var`, before anything is written."""
    bad = sorted(a for a in set(addons) if var not in ADDON_VARIANTS.get(a, (var,)))
    if bad:
        sys.exit("%s needs the %s variant (its job runs pnpm); a %s repo cannot take it -- drop --with %s -- "
                 "nothing written" % (", ".join(bad), "|".join(ADDON_VARIANTS[bad[0]]), var, bad[0]))


def read_tree(root, prune=()):
    """{path relative to root: text} for every file under root, the top-level directories named in
    `prune` left out; {} when root is missing."""
    out = {}
    for d, dirs, names in os.walk(root):
        if d == root:
            dirs[:] = [x for x in dirs if x not in prune]
        for n in names:
            p = os.path.join(d, n)
            with open(p, encoding="utf-8") as f:
                out[os.path.relpath(p, root).replace(os.sep, "/")] = f.read()
    return out


def render(files_dir, var, branch):
    """{published path: text} for files/common plus files/<var>, the default branch written in."""
    tree = {**read_tree(os.path.join(files_dir, "common")), **read_tree(os.path.join(files_dir, var))}
    return {rel: text.replace(TOKEN, branch) for rel, text in tree.items()}


def render_addons(addons_dir, names):
    """{published path: text} for each named add-on under addons_dir."""
    out = {}
    for name in names:
        out.update(read_tree(os.path.join(addons_dir, name), ADDON_FORGE_ONLY.get(name, ())))
    return out


def add_ci_jobs(kit_files, addons_dir, names):
    """kit_files with each named add-on's ci job spliced into ci.yml before `all-checks` and added
    to its `needs`. An add-on with no registered job adds none; a registered job whose file is
    missing is an exit naming it (the skip served only the removed `pr` path, which read the add-on
    directory of an older forge commit); a ci.yml with no all-checks needs list to join is an exit,
    never a job outside the aggregate."""
    jobs = []
    for name in names:
        job = ADDON_CI_JOBS.get(name)
        if not job:
            continue
        src = os.path.join(addons_dir, name, "ci", "%s.yml" % job)
        if not os.path.isfile(src):
            sys.exit("add-on %s has no ci job file %s -- nothing written" % (name, src))
        with open(src, encoding="utf-8") as f:
            jobs.append((job, f.read().rstrip("\n")))
    if not jobs:
        return kit_files
    head, sep, tail = kit_files[CI].partition("\n  all-checks:\n")
    needs = re.search(r"^    needs: \[([^\]\n]*)\]$", tail, re.M)
    if not sep or not needs:
        sys.exit("%s has no all-checks job with a `needs: [...]` list for %s to join -- nothing written"
                 % (CI, ", ".join(j for j, _ in jobs)))
    joined = ", ".join([needs.group(1)] + [j for j, _ in jobs])
    tail = tail[:needs.start()] + "    needs: [%s]" % joined + tail[needs.end():]
    return {**kit_files, CI: head + "\n\n" + "\n\n".join(t for _, t in jobs) + "\n" + sep + tail}


def with_addons(kit_files, added):
    """kit_files plus the add-on files, refusing a path both hold: a silent overwrite would be a
    file the kit no longer writes."""
    clash = sorted(set(kit_files) & set(added))
    if clash:
        sys.exit("an add-on file is also a kit file: %s -- nothing written" % ", ".join(clash))
    return {**kit_files, **added}


def render_kit(files_dir, addons_dir, var, branch, addons):
    """The kit with these add-ons: the kit's files, each add-on's ci job spliced into ci.yml, and the
    add-on files. What render and init write. An add-on named twice is one: its job would be a
    duplicate key in ci.yml and in the `needs` of all-checks."""
    addons = list(dict.fromkeys(addons))
    return with_addons(add_ci_jobs(render(files_dir, var, branch), addons_dir, addons),
                       render_addons(addons_dir, addons))


def forge_git(*args, text=True):
    """git over the engine's history, which holds this kit (repo-kit/ is an engine file: the data history of an installed
    checkout, `.forge-data.git`, does not)."""
    return subprocess.run(["git", "-C", FORGE] + list(args), capture_output=True, text=text)


def render_at(sha, var, branch, addons=()):
    """render() of repo-kit/files as forge commit `sha` holds it, so what init commits is what its
    subject names, whatever the working tree holds: the repo holds no other record of which kit it
    took. Each add-on's directory comes from ADDONS_DIR, the design plugin's folder as it is: the
    plugin is a repository of its own, outside forge's histories."""
    paths = ["repo-kit/files"]
    r = forge_git("archive", sha, *paths, text=False)
    if r.returncode:
        sys.exit("git archive %s %s: exit %d: %s" % (sha, " ".join(paths), r.returncode, r.stderr.decode().strip()))
    with tempfile.TemporaryDirectory(prefix="repo-kit-") as tmp:
        with tarfile.open(fileobj=io.BytesIO(r.stdout)) as t:
            t.extractall(tmp, filter="data")
        return render_kit(os.path.join(tmp, "repo-kit", "files"), ADDONS_DIR, var, branch, addons)


def addon_note(addons):
    """What a project does after an add-on is rendered, or None."""
    notes = []
    if "design-tokens" in addons:
        notes.append("design-tokens: import { designTokens } from tools/design-lint/config.mjs in the project's "
                     "eslint.config, set tokenCss and sourceGlobs there, then run node --test tools/design-lint/. "
                     "What the code already gets wrong is recorded once with eslint --suppress-all (ESLint 9.24+, "
                     "errors only) and committed as eslint-suppressions.json: a file then fails only if it gains one. "
                     "ci.yml now has a design-lint job inside All checks, red until that wiring is merged")
    return "\n".join(notes) or None


def skeleton(var, into):
    """{path: text} of the minimal project `init` writes for variant `var` into `into`, or {} when
    `into` already has its own project file: a repo with code is never given a second project."""
    root = os.path.join(SKELETON, var)
    if not os.path.isdir(root) or os.path.lexists(os.path.join(into, SKELETON_GUARD[var])):
        return {}
    out = read_tree(root)
    out.pop(GITIGNORE, None)  # init merges it with the repo's own, whatever the repo holds: gitignore()
    return out


def gitignore(var, into):
    """The .gitignore `init` commits for variant `var`, or None when `into`'s own already covers every
    line of skeleton/<var>/.gitignore. Without one, `git add -A` in init's first commit would take a
    `uv sync`'s .venv or a `pnpm install`'s node_modules. It is merged, never overwritten: the repo's
    text stays as it is and only the lines it lacks (a line spelled with or without its slash counts
    as there) are appended. Unlike the skeleton it is written for a repo that has its own project too."""
    with open(os.path.join(SKELETON, var, GITIGNORE), encoding="utf-8") as f:
        mine = f.read()
    path = os.path.join(into, GITIGNORE)
    if not os.path.lexists(path):
        return mine
    # Read before init writes anything: a .gitignore that is not a plain UTF-8 file is an exit with
    # nothing written, never a kit half in place. A symlink is refused as well: the merge would be
    # written through it, into a file the repo does not own.
    if os.path.islink(path) or not os.path.isfile(path):
        sys.exit("%s is %s, not a regular file: init merges into it, so make it one or remove it -- nothing written"
                 % (path, "a symlink" if os.path.islink(path) else "not a file"))
    try:
        with open(path, encoding="utf-8") as f:
            have = f.read()
    except (OSError, UnicodeDecodeError) as e:
        sys.exit("%s cannot be read as UTF-8 text (%s): fix or remove it -- nothing written" % (path, e))
    held = {x.strip().strip("/") for x in have.splitlines()}
    # The skeleton's comment line goes with the patterns it introduces, and only when one is added.
    add, pending = [], []
    for line in mine.splitlines():
        if line.startswith("#"):
            pending.append(line)
        elif line.strip() and line.strip().strip("/") not in held:
            add += pending + [line]
            pending = []
        else:
            pending = []
    if not add:
        return None
    return have + ("" if have.endswith("\n") or not have else "\n") + "\n".join(add) + "\n"


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:  # LF on every platform: the kit's files are rendered text
        f.write(text)


def write_tree(into, rendered):
    """Write every rendered file into `into`, or none when one of them is already there or when a
    directory above one is something else (a file, a dangling symlink, a symlink that could lead
    out of the repo): lexists on a leaf is False below those, and makedirs then failed half way."""
    there = sorted(rel for rel in rendered if os.path.lexists(os.path.join(into, rel)))
    if there:
        sys.exit("%s already has %s -- nothing written" % (into, ", ".join(there)))
    blocked = set()
    for rel in rendered:
        parts = rel.split("/")
        for i in range(1, len(parts)):
            above = os.path.join(into, *parts[:i])
            if os.path.islink(above) or (os.path.lexists(above) and not os.path.isdir(above)):
                blocked.add("/".join(parts[:i]))
                break
    if blocked:
        sys.exit("%s has %s where the kit needs a directory: move or remove it (a symlink is refused "
                 "too: nothing is written through one) -- nothing written" % (into, ", ".join(sorted(blocked))))
    for rel, text in sorted(rendered.items()):
        put(os.path.join(into, rel), text)


def git(cwd, *args, check=True):
    r = subprocess.run(["git", "-C", cwd] + list(args), capture_output=True, text=True)
    if check and r.returncode:
        sys.exit("git %s in %s: exit %d: %s" % (" ".join(args), cwd, r.returncode, r.stderr.strip()))
    return r


def default_branch(into, given):
    """The branch git init left in `into`, read and never typed in: a hook rule naming `main` in a
    `master` repo let the commit through (the lefthook control of the design). A `given` value
    that differs is refused."""
    if not os.path.isdir(into):
        sys.exit("%s is not a directory" % into)
    # The repo's own top level, never a subdirectory of some other repo: init commits there.
    top = git(into, "rev-parse", "--show-toplevel", check=False).stdout.strip()
    if not top or os.path.realpath(top) != os.path.realpath(into):
        sys.exit("%s is not the top of a git repo -- run git init there first" % into)
    r = git(into, "symbolic-ref", "--short", "HEAD", check=False)
    if r.returncode:
        sys.exit("%s: cannot read the default branch (%s)" % (into, r.stderr.strip() or "detached HEAD"))
    branch = r.stdout.strip()
    # Refused, not quoted: the name goes into ci.yml's `branches: [...]` flow list (a `]` or `,` breaks
    # or splits it) and into a shell `echo "..."` in lefthook.yml, and one pattern covers both.
    if not BRANCH_OK.match(branch):
        sys.exit("%s is on the branch %r, which the kit's ci.yml and lefthook.yml cannot carry (only letters, "
                 "digits and . _ / - are allowed): rename it with git branch -m -- nothing written" % (into, branch))
    if given is not None and given != branch:
        sys.exit("--default-branch %s, but %s is on %s -- nothing written" % (given, into, branch))
    return branch


def cmd_render(a):
    check_addon_runtimes(a.runtime, a.addons)
    branch = default_branch(a.into, a.default_branch)
    var = variant(a.runtime, a.package_manager)
    check_addon_variant(var, a.addons)
    write_tree(a.into, render_kit(FILES, ADDONS_DIR, var, branch, a.addons))
    print("rendered the %s kit into %s (default branch %s)" % (a.runtime, a.into, branch))
    note = addon_note(a.addons)
    if note:
        print(note)


def cmd_init(a):
    """Render the kit at forge HEAD, make the repo's first commit, then install the hook. The
    order is the point: the hook refuses commits to the default branch, so the first commit has
    to land before the hook exists."""
    check_addon_runtimes(a.runtime, a.addons)
    branch = default_branch(a.into, a.default_branch)
    if git(a.into, "rev-parse", "--verify", "-q", "HEAD", check=False).returncode == 0:
        sys.exit("%s already has commits -- init makes a repo's first commit; nothing written" % a.into)
    # The first commit needs an author and a committer: without them it failed after the kit was
    # staged, and every rerun then refused over the files already there.
    for who in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
        if git(a.into, "var", who, check=False).returncode:
            sys.exit("git has no identity for %s: set one with git config user.name and git config user.email "
                     "(add --global for every repo), then rerun -- nothing written" % a.into)
    var = variant(a.runtime, a.package_manager)
    if var not in SKELETON_GUARD:
        sys.exit("init writes a project skeleton and a .gitignore, and %s has none: use render --into %s --runtime %s "
                 "--package-manager %s on a repo that has its own project -- nothing written"
                 % (var, a.into, a.runtime, var.split("-", 1)[1]))
    r = forge_git("rev-parse", "HEAD")
    if r.returncode:
        sys.exit("git rev-parse HEAD in %s: exit %d: %s" % (FORGE, r.returncode, r.stderr.strip()))
    sha = r.stdout.strip()
    rendered = render_at(sha, var, branch, addons=a.addons)
    project = skeleton(var, a.into)
    clash = sorted(set(project) & set(rendered))
    if clash:
        sys.exit("a skeleton file is also a kit file: %s -- nothing written" % ", ".join(clash))
    ignore = gitignore(var, a.into)  # read and checked before write_tree writes anything
    write_tree(a.into, {**rendered, **project})
    if ignore is not None:
        put(os.path.join(a.into, GITIGNORE), ignore)
    git(a.into, "add", "-A")
    git(a.into, "commit", "-q", "-m", "chore: initial commit with forge repo kit %s" % sha[:12])
    try:
        r = subprocess.run(LEFTHOOK_INSTALL, cwd=a.into, capture_output=True, text=True)
    except FileNotFoundError:
        sys.exit("first commit made, but mise not found: run %s in %s" % (" ".join(LEFTHOOK_INSTALL), a.into))
    if r.returncode:
        sys.exit("first commit made, but %s exited %d: %s" % (" ".join(LEFTHOOK_INSTALL), r.returncode,
                                                             (r.stdout + r.stderr).strip()))
    print("%s: forge repo kit %s (%s), first commit on %s, lefthook installed"
          % (a.into, sha[:12], a.runtime, branch))
    print("project skeleton: %s" % (("wrote %s, so the first CI run has something to test; replace them"
                                     % ", ".join(sorted(project))) if project else
                                    "none, %s is already there" % SKELETON_GUARD[var]))
    note = addon_note(a.addons)
    if note:
        print(note)
    return 0


def lint_cache():
    return os.environ.get("FORGE_DESIGN_LINT_CACHE") or os.path.join(os.path.expanduser("~"), ".cache", "forge", "design-lint")


def registry_reachable():
    try:
        socket.create_connection(REGISTRY, timeout=5).close()
        return True
    except OSError:
        return False


def lint_modules(cache=None, find=shutil.which, reachable=registry_reachable):
    """(the node_modules the add-on's test links to, None), or (None, (code, why)). One entry per
    lockfile hash under the cache, built beside it and renamed in, so a half install is never an
    entry. No pnpm or no registry is (NOT_RUN, why): the test could not run. A reachable registry
    and an install that fails is (1, pnpm's message): a broken lockfile must not hide as a WARN."""
    cache = cache or lint_cache()
    lock = os.path.join(LINT_DEPS, "pnpm-lock.yaml")
    if not os.path.isfile(lock):  # the design plugin is the user's own folder (plugins/design), not part of every checkout
        return None, (NOT_RUN, "%s is not in this checkout" % lock)
    with open(lock, "rb") as f:
        key = hashlib.sha256(f.read()).hexdigest()[:12]
    entry = os.path.join(cache, key)
    modules = os.path.join(entry, "node_modules")
    if all(os.path.isdir(os.path.join(modules, n)) for n in LINT_NEEDED):
        return modules, None
    pnpm = find("pnpm")
    if not pnpm:
        return None, (NOT_RUN, "pnpm is not on PATH")
    if not reachable():
        return None, (NOT_RUN, "%s cannot be reached" % REGISTRY[0])
    stage = entry + ".partial"
    shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(stage)
    for n in ("package.json", "pnpm-lock.yaml"):
        shutil.copy(os.path.join(LINT_DEPS, n), stage)
    # pnpm's own store, metadata cache and state inside the cache: nothing lands in the user's.
    e = dict(os.environ, npm_config_cache_dir=os.path.join(cache, "pnpm-cache"),
             npm_config_state_dir=os.path.join(cache, "pnpm-state"), npm_config_update_notifier="false")
    try:
        r = subprocess.run([pnpm, "install", "--frozen-lockfile", "--ignore-scripts", "--store-dir",
                            os.path.join(cache, "store")], cwd=stage, env=e, capture_output=True, text=True, timeout=900)
    except subprocess.TimeoutExpired:
        shutil.rmtree(stage, ignore_errors=True)
        return None, (1, "pnpm install timed out after 900 s")
    if r.returncode:
        shutil.rmtree(stage, ignore_errors=True)
        return None, (1, "pnpm install: exit %d: %s" % (r.returncode, (r.stderr or r.stdout).strip()))
    shutil.rmtree(entry, ignore_errors=True)
    os.rename(stage, entry)
    return modules, None


def cmd_deps(a):
    """Print the node_modules directory, installing it first when the cache lacks it."""
    modules, bad = lint_modules()
    if bad:
        print("NOT RUN: %s" % bad[1] if bad[0] == NOT_RUN else "FAIL: %s" % bad[1])
        return bad[0]
    print(modules)
    return 0


def parser():
    p = argparse.ArgumentParser(prog="kit.py", description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, fn, what in (("init", cmd_init, "a new repo: the kit at forge HEAD, its first commit, the hook"),
                           ("render", cmd_render, "the working tree's kit into a git repo, no commit")):
        r = sub.add_parser(name, help=what)
        r.add_argument("--into", required=True, help="the target repo")
        r.add_argument("--runtime", required=True, choices=sorted(PACKAGE_MANAGER))
        r.add_argument("--default-branch", help="refused unless it is the branch the repo is on")
        r.add_argument("--package-manager", help="npm for node (default pnpm), uv for python; any other pair is refused, naming the valid variants")
        r.add_argument("--with", dest="addons", action="append", default=[], choices=ADDONS,
                       help="an optional add-on, repeatable")
        r.set_defaults(fn=fn)
    sub.add_parser("deps", help="the design-tokens add-on's test packages, installed into forge's cache").set_defaults(fn=cmd_deps)
    return p


def main(argv=None):
    a = parser().parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
