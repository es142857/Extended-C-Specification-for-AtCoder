#!/usr/bin/env bash
set -euo pipefail

if (( $# > 1 )) || [[ ${1-} == -* ]]; then
    echo 'Usage: push ["commit message"]' >&2
    exit 2
fi

repo=${ECPP_REPO:-$(git rev-parse --show-toplevel)}
live=$(realpath -e -- "${ECPP_WORKSPACE:-$HOME/competitive}")
message=${1:-Update Extended C++ workspace}
cd "$repo"

if ! git diff --quiet || ! git diff --cached --quiet; then
    echo 'push: the Git checkout has tracked changes. Resolve them before syncing.' >&2
    exit 1
fi

tracked=$(git ls-files -- competitive/)
paths=()
while IFS= read -r path; do
    case "$path" in
        */__pycache__/*|*.pyc|competitive/copier.txt|competitive/in.txt|competitive/out.txt|competitive/expected_out.txt)
            continue ;;
    esac
    source_path="$live/${path#competitive/}"
    [[ -f "$source_path" ]] || continue
    if [[ $(realpath -e -- "$source_path") != "$source_path" ]]; then
        echo "push: skipping linked file $path" >&2
        continue
    fi
    paths+=("$path")
done <<< "$tracked"

for path in "${paths[@]}"; do
    source_path="$live/${path#competitive/}"
    if ! cmp -s -- "$source_path" "$path"; then
        /usr/bin/cp -- "$source_path" "$path"
    fi
done

if (( ${#paths[@]} == 0 )) || git diff --quiet -- "${paths[@]}"; then
    echo 'No changes to commit.'
else
    git commit --only -m "$message" -- "${paths[@]}"
fi

# Reuse the GitHub CLI login without changing Git's credential configuration.
if command -v gh >/dev/null; then
    exec git -c credential.helper= -c 'credential.helper=!gh auth git-credential' push
fi
exec git push
clear