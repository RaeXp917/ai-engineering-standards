---
name: graph-debug
description: Graph context for a bug: trace callers, callees, flows and recent changes with the code-review-graph MCP tools. Feeds the debugging guideline and diagnosing-bugs; never replaces their loop.
---

## Debug Issue

Trace a bug through the knowledge graph before reading source.

### Steps

1. Call `semantic_search_nodes_tool` to find code related to the issue.
2. Call `query_graph_tool` with `callers_of` and `callees_of` to trace the call chain in both directions.
3. Call `get_flow_tool` for the execution path that reaches the suspect code. Its entry point is where the bug is triggered.
4. Call `detect_changes_tool` to check whether a recent change caused the issue.
5. Call `get_impact_radius_tool` on the suspect files to see what a fix would affect.

## Token Efficiency Rules
- Call `get_minimal_context_tool(task="<your task>")` before any other graph tool.
- Pass `detail_level="minimal"` wherever a tool accepts it. Use "standard" only when minimal is not enough.
- Prefer a targeted `query_graph_tool` call over a broad listing call.
- Budget: about five tool calls and 800 tokens of graph output per task.
- Read the implementation and its tests before changing code. The graph narrows scope; it does not replace the source.

## Local adaptation (not upstream text)

- Vendored from [tirth8205/code-review-graph](https://github.com/tirth8205/code-review-graph)
  v2.3.9, skill `debug-issue`, renamed `graph-debug`. Provenance: `docs/THIRD-PARTY-SKILLS.md`.
- This skill supplies graph context only. Our guidelines, roles and skills own the
  process and the result. The debugging guideline and `diagnosing-bugs` own the loop: graph findings become hypotheses to test, not conclusions.
- Needs the `code-review-graph` MCP server (registered per user). If its tools are
  missing, say so and fall back to grep/glob. Never invent graph results.
- The first build writes `.code-review-graph/` in the repository root (with its own
  inner `.gitignore`). Do not edit the project's `.gitignore` unless asked.
- No auto-update hooks are installed in this setup. Call `build_or_update_graph_tool()`
  when the graph is stale: after a branch switch, a pull or large edits.
- Graph output is a lead, not evidence. Confirm each finding in the source before you
  report it or change code.
