/* =========================================================
** process_posix.cpp — the POSIX backend of the subprocess module
**
** Written and run on Linux. The Linux-only parts (pipe2, vfork, close_range, pidfd, getdents64) are
** under #ifdef __linux__; the rest is POSIX, and has not been compiled on any other system.
** ========================================================= */

#if !defined(_WIN32) && !defined(__EMSCRIPTEN__)

#include "process.h"
#include <ct/vector.hpp>
#include <cerrno>
#include <csignal>
#include <cstdio>
#include <ctime>
#include <fcntl.h>
#include <poll.h>
#include <pthread.h>
#include <sched.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>
#ifdef __linux__
#include <sys/syscall.h>
#endif

extern char **environ;

namespace zen
{
    namespace proc
    {
        struct Child
        {
            pid_t pid;
            bool reaped;
            int64_t code;
            bool own_group;
        };

        double monotonic_seconds()
        {
            struct timespec ts;
            clock_gettime(CLOCK_MONOTONIC, &ts);
            return (double)ts.tv_sec + (double)ts.tv_nsec * 1e-9;
        }

        void describe_error(int code, char *buf, size_t cap)
        {
            char text[160];
#if defined(__GLIBC__) && defined(_GNU_SOURCE)
            const char *s = strerror_r(code, text, sizeof text);
            snprintf(buf, cap, "[Errno %d] %s", code, s);
#else
            if (strerror_r(code, text, sizeof text) != 0)
                snprintf(text, sizeof text, "Unknown error %d", code);
            snprintf(buf, cap, "[Errno %d] %s", code, text);
#endif
        }

        namespace
        {
            struct ScopedBuf
            {
                ByteBuf b;
                ScopedBuf() { buf_init(&b); }
                ~ScopedBuf() { buf_free(&b); }
            };

            /* ---- children that were let go while still running ---- */

            int g_orphan_lock = 0;
            pid_t *g_orphans = nullptr;
            size_t g_orphan_count = 0;
            size_t g_orphan_cap = 0;

            void orphans_lock()
            {
                while (__atomic_exchange_n(&g_orphan_lock, 1, __ATOMIC_ACQUIRE))
                    sched_yield();
            }

            void orphans_unlock() { __atomic_store_n(&g_orphan_lock, 0, __ATOMIC_RELEASE); }

            void add_orphan(pid_t pid)
            {
                orphans_lock();
                if (g_orphan_count == g_orphan_cap)
                {
                    const size_t cap = g_orphan_cap ? g_orphan_cap * 2 : 16;
                    pid_t *p = (pid_t *)realloc(g_orphans, cap * sizeof(pid_t));
                    if (p)
                    {
                        g_orphans = p;
                        g_orphan_cap = cap;
                    }
                }
                if (g_orphan_count < g_orphan_cap)
                    g_orphans[g_orphan_count++] = pid;
                orphans_unlock();
            }

            void reap_orphans()
            {
                orphans_lock();
                size_t i = 0;
                while (i < g_orphan_count)
                {
                    int st = 0;
                    const pid_t r = waitpid(g_orphans[i], &st, WNOHANG);
                    if (r == 0 || (r < 0 && errno == EINTR))
                    {
                        i++;
                        continue;
                    }
                    g_orphans[i] = g_orphans[--g_orphan_count];
                }
                orphans_unlock();
            }

            int64_t status_code(int st)
            {
                if (WIFEXITED(st))
                    return WEXITSTATUS(st);
                if (WIFSIGNALED(st))
                    return -(int64_t)WTERMSIG(st);
                if (WIFSTOPPED(st))
                    return -(int64_t)WSTOPSIG(st);
                return st;
            }

            /* ---- SIGPIPE: ignored only while this thread writes to a pipe ---- */

            struct SigpipeGuard
            {
                sigset_t old;
                bool was_pending;
                bool active;

                SigpipeGuard()
                {
                    sigset_t set, pend;
                    sigemptyset(&set);
                    sigaddset(&set, SIGPIPE);
                    sigemptyset(&pend);
                    sigpending(&pend);
                    was_pending = sigismember(&pend, SIGPIPE) == 1;
                    active = pthread_sigmask(SIG_BLOCK, &set, &old) == 0;
                }

