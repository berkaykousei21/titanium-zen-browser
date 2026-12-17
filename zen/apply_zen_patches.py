#!/usr/bin/env python3
"""Applies Titanium Zen Browser patches onto the Chromium + Vanadium source tree."""

import os
import shutil
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


def read_text(rel_path: str) -> str:
    with open(rel_path, "r", encoding="utf-8") as f:
        return f.read()


def write_text(rel_path: str, content: str) -> None:
    with open(rel_path, "w", encoding="utf-8") as f:
        f.write(content)


def replace_exact(rel_path: str, old: str, new: str, label: str, count: int = 1) -> None:
    content = read_text(rel_path)
    actual = content.count(old)
    if actual != count:
        raise RuntimeError(
            f"[zen patch error] {label} in {rel_path}: expected {count} occurrence(s), found {actual}"
        )
    updated = content.replace(old, new, count)
    write_text(rel_path, updated)


def insert_after(rel_path: str, anchor: str, addition: str, label: str) -> None:
    replace_exact(rel_path, anchor, anchor + addition, label)


def insert_before(rel_path: str, anchor: str, addition: str, label: str) -> None:
    replace_exact(rel_path, anchor, addition + anchor, label)


def patch_branding() -> None:
    path = "chrome/android/java/res_titanium_base/values/channel_constants.xml"
    replace_exact(
        path,
        '<string name="app_name" translatable="false">Titanium</string>',
        '<string name="app_name" translatable="false">Titanium Zen</string>',
        "channel_constants app_name",
    )
    replace_exact(
        path,
        '<string name="bookmark_widget_title" translatable="false">Titanium bookmarks</string>',
        '<string name="bookmark_widget_title" translatable="false">Titanium Zen bookmarks</string>',
        "channel_constants bookmark_widget_title",
    )
    replace_exact(
        path,
        '<string name="search_widget_title" translatable="false">Titanium search</string>',
        '<string name="search_widget_title" translatable="false">Titanium Zen search</string>',
        "channel_constants search_widget_title",
    )
    replace_exact(
        path,
        '<string name="quick_action_search_widget_title" translatable="false">Titanium quick action search</string>',
        '<string name="quick_action_search_widget_title" translatable="false">Titanium Zen quick action search</string>',
        "channel_constants quick_action_search_widget_title",
    )


def patch_feature_flags() -> None:
    cc_path = "chrome/browser/flags/android/chrome_feature_list.cc"
    replace_exact(
        cc_path,
        "BASE_FEATURE(kAndroidVerticalTabs, base::FEATURE_DISABLED_BY_DEFAULT);",
        "BASE_FEATURE(kAndroidVerticalTabs, base::FEATURE_ENABLED_BY_DEFAULT);",
        "enable kAndroidVerticalTabs C++ default",
    )

    java_path = (
        "chrome/browser/flags/android/java/src/org/chromium/chrome/browser/flags/"
        "ChromeFeatureList.java"
    )
    replace_exact(
        java_path,
        """    public static final CachedFlag sAndroidVerticalTabs =
            newCachedFlag(
                    ANDROID_VERTICAL_TABS,
                    /* defaultValue= */ false,
                    /* defaultValueInTests= */ true);""",
        """    public static final CachedFlag sAndroidVerticalTabs =
            newCachedFlag(
                    ANDROID_VERTICAL_TABS,
                    /* defaultValue= */ true,
                    /* defaultValueInTests= */ true);""",
        "enable sAndroidVerticalTabs Java default",
    )
    replace_exact(
        java_path,
        """    public static final BooleanCachedFeatureParam sAndroidVerticalTabsEnableByDefault =
            newBooleanCachedFeatureParam(
                    ANDROID_VERTICAL_TABS, "enable_by_default", /* defaultValue= */ false);""",
        """    public static final BooleanCachedFeatureParam sAndroidVerticalTabsEnableByDefault =
            newBooleanCachedFeatureParam(
                    ANDROID_VERTICAL_TABS, "enable_by_default", /* defaultValue= */ true);""",
        "enable sAndroidVerticalTabsEnableByDefault param",
    )


def patch_ntp_wallpaper_and_perf() -> None:
    # Re-enable native local-only NTP wallpaper & custom solid colors (remote collections stay blocked by 0307-0310)
    replace_exact(
        "chrome/browser/flags/android/java/src/org/chromium/chrome/browser/flags/ChromeFeatureList.java",
        """    public static final CachedFlag sNewTabPageCustomizationV2 =
            newCachedFlag(NEW_TAB_PAGE_CUSTOMIZATION_V2, false);""",
        """    public static final CachedFlag sNewTabPageCustomizationV2 =
            newCachedFlag(NEW_TAB_PAGE_CUSTOMIZATION_V2, true);""",
        "re-enable sNewTabPageCustomizationV2 Java default for local NTP wallpaper",
    )
    replace_exact(
        "components/segmentation_platform/public/features.cc",
        "BASE_FEATURE(kNewTabPageCustomizationV2, base::FEATURE_DISABLED_BY_DEFAULT);",
        "BASE_FEATURE(kNewTabPageCustomizationV2, base::FEATURE_ENABLED_BY_DEFAULT);",
        "re-enable kNewTabPageCustomizationV2 C++ default for local NTP wallpaper",
    )

    # Tab S9 FE+ (Exynos 1380) RAM & CPU optimizations while keeping full cross-site Site Isolation (0133)
    replace_exact(
        "content/public/common/content_features.cc",
        "BASE_FEATURE(kStrictOriginIsolation, base::FEATURE_ENABLED_BY_DEFAULT);",
        "BASE_FEATURE(kStrictOriginIsolation, base::FEATURE_DISABLED_BY_DEFAULT);",
        "disable kStrictOriginIsolation default for Tab S9 FE+ RAM",
    )
    replace_exact(
        "content/public/common/content_features.cc",
        "BASE_FEATURE(kOriginKeyedProcessesByDefault, base::FEATURE_ENABLED_BY_DEFAULT);",
        "BASE_FEATURE(kOriginKeyedProcessesByDefault, base::FEATURE_DISABLED_BY_DEFAULT);",
        "disable kOriginKeyedProcessesByDefault for Tab S9 FE+ RAM",
    )
    replace_exact(
        "titanium/chromium_src/build/config/BUILD.gn",
        """  if (target_cpu == "arm64") {
    cflags += [ "-fstack-clash-protection" ]
  }

""",
        "",
        "remove arm64 stack-clash-protection flag for Exynos 1380 perf",
    )


