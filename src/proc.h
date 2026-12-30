/* barnraise: run a program from an argument list. No shell is ever involved.
 *
 * machin's exec()/system() take a shell command string, and barnraise passes
 * values that strangers control. This is the only way barnraise starts a
 * process. Needs machin 0.146.0+, which copies every string an extern returns. */
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define PR_MAX_ARGS 128
#define PR_MAX_OUT (32u * 1024 * 1024)

/* pr_run results below zero: the program did not finish normally for us */
#define PR_FAILED (-1)      /* barnraise could not set the run up */
#define PR_TIMEOUT (-2)
#define PR_TOO_LARGE (-3)
#define PR_NOT_STARTED (-4) /* exec failed: not found or not executable */
#define PR_BINARY (-5)      /* NUL byte in output: it would be truncated */

static char* pr_argv[PR_MAX_ARGS + 1];
static int pr_argc = 0, pr_bad = 0;

typedef struct { char* b; size_t n, cap; } pr_buf;
static pr_buf pr_o, pr_e;

static void pr_clear_args(void) {
    for (int i = 0; i < pr_argc; i++) free(pr_argv[i]);
    pr_argc = 0; pr_bad = 0; pr_argv[0] = 0;
}
static long long pr_arg(const char* a) {
    char* d = (pr_argc < PR_MAX_ARGS) ? strdup(a) : 0;
    if (!d) { pr_bad = 1; return -1; }
    pr_argv[pr_argc++] = d; pr_argv[pr_argc] = 0;
    return 0;
}

static int pr_append(pr_buf* s, const char* p, size_t n) {
    if (s->n + n > PR_MAX_OUT) return PR_TOO_LARGE;
    if (s->n + n + 1 > s->cap) {
        size_t c = s->cap ? s->cap : 4096;
        while (c < s->n + n + 1) c *= 2;
        char* b = realloc(s->b, c);
        if (!b) return PR_FAILED;
        s->b = b; s->cap = c;
    }
    memcpy(s->b + s->n, p, n); s->n += n; s->b[s->n] = 0;
    return 0;
}

static long long pr_now_ms(void) {
    struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t);
    return (long long)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

static void pr_close(int* fd) { if (*fd >= 0) { close(*fd); *fd = -1; } }

static long long pr_run_once(const char* input, long long timeout_ms) {
    if (pr_bad || pr_argc == 0) return PR_FAILED;
    pr_o.n = 0; pr_e.n = 0;
    if (pr_o.b) pr_o.b[0] = 0;
    if (pr_e.b) pr_e.b[0] = 0;

    int in[2] = {-1, -1}, out[2] = {-1, -1}, err[2] = {-1, -1}, st[2] = {-1, -1};
    long long rc = PR_FAILED;
    if (pipe(in) || pipe(out) || pipe(err) || pipe(st)) goto done;
    fcntl(st[1], F_SETFD, FD_CLOEXEC); /* closes on a successful exec */
    signal(SIGPIPE, SIG_IGN);

    pid_t pid = fork();
    if (pid < 0) goto done;
    if (pid == 0) {
        dup2(in[0], 0); dup2(out[1], 1); dup2(err[1], 2);
        close(in[0]); close(in[1]); close(out[0]); close(out[1]); close(err[0]); close(err[1]); close(st[0]);
        signal(SIGPIPE, SIG_DFL);
        execvp(pr_argv[0], pr_argv);
        int e = errno;
        if (write(st[1], &e, sizeof e) < 0) {}
        _exit(127);
    }
    pr_close(&in[0]); pr_close(&out[1]); pr_close(&err[1]); pr_close(&st[1]);

    int e = 0;
    ssize_t got;
    while ((got = read(st[0], &e, sizeof e)) < 0 && errno == EINTR) {}
    if (got > 0) { while (waitpid(pid, 0, 0) < 0 && errno == EINTR) {} rc = PR_NOT_STARTED; goto done; }

    size_t left = strlen(input), off = 0;
    fcntl(in[1], F_SETFL, O_NONBLOCK);
    if (left == 0) pr_close(&in[1]);

    long long deadline = pr_now_ms() + timeout_ms, exited_at = 0;
    int status = 0, fail = 0;
    while (out[0] >= 0 || err[0] >= 0) {
        struct pollfd pf[3] = {{out[0], POLLIN, 0}, {err[0], POLLIN, 0}, {in[1], POLLOUT, 0}};
        int pn = poll(pf, 3, 50);
        if (pn < 0 && errno != EINTR) { fail = PR_FAILED; break; }
        if (pn > 0) {
            if (pf[2].fd >= 0 && (pf[2].revents & (POLLOUT | POLLERR | POLLHUP))) {
                ssize_t w = write(in[1], input + off, left);
                if (w > 0) { off += (size_t)w; left -= (size_t)w; }
                if (left == 0 || (w < 0 && errno != EAGAIN && errno != EINTR)) pr_close(&in[1]);
            }
            for (int i = 0; i < 2 && !fail; i++) {
                if (pf[i].fd < 0 || !(pf[i].revents & (POLLIN | POLLHUP | POLLERR))) continue;
                char chunk[65536];
                ssize_t r = read(pf[i].fd, chunk, sizeof chunk);
                if (r > 0) {
                    if (memchr(chunk, 0, (size_t)r)) fail = PR_BINARY;
                    else fail = pr_append(i ? &pr_e : &pr_o, chunk, (size_t)r);
                } else if (r == 0 || (errno != EINTR && errno != EAGAIN)) pr_close(i ? &err[0] : &out[0]);
            }
        }
        if (fail) break;
        if (!exited_at && waitpid(pid, &status, WNOHANG) == pid) exited_at = pr_now_ms();
        /* a grandchild may hold the pipes open: stop 2s after the program exits */
        if (exited_at && pr_now_ms() - exited_at > 2000) break;
        if (!exited_at && pr_now_ms() > deadline) { fail = PR_TIMEOUT; break; }
    }
    /* the output pipes can close before the program exits: keep the deadline */
    while (!fail && !exited_at) {
        pid_t w = waitpid(pid, &status, WNOHANG);
        if (w == pid) exited_at = pr_now_ms();
        else if (w < 0 && errno != EINTR) fail = PR_FAILED;
        else if (pr_now_ms() > deadline) fail = PR_TIMEOUT;
        else poll(0, 0, 20);
    }
    if (!exited_at) {
        kill(pid, SIGKILL);
        while (waitpid(pid, &status, 0) < 0 && errno == EINTR) {}
    }
    if (fail) rc = fail;
    else if (WIFEXITED(status)) rc = WEXITSTATUS(status);
    else rc = 128 + (WIFSIGNALED(status) ? WTERMSIG(status) : 0);
done:
    pr_close(&in[0]); pr_close(&in[1]); pr_close(&out[0]); pr_close(&out[1]);
    pr_close(&err[0]); pr_close(&err[1]); pr_close(&st[0]); pr_close(&st[1]);
    return rc;
}