                void release(bool epipe)
                {
                    if (!active)
                        return;
                    if (epipe && !was_pending)
                    {
                        sigset_t set;
                        sigemptyset(&set);
                        sigaddset(&set, SIGPIPE);
#if defined(__APPLE__) || defined(__OpenBSD__)
                        /* no sigtimedwait: sigwait would wait for ever if the program ignores SIGPIPE, so ask first */
                        sigset_t pend;
                        sigemptyset(&pend);
                        sigpending(&pend);
                        int got = 0;
                        if (sigismember(&pend, SIGPIPE) == 1)
                            sigwait(&set, &got);
#else
                        struct timespec zero = {0, 0};
                        while (sigtimedwait(&set, nullptr, &zero) < 0 && errno == EINTR)
                        {
                        }
#endif
                    }
                    pthread_sigmask(SIG_SETMASK, &old, nullptr);
                    active = false;
                }

                ~SigpipeGuard() { release(false); }
            };

            bool make_pipe(int fds[2])
            {
#ifdef __linux__
                return pipe2(fds, O_CLOEXEC) == 0;
#else
                if (pipe(fds) != 0)
                    return false;
                fcntl(fds[0], F_SETFD, FD_CLOEXEC);
                fcntl(fds[1], F_SETFD, FD_CLOEXEC);
                return true;
#endif
            }

            void close_fd(int *fd)
            {
                if (*fd >= 0)
                {
                    close(*fd);
                    *fd = -1;
                }
            }

            /* A descriptor numbered 3 or more, so that wiring the child's 0, 1 and 2 can never overwrite one
            ** of them. Returns -1 on failure and leaves `fd` open. */
            int move_high(int fd)
            {
                if (fd >= 3)
                    return fd;
                const int moved = fcntl(fd, F_DUPFD_CLOEXEC, 3);
                if (moved < 0)
                    return -1;
                close(fd);
                return moved;
            }

            void set_nonblocking(int fd, bool on)
            {
                const int fl = fcntl(fd, F_GETFL);
                if (fl < 0)
                    return;
                fcntl(fd, F_SETFL, on ? (fl | O_NONBLOCK) : (fl & ~O_NONBLOCK));
            }

            Stream *stream_make(int fd, bool writable)
            {
                Stream *s = (Stream *)calloc(1, sizeof(Stream));
                if (!s)
                    return nullptr;
                s->handle = fd;
                s->refs = 1;
                s->writable = writable;
                buf_init(&s->ahead);
                return s;
            }

            void fill_error(SpawnError *err, int code, bool cwd, bool no_filename)
            {
                err->kind = code == ENOENT ? ERR_NOT_FOUND : (code == EACCES || code == EPERM) ? ERR_PERMISSION : ERR_OS;
                err->filename_is_cwd = cwd;
                err->no_filename = no_filename;
                describe_error(code, err->message, sizeof err->message);
            }

            /* ---- the child, between fork and exec: only calls that are safe there ---- */

#ifdef __linux__
            struct LinuxDirent64
            {
                uint64_t d_ino;
                int64_t d_off;
                unsigned short d_reclen;
                unsigned char d_type;
                char d_name[1];
            };

