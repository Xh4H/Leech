# ![Leech](assets/leech-banner.png)

A small, fast web fuzzer written in [Blood](https://github.com/anomalyco/blood). It uses ffuf's flags for the common cases. This is an MVP: it speaks HTTP/1.1 over plain TCP, and HTTP/1.1 and HTTP/2 over TLS 1.3 and 1.2. It is tested on macOS (arm64) and Linux (x86-64 and arm64).

Only scan systems you have permission to test.

## Install

Take the archive for your system from the [releases](https://github.com/Xh4H/Leech/releases) and unpack it. The macOS one needs macOS 15 or newer on Apple silicon. The Linux ones need glibc 2.34 or newer, as in Ubuntu 22.04 and Debian 12. The macOS binary is not notarized, so if you download it with a browser, run `xattr -d com.apple.quarantine leech` before the first start.

To build it yourself, install Blood 0.0.25 and run:

```sh
blood pkg fetch
blood build -o bin/leech
```

## Use

```sh
bin/leech -u http://host/FUZZ -w words.txt
bin/leech -u http://host/ -H 'Host: FUZZ.example.com' -w subs.txt -fs 153
bin/leech -u http://host/FUZZ -w words.txt -ic -e .php,.bak -ac -rate 200
bin/leech -u http://host/login -d 'user=admin&pass=FUZZ' -w pass.txt -fc 401
```

Run `bin/leech -h` for every flag.

## Several wordlists

Give each list a keyword and use the keywords anywhere in the request:

```sh
bin/leech -u http://host/login -d 'user=USER&pass=PASS' -w users.txt:USER -w passwords.txt:PASS -fc 401
```

`-mode clusterbomb`, the default, tries every combination. `-mode pitchfork` goes through the lists line by line together, starting shorter ones over. `-mode sniper` takes one list and fills each `§marked§` position in turn while the others keep their text. `-e` applies to the list for `FUZZ`.

## Saved requests

`-request FILE` sends a raw request, such as one saved from Burp, with keywords or `§` marks put into it. It goes to the file's Host over https, or http with `-request-proto http`. `-u`, `-X`, `-d`, `-b` and `-H` replace what the file says.

The file's headers are sent as they are, `Accept-Encoding` included, with three exceptions:

- `Content-Length` is worked out for every word.
- A chunked body is joined and sent with a `Content-Length`.
- `Connection: close` becomes `keep-alive`, because a new connection per word is slow. To send it anyway, add `-H 'Connection: close'`.

The request goes out as HTTP/1.1 even if the file says HTTP/2, unless you add `-http2`, and the file has to be UTF-8 text.

Replies packed with gzip, deflate, Brotli or zstd are unpacked before they are measured and matched. One that is damaged, over 5 MB packed or over 16 MB unpacked is measured as it came.

## Choosing what counts as a hit

`-mc`, `-ms`, `-mw`, `-ml` and `-mr` match by status, size, words, lines and regular expression. One match is enough unless you add `-mmode and`, and giving any of them turns the default status codes off unless `-mc` is there too. `-fc`, `-fs`, `-fw`, `-fl` and `-fr` then drop replies, any one of them unless you add `-fmode and`. Numbers can be ranges, such as `-fs 0-20`.

`-mr` and `-fr` look at the headers and up to 5 MiB of the body, and `FUZZ` in the pattern stands for the word, which finds reflections: `-mr 'value="FUZZ"'`. Bodies are only held in memory for these two and for `-od`.

## Redirects and recursion

`-r` follows up to 10 redirects per word and judges the last reply. Redirects on the same server are followed at once. Those to another server, or from http to https, are followed when the pass over the wordlist is done, so their hits show up last. Cookies and credentials are not sent to other domains, but the requests are: leave `-r` off if you may only touch the target.

`-recursion` runs the wordlist again under every word that redirects to itself plus a slash, which is how servers answer for a directory. `-recursion-strategy greedy` does so for every match instead. Set `-recursion-depth`, since there is no limit by default. Together with `-r` only `greedy` finds anything, as in ffuf.

## Saving results

`-o FILE` writes the hits as JSON, or as CSV with `-of csv`, with ffuf's field names and in wordlist order. Ctrl-C stops the scan and still writes what was found. JSON files include the full command line, so treat them as secret if you passed tokens with `-H`.

`-od DIR` keeps the request and the reply of every match, up to 5 MiB of its body, in a file of its own, named as ffuf does. The name is in the `resultfile` field of `-o`. `-v` prints the full URL, the redirect target and that file with every match, and `-c` colours matches by status.

On a terminal, leech shows progress on stderr. `-s` turns that off.

## Going easy on the target

leech has no rate limit unless you set one, and it can overwhelm a small server. `-rate N` caps requests per second across all connections and threads. Retries count towards it; the six `-ac` requests are paced too.

`-sf` stops the scan when more than 95% of recent replies are 403 Forbidden, which usually means you are blocked. It needs more than 50 replies first, and older replies count for less, so it also notices a block that starts late. `-se` stops when twice as many tries in a row fail as there are connections (at least 50). `-sa` turns on both, and also stops when more than 20% of recent replies are 429 Too Many Requests. `-maxtime N` stops after N seconds. `-maxtime-job N` spends at most N seconds on each directory or sniper position, then moves on to the next. Whenever leech stops itself, the hits so far are saved and the exit code is 1.

## Proxies

`-x http://host:port` or `-x socks5://host:port` sends everything through a proxy, such as Burp. Put a login in front as `user:password@`, with `%40` for `@`. Names are resolved by the proxy.

```sh
bin/leech -x http://127.0.0.1:8080 -k -u https://host/FUZZ -w words.txt
```

Burp signs https targets with its own certificate, so pass that with `-cacert` or use `-k`. To see only the matches in Burp, scan directly and use `-replay-proxy` with the same kind of address. Once the wordlist is through (with `-recursion`, after each directory), every match is sent once more through that proxy. Redirects are not followed then. Nothing is replayed after Ctrl-C or when `-se` stopped the scan.

leech does not read `HTTP_PROXY`, and it cannot use a proxy that itself needs https.

## Pipelining

`-p N` keeps up to N requests in flight on each connection. On a distant target this is the setting that matters, because each connection otherwise waits a full round trip per word. It is off by default: some servers and proxies handle pipelining badly, and it hits the target much harder. If a server closes the connection early, leech sends the unanswered words again.

## HTTP/2

`-http2` uses HTTP/2 if an https server offers it, and HTTP/1.1 otherwise. As many requests are under way at a time as before, `-t` times `-p`, but up to 32 of them share a connection. That needs few connections and is faster on a near or fast target. On a distant or lossy line, few connections can be slower than many, because one lost packet holds up everything that shares its connection. Raise `-p` there.

The HTTP/2 client is leech's own ([src/http/h2/](src/http/h2/)) and, like the TLS code, it is unaudited.

## HTTPS

leech uses Blood's own TLS 1.3 library, which is unaudited, and its own TLS 1.2 client on top of that library's parts ([tls12.blood](src/transport/tls12.blood)), which is unaudited too.

- **TLS 1.3 first, then 1.2.** leech finds out which one the server has before the scan. With TLS 1.2 it speaks ECDHE with AES-GCM or ChaCha20, which is the modern half. Servers that only have CBC ciphers, RSA key exchange or anything older than TLS 1.2 are refused with a clear message.
- **Certificates are checked by default**, unlike in ffuf. `-k` accepts any certificate, so whoever sits between you and the target can read and change the traffic. To keep the check for a private target, pass its certificate or CA with `-cacert file.pem`. The name and expiry date must still match. To save a server's certificate:

```sh
openssl s_client -connect host:443 -servername host </dev/null | openssl x509 > file.pem
```

## Repository layout

The application shares the `leech` namespace. Run Blood commands from the repository root, where the package and workspace manifests live.

| Path | Contents |
|---|---|
| [src/main.blood](src/main.blood) | CLI entry point, options and job setup |
| [src/core/](src/core/) | Worker engine, wordlists, filters and result output |
| [src/http/](src/http/) | Request templates, response parsing, redirects and decompression |
| [src/http/h2/](src/http/h2/) | HTTP/2 framing and HPACK |
| [src/transport/](src/transport/) | Proxy connections and TLS 1.2 |
| [src/leech_tests.blood](src/leech_tests.blood) | Blood unit tests |
| [tests/e2e.py](tests/e2e.py) | End-to-end tests with local servers |
| [bench/](bench/) | Benchmark driver and macOS server |
| [vendor/](vendor/) | Vendored TLS package, patch and update script |

## Tests

Run `blood test` for the unit suite. The end-to-end suite also needs Python 3.9+, a Unix terminal interface and the OpenSSL 3.4+ command line tool to create temporary certificates.

```sh
blood test
blood build -o bin/leech && python3 tests/e2e.py
```

## Benchmark

Apple M4 Pro, macOS, 40 connections, median of 5 interleaved rounds against `bench/server.c`. The server saw every word and every hit came back in all runs.

| 300,000 words on loopback | Time | CPU time | Peak memory |
|---|---|---|---|
| leech | 1.55 s | 1.5 s | 7.4 MB |
| leech -p 16 | 0.17 s | 0.15 s | 7.6 MB |
| ffuf 2 | 2.27 s | 17.4 s | 59 MB |
| feroxbuster | 2.30 s | 18.2 s | 66 MB |

| 100,000 words, nginx over TLS 1.3 on loopback | Time | CPU time | Peak memory |
|---|---|---|---|
| leech | 0.64 s | 0.62 s | 6.0 MB |
| leech -p 16 | 0.26 s | 0.23 s | 6.5 MB |
| ffuf 2 | 0.88 s | 6.0 s | 42 MB |

| 100,000 words, nginx in another Linux container, TLS 1.3 | Time | CPU time | Peak memory |
|---|---|---|---|
| leech | 0.60 s | 0.60 s | 6.8 MB |
| leech -http2 | 0.36 s | 0.35 s | 7.0 MB |
| ffuf 2 | 0.89 s | 5.9 s | 39 MB |
| ffuf 2 -http2 | 2.38 s | 7.8 s | |

| 4,000 words, the same with a 40 ms round trip and 1% packet loss | Time |
|---|---|
| leech | 4.84 s |
| leech -http2 | 5.84 s |
| leech -http2 -p 4 | 1.64 s |
| leech -p 16 | 0.79 s |
| ffuf 2 | 4.73 s |
| ffuf 2 -http2 | 6.98 s |

The two container tables are medians of 3 rounds.

| 4,000 words, 20 ms simulated round trip | Time |
|---|---|
| leech | 2.44 s |
| leech -p 16 | 0.19 s |
| ffuf 2 | 2.51 s |

Without `-p`, the round trip sets the pace, so leech and ffuf tie on a distant target. Run it yourself with `python3 bench/run.py`.

## Flags still to come

The aim is to cover what people use most in ffuf, gobuster and feroxbuster, with ffuf's names. In rough order:

1. CBC ciphers for old TLS 1.2 servers

## The TLS copy

`vendor/tls` is Blood's `pkg/tls` with `vendor/tls.patch`, which adds the switch behind `-k`. When you move to a new Blood release, rebuild it with `vendor/update-tls.sh VERSION` and run the tests. If the patch no longer applies, the script stops and leaves the old copy in place.

## Licence

MIT, see `LICENSE`. `vendor/tls` is part of Blood and has its own MIT licence.
