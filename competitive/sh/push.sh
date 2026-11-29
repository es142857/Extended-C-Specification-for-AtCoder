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
repo=$(pwd -P)
head=$(git rev-parse --verify HEAD)

if [[ -n "$(git ls-files --unmerged)" ]]; then
    echo 'push: resolve the existing Git merge conflicts before retrying.' >&2
    exit 1
fi

scratch=$(mktemp -d)
pending=
cleanup() {
    if [[ -n "$pending" ]]; then rm -f -- "$pending"; fi
    rm -f -- "$scratch"/{checkout,base,live,merged,tracked}
    rmdir -- "$scratch"
}
trap cleanup EXIT
commit_paths=()
sync_paths=()
sync_blobs=()
sync_checkout=()
sync_live=()
conflicts=()
{
    git ls-tree -r --name-only -z "$head" -- competitive/
    git ls-files --cached -z -- competitive/
} | sort -zu > "$scratch/tracked"

# Compare each copy with the committed version. Hash through Git's filters
# so a Windows checkout and a WSL file can differ in line endings only.
while IFS= read -r -d '' path; do
    case "$path" in
        competitive/vscode/extended-cpp.injection.json|competitive/README-Extended-Cpp.md)
            continue ;;
        */__pycache__/*|*.pyc|competitive/copier.txt|competitive/in.txt|competitive/out.txt|competitive/expected_out.txt)
            continue ;;
    esac
    source_path="$live/${path#competitive/}"
    if [[ "$(realpath -m -- "$path")" != "$repo/$path" ||
          "$(realpath -m -- "$source_path")" != "$source_path" ||
          ( -e "$path" && ! -f "$path" ) ||
          ( -e "$source_path" && ! -f "$source_path" ) ]]; then
        echo "push: skipping linked or non-regular file $path" >&2
        continue
    fi

    base=$(git rev-parse --verify "$head:$path" 2>/dev/null || true)
    checkout_blob=
    live_blob=
    if [[ -f "$path" ]]; then
        checkout_blob=$(git -c core.safecrlf=false hash-object -w --path="$path" -- "$path")
    fi
    if [[ -f "$source_path" ]]; then
        live_blob=$(git -c core.safecrlf=false hash-object -w --path="$path" -- "$source_path")
    fi

    result=$checkout_blob
    if [[ "$checkout_blob" == "$base" && -n "$live_blob" ]]; then
        result=$live_blob
    elif [[ -n "$live_blob" && "$live_blob" != "$base" && "$live_blob" != "$checkout_blob" ]]; then
        if [[ -z "$base" ]]; then
            conflicts+=("$path (different newly added files)")
            continue
        fi
        if [[ -z "$checkout_blob" ]]; then
            conflicts+=("$path (checkout deleted, WSL edited)")
            continue
        fi
        git cat-file blob "$checkout_blob" > "$scratch/checkout"
        git cat-file blob "$base" > "$scratch/base"
        git cat-file blob "$live_blob" > "$scratch/live"
        if ! git merge-file -p "$scratch/checkout" "$scratch/base" "$scratch/live" > "$scratch/merged"; then
            conflicts+=("$path (conflicting checkout and WSL edits)")
            continue
        fi
        result=$(git -c core.autocrlf=false hash-object -w -- "$scratch/merged")
    fi

    if [[ "$result" != "$checkout_blob" && "$checkout_blob" == "$base" ]]; then
        staged=$(git rev-parse --verify ":$path" 2>/dev/null || true)
        if [[ "$staged" != "$base" && "$staged" != "$result" ]]; then
            conflicts+=("$path (different staged and WSL edits)")
            continue
        fi
    fi

    if [[ "$result" != "$base" ]]; then
        commit_paths+=("$path")
    fi
    if [[ -n "$result" && ( "$result" != "$checkout_blob" ||
                           ( -n "$live_blob" && "$result" != "$live_blob" ) ) ]]; then
        sync_paths+=("$path")
        sync_blobs+=("$result")
        sync_checkout+=("$checkout_blob")
        sync_live+=("$live_blob")
    fi
done < "$scratch/tracked"

if (( ${#conflicts[@]} )); then
    printf 'push: resolve these files and retry. Both copies were preserved:\n' >&2
    printf '  %s\n' "${conflicts[@]}" >&2
    exit 1
fi
if [[ "$(git rev-parse HEAD)" != "$head" ]]; then
    echo 'push: HEAD changed while checking files. Retry the command.' >&2
    exit 1
fi

write_blob() {
    local destination=$1
    shift
    # Replace atomically, including when the destination is this running script.
    pending=$(mktemp --tmpdir="$(dirname -- "$destination")" .ecpp-push.XXXXXX)
    "$@" > "$pending"
    if [[ -f "$destination" ]]; then
        chmod --reference="$destination" "$pending"
    fi
    mv -f -- "$pending" "$destination"
    pending=
}

for i in "${!sync_paths[@]}"; do
    path=${sync_paths[i]}
    result=${sync_blobs[i]}
    if [[ "$result" != "${sync_checkout[i]}" ]]; then
        write_blob "$path" git cat-file --filters --path="$path" "$result"
    fi
    if [[ -n "${sync_live[i]}" && "$result" != "${sync_live[i]}" ]]; then
        write_blob "$live/${path#competitive/}" \
            git -c core.autocrlf=input cat-file --filters --path="$path" "$result"
    fi
done

if (( ${#commit_paths[@]} == 0 )); then
    echo 'No changes to commit.'
else
    git commit --only -m "$message" -- "${commit_paths[@]}"
fi

# Reuse the GitHub CLI login without changing Git's credential configuration.
if command -v gh >/dev/null; then
    git -c credential.helper= -c 'credential.helper=!gh auth git-credential' push
else
    git push
fi
