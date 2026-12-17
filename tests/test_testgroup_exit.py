#!/usr/bin/env python3
"""`forge test GROUP`: fwx's suite lives in fwx's own repository, so the one group the engine knew ends with exit 2 and one line that says
where the suite is, and `forge test` with no group keeps running the engine's own test files.

Plain script: prints its FAILs and exits 1 on any. Needs git and python.
Seen red against the engine that still ran plugins/fwx's suite as a group (a toy engine whose tracked plugins/fwx/tests/test_inner.py passes):
  FAIL forge test fwx exits 2: got 0, want 2
Negative control: the second half runs `forge test` with no group over the same toy engine and wants its own test file PASSed, so a runner
that exits 2 for everything fails it.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import sandbox  # noqa: E402

failures = []


def want(label, got, expected):
    if got != expected:
        failures.append("FAIL %s: got %r, want %r" % (label, got, expected))


def toy_engine():
    """A copy of the engine that is a git repository with two tracked test files, one of the engine's and one under plugins/fwx/tests."""
    top = sandbox.mkdtemp("tg-exit-")
    root = os.path.join(top, "engine")
    sandbox.copy_engine(root)
    for rel in ("tests/test_engine_own.py", "plugins/fwx/tests/test_inner.py"):
        path = os.path.join(root, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write("import sys\nsys.exit(0)\n")
    env = sandbox.bare_env(os.path.join(top, "home"), os.path.join(top, "tmp"))
    os.makedirs(env["HOME"])
    os.makedirs(env["TMPDIR"])
    subprocess.run(["git", "init", "-q", root], check=True, env=env)
    subprocess.run(["git", "-C", root, "add", "-f", "tests", "plugins"], check=True, env=env)  # only these (hooks/ tests would run too); -f: the engine ignores plugins/
    return root, env


def forge_test(root, env, *args):
    r = subprocess.run([sys.executable, os.path.join(root, "bin", "forge"), "test"] + list(args), env=env, cwd=root,
                       capture_output=True, text=True, encoding="utf-8", timeout=300, stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout, r.stderr


def main():
    root, env = toy_engine()
    code, out, err = forge_test(root, env, "fwx")
    want("forge test fwx exits 2", code, 2)
    lines = [l for l in err.splitlines() if l.strip()]
    want("forge test fwx prints one line on stderr", len(lines), 1)
    want("that line names fwx's own repository", "fwx's own repository" in (lines[0] if lines else ""), True)
    want("forge test fwx runs no test file", "test_inner.py" in out + err, False)
    code, out, err = forge_test(root, env, "nothere")
    want("forge test with another group exits 2", code, 2)
    code, out, err = forge_test(root, env)
    want("forge test with no group exits 0 (control)", code, 0)
    want("forge test with no group runs the engine's own file (control)", "PASS" in out and "test_engine_own.py" in out, True)
    sandbox.cleanup()
    for f in failures:
        print(f)
    print("%d failure(s)" % len(failures))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
