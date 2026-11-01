---
name: graph-review-delta
description: Token-efficient blast-radius context for the changes since the last commit, from the code-review-graph MCP tools. Context for a review, not the review process.
argument-hint: "[file or function name]"
---

# Review Delta

Review only the changed code and its blast radius.

## Steps

1. Call `get_minimal_context_tool(task="review changes")`. If it returns `status: not_ready`, call `build_or_update_graph_tool()` and continue.
2. Call `detect_changes_tool(detail_level="minimal")` for risk-scored changed functions, test gaps and affected flows. Changes come from `git diff` against `HEAD~1`; if the argument names a file, pass it in `changed_files`.
3. Call `get_review_context_tool(detail_level="minimal")` when you need source snippets for the changed areas and `review_guidance` (untested functions, wide blast radius, inheritance changes).
4. For each untested high-risk function, confirm with `query_graph_tool(pattern="tests_for", target="<function>")`.
5. Use `detail_level="standard"` only for a high-risk item the minimal output leaves unclear. Do not load whole files unless a snippet is not enough.

## Report

- Summary: one line
- Risk: low, medium or high, from the blast radius
- Issues: bugs, missing tests, style
- Blast radius: impacted files and functions
- Recommendations

## Local adaptation (not upstream text)

- Vendored from [tirth8205/code-review-graph](https://github.com/tirth8205/code-review-graph)
  v2.3.9, skill `review-delta`, renamed `graph-review-delta`. Provenance: `docs/THIRD-PARTY-SKILLS.md`.
- This skill supplies graph context only. Our guidelines, roles and skills own the
  process and the result. When the `reviewer` role or `two-axis-code-review` is active, report in its format; the upstream output format applies only to a standalone request.
- Needs the `code-review-graph` MCP server (registered per user). If its tools are
  missing, say so and fall back to grep/glob. Never invent graph results.
- The first build writes `.code-review-graph/` in the repository root (with its own
  inner `.gitignore`). Do not edit the project's `.gitignore` unless asked.
- No auto-update hooks are installed in this setup. Call `build_or_update_graph_tool()`
  when the graph is stale: after a branch switch, a pull or large edits.
- Graph output is a lead, not evidence. Confirm each finding in the source before you
  report it or change code.
- Never post PR comments, push, or run any Git write as part of a review.
