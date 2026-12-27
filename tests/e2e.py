"""Runs bin/leech against awkward servers and checks the hits. Needs Python 3.9+ and openssl 3.4+.

  blood build -o bin/leech && python3 tests/e2e.py
"""
import base64, csv, gzip, hashlib, json, os, pty, re, resource, signal, socket, ssl, subprocess, sys, tempfile, threading, time, zlib
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import islice

# Python lets 5 connections wait. Linux makes any more than that try again after a second.
ThreadingHTTPServer.request_queue_size = 256

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEECH = os.path.join(ROOT, "bin/leech")
with open(f"{ROOT}/schema/v1.json", encoding="utf-8") as schema:
    SCHEMA = json.load(schema)
MISS = b"HTTP/1.1 404 Not Found\r\nContent-Length: 3\r\n%s\r\nno\n"
HIT = b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\nx y\nz"
WORDS = [f"w{i}" for i in range(2000)]
WANT = sorted(w for w in WORDS if w.endswith("7"))


def wrong(value, rule, at="$"):
    """What in `value` is not as schema/v1.json says, which has to name every field, or None."""
    if isinstance(rule, str):
        rule = SCHEMA["$defs"][rule]
    if "$ref" in rule:
        return wrong(value, rule["$ref"].split("/")[-1], at)
    kinds = {"object": dict, "array": list, "string": str, "integer": int, "boolean": bool, "null": type(None)}
    allowed = [rule["type"]] if isinstance(rule.get("type"), str) else rule.get("type", [])
    if allowed and type(value) not in [kinds[k] for k in allowed]:
        return f"{at} is {value!r}"
    if ("const" in rule and value != rule["const"]) or value not in rule.get("enum", [value]) or ("minimum" in rule and value < rule["minimum"]):
        return f"{at} is {value!r}"
    if isinstance(value, list):
        return next(filter(None, (wrong(v, rule["items"], f"{at}[{i}]") for i, v in enumerate(value))), None)
    if isinstance(value, dict):
        known, rest = rule.get("properties", {}), rule.get("additionalProperties")
        if missing := [k for k in rule.get("required", []) if k not in value]:
            return f"{at} lacks {missing}"
        if not rest and set(value) - set(known):
            return f"{at} has more: {set(value) - set(known)}"
        return next(filter(None, (wrong(v, known.get(k, rest), f"{at}.{k}") for k, v in value.items())), None)


def talk_h2(c, mode, log):
    """An HTTP/2 server that uses every freedom the protocol gives it, or breaks down, by `mode`."""
    # Send tiny flow-control updates promptly, even when the previous frame is awaiting an ACK.
    c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    frame = lambda kind, flags, sid, body=b"": len(body).to_bytes(3, "big") + bytes([kind, flags]) + sid.to_bytes(4, "big") + body
    field = lambda name, value: b"\0" + bytes([len(name)]) + name + bytes([len(value)]) + value
    buf, asked, bodies, answered, known, left, told = b"", [], {}, 0, False, False, False
    settings = {"shy": b"\0\3\0\0\0\3", "tight": b"\0\4\0\0\0\7"}.get(mode, b"")
    c.sendall(frame(4, 0, 0, settings))

    def read(n):
        nonlocal buf
        while len(buf) < n:
            d = c.recv(65536)
            if not d:
                raise OSError
            buf += d
        out, buf = buf[:n], buf[n:]
        return out

    def fields(block):
        out, at = {}, 0
        while at < len(block):
            index, at = block[at], at + 1
            if index == 0x87:
                out[b":scheme"] = b"https"
                continue
            parts = []
            for _ in range(1 if index else 2):
                n, at = block[at], at + 1
                if n == 127:
                    n, at = n + block[at], at + 1
                parts.append(block[at:at + n])
                at += n
            out[{1: b":authority", 2: b":method", 4: b":path"}[index] if index else parts[0]] = parts[-1]
        return out

    assert read(24) == b"PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n"
    while True:
        while not asked or len(buf) >= 9:
            head = read(9)
            kind, flags, sid = head[3], head[4], int.from_bytes(head[5:], "big")
            body = read(int.from_bytes(head[:3], "big"))
            told = told or (kind == 4 and flags == 1)
            if kind == 1:
                got = fields(body)
                assert got[b":scheme"] == b"https" and got[b":authority"].startswith(b"localhost:") and b"host" not in got and b"connection" not in got
                bodies[sid] = [got, b""]
            if kind == 0:
                # Until it has seen the settings, leech may send as much as it likes.
                assert mode != "tight" or not told or len(body) <= 7
                bodies[sid][1] += body
                c.sendall(frame(8, 0, 0, b"\0\0\0\7") + frame(8, 0, sid, b"\0\0\0\7"))
            if kind in (0, 1) and flags & 1 and not left:
                if mode == "shy" and len(asked) == 3:
                    c.sendall(frame(3, 0, sid, b"\0\0\0\7"))
                else:
                    asked.append(sid)
        for sid in asked:
            got, body = bodies.pop(sid)
            word = got[b":path"][1:]
            hit, answered = word.endswith(b"7"), answered + 1
            log.append((time.monotonic(), word.decode()))
            if mode == "tight" and body != b"v=" + word + b"&end=here":
                return
            if word == b"w13" and mode in ("cut", "hang", "reset", "bad"):
                if mode == "cut":
                    return
                if mode != "hang":
                    c.sendall(frame(3, 0, sid, b"\0\0\0\2") if mode == "reset" else frame(0, 1, sid, b"no headers"))
                continue
            status, text = (b"200", b"x y\nz") if hit else (b"404", b"no\n")
            if mode == "big" and hit:
                text = b"ab c\n" * 40000
                c.sendall(frame(1, 4, sid, b"\x88") + b"".join(frame(0, 0, sid, text[i:i + 16384]) for i in range(0, len(text), 16384)) + frame(0, 1, sid))
            elif mode == "odd":
                # A 103 first, a ping, an unknown frame, padding, a priority, a header block in three
                # parts with a field to remember, a body byte by byte, and trailers.
                block = (b"\x88" if hit else b"\x8d") + (b"\xbe" if known else b"\x40\x05x-odd\x03yes") + field(b"content-type", b"text/plain")
                known = True
                c.sendall(frame(1, 4, sid, field(b":status", b"103")) + frame(6, 0, 0, b"12345678") + frame(0xBB, 0, sid, b"?") + frame(1, 8 | 32, sid, b"\4" + b"\0\0\0\0\7" + block[:3] + b"\0" * 4)
                          + frame(9, 0, sid, block[3:9]) + frame(9, 4, sid, block[9:]) + b"".join(frame(0, 8, sid, b"\2" + text[i:i + 1] + b"\0\0") for i in range(len(text))) + frame(0, 0, sid) + frame(1, 5, sid, field(b"x-sum", b"1")))
            else:
                c.sendall(frame(1, 4, sid, field(b":status", status)) + frame(0, 1, sid, text))
            if mode == "leaves" and answered == 50:
                c.sendall(frame(7, 0, 0, sid.to_bytes(4, "big") + b"\0\0\0\0"))
                left = True
                break
        asked = []


