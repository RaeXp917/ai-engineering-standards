# Coding Standards

General, language-agnostic standards for writing and editing code. Read this before any code change. Language-specific rules live in [`languages/`](languages/README.md) (index per language); framework-specific rules in [`angular-frontend.md`](angular-frontend.md) and [`backend-nodejs.md`](backend-nodejs.md).

## Core principles

- **No code duplication** unless genuinely required — i.e. two things that *look* alike but are semantically independent and will evolve separately. Extract shared logic into utilities, base classes, or reusable components.
- **Modularity and reusability first.** Design every new piece so it can be reused, not welded to its first consumer.
- **Long-term maintainability** outweighs short-term convenience. Prefer the design that will still make sense in a year.
- **Single Responsibility.** Each function, class, and component has one reason to change. Split large units into smaller composable ones.
- **Immutability by default.** Don't mutate inputs, props, or shared state in place — create new objects/arrays and assign. (Framework specifics, e.g. Angular signals, in the frontend guide.)
- **Errors at boundaries only.** Validate and handle errors where untrusted data enters (API edges, I/O, user input). Don't wrap internal calls in defensive `try/catch` "just in case". Failure classification, cancellation, retries and error states: [error handling](error-handling-and-resilience.md).
- **Shared packages hold only what is shared.** A symbol goes in a shared/common package only when 2+ consumers use it; single-consumer types and constants stay local to that package.

## Architecture and ownership

Correct ownership matters more than the number of files or abstractions. Before
editing, understand the established architecture, responsibility boundaries, data
and state flow, dependencies, persistence contracts, error handling, public
interfaces and tests. Identify the owner of the changed behavior first.

