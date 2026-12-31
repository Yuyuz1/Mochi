#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
out="$PWD/.build/apple-v11"
project="$PWD/apple/Mochi.xcodeproj"
version=1.2.0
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

# Build a distribution-neutral archive for the owner's local signing tool.
# Use a fresh staging directory so an older archive can never add stale files.
package_ipa() (
    local app="$1" archive="$2" stage signature
    test ! -e "$app/embedded.mobileprovision"
    test ! -e "$app/_CodeSignature"
    test "$(lipo -archs "$app/Mochi")" = arm64
    test "$(/usr/libexec/PlistBuddy -c 'Print :DTPlatformName' "$app/Info.plist")" = iphoneos
    xcrun vtool -show-build "$app/Mochi"
    # Some linkers emit an ad hoc code directory even when Xcode signing is off.
    if signature=$(LC_ALL=C codesign -dvv "$app/Mochi" 2>&1); then
        grep -qx 'Signature=adhoc' <<< "$signature"
        if grep -E '^(Authority|TeamIdentifier)=' <<< "$signature" | grep -vqx 'TeamIdentifier=not set'; then
            echo "Unexpected signing identity in device build." >&2
            exit 1
        fi
    else
        grep -q 'not signed at all' <<< "$signature"
    fi
    stage=$(mktemp -d "$out/ipa.XXXXXX")
    trap 'rm -rf -- "$stage"' EXIT
    mkdir "$stage/Payload"
    ditto --norsrc --noextattr --noacl "$app" "$stage/Payload/Mochi.app"
    (cd "$stage" && /usr/bin/zip -qryX Mochi.ipa Payload)
    mv "$stage/Mochi.ipa" "$archive"
)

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
    if [[ "$platform" = iOS-Unsigned ]]; then
        archive="$out/dist/Mochi-v$version-$platform.ipa"
        package_ipa "$app" "$archive"
    else
        ditto -c -k --keepParent --sequesterRsrc "$app" "$archive"
    fi
    unzip -tq "$archive"
    shasum -a 256 "$archive"
}

build_app Mochi-macOS macOS 'generic/platform=macOS' CODE_SIGN_IDENTITY=- 'ARCHS=arm64 x86_64'
build_app Mochi-iOS iOS-Unsigned 'generic/platform=iOS' -sdk iphoneos ARCHS=arm64 CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO
build_app Mochi-iOS iOS-Simulator 'generic/platform=iOS Simulator' CODE_SIGNING_ALLOWED=NO
