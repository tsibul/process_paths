#!/usr/bin/env bash
# The whole release of Measure Twice in one command, run by the customer from the main folder:
#   packaging/ship.sh <version> [notes.json]
# The release notes by language are read from notes.json; without the second argument from
# <state>/notes-<version>.json, where <state> is ~/.local/state/measure-twice.
# 1. Checks: the guard (main folder, clean main equal to origin/main); develop is a descendant of
#    main and not behind origin/develop; the version in develop is <version>; no tag v<version>;
#    develop has had a full test run (packaging/full_test.sh); the notes file is there.
# 2. Shows what goes out and asks y/N.
# 3. Pushes develop, merges it into main by fast-forward, pushes main, pushes the tag v<version>
#    (the Build workflow makes the GitHub release) and runs release.sh.
# The body is in main() because the merge replaces the files under the running script.
set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
# shellcheck source=packaging/lib.sh
source "$here/lib.sh"

repo() {
    git -C "$root" "$@"
}

develop_version() {
    repo show "$head:pyproject.toml" \
        | python3 -I -c 'import sys, tomllib
print(tomllib.loads(sys.stdin.read())["project"]["version"])'
}

check() {
    python3 -I "$here/release_guard.py" || exit 1
    repo fetch --quiet origin || fail "git fetch failed."
    repo rev-parse --verify --quiet refs/heads/develop >/dev/null || fail "no branch develop."
    # The commit is fixed here: what is checked is what goes out, even if develop moves later.
    head=$(repo rev-parse refs/heads/develop)
    repo merge-base --is-ancestor main "$head" \
        || fail "develop is not a descendant of main; merge main into develop first."
    if repo rev-parse --verify --quiet refs/remotes/origin/develop >/dev/null; then
        repo merge-base --is-ancestor origin/develop "$head" \
            || fail "develop is behind origin/develop; pull it first."
    fi
    [[ "$(develop_version)" == "$version" ]] \
        || fail "the version in pyproject.toml of develop is $(develop_version), not $version."
    repo show "$head:measure_twice/__init__.py" | grep -qF "\"$version\"" \
        || fail "measure_twice/__init__.py of develop does not have the version $version."
    ! repo rev-parse --verify --quiet "refs/tags/$tag" >/dev/null \
        || fail "the tag $tag exists already."
    local remote_tag
    remote_tag=$(repo ls-remote --tags origin "refs/tags/$tag") || fail "git ls-remote failed."
    [[ -z "$remote_tag" ]] || fail "the tag $tag is on origin already."
    local tested=""
    if [[ -f "$STATE_DIR/tested-develop" ]]; then
        tested=$(<"$STATE_DIR/tested-develop")
    fi
    [[ "$tested" == "$head" ]] \
        || fail "no full test run for ${head:0:7}; run packaging/full_test.sh in the develop folder."
    [[ -f "$notes" ]] || fail "no notes file $notes."
    case "$(realpath "$notes")" in
        "$root"/*) fail "the notes file is inside the repository; keep it outside." ;;
        *) ;;
    esac
}

main() {
    if [[ $# -lt 1 || $# -gt 2 || ! "$1" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
        echo "Usage: ship.sh <version, 1.2.3> [notes.json]" >&2
        exit 2
    fi
    version=$1
    tag="v$version"
    notes=${2:-$STATE_DIR/notes-$version.json}
    check

    local count answer=""
    count=$(repo rev-list --count main.."$head")
    echo "Version $version: $count commits from develop to main."
    repo log --oneline main.."$head"
    read -r -p "Release it? [y/N] " answer || true
    [[ "$answer" == [yY] ]] || fail "not confirmed; nothing is changed."

    repo push origin "$head:refs/heads/develop" || fail "develop is not pushed."
    repo merge --ff-only "$head" || fail "main cannot be fast-forwarded to develop."
    repo push origin main \
        || fail "main is not pushed; run: git fetch && git reset --keep origin/main," \
            "then run ship.sh again."
    repo tag "$tag" "$head" \
        || fail "the tag $tag is not made; main is pushed, run ship.sh again."
    repo push origin "$tag" \
        || fail "the tag $tag is not pushed; push it, then run release.sh $version $notes."
    "$here/release.sh" "$version" "$notes" \
        || fail "the release is not finished; main and $tag are pushed, after the fix run:" \
            "packaging/release.sh $version $notes"
}

main "$@"
