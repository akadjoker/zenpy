/* =========================================================
** process.h — the operating-system side of the subprocess module
**
** builtin_subprocess.cpp holds the VM side (arguments, objects, exceptions);
** process_posix.cpp and process_win32.cpp implement what is declared here.
** Nothing in this file refers to the VM.
**
** Where each part comes from is in docs/zenpy_subprocess.md.
** ========================================================= */

#ifndef ZEN_PROCESS_H
#define ZEN_PROCESS_H

#include <cerrno>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <cstring>

namespace zen
{
    namespace proc
    {
        /* A byte buffer that grows by doubling. */
        struct ByteBuf
        {
            char *data;
            size_t size;
            size_t cap;
        };

        inline void buf_init(ByteBuf *b)
        {
            b->data = nullptr;
            b->size = 0;
            b->cap = 0;
        }

        inline void buf_free(ByteBuf *b)
        {
            free(b->data);
            buf_init(b);
        }

        /* Room for `extra` more bytes. False when memory is gone. */
        inline bool buf_reserve(ByteBuf *b, size_t extra)
        {
            if (b->cap - b->size >= extra)
                return true;
            size_t want = b->size + extra;
            if (want < b->size)
                return false;
            size_t cap = b->cap ? b->cap : 4096;
            while (cap < want)
            {
                if (cap > ((size_t)-1) / 2)
                {
                    cap = want;
                    break;
                }
                cap *= 2;
            }
            char *p = (char *)realloc(b->data, cap);
            if (!p)
                return false;
            b->data = p;
            b->cap = cap;
            return true;
        }

        inline bool buf_append(ByteBuf *b, const char *p, size_t n)
        {
            if (n == 0)
                return true;
            if (!buf_reserve(b, n))
                return false;
            memcpy(b->data + b->size, p, n);
            b->size += n;
            return true;
        }

        /* subprocess.list2cmdline: the quoting rules of the Microsoft C runtime, shared by the module's
        ** list2cmdline and by the Windows backend. */
        inline bool list2cmdline(const char *const *argv, int argc, ByteBuf *out)
        {
            for (int i = 0; i < argc; i++)
            {
                const char *arg = argv[i];
                const size_t len = strlen(arg);
                if (i > 0 && !buf_append(out, " ", 1))
                    return false;
                const bool needquote = len == 0 || memchr(arg, ' ', len) != nullptr || memchr(arg, '\t', len) != nullptr;
                if (needquote && !buf_append(out, "\"", 1))
                    return false;
                size_t backslashes = 0;
                for (size_t k = 0; k < len; k++)
                {
                    const char c = arg[k];
                    if (c == '\\')
                    {
                        backslashes++;
                    }
                    else if (c == '"')
                    {
                        for (size_t n = 0; n < backslashes * 2; n++)
                            if (!buf_append(out, "\\", 1))
                                return false;
                        backslashes = 0;
                        if (!buf_append(out, "\\\"", 2))
                            return false;
                    }
                    else
                    {
                        for (size_t n = 0; n < backslashes; n++)
                            if (!buf_append(out, "\\", 1))
                                return false;
                        backslashes = 0;
                        if (!buf_append(out, &c, 1))
                            return false;
                    }
                }
                for (size_t n = 0; n < backslashes; n++)
                    if (!buf_append(out, "\\", 1))
                        return false;
                if (needquote)
                {
                    for (size_t n = 0; n < backslashes; n++)
                        if (!buf_append(out, "\\", 1))
                            return false;
                    if (!buf_append(out, "\"", 1))
                        return false;
                }
            }
            return true;
        }

        /* One end of a pipe. Reference counted: the Popen, the Pipe objects the script sees and the
        ** communicate state each hold one, so whichever the collector frees first leaves the others whole. */
        struct Stream
        {
            intptr_t handle; /* a file descriptor, or a HANDLE on Windows */
            int refs;
            bool closed;
            bool writable; /* the parent's end of the child's stdin */
            ByteBuf ahead; /* bytes read before the script asked for them (readline) */
            size_t ahead_pos;
            void *worker; /* Windows: the background reader or writer of this end, while there is one */
            int closing;  /* Windows: set by whoever closes the end first */
        };

