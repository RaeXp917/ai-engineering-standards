# Kotlin / Android

Read before writing or editing Kotlin or Android code (Jetpack Compose or XML views). Language-agnostic rules stay in [`coding-standards.md`](../coding-standards.md); general UI and i18n rules in [`ux-ui-seo.md`](../ux-ui-seo.md).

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

## Diagnostic logging

The shared standard is [diagnostic logging](../security-privacy-logging.md#diagnostic-logging). On Android:

- Reuse the project's mechanism: its logging wrapper, Timber only if already installed, Logcat, or a domain logging port. Never import `android.util.Log` or Timber into framework-independent domain modules.
- Reuse the project's existing tags and categories (for example `PAGING`, `OFFLINE`, `SYNC_CHECK`, `API_CHECK`) instead of a competing naming scheme. Centralize repeated tags and event names (for example a `LogTags` object) when the project does so.
- Developer log messages are not user-facing text: they stay out of `strings.xml`. The no-hardcoded-UI rule above is unchanged.
- Gate DEBUG and VERBOSE output to debug builds (`BuildConfig.DEBUG` or the logger's tree setup). Never log per recomposition, per Flow emission or per catalog item.

Illustrative format for a product sync (not real output; pick metrics from the actual implementation and never invent values):

```text
SYNC_PRODUCTS | START | trigger=manual
SYNC_PRODUCTS | FETCH | batch=1 | received=500 | elapsedMs=230
SYNC_PRODUCTS | DATABASE | inserted=1020 | updated=164 | skipped=0
SYNC_PRODUCTS | COMPLETE | total=1184 | durationMs=1580
SYNC_PRODUCTS | ERROR | stage=fetch | batch=3 | httpStatus=503 | retryable=true
SYNC_PRODUCTS | RETRY | attempt=2 | delayMs=2000
```
