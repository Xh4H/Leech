# Command-line reference

[Leech](../README.md) / [Documentation](README.md)

[Inputs](#inputs) · [Request](#request) · [Network](#network) · [Limits](#limits) · [Matching and filtering](#matching-and-filtering) · [Output](#output)

This page covers the option names accepted by [the flag table](../src/core/help.blood). Flags are case-sensitive. The help flags `-h` and `--help` must come first. Both print the installed build’s help to stderr and return 0. Running Leech without arguments prints help and returns 2. `-help-json` or `--help-json`, also first, prints the same as [JSON](output.md#help-as-json) on stdout.

Only test systems you own or have permission to test. See [networking and limits](networking.md) for scope and load considerations.

## Inputs

| Flag | Value | Meaning and default |
| --- | --- | --- |
| `-w` | `FILE[:KEY]` | Required wordlist. Default keyword is `FUZZ`. Repeatable or comma-separated. A single `-` denotes stdin. |
| `-mode` | `clusterbomb`, `pitchfork`, `sniper` | [List interpretation](usage.md#inputs). Default is `clusterbomb`. |
| `-e` | Comma-separated extensions | Additional suffixes for the default keyword. None by default. |
| `-ic` | Switch | Ignore comments in the wordlist. Off by default. |

## Request

A URL or a saved request is required. See [saved requests](usage.md#saved-requests) for precedence and header handling.

| Flag | Value | Meaning and default |
| --- | --- | --- |
| `-u` | URL | HTTP or HTTPS address |
| `-request` | File | Saved UTF-8 request |
| `-request-proto` | `http`, `https` | Scheme for a saved request. Default is `https`. |
| `-H` | Header | Repeatable header field |
| `-b` | Cookie string | Repeatable cookie values |
| `-X` | Method | Default is GET, or POST with a body, unless supplied by the saved request. |
| `-d` | Data | Request body |
| `-r` | Switch | Follow redirects. Off by default. Limit of ten per word. |
| `-recursion` | Switch | Directory recursion. Off by default. |
| `-recursion-depth` | Integer | Depth limit. Zero means unlimited. |
| `-recursion-strategy` | `default`, `greedy` | Directory selection rule. Starts at `default`. |

## Network

| Flag | Value | Meaning and default |
| --- | --- | --- |
| `-t` | Integer | Connection count. Default 40. |
| `-threads` | Integer | Worker threads. Default 1. |
| `-p` | Integer or `auto` | Pipeline depth. Default 1. |
| `-http2` | Switch | Optional HTTP/2 negotiation. Off by default. |
| `-x` | URL | HTTP or SOCKS5 proxy. No proxy by default. |
| `-replay-proxy` | URL | Proxy for replayed matches. Off by default. |
| `-cacert` | PEM file | Replaces the system trust roots. |
| `-k` | Switch | Disables certificate verification. Off by default and incompatible with `-cacert`. |

## Limits

| Flag | Value | Meaning and default |
| --- | --- | --- |
| `-rate` | Requests per second | Shared rate cap. Unlimited by default. |
| `-timeout` | Seconds | Time to wait for a reply. Default 10. |
| `-scope` | List | [Servers Leech may connect to](networking.md#staying-in-scope): hosts, `*.domains`, addresses and blocks. Any by default. |
| `-dry-run` | Switch | Check the flags and count the requests, but send nothing. Off by default. |
| `-maxreq` | Integer | Most requests to send. Unset by default. |
| `-maxdata` | Bytes, or `500K`, `20M`, `1G` | Most data to send and receive. Unset by default. |
| `-maxtime` | Seconds | Total time limit. Unset by default. |
| `-maxtime-job` | Seconds | Per-job time limit. Unset by default. |
| `-sf` | Switch | Stop on sustained 403 responses. |
| `-se` | Switch | Stop on repeated failures. |
| `-sa` | Switch | Both checks plus a 429 threshold. |

The three stop switches are off by default. See [thresholds and time limits](networking.md#rate-and-time-limits).

## Matching and filtering

Matchers select a response. Filters then exclude matching responses. Number lists accept comma-separated values and inclusive ranges. See [response handling](usage.md#matching-and-filtering).

| Property | Match | Filter out | Value |
| --- | --- | --- | --- |
| Status | `-mc` | `-fc` | Status list or `all` |
| Size | `-ms` | `-fs` | Byte counts |
| Words | `-mw` | `-fw` | Word counts |
| Lines | `-ml` | `-fl` | Line counts |
| Header and body text | `-mr` | `-fr` | Regular expression |
| Combine conditions | `-mmode` | `-fmode` | `or` (default) or `and` |

The default status set is `200-299,301,302,307,401,403,405,500`. Specifying another matcher removes this default unless `-mc` is explicit. Filters are empty by default. The `-ac` switch enables automatic calibration and is off by default.

## Output

| Flag | Value | Meaning and default |
| --- | --- | --- |
| `-json` | Switch | Stream JSON matches to stdout and a summary, or the error, to stderr. |
| `-o` | File | Save matches in wordlist order. |
| `-of` | `json`, `csv` | File format. Default is `json`. |
| `-od` | Directory | Keep request and response files. These can contain secrets. |
| `-v` | Switch | Verbose match details. |
| `-c` | Switch | Colour matches by status. |
| `-s` | Switch | Quiet output. Suppress progress and tips. |

Output switches are off by default. See [stream precedence, saved files and exit codes](output.md).