        struct Child;
        struct Comm;

        enum Redirect
        {
            REDIRECT_INHERIT,
            REDIRECT_PIPE,
            REDIRECT_DEVNULL,
            REDIRECT_TO_STDOUT, /* stderr only */
            REDIRECT_STREAM     /* a pipe end of another child */
        };

        struct SpawnRequest
        {
            const char *const *argv; /* UTF-8, NUL terminated */
            int argc;
            bool args_is_string; /* Windows: argv[0] is a whole command line */
            bool shell;
            const char *executable; /* or null */
            const char *cwd;        /* or null */
            const char *const *env; /* "NAME=value" entries, or null to inherit */
            int env_count;
            Redirect in, out, err;
            Stream *in_stream, *out_stream, *err_stream;
        };

        enum ErrorKind
        {
            ERR_NONE,
            ERR_NOT_FOUND,  /* FileNotFoundError */
            ERR_PERMISSION, /* PermissionError */
            ERR_OS,         /* OSError */
            ERR_VALUE       /* ValueError: the request itself is wrong */
        };

        struct SpawnError
        {
            ErrorKind kind;
            bool filename_is_cwd; /* the name in the message is the working directory, not the program */
            bool no_filename;     /* the message stands alone */
            char message[256];
        };

        struct Spawned
        {
            Child *child;
            Stream *in;  /* the parent's end of the child's stdin, or null */
            Stream *out; /* the parent's end of the child's stdout */
            Stream *err;
        };

        double monotonic_seconds();
        /* "[Errno 2] No such file or directory" ("[WinError 2] ..." on Windows) */
        void describe_error(int code, char *buf, size_t cap);

        bool spawn(const SpawnRequest &req, Spawned *out, SpawnError *err);

        int64_t child_pid(const Child *c);
        /* True once the child has ended; *code is then its exit code (negative for a signal on POSIX). */
        bool child_poll(Child *c, int64_t *code);
        /* timeout < 0 waits for ever. False when the time ran out first. */
        bool child_wait(Child *c, double timeout, int64_t *code);
        /* Both reach what the child started, where the system allows it, and do nothing to a child that is gone. */
        void child_terminate(Child *c);
        void child_kill(Child *c);
        /* The Popen object is gone: a child still running is left to the system, and reaped when it ends. */
        void child_release(Child *c);

        void stream_ref(Stream *s);
        void stream_unref(Stream *s);
        void stream_close(Stream *s);
        /* One read: bytes read, 0 at the end, -1 on error (*os_error set). */
        long stream_read(Stream *s, char *buf, size_t n, int *os_error);
        /* Writes it all. 0 when done, 1 when the reader is gone (broken pipe), -1 on any other error. */
        int stream_write(Stream *s, const char *p, size_t n, int *os_error);

        /* The exchange behind communicate(): the three streams are served together, so no side can fill its
        ** pipe and stop the others. Returns 0 when every stream has ended (and been closed), 1 when the time
        ** ran out, 2 when an output passed what a string can hold, -1 on an error (*os_error set). `input`
        ** only counts in the first call. */
        Comm *comm_create(Stream *in, Stream *out, Stream *err);
        int comm_run(Comm *c, const char *input, size_t input_len, double timeout, int *os_error);
        ByteBuf *comm_out(Comm *c);
        ByteBuf *comm_err(Comm *c);
        /* What has arrived so far, copied: safe while background readers may still be adding to it. */
        void comm_peek(Comm *c, ByteBuf *out_copy, ByteBuf *err_copy);
        void comm_destroy(Comm *c);

        /* Largest size a script string or buffer can have. */
        static const size_t kMaxValueBytes = 0x7FFFFFF0u;

        /* The error code of a write to a pipe whose reader is gone. */
#ifdef _WIN32
        static const int kBrokenPipeCode = 232;
#else
        static const int kBrokenPipeCode = EPIPE;
#endif
    } /* namespace proc */
} /* namespace zen */

#endif /* ZEN_PROCESS_H */
