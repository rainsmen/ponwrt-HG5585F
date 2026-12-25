#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -lt 2 ]; then
    echo "Usage: $0 <feed-dir> <patch> [patch...]" >&2
    exit 1
fi

feed="$1"
shift

PATCHES=()
for p in "$@"; do
    PATCHES+=("$(realpath "$p")")
done

SANDBOXES=()
cleanup() {
    if [ "${#SANDBOXES[@]}" -gt 0 ]; then
        rm -rf "${SANDBOXES[@]}"
    fi
}
trap cleanup EXIT

mapfile -t PATHS < <(
    for p in "${PATCHES[@]}"; do
        git apply --numstat "$p" | cut -f3-
    done | awk 'NF && !seen[$0]++'
)

make_sandbox() {
    local sb rel
    sb="$(mktemp -d)"
    SANDBOXES+=("$sb")
    git init -q "$sb"
    (
        cd "$feed"
        for rel in "${PATHS[@]}"; do
            if [ -e "$rel" ] || [ -L "$rel" ]; then
                cp -a --parents "$rel" "$sb/"
            fi
        done
    )
    printf '%s\n' "$sb"
}

can_reverse_prefix() {
    local k="$1"
    local sb i
    [ "$k" -eq 0 ] && return 0
    sb="$(make_sandbox)"
    for ((i = k - 1; i >= 0; i--)); do
        if ! git -C "$sb" apply --reverse --check "${PATCHES[$i]}" >/dev/null 2>&1; then
            return 1
        fi
        if ! git -C "$sb" apply --reverse "${PATCHES[$i]}" >/dev/null 2>&1; then
            return 1
        fi
    done
    return 0
}

can_forward_suffix() {
    local k="$1"
    local n="${#PATCHES[@]}"
    local sb i
    [ "$k" -eq "$n" ] && return 0
    sb="$(make_sandbox)"
    for ((i = k; i < n; i++)); do
        if ! git -C "$sb" apply --check "${PATCHES[$i]}" >/dev/null 2>&1; then
            return 1
        fi
        if ! git -C "$sb" apply "${PATCHES[$i]}" >/dev/null 2>&1; then
            return 1
        fi
    done
    return 0
}

n="${#PATCHES[@]}"
for ((k = n; k >= 0; k--)); do
    if can_reverse_prefix "$k" && can_forward_suffix "$k"; then
        if [ "$k" -eq "$n" ]; then
            echo "Already applied: ${PATCHES[*]}"
            exit 0
        fi
        for ((i = k; i < n; i++)); do
            git -C "$feed" apply "${PATCHES[$i]}"
        done
        exit 0
    fi
done

echo "Required patch conflicts: ${PATCHES[*]} ($feed)" >&2
exit 1
