# Requests and responses

[Leech](../README.md) / [Documentation](README.md)

[Inputs](#inputs) · [Saved requests](#saved-requests) · [Matching and filtering](#matching-and-filtering) · [CLI reference](cli.md)

Only test systems you own or have permission to test. Check [scope and rate limits](networking.md) before running a test. Use `leech -h` to see the installed build’s help, or `-dry-run` to count the requests, without sending any.

## Inputs

Leech reads one value per line. A wordlist is associated with a keyword, normally `FUZZ`. A named list uses a distinct keyword. The placeholder in the request identifies where each input belongs. Only one list can use standard input.

| List mode | How Leech reads inputs |
| --- | --- |
| `clusterbomb` | All combinations of the lists. This is the default. |
| `pitchfork` | One line per list together. Shorter lists restart. |
| `sniper` | One unnamed list. Each §marked§ position changes in turn while the others retain their text. |

The extension list applies only to the `FUZZ` keyword. See [input options](cli.md#inputs) for the corresponding flags.

## Saved requests

`-request FILE` reads a saved request in UTF-8. The file supplies the host and request fields. The default scheme is HTTPS. The command-line URL, method, body, cookies and header options override the corresponding fields in the file.

Leech preserves the file's headers, including `Accept-Encoding`, with three exceptions.

- Leech recalculates `Content-Length` for each input.
- Leech joins a chunked body and sends it with a `Content-Length`.
- `Connection: close` becomes `keep-alive` unless explicitly overridden.

The saved protocol version does not control [protocol negotiation](networking.md#http2).

## Response decoding

Leech decompresses gzip, deflate, Brotli and zstd responses before measuring and matching them. If decoding fails, the compressed body exceeds 5 MiB or the decoded body exceeds 16 MiB, Leech measures the original response bytes.

## Matching and filtering

Leech checks matchers first, then filters. By default, one matching condition is enough to select a reply and one filter is enough to exclude it. Each stage has its own `and` or `or` setting. An explicit matcher replaces the default status set unless the command also specifies status codes.

Regular expressions inspect headers and up to 5 MiB of the body. The keyword in a pattern represents the current input. Leech retains bodies for regular-expression tests and saved responses.

[Match and filter options](cli.md#matching-and-filtering) · [Reading results](output.md)
