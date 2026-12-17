#!/usr/bin/env python3
"""The agent-config generator: forge/sync.py's agent_config(), run from the path forge/cli.py
and every doc name. Dry-run by default; --apply writes."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from forge import sync  # noqa: E402


def main(argv, world=None):
    return sync.agent_config(argv, world)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
