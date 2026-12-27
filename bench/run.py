"""Times leech against other fuzzers and checks every run did the work.

  blood build -o bin/leech && python3 bench/run.py [--rounds 5]

Needs macOS (bench/server.c uses kqueue). Rivals are taken from PATH and skipped when missing.
Rounds interleave the tools. A run counts only if the server saw every word and all hits came back.
"""
import argparse, os, re, resource, shutil, statistics, subprocess, tempfile, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONNS = "40"
TOOLS = {
    "leech": lambda u, w: [f"{ROOT}/bin/leech", "-s", "-t", CONNS, "-u", u + "/FUZZ", "-w", w],
    "leech -p 16": lambda u, w: [f"{ROOT}/bin/leech", "-s", "-t", CONNS, "-p", "16", "-u", u + "/FUZZ", "-w", w],
    "leech -p auto": lambda u, w: [f"{ROOT}/bin/leech", "-s", "-t", CONNS, "-p", "auto", "-u", u + "/FUZZ", "-w", w],
    "ffuf": lambda u, w: ["ffuf", "-s", "-t", CONNS, "-u", u + "/FUZZ", "-w", w],
    "gobuster": lambda u, w: ["gobuster", "dir", "-q", "--no-progress", "-t", CONNS, "-u", u, "-w", w],
    "feroxbuster": lambda u, w: ["feroxbuster", "-q", "-n", "-D", "--dont-extract-links", "--no-state", "-C", "404", "-t", CONNS, "-u", u, "-w", w],
}


def seen(url):
    return int(urllib.request.urlopen(url + "/count").read())


def once(cmd, url, words, hits):
    before = seen(url)
    start = time.perf_counter()
    with tempfile.TemporaryFile() as out:
        p = subprocess.Popen(cmd, stdout=out, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
        _, status, use = os.wait4(p.pid, 0)
        wall = time.perf_counter() - start
        p.returncode = os.waitstatus_to_exitcode(status)
        out.seek(0)
        found = len(set(re.findall(rb"w\d+-hit", out.read())))
    sent = seen(url) - before
    # gobuster and feroxbuster add a few probe requests of their own.
    ok = p.returncode == 0 and found == hits and words <= sent <= words + 10
    return wall, use.ru_utime + use.ru_stime, use.ru_maxrss / 2**20, ok


def scenario(title, port, args, words, names, rounds, tmp):
    path = f"{tmp}/{words}.txt"
    with open(path, "w") as f:
        f.writelines(f"w{i:07d}-{'hit' if i % 1000 == 17 else 'miss'}\n" for i in range(words))
    hits = sum(1 for i in range(words) if i % 1000 == 17)
    server = subprocess.Popen([f"{tmp}/server", str(port), *args])
    url = f"http://127.0.0.1:{port}"
    runs = {n: [] for n in names}
    try:
        time.sleep(0.3)
        for r in range(rounds):
            for n in names[r % len(names):] + names[:r % len(names)]:
                runs[n].append(once(TOOLS[n](url, path), url, words, hits))
    finally:
        server.kill()
        server.wait()
    print(f"\n{title}: {words} words, {CONNS} connections, {rounds} rounds")
    print(f"{'':13}{'median':>9}{'range':>17}{'req/s':>11}{'CPU':>8}{'peak RSS':>10}  valid")
    for n, rs in runs.items():
        wall = sorted(r[0] for r in rs)
        mid = statistics.median(wall)
        cpu, rss = (statistics.median(r[k] for r in rs) for k in (1, 2))
        print(f"{n:13}{mid:8.3f}s{wall[0]:8.3f} -{wall[-1]:6.3f}s{words / mid:11,.0f}{cpu:7.2f}s{rss:7.1f} MB  {sum(r[3] for r in rs)}/{rounds}")


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--rounds", type=int, default=5)
    rounds = a.parse_args().rounds
    have = [n for n in TOOLS if n.startswith("leech") or shutil.which(n)]
    print("load average", os.getloadavg(), "cores", os.cpu_count())
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["cc", "-O2", "-o", f"{tmp}/server", f"{ROOT}/bench/server.c"], check=True)
        scenario("Loopback, no delay", 8111, ["8"], 100_000, have, rounds, tmp)
        far = [n for n in have if n in ("leech", "leech -p 16", "leech -p auto", "ffuf")]
        scenario("20 ms simulated round trip", 8112, ["4", "20"], 4_000, far, rounds, tmp)
