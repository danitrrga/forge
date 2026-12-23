#!/usr/bin/env python3
"""The project skeleton `kit.py init` writes (repo-kit/skeleton/<variant>/), run as CI runs it.

The defect, found by a live test on a private repo: `init --runtime python` made a first
commit with no pyproject.toml, so the first CI run on main failed in "Project / Tests" (checks.yml
runs `uv sync --locked` then `uv run pytest`). Non-negotiable 7 allows two fixes, a job that says
NOT RUN or a project that gives it something to run; a job that skips its own steps ends as a green
check and "All checks" counts it as a pass, so init writes the skeleton instead.

Each runtime is `kit.py init`ed into a toy repo (README only), and the commands of checks.yml run in
the first commit's tree:
  python  uv sync --locked, then uv run --locked pytest, which must print "1 passed"
  node    pnpm install --frozen-lockfile, then pnpm run test, which must print "pass 1"
Controls, each in a copy of that tree, each of which must FAIL naming what it broke:
  python  no pyproject.toml (what the first commit was)   "No `pyproject.toml` found"
          no uv.lock                                      "Unable to find lockfile"
          no tests/                                       exit 5, "no tests ran"
  node    no package.json (what the first commit was)     "No package.json"
          no test script                                  "Missing script: test"
          no test/ (and an empty one)                     exit 1, "no tests ran"
The node skeleton has no pnpm-lock.yaml: with no dependency `pnpm install --frozen-lockfile` over a
project with none exits 0 ("Already up to date"), measured with pnpm 10.32.1, the version package.json
pins; the python one needs uv.lock, which holds pytest and its five dependencies.
`node --test` exits 0 when it finds no test (measured with node 26.8.1 on an empty `test/`: "tests 0",
exit 0), so the node skeleton's test script is scripts/run-tests.mjs, which runs it with the TAP
reporter and exits 1 with "no tests ran" when "# tests" is 0, where pytest exits 5. Controls below.
Keeping tests is still the project's; a project that moves to another runner replaces the script.
A repo that already holds its own pyproject.toml or package.json gets no skeleton (test_kit.py).

No uv, or no route to pypi.org, makes the python half NOT RUN; no pnpm makes the node half NOT RUN:
exit 77, which `plasma test` shows as a WARN, never a pass. A half that can run and fails is a FAIL.
Nothing lands outside TMPDIR: uv's cache and interpreters and pnpm's store live in the toy's sandbox."""
import os
import re
import shutil
import socket
import subprocess
import sys

KIT = os.path.dirname(os.path.realpath(__file__))
PLASMA = os.path.dirname(KIT)
sys.path.insert(0, os.path.join(PLASMA, "tests"))
sys.path.insert(0, KIT)
import kit  # noqa: E402
import sandbox  # noqa: E402

failures, not_run = [], []


def env(box):
    e = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    e.update(sandbox.GIT_ENV, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
             GIT_COMMITTER_EMAIL="t@t", NO_COLOR="1", PYTHONDONTWRITEBYTECODE="1",
             UV_CACHE_DIR=os.path.join(box, "uv-cache"), UV_PYTHON_INSTALL_DIR=os.path.join(box, "uv-python"),
             npm_config_store_dir=os.path.join(box, "pnpm-store"), npm_config_cache_dir=os.path.join(box, "pnpm-cache"),
             npm_config_state_dir=os.path.join(box, "pnpm-state"), npm_config_update_notifier="false",
             npm_config_manage_package_manager_versions="false", CI="true")
    return e


def run(args, cwd, box):
    r = subprocess.run(args, cwd=cwd, env=env(box), capture_output=True, text=True)
    return r.returncode, re.sub(r"\x1b\[[0-9;]*m", "", r.stdout + r.stderr)


def reachable(host):
    try:
        socket.create_connection((host, 443), timeout=5).close()
        return True
    except OSError:
        return False


def first_commit(runtime, box):
    """`kit.py init --runtime` into a toy repo holding a README; the committed tree, checked out."""
    d = os.path.join(box, "init-" + runtime)
    os.makedirs(d)
    run(["git", "init", "-q", "-b", "main", d], d, box)
    with open(os.path.join(d, "README.md"), "w") as f:
        f.write("# toy\n")
    rc, out = run([sys.executable, os.path.join(KIT, "kit.py"), "init", "--into", d, "--runtime", runtime], d, box)
    if rc:
        failures.append("init --runtime %s: exit %d: %s" % (runtime, rc, out.strip()))
        return None
    return d


