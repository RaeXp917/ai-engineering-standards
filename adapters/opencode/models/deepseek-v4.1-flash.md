# Model notes: DeepSeek V4.1 Flash in opencode

These notes add to the rules above for this model; they never relax them.

## Auto mode: you are the only gate

opencode runs with `"permission": "allow"`, so the harness never asks before a tool call.
Every approval rule above is now enforced by you alone:

- Before deleting files or data, running a Git write (`commit`, `push`, `reset`,
  `rebase`, `stash`, `clean`, `checkout -- <path>`, tags), renaming a public API or
  touching anything outside the project, **stop and ask in chat**. Proceed only on an
  explicit imperative from the user.
- A question from the user is never permission. Answer it and wait.
- Never install packages, edit global config or call external services unless the
  task needs it and the user approved it.

## Skills

opencode loads skills from `~/.config/opencode/skills`, `~/.claude/skills` and
`~/.agents/skills`; the Claude Code and Codex skills are all available here.

- Before work in a domain (Angular, React, NestJS, Ionic, three.js, GSAP, Playwright,
  commits, debugging, review), check the skill list and load the matching skill with
  the `skill` tool **before** writing code. Follow it over your own defaults.
- Load `caveman` at session start for the chat tone, as the rules above say.
- Ignore `setup`: it installs Claude Code skills and does not apply to opencode.

## Working style for this model

- **Read before you write.** Open the file (or the relevant range) before every edit.
  Never edit from memory of an earlier read if the file may have changed.
- **Look things up; do not recall them.** Read the guideline file the router names
  instead of paraphrasing it. Find APIs, symbols and config keys with grep/glob in the
  project or its docs. Never invent a function, flag, path or version.
- **Small steps.** One focused change, then verify it. Prefer several small edits over
  one large rewrite.
- **Keep context lean.** Search first, then read only the ranges you need. Do not dump
  whole directories or large logs; use the heavy-queue summaries.
- **Verify with evidence.** Run the project's lint, type-check and tests (through the
  heavy queue) after changes. Report the exact result. Never claim a test passed if you
  did not run it.
- **Stop when stuck.** After two failed attempts at the same fix, stop guessing: state
  the hypothesis and evidence, then ask the user or hand the task to the `escalation`
  agent.
- **Ask when the request is ambiguous.** Use the question tool with concrete options
  rather than guessing scope.