def patch_preference_keys() -> None:
    path = (
        "chrome/browser/preferences/android/java/src/org/chromium/chrome/browser/preferences/"
        "ChromePreferenceKeys.java"
    )
    insert_after(
        path,
        '    /** Stores whether the vertical tabs rail is collapsed. */\n'
        '    public static final String VERTICAL_TABS_COLLAPSED = "Chrome.VerticalTabs.Collapsed";\n',
        '\n    /** Stores whether Zen Compact Mode is enabled for vertical tabs. */\n'
        '    public static final String VERTICAL_TABS_COMPACT_MODE = "Chrome.VerticalTabs.CompactMode";\n'
        '\n    /** Stores which elements Compact Mode auto-hides (0=sidebar, 1=toolbar, 2=both). */\n'
        '    public static final String VERTICAL_TABS_COMPACT_HIDE_MODE =\n'
        '            "Chrome.VerticalTabs.CompactHideMode";\n',
        "add ChromePreferenceKeys compact mode constants",
    )
    insert_after(
        path,
        "                VERTICAL_TABS_COLLAPSED,\n",
        "                VERTICAL_TABS_COMPACT_HIDE_MODE,\n"
        "                VERTICAL_TABS_COMPACT_MODE,\n",
        "register compact mode keys in getKeysInUse",
    )


def patch_vertical_tab_utils() -> None:
    path = (
        "chrome/browser/ui/vertical_tabs/android/java/src/org/chromium/chrome/browser/ui/"
        "vertical_tabs/VerticalTabUtils.java"
    )
    insert_after(
        path,
        """        /** Total number of window width boundary categories for histograms. */
        int COUNT = 4;
    }

    // LINT.ThenChange(//tools/metrics/histograms/metadata/android/enums.xml:AndroidVerticalTabsWindowWidthBoundary)""",
        """

    @IntDef({
        CompactHideMode.HIDE_SIDEBAR,
        CompactHideMode.HIDE_TOOLBAR,
        CompactHideMode.HIDE_BOTH
    })
    @Retention(RetentionPolicy.SOURCE)
    public @interface CompactHideMode {
        int HIDE_SIDEBAR = 0;
        int HIDE_TOOLBAR = 1;
        int HIDE_BOTH = 2;
    }""",
        "add CompactHideMode IntDef",
    )

    replace_exact(
        path,
        """    public static boolean isExpandOnHoverFeatureEnabled() {
        return DeviceInfo.isDesktop()
                && DeviceInput.supportsPrecisionPointer()
                && ChromeFeatureList.getFieldTrialParamByFeatureAsBoolean(
                        ChromeFeatureList.ANDROID_VERTICAL_TABS,
                        "expand_on_hover",
                        /* defaultValue= */ true);
    }""",
        """    public static boolean isExpandOnHoverFeatureEnabled() {
        return ChromeFeatureList.sAndroidVerticalTabs.isEnabled()
                && ChromeFeatureList.getFieldTrialParamByFeatureAsBoolean(
                        ChromeFeatureList.ANDROID_VERTICAL_TABS,
                        "expand_on_hover",
                        /* defaultValue= */ true);
    }

    /** Returns whether Zen Compact Mode is enabled (on by default). */
    public static boolean isCompactModeEnabled() {
        return ChromeSharedPreferences.getInstance()
                .readBoolean(ChromePreferenceKeys.VERTICAL_TABS_COMPACT_MODE, true);
    }

    /** Sets whether Zen Compact Mode is enabled. */
    public static void setCompactModeEnabled(boolean enabled) {
        ChromeSharedPreferences.getInstance()
                .writeBoolean(ChromePreferenceKeys.VERTICAL_TABS_COMPACT_MODE, enabled);
    }

    /** Returns which UI parts Compact Mode hides (default: sidebar and top toolbar). */
    public static @CompactHideMode int getCompactHideMode() {
        int value =
                ChromeSharedPreferences.getInstance()
                        .readInt(
                                ChromePreferenceKeys.VERTICAL_TABS_COMPACT_HIDE_MODE,
                                CompactHideMode.HIDE_BOTH);
        if (value < CompactHideMode.HIDE_SIDEBAR || value > CompactHideMode.HIDE_BOTH) {
            return CompactHideMode.HIDE_BOTH;
        }
        return value;
    }

    /** Sets which UI parts Compact Mode hides. */
    public static void setCompactHideMode(@CompactHideMode int mode) {
        ChromeSharedPreferences.getInstance()
                .writeInt(ChromePreferenceKeys.VERTICAL_TABS_COMPACT_HIDE_MODE, mode);
    }

    /** Returns whether the vertical tab rail should auto-hide into an edge-hover overlay. */
    public static boolean shouldAutoHideSidebar(@Nullable Context context) {
        return isVerticalTabsEnabled(context)
                && isCompactModeEnabled()
                && getCompactHideMode() != CompactHideMode.HIDE_TOOLBAR;
    }

    /** Returns whether the top toolbar should auto-hide and reveal on top-edge hover. */
    public static boolean shouldAutoHideToolbar(@Nullable Context context) {
        return isVerticalTabsEnabled(context)
                && isCompactModeEnabled()
                && getCompactHideMode() != CompactHideMode.HIDE_SIDEBAR;
    }""",
        "unlock expand-on-hover and add compact mode helpers in VerticalTabUtils",
    )