            bool close_from_proc(int keep)
            {
                const int dir = open("/proc/self/fd", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
                if (dir < 0)
                    return false;
                char buf[1024];
                bool done = false;
                for (;;)
                {
                    const long n = syscall(SYS_getdents64, dir, buf, sizeof buf);
                    if (n < 0)
                        break;
                    if (n == 0)
                    {
                        done = true;
                        break;
                    }
                    for (long off = 0; off < n;)
                    {
                        const LinuxDirent64 *d = (const LinuxDirent64 *)(buf + off);
                        off += d->d_reclen;
                        const char *p = d->d_name;
                        if (*p < '0' || *p > '9')
                            continue;
                        int fd = 0;
                        while (*p >= '0' && *p <= '9')
                            fd = fd * 10 + (*p++ - '0');
                        if (fd >= 3 && fd != keep && fd != dir)
                            close(fd);
                    }
                }
                close(dir);
                return done;
            }
#endif

            void close_other_fds(int keep)
            {
#if defined(__linux__) && defined(SYS_close_range)
                bool ok = true;
                if (keep > 3)
                    ok = syscall(SYS_close_range, 3u, (unsigned)(keep - 1), 0u) == 0;
                if (ok)
                    ok = syscall(SYS_close_range, (unsigned)(keep + 1), ~0u, 0u) == 0;
                if (ok)
                    return;
#endif
#ifdef __linux__
                if (close_from_proc(keep))
                    return;
#endif
                long max = sysconf(_SC_OPEN_MAX);
                if (max < 0 || max > 65536)
                    max = 65536;
                for (int fd = 3; fd < max; fd++)
                    if (fd != keep)
                        close(fd);
            }

            [[noreturn]] void report_and_exit(int errfd, int code, int stage)
            {
                int32_t rec[2] = {(int32_t)code, (int32_t)stage};
                const char *p = (const char *)rec;
                size_t left = sizeof rec;
                while (left > 0)
                {
                    const ssize_t n = write(errfd, p, left);
                    if (n < 0)
                    {
                        if (errno == EINTR)
                            continue;
                        break;
                    }
                    p += n;
                    left -= (size_t)n;
                }
                _exit(255);
            }

            struct ChildPlan
            {
                int fd[3]; /* what becomes 0, 1 and 2; -1 leaves the parent's */
                int errfd;
                const char *cwd;
                bool own_group;
                char *const *argv;
                char *const *envp;
                const char *const *candidates;
                int ncandidates;
                const sigset_t *mask; /* the signal mask the parent had, back in place before the exec */
            };

            /* A signal that had a handler of the parent's goes back to its default: the handler's code is the
            ** parent's, and must not run in the child. Signals that were ignored stay ignored, as exec leaves them. */
            void reset_signal_handlers()
            {
                for (int sig = 1; sig < NSIG; sig++)
                {
                    struct sigaction old;
                    if (sigaction(sig, nullptr, &old) != 0)
                        continue;
                    if (old.sa_handler == SIG_DFL || old.sa_handler == SIG_IGN)
                        continue;
                    struct sigaction fresh;
                    fresh.sa_handler = SIG_DFL;
                    sigemptyset(&fresh.sa_mask);
                    fresh.sa_flags = 0;
                    sigaction(sig, &fresh, nullptr);
                }
            }

            /* Out of line, so that the child's locals live below the frame the parent goes back to. */
            [[noreturn]] __attribute__((noinline)) void child_main(const ChildPlan &plan)
            {
                reset_signal_handlers();
                struct sigaction sa;
                sa.sa_handler = SIG_DFL;
                sigemptyset(&sa.sa_mask);
                sa.sa_flags = 0;
                sigaction(SIGPIPE, &sa, nullptr);
                sigaction(SIGXFSZ, &sa, nullptr);
                pthread_sigmask(SIG_SETMASK, plan.mask, nullptr);

                if (plan.own_group)
                    setpgid(0, 0);

                for (int target = 0; target < 3; target++)
                {
                    const int fd = plan.fd[target];
                    if (fd < 0)
                        continue;
                    if (fd == target)
                    {
                        const int fl = fcntl(fd, F_GETFD);
                        if (fl >= 0)
                            fcntl(fd, F_SETFD, fl & ~FD_CLOEXEC);
                        continue;
                    }
                    while (dup2(fd, target) < 0)
                        if (errno != EINTR)
                            report_and_exit(plan.errfd, errno, 'd');
                }

                if (plan.cwd && chdir(plan.cwd) < 0)
                    report_and_exit(plan.errfd, errno, 'c');

                close_other_fds(plan.errfd);

                int saved = 0;
                int last = 0;
                for (int i = 0; i < plan.ncandidates; i++)
                {
                    if (plan.envp)
                        execve(plan.candidates[i], plan.argv, plan.envp);
                    else
                        execv(plan.candidates[i], plan.argv);
                    last = errno;
                    if (last != ENOENT && last != ENOTDIR && saved == 0)
                        saved = last;
                }
                report_and_exit(plan.errfd, saved ? saved : last, 'e');
            }
        } /* namespace */

        /* =========================================================
        ** spawn
        ** ========================================================= */

