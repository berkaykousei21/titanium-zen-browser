#!/usr/bin/env python3
"""Local & CI verification suite for Titanium Zen Chromium 159 patches."""

import base64
import fnmatch
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import xml.etree.ElementTree as ET

CHROMIUM_TAG = "159.0.8154.107"
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE_DIR = os.environ.get("ZEN_VERIFY_CACHE", "/tmp/zen_verify_cache")

TARGET_FILES = [
    "chrome/browser/flags/android/chrome_feature_list.cc",
    "chrome/browser/flags/android/java/src/org/chromium/chrome/browser/flags/ChromeFeatureList.java",
    "chrome/browser/preferences/android/java/src/org/chromium/chrome/browser/preferences/ChromePreferenceKeys.java",
    "chrome/browser/ui/vertical_tabs/android/java/src/org/chromium/chrome/browser/ui/vertical_tabs/VerticalTabUtils.java",
    "chrome/browser/ui/side_ui/public/android/java/src/org/chromium/chrome/browser/ui/side_ui/SideUiCoordinator.java",
    "chrome/browser/ui/side_ui/internal/android/java/src/org/chromium/chrome/browser/ui/side_ui/SideUiCoordinatorImpl.java",
    "chrome/android/features/tab_ui/java/src/org/chromium/chrome/browser/tasks/tab_management/vertical_tabs/VerticalTabRailCollapseController.java",
    "chrome/android/features/tab_ui/java/src/org/chromium/chrome/browser/tasks/tab_management/vertical_tabs/VerticalTabsSideUiCoordinator.java",
    "chrome/android/features/tab_ui/java/src/org/chromium/chrome/browser/tasks/tab_management/vertical_tabs/VerticalTabListCoordinator.java",
    "chrome/android/features/tab_ui/java/src/org/chromium/chrome/browser/tasks/tab_management/vertical_tabs/VerticalTabRailHoverController.java",
    "chrome/browser/browser_controls/android/java/src/org/chromium/chrome/browser/browser_controls/BrowserStateBrowserControlsVisibilityDelegate.java",
    "chrome/browser/ui/android/toolbar/java/src/org/chromium/chrome/browser/toolbar/top/ToolbarControlContainer.java",
    "chrome/android/chrome_java_sources.gni",
    "chrome/android/java/src/org/chromium/chrome/browser/tabbed_mode/TabbedRootUiCoordinator.java",
    "chrome/browser/ui/android/strings/android_chrome_strings.grd",
    "chrome/android/java/res/xml/tab_position_preferences.xml",
    "chrome/android/java/src/org/chromium/chrome/browser/appearance/settings/TabPositionSettingsFragment.java",
    "chrome/android/java/res/values/ids.xml",
    "chrome/android/java/src/org/chromium/chrome/browser/tabbed_mode/MoreToolsItemBuilder.java",
    "chrome/android/java/src/org/chromium/chrome/browser/tabbed_mode/TabbedAppMenuPropertiesDelegate.java",
    "chrome/android/java/src/org/chromium/chrome/browser/ChromeTabbedActivity.java",
]

# Same exclusions as common.sh
REMOVED_PATCH_PATTERNS = [
    "*trichrome-apk-build-targets.patch",
    "*trichrome-browser-apk-targets.patch",
    "*detailed*language*.patch",
    "*supported*language*.patch",
    "*javascript-optimizer-site-setting*.patch",
    "*javascript-optimizer-settings-UI*.patch",
    "*component-updates.patch",
    "*pdf*.patch",
    "*PDF*.patch",
    "*for-content-public*.patch",
    "*toolbar-button*.patch",
    "*configs-from-config-app*.patch",
    "*config-app-parsing*.patch",
    "*new-tab-card*.patch",
    "*predictive-back*.patch",
    "0292-Disable-new-tab-appearance-customization-feature-by-.patch",
    "0296-config-Disable-new-tab-appearance-customization-feat.patch",
    "0134-Enable-strict-origin-isolation-by-default.patch",
    "0251-Enable-origin-keyed-process-isolation-by-default.patch",
    "0129-enable-memory-tagging-in-all-processes.patch",
    "0009-enable-stack-clash-protection-for-arm64-targets.patch",
]


def is_removed_patch(name: str) -> bool:
    return any(fnmatch.fnmatch(name, pat) for pat in REMOVED_PATCH_PATTERNS)


