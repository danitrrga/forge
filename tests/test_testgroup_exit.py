#!/usr/bin/env python3
"""`plasma test GROUP`: apex's suite lives in apex's own repository, so the one group the engine knew ends with exit 2 and one line that says
where the suite is, and `plasma test` with no group keeps running the engine's own test files.

Plain script: prints its FAILs and exits 1 on any. Needs git and python.
Seen red against the engine that still ran plugins/apex's suite as a group (a toy engine whose tracked plugins/apex/tests/test_inner.py passes):
  FAIL plasma test apex exits 2: got 0, want 2
G7 (the exit 1 cases of `plasma test` itself, dropped by the rewrite) is at the end of main, with its red lines.
Negative control: the second half runs `plasma test` with no group over the same toy engine and wants its own test file PASSed, so a runner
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


def toy_engine(tests=None):
    """A copy of the engine that is a git repository with tracked test files: by default one of the engine's and one under plugins/apex/tests,
    else `tests` ({relative path: source})."""
    top = sandbox.mkdtemp("tg-exit-")
    root = os.path.join(top, "engine")
    sandbox.copy_engine(root)
    for rel, src in (tests or {"tests/test_engine_own.py": "import sys\nsys.exit(0)\n", "plugins/apex/tests/test_inner.py": "import sys\nsys.exit(0)\n"}).items():
        path = os.path.join(root, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(src)
    env = sandbox.bare_env(os.path.join(top, "home"), os.path.join(top, "tmp"))
    os.makedirs(env["HOME"])
    os.makedirs(env["TMPDIR"])
    subprocess.run(["git", "init", "-q", root], check=True, env=env)
    tops = [d for d in ("tests", "plugins") if os.path.isdir(os.path.join(root, d))]
    subprocess.run(["git", "-C", root, "add", "-f"] + tops, check=True, env=env)  # only these (hooks/ tests would run too); -f: the engine ignores plugins/
    return root, env


def plasma_test(root, env, *args):
    r = subprocess.run([sys.executable, os.path.join(root, "bin", "plasma"), "test"] + list(args), env=env, cwd=root,
                       capture_output=True, text=True, encoding="utf-8", timeout=300, stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout, r.stderr


def main():
    root, env = toy_engine()
    code, out, err = plasma_test(root, env, "apex")
    want("plasma test apex exits 2", code, 2)
    lines = [l for l in err.splitlines() if l.strip()]
    want("plasma test apex prints one line on stderr", len(lines), 1)
    want("that line names apex's own repository", "apex's own repository" in (lines[0] if lines else ""), True)
    want("plasma test apex runs no test file", "test_inner.py" in out + err, False)
    code, out, err = plasma_test(root, env, "nothere")
    want("plasma test with another group exits 2", code, 2)
    code, out, err = plasma_test(root, env)
    want("plasma test with no group exits 0 (control)", code, 0)
    want("plasma test with no group runs the engine's own file (control)", "PASS" in out and "test_engine_own.py" in out, True)
    # `plasma test` is what CI's engine job trusts: a failing test file exits 1, and so does a run that finds no test file (the engine's own
    # files are all it has, so zero is never a pass). Each seen red with its check removed from plasma/testgroup.py's cmd_test:
    #   `if rc or unknown:` made `if unknown:`            -> FAIL plasma test with one failing test file exits 1: got 0, want 1
    #   the `if not files:` refusal deleted               -> FAIL plasma test with no test file exits 1: got 0, want 1
    root, env = toy_engine({"tests/test_ok.py": "import sys\nsys.exit(0)\n", "tests/test_bad.py": "import sys\nprint('FAIL x')\nsys.exit(1)\n"})
    code, out, err = plasma_test(root, env)
    want("plasma test with one failing test file exits 1", code, 1)
    want("plasma test names the failing file", "test_bad.py" in out + err, True)
    want("plasma test still ran the passing file beside it (control)", "test_ok.py" in out + err, True)
    # the pathspec `*test_*.py` also matches contest_helper.py, which is no test file: it does not count, so this tree has none
    root, env = toy_engine({"tests/contest_helper.py": "import sys\nsys.exit(0)\n"})
    code, out, err = plasma_test(root, env)
    want("plasma test with no test file exits 1", code, 1)
    want("plasma test says it found no tests", "no tests found" in out + err, True)
    # --expect-not-run, which full-suites.yml relies on. Each seen red with cmd_test changed so:
    #   `return lib.NOT_RUN if undeclared else 0` made `return 0` -> FAIL a 77 the list does not name exits 77: got 0, want 77
    #   `if f in declared:` made `if False:`                      -> FAIL a 77 the list names exits 0: got 77, want 0
    #   `if rc or unknown:` made `if rc:`                         -> FAIL a declared path that is no test file exits 1: got 0, want 1
    root, env = toy_engine({"tests/test_ok.py": "import sys\nsys.exit(0)\n",
                            "tests/test_cannot.py": "import sys\nprint('NOT RUN: no tool')\nsys.exit(77)\n"})
    code, out, err = plasma_test(root, env, "--expect-not-run", "tests/test_ok.py")
    want("a 77 the list does not name exits 77", code, 77)
    code, out, err = plasma_test(root, env, "--expect-not-run", "tests/test_cannot.py")
    want("a 77 the list names exits 0", code, 0)
    want("a 77 the list names is said", "EXPECTED NOT RUN: no tool" in out, True)
    code, out, err = plasma_test(root, env, "--expect-not-run", "tests/test_cannot.py,tests/test_nothere.py")
    want("a declared path that is no test file exits 1", code, 1)
    sandbox.cleanup()
    for f in failures:
        print(f)
    print("%d failure(s)" % len(failures))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
