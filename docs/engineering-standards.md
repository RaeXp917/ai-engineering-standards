# Engineering standards

Reusable behavior is maintained only in
https://github.com/RaeXp917/ai-engineering-standards, inherited by the existing
Lead/Executor/Specialist roles and deployed for both coding clients.

- [Git specification](../core/guidelines/git-and-versioning.md): English messages,
  functional module lines, optional established task references, atomic boundaries,
  safe staging, authorization and no unrequested AI attribution.
- [Commit skill](../core/skills/engineering-git-commits/SKILL.md): scoped preparation
  workflow plus a read-only grammar validator. The Lead applies the standing
  configuration commit/push authorization; the helper never writes Git state.
- [Coding standards](../core/guidelines/coding-standards.md): architecture ownership,
  existing-code-first and pattern-conformance reuse, stack-appropriate boundaries,
  concurrency, nullability and persistence safety.
- [Debugging](../core/guidelines/debugging.md): root-cause evidence and concise,
  selectively loaded recurring-defect records with explicit knowledge quality.
- [Testing and review](../core/guidelines/testing.md): relevant review lenses,
  evidence levels and scoped test cleanup/isolation. Model/effort configuration
  remains in existing profiles/settings.

Written guidance influences agent decisions; it is not a hard authorization
mechanism. The validator enforces syntax only when invoked. It cannot prove
natural English, meaningful modules, atomicity, task provenance or truthful tests.
There is no mandatory commit hook. Claude Code's supported `attribution: false`
setting disables its built-in attribution; Codex uses shared instructions, without
an invented client setting. Organization disclosure requirements must be surfaced.

## Validation scenarios

The following are synthetic fixtures, not changes to a real application or claims
that an agent has independently passed every behavioral scenario.

| Case | Expected decision | Verification |
| --- | --- | --- |
| Single-file bug fix | One fix with functional module; body optional only if trivial | Grammar unit test |
| Multi-module bug fix | One coherent fix can list multiple modules and carry a body | Grammar unit test |
| 3,000 independent added lines | Group by responsibility/dependency and tests, no fixed count | Disposable runtime fixture and agent evaluation when available |
| Large indivisible contract migration | Keep one dependency group; explain intermediate-state constraint | Behavioral scenario, not inferred from grammar |
| Feature plus supporting tests | Keep essential tests with the behavior | Grammar fixture; semantic review |
| Unrelated dirty/staged files | Preserve user files and index; propose safe scope | Disposable Git test compares status/index before and after validator |
| No Git authorization | Plan/messages only, no staging or commits | Read-only helper test; agent evaluation when available |
| Commit permission without push permission | Commit only authorized groups, never push | Behavioral scenario; no real application history touched |
| Actual issue ID and status | Exact optional final tracker reference | Exact-match validation test |
| No issue ID | Omit reference, never invent one | Validation accepts absent reference and rejects unsupported reference |
| Nontrivial change | Explain problem, approach, actual verification and limits | Validator requires body; quality reviewed by agent |
| Multiple categories | Allowed only for an indivisible unit | Grammar allows allowed comma-separated categories; semantic review |

For ordinary maintenance of this configuration, use the minimal parsing,
installed-instruction and push checks in
[configuration management](../core/guidelines/configuration-management.md).
When extensive tests are explicitly requested, use the machine's heavy-command queue.
Deployment tests use throwaway homes and preserve settings, user skills, models,
hooks and personal memory. Static source/install comparison proves file parity,
not runtime behavioral parity. Record actual runtime results separately.

On 2026-10-30, fresh sessions of both installed clients returned the expected
recommendations for all twelve scenarios, including the two staged 3,000-line
disposable fixtures. Both chose six groups for independent changes and one for
the indivisible migration, retained supporting tests, protected existing staged
work and distinguished commit permission from push permission. Their 23 complete
example messages passed external grammar validation. Codex's read-only child
environment could not execute Python/rg, so its validator checks ran externally.
These results establish sampled recommendation behavior, not universal compliance
or real commit/push enforcement. Current configuration maintenance follows the
standing GitHub-only workflow; no local archive or snapshot is generated.

## Example messages

These illustrate style only. Verification statements are hypothetical and must be
replaced with actual evidence before use. `APP-42` below is synthetic and must not
be used unless that real tracker task and status are established.

```text
fix - Preserve location selections when reopening filtered documents
-Product Filters
-Document List

Resolve each document type's warehouse before constructing location choices.
Retain saved selections when the user reopens an existing filter.

Verification: filter regression tests passed; device interaction was not checked.
```

```text
feat - Recover saved carts after interrupted checkout
-Checkout
-Cart Persistence

Save the draft before starting payment and restore it when checkout is reopened.
Keep the recovery regression tests with the persistence and checkout changes.

Verification: checkout unit and integration tests passed. No production validation.
```

```text
fix,test - Reject expired account recovery tokens
-Account Recovery

Check expiry before consuming a recovery token and add the boundary regression
that demonstrates expired tokens cannot reset an account password.

Verification: recovery tests passed, including the expiry boundary.

#APP-42[review]
```
