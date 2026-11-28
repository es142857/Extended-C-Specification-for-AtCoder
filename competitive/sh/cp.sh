#!/usr/bin/env bash
set -euo pipefail

ROOT=/home/soyuz/competitive
cd "$ROOT"
TEMPORARY="$ROOT/main_temporary.cpp"
trap 'rm -f -- "$TEMPORARY"' EXIT
acl_args=(--acl-include)
if [[ $# -gt 0 && ( $# -ne 1 || "$1" != "-a" ) ]]; then
    for argument in "$@"; do
        if [[ "$argument" != "-a" && "$argument" != "-t" && ! "$argument" =~ ^[0-9]+(\.[0-9]+)?$ ]]; then
            echo "Usage: cp [-a] [-t | seconds]" >&2
            exit 2
        fi
    done
    trap - EXIT
    exec "$ROOT/sh/bo.sh" "$@"
elif [[ ${1:-} == "-a" ]]; then
    acl_args=()
fi
python3 sh/ecpp.py --submit "${acl_args[@]}" preamble.ecpp main.ecpp "$TEMPORARY" >/dev/null
clip.exe < "$TEMPORARY"
echo "Generated and copied submission C++ to the clipboard."
