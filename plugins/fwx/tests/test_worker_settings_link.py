#!/usr/bin/env python3
"""`orca.prepare_worker` copies the main checkout's `.claude/settings.local.json` (which can carry
resolved secrets in `env`) into a linked worktree. A planted symlink at `.claude/settings.local.json`
or at `.claude` must never cause `prepare_worker` to write secrets to the symlink's target: it must
raise `WaveError` naming the destination and its resolved target, leaving the target and link intact,
and open the file with `O_NOFOLLOW` to close the TOCTOU window between the resolve check and open().

Seen red on 7b560c1 (8 FAILs over 14 checks):
  FAIL: symlinked settings.local.json raises WaveError: prepare_worker returned without raising
  FAIL: symlinked settings.local.json error names dest and resolved target: got None
  FAIL: symlinked settings.local.json leaves leak.txt unchanged: got '{\n "env": {\n  "TOKEN": "fake-secret",\n  "FORCE_PROMPT_CACHING_5M": "1"\n }\n}\n', want 'untouched\n'
  FAIL: symlinked .claude dir raises WaveError: prepare_worker returned without raising
  FAIL: symlinked .claude dir error names dest and resolved target: got None
  FAIL: symlinked .claude dir writes nothing into escape_dir: got ['settings.local.json'], want []
  FAIL: TOCTOU racing symlink raises WaveError via O_NOFOLLOW: prepare_worker returned without raising
  FAIL: TOCTOU racing symlink leaves race_leak.txt unchanged: got '{\n "env": {\n  "TOKEN": "fake-secret",\n  "FORCE_PROMPT_CACHING_5M": "1"\n }\n}\n', want 'untouched\n'

Mutants killed (plants removed):
  - orca.py resolve check -> `if False:` (4 FAILs over 14 checks):
      FAIL: symlinked settings.local.json error names dest and resolved target: got "cannot prepare the worktree ...: [Errno 40] Too many levels of symbolic links: '...'"
      FAIL: symlinked .claude dir raises WaveError: prepare_worker returned without raising
      FAIL: symlinked .claude dir error names dest and resolved target: got None
      FAIL: symlinked .claude dir writes nothing into escape_dir: got ['settings.local.json'], want []
  - orca.py `O_NOFOLLOW` dropped from `os.open` flags (2 FAILs over 14 checks):
      FAIL: TOCTOU racing symlink raises WaveError via O_NOFOLLOW: prepare_worker returned without raising
      FAIL: TOCTOU racing symlink leaves race_leak.txt unchanged: got '{\n "env": {\n  "TOKEN": "fake-secret",\n  "FORCE_PROMPT_CACHING_5M": "1"\n }\n}\n', want 'untouched\n'
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, os.path.join(helpers.ROOT, "lib"))
from fwx.execute import orca  # noqa: E402
from fwx.execute.base import WaveError  # noqa: E402

s = helpers.Suite()
os.umask(0o022)


def make_scene(name):
    """A main toy repo with a secret in .claude/settings.local.json and a linked worktree."""
    main = helpers.toy_repo()
    helpers.write(main, ".claude/settings.local.json", json.dumps({"env": {"TOKEN": "fake-secret"}}), 0o600)
    wt = helpers.add_worktree(main, name)
    return main, wt


# Case 1: worktree's .claude/settings.local.json symlinked to ../leak.txt -> WaveError, target untouched.
main, wt = make_scene("link-file")
leak = helpers.write(wt, "leak.txt", "untouched\n")
dest = os.path.join(wt, ".claude", "settings.local.json")
os.makedirs(os.path.dirname(dest), exist_ok=True)
os.symlink(os.path.join("..", "leak.txt"), dest)
err = None
try:
    orca.prepare_worker(main, wt, "executor", "run-1", "T1")
except WaveError as e:
    err = str(e)
s.ok("symlinked settings.local.json raises WaveError", err is not None, "prepare_worker returned without raising")
s.ok("symlinked settings.local.json error names dest and resolved target",
     err is not None and dest in err and os.path.realpath(leak) in err and "NOT written: it resolves to" in err,
     "got %r" % (err,))
s.eq("symlinked settings.local.json leaves leak.txt unchanged", open(leak, encoding="utf-8").read(), "untouched\n")
s.ok("symlinked settings.local.json preserves the symlink", os.path.islink(dest))

# Case 2: worktree's .claude directory symlinked to ../escape_dir -> WaveError, escape_dir untouched.
main, wt = make_scene("link-dir")
escape = os.path.join(os.path.dirname(wt), "escape_dir")
os.makedirs(escape)
claude_dir = os.path.join(wt, ".claude")
os.symlink(os.path.join("..", "escape_dir"), claude_dir)
dest = os.path.join(wt, ".claude", "settings.local.json")
err = None
try:
    orca.prepare_worker(main, wt, "executor", "run-1", "T1")
except WaveError as e:
    err = str(e)
s.ok("symlinked .claude dir raises WaveError", err is not None, "prepare_worker returned without raising")
s.ok("symlinked .claude dir error names dest and resolved target",
     err is not None and dest in err and os.path.join(os.path.realpath(escape), "settings.local.json") in err
     and "NOT written: it resolves to" in err,
     "got %r" % (err,))
s.eq("symlinked .claude dir writes nothing into escape_dir", os.listdir(escape), [])
s.ok("symlinked .claude dir preserves the symlink", os.path.islink(claude_dir))

# Case 3: TOCTOU defense-in-depth (O_NOFOLLOW) -- a symlink planted after the realpath check and before os.open().
if hasattr(os, "O_NOFOLLOW"):
    main, wt = make_scene("race-file")
    leak = helpers.write(wt, "race_leak.txt", "untouched\n")
    dest = os.path.join(wt, ".claude", "settings.local.json")
    real_out = orca.out
    planted = [False]

    def plant_during_git(*args):
        if not planted[0]:
            planted[0] = True
            os.symlink(os.path.join("..", "race_leak.txt"), dest)
        return real_out(*args)

    orca.out = plant_during_git
    err = None
    try:
        orca.prepare_worker(main, wt, "executor", "run-1", "T1")
    except WaveError as e:
        err = str(e)
    finally:
        orca.out = real_out
    s.ok("TOCTOU racing symlink raises WaveError via O_NOFOLLOW", err is not None, "prepare_worker returned without raising")
    s.eq("TOCTOU racing symlink leaves race_leak.txt unchanged", open(leak, encoding="utf-8").read(), "untouched\n")
    s.ok("TOCTOU racing symlink preserves the symlink", os.path.islink(dest))

# Negative control: normal worktree copies settings.local.json cleanly at 0600.
main, wt = make_scene("normal")
orca.prepare_worker(main, wt, "executor", "run-1", "T1")
dest = os.path.join(wt, ".claude", "settings.local.json")
s.ok("normal worktree writes a regular settings.local.json", os.path.isfile(dest) and not os.path.islink(dest))
s.eq("normal worktree writes settings.local.json at 0600", os.stat(dest).st_mode & 0o777, 0o600)
s.eq("normal worktree merges FORCE_PROMPT_CACHING_5M alongside env",
     json.loads(open(dest, encoding="utf-8").read()),
     {"env": {"TOKEN": "fake-secret", "FORCE_PROMPT_CACHING_5M": "1"}})

s.done()