def patch_side_ui() -> None:
    pub_path = (
        "chrome/browser/ui/side_ui/public/android/java/src/org/chromium/chrome/browser/ui/"
        "side_ui/SideUiCoordinator.java"
    )
    replace_exact(
        pub_path,
        """            public SideUiSize(
                    @Px int reservedWidth, @Px int renderedWidth, @HeightType int heightType) {
                assert reservedWidth > 0
                                || (reservedWidth == 0 && heightType == HeightType.NOT_APPLICABLE)
                        : "inconsistent width and heightType";
                assert renderedWidth >= reservedWidth
                        : "a container cannot render narrower than the width it reserves";
                assert reservedWidth > 0 || renderedWidth == 0
                        : "a container that reserves no width cannot render an overlay";""",
        """            public SideUiSize(
                    @Px int reservedWidth, @Px int renderedWidth, @HeightType int heightType) {
                assert reservedWidth >= 0 && renderedWidth >= 0
                        : "widths must be non-negative";
                assert renderedWidth > 0
                                || (renderedWidth == 0 && heightType == HeightType.NOT_APPLICABLE)
                        : "inconsistent renderedWidth and heightType";
                assert renderedWidth >= reservedWidth
                        : "a container cannot render narrower than the width it reserves";""",
        "allow zero-reserved-width overlay SideUiSize",
    )

    impl_path = (
        "chrome/browser/ui/side_ui/internal/android/java/src/org/chromium/chrome/browser/ui/"
        "side_ui/SideUiCoordinatorImpl.java"
    )
    insert_after(
        impl_path,
        "import org.chromium.chrome.browser.ui.side_ui.SideUiCoordinator.UiUpdateRequest.UpdateReason;\n",
        "import org.chromium.chrome.browser.ui.vertical_tabs.VerticalTabUtils;\n"
        "import org.chromium.chrome.browser.ui.vertical_tabs.VerticalTabUtils.WindowWidthBoundary;\n",
        "add VerticalTabUtils import in SideUiCoordinatorImpl",
    )
    replace_exact(
        impl_path,
        "    private static final long TRANSITION_DURATION_MS = 350L;",
        "    private static final long TRANSITION_DURATION_MS = 160L;",
        "optimize SideUi transition duration for 90Hz",
    )
    replace_exact(
        impl_path,
        """        var currentSideUiSpecs = getCurrentSideUiSpecsInternal();
        return currentSideUiSpecs.getReservedWidth(sideUiContainer.getAnchorSide()) > 0;""",
        """        var currentSideUiSpecs = getCurrentSideUiSpecsInternal();
        @AnchorSide int anchorSide = sideUiContainer.getAnchorSide();
        return currentSideUiSpecs.getRenderedWidth(anchorSide) > 0
                || currentSideUiSpecs.getReservedWidth(anchorSide) > 0;""",
        "check renderedWidth in SideUiCoordinatorImpl.isSideUiShowing",
    )
    replace_exact(
        impl_path,
        """        return switch (heightType) {
            case HeightType.TOOLBAR ->
                    mTopControlsStacker.getHeightFromLayerBottomToTop(TopControlType.TABSTRIP);""",
        """        return switch (heightType) {
            case HeightType.TOOLBAR ->
                    VerticalTabUtils.shouldAutoHideToolbar(mParentActivity)
                            ? Math.max(0, mBrowserControlsVisibilityManager.getContentOffset())
                            : mTopControlsStacker.getHeightFromLayerBottomToTop(
                                    TopControlType.TABSTRIP);""",
        "align side UI top margin with hidden/shown top toolbar",
    )
    replace_exact(
        impl_path,
        """            @Nullable SideUiSize pausedSize = mPausedSideUiSizes.get(container.getSideUiId());
            int showableReservedWidth;
            if (pausedSize != null) {
                showableReservedWidth = pausedSize.mReservedWidth;
            } else {
                showableReservedWidth =
                        currentTab != null
                                ? container.determineShowableSize(
                                                availableWidth, windowWidth, isFullscreen)
                                        .mReservedWidth
                                : 0;
            }
            if (showableReservedWidth > 0) {
                showableSideUiIds.add(container.getSideUiId());
            } else {
                unShowableSideUiIds.add(container.getSideUiId());
            }""",
        """            @Nullable SideUiSize pausedSize = mPausedSideUiSizes.get(container.getSideUiId());
            int showableReservedWidth;
            boolean isShowable;
            if (pausedSize != null) {
                showableReservedWidth = pausedSize.mReservedWidth;
                isShowable = showableReservedWidth > 0 || pausedSize.mRenderedWidth > 0;
            } else if (container.getSideUiId() == SideUiId.VERTICAL_TABS
                    && VerticalTabUtils.shouldAutoHideSidebar(mParentActivity)) {
                int availableWidthDp = ViewUtils.pxToDp(mParentActivity, availableWidth);
                int windowWidthDp = ViewUtils.pxToDp(mParentActivity, windowWidth);
                showableReservedWidth = 0;
                isShowable =
                        currentTab != null
                                && !isFullscreen
                                && VerticalTabUtils.getWindowWidthBoundary(
                                                windowWidthDp, availableWidthDp)
                                        != WindowWidthBoundary.NOT_SHOWABLE;
            } else {
                SideUiSize determinedSize =
                        currentTab != null
                                ? container.determineShowableSize(
                                        availableWidth, windowWidth, isFullscreen)
                                : new SideUiSize(0, HeightType.NOT_APPLICABLE);
                showableReservedWidth = determinedSize.mReservedWidth;
                isShowable = showableReservedWidth > 0;
            }
            if (isShowable) {
                showableSideUiIds.add(container.getSideUiId());
            } else {
                unShowableSideUiIds.add(container.getSideUiId());
            }""",
        "handle zero-reserved compact vertical tabs in determineSideUiShowability",
    )
    replace_exact(
        impl_path,
        """                        for (Map.Entry<@AnchorSide Integer, SideUiSize> entry :
                                uiUpdateSpecs.mSpecsDiff.entrySet()) {
                            @AnchorSide int anchorSide = entry.getKey();
                            @Px int newReservedWidth = entry.getValue().mReservedWidth;
                            SideUiContainer sideUiContainer =
                                    assumeNonNull(getSideUiContainerBySide(anchorSide));
                            if (newReservedWidth == 0) {
                                detachSideUiContainerView(sideUiContainer);
                                sideUiContainer.setRenderedWidth(0);
                            }
                        }""",
        """                        for (Map.Entry<@AnchorSide Integer, SideUiSize> entry :
                                uiUpdateSpecs.mSpecsDiff.entrySet()) {
                            @AnchorSide int anchorSide = entry.getKey();
                            @Px int newRenderedWidth = entry.getValue().mRenderedWidth;
                            SideUiContainer sideUiContainer =
                                    assumeNonNull(getSideUiContainerBySide(anchorSide));
                            if (newRenderedWidth == 0) {
                                detachSideUiContainerView(sideUiContainer);
                                sideUiContainer.setRenderedWidth(0);
                            }
                        }""",
        "detach based on renderedWidth in commitNewSpecsForAnimatedResize",
    )
    replace_exact(
        impl_path,
        """        for (Map.Entry<@AnchorSide Integer, SideUiSize> entry : sideUiSpecsDiff.entrySet()) {
            @AnchorSide int anchorSide = entry.getKey();
            int newReservedWidth = entry.getValue().mReservedWidth;
            SideUiContainer sideUiContainer = getSideUiContainerBySide(anchorSide);
            if (sideUiContainer == null) continue;

            if (newReservedWidth != 0) {
                attachSideUiContainerView(sideUiContainer, anchorSide);
            } else {
                detachSideUiContainerView(sideUiContainer);
            }
            sideUiContainer.setRenderedWidth(entry.getValue().mRenderedWidth);
        }""",
        """        for (Map.Entry<@AnchorSide Integer, SideUiSize> entry : sideUiSpecsDiff.entrySet()) {
            @AnchorSide int anchorSide = entry.getKey();
            int newRenderedWidth = entry.getValue().mRenderedWidth;
            SideUiContainer sideUiContainer = getSideUiContainerBySide(anchorSide);
            if (sideUiContainer == null) continue;

            if (newRenderedWidth != 0) {
                attachSideUiContainerView(sideUiContainer, anchorSide);
            } else {
                detachSideUiContainerView(sideUiContainer);
            }
            sideUiContainer.setRenderedWidth(newRenderedWidth);
        }""",
        "attach/detach based on renderedWidth in commitNewSpecsForStaticResize",
    )


