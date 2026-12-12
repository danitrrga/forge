"""Count a job's implement-verify rounds against the cap: fwx rounds <dir> [--use MOTIVE | --reset MOTIVE].

`<dir>` is a job folder (`.fwx/factory/<KEY>/`) or a phase folder; the rounds come from its audit rows (core.rounds says
what a round is). The cap is `rounds` in the configuration (default 3), per job and for every change the factory makes.
`--use` spends a round without a red evidence row (a wave that would not merge, a real review finding);
`--reset` restarts the count (a fix by the owner). Both write one `round` row through state.append_audit, need a motive and
exclude each other. Each has a `-file` twin (`--use-file PATH`, `-` for stdin) that reads the motive from a file (lib/fwx/textopts.py). Prints `rounds <used>/<cap>` after any write. Exit 0 with a round left, 1 when the cap is spent, 2 for
a usage error, a folder with nothing to count, a teammate's folder or a configuration that cannot be used.
"""
import os
import sys
from pathlib import Path

from fwx import config, state, textopts
from fwx.core import rounds

USAGE = 'usage: fwx rounds <dir> [--use "<motive>" | --use-file PATH|- | --reset "<motive>" | --reset-file PATH|-]\n'


def main(argv):
    argv = textopts.expand(argv, ("use", "reset"), "fwx rounds", eq=True)  # `--use=TEXT`: a motive that starts with `-` is still a motive
    if argv is None:
        return 2
    args, option, i, rest = list(argv), None, 0, []
    while i < len(args):
        flag, eq, motive = args[i].partition("=")
        if flag not in ("--use", "--reset"):
            rest.append(args[i])
            i += 1
            continue
        if not eq:
            motive = args[i + 1] if i + 1 < len(args) else ""
            if motive.startswith("-"):
                motive = ""
        if option is not None or not motive.strip():
            sys.stderr.write("fwx rounds: %s\n%s" % ("--use and --reset exclude each other, each once"
                                                      if option is not None else "%s needs a motive" % flag, USAGE))
            return 2
        option = (flag[2:], motive)
        i += 1 if eq else 2
    args = rest
    if len(args) != 1 or args[0].startswith("-"):
        sys.stderr.write(USAGE)
        return 2
    folder = args[0]
    try:
        if option:
            if os.path.isdir(folder):  # a folder that is not there is the command's own error below
                state.team_gate(folder, "find", str(state._owner(Path(os.path.abspath(folder)))))  # a teammate's phase takes no round from this person
            rounds.record(folder, *option)
        used, limit = rounds.status(folder)
    except (state.StateError, config.ConfigError) as e:
        sys.stderr.write("fwx rounds: %s\n" % e)
        return 2
    print("rounds %d/%d" % (used, limit))
    return 1 if used >= limit else 0
