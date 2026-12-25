#!/usr/bin/env python3
"""The repo kit (docs/repo-template-design.md, Tests): what it renders, for both runtimes on both
default branches.

Every repo here is a temp dir under TMPDIR, made by git with the GIT_* variables cleared and no
user or system config; the real HOME stays, because mise keeps its installed tools there.

Render fixture: kit.py render into `git init -b main` and `git init -b master` repos for node and
python (four fixtures). No __DEFAULT_BRANCH__ survives; the branch is lefthook's only.ref and
ci.yml's push.branches; every Dependabot entry waits 3 days; pnpm's minimumReleaseAge is 4320 or
uv's exclude-newer "3 days"; "All checks" needs every other job; every file under files/ has an
ORIGIN entry or is plasma-authored. Its controls:
- `--default-branch main` into a master repo is refused: "--default-branch main, but <dir> is on
  master -- nothing written";
- a planted token fails: "stray __DEFAULT_BRANCH__ in .github/dependabot.yml";
- a Dependabot entry without its cooldown fails: "dependabot entry npm: cooldown None, want
  default-days 3". zizmor 1.30.1 under the kit's own zizmor.yml passes that same file ("No
  findings to report"), so this is the check that catches it, for the kit's files;
- an aggregate that leaves a job out fails: "all-checks needs ['gitleaks', 'project'], the other
  jobs are ['gitleaks', 'project', 'workflow-security']";
- a file under files/ with no ORIGIN entry fails: "common/planted.txt has no ORIGIN entry and is
  not plasma-authored".
Seen failing first, before files/ existed: "render node into main: exit 1: no variant
node-pnpm in repo-kit/files", for each of the four fixtures.

actionlint 1.7.12 (with shellcheck 0.11.0, as CI's image has it) and offline zizmor 1.30.1 under
the kit's zizmor.yml exit 0 on each fixture. Seen failing first on ci.yml's `uses: ./...` call:
"zizmor on node/main: exit 12: help[self-repository]: use GitHub's dedicated self-repository
syntax"; and on the `$/...` form zizmor asks for, actionlint 1.7.12: "reusable workflow call
"$/.github/workflows/checks.yml" at "uses" is not following the format ...". Hence the inline
ignore in ci.yml. Its controls: a planted `actions/checkout@v4` must give error[unpinned-uses],
and a planted `${{ github.event.pull_request.title }}` in a run: error[template-injection].

Lefthook toy: the rendered hook, installed after the first commit, refuses a commit on master
("Direct commits to master are blocked. Commit on a branch and open a PR."), lets one through on a
feature branch with gitleaks' "no leaks found", and refuses a staged random token ("leaks found:
1"). Seen failing first with the rule hardcoded to main: "lefthook: a commit on master: exit 0,
want 1 ...: block direct commits to master (skip) by condition", which stays as the control.
On Windows too, where the job's `echo "..." && exit 1` lost its quotes and passed. Seen failing first there: "lefthook: a commit
on master: exit 0, want 1 with 'Direct commits to master are blocked. ...': ... block direct commits to master > Direct".

init: into a fresh `git init -b main` repo, one commit "chore: initial commit with plasma repo kit
<sha>" holding exactly the kit at plasma HEAD (extracted here with git archive, apart from kit.py's
own extraction) and the README that was there, no stamp file; then the hook refuses the next commit.
Controls: a second init is refused ("already has commits"), and so is init into a directory that
is not a repo or is a subdirectory of one. Seen failing first: "init: exit 2: ... invalid choice:
'init'"; without the top-level check, init into <repo>/sub exited 0 and "the enclosing repo was
written".

SKILL.md: every `kit.py <sub>` line names a subcommand and flags kit.py has, the init line every
flag kit.py requires and exactly its runtimes, and every runtime has a variant directory. Controls:
the init line without --runtime fails "SKILL.md's kit.py init line lacks --runtime, which kit.py
requires"; with --force, "SKILL.md passes --force to kit.py init, ..."; with <node|python|rust>,
"SKILL.md offers runtimes node|python|rust, kit.py init takes node|python". Seen failing first,
before step 4b: "SKILL.md names no kit.py init command"; and on a draft that said `kit.py pr`
before pr existed: "SKILL.md names kit.py pr, which kit.py does not have".

ci.yml's gitleaks job, its two `run:` scripts executed as the runner runs them (`bash -e`, BASE and
HEAD as a PR event gives them) in toy repos, with `docker` a stub that runs the local gitleaks
8.30.1 over a filesystem holding only what `-v` mounts (the same worlds also pass under the real
docker and the pinned image: run by hand). A PR must not choose the rules that scan its
own commits. Seen failing first, on the code that read the checkout's files (a review), each exit 0 where 1 is wanted: "ci gitleaks, a PR that allowlists its own token in
.gitleaks.toml: exit 0, want 1 with 'leaks found: 1': ... no leaks found"; the same for "a PR that
baselines its own token" and "a PR that lists its own token in .gitleaksignore". A first fix that
only passed --config, --baseline-path and --gitleaks-ignore-path left the .gitleaksignore case
red, and the real image agreed (exit 0, "no leaks found"): gitleaks also reads the ignore file
from the scanned directory, so the container gets the repo's .git and the base's files, never the
checkout. Controls: a clean PR passes ("no leaks found"); a PR that commits a token fails ("leaks
found: 1"); a base that itself allowlists secret.txt still lets a PR commit a token there; and the
full-history step, which reads the PR's own files on purpose, passes a PR that baselines a finding
already in the base and fails one that changes a config and baselines nothing.
An inline `gitleaks:allow` on the token's own line does not clear it: in the kit's ci.yml, in plasma's
own, in the rendered lefthook hook and in githooks/ci-local. Seen failing first: "ci gitleaks, a PR that
allows its own token inline: exit 0, want 1 with 'leaks found: 1': ... no leaks found" (and for plasma's
own ci.yml), "lefthook: a staged token with an inline allow: exit 0, want 1".
A file that git prints as binary is scanned too, in both ci.yml and githooks/ci-local. Seen failing first,
without --text: "ci gitleaks, a PR that hides its own token with a NUL byte, the kit's ci.yml: exit 0, want 1
with 'leaks found: 1': ... no leaks found" (the same for the other two), and "a PR that hides its own token
with a -diff attribute, githooks/ci-local: exit 0, want 1". Both ci.yml passed the attribute before --text:
`git log` reads .gitattributes from the checkout, which their container is not given.
Text typed while resolving a merge is scanned, in both ci.yml (new commits and full history) and ci-local. Seen failing first:
"ci gitleaks, a token typed while resolving a merge, the kit's ci.yml: exit 0, want 1 with 'leaks found: 2'" (the same for the
others). Control: a merge that brings an old token of the base stays clean, which `-m` and `--diff-merges=first-parent` failed
("leaks found: 1", in the merge commit).
A git that fails inside gitleaks fails the scan: gitleaks 8.30.1 prints git's error and exits 0. Seen failing first: "ci gitleaks, a
git that fails inside gitleaks, the kit's ci.yml: exit 0, want 1 with 'git failed'" (the same for the others).
A base that is no commit stops ci.yml's step before the scan. Seen failing first: "ci gitleaks, a base that is no commit, the kit's
ci.yml: exit 0, want 128 with 'Invalid revision range': commits in range:  (1111...".
The full history reads a file with a NUL byte. Seen failing first: "ci gitleaks, a token in a file with a NUL byte, full history, the
kit's ci.yml: exit 0, want 1 with 'leaks found: 1'". Control: it still reads every ref, not only the checked-out one.
githooks/ci-local scans with the base's rules, as both ci.yml do, over at least one commit.
plasma's own ci.yml runs the base's githooks/gitleaks.sh with the binary of the pinned image (DOCKER_FRONT stands in for docker), so it
reads messages and the files gitleaks skips by name too, and refuses a merge of three. Controls: with the script taken from the PR, "ci
gitleaks, a PR that brings its own scan, plasma's own ci.yml: exit 1, want 1 with 'leaks found: 1'"; with `set -e` left on, a clean PR
exits 1; gitleaks alone, by the same options, exits 0 on a token in a message or in a lock file.
Not covered, and not tested: a `pull_request` run uses the PR's own ci.yml, so a PR that also rewrites
this step is not bound by it; a base .gitleaks.toml that `extend`s a file in the repo no longer finds
it, since only .git is mounted.

"All checks" (test_aggregate, both ci.yml files): its script fails when a needed job failed, was
cancelled or was skipped, and passes when all succeeded. Seen failing first: "All checks with a job
that ended in skipped: exit 0, want 1". Control: an env that no longer reads 'failure' is reported.

Add-ons (--with, addons/NAME/): the registry names exactly the directories under addons/; every
add-on file has an ADDON_ORIGIN entry or is plasma-authored (control: a planted file); render --with
writes the add-on's files at their own paths and prints what to wire, and without the flag writes
none; an unknown add-on and a path both the kit and an add-on hold are refused. SKILL.md offers each
add-on after `--with`, and nothing kit.py lacks: with --with design-tokens swapped for --with nope,
"SKILL.md offers add-on nope, which kit.py does not have"; with it gone, "SKILL.md never offers add-on
design-tokens, which kit.py has".
The add-on's own files run in test_design_tokens.py.

The `backlog` add-on left the kit (test_backlog_gone): `--with backlog` is refused like any unknown
add-on. So did the `addon` subcommand, which with design-tokens could only refuse (test_addon_subcommand_gone).

The add-on's CI wiring (test_design_lint_job): with --with design-tokens ci.yml has a design-lint job
(name "Design lint", pinned by full sha like the other jobs, running `node --test tools/design-lint/`
and `pnpm exec eslint .`) and "All checks" needs it, so a failed design lint fails the one required
check; actionlint and zizmor pass on it. Without --with ci.yml is files/common's text byte for byte.
It reaches a repo through render and init. Seen failing first, with no job: "render --with
design-tokens: ci.yml has no design-lint job (jobs: ['all-checks', 'gitleaks', 'project',
'workflow-security'])". Controls: the job left out of
`needs` fails "which lacks design-lint: a phantom class would not fail it", an unpinned action
"design-lint step uses pnpm/action-setup@v6, not pinned by full sha", the eslint step gone "design-lint
runs no 'eslint'", and a render without the add-on "ci.yml has no design-lint job".

The add-on's test packages (`kit.py deps`, addons/design-tokens/lint-deps/, never published into a
repo): installed by pnpm at the lockfile's versions into a plasma-owned cache keyed by the lockfile's
hash, built beside the entry and renamed in, so a half install is never an entry. Offline (no pnpm,
or the registry not reachable) is NOT RUN, exit 77, which `plasma test` shows as a WARN; a reachable
registry with an install that fails is a FAIL. Seen failing first: "render --with design-tokens:
package.json published into the repo"; "lint-deps/package.json has no ADDON_ORIGIN entry and is not
plasma-authored"; "kit.py deps: exit 2, want 77 with 'NOT RUN'" (invalid choice: 'deps'); and
test_design_tokens.py under `unshare -rn` with an empty cache exit 0, because it linked the
frozen source project's node_modules."""
import argparse
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import string
import sys
import tomllib

try:
    import yaml
except ModuleNotFoundError:  # PyYAML is not part of the standard library: without it the suite cannot parse the kit's YAML, so nothing was looked at
    print("NOT RUN, NOT ARMED: PyYAML is not installed (pip install pyyaml), so no rendered YAML file was parsed")
    sys.exit(77)

KIT = os.path.dirname(os.path.realpath(__file__))
PLASMA = os.path.dirname(KIT)
sys.path.insert(0, os.path.join(PLASMA, "tests"))
sys.path.insert(0, KIT)
import sandbox  # noqa: E402
import kit  # noqa: E402

failures = []
not_run = []


def env():
    """The environment without GIT_* and with no user or system git config, an identity, no
    colour: what every git and tool call here runs with."""
    e = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    e.update(sandbox.GIT_ENV, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
             GIT_COMMITTER_EMAIL="t@t", NO_COLOR="1", PYTHONDONTWRITEBYTECODE="1")
    return e


