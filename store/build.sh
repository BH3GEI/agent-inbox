#!/bin/sh
# Assemble store/content (what goes into the lpk) from ../content, the pinned Python packages and the pinned
# Alpine packages. Run by `lzc-cli project build` (see lzc-build.yml); it only copies and checks files.
set -eu
cd "$(dirname "$0")"
ROOT=..
[ -f "$ROOT/content/vendor/.pinned-1" ] || sh "$ROOT/fetch-vendor.sh"
ls "$ROOT"/vendor-src/apk/*.apk >/dev/null 2>&1 || sh "$ROOT/fetch-apk.sh"
(cd "$ROOT/vendor-src/apk" && shasum -a 256 -c --quiet "$OLDPWD/apk.sha256") || { echo "Alpine packages do not match store/apk.sha256" >&2; exit 1; }
rm -rf content && mkdir -p content/apk
cp "$ROOT"/content/*.py content/
cp -R "$ROOT/content/web" "$ROOT/content/vendor" content/
rm -f content/vendor/.pinned-1
cp start.sh content/start.sh
for f in $(sed -n 's/^[0-9a-f]*  //p' apk.sha256); do cp "$ROOT/vendor-src/apk/$f" content/apk/; done
find content -name __pycache__ -type d -prune -exec rm -rf {} +
find content -name '.DS_Store' -delete
