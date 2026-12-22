#!/usr/bin/env python3
"""`plasma init` harness detection (plasma/cli.py `init_preflight`, `init_choices`, `init_write`):

  codex on PATH      init writes `integrations.codex: true` AND `codex_harness: true` (when not disabled)
  other optional     any optional adapter in `adapters.registry()` whose `detect()` returns PASS on PATH
                     gets `integrations.<name>: true`: the real `agy` adapter, and a stub of another name (extensibility)
  neither on PATH    both stay `false` and `codex_harness` stays `false` (control)
  explicit off       `--without codex` (or `integrations={"codex": False}`) keeps both `codex` and `codex_harness` false

Runs in-process against a sandbox checkout and toy PATH (using sandbox.fake_tool for Windows .cmd / POSIX
executables and an optional adapter stub); nothing real is touched.
"""
import contextlib
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("init-harnesses-test-")
HOME = os.path.join(TOY, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)
for var in ("CLAUDE_PROJECT_DIR", "PLASMA_WRITE_LOG", "CODEX_HOME", "XDG_CONFIG_HOME",
            "MISE_CONFIG_DIR", "MISE_PYTHON_DEFAULT_PACKAGES_FILE"):
    os.environ.pop(var, None)
os.environ.update(sandbox.GIT_ENV)
sys.argv = sys.argv[:1]
sys.path.insert(0, sandbox.PLASMA)
from plasma import adapters, cli, lib, system_doc  # noqa: E402

assert lib.HOME == HOME, "plasma/lib.py saw the real HOME"
sandbox.assert_toy_homes(lib, HOME)
failures, looked = [], [0]


def check(label, ok, detail=""):
    looked[0] += 1
    if not ok:
        failures.append("%s -- %s" % (label, str(detail)[:700]))


def fresh_root(name):
    """A minimal toy checkout root for `init_write` (examples/ copied, no config/plasma.json yet)."""
    root = os.path.join(TOY, name)
    os.makedirs(os.path.join(root, "examples"), exist_ok=True)
    for fn in os.listdir(os.path.join(sandbox.PLASMA, "examples")):
        src = os.path.join(sandbox.PLASMA, "examples", fn)
        if os.path.isfile(src):
            with open(src, "rb") as rf, open(os.path.join(root, "examples", fn), "wb") as wf:
                wf.write(rf.read())
    return root


def run_init_flow(name, path_tools, yes=True, with_names=(), without_names=(), extra_adapters=(), direct_integrations=None):
    """Run init_preflight -> init_choices -> init_write (or init_write directly when `direct_integrations` is
    not None) in a fresh toy root with ONLY `path_tools` on a toy PATH. Returns parsed config/plasma.json."""
    root = fresh_root(name)
    bin_dir = os.path.join(TOY, "bin-" + name)
    os.makedirs(bin_dir, exist_ok=True)
    for tool in path_tools:
        sandbox.fake_tool(bin_dir, tool)

    saved_env_path = os.environ.get("PATH", "")
    saved_root = lib.ROOT
    saved_homes = (lib.HOME, lib.STACK, lib.MACHINE)
    home = os.path.join(TOY, name + "-home")
    saved_settings = lib.SETTINGS
    saved_projects = lib.PROJECTS
    saved_examples = cli.EXAMPLES
    saved_canon = system_doc.CANON
    saved_may_write = lib.may_write
    saved_registry = adapters.registry
    saved_integrations = lib.INTEGRATIONS
    try:
        os.environ["PATH"] = bin_dir
        lib.ROOT = root
        lib.HOME, lib.STACK, lib.MACHINE = home, sandbox.stack_of(home), os.path.join(home, ".plasma")
        lib.SETTINGS = os.path.join(lib.STACK, "config", "plasma.json")
        lib.PROJECTS = os.path.join(lib.STACK, "config", "projects")
        cli.EXAMPLES = os.path.join(root, "examples")
        system_doc.CANON = os.path.join(lib.STACK, "config", "AGENT-SYSTEM.md")
        lib.may_write = lambda: (True, "")
        lib.settings.cache_clear()
        if extra_adapters:
            base_mods = tuple(saved_registry()) + tuple(extra_adapters)
            adapters.registry = lambda: base_mods
            lib.INTEGRATIONS = tuple(m.NAME for m in base_mods if m.OPTIONAL) + ("consent",)

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            if direct_integrations is not None:
                cli.init_write(direct_integrations)
            else:
                have, _ = cli.init_preflight()
                chosen, why = cli.init_choices(yes, list(with_names), list(without_names), have, lambda q: True)
                assert why is None, "init_choices failed: %s" % why
                cli.init_write(chosen)
        with open(lib.SETTINGS, encoding="utf-8") as fh:
            return json.load(fh), buf.getvalue()
    finally:
        os.environ["PATH"] = saved_env_path
        lib.ROOT = saved_root
        lib.HOME, lib.STACK, lib.MACHINE = saved_homes
        lib.SETTINGS = saved_settings
        lib.PROJECTS = saved_projects
        cli.EXAMPLES = saved_examples
        system_doc.CANON = saved_canon
        lib.may_write = saved_may_write
        adapters.registry = saved_registry
        lib.INTEGRATIONS = saved_integrations
        lib.settings.cache_clear()