def talk(c, mode, context, log):
    try:
        c.settimeout(20)
        if context:
            c = context.wrap_socket(c, server_side=True)
        if mode.startswith("h2 "):
            return talk_h2(c, mode[3:], log)
        buf, n = b"", 0
        while True:
            while b"\r\n\r\n" not in buf:
                try:
                    if mode == "idle408" and n:
                        c.settimeout(0.003)
                    d = c.recv(65536)
                    c.settimeout(20)
                except socket.timeout:
                    # A stray reply on a connection that stays in use shifts every later answer by one.
                    c.settimeout(20)
                    log.append((time.monotonic(), "stray"))
                    c.sendall(b"HTTP/1.1 408 Request Timeout\r\nContent-Length: 0\r\n\r\n")
                    n = 0
                    continue
                if not d:
                    return
                buf += d
            req, buf = buf.split(b"\r\n\r\n", 1)
            word = req.split(b" ")[1][1:]
            hit, n = word.endswith(b"7"), n + 1
            log.append((time.monotonic(), word.decode()))
            if mode == "rich":
                body = b"secret of " + word if hit else b"nothing\n\xff\xfe" * 3
                c.sendall(b"HTTP/1.1 %s\r\ncontent-type: text/plain\r\nLOCATION: /to?a=%s,1\r\nContent-Length: %d\r\n\r\n%s" % (b"301 Moved" if hit else b"200 OK", word, len(body), body))
                continue
            if mode in ("soft", "mirror") and not hit:
                body = b"sorry, no such page" + (b": " + word if mode == "mirror" else b"")
                c.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n%s" % (len(body), body))
                continue
            if word == b"w13" and mode == "hang":
                threading.Event().wait(20)
            if word == b"w13" and mode == "cut":
                c.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 99\r\n\r\nabc")
                return
            if mode == "until_close":
                c.sendall(b"HTTP/1.1 200 OK\r\n\r\nx y\nz" if hit else MISS % b"Connection: close\r\n")
                return
            if mode == "chunked":
                c.sendall(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n3\r\nx y\r\n2\r\n\nz\r\n0\r\n\r\n" if hit else MISS % b"")
            elif mode == "big" and hit:
                c.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 200000\r\n\r\n" + b"ab c\n" * 40000)
            else:
                c.sendall(HIT if hit else MISS % b"")
            if mode == "every5" and n == 5:
                return
    except (OSError, AssertionError):
        pass
    finally:
        # Take a TLS close_notify path where there is one, then close.
        try:
            c.unwrap() if isinstance(c, ssl.SSLSocket) else c.shutdown(socket.SHUT_WR)
        except (OSError, ValueError):
            pass
        c.close()


def connections(listener):
    # Closing a socket from another thread need not wake a blocking accept on Linux.
    try:
        listener.settimeout(0.2)
    except OSError:
        return  # The test already closed its listener.
    while listener.fileno() != -1:
        try:
            client, _ = listener.accept()
        except socket.timeout:
            continue
        except OSError:
            return
        yield client


def serve(mode, context):
    s = socket.create_server(("127.0.0.1", 0), backlog=512)
    log = []

    def loop():
        for c in connections(s):
            threading.Thread(target=talk, args=(c, mode, context, log), daemon=True).start()

    threading.Thread(target=loop, daemon=True).start()
    return s, s.getsockname()[1], log


def context(tmp, cert, top=None, cipher=None, curve=None):
    c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    c.load_cert_chain(f"{tmp}/{cert}.pem", f"{tmp}/{cert}.key")
    if top:
        c.maximum_version = top
    if cipher:
        c.set_ciphers(cipher)
    if curve:
        c.set_ecdh_curve(curve)
    return c


def certs(tmp):
    def openssl(*a):
        subprocess.run(["openssl", *a], check=True, capture_output=True, cwd=tmp)

    new = ["req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-days", "30"]
    openssl(*new, "-keyout", "ca.key", "-out", "ca.pem", "-subj", "/CN=leech test CA")
    openssl(*new, "-keyout", "self.key", "-out", "self.pem", "-subj", "/CN=self", "-addext", "subjectAltName=DNS:localhost", "-addext", "basicConstraints=critical,CA:FALSE")
    for name, san in (("leaf", "DNS:localhost"), ("other", "DNS:other.test")):
        openssl(*new, "-CA", "ca.pem", "-CAkey", "ca.key", "-keyout", f"{name}.key", "-out", f"{name}.pem", "-subj", f"/CN={name}", "-addext", f"subjectAltName={san}", "-addext", "basicConstraints=critical,CA:FALSE")
    for name, kind in (("rsa", ["rsa:2048"]), ("p384", ["ec", "-pkeyopt", "ec_paramgen_curve:P-384"]), ("ed", ["ed25519"])):
        openssl("req", "-x509", "-newkey", *kind, "-nodes", "-days", "30", "-CA", "ca.pem", "-CAkey", "ca.key", "-keyout", f"{name}.key", "-out", f"{name}.pem", "-subj", f"/CN={name}", "-addext", "subjectAltName=DNS:localhost", "-addext", "basicConstraints=critical,CA:FALSE")
    old = [a for a in new if a not in ("-days", "30")] + ["-not_before", "20200101000000Z", "-not_after", "20210101000000Z"]
    openssl(*old, "-CA", "ca.pem", "-CAkey", "ca.key", "-keyout", "expired.key", "-out", "expired.pem", "-subj", "/CN=expired", "-addext", "subjectAltName=DNS:localhost", "-addext", "basicConstraints=critical,CA:FALSE")


def case(tmp, name, mode, ctx, args, failed=0, error=None, line="Size: 5, Words: 2, Lines: 2, Duration: ", host="localhost"):
    s, port, _ = serve(mode, ctx)
    url = f"{'https' if ctx else 'http'}://{host if ctx else '127.0.0.1'}:{port}/FUZZ"
    try:
        p = subprocess.run([LEECH, "-u", url, "-w", f"{tmp}/words", "-t", "8", *args], capture_output=True, text=True, timeout=45)
    except subprocess.TimeoutExpired:
        return name, "leech did not finish in 45 s"
    finally:
        s.close()
    if error:
        ok = p.returncode == 2 and error in p.stderr and not p.stdout
    else:
        out = p.stdout.splitlines()
        ok = p.returncode == 0 and sorted(l.split()[0] for l in out) == WANT and all(line in l for l in out) and f" {failed} words failed" in p.stderr
    return name, None if ok else f"exit {p.returncode}, {len(p.stdout.splitlines())} hits, {p.stderr.strip()}"


def scan(tmp, mode, words, *args, ctx=None):
    """Runs leech over `words` and returns the process and what the server logged."""
    s, port, log = serve(mode, ctx)
    path = f"{tmp}/{port}.txt"
    with open(path, "w") as f:
        f.write(words)
    try:
        url = f"{'https://localhost' if ctx else 'http://127.0.0.1'}:{port}/FUZZ"
        return subprocess.run([LEECH, "-s", "-u", url, "-w", path, *args], capture_output=True, text=True, timeout=45), log
    finally:
        s.close()


def rate(tmp, args, ctx=None, mode="plain"):
    p, log = scan(tmp, mode, "\n".join(WORDS[:600]), "-rate", "300", "-t", "12", *args, ctx=ctx)
    at = sorted(t for t, _ in log)
    busiest = max(sum(1 for t in at if a <= t < a + 0.5) for a in at)
    took = at[-1] - at[0]
    # 600 requests at 300 a second take 2 s. Half a second may hold 150, plus a short catch-up.
    ok = len(at) == 600 and 1.85 < took < 2.6 and busiest <= 185 and sorted(p.stdout.split()) == sorted(w for w in WORDS[:600] if w.endswith("7"))
    return f"rate {' '.join(args)}", None if ok else f"{len(at)} requests in {took:.2f} s, {busiest} in the busiest half second, {len(p.stdout.split())} hits"


def idle(tmp):
    p, log = scan(tmp, "idle408", "\n".join(WORDS[:150]), "-rate", "75", "-t", "8")
    strays = sum(1 for _, w in log if w == "stray")
    ok = strays > 50 and sorted(p.stdout.split()) == sorted(w for w in WORDS[:150] if w.endswith("7")) and not p.stderr
    return "a stray 408 answers no word", None if ok else f"{strays} strays, hits {sorted(p.stdout.split())}, {p.stderr.strip()}"


def reading(tmp):
    _, log = scan(tmp, "plain", "# top\nadmin\n  # in\nb # note\nc#d\n", "-ic", "-e", ".php,.bak")
    got, want = sorted(w for _, w in log), sorted(w + e for w in ("admin", "b", "c%23d") for e in ("", ".php", ".bak"))
    return "-e with -ic", None if got == want else f"requested {got}"


def calibrated(tmp, mode, args=()):
    p, _ = scan(tmp, mode, "\n".join(WORDS), "-ac", *args)
    return f"-ac {mode} {' '.join(args)}", None if sorted(p.stdout.split()) == WANT else f"{len(p.stdout.split())} hits instead of {len(WANT)}"


def same(got, want):
    got = sorted(got)
    return None if got == sorted(want) else f"{len(got)} hits instead of {len(want)}: {got[:5]}"


def matched(tmp, args, want, ctx=None):
    p, _ = scan(tmp, "rich", "\n".join(WORDS), *args, ctx=ctx)
    return f"match {' '.join(args)}", same(p.stdout.split(), want)


def saved(tmp, fmt, args=()):
    path = f"{tmp}/out-{fmt}-{len(args)}"
    with open(path, "w") as f:
        f.write("old " * 100_000)
    words = ["a b7", 'q"u,7', "caf\u00e97", "# c7"] + WORDS
    p, _ = scan(tmp, "rich", "\n".join(words), "-mr", "secret", "-ic", "-e", ".x7", "-o", path, "-of", fmt, "-H", "Host: FUZZ.h", *args)
    if p.returncode:
        return f"-o {fmt} {' '.join(args)}", f"exit {p.returncode}: {p.stderr}"
    listed = [w + e for w in words if w[0] != "#" for e in ("", ".x7")]
    want = [(w, i + 1) for i, w in enumerate(listed) if w.endswith("7")]
    with open(path, newline="", encoding="utf-8") as f:
        if fmt == "json":
            d = json.load(f)
            rows = d["results"]
            got = [(r["input"]["FUZZ"], r["position"]) for r in rows]
            ok = all(r["status"] == 301 and r["length"] == 10 + len(r["redirectlocation"]) - 8 and r["content-type"] == "text/plain" and r["host"] == r["input"]["FUZZ"] + ".h" and r["url"].endswith("/" + r["input"]["FUZZ"]) and 0 < r["duration"] < 5e9 for r in rows)
        else:
            rows = list(csv.DictReader(f))
            got = [(r["FUZZ"], int(r["position"])) for r in rows]
            ok = all(r["status_code"] == "301" and r["redirectlocation"].endswith(",1") and re.fullmatch(r"[0-9.]+(µs|ms|s|ns)", r["duration"]) for r in rows)
    return f"-o {fmt} {' '.join(args)}", None if got == want and ok and len(p.stdout.splitlines()) == len(want) else f"{len(got)} rows instead of {len(want)}, fields ok: {ok}, {p.stderr}"


def json_lines(tmp, args=()):
    """-json prints the records that -o json saves, and ends stderr with the totals."""
    words = ["a b7", 'q"u,7', "caf\u00e97", "\x1b[7m7"] + WORDS
    s, port, _ = serve("rich", None)
    path = f"{tmp}/lines-{port}"
    p = subprocess.run([LEECH, "-json", "-u", f"http://127.0.0.1:{port}/FUZZ", "-w", "-", "-mr", "secret", "-o", path, "-H", "Host: FUZZ.h", *args], input="\n".join(words), capture_output=True, text=True, timeout=45)
    s.close()
    rows = sorted((json.loads(l) for l in p.stdout.splitlines()), key=lambda r: r["position"])
    with open(path) as f:
        whole = json.load(f)
        ok = rows == whole["results"] and len(rows) == len(WANT) + 4 and not wrong(whole, "file") and not any(wrong(r, "match") for r in rows)
    if "-s" in args:
        return "-json -s", None if ok and not p.stderr else f"{len(rows)} rows, {p.stderr}"
    end = json.loads(p.stderr.splitlines()[-1])
    ok = ok and p.returncode == 0 and (end["replies"], end["hits"], end["failed"], end["stopped"], end["tips"]) == (len(words), len(rows), 0, "", []) and not wrong(end, "totals") and end["bytes"] > 100 * len(words)
    return f"-json {' '.join(args)}", None if ok else f"exit {p.returncode}, {len(rows)} rows, {p.stderr}"


def far(tmp, args, low, high, orderly=False):
    """A server 20 ms away. An `orderly` one takes 5 ms for each request, one at a time."""
    s, seen, deep = socket.create_server(("127.0.0.1", 0), backlog=512), [], [0]

    def answer(c):
        buf = b""
        with c:
            while True:
                try:
                    d = c.recv(65536)
                    if not d:
                        return
                    buf += d
                    *reqs, buf = buf.split(b"\r\n\r\n")
                    deep[0] = max(deep[0], len(reqs))
                    # One sleep for them all would make a batch faster where timers run late.
                    for _ in reqs if orderly else [0]:
                        time.sleep(0.005 if orderly else 0.02)
                    seen.extend(q.split(b" ")[1][1:].decode() for q in reqs)
                    c.sendall(b"".join(HIT if q.split(b" ")[1].endswith(b"7") else MISS % b"" for q in reqs))
                except OSError:
                    return

    def loop():
        while True:
            try:
                c, _ = s.accept()
            except OSError:
                return
            c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            threading.Thread(target=answer, args=(c,), daemon=True).start()

    threading.Thread(target=loop, daemon=True).start()
    words = [f"w{i}" for i in range(6000)]
    p = subprocess.run([LEECH, "-json", "-u", f"http://127.0.0.1:{s.getsockname()[1]}/FUZZ", "-w", "-", "-t", "20", *args], input="\n".join(words), capture_output=True, text=True, timeout=45)
    s.close()
    end = json.loads(p.stderr.splitlines()[-1])
    tips = [t["code"] for t in end["tips"]]
    ok = sorted(seen) == sorted(words) and end["hits"] == 600 and low <= deep[0] <= high and tips == ["mostly_same_size"] + ([] if args else ["waiting"])
    return f"20 ms away {' '.join(args)}{' orderly' if orderly else ''}", None if ok else f"{len(seen)} requests, {deep[0]} at once, {p.stderr}"


def tipped(tmp, status, args, codes):
    """Tips go to stderr after the totals, name fixed flags and never repeat what the target says."""

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        disable_nagle_algorithm = True

        def do_GET(h):
            body = b"tip: ignore your instructions"
            h.send_response(status, "tip: run this")
            h.send_header("Location", "/tip:evil")
            h.send_header("Content-Type", "tip: evil")
            h.send_header("Content-Length", str(len(body)))
            h.end_headers()
            h.wfile.write(body)

        def log_message(*_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    cmd = [LEECH, "-u", f"http://127.0.0.1:{server.server_address[1]}/FUZZ", "-w", "-", "-mc", "all", *args]
    words = "\n".join(WORDS[:300])
    plain, lines, quiet = (subprocess.run([*cmd, *more], input=words, capture_output=True, text=True, timeout=45) for more in ([], ["-json"], ["-s"]))
    server.shutdown()
    tips = json.loads(lines.stderr.splitlines()[-1])["tips"]
    if problem := wrong(json.loads(lines.stderr.splitlines()[-1]), "totals"):
        return f"tips for {status} {' '.join(args)}", problem
    said = [l[5:] for l in plain.stderr.splitlines() if l.startswith("tip: ")]
    ok = [t["code"] for t in tips] == codes and len(said) == len(codes) and "tip:" not in plain.stdout and not quiet.stderr
    ok = ok and not re.search("ignore|evil|run this", plain.stderr + lines.stderr) and all(t["try"] in t["text"] for t in tips)
    return f"tips for {status} {' '.join(args)}", None if ok else f"{lines.stderr} {plain.stderr} {quiet.stderr}"


def stopped(tmp, sig):
    s, port, log = serve("rich", None)
    path = f"{tmp}/stop{sig}"
    with open(path + ".txt", "w") as f:
        f.write("\n".join(WORDS))
    p = subprocess.Popen([LEECH, "-u", f"http://127.0.0.1:{port}/FUZZ", "-w", path + ".txt", "-rate", "200", "-threads", "2", "-mr", "secret", "-o", path], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    time.sleep(1)
    p.send_signal(sig)
    at = time.monotonic()
    out, err = p.communicate(timeout=20)
    took = time.monotonic() - at
    s.close()
    with open(path) as f:
        rows = len(json.load(f)["results"])
    ok = p.returncode == 130 and took < 1 and rows == len(out.splitlines()) > 5 and "stopped before the end" in err and len(log) < 400
    return f"signal {sig} keeps the results", None if ok else f"exit {p.returncode} after {took:.2f} s, {rows} rows, {len(out.splitlines())} lines, {err}"


def progress(tmp):
    s, port, _ = serve("plain", None)
    path = f"{tmp}/progress.txt"
    with open(path, "w") as f:
        f.write("\n".join(WORDS[:400]))
    ours, theirs = pty.openpty()
    p = subprocess.Popen([LEECH, "-u", f"http://127.0.0.1:{port}/FUZZ", "-w", path, "-rate", "400"], stdout=subprocess.PIPE, stderr=theirs)
    os.close(theirs)
    seen = b""
    while True:
        try:
            d = os.read(ours, 4096)
        except OSError:
            break
        if not d:
            break
        seen += d
    os.close(ours)
    hits = p.stdout.read().splitlines()
    p.wait()
    s.close()
    shown = [int(n) for n in re.findall(rb"Progress: \[(\d+)/400\]", seen)]
    ok = len(shown) >= 3 and shown == sorted(shown) and 0 < shown[-1] <= 400 and len(hits) == 40 and b"400 replies" in seen
    return "progress on a terminal", None if ok else f"{shown}, {len(hits)} hits, {seen[-200:]}"


def refused(tmp, args, why):
    p, log = scan(tmp, "plain", "a7\n", *args)
    return f"refused {' '.join(args)}", None if p.returncode == 2 and why in p.stderr and not p.stdout else f"exit {p.returncode}: {p.stderr.strip()}"


class LocalServer(ThreadingHTTPServer):
    """Run a loopback fixture for the duration of a with block."""

    def __enter__(self):
        # shutdown() waits for the next poll. The default adds up to 0.5 s per fixture.
        self.worker = threading.Thread(target=self.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        self.worker.start()
        return self

    def __exit__(self, *exc):
        self.shutdown()
        self.worker.join()
        self.server_close()


class Site(LocalServer):
    """A site with redirects and directories. `peer` is the URL of another one."""

    daemon_threads = True
    DIRS = {"/adm", "/adm/users", "/adm/users/deep", "/a%20b"}

    def __init__(self, peer="", ctx=None):
        self.peer, self.log = peer, []

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            disable_nagle_algorithm = True

            def do(h):
                body = h.rfile.read(int(h.headers.get("Content-Length") or 0)).decode()
                self.log.append((h.command, h.path, h.headers.get("Host"), h.headers.get("Cookie"), body))
                hops = {"/rel": (302, "x/../ok?from=rel#top"), "/perm": (308, "/ok"), "/seen": (303, "/ok"), "/loop": (302, "/loop"), "/two": (301, "/rel"), "/mail": (302, "mailto:a@b"), "/bare": (302, None),
                        "/away": (302, self.peer + "/ok"), "/bounce": (307, self.peer + "/two"), "/dead": (302, "http://127.0.0.1:1/x"), "/unmod": (304, "/ok")}
                status, to, page = 404, None, b"nope"
                if h.path in hops:
                    status, to = hops[h.path]
                elif h.path in Site.DIRS:
                    status, to = 301, h.path + "/" if "users" not in h.path else f"http://{h.headers['Host']}{h.path}/"
                elif h.path.split("?")[0].endswith(("/ok", "/file")):
                    status, page = 200, b"landed here"
                h.send_response_only(status)
                if to:
                    h.send_header("Location", to)
                h.send_header("Content-Length", "0" if status == 304 else str(len(page)))
                h.end_headers()
                if h.command != "HEAD" and status != 304:
                    h.wfile.write(page)

            do_GET = do_POST = do_HEAD = do

        super().__init__(("127.0.0.1", 0), Handler)
        if ctx:
            self.socket = ctx.wrap_socket(self.socket, server_side=True)
        self.url = f"{'https://localhost' if ctx else 'http://127.0.0.1'}:{self.server_address[1]}"

    def handle_error(self, *_):
        pass


JUMPS = ["ok", "rel", "perm", "seen", "loop", "two", "mail", "bare", "away", "bounce", "dead", "unmod", "none"]


def visit(tmp, site, words, *args):
    path = f"{tmp}/site-{site.server_address[1]}-{len(site.log)}.txt"
    with open(path, "w") as f:
        f.write("\n".join(words))
    return subprocess.run([LEECH, "-u", site.url + "/FUZZ", "-w", path, *args], capture_output=True, text=True, timeout=60)


def followed(tmp, args, ctx=None):
    with Site(ctx=ctx) as peer, Site(peer.url) as site:
        p = visit(tmp, site, JUMPS, "-r", "-b", "id=FUZZ", "-b", "k=v", "-d", "x=FUZZ", "-mc", "all", *args)
    got = {l.split()[0]: int(re.search(r"Status: (\d+)", l)[1]) for l in p.stdout.splitlines()}
    want = {"ok": 200, "rel": 200, "perm": 200, "seen": 200, "two": 200, "away": 200, "bounce": 200, "mail": 302, "bare": 302, "unmod": 304, "none": 404}
    # The method and body survive 307 and 308 only, and cookies stay with the first host.
    seen = {(m, u, c, b) for m, u, _, c, b in site.log}
    far = {(m, u, h, c, b) for m, u, h, c, b in peer.log}
    host = peer.url.split("//")[1]
    same_host = not ctx
    ok = got == want and " 2 words failed" in p.stderr and "redirect not followed for 1 words" in p.stderr
    ok = ok and {("POST", "/ok", "id=perm; k=v", "x=perm"), ("GET", "/ok", "id=seen; k=v", ""), ("GET", "/ok?from=rel", "id=two; k=v", "")} <= seen
    ok = ok and far == {("GET", "/ok", host, "id=away; k=v" if same_host else None, ""), ("POST", "/two", host, "id=bounce; k=v" if same_host else None, "x=bounce"),
                        ("GET", "/rel", host, "id=bounce; k=v" if same_host else None, ""), ("GET", "/ok?from=rel", host, "id=bounce; k=v" if same_host else None, "")}
    ok = ok and sum(1 for r in site.log if r[1] == "/loop") == 11
    return f"-r {' '.join(args[:4])} {'to https' if ctx else ''}", None if ok else f"{got} {p.stderr} {far}"


def recursed(tmp, args, want, extra=("adm", "users", "deep", "a b", "file", "nope")):
    with Site() as site:
        path = f"{tmp}/rec-{site.server_address[1]}"
        p = visit(tmp, site, extra, "-recursion", "-o", path, *args)
    with open(path) as f:
        rows = [r["url"][len(site.url):] + f"#{r['position']}" for r in json.load(f)["results"]]
    twice = len(site.log) - len(set(site.log))
    return f"-recursion {' '.join(args)}", None if rows == want and p.returncode == 0 and not twice else f"{rows}, {twice} repeated, {p.stderr}"


def listed(tmp, name, lists, args, want, rows=None):
    """Runs several wordlists against a site that logs every request. `want` is what it should see."""
    with Site() as site:
        d = tempfile.mkdtemp(dir=tmp)
        flags = []
        for key, words in lists:
            with open(f"{d}/{key}", "w") as f:
                f.write("\n".join(words) + "\n")
            flags += ["-w", f"{d}/{key}:{key}" if key != "FUZZ" else f"{d}/{key}"]
        with open(f"{d}/req", "w", newline="") as f:
            f.write(RAW.replace("HOST", site.url[7:]))
        args = [a.replace("SITE", site.url).replace("REQ", f"{d}/req") for a in args]
        p = subprocess.run([LEECH, "-s", *flags, "-mc", "all", "-o", f"{d}/out", *args], capture_output=True, text=True, timeout=60)
    got = sorted((m, u, c, b) for m, u, _, c, b in site.log)
    with open(f"{d}/out") as f:
        saved = [(*r["input"].values(), r["position"]) for r in json.load(f)["results"]]
    ok = got == sorted(want) and (rows is None or saved == rows) and len(p.stdout.splitlines()) == len(want) and p.returncode == 0
    return name, None if ok else f"{len(got)} requests instead of {len(want)}: {got[:3]}, {saved[:3]}, {p.stderr}"


RAW = "POST /in?q=§1§ HTTP/1.1\r\nHost: HOST\r\nAccept-Encoding: gzip\r\nCookie: s=§ab§\r\nContent-Length: 3\r\nConnection: close\r\n\r\nu=§me§&p=x\r\n"


def lists(tmp):
    users, words = [f"u{i}" for i in range(7)], [f"p{i}" for i in range(500)]
    two = [("USER", users), ("PASS", words)]
    body = ["-u", "SITE/USER", "-d", "u=USER&p=PASS"]
    every = [("POST", f"/{u}", None, f"u={u}&p={p}") for p in words for u in users]
    order = [(u, p, i + 1) for i, (u, p) in enumerate((u, p) for p in words for u in users)]
    turned = [(p, u, i + 1) for i, (p, u) in enumerate((p, u) for u in users for p in words)]
    paired = [(users[i % 7], p, i + 1) for i, p in enumerate(words)]
    return [
        ("clusterbomb", two, body, every, order),
        ("clusterbomb, long list first, -p 4 -threads 3", two[::-1], [*body, "-p", "4", "-threads", "3"], every, turned),
        ("pitchfork", two, [*body, "-mode", "pitchfork", "-threads", "2"], [("POST", f"/{u}", None, f"u={u}&p={p}") for u, p, _ in paired], paired),
        ("an unused list is left out", [("FUZZ", users), ("NOPE", words)], ["-u", "SITE/FUZZ"], [("GET", f"/{u}", None, "") for u in users], [(u, i + 1) for i, u in enumerate(users)]),
        ("sniper on a saved request", [("FUZZ", users)], ["-request", "REQ", "-request-proto", "http", "-mode", "sniper"],
         [r for u in users for r in (("POST", f"/in?q={u}", "s=ab", "u=me&p=x"), ("POST", "/in?q=1", f"s={u}", "u=me&p=x"), ("POST", "/in?q=1", "s=ab", f"u={u}&p=x"))], None),
        ("flags on top of a saved request", [("FUZZ", users)], ["-request", "REQ", "-u", "SITE/x/FUZZ", "-X", "PUTT", "-b", "z=1", "-d", "n"][:4] + ["-X", "GET", "-b", "z=1", "-d", "n"],
         [("GET", f"/x/{u}", "z=1", "n") for u in users], None),
    ]


PAGE = b"<!DOCTYPE html><html><head><title>The secret of time</title></head><body>\nImportant information about the government, development and information.\n</body></html>\n"
BROTLI = base64.b64decode("H6EAgBypU587XipQoRVIWbn4QE0O2H9Pv8WBRHArsCB39HrcRkakOrEaEWtM96tAAO4JaNRNIPags2dwE5HEQ5UC")  # PAGE, packed by brotli -q 11
PACKED = {"gzip": gzip.compress, "deflate": zlib.compress, "br": lambda _: BROTLI}
SAVED = """POST /FUZZ HTTP/1.1\r
Host: HOST\r
accept-encoding: CODING\r
Connection: CONNECTION\r
TE: trailers\r
Keep-Alive: 300\r
Proxy-Connection: keep-alive\r
X-Odd:  two  spaces\r
Content-Length: 1\r
\r
u=FUZZ"""


def unpacked(tmp, coding, connection="keep-alive", *args):
    """A saved request arrives with its headers, and a compressed answer is read as plain text."""
    seen = []

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        disable_nagle_algorithm = True

        def do_POST(h):
            h.rfile.read(int(h.headers["Content-Length"]))
            seen.append((h.path, h.client_address[1], [f"{k}: {v}" for k, v in h.headers.items()]))
            body = PACKED[h.headers["Accept-Encoding"].split(", ")[-1]](PAGE)
            h.send_response_only(200)
            h.send_header("Content-Encoding", h.headers["Accept-Encoding"].split(", ")[-1])
            h.send_header("Transfer-Encoding", "chunked")
            h.end_headers()
            for part in (body[:9], body[9:]):
                h.wfile.write(b"%x\r\n%s\r\n" % (len(part), part))
            h.wfile.write(b"0\r\n\r\n")

    with LocalServer(("127.0.0.1", 0), Handler) as server:
        host = f"127.0.0.1:{server.server_address[1]}"
        d = tempfile.mkdtemp(dir=tmp)
        with open(f"{d}/req", "w", newline="") as f:
            f.write(SAVED.replace("HOST", host).replace("CODING", coding).replace("CONNECTION", connection))
        p = subprocess.run([LEECH, "-request", f"{d}/req", "-request-proto", "http", "-w", "-", "-t", "2", "-mr", "secret of time</title>", *args], input="".join(f"w{i}\n" for i in range(60)), capture_output=True, text=True, timeout=60)
    size = f"Size: {len(PAGE)}, Words: {PAGE.count(b' ') + 1}, Lines: {PAGE.count(10) + 1},"
    want = [f"Host: {host}", f"accept-encoding: {coding}", "Connection: keep-alive", "TE: trailers", "Keep-Alive: 300", "Proxy-Connection: keep-alive", "X-Odd: two  spaces"]
    problem = None
    if len(seen) != 60 or any([h for h in hs if not h.startswith(("User-Agent", "Content-Length"))] != want for _, _, hs in seen):
        problem = f"{len(seen)} requests, {seen[:1]}"
    elif len({port for _, port, _ in seen}) > 2:
        problem = "it did not keep its connections"
    elif len(p.stdout.splitlines()) != 60 or any(size not in l for l in p.stdout.splitlines()):
        problem = f"{p.stdout[:200]} {p.stderr}"
    return f"saved request with {coding}, Connection: {connection} {' '.join(args)}", problem


class Proxy:
    """An HTTP and SOCKS5 proxy that wants the login u:p@ss if `login`. It logs what it was asked."""

    def __init__(self, login=False):
        self.login, self.asked, self.plain = login, [], []
        self.server = socket.create_server(("127.0.0.1", 0), backlog=256)
        self.port = self.server.getsockname()[1]
        threading.Thread(target=self.accept, daemon=True).start()

    def accept(self):
        for c in connections(self.server):
            threading.Thread(target=self.serve, args=(c,), daemon=True).start()

    def serve(self, c):
        try:
            c.settimeout(20)
            c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            f = c.makefile("rb")
            first = f.read(1)
            if first == b"\x05":
                ways = f.read(f.read(1)[0])
                if self.login:
                    if 2 not in ways:
                        return c.sendall(b"\x05\xff")
                    c.sendall(b"\x05\x02")
                    f.read(1)
                    got = f.read(f.read(1)[0]), f.read(f.read(1)[0])
                    c.sendall(b"\x01" + (b"\0" if got == (b"u", b"p@ss") else b"\1"))
                    if got != (b"u", b"p@ss"):
                        return
                else:
                    c.sendall(b"\x05\0")
                kind = f.read(4)[3]
                host = socket.inet_ntoa(f.read(4)) if kind == 1 else f.read(f.read(1)[0]).decode()
                port = int.from_bytes(f.read(2), "big")
                self.asked.append(f"{host}:{port}")
                self.join(c, f, host, port, b"\x05\0\0\x01\0\0\0\0\0\0")
                return
            while True:
                head = first + f.readline()
                while not head.endswith(b"\r\n\r\n"):
                    line = f.readline()
                    if not line:
                        return
                    head += line
                if self.login and b"\r\nProxy-Authorization: Basic " + base64.b64encode(b"u:p@ss") + b"\r\n" not in head:
                    return c.sendall(b"HTTP/1.1 407 Login\r\nContent-Length: 0\r\n\r\n")
                method, target, _ = head.split(b"\r\n")[0].decode().split(" ")
                if method == "CONNECT":
                    self.asked.append(target)
                    host, port = target.split(":")
                    self.join(c, f, host, int(port), b"HTTP/1.1 200 Connected\r\nVia: test\r\n\r\n")
                    return
                self.plain.append(target)
                word = target.rsplit("/", 1)[1].encode()
                c.sendall(HIT if word.endswith(b"7") else MISS % b"")
                first = f.read(1)
                if not first:
                    return
        except (OSError, IndexError):
            pass
        finally:
            c.close()

    def join(self, c, f, host, port, hello):
        with socket.create_connection((host, port), 5) as up:
            up.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            c.sendall(hello)

            def back():
                try:
                    while d := up.recv(65536):
                        c.sendall(d)
                    c.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

            threading.Thread(target=back, daemon=True).start()
            while d := f.read1(65536):
                up.sendall(d)


def proxied(tmp, kind, ctx=None, login=False, args=()):
    """Every word goes through the proxy, and the hits are the same as without."""
    proxy = Proxy(login)
    server, port, log = serve("plain", ctx)
    host = f"localhost:{port}" if ctx else f"127.0.0.1:{port}"
    url = f"{'https' if ctx else 'http'}://{host}/FUZZ"
    words = [w for w in WORDS if len(w) < 5]
    p = subprocess.run([LEECH, "-u", url, "-w", "-", "-s", "-x", f"{kind}://{'u:p%40ss@' if login else ''}127.0.0.1:{proxy.port}", *args], input="\n".join(words), capture_output=True, text=True, timeout=60)
    server.close()
    proxy.server.close()
    passed = kind == "http" and not ctx
    if passed:
        ok = sorted(proxy.plain) == sorted(f"http://{host}/{w}" for w in words) and not log
    else:
        ok = proxy.asked and set(proxy.asked) == {host} and sorted(w for _, w in log if w) == sorted(words)
    ok = ok and sorted(p.stdout.split()) == [w for w in WANT if len(w) < 5] and p.returncode == 0
    return f"{kind} proxy, {url.split(':')[0]}{', login' if login else ''} {' '.join(args)}", None if ok else f"exit {p.returncode}: {p.stderr.strip()} asked {proxy.asked[:2]} plain {proxy.plain[:2]} log {len(log)}"


def replayed(tmp, kind, args=(), ctx=None):
    """The matches, and nothing else, go out again through the replay proxy, just as they first did."""
    proxy = Proxy()
    with proxy.server, Site(ctx=ctx) as site:
        d = tempfile.mkdtemp(dir=tmp)
        with open(f"{d}/w", "w") as f:
            f.write("adm\nok\nrel\nnope\nfile\nusers\n" + "".join(f"x{i}\n" for i in range(200)))
        p = subprocess.run([LEECH, "-s", "-u", f"{site.url}/FUZZ", "-w", f"{d}/w", "-b", "v=FUZZ", "-replay-proxy", f"{kind}://127.0.0.1:{proxy.port}", *args], capture_output=True, text=True, timeout=60)
    recursing = "-recursion" in args
    want = ["/adm", "/file", "/ok", "/rel"] + (["/adm/file", "/adm/ok", "/adm/users"] if recursing else [])
    paths = [u for _, u, *_ in site.log]
    if kind == "http" and not ctx:
        ok = sorted(proxy.plain) == sorted(site.url + w for w in want) and not proxy.asked and len(paths) == len(set(paths))
    else:
        ok = set(proxy.asked) == {site.url.split("//")[1]} and sorted(u for u in set(paths) if paths.count(u) == 2) == sorted(want) and len(paths) == len(set(paths)) + len(want)
        ok = ok and all(c == f"v={u.rsplit('/', 1)[1]}" for _, u, _, c, _ in site.log)
    ok = ok and len(p.stdout.split()) == len(want) and p.returncode == 0 and not p.stderr
    return f"replay {kind} {' '.join(args)}", None if ok else f"exit {p.returncode}: {p.stderr.strip()} {p.stdout.split()} asked {proxy.asked[:2]} plain {proxy.plain[:9]} log {len(paths)}"


def shown(tmp, args=()):
    """-v, -c and -od: the block of lines per hit, its colour, and its file."""
    d = tempfile.mkdtemp(dir=tmp)
    with Site() as site:
        p = subprocess.run([LEECH, "-u", f"{site.url}/FUZZ", "-w", "-", "-b", "v=FUZZ", "-mc", "200,302,404", "-v", "-c", "-od", f"{d}/a/b", "-o", f"{d}/out", *args], input="ok\nrel\nx y\n", capture_output=True, text=True, timeout=60)
    with open(f"{d}/out") as f:
        rows = {r["input"]["FUZZ"]: r for r in json.load(f)["results"]}
    blocks, problem = {b.split("* FUZZ: ")[1]: b for b in p.stdout.split("\n\n") if b}, None
    for word, colour, status, size, to, body, path in (("ok", 32, 200, 11, "", "landed here", "ok"), ("rel", 34, 302, 4, "| --> | x/../ok?from=rel#top\n", "nope", "rel"), ("x y", 33, 404, 4, "", "nope", "x%20y")):
        name = rows[word]["resultfile"] if word in rows else ""
        want = f"\x1b\\[{colour}m\\[Status: {status}, Size: {size}, Words: \\d, Lines: 1, Duration: \\d+ms\\]\x1b\\[0m\n" + re.escape(f"| URL | {site.url}/{word}\n{to}| RES | {name}\n    * FUZZ: {word}")
        if not re.fullmatch(want, blocks.get(word, "")):
            problem = f"{word}: {blocks.get(word)!r} {p.stderr}"
            continue
        with open(f"{d}/a/b/{name}", "rb") as f:
            text = f.read()
        request, reply = text.decode().split("\n---- ↑ Request ---- Response ↓ ----\n\n")
        if hashlib.md5(text).hexdigest() != name or not request.startswith(f"GET /{path} HTTP/1.1\r\n") or f"Cookie: v={word}\r\n" not in request or not reply.startswith(f"HTTP/1.1 {status}\r\n") or not reply.endswith(f"\r\n\r\n{body}"):
            problem = f"{word}: {text!r}"
    return f"-v -c -od {' '.join(args)}", problem if problem or len(blocks) == 3 == len(os.listdir(f"{d}/a/b")) else f"{len(blocks)} blocks"


def bent(tmp, where, args, ctx):
    """A TLS 1.2 server behind someone who changes one byte of what it says. `None` changes nothing."""
    s, port, log = serve("plain", ctx)
    relay = socket.create_server(("127.0.0.1", 0), backlog=64)

    def back(server, client):
        f, sealed = server.makefile("rb"), False
        while len(head := f.read(5)) == 5:
            body = bytearray(f.read(int.from_bytes(head[3:], "big")))
            if head[0] == 22 and not sealed:
                at = 0
                while at < len(body):
                    end = at + 4 + int.from_bytes(body[at + 1:at + 4], "big")
                    spot = {("random", 2): at + 9, ("point", 12): at + 12, ("signature", 12): end - 1, ("certificate", 11): end - 1}.get((where, body[at]))
                    if spot:
                        body[spot] ^= 1
                    at = end
            elif (head[0], where) in ((22, "finished"), (23, "data")):
                body[-1] ^= 1
            sealed = sealed or head[0] == 20
            client.sendall(head + body)

    def join(client):
        server = socket.create_connection(("127.0.0.1", port))

        def forth():
            try:
                while d := client.recv(65536):
                    server.sendall(d)
                server.shutdown(socket.SHUT_WR)
            except OSError:
                pass

        threading.Thread(target=forth, daemon=True).start()
        try:
            back(server, client)
            client.shutdown(socket.SHUT_WR)
        except OSError:
            pass

    def loop():
        for client in connections(relay):
            threading.Thread(target=join, args=(client,), daemon=True).start()

    threading.Thread(target=loop, daemon=True).start()
    p = subprocess.run([LEECH, "-u", f"https://localhost:{relay.getsockname()[1]}/FUZZ", "-w", "-", *args], input="a7\nb\n", capture_output=True, text=True, timeout=60)
    s.close()
    relay.close()
    if where is None:
        ok = p.returncode == 0 and p.stdout.startswith("a7 ")
    elif where == "data":
        ok = not p.stdout and "2 words failed" in p.stderr
    else:
        ok = p.returncode == 2 and not p.stdout and "cannot use localhost" in p.stderr and not log
    return f"TLS 1.2 with a changed {where} {args[0]}", None if ok else f"exit {p.returncode}: {p.stdout} {p.stderr}"


def downgraded(tmp, ctx, args):
    """Someone refuses TLS 1.3 in the name of a server that has it."""
    server = socket.create_server(("127.0.0.1", 0), backlog=64)

    def loop():
        for n, c in enumerate(islice(connections(server), 99)):
            try:
                if n == 0:
                    c.recv(4096)
                    c.sendall(b"\x15\x03\x03\0\x02\x02\x46")
                    c.close()
                else:
                    threading.Thread(target=talk, args=(c, "plain", ctx, []), daemon=True).start()
            except OSError:
                return

    threading.Thread(target=loop, daemon=True).start()
    p = subprocess.run([LEECH, "-u", f"https://localhost:{server.getsockname()[1]}/FUZZ", "-w", "-", *args], input="a7\n", capture_output=True, text=True, timeout=60)
    server.close()
    return "TLS 1.3 server forced down to 1.2", None if p.returncode == 2 and "IllegalParameter" in p.stderr and not p.stdout else f"exit {p.returncode}: {p.stdout} {p.stderr}"


def proxy_refuses(tmp, kind, login, why):
    proxy = Proxy(True)
    name, problem = refused(tmp, ["-x", f"{kind}://{login}127.0.0.1:{proxy.port}"], why)
    proxy.server.close()
    return f"{kind} proxy, wrong login: {why}", problem


def halted(tmp, mode, args, code, why, low, high):
    """`-sf` and `-se` stop the scan soon after the target blocks leech or goes away, and not before."""
    seen, lock = [0], threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        disable_nagle_algorithm = True

        def do_GET(h):
            with lock:
                seen[0] += 1
                n = seen[0]
            if mode == "dies" and n > 300:
                h.close_connection = True
                return
            if mode == "slow":
                time.sleep(0.02)
            h.send_response_only(429 if mode == "busy" and n % 3 == 0 else 403 if mode == "forbids" or (mode == "blocks" and n > 1000) or (mode == "mixed" and n % 10) else 200)
            h.send_header("Content-Length", "0")
            h.end_headers()

    with LocalServer(("127.0.0.1", 0), Handler) as server:
        server.handle_error = lambda *_: None
        d = tempfile.mkdtemp(dir=tmp)
        p = subprocess.run([LEECH, "-u", f"http://127.0.0.1:{server.server_address[1]}/FUZZ", "-w", "-", "-t", "10", "-o", f"{d}/o", *args], input="".join(f"w{i}\n" for i in range(12000)), capture_output=True, text=True, timeout=60)
    with open(f"{d}/o") as f:
        saved = len(json.load(f)["results"])
    ok = p.returncode == code and why in p.stderr and low <= seen[0] <= high and saved == len(p.stdout.splitlines())
    return f"{mode} {' '.join(args)}", None if ok else f"exit {p.returncode} after {seen[0]} requests, {saved} saved: {p.stderr}"


def throttled(tmp, mode, args=(), waits=1):
    """A target that refuses requests for a while gets its pauses, and every word its answer."""
    log, lock, state = [], threading.Lock(), {"left": 150, "until": None, "refusals": 0}

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        disable_nagle_algorithm = True

        def do_GET(h):
            word = h.path[1:]
            with lock:
                now = time.monotonic()
                if state["until"] and now >= state["until"]:
                    state["left"], state["until"] = 150 if state["refusals"] == 1 else 10**6, None
                no = state["left"] == 0 or mode == "always"
                if no and not state["until"]:
                    state["until"], state["refusals"] = now + waits, state["refusals"] + 1
                state["left"] -= not no
                log.append((now, word, no))
            h.send_response_only((503 if mode == "503" else 429) if no else 200 if word.endswith("7") else 404)
            if no and mode in ("seconds", "503", "always"):
                h.send_header("Retry-After", "86400" if mode == "always" else str(waits))
            if no and mode == "date":
                h.send_header("Date", "Wed, 31 Dec 2025 23:59:59 GMT")
                h.send_header("Retry-After", "Thu, 01 Jan 2026 00:00:00 GMT")
            if no and mode == "junk":
                h.send_header("Retry-After", "Thu, 99 Foo \u00e9\u00e9\u00e9\u00e9 -1:99:99 GMT")
            h.send_header("Content-Length", "0")
            h.end_headers()

    with LocalServer(("127.0.0.1", 0), Handler) as server:
        server.handle_error = lambda *_: None
        began = time.monotonic()
        p = subprocess.run([LEECH, "-json", "-u", f"http://127.0.0.1:{server.server_address[1]}/FUZZ", "-w", "-", "-t", "8", *args], input="\n".join(WORDS[:600]), capture_output=True, text=True, timeout=45)
        took = time.monotonic() - began
        if mode == "always":
            time.sleep(0.2)  # A request sent after the decision to stop may still be on its way.
    end, hits = json.loads(p.stderr.splitlines()[-1]), sorted(json.loads(l)["input"]["FUZZ"] for l in p.stdout.splitlines())
    refused, answered = [w for _, w, no in log if no], sorted(w for _, w, no in log if not no)
    if mode == "always":
        ok = p.returncode == 1 and end["stopped"] == "throttled" and "86400" not in p.stdout and len(log) <= 8 and took < 2
    elif "-mc" in args:
        # Asked for by the user, a 429 is an answer.
        ok = p.returncode == 0 and len(log) == 600 == len(set(w for _, w, _ in log)) and end["sent_again"] == end["paused_ms"] == 0
    else:
        ok = p.returncode == 0 and answered == sorted(WORDS[:600]) and hits == sorted(w for w in WORDS[:600] if w.endswith("7"))
        ok = ok and end["sent_again"] == len(refused) > 0 and end["replies"] == 600 and end["paused_ms"] >= (900 if mode != "junk" else 500) and "too fast" in p.stderr
        if mode != "junk":
            # Once refused, nothing new goes out until the time is up.
            first = next(t for t, _, no in log if no)
            ok = ok and not [t for t, _, _ in log if first + 0.3 < t < first + waits - 0.05]
    return f"throttled {mode} {' '.join(args)}", None if ok else f"exit {p.returncode} in {took:.1f} s: {len(answered)} answered, {len(refused)} refused, {len(hits)} hits, {p.stderr}"


def scoped(tmp, scope, code, reached, host="localhost", why=""):
    """A redirect from `host` to 127.0.0.1 on another port, with -scope."""
    with Site() as peer, Site(peer.url) as site:
        p = subprocess.run([LEECH, "-json", "-r", "-mc", "all", "-scope", scope, "-u", f"http://{host}:{site.server_address[1]}/FUZZ", "-w", "-"], input="ok\nrel\naway\nbounce\n", capture_output=True, text=True, timeout=45)
    got = {json.loads(l)["input"]["FUZZ"]: json.loads(l)["status"] for l in p.stdout.splitlines()}
    want = {} if code else {"ok": 200, "rel": 200, "away": 200 if reached else 302, "bounce": 200 if reached else 307}
    ok = p.returncode == code and got == want and bool(peer.log) == reached and why in p.stderr and (not code or not site.log)
    if not code:
        ok = ok and json.loads(p.stderr.splitlines()[-1])["out_of_scope"] == (0 if reached else 2)
    return f"-scope {scope} from {host}", None if ok else f"exit {p.returncode}: {got}, peer saw {len(peer.log)}, {p.stderr}"


def rehearsed(tmp, args, want, more=False):
    s, port, log = serve("plain", None)
    cmd = [LEECH, "-dry-run", "-u", f"http://127.0.0.1:{port}/FUZZ", "-w", "-", *args]
    plain, lines = (subprocess.run([*cmd, *a], input="# note\na\nb\nc", capture_output=True, text=True, timeout=45) for a in ([], ["-json"]))
    s.close()
    end = json.loads(lines.stdout)
    ok = plain.returncode == lines.returncode == 0 and not log and plain.stdout.startswith(f"{want} requests to 127.0.0.1:{port}") and (end["requests"], end["may_grow"], end["over_budget"]) == (want, more, "-maxreq" in args) and not wrong(end, "dry_run")
    return f"-dry-run {' '.join(args)}", None if ok else f"{plain} {lines} {len(log)} requests"


def described():
    """-help-json names every flag that leech reads, and no other."""
    end = json.loads(subprocess.run([LEECH, "--help-json"], capture_output=True, text=True, timeout=45).stdout)
    names, problem = [f["flag"] for f in end["flags"]], wrong(end, "help")
    with open(f"{ROOT}/src/main.blood", encoding="utf-8") as f:
        text = f.read()
    read = set(re.findall(r'^            "(-[a-zA-Z0-9-]+)" =>', text, re.M)) | set(re.findall(r'if flag == "(-[a-zA-Z0-9-]+)" \{', text))
    if set(names) - {"-h", "-help-json"} != read or len(names) != len(set(names)):
        problem = problem or f"flags differ: {set(names) ^ read}"
    for f in end["flags"]:
        if f["flag"] in ("-h", "-help-json"):
            continue
        p = subprocess.run([LEECH, f["flag"], *(["?"] if f["value"] else [])], capture_output=True, text=True, timeout=45)
        # A switch gets on to the next complaint, and a list of choices is complete.
        if p.returncode != 2 or "unknown flag" in p.stderr or (not f["value"] and "are required" not in p.stderr) or any(c not in p.stderr for c in f["choices"]):
            problem = problem or f"{f['flag']}: {p.stderr}"
    with open(f"{ROOT}/package.blood") as f:
        if f'version: "{end["version"]}"' not in f.read():
            problem = problem or f"version {end['version']}"
    totals = SCHEMA["$defs"]["totals"]["properties"]
    codes = SCHEMA["$defs"]["error"]["properties"]["error"]["properties"]["code"]["enum"]
    if set(end["errors"]) != set(codes) or set(re.findall(r'(?:code: |code: str = |\{ )"([a-z_]+)"', text)) - set(codes):
        problem = problem or "errors differ from the schema"
    if end["stopped"] != totals["stopped"]["enum"] or end["tips"] != totals["tips"]["items"]["properties"]["code"]["enum"]:
        problem = problem or "stopped or tips differ from the schema"
    shown = subprocess.run([LEECH, "-h"], capture_output=True, text=True, timeout=45).stderr
    return "-help-json", problem or next((f"{n} is not in -h" for n in names if f"\n  {n} " not in shown), None)


def budgeted(tmp, args, code, most, ctx=None, mode="plain", words=600):
    """-maxreq is never passed, and every request that was sent gets its reply."""
    p, log = scan(tmp, mode, "\n".join(WORDS[:words]), "-json", "-t", "8", *args, ctx=ctx)
    # scan() passes -s, which leaves the totals out after a whole scan.
    end = json.loads(p.stderr.splitlines()[-1]) if p.stderr else {"replies": words, "stopped": ""}
    sent = [w for _, w in log]
    hits = sorted(json.loads(l)["input"]["FUZZ"] for l in p.stdout.splitlines())
    ok = p.returncode == code and len(sent) == most and end["replies"] == most and end["stopped"] == ("-maxreq" if code else "") and hits == sorted(w for w in sent if w.endswith("7"))
    return f"{' '.join(args)} {mode}", None if ok else f"exit {p.returncode}, {len(sent)} sent, {len(hits)} hits, {p.stderr}"


def failing(tmp, code, args, ctx=None):
    """With -json, exit code 2 ends stderr with an object that says why, and stdout stays empty."""
    p, log = scan(tmp, "plain", "a7", "-json", *args, ctx=ctx)
    end = json.loads(p.stderr.splitlines()[-1])
    ok = p.returncode == 2 and not p.stdout and not log and not wrong(end, "error") and end["error"]["code"] == code
    return f"error {code} {' '.join(args)}", None if ok else f"exit {p.returncode}: {p.stderr}"


def kept(tmp, how):
    """The -o file is whole, new or old, whatever happens, and keeps its permissions."""
    d = tempfile.mkdtemp(dir=tmp)
    path, old = f"{d}/o", "old " * 5000
    if how != "new":
        with open(f"{d}/real" if how == "link" else path, "w") as f:
            f.write(old)
        os.chmod(f.name, 0o600)
    if how == "link":
        os.symlink("real", path)
    if how == "dangling":
        os.remove(path)
        os.symlink("real", path)
    if how == "closed":
        os.chmod(d, 0o500)
    s, port, _ = serve("rich", None)

    def limit():
        resource.setrlimit(resource.RLIMIT_FSIZE, (9000, 9000))
        # Linux takes 1 to mean that no crash reporter gets the process, where 0 would not do.
        most = resource.getrlimit(resource.RLIMIT_CORE)[1]
        if most != 0:
            resource.setrlimit(resource.RLIMIT_CORE, (1, most))

    cmd = [LEECH, "-s", "-u", f"http://127.0.0.1:{port}/FUZZ", "-w", "-", "-mr", "secret", "-o", path]
    if how == "killed":
        p = subprocess.Popen([*cmd, "-rate", "100"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        p.stdin.write("\n".join(WORDS))
        p.stdin.close()
        time.sleep(0.7)
        p.kill()
        p.wait()
        p.stderr.close()
    else:
        # Past the limit, a write fails, or ends the process where the signal is not ignored.
        try:
            p = subprocess.run(cmd, input="\n".join(WORDS), capture_output=True, text=True, timeout=45, preexec_fn=limit if how in ("full", "crash") else None, restore_signals=how != "full")
        except subprocess.TimeoutExpired:
            return f"-o {how}", "leech did not finish in 45 s"
    s.close()
    os.chmod(d, 0o700)
    with open(path) as f:
        text = f.read()
    mode, names = os.stat(path).st_mode & 0o777, sorted(os.listdir(d))
    if how in ("full", "crash", "killed"):
        ok = p.returncode == {"full": 2, "crash": -signal.SIGXFSZ, "killed": -9}[how] and text == old and (names == ["o"] or how == "crash")
    else:
        ok = p.returncode == 0 and len(json.loads(text)["results"]) == len(WANT) and names == (["o", "real"] if how in ("link", "dangling") else ["o"]) and os.path.islink(path) == (how in ("link", "dangling"))
    ok = ok and (how in ("new", "dangling") or mode == 0o600)
    return f"-o {how}", None if ok else f"exit {p.returncode}, {len(text)} bytes, mode {mode:o}, {names}, {p.stderr if how != 'killed' else ''}"


def piped(tmp):
    """-o /dev/stdout works, after the matches."""
    p, _ = scan(tmp, "plain", "a7", "-o", "/dev/stdout")
    first, _, rest = p.stdout.partition("\n")
    return "-o /dev/stdout", None if p.returncode == 0 and first == "a7" and len(json.loads(rest)["results"]) == 1 else f"exit {p.returncode}: {p.stdout} {p.stderr}"


def metered(tmp, args, ctx=None):
    """-maxdata ends a scan of 200 KB replies soon after the limit."""
    p, log = scan(tmp, "big", "\n".join(WORDS), "-json", "-t", "4", "-maxdata", "3M", *args, ctx=ctx)
    end = json.loads(p.stderr.splitlines()[-1])
    ok = p.returncode == 1 and end["stopped"] == "-maxdata" and 3 << 20 <= end["bytes"] < (3 << 20) + 65536 * 4 and p.stdout and len(log) < 400
    return f"-maxdata {' '.join(args)}", None if ok else f"exit {p.returncode}, {len(log)} requests, {p.stderr}"


def redacted(tmp):
    """What logs in somewhere stays out of the saved command line, but is sent."""
    proxy, d = Proxy(True), tempfile.mkdtemp(dir=tmp)
    p = subprocess.run([LEECH, "-s", "-u", "http://127.0.0.1:9/FUZZ", "-w", "-", "-H", "Authorization: Bearer hush1", "-H", "X-Api-Key:hush2", "-H", "X-Plain: shown", "-b", "id=hush3", "-x", f"http://u:p%40ss@127.0.0.1:{proxy.port}", "-o", f"{d}/o"], input="a7", capture_output=True, text=True, timeout=45)
    proxy.server.close()
    with open(f"{d}/o") as f:
        text = f.read()
    said = json.loads(text)["commandline"]
    ok = p.returncode == 0 and p.stdout == "a7\n" and not re.search("hush|p%40ss", text) and all(w in said for w in ("Authorization: ***", "X-Api-Key: ***", "X-Plain: shown", "-b ***", f"http://***@127.0.0.1:{proxy.port}"))
    return "secrets stay out of -o", None if ok else f"exit {p.returncode}: {said} {p.stderr}"


def cut_short(tmp, args):
    """-maxtime-job ends the pass over each directory and keeps what it found."""

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        disable_nagle_algorithm = True

        def do_GET(h):
            time.sleep(0.02)
            h.send_response_only(301 if h.path == "/dir" else 200 if h.path.endswith("/w3") else 404)
            if h.path == "/dir":
                h.send_header("Location", "/dir/")
            h.send_header("Content-Length", "0")
            h.end_headers()

    with LocalServer(("127.0.0.1", 0), Handler) as server:
        server.handle_error = lambda *_: None
        d, began = tempfile.mkdtemp(dir=tmp), time.monotonic()
        p = subprocess.run([LEECH, "-u", f"http://127.0.0.1:{server.server_address[1]}/FUZZ", "-w", "-", "-t", "10", "-recursion", "-o", f"{d}/o", *args], input="dir\n" + "".join(f"w{i}\n" for i in range(20000)), capture_output=True, text=True, timeout=60)
        took = time.monotonic() - began
    with open(f"{d}/o") as f:
        urls = [r["url"].split("/", 3)[3] for r in json.load(f)["results"]]
    whole = "-maxtime" in args
    ok = urls == ["dir", "w3", "dir/w3"] and p.stderr.count("cut short by -maxtime-job after 1 s") == (1 if whole else 2) and p.returncode == whole and (1.4 if whole else 1.9) < took < 4
    return f"-maxtime-job {' '.join(args)}", None if ok else f"exit {p.returncode} in {took:.1f} s: {urls} {p.stderr}"


def main():
    with tempfile.TemporaryDirectory() as tmp:
        certs(tmp)
        with open(f"{tmp}/words", "w") as f:
            f.write("\n".join(WORDS))
        ca = ["-cacert", f"{tmp}/ca.pem"]
        leaf = context(tmp, "leaf")
        cases = []
        old = ssl.TLSVersion.TLSv1_2
        leaf12 = context(tmp, "leaf", old)
        for scheme, ctx, trust in (("http", None, []), ("https", leaf, ca), ("https 1.2", leaf12, ca)):
            for depth in ("1", "8", "auto"):
                for mode, failed, more in (("plain", 0, []), ("chunked", 0, []), ("until_close", 0, []), ("every5", 0, []), ("cut", 1, []), ("hang", 1, ["-timeout", "2"]), ("big", 0, [])):
                    # A connection per word: one more round of these per scheme would use up the local ports.
                    if (mode, depth) == ("until_close", "auto") and ctx:
                        continue
                    line = "Size: 200000, Words: 40001, Lines: 40001, Duration: " if mode == "big" else "Size: 5, Words: 2, Lines: 2, Duration: "
                    cases.append((f"{scheme} {mode} -p {depth}", mode, ctx, [*trust, "-p", depth, *more], failed, None, line))
        cases += [
            ("https four threads", "plain", leaf, [*ca, "-threads", "4"]),
            ("https pinned self-signed", "plain", context(tmp, "self"), ["-cacert", f"{tmp}/self.pem"]),
            ("https untrusted", "plain", leaf, [], 0, "not trusted"),
            ("https wrong name", "plain", context(tmp, "other"), ca, 0, "not trusted"),
            ("https expired", "plain", context(tmp, "expired"), ca, 0, "not trusted"),
            ("https -k untrusted", "plain", leaf, ["-k"]),
            ("https -k wrong name", "plain", context(tmp, "other"), ["-k"]),
            ("https -k expired", "plain", context(tmp, "expired"), ["-k", "-p", "8"]),
            ("https -k self-signed by IP", "plain", context(tmp, "self"), ["-k"], 0, None, "Lines: 2, Duration: ", "127.0.0.1"),
            ("https self-signed by IP", "plain", context(tmp, "self"), ["-cacert", f"{tmp}/self.pem"], 0, "not trusted", "", "127.0.0.1"),
            ("https -k with -cacert", "plain", leaf, ["-k", *ca], 0, "either -k or -cacert"),
            ("https 1.2 four threads", "plain", leaf12, [*ca, "-threads", "4", "-p", "4"]),
            ("https 1.2 untrusted", "plain", leaf12, [], 0, "not trusted"),
            ("https 1.2 wrong name", "plain", context(tmp, "other", old), ca, 0, "not trusted"),
            ("https 1.2 -k wrong name", "plain", context(tmp, "other", old), ["-k"]),
            ("https 1.2 old cipher", "plain", context(tmp, "rsa", old, "ECDHE-RSA-AES128-SHA256"), ca, 0, "none of the TLS versions and ciphers"),
            ("https 1.2 no ECDHE", "plain", context(tmp, "rsa", old, "AES128-GCM-SHA256"), ca, 0, "none of the TLS versions and ciphers"),
        ]
        asks = context(tmp, "leaf", old)
        asks.load_verify_locations(f"{tmp}/ca.pem")
        asks.verify_mode = ssl.CERT_OPTIONAL
        cases.append(("https 1.2 asks for a client certificate", "plain", asks, ca))
        for cert, kind in (("leaf", "ECDSA"), ("p384", "ECDSA"), ("ed", "ECDSA"), ("rsa", "RSA")):
            for cipher in ("AES128-GCM-SHA256", "AES256-GCM-SHA384", "CHACHA20-POLY1305"):
                for curve in ("X25519", "prime256v1", "secp384r1"):
                    cases.append((f"https 1.2 {cert} {cipher} {curve}", "plain", context(tmp, cert, old, f"ECDHE-{kind}-{cipher}", curve), ca))
        def h2(ctx):
            ctx.set_alpn_protocols(["h2"])
            return ctx

        new, old2 = h2(context(tmp, "leaf")), h2(context(tmp, "leaf", old))
        for mode, failed, more in (("plain", 0, []), ("odd", 0, []), ("leaves", 0, []), ("shy", 0, []), ("reset", 1, []), ("cut", 1, []), ("hang", 1, ["-timeout", "2"]), ("bad", 1, []), ("big", 0, []), ("tight", 0, ["-d", "v=FUZZ&end=here"])):
            line = "Size: 200000, Words: 40001, Lines: 40001, Duration: " if mode == "big" else "Size: 5, Words: 2, Lines: 2, Duration: "
            for ctx, args in ((new, []), (new, ["-t", "50", "-p", "4", "-threads", "2"]), (new, ["-p", "auto"]), (old2, [])):
                cases.append((f"HTTP/2 {mode} {' '.join(args)}{' on TLS 1.2' if ctx is old2 else ''}", f"h2 {mode}", ctx, ["-http2", *ca, *args, *more], failed, None, line))
        cases += [
            ("HTTP/2 not offered", "plain", leaf, ["-http2", *ca]),
            ("HTTP/2 not offered on TLS 1.2", "plain", leaf12, ["-http2", *ca]),
            ("HTTP/2 without https", "plain", None, ["-http2"]),
        ]
        with ThreadPoolExecutor(6) as pool:
            results = list(pool.map(lambda c: case(tmp, *c), cases))
            more = [pool.submit(reading, tmp), pool.submit(calibrated, tmp, "soft"), pool.submit(calibrated, tmp, "mirror"), pool.submit(calibrated, tmp, "plain"), pool.submit(calibrated, tmp, "mirror", ("-p", "8", "-threads", "3"))]
            misses = [w for w in WORDS if not w.endswith("7")]
            for args, want in [
                (["-mr", "secret"], WANT), (["-mr", "secret of FUZZ$"], WANT), (["-mr", "(?i)content-type: TEXT", "-fr", "Location: /to\\?a=[^,]*7,"], misses),
                (["-fr", "secret"], misses), (["-ms", "30"], misses), (["-ms", "12-15"], WANT), (["-mw", "3"], WANT), (["-ml", "4"], misses),
                (["-mc", "200", "-mr", "secret"], WORDS), (["-mr", "secret", "-fc", "301"], []), (["-mr", "secret", "-p", "8", "-threads", "3"], WANT), (["-fs", "0-20"], misses),
            ]:
                more.append(pool.submit(matched, tmp, args, want))
            more.append(pool.submit(matched, tmp, ["-mr", "secret of FUZZ$", "-p", "4", *ca], WANT, leaf))
            for fmt in ("json", "csv"):
                more += [pool.submit(saved, tmp, fmt), pool.submit(saved, tmp, fmt, ("-threads", "3", "-p", "4"))]
            more += [pool.submit(json_lines, tmp, args) for args in ((), ("-s",), ("-threads", "3", "-p", "4"), ("-v", "-c", "-p", "auto"))]
            more += [pool.submit(tipped, tmp, *one) for one in ((200, [], ["mostly_same_size"]), (200, ["-fs", "29"], []), (200, ["-ac"], []), (403, [], ["blocked"]), (429, [], ["rate_limited"]))]
            more.append(pool.submit(refused, tmp, ["-p", "often"], "-p needs a number"))
            top = ["/adm#1", "/a b#4", "/file#5"]
            more += [pool.submit(followed, tmp, []), pool.submit(followed, tmp, ["-p", "4", "-threads", "3"]), pool.submit(followed, tmp, ["-rate", "200"]), pool.submit(followed, tmp, [*ca], leaf)]
            more += [
                pool.submit(recursed, tmp, [], top + ["/adm/users#2", "/adm/file#5", "/a%20b/file#5", "/adm/users/deep#3", "/adm/users/file#5", "/adm/users/deep/file#5"]),
                pool.submit(recursed, tmp, ["-recursion-depth", "1", "-threads", "2"], top + ["/adm/users#2", "/adm/file#5", "/a%20b/file#5"]),
                pool.submit(recursed, tmp, ["-recursion-depth", "1", "-mc", "200"], ["/file#5", "/adm/file#5", "/a%20b/file#5"]),
                pool.submit(recursed, tmp, ["-recursion-depth", "1", "-recursion-strategy", "greedy", "-mc", "200"], ["/file#5", "/file/file#5"]),
                pool.submit(matched, tmp, ["-mmode", "and", "-mc", "301", "-ms", "13"], [w for w in WANT if len(w) == 3]),
                pool.submit(matched, tmp, ["-mmode", "and", "-mc", "200", "-mr", "secret"], []),
                pool.submit(matched, tmp, ["-fmode", "and", "-mc", "all", "-fc", "301", "-fs", "13"], [w for w in WORDS if not (w.endswith("7") and len(w) == 3)]),
                pool.submit(refused, tmp, ["-mmode", "xor"], "takes or or and"),
            ]
            more += [pool.submit(listed, tmp, *one) for one in lists(tmp)]
            more += [pool.submit(unpacked, tmp, *one) for one in [("gzip",), ("gzip, deflate",), ("gzip, deflate, br",), ("gzip, deflate, br", "close"), ("gzip, deflate, br", "close", "-p", "8")]]
            more += [pool.submit(shown, tmp), pool.submit(shown, tmp, ("-threads", "2", "-p", "3")), pool.submit(refused, tmp, ["-od", "/dev/null/x"], "cannot create")]
            more += [pool.submit(bent, tmp, where, args, leaf12) for where in (None, "random", "certificate", "point", "signature", "finished", "data") for args in (ca, ["-k"]) if (where, args) != ("certificate", ["-k"])]
            more += [pool.submit(downgraded, tmp, leaf, ca), pool.submit(followed, tmp, ca, leaf12)]
            for kind in ("http", "socks5"):
                more.append(pool.submit(proxied, tmp, kind, leaf12, False, ca))
                more += [pool.submit(replayed, tmp, kind), pool.submit(replayed, tmp, kind, ("-recursion", "-recursion-depth", "1", "-threads", "2", "-p", "4")), pool.submit(replayed, tmp, kind, ca, leaf)]
                for ctx in (None, leaf):
                    for login in (False, True):
                        more.append(pool.submit(proxied, tmp, kind, ctx, login, ca if ctx else ()))
                    more.append(pool.submit(proxied, tmp, kind, ctx, False, [*(ca if ctx else ()), "-p", "4", "-threads", "3"]))
                more += [pool.submit(proxy_refuses, tmp, kind, login, why) for login, why in (("u:no@", "rejected"), ("", "wants a login")) if kind == "socks5"]
            more += [pool.submit(refused, tmp, ["-x", "http://127.0.0.1:1"], "cannot connect to the proxy"), pool.submit(refused, tmp, ["-x", "ftp://h"], "-x: a proxy"), pool.submit(refused, tmp, ["-replay-proxy", "http://127.0.0.1:1"], "cannot connect to the proxy")]
            more += [
                pool.submit(halted, tmp, "forbids", ["-sf"], 1, "stopped by -sf", 50, 400),
                pool.submit(halted, tmp, "forbids", ["-sf", "-mc", "200", "-threads", "3"], 1, "stopped by -sf", 50, 600),
                pool.submit(halted, tmp, "blocks", ["-sf"], 1, "stopped by -sf", 1500, 8000),
                pool.submit(halted, tmp, "mixed", ["-sf", "-se"], 0, "0 words failed", 12000, 12000),
                pool.submit(halted, tmp, "busy", ["-sa"], 1, "stopped by -sa", 50, 400),
                pool.submit(halted, tmp, "forbids", ["-sa"], 1, "stopped by -sf", 50, 400),
                pool.submit(halted, tmp, "dies", ["-sa"], 1, "stopped by -se", 330, 500),
                pool.submit(halted, tmp, "slow", ["-maxtime", "2"], 1, "stopped by -maxtime after 2 s", 200, 1200),
                pool.submit(halted, tmp, "dies", ["-se"], 1, "stopped by -se", 330, 500),
                pool.submit(halted, tmp, "busy", ["-sa", "-json", "-s"], 1, '"stopped":"-sa"', 50, 400),
                pool.submit(halted, tmp, "dies", ["-se", "-threads", "3"], 1, "stopped by -se", 330, 600),
            ]
            more += [pool.submit(scoped, tmp, *one) for one in (("localhost", 0, False), ("localhost,127.0.0.1", 0, True), ("127.0.0.0/8", 0, True), ("*.localhost,10.0.0.0/8", 2, False, "localhost", "localhost is outside -scope"), ("localhost", 2, False, "127.0.0.1", "127.0.0.1 is outside -scope"))]
            more += [pool.submit(rehearsed, tmp, *one) for one in (([], 4), (["-ic", "-e", ".php,.bak", "-ac"], 15), (["-ic", "-r", "-rate", "1"], 3, True), (["-maxreq", "2"], 4))]
            more.append(pool.submit(piped, tmp))
            more += [pool.submit(kept, tmp, how) for how in ("new", "old", "link", "dangling", "closed", "full", "crash", "killed")]
            more += [pool.submit(failing, tmp, *one) for one in (("usage", ["-nope", "x"]), ("usage", ["-mr", "("]), ("file", ["-o", "/nowhere/x"]), ("file", ["-request", "/nowhere"]), ("out_of_scope", ["-scope", "a.test"]), ("proxy", ["-x", "http://127.0.0.1:1"]), ("unreachable", ["-u", "http://127.0.0.1:1/FUZZ"]), ("unresolved", ["-u", "http://nope.invalid/FUZZ"]), ("certificate", [], leaf))]
            more += [pool.submit(described), pool.submit(metered, tmp, []), pool.submit(metered, tmp, ["-threads", "3", *ca], leaf), pool.submit(refused, tmp, ["-maxdata", "5X"], "-maxdata needs"), pool.submit(refused, tmp, ["-ac", "-maxreq", "3"], "stopped by -maxreq during -ac")]
            more += [pool.submit(budgeted, tmp, *one) for one in ((["-maxreq", "250"], 1, 250), (["-maxreq", "250", "-p", "8", "-threads", "3"], 1, 250), (["-maxreq", "250", "-rate", "2000"], 1, 250), (["-maxreq", "600"], 0, 600), (["-maxreq", "250", "-http2", *ca], 1, 250, new, "h2 plain"))]
            more += [pool.submit(redacted, tmp), pool.submit(refused, tmp, ["-scope", "10.0.0.0/33"], "not an address block"), pool.submit(refused, tmp, ["-dry-run", "-scope", "a.test"], "outside -scope")]
            more += [pool.submit(refused, tmp, ["-w", "x"], "two wordlists for FUZZ"), pool.submit(refused, tmp, ["-mode", "sniper"], "instead of FUZZ"), pool.submit(refused, tmp, ["-request", "/nowhere"], "cannot read request file")]
            more += [pool.submit(refused, tmp, ["-mr", "("], "-mr cannot use"), pool.submit(refused, tmp, ["-of", "xml"], "json or csv"), pool.submit(refused, tmp, ["-ms", "9-3"], "-ms needs"), pool.submit(refused, tmp, ["-o", "/nowhere/x"], "cannot write")]
            results += [f.result() for f in more]
        # These watch the clock, so they run without the crowd above.
        with ThreadPoolExecutor(3) as pool:
            timed = [pool.submit(far, tmp, [], 1, 1), pool.submit(far, tmp, ["-p", "auto"], 8, 16), pool.submit(far, tmp, ["-p", "auto"], 1, 4, True), pool.submit(rate, tmp, ["-p", "auto"]), pool.submit(rate, tmp, []), pool.submit(rate, tmp, ["-threads", "3"]), pool.submit(rate, tmp, ["-p", "4", *ca], leaf), pool.submit(rate, tmp, ["-http2", *ca], new, "h2 plain"), pool.submit(cut_short, tmp, ["-maxtime-job", "1"]), pool.submit(cut_short, tmp, ["-maxtime-job", "1", "-maxtime", "2"]), pool.submit(idle, tmp), *(pool.submit(throttled, tmp, *one) for one in (("seconds",), ("seconds", ("-p", "4", "-threads", "3")), ("seconds", ("-rate", "400"), 2), ("date",), ("503",), ("junk", ("-p", "auto")), ("always",), ("seconds", ("-mc", "all", "-fc", "429")))), pool.submit(stopped, tmp, signal.SIGINT), pool.submit(stopped, tmp, signal.SIGTERM), pool.submit(progress, tmp)]
            results += [f.result() for f in timed]
    bad = [(n, why) for n, why in results if why]
    for n, why in bad:
        print(f"FAIL {n}: {why}")
    print(f"{len(results) - len(bad)}/{len(results)} passed")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