def fetch_upstream_file(rel_path: str) -> bytes:
    cache_path = os.path.join(CACHE_DIR, CHROMIUM_TAG, rel_path)
    if os.path.exists(cache_path):
        with open(cache_path, "rb") as f:
            return f.read()

    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    data = None

    # Prefer GitHub raw URL (fast, avoids API rate limits); fallback to gh api.
    raw_url = f"https://raw.githubusercontent.com/chromium/chromium/{CHROMIUM_TAG}/{rel_path}"
    try:
        req = urllib.request.Request(raw_url, headers={"User-Agent": "titanium-zen-verify"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = resp.read()
    except Exception:
        pass

    if data is None:
        out = subprocess.check_output(
            ["gh", "api", f"repos/chromium/chromium/contents/{rel_path}?ref={CHROMIUM_TAG}", "--jq", ".content"],
            text=True,
        )
        data = base64.b64decode(out)

    with open(cache_path, "wb") as f:
        f.write(data)
    return data


def apply_common_replacements(text: str) -> str:
    return (
        text.replace("VANADIUM", "TITANIUM")
        .replace("Vanadium", "Titanium")
        .replace("vanadium", "titanium")
    )


def extract_target_diffs(patch_text: str, allowed_paths: set[str]) -> str:
    """Extract only per-file diff blocks from a git format-patch file matching allowed_paths."""
    lines = patch_text.splitlines(keepends=True)
    kept = []
    in_diff = False
    keep_current = False

    for line in lines:
        if line.startswith("diff --git "):
            in_diff = True
            # Format: diff --git a/<path> b/<path>
            parts = line.strip().split(" ")
            b_path = parts[3][2:] if len(parts) >= 4 and parts[3].startswith("b/") else ""
            a_path = parts[2][2:] if len(parts) >= 3 and parts[2].startswith("a/") else ""
            keep_current = (b_path in allowed_paths) or (a_path in allowed_paths)
        if in_diff and keep_current:
            # Skip binary diff markers if ever encountered
            kept.append(line)
    return "".join(kept)


def verify_java_syntax(java_files: list[str]) -> None:
    """Parse every modified/created Java file using OpenJDK's real javac AST parser."""
    java_checker = r"""
import com.sun.source.tree.CompilationUnitTree;
import com.sun.source.util.JavacTask;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import javax.tools.Diagnostic;
import javax.tools.DiagnosticCollector;
import javax.tools.JavaCompiler;
import javax.tools.JavaFileObject;
import javax.tools.StandardJavaFileManager;
import javax.tools.ToolProvider;

public class JavaSyntaxCheck {
    public static void main(String[] args) throws Exception {
        JavaCompiler compiler = ToolProvider.getSystemJavaCompiler();
        if (compiler == null) {
            throw new IllegalStateException("System JavaCompiler unavailable");
        }
        DiagnosticCollector<JavaFileObject> diagnostics = new DiagnosticCollector<>();
        try (StandardJavaFileManager fm =
                compiler.getStandardFileManager(diagnostics, null, StandardCharsets.UTF_8)) {
            Iterable<? extends JavaFileObject> files =
                    fm.getJavaFileObjectsFromFiles(
                            Arrays.stream(args).map(File::new).toList());
            JavacTask task =
                    (JavacTask)
                            compiler.getTask(
                                    null,
                                    fm,
                                    diagnostics,
                                    List.of("--release", "21", "--enable-preview", "-proc:none"),
                                    null,
                                    files);
            Iterable<? extends CompilationUnitTree> trees = task.parse();
            int count = 0;
            for (CompilationUnitTree t : trees) {
                if (t != null) count++;
            }
            List<String> errors = new ArrayList<>();
            for (Diagnostic<? extends JavaFileObject> d : diagnostics.getDiagnostics()) {
                if (d.getKind() == Diagnostic.Kind.ERROR) {
                    errors.add(d.toString());
                }
            }
            if (!errors.isEmpty()) {
                for (String e : errors) System.err.println(e);
                System.exit(1);
            }
            System.out.println("[verify] Parsed " + count + " Java files with 0 syntax errors.");
        }
    }
}
"""
    with tempfile.TemporaryDirectory() as helper_dir:
        checker_src = os.path.join(helper_dir, "JavaSyntaxCheck.java")
        with open(checker_src, "w", encoding="utf-8") as f:
            f.write(java_checker)
        subprocess.check_call(["javac", "-d", helper_dir, checker_src])
        subprocess.check_call(["java", "-cp", helper_dir, "JavaSyntaxCheck", *java_files])


def verify_xml_and_grd(tree_dir: str) -> None:
    xml_paths = [
        "chrome/android/java/res_titanium_base/values/channel_constants.xml",
        "chrome/android/java/res/xml/tab_position_preferences.xml",
        "chrome/android/java/res/values/ids.xml",
        "chrome/browser/ui/android/strings/android_chrome_strings.grd",
    ]
    for rel in xml_paths:
        ET.parse(os.path.join(tree_dir, rel))

    # Check duplicate IDs in ids.xml
    ids_root = ET.parse(os.path.join(tree_dir, "chrome/android/java/res/values/ids.xml")).getroot()
    id_names = [elem.attrib["name"] for elem in ids_root.findall("item") if "name" in elem.attrib]
    if "toggle_compact_mode_menu_id" not in id_names:
        raise AssertionError("toggle_compact_mode_menu_id missing from ids.xml")
    if len(id_names) != len(set(id_names)):
        raise AssertionError("Duplicate id names detected in ids.xml")

    # Check duplicate message names in android_chrome_strings.grd
    grd_root = ET.parse(
        os.path.join(tree_dir, "chrome/browser/ui/android/strings/android_chrome_strings.grd")
    ).getroot()
    msg_names = [m.attrib["name"] for m in grd_root.iter("message") if "name" in m.attrib]
    expected_msgs = [
        "IDS_VERTICAL_TABS_COMPACT_MODE_TITLE",
        "IDS_VERTICAL_TABS_COMPACT_MODE_SUMMARY",
        "IDS_VERTICAL_TABS_COMPACT_HIDE_MODE_TITLE",
        "IDS_VERTICAL_TABS_COMPACT_HIDE_SIDEBAR",
        "IDS_VERTICAL_TABS_COMPACT_HIDE_TOOLBAR",
        "IDS_VERTICAL_TABS_COMPACT_HIDE_BOTH",
        "IDS_MENU_ENTER_COMPACT_MODE",
        "IDS_MENU_EXIT_COMPACT_MODE",
    ]
    for name in expected_msgs:
        if msg_names.count(name) != 1:
            raise AssertionError(f"Expected exactly 1 {name} in android_chrome_strings.grd")

    # Check channel_constants.xml has Titanium Zen
    cc_text = open(
        os.path.join(tree_dir, "chrome/android/java/res_titanium_base/values/channel_constants.xml"),
        encoding="utf-8",
    ).read()
    assert ">Titanium Zen<" in cc_text, "app_name not updated to Titanium Zen"
    print("[verify] XML & GRD structural + uniqueness checks passed.")


def main() -> int:
    # 1. Shell script syntax checks
    for sh in ["build.sh", "common.sh", "patch.sh", "foss.sh"]:
        sh_path = os.path.join(REPO_ROOT, sh)
        if os.path.exists(sh_path):
            subprocess.check_call(["bash", "-n", sh_path])
    print("[verify] Shell syntax checks passed.")

    # 2. Fetch upstream Chromium 159.0.8154.107 target files into temp git workspace
    with tempfile.TemporaryDirectory(prefix="zen_verify_tree_") as tree_dir:
        subprocess.check_call(["git", "init", "-q"], cwd=tree_dir)
        allowed_paths = set(TARGET_FILES) | {
            "chrome/android/java/res_titanium_base/values/channel_constants.xml",
            "chrome/android/java/res_vanadium_base/values/channel_constants.xml",
        }

        print(f"[verify] Staging {len(TARGET_FILES)} Chromium {CHROMIUM_TAG} files...")
        for rel in TARGET_FILES:
            dest = os.path.join(tree_dir, rel)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as f:
                f.write(fetch_upstream_file(rel))

        subprocess.check_call(["git", "add", "-A"], cwd=tree_dir)
        subprocess.check_call(
            ["git", "-c", "user.name=verify", "-c", "user.email=verify@local", "commit", "-q", "-m", "base"],
            cwd=tree_dir,
        )

        # 3. Apply filtered Vanadium patches (matching common.sh removals + replacements)
        vanadium_patches = sorted(glob.glob(os.path.join(REPO_ROOT, "vanadium/patches/*.patch")))
        applied_vanadium = 0
        for p_path in vanadium_patches:
            p_name = os.path.basename(p_path)
            if is_removed_patch(p_name):
                continue
            raw_text = open(p_path, "r", encoding="utf-8", errors="replace").read()
            replaced_text = apply_common_replacements(raw_text)
            sub_diff = extract_target_diffs(replaced_text, allowed_paths)
            if not sub_diff.strip():
                continue
            proc = subprocess.run(
                ["git", "apply", "--whitespace=nowarn", "-"],
                input=sub_diff,
                text=True,
                cwd=tree_dir,
                capture_output=True,
            )
            if proc.returncode != 0:
                print(f"[verify] Failed applying Vanadium patch slice {p_name}:\n{proc.stderr}", file=sys.stderr)
                return 1
            applied_vanadium += 1
        print(f"[verify] Applied {applied_vanadium} Vanadium patch slices cleanly.")

        # 4. Apply overlapping patch.sh sed edits on staged files
        overlapping_cmds = [
            r"""sed -i 's|if (isTabNtp \&\& !currentTab.isNativePage() \&\& !isTabWebUiNtp) {|if (isTabNtp \&\& !currentTab.isNativePage() \&\& !isTabWebUiNtp \&\& !UrlOverrideUtils.isNtpOverrideEnabled()) {|;s|HomeSurfaceTracker mHomeSurfaceTracker;|HomeSurfaceTracker mHomeSurfaceTracker = new HomeSurfaceTracker();|' chrome/android/java/src/org/chromium/chrome/browser/ChromeTabbedActivity.java""",
            r"""sed -i 's|if (!IncognitoUtils.shouldOpenIncognitoAsWindow() \|\| is|if (!shouldShowNewIncognitoWindow() \|\| is|' chrome/android/java/src/org/chromium/chrome/browser/tabbed_mode/TabbedAppMenuPropertiesDelegate.java""",
            r"""sed -i 's|if (!separateIncognitoWindow \|\| is|if (!shouldShowNewIncognitoWindow() \|\| is|' chrome/android/java/src/org/chromium/chrome/browser/tabbed_mode/TabbedAppMenuPropertiesDelegate.java""",
            r"""sed -i 's|<item type="id" name="manage_all_windows_menu_id" />|&<item type="id" name="incognito_toggle_menu_id" />|' chrome/android/java/res/values/ids.xml""",
            r"""sed -i 's|^\( *\)if (MultiWindowUtils.shouldShowManageWindowsMenu())|\1if (isIncognito \&\& MultiWindowUtils.isMultiInstanceApi31Enabled()) modelList.add(new ListItem(AppMenuHandler.AppMenuItemType.STANDARD, AppMenuItemUtils.buildModelForStandardMenuItem(mContext, getAppMenuItemTheme(), R.id.incognito_toggle_menu_id, R.string.accessibility_tabstrip_btn_incognito_toggle_incognito, R.drawable.ic_open_in_browser, false)));\n&|' chrome/android/java/src/org/chromium/chrome/browser/tabbed_mode/TabbedAppMenuPropertiesDelegate.java""",
            r"""sed -i 's/|| mSupportedProfileType == SupportedProfileType.REGULAR) {/|| mSupportedProfileType == SupportedProfileType.REGULAR || mSupportedProfileType == SupportedProfileType.MIXED) {/' chrome/android/java/src/org/chromium/chrome/browser/ChromeTabbedActivity.java""",
            r"""sed -i 's/|| mSupportedProfileType == SupportedProfileType.OFF_THE_RECORD) {/|| mSupportedProfileType == SupportedProfileType.OFF_THE_RECORD || mSupportedProfileType == SupportedProfileType.MIXED) {/' chrome/android/java/src/org/chromium/chrome/browser/ChromeTabbedActivity.java""",
        ]
        for cmd in overlapping_cmds:
            subprocess.check_call(["bash", "-c", cmd], cwd=tree_dir)

        # 5. Run zen/apply_zen_patches.py
        subprocess.check_call(
            [sys.executable, os.path.join(REPO_ROOT, "zen/apply_zen_patches.py")],
            cwd=tree_dir,
        )

        # 6. Verify XML/GRD & Registrations
        verify_xml_and_grd(tree_dir)

        pref_text = open(
            os.path.join(
                tree_dir,
                "chrome/browser/preferences/android/java/src/org/chromium/chrome/browser/preferences/ChromePreferenceKeys.java",
            ),
            encoding="utf-8",
        ).read()
        keys_block = pref_text.split("static List<String> getKeysInUse()")[1]
        assert "VERTICAL_TABS_COMPACT_MODE," in keys_block
        assert "VERTICAL_TABS_COMPACT_HIDE_MODE," in keys_block

        gni_text = open(os.path.join(tree_dir, "chrome/android/chrome_java_sources.gni"), encoding="utf-8").read()
        assert "ZenCompactModeController.java" in gni_text

        # 7. Real OpenJDK 21 parser verification on all Java files
        java_files = [
            os.path.join(tree_dir, rel) for rel in TARGET_FILES if rel.endswith(".java")
        ] + [
            os.path.join(
                tree_dir,
                "chrome/android/java/src/org/chromium/chrome/browser/tabbed_mode/ZenCompactModeController.java",
            )
        ]
        verify_java_syntax(java_files)

        # 8. Verify args.gn has expected settings and no conflicting LTO/CFI flags
        args_text = open(os.path.join(REPO_ROOT, "args.gn"), encoding="utf-8").read()
        for required in [
            'chrome_public_manifest_package = "io.github.berkaykousei21.titaniumzen"',
            'target_cpu = "arm64"',
            "chrome_pgo_phase = 0",
            "use_thin_lto = false",
            "is_cfi = false",
            "use_clang_modules = false",
            "use_siso = false",
            "v8_enable_drumbrake = false",
        ]:
            assert required in args_text, f"Missing {required} in args.gn"

    print("[verify] ALL CHECKS PASSED SUCCESSFULLY!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
