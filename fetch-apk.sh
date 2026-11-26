#!/bin/sh
# Download the Alpine packages listed in store/apk.sha256 (python3, ffmpeg for video thumbnails, tzdata and everything
# they depend on, for Alpine 3.20 x86_64, the release of the Lazycat base image) into vendor-src/apk.
# The container installs them from the package itself and never downloads anything at run time; apk verifies each
# file's signature against the keys that ship with the image, and store/build.sh checks every SHA256.
# Needs docker once (any machine; it only downloads).
set -eu
cd "$(dirname "$0")"
ALPINE=3.20.3
mkdir -p vendor-src/apk
SPECS=$(sed -n 's/^[0-9a-f]*  \(.*\)\.apk$/\1/p' store/apk.sha256 | sed 's/^\(.*\)-\([^-]*-r[0-9]*\)$/\1=\2/')
docker run --rm --platform linux/amd64 -v "$PWD/vendor-src/apk:/out" alpine:$ALPINE sh -c "apk update -q; apk fetch -q -o /out $SPECS"
(cd vendor-src/apk && shasum -a 256 -c ../../store/apk.sha256)