def copy_without(d, box, name, *drop):
    c = os.path.join(box, "ctl-" + name)
    shutil.copytree(d, c, ignore=shutil.ignore_patterns(".git", ".venv", "node_modules"))
    for rel in drop:
        p = os.path.join(c, rel)
        if os.path.isdir(p):
            shutil.rmtree(p)
        elif os.path.exists(p):  # the first commit without the skeleton lacks them already
            os.remove(p)
    return c


def check(label, cmds, d, box, want):
    """Every command exits 0 and the last one's output holds `want`."""
    out = ""
    for cmd in cmds:
        rc, out = run(cmd, d, box)
        if rc:
            failures.append("%s: %s exit %d: %s" % (label, " ".join(cmd), rc, out.strip()[-700:]))
            return
    if want not in out:
        failures.append("%s: the output lacks %r: %s" % (label, want, out.strip()[-400:]))
    else:
        print("%s: %s" % (label, want))


def control(label, cmds, c, box, needle, code=None):
    """The commands fail (the last with `code` when given), naming `needle`."""
    for cmd in cmds:
        rc, out = run(cmd, c, box)
    if rc == 0 or needle not in out or (code is not None and rc != code):
        failures.append("control %s: exit %d (want %s), the output lacks %r: %s"
                        % (label, rc, code if code is not None else "non-zero", needle, out.strip()[-500:]))


def python_half(box):
    if not shutil.which("uv"):
        not_run.append("uv is not on PATH")
        return
    if not reachable("pypi.org"):
        not_run.append("pypi.org cannot be reached")
        return
    d = first_commit("python", box)
    if d is None:
        return
    sync, test = ["uv", "sync", "--locked"], ["uv", "run", "--locked", "pytest"]
    check("python first commit", [sync, test], d, box, "1 passed")
    control("python, no pyproject.toml", [sync], copy_without(d, box, "py1", "pyproject.toml"), box,
            "No `pyproject.toml` found")
    control("python, no uv.lock", [sync], copy_without(d, box, "py2", "uv.lock"), box, "Unable to find lockfile")
    control("python, no tests", [sync, test], copy_without(d, box, "py3", "tests"), box, "no tests ran", code=5)


def node_half(box):
    if not shutil.which("pnpm"):
        not_run.append("pnpm is not on PATH")
        return
    d = first_commit("node", box)
    if d is None:
        return
    install, test = ["pnpm", "install", "--frozen-lockfile"], ["pnpm", "run", "test"]
    check("node first commit", [install, test], d, box, "pass 1")
    # `pnpm install --frozen-lockfile` over no package.json exits 0 ("No projects found"): it is
    # the test step that fails, as it did on the first commit before the skeleton.
    control("node, no package.json", [install, test], copy_without(d, box, "n1", "package.json"), box, "No package.json")
    c = copy_without(d, box, "n3")
    with open(os.path.join(c, "package.json"), "w") as f:
        f.write('{"name": "project", "version": "0.0.0", "private": true}\n')
    control("node, no test script", [test], c, box, "Missing script: test")
    # `node --test` exits 0 over no test (measured with node 26.8.1: "tests 0"), which is what a
    # project that deletes its smoke test and adds none would have kept green. Seen failing first,
    # before the skeleton's test script counted: "control node, no tests: exit 0 (want 1), the
    # output lacks 'no tests ran': ... tests 0 ... pass 0". Both the deleted directory and an
    # empty one must fail.
    control("node, no tests", [test], copy_without(d, box, "n4", "test"), box, "no tests ran", code=1)
    c = copy_without(d, box, "n5", "test")
    os.makedirs(os.path.join(c, "test"))
    control("node, an empty test directory", [test], c, box, "no tests ran", code=1)


def main():
    box = sandbox.mkdtemp("skeleton-")
    python_half(box)
    node_half(box)
    for m in failures:
        print("FAIL", m)
    print("%d failure(s)" % len(failures))
    sandbox.cleanup(failures)
    if not failures and not_run:
        print("NOT RUN: %s" % "; ".join(not_run))
        sys.exit(kit.NOT_RUN)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
