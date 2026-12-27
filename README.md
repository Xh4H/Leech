# ![Leech](assets/leech-banner.png)

Leech is a lightweight web fuzzer for Linux and macOS, written in [Blood](https://github.com/anomalyco/blood). It uses familiar ffuf flags and can stream results as JSON.

[Agent quickstart](#agent-quickstart) · [Download](#install) · [Usage](#use) · [JSON output](#for-scripts-and-llm-agents) · [Benchmarks](#benchmark) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

Leech is in early development. Only test systems you own or have permission to test.

## Agent quickstart

Choose your [Linux or macOS download](#install), verify its checksum and extract the archive. From the folder containing `leech`, run this line in Bash or Zsh to install or update Leech for the current user, add it to this shell's PATH and print help.

```sh
mkdir -p "$HOME/.local/bin" && install -m 755 ./leech "$HOME/.local/bin/leech" && export PATH="$HOME/.local/bin:$PATH" && leech -h
```

If your agent starts a fresh shell for each command, use `"$HOME/.local/bin/leech" -h` or set PATH in the agent's environment. For future interactive shells, add `export PATH="$HOME/.local/bin:$PATH"` once to `~/.bashrc` or `~/.zshrc`.

The help check makes no network requests. See the [agent setup guide](https://leech.run/docs/#agents) for PATH details and [JSON output and exit codes](#for-scripts-and-llm-agents) for automation.

## Install

**No GitHub account, Blood installation or compiler required.** These downloads track the [latest release](https://github.com/Xh4H/Leech/releases/latest).

| System | Processor | Download |
| --- | --- | --- |
| Linux, glibc 2.34+ | Intel or AMD 64-bit | [leech-linux-x86_64.tar.gz](https://github.com/Xh4H/Leech/releases/latest/download/leech-linux-x86_64.tar.gz) |
| Linux, glibc 2.34+ | ARM64 | [leech-linux-arm64.tar.gz](https://github.com/Xh4H/Leech/releases/latest/download/leech-linux-arm64.tar.gz) |
| macOS 15+ | Apple silicon | [leech-macos-arm64.tar.gz](https://github.com/Xh4H/Leech/releases/latest/download/leech-macos-arm64.tar.gz) |

1. Compare the archive's SHA-256 digest with its entry in [SHA256SUMS.txt](https://github.com/Xh4H/Leech/releases/latest/download/SHA256SUMS.txt) from the same release. Use `sha256sum` on Linux or `shasum -a 256` on macOS.
2. Extract the archive and open the resulting folder. Follow the [agent quickstart](#agent-quickstart) to add Leech to PATH, or run `./leech -h` directly from that folder.

Ubuntu 22.04 and Debian 12 meet the Linux requirement. The macOS build is not notarized. If Gatekeeper blocks it, review [Apple's guidance](https://support.apple.com/en-us/102445) before proceeding.

<details>
<summary>Build from source</summary>

Install Blood 0.0.25 and Clang 16+ on Linux or macOS, then run these commands from the repository root.

```sh
blood pkg fetch
blood build -o bin/leech
```

See [Contributing](CONTRIBUTING.md) for the test dependencies and checks.

</details>

## Use

The examples use the source build at `bin/leech`. If you installed Leech on PATH, use `leech` instead.

```sh
bin/leech -u http://host/FUZZ -w words.txt
bin/leech -u http://host/ -H 'Host: FUZZ.example.com' -w subs.txt -fs 153
bin/leech -u http://host/FUZZ -w words.txt -ic -e .php,.bak -ac -rate 200
bin/leech -u http://host/login -d 'user=admin&pass=FUZZ' -w pass.txt -fc 401
```

Run `bin/leech -h` for every flag.

## For scripts and LLM agents

`-json` prints every match as one JSON object per line on stdout, as soon as it is found. The fields are those of `-o`, with ffuf's names. Unlike ffuf's `-json`, the words under `input` are plain text and not base64. `-json` wins over `-s`, `-v` and `-c`.

```sh
bin/leech -json -u http://host/FUZZ -w words.txt 2>totals.txt
```

The last line on stderr is then a JSON object with the totals:

```json
{"replies":6000,"hits":600,"failed":0,"ms":6703,"pipeline":1,"stopped":"","tips":[{"code":"waiting","text":"a reply took 22 ms on average, ...","try":"-p auto"}]}
```

`stopped` is empty after a whole scan, and otherwise `interrupted` or the flag that ended it, such as `-sf`. `pipeline` is the most requests that were in flight on one connection. With `-s` this line is left out unless words failed or the scan stopped early. Exit codes: 0 done, 1 leech stopped itself, 2 it could not run or finish (with the reason in plain text), 130 interrupted.

Without `-json` the tips are lines on stderr that start with `tip: `. There are three at most, none after a scan that went well, and `-s` turns them off:

| Code | When | Suggests |
|---|---|---|
| `words_failed` | some words got no usable reply | lower `-t`, higher `-timeout` |
| `rate_limited` | at least 1% of replies were 429 | `-rate`, at 80% of the pace that got through |
| `blocked` | more than 95% of replies were 403 | `-sf` |
| `mostly_same_size` | at least 80% of 50 or more matches have one size | `-fs` |
| `mostly_matches` | at least 90% of replies matched | `-ac` |
| `waiting` | replies took 5 ms or more, one at a time | `-p auto` |

Tips are made of numbers and leech's own words, never of text from the target, which could be written to mislead an agent. The matches do hold such text: `url`, `redirectlocation` and `content-type` are the target's or the wordlist's, so treat them as data.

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

`-p auto` finds the number by itself. It starts at 1 and doubles, up to 16, for as long as each step brings in replies at least a quarter faster. It halves when connections break, when a server keeps dropping what was sent ahead, or when more than 5% of replies are 429 or 503, and then waits longer before each new try. With `-http2` it starts at `-t` requests at a time and goes up to 16 times that. With `-rate` it stays where it starts. ffuf, gobuster and feroxbuster have nothing like it: feroxbuster's `--auto-tune` only slows down.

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
| [src/core/](src/core/) | Worker engine, wordlists, filters, result output, `-p auto` and tips |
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
| leech | 1.59 s | 1.5 s | 8.6 MB |
| leech -p 16 | 0.14 s | 0.13 s | 8.8 MB |
| leech -p auto | 0.14 s | 0.14 s | 8.9 MB |
| ffuf 2 | 2.27 s | 17.3 s | 63 MB |
| feroxbuster | 2.29 s | 17.0 s | 66 MB |
| gobuster | 4.01 s | 26.1 s | 22 MB |

| 100,000 words, nginx over TLS 1.3 on loopback | Time | CPU time | Peak memory |
|---|---|---|---|
| leech | 0.63 s | 0.63 s | 7.5 MB |
| leech -p 16 | 0.24 s | 0.23 s | 8.2 MB |
| leech -p auto | 0.30 s | 0.29 s | 7.6 MB |
| ffuf 2 | 1.02 s | 6.0 s | 40 MB |

| 100,000 words, nginx in another Linux container, TLS 1.3 | Time | CPU time | Peak memory |
|---|---|---|---|
| leech | 0.60 s | 0.60 s | 7.7 MB |
| leech -p 16 | 0.14 s | 0.14 s | 8.3 MB |
| leech -p auto | 0.15 s | 0.14 s | 8.3 MB |
| leech -http2 | 0.41 s | 0.39 s | 7.7 MB |
| leech -http2 -p auto | 0.37 s | 0.37 s | 9.5 MB |
| ffuf 2 | 1.14 s | 5.8 s | 31 MB |
| ffuf 2 -http2 | 2.14 s | 7.6 s | 31 MB |

| 4,000 words, the same with a 40 ms round trip and 1% packet loss | Time |
|---|---|
| leech | 4.79 s |
| leech -p 16 | 0.76 s |
| leech -p auto | 1.29 s |
| leech -http2 | 5.41 s |
| leech -http2 -p 4 | 1.56 s |
| leech -http2 -p auto | 1.35 s |
| ffuf 2 | 4.63 s |
| ffuf 2 -http2 | 6.94 s |

In the nginx tests leech ran with `-k`, since ffuf does not check certificates either. The 1% loss is 0.5% each way.

| 4,000 words, 20 ms simulated round trip | Time |
|---|---|
| leech | 2.51 s |
| leech -p 16 | 0.18 s |
| leech -p auto | 0.46 s |
| ffuf 2 | 2.51 s |

Without `-p`, the round trip sets the pace, so leech and ffuf tie on a distant target. Run it yourself with `python3 bench/run.py`.

## Flags still to come

The aim is to cover what people use most in ffuf, gobuster and feroxbuster, with ffuf's names. In rough order:

1. CBC ciphers for old TLS 1.2 servers

## The TLS copy

`vendor/tls` is Blood's `pkg/tls` with `vendor/tls.patch`, which adds the switch behind `-k`. When you move to a new Blood release, rebuild it with `vendor/update-tls.sh VERSION` and run the tests. If the patch no longer applies, the script stops and leaves the old copy in place.

## Contributing

[Report a bug or suggest a change](https://github.com/Xh4H/Leech/issues/new/choose), or read the [contribution guide](CONTRIBUTING.md) before opening a pull request. The [code of conduct](CODE_OF_CONDUCT.md) applies to all project discussions.

For vulnerabilities in Leech, follow the [security policy](SECURITY.md) to report them privately.

## Licence

Leech is available under the [MIT licence](LICENSE). The vendored Blood TLS library has its own [MIT licence](vendor/tls/LICENSE).
