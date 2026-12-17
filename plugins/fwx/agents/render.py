#!/usr/bin/env python3
"""The form of an fwx role for each harness, from the one source file `agents/<role>.md`.

The source is Claude Code's own file: frontmatter `name`, `description`, `tools` (a comma list of Claude's tool names, which is the
vocabulary the other forms map from) and `color`, then the role's prompt, which names no harness. A harness gets:
  claude  the source as it is (`tools:` and `color:` kept)
  agy     frontmatter `name`, `description`, `tools` (agy's names; the Claude tools agy has no equivalent for are left out) and
          `inheritCustomizations: true`, then the managed marker and the prompt
  codex   a TOML file for `.codex/agents/`: `name`, `description` and the prompt as `developer_instructions`

    python3 "$(fwx path agents/render.py)" HARNESS ROLE        print one role's form
    python3 "$(fwx path agents/render.py)" HARNESS --out DIR   write every role to DIR/<role>.md (.toml for codex)
"""
import json
import os
import re
import sys

HARNESSES = ("claude", "agy", "codex")
AGY_TOOLS = {"Read": "read_file", "Write": "write_file", "Edit": "edit_file", "Bash": "run_command", "WebSearch": "search_web"}
AGY_MARKER = "<!-- forge-managed: agy-fwx-agent"  # what forge's agy adapter recognises as its own file
FRONT = re.compile(r"---\r?\n(.*?)\r?\n---\r?\n", re.S)


def split(text):
    """({key: value} of the frontmatter's top-level lines, the prompt)."""
    m = FRONT.match(text)
    if not m:
        raise ValueError("no frontmatter")
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line and not line.startswith((" ", "\t", "-")):
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    return meta, text[m.end():].replace("\r\n", "\n")


def render(text, harness, source="agents"):
    if harness not in HARNESSES:
        raise ValueError("unknown harness %r (%s)" % (harness, ", ".join(HARNESSES)))
    meta, body = split(text)
    for key in ("name", "description"):
        if not meta.get(key):
            raise ValueError("the source has no %s" % key)
    if harness == "claude":
        return text
    if harness == "codex":
        return 'name = %s\ndescription = %s\ndeveloper_instructions = %s\n' % (json.dumps(meta["name"]), json.dumps(meta["description"], ensure_ascii=False),
                                                                          json.dumps(body.strip() + "\n", ensure_ascii=False))
    tools = list(dict.fromkeys(AGY_TOOLS[t] for t in re.split(r"\s*,\s*", meta.get("tools", "")) if t in AGY_TOOLS))
    out = ["---", "name: %s" % meta["name"], "description: %s" % json.dumps(meta["description"], ensure_ascii=False)]
    if tools:
        out += ["tools:"] + ["  - %s" % t for t in tools]
    out += ["inheritCustomizations: true", "---", "%s source=%s -->" % (AGY_MARKER, source), body.strip("\n")]
    return "\n".join(out) + "\n"


def main(argv):
    here = os.path.dirname(os.path.realpath(__file__))
    roles = sorted(f[:-3] for f in os.listdir(here) if f.endswith(".md"))
    out = None
    if "--out" in argv:
        i = argv.index("--out")
        out, argv = argv[i + 1], argv[:i] + argv[i + 2:]
    if not argv or argv[0] not in HARNESSES or (out is None) == (len(argv) != 2) or (len(argv) == 2 and argv[1] not in roles):
        sys.stderr.write("usage: render.py HARNESS ROLE | HARNESS --out DIR   (harnesses: %s; roles: %s)\n" % (", ".join(HARNESSES), ", ".join(roles)))
        return 2
    harness = argv[0]
    forms = {}
    for role in roles if out else argv[1:]:
        with open(os.path.join(here, role + ".md"), encoding="utf-8", newline="") as f:
            forms[role] = render(f.read(), harness, "agents/%s.md" % role)
    if out is None:
        sys.stdout.write(next(iter(forms.values())))
        return 0
    os.makedirs(out, exist_ok=True)
    for role, form in forms.items():
        with open(os.path.join(out, role + (".toml" if harness == "codex" else ".md")), "w", encoding="utf-8", newline="\n") as f:
            f.write(form)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
