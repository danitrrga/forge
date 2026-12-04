#!/usr/bin/env python3
"""githooks/ci-local runs the engine suite (`python3 bin/forge test`) and fails when it fails.

The world is a toy git repo holding a copy of githooks/ci-local, a fake bin/forge that logs its argv and exits 0 except for
`test` with no group, which exits SUITE_RC, a tests/test_fresh_install.py that exits 0, and a fake `mise` first on PATH that
exits 0 (actionlint, zizmor, gitleaks). Nothing of this checkout's suites, tools or history runs.

Seen failing first (the script ran lint, fresh install, fwx and the workflow audits, never the engine suite):
  FAIL engine suite red: exit code = 0, want 1
  FAIL engine suite red: does not print 'all checks passed' -- stdout ends '...commits in range: 0\\nci-local: all checks passed\\n'
  FAIL engine suite red: the engine suite ran (`forge test` with no group) -- forge calls: [['lint', '--all'], ['test', 'fwx',
    '--expect-not-run', 'tests/test_linear_live.py']]
  FAIL engine suite green: the engine suite ran (`forge test` with no group) -- forge calls: (the same two)"""
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

ROOT = sandbox.FORGE
failures = []

FAKE_FORGE = """import json, os, sys
with open(os.environ["FAKE_LOG"], "a") as fh:
    fh.write(json.dumps(sys.argv[1:]) + "\\n")
a = sys.argv[1:]
sys.exit(int(os.environ["SUITE_RC"]) if a[:1] == ["test"] and (len(a) == 1 or a[1].startswith("-")) else 0)
"""


def want(label, got, expected):
    if got != expected:
        failures.append("%s = %r, want %r" % (label, got, expected))


def check(label, ok, detail=""):
    if not ok:
        failures.append(label + (" -- " + detail if detail else ""))


def world():
    top = sandbox.mkdtemp("ci-local-")
    repo = os.path.join(top, "repo")
    for rel, text in (("bin/forge", FAKE_FORGE), ("tests/test_fresh_install.py", "")):
        os.makedirs(os.path.dirname(os.path.join(repo, rel)), exist_ok=True)
        with open(os.path.join(repo, rel), "w", encoding="utf-8") as fh:
            fh.write(text)
    os.makedirs(os.path.join(repo, "githooks"))
    shutil.copy(os.path.join(ROOT, "githooks", "ci-local"), os.path.join(repo, "githooks", "ci-local"))
    sandbox.git(repo, "init", "-q")
    sandbox.git(repo, "add", "-A")
    sandbox.git(repo, "commit", "-q", "-m", "toy")
    fake = os.path.join(top, "fake")
    os.makedirs(fake)
    with open(os.path.join(fake, "mise"), "w", encoding="utf-8") as fh:
        fh.write("#!/bin/sh\nexit 0\n")
    os.chmod(os.path.join(fake, "mise"), 0o755)
    return top, repo, fake


def run(suite_rc):
    top, repo, fake = world()
    log = os.path.join(top, "forge.log")
    env = dict(os.environ, **sandbox.GIT_ENV)
    env.update(FAKE_LOG=log, SUITE_RC=str(suite_rc), PATH=fake + os.pathsep + os.environ.get("PATH", ""))
    r = subprocess.run(["sh", os.path.join(repo, "githooks", "ci-local"), "HEAD"], cwd=repo, env=env,
                       capture_output=True, text=True, timeout=120)
    calls = []
    if os.path.exists(log):
        with open(log) as fh:
            calls = [json.loads(ln) for ln in fh if ln.strip()]
    return r.returncode, r.stdout, r.stderr, calls


def suite_ran(calls):
    return any(c[:1] == ["test"] and (len(c) == 1 or c[1].startswith("-")) for c in calls)


rc, out, err, calls = run(1)
want("engine suite red: exit code", rc, 1)
check("engine suite red: does not print 'all checks passed'", "all checks passed" not in out, "stdout ends %r" % out[-200:])
check("engine suite red: the engine suite ran (`forge test` with no group)", suite_ran(calls), "forge calls: %r" % calls)
check("engine suite red: names the failing step", "FAIL: suite" in err, "stderr=%r" % err)

# The negative control's mirror: with every step green the script passes, so the red case above is the suite's doing.
rc, out, err, calls = run(0)
want("engine suite green: exit code", rc, 0)
check("engine suite green: prints 'all checks passed'", "all checks passed" in out, "stdout=%r stderr=%r" % (out[-300:], err))
check("engine suite green: the engine suite ran (`forge test` with no group)", suite_ran(calls), "forge calls: %r" % calls)

if failures:
    for f in failures:
        print("FAIL " + f)
    sys.exit(1)
print("OK: ci-local runs the engine suite, fails on its failure and passes when every step passes")
