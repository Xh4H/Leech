# Networking and limits

[Leech](../README.md) / [Documentation](README.md)

[Limits](#rate-and-time-limits) · [Pauses](#pauses) · [Scope](#staying-in-scope) · [Redirects](#redirects-and-recursion) · [Proxies](#proxies) · [Pipelining](#pipelining) · [HTTP/2](#http2) · [HTTPS](#https)

## Rate and time limits

**Leech has no default rate limit.** A run can overwhelm a small server. The `-rate` limit is shared across connections and threads and includes retries and the six calibration requests.

| Control | Behaviour |
| --- | --- |
| `-sf` | Stops when more than 95% of recent replies are 403 after more than 50 replies. Older replies carry less weight. |
| `-se` | Stops after consecutive failures reach twice the connection count, with a minimum threshold of 50. |
| `-sa` | Combines both checks and also stops when more than 20% of recent replies are 429. |
| `-maxreq` | Never sends more requests than this, counting retries, redirects, calibration and replays. The last ones still get their replies. |
| `-maxdata` | Stops once this many bytes were sent and received. It can go over by 64 KB per thread, and drops replies still under way. |
| `-maxtime` | Limits total run time in seconds. |
| `-maxtime-job` | Limits time for one directory or position. The next job can still run. |

If Leech stops the entire run itself, it saves available results and returns exit code 1. See [exit codes](output.md#exit-codes).

## Pauses

When the target answers 429 Too Many Requests, or 503 with a `Retry-After` header, all connections pause and those words are sent again afterwards. The pause is at least as long as `Retry-After` says. Without that header it is up to 1 s, and up to twice as long each time a pause did not help, with some chance in it so that several runs do not return at once.

Leech stops with exit code 1 when six pauses in a row did not help, or when the target asks for more than 120 s. To treat 429 as a result instead, ask for it with `-mc all` or `-mc 200,429`. For `-sa`, a 429 counts even if its word is sent again.

## Staying in scope

`-scope` names the only servers Leech may connect to. It refuses any other, whether that is the target or a redirect that `-r` would follow.

```sh
leech -u https://app.example.com/FUZZ -w words.txt -r -scope 'app.example.com,*.cdn.example.com,10.0.0.0/8'
```

`example.com` means that host alone, and `*.example.com` every name below it. A host that is not named is still in scope if it resolves to an address or block on the list, and Leech then connects to that address only. Ports do not matter.

A redirect out of scope is not followed, and the redirect itself is judged like any reply. If that only shows once the name is looked up, the word counts as failed. Scope is about connections: a `Host` header given with `-H` is not checked.

`-dry-run` checks the flags, wordlists and scope and prints how many requests the run would send, without connecting to anything.

## Redirects and recursion

Without `-scope`, leave redirects off if permission covers only the original host. With `-r`, Leech can contact other domains even though it withholds cookies and credentials from them.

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