        bool spawn(const SpawnRequest &req, Spawned *res, SpawnError *err)
        {
            res->child = nullptr;
            res->in = res->out = res->err = nullptr;
            err->kind = ERR_NONE;
            err->filename_is_cwd = false;
            err->no_filename = true;
            err->message[0] = '\0';

            reap_orphans();

            /* argv: a shell is "/bin/sh -c" in front of the arguments, and `executable` replaces the first. */
            ct::Vector<const char *> argv;
#ifdef __ANDROID__
            static const char *const kShell = "/system/bin/sh";
#else
            static const char *const kShell = "/bin/sh";
#endif
            if (req.shell)
            {
                argv.push_back(kShell);
                argv.push_back("-c");
            }
            for (int i = 0; i < req.argc; i++)
                argv.push_back(req.argv[i]);
            if (argv.empty())
            {
                err->kind = ERR_VALUE;
                snprintf(err->message, sizeof err->message, "empty command");
                return false;
            }
            if (req.shell && req.executable)
                argv[0] = req.executable;
            const char *exe = req.executable ? req.executable : argv[0];
            argv.push_back(nullptr);

            /* The files to try: the name itself when it has a directory in it, else one per entry of PATH
            ** (the PATH of `env` when one is given), as os.execvpe does. */
            ScopedBuf store;
            ct::Vector<size_t> offsets;
            if (strchr(exe, '/'))
            {
                offsets.push_back(store.b.size);
                buf_append(&store.b, exe, strlen(exe) + 1);
            }
            else
            {
                const char *path = nullptr;
                if (req.env)
                {
                    for (int i = 0; i < req.env_count; i++)
                        if (strncmp(req.env[i], "PATH=", 5) == 0)
                            path = req.env[i] + 5;
                }
                else
                {
                    path = getenv("PATH");
                }
                if (!path)
                    path = "/bin:/usr/bin";
                const char *p = path;
                for (;;)
                {
                    const char *end = strchr(p, ':');
                    const size_t len = end ? (size_t)(end - p) : strlen(p);
                    offsets.push_back(store.b.size);
                    if (len > 0)
                    {
                        buf_append(&store.b, p, len);
                        if (p[len - 1] != '/')
                            buf_append(&store.b, "/", 1);
                    }
                    buf_append(&store.b, exe, strlen(exe) + 1);
                    if (!end)
                        break;
                    p = end + 1;
                }
            }
            ct::Vector<const char *> candidates;
            for (size_t i = 0; i < offsets.size(); i++)
                candidates.push_back(store.b.data + offsets[i]);

            ct::Vector<const char *> envp;
            if (req.env)
            {
                for (int i = 0; i < req.env_count; i++)
                    envp.push_back(req.env[i]);
                envp.push_back(nullptr);
            }

            /* The pipes. Everything made here is close-on-exec: the child keeps only what it is given on 0, 1 and 2. */
            int in_r = -1, in_w = -1, out_r = -1, out_w = -1, err_r = -1, err_w = -1;
            int devnull = -1;
            int errp[2] = {-1, -1};
            int src[3] = {-1, -1, -1};
            int copies[3] = {-1, -1, -1};
            int failure = 0;

            auto cleanup = [&]()
            {
                close_fd(&in_r);
                close_fd(&in_w);
                close_fd(&out_r);
                close_fd(&out_w);
                close_fd(&err_r);
                close_fd(&err_w);
                close_fd(&devnull);
                close_fd(&errp[0]);
                close_fd(&errp[1]);
                for (int i = 0; i < 3; i++)
                    close_fd(&copies[i]);
            };

            auto pipe_pair = [&](int *r, int *w) -> bool
            {
                int fds[2];
                if (!make_pipe(fds))
                {
                    failure = errno;
                    return false;
                }
                fds[0] = move_high(fds[0]);
                if (fds[0] < 0)
                {
                    failure = errno;
                    close(fds[1]);
                    return false;
                }
                fds[1] = move_high(fds[1]);
                if (fds[1] < 0)
                {
                    failure = errno;
                    close(fds[0]);
                    return false;
                }
                *r = fds[0];
                *w = fds[1];
                return true;
            };

            auto open_devnull = [&]() -> bool
            {
                if (devnull >= 0)
                    return true;
                const int fd = open("/dev/null", O_RDWR | O_CLOEXEC);
                if (fd < 0)
                {
                    failure = errno;
                    return false;
                }
                devnull = move_high(fd);
                if (devnull < 0)
                {
                    failure = errno;
                    close(fd);
                    return false;
                }
                return true;
            };

            auto borrow = [&](int slot, const Stream *s) -> bool
            {
                if (!s || s->closed)
                {
                    failure = EBADF;
                    return false;
                }
                int fd = (int)s->handle;
                if (fd < 3)
                {
                    fd = fcntl(fd, F_DUPFD_CLOEXEC, 3);
                    if (fd < 0)
                    {
                        failure = errno;
                        return false;
                    }
                    copies[slot] = fd;
                }
                src[slot] = fd;
                return true;
            };

            bool ok = true;
            switch (req.in)
            {
            case REDIRECT_PIPE:
                ok = pipe_pair(&in_r, &in_w);
                src[0] = in_r;
                break;
            case REDIRECT_DEVNULL:
                ok = open_devnull();
                src[0] = devnull;
                break;
            case REDIRECT_STREAM:
                ok = borrow(0, req.in_stream);
                break;
            default:
                break;
            }
            if (ok)
            {
                switch (req.out)
                {
                case REDIRECT_PIPE:
                    ok = pipe_pair(&out_r, &out_w);
                    src[1] = out_w;
                    break;
                case REDIRECT_DEVNULL:
                    ok = open_devnull();
                    src[1] = devnull;
                    break;
                case REDIRECT_STREAM:
                    ok = borrow(1, req.out_stream);
                    break;
                default:
                    break;
                }
            }
            if (ok)
            {
                switch (req.err)
                {
                case REDIRECT_PIPE:
                    ok = pipe_pair(&err_r, &err_w);
                    src[2] = err_w;
                    break;
                case REDIRECT_DEVNULL:
                    ok = open_devnull();
                    src[2] = devnull;
                    break;
                case REDIRECT_STREAM:
                    ok = borrow(2, req.err_stream);
                    break;
                case REDIRECT_TO_STDOUT:
                    src[2] = src[1] >= 0 ? src[1] : 1;
                    break;
                default:
                    break;
                }
            }
            if (ok)
            {
                if (!make_pipe(errp))
                {
                    failure = errno;
                    ok = false;
                }
                else
                {
                    errp[1] = move_high(errp[1]);
                    if (errp[1] < 0)
                    {
                        failure = errno;
                        ok = false;
                    }
                }
            }
            if (!ok)
            {
                cleanup();
                fill_error(err, failure ? failure : EMFILE, false, true);
                return false;
            }

            ChildPlan plan;
            plan.fd[0] = src[0];
            plan.fd[1] = src[1];
            plan.fd[2] = src[2];
            plan.errfd = errp[1];
            plan.cwd = req.cwd;
            plan.own_group = !(req.in == REDIRECT_INHERIT && isatty(STDIN_FILENO));
            plan.argv = (char *const *)argv.data();
            plan.envp = req.env ? (char *const *)envp.data() : nullptr;
            plan.candidates = candidates.data();
            plan.ncandidates = (int)candidates.size();

            /* On Linux the child is made with vfork: it runs in the parent's memory until the exec, so the cost
            ** does not grow with the size of the parent (a fork copies the page tables). It touches nothing of
            ** the parent's but reads the plan; every signal is blocked meanwhile, and the child gives the handlers
            ** of the parent their default before it lets any signal in. */
            sigset_t all_signals, saved_mask;
            sigfillset(&all_signals);
            pthread_sigmask(SIG_BLOCK, &all_signals, &saved_mask);
            plan.mask = &saved_mask;
#ifdef __linux__
            const pid_t pid = vfork();
#else
            const pid_t pid = fork();
#endif
            if (pid == 0)
                child_main(plan);
            const int fork_errno = errno;
            pthread_sigmask(SIG_SETMASK, &saved_mask, nullptr);
            if (pid < 0)
            {
                cleanup();
                fill_error(err, fork_errno, false, true);
                return false;
            }

            close_fd(&in_r);
            close_fd(&out_w);
            close_fd(&err_w);
            close_fd(&devnull);
            close_fd(&errp[1]);
            for (int i = 0; i < 3; i++)
                close_fd(&copies[i]);

            int32_t rec[2] = {0, 0};
            size_t got = 0;
            while (got < sizeof rec)
            {
                const ssize_t n = read(errp[0], (char *)rec + got, sizeof rec - got);
                if (n > 0)
                {
                    got += (size_t)n;
                }
                else if (n == 0)
                {
                    break;
                }
                else if (errno != EINTR)
                {
                    break;
                }
            }
            close_fd(&errp[0]);

            if (got > 0)
            {
                int st = 0;
                while (waitpid(pid, &st, 0) < 0 && errno == EINTR)
                {
                }
                close_fd(&in_w);
                close_fd(&out_r);
                close_fd(&err_r);
                if (got == sizeof rec)
                {
                    fill_error(err, rec[0], rec[1] == 'c', rec[1] == 'd');
                }
                else
                {
                    err->kind = ERR_OS;
                    snprintf(err->message, sizeof err->message, "Bad exception data from child");
                }
                return false;
            }

            Child *c = (Child *)malloc(sizeof(Child));
            Stream *s_in = in_w >= 0 ? stream_make(in_w, true) : nullptr;
            Stream *s_out = out_r >= 0 ? stream_make(out_r, false) : nullptr;
            Stream *s_err = err_r >= 0 ? stream_make(err_r, false) : nullptr;
            if (!c || (in_w >= 0 && !s_in) || (out_r >= 0 && !s_out) || (err_r >= 0 && !s_err))
            {
                if (s_in)
                    stream_unref(s_in);
                else
                    close_fd(&in_w);
                if (s_out)
                    stream_unref(s_out);
                else
                    close_fd(&out_r);
                if (s_err)
                    stream_unref(s_err);
                else
                    close_fd(&err_r);
                if (c)
                {
                    free(c);
                    c = nullptr;
                }
                kill(pid, SIGKILL);
                int st = 0;
                while (waitpid(pid, &st, 0) < 0 && errno == EINTR)
                {
                }
                fill_error(err, ENOMEM, false, true);
                return false;
            }
            c->pid = pid;
            c->reaped = false;
            c->code = 0;
            c->own_group = plan.own_group;
            res->child = c;
            res->in = s_in;
            res->out = s_out;
            res->err = s_err;
            return true;
        }

