# Titanium Zen Browser — Agent Handoff Guide

## 1. Project Identity & Target Device
- **Repository:** `berkaykousei21/titanium-zen-browser` (fork of `jqssun/android-titanium-browser`).
- **Base Version:** Chromium `159.0.8154.107` / GrapheneOS Vanadium submodule pinned at `63a42229a4a73fd4098816acb28167abd607d299`.
- **App Branding:** **Titanium Zen**, package ID `io.github.berkaykousei21.titaniumzen` (installable side-by-side with official Titanium Browser), icon tint `#1f4e5f`.
- **Target Device:** **Samsung Galaxy Tab S9 FE+** (Exynos 1380, Mali-G68 MP5, `arm64-v8a`, 90 Hz display).
- **Latest Release:** `v159.0.8154.107-zen-8` (`TitaniumZen-159.0.8154.107-1797661624-arm64-v8a.apk`, ~350.4 MiB, verified working on device).
- **User Constraints:**
  - Runs in **normal Android tablet mode** (do NOT rely on Samsung DeX; DeX lags on Tab S9 FE+).
  - **No PC** — all builds run on free GitHub Actions (`ubuntu-latest`) and publish signed APKs directly to GitHub Releases & Artifacts.
  - Communicate with the user in **Turkish**.

## 2. Implemented Customizations & File Map
- **`zen/ZenCompactModeController.java`**
  - Attaches transparent `10dp` left/top edge-hover trigger views to `R.id.constrained_views_container` (`ConstraintLayout`) for mouse, trackpad, and S Pen.
  - Auto-hides the vertical tab sidebar (`0dp` reserved width, zero layout reflow) and/or top toolbar.
  - Keeps the top toolbar visible on NTP, `chrome://`, and error pages via `ActivityTabTabObserver`.
  - Observes `ToolbarControlContainer` generic motion events, `SideUiObserver`, `BrowserControlsStateProvider.Observer`, and `SharedPreferences`.
- **`zen/apply_zen_patches.py`** (invoked from `patch.sh` before `export PATCHED=1`)
  - Strict assertion-checked patcher updating 22+ Chromium/Vanadium files:
    - User-visible `"Titanium Zen"` strings in `channel_constants.xml`.
    - Enables `AndroidVerticalTabs` (`enable_by_default`) and unlocks `isExpandOnHoverFeatureEnabled()` for normal tablet mode.
    - Registers `VERTICAL_TABS_COMPACT_MODE` and `VERTICAL_TABS_COMPACT_HIDE_MODE` in `ChromePreferenceKeys.getKeysInUse()`.
    - Allows zero-reserved-width overlay containers in `SideUiCoordinator` / `SideUiCoordinatorImpl` (using `mRenderedWidth`) and tunes `TRANSITION_DURATION_MS` to `160L` for 90 Hz smoothness.
    - Adds Zen settings in *Settings → Appearance → Tab position* (`Compact mode (auto-hide)`, `Auto-hide elements`: sidebar / toolbar / both) and a 1-tap toggle in *⋮ → More tools*.
    - **Post-`git am` overrides** (`patch_ntp_wallpaper_and_perf()`): re-enables native local-only NTP wallpaper & custom solid colors (`NewTabPageCustomizationV2`, while remote Google theme collections stay blocked by `0307`–`0310`), disables `kStrictOriginIsolation` & `kOriginKeyedProcessesByDefault` (keeping core `kSitePerProcess` `0133`), and removes `-fstack-clash-protection` from `titanium/chromium_src/build/config/BUILD.gn`.
- **`zen/verify_patches.py` & `.github/workflows/verify-patches.yml`**
  - Fast (~20–30s) verification suite that stages 23 Chromium `159.0.8154.107` files, applies Vanadium patch slices + overlapping `patch.sh` edits + `apply_zen_patches.py`, validates XML/GRD uniqueness, `ChromePreferenceKeys.getKeysInUse()`, `chrome_java_sources.gni`, `args.gn`, shell syntax (`bash -n`), and parses all 17 modified/added Java files with OpenJDK 21 `JavacTask.parse()`.
  - **Always run `python3 zen/verify_patches.py` before pushing.**
