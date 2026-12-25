---
title: What Plasma is
description: Manage coding agent skills, tool servers, permissions, and hooks across every project on one computer from one folder.
---

When you use a coding agent on several repositories, each project soon grows its own setup. You copy a skill into one repo, update a tool server in another, and forget a third. Months later, one project carries an old token while another lost a hook without warning.

Plasma is a command-line program that keeps those settings in one place on your computer, a folder called your *stack*. You edit a setting once, and `plasma` writes the files your agent reads in each project. It is open source under the Apache 2.0 license, with no account, no remote server, and no background process.

Plasma supports Claude Code fully, with partial support for Codex and Antigravity; see [Coding agents](/docs/coding-agents/).

## A short example

Suppose you work on three repositories: `shop`, `blog`, and `api`. You already have two *tool servers*, `docs-search` and `tickets`, and two linked *skills*, `release-notes` and `proofread`, in your stack. A tool server gives your agent extra tools; Claude Code and many programs call it an MCP server. A skill is a folder of instructions your agent loads when a task fits.

Each repository gets a *project file* naming what it uses. Here are the key lines for `shop`:

`~/stack/config/projects/shop.claude.json`

```json
{
  "project": "shop",
  "project_path": "~/code/shop",
  "servers": ["docs-search", "tickets"],
  "skills_keep": ["release-notes"]
}
```

In `blog`, you list `docs-search` and keep `proofread`. In `api`, you leave `servers` empty and omit `skills_keep`.

Write these settings into every project:

```sh
plasma sync --all --apply
```

Now `shop` has both servers and only `release-notes`, while `blog` has `docs-search` and only `proofread`. Because its `servers` list is empty, `api` gets no servers, and without a `skills_keep` list it gets every linked skill in your stack. When a server address changes later, you edit it once in your stack and run the same command again.

## Who does not need Plasma

Skip Plasma if you work on one project, where Claude Code's `.claude/` folder is enough. Skip it too if you want all settings committed in each repository; `rulesync` or `ruler` fit that model.

Plasma is not a coding agent or a model, and it ships no skills of its own. It is also not a secret vault or a sandbox. Secrets sit in a plain JSON file readable by your account, and [the guard](/docs/the-guard/) checks command text rather than isolating the shell.

## Next steps

Continue to [Install Plasma](/docs/install/) to create your stack, then [Your first project](/docs/your-first-project/) to register a repository.
