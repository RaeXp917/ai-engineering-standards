---
name: graph-build
description: Build or update the code-review-graph knowledge graph for the current repository through the code-review-graph MCP server. Use before other graph-* skills when the graph is missing or stale.
argument-hint: "[full]"
---

# Build Graph

Build or incrementally update the knowledge graph for this repository.

## Steps

1. Call `list_graph_stats_tool`. If `last_updated` is null, the graph has never been built.
2. For a first build, or when the argument is `full`, call `build_or_update_graph_tool(full_rebuild=True)`. Otherwise call `build_or_update_graph_tool()` for an incremental update.
3. Report the response: `status` (`ok`, `partial` or `error`) and `summary`.

## When to Use

- First set-up of a repository, or after a branch switch or large refactor.
- When the graph looks stale. Hooks installed by `code-review-graph install` run an update after each edit and before each commit, so manual builds are rarely needed.

## Notes

- The database is `.code-review-graph/graph.db` in the repository root.
- Binary files, dependency and build directories, and patterns in `.code-review-graphignore` are skipped.
- For the list of supported languages call `get_docs_section_tool(section_name="languages")`.

## Local adaptation (not upstream text)

- Vendored from [tirth8205/code-review-graph](https://github.com/tirth8205/code-review-graph)
  v2.3.9, skill `build-graph`, renamed `graph-build`. Provenance: `docs/THIRD-PARTY-SKILLS.md`.
- This skill supplies graph context only. Our guidelines, roles and skills own the
  process and the result. 
- Needs the `code-review-graph` MCP server (registered per user). If its tools are
  missing, say so and fall back to grep/glob. Never invent graph results.
- The first build writes `.code-review-graph/` in the repository root (with its own
  inner `.gitignore`). Do not edit the project's `.gitignore` unless asked.
- No auto-update hooks are installed in this setup. Call `build_or_update_graph_tool()`
  when the graph is stale: after a branch switch, a pull or large edits.
- Graph output is a lead, not evidence. Confirm each finding in the source before you
  report it or change code.
- The upstream note about hooks does not apply here: none are installed.
