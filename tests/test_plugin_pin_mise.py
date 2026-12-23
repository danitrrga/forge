#!/usr/bin/env python3
"""A plugin's pin against the real mise (the fake of tests/test_plugins.py cannot render templates).

A private plugin is pinned as an `http:` tool whose header names the key as `{{ env.<VAR> | default(value='') }}`. mise renders that
template in EVERY command that reads its config, so a bare `{{ env.GITHUB_TOKEN }}` made `mise ls` and `mise env` (the person's shell
hook too) fail wherever the variable is unset. With the default an unset key reaches GitHub empty and gets the 404 the plugins row names.
Here the mise config plasma writes for such a pin is read by the real mise with the variable unset: `mise ls` and `mise env` exit 0, and
`plasma toolchain` (its own mise calls) prints no template error.

Seen failing with the header written as `Bearer {{ env.GITHUB_TOKEN }}`:
  FAIL `mise ls` exited 1: mise ERROR failed to parse template Bearer {{ env.GITHUB_TOKEN }}: Field 'GITHUB_TOKEN' is not defined in 'env'

With no mise on PATH the file prints NOT RUN, NOT ARMED and exits 77."""
import argparse
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

if not shutil.which("mise"):
    print("NOT RUN, NOT ARMED: mise is not on PATH, so no pin was read by it")
    sys.exit(77)

TOY = sandbox.mkdtemp("pinmise-test-")
HOME = os.path.join(TOY, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)
for var in ("GITHUB_TOKEN", "CLAUDE_PROJECT_DIR", "PLASMA_WRITE_LOG", "XDG_CONFIG_HOME"):
    os.environ.pop(var, None)
for var, sub in (("MISE_CONFIG_DIR", "mise"), ("MISE_DATA_DIR", "data"), ("MISE_CACHE_DIR", "cache"), ("MISE_STATE_DIR", "state")):
    os.environ[var] = os.path.join(TOY, sub)
os.environ.update(sandbox.GIT_ENV)
sys.argv = sys.argv[:1]
sys.path.insert(0, sandbox.PLASMA)
from plasma import lib, plugins, toolchain  # noqa: E402

failures = []


def check(label, ok, detail=""):
    if not ok:
        failures.append(label)
        print("FAIL", label, "--", str(detail)[:600])


def mise(*argv):
    r = subprocess.run(["mise"] + list(argv), capture_output=True, text=True, cwd=HOME, timeout=120)
    return r.returncode, r.stdout + r.stderr


entry = plugins.pin_entry("privplug", "owner/privplug", "a" * 40, "GITHUB_TOKEN")
header = entry["options"]["headers"]["Authorization"]
check("the config holds the `| default(value='')` form", header == "Bearer {{ env.GITHUB_TOKEN | default(value='') }}", header)
text = toolchain.render_mise([entry])
os.makedirs(os.path.dirname(toolchain.mise_file()))
with open(toolchain.mise_file(), "w", encoding="utf-8", newline="\n") as fh:
    fh.write(text)
check("the file plasma wrote holds the same form", "default(value='')" in text, text)

for argv in (("ls",), ("env",)):
    code, out = mise(*argv)
    check("`mise %s` exits 0 with the key's variable unset" % " ".join(argv), code == 0, "exit %s: %s" % (code, out.strip()[-300:]))

toolchain.MANIFEST = os.path.join(TOY, "toolchain.json")
with open(toolchain.MANIFEST, "w", encoding="utf-8") as fh:
    json.dump({"tools": [entry], "pip": []}, fh)
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    toolchain.cmd(argparse.Namespace(fix=False))
check("plasma toolchain runs its mise calls without a template error", "template" not in buf.getvalue().lower() and "privplug" in buf.getvalue(), buf.getvalue()[-500:])

sandbox.cleanup(bool(failures))
if failures:
    print("%d FAIL" % len(failures))
    sys.exit(1)
print("ok")