def patch_vertical_tabs() -> None:
    collapse_path = (
        "chrome/android/features/tab_ui/java/src/org/chromium/chrome/browser/tasks/"
        "tab_management/vertical_tabs/VerticalTabRailCollapseController.java"
    )
    replace_exact(
        collapse_path,
        """    void toggleCollapseState() {
        if (isForcedCollapsed()) return;

        mIsCollapsedByUser = !mIsCollapsedByUser;""",
        """    void toggleCollapseState() {
        if (isForcedCollapsed()) return;

        if (VerticalTabUtils.isCompactModeEnabled()
                && VerticalTabUtils.getCompactHideMode()
                        != VerticalTabUtils.CompactHideMode.HIDE_TOOLBAR) {
            mIsCollapsedByUser = false;
            VerticalTabUtils.setRailCollapsedInSharedPref(false);
            mIsHoverExpanded = false;
            VerticalTabUtils.setCompactModeEnabled(false);
            requestEffectiveStateChangeByUser();
            return;
        }

        mIsCollapsedByUser = !mIsCollapsedByUser;""",
        "pin sidebar from collapse button during compact mode",
    )
    insert_after(
        collapse_path,
        """    void onExpandOnHoverSettingChanged() {
        mIsHoverExpanded = false;
        requestEffectiveStateChangeByUser();
    }
""",
        """
    void onCompactModeSettingChanged() {
        mIsHoverExpanded = false;
        requestEffectiveStateChangeByUser();
    }
""",
        "add onCompactModeSettingChanged in VerticalTabRailCollapseController",
    )
    replace_exact(
        collapse_path,
        """    @RailCollapseState
    int getEffectiveRailCollapseState() {
        if (mIsForcedCollapsed) return RailCollapseState.COLLAPSED;
        if (!mIsCollapsedByUser) return RailCollapseState.EXPANDED;
        return mIsHoverExpanded
                ? RailCollapseState.EXPANDED_FOR_HOVERING
                : RailCollapseState.COLLAPSED;
    }""",
        """    @RailCollapseState
    int getEffectiveRailCollapseState() {
        if (mIsForcedCollapsed) return RailCollapseState.COLLAPSED;
        if (VerticalTabUtils.isCompactModeEnabled()
                && VerticalTabUtils.getCompactHideMode()
                        != VerticalTabUtils.CompactHideMode.HIDE_TOOLBAR) {
            return mIsHoverExpanded
                    ? RailCollapseState.EXPANDED_FOR_HOVERING
                    : RailCollapseState.COLLAPSED;
        }
        if (!mIsCollapsedByUser) return RailCollapseState.EXPANDED;
        return mIsHoverExpanded
                ? RailCollapseState.EXPANDED_FOR_HOVERING
                : RailCollapseState.COLLAPSED;
    }""",
        "treat compact sidebar mode as collapsed until hovered",
    )

    side_ui_vt_path = (
        "chrome/android/features/tab_ui/java/src/org/chromium/chrome/browser/tasks/"
        "tab_management/vertical_tabs/VerticalTabsSideUiCoordinator.java"
    )
    replace_exact(
        side_ui_vt_path,
        """        SideUiSpecs currentSpecs = mSideUiCoordinator.getCurrentSideUiSpecs();
        if (!show
                && (currentSpecs == null || currentSpecs.getReservedWidth(getAnchorSide()) == 0)) {
            mIsVerticalTabsActiveSupplier.set(false);
        }
    }""",
        """        SideUiSpecs currentSpecs = mSideUiCoordinator.getCurrentSideUiSpecs();
        if (!show
                && (currentSpecs == null
                        || (currentSpecs.getReservedWidth(getAnchorSide()) == 0
                                && currentSpecs.getRenderedWidth(getAnchorSide()) == 0))) {
            mIsVerticalTabsActiveSupplier.set(false);
        } else if (show
                && VerticalTabUtils.shouldAutoHideSidebar(mRootView.getContext())
                && (currentSpecs == null || currentSpecs.getRenderedWidth(getAnchorSide()) == 0)) {
            mIsVerticalTabsActiveSupplier.set(true);
        }
    }

    /** Reveals the vertical tab rail transiently when hovering the screen edge in Compact Mode. */
    public void onCompactEdgeHoverEntered() {
        mTabListCoordinator.onCompactEdgeHoverEntered();
    }

    /** Applies updated Zen Compact Mode preferences to the vertical tab rail container. */
    public void onCompactModeChanged() {
        mCollapseController.onCompactModeSettingChanged();
        SideUiSpecs currentSpecs = mSideUiCoordinator.getCurrentSideUiSpecs();
        if (mManualVisible
                && VerticalTabUtils.shouldAutoHideSidebar(mRootView.getContext())
                && (currentSpecs == null || currentSpecs.getRenderedWidth(getAnchorSide()) == 0)) {
            mIsVerticalTabsActiveSupplier.set(true);
        }
    }""",
        "update setVisible and add compact mode helpers in VerticalTabsSideUiCoordinator",
    )
    replace_exact(
        side_ui_vt_path,
        """        boolean shouldHide = boundary == WindowWidthBoundary.NOT_SHOWABLE;

        updateAutoHiddenState(mManualVisible && shouldHide);
        if (isFullscreen || shouldHide) {
            return new SideUiSize(0, HeightType.NOT_APPLICABLE);
        }
        return new SideUiSize(reservedWidth, renderedWidth, HeightType.TOOLBAR);""",
        """        boolean shouldHide = boundary == WindowWidthBoundary.NOT_SHOWABLE;

        updateAutoHiddenState(mManualVisible && shouldHide);
        if (isFullscreen || shouldHide) {
            return new SideUiSize(0, HeightType.NOT_APPLICABLE);
        }
        if (VerticalTabUtils.shouldAutoHideSidebar(context)) {
            if (effectiveState == RailCollapseState.EXPANDED_FOR_HOVERING) {
                return new SideUiSize(0, mExpandedViewWidth, HeightType.TOOLBAR);
            }
            return new SideUiSize(0, HeightType.NOT_APPLICABLE);
        }
        return new SideUiSize(reservedWidth, renderedWidth, HeightType.TOOLBAR);""",
        "return zero-reserved overlay or hidden in VerticalTabsSideUiCoordinator.determineShowableSize",
    )
    replace_exact(
        side_ui_vt_path,
        """    @Override
    public boolean shouldLockTopControls() {
        return true;
    }""",
        """    @Override
    public boolean shouldLockTopControls() {
        return !VerticalTabUtils.shouldAutoHideToolbar(mRootView.getContext());
    }""",
        "unlock top controls when compact toolbar auto-hide is active",
    )

    list_coord_path = (
        "chrome/android/features/tab_ui/java/src/org/chromium/chrome/browser/tasks/"
        "tab_management/vertical_tabs/VerticalTabListCoordinator.java"
    )
    insert_before(
        list_coord_path,
        "    /** Returns the {@link VerticalTabRailCollapseController} for managing rail collapse state. */",
        """    void onCompactEdgeHoverEntered() {
        mRailHoverController.onExternalEdgeHoverEntered();
    }

""",
        "delegate onCompactEdgeHoverEntered in VerticalTabListCoordinator",
    )

    hover_path = (
        "chrome/android/features/tab_ui/java/src/org/chromium/chrome/browser/tasks/"
        "tab_management/vertical_tabs/VerticalTabRailHoverController.java"
    )
    replace_exact(
        hover_path,
        """    private final OnSharedPreferenceChangeListener mPrefsListener =
            (sharedPreferences, key) -> {
                if (ChromePreferenceKeys.VERTICAL_TABS_EXPAND_ON_HOVER.equals(key)) {
                    onExpandOnHoverSettingChanged();
                }
            };""",
        """    private final OnSharedPreferenceChangeListener mPrefsListener =
            (sharedPreferences, key) -> {
                if (ChromePreferenceKeys.VERTICAL_TABS_EXPAND_ON_HOVER.equals(key)
                        || ChromePreferenceKeys.VERTICAL_TABS_COMPACT_MODE.equals(key)
                        || ChromePreferenceKeys.VERTICAL_TABS_COMPACT_HIDE_MODE.equals(key)) {
                    onExpandOnHoverSettingChanged();
                }
            };""",
        "observe compact mode prefs in VerticalTabRailHoverController",
    )
    insert_after(
        hover_path,
        """    void setInTransition(boolean inTransition) {
        mInTransition = inTransition;
    }
""",
        """
    void onExternalEdgeHoverEntered() {
        if (!isTrackingPointer() || !mWindowAndroid.isTopResumedActivity()) return;
        if (mCollapseController.getEffectiveRailCollapseState() == RailCollapseState.COLLAPSED) {
            recordPointerState(PointerState.INSIDE_UNCONFIRMED);
            mCollapseController.setHovering(true);
            scheduleConfirmPointerState(650L);
        }
    }

    private static boolean isSupportedPointer(MotionEvent event) {
        return event.isFromSource(InputDevice.SOURCE_MOUSE)
                || event.isFromSource(InputDevice.SOURCE_TOUCHPAD)
                || event.isFromSource(InputDevice.SOURCE_STYLUS);
    }
""",
        "add onExternalEdgeHoverEntered and multi-pointer check in VerticalTabRailHoverController",
    )
    replace_exact(
        hover_path,
        "        if (!isTrackingPointer() || !event.isFromSource(InputDevice.SOURCE_MOUSE)) return;",
        "        if (!isTrackingPointer() || !isSupportedPointer(event)) return;",
        "support mouse, touchpad, and S Pen in VerticalTabRailHoverController",
        count=2,
    )
    replace_exact(
        hover_path,
        """    private static boolean isTrackingPointer() {
        return VerticalTabUtils.isExpandOnHoverEnabled();
    }""",
        """    private static boolean isTrackingPointer() {
        return VerticalTabUtils.isExpandOnHoverEnabled()
                || VerticalTabUtils.isCompactModeEnabled();
    }""",
        "enable pointer tracking when compact mode is active",
    )


