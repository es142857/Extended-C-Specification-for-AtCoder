#!/usr/bin/env bash
set -euo pipefail

ROOT=/home/soyuz/competitive
cd "$ROOT"
TEMPORARY="$ROOT/main_temporary.cpp"
trap 'rm -f -- "$TEMPORARY"' EXIT
acl_args=(--acl-include)
time_args=()
for argument in "$@"; do
    if [[ "$argument" == "-a" ]]; then
        acl_args=()
    elif [[ ${#time_args[@]} -eq 0 && "$argument" == "-t" ]]; then
        time_args=(--time-limit 2)
    elif [[ ${#time_args[@]} -eq 0 && "$argument" =~ ^[0-9]{1,9}(\.[0-9]{1,6})?$ && "$argument" =~ [1-9] ]]; then
        time_args=(--time-limit "$argument")
    else
        echo "Usage: cp [-a] [-t | seconds]" >&2
        exit 2
    fi
done
python3 sh/ecpp.py --submit "${acl_args[@]}" "${time_args[@]}" preamble.ecpp main.ecpp "$TEMPORARY" >/dev/null
clip.exe < "$TEMPORARY"
echo "Generated and copied submission C++ to the clipboard."
