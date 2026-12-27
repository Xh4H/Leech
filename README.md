# ![Leech](assets/leech-banner.png)

Leech is a lightweight web fuzzer for Linux and macOS, written in [Blood](https://github.com/anomalyco/blood). It accepts familiar ffuf flags and streams results as JSON. Only test systems you own or have permission to test.

[Agent quickstart](#agent-quickstart) · [Performance](#benchmark) · [Downloads](#install) · [Documentation](docs/README.md) · [Changelog](CHANGELOG.md)

## Agent quickstart

**Copy this prompt into your coding agent.**

```text
Install Leech for my account from https://github.com/Xh4H/Leech/releases/latest
Choose the archive for my OS and CPU. Before extracting it, verify its
SHA-256 against SHA256SUMS.txt from the same release. Stop if there is
no compatible archive or the checksum cannot be verified.
Install the binary in ~/.local/bin and add that directory to PATH.
Verify with leech -h and report the release tag and executable path.
Do not run a scan.
```

<details>
<summary>Install manually in Bash or Zsh</summary>

[Download and verify the archive](#install) for your machine. Extract it, open the folder containing `leech` and run this in Bash or Zsh. It installs Leech for your user, updates PATH for this shell and prints help.

```sh
mkdir -p "$HOME/.local/bin" && install -m 755 ./leech "$HOME/.local/bin/leech" && export PATH="$HOME/.local/bin:$PATH" && leech -h
```

If each command starts a new shell, use `"$HOME/.local/bin/leech" -h` or [save PATH for future sessions](docs/installation.md#path-for-new-shells).

</details>

[Installation guide](docs/installation.md) · [JSON output and exit codes](docs/output.md)

## Benchmark

On a local test with **300,000 words**, Leech finished in **1.59 seconds** and used **8.6 MB** of peak memory. That was 30% less elapsed time and 86% less peak memory than ffuf 2 in the same test.

| Tool | Elapsed | CPU time | Peak memory |
| --- | ---: | ---: | ---: |
| **Leech** | 1.59 s | 1.5 s | 8.6 MB |
| ffuf 2 | 2.27 s | 17.3 s | 63 MB |
| feroxbuster | 2.29 s | 17.0 s | 66 MB |
| gobuster | 4.01 s | 26.1 s | 22 MB |

These v0.2.0 results are medians of five interleaved rounds on an Apple M4 Pro running macOS with 40 connections. The table shows Leech with pipelining off. A separate run with automatic pipelining took **0.14 seconds** and used **8.9 MB** on the same local workload.

Network delay changes the comparison. With a simulated 20 ms round trip, Leech and ffuf 2 both took 2.51 seconds for 4,000 words. [See all five tests, including pipelining, TLS and packet loss](docs/benchmarks.md).

## Install

With [Homebrew](https://brew.sh), on macOS or Linux:

```sh
brew tap xh4h/leech https://github.com/Xh4H/Leech
brew install xh4h/leech/leech
```

Or choose a prebuilt archive from the [latest release](https://github.com/Xh4H/Leech/releases/latest). No compiler or GitHub account is required.

| System | Processor | Download |
| --- | --- | --- |
| Linux, glibc 2.34+ | Intel or AMD 64-bit | [leech-linux-x86_64.tar.gz](https://github.com/Xh4H/Leech/releases/latest/download/leech-linux-x86_64.tar.gz) |
| Linux, glibc 2.34+ | ARM64 | [leech-linux-arm64.tar.gz](https://github.com/Xh4H/Leech/releases/latest/download/leech-linux-arm64.tar.gz) |
| macOS 15+ | Apple silicon | [leech-macos-arm64.tar.gz](https://github.com/Xh4H/Leech/releases/latest/download/leech-macos-arm64.tar.gz) |

Check the archive against [SHA256SUMS.txt](https://github.com/Xh4H/Leech/releases/latest/download/SHA256SUMS.txt) from the same release before extracting it. The macOS binary is unnotarized. The [installation guide](docs/installation.md) covers verification, PATH and building from source with Blood 0.0.25.

## Documentation

Browse the [documentation index](docs/README.md) or [read it online](https://github.com/Xh4H/Leech/tree/main/docs) if you have the release archive.

| Guide | What it covers |
| --- | --- |
| [CLI reference](docs/cli.md) | All flags, accepted values and defaults |
| [Requests and responses](docs/usage.md) | Inputs, saved requests, matching and filtering |
| [Output for agents](docs/output.md) | JSON streams, summaries, exit codes and saved files |
| [Networking and limits](docs/networking.md) | Rate limits, redirects, proxies and certificate checks |
| [Benchmarks](docs/benchmarks.md) | Measurements, methodology and caveats |
| [Development](docs/development.md) | Source layout, tests and vendored TLS |

[Contributing](CONTRIBUTING.md) · [Report an issue](https://github.com/Xh4H/Leech/issues/new/choose) · [Code of conduct](CODE_OF_CONDUCT.md) · [Security policy](SECURITY.md) · [MIT licence](LICENSE) · [Blood TLS licence](vendor/tls/LICENSE)