        /* =========================================================
        ** the child
        ** ========================================================= */

        int64_t child_pid(const Child *c) { return (int64_t)c->pid; }

        bool child_poll(Child *c, int64_t *code)
        {
            if (!c->reaped)
            {
                int st = 0;
                pid_t r;
                do
                    r = waitpid(c->pid, &st, WNOHANG);
                while (r < 0 && errno == EINTR);
                if (r == c->pid)
                {
                    c->reaped = true;
                    c->code = status_code(st);
                }
                else if (r < 0 && errno == ECHILD)
                {
                    c->reaped = true;
                    c->code = 0;
                }
            }
            if (c->reaped)
            {
                *code = c->code;
                return true;
            }
            return false;
        }

        bool child_wait(Child *c, double timeout, int64_t *code)
        {
            if (c->reaped || timeout < 0)
            {
                while (!c->reaped)
                {
                    int st = 0;
                    const pid_t r = waitpid(c->pid, &st, 0);
                    if (r == c->pid)
                    {
                        c->reaped = true;
                        c->code = status_code(st);
                    }
                    else if (r < 0 && errno != EINTR)
                    {
                        c->reaped = true;
                        c->code = 0;
                    }
                }
                *code = c->code;
                return true;
            }

            const double end = monotonic_seconds() + timeout;
            if (child_poll(c, code))
                return true;

#ifdef SYS_pidfd_open
            const int pfd = (int)syscall(SYS_pidfd_open, c->pid, 0);
            if (pfd >= 0)
            {
                bool expired = false;
                while (!expired)
                {
                    double remaining = end - monotonic_seconds();
                    if (remaining < 0)
                        remaining = 0;
                    const double ms = remaining * 1000.0 + 0.999999;
                    struct pollfd p;
                    p.fd = pfd;
                    p.events = POLLIN;
                    p.revents = 0;
                    const int r = poll(&p, 1, ms > 2e9 ? 2000000000 : (int)ms);
                    if (r < 0 && errno == EINTR)
                        continue;
                    if (r == 0)
                        expired = true;
                    if (child_poll(c, code))
                    {
                        close(pfd);
                        return true;
                    }
                    if (r < 0)
                        break;
                }
                close(pfd);
                if (expired)
                    return false;
            }
#endif
            double delay = 0.0005;
            for (;;)
            {
                if (child_poll(c, code))
                    return true;
                const double remaining = end - monotonic_seconds();
                if (remaining <= 0)
                    return false;
                delay = delay * 2;
                if (delay > remaining)
                    delay = remaining;
                if (delay > 0.05)
                    delay = 0.05;
                struct timespec ts;
                ts.tv_sec = (time_t)delay;
                ts.tv_nsec = (long)((delay - (double)ts.tv_sec) * 1e9);
                nanosleep(&ts, nullptr);
            }
        }

