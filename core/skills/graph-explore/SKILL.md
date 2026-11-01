---
name: graph-explore
description: Map an unfamiliar codebase with the code-review-graph MCP tools: architecture, communities, callers and callees, flows. Use to narrow which files to read; the source stays authoritative.
---

## Explore Codebase

Use the code-review-graph MCP tools to find your way around the codebase.

### Steps

1. Call `get_architecture_overview_tool` for the community structure. Call `list_communities_tool`, then `get_community_tool`, only for the modules you need.
2. Call `semantic_search_nodes_tool` to find a function or class by name or keyword.
3. Call `query_graph_tool` with `callers_of`, `callees_of` or `imports_of` to trace relationships. `children_of` on a file lists its functions and classes.
4. Call `list_flows_tool`, then `get_flow_tool` for one flow, to follow an execution path.
5. Call `find_large_functions_tool` to find oversized functions.
6. Call `list_graph_stats_tool` only when you need node, edge and language counts.

## Token Efficiency Rules
- Call `get_minimal_context_tool(task="<your task>")` before any other graph tool.
- Pass `detail_level="minimal"` wherever a tool accepts it. Use "standard" only when minimal is not enough.
- Prefer a targeted `query_graph_tool` call over a broad listing call.
- Budget: about five tool calls and 800 tokens of graph output per task.
- Read the implementation and its tests before changing code. The graph narrows scope; it does not replace the source.

## Local adaptation (not upstream text)

- Vendored from [tirth8205/code-review-graph](https://github.com/tirth8205/code-review-graph)
  v2.3.9, skill `explore-codebase`, renamed `graph-explore`. Provenance: `docs/THIRD-PARTY-SKILLS.md`.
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
