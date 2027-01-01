# Kotlin / Android

Read before writing or editing Kotlin or Android code (Jetpack Compose or XML views). Language-agnostic rules stay in [`coding-standards.md`](../coding-standards.md); general UI and i18n rules in [`ux-ui-seo.md`](../ux-ui-seo.md).

## Existing code first on Android

The shared policy is [existing code first](../coding-standards.md#existing-code-first). Before adding an Android abstraction, search the feature package, DI modules, data sources and resource files for the existing owner. This applies especially to:

- ViewModels and UI-state holders;
- UseCases and domain operations;
- Repository interfaces and their implementations;
- DTOs, entities, mappers and API models;
- Retrofit services and their providers;
- Room databases, DAOs and helpers;
- DI modules and bindings.

Check who owns the state and the data, which layer already exposes the operation, and whether an existing contract can be extended without breaking its consumers. Extend the existing owner when it keeps the single responsibility. Add a separate implementation only for a concrete requirement: a different state or lifecycle scope, a security or trust boundary, an incompatible contract, or a readability/testability problem that extension would worsen. Do not merge unrelated responsibilities into one file just to avoid a new one. When consolidating, remove the obsolete implementation, its DI binding, imports and tests.

Moving or renaming a Kotlin file or class also moves its `package` declaration and every import, and it can break references the compiler does not see: fully qualified names in `AndroidManifest.xml`, navigation graphs and XML layouts, R8/ProGuard keep rules, reflection and serialization names, and Hilt/Room generated code. Moving it between Gradle modules changes the module dependencies and visibility (`internal`). Renaming a resource renames its `R.` and `@type/` references in every module and source set.

Preserve MVVM/Clean: `Presentation → Domain ← Data`. A documented project-specific architecture or deliberate contract wins over this default; state the reason in the change.

## Runtime test preflight

Builds, JVM tests and lint are the normal agent validation level. Physical-device
or emulator acceptance, APK installation, device interaction and live backend
operations require authorization for the current task. An existing connected
device, running emulator or debugging permission is environment state.

Before an authorized runtime test, use the shared
`~/.agent-workflows/bin/android_preflight.py` with the project root, SDK,
explicit ADB serial, built AGP `output-metadata.json`, variant, application ID,
installed test package/runner and observable success criterion. Its bounded
read-only checks verify the wrapper files, Java launch, SDK tools, selected
device state, completed boot, known focused permission dialogs and installed
instrumentation target. Pass each required permission as
`--permission android.permission.NAME=granted` or `=denied`.

Record prior evidence for task authorization, the intended device/profile,
blocking dialogs, backend or mock availability and isolated test data. The
`--runtime-authorized`, `--dialogs-reviewed`, `--backend-ready` and
`--test-data-ready` flags attest those already established facts. The executable
reports those attestations separately from its machine checks. Review the
project's required Java/Gradle/AGP compatibility and the exact installation
result before execution. A passing preflight establishes prerequisites.

The executable checks an existing local ADB server on loopback port 5037 and
compares its protocol version with the native client's local version output.
Its device diagnostics use fixed read-only smart-socket queries and bounded
shell-v2 output frames. This avoids native ADB's implicit server start/restart
behavior. An unavailable or incompatible server requires the owner's normal
tooling to resolve. Each diagnostic has an absolute deadline and a shared
one-MiB stdout/stderr capture limit.

Use a deadline for preflight, every ADB/tool call and the test execution itself.
Queue wait and build/test execution have separate budgets. Select the intended
serial explicitly for every device command. On missing, offline, unauthorized,
boot-blocked or dialog-blocked state, stop the test and notify the owner through
the shared local supervisor. Never use an indefinite `adb wait-for-device`,
select a replacement device, restart shared ADB, grant permissions, clear app
data or change device-wide settings as an automatic recovery.

Verify every authorized action through fresh observable evidence. A successful
shell exit alone does not establish a rendered screen, completed installation,
backend mutation or acceptance result. Store sanitized diagnostics under the
project's ignored `.output/android/` folder and preserve the original failure.

Specialized skills load on demand for CLI inspection (`android-cli`), permission
security (`android-permissions-security`), ANRs (`anr-audit-and-fix`), profiling
(`android-profiler`), Compose performance (`jetpack-compose-performance`), R8
reports (`r8-analyzer`) and existing test infrastructure (`android-testing-setup`).
Shared engineering policy remains in this guideline and its linked owners.

## No hardcoded UI text or colors

Always on for every Android/Kotlin task. Never hardcode user-facing text or UI colors in implementation code: screens, composables, fragments, activities, adapters, dialogs, ViewModels or feature code.

### User-facing text

Every static user-visible string lives in string resources (`res/values/strings.xml`, plus the project's existing localized `values-<locale>/` folders). This covers titles, subtitles, buttons, labels, dialogs, confirmations, snackbars, toasts, error and validation messages, empty and loading states, navigation labels, content descriptions, notifications, hints and placeholders.

```kotlin
// Wrong
Text("Save changes")

// Right: <string name="save_changes">Save changes</string>
Text(stringResource(R.string.save_changes))
```

- Compose: `stringResource`, `pluralStringResource`. XML layouts: `@string/...`. Views: `getString(R.string...)`.
- Dynamic text uses placeholders (`%1$s`, `%1$d`), `plurals` and `string-array`. Never build a sentence by concatenating hardcoded fragments.
- Keep `Context` out of ViewModels and the domain layer. Use the project's existing UI-text abstraction (e.g. a `UiText` holding a `@StringRes` id and args) or resolve the resource in the presentation layer. Preserve MVVM/Clean boundaries.

### UI colors

Never put color literals (`Color(0xFF...)`, `Color.Red`, `Color.parseColor`, `#RRGGBB` in layouts) in feature code. Use the project's single source of truth:

- `MaterialTheme.colorScheme.*` and the project's semantic tokens (`ui/theme/Color.kt`, `ui/theme/Theme.kt`);
- `res/values/colors.xml` via `colorResource(R.color...)` or `@color/...`.

```kotlin
// Wrong
Text(text = stringResource(R.string.status), color = Color(0xFF00AA44))

// Right
Text(text = stringResource(R.string.status), color = MaterialTheme.colorScheme.primary)
```

- Literals belong only inside that canonical theme/resource definition. Never create a second color system.
- Name colors semantically (`status_success`, `error_container`, `primary_action`), not after their hex value.
- Preserve light/dark themes, dynamic color, and any accent or theme values the project loads from backend configuration. Never replace those with static colors.

### Not in scope

Technical literals stay where they are: JSON/API field names, protocol identifiers, DB columns, route IDs, serialization keys, test fixtures, log tags and constants fixed by external contracts. Backend-provided dynamic content is not moved into `strings.xml`.

### Before an Android UI change is done

- Check added and modified Kotlin/XML UI code for hardcoded user-facing text and inline color literals. Run Android Lint (`HardcodedText`, `SetTextI18n`) where the project has it.
- Reuse existing string and color resources; add well-named ones only when needed. Verify placeholders and resource references, and follow the project's localization conventions.
- Commit resource-file changes in the same commit as the UI change that uses them.
- Scope: new and modified code only. No full-project audit per task and no rewriting of legacy code during fixes or refactors. Report relevant legacy violations under "Observed, not changed".

## Android security (MASVS)

Verify against the OWASP MASVS categories (STORAGE, CRYPTO, AUTH, NETWORK, PLATFORM, CODE, RESILIENCE, PRIVACY). This section covers the Android mechanisms; the shared controls stay in [security-privacy-logging](../security-privacy-logging.md). Cite a MASVS category when it helps; do not invent requirement numbers.

- **Storage:** keep secrets and sensitive data out of plaintext preferences, logs, backups and WorkManager `inputData`; use Keystore-backed encryption (e.g. EncryptedSharedPreferences/DataStore) and exclude sensitive files from backup rules.
- **Network:** TLS only, no cleartext traffic; use the network security config for deliberate exceptions; pin certificates only with an operational rotation plan.
- **Platform/IPC:** declare `android:exported` deliberately; protect exported activities, services, receivers and providers with permissions and validate every intent/URI. Disable `android:allowBackup` or scope it for sensitive data.
- **WebView:** no JavaScript bridge unless required; disable file access and mixed content; validate or allow-list URLs; keep the WebView component patched.
- **Auth and permissions:** least-privilege permissions with runtime rationale; no secrets in the APK; enforce authorization server-side.
- **Room and persistence:** no sensitive plaintext columns; test migrations; never ship `fallbackToDestructiveMigration` in production; preserve data integrity on failure.
- **Code and resilience:** no debug-only bypasses in release; never log tokens or PII; treat root/tamper detection as a signal, not as the only control.

## Error handling and coroutines

The shared standard is [error handling and resilience](../error-handling-and-resilience.md). On Android:

```kotlin
// Illustrative; adapt to the project's result types and layers.
try {
    repository.fetchProducts()
} catch (e: CancellationException) {
    throw e
} catch (e: IOException) {
    // Recoverable network failure: map to a retryable error outcome.
} catch (e: HttpException) {
    // Map by status: 401/403, 429, 4xx validation, 5xx.
}
```

- Always re-throw `CancellationException`. `runCatching` and `catch (e: Exception)` swallow it: exclude it explicitly or avoid them in suspend code.
- Use `viewModelScope`, `lifecycleScope` or the project's injected application scope; no `GlobalScope`. Handle expected failures inside `viewModelScope.launch` or propagate them to the established error boundary. `CoroutineExceptionHandler` is last-resort reporting, not recovery.
- `supervisorScope` / `SupervisorJob` only for genuinely independent children, each with its own handling. Work that must succeed or fail together stays in one `coroutineScope`.
- Retrofit/OkHttp: map `IOException`, `HttpException` and serialization exceptions to the project's result/error type in the data layer; never expose them past the repository. Treat a backend failure inside HTTP 200 as a failure.
- Room: `@Transaction` / `withTransaction` for atomic multi-step writes. No `fallbackToDestructiveMigration` and no clearing tables after a failed refresh or migration without an agreed recovery policy.
- WorkManager: return `Result.retry()` only for transient, retry-safe failures with bounded backoff, and `Result.failure()` for permanent ones; use unique work to prevent duplicate syncs. Never return `Result.success()` after a required stage failed.
- Flow: `catch` handles upstream only; map failures to UI state instead of letting a screen's stream die silently. `retryWhen` only with a bound and a transient-cause check.
- UI state: every failure ends loading; error messages come from string resources (a `UiText`/`@StringRes` mapping in the presentation layer), never `e.message`.

## Diagnostic logging

The shared standard is [diagnostic logging](../security-privacy-logging.md#diagnostic-logging). On Android:

- Reuse the project's mechanism: its logging wrapper, Timber only if already installed, Logcat, or a domain logging port. Never import `android.util.Log` or Timber into framework-independent domain modules.
- Reuse the project's existing tags and categories (for example `PAGING`, `OFFLINE`, `SYNC_CHECK`, `API_CHECK`) instead of a competing naming scheme. Centralize repeated tags and event names (for example a `LogTags` object) when the project does so.
- Developer log messages are not user-facing text: they stay out of `strings.xml`. The no-hardcoded-UI rule above is unchanged.
- Gate DEBUG and VERBOSE output to debug builds (`BuildConfig.DEBUG` or the logger's tree setup). Never log per recomposition, per Flow emission or per catalog item.
- HTTP ([HTTP logging](../security-privacy-logging.md#http-logging)): every Retrofit/OkHttp client keeps `HttpLoggingInterceptor` at `Level.BODY` when `BuildConfig.DEBUG` (else `NONE`), with `redactHeader(...)` for credential headers and body credentials redacted. Never lower it to `HEADERS`/`BASIC`, drop it from a new or merged client, or replace it with custom logs without the user's explicit approval.

Illustrative format for a product sync (not real output; pick metrics from the actual implementation and never invent values):

```text
SYNC_PRODUCTS | START | trigger=manual
SYNC_PRODUCTS | FETCH | batch=1 | received=500 | elapsedMs=230
SYNC_PRODUCTS | DATABASE | inserted=1020 | updated=164 | skipped=0
SYNC_PRODUCTS | COMPLETE | total=1184 | durationMs=1580
SYNC_PRODUCTS | ERROR | stage=fetch | batch=3 | httpStatus=503 | retryable=true
SYNC_PRODUCTS | RETRY | attempt=2 | delayMs=2000
```