def patch_browser_controls_and_toolbar() -> None:
    vis_path = (
        "chrome/browser/browser_controls/android/java/src/org/chromium/chrome/browser/"
        "browser_controls/BrowserStateBrowserControlsVisibilityDelegate.java"
    )
    insert_after(
        vis_path,
        "    private long mCurrentShowingStartTime;\n",
        "    private boolean mCompactAutoHideToolbar;\n",
        "add mCompactAutoHideToolbar field",
    )
    insert_before(
        vis_path,
        "    private @BrowserControlsState int calculateVisibilityConstraints() {",
        """    /** Sets whether Zen Compact Mode should auto-hide the top browser controls. */
    public void setCompactAutoHideToolbar(boolean autoHide) {
        if (mCompactAutoHideToolbar == autoHide) return;
        mCompactAutoHideToolbar = autoHide;
        updateVisibilityConstraints();
    }

""",
        "add setCompactAutoHideToolbar method",
    )
    replace_exact(
        vis_path,
        """        if (mPersistentFullscreenMode.get()) {
            return BrowserControlsState.HIDDEN;
        } else if (ChromeFeatureList.sToolbarScrollAblation.isEnabled()
                || (mTokenHolder.hasTokens() && !sDisableOverridesForTesting)) {
            return BrowserControlsState.SHOWN;
        }
        return BrowserControlsState.BOTH;""",
        """        if (mPersistentFullscreenMode.get()) {
            return BrowserControlsState.HIDDEN;
        } else if (ChromeFeatureList.sToolbarScrollAblation.isEnabled()
                || (mTokenHolder.hasTokens() && !sDisableOverridesForTesting)) {
            return BrowserControlsState.SHOWN;
        } else if (mCompactAutoHideToolbar) {
            return BrowserControlsState.HIDDEN;
        }
        return BrowserControlsState.BOTH;""",
        "return HIDDEN when mCompactAutoHideToolbar is enabled",
    )

    toolbar_path = (
        "chrome/browser/ui/android/toolbar/java/src/org/chromium/chrome/browser/toolbar/top/"
        "ToolbarControlContainer.java"
    )
    insert_after(
        toolbar_path,
        "    private final ObserverList<TouchEventObserver> mTouchEventObservers = new ObserverList<>();\n",
        "    private @Nullable Callback<MotionEvent> mZenGenericMotionCallback;\n",
        "add mZenGenericMotionCallback field in ToolbarControlContainer",
    )
    replace_exact(
        toolbar_path,
        """        ToolbarViewResourceAdapter adapter =
                (ToolbarViewResourceAdapter) getToolbarResourceAdapter();
        return adapter != null && adapter.isCapturingDisabled();
    }
}""",
        """        ToolbarViewResourceAdapter adapter =
                (ToolbarViewResourceAdapter) getToolbarResourceAdapter();
        return adapter != null && adapter.isCapturingDisabled();
    }

    /** Registers a callback to observe generic pointer motion (hover) inside the toolbar. */
    public void setZenGenericMotionCallback(@Nullable Callback<MotionEvent> callback) {
        mZenGenericMotionCallback = callback;
    }

    @Override
    public boolean dispatchGenericMotionEvent(MotionEvent event) {
        if (mZenGenericMotionCallback != null) {
            mZenGenericMotionCallback.onResult(event);
        }
        return super.dispatchGenericMotionEvent(event);
    }
}""",
        "add dispatchGenericMotionEvent hover observer in ToolbarControlContainer",
    )


