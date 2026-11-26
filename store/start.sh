#!/bin/sh
# Python and its libraries ship inside the package (content/apk: signed Alpine packages); nothing is downloaded at run time.
if ! command -v python3 >/dev/null; then
  apk add -q --no-network --no-cache /lzcapp/pkg/content/apk/*.apk || { echo "cannot install the bundled packages" >&2; exit 1; }
fi
export VAR=/lzcapp/var WORK=/work PORT=3000
exec python3 -u /lzcapp/pkg/content/app.py
