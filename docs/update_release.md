# Updates: what the site and the release publish

The program (`measure_twice/update/`) checks for updates at start and from
`More → Check for updates…`; the setting `updates/enabled` (on by default) turns it off. It reads two static files over plain HTTPS,
with no redirects:

- `https://vatelse.eu/updates/measure-twice/latest.json`
- `https://vatelse.eu/updates/measure-twice/latest.json.sig`

## Release key

- An Ed25519 key pair only for Measure Twice releases, with a short `key_id`
  (letters, digits, `_`, `-`).
- The private key stays with the release side, never in a repository. The key `mt1` is in
  `~/.config/measure-twice-release/release.env` of the customer; `packaging/sign_latest.py`
  signs with the file named in `MEASURE_TWICE_RELEASE_KEY`.
- The public key, raw 32 bytes in base64url without `=`, goes into `RELEASE_PUBLIC_KEYS`
  in `measure_twice/update/manifest.py` as `{"<key_id>": "<key>"}`. While that table is empty,
  no update is offered.

## `latest.json`

UTF-8 JSON object:

```json
{
  "format": 1,
  "version": "0.1.5",
  "date": "2026-12-15",
  "notes": {"en": "…", "ru": "…", "el": "…"},
  "files": {
    "linux-x86_64": {
      "url": "https://github.com/tsibul/process_paths/releases/download/v0.1.5/measure-twice_0.1.5_amd64.deb",
      "sha256": "<64 lowercase hex>",
      "size": 123456789
    },
    "windows-x86_64": {
      "url": "https://github.com/tsibul/process_paths/releases/download/v0.1.5/measure_twice-0.1.5-windows-x86_64-setup.exe",
      "sha256": "<64 lowercase hex>",
      "size": 123456789
    }
  }
}
```

- `version`: three numbers, the same as in `pyproject.toml` and `measure_twice/__init__.py`.
- `date`: `YYYY-MM-DD`.
- `notes`: optional; shown in the window language, else in English.
- `url`: an asset of the GitHub release, exactly
  `https://github.com/tsibul/process_paths/releases/download/<tag>/<file name>`; the tag and
  the name are plain (`A-Z a-z 0-9 . _ -`), no `..`, no query. Any other address is refused.
- `sha256` and `size`: of the exact file served.

## `latest.json.sig`

One line: `<key_id>.<signature>`, where the signature is Ed25519 over the exact bytes of
`latest.json`, base64url without `=`. Any change of `latest.json` after signing makes it
refused.

## The files

- The assets of the GitHub release `v<version>`, made by CI from the tag; nothing of them
  is on vatelse.eu.
- The download follows at most 5 redirects, only to HTTPS hosts under
  `githubusercontent.com` (where GitHub serves assets); `latest.json` and `latest.json.sig`
  themselves are taken with no redirects.
- A broken download resumes with `Range` (`206` and `Content-Range`).
- Linux, from 0.1.5: the `.deb` (`measure-twice_<version>_amd64.deb`) under `linux-x86_64`;
  no `.tar.gz` is released. A program installed from it has `package.txt` in its folder: it
  does not replace itself and only tells of the new version; apt updates it from
  `https://vatelse.eu/apt/measure-twice` (`packaging/publish_apt.sh`, see
  `docs/deb_apt_plan.md`). A 0.1.4 program from the archive downloads it but refuses it as a
  bad archive and keeps its folder.
- Windows: the Inno Setup installer as built now; the program starts it with its wizard and
  closes.
- Each of `latest.json`, `latest.json.sig` is at most 1 MB.

## Release sequence

1. In the develop folder: `packaging/full_test.sh`. A passed run records the tested commit in
   `~/.local/state/measure-twice/tested-develop`.
2. Put the release notes by language in `~/.local/state/measure-twice/notes-<version>.json`
   (or anywhere outside the repository and give the path as the second argument).
3. In the main folder: `packaging/ship.sh <version> [notes.json]`. It checks everything first
   and stops with `STOP: <reason>`, asks `y/N`, pushes `develop`, merges it into `main` by
   fast-forward, pushes `main` and the tag `v<version>` (the Build workflow makes the GitHub
   release) and runs `packaging/release.sh`.

Until `main` itself has `ship.sh` (the first release with it), run once in the main folder
`git merge --ff-only develop && git push origin main`, then step 3.

`release.sh` waits for the assets of the release, makes and signs `latest.json` (in a temporary
folder outside the repository), publishes the apt index (`publish_apt.sh`; gpg asks its
password), loads both installers to the cabinet of the site and only then puts `latest.json`
and `latest.json.sig` on the server. It stops at the first failure and can be run alone:
`packaging/release.sh <version> <notes.json>`. The ssh key is `~/.ssh/vatelse_server`, or the
path in `VATELSE_SSH_KEY`.
