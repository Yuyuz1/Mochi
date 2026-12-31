#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
out="$PWD/.build/apple-v11"
project="$PWD/apple/Mochi.xcodeproj"
version=1.1.2
if [[ -f VERSION ]] && [[ "$(tr -d '[:space:]' < VERSION)" != "$version" ]]; then
    echo "VERSION and Apple release version differ." >&2
    exit 1
fi
mkdir -p "$out/products" "$out/dist"
test "$(uname -s)" = Darwin || { echo "This build requires macOS and Xcode." >&2; exit 1; }
xcodebuild -version
xcrun swiftc -target "$(uname -m)-apple-macosx13.0" -swift-version 5 -parse-as-library -DPROTOCOL_TESTS \
    apple/Sources/{Protocol,BluetoothProtocol,PanelAPI,Spectrum}.swift \
    apple/Tests/ProtocolTests.swift -o "$out/protocol-tests"
if [[ -f tools/preview.py && -f mochi_plus/controller.h ]]; then
    python3 apple/Tests/preview_test.py "$out/protocol-tests"
else
    "$out/protocol-tests"
fi

build_app() {
    local scheme="$1" platform="$2" destination="$3"
    shift 3
    local output="$out/products/$platform"
    # A regular Xcode build can retain absolute object and Swift module
    # paths in its debug map. Strip them before Xcode signs the app.
    xcodebuild -project "$project" -scheme "$scheme" -configuration Release \
        -destination "$destination" -derivedDataPath "$out/DerivedData/$platform" \
        GCC_GENERATE_DEBUGGING_SYMBOLS=NO SWIFT_SERIALIZE_DEBUGGING_OPTIONS=NO DEBUG_INFORMATION_FORMAT= \
        DEPLOYMENT_LOCATION=NO DEPLOYMENT_POSTPROCESSING=YES SET_OWNER_GROUP=NO \
        STRIP_INSTALLED_PRODUCT=YES STRIP_STYLE=all COPY_PHASE_STRIP=YES \
        CONFIGURATION_BUILD_DIR="$output" ONLY_ACTIVE_ARCH=NO "$@" build
    local app="$output/Mochi.app"
    local plist="$app/Info.plist"
    if [[ "$platform" = macOS ]]; then
        plist="$app/Contents/Info.plist"
        lipo "$app/Contents/MacOS/Mochi" -verify_arch arm64 x86_64
        codesign --verify --strict --verbose=2 "$app"
    fi
    test "$(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "$plist")" = "$version"
    local archive="$out/dist/Mochi-v$version-$platform.zip"
    ditto -c -k --keepParent --sequesterRsrc "$app" "$archive"
    unzip -tq "$archive"
    shasum -a 256 "$archive"
}

build_app Mochi-macOS macOS 'generic/platform=macOS' CODE_SIGN_IDENTITY=- 'ARCHS=arm64 x86_64'
build_app Mochi-iOS iOS-Simulator 'generic/platform=iOS Simulator' CODE_SIGNING_ALLOWED=NO
