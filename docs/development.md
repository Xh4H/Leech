# Development

[Leech](../README.md) / [Documentation](README.md)

Start with a [source build](installation.md#build-from-source). See [Contributing](../CONTRIBUTING.md) for the pull request checklist.

## Repository layout

The application shares the `leech` namespace. Run Blood commands from the repository root, where the package and workspace manifests live.

| Path | Contents |
|---|---|
| [src/main.blood](../src/main.blood) | CLI entry point, options and job setup |
| [src/core/](../src/core/) | Worker engine, wordlists, filters, result output, `-p auto`, pauses, scope, tips and help |
| [src/http/](../src/http/) | Request templates, response parsing, redirects and decompression |
| [src/http/h2/](../src/http/h2/) | HTTP/2 framing and HPACK |
| [src/transport/](../src/transport/) | Proxy connections and TLS 1.2 |
| [src/leech_tests.blood](../src/leech_tests.blood) | Blood unit tests |
| [schema/](../schema/) | JSON Schema of the output |
| [tests/e2e.py](../tests/e2e.py) | End-to-end tests with local servers |
| [bench/](../bench/) | Benchmark driver and macOS server |
| [release/](../release/), [Formula/](../Formula/) | Scripts for the list of parts and the Homebrew formula, and the formula |
| [vendor/](../vendor/) | Vendored TLS package, patch and update script |

## How the pieces fit together

The entry point parses arguments and builds a job. Each worker runs an event loop over its connections. Workers share a board for progress, results and stop conditions. The HTTP/2 code converts the same request representation into frames. Output formatting lives in [src/core/output.blood](../src/core/output.blood).

## Tests

Run `blood test` for the unit suite. The end-to-end suite also needs Python 3.9+, a Unix terminal interface and the OpenSSL 3.4+ command line tool to create temporary certificates.

```sh
blood test
blood build -o bin/leech && python3 tests/e2e.py
```

Run the [full checks](../CONTRIBUTING.md#local-checks) before submitting code. The [benchmark notes](benchmarks.md#reproducing-the-local-tests) explain the macOS-only test driver.

## The TLS copy

`vendor/tls` is Blood's `pkg/tls` with `vendor/tls.patch`, which adds the switch behind `-k`. When you move to a new Blood release, rebuild it with `vendor/update-tls.sh VERSION` and run the tests. If the patch no longer applies, the script stops and leaves the old copy in place.

## Documentation maintenance

When the CLI changes, check [the option reference](cli.md) against the flag table in [src/core/help.blood](../src/core/help.blood). The end-to-end tests compare that table with the argument parser. Keep the [README comparison](../README.md#benchmark) consistent with the [full results](benchmarks.md), including the version, workload and units.
