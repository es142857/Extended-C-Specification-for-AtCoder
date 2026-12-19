#!/usr/bin/env bash
set -euo pipefail

if (( $# > 1 )) || [[ ${1-} == -* ]]; then
    echo 'Usage: push ["commit message"]' >&2
    exit 2
fi

live=$(realpath -e -- "${ECPP_WORKSPACE:-$HOME/competitive}")
message=${1:-Update Extended C++ workspace}
remote=${ECPP_REMOTE:-https://github.com/es142857/Extended-C-Specification-for-AtCoder.git}
branch=${ECPP_BRANCH:-main}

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
shopt -s nullglob
source_paths=("$live/README-Extended-Cpp.md" "$live/.bashrc" "$live/judge.py" "$live/preamble.ecpp"
              "$live/vscode/extended-cpp.injection.json" "$live/.vscode/settings.json"
              "$live"/sh/*.sh "$live"/sh/*.py)
for source_path in "${source_paths[@]}"; do
    path="competitive/${source_path#"$live/"}"
    [[ -f "$source_path" ]] || continue
    destination_parent="$checkout/${path%/*}"
    if [[ "$(realpath -m -- "$destination_parent")" != "$destination_parent" ||
          "$(realpath -e -- "$source_path")" != "$source_path" ||
          -L "$path" || ( -e "$path" && ! -f "$path" ) ]]; then
        echo "push: skipping linked or non-regular file $path" >&2
        continue
    fi
    mkdir -p -- "$destination_parent"
    /usr/bin/cp -- "$source_path" "$path"
    git add -- "$path"
done

# Remove previously published contest files from the remote checkout.
git rm --ignore-unmatch -- competitive/generator.py competitive/expected_out.txt \
    competitive/copier.txt competitive/main.ecpp competitive/main.cpp competitive/out.txt competitive/in.txt
git rm -r --ignore-unmatch -- competitive/__pycache__ competitive/ac-library competitive/sh/__pycache__

if git diff --cached --quiet; then
    echo 'No changes to push.'
    exit 0
fi

git commit -m "$message"
"${network_git[@]}" push origin "HEAD:refs/heads/$branch"
