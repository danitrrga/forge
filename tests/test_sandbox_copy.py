"""tests/sandbox.py copy_engine: what a toy world gets by default and what a suite asks for.

A world's copy left out the trees no world reads (benchmarks/, docs/, plugins/, tests/: most of the
engine's tracked files) only for speed: each World copied every engine file, and some git-committed them.
A suite that needs one of them names it in `trees`. Seen failing before copy_engine took `trees`:
  "FAIL the default copy leaves out benchmarks/, docs/, plugins/, tests/ -- it holds ['benchmarks', 'docs', 'plugins', 'tests']"
  "FAIL copy_engine(trees=('plugins',)) brings plugins/fwx -- raised TypeError: copy_engine() got an unexpected keyword argument 'trees'"
The control is the full count: a copy that holds nothing passes neither the engine-files check nor the count."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

fails = []


def check(label, ok, why=""):
    print("%s %s%s" % ("PASS" if ok else "FAIL", label, (" -- " + why) if why and not ok else ""))
    if not ok:
        fails.append(label)


def files(root):
    return [os.path.relpath(os.path.join(d, n), root) for d, _, ns in os.walk(root) for n in ns]


tmp = sandbox.mkdtemp("sandbox-copy-")
lean, full = os.path.join(tmp, "lean"), os.path.join(tmp, "full")
sandbox.copy_engine(lean)
tops = sorted({f.split(os.sep)[0] for f in files(lean)})
spare = ["benchmarks", "docs", "plugins", "tests"]
check("the default copy leaves out benchmarks/, docs/, plugins/, tests/", not set(spare) & set(tops),
      "it holds %s" % sorted(set(spare) & set(tops)))
engine = [os.path.join("bin", "forge"), os.path.join("forge", "lib.py"), os.path.join("hooks", "guard_tool_use.py"),
          os.path.join("examples", "forge.json")]
missing = [p for p in engine if not os.path.isfile(os.path.join(lean, p))]
check("the default copy holds the engine (bin/, forge/, hooks/, examples/)", not missing, "missing %s" % missing)
n = len(files(lean))
print("the default copy holds %d files" % n)
check("the default copy is not empty", n > 0, "0 files")
try:
    sandbox.copy_engine(full, trees=("plugins",))
    ok, why = os.path.isfile(os.path.join(full, "plugins", "fwx", ".claude-plugin", "plugin.json")), "no plugins/fwx/.claude-plugin/plugin.json"
    others = sorted(set(spare[:2] + spare[3:]) & {f.split(os.sep)[0] for f in files(full)})
    check("copy_engine(trees=('plugins',)) leaves the other three out", not others, "it holds %s" % others)
except Exception as e:  # noqa: BLE001 -- the red text names what raised
    ok, why = False, "raised %s: %s" % (type(e).__name__, e)
check("copy_engine(trees=('plugins',)) brings plugins/fwx", ok, why)

sandbox.cleanup(failed=bool(fails))
print("%d failed" % len(fails))
sys.exit(1 if fails else 0)
