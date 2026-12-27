// A target that costs next to nothing, so a benchmark measures the fuzzer and not the server.
//   cc -O2 -o server server.c && ./server PORT THREADS [DELAY_MS]
// Paths ending in "-hit" answer 200, the rest answer 404 with nginx's 153-byte body. DELAY_MS holds
// back each batch of replies to stand in for a network round trip. GET /count reports the requests seen.
// macOS and BSD only (kqueue).
#include <arpa/inet.h>
#include <fcntl.h>
#include <netinet/tcp.h>
#include <pthread.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/event.h>
#include <sys/socket.h>
#include <unistd.h>

enum { MAX_FD = 8192, IN = 65536, OUT = 262144 };
typedef struct { size_t in, out; char rx[IN], tx[OUT]; } Conn;
static Conn *conns[MAX_FD];
static int delay_ms;
static struct { _Alignas(128) atomic_ulong n; } seen[64];

static void reply(Conn *c, const char *req, size_t len, int id) {
    const char *end = memchr(req + 4, ' ', len - 4);
    if (end && end - req == 10 && !memcmp(req + 4, "/count", 6)) {
        unsigned long sum = 0;
        for (int i = 0; i < 64; i++) sum += seen[i].n;
        char b[32];
        int n = snprintf(b, sizeof b, "%lu\n", sum);
        c->out += sprintf(c->tx + c->out, "HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n%s", n, b);
        return;
    }
    atomic_fetch_add_explicit(&seen[id].n, 1, memory_order_relaxed);
    static const char hit[] = "HTTP/1.1 200 OK\r\nServer: bench\r\nContent-Type: text/plain\r\nContent-Length: 9\r\nConnection: keep-alive\r\n\r\nfound it\n";
    static const char miss[] = "HTTP/1.1 404 Not Found\r\nServer: nginx/1.28.0\r\nDate: Sun, 27 Dec 2026 10:02:42 GMT\r\nContent-Type: text/html\r\nContent-Length: 153\r\nConnection: keep-alive\r\n\r\n"
        "<html>\r\n<head><title>404 Not Found</title></head>\r\n<body>\r\n<center><h1>404 Not Found</h1></center>\r\n<hr><center>nginx/1.28.0</center>\r\n</body>\r\n</html>\r\n";
    int is_hit = end && !memcmp(end - 4, "-hit", 4);
    const char *src = is_hit ? hit : miss;
    size_t n = is_hit ? sizeof hit - 1 : sizeof miss - 1;
    memcpy(c->tx + c->out, src, n);
    c->out += n;
}

static void flush(int fd, Conn *c) {
    for (size_t at = 0; at < c->out;) {
        ssize_t n = write(fd, c->tx + at, c->out - at);
        if (n > 0) at += n;
        else usleep(50);
    }
    c->out = 0;
}

typedef struct { int kq, id; } Loop;
static void *serve(void *arg) {
    Loop *l = arg;
    struct kevent ev[64];
    for (;;) {
        int n = kevent(l->kq, 0, 0, ev, 64, 0);
        for (int i = 0; i < n; i++) {
            int fd = ev[i].ident;
            Conn *c = conns[fd];
            if (ev[i].filter == EVFILT_TIMER) { flush(fd, c); continue; }
            ssize_t got = read(fd, c->rx + c->in, IN - c->in);
            if (got <= 0) {
                if (delay_ms) { struct kevent t; EV_SET(&t, fd, EVFILT_TIMER, EV_DELETE, 0, 0, 0); kevent(l->kq, &t, 1, 0, 0, 0); }
                close(fd);
                continue;
            }
            c->in += got;
            size_t at = 0;
            char *end;
            while (at < c->in && (end = memmem(c->rx + at, c->in - at, "\r\n\r\n", 4))) {
                reply(c, c->rx + at, end + 4 - (c->rx + at), l->id);
                at = end + 4 - c->rx;
            }
            memmove(c->rx, c->rx + at, c->in - at);
            c->in -= at;
            if (!c->out) continue;
            if (delay_ms) { struct kevent t; EV_SET(&t, fd, EVFILT_TIMER, EV_ADD | EV_ONESHOT, 0, delay_ms, 0); kevent(l->kq, &t, 1, 0, 0, 0); }
            else flush(fd, c);
        }
    }
}

int main(int argc, char **argv) {
    int port = atoi(argv[1]), threads = atoi(argv[2]), one = 1;
    delay_ms = argc > 3 ? atoi(argv[3]) : 0;
    signal(SIGPIPE, SIG_IGN);
    struct sockaddr_in a = { .sin_family = AF_INET, .sin_port = htons(port), .sin_addr.s_addr = htonl(INADDR_LOOPBACK) };
    int s = socket(AF_INET, SOCK_STREAM, 0);
    setsockopt(s, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
    if (bind(s, (void *)&a, sizeof a) || listen(s, 1024)) { perror("bench server"); return 1; }
    static Loop loops[64];
    for (int i = 0; i < threads; i++) {
        loops[i] = (Loop){ kqueue(), i };
        pthread_t t;
        pthread_create(&t, 0, serve, &loops[i]);
    }
    for (int next = 0;; next = (next + 1) % threads) {
        int fd = accept(s, 0, 0);
        if (fd < 0 || fd >= MAX_FD) { if (fd >= 0) close(fd); continue; }
        fcntl(fd, F_SETFL, O_NONBLOCK);
        setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
        if (!conns[fd]) conns[fd] = malloc(sizeof(Conn));
        conns[fd]->in = conns[fd]->out = 0;
        struct kevent k;
        EV_SET(&k, fd, EVFILT_READ, EV_ADD, 0, 0, 0);
        kevent(loops[next].kq, &k, 1, 0, 0, 0);
    }
}
