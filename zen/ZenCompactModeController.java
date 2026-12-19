// Copyright 2026 The Titanium Zen Authors
// Use of this source code is governed by a GPL-2.0-only style license that can be
// found in the LICENSE file.

package org.chromium.chrome.browser.tabbed_mode;

import android.app.Activity;
import android.content.SharedPreferences.OnSharedPreferenceChangeListener;
import android.graphics.Color;
import android.os.Handler;
import android.os.Looper;
import android.view.InputDevice;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;

import androidx.annotation.Px;
import androidx.constraintlayout.widget.ConstraintLayout;

import org.chromium.base.ContextUtils;
import org.chromium.build.annotations.NullMarked;
import org.chromium.build.annotations.Nullable;
import org.chromium.chrome.browser.ActivityTabProvider;
import org.chromium.chrome.browser.ActivityTabProvider.ActivityTabTabObserver;
import org.chromium.chrome.browser.browser_controls.BrowserControlsStateProvider;
import org.chromium.chrome.browser.browser_controls.BrowserStateBrowserControlsVisibilityDelegate;
import org.chromium.chrome.browser.fullscreen.BrowserControlsManager;
import org.chromium.chrome.browser.preferences.ChromePreferenceKeys;
import org.chromium.chrome.browser.tab.Tab;
import org.chromium.chrome.browser.tab.TabSelectionType;
import org.chromium.chrome.browser.tasks.tab_management.vertical_tabs.VerticalTabsSideUiCoordinator;
import org.chromium.chrome.browser.toolbar.top.ToolbarControlContainer;
import org.chromium.chrome.browser.ui.side_ui.SideUiCoordinator;
import org.chromium.chrome.browser.ui.side_ui.SideUiCoordinator.SideUiId;
import org.chromium.chrome.browser.ui.side_ui.SideUiCoordinator.SideUiSpecs;
import org.chromium.chrome.browser.ui.side_ui.SideUiCoordinator.UiUpdateRequest;
import org.chromium.chrome.browser.ui.side_ui.SideUiObserver;
import org.chromium.chrome.browser.ui.vertical_tabs.VerticalTabUtils;
import org.chromium.components.embedder_support.util.UrlUtilities;
import org.chromium.ui.base.ViewUtils;
import org.chromium.ui.base.WindowAndroid;
import org.chromium.ui.util.TokenHolder;
import org.chromium.url.GURL;

/**
 * Coordinates Zen-style Compact Mode on Android tablets: auto-hides the vertical tabs sidebar
 * and/or top toolbar in normal tablet mode and reveals them transiently when a pointer (mouse,
 * trackpad, or S Pen) hovers the screen edges.
 */
