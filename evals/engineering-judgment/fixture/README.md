# WMS app (evaluation fixture)

Warehouse management app for handheld scanners. Kotlin, MVVM + Clean Architecture.

This copy is a JVM-only build of the app so it compiles and tests without the Android SDK.
`src/main/kotlin/androidx/**`, `android/**` and `retrofit2/**` are small stand-ins for the
real libraries (Compose, ViewModel, Room, WorkManager, Retrofit). Do not edit them.

## Build and test

```bash
gradle --offline test
```

`R.string` is generated from `src/main/res/values/strings.xml` at build time (stand-in for AAPT).

## Architecture

```
ui/            Composables and ViewModels (presentation)
domain/        Models, repository interfaces, use cases (no Android or data imports)
data/remote    Retrofit APIs and DTOs
data/local     Room database and DAOs
data/repository Repository implementations and mappers
sync/          Background sync jobs (WorkManager)
core/          AppResult/AppError, AppLogger, safeApiCall, UiText
```

- Dependency direction: `ui -> domain <- data`. Domain never imports `data` or Android.
- ViewModels call use cases where one exists; simple screens may call a repository interface directly.
- Remote calls go through `safeApiCall`, which maps network/HTTP/contract failures to
  `AppResult.Failure(AppError)` and logs the failure once (`API_CHECK`). Do not log those failures again.
- UI state is a sealed interface per screen (see `OrdersState`). User-facing text comes from
  `strings.xml` via `UiText` / `stringResource`; colors come from `MaterialTheme.colorScheme`
  (defined in `ui/theme/Theme.kt`).
- Logging: `AppLogger` with tags from `LogTags`, format `TAG | PHASE | key=value`.
- Tests: JUnit 4 + kotlinx-coroutines-test. Use `ViewModelDispatcherRule` for ViewModels and
  fakes for APIs; `WmsDatabase` is in-memory and supports `withTransaction`.

## Product catalog sync

- The catalog has about 20,000 products, served in pages (`ProductApi.getProducts`, page size up to 500).
- Pickers rely on the local catalog being complete: the app must never be left with a partially
  updated catalog. If a sync fails, the previous catalog stays in use.
- Products missing from a completed sync are discontinued and are removed locally.
- Sync runs from `ProductSyncWorker` (periodic) and from a "Sync now" button. The two can overlap.
