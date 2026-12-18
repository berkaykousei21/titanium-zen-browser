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
./build/install-build-deps.sh --no-prompt --android --no-chromeos-fonts --no-arm --no-nacl --no-syms --no-backwards-compatible || exit 1
sudo apt-get clean || true
sudo rm -rf /var/lib/apt/lists/* || true

source "$SCRIPT_DIR/patch.sh" || exit 1
cp "$SCRIPT_DIR/args.gn" out/Default/args.gn

if [ "${USE_CCACHE:-1}" = "1" ]; then
    export CCACHE_DIR="${CCACHE_DIR:-$HOME/.ccache}"
    mkdir -p "$CCACHE_DIR"
    export CCACHE_CONFIGPATH="$CCACHE_DIR/ccache.conf"
    cat > "$CCACHE_CONFIGPATH" <<EOF
max_size = 6.0G
compression = true
compression_level = 6
hash_dir = false
base_dir = $PWD
compiler_check = string:chromium-$VERSION
sloppiness = time_macros,include_file_mtime,include_file_ctime,pch_defines
EOF
    echo 'cc_wrapper = "ccache"' >> out/Default/args.gn
    ccache -z || true
fi

gn gen out/Default || exit 1
mkdir -p out/tmp out/release
df -h

STAGE_MINUTES="${BUILD_TIMEOUT_MINUTES:-290}"
STAGE_START_TS=$(date +%s)
set +e
timeout --signal=TERM --kill-after=90s "${STAGE_MINUTES}m" autoninja -C out/Default chrome_public_apk
build_rc=$?
set -e
STAGE_ELAPSED=$(( $(date +%s) - STAGE_START_TS ))

if [ "${USE_CCACHE:-1}" = "1" ]; then
    ccache -s || true
fi
df -h

if [ "$build_rc" -eq 124 ] || { [ "$STAGE_ELAPSED" -ge $(( STAGE_MINUTES * 60 - 30 )) ] && [ "$build_rc" -ne 0 ]; }; then
    echo "Build reached stage timeout (${STAGE_MINUTES}m, elapsed=${STAGE_ELAPSED}s, raw_rc=${build_rc}). Exiting with code 124 so ccache is saved and the next stage resumes."
    exit 124
elif [ "$build_rc" -ne 0 ]; then
    echo "Build failed with exit code $build_rc (elapsed=${STAGE_ELAPSED}s)."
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
