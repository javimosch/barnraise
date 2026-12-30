#!/usr/bin/env bash
# Builds ./barnraise: machin 0.146.0+ and a C compiler.
set -euo pipefail
cd "$(dirname "$0")"
MACHIN="${MACHIN:-machin}"
have="$("$MACHIN" guide | sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' | sed -n 1p)"
# older machin does not copy strings returned by C
if [ "$(printf '%s\n0.146.0\n' "$have" | sort -V | sed -n 1p)" != "0.146.0" ]; then
  echo "error: machin 0.146.0 or later is required (found ${have:-unknown})" >&2; exit 1
fi
"$MACHIN" encode src/errors.src src/proc.src src/formats.src src/gh.src src/state.src src/trust.src src/markdown.src src/leaks.src src/standing.src src/claimstate.src src/history.src src/post.src src/fetch.src src/requests.src src/claims.src src/submit.src src/guide.src src/install.src src/doctor.src src/main.src > barnraise.mfl
# --safe: barnraise parses text from strangers, so check bounds, division and
# overflow instead of reading past the end
"$MACHIN" build barnraise.mfl --safe --cflags "-I$PWD/src" -o barnraise
echo "built ./barnraise" >&2
