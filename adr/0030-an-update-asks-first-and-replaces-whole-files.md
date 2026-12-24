# An update asks first, replaces whole files, and goes back by itself

`plasma update` moves the engine by fetching the new version and replacing each changed file whole, in `plasma/swap.py`, not by `git pull`; the same function goes back. Before it touches anything it asks each plugin whether work is running, through the plugin's own key `busy`: a command that prints one line for each open run. An open run stops the update, and so does a plugin that does not answer. Plasma names no plugin and knows no run by itself ([0023](0023-forge-names-no-plugin.md)).

Why: the engine's folder also holds the command guard that every open session runs on each call. Measured on Windows, a pull with one file held open left a half-done engine that git called repaired, and while git rewrote the guard's file 5 of 1,492 forbidden commands got through; with the swap a held file moved nothing and 0 of 3,750 got through. A new version is taken back when `plasma skills` or `plasma sync` fails, or when a check that existed before has more failures than before; the person does not have to notice it.

Rejected: an update that runs by itself every day; waiting for a run to end; an option to go on without an answer.

Order for a new key in `plasma-plugin.json`: Plasma first, then the plugin, because an older Plasma refuses a plugin with a key it does not know.
