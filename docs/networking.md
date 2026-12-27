# Networking and limits

[Leech](../README.md) / [Documentation](README.md)

[Limits](#rate-and-time-limits) · [Redirects](#redirects-and-recursion) · [Proxies](#proxies) · [Pipelining](#pipelining) · [HTTP/2](#http2) · [HTTPS](#https)

## Rate and time limits

**Leech has no default rate limit.** A run can overwhelm a small server. The `-rate` limit is shared across connections and threads and includes retries and the six calibration requests.

| Control | Behaviour |
| --- | --- |
| `-sf` | Stops when more than 95% of recent replies are 403 after more than 50 replies. Older replies carry less weight. |
| `-se` | Stops after consecutive failures reach twice the connection count, with a minimum threshold of 50. |
| `-sa` | Combines both checks and also stops when more than 20% of recent replies are 429. |
| `-maxtime` | Limits total run time in seconds. |
| `-maxtime-job` | Limits time for one directory or position. The next job can still run. |

If Leech stops the entire run itself, it saves available results and returns exit code 1. See [exit codes](output.md#exit-codes).

## Redirects and recursion

Leave redirects off if permission covers only the original host. With `-r`, Leech can contact other domains even though it withholds cookies and credentials from them.

Leech follows up to ten redirects per word and evaluates the last response. It follows redirects on the same server immediately. Requests to other servers and upgrades from HTTP to HTTPS wait until the current pass finishes, so those results appear later.

Directory recursion is off by default. When enabled, it has no depth limit unless one is specified. The default strategy uses redirects that append a slash. Following redirects changes which responses are available for this decision.

## Proxies

Leech supports HTTP and SOCKS5 proxies. The proxy resolves hostnames. Leech ignores the `HTTP_PROXY` environment variable and does not support a TLS connection to the proxy itself.

A replay proxy receives matching requests again after the wordlist finishes, or after each directory during recursion. Replayed requests do not follow redirects. There is no replay after Ctrl-C or a stop caused by `-se`. Replaying can repeat side effects and send sensitive data to another system.

## Pipelining

The default is one outstanding request per connection. Multiple in-flight requests can increase load, and some servers and proxies handle them poorly. If a connection closes early, Leech resends unanswered requests.

Automatic depth changes with observed response timing, connection failures and rate limiting. Its behaviour differs with multiplexing and explicit rate limits. The [benchmark tables](benchmarks.md) distinguish default and pipelined measurements.

## HTTP/2

Leech defaults to HTTP/1.1. With `-http2`, it uses HTTP/2 if the HTTPS server offers it and falls back to HTTP/1.1 otherwise. Up to 32 requests share one connection. Packet loss can delay all requests sharing that connection. The [HTTP/2 client](../src/http/h2/) is unaudited.

## HTTPS

Leech tries Blood's TLS 1.3 library first, then its own [TLS 1.2 client](../src/transport/tls12.blood). Neither has been independently audited. TLS 1.2 support covers ECDHE with AES-GCM or ChaCha20. CBC-only servers, RSA key exchange and older protocol versions are unsupported.

Certificate verification is on by default. A PEM trust file replaces the system roots. Hostname and expiry checks still apply. Disabling verification exposes traffic to interception and modification. See the [security policy](../SECURITY.md) for private reporting.
