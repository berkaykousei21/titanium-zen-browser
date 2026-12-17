#!/bin/bash
set -uo pipefail

source common.sh
set_keys
install_deps || exit 1
sudo dpkg --add-architecture i386
sudo apt-get update
sudo apt-get install -y libgcc-s1:i386 || exit 1

fetch_chromium || exit 1
sync_chromium || exit 1
./build/install-build-deps.sh --no-prompt || exit 1

source "$SCRIPT_DIR/patch.sh" || exit 1
cp "$SCRIPT_DIR/args.gn" out/Default/args.gn

if [ "${USE_CCACHE:-1}" = "1" ]; then
    export CCACHE_DIR="${CCACHE_DIR:-$HOME/.ccache}"
    mkdir -p "$CCACHE_DIR" "$HOME/.config/ccache"
    cat > "$HOME/.config/ccache/ccache.conf" <<EOF
max_size = 5.0G
compression = true
compression_level = 6
hash_dir = false
base_dir = $PWD
sloppiness = time_macros,include_file_mtime,include_file_ctime,pch_defines
EOF
    echo 'cc_wrapper = "ccache"' >> out/Default/args.gn
    ccache -z || true
fi

gn gen out/Default || exit 1
mkdir -p out/tmp out/release

set +e
timeout "${BUILD_TIMEOUT_MINUTES:-250}m" autoninja -C out/Default chrome_public_apk
build_rc=$?
set -e

if [ "${USE_CCACHE:-1}" = "1" ]; then
    ccache -s || true
fi

if [ "$build_rc" -eq 124 ]; then
    echo "Build reached stage timeout (${BUILD_TIMEOUT_MINUTES:-250}m). Exiting with code 124 so ccache can be saved and the next stage can resume."
    exit 124
elif [ "$build_rc" -ne 0 ]; then
    echo "Build failed with exit code $build_rc."
    exit "$build_rc"
fi

APK_IN=$(find out/Default/apks -name 'Chrome*.apk' | head -n 1)
if [ -z "$APK_IN" ]; then
    echo "Could not find built APK under out/Default/apks."
    exit 1
fi
mv "$APK_IN" "out/tmp/TitaniumZen-$VERSION-arm64-v8a.apk"

export PATH="$PWD/third_party/jdk/current/bin/:$PATH"
export ANDROID_HOME="$PWD/third_party/android_sdk/public"
sign_apk "out/tmp/TitaniumZen-$VERSION-arm64-v8a.apk" "out/release/TitaniumZen-$VERSION-arm64-v8a.apk"
rm -rf "$SCRIPT_DIR/keys"
echo "Signed APK ready: out/release/TitaniumZen-$VERSION-arm64-v8a.apk"