/* Run the queued argument list with `input` on stdin. Always clears the list. */
static long long pr_run(const char* input, long long timeout_ms) {
    long long rc = pr_run_once(input, timeout_ms);
    pr_clear_args();
    return rc;
}
static char pr_empty[1] = "";
/* Output of a run that failed is partial: never hand it back. */
static char* pr_stdout(void) { return pr_o.b ? pr_o.b : pr_empty; }
static char* pr_stderr(void) { return pr_e.b ? pr_e.b : pr_empty; }

/* machin has no rename builtin; state files are replaced atomically with it */
static long long pr_rename(const char* from, const char* to) { return rename(from, to) ? -1 : 0; }

/* One poster at a time. The lock is held until the process exits.
 * (machin's mkdir succeeds on an existing folder, so it cannot be the lock.) */
static long long pr_lock(const char* path) {
    int fd = open(path, O_RDWR | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (fd < 0) return -1;
    if (flock(fd, LOCK_EX | LOCK_NB)) { close(fd); return -2; }
    return 0;
}

/* install needs these; machin has no builtin for them */
static long long pr_chmod(const char* path, long long mode) { return chmod(path, (mode_t)mode) ? -1 : 0; }
static long long pr_symlink(const char* target, const char* path) { return symlink(target, path) ? -1 : 0; }
static char pr_link[4096];
/* where a symlink points ("" if path is not one) */
static char* pr_readlink(const char* path) {
    ssize_t n = readlink(path, pr_link, sizeof pr_link - 1);
    pr_link[n < 0 ? 0 : n] = 0;
    return pr_link;
}

/* doctor reports the NAMES of environment variables, one per line. Values are
 * never copied. machin can read one variable but cannot list them. */
extern char** environ;
static char pr_names[65536];
static char* pr_env_names(void) {
    size_t n = 0;
    for (char** e = environ; e && *e; e++) {
        const char* eq = strchr(*e, '=');
        size_t len = eq ? (size_t)(eq - *e) : strlen(*e);
        if (!eq || !(*e)[len + 1]) continue; /* empty: nothing to expose */
        if (n + len + 2 > sizeof pr_names) break;
        memcpy(pr_names + n, *e, len); n += len; pr_names[n++] = '\n';
    }
    pr_names[n] = 0;
    return pr_names;
}
static long long pr_uid(void) { return (long long)geteuid(); }

/* 1 if a person could be at the keyboard: input and output are both terminals */
static long long pr_tty(void) { return isatty(0) && isatty(1); }

/* 1 if two paths lead to the same file or folder, links followed */
static long long pr_same(const char* a, const char* b) {
    struct stat x, y;
    if (stat(a, &x) || stat(b, &y)) return 0;
    return x.st_dev == y.st_dev && x.st_ino == y.st_ino;
}

/* 1: something is there (a link counts). 0: nothing is. -1: cannot tell, e.g.
 * a folder on the way cannot be searched. machin's stat() says "missing" for
 * both of the last two. */
static long long pr_look(const char* path) {
    struct stat s;
    if (lstat(path, &s) == 0) return 1;
    return (errno == ENOENT || errno == ENOTDIR) ? 0 : -1;
}
