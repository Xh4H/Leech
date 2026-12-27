# leech

A web fuzzer written in [Blood](https://github.com/anomalyco/blood) that aims to be the fastest and lightest one, with ffuf's flags. Start with the [documentation index](docs/README.md) for behaviour, limits and benchmarks. See the [repository layout](docs/development.md#repository-layout) for source and test locations.

## Rules

- Never commit, push or tag without the owner's approval. A yes covers only what was asked. No co-author lines.
- Only scan local servers or systems the owner has permission to test.
- Speed and size are the product. A feature nobody turned on should cost nothing on the hot path.
- Keep it simple: the smallest change that works, no speculative options or layers.

## Setup

Blood 0.0.25, Clang 16+ and OpenSSL 3.4+ (for the end-to-end tests). Run everything from the repository root.

```sh
export PATH="$HOME/.blood/bin:$PATH"
blood pkg fetch                         # once per fresh clone
```

Blood is pre-alpha and looks like Rust but is not. Before writing any, read `~/.blood/default/share/skill/SKILL.md`. Look up standard library and package signatures in `std.sig` and `pkg.sig` beside it instead of guessing, and check there before writing something yourself.

## Before calling a change done

```sh
blood --all-errors check
blood build -o bin/leech                # the end-to-end tests and the benchmark use this binary, so build first
blood test
blood lint                              # ignore findings in vendor/
python3 tests/e2e.py
```

- New behaviour needs a case in `tests/e2e.py`, which runs the real binary against local servers, including broken ones. Use `src/leech_tests.blood` for parsers and pure logic.
- After touching `src/core/engine.blood`, `src/http/` or `src/transport/`, time it against the previous build: `python3 bench/run.py` (macOS only). Rivals come from `PATH`: `brew install ffuf feroxbuster gobuster`. Interleave runs, report medians, and check that every word was sent and every hit came back.
- Update the flag table in `src/core/help.blood` and the [CLI reference](docs/cli.md) with any flag change, and `schema/v1.json` with any change to the JSON output.

## How it works

- `src/main.blood` parses flags, finds out how to reach the target and runs one pass per directory or sniper position.
- Each worker in `src/core/engine.blood` is one thread with an event loop over its own connections. The default is one thread, because more only added CPU time in our tests.
- Workers share the `Board` in `src/core/output.blood` for matches, progress and stopping.
- HTTP/2 turns the same HTTP/1.1 request text into frames (`src/http/h2/`), so request features are written once.

## Conventions

- Flags take ffuf's names and meaning. Check ffuf's source or run it to compare. Where leech differs on purpose, say so in the README.
- All of `src/` shares the namespace `leech`, so top-level names must be unique across files.
- `AGENTS.md` is a symlink to this file. Blood refuses to load a folder with a symlink in it, so `package.blood` sets `src: "src"`. Keep every `.blood` source and unit test under `src/`, and symlinks out of it.
- Replies come from hostile servers. Bound every length, count and buffer, and add a test with damaged input.
- `vendor/tls` is generated. Change `vendor/tls.patch` and run `vendor/update-tls.sh VERSION`, never edit the copy alone.
- The TLS 1.2 and HTTP/2 clients are ours and unaudited. Certificate checks stay on unless `-k` is given.

## Releases

Set `version` in `package.blood` and `VERSION` in `src/core/help.blood`, commit, then push a matching `vX.Y.Z` tag. `.github/workflows/release.yml` builds, tests, attests and publishes. Afterwards run `python3 release/formula.py X.Y.Z` and commit the new `Formula/leech.rb`. Start it by hand for a trial run without publishing. Keep `BLOOD_NO_RELR` and `BLOOD_CPU=generic` on Linux: without them the binaries fail on Ubuntu 22.04 and on processors without AVX2.

The Blood version is set in both workflows, `README.md`, this file and `vendor/tls/VERSION`. Change them together.
