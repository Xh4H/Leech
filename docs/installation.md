# Installation

[Leech](../README.md) / [Documentation](README.md)

## Homebrew

On macOS or Linux, this repository is its own tap.

```sh
brew tap xh4h/leech https://github.com/Xh4H/Leech
brew install xh4h/leech/leech
```

`brew upgrade leech` updates it and `brew uninstall leech` removes it.

## Prebuilt releases

Choose the [archive for your platform](../README.md#install). Match both the operating system and CPU architecture. Ubuntu 22.04 and Debian 12 meet the glibc 2.34 minimum. The macOS build requires Apple silicon and macOS 15 or newer.

1. Download the archive and `SHA256SUMS.txt` from the same [GitHub release](https://github.com/Xh4H/Leech/releases).
2. Pass the archive filename to `sha256sum` on Linux or `shasum -a 256` on macOS. Compare the entire digest with the line for that filename. If it differs, stop and check the version and download.
3. Extract the verified archive. From the directory containing the executable, `./leech -h` prints help without making a network request. The [quickstart](../README.md#agent-quickstart) installs the executable under `~/.local/bin` for the current user.

Leech is that one file. Replace it to update and delete it to uninstall. It keeps no settings or caches.

Releases after 0.2.0 come with a signed record of the commit and workflow that built them, and with a list of their parts in `leech.spdx.json`. The [GitHub CLI](https://cli.github.com) checks the record:

```sh
gh attestation verify leech-linux-x86_64.tar.gz --repo Xh4H/Leech
```

The macOS binary is unnotarized. If Gatekeeper blocks it, review [Apple's guidance](https://support.apple.com/en-us/102445).

## PATH for new shells

The quickstart changes PATH only in the current shell. Agents that start a new shell for each command can use `"$HOME/.local/bin/leech" -h` or include `$HOME/.local/bin` in the environment inherited by the process.

For interactive shells, add the following line once to the file your shell loads, usually `~/.bashrc` for Bash or `~/.zshrc` for Zsh.

```sh
export PATH="$HOME/.local/bin:$PATH"
```

Open a fresh terminal. Use `command -v leech` to see which copy will run, then `leech -h` to check it. See the [website guide](https://leech.run/docs/#agents) for the same installation steps.

## Build from source

Install Blood 0.0.25 and Clang 16+ on Linux or macOS, then run these commands from the repository root.

```sh
blood pkg fetch
blood build -o bin/leech
```

The local build is `bin/leech`. The [development guide](development.md) describes the source layout and test requirements.