def fake_optional_adapter(name, tool):
    """A minimal optional adapter matching plasma/adapters/base.py, under a name no real adapter has, for detect() testing."""
    import shutil

    class StubAdapter:
        NAME = name
        TITLE = name.capitalize()
        OPTIONAL = True
        TOOL = tool
        ORDER = 20
        CAPABILITIES = {k: True for k in adapters.base.FEATURES}

        @staticmethod
        def detect():
            found = shutil.which(tool)
            return lib.Result("PASS" if found else "SKIP", name, found or "not on PATH")

    return StubAdapter


def main():
    toy_stub = fake_optional_adapter("toyharness", "toyharness")

    # 1. codex on PATH -> integrations.codex: true AND codex_harness: true
    fj, out = run_init_flow("codex-on-path", path_tools=("codex",))
    check("codex on PATH: init writes integrations.codex: true",
          fj.get("integrations", {}).get("codex") is True, fj.get("integrations"))
    check("codex on PATH: init writes codex_harness: true",
          fj.get("codex_harness") is True, fj.get("codex_harness"))

    # 2. init_write({}) directly with codex on PATH -> detects from adapters.registry()
    fj_direct, _ = run_init_flow("direct-codex", path_tools=("codex",), direct_integrations={})
    check("init_write({}) with codex on PATH sets integrations.codex and codex_harness true",
          fj_direct.get("integrations", {}).get("codex") is True and fj_direct.get("codex_harness") is True,
          (fj_direct.get("integrations"), fj_direct.get("codex_harness")))

    # 3. codex on PATH, explicitly disabled (--without codex) -> both stay false
    fj_disabled, _ = run_init_flow("codex-without", path_tools=("codex",), without_names=("codex",))
    check("codex on PATH with --without codex: integrations.codex and codex_harness stay false",
          fj_disabled.get("integrations", {}).get("codex") is False and fj_disabled.get("codex_harness") is False,
          (fj_disabled.get("integrations"), fj_disabled.get("codex_harness")))

    # 4. The real agy adapter on PATH -> integrations.agy: true, codex stays false
    fj_agy, _ = run_init_flow("agy-on-path", path_tools=("agy",))
    check("optional adapter (agy) on PATH: init writes integrations.agy: true",
          fj_agy.get("integrations", {}).get("agy") is True, fj_agy.get("integrations"))
    check("optional adapter (agy) on PATH without codex: codex and codex_harness stay false",
          fj_agy.get("integrations", {}).get("codex") is False and fj_agy.get("codex_harness") is False,
          (fj_agy.get("integrations"), fj_agy.get("codex_harness")))

    # 5. Both codex and agy on PATH -> both true + codex_harness true
    fj_both, _ = run_init_flow("both-on-path", path_tools=("codex", "agy"))
    check("both codex and agy on PATH: integrations.codex, integrations.agy, and codex_harness all true",
          fj_both.get("integrations", {}).get("codex") is True
          and fj_both.get("integrations", {}).get("agy") is True
          and fj_both.get("codex_harness") is True,
          (fj_both.get("integrations"), fj_both.get("codex_harness")))

    # 6. Control: neither on PATH -> both false and codex_harness false
    fj_none, _ = run_init_flow("neither-on-path", path_tools=())
    check("control (neither on PATH): integrations.codex, integrations.agy, and codex_harness stay false",
          fj_none.get("integrations", {}).get("codex") is False
          and fj_none.get("integrations", {}).get("agy") is False
          and fj_none.get("codex_harness") is False,
          (fj_none.get("integrations"), fj_none.get("codex_harness")))

    # 7. Extensibility: a stub optional adapter of another name on PATH is switched on too; off PATH it stays off (the real agy is not
    # on this PATH and stays off beside it). Red with the stub named "agy" (as this test once did): the registry then held two adapters
    # of that name and the real one was never exercised.
    fj_stub, _ = run_init_flow("stub-on-path", path_tools=("toyharness",), extra_adapters=(toy_stub,))
    check("stub optional adapter on PATH: integrations.toyharness is true, the real agy stays false",
          fj_stub.get("integrations", {}).get("toyharness") is True and fj_stub.get("integrations", {}).get("agy") is False,
          fj_stub.get("integrations"))
    fj_stub_off, _ = run_init_flow("stub-off-path", path_tools=(), extra_adapters=(toy_stub,))
    check("control: stub optional adapter off PATH stays false", fj_stub_off.get("integrations", {}).get("toyharness") is False,
          fj_stub_off.get("integrations"))

    sandbox.cleanup(failed=bool(failures))


if __name__ == "__main__":
    main()
    for f in failures:
        print("FAIL", f)
    print("%s: %d checks, %d failures" % ("FAIL" if failures else "ok", looked[0], len(failures)))
    sys.exit(1 if failures else 0)
