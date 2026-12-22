#!/usr/bin/env bash
# Install the official webOS ARM cross-toolchain and ares-package on Linux ARM64.
# Pinned release assets: webosbrew/native-toolchain webos-d7ed7ee.6 and ares-cli-rs v0.7.0.
set -euo pipefail

HOST="$(uname -s)-$(uname -m)"
if [ "$HOST" != "Linux-aarch64" ]; then
    echo "error: expected Linux-aarch64 GitHub runner, got $HOST" >&2
    exit 1
fi

SDK="${WEBOS_SDK:-$HOME/webos-sdk}"
TOOLCHAIN="arm-webos-linux-gnueabi_sdk-buildroot"
ARES="ares-cli-rs-v0.7.0-linux-aarch64"
TOOLCHAIN_URL="https://github.com/webosbrew/native-toolchain/releases/download/webos-d7ed7ee.6/${TOOLCHAIN}_linux-aarch64.tar.bz2"
ARES_URL="https://github.com/webosbrew/ares-cli-rs/releases/download/v0.7.0/${ARES}.tar.gz"
ARES_SHA256="dd35c60939c0024a26eeb1268c13a6c539fd129c293080ebc2901bb29346fd99"

mkdir -p "$SDK/bin"

if [ ! -f "$SDK/$TOOLCHAIN/environment-setup" ]; then
    archive="$SDK/$TOOLCHAIN.tar.bz2"
    echo "== Downloading official webOS Linux ARM64 toolchain"
    curl -fL --retry 3 --retry-delay 2 "$TOOLCHAIN_URL" -o "$archive"
    tar -xjf "$archive" -C "$SDK"
    test -x "$SDK/$TOOLCHAIN/relocate-sdk.sh"
    (cd "$SDK/$TOOLCHAIN" && ./relocate-sdk.sh)
    test -f "$SDK/$TOOLCHAIN/environment-setup"
    rm -f "$archive"
fi

if [ ! -x "$SDK/bin/$ARES/ares-package" ]; then
    archive="$SDK/$ARES.tar.gz"
    echo "== Downloading ares-cli-rs v0.7.0 for Linux ARM64"
    curl -fL --retry 3 --retry-delay 2 "$ARES_URL" -o "$archive"
    printf '%s  %s\n' "$ARES_SHA256" "$archive" | sha256sum -c -
    tar -xzf "$archive" -C "$SDK/bin"
    rm -f "$archive"
fi

test -x "$SDK/bin/$ARES/ares-package"
"$SDK/bin/$ARES/ares-package" --help >/dev/null
echo "webOS Linux ARM64 SDK ready at $SDK"
