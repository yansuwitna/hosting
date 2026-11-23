#!/usr/bin/env bash
set -euo pipefail

NODE_BIN="${NODE_BIN:-/usr/bin/node}"
NPM_BIN="$(dirname "$NODE_BIN")/npm"
if [ ! -x "$NPM_BIN" ]; then
  NPM_BIN="/usr/bin/npm"
fi

if [ -f package.json ] && "$NODE_BIN" -e 'const fs=require("fs"); const p=JSON.parse(fs.readFileSync("package.json","utf8")); process.exit(p && p.scripts && p.scripts.start ? 0 : 1);' 2>/dev/null; then
  exec "$NPM_BIN" start
fi

for entry in server.js index.js app.js main.js; do
  if [ -f "$entry" ]; then
    exec "$NODE_BIN" "$entry"
  fi
done

echo "No Node.js entrypoint found (expected package.json start script, server.js, index.js, app.js, or main.js)" >&2
exit 1
