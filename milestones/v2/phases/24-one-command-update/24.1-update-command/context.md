# Context: 24.1-update-command

## Intent
Part 1 of phase 24: `plasma update` as the one command that moves everything, checks it, and goes back when the new version is worse. The intent, the decisions and the reasons are in `../context.md` and hold here, except its section "Two copies": that is part 2, a pull request of its own after this one, and its absence here is no finding.

## How to read it
Keep it small. Read the diff once, and of the rest only the functions it calls in the files it changes. Do not read the whole repository, the documents of other phases or the history. Start with `plasma/swap.py` and `plasma/update.py`, then `plasma/plugins.py` and `bin/plasma.cmd`; of the tests read what they claim, not each line. The checks of the pull request are green on Linux, Windows and macOS at this head, so run a single group of `tests/test_update_move.py` only to prove a finding, never the whole suite.

## Known before the review
- **C5 is not met, and that is accepted.** The limit was 350 lines net in `plasma/` and `bin/`; it is about 550, after two corrections that took out what repeated or had one caller. `plasma/swap.py` is 231 of them: replacing each file whole, seeing a held file first, and going back the same way are named safeties of `../context.md`. The estimate of the plan was too low. A piece that can go without losing one of those safeties is welcome as a suggestion.
- The key `busy` was tried with a toy plugin. Apex answers it only once its own half has landed there; until then the update names it as not asked.
