---
title: Plugins
description: How Plasma plugins bundle skills, scripts, and rules across projects, and how they differ from Claude Code plugins.
---

One skill of your own needs a single folder in your *stack*. Sharing a workflow of several skills, scripts, and rules across projects or machines is harder to keep aligned by hand.

A *Plasma plugin* is a folder with a `plasma-plugin.json` file. You install it once per computer in `~/.plasma/plugins/NAME` and switch it on in each project's *project file*. Installing a plugin alone changes no project's files.

Plasma has no built-in knowledge of any specific plugin. [Apex](https://apex.danitrrga.com/docs/what-apex-is/), a workflow for building with agents, is installed and enabled like any other Plasma plugin.

## Plasma plugins and Claude Code plugins

| | Plasma plugin | Claude Code plugin |
|---|---|---|
| Name | `apex` | `ponytail@ponytail` (`name@marketplace`) |
| Added with | `plasma plugin add OWNER/REPO` | `claude plugin install NAME@MARKETPLACE`, from a *marketplace* (a published list of plugins) |
| Project file field | `plugins` | `plugins_keep` |
| Version | Fixed commit in `toolchain.json` | Managed by Claude Code |

A folder can be both: Apex is loaded inside Claude Code as `apex@apex`, and listing it in `plugins` enables it without touching your other Claude Code plugins.

## Pins and a short example

When you add a plugin from GitHub, Plasma downloads one 40-character commit and records that *pin* in `~/stack/config/toolchain.json`, so a second machine gets the same version. A pin changes only when you update the plugin (for example with `plasma plugin update NAME --apply`) or add it again, never on its own, so a newer version cannot quietly change what your agent is allowed to do.

Add Apex to this computer, taking its newest commit so your commit hash will differ:

```sh
plasma plugin add danitrrga/apex
```

```text
plugins/apex -> ~/.plasma/data/plugins/apex/ebfeae98f30b0b3ec938ea8ef3ac9ab3b56f4153 (danitrrga/apex at ebfeae9)
relink_skills: plugin cli: SKIP -- NOT RUN, NOT ARMED: neither agy nor codex is on, so no plugin command is made reachable from ~/.local/bin (Claude Code carries a plugin's bin/ itself)
```

Plasma downloads that commit, links `~/.plasma/plugins/apex` to it, and writes the pin to `toolchain.json`. `NOT RUN, NOT ARMED` on the second line means there was nothing to do because neither Codex nor Antigravity is enabled.

Enable Apex in `shop`:

`~/stack/config/projects/shop.claude.json`

```json
  "plugins": [
    "apex"
  ]
```

Run `plasma sync shop --apply` and start a new session.

A plugin can also provide an instructions paragraph for the project's `AGENTS.md`. Plasma writes it only in projects with `"writes_tracked_files": true`; see [Your stack](/docs/your-stack/#instructions-for-the-agents-of-every-project).

### A plugin in a private repository

Add a token to `~/.plasma/credentials/secrets.json` as `GITHUB_TOKEN`, or under a custom key name that you pass with `--key-var`. Use your `gh` login token or a classic personal access token with the `repo` scope. Fine-grained tokens do not work here.

## Make a plugin of your own

Suppose you want to package a skill together with the script it runs. Create a folder with three files:

```text
~/code/shop-helpers/
  plasma-plugin.json
  scripts/prices.py
  skills/price-check/SKILL.md
```

`plasma-plugin.json` declares what the plugin provides:

`~/code/shop-helpers/plasma-plugin.json`

```json
{
  "skills": ["price-check"],
  "scripts": ["scripts/prices.py"]
}
```

The skill tells the agent to run the script, using the path where Plasma links the plugin:

`~/code/shop-helpers/skills/price-check/SKILL.md`

```markdown
---
name: price-check
description: Check the prices of the shop. Use before a price goes live.
---
Run `python3 ~/.plasma/plugins/shop-helpers/scripts/prices.py` and explain each line it prints.
```

On Windows, use `python` instead of `python3`. The script is a plain Python file; one line is enough to start:

`~/code/shop-helpers/scripts/prices.py`

```python
print("no price below zero")
```

Link the folder as a plugin:

```sh
plasma plugin add shop-helpers --edit ~/code/shop-helpers
```

```text
plugins/shop-helpers -> ~/code/shop-helpers
```

Add `"shop-helpers"` to `plugins` in `shop`'s project file, then link its skill and sync the project:

```sh
plasma skills --apply
plasma sync shop --apply
```

Start a new session in `shop` and type `/price-check`. `plasma doctor shop` shows `PASS  plugins  shop-helpers listed by 1 project(s)`.

Because the folder is linked rather than copied, edits to existing files take effect immediately. If you add a skill or edit `plasma-plugin.json`, run the last two commands again.

### What `plasma-plugin.json` can hold

| Key | What it does |
|---|---|
| `skills` | Names of folders in `skills/`. In a project with a `skills_keep` list, they stay active when the project lists the plugin. |
| `scripts` | Python scripts the agent can run without asking you, in projects that list the plugin. |
| `permissions_file` | A JSON file in the plugin folder with additional permission rules for programs other than the plugin's Python scripts. See below. |
| `instructions` | An instructions paragraph for agents, written into `AGENTS.md` when Plasma is allowed to write that file. |
| `setup` | Commands that `plasma project add --plugin NAME --apply` runs once when setting up a project. |
| `harness` | The agents that load the folder as a native plugin of their own: `claude`, `codex`, `agy`. Omit this key for a plugin like the example above. |

Larger plugins such as Apex use additional keys; the error message for an unknown key lists all of them.

Suppose the skill also needs to run `npm run prices` without prompting you. Add `"permissions_file": "permissions.json"` to `plasma-plugin.json` and put the rule in that file:

`~/code/shop-helpers/permissions.json`

```json
{
  "schema": 1,
  "allow": [
    { "rule": "Bash(npm run prices:*)", "roles": ["agent"] }
  ]
}
```

Rules use Claude Code's syntax. `roles` is required and notes who needs the rule. Plasma rejects rules that are too broad.

A linked skill is visible in every project without a `skills_keep` list, even when that project does not list the plugin. To restrict `price-check` to `shop`, give your other projects a `skills_keep` list; see [Add a skill](/docs/add-a-skill/#keep-a-skill-to-some-projects). Include at least one other skill in that list, because an empty list turns every skill off and `plasma doctor` reports it as a `FAIL`.

Once you push the folder to GitHub, others can install your plugin with `plasma plugin add OWNER/REPO`.

### Take a plugin out

Remove `"shop-helpers"` from `plugins` in every project first, because Plasma refuses to remove a plugin that is still listed by a project. Then run these commands in order:

```sh
plasma plugin remove shop-helpers
plasma skills --apply
plasma sync --all --apply
```

The first command removes the plugin, the second removes its skill link, and the third removes its permission rules from your projects. Your source folder stays untouched. `plasma doctor shop` then finishes with `0 warnings, 0 failures`.

## Who does not need a Plasma plugin

Skip Plasma plugins for a single skill of your own; put it in `~/stack/skills/` instead. Skip them too for a Claude Code plugin, which you install with Claude Code and list in `plugins_keep`.

`plasma plugin list` shows the plugins installed on this computer; there is no catalog or search for finding plugins to add. Read a plugin before installing it, since it can add instructions and permission rules to your agent.

## If something goes wrong

### `unknown manifest key`

```text
FAIL  plugins                shop-helpers: plugins/shop-helpers/plasma-plugin.json: unknown manifest key skill (the keys are skills, scripts, instructions, [...]
```

A key in `plasma-plugin.json` is misspelled. Until you fix it, the project keeps whatever the last sync wrote. A `permissions` key is rejected too; permissions come from `scripts` and from the file named in `permissions_file`.

### `the plugin source is not a marketplace`

```text
! plugin shop-helpers -> ~/.plasma/plugins/shop-helpers/.claude-plugin/marketplace.json does not exist: the plugin source is not a marketplace
```

`plasma-plugin.json` sets `"harness": ["claude"]`, which applies only to folders that are also Claude Code plugins. Remove the `harness` key and sync again.

## Next steps

Continue to [The guard](/docs/the-guard/) to see what Plasma stops an agent from doing, or see [Apex](/docs/apex/) and [Commands](/docs/commands/) for plugin commands.