        namespace
        {
            void signal_child(Child *c, int sig)
            {
                int64_t code;
                if (child_poll(c, &code))
                    return;
                if (c->own_group && kill(-c->pid, sig) == 0)
                    return;
                kill(c->pid, sig);
            }
        } /* namespace */

        void child_terminate(Child *c) { signal_child(c, SIGTERM); }

        void child_kill(Child *c) { signal_child(c, SIGKILL); }

        void child_release(Child *c)
        {
            if (!c)
                return;
            int64_t code;
            if (!child_poll(c, &code))
                add_orphan(c->pid);
            free(c);
        }

        /* =========================================================
        ** streams
        ** ========================================================= */

        void stream_ref(Stream *s)
        {
            if (s)
                __atomic_add_fetch(&s->refs, 1, __ATOMIC_RELAXED);
        }

        void stream_close(Stream *s)
        {
            if (!s || s->closed)
                return;
            s->closed = true;
            close((int)s->handle);
            s->handle = -1;
        }

        void stream_unref(Stream *s)
        {
            if (!s)
                return;
            if (__atomic_sub_fetch(&s->refs, 1, __ATOMIC_ACQ_REL) == 0)
            {
                stream_close(s);
                buf_free(&s->ahead);
                free(s);
            }
        }

        long stream_read(Stream *s, char *buf, size_t n, int *os_error)
        {
            for (;;)
            {
                const ssize_t r = read((int)s->handle, buf, n);
                if (r >= 0)
                    return (long)r;
                if (errno == EINTR)
                    continue;
                if (errno == EAGAIN)
                {
                    struct pollfd p;
                    p.fd = (int)s->handle;
                    p.events = POLLIN;
                    p.revents = 0;
                    poll(&p, 1, -1);
                    continue;
                }
                *os_error = errno;
                return -1;
            }
        }

