# Security policy

## Report a vulnerability in Leech

**Send a private Discord message to `Asycjb`.** Start with a brief description of the impact. Arrange a private way to share any sensitive material before sending files.

Keep vulnerability details out of GitHub issues, pull requests and public discussions. For ordinary bugs, use the [issue tracker](https://github.com/Xh4H/Leech/issues/new/choose).

Include the following details when available.

- the Leech release or commit, operating system and CPU architecture
- what you expected, what happened and who could be affected
- a minimal example using a local test server and synthetic data, if available
- how you would like to be credited, if at all

Remove credentials, cookies, personal information and private hostnames. Saved requests, response files and command lines in JSON output can contain secrets.

Please coordinate disclosure with the maintainer so there is time to investigate and prepare a fix. If the issue affects another project or service, report it directly to its owner.

## Security considerations

Parts of Leech's networking code, including its TLS implementation, have not been independently audited. Certificate verification is enabled by default. Keep it enabled and treat server responses and result files as untrusted data.
