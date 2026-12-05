#!/usr/bin/env bash
set -euo pipefail
feed="$1"
patch_file="$(realpath "$2")"
if git -C "$feed" apply --reverse --check "$patch_file" 2>/dev/null; then
    echo "Already applied: $patch_file"
elif git -C "$feed" apply --check "$patch_file"; then
    git -C "$feed" apply "$patch_file"
else
    echo "Required patch conflicts: $patch_file ($feed)" >&2
    exit 1
fi
