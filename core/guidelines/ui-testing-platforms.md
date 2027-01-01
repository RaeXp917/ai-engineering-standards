# UI Testing by Platform

Read when you need to open an app, look at its UI, and drive a flow on web, Electron, Tauri, Android, or Compose Desktop. The look-compare-iterate loop and the screenshot cap are in [ux-ui-seo](ux-ui-seo.md#design-direction); this file covers **how** to launch, screenshot, and drive each platform. Screenshots go to `.output/screenshots/`, traces and reports to `.output/<tool>/`.

Before launching anything: if the app needs a dev server, emulator, or running backend, **ask the user** whether you start it or they do. Never start a second instance of something they already run, and stop everything you started.

## Pick the cheapest level that proves it

1. **Component/UI tests** (fast, headless): logic, states, rendering.
2. **The frontend alone with the backend mocked** (browser + Playwright): most flows and visual checks.
3. **The real app end to end**: only the critical journeys, and the checks that need the real shell (native menus, file dialogs, IPC, permissions).

## Web

- Playwright (`@playwright/test`) for flows; `npx playwright screenshot --viewport-size=390,844 <url> .output/screenshots/x-390.png` for quick looks. The `webapp-testing` skill wraps this for local apps.
- Prefer the CLI and test files over a browser MCP server: an MCP server's tool definitions cost tokens every session.

## Electron

- Playwright drives Electron directly: `const app = await _electron.launch({ args: ['.'] })` (from `playwright`), then `const win = await app.firstWindow()`. Same locators, `toHaveScreenshot`, and traces as web.
- `app.evaluate(({ app }) => ...)` runs code in the main process (e.g. read app paths, trigger menu actions). Close with `app.close()` in teardown.
- Point the app at a **throwaway user-data dir** for tests (`args: ['.', '--user-data-dir=<tmp>']` or an env override): never the real profile.

## Tauri

Playwright can't launch a Tauri webview directly. In order of preference:

1. **Frontend + mocked backend (default):** run the frontend dev server in a normal browser, mock the Rust commands with `mockIPC` from `@tauri-apps/api/mocks` (clear with `clearMocks()` after each test), and use Playwright as on the web. Covers most UI and flows.
2. **Real app on Windows via WebView2 debugging (verify on first use):** launch the built app with `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--remote-debugging-port=9222` (a free port per instance), wait until the window is up, then `chromium.connectOverCDP('http://127.0.0.1:9222')` and take `browser.contexts()[0].pages()[0]`. Documented by Playwright for WebView2; Tauri uses WebView2 on Windows, but confirm it works for the project before relying on it.
3. **Official WebDriver route:** `tauri-driver` + WebdriverIO. Windows and Linux only (no macOS driver), and on Windows `msedgedriver` must match the installed WebView2 version.

## Android (Kotlin, Compose or XML)

- **Component level:** use the project's Compose UI tests or Espresso for XML
  views, with JVM-only Robolectric tests where the project already uses them.
  Builds, JVM tests and lint are the normal agent validation level.
- **Runtime authorization:** device/emulator acceptance, APK installation, app
  interaction and live backend operations need authorization for the task.
  Follow the [Android preflight](languages/kotlin-android.md#runtime-test-preflight).
  Verify the selected project, built artifact, variant, application ID, runner,
  serial, permission states, dialogs, backend/test data and success criteria.
- **Bounded execution:** give every ADB command and test an operation-specific
  deadline. Use `adb -s <serial>` for each device command. Read `devices -l`,
  `get-state` and `getprop sys.boot_completed` within finite budgets. Report
  missing/offline/unauthorized devices and boot or permission blockers immediately.
  The shared preflight records waiting state and requests local notification.
- **Observe and act:** after authorization, inspect a fresh semantic UI tree or
  screenshot before interacting. Read text, resource IDs, enabled state and bounds
  to locate controls. Verify the resulting state after every action. Use unique
  task-owned diagnostic filenames under `.output/android/`, filter sensitive
  content and inspect captures before sharing them.
- **Flows:** reuse Maestro when installed and relevant to the project. Its YAML
  assertions and hierarchy inspection provide observable results. Use an isolated
  test app/profile with seeded data. App-data clearing and fresh installation
  require authorization for the exact target and owned throwaway state.
- **Restrictions and costs:** check the installed SDK, Java/Gradle compatibility,
  emulator acceleration and available memory/storage before an authorized run.
  Follow supply-chain policy before acquiring a missing tool or system image.

## Compose Desktop / Multiplatform

- **UI tests** run headless: `runComposeUiTest { setContent { App() }; onNodeWithText("Save").performClick() }`. Dependencies: `compose.uiTest` in the common test source set, `compose.desktop.currentOs` in the desktop one. The API is still marked experimental, so check the project's Compose version.
- **Screenshots without a window:** render offscreen with `ImageComposeScene(width, height) { App() }.render()` and save the image to `.output/screenshots/`. Use fixed sizes, fonts, and data so images are stable.
- **The real window:** `./gradlew run`, then screenshot only through computer use or the user, which is slower and costs more. Use it only for checks the offscreen render can't show (native menus, tray, window chrome).

## Every platform

- Fix the inputs that make screenshots unstable: time, random seeds, animations (disable them or emulate reduced motion), network data (mock it), fonts.
- One re-run to tell a flake from a real failure; report flakes.
- Never use real accounts or real user data; use seeded test data and throwaway profiles.
