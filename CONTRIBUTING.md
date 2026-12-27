# Contributing to Leech

Documentation fixes, bug reports and regression tests are welcome. Please follow the [code of conduct](CODE_OF_CONDUCT.md). If a problem could expose sensitive data or affect someone's security, use the [private reporting process](SECURITY.md).

## Before you start

Search [existing issues](https://github.com/Xh4H/Leech/issues) for the problem. For a larger change, open an issue first and describe who needs it and what should change. Small fixes can go straight to a pull request.

Use local test servers and synthetic data for examples. Remove private hostnames, tokens, cookies and personal information from logs and screenshots. Saved requests and JSON result files can contain credentials.

## Local checks

Follow the [source build instructions](docs/installation.md#build-from-source) on Linux or macOS. The end-to-end suite also needs Python 3.9+, a Unix terminal interface and the OpenSSL 3.4+ CLI. On macOS, check that `openssl version` reports OpenSSL 3.4 or newer.

Run the checks from the repository root. Rebuild before running the end-to-end suite because it uses the local `bin/leech` executable.

```sh
blood --all-errors check
blood build -o bin/leech
blood test
blood lint
python3 tests/e2e.py
```

Address any new lint findings in the project code. Ignore findings in the generated `vendor/` tree.

## Making a change

- Start with the [repository layout](docs/development.md#repository-layout). Keep Blood sources and unit tests under `src/`, which shares one namespace and must be free of symlinks.
- Cover pure logic in [the unit suite](src/leech_tests.blood). Add a local [end-to-end case](tests/e2e.py) for changes to user-visible behaviour. Include malformed input when changing a parser.
- Keep the CLI help, [option reference](docs/cli.md), README and [JSON schema](schema/v1.json) in sync. For documentation changes, check the links and preview the Markdown.
- For changes to the engine, HTTP or transport code, compare against the previous build using the [macOS benchmark](docs/benchmarks.md#reproducing-the-local-tests). Report medians and confirm the request and result counts agree.
- Follow the [TLS update instructions](docs/development.md#the-tls-copy) for vendored changes. Edit the patch and regenerate the copy together.

## Opening a pull request

Keep the diff focused on one change. Link the issue if there is one, explain the effect on users and list the checks you ran, including any you skipped and why. Leave release tags and version bumps to the maintainer.
