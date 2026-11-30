<!-- referent: pstack plugins/pstack/skills/thermos/SKILL.md @36885ea (a second model reads the same brief); differs: one short-lived Orca worker, waited for by its `worker_done`, and its model is the owner's choice -->
# A critique by another provider's model

When the owner names a Gemini or Codex model for the pre-mortem or the post-mortem (`model: <name>` in the arguments; Gemini's Orca agent id is `antigravity`), the critique runs as an Orca worker instead of an `Agent` launch. `<role>` is `pre-mortem` or `post-mortem`, `<step>` is `premortem` or `postmortem`.

1. Write the worker's spec to a scratch file and pass `--spec-file <file>` (never `--spec`, whose double quotes let the shell execute backticks). The spec tells the worker to read and follow `${CLAUDE_PLUGIN_ROOT}/agents/<role>.md` (its role, output file and frontmatter keys, since a worker has no `subagent_type`) before it runs `fwx plan brief <dir> <step>` with the flags and the language of the launch.
2. Start it as a short-lived supervised worker: `orca orchestration worker-start --agent <antigravity|codex> --model <his model id> --worktree path:<the main checkout> --task-title "<phase> <step>" --spec-file <file> --json` (`worker-start --help` lists the options; `--model` is how the owner's model reaches the worker).
3. Then end your turn and let its `worker_done` wake this session (do not poll). Once woken, remove `<file>`, run `orca orchestration worker-release --dispatch <id>`, and go on to the status. A worker that settles without writing `<step>.md` is read by the status as `failed`.
