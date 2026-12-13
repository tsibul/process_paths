#!/usr/bin/env bash
# The full test run of develop before a release, run in the develop folder:
#   packaging/full_test.sh
# After a passed run the tested commit is written to <state>/tested-develop (outside git, <state>
# is ~/.local/state/measure-twice); ship.sh releases only that commit.
set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
# shellcheck source=packaging/lib.sh
source "$here/lib.sh"

check_tree() {
    [[ "$(git -C "$root" rev-parse --abbrev-ref HEAD)" == develop ]] \
        || fail "the full run is made on develop."
    [[ -z "$(git -C "$root" status --porcelain)" ]] || fail "there are uncommitted changes."
}

check_tree
head=$(git -C "$root" rev-parse HEAD)
(cd "$root" && QT_QPA_PLATFORM=offscreen uv run pytest) \
    || fail "the tests failed; nothing is recorded."
check_tree
[[ "$(git -C "$root" rev-parse HEAD)" == "$head" ]] \
    || fail "develop moved during the run; run it again."
mkdir -p "$STATE_DIR"
echo "$head" >"$STATE_DIR/tested-develop"
echo "Full run recorded for ${head:0:7}."
