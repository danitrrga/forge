#!/usr/bin/env python3
"""materialise_skills.py -- rebuild the online skills of config/toolchain.json into skills/ (plasma/skillpins.py).
Dry-run unless --apply; the `online skills` step of `plasma skills`."""
import os, sys
# Run as `python <this file>` the script's own folder is first on sys.path, so a stdlib-named file beside it would run in place of the stdlib's.
# `plasma` is loaded by path from ROOT: neither ROOT nor a `plasma` elsewhere on sys.path is ever imported.
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
if __name__ == "__main__":
    sys.path[:] = [p for p in sys.path if not (p and os.path.realpath(p) == os.path.dirname(os.path.realpath(__file__)))]
if "plasma" not in sys.modules:
    import importlib.util
    _spec = importlib.util.spec_from_file_location("plasma", os.path.join(ROOT, "plasma", "__init__.py"), submodule_search_locations=[os.path.join(ROOT, "plasma")])
    sys.modules["plasma"] = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(sys.modules["plasma"])
from plasma import skillpins  # noqa: E402

if __name__ == "__main__":
    sys.exit(skillpins.main(sys.argv[1:]))
