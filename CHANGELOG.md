# Changelog

## [0.3.0](https://github.com/Xh4H/Leech/releases/tag/v0.3.0) · 2026-12-27

- Pauses when the target answers 429, or 503 with `Retry-After`, and sends those words again. Before, they counted as misses.
- Added `-scope`, `-dry-run`, `-maxreq` and `-maxdata`.
- Added `-help-json`, a [JSON Schema](schema/v1.json) for all JSON output, new fields in the summary, and errors as JSON with `-json`.
- Leaves cookies, proxy logins and secret headers out of the command line in saved results.
- Writes `-o` through links, to `/dev/stdout`, and to files in folders that take no new ones.
- Added a Homebrew formula. Releases from now on have build attestations and a list of their parts.

[Compare with 0.2.0](https://github.com/Xh4H/Leech/compare/v0.2.0...v0.3.0)

## [0.2.0](https://github.com/Xh4H/Leech/releases/tag/v0.2.0) · 2026-12-27

- Added line-delimited JSON output with a separate summary for scripts.
- Added automatic pipelining and end-of-run diagnostic tips.
- Reduced repeated work when reading response headers and processing queued replies.

[Compare with 0.1.0](https://github.com/Xh4H/Leech/compare/v0.1.0...v0.2.0)

## [0.1.0](https://github.com/Xh4H/Leech/releases/tag/v0.1.0) · 2026-12-27

First release with prebuilt archives for Linux x86-64, Linux ARM64 and Apple silicon Macs.