- **`args.gn`, `.gclient`, `common.sh`, `patch.sh`, `build.sh`, `.github/workflows/build.yml`**
  - `arm64-v8a` only, `chrome_pgo_phase = 0`, `clang_use_default_sample_profile = false`, `use_thin_lto = false`, `is_cfi = false`, `use_ml_inliner = false`, `symbol_level = 0`, `use_siso = false`, `use_clang_modules = false`, `v8_enable_drumbrake = false`.
  - `.gclient` disables `checkout_pgo_profiles`.
  - `build.sh` configures deterministic `ccache` (`max_size = 6.0G`, `compiler_check = string:chromium-$VERSION`, zstd compression, `hash_dir = false`, `base_dir = $PWD`), runs `install-build-deps.sh` with `--no-chromeos-fonts --no-arm --no-nacl --no-syms --no-backwards-compatible`, uses elapsed-time stage timeout detection (`290m`, treating `124` or deadline `137`/`SIGKILL` as clean stage exit `124`).
  - `.github/workflows/build.yml` runs on `ubuntu-latest`, frees unused SDKs/images (~122 GB free + 4 GB swap), places `ccache` on `/mnt/ccache` when space allows, guards `Save ccache` with a >=20 MB size check, auto-dispatches the next stage on exit `124`, and publishes signed APKs to GitHub Releases (`softprops/action-gh-release@v2`).
  - `common.sh` falls back to generating an ephemeral 4096-bit RSA keystore when `LOCAL_TEST_JKS`/`STORE_TEST_JKS` secrets are unset (note: for in-place updates preserving user data across builds, the user can optionally add those two secrets later).

## 3. Critical Invariants & Pitfalls Learned (Do NOT Regress)
1. **Do NOT remove extra Vanadium patches in `common.sh`:** Deleting patches like `0009` breaks `git am` context for subsequent patches (`0011` in `titanium/chromium_src/build/config/BUILD.gn`). Keep the upstream exclusion list in `common.sh` and apply Titanium Zen overrides post-`git am` in `zen/apply_zen_patches.py`.
2. **Keep `Vanadium -> Titanium` (no space) in `common.sh`:** Adding a space breaks Java identifiers like `TitaniumConfParser`. User-visible `"Titanium Zen"` belongs only in `channel_constants.xml`.
3. **Keep `kLoadAllTabsAtStartup` enabled in `patch.sh`:** Upstream issue #403 causes extension crashes if disabled.
4. **Java blank `final` definite-assignment rule:** Never reference constructor-assigned `final` fields inside field-initializer lambdas (`ZenCompactModeController.java`). Declare callback fields as blank `final` and assign lambdas inside the constructor after all referenced `final` fields are initialized. (Note: `verify_patches.py` uses syntax parsing only, so full javac catches definite-assignment errors during CI.)
5. **Shallow submodule `VERSION` resolution:** Upstream Vanadium moves tags frequently. Keep `common.sh`'s `describe` → `ls-remote --tags origin` → `fetch --tags` fallback and `fetch-tags: true` in `build.yml`, plus deterministic `GIT_COMMITTER_*` exports for `git am` on ephemeral CI runners.
6. **WebAssembly & Kick.com (`v8_enable_drumbrake = false`):** Vanadium disables JavaScript JIT by default. With DrumBrake compiled out for RAM/perf, Wasm-based players (e.g., Kick.com / Amazon IVS) fail unless the user enables **JavaScript JIT** (per-site lock icon or globally in *Settings → Site settings → JavaScript JIT*). Confirmed fixed on the user's tablet.
7. **Settings UI contrast ("gray text"):** Caused by Chromium 159 Material 3 `onSurfaceVariant` + Android Material You color palette + Vanadium disabling Google Play Services fonts (not a Zen patch). User can adjust One UI color palette, theme mode, or `chrome://flags` → *Android Settings Containment*.

## 4. Quota & Build Workflow Rules (IMPORTANT)
- **Never** launch `/goal`, long polling loops, or background watchdog subagents to wait for GitHub Actions builds — that wastes the user's weekly quota.
- **Never** attempt full Chromium compilation inside the local VM.
- **Recommended workflow for future changes:**
  1. Batch requested edits together, apply them in one pass, and run `python3 zen/verify_patches.py` locally.
  2. Commit and push to `main` (skip triggering `build.yml` for docs-only commits).
  3. Trigger `build.yml` (`gh workflow run build.yml --ref main`), confirm it queued/started cleanly once, and **stop immediately**. Warm `ccache` (~2 GB) makes incremental rebuilds finish in ~1–1.5 hours and publish directly to **Releases**.
  4. Only inspect CI logs if the user shares a failed run link.
- If the user just wants a fresh APK without code changes, they can trigger **Actions → build → Run workflow** directly from their tablet (0 assistant quota).