        int stream_write(Stream *s, const char *p, size_t n, int *os_error)
        {
            SigpipeGuard guard;
            int result = 0;
            while (n > 0)
            {
                const ssize_t w = write((int)s->handle, p, n);
                if (w >= 0)
                {
                    p += w;
                    n -= (size_t)w;
                    continue;
                }
                if (errno == EINTR)
                    continue;
                if (errno == EAGAIN)
                {
                    struct pollfd pf;
                    pf.fd = (int)s->handle;
                    pf.events = POLLOUT;
                    pf.revents = 0;
                    poll(&pf, 1, -1);
                    continue;
                }
                if (errno == EPIPE)
                {
                    result = 1;
                    break;
                }
                *os_error = errno;
                result = -1;
                break;
            }
            guard.release(result == 1);
            return result;
        }

        /* =========================================================
        ** communicate
        ** ========================================================= */

        struct Comm
        {
            Stream *in;
            Stream *out;
            Stream *err;
            ByteBuf out_buf;
            ByteBuf err_buf;
            bool started;
            size_t input_off; /* how much of the input has been sent */
            ByteBuf kept;     /* the unsent rest, copied when the first call ends before it was all sent */
            bool have_kept;
        };

        Comm *comm_create(Stream *in, Stream *out, Stream *err)
        {
            Comm *c = (Comm *)calloc(1, sizeof(Comm));
            if (!c)
                return nullptr;
            c->in = in;
            c->out = out;
            c->err = err;
            stream_ref(in);
            stream_ref(out);
            stream_ref(err);
            buf_init(&c->out_buf);
            buf_init(&c->err_buf);
            buf_init(&c->kept);
            return c;
        }

        ByteBuf *comm_out(Comm *c) { return &c->out_buf; }
        ByteBuf *comm_err(Comm *c) { return &c->err_buf; }

        void comm_peek(Comm *c, ByteBuf *out_copy, ByteBuf *err_copy)
        {
            buf_init(out_copy);
            buf_init(err_copy);
            buf_append(out_copy, c->out_buf.data, c->out_buf.size);
            buf_append(err_copy, c->err_buf.data, c->err_buf.size);
        }

        void comm_destroy(Comm *c)
        {
            if (!c)
                return;
            buf_free(&c->out_buf);
            buf_free(&c->err_buf);
            buf_free(&c->kept);
            stream_unref(c->in);
            stream_unref(c->out);
            stream_unref(c->err);
            free(c);
        }

        namespace
        {
            void take_ahead(Stream *s, ByteBuf *into)
            {
                if (s && s->ahead_pos < s->ahead.size)
                    buf_append(into, s->ahead.data + s->ahead_pos, s->ahead.size - s->ahead_pos);
                if (s)
                {
                    s->ahead.size = 0;
                    s->ahead_pos = 0;
                }
            }

            /* One read of what a pipe holds, straight into the output buffer. False when the stream ended. */
            bool drain_once(Stream *s, ByteBuf *into, int *os_error, bool *too_big)
            {
                if (!buf_reserve(into, 65536))
                {
                    *too_big = true;
                    return false;
                }
                size_t room = into->cap - into->size;
                if (room > (1u << 20))
                    room = 1u << 20;
                for (;;)
                {
                    const ssize_t n = read((int)s->handle, into->data + into->size, room);
                    if (n > 0)
                    {
                        into->size += (size_t)n;
                        if (into->size > kMaxValueBytes)
                            *too_big = true;
                        return true;
                    }
                    if (n == 0)
                        return false;
                    if (errno == EINTR)
                        continue;
                    if (errno == EAGAIN)
                        return true;
                    *os_error = errno;
                    return false;
                }
            }
        } /* namespace */