Extend or reuse the existing owner of a responsibility before adding another
implementation ([existing code first](#existing-code-first)).
Create a file or layer only for a distinct responsibility. Keep persistence and
networking out of screens, components, controllers or ViewModels when the project
assigns those concerns elsewhere. Preserve dependency direction and business
behavior; a small fix is not authorization to redesign the application.

Adapt to the stack. For Android projects already using MVVM/Clean, respect
`Presentation → Domain ← Data`. Other projects follow their own component/service,
application/domain/infrastructure, widget/state/data or library boundaries.
Never impose one project's architecture on another.

After editing, review imports, dependencies, data flow, error boundaries, state
updates and affected interfaces. Handle nullability explicitly at trust boundaries;
do not hide missing required data with arbitrary defaults. Decide which layer owns
each important failure and what controlled outcome it produces
([error handling](error-handling-and-resilience.md)). Respect structured
concurrency, cancellation and lifecycle ownership; release listeners, resources
and work when their owner ends. Preserve persistence compatibility and migration
safety without wiping real user state.

Follow existing dependency, naming, formatting and documentation conventions.
Apply the language-specific guide and security/performance/test guidelines when
relevant. Do not install extra tools or dependencies without demonstrated need and
authorization. Release/version actions follow the existing Git guideline.

## Existing code first

Before adding a file, class, interface, DTO, repository, provider, service or any
other abstraction, find the project's existing owner of that responsibility. Reuse
or extend it; a separate implementation needs a concrete reason.

**Decide in this order before writing code:** is the code needed at all (remove or
configure instead)? → does the codebase already provide it (search before adding a
parser, table or allow-list; reuse or promote the existing owner)? → does the
language standard library or platform/framework provide it? → does an
already-installed dependency provide it? → only then write the minimum clear
implementation. This prefers less unnecessary code, not less correct code: never
cut validation, security, accessibility, error handling or required tests, never
add a dependency merely to avoid a small clear implementation, and never merge
unrelated responsibilities. A Repository interface, UseCase or security boundary
the architecture requires still belongs there.

1. **Search first.** Look for existing implementations serving the same or a closely
   related responsibility: the relevant feature package, interfaces and their
   implementations, DI registrations, tests and recent changes.
2. **Inspect before reusing.** Read the callers, consumers, contracts, error modes,
   lifecycle and architectural ownership. An existing implementation is safe to
   extend only when its contract and layer still fit. Existing is not the same as
   active: from real references, DI/runtime wiring and the project's contracts,
   classify it as **live** (wired into the active path), **leftover** (superseded
   but still present) or **ghost** (unreferenced, unfinished or documented only).
   Extend the live owner; never build on a leftover or ghost one, and delete either
   only when cleanup is in scope.
3. **Prefer extension or reuse.** Add the method, parameter, capability or adapter to
   the existing owner while it stays cohesive. Reuse an existing implementation
   instead of wrapping it in a near-identical one.
4. **Create separately only with a concrete reason:** a different architectural layer
   or ownership, a security or trust boundary, a distinct lifecycle or state
   ownership, an incompatible contract, or a readability/testability problem that
   extending would worsen.
5. **Don't force unrelated responsibilities together.** Merging unrelated behavior
   into an existing file or class just to reduce file count is not reuse; a separate
   unit for a distinct responsibility is correct.
6. **Consolidate fully.** When merging duplicates, remove the obsolete
   implementation, its registration or binding, imports, tests and references. Never
   leave a shim or a second code path behind.

Before writing a new abstraction, answer:
**"Why can this not be implemented cleanly in the project's existing code?"**
If the answer is not concrete, extend what exists. Correct architectural judgment
matters more than minimizing file count.

**Pattern evidence.** For a new file, class, interface, provider, DTO, repository,
service or mechanism, name the established implementation it follows (file/pattern)
or state the concrete responsibility that makes a separate one necessary. Passing
tests do not justify a second way of doing the same thing. Follow the pattern that
is actually correct: if the canonical implementation is wrong or does not fit, say
why and escalate or propose the correction instead of copying it or silently
inventing a parallel one.

## Usage and blast radius

- **Search textually before changing a shared symbol.** Before renaming, removing or changing the signature of a public symbol, type, endpoint, route, preference key or DTO field, search the repository for it as a whole word (`git grep -n -w -F <name>`). It is complete by design: it may over-report comments and same-named symbols, but it never misses a textual occurrence. Search the other spellings too — `snake_case` in JSON or a backend field, `camelCase` in Kotlin or TypeScript, `kebab-case` in a route or feature flag — and treat zero hits as unused only when the name is not built at runtime.
- **Moving, renaming or deleting a source file** follows the same search for its path and module name: imports, build and CI scripts, tooling config, generated and reflection-based references. Check that the destination holds no conflicting work and that the new name does not collide case-insensitively (Windows, macOS). Prefer a version-controlled move (`git mv`) over copy-and-delete; remove a superseded file only after its replacement is wired in and verified.
- **A graph is a map, not a completeness proof.** Code graphs and impact-radius tools (the `graph-*` skills) are good at inferred callers, imports and flows, but name-based linking misses re-exports, dynamic names, reflection, DI wiring and cross-language contracts. Use the graph to decide where to look, then confirm the hits textually and by reading the files.

## Size and complexity

- **Judge by responsibility, not by a number.** Split a function that does more than one thing, needs a comment to follow, or does not fit on one screen; split a file that holds unrelated concerns. A long linear single-purpose block (a parser, a mapping table) is fine.
- **Measure with the project's own linter, and propose before imposing.** Use the size or complexity rules the project already runs (ESLint, detekt `LongMethod` / `CyclomaticComplexMethod`, ruff `C901`, clippy `too_many_lines`); Kotlin has no automated route outside detekt, and only where the project runs it. Never add a universal limit, lint dependency, baseline file or suppression the project did not ask for. For an existing codebase, propose a threshold near its 95th percentile, and never raise a limit or grow a baseline to make a gate green.

## Naming & clarity

- **Meaningful, self-documenting names.** A good identifier beats a comment.
- **Field/property names camelCase; string constant values kebab-case** (statuses, types, modes — e.g. `completionMode: 'required-only'`). The project's existing convention wins.
- **No magic numbers or strings.** Hoist them to named constants (in JS/TS: `as const` objects, see [javascript-typescript](languages/javascript-typescript.md)).
- Prefer clear code over clever code. Optimise for the next reader.

## Comments

- **Never delete or rewrite existing comments** except to correct one that is wrong or unclear; preserve the original intent.
- Add comments for non-obvious logic, side effects, and "why" decisions. Never add comments that just restate the code.

## Proactive hidden-issue detection

Don't stop at "it compiles." During substantive changes, hunt for and surface these — fix the high-confidence ones, ask before bulk changes:

- **Name collisions** (same symbol as interface vs enum vs class; same export from multiple files). **Resolve by renaming** the non-canonical side to something clearer — not by import-path workarounds.
- **Duplicate exports / duplicated implementations** across modules (two `deepMerge`s, two DTOs with the same name). Dedupe to one canonical and re-export if needed.
- **Bypasses** — `@ts-ignore`, `@ts-expect-error`, `eslint-disable`, `as any`, suspicious assertions. Each is a flag: investigate and remove if the real issue can be fixed.
- **Stale shims / "moved to X" re-exports** — artifacts of an unfinished migration. Either finish the migration or document why the shim must stay.
- **`TODO` / `FIXME` / `HACK` / `XXX`** — surface them; ask whether to resolve now or leave with a real ticket reference.
- **Half-finished migrations** — a renamed folder with one straggler import, a feature split across old and new locations, mappers/types that disagree. After moving or splitting directories, grep tooling config (lint overrides, package scripts, CI paths, tsconfig `paths`, test globs) for the old path: a glob that matches nothing fails silently.

When grouping imports, **use the highest available barrel** (`from './enums'`, not `from './enums/foo/bar.enum'`) and **merge consecutive imports from the same module** into one statement.

Surface findings explicitly: list what you found, classify by severity, fix the high-priority ones or get a steer before bulk-changing.

## Porting & migrations

- **Port, don't reinvent.** When moving a feature to a new stack/codebase, start from the existing implementation: keep its UI and behavior, and change only the wiring (imports, providers, types). Write something new only when the user agrees the old one shouldn't carry over.
- **The target contract is the source of truth.** Before mapping a field, verify the target backend actually emits it (schema/DTO/mapper). A field the API never sends is dead code — don't add types for it. If something needed is missing from the contract, stop and ask.

## Throwaway & helper scripts

- Write codemods, one-off migration scripts, and mass-edit helpers to the **active project root** (so they show up in git status and the user can review them) — not `/tmp` or `$HOME`.
- **Delete the script once the task is done**, before reporting complete. Never leave stray scripts scattered around.
- **Scripted rewrites of data/config files** (JSON/YAML form definitions, settings, schema setups, seeds) need the user's approval per case: prompt first, offering individual reviewable edits as the alternative. Read-only scripts that scan or verify such files are always fine.
- **All generated output in one git-ignored folder.** Test results, Playwright reports/traces, screenshots, coverage, logs → `.output/<tool>/` at the repo root (or the project's existing convention). Never create ad-hoc output dirs. When you create `.output/` or `.team/`, ensure it is in `.gitignore` before the first run that writes there; never commit generated output. Don't edit `.gitignore` for output the project's own tooling already produces (e.g. `build/`) unless asked; report the gap under "Observed, not changed". Exception: the heavy queue keeps its full command logs centrally in `~/.agent-workflows/logs/<project>/`, outside every repo.
- Pure scratch files that the user never needs to see may use the session scratchpad instead.

## Before you call it done

- Run the project's **format / lint / build / test** commands that exist in the repo.
- **Check text integrity** after editing any text file (source, resources, config, docs), whichever tool wrote it: run `python3 "$HOME/.agent-workflows/bin/text_integrity.py"` (`python` on Windows) inside the repo. It reads every changed and untracked text file and reports, compared with `HEAD` so pre-existing content is not blamed: invalid UTF-8, new `U+FFFD`, new mojibake (UTF-8 bytes read as cp1252/Latin-1, e.g. each Greek letter shown as two Latin characters), an added or removed BOM, newly mixed line endings. It never modifies files. Fix each finding by hand from Git history or the intended text; never re-encode or rewrite a whole file to silence it. This check is mandatory before declaring any task complete; a non-zero exit blocks "done" until each finding is fixed or explained.
  - **File or terminal?** Garbled text in command output, a log or a tool display is not file corruption until the file's bytes say so. Judge by the bytes (this check, `git diff`, a hex dump), never by how a console renders them, and never "fix" a file that is valid UTF-8.
  - **Preserve what is intentional.** A file that is deliberately not UTF-8 (its base version was not either), its BOM and its line endings stay as they are; edit only the damaged lines, and leave the user's other uncommitted changes untouched.
- Re-read your own diff: did you leave debug logging, commented-out code, or orphaned imports/variables your change created? (Remove only what *your* change orphaned — never pre-existing dead code without asking.)
