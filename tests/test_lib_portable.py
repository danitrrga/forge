#!/usr/bin/env python3
"""plasma itself on every system: plasma.lib, plasma.new and plasma.cli import where `fcntl` and `pwd` do not exist, and `bin/plasma --help`
exits 0. On Linux the import cases block both modules in the child once plasma.sysutil (the one module that may use them) is loaded,
which is what Windows does; on Windows they are simply absent.

plasma/launch.py (profiles) keeps its POSIX signal calls: profiles stay Linux-only until phase 11, so it stays in
scripts/dev/posix_baseline.txt with that reason, and nothing here imports it at module level.

Red before (plasma/lib.py imported fcntl and pwd at its top):
  FAIL import plasma.lib without fcntl and pwd: exit 1, stderr ends: ModuleNotFoundError: import of fcntl halted; None in sys.modules
  (native Windows: ModuleNotFoundError: No module named 'fcntl')
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sandbox  # noqa: E402

PLASMA = sandbox.PLASMA
failures = []
looked = [0]


def want(label, got, expected):
    looked[0] += 1
    if got != expected:
        failures.append("%s = %r, want %r" % (label, got, expected))


def import_case(module):
    # plasma.sysutil is the one module allowed fcntl and pwd on POSIX: loaded first, then both are blocked for everything else
    child = ("import sys\nsys.path.insert(0, %r)\nimport plasma.sysutil\nsys.modules['fcntl'] = None\nsys.modules['pwd'] = None\n"
             "import %s\nprint('ok')\n" % (PLASMA, module))
    r = subprocess.run([sys.executable, "-c", child], capture_output=True, text=True)
    tail = (r.stderr.strip().splitlines() or [""])[-1]
    want("import %s without fcntl and pwd: exit %d, stderr ends: %s" % (module, r.returncode, tail), (r.returncode, r.stdout), (0, "ok\n"))


def lock_case():
    """The two locks plasma holds (one sync, one `plasma new` at a time) still exclude a second holder, through sysutil."""
    child = ("import sys\nsys.path.insert(0, %r)\nfrom plasma import lib, new\nimport subprocess\n"
             "other = 'import sys; sys.path.insert(0, %%r)\\nfrom plasma import lib, new\\n'"
             "'try:\\n    with %%s(timeout=0.3):\\n        print(\"took\")\\nexcept TimeoutError:\\n    print(\"waited\")'\n"
             "for name in ('lib.lock', 'new.creation_lock'):\n"
             "    with eval(name)(timeout=5):\n"
             "        r = subprocess.run([sys.executable, '-c', other %% (%r, name)], capture_output=True, text=True)\n"
             "        print(name, r.stdout.strip() or r.stderr.strip().splitlines()[-1])\n" % (PLASMA, PLASMA))
    home = sandbox.mkdtemp("plasma-libport-")
    env = sandbox.bare_env(home, home)
    r = subprocess.run([sys.executable, "-c", child], capture_output=True, text=True, env=env)
    want("a second holder of each lock, exit %d, stderr: %s" % (r.returncode, r.stderr.strip()[-300:]), r.stdout,
         "lib.lock waited\nnew.creation_lock waited\n")


def help_case():
    r = subprocess.run([sys.executable, os.path.join(PLASMA, "bin", "plasma"), "--help"], capture_output=True, text=True)
    tail = (r.stderr.strip().splitlines() or [""])[-1]
    want("bin/plasma --help exit, stderr ends: %s" % tail, r.returncode, 0)


def windows_python_case():
    """On Windows `plasma update` asks the Python it runs in for the libraries (toolchain.python_exe), so a python that moved needs no folder of
    mise's: its Python there has no bin/python3. Red before: "a moved python on Windows is no reason to stop = '`mise where python@3.14.1`
    gave no bin/python3 (C:/mise/python)', want None"."""
    child = ("import sys\nsys.path.insert(0, %r)\nfrom plasma import sysutil, toolchain, update\nsysutil.WINDOWS = True\n"
             "toolchain.tool_run = lambda *a, **k: (0, 'C:/mise/python', '')\n"
             "with update.with_python('3.14.1') as why:\n    print(why)\n" % PLASMA)
    home = sandbox.mkdtemp("plasma-libport-")
    r = subprocess.run([sys.executable, "-c", child], capture_output=True, text=True, env=sandbox.bare_env(home, home))
    want("a moved python on Windows is no reason to stop, stderr: %s" % r.stderr.strip()[-300:], r.stdout, "None\n")


def main():
    for module in ("plasma.lib", "plasma.new", "plasma.cli"):
        import_case(module)
    lock_case()
    help_case()
    windows_python_case()
    sandbox.cleanup(bool(failures))
    for f in failures:
        print("FAIL", f)
    print("test_lib_portable: %d checks, %d failures" % (looked[0], len(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
