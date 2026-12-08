#!/usr/bin/env bash
set -euo pipefail

if (( $# > 1 )) || [[ ${1-} == -* ]]; then
    echo 'Usage: push ["commit message"]' >&2
    exit 2
fi

repo=${ECPP_REPO:-$(git rev-parse --show-toplevel)}
live=$(realpath -e -- "${ECPP_WORKSPACE:-$HOME/competitive}")
message=${1:-Update Extended C++ workspace}
remote=$(git -C "$repo" remote get-url --push origin)
branch=${ECPP_BRANCH:-main}
author_name=$(git -C "$repo" config --get user.name || true)
author_email=$(git -C "$repo" config --get user.email || true)

network_git=(git)
if command -v gh >/dev/null; then
    network_git+=(-c credential.helper= -c 'credential.helper=!gh auth git-credential')
fi

scratch=$(mktemp -d /tmp/ecpp-push.XXXXXXXX)
cleanup() {
    if [[ "$scratch" == /tmp/ecpp-push.???????? && -d "$scratch" && ! -L "$scratch" ]]; then
        rm -rf -- "$scratch"
    fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

checkout="$scratch/checkout"
"${network_git[@]}" clone --quiet --depth 1 --single-branch --no-tags \
    --branch "$branch" -c core.autocrlf=false -- "$remote" "$checkout"
cd "$checkout"
git ls-files -z -- competitive/ > "$scratch/tracked"

while IFS= read -r -d '' path; do
    case "$path" in
        competitive/vscode/extended-cpp.injection.json|competitive/README-Extended-Cpp.md)
            continue ;;
        */__pycache__/*|*.pyc|competitive/copier.txt|competitive/in.txt|competitive/out.txt|competitive/expected_out.txt)
            continue ;;
    esac
    source_path="$live/${path#competitive/}"
    [[ -f "$source_path" ]] || continue
    if [[ ! -f "$path" || "$(realpath -e -- "$path")" != "$checkout/$path" ||
          "$(realpath -e -- "$source_path")" != "$source_path" ]]; then
        echo "push: skipping linked or non-regular file $path" >&2
        continue
    fi
    /usr/bin/cp -- "$source_path" "$path"
done < "$scratch/tracked"

if git diff --quiet; then
    echo 'No changes to push.'
    exit 0
fi

commit_git=(git)
if [[ -n "$author_name" ]]; then commit_git+=(-c "user.name=$author_name"); fi
if [[ -n "$author_email" ]]; then commit_git+=(-c "user.email=$author_email"); fi
"${commit_git[@]}" commit -a -m "$message"
"${network_git[@]}" push origin "HEAD:refs/heads/$branch"