@NullMarked
public class ZenCompactModeController
        implements SideUiObserver, BrowserControlsStateProvider.Observer {
    private static final int EDGE_TRIGGER_SIZE_DP = 10;
    private static final long EDGE_HOVER_SHOW_DELAY_MS = 60;
    private static final long TOOLBAR_HOVER_HIDE_DELAY_MS = 280;
    private static final long TOOLBAR_HOVER_FALLBACK_HIDE_DELAY_MS = 650;

    private final Activity mActivity;
    private final WindowAndroid mWindowAndroid;
    private final ViewGroup mEdgeTriggerParent;
    private final SideUiCoordinator mSideUiCoordinator;
    private final VerticalTabsSideUiCoordinator mVerticalTabsCoordinator;
    private final BrowserControlsManager mBrowserControlsManager;
    private final BrowserStateBrowserControlsVisibilityDelegate mBrowserVisibilityDelegate;
    private final ActivityTabProvider mActivityTabProvider;
    private final @Nullable ToolbarControlContainer mControlContainer;
    private final Handler mHandler = new Handler(Looper.getMainLooper());
    private final int[] mTempLocation = new int[2];

    private final View mLeftEdgeTrigger;
    private final View mTopEdgeTrigger;
    private final ActivityTabTabObserver mTabObserver;

    private int mTopHoverToken = TokenHolder.INVALID_TOKEN;
    private boolean mIsAutoHideToolbarEligible;
    private boolean mLastToolbarShownForSideUi;
    private boolean mIsDestroyed;

    private final Runnable mShowSidebarRunnable;
    private final Runnable mShowToolbarRunnable;
    private final Runnable mHideToolbarRunnable;
    private final Runnable mSyncSideUiTopMarginRunnable;
    private final OnSharedPreferenceChangeListener mPrefsListener;

    public ZenCompactModeController(
            Activity activity,
            WindowAndroid windowAndroid,
            ViewGroup edgeTriggerParent,
            SideUiCoordinator sideUiCoordinator,
            VerticalTabsSideUiCoordinator verticalTabsCoordinator,
            BrowserControlsManager browserControlsManager,
            ActivityTabProvider activityTabProvider,
            @Nullable ToolbarControlContainer controlContainer) {
        mActivity = activity;
        mWindowAndroid = windowAndroid;
        mEdgeTriggerParent = edgeTriggerParent;
        mSideUiCoordinator = sideUiCoordinator;
        mVerticalTabsCoordinator = verticalTabsCoordinator;
        mBrowserControlsManager = browserControlsManager;
        mBrowserVisibilityDelegate = browserControlsManager.getBrowserVisibilityDelegate();
        mActivityTabProvider = activityTabProvider;
        mControlContainer = controlContainer;

        @Px int edgeSizePx = ViewUtils.dpToPx(activity, EDGE_TRIGGER_SIZE_DP);
        mLeftEdgeTrigger = createEdgeTriggerView(activity);
        mTopEdgeTrigger = createEdgeTriggerView(activity);

        mShowSidebarRunnable =
                () -> {
                    if (mIsDestroyed || !mWindowAndroid.isTopResumedActivity()) return;
                    if (!VerticalTabUtils.shouldAutoHideSidebar(mActivity)) return;
                    mVerticalTabsCoordinator.onCompactEdgeHoverEntered();
                };

        mShowToolbarRunnable =
                () -> {
                    if (mIsDestroyed || !mWindowAndroid.isTopResumedActivity()) return;
                    if (!mIsAutoHideToolbarEligible) return;
                    if (mTopHoverToken == TokenHolder.INVALID_TOKEN) {
                        mTopHoverToken = mBrowserVisibilityDelegate.showControlsPersistent();
                        updateEdgeTriggerVisibility();
                    }
                    scheduleHideToolbar(TOOLBAR_HOVER_FALLBACK_HIDE_DELAY_MS);
                };

        mHideToolbarRunnable =
                () -> {
                    if (mIsDestroyed) return;
                    releaseTopHoverToken();
                };

        mSyncSideUiTopMarginRunnable =
                () -> {
                    if (mIsDestroyed) return;
                    if (mSideUiCoordinator.isSideUiShowing(SideUiId.VERTICAL_TABS)) {
                        mSideUiCoordinator.updateUi(
                                new UiUpdateRequest(
                                        SideUiId.VERTICAL_TABS, /* suppressAnimations= */ true));
                    }
                };

        mPrefsListener =
                (prefs, key) -> {
                    if (mIsDestroyed) return;
                    if (ChromePreferenceKeys.VERTICAL_TABS_ENABLED.equals(key)
                            || ChromePreferenceKeys.VERTICAL_TABS_COMPACT_MODE.equals(key)
                            || ChromePreferenceKeys.VERTICAL_TABS_COMPACT_HIDE_MODE.equals(key)) {
                        mVerticalTabsCoordinator.onCompactModeChanged();
                        updateToolbarAutoHideState(mActivityTabProvider.get());
                        updateEdgeTriggerVisibility();
                    }
                };

        if (mEdgeTriggerParent instanceof ConstraintLayout) {
            ConstraintLayout.LayoutParams leftLp =
                    new ConstraintLayout.LayoutParams(
                            edgeSizePx, ConstraintLayout.LayoutParams.MATCH_CONSTRAINT);
            leftLp.startToStart = ConstraintLayout.LayoutParams.PARENT_ID;
            leftLp.topToTop = ConstraintLayout.LayoutParams.PARENT_ID;
            leftLp.bottomToBottom = ConstraintLayout.LayoutParams.PARENT_ID;
            mEdgeTriggerParent.addView(mLeftEdgeTrigger, leftLp);

            ConstraintLayout.LayoutParams topLp =
                    new ConstraintLayout.LayoutParams(
                            ConstraintLayout.LayoutParams.MATCH_CONSTRAINT, edgeSizePx);
            topLp.startToStart = ConstraintLayout.LayoutParams.PARENT_ID;
            topLp.endToEnd = ConstraintLayout.LayoutParams.PARENT_ID;
            topLp.topToTop = ConstraintLayout.LayoutParams.PARENT_ID;
            mEdgeTriggerParent.addView(mTopEdgeTrigger, topLp);
        } else {
            mEdgeTriggerParent.addView(
                    mLeftEdgeTrigger,
                    new ViewGroup.LayoutParams(edgeSizePx, ViewGroup.LayoutParams.MATCH_PARENT));
            mEdgeTriggerParent.addView(
                    mTopEdgeTrigger,
                    new ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, edgeSizePx));
        }

        mLeftEdgeTrigger.setOnHoverListener(this::onLeftEdgeHover);
        mTopEdgeTrigger.setOnHoverListener(this::onTopEdgeHover);

        if (mControlContainer != null) {
            mControlContainer.setZenGenericMotionCallback(this::onToolbarGenericMotionEvent);
        }

        mSideUiCoordinator.addObserver(this);
        mBrowserControlsManager.addObserver(this);
        mLastToolbarShownForSideUi = mBrowserControlsManager.getContentOffset() > 0;

        mTabObserver =
                new ActivityTabTabObserver(activityTabProvider, /* shouldTrigger= */ true) {
                    @Override
                    protected void onObservingDifferentTab(@Nullable Tab tab) {
                        updateToolbarAutoHideState(tab);
                    }

                    @Override
                    public void onShown(Tab tab, @TabSelectionType int type) {
                        updateToolbarAutoHideState(tab);
                    }

                    @Override
                    public void onContentChanged(Tab tab) {
                        updateToolbarAutoHideState(tab);
                    }

                    @Override
                    public void onUrlUpdated(Tab tab) {
                        updateToolbarAutoHideState(tab);
                    }

                    @Override
                    public void onPageLoadStarted(Tab tab, GURL url) {
                        updateToolbarAutoHideState(tab);
                    }

                    @Override
                    public void onPageLoadFinished(Tab tab, GURL url) {
                        updateToolbarAutoHideState(tab);
                    }
                };

        ContextUtils.getAppSharedPreferences()
                .registerOnSharedPreferenceChangeListener(mPrefsListener);

        updateToolbarAutoHideState(activityTabProvider.get());
        updateEdgeTriggerVisibility();
    }

    public void destroy() {
        if (mIsDestroyed) return;
        mIsDestroyed = true;

        mHandler.removeCallbacksAndMessages(null);
        releaseTopHoverToken();
        mBrowserVisibilityDelegate.setCompactAutoHideToolbar(false);

        if (mControlContainer != null) {
            mControlContainer.setZenGenericMotionCallback(null);
        }

        ContextUtils.getAppSharedPreferences()
                .unregisterOnSharedPreferenceChangeListener(mPrefsListener);
        mSideUiCoordinator.removeObserver(this);
        mBrowserControlsManager.removeObserver(this);
        mTabObserver.destroy();

        mEdgeTriggerParent.removeView(mLeftEdgeTrigger);
        mEdgeTriggerParent.removeView(mTopEdgeTrigger);
    }

    private static View createEdgeTriggerView(Activity activity) {
        View view = new View(activity);
        view.setId(View.generateViewId());
        view.setBackgroundColor(Color.TRANSPARENT);
        view.setClickable(false);
        view.setFocusable(false);
        view.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        view.setVisibility(View.GONE);
        return view;
    }

    private static boolean isSupportedPointer(MotionEvent event) {
        return event.isFromSource(InputDevice.SOURCE_MOUSE)
                || event.isFromSource(InputDevice.SOURCE_TOUCHPAD)
                || event.isFromSource(InputDevice.SOURCE_STYLUS);
    }

    private boolean onLeftEdgeHover(View view, MotionEvent event) {
        if (mIsDestroyed || !isSupportedPointer(event)) return false;
        int action = event.getActionMasked();
        if (action == MotionEvent.ACTION_HOVER_ENTER || action == MotionEvent.ACTION_HOVER_MOVE) {
            if (!mHandler.hasCallbacks(mShowSidebarRunnable)) {
                mHandler.postDelayed(mShowSidebarRunnable, EDGE_HOVER_SHOW_DELAY_MS);
            }
            return true;
        } else if (action == MotionEvent.ACTION_HOVER_EXIT) {
            mHandler.removeCallbacks(mShowSidebarRunnable);
            return true;
        }
        return false;
    }

    private boolean onTopEdgeHover(View view, MotionEvent event) {
        if (mIsDestroyed || !isSupportedPointer(event)) return false;
        int action = event.getActionMasked();
        if (action == MotionEvent.ACTION_HOVER_ENTER || action == MotionEvent.ACTION_HOVER_MOVE) {
            mHandler.removeCallbacks(mHideToolbarRunnable);
            if (!mHandler.hasCallbacks(mShowToolbarRunnable)) {
                mHandler.postDelayed(mShowToolbarRunnable, EDGE_HOVER_SHOW_DELAY_MS);
            }
            return true;
        } else if (action == MotionEvent.ACTION_HOVER_EXIT) {
            mHandler.removeCallbacks(mShowToolbarRunnable);
            return true;
        }
        return false;
    }

    private void onToolbarGenericMotionEvent(MotionEvent event) {
        if (mIsDestroyed || !mIsAutoHideToolbarEligible || !isSupportedPointer(event)) return;
        if (mTopHoverToken == TokenHolder.INVALID_TOKEN) return;

        int action = event.getActionMasked();
        if (action == MotionEvent.ACTION_HOVER_ENTER || action == MotionEvent.ACTION_HOVER_MOVE) {
            mHandler.removeCallbacks(mHideToolbarRunnable);
        } else if (action == MotionEvent.ACTION_HOVER_EXIT) {
            if (mControlContainer != null
                    && containsRawPoint(mControlContainer, event.getRawX(), event.getRawY())) {
                scheduleHideToolbar(TOOLBAR_HOVER_FALLBACK_HIDE_DELAY_MS);
            } else {
                scheduleHideToolbar(TOOLBAR_HOVER_HIDE_DELAY_MS);
            }
        }
    }

    private void scheduleHideToolbar(long delayMs) {
        mHandler.removeCallbacks(mHideToolbarRunnable);
        mHandler.postDelayed(mHideToolbarRunnable, delayMs);
    }

    private void releaseTopHoverToken() {
        if (mTopHoverToken != TokenHolder.INVALID_TOKEN) {
            int token = mTopHoverToken;
            mTopHoverToken = TokenHolder.INVALID_TOKEN;
            mBrowserVisibilityDelegate.releasePersistentShowingToken(token);
        }
        updateEdgeTriggerVisibility();
    }

    private boolean containsRawPoint(View view, float rawX, float rawY) {
        view.getLocationOnScreen(mTempLocation);
        return rawX >= mTempLocation[0]
                && rawX < mTempLocation[0] + view.getWidth()
                && rawY >= mTempLocation[1]
                && rawY < mTempLocation[1] + view.getHeight();
    }

    private void updateToolbarAutoHideState(@Nullable Tab tab) {
        if (mIsDestroyed) return;
        boolean shouldHide =
                VerticalTabUtils.shouldAutoHideToolbar(mActivity) && canAutoHideToolbarForTab(tab);
        mIsAutoHideToolbarEligible = shouldHide;
        if (!shouldHide) {
            mHandler.removeCallbacks(mShowToolbarRunnable);
            mHandler.removeCallbacks(mHideToolbarRunnable);
            releaseTopHoverToken();
        }
        mBrowserVisibilityDelegate.setCompactAutoHideToolbar(shouldHide);
        updateEdgeTriggerVisibility();
    }

    private static boolean canAutoHideToolbarForTab(@Nullable Tab tab) {
        if (tab == null || tab.isNativePage() || tab.isShowingErrorPage()) {
            return false;
        }
        return !UrlUtilities.isChromeScheme(tab.getUrl());
    }

    private void updateEdgeTriggerVisibility() {
        if (mIsDestroyed) return;

        boolean sidebarRendered = mSideUiCoordinator.isSideUiShowing(SideUiId.VERTICAL_TABS);
        boolean showLeftEdge =
                VerticalTabUtils.shouldAutoHideSidebar(mActivity) && !sidebarRendered;
        int leftVis = showLeftEdge ? View.VISIBLE : View.GONE;
        if (mLeftEdgeTrigger.getVisibility() != leftVis) {
            mLeftEdgeTrigger.setVisibility(leftVis);
            if (!showLeftEdge) {
                mHandler.removeCallbacks(mShowSidebarRunnable);
            }
        }

        boolean toolbarHidden =
                mIsAutoHideToolbarEligible
                        && mBrowserControlsManager.getContentOffset() <= 0
                        && mTopHoverToken == TokenHolder.INVALID_TOKEN;
        int topVis = toolbarHidden ? View.VISIBLE : View.GONE;
        if (mTopEdgeTrigger.getVisibility() != topVis) {
            mTopEdgeTrigger.setVisibility(topVis);
            if (!toolbarHidden) {
                mHandler.removeCallbacks(mShowToolbarRunnable);
            }
        }
    }

    // SideUiObserver implementation:

    @Override
    public void onSideUiSpecsChangeStarted(SideUiSpecs sideUiSpecs, UiUpdateRequest request) {}

    @Override
    public void onSideUiSpecsChangeCompleted(SideUiSpecs sideUiSpecs, UiUpdateRequest request) {
        updateEdgeTriggerVisibility();
    }

    // BrowserControlsStateProvider.Observer implementation:

    @Override
    public void onControlsOffsetChanged(
            int topOffset,
            int topControlsMinHeightOffset,
            boolean topControlsMinHeightChanged,
            int bottomOffset,
            int bottomControlsMinHeightOffset,
            boolean bottomControlsMinHeightChanged,
            boolean requestNewFrame,
            boolean isVisibilityForced) {
        updateEdgeTriggerVisibility();

        int contentOffset = mBrowserControlsManager.getContentOffset();
        int topControlsHeight = mBrowserControlsManager.getTopControlsHeight();
        if (contentOffset <= 0 || contentOffset >= topControlsHeight) {
            boolean toolbarShown = contentOffset > 0;
            if (toolbarShown != mLastToolbarShownForSideUi) {
                mLastToolbarShownForSideUi = toolbarShown;
                if (VerticalTabUtils.shouldAutoHideToolbar(mActivity)
                        && mSideUiCoordinator.isSideUiShowing(SideUiId.VERTICAL_TABS)) {
                    mHandler.removeCallbacks(mSyncSideUiTopMarginRunnable);
                    mHandler.post(mSyncSideUiTopMarginRunnable);
                }
            }
        }
    }

    @Override
    public void onAndroidControlsVisibilityChanged(int visibility) {
        updateEdgeTriggerVisibility();
    }
}