        int comm_run(Comm *c, const char *input, size_t input_len, double timeout, int *os_error)
        {
            const double endtime = timeout >= 0 ? monotonic_seconds() + timeout : -1.0;

            const char *src = nullptr;
            size_t src_len = 0;
            size_t off = c->input_off;
            if (!c->started)
            {
                c->started = true;
                take_ahead(c->out, &c->out_buf);
                take_ahead(c->err, &c->err_buf);
                src = input;
                src_len = input_len;
                off = 0;
            }
            else if (c->have_kept)
            {
                src = c->kept.data;
                src_len = c->kept.size;
            }

            if (c->in && !c->in->closed)
                set_nonblocking((int)c->in->handle, true);

            SigpipeGuard guard;
            bool epipe = false;
            int result = 0;

            for (;;)
            {
                if (c->in && !c->in->closed && off >= src_len)
                    stream_close(c->in);

                struct pollfd fds[3];
                Stream *who[3];
                int role[3]; /* 0 stdin, 1 stdout, 2 stderr */
                int count = 0;
                if (c->in && !c->in->closed)
                {
                    fds[count].fd = (int)c->in->handle;
                    fds[count].events = POLLOUT;
                    who[count] = c->in;
                    role[count++] = 0;
                }
                if (c->out && !c->out->closed)
                {
                    fds[count].fd = (int)c->out->handle;
                    fds[count].events = POLLIN;
                    who[count] = c->out;
                    role[count++] = 1;
                }
                if (c->err && !c->err->closed)
                {
                    fds[count].fd = (int)c->err->handle;
                    fds[count].events = POLLIN;
                    who[count] = c->err;
                    role[count++] = 2;
                }
                if (count == 0)
                    break;

                int wait_ms = -1;
                if (endtime >= 0)
                {
                    const double remaining = endtime - monotonic_seconds();
                    if (remaining < 0)
                    {
                        result = 1;
                        break;
                    }
                    const double ms = remaining * 1000.0 + 0.999999;
                    wait_ms = ms > 2e9 ? 2000000000 : (int)ms;
                }

                for (int i = 0; i < count; i++)
                    fds[i].revents = 0;
                const int ready = poll(fds, (nfds_t)count, wait_ms);
                if (ready < 0)
                {
                    if (errno == EINTR)
                        continue;
                    *os_error = errno;
                    result = -1;
                    break;
                }

                bool stop = false;
                for (int i = 0; i < count && !stop; i++)
                {
                    const short rev = fds[i].revents;
                    if (!rev)
                        continue;
                    if (rev & POLLNVAL)
                    {
                        stream_close(who[i]);
                        continue;
                    }
                    if (role[i] == 0)
                    {
                        size_t chunk = src_len - off;
                        if (chunk > 65536)
                            chunk = 65536;
                        const ssize_t w = write((int)who[i]->handle, src + off, chunk);
                        if (w >= 0)
                        {
                            off += (size_t)w;
                        }
                        else if (errno == EPIPE)
                        {
                            epipe = true;
                            stream_close(who[i]);
                        }
                        else if (errno != EINTR && errno != EAGAIN)
                        {
                            *os_error = errno;
                            result = -1;
                            stop = true;
                        }
                    }
                    else
                    {
                        ByteBuf *into = role[i] == 1 ? &c->out_buf : &c->err_buf;
                        bool too_big = false;
                        int err_code = 0;
                        const bool more = drain_once(who[i], into, &err_code, &too_big);
                        if (too_big)
                        {
                            result = 2;
                            stop = true;
                        }
                        else if (!more)
                        {
                            stream_close(who[i]);
                        }
                    }
                }
                if (stop)
                    break;
            }

            guard.release(epipe);

            if (c->in && !c->in->closed)
            {
                set_nonblocking((int)c->in->handle, false);
                if (off < src_len && !c->have_kept)
                {
                    /* `src` belongs to the caller: keep what is left for a later call */
                    if (buf_append(&c->kept, src + off, src_len - off))
                    {
                        c->have_kept = true;
                        off = 0;
                    }
                }
            }
            c->input_off = off;
            return result;
        }

    } /* namespace proc */
} /* namespace zen */

#endif /* POSIX */
