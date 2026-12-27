# Benchmark results

[Leech](../README.md) / [Documentation](README.md)

These are the recorded [Leech v0.2.0](https://github.com/Xh4H/Leech/releases/tag/v0.2.0) measurements. The first table is the source of the [README comparison](../README.md#benchmark).

## How to read the results

The local benchmark used an Apple M4 Pro running macOS, 40 connections and five interleaved rounds. Results are medians. The [test server](../bench/server.c) and [driver](../bench/run.py) let the project check request counts and distinct hits. The recorded runs returned every expected hit.

Elapsed time measures wall-clock duration. CPU time adds user and system time across cores, so it can exceed elapsed time. Peak memory is the maximum resident set size. Smaller values are better for all three.

The plain Leech rows use the default pipeline depth of one. Rows marked `-p` are separate configurations. The README compares the plain row with the other tools. Its percentages are rounded from the displayed values, using ffuf 2 as the baseline.

## Local HTTP

| 300,000 words on loopback | Time | CPU time | Peak memory |
|---|---|---|---|
| leech | 1.59 s | 1.5 s | 8.6 MB |
| leech -p 16 | 0.14 s | 0.13 s | 8.8 MB |
| leech -p auto | 0.14 s | 0.14 s | 8.9 MB |
| ffuf 2 | 2.27 s | 17.3 s | 63 MB |
| feroxbuster | 2.29 s | 17.0 s | 66 MB |
| gobuster | 4.01 s | 26.1 s | 22 MB |

## Local TLS

In the nginx comparisons, Leech ran with certificate verification disabled to match the ffuf configuration. Leech normally verifies certificates.

| 100,000 words, nginx over TLS 1.3 on loopback | Time | CPU time | Peak memory |
|---|---|---|---|
| leech | 0.63 s | 0.63 s | 7.5 MB |
| leech -p 16 | 0.24 s | 0.23 s | 8.2 MB |
| leech -p auto | 0.30 s | 0.29 s | 7.6 MB |
| ffuf 2 | 1.02 s | 6.0 s | 40 MB |

## TLS between containers

| 100,000 words, nginx in another Linux container, TLS 1.3 | Time | CPU time | Peak memory |
|---|---|---|---|
| leech | 0.60 s | 0.60 s | 7.7 MB |
| leech -p 16 | 0.14 s | 0.14 s | 8.3 MB |
| leech -p auto | 0.15 s | 0.14 s | 8.3 MB |
| leech -http2 | 0.41 s | 0.39 s | 7.7 MB |
| leech -http2 -p auto | 0.37 s | 0.37 s | 9.5 MB |
| ffuf 2 | 1.14 s | 5.8 s | 31 MB |
| ffuf 2 -http2 | 2.14 s | 7.6 s | 31 MB |

## Latency and packet loss

The same container setup added a 40 ms round trip and simulated 0.5% packet loss in each direction. With pipelining off, ffuf 2 finished slightly sooner than Leech in this test.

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

## Simulated latency

| 4,000 words, 20 ms simulated round trip | Time |
|---|---|
| leech | 2.51 s |
| leech -p 16 | 0.18 s |
| leech -p auto | 0.46 s |
| ffuf 2 | 2.51 s |

Leech and ffuf 2 tied in the default comparison. As network delay grows, time spent waiting for replies can outweigh differences in local processing.

## Reproducing the local tests

The current [macOS driver](../bench/run.py) runs two scenarios. It uses **100,000 words** for the no-delay loopback test, compared with **300,000** in the published table, and 4,000 for simulated latency. It does not run the nginx or packet-loss tests. Compare runs with the same workload and keep new measurements separate from the historical tables.

Start with a [fresh build](installation.md#build-from-source). The driver needs Python 3 and a C compiler. It uses ffuf, feroxbuster and gobuster from PATH and skips missing tools.

```sh
python3 bench/run.py
```

Check the valid-run count before interpreting the medians. The driver checks exit status, distinct hits and the server request count, allowing up to ten extra probe requests. Its summary includes every round, so investigate any invalid run before quoting results.
