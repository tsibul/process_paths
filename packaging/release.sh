#!/usr/bin/env bash
# One command for a release of Measure Twice, from the main folder, after the tag v<version> is
# pushed (the Build workflow then makes the GitHub release):
#   packaging/release.sh <version> <notes.json>
# 1. The guard: main folder, branch main equal to origin/main, nothing uncommitted.
# 2. Waits until the GitHub release v<version> has both assets.
# 3. Writes latest.json (make_latest.py) and signs it (sign_latest.py); the working files are in
#    a temporary folder outside the repository, the notes file is read only.
# 4. Publishes the apt index (publish_apt.sh; gpg asks for its password itself).
# 5. Loads both installers to the cabinet of the site (manage.py load_installers).
# 6. Last, puts latest.json and latest.json.sig on the server (copy to .new, then one ssh with
#    the renames) and compares what the site gives with the local files.
# It stops at the first failure with "STOP: <reason>"; it repeats only the wait for the assets and the
# making of latest.json (a late digest).
# The ssh key is one variable, VATELSE_SSH_KEY, the same as in publish_apt.sh.
set -euo pipefail

RELEASES_REPO=tsibul/process_paths
# The site host itself; the repository is public, so the host is named, not its address.
SERVER=root@vatelse.eu
SSH_KEY=${VATELSE_SSH_KEY:-~/.ssh/vatelse_server}
UPDATES_DIR=/var/www/vatelse/updates/measure-twice
UPDATES_URL=https://vatelse.eu/updates/measure-twice
SITE_DIR=/srv/vatsite/site/server
SITE_USER=vatsite
SITE_ENV=/etc/vatsite/vatsite.env
SITE_PYTHON=/srv/vatsite/venv/bin/python
PRODUCT=procnorm
KEY_FILE=${MEASURE_TWICE_RELEASE_KEY:-~/.config/measure-twice-release/release.env}
KEY_FILE=${KEY_FILE/#\~/$HOME}
WAIT_SECONDS=${RELEASE_WAIT_SECONDS:-1800}
POLL_SECONDS=30
RETRY_SECONDS=15

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
root=$(dirname "$here")
root=$(cd "$root" && pwd -P)

fail() {
    echo "STOP: $*" >&2
    exit 1
}

python3 -I "$here/release_guard.py" || exit 1

if [[ $# -ne 2 || ! "$1" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    echo "Usage: release.sh <version, 1.2.3> <notes.json>" >&2
    exit 2
fi
version=$1
tag="v$version"
notes=$(realpath "$2")
[[ -f "$notes" ]] || fail "no notes file $2."
case "$notes" in
    "$root"/*) fail "the notes file is inside the repository; keep it outside." ;;
    *) ;;
esac
[[ -f "$KEY_FILE" ]] || fail "no release key file $KEY_FILE."

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
ssh_run() {
    ssh -i "$SSH_KEY" "$SERVER" "$@"
}

# Both assets of the release, named by make_latest.py (the one place that knows the names).
mapfile -t assets < <(python3 -I "$here/make_latest.py" "$version" --assets)
[[ ${#assets[@]} -gt 0 ]] || fail "make_latest.py names no assets."

echo "Waiting for the release $tag with its assets (up to $WAIT_SECONDS s)..."
waited=0
while true; do
    have=$(gh api "repos/$RELEASES_REPO/releases/tags/$tag" --jq '.assets[].name' 2>&1 || true)
    missing=0
    for line in "${assets[@]}"; do
        grep -qxF "${line#* }" <<<"$have" || missing=1
    done
    [[ $missing -eq 0 ]] && break
    if (( waited >= WAIT_SECONDS )); then
        fail "the release $tag has not got its assets in $WAIT_SECONDS s; see the Build workflow. Last answer of gh: ${have:-none}"
    fi
    sleep "$POLL_SECONDS"
    waited=$((waited + POLL_SECONDS))
done
echo "The release $tag is ready."

latest="$work/latest.json"
# GitHub may give the digest of a fresh asset a moment after the upload: try a few times.
made=0
for attempt in 1 2 3 4 5 6 7 8; do
    if python3 -I "$here/make_latest.py" "$version" --notes "$notes" --out "$latest"; then
        made=1
        break
    fi
    echo "latest.json is not made (try $attempt of 8); waiting $RETRY_SECONDS s." >&2
    sleep "$RETRY_SECONDS"
done
[[ $made -eq 1 ]] || fail "latest.json is not made."
MEASURE_TWICE_RELEASE_KEY="$KEY_FILE" python3 -I "$here/sign_latest.py" "$latest" \
    || fail "latest.json is not signed."

# latest.json goes live last: it is what tells the programs to update.
"$here/publish_apt.sh" "$version" || fail "the apt index is not published (it may be live already); latest.json is not."

for line in "${assets[@]}"; do
    platform=${line%%-*}
    name=${line#* }
    url="https://github.com/$RELEASES_REPO/releases/download/$tag/$name"
    ssh_run "cd $SITE_DIR && sudo -u $SITE_USER env VATSITE_ENV_FILE=$SITE_ENV \
$SITE_PYTHON manage.py load_installers --url $url --platform $platform $PRODUCT '$version'" \
        || fail "$name is not loaded to the cabinet of the site; the apt index is live, installers before it may be loaded, latest.json is not."
    echo "Loaded to the cabinet: $name ($platform)."
done

scp -i "$SSH_KEY" "$latest" "$SERVER:$UPDATES_DIR/latest.json.new" \
    || fail "latest.json is not copied to the server."
scp -i "$SSH_KEY" "$latest.sig" "$SERVER:$UPDATES_DIR/latest.json.sig.new" \
    || fail "latest.json.sig is not copied to the server."
ssh_run "set -e
    cd $UPDATES_DIR
    mv latest.json.new latest.json
    mv latest.json.sig.new latest.json.sig" \
    || fail "the renames on the server failed; latest.json and its .sig there may not match, check both."
for name in latest.json latest.json.sig; do
    curl -fsS -H 'Cache-Control: no-cache' "$UPDATES_URL/$name?check=$version" \
        | cmp -s - "$work/$name" \
        || fail "the site does not give the $name made (or cannot be read); both files are on the server already."
done
echo "Check: the site gives the new latest.json and its signature."

echo
echo "Released: Measure Twice $version."
