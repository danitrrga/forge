---
title: Plugins
description: How Plasma plugins bundle skills, scripts, and rules across projects, and how they differ from Claude Code plugins.
---

One skill of your own needs a single folder in your *stack*. Sharing a workflow of several skills, scripts, and rules across projects or machines is harder to keep aligned by hand.

A *Plasma plugin* is a folder with a `plasma-plugin.json` file. You install it once per computer in `~/.plasma/plugins/NAME` and switch it on in each project's *project file*. Installing a plugin alone changes no project's files.

Plasma knows no plugin by name. [Apex](https://apex.danitrrga.com/docs/what-apex-is/), a workflow for building with agents, is installed and enabled like any other Plasma plugin.

## Plasma plugins and Claude Code plugins

| | Plasma plugin | Claude Code plugin |
|---|---|---|
| Name | `apex` | `ponytail@ponytail` (`name@marketplace`) |
| Added with | `plasma plugin add OWNER/REPO` | `claude plugin install NAME@MARKETPLACE`, from a *marketplace*, a list of plugins somebody publishes |
| Project file field | `plugins` | `plugins_keep` |
| Version | Fixed commit in `toolchain.json` | Managed by Claude Code |

A folder can be both: Apex is loaded inside Claude Code as `apex@apex`, and listing it in `plugins` enables it without touching your other Claude Code plugins.

## Pins and a short example

When you add a plugin from GitHub, Plasma downloads one 40-character commit and records that *pin* in `~/stack/config/toolchain.json`, so a second machine gets the same version. A pin moves when you update the plugin, for example with `plasma plugin update NAME --apply`, or add it again, never by itself, so a new version cannot quietly change what your agent may do.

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

A plugin may also bring a paragraph for the project's `AGENTS.md`. It is written only in projects with `"writes_tracked_files": true`; see [Your stack](/docs/your-stack/#instructions-for-the-agents-of-every-project).

### A plugin in a private repository

Put a token into `~/.plasma/credentials/secrets.json` under the name `GITHUB_TOKEN`, or under a name of your own that you pass with `--key-var`. Use the login token of the `gh` program or a classic personal access token with the `repo` scope. A fine-grained token does not work here.

## Make a plugin of your own

Suppose you want a skill and the script it runs to travel together. Make a folder with three files:

```text
~/code/shop-helpers/
  plasma-plugin.json
  scripts/prices.py
  skills/price-check/SKILL.md
```

`plasma-plugin.json` says what the plugin brings:

`~/code/shop-helpers/plasma-plugin.json`

```json
{
  "skills": ["price-check"],
  "scripts": ["scripts/prices.py"]
}
```

The skill tells the agent to run the script. It names it by the folder in which Plasma links the plugin:

`~/code/shop-helpers/skills/price-check/SKILL.md`

```markdown
---
name: price-check
description: Check the prices of the shop. Use before a price goes live.
---
Run `python3 ~/.plasma/plugins/shop-helpers/scripts/prices.py` and explain each line it prints.
```

On Windows, write `python` in place of `python3`. The script is a Python file; one line is enough for a first try:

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

List `"shop-helpers"` in the `plugins` of `shop`, then link its skill and write the project:

```sh
plasma skills --apply
plasma sync shop --apply
```

Start a new session in `shop` and type `/price-check`. `plasma doctor shop` shows `PASS  plugins  shop-helpers listed by 1 project(s)`.

Because the folder is linked and not copied, a change in a file counts at once. After you add a skill or edit `plasma-plugin.json`, run the last two commands again.

### What `plasma-plugin.json` can hold

| Key | What it does |
|---|---|
| `skills` | Names of folders in `skills/`. In a project with a `skills_keep` list, they are kept when the project lists the plugin. |
| `scripts` | Python scripts the agent may run without asking you, in projects that list the plugin. |
| `permissions_file` | A JSON file in the folder with more permission rules, for programs that are not Python scripts of the plugin. See below. |
| `instructions` | A paragraph for the agents, written into `AGENTS.md` where Plasma may write that file. |
| `setup` | Commands that `plasma project add --plugin NAME --apply` runs once in the project. |
| `harness` | The agents that load the folder as a plugin of their own: `claude`, `codex`, `agy`. Leave it out for a plugin like the one above. |

Other keys exist for plugins the size of Apex; the refusal of an unknown key lists them all.

Suppose the skill should also run `npm run prices` without asking you. Add `"permissions_file": "permissions.json"` to `plasma-plugin.json`, and write the rule into that file:

`~/code/shop-helpers/permissions.json`

```json
{
  "schema": 1,
  "allow": [
    { "rule": "Bash(npm run prices:*)", "roles": ["agent"] }
  ]
}
```

A rule is written as in Claude Code. `roles` has to be there and is a note on who needs it. Plasma refuses a rule that allows too much.

A linked skill is visible in every project that has no `skills_keep` list, also when the project does not list the plugin. To keep `price-check` to `shop`, give the other projects a `skills_keep` list; see [Add a skill](/docs/add-a-skill/#keep-a-skill-to-some-projects). Name at least one other skill in it. An empty list switches every skill off, and `plasma doctor` reports it as a `FAIL`.

Others install your plugin with `plasma plugin add OWNER/REPO` once the folder is a repository on GitHub.

### Take a plugin out

Remove `"shop-helpers"` from the `plugins` of each project first, because Plasma refuses to remove a plugin that a project still lists. Then run these in this order:

```sh
plasma plugin remove shop-helpers
plasma skills --apply
plasma sync --all --apply
```

The first command takes out the plugin, the second its skill link, and the third its permission rules in the projects. Your own folder stays. `plasma doctor shop` then ends with `0 warnings, 0 failures`.

## Who does not need a Plasma plugin

Skip Plasma plugins for a single skill of your own; put it in `~/stack/skills/` instead. Skip them too for a Claude Code plugin, which you install with Claude Code and list in `plugins_keep`.

`plasma plugin list` shows what is installed on this computer; there is no search or list of plugins you could add. Read a plugin before adding it, since it can bring instructions and permission rules to your agent.

## If something goes wrong

### `unknown manifest key`

```text
FAIL  plugins                shop-helpers: plugins/shop-helpers/plasma-plugin.json: unknown manifest key skill (the keys are skills, scripts, instructions, [...]
```

A key in `plasma-plugin.json` is misspelt. Until you fix it, the project keeps what the last sync wrote. A key `permissions` is refused too. Permissions come from `scripts` and from the file that `permissions_file` names.

### `the plugin source is not a marketplace`

```text
! plugin shop-helpers -> ~/.plasma/plugins/shop-helpers/.claude-plugin/marketplace.json does not exist: the plugin source is not a marketplace
```

`plasma-plugin.json` has `"harness": ["claude"]`, which is only for a folder that is a Claude Code plugin as well. Remove the `harness` key and sync again.

## Next steps

Continue to [The guard](/docs/the-guard/) to see what Plasma stops an agent from doing, or see [Apex](/docs/apex/) and [Commands](/docs/commands/) for plugin commands.
