#!/usr/bin/env python3
"""The agent-config generator: forge/sync.py's agent_config(), run from the path forge/cli.py
and every doc name. Dry-run by default; --apply writes."""
import os, sys
# Run as `python <this file>` the script's own folder is first on sys.path, so a stdlib-named file beside it would run in place of the stdlib's.
# `forge` is loaded by path from ROOT: neither ROOT nor a `forge` elsewhere on sys.path is ever imported.
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
if __name__ == "__main__":
    sys.path[:] = [p for p in sys.path if not (p and os.path.realpath(p) == os.path.dirname(os.path.realpath(__file__)))]
if "forge" not in sys.modules:
    import importlib.util
    _spec = importlib.util.spec_from_file_location("forge", os.path.join(ROOT, "forge", "__init__.py"), submodule_search_locations=[os.path.join(ROOT, "forge")])
    sys.modules["forge"] = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(sys.modules["forge"])
from forge import sync  # noqa: E402


def main(argv, world=None):
    return sync.agent_config(argv, world)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