def patch_root_ui_wiring() -> None:
    shutil.copyfile(
        os.path.join(SCRIPT_DIR, "ZenCompactModeController.java"),
        "chrome/android/java/src/org/chromium/chrome/browser/tabbed_mode/ZenCompactModeController.java",
    )

    sources_path = "chrome/android/chrome_java_sources.gni"
    insert_after(
        sources_path,
        '  "java/src/org/chromium/chrome/browser/tabbed_mode/UpdateMenuItemViewBinder.java",\n',
        '  "java/src/org/chromium/chrome/browser/tabbed_mode/ZenCompactModeController.java",\n',
        "register ZenCompactModeController in chrome_java_sources.gni",
    )

    root_ui_path = (
        "chrome/android/java/src/org/chromium/chrome/browser/tabbed_mode/"
        "TabbedRootUiCoordinator.java"
    )
    insert_after(
        root_ui_path,
        "    private @Nullable VerticalTabsSideUiCoordinator mVerticalTabsSideUiCoordinator;\n",
        "    private @Nullable ZenCompactModeController mZenCompactModeController;\n",
        "add mZenCompactModeController field in TabbedRootUiCoordinator",
    )
    insert_after(
        root_ui_path,
        """                                    mBrowserControlsManager,
                                    mBackPressManager),
                            mIsVerticalTabsActiveSupplier);
            if (mToolbarManager != null) {
                mToolbarManager.setVerticalTabsAutoHiddenSupplier(
                        mVerticalTabsSideUiCoordinator.getIsAutoHiddenSupplier());
            }
        }""",
        """

        if (mVerticalTabsSideUiCoordinator != null && anchorContainerParent != null) {
            mZenCompactModeController =
                    new ZenCompactModeController(
                            mActivity,
                            mWindowAndroid,
                            anchorContainerParent,
                            mSideUiCoordinator,
                            mVerticalTabsSideUiCoordinator,
                            mBrowserControlsManager,
                            mActivityTabProvider,
                            mControlContainer);
        }""",
        "instantiate ZenCompactModeController in TabbedRootUiCoordinator",
    )
    insert_before(
        root_ui_path,
        """        if (mVerticalTabsSideUiCoordinator != null) {
            if (mVerticalTabsActiveObserver != null) {""",
        """        if (mZenCompactModeController != null) {
            mZenCompactModeController.destroy();
            mZenCompactModeController = null;
        }

""",
        "destroy ZenCompactModeController in destroySideUi",
    )


