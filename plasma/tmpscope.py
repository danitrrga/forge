"""A temp dir outside any git checkout, for the tests. Standalone on purpose: stdlib only, no `plasma` package and no config, so
tests/sandbox.py can load it by path at import without putting `plasma` in sys.modules (a suite that imports plasma.hooks from a
seeded copy of the engine depends on that), and plasma/testgroup.py uses the very same functions."""
import contextlib
import os
import shutil
import stat
import subprocess
import sys
import tempfile


def clean_env():
    """The environment without GIT_*: inside a git hook GIT_DIR and GIT_INDEX_FILE point at the
    repo being committed, and a test that builds its own repos must not reach it."""
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def inside_checkout(directory):
    """Whether `directory` is inside a git work tree. A test that makes a temp dir and expects to be outside any repository (it builds
    its own, or asks git where it is) fails falsely when TMPDIR sits in a checkout: 13 to 17 of plasma's files did (DTC-119)."""
    try:
        r = subprocess.run(["git", "-C", directory, "rev-parse", "--is-inside-work-tree"], env=clean_env(),
                           capture_output=True, text=True)
    except OSError:  # no git, or no such folder: nothing there to be inside of
        return False
    return r.returncode == 0 and r.stdout.strip() == "true"


def _remove(path):
    """Remove the tree `path`, leaving without a word what cannot go. Windows deletes no read-only file, as git's objects are, so there the
    mark is lifted first (sysutil.rmtree does the same; this module imports nothing of plasma)."""
    def lift(func, p, _):
        try:
            if os.name == "nt":
                os.chmod(p, stat.S_IWRITE)
                func(p)
        except OSError:
            pass
    shutil.rmtree(path, **{"onexc" if sys.version_info >= (3, 12) else "onerror": lift})


@contextlib.contextmanager
def private_tmp(env, keep=None):
    """The environment for test children, a copy of `env`. When its temp dir (TMPDIR, else the default) is
    inside a git work tree, TMPDIR is a fresh folder under /tmp for the length of the with block, removed after
    (unless `keep` is given and `keep()` is true); otherwise TMPDIR is left as it is."""
    env = dict(env)
    here = env.get("TMPDIR") or tempfile.gettempdir()
    if not inside_checkout(here):
        yield env
        return
    # Windows has no /tmp, and the default temp dir there follows TMPDIR, the folder inside the checkout: its own TEMP or TMP instead.
    base = next((d for d in ("/tmp", env.get("TEMP"), env.get("TMP")) if d and os.path.isdir(d) and not inside_checkout(d)), None)
    made = tempfile.mkdtemp(prefix="plasma-test-", dir=base)
    env["TMPDIR"] = made
    try:
        yield env
    finally:
        if not (keep and keep()):
            _remove(made)
