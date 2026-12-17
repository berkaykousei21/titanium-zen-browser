export SCRIPT_DIR=$(realpath $(dirname $0))
export VERSION=$(git -C vanadium describe --tags | grep -m1 -o '^[0-9]\+\(\.[0-9]\+\)\{3\}')
export CHROMIUM_SOURCE=https://chromium.googlesource.com/chromium/src.git # https://github.com/chromium/chromium.git
export DEBIAN_FRONTEND=noninteractive

replace() {
    export org=$2 new=$3
    find $1 -type f -exec sed -i 's@'$org'@'$new'@g' {} \;
}

install_deps() {
    sudo apt-get update
    sudo apt-get install -y sudo lsb-release file nano git curl python3 python3-pillow imagemagick librsvg2-bin ccache $@
}

fetch_chromium() {
    git clone --depth 1 https://chromium.googlesource.com/chromium/tools/depot_tools.git
    export PATH="$PWD/depot_tools:$PATH"
    mkdir -p chromium/src/out/Default; cd chromium/src
    git init
    git remote add origin $CHROMIUM_SOURCE
    git fetch --depth 1 $CHROMIUM_SOURCE +refs/tags/$VERSION:chromium_$VERSION
    git checkout $VERSION
    cp $SCRIPT_DIR/.gclient ../.gclient

    # https://grapheneos.org/build#browser-and-webview
    rm -rf $SCRIPT_DIR/vanadium/patches/*trichrome-{apk-build-targets,browser-apk-targets}.patch
    rm -rf $SCRIPT_DIR/vanadium/patches/*{detailed,supported}-language*.patch
    rm -rf $SCRIPT_DIR/vanadium/patches/*javascript-optimizer-{site-setting,settings-UI}.patch
    rm -rf $SCRIPT_DIR/vanadium/patches/*component-updates.patch
    rm -rf $SCRIPT_DIR/vanadium/patches/*{pdf,PDF,for-content-public,toolbar-button,configs-from-config-app,config-app-parsing,new-tab-card,predictive-back}*.patch
    # Re-enable native local-only NTP wallpaper & customization (remote Google collections remain blocked by 0307-0310)
    rm -rf $SCRIPT_DIR/vanadium/patches/0292-Disable-new-tab-appearance-customization-feature-by-.patch
    rm -rf $SCRIPT_DIR/vanadium/patches/0296-config-Disable-new-tab-appearance-customization-feat.patch
    # Tab S9 FE+ (Exynos 1380) RAM & CPU optimizations while keeping full cross-site Site Isolation (0133)
    rm -rf $SCRIPT_DIR/vanadium/patches/0134-Enable-strict-origin-isolation-by-default.patch
    rm -rf $SCRIPT_DIR/vanadium/patches/0251-Enable-origin-keyed-process-isolation-by-default.patch
    rm -rf $SCRIPT_DIR/vanadium/patches/0129-enable-memory-tagging-in-all-processes.patch
    rm -rf $SCRIPT_DIR/vanadium/patches/0009-enable-stack-clash-protection-for-arm64-targets.patch
    # rm -rf $SCRIPT_DIR/vanadium/patches/*crashpad*.patch
    replace "$SCRIPT_DIR/vanadium/patches" "VANADIUM" "TITANIUM"
    replace "$SCRIPT_DIR/vanadium/patches" "Vanadium" "Titanium"
    replace "$SCRIPT_DIR/vanadium/patches" "vanadium" "titanium"
    export GIT_COMMITTER_NAME="Titanium Zen Builder"
    export GIT_COMMITTER_EMAIL="builder@titaniumzen.local"
    export GIT_COMMITTER_DATE="2026-01-01T00:00:00Z"
    git config --global user.name >/dev/null 2>&1 || git config --global user.name "Titanium Zen Builder"
    git config --global user.email >/dev/null 2>&1 || git config --global user.email "builder@titaniumzen.local"
    git am --whitespace=nowarn --keep-non-patch $SCRIPT_DIR/vanadium/patches/*.patch
}

sync_chromium() {
    gclient sync -D --no-history --nohooks
    gclient runhooks
}

set_keys() {
    mkdir -p $SCRIPT_DIR/keys
    if [ -n "${LOCAL_TEST_JKS:-}" ] && [ -n "${STORE_TEST_JKS:-}" ]; then
        echo "$LOCAL_TEST_JKS" | base64 -d > $SCRIPT_DIR/keys/local.properties
        echo "$STORE_TEST_JKS" | base64 -d > $SCRIPT_DIR/keys/test.jks
    fi
    unset LOCAL_TEST_JKS
    unset STORE_TEST_JKS
}

ensure_signing_keys() {
    mkdir -p $SCRIPT_DIR/keys
    if [ ! -f "$SCRIPT_DIR/keys/local.properties" ] || [ ! -f "$SCRIPT_DIR/keys/test.jks" ]; then
        echo "No signing secrets provided; generating ephemeral RSA release keystore for this build."
        cat > $SCRIPT_DIR/keys/local.properties <<'EOF'
keyAlias=titaniumzen
keyPassword=titaniumzen_release
storePassword=titaniumzen_release
EOF
        keytool -genkeypair -v \
            -keystore $SCRIPT_DIR/keys/test.jks \
            -alias titaniumzen \
            -keyalg RSA -keysize 4096 -validity 10000 \
            -storepass titaniumzen_release -keypass titaniumzen_release \
            -dname "CN=Titanium Zen, OU=Android, O=TitaniumZen, L=Local, ST=Local, C=TR"
    fi
}

sign_apk() {
    ensure_signing_keys
    export apksigner=$(find $ANDROID_HOME/build-tools -name apksigner | sort | tail -n 1)
    source $SCRIPT_DIR/keys/local.properties
    $apksigner sign -verbose -ks $SCRIPT_DIR/keys/test.jks --ks-pass pass:$storePassword --key-pass pass:$keyPassword --ks-key-alias $keyAlias --out $2 $1 || exit 1
}

sign_aab() {
    ensure_signing_keys
    source $SCRIPT_DIR/keys/local.properties
    jarsigner -verbose -sigalg SHA256withRSA -digestalg SHA-256 -keystore $SCRIPT_DIR/keys/test.jks -storepass $storePassword -keypass $keyPassword -signedjar $2 $1 $keyAlias || exit 1
}

version_lt() {
  [ "$1" != "$2" ] && [ "$(printf '%s\n%s\n' "$1" "$2" | sort -V | head -n1)" = "$1" ]
}
