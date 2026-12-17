"""Print what a caller outside the plugin's folder needs resolved: `fwx model <role> <size>`, the model for a role and size, and
`fwx path <file>`, where a file of the plugin is (the same on every harness: a skill's text never names a harness variable).

The model comes from .claude/fwx.json of the main checkout, or the seed when the file does not say. An unknown
role or size, or an unusable configuration, exits 2 and names what is valid or what to fix. A path is relative to the plugin's
folder: a file the plugin lacks exits 1, and a path that leaves the folder (an absolute one, `..`) exits 2.
"""
import os
import sys

from fwx import config

PLUGIN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))))


def path(argv):
    if len(argv) != 1:
        sys.stderr.write("usage: fwx path <file of the plugin, relative to its folder>\n")
        return 2
    want = os.path.realpath(os.path.join(PLUGIN, argv[0]))
    try:
        inside = not os.path.isabs(argv[0]) and os.path.commonpath([want, PLUGIN]) == PLUGIN
    except ValueError:  # another drive (`D:x`) on Windows
        inside = False
    if not inside:
        sys.stderr.write("fwx path: %s is outside the plugin's folder\n" % argv[0])
        return 2
    if not os.path.isfile(want):
        sys.stderr.write("fwx path: the plugin has no file %s\n" % argv[0])
        return 1
    print(want)
    return 0


def main(argv):
    if argv[:1] == ["path"]:
        return path(argv[1:])
    if len(argv) != 2:
        sys.stderr.write("usage: fwx model <role> <size>\n  roles: %s\n  sizes: %s\n"
                         % (", ".join(config.ROLES), ", ".join(config.SIZES)))
        return 2
    try:
        print(config.model(config.load(), argv[0], argv[1]))
    except config.ConfigError as e:
        sys.stderr.write("fwx model: %s\n" % e)
        return 2
    return 0