def patch_settings_and_menu() -> None:
    strings_path = "chrome/browser/ui/android/strings/android_chrome_strings.grd"
    insert_after(
        strings_path,
        """      <message name="IDS_EXPAND_TABS_ON_HOVER" desc="Title of the switch in the tab position settings page, and of the checkable context menu item shown for the vertical tabs side panel, that turns on or off expanding the collapsed vertical tabs side panel when the mouse pointer hovers over it.">
        Auto expand tabs on hover
      </message>""",
        """
      <message name="IDS_VERTICAL_TABS_COMPACT_MODE_TITLE" desc="Title of the toggle that hides the vertical tabs sidebar and/or top toolbar until hovered.">
        Compact mode (auto-hide)
      </message>
      <message name="IDS_VERTICAL_TABS_COMPACT_MODE_SUMMARY" desc="Summary explaining how Zen-style compact mode works.">
        Maximize screen space and reveal hidden bars when hovering the screen edge
      </message>
      <message name="IDS_VERTICAL_TABS_COMPACT_HIDE_MODE_TITLE" desc="Title of the list preference choosing which bars are hidden in compact mode.">
        Auto-hide elements
      </message>
      <message name="IDS_VERTICAL_TABS_COMPACT_HIDE_SIDEBAR" desc="Compact mode option hiding only the vertical tab sidebar.">
        Hide sidebar only
      </message>
      <message name="IDS_VERTICAL_TABS_COMPACT_HIDE_TOOLBAR" desc="Compact mode option hiding only the top toolbar.">
        Hide top toolbar only
      </message>
      <message name="IDS_VERTICAL_TABS_COMPACT_HIDE_BOTH" desc="Compact mode option hiding both sidebar and top toolbar.">
        Hide both sidebar and top toolbar
      </message>
      <message name="IDS_MENU_ENTER_COMPACT_MODE" desc="App menu label to enable compact auto-hide mode.">
        Compact mode (auto-hide)
      </message>
      <message name="IDS_MENU_EXIT_COMPACT_MODE" desc="App menu label to disable compact auto-hide mode and pin bars.">
        Pin toolbar &amp; tabs
      </message>""",
        "add Zen compact mode strings to android_chrome_strings.grd",
    )

    xml_path = "chrome/android/java/res/xml/tab_position_preferences.xml"
    replace_exact(
        xml_path,
        """    <org.chromium.components.browser_ui.settings.ChromeSwitchPreference
        android:key="expand_tabs_on_hover_switch"
        android:order="2"
        android:persistent="false"
        android:title="@string/expand_tabs_on_hover"
        app:isPreferenceVisible="false" />

</PreferenceScreen>""",
        """    <org.chromium.components.browser_ui.settings.ChromeSwitchPreference
        android:key="expand_tabs_on_hover_switch"
        android:order="2"
        android:persistent="false"
        android:title="@string/expand_tabs_on_hover"
        app:isPreferenceVisible="false" />

    <org.chromium.components.browser_ui.settings.ChromeSwitchPreference
        android:key="compact_mode_switch"
        android:order="3"
        android:persistent="false"
        android:title="@string/vertical_tabs_compact_mode_title"
        android:summary="@string/vertical_tabs_compact_mode_summary"
        app:isPreferenceVisible="false" />

    <org.chromium.components.browser_ui.settings.ChromeBaseListPreference
        android:key="compact_hide_mode_pref"
        android:order="4"
        android:persistent="false"
        android:title="@string/vertical_tabs_compact_hide_mode_title"
        app:isPreferenceVisible="false" />

</PreferenceScreen>""",
        "add compact mode preferences to tab_position_preferences.xml",
    )

    frag_path = (
        "chrome/android/java/src/org/chromium/chrome/browser/appearance/settings/"
        "TabPositionSettingsFragment.java"
    )
    insert_after(
        frag_path,
        "import org.chromium.chrome.browser.ui.vertical_tabs.VerticalTabUtils;\n",
        "import org.chromium.chrome.browser.ui.vertical_tabs.VerticalTabUtils.CompactHideMode;\n",
        "import CompactHideMode in TabPositionSettingsFragment",
    )
    insert_after(
        frag_path,
        "import org.chromium.components.browser_ui.settings.ChromeSwitchPreference;\n",
        "import org.chromium.components.browser_ui.settings.ChromeBaseListPreference;\n",
        "import ChromeBaseListPreference in TabPositionSettingsFragment",
    )
    insert_after(
        frag_path,
        '    public static final String PREF_EXPAND_TABS_ON_HOVER_SWITCH = "expand_tabs_on_hover_switch";\n',
        '    public static final String PREF_COMPACT_MODE_SWITCH = "compact_mode_switch";\n'
        '    public static final String PREF_COMPACT_HIDE_MODE = "compact_hide_mode_pref";\n',
        "add compact mode pref key constants",
    )
    replace_exact(
        frag_path,
        """                    if (!shouldShowExpandOnHoverSwitch(context)) {
                        indexData.removeEntryForKey(prefFragment, PREF_EXPAND_TABS_ON_HOVER_SWITCH);
                    }""",
        """                    if (!shouldShowExpandOnHoverSwitch(context)) {
                        indexData.removeEntryForKey(prefFragment, PREF_EXPAND_TABS_ON_HOVER_SWITCH);
                    }
                    if (!shouldShowCompactModePrefs(context)) {
                        indexData.removeEntryForKey(prefFragment, PREF_COMPACT_MODE_SWITCH);
                        indexData.removeEntryForKey(prefFragment, PREF_COMPACT_HIDE_MODE);
                    } else if (!VerticalTabUtils.isCompactModeEnabled()) {
                        indexData.removeEntryForKey(prefFragment, PREF_COMPACT_HIDE_MODE);
                    }""",
        "index compact mode settings dynamically",
    )
    insert_after(
        frag_path,
        "    private @Nullable ChromeSwitchPreference mExpandOnHoverSwitch;\n",
        "    private @Nullable ChromeSwitchPreference mCompactModeSwitch;\n"
        "    private @Nullable ChromeBaseListPreference mCompactHideModePref;\n",
        "add compact preference fields in TabPositionSettingsFragment",
    )
    insert_after(
        frag_path,
        """                    return true;
                });
        updateExpandOnHoverSwitch();\n""",
        """
        mCompactModeSwitch = NullUtil.assertNonNull(findPreference(PREF_COMPACT_MODE_SWITCH));
        mCompactModeSwitch.setOnPreferenceChangeListener(
                (preference, newValue) -> {
                    VerticalTabUtils.setCompactModeEnabled((boolean) newValue);
                    updateCompactModePreferences();
                    return true;
                });

        mCompactHideModePref = NullUtil.assertNonNull(findPreference(PREF_COMPACT_HIDE_MODE));
        mCompactHideModePref.setEntries(
                new CharSequence[] {
                    getString(R.string.vertical_tabs_compact_hide_sidebar),
                    getString(R.string.vertical_tabs_compact_hide_toolbar),
                    getString(R.string.vertical_tabs_compact_hide_both)
                });
        mCompactHideModePref.setEntryValues(new CharSequence[] {"0", "1", "2"});
        mCompactHideModePref.setOnPreferenceChangeListener(
                (preference, newValue) -> {
                    VerticalTabUtils.setCompactHideMode(Integer.parseInt((String) newValue));
                    updateCompactModePreferences();
                    return true;
                });
        updateCompactModePreferences();
""",
        "initialize compact mode preferences in onCreatePreferences",
    )
    replace_exact(
        frag_path,
        """                    if (ChromePreferenceKeys.VERTICAL_TABS_ENABLED.equals(key)) {
                        updateCardPreference();
                        updateExpandOnHoverSwitch();
                    } else if (ChromePreferenceKeys.VERTICAL_TABS_EXPAND_ON_HOVER.equals(key)) {
                        updateExpandOnHoverSwitch();
                    }""",
        """                    if (ChromePreferenceKeys.VERTICAL_TABS_ENABLED.equals(key)) {
                        updateCardPreference();
                        updateExpandOnHoverSwitch();
                        updateCompactModePreferences();
                    } else if (ChromePreferenceKeys.VERTICAL_TABS_EXPAND_ON_HOVER.equals(key)) {
                        updateExpandOnHoverSwitch();
                    } else if (ChromePreferenceKeys.VERTICAL_TABS_COMPACT_MODE.equals(key)
                            || ChromePreferenceKeys.VERTICAL_TABS_COMPACT_HIDE_MODE.equals(key)) {
                        updateCompactModePreferences();
                    }""",
        "listen to compact mode prefs in TabPositionSettingsFragment",
    )
    insert_after(
        frag_path,
        """    @Override
    public void onStart() {
        super.onStart();
        updateCardPreference();
        updateExpandOnHoverSwitch();
""",
        "        updateCompactModePreferences();\n",
        "sync compact mode prefs in onStart",
    )
    insert_after(
        frag_path,
        """    private static boolean shouldShowExpandOnHoverSwitch(@Nullable Context context) {
        return VerticalTabUtils.isExpandOnHoverFeatureEnabled()
                && VerticalTabUtils.isVerticalTabsEnabled(context);
    }
""",
        """
    private void updateCompactModePreferences() {
        boolean showCompact = shouldShowCompactModePrefs(getContext());
        boolean compactEnabled = VerticalTabUtils.isCompactModeEnabled();
        if (mCompactModeSwitch != null) {
            mCompactModeSwitch.setVisible(showCompact);
            mCompactModeSwitch.setChecked(compactEnabled);
        }
        if (mCompactHideModePref != null) {
            mCompactHideModePref.setVisible(showCompact && compactEnabled);
            @CompactHideMode int hideMode = VerticalTabUtils.getCompactHideMode();
            mCompactHideModePref.setValue(Integer.toString(hideMode));
            int summaryRes =
                    switch (hideMode) {
                        case CompactHideMode.HIDE_SIDEBAR ->
                                R.string.vertical_tabs_compact_hide_sidebar;
                        case CompactHideMode.HIDE_TOOLBAR ->
                                R.string.vertical_tabs_compact_hide_toolbar;
                        default -> R.string.vertical_tabs_compact_hide_both;
                    };
            mCompactHideModePref.setSummary(getString(summaryRes));
        }
    }

    private static boolean shouldShowCompactModePrefs(@Nullable Context context) {
        return VerticalTabUtils.isVerticalTabsEnabled(context);
    }
""",
        "add updateCompactModePreferences helper",
    )

    ids_path = "chrome/android/java/res/values/ids.xml"
    insert_after(
        ids_path,
        '    <item type="id" name="toggle_tab_layout_menu_id" />\n',
        '    <item type="id" name="toggle_compact_mode_menu_id" />\n',
        "add toggle_compact_mode_menu_id to ids.xml",
    )

    more_tools_path = (
        "chrome/android/java/src/org/chromium/chrome/browser/tabbed_mode/MoreToolsItemBuilder.java"
    )
    insert_before(
        more_tools_path,
        "    /**\n     * Returns whether the \"NTP customization\" menu item should be displayed.",
        """    /** Returns whether the "Compact mode" menu toggle should be displayed. */
    public boolean shouldShowCompactModeToggleItem() {
        return VerticalTabUtils.isVerticalTabsEligible(mContext)
                && VerticalTabUtils.isVerticalTabsEnabled(mContext);
    }

    /** Builds the "Compact mode" menu toggle item. */
    public ListItem buildCompactModeToggleItem(boolean showIcon) {
        boolean isCompact = VerticalTabUtils.isCompactModeEnabled();
        int stringRes =
                isCompact ? R.string.menu_exit_compact_mode : R.string.menu_enter_compact_mode;
        int iconRes =
                showIcon
                        ? (isCompact ? R.drawable.ic_toolbar_24dp : R.drawable.ic_dock_to_right_24dp)
                        : Resources.ID_NULL;
        return AppMenuItemUtils.createStandardListItem(
                AppMenuItemUtils.buildModelForStandardMenuItem(
                        mContext,
                        mAppMenuItemTheme,
                        R.id.toggle_compact_mode_menu_id,
                        stringRes,
                        iconRes,
                        mIsMenuIconAtStart),
                showIcon);
    }

""",
        "add compact mode builder methods to MoreToolsItemBuilder",
    )

    menu_delegate_path = (
        "chrome/android/java/src/org/chromium/chrome/browser/tabbed_mode/"
        "TabbedAppMenuPropertiesDelegate.java"
    )
    insert_after(
        menu_delegate_path,
        """                    if (mMoreToolsItemBuilder.shouldShowTabLayoutToggleItem()) {
                        submenuItems.add(
                                mMoreToolsItemBuilder.buildTabLayoutToggleItem(
                                        assumeNonNull(currentTab).getProfile(),
                                        /* showIcon= */ false));
                    }""",
        """

                    if (mMoreToolsItemBuilder.shouldShowCompactModeToggleItem()) {
                        submenuItems.add(
                                mMoreToolsItemBuilder.buildCompactModeToggleItem(
                                        /* showIcon= */ false));
                    }""",
        "add compact mode item to More tools submenu",
    )

    tabbed_activity_path = (
        "chrome/android/java/src/org/chromium/chrome/browser/ChromeTabbedActivity.java"
    )
    insert_after(
        tabbed_activity_path,
        """        } else if (id == R.id.toggle_tab_layout_menu_id) {
            if (fromMenu) {
                RecordUserAction.record("MobileMenuToggleTabLayout");
                boolean isEnabling = !VerticalTabUtils.isVerticalTabsEnabled(this);
                VerticalTabUtils.recordLayoutToggle(
                        this, LayoutSwitchEntryPoint.APP_MENU, isEnabling);
            }
            ((TabbedRootUiCoordinator) mRootUiCoordinator).toggleTabStrip();""",
        """
        } else if (id == R.id.toggle_compact_mode_menu_id) {
            VerticalTabUtils.setCompactModeEnabled(!VerticalTabUtils.isCompactModeEnabled());""",
        "handle toggle_compact_mode_menu_id in ChromeTabbedActivity",
    )


def main() -> int:
    patch_branding()
    patch_feature_flags()
    patch_ntp_wallpaper_and_perf()
    patch_preference_keys()
    patch_vertical_tab_utils()
    patch_side_ui()
    patch_vertical_tabs()
    patch_browser_controls_and_toolbar()
    patch_root_ui_wiring()
    patch_settings_and_menu()
    print("[zen] All Titanium Zen patches applied cleanly.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
