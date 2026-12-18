#!/usr/bin/env bash
set -euo pipefail

ROOT=/home/soyuz/competitive
MODE=run
EMBED_ACL=false
TIME_LIMIT=
mode_given=false
usage() {
    echo "Usage: b [-a] [-t | seconds] [run|build|translate|term]" >&2
    exit 2
}
for argument in "$@"; do
    if [[ "$argument" == "-a" ]]; then
        EMBED_ACL=true
    elif [[ "$argument" == "-t" ]]; then
        [[ -z "$TIME_LIMIT" ]] || usage
        TIME_LIMIT=2
    elif [[ "$argument" =~ ^[0-9]{1,9}(\.[0-9]{1,6})?$ && "$argument" =~ [1-9] ]]; then
        [[ -z "$TIME_LIMIT" ]] || usage
        TIME_LIMIT=$argument
    elif [[ "$argument" =~ ^(run|build|translate|term)$ ]] && ! $mode_given; then
        MODE=$argument
        mode_given=true
    else
        usage
    fi
done
cd "$ROOT"

spinner_pid=""
case_dir=$(mktemp -d)

cleanup_spinner() {
    if [[ -n "$spinner_pid" ]]; then
        kill "$spinner_pid" 2>/dev/null || true
        wait "$spinner_pid" 2>/dev/null || true
        spinner_pid=""
    fi
}

cleanup() {
    cleanup_spinner
    rm -f -- "$ROOT/a.out"
    rm -rf -- "$case_dir"
}

trap cleanup EXIT

if [[ ! -s copier.txt ]]; then
    clipboard_file=$(mktemp)
    if powershell.exe -NoProfile -NonInteractive -Command \
        '[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false);[Console]::Write((Get-Clipboard -Raw -Format Text))' \
        >"$clipboard_file" 2>/dev/null; then
        cp -- "$clipboard_file" copier.txt
    else
        echo "b: clipboard does not contain text; keeping copier.txt empty." >&2
    fi
    rm -f -- "$clipboard_file"
fi

sleep 0.1
python3 sh/copier.py copier.txt in.txt expected_out.txt --case-dir "$case_dir"
record_verdict() {
    if [[ -n ${ECPP_RECORD_VERDICT:-} ]]; then
        printf '%s' "$1" > "$ECPP_RECORD_VERDICT"
    fi
}
if ! python3 sh/ecpp.py --judge preamble.ecpp main.ecpp main.cpp >/dev/null; then
    printf '[CE]\n' > out.txt
    record_verdict '[CE]'
    printf '[CE]\n' >&2
    exit 1
fi

if [[ "$MODE" == "translate" ]]; then
    exit 0
fi

link_flags=()
if grep -q 'gmpxx.h' main.cpp; then
    link_flags=(-lgmpxx -lgmp)
fi

printf "Compiling"
(
    while true; do
        for spaces in "" " " "  "; do
            printf "\r                              \r"
            printf "\rCompiling%s." "$spaces"
            sleep 0.2
        done
    done
) &
spinner_pid=$!

set +e
g++ -std=gnu++23 -O2 -I "$ROOT/ac-library" main.cpp "${link_flags[@]}" -o a.out
compile_status=$?
set -e
cleanup_spinner

if [[ $compile_status -ne 0 ]]; then
    printf '[CE]\n' > out.txt
    record_verdict '[CE]'
    printf "\rCompile failed.          \n[CE]\n"
    exit "$compile_status"
fi

printf "\rCompiled successfully.    \n"

run_solution() {
    local status=0
    local limit=${TIME_LIMIT:-2}
    ECPP_TIME_LIMIT="$limit" ./a.out || status=$?
    if [[ "$status" -eq 124 ]]; then
        printf '[TLE] Time limit: %s s per testcase\n' "$limit" >&2
        record_verdict '[TLE] x 1'
    elif [[ "$status" -ne 0 ]]; then
        record_verdict '[RE] x 1'
    fi
    return "$status"
}

if [[ "$MODE" == "build" ]]; then
    exit 0
fi

if [[ "$MODE" == "term" ]]; then
    echo "moving on to execution"
    sleep 0.2
    echo "======================="
    run_solution
    exit 0
fi

if [[ "$MODE" != "run" ]]; then
    echo "Usage: b [-a] [run|build|translate|term]" >&2
    exit 2
fi

echo "moving on to execution"
sleep 0.2
echo "======================="

: > out.txt
if [[ -f judge.py ]]; then
    if python3 judge.py --run "${TIME_LIMIT:-2}" --cases "$case_dir"; then
        copy_args=()
        if $EMBED_ACL; then copy_args+=(-a); fi
        if [[ -n "$TIME_LIMIT" ]]; then copy_args+=("$TIME_LIMIT"); fi
        "$ROOT/sh/cp.sh" "${copy_args[@]}"
    else
        judge_status=$?
        if [[ "$judge_status" -ne 1 || -n "$TIME_LIMIT" ]]; then
            exit "$judge_status"
        fi
    fi
else
    run_solution < in.txt > out.txt
fi