def run(args, cwd=None):
    r = subprocess.run(args, cwd=cwd, env=env(), capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, re.sub(r"\x1b\[[0-9;]*m", "", r.stdout + r.stderr)


def repo(branch):
    d = sandbox.mkdtemp("kit-%s-" % branch)
    run(["git", "init", "-q", "-b", branch, d])
    return d


def kit_cli(*args):
    return run([sys.executable, os.path.join(KIT, "kit.py")] + list(args))


def load(d, rel):
    with open(os.path.join(d, rel), encoding="utf-8") as f:
        return f.read()


def check_render(d, runtime, branch):
    """Each way the rendered tree in d is wrong, as one message."""
    out = []
    for top, dirs, names in os.walk(d):
        dirs[:] = [x for x in dirs if x != ".git"]
        for n in names:
            rel = os.path.relpath(os.path.join(top, n), d)
            if kit.TOKEN in load(d, rel):
                out.append("stray %s in %s" % (kit.TOKEN, rel))
    hooks = yaml.safe_load(load(d, "lefthook.yml"))
    refs = [o["ref"] for j in hooks["pre-commit"]["jobs"] for o in j.get("only", [])]
    if refs != [branch]:
        out.append("lefthook only.ref %s, want [%r]" % (refs, branch))
    ci = yaml.safe_load(load(d, ".github/workflows/ci.yml"))
    on = ci.get("on", ci.get(True))  # YAML 1.1 reads a bare `on` key as True
    if on["push"]["branches"] != [branch]:
        out.append("ci.yml push.branches %s, want [%r]" % (on["push"]["branches"], branch))
    agg, others = ci["jobs"]["all-checks"], sorted(j for j in ci["jobs"] if j != "all-checks")
    if sorted(agg["needs"]) != others:
        out.append("all-checks needs %s, the other jobs are %s" % (sorted(agg["needs"]), others))
    for entry in yaml.safe_load(load(d, ".github/dependabot.yml"))["updates"]:
        if (entry.get("cooldown") or {}).get("default-days") != 3:
            out.append("dependabot entry %s: cooldown %s, want default-days 3"
                       % (entry["package-ecosystem"], entry.get("cooldown")))
    if runtime == "node":
        age = yaml.safe_load(load(d, "pnpm-workspace.yaml")).get("minimumReleaseAge")
        if age != 4320:
            out.append("pnpm-workspace.yaml minimumReleaseAge %r, want 4320" % age)
    elif runtime == "node-npm":
        if os.path.lexists(os.path.join(d, "pnpm-workspace.yaml")):
            out.append("pnpm-workspace.yaml in a node-npm repo")
    else:
        newer = tomllib.loads(load(d, "uv.toml")).get("exclude-newer")
        if newer != "3 days":
            out.append("uv.toml exclude-newer %r, want '3 days'" % newer)
    return out


def check_origin(files_dir):
    """Every file under files_dir has one record of where it came from, and every record a file."""
    out, seen = [], set()
    for top, _, names in os.walk(files_dir):
        for n in names:
            rel = os.path.relpath(os.path.join(top, n), files_dir)
            seen.add(rel)
            if (rel in kit.ORIGIN) == (rel in kit.PLASMA_AUTHORED):
                out.append("%s has %s" % (rel, "both an ORIGIN entry and the plasma-authored mark"
                           if rel in kit.ORIGIN else "no ORIGIN entry and is not plasma-authored"))
    for rel in sorted((set(kit.ORIGIN) | kit.PLASMA_AUTHORED) - seen):
        out.append("%s is recorded but is not under files/" % rel)
    return out


def expect(label, msgs, needle):
    """A control: the check must have failed, naming `needle`."""
    if not any(needle in m for m in msgs):
        failures.append("control %s: the check did not fail naming %r (it said %s)" % (label, needle, msgs))


def test_render():
    fixtures = {}
    for runtime in ("node", "python"):
        for branch in ("main", "master"):
            d = repo(branch)
            rc, out = kit_cli("render", "--into", d, "--runtime", runtime)
            if rc:
                failures.append("render %s into %s: exit %d: %s" % (runtime, branch, rc, out.strip()))
                continue
            failures.extend("%s/%s: %s" % (runtime, branch, m) for m in check_render(d, runtime, branch))
            fixtures[runtime, branch] = d
    failures.extend(check_origin(kit.FILES))

    d = repo("master")
    rc, out = kit_cli("render", "--into", d, "--runtime", "node", "--default-branch", "main")
    if rc == 0 or "--default-branch main, but %s is on master -- nothing written" % d not in out:
        failures.append("control --default-branch: exit %d: %s" % (rc, out.strip()))
    elif os.listdir(d) != [".git"]:
        failures.append("control --default-branch: refused, but wrote %s" % sorted(os.listdir(d)))
    if ("node", "master") not in fixtures:
        return fixtures
    src = fixtures["node", "master"]

    def planted(edit):
        d = sandbox.mkdtemp("kit-plant-")
        shutil.copytree(src, d, dirs_exist_ok=True)
        edit(d)
        return check_render(d, "node", "master")

    def append(rel, text):
        def edit(d):
            with open(os.path.join(d, rel), "a", encoding="utf-8") as f:
                f.write(text)
        return edit

    def yaml_edit(rel, fn):
        def edit(d):
            doc = yaml.safe_load(load(d, rel))
            fn(doc)
            with open(os.path.join(d, rel), "w", encoding="utf-8") as f:
                yaml.safe_dump(doc, f)
        return edit

    expect("stray token", planted(append(".github/dependabot.yml", "# %s\n" % kit.TOKEN)),
           "stray __DEFAULT_BRANCH__ in .github/dependabot.yml")
    expect("no cooldown", planted(yaml_edit(".github/dependabot.yml", lambda doc: doc["updates"][0].pop("cooldown"))),
           "dependabot entry npm: cooldown None, want default-days 3")
    expect("aggregate", planted(yaml_edit(".github/workflows/ci.yml",
                                          lambda doc: doc["jobs"]["all-checks"]["needs"].remove("workflow-security"))),
           "all-checks needs ['gitleaks', 'project'], the other jobs are")
    files = sandbox.mkdtemp("kit-files-")
    shutil.copytree(kit.FILES, files, dirs_exist_ok=True)
    open(os.path.join(files, "common", "planted.txt"), "w").close()
    expect("origin", check_origin(files), "common/planted.txt has no ORIGIN entry and is not plasma-authored")
    return fixtures


def mise(*tools):
    """`mise x <tools> --`, the versions CI pins. No mise is a failure, never a skip: a check
    that skips can pass without running."""
    if not shutil.which("mise"):
        failures.append("mise not found")
        return None
    return ["mise", "x"] + list(tools) + ["--"]


# shellcheck too: actionlint runs it on every `run:` when it is on PATH, as the CI image has it.
ACTIONLINT = ("actionlint@1.7.12", "shellcheck@0.11.0")
ZIZMOR = ("zizmor@1.30.1",)


def lint(d):
    """(exit, output) of actionlint, then of offline zizmor under the kit's own config, in d."""
    a = mise(*ACTIONLINT)
    z = mise(*ZIZMOR)
    if a is None:
        return (1, "mise not found"), (1, "mise not found")
    return run(a + ["actionlint"], cwd=d), run(z + ["zizmor", "--offline", "--config", ".github/zizmor.yml", "."], cwd=d)


def test_lint(fixtures):
    for (runtime, branch), d in sorted(fixtures.items()):
        for tool, (rc, out) in zip(("actionlint", "zizmor"), lint(d)):
            if rc:
                failures.append("%s on %s/%s: exit %d: %s" % (tool, runtime, branch, rc, out.strip()[-1500:]))
    src = fixtures.get(("node", "master"))
    if src is None:
        return
    for label, old, new, needle in (
            ("unpinned", "uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1",
             "uses: actions/checkout@v4", "error[unpinned-uses]"),
            ("injection", 'echo "All checks passed."', 'echo "${{ github.event.pull_request.title }}"',
             "error[template-injection]")):
        d = sandbox.mkdtemp("kit-lint-")
        shutil.copytree(src, d, dirs_exist_ok=True)
        p = os.path.join(d, ".github", "workflows", "ci.yml")
        text = load(d, ".github/workflows/ci.yml")
        if old not in text:
            failures.append("control %s: %r is not in ci.yml" % (label, old))
            continue
        with open(p, "w", encoding="utf-8") as f:
            f.write(text.replace(old, new, 1))
        rc, out = lint(d)[1]
        if rc == 0 or needle not in out:
            failures.append("control %s: zizmor exit %d without %s: %s" % (label, rc, needle, out.strip()[-800:]))


def commit(d, name, text="x\n"):
    with open(os.path.join(d, name), "w", encoding="utf-8") as f:
        f.write(text)
    run(["git", "-C", d, "add", name])
    return run(["git", "-C", d, "commit", "-q", "-m", name])


def hooked(lefthook_yml, branch):
    """A `git init -b branch` repo holding lefthook_yml, its first commit made before the hook
    is installed (init's order), then `lefthook install`. None when the install failed."""
    d = repo(branch)
    with open(os.path.join(d, "lefthook.yml"), "w", encoding="utf-8") as f:
        f.write(lefthook_yml)
    run(["git", "-C", d, "add", "-A"])
    rc, out = run(["git", "-C", d, "commit", "-q", "-m", "first"])
    if rc:
        failures.append("lefthook toy: the first commit failed: %s" % out.strip())
        return None
    lh = mise("lefthook@2.1.17")
    rc, out = run(lh + ["lefthook", "install"], cwd=d) if lh else (1, "mise not found")
    if rc:
        failures.append("lefthook toy: lefthook install: exit %d: %s" % (rc, out.strip()))
        return None
    return d


def test_lefthook():
    """The rendered hook refuses a commit on the default branch, lets one through on a feature
    branch, and refuses a staged token. Commits run as plain `git commit` on this PATH, as a
    person's would: the hook finds lefthook by the absolute path `lefthook install` wrote."""
    yml = kit.render(kit.FILES, kit.variant("node"), "master")["lefthook.yml"]
    d = hooked(yml, "master")
    if d is None:
        return
    blocked = "Direct commits to master are blocked. Commit on a branch and open a PR."
    rc, out = commit(d, "on-master.txt")
    if rc != 1 or blocked not in out:
        failures.append("lefthook: a commit on master: exit %d, want 1 with %r: %s" % (rc, blocked, out.strip()))
    run(["git", "-C", d, "switch", "-q", "-c", "feature"])
    rc, out = commit(d, "on-feature.txt")
    if rc or "no leaks found" not in out:  # the gitleaks job's own line: the hook ran, and passed
        failures.append("lefthook: a commit on a feature branch: exit %d, want 0 with gitleaks' "
                        "'no leaks found': %s" % (rc, out.strip()))
    # The shape of a GitHub token, random, made here and never written in this file.
    token = "ghp_" + "".join(random.SystemRandom().choice(string.ascii_letters + string.digits) for _ in range(36))
    for label, tail in (("a staged token", ""), ("a staged token with an inline allow", "  # gitleaks:allow")):
        rc, out = commit(d, "settings.txt", 'token = "%s"%s\n' % (token, tail))
        if rc != 1 or "leaks found: 1" not in out:
            failures.append("lefthook: %s: exit %d, want 1 with 'leaks found: 1': %s" % (label, rc, out.strip()))
        if token in out:
            failures.append("lefthook: gitleaks printed the planted token unredacted")

    # Control: the same hook naming main in a master repo lets the commit through (a bug seen once in a real project).
    d = hooked(kit.render(kit.FILES, kit.variant("node"), "main")["lefthook.yml"], "master")
    if d is not None:
        rc, out = commit(d, "on-master.txt")
        if rc != 0:
            failures.append("control lefthook: a rule naming main refused a commit on master (exit %d): %s"
                            % (rc, out.strip()))


# docker for plasma's own ci.yml, which takes the binary out of the image: `create` prints a container, `cp` writes a program that starts the
# local gitleaks 8.30.1. Anything else is the kit's `docker run`, DOCKER_STUB.
DOCKER_FRONT = """#!/bin/sh
case "$1 $#" in
"create 2") case $2 in ghcr.io/gitleaks/gitleaks:v8.30.1@sha256:*) echo toy-box ;; *) echo "docker stub: $*" >&2; exit 1 ;; esac ;;
"cp 3") [ "$2" = toy-box:/usr/bin/gitleaks ] || { echo "docker stub: $*" >&2; exit 1; }
    printf '#!/bin/sh\\nexec mise x gitleaks@8.30.1 -- gitleaks "$@"\\n' >"$3" && chmod +x "$3" ;;
*) exec "$(dirname "$0")/docker-run" "$@" ;;
esac
"""

DOCKER_STUB = """#!/usr/bin/env python3
import os, shutil, subprocess, sys, tempfile
a = sys.argv[1:]
mounts, cwd, i = [], None, 2
if a[:2] != ["run", "--rm"]:
    sys.exit("docker stub: " + " ".join(a))
while a[i].startswith("-"):
    if a[i] == "-v":
        mounts.append(a[i + 1].split(":")[:2])
        i += 2
    elif a[i] == "-w":
        cwd = a[i + 1]
        i += 2
    else:
        sys.exit("docker stub: " + a[i])
root = tempfile.mkdtemp(prefix="docker-stub-")
if any(v.endswith((":/repo:ro", ":/repo/.git:ro")) for v in a):  # git reads such a mount but cannot write an object: an object folder that is a file does the same, for root too
    os.environ.update(GIT_OBJECT_DIRECTORY=os.path.abspath(__file__), GIT_ALTERNATE_OBJECT_DIRECTORIES=root + "/repo/.git/objects")
for host, cont in mounts:
    os.makedirs(os.path.dirname(root + cont), exist_ok=True)
    os.symlink(host, root + cont)
def inside(s):
    return root + s if any(s == c or s.startswith(c + "/") for _, c in mounts) else s
cmd = ["mise", "x", "gitleaks@8.30.1", "--", "gitleaks"] + [inside(x) for x in a[i + 1:]]
try:
    rc = subprocess.run(cmd, cwd=root + cwd).returncode
finally:
    shutil.rmtree(root)  # symlinks go, never what they point at
sys.exit(rc)
"""


def gitleaks_steps(ci_text):
    """The two `run:` steps of ci.yml's gitleaks job: (new commits, full history)."""
    steps = yaml.safe_load(ci_text)["jobs"]["gitleaks"]["steps"]
    return [next(s for s in steps if s.get("name", "").startswith(p))
            for p in ("gitleaks, new commits", "gitleaks, full history")]


def run_step(step, d, base, head, bin_dir):
    """(exit, output) of a ci.yml step's script in checkout d, as the runner runs it: `bash -e`,
    the step's env names given values, RUNNER_TEMP set."""
    values = {"BASE": base, "HEAD": head}
    unknown = sorted(set(step.get("env", {})) - set(values))
    if unknown:
        failures.append("ci.yml gitleaks step %r reads env %s, which the test does not set" % (step["name"], unknown))
        return 1, ""
    temp = sandbox.mkdtemp("kit-runner-")
    if os.name == "nt":  # /c/x and not C:/x: the step puts a folder of it on PATH, where a colon separates
        temp = "/" + temp[0].lower() + temp[2:].replace("\\", "/")
    e = dict(env(), PATH=bin_dir + os.pathsep + os.environ["PATH"], RUNNER_TEMP=temp,
             **{k: values[k] for k in step.get("env", {})})
    shell = shutil.which("sh") if os.name == "nt" else "bash"  # Windows' own bash.exe is another system's
    r = subprocess.run([shell, "-e", "-c", step["run"]], cwd=d, env=e, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, re.sub(r"\x1b\[[0-9;]*m", "", r.stdout + r.stderr)


def test_paths():
    """The add-ons are the design plugin's, a folder of the machine (`~/.plasma/plugins/design`), and a published path is a `/` path on every system.
    Red (seen, native Windows): "KeyError: '.github/workflows/ci.yml'" in test_ci_gitleaks (the key was `.github\\workflows\\ci.yml`), and
    kit.ADDONS_DIR was <engine>/plugins/design/addons, a folder no `plasma plugin add` fills."""
    want = os.path.join(kit.lib.MACHINE, "plugins", "design", "addons")
    if kit.ADDONS_DIR != want:
        failures.append("kit.ADDONS_DIR is %s, want %s" % (kit.ADDONS_DIR, want))
    tree = kit.render(kit.FILES, kit.variant("node"), "main")
    if ".github/workflows/ci.yml" not in tree or any("\\" in k for k in tree):
        failures.append("render keys are not `/` paths: %s" % sorted(k for k in tree if "\\" in k or k.endswith("ci.yml")))


def test_ci_gitleaks():
    """A PR must not decide the rules its own commits are scanned by. Each world is a toy repo on
    `main` (the base) and a branch `pr`; the steps run with BASE and HEAD as the PR event gives
    them, docker stood in for by DOCKER_STUB (which runs the real gitleaks through mise)."""
    if not shutil.which("mise"):
        not_run.append("NOT RUN, NOT ARMED: mise is not on PATH, so the gitleaks steps of the rendered ci.yml were not run")
        return
    ci = kit.render(kit.FILES, kit.variant("node"), "main")[".github/workflows/ci.yml"]
    new_commits, history = gitleaks_steps(ci)
    own_new_commits, own_history = gitleaks_steps(load(PLASMA, ".github/workflows/ci.yml"))
    bin_dir = sandbox.mkdtemp("kit-docker-")
    for name, text in (("docker", DOCKER_FRONT), ("docker-run", DOCKER_STUB)):
        write(bin_dir, name, text)
        os.chmod(os.path.join(bin_dir, name), 0o755)
    scanner = load(PLASMA, "githooks/gitleaks.sh")  # what plasma's own ci.yml takes from the base
    # The shape of a GitHub token, random, made here and never written in this file.
    token = "ghp_" + "".join(random.SystemRandom().choice(string.ascii_letters + string.digits) for _ in range(36))
    secret = 'token = "%s"\n' % token
    allow = "[extend]\nuseDefault = true\n[[allowlists]]\npaths = ['secret.txt']\n"

    def world(base_files, *pr_commits):
        """(checkout on `pr`, base sha, sha after each PR commit); each commit is a {path: text}."""
        d = repo("main")
        for rel, text in {"README.md": "toy\n", "githooks/gitleaks.sh": scanner, **base_files}.items():
            write(d, rel, text)
        base = committed(d, "base")
        run(["git", "-C", d, "switch", "-q", "-c", "pr"])
        shas = []
        for files in pr_commits:
            for rel, text in files.items():
                write(d, rel, text)
            shas.append(committed(d, "pr %d" % (len(shas) + 1)))
        return d, base, shas

    def merged(main_files, typed):
        """A PR whose last commit merges main, which gained main_files, with the files `typed` written while resolving it."""
        d, _, _ = world({"a.txt": "one\n"}, {"a.txt": "pr\n", "pr.txt": "pr\n"})
        run(["git", "-C", d, "switch", "-q", "main"])
        for rel, text in main_files.items():
            write(d, rel, text)
        base = committed(d, "main moves on")
        run(["git", "-C", d, "switch", "-q", "pr"])
        run(["git", "-C", d, "merge", "-q", "--no-commit", "main"])
        for rel, text in typed.items():
            write(d, rel, text)
        merge = committed(d, "merge main")
        if len(run(["git", "-C", d, "rev-parse", merge + "^@"])[1].split()) != 2:
            failures.append("ci gitleaks: the toy merge has not two parents")
        return d, base, [merge]

    def findings(d, rng):
        """gitleaks' own json report of the commits in rng: a baseline, and every fingerprint."""
        out = sandbox.mkdtemp("kit-report-")
        run(["mise", "x", "gitleaks@8.30.1", "--", "gitleaks", "git", "--redact", "--no-banner", "--report-format", "json",
             "--report-path", os.path.join(out, "r.json"), "--log-opts=" + rng, "."], cwd=d)
        text = load(out, "r.json")
        return text, [f["Fingerprint"] for f in json.loads(text)]

    def self_cleared(make):
        """A PR whose first commit holds the token and whose second commit clears it, by the files
        make(report text, fingerprints) returns."""
        d, base, (a,) = world({}, {"secret.txt": secret})
        text, fps = findings(d, "%s..%s" % (base, a))
        if not fps:
            failures.append("ci gitleaks: gitleaks found nothing in the planted token's commit")
        for rel, body in make(text, fps).items():
            write(d, rel, body)
        return d, base, [committed(d, "clear it")]

    def step(label, which, w, want, needle):
        if os.name == "nt" and "docker run" in which["run"]:  # the docker stand-in is a POSIX script
            return
        d, base, shas = w
        rc, out = run_step(which, d, base, shas[-1], bin_dir)
        if rc != want or needle not in out:
            failures.append("ci gitleaks, %s: exit %d, want %d with %r: %s"
                            % (label, rc, want, needle, out.strip()[-600:]))
        if token in out:
            failures.append("ci gitleaks, %s: the token was printed unredacted" % label)

    # githooks/ci-local, run whole: every step but the secrets scan does nothing, so its exit code is the scan's.
    local = {"name": "ci-local", "env": {"BASE": ""}, "run": """sh -c 'python3() { :; }
mise() { case "$*" in *gitleaks*) command mise "$@" ;; esac; }
. "$0"' '%s' "$BASE" """ % os.path.join(PLASMA, "githooks", "ci-local").replace("\\", "/")}
    # The attacks: each PR brings the rule that lets its own token through, and must still fail.
    for label, w in (
            ("a PR that allowlists its own token in .gitleaks.toml", world({}, {".gitleaks.toml": allow, "secret.txt": secret})),
            ("a PR that baselines its own token", self_cleared(lambda text, fps: {".github/gitleaks-baseline.json": text})),
            ("a PR that lists its own token in .gitleaksignore",
             self_cleared(lambda text, fps: {".gitleaksignore": "".join(fp + "\n" for fp in fps)}))):
        for where, which in (("the kit's ci.yml", new_commits), ("plasma's own ci.yml", own_new_commits), ("githooks/ci-local", local)):
            step("%s, %s" % (label, where), which, w, 1, "leaks found: 1")
    for label, files in (
            ("a PR that allows its own token inline", {"settings.txt": secret.rstrip("\n") + "  # gitleaks:allow\n"}),
            ("a PR that hides its own token with a NUL byte", {"settings.txt": "\0\n" + secret}),
            ("a PR that hides its own token with a -diff attribute", {".gitattributes": "settings.txt -diff\n", "settings.txt": secret})):
        w = world({}, files)
        for where, which in (("the kit's ci.yml", new_commits), ("plasma's own ci.yml", own_new_commits), ("githooks/ci-local", local)):
            step("%s, %s" % (label, where), which, w, 1, "leaks found: 1")
    # What plasma's own ci.yml reads by the base's githooks/gitleaks.sh: messages and the files gitleaks skips by name. A PR's own copy of the
    # script is not the one that runs.
    said = world({}, {"a.txt": "hello\n"})
    said[2].append(committed(said[0], "key " + token, "--allow-empty"))
    for label, w in (("a token in a commit message", said), ("a token in a lock file", world({}, {"package-lock.json": secret})),
                     ("a PR that brings its own scan", world({}, {"githooks/gitleaks.sh": "scan() { :; }\n", "settings.txt": secret}))):
        step("%s, plasma's own ci.yml" % label, own_new_commits, w, 1, "leaks found: 1")
    # The step passes only when the scan ran: a base whose script fails, or defines no scan, fails it. Control, without the two `|| exit 1`
    # of the step: "a base whose scan script fails, plasma's own ci.yml: exit 0, want 1 with 'commits in range: 1'", and the same for no scan.
    logs = {"scan.log": "toy\n", "text.log": "toy\n"}
    for label, script in (("a base whose scan script fails", "return 1\n"), ("a base whose scan script defines no scan", ":\n")):
        step("%s, plasma's own ci.yml" % label, own_new_commits, world({"githooks/gitleaks.sh": script}, logs), 1, "commits in range: 1")
    step("control: no base and no token, plasma's own ci.yml", own_new_commits, (said[0], "0" * 40, said[2][:1]), 0, "commits in range: 2")
    d, base, shas = world({"settings.txt": secret}, {"a.txt": "hello\n"})
    step("no base, plasma's own ci.yml", own_new_commits, (d, "0" * 40, shas), 1, "leaks found: 1")
    step("no commit after the base, plasma's own ci.yml", own_new_commits, (d, shas[0], shas), 0, "commits in range: 0")
    tree = ["git", "-C", d, "commit-tree", base + "^{tree}", "-m", "x", "-p"]
    sides = [run(tree + [parent])[1].strip() for parent in (base, shas[0])]
    three = run(tree + [shas[0], "-p", sides[0], "-p", sides[1]])[1].strip()
    step("a merge of three, plasma's own ci.yml", own_new_commits, (d, base, [three]), 1, "merges more than two branches")
    # Text that only a merge commit adds: in the conflict git asked about, and in a file neither side has.
    typed = {"a.txt": "both\n" + secret, "z.txt": secret}
    # The rest of the merge is main's, which the base's own scan read: an old token there is not this PR's.
    no_noise = merged({"old.txt": secret}, {})
    for where, which in (("the kit's ci.yml", new_commits), ("plasma's own ci.yml", own_new_commits), ("githooks/ci-local", local)):
        step("a token typed while resolving a merge, %s" % where, which, merged({"a.txt": "main\n"}, typed), 1, "leaks found: 2")
        step("control: a merge that brings the base's old token, %s" % where, which, no_noise, 0, "no leaks found")
    # gitleaks exits 0 when its git fails, so the step has to look: here git cannot write the objects it redoes the merge with.
    unwritable = "GIT_OBJECT_DIRECTORY=%s GIT_ALTERNATE_OBJECT_DIRECTORIES=$GIT_DIR/objects command mise" % os.path.join(bin_dir, "docker").replace("\\", "/")
    for where, which, old, new in (
            ("the kit's ci.yml", new_commits, '/repo/.git"', '/repo/.git:ro"'),
            ("plasma's own ci.yml", own_new_commits, "mise() { return 1; }",
             "mise() { return 1; }; gitleaks() { %s; }" % unwritable.replace("command mise", 'command gitleaks "$@"')),
            ("githooks/ci-local", local, "command mise", unwritable)):
        step("a git that fails inside gitleaks, %s" % where, dict(which, run=which["run"].replace(old, new)), no_noise, 1, "git failed")
    # Controls: the scan still works, and what the base itself holds still applies.
    for label, w, want, needle in (
            ("control: a clean PR", world({}, {"a.txt": "hello\n"}), 0, "no leaks found"),
            ("control: a PR that commits a token", world({}, {"settings.txt": secret}), 1, "leaks found: 1"),
            ("control: the base allowlists the token", world({".gitleaks.toml": allow.replace("paths = ['secret.txt']", "regexes = ['ghp_']")},
                                                             {"secret.txt": secret}), 0, "no leaks found")):
        for where, which in (("the kit's ci.yml", new_commits), ("plasma's own ci.yml", own_new_commits), ("githooks/ci-local", local)):
            step("%s, %s" % (label, where), which, w, want, needle)
    # An allowlist by path holds for the file; plasma's own ci.yml and ci-local read the text without its path too.
    by_path = world({".gitleaks.toml": allow}, {"secret.txt": secret})
    step("control: the base allowlists secret.txt, the kit's ci.yml", new_commits, by_path, 0, "no leaks found")
    step("the base allowlists secret.txt, plasma's own ci.yml", own_new_commits, by_path, 1, "leaks found: 1")
    step("the base allowlists secret.txt, githooks/ci-local", local, by_path, 1, "leaks found: 1")
    d, base, shas = world({}, {"a.txt": "hello\n"})
    step("a base that is no commit, githooks/ci-local", local, (d, "nowhere", shas), 1, "nowhere is not a commit")
    for where, which in (("the kit's ci.yml", new_commits), ("plasma's own ci.yml", own_new_commits)):
        step("a base that is no commit, %s" % where, which, (d, "1" * 40, shas), 128, "Invalid revision range")
    step("a base with no commit after it, githooks/ci-local", local, (d, "HEAD", shas), 1, "no commit in HEAD..HEAD")
    # A base by its name, as a person types it: a rule that only the base has is in force.
    rule = "[extend]\nuseDefault = true\n[[rules]]\nid = 'toy'\nregex = 'toy-[0-9]{6}'\n"
    d, base, shas = world({".gitleaks.toml": rule}, {"a.txt": "toy-123456\n"})
    run(["git", "-C", d, "update-ref", "refs/remotes/origin/main", base])
    for name in ("origin/main", "main"):
        step("a rule of the base %s, githooks/ci-local" % name, local, (d, name, shas), 1, "leaks found: 1")
    blob = run(["git", "-C", d, "rev-parse", base + ":.gitleaks.toml"])[1].strip()
    blob = os.path.join(d, ".git", "objects", blob[:2], blob[2:])
    os.chmod(blob, 0o600)
    os.remove(blob)
    step("a file of the base that cannot be read, githooks/ci-local", local, (d, base, shas), 1, ".gitleaks.toml of %s cannot be read" % base)
    # The full-history step reads the PR's own rules against old commits. It can only add a
    # failure: the step above already scanned every commit the PR adds by the base's rules.
    d, base, _ = world({"secret.txt": secret})
    text, _ = findings(d, base)
    write(d, ".github/gitleaks-baseline.json", text)
    baselined = (d, base, [committed(d, "baseline")])
    step("control: a PR that baselines a finding already in the base", new_commits, baselined, 0, "no leaks found")
    step("control: the same PR, full history", history, baselined, 0, "changed: .github/gitleaks-baseline.json")
    step("control: a PR that changes a config and baselines nothing, full history", history,
         world({"secret.txt": secret}, {".gitleaksignore": "# nothing\n"}), 1, "leaks found: 1")
    config = {".gitleaksignore": "# nothing\n"}
    # git's own defaults end where --log-opts begins, so the refs are the step's to name.
    d, base, shas = world({}, config)
    run(["git", "-C", d, "switch", "-q", "-c", "other", base])
    write(d, "secret.txt", secret)
    committed(d, "on another ref")
    run(["git", "-C", d, "switch", "-q", "pr"])
    for where, which in (("the kit's ci.yml", history), ("plasma's own ci.yml", own_history)):
        step("control: a token on another ref, full history, %s" % where, which, (d, base, shas), 1, "leaks found: 1")
        step("a token in a file with a NUL byte, full history, %s" % where, which, world({"settings.txt": "\0\n" + secret}, config), 1, "leaks found: 1")
        step("a token typed while resolving a merge, full history, %s" % where, which, merged({"a.txt": "main\n"}, dict(typed, **config)), 1, "leaks found: 2")
        step("a git that fails inside gitleaks, full history, %s" % where, dict(which, run=which["run"].replace(':/repo"', ':/repo:ro"')),
             merged({"old.txt": "old\n"}, config), 1, "git failed")


def check_aggregate(ci_text):
    """Each result of a needed job that `All checks` treats wrongly: its script run as the runner runs it, with every
    `contains(needs.*.result, 'X')` of its env answered for one job that ended so."""
    step = yaml.safe_load(ci_text)["jobs"]["all-checks"]["steps"][0]
    out = []
    for result, want in (("success", 0), ("failure", 1), ("cancelled", 1), ("skipped", 1)):
        values = {k: "true" if "'%s'" % result in v else "false" for k, v in step["env"].items()}
        r = subprocess.run(["bash", "-e", "-c", step["run"]], env=dict(env(), **values), capture_output=True, text=True)
        if r.returncode != want:
            out.append("All checks with a job that ended in %s: exit %d, want %d" % (result, r.returncode, want))
    return out


def test_aggregate():
    kits = kit.render(kit.FILES, kit.variant("node"), "main")[".github/workflows/ci.yml"]
    for label, text in (("the kit's ci.yml", kits), ("plasma's own ci.yml", load(PLASMA, ".github/workflows/ci.yml"))):
        failures.extend("%s: %s" % (label, m) for m in check_aggregate(text))
    expect("aggregate, failure not read", check_aggregate(kits.replace("'failure'", "'nothing'")), "ended in failure: exit 0, want 1")


def group_of(text, names):
    """The concurrency group of a workflow text for one run: each `${{ a || b }}` is the first of its names with a value in `names`, whose
    keys are GitHub's own (`github.run_id`). A name that `names` lacks is a KeyError."""
    line = re.search(r"^concurrency:\n  group: (.*)$", text, re.M).group(1)
    return re.sub(r"\$\{\{ (.*?) \}\}", lambda m: next((v for v in [names[n.strip()] for n in m.group(1).split("||")] if v), ""), line)


def check_groups(text):
    """What is wrong with the concurrency groups of a ci.yml text: two pushes to the default branch have two, two pushes of one PR have one."""
    def push(run):
        return group_of(text, {"github.workflow": "CI", "github.event.pull_request.number": "", "github.ref": "refs/heads/main", "github.run_id": run})

    def pr(number, run):
        return group_of(text, {"github.workflow": "CI", "github.event.pull_request.number": number, "github.ref": "refs/pull/%s/merge" % number,
                               "github.run_id": run})
    out = []
    if push("101") == push("102"):
        out.append("two pushes to the default branch share the group %s" % push("101"))
    if pr("7", "103") != pr("7", "104"):
        out.append("two pushes of one PR have the groups %s and %s" % (pr("7", "103"), pr("7", "104")))
    if pr("7", "103") == pr("8", "105"):
        out.append("two PRs share the group %s" % pr("7", "103"))
    return out


def test_groups():
    """Each push to the default branch has a concurrency group of its own and a PR keeps one, in both ci.yml files. Controls: a group by the
    ref, which every push shares, and one by the run alone, which two pushes of a PR do not share."""
    kits = kit.render(kit.FILES, kit.variant("node"), "main")[".github/workflows/ci.yml"]
    for label, text in (("the kit's ci.yml", kits), ("plasma's own ci.yml", load(PLASMA, ".github/workflows/ci.yml"))):
        failures.extend("%s: %s" % (label, m) for m in check_groups(text))
    for names, want in (("github.event.pull_request.number || github.ref", "two pushes to the default branch share the group CI-refs/heads/main"),
                        ("github.run_id", "two pushes of one PR have the groups CI-103 and CI-104")):
        expect("groups, by %s" % names, check_groups(re.sub(r"^(  group: .*-\$\{\{ ).*( \}\})$", lambda m: m.group(1) + names + m.group(2), kits, flags=re.M)), want)
    for wrong in ("run_id", "github.run.id"):
        try:
            got = check_groups(kits.replace("|| github.run_id }}", "|| %s }}" % wrong))
        except KeyError as e:
            got = e.args[0]
        if got != wrong:
            failures.append("control groups, by %s, no name of GitHub's: got %r, want a KeyError" % (wrong, got))


def test_tracked():
    """The kit is an engine file: the engine's own history tracks it, so `git archive HEAD repo-kit/files` (what init commits) holds it.
    Seen failing first, in a checkout whose .gitignore allowlist left repo-kit/ untracked: `repo-kit/files missing from the engine
    tree (git ls-files repo-kit is empty)`. Its control: the same check on a path nothing tracks must fail."""
    def tracked(path):
        return [f for f in run(["git", "-C", kit.PLASMA, "ls-files", path])[1].split() if f]
    if not tracked("repo-kit/files"):
        failures.append("repo-kit/files missing from the engine tree (git ls-files repo-kit is empty)")
    if tracked("repo-kit/files-that-nothing-tracks"):
        failures.append("control: a path nothing tracks was listed as tracked")


def test_init():
    """init into a fresh `git init -b main` repo: one commit holding exactly the kit at plasma HEAD
    plus what was already there, then the hook, which refuses the next commit."""
    sha = run(["git", "-C", kit.PLASMA, "rev-parse", "HEAD"])[1].strip()
    d = repo("main")
    with open(os.path.join(d, "README.md"), "w") as f:
        f.write("# toy\n")
    rc, kit_out = kit_cli("init", "--into", d, "--runtime", "python")
    out = kit_out
    if rc:
        failures.append("init: exit %d: %s" % (rc, out.strip()))
        return
    subjects = run(["git", "-C", d, "log", "--format=%s"])[1].splitlines()
    if subjects != ["chore: initial commit with plasma repo kit %s" % sha[:12]]:
        failures.append("init: commits %s, want the one first commit naming %s" % (subjects, sha[:12]))
    # The commit must be exactly the render at plasma HEAD, and its subject names that sha: with no
    # stamp in the repo, the subject is the only record of which kit went in. Extracted here with
    # git archive, apart from kit.py's own extraction.
    want = {"README.md": "# toy\n"}
    tmp = sandbox.mkdtemp("kit-archive-")
    tar = subprocess.run(["git", "-C", kit.PLASMA, "archive", sha, "repo-kit/files"], capture_output=True).stdout
    subprocess.run(["tar", "-x", "-C", tmp], input=tar, check=True)
    want.update(kit.render(os.path.join(tmp, "repo-kit", "files"), "python-uv", "main"))
    # What init adds beyond the kit: the minimal project, so the first CI run has something to test.
    want.update(kit.skeleton("python-uv", sandbox.mkdtemp("kit-empty-")))
    # And the runtime's .gitignore (test_gitignore: its merge with a repo's own).
    want[".gitignore"] = load(os.path.join(kit.SKELETON, "python-uv"), ".gitignore")
    for rel in ("pyproject.toml", "uv.lock", "tests/test_smoke.py"):
        if rel not in want:
            failures.append("init --runtime python: the first commit lacks %s, so CI's `uv sync --locked` fails there" % rel)
    got = {rel: run(["git", "-C", d, "show", "HEAD:" + rel])[1]
           for rel in run(["git", "-C", d, "ls-tree", "-r", "--name-only", "HEAD"])[1].split()}
    if got != want:
        failures.append("init: the first commit differs from the kit at %s: %s" % (
            sha[:12], sorted(set(got) ^ set(want)) or [r for r in want if got.get(r) != want[r]]))
    rc, out = commit(d, "on-main.txt")
    if rc != 1 or "Direct commits to main are blocked." not in out:
        failures.append("init: the hook did not refuse a commit on main (exit %d): %s" % (rc, out.strip()))
    if "project skeleton: wrote pyproject.toml" not in kit_out:
        failures.append("init: the output does not say a skeleton was written: %s" % kit_out.strip())
    if 'name = "pytest"' not in want.get("uv.lock", ""):
        failures.append("the python skeleton's uv.lock does not hold pytest, which `uv run pytest` needs")

    # The node skeleton: a package.json with a test script (CI's `pnpm run test` has no
    # --if-present), one test, and no lockfile (with no dependency `pnpm install --frozen-lockfile`
    # needs none: test_skeleton.py measures it).
    n = repo("main")
    rc, out = kit_cli("init", "--into", n, "--runtime", "node")
    shown = sorted(run(["git", "-C", n, "ls-tree", "-r", "--name-only", "HEAD"])[1].split()) if rc == 0 else []
    if rc or "package.json" not in shown or "test/smoke.test.js" not in shown or "pnpm-lock.yaml" in shown:
        failures.append("init --runtime node: exit %d, first commit holds %s, want package.json and test/smoke.test.js "
                        "and no pnpm-lock.yaml: %s" % (rc, shown, out.strip()))
    elif json.loads(run(["git", "-C", n, "show", "HEAD:package.json"])[1]).get("scripts", {}).get("test") is None:
        failures.append("init --runtime node: package.json has no test script, so `pnpm run test` fails")
    # Controls: a repo that already holds its own project file gets no skeleton, and keeps its file.
    for runtime, own, extra in (("python", "pyproject.toml", ("uv.lock", "tests/test_smoke.py")),
                                ("node", "package.json", ("test/smoke.test.js",))):
        o = repo("main")
        write(o, own, "# the project's own\n")
        rc, out = kit_cli("init", "--into", o, "--runtime", runtime)
        held = run(["git", "-C", o, "ls-tree", "-r", "--name-only", "HEAD"])[1].split() if rc == 0 else []
        if (rc or any(x in held for x in extra) or "none, %s is already there" % own not in out
                or run(["git", "-C", o, "show", "HEAD:" + own])[1] != "# the project's own\n"):
            failures.append("control init --runtime %s over a repo with its own %s: exit %d, first commit holds %s: %s"
                            % (runtime, own, rc, held, out.strip()))

    rc, out = kit_cli("init", "--into", d, "--runtime", "python")
    if rc == 0 or "already has commits -- init makes a repo's first commit; nothing written" not in out:
        failures.append("control init twice: exit %d: %s" % (rc, out.strip()))
    plain = sandbox.mkdtemp("kit-plain-")
    os.makedirs(os.path.join(plain, "sub"))
    run(["git", "init", "-q", "-b", "main", plain])
    for target in (os.path.join(plain, "sub"), sandbox.mkdtemp("kit-norepo-")):
        rc, out = kit_cli("init", "--into", target, "--runtime", "node")
        if rc == 0 or "is not the top of a git repo -- run git init there first" not in out:
            failures.append("control init into %s: exit %d: %s" % (target, rc, out.strip()))
    if run(["git", "-C", plain, "rev-parse", "--verify", "-q", "HEAD"])[0] == 0 or os.listdir(os.path.join(plain, "sub")):
        failures.append("control init into a subdirectory: the enclosing repo was written")


def test_scaffold_only():
    """The kit is a scaffold, run once (the owner's decision on what a kit propagates): `pr` and the stamp are gone, and render and init still refuse a path the repo
    already has, naming it, with nothing written. Seen failing first, on the code before the
    removal, from a linked worktree: "pr is still a subcommand: exit 1, want 2 with "invalid
    choice: 'pr'": plasma: ... is a linked worktree -- nothing written" (argparse took `pr` and its
    write guard answered), "init --runtime python: exit 0, the first commit holds
    .github/plasma-kit.json, the stamp" and "init: the first commit differs from the kit at
    31c2e8aff481: ['.github/plasma-kit.json']"."""
    rc, out = kit_cli("pr", "--project", "x")
    if rc != 2 or "invalid choice: 'pr'" not in out:
        failures.append("pr is still a subcommand: exit %d, want 2 with \"invalid choice: 'pr'\": %s" % (rc, out.strip()[:200]))
    for rt in ("python", "node"):
        d = repo("main")
        rc, out = kit_cli("init", "--into", d, "--runtime", rt)
        held = run(["git", "-C", d, "ls-tree", "-r", "--name-only", "HEAD"])[1].split() if rc == 0 else []
        if rc or ".github/plasma-kit.json" in held:
            failures.append("init --runtime %s: exit %d, the first commit holds .github/plasma-kit.json, the stamp: %s"
                            % (rt, rc, out.strip()[:200]))
        r = repo("main")
        rc, out = kit_cli("render", "--into", r, "--runtime", rt)
        if rc or os.path.exists(os.path.join(r, ".github", "plasma-kit.json")):
            failures.append("render --runtime %s: exit %d, .github/plasma-kit.json written: %s" % (rt, rc, out.strip()[:200]))

    # render and init refuse a path the repo already has, whatever it is (a file, a dangling
    # symlink, a directory), naming it, and write nothing. The dangling symlink and the directory
    # are what the removed `place` tests held; this is the same guard, write_tree's, for the two
    # commands that stay.
    for label, make in (("a file", lambda p: write(os.path.dirname(p), os.path.basename(p), "mine\n")),
                        ("a dangling symlink", lambda p: os.symlink("nowhere", p)),
                        ("a directory", lambda p: os.makedirs(p))):
        for cmd in ("render", "init"):
            d = repo("main")
            make(os.path.join(d, "lefthook.yml"))
            before = tree(d)
            rc, out = kit_cli(cmd, "--into", d, "--runtime", "node")
            committed_any = run(["git", "-C", d, "rev-parse", "--verify", "-q", "HEAD"])[0] == 0
            if (rc == 0 or "%s already has lefthook.yml -- nothing written" % d not in out or tree(d) != before
                    or committed_any):
                failures.append("%s over %s at lefthook.yml: exit %d, tree changed %s, commit made %s: %s"
                                % (cmd, label, rc, tree(d) != before, committed_any, out.strip()[:200]))
    # A file of the project's own deeper in the kit's tree, the kit's other files absent.
    for cmd in ("render", "init"):
        d = repo("main")
        write(d, ".github/workflows/ci.yml", "name: mine\n")
        before = tree(d)
        rc, out = kit_cli(cmd, "--into", d, "--runtime", "python")
        if rc == 0 or ".github/workflows/ci.yml" not in out or "nothing written" not in out or tree(d) != before:
            failures.append("%s over the project's own ci.yml: exit %d, tree changed %s: %s"
                            % (cmd, rc, tree(d) != before, out.strip()[:200]))
        elif load(d, ".github/workflows/ci.yml") != "name: mine\n":
            failures.append("%s over the project's own ci.yml: the file was changed" % cmd)


def test_gitignore():
    """init's first commit carries a .gitignore for the runtime (node_modules/, .venv/), merged
    with the one the repo has: a repo's own lines stay, a line it already holds (spelled with or
    without the slash) is not added again, and a .gitignore that already covers everything is
    byte-identical. Without one, `git add -A` committed a `uv sync`'s .venv or a `pnpm install`'s
    node_modules at the first `git add`. Seen failing first: "init python, fresh: the first
    commit holds no .gitignore", "init node, fresh: ...", "init node over its own .gitignore: lost
    the added node_modules/ line, committed ['secret.txt']" and the same for a repo with its own
    package.json and no .gitignore."""
    def first_commit(runtime, ignore=None, own=None):
        d = repo("main")
        write(d, "README.md", "# toy\n")
        if ignore is not None:
            write(d, ".gitignore", ignore)
        if own:
            write(d, own, "# the project's own\n")
        rc, out = kit_cli("init", "--into", d, "--runtime", runtime)
        if rc:
            failures.append("init %s: exit %d: %s" % (runtime, rc, out.strip()[:300]))
            return None, out
        shown = run(["git", "-C", d, "show", "HEAD:.gitignore"])
        return (shown[1] if shown[0] == 0 else None), out

    wanted = {"python": [".venv/", "__pycache__/"], "node": ["node_modules/"]}
    for runtime, lines in wanted.items():
        got, out = first_commit(runtime)
        missing = [x for x in lines if got is None or x not in got.splitlines()]
        if missing:
            failures.append("init %s, fresh: the first commit's .gitignore is %r, want the lines %s" % (runtime, got, missing))
    # A repo's own .gitignore keeps its lines and gets the missing ones, once, spelled as it spells them.
    got, _ = first_commit("node", "secret.txt\nnode_modules\n")
    if got is None or got.splitlines()[:2] != ["secret.txt", "node_modules"] or [
            x for x in got.splitlines() if x.strip("/") == "node_modules"] != ["node_modules"]:
        failures.append("init node over its own .gitignore: %r, want secret.txt and one node_modules line, nothing else added" % got)
    got, _ = first_commit("python", "secret.txt")
    if got is None or not got.startswith("secret.txt\n") or ".venv/" not in got.splitlines():
        failures.append("init python over a .gitignore with no final newline: %r" % got)
    # Control: one that already covers the runtime is left byte for byte.
    own = "# mine\n/node_modules\n\nsecret.txt\n"
    got, _ = first_commit("node", own)
    if got != own:
        failures.append("control init node over a .gitignore that covers node_modules: %r, want it unchanged" % got)
    # A repo with its own project file gets no skeleton but still gets the ignore: its first
    # commit would otherwise hold whatever node_modules it has.
    got, _ = first_commit("node", own=kit.SKELETON_GUARD["node-pnpm"])
    if got is None or "node_modules/" not in got.splitlines():
        failures.append("init node over its own package.json: .gitignore %r, want node_modules/" % got)


def _skill_path():
    """The owner's new-project skill: a leaf of the stack's skills/ (`~/stack/skills`, in a group or not)."""
    from plasma import skills
    found, _ = skills.leaves(os.path.join(kit.lib.STACK, "skills"))
    return os.path.join(found["new-project"], "SKILL.md") if "new-project" in found else os.path.join(kit.lib.STACK, "skills", "new-project", "SKILL.md")


SKILL = _skill_path()


def check_skill(text):
    """Each way the kit.py command lines in SKILL.md and kit.py's argparse disagree."""
    out = []
    subs = next(a for a in kit.parser()._actions if isinstance(a, argparse._SubParsersAction)).choices
    lines = re.findall(r"kit\.py (\w+)([^\n`]*)", text)
    if "init" not in [s for s, _ in lines]:
        out.append("SKILL.md names no kit.py init command")
    for sub, rest in lines:
        if sub not in subs:
            out.append("SKILL.md names kit.py %s, which kit.py does not have" % sub)
            continue
        acts = {o: act for act in subs[sub]._actions for o in act.option_strings}
        flags = re.findall(r"(?<!\S)(--[a-z-]+)", rest)
        out.extend("SKILL.md passes %s to kit.py %s, which its argparse does not have" % (f, sub)
                   for f in flags if f not in acts)
        if sub != "init":
            continue
        out.extend("SKILL.md's kit.py %s line lacks %s, which kit.py requires" % (sub, o)
                   for o, act in sorted(acts.items()) if act.required and o not in flags)
        offered = re.search(r"--runtime <([^>]*)>", rest)
        if offered and sorted(offered.group(1).split("|")) != sorted(acts["--runtime"].choices):
            out.append("SKILL.md offers runtimes %s, kit.py init takes %s"
                       % (offered.group(1), "|".join(sorted(acts["--runtime"].choices))))
    for runtime in kit.PACKAGE_MANAGER:
        if not os.path.isdir(os.path.join(kit.FILES, "%s-%s" % (runtime, kit.PACKAGE_MANAGER[runtime]))):
            out.append("runtime %s has no directory under files/" % runtime)
    offered = set(re.findall(r"--with ([\w-]+)", text))
    out.extend("SKILL.md offers add-on %s, which kit.py does not have" % a for a in sorted(offered - set(kit.ADDONS)))
    out.extend("SKILL.md never offers add-on %s, which kit.py has" % a for a in kit.ADDONS if a not in offered)
    return out


def test_skill():
    """The owner's new-project skill names the kit's commands; the skill is their data and no engine file, so a tree without it
    cannot be checked: NOT RUN, NOT ARMED (exit 77 at the end), never a pass."""
    if not os.path.isfile(SKILL):
        not_run.append("NOT RUN, NOT ARMED: %s is the owner's own skill (data, not an engine file) and is not in this tree, so its kit.py lines were not checked"
                       % SKILL.replace(os.path.expanduser("~"), "~"))
        return
    with open(SKILL, encoding="utf-8") as f:
        text = f.read()
    failures.extend(check_skill(text))
    expect("no --runtime", check_skill(text.replace(" --runtime <node|python>", "")),
           "SKILL.md's kit.py init line lacks --runtime, which kit.py requires")
    expect("a flag kit.py lacks", check_skill(text.replace("--into <path>", "--into <path> --force")),
           "SKILL.md passes --force to kit.py init, which its argparse does not have")
    expect("a runtime kit.py lacks", check_skill(text.replace("<node|python>", "<node|python|rust>")),
           "SKILL.md offers runtimes node|python|rust, kit.py init takes node|python")
    expect("an add-on kit.py lacks", check_skill(text.replace("--with design-tokens", "--with nope")),
           "SKILL.md offers add-on nope, which kit.py does not have")
    expect("no add-on offered", check_skill(text.replace("--with design-tokens", "")),
           "SKILL.md never offers add-on design-tokens, which kit.py has")


def check_addon_origin(addons_dir, name):
    """Every file of the add-on has one record of where it came from, and every record a file."""
    root = os.path.join(addons_dir, name)
    origin, authored = kit.ADDON_ORIGIN.get(name, {}), kit.ADDON_AUTHORED.get(name, set())
    out, seen = [], set()
    for top, _, names in os.walk(root):
        for n in names:
            rel = os.path.relpath(os.path.join(top, n), root)
            if rel.split(os.sep)[0] in kit.ADDON_PLASMA_ONLY.get(name, ()):
                continue
            seen.add(rel)
            if (rel in origin) == (rel in authored):
                out.append("%s has %s" % (rel, "both an ADDON_ORIGIN entry and the plasma-authored mark"
                           if rel in origin else "no ADDON_ORIGIN entry and is not plasma-authored"))
    for rel in sorted((set(origin) | authored) - seen):
        out.append("%s is recorded but is not under addons/%s" % (rel, name))
    return out


def test_addons():
    if sorted(os.listdir(kit.ADDONS_DIR)) != sorted(kit.ADDONS):
        failures.append("addons/ holds %s, kit.ADDONS says %s" % (sorted(os.listdir(kit.ADDONS_DIR)), sorted(kit.ADDONS)))
    for name in kit.ADDONS:
        failures.extend(check_addon_origin(kit.ADDONS_DIR, name))
    planted = sandbox.mkdtemp("kit-addons-")
    shutil.copytree(kit.ADDONS_DIR, planted, dirs_exist_ok=True)
    open(os.path.join(planted, "design-tokens", "planted.txt"), "w").close()
    expect("addon origin", check_addon_origin(planted, "design-tokens"),
           "planted.txt has no ADDON_ORIGIN entry and is not plasma-authored")

    want = kit.render_addons(kit.ADDONS_DIR, ["design-tokens"])
    d = repo("main")
    rc, out = kit_cli("render", "--into", d, "--runtime", "node", "--with", "design-tokens")
    if rc or "design-tokens: import { designTokens } from tools/design-lint/config.mjs" not in out:
        failures.append("render --with design-tokens: exit %d, no wiring note: %s" % (rc, out.strip()))
    elif "eslint --suppress-all" not in out or "eslint-suppressions.json" not in out:
        failures.append("render --with design-tokens: the note does not name the ratchet (eslint --suppress-all, "
                        "eslint-suppressions.json): %s" % out.strip())
    for rel, text in want.items():
        if not os.path.exists(os.path.join(d, rel)) or load(d, rel) != text:
            failures.append("render --with design-tokens: %s missing or changed" % rel)
    if not os.path.exists(os.path.join(d, "lefthook.yml")):
        failures.append("render --with design-tokens: the kit's own files are gone")
    if not want:
        failures.append("the design-tokens add-on holds no files")
    for rel in ("package.json", "pnpm-lock.yaml"):
        if os.path.exists(os.path.join(d, rel)) or any(w.startswith("lint-deps") for w in want):
            failures.append("render --with design-tokens: %s published into the repo" % rel)
    d = repo("main")
    rc, out = kit_cli("render", "--into", d, "--runtime", "node")
    if rc or os.path.exists(os.path.join(d, "tools")) or "design-tokens" in out:
        failures.append("control render without --with: exit %d, tools/ %s: %s"
                        % (rc, os.path.exists(os.path.join(d, "tools")), out.strip()))
    d = repo("main")
    rc, out = kit_cli("render", "--into", d, "--runtime", "node", "--with", "nope")
    if rc == 0 or "invalid choice: 'nope'" not in out or os.listdir(d) != [".git"]:
        failures.append("control render --with nope: exit %d, wrote %s: %s" % (rc, os.listdir(d), out.strip()))
    # init renders the kit at plasma HEAD and the add-on from the design plugin's folder (kit.ADDONS_DIR).
    d = repo("main")
    rc, out = kit_cli("init", "--into", d, "--runtime", "node", "--with", "design-tokens")
    if rc:
        failures.append("init --with design-tokens: exit %d: %s" % (rc, out.strip()))
    else:
        for rel, text in want.items():
            got = run(["git", "-C", d, "show", "HEAD:" + rel])[1]
            if got != text:
                failures.append("init --with design-tokens: the first commit's %s differs from the add-on's" % rel)
    _, err = in_process(kit.with_addons, {"a": "1"}, {"a": "2"})
    if not err or "an add-on file is also a kit file: a" not in err:
        failures.append("control with_addons over a shared path: %s" % err)


def write(d, rel, text):
    os.makedirs(os.path.dirname(os.path.join(d, rel)) or d, exist_ok=True)
    with open(os.path.join(d, rel), "w", encoding="utf-8") as f:
        f.write(text)


def committed(d, msg, *opts):
    run(["git", "-C", d, "add", "-A"])
    run(["git", "-C", d, "commit", "-q", "--no-verify", "-m", msg, *opts])
    return run(["git", "-C", d, "rev-parse", "HEAD"])[1].strip()


def in_process(fn, *args, **kw):
    """(fn's result, None), or (None, the message it exited with)."""
    try:
        return fn(*args, **kw), None
    except SystemExit as e:
        return None, str(e.code)


CI_YML = ".github/workflows/ci.yml"
PIN = re.compile(r"^[\w./-]+@[0-9a-f]{40}$")


def check_design_lint_job(d):
    """Each way ci.yml in a repo rendered with the design-tokens add-on does not run the design
    lint inside "All checks", as one message."""
    ci = yaml.safe_load(load(d, CI_YML))
    job, agg = ci["jobs"].get("design-lint"), ci["jobs"]["all-checks"]
    if job is None:
        return ["ci.yml has no design-lint job (jobs: %s)" % sorted(ci["jobs"])]
    out = []
    if "design-lint" not in agg["needs"]:
        out.append("all-checks needs %s, which lacks design-lint: a phantom class would not fail it" % agg["needs"])
    if "contains(needs.*.result, 'failure')" not in agg["steps"][0]["env"]["FAILED"] or agg.get("if") != "always()":
        out.append("all-checks no longer fails on a failed needed job: %s" % agg)
    runs = [st.get("run", "") for st in job["steps"]]
    for what in ("node --test tools/design-lint/", "eslint"):
        if not any(what in r for r in runs):
            out.append("design-lint runs no %r (steps: %s)" % (what, runs))
    for st in job["steps"]:
        if "uses" in st and not PIN.match(st["uses"]):
            out.append("design-lint step uses %s, not pinned by full sha" % st["uses"])
    if not job.get("name") or not job.get("timeout-minutes") or job.get("runs-on") != "ubuntu-latest":
        out.append("design-lint lacks a name, a timeout or ubuntu-latest: %s" % {k: v for k, v in job.items() if k != "steps"})
    return out


def test_design_lint_job():
    """The design-tokens add-on wires the design lint into CI: a design-lint job in ci.yml, inside
    the `needs` of the one required "All checks". Without the add-on ci.yml is the kit's own text."""
    plain = repo("main")
    rc, out = kit_cli("render", "--into", plain, "--runtime", "node")
    if rc:
        failures.append("render node: %s" % out.strip())
        return
    if "design-lint" in load(plain, CI_YML):
        failures.append("control render without --with: ci.yml mentions design-lint")
    with open(os.path.join(kit.FILES, "common", CI_YML), encoding="utf-8") as f:
        if load(plain, CI_YML) != f.read().replace(kit.TOKEN, "main"):
            failures.append("control render without --with: ci.yml differs from files/common's")
    expect("no add-on", check_design_lint_job(plain), "ci.yml has no design-lint job")

    d = repo("main")
    rc, out = kit_cli("render", "--into", d, "--runtime", "node", "--with", "design-tokens")
    if rc:
        failures.append("render --with design-tokens: %s" % out.strip())
        return
    failures.extend("render --with design-tokens: %s" % m for m in check_design_lint_job(d))
    failures.extend("render --with design-tokens: %s" % m for m in check_render(d, "node", "main"))
    for tool, (rc, out) in zip(("actionlint", "zizmor"), lint(d)):
        if rc:
            failures.append("%s on node/main with design-tokens: exit %d: %s" % (tool, rc, out.strip()[-1500:]))

    def planted(edit):
        c = sandbox.mkdtemp("kit-dl-")
        shutil.copytree(d, c, dirs_exist_ok=True)
        write(c, CI_YML, edit(load(c, CI_YML)))
        return check_design_lint_job(c)

    expect("not in needs", planted(lambda t: t.replace("workflow-security, design-lint]", "workflow-security]")),
           "which lacks design-lint: a phantom class would not fail it")
    expect("unpinned", planted(lambda t: t.replace("pnpm/action-setup@", "pnpm/action-setup@v6 #", 1)),
           "design-lint step uses pnpm/action-setup@v6, not pinned by full sha")
    expect("no eslint", planted(lambda t: t.replace("pnpm exec eslint", "echo")), "design-lint runs no 'eslint'")

    # init renders at plasma HEAD, so this part holds once the job is committed.
    e = repo("main")
    rc, out = kit_cli("init", "--into", e, "--runtime", "node", "--with", "design-tokens")
    if rc:
        failures.append("init --with design-tokens: %s" % out.strip())
    else:
        got = run(["git", "-C", e, "show", "HEAD:" + CI_YML])[1]
        if got != load(d, CI_YML):
            failures.append("init --with design-tokens: the first commit's ci.yml differs from render's")


def tree(d):
    """Every path under d except .git, with whether it is a link: what 'nothing written' compares."""
    out = []
    for r, ds, fs in os.walk(d):
        ds[:] = [x for x in ds if x != ".git"]
        out += [(os.path.relpath(os.path.join(r, n), d), os.path.islink(os.path.join(r, n))) for n in ds + fs]
    return sorted(out)


def test_backlog_gone():
    """The `backlog` add-on is removed from the kit (DTC-48): `--with backlog` is refused like any
    unknown add-on, with the same argparse message, and writes nothing. Seen failing first, on the
    kit that still had the add-on: "render --runtime node --with backlog: exit 0, want a refusal
    'invalid choice: 'backlog'', wrote [..., 'scripts/backlog/backlog.mjs', 'scripts/backlog/backlog.test.mjs']"
    (the same for render --runtime python and for addon, whose write was exactly those two files; the
    addon leg went with the subcommand), and
    "kit.ADDONS ('backlog', 'design-tokens') or addons/ still holds backlog". The message is compared
    with the one `--with nope` gets; design-tokens still works in test_addons, test_design_lint_job
    and test_addon_runtime."""
    for args in (("render", "--runtime", "node"), ("render", "--runtime", "python")):
        sub = args[0]
        d = repo("main")
        rc, out = kit_cli(*(args + ("--into", d, "--with", "backlog")))
        wrote = [p for p, _ in tree(d)]
        rc2, nope = kit_cli(*(args + ("--into", repo("main"), "--with", "nope")))
        label = " ".join(args)
        if rc == 0 or "invalid choice: 'backlog'" not in out or wrote:
            failures.append("%s --with backlog: exit %d, want a refusal 'invalid choice: 'backlog'', wrote %s: %s"
                            % (label, rc, wrote, out.strip()[-200:]))
        elif rc2 == 0 or out.replace("backlog", "nope").split("invalid choice")[1] != nope.split("invalid choice")[1]:
            failures.append("%s --with backlog: the message differs from any other unknown add-on's: %r vs %r"
                            % (label, out.strip()[-200:], nope.strip()[-200:]))
    if "backlog" in kit.ADDONS or os.path.exists(os.path.join(kit.ADDONS_DIR, "backlog")):
        failures.append("kit.ADDONS %s or addons/ still holds backlog" % (kit.ADDONS,))


def test_addon_subcommand_gone():
    """`kit.py addon` is removed: with design-tokens (the only add-on, and one that adds a ci job) it
    could only refuse. Seen failing first, on the kit that still had the subcommand: "kit.py addon
    --into DIR --with design-tokens: exit 1, want argparse's \"invalid choice: 'addon'\", wrote
    nothing: ... design-tokens adds a job to the kit's ci.yml, which addon does not write: use render
    or init -- nothing written"."""
    d = repo("main")
    rc, out = kit_cli("addon", "--into", d, "--with", "design-tokens")
    if rc == 0 or "invalid choice: 'addon'" not in out or tree(d):
        failures.append("kit.py addon --into DIR --with design-tokens: exit %d, want argparse's \"invalid choice: "
                        "'addon'\", nothing written: %s" % (rc, out.strip()[-300:]))
    if "addon" in next(a for a in kit.parser()._actions if isinstance(a, argparse._SubParsersAction)).choices:
        failures.append("kit.parser() still has an addon subcommand")


def test_addon_runtime():
    """An add-on that needs a runtime is refused for another, with nothing written: design-tokens'
    design-lint job runs `pnpm install --frozen-lockfile` and ESLint over the project's own
    package.json and eslint config, which a python repo has none of, so the job could never go
    green. Seen failing first: "render python --with design-tokens: exit 0, want a refusal" (it
    wrote ci.yml with the job and the add-on's files) and the same for init."""
    needle = "design-tokens needs --runtime node"
    d = repo("main")
    rc, out = kit_cli("render", "--into", d, "--runtime", "python", "--with", "design-tokens")
    if rc == 0 or needle not in out or "nothing written" not in out or tree(d):
        failures.append("render python --with design-tokens: exit %d, want a refusal naming %r, nothing written: %s"
                        % (rc, needle, out.strip()[:300]))
    d = repo("main")
    rc, out = kit_cli("init", "--into", d, "--runtime", "python", "--with", "design-tokens")
    if (rc == 0 or needle not in out or "nothing written" not in out or tree(d)
            or run(["git", "-C", d, "rev-parse", "--verify", "-q", "HEAD"])[0] == 0):
        failures.append("init python --with design-tokens: exit %d, want a refusal, nothing written, no commit: %s"
                        % (rc, out.strip()[:300]))
    # Control: node takes it (test_addons runs the whole path), and python without the add-on is
    # untouched.
    d = repo("main")
    rc, out = kit_cli("render", "--into", d, "--runtime", "node", "--with", "design-tokens")
    if rc or "design-lint" not in load(d, kit.CI):
        failures.append("control render node --with design-tokens: exit %d: %s" % (rc, out.strip()[:300]))
    d = repo("main")
    rc, out = kit_cli("render", "--into", d, "--runtime", "python")
    if rc:
        failures.append("control render python: exit %d: %s" % (rc, out.strip()[:300]))


STUB_PNPM = '#!/bin/sh\necho "$PWD $*" >> %s\n%s'
INSTALLED = "mkdir -p node_modules/eslint node_modules/eslint-plugin-tailwindcss node_modules/tailwindcss\n"
BROKEN = 'echo "ERR_PNPM_FROZEN_LOCKFILE_WITH_OUTDATED_LOCKFILE" >&2\nexit 1\n'


def test_deps():
    """kit.lint_modules over a stub pnpm that logs its argv and either lays down node_modules or
    fails; then the CLI and test_design_tokens.py in an empty network namespace."""
    root = sandbox.mkdtemp("kit-deps-")
    log = os.path.join(root, "pnpm.log")

    def stub(name, body):
        p = os.path.join(root, name)
        write(root, name, STUB_PNPM % (log, body))
        os.chmod(p, 0o755)
        return lambda _: p

    def calls():
        return load(root, "pnpm.log").splitlines() if os.path.exists(log) else []

    def lint(cache, **kw):
        """(node_modules or None, the code, why): code None when it is ready."""
        r, err = in_process(kit.lint_modules, cache, **kw)
        if err:
            return None, "raised", err
        return (r[0],) + (r[1] or (None, ""))

    up = lambda: True  # noqa: E731
    none = lambda _: None  # noqa: E731
    cache = os.path.join(root, "cache")
    # The add-on's own lint-deps (plugins/design/..., the user's folder) is not in every checkout: the cases run on a toy one, and the
    # lockfile missing is a NOT RUN, never a crash. Seen failing first: FileNotFoundError: .../design-tokens/lint-deps/pnpm-lock.yaml.
    real_deps, kit.LINT_DEPS = kit.LINT_DEPS, os.path.join(root, "lint-deps")
    mods, code, why = lint(cache, find=stub("ok", INSTALLED), reachable=up)
    if mods is not None or code != kit.NOT_RUN or "pnpm-lock.yaml" not in str(why) or calls():
        failures.append("lint_modules, no lockfile: %r, want (None, %d, a reason naming pnpm-lock.yaml) and no pnpm call" % ((mods, code, why), kit.NOT_RUN))
    write(root, os.path.join("lint-deps", "package.json"), "{}\n")
    write(root, os.path.join("lint-deps", "pnpm-lock.yaml"), "lockfileVersion: '9.0'\n")
    for label, kw, want in (("no pnpm", dict(find=none, reachable=up), kit.NOT_RUN),
                            ("registry unreachable", dict(find=stub("ok", INSTALLED), reachable=lambda: False), kit.NOT_RUN)):
        mods, code, why = lint(cache, **kw)
        if mods is not None or code != want or not why or calls() or os.path.exists(cache):
            failures.append("lint_modules, %s: %r, want (None, %d, a reason), pnpm called %s, cache made %s"
                            % (label, (mods, code, why), want, bool(calls()), os.path.exists(cache)))
    # Reachable, and the install fails: a FAIL, never a WARN, and no entry left behind.
    mods, code, why = lint(cache, find=stub("broken", BROKEN), reachable=up)
    left = [e for e in os.listdir(cache) if e != "store"] if os.path.isdir(cache) else []
    if mods is not None or code != 1 or "ERR_PNPM_FROZEN_LOCKFILE" not in why or left:
        failures.append("lint_modules, install fails: %r, left %r, want (None, 1, pnpm's message) and nothing" % ((mods, code, why), left))
    # Installs: frozen, ignoring scripts, its store inside the cache; the second call runs no pnpm.
    mods, err, _ = lint(cache, find=stub("ok", INSTALLED), reachable=up)
    lock = os.path.join(kit.LINT_DEPS, "pnpm-lock.yaml")
    with open(lock, "rb") as f:
        key = hashlib.sha256(f.read()).hexdigest()[:12]
    want = os.path.join(cache, key, "node_modules")
    if mods != want or not all(os.path.isdir(os.path.join(mods, n)) for n in kit.LINT_NEEDED):
        failures.append("lint_modules, installs: %r, want %s holding %s" % ((mods, err), want, kit.LINT_NEEDED))
    line = calls()[-1]
    for needle in ("install", "--frozen-lockfile", "--ignore-scripts", "--store-dir " + os.path.join(cache, "store")):
        if needle not in line:
            failures.append("lint_modules, installs: pnpm ran %r without %r" % (line, needle))
    for rel in ("package.json", "pnpm-lock.yaml"):
        if not os.path.exists(os.path.join(cache, key, rel)):
            failures.append("lint_modules, installs: the entry lacks %s" % rel)
    n = len(calls())
    again, _, _ = lint(cache, find=none, reachable=lambda: False)
    if again != want or len(calls()) != n:
        failures.append("lint_modules, a second call: %r after %d pnpm call(s), want %s with no new call" % (again, len(calls()) - n, want))
    # An entry that lacks a package is not ready: it installs again over it.
    shutil.rmtree(os.path.join(want, "tailwindcss"))
    again, _, _ = lint(cache, find=stub("ok", INSTALLED), reachable=up)
    if again != want or len(calls()) != n + 1 or not os.path.isdir(os.path.join(want, "tailwindcss")):
        failures.append("lint_modules, an entry missing tailwindcss: %r, %d new call(s), want a reinstall" % (again, len(calls()) - n))
    kit.LINT_DEPS = real_deps

    # The CLI and the add-on's test, offline for real: no pnpm call can reach a registry.
    ok, said = sandbox.unshare_ok()
    if not ok:
        failures.append("unshare -rn gives no empty network namespace (%s): the offline cases did not run" % said)
        return
    empty = os.path.join(root, "empty-cache")
    off = {k: v for k, v in env().items() if k != "DESIGN_LINT_NODE_MODULES"}
    off["PLASMA_DESIGN_LINT_CACHE"] = empty
    for label, script in (("kit.py deps", ["kit.py", "deps"]), ("test_design_tokens.py", ["test_design_tokens.py"])):
        r = subprocess.run(list(sandbox.UNSHARE) + [sys.executable, os.path.join(KIT, script[0])] + script[1:],
                           env=off, capture_output=True, text=True)
        out = r.stdout + r.stderr
        if r.returncode != kit.NOT_RUN or "NOT RUN" not in out:
            failures.append("%s offline with an empty cache: exit %d, want %d with 'NOT RUN': %s"
                            % (label, r.returncode, kit.NOT_RUN, out.strip()[-600:]))


def test_add_ci_jobs_missing_file():
    """A registered add-on whose ci job file is missing is an exit naming the file. The silent skip
    served only the removed `pr` path (an add-on directory from a plasma commit that predates the
    job); a render or init now always reads the current tree, so a missing file is a broken add-on
    and a ci.yml without its job would pass for a complete one. Seen failing first, on a3a2777: "add_ci_jobs
    with design-tokens's job file missing: returned a ci.yml without the job, want an exit naming
    .../addons/design-tokens/ci/design-lint.yml". Control: an add-on with no registered job
    (ADDON_CI_JOBS has no entry) still adds none."""
    kit_files = kit.render(kit.FILES, kit.variant("node"), "main")
    empty = sandbox.mkdtemp("kit-nojob-")
    os.makedirs(os.path.join(empty, "design-tokens"))
    want = os.path.join(empty, "design-tokens", "ci", "design-lint.yml")
    try:
        kit.add_ci_jobs(kit_files, empty, ["design-tokens"])
        failures.append("add_ci_jobs with design-tokens's job file missing: returned a ci.yml without the job, "
                        "want an exit naming %s" % want)
    except SystemExit as e:
        if want not in str(e.code):
            failures.append("add_ci_jobs with design-tokens's job file missing: exit %r does not name %s" % (e.code, want))
    if kit.add_ci_jobs(kit_files, empty, ["no-such-addon"]) != kit_files:
        failures.append("add_ci_jobs for an add-on with no registered job changed ci.yml")


def test_repeated_addon():
    """A repeated --with is one --with. Seen failing first (round 10, kit-scaffold): `render --runtime
    node --with design-tokens --with design-tokens` exit 0 wrote a ci.yml with two `design-lint:` job
    keys and `needs: [project, gitleaks, workflow-security, design-lint, design-lint]`, which GitHub
    rejects; init goes through the same path."""
    for cmd in ("render", "init"):
        d = repo("main")
        rc, out = kit_cli(cmd, "--into", d, "--runtime", "node", "--with", "design-tokens", "--with", "design-tokens")
        if rc:
            failures.append("%s node with --with design-tokens twice: exit %d: %s" % (cmd, rc, out.strip()[:300]))
            continue
        text = load(d, CI_YML)
        keys = re.findall(r"^  design-lint:$", text, re.M)
        needs = re.search(r"^    needs: \[([^\]\n]*)\]$", text, re.M).group(1).split(", ")
        if len(keys) != 1 or needs.count("design-lint") != 1:
            failures.append("%s node with --with design-tokens twice: %d design-lint job keys, needs %s, want one each"
                            % (cmd, len(keys), needs))
        elif cmd == "render" and text != load(plain_with_addon(), CI_YML):
            failures.append("render with --with design-tokens twice: ci.yml differs from the one with a single --with")


def plain_with_addon():
    d = repo("main")
    kit_cli("render", "--into", d, "--runtime", "node", "--with", "design-tokens")
    return d


def snap(p):
    """What 'nothing written' compares for a path: its tree and the text of each regular file, or the
    text of a file, or the link target, or None when it is missing."""
    if os.path.islink(p) or not os.path.exists(p):
        return (os.readlink(p) if os.path.islink(p) else None,)
    if os.path.isfile(p):
        return (open(p, "rb").read(),)
    return (tree(p), [(r, open(os.path.join(p, r), "rb").read()) for r, link in tree(p) if not link and os.path.isfile(os.path.join(p, r))])


def refused(label, cmd, d, runtime, needles, watch=(), environ=None, args=()):
    """Run `kit.py cmd --into d` and fail unless it exits 1 with every needle and "nothing written"
    in its output and no traceback, neither d nor any path in `watch` (outside the repo) changed, and
    no commit was made."""
    before = [snap(p) for p in (d, *watch)]
    r = subprocess.run([sys.executable, os.path.join(KIT, "kit.py"), cmd, "--into", d, "--runtime", runtime] + list(args),
                       env=environ or env(), capture_output=True, text=True)
    out = re.sub(r"\x1b\[[0-9;]*m", "", r.stdout + r.stderr)
    made = run(["git", "-C", d, "rev-parse", "--verify", "-q", "HEAD"])[0] == 0
    changed = [i for i, p in enumerate((d, *watch)) if snap(p) != before[i]]
    miss = [n for n in list(needles) + ["nothing written"] if n not in out]
    if r.returncode != 1 or "Traceback" in out or miss or changed or made:
        failures.append("%s %s over %s: exit %d, missing %s, traceback %s, changed %s (0 is the repo), commit made %s: %s"
                        % (cmd, runtime, label, r.returncode, miss, "Traceback" in out, changed, made, out.strip()[-300:]))


def test_ancestor_refusal():
    """render and init refuse before writing when an ancestor of a kit path is not a real directory:
    a file, a dangling symlink, or a symlink out of the repo, naming it, with nothing written. Seen
    failing first (round 10, kit-scaffold): a file at .github/workflows made render exit 1 with
    "FileExistsError: [Errno 17] File exists: .../.github/workflows" after it wrote
    .github/dependabot.yml and two more files; a dangling .github made it "FileNotFoundError:
    [Errno 2] No such file or directory: .../.github/ISSUE_TEMPLATE", both tracebacks, since
    write_tree checked only each leaf with lexists."""
    for cmd in ("render", "init"):
        d = repo("main")
        write(d, ".github/workflows", "mine\n")
        refused("a file at .github/workflows", cmd, d, "node", [".github/workflows"])
        d = repo("main")
        os.symlink("nowhere", os.path.join(d, ".github"))
        refused("a dangling symlink at .github", cmd, d, "node", [".github"])
        d = repo("main")
        out = sandbox.mkdtemp("kit-outside-")
        os.symlink(out, os.path.join(d, ".github"))
        refused("a symlink at .github to a directory outside", cmd, d, "node", [".github"], watch=[out])
        if not os.path.isdir(kit.ADDONS_DIR):  # the add-on is the design plugin's (plugins/design, the user's own folder)
            not_run.append("NOT RUN, NOT ARMED: %s is not in this checkout, so a file at tools (the add-on's directory) was not tried" % kit.ADDONS_DIR)
            continue
        d = repo("main")
        write(d, "tools", "mine\n")
        refused("a file at tools, the design-tokens add-on's directory", cmd, d, "node", ["tools"],
                args=["--with", "design-tokens"])


def test_gitignore_not_a_file():
    """init refuses before writing when the repo's .gitignore is not a regular file: a directory, a
    dangling symlink, a symlink to a file outside the repo (read and then written through), or text
    that is not UTF-8. Seen failing first (round 10, kit-scaffold): a directory "IsADirectoryError:
    [Errno 21] Is a directory: .../.gitignore" after write_tree had written the kit, and a rerun then
    said "already has ... -- nothing written"; a dangling link, the same traceback class; a link to
    a file outside, exit 0, the outside file gained "node_modules/" and the commit held the link;
    "UnicodeDecodeError: 'utf-8' codec can't decode byte 0xe9" for the latin-1 text."""
    for runtime in ("node", "python"):
        d = repo("main")
        os.mkdir(os.path.join(d, ".gitignore"))
        refused("a .gitignore directory", "init", d, runtime, [".gitignore"])
        d = repo("main")
        os.symlink("nowhere", os.path.join(d, ".gitignore"))
        refused("a dangling .gitignore symlink", "init", d, runtime, [".gitignore"])
        d = repo("main")
        outside = os.path.join(sandbox.mkdtemp("kit-outside-"), "shared_ignore")
        write(os.path.dirname(outside), "shared_ignore", "*.log\n")
        os.symlink(outside, os.path.join(d, ".gitignore"))
        refused("a .gitignore symlink to a file outside", "init", d, runtime, [".gitignore"], watch=[outside])
        d = repo("main")
        with open(os.path.join(d, ".gitignore"), "wb") as f:
            f.write(b"# caf\xe9\nfoo\n")
        refused("a latin-1 .gitignore", "init", d, runtime, [".gitignore"])


def test_init_identity():
    """init checks for a git identity before it writes: without one the first commit fails after the
    kit is staged. Seen failing first (round 10, kit-scaffold): "git commit -q -m chore: initial
    commit with plasma repo kit ...: exit 128: Author identity unknown", the kit staged, HEAD
    unresolved, and every rerun "already has ... -- nothing written". useConfigOnly makes the missing
    identity independent of the machine's hostname; the control, with GIT_AUTHOR_* and
    GIT_COMMITTER_* set, commits."""
    bare = {k: v for k, v in env().items() if not k.startswith("GIT_AUTHOR") and not k.startswith("GIT_COMMITTER")}
    bare.pop("EMAIL", None)
    bare.update(HOME=sandbox.mkdtemp("kit-home-"), GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="user.useConfigOnly",
                GIT_CONFIG_VALUE_0="true")
    for runtime in ("node", "python"):
        d = repo("main")
        refused("no git identity", "init", d, runtime, ["user.name", "user.email"], environ=bare)
    d = repo("main")
    rc = subprocess.run([sys.executable, os.path.join(KIT, "kit.py"), "init", "--into", d, "--runtime", "node"],
                        env=env(), capture_output=True, text=True).returncode
    if rc:
        failures.append("control init with an identity in the environment: exit %d" % rc)


def test_branch_name():
    """A default branch the kit's text cannot carry is refused by render and init, naming it, before
    anything is written. Seen failing first (round 10, kit-scaffold): `x]y` rendered `branches: [x]y]`
    in ci.yml, exit 0, "ParserError: expected <block end>, but found '<scalar>'" from yaml.safe_load;
    `rel,v2` rendered `branches: [rel,v2]`, which loads as the two branches rel and v2, so a push to
    rel,v2 ran no CI; the same name is also written unquoted into lefthook.yml, so
    `a"b$c` is refused too. Control: a name with / . - _ is kept and check_render finds it in both
    files."""
    for branch in ("x]y", "rel,v2", 'a"b$c'):
        for cmd in ("render", "init"):
            d = sandbox.mkdtemp("kit-branch-")
            run(["git", "init", "-q", d])
            run(["git", "-C", d, "symbolic-ref", "HEAD", "refs/heads/" + branch])
            refused("the branch %s" % branch, cmd, d, "node", [branch])
    good = "feature/v2.1-a_b"
    d = repo("main")
    run(["git", "-C", d, "symbolic-ref", "HEAD", "refs/heads/" + good])
    rc, out = kit_cli("render", "--into", d, "--runtime", "node")
    if rc:
        failures.append("control render on branch %s: exit %d: %s" % (good, rc, out.strip()[:300]))
    else:
        failures.extend("control render on branch %s: %s" % (good, m) for m in check_render(d, "node", good))


NPM_FILES = sorted((".github/ISSUE_TEMPLATE/ticket.yml", ".github/PULL_REQUEST_TEMPLATE.md", ".github/dependabot.yml",
                    ".github/workflows/checks.yml", ".github/workflows/ci.yml", ".github/zizmor.yml", "lefthook.yml"))
NPM_ARGS = ("--runtime", "node", "--package-manager", "npm")


def files_of(d):
    """{path relative to d: text} of every file in d, the .git left out."""
    out = {}
    for top, dirs, names in os.walk(d):
        dirs[:] = [x for x in dirs if x != ".git"]
        for n in names:
            out[os.path.relpath(os.path.join(top, n), d)] = load(top, n)
    return out


def unpinned(d):
    """Each `uses:` of the workflows in d that is neither a local path nor pinned: an action by a
    40-character commit hash, a docker image by digest."""
    out = []
    wf = os.path.join(d, ".github", "workflows")
    for name in sorted(os.listdir(wf)):
        doc = yaml.safe_load(load(wf, name))
        for job_id, job in doc["jobs"].items():
            for ref in [job.get("uses")] + [s.get("uses") for s in job.get("steps", [])]:
                if not ref or ref.startswith("./"):
                    continue
                if not (re.search(r"@[0-9a-f]{40}\Z", ref) or (ref.startswith("docker://") and "@sha256:" in ref)):
                    out.append("%s job %s uses %s, not pinned by a full commit hash" % (name, job_id, ref))
    return out


def step_script(d, name):
    """The `run:` text of the step called `name` in the rendered checks.yml, or None."""
    doc = yaml.safe_load(load(d, ".github/workflows/checks.yml"))
    for job in doc["jobs"].values():
        for s in job["steps"]:
            if s.get("name") == name:
                return s["run"]
    return None


def run_step_script(script, project, files, npm_fails=()):
    """(exit, output, npm calls) of a `run:` script as the runner runs it (`bash -e`), in a toy project
    holding `files`. Its PATH holds only node, bash and a fake npm that logs its arguments and fails
    for the scripts in npm_fails. GITHUB_OUTPUT is a file there; its text is the 4th item."""
    box = sandbox.mkdtemp("kit-npm-step-")
    bins = os.path.join(box, "bin")
    os.makedirs(bins)
    for tool in ("node", "bash"):
        os.symlink(shutil.which(tool), os.path.join(bins, tool))
    calls = os.path.join(box, "calls")
    with open(os.path.join(bins, "npm"), "w") as f:
        f.write('#!%s\necho "$*" >> "%s"\ncase " %s " in *" $2 "*) exit 1 ;; esac\n'
                % (shutil.which("bash"), calls, " ".join(npm_fails)))
    os.chmod(os.path.join(bins, "npm"), 0o755)
    proj = os.path.join(box, "project")
    os.makedirs(proj)
    for rel, text in files.items():
        with open(os.path.join(proj, rel), "w", encoding="utf-8") as f:
            f.write(text)
    gh_out = os.path.join(box, "github_output")
    open(gh_out, "w").close()
    r = subprocess.run([shutil.which("bash"), "-e", "-c", script], cwd=proj, capture_output=True, text=True,
                       env={"PATH": bins, "GITHUB_OUTPUT": gh_out})
    log = open(calls).read().splitlines() if os.path.exists(calls) else []
    return r.returncode, r.stdout + r.stderr, log, open(gh_out).read()


def test_node_npm():
    """The node-npm variant (`render --runtime node --package-manager npm`): the common files, an npm
    checks.yml and an npm dependabot.yml, and nothing of another variant. Seen failing first (before
    files/node-npm existed): "render node-npm: exit 1: no variant node-npm in repo-kit/files"; and the
    variant check named no valid ones: "unknown variant: output does not name node-npm, node-pnpm and
    python-uv".
    Controls: an `actions/checkout@v4` planted into the rendered checks.yml is reported by unpinned();
    a script step run over a package.json with no lint, typecheck, build or test script exits 1 with
    "ran 0 of 4"; a package.json that does not parse and a script that fails exit non-zero."""
    for args, needle in ((("--runtime", "node", "--package-manager", "yarn"), "no variant node-yarn"),
                         (("--runtime", "python", "--package-manager", "npm"), "no variant python-npm"),
                         (("--runtime", "node", "--package-manager", "pnpm/../../files/python-uv"), "no variant")):
        u = repo("main")
        rc, out = kit_cli("render", "--into", u, *args)
        if rc == 0 or needle not in out or any(v not in out for v in ("node-npm", "node-pnpm", "python-uv")):
            failures.append("unknown variant %s: exit %d, output does not name node-npm, node-pnpm and python-uv "
                            "after %r: %s" % (args[-1], rc, needle, out.strip()))
        elif os.listdir(u) != [".git"]:
            failures.append("unknown variant %s: refused, but wrote %s" % (args[-1], sorted(os.listdir(u))))
    d = repo("main")
    rc, out = kit_cli("render", "--into", d, *NPM_ARGS)
    if rc:
        failures.append("render node-npm: exit %d: %s" % (rc, out.strip()))
        return
    got = files_of(d)
    if sorted(got) != NPM_FILES:
        failures.append("render node-npm wrote %s, want %s" % (sorted(got), NPM_FILES))
    if "pnpm-workspace.yaml" in got:
        failures.append("render node-npm: pnpm-workspace.yaml leaked in from the pnpm variant")
    for rel in (".github/workflows/checks.yml", ".github/dependabot.yml"):
        if rel in got and re.search(r"pnpm|minimumReleaseAge", got[rel]):
            failures.append("render node-npm: %s mentions pnpm or minimumReleaseAge" % rel)
    failures.extend("node-npm/main: %s" % m for m in check_render(d, "node-npm", "main"))
    deps = yaml.safe_load(got.get(".github/dependabot.yml", "updates: []"))["updates"]
    if [e["package-ecosystem"] for e in deps] != ["npm", "github-actions"]:
        failures.append("node-npm dependabot ecosystems %s, want ['npm', 'github-actions']"
                        % [e["package-ecosystem"] for e in deps])
    failures.extend("node-npm: %s" % m for m in unpinned(d))
    if ".github/workflows/checks.yml" in got:
        planted = sandbox.mkdtemp("kit-plant-")
        shutil.copytree(d, planted, dirs_exist_ok=True)
        with open(os.path.join(planted, ".github", "workflows", "checks.yml"), "a", encoding="utf-8") as f:
            f.write("      - uses: actions/checkout@v4\n")
        expect("unpinned action in checks.yml", unpinned(planted), "uses actions/checkout@v4, not pinned")
        wf = yaml.safe_load(got[".github/workflows/checks.yml"])
        if sorted(wf["jobs"]) != ["checks"] or wf["jobs"]["checks"].get("name") != "Lint, typecheck, build, test":
            failures.append("node-npm checks.yml jobs %s: ci.yml's `project` job calls this file" % sorted(wf["jobs"]))

    again = repo("main")
    rc, out = kit_cli("render", "--into", again, *NPM_ARGS)
    if rc or files_of(again) != got:
        failures.append("render node-npm twice: exit %d, the two trees differ: %s" % (
            rc, sorted(k for k in set(got) | set(files_of(again)) if got.get(k) != files_of(again).get(k))))

    # node-npm has no skeleton, so init refuses it before writing; the design-tokens add-on runs pnpm,
    # so render refuses that pair. Seen failing first (the checks absent from kit.py): "init node-npm: exit 1,
    # not the refusal ... KeyError" and "render node-npm --with design-tokens: exit 0, want a refusal".
    for label, cmd, needle in (("init node-npm", ("init", "--into", None) + NPM_ARGS, "init writes a project skeleton"),
                               ("render node-npm --with design-tokens",
                                ("render", "--into", None) + NPM_ARGS + ("--with", "design-tokens"),
                                "design-tokens needs the node-pnpm variant")):
        u = repo("main")
        rc, out = kit_cli(*[u if x is None else x for x in cmd])
        if rc == 0 or needle not in out or "Traceback" in out or os.listdir(u) != [".git"]:
            failures.append("%s: exit %d, want a refusal naming %r and nothing written (%s): %s"
                            % (label, rc, needle, sorted(os.listdir(u)), out.strip()[-300:]))
    # The pnpm default is untouched: --runtime node alone is still node-pnpm.
    p = repo("main")
    rc, out = kit_cli("render", "--into", p, "--runtime", "node")
    if rc or "pnpm-workspace.yaml" not in files_of(p):
        failures.append("render --runtime node: exit %d, no pnpm-workspace.yaml: the default variant changed: %s" % (rc, out.strip()))

    # actionlint and zizmor, as on PATH. Absent is NOT RUN, NOT ARMED: neither a pass nor a failure.
    for tool, cmd in (("actionlint", ["actionlint"]),
                      ("zizmor", ["zizmor", "--offline", "--config", ".github/zizmor.yml", "."])):
        exe = shutil.which(tool)
        if exe is None:
            print("NOT RUN, NOT ARMED: %s is not on PATH, so the node-npm workflows were not run through it" % tool)
            continue
        rc, out = run([exe] + cmd[1:], cwd=d)
        if rc:
            failures.append("%s on node-npm/main: exit %d: %s" % (tool, rc, out.strip()[-1500:]))

    # The steps' own scripts, run in toy projects.
    pick, runner = "Choose the Node version", "Run the project's scripts"
    for label, files, want in (("an .nvmrc", {".nvmrc": "22\n", "package.json": "{}"}, "file=.nvmrc"),
                               ("engines.node", {"package.json": '{"engines": {"node": ">=22"}}'}, "file=package.json"),
                               ("neither", {"package.json": "{}"}, "file=\n")):
        script = step_script(d, pick)
        if script is None:
            failures.append("node-npm checks.yml has no step %r" % pick)
            break
        rc, out, _, outputs = run_step_script(script, None, files)
        if rc or (want not in outputs + "\n" if want.endswith("\n") else want not in outputs.splitlines()):
            failures.append("node version from %s: exit %d, outputs %r, want %r: %s" % (label, rc, outputs, want, out.strip()))
    script = step_script(d, runner)
    if script is None:
        failures.append("node-npm checks.yml has no step %r" % runner)
        return
    pj = lambda *names: '{"scripts": {%s}}' % ", ".join('"%s": "x"' % n for n in names)  # noqa: E731
    rc, out, calls, _ = run_step_script(script, None, {"package.json": pj("dev", "build", "lint", "typecheck")})
    if rc or calls != ["run lint", "run typecheck", "run build"] or "SKIP test" not in out or "ran 3 of 4" not in out:
        failures.append("scripts lint, typecheck, build: exit %d, npm calls %s, want the three and a SKIP test line "
                        "and 'ran 3 of 4': %s" % (rc, calls, out.strip()))
    rc, out, calls, _ = run_step_script(script, None, {"package.json": pj("dev", "start")})
    if rc != 1 or calls or "ran 0 of 4" not in out:
        failures.append("control no check script: exit %d, npm calls %s, want exit 1, no call and 'ran 0 of 4': %s"
                        % (rc, calls, out.strip()))
    rc, out, calls, _ = run_step_script(script, None, {"package.json": "{not json"})
    if rc == 0 or calls:
        failures.append("control package.json that does not parse: exit %d, npm calls %s, want a failure: %s" % (rc, calls, out.strip()))
    rc, out, calls, _ = run_step_script(script, None, {"package.json": pj("lint", "typecheck")}, npm_fails=("lint",))
    if rc == 0 or calls != ["run lint"]:
        failures.append("control a failing lint: exit %d, npm calls %s, want exit non-zero and only 'run lint'" % (rc, calls))


def main():
    # The in-process calls (render_at) run git with this environment. An inherited GIT_DIR (a
    # hook, a rebase) sent them to that repo: with GIT_DIR naming a throwaway repo, test_init's git
    # archive failed "tar: This does not look like a tar archive".
    for k in [k for k in os.environ if k.startswith("GIT_")]:
        del os.environ[k]
    test_groups()
    if os.name == "nt":
        test_ci_gitleaks() if shutil.which("sh") else not_run.append("NOT RUN, NOT ARMED: sh is not on PATH, so githooks/ci-local was not run")
        test_lefthook()
        not_run.append("NOT RUN, NOT ARMED: the other cases compare POSIX paths and start POSIX stand-ins, so on Windows only the concurrency groups, the new commits' scan of plasma's own ci.yml, githooks/ci-local and the lefthook hook are looked at")
        return report()
    test_tracked()
    fixtures = test_render()
    test_node_npm()
    test_lint(fixtures)
    test_paths()
    test_lefthook()
    test_ci_gitleaks()
    test_aggregate()
    test_init()
    test_scaffold_only()
    test_gitignore()
    test_skill()
    if os.path.isdir(kit.ADDONS_DIR):
        test_addons()
        test_addon_runtime()
        test_design_lint_job()
        test_repeated_addon()
    else:  # the add-ons are the design plugin's (plugins/design, the user's own folder): not in every checkout
        not_run.append("NOT RUN, NOT ARMED: %s is not in this checkout, so the add-on cases (addons, runtime, design lint job, repeated add-on) did not run" % kit.ADDONS_DIR)
    test_backlog_gone()
    test_addon_subcommand_gone()
    test_ancestor_refusal()
    test_gitignore_not_a_file()
    test_init_identity()
    test_branch_name()
    test_add_ci_jobs_missing_file()
    test_deps()
    report()


def report():
    sys.stdout.reconfigure(errors="replace")  # lefthook draws boxes, which a Windows console's encoding cannot print
    for m in failures:
        print("FAIL", m)
    print("%d failure(s)" % len(failures))
    for m in not_run:
        print(m)
    sandbox.cleanup(failures)
    sys.exit(1 if failures else 77 if not_run else 0)


if __name__ == "__main__":
    main()
