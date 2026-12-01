# Updates: what the site and the release publish

The program (`measure_twice/update/`) checks for updates at start and from
`More → Check for updates…`; the setting `updates/enabled` (on by default) turns it off. It reads two static files over plain HTTPS,
with no redirects:

- `https://vatelse.eu/updates/measure-twice/latest.json`
- `https://vatelse.eu/updates/measure-twice/latest.json.sig`

## Release key

- An Ed25519 key pair only for Measure Twice releases, with a short `key_id`
  (letters, digits, `_`, `-`).
- The private key stays with the release side, never in a repository.
- The public key, raw 32 bytes in base64url without `=`, goes into `RELEASE_PUBLIC_KEYS`
  in `measure_twice/update/manifest.py` as `{"<key_id>": "<key>"}`. While that table is empty,
  no update is offered.

## `latest.json`

UTF-8 JSON object:

```json
{
  "format": 1,
  "version": "0.1.4",
  "date": "2026-12-15",
  "notes": {"en": "…", "ru": "…", "el": "…"},
  "files": {
    "linux-x86_64": {
      "url": "0.1.4/measure_twice-0.1.4-linux-x86_64.tar.gz",
      "sha256": "<64 lowercase hex>",
      "size": 123456789
    },
    "windows-x86_64": {
      "url": "0.1.4/measure_twice-0.1.4-windows-x86_64-setup.exe",
      "sha256": "<64 lowercase hex>",
      "size": 123456789
    }
  }
}
```

- `version`: three numbers, the same as in `pyproject.toml` and `measure_twice/__init__.py`.
- `date`: `YYYY-MM-DD`.
- `notes`: optional; shown in the window language, else in English.
- `url`: relative to `/updates/measure-twice/`, plain names (`A-Z a-z 0-9 . _ -`) split by `/`;
  no `..`, no query.
- `sha256` and `size`: of the exact file served.

## `latest.json.sig`

One line: `<key_id>.<signature>`, where the signature is Ed25519 over the exact bytes of
`latest.json`, base64url without `=`. Any change of `latest.json` after signing makes it
refused.

## The files

- Served under `/updates/measure-twice/<version>/` from the same host, no redirects.
- `Range` requests answered with `206` and `Content-Range`, so a broken download resumes.
- Linux: the archive of the build folder `measure_twice/` (the program file
  `measure_twice/measure_twice` inside), as `packaging` builds it now.
- Windows: the Inno Setup installer as built now; the program starts it with its wizard and
  closes.
- Each of `latest.json`, `latest.json.sig` is at most 1 MB.
