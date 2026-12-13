# Common part of ship.sh and full_test.sh, sourced after $here is set.
# shellcheck shell=bash
# shellcheck disable=SC2034  # the variables are used by the scripts that source this file

root=$(dirname "${here:?}")
STATE_DIR=${MEASURE_TWICE_STATE:-$HOME/.local/state/measure-twice}

fail() {
    echo "STOP: $*" >&2
    exit 1
}
