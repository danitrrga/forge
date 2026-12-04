"""Small helpers that several modules used as identical private copies: one definition each.

`env_seconds(name, default)` is an environment variable read as a number of seconds, the default when it is unset or no number.
`nonblank(v)` says whether `v` is a string with something besides whitespace.

Imports only the standard library.
"""
import os


def env_seconds(name, default):
    try:
        return float(os.environ[name])
    except (KeyError, ValueError):
        return default


def nonblank(v):
    return isinstance(v, str) and v.strip() != ""
