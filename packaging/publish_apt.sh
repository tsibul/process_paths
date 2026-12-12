#!/usr/bin/env bash
# Publishes the apt index of one version of Measure Twice; run on the customer's machine from the
# project root after the GitHub release v<version> is made (the Build workflow, by the tag):
#   packaging/publish_apt.sh <version>
# 1. Downloads measure-twice_<version>_amd64.deb from the release v<version>.
# 2. Builds the apt index signed by the customer's key (packaging/apt_index.py) and puts it to
#    the server in one ssh connection: the folder of the index is replaced as a whole. The folder
#    of the VATelse index beside it is not touched.
# 3. Checks what the site gives: the same InRelease, and the package redirected to its release
#    asset of the right size.
# The private key is used by gpg only; nothing here prints or copies it.
set -euo pipefail

# The public repository of the program; its releases hold the packages.
RELEASES_REPO=tsibul/process_paths
PACKAGE=measure-twice
# The signing key, found by its name in the customer's keyring (the key of the VATelse packages).
KEY_NAME="VATelse packages"
SSH_KEY=${VATELSE_SSH_KEY:-~/.ssh/vatelse_server}
# The site host itself; the repository is public, so the host is named, not its address.
SERVER=root@vatelse.eu
APT_DIR=/var/www/vatelse/apt-measure-twice
SITE=https://vatelse.eu/apt/measure-twice

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

fail() {
    echo "STOP: $*" >&2
    exit 1
}

# A release goes out only from a clean main folder equal to origin/main.
python3 -I "$here/release_guard.py" || exit 1

if [[ $# -ne 1 || ! "$1" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    echo "Usage: publish_apt.sh <version, 1.2.3>" >&2
    exit 2
fi
version=$1
tag="v$version"
name="${PACKAGE}_${version}_amd64.deb"

key=$(gpg --batch --with-colons --list-secret-keys "$KEY_NAME" 2>/dev/null \
    | awk -F: '$1 == "fpr" { print $10; exit }')
if [[ -z "$key" ]]; then
    fail "no secret key \"$KEY_NAME\" in gpg."
fi

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

gh release download "$tag" --repo "$RELEASES_REPO" --pattern "$name" --dir "$work/debs" \
    || fail "no $name in the release $tag of $RELEASES_REPO."
deb="$work/debs/$name"
if [[ "$(dpkg-deb --field "$deb" Package)" != "$PACKAGE" ]]; then
    fail "$name is not the package $PACKAGE."
fi
if [[ "$(dpkg-deb --field "$deb" Version)" != "$version" ]]; then
    fail "$name is not of the version $version."
fi
echo "Version $version, key $key."

python3 -I "$here/apt_index.py" --key "$key" --out "$work/apt" "$deb" >/dev/null
echo "The index is signed."

# One connection: the new index goes next to the old one and replaces it with two renames.
tar -C "$work/apt" -cf - . | ssh -i "$SSH_KEY" "$SERVER" "set -e
    rm -rf $APT_DIR.new $APT_DIR.old
    mkdir -p $APT_DIR.new
    tar -xf - -C $APT_DIR.new --no-same-owner
    chmod -R a+rX $APT_DIR.new
    if [ -d $APT_DIR ]; then mv $APT_DIR $APT_DIR.old; fi
    mv $APT_DIR.new $APT_DIR
    rm -rf $APT_DIR.old"
echo "The index is on the server."

if ! curl -fsS "$SITE/dists/stable/InRelease" | cmp -s - "$work/apt/dists/stable/InRelease"; then
    fail "the site gives another InRelease than the one built."
fi
echo "Check: the site gives the new index."
url="$SITE/pool/$tag/$name"
target=$(curl -sS -o /dev/null -w '%{redirect_url}' "$url")
if [[ "$target" != "https://github.com/$RELEASES_REPO/releases/download/$tag/$name" ]]; then
    fail "$url is not redirected to the release (got: ${target:-nothing});" \
        "see the nginx part of docs/deb_apt_plan.md."
fi
size=$(curl -fsSIL "$url" | tr -d '\r' \
    | awk 'tolower($1) == "content-length:" { n = $2 } END { print n }')
if [[ "$size" != "$(stat -c %s "$deb")" ]]; then
    fail "$url gives $size bytes, the file has $(stat -c %s "$deb")."
fi
echo "Check: $url -> the release, $size bytes."

echo
echo "Published: Measure Twice $version. Users get it with: sudo apt update && sudo apt upgrade"
echo "Direct link: https://github.com/$RELEASES_REPO/releases/download/$tag/$name"
