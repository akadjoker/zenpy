/* =========================================================
** process_win32.cpp — the Windows backend of the subprocess module
**
** Compiled with the MinGW cross compiler and checked for warnings; it has not been run (there is no
** Windows machine here). docs/zenpy_subprocess.md lists the cases to run on one.
** ========================================================= */

#if defined(_WIN32)

#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0601
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

#include "process.h"
#include <ct/vector.hpp>
#include <cstdio>

namespace zen
{
    namespace proc
    {
        struct Child
        {
            HANDLE process;
            HANDLE job; /* null when the job could not be made or joined */
            DWORD pid;
            bool reaped;
            int64_t code;
        };

        double monotonic_seconds()
        {
            static LARGE_INTEGER freq;
            if (freq.QuadPart == 0)
                QueryPerformanceFrequency(&freq);
            LARGE_INTEGER now;
            QueryPerformanceCounter(&now);
            return (double)now.QuadPart / (double)freq.QuadPart;
        }

        void describe_error(int code, char *buf, size_t cap)
        {
            wchar_t wide[512];
            char text[400];
            text[0] = '\0';
            DWORD n = FormatMessageW(FORMAT_MESSAGE_FROM_SYSTEM | FORMAT_MESSAGE_IGNORE_INSERTS, nullptr, (DWORD)code,
                                     MAKELANGID(LANG_NEUTRAL, SUBLANG_DEFAULT), wide, 512, nullptr);
            while (n > 0 && (wide[n - 1] <= L' ' || wide[n - 1] == L'.'))
                n--;
            if (n > 0)
            {
                const int w = WideCharToMultiByte(CP_UTF8, 0, wide, (int)n, text, (int)sizeof text - 1, nullptr, nullptr);
                text[w > 0 ? w : 0] = '\0';
            }
            snprintf(buf, cap, "[WinError %d] %s", code, text[0] ? text : "Unknown error");
        }

        namespace
        {
            struct ScopedBuf
            {
                ByteBuf b;
                ScopedBuf() { buf_init(&b); }
                ~ScopedBuf() { buf_free(&b); }
            };

            void fill_error(SpawnError *err, DWORD code)
            {
                err->kind = (code == ERROR_FILE_NOT_FOUND || code == ERROR_PATH_NOT_FOUND)
                                ? ERR_NOT_FOUND
                                : (code == ERROR_ACCESS_DENIED ? ERR_PERMISSION : ERR_OS);
                err->filename_is_cwd = false;
                err->no_filename = true;
                describe_error((int)code, err->message, sizeof err->message);
            }

            void fill_value_error(SpawnError *err, const char *text)
            {
                err->kind = ERR_VALUE;
                err->filename_is_cwd = false;
                err->no_filename = true;
                snprintf(err->message, sizeof err->message, "%s", text);
            }

            bool widen(const char *s, size_t len, ct::Vector<wchar_t> *out)
            {
                out->clear();
                if (len > 0)
                {
                    if (len > 0x7FFFFFFF)
                        return false;
                    const int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s, (int)len, nullptr, 0);
                    if (n <= 0)
                        return false;
                    out->resize((size_t)n + 1);
                    if (MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s, (int)len, out->data(), n) != n)
                        return false;
                    (*out)[(size_t)n] = L'\0';
                    return true;
                }
                out->push_back(L'\0');
                return true;
            }

            bool ends_with_nocase(const char *s, size_t len, const char *suffix)
            {
                const size_t n = strlen(suffix);
                if (len < n)
                    return false;
                for (size_t i = 0; i < n; i++)
                {
                    char a = s[len - n + i];
                    char b = suffix[i];
                    if (a >= 'A' && a <= 'Z')
                        a = (char)(a - 'A' + 'a');
                    if (b >= 'A' && b <= 'Z')
                        b = (char)(b - 'A' + 'a');
                    if (a != b)
                        return false;
                }
                return true;
            }

            bool is_absolute_path(const char *p)
            {
                if (!p || !p[0])
                    return false;
                if (p[0] == '\\' || p[0] == '/')
                    return true;
                return ((p[0] >= 'A' && p[0] <= 'Z') || (p[0] >= 'a' && p[0] <= 'z')) && p[1] == ':' &&
                       (p[2] == '\\' || p[2] == '/');
            }

            /* Handles the child will hold, and which of them are ours to close once it has started. */
            struct ChildHandles
            {
                HANDLE h[3];
                bool owned[3];
                HANDLE devnull;
                ChildHandles()
                {
                    for (int i = 0; i < 3; i++)
                    {
                        h[i] = nullptr;
                        owned[i] = false;
                    }
                    devnull = nullptr;
                }
                void close_all()
                {
                    for (int i = 0; i < 3; i++)
                        if (owned[i] && h[i])
                            CloseHandle(h[i]);
                    if (devnull)
                        CloseHandle(devnull);
                    for (int i = 0; i < 3; i++)
                    {
                        h[i] = nullptr;
                        owned[i] = false;
                    }
                    devnull = nullptr;
                }
            };

            bool valid_handle(HANDLE h) { return h != nullptr && h != INVALID_HANDLE_VALUE; }

            DWORD pipe_pair(HANDLE *read_end, HANDLE *write_end, bool parent_reads)
            {
                SECURITY_ATTRIBUTES sa;
                sa.nLength = sizeof sa;
                sa.lpSecurityDescriptor = nullptr;
                sa.bInheritHandle = TRUE;
                if (!CreatePipe(read_end, write_end, &sa, 65536))
                    return GetLastError();
                if (!SetHandleInformation(parent_reads ? *read_end : *write_end, HANDLE_FLAG_INHERIT, 0))
                {
                    const DWORD e = GetLastError();
                    CloseHandle(*read_end);
                    CloseHandle(*write_end);
                    *read_end = *write_end = nullptr;
                    return e;
                }
                return 0;
            }

            /* The parent's own standard handle, duplicated so that it can be inherited; a program that has none
            ** (a GUI program) gives the child a pipe whose other end is closed. */
            DWORD inherit_std(DWORD which, bool child_reads, ChildHandles *ch, int slot)
            {
                HANDLE h = GetStdHandle(which);
                if (valid_handle(h))
                {
                    HANDLE dup = nullptr;
                    if (!DuplicateHandle(GetCurrentProcess(), h, GetCurrentProcess(), &dup, 0, TRUE, DUPLICATE_SAME_ACCESS))
                        return GetLastError();
                    ch->h[slot] = dup;
                    ch->owned[slot] = true;
                    return 0;
                }
                HANDLE r = nullptr, w = nullptr;
                const DWORD e = pipe_pair(&r, &w, !child_reads);
                if (e)
                    return e;
                if (child_reads)
                {
                    CloseHandle(w);
                    ch->h[slot] = r;
                }
                else
                {
                    CloseHandle(r);
                    ch->h[slot] = w;
                }
                ch->owned[slot] = true;
                return 0;
            }

            DWORD open_devnull(ChildHandles *ch)
            {
                if (ch->devnull)
                    return 0;
                SECURITY_ATTRIBUTES sa;
                sa.nLength = sizeof sa;
                sa.lpSecurityDescriptor = nullptr;
                sa.bInheritHandle = TRUE;
                HANDLE h = CreateFileW(L"NUL", GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE, &sa,
                                       OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
                if (h == INVALID_HANDLE_VALUE)
                    return GetLastError();
                ch->devnull = h;
                return 0;
            }

            Stream *stream_make(HANDLE h, bool writable)
            {
                Stream *s = (Stream *)calloc(1, sizeof(Stream));
                if (!s)
                    return nullptr;
                s->handle = (intptr_t)h;
                s->refs = 1;
                s->writable = writable;
                buf_init(&s->ahead);
                return s;
            }

            /* The environment block: the entries sorted by name, without regard to case, each ended by a NUL,
            ** and one more NUL at the end. */
            bool build_environment(const SpawnRequest &req, ct::Vector<wchar_t> *block)
            {
                ct::Vector<wchar_t> all;
                struct Entry
                {
                    size_t start;
                    int name_len;
                };
                ct::Vector<Entry> entries;
                for (int i = 0; i < req.env_count; i++)
                {
                    ct::Vector<wchar_t> one;
                    if (!widen(req.env[i], strlen(req.env[i]), &one))
                        return false;
                    Entry e;
                    e.start = all.size();
                    int name_len = 0;
                    for (size_t k = (one[0] == L'=' ? 1 : 0); k + 1 < one.size(); k++)
                    {
                        if (one[k] == L'=')
                        {
                            name_len = (int)k;
                            break;
                        }
                    }
                    if (name_len == 0)
                        name_len = (int)one.size() - 1;
                    e.name_len = name_len;
                    for (size_t k = 0; k < one.size(); k++)
                        all.push_back(one[k]);
                    entries.push_back(e);
                }
                for (size_t i = 1; i < entries.size(); i++)
                {
                    const Entry cur = entries[i];
                    size_t j = i;
                    while (j > 0)
                    {
                        const Entry &prev = entries[j - 1];
                        const int cmp = CompareStringOrdinal(all.data() + prev.start, prev.name_len, all.data() + cur.start,
                                                             cur.name_len, TRUE);
                        if (cmp != CSTR_GREATER_THAN)
                            break;
                        entries[j] = prev;
                        j--;
                    }
                    entries[j] = cur;
                }
                block->clear();
                for (size_t i = 0; i < entries.size(); i++)
                {
                    const wchar_t *p = all.data() + entries[i].start;
                    while (*p)
                        block->push_back(*p++);
                    block->push_back(L'\0');
                }
                block->push_back(L'\0');
                if (entries.empty())
                    block->push_back(L'\0');
                return true;
            }

            /* A batch file is run by cmd.exe, which reads the command line again with its own rules: an
            ** argument that holds one of these characters could run something else. */
            bool batch_args_are_safe(const SpawnRequest &req)
            {
                for (int i = 1; i < req.argc; i++)
                {
                    for (const char *p = req.argv[i]; *p; p++)
                    {
                        switch (*p)
                        {
                        case '"':
                        case '%':
                        case '^':
                        case '&':
                        case '|':
                        case '<':
                        case '>':
                        case '\r':
                        case '\n':
                            return false;
                        default:
                            break;
                        }
                    }
                }
                return true;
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

            if (req.argc < 1 && !req.shell)
            {
                fill_value_error(err, "empty command");
                return false;
            }

            /* the command line, and the program when it is given apart from it */
            ScopedBuf cmd;
            if (req.args_is_string)
            {
                if (req.argc > 0)
                    buf_append(&cmd.b, req.argv[0], strlen(req.argv[0]));
            }
            else if (!list2cmdline(req.argv, req.argc, &cmd.b))
            {
                fill_value_error(err, "out of memory");
                return false;
            }
            const char *application = req.executable;
            ScopedBuf shell_line;
            ScopedBuf comspec_path;
            if (req.shell)
            {
                const char *comspec = req.executable;
                if (!comspec || !comspec[0])
                {
                    comspec = getenv("ComSpec");
                    if (!comspec || !comspec[0])
                    {
                        const char *root = getenv("SystemRoot");
                        if (root && root[0])
                        {
                            buf_append(&comspec_path.b, root, strlen(root));
                            buf_append(&comspec_path.b, "\\", 1);
                        }
                        buf_append(&comspec_path.b, "System32\\cmd.exe", 16);
                        buf_append(&comspec_path.b, "", 1);
                        comspec = comspec_path.b.data;
                        if (!is_absolute_path(comspec))
                        {
                            err->kind = ERR_NOT_FOUND;
                            snprintf(err->message, sizeof err->message,
                                     "shell not found: neither %%ComSpec%% nor %%SystemRoot%% is set");
                            return false;
                        }
                    }
                    if (is_absolute_path(comspec))
                        application = comspec;
                }
                buf_append(&shell_line.b, comspec, strlen(comspec));
                buf_append(&shell_line.b, " /c \"", 5);
                buf_append(&shell_line.b, cmd.b.data ? cmd.b.data : "", cmd.b.size);
                buf_append(&shell_line.b, "\"", 1);
                buf_append(&shell_line.b, "", 1);
            }
            else
            {
                buf_append(&cmd.b, "", 1);
                const char *program = application ? application : (req.argc > 0 ? req.argv[0] : "");
                if (!req.args_is_string &&
                    (ends_with_nocase(program, strlen(program), ".bat") || ends_with_nocase(program, strlen(program), ".cmd")) &&
                    !batch_args_are_safe(req))
                {
                    fill_value_error(err, "a batch file was given an argument that cmd.exe would read as a command "
                                          "(one of \" % ^ & | < > or a line break); use shell=True or pass it another way");
                    return false;
                }
            }
            const char *line = req.shell ? shell_line.b.data : cmd.b.data;
            const size_t line_len = req.shell ? shell_line.b.size - 1 : cmd.b.size - 1;

            ct::Vector<wchar_t> wide_line, wide_app, wide_cwd, wide_env;
            if (!widen(line, line_len, &wide_line) || (application && !widen(application, strlen(application), &wide_app)) ||
                (req.cwd && !widen(req.cwd, strlen(req.cwd), &wide_cwd)))
            {
                fill_value_error(err, "invalid UTF-8 in the command, the program or the directory");
                return false;
            }
            if (req.env && !build_environment(req, &wide_env))
            {
                fill_value_error(err, "invalid UTF-8 in the environment");
                return false;
            }

            /* the child's three standard handles */
            ChildHandles ch;
            HANDLE parent_in = nullptr, parent_out = nullptr, parent_err = nullptr;
            DWORD failure = 0;

            auto duplicate_stream = [&](const Stream *s, int slot) -> DWORD
            {
                if (!s || s->closed)
                    return ERROR_INVALID_HANDLE;
                HANDLE dup = nullptr;
                if (!DuplicateHandle(GetCurrentProcess(), (HANDLE)s->handle, GetCurrentProcess(), &dup, 0, TRUE,
                                     DUPLICATE_SAME_ACCESS))
                    return GetLastError();
                ch.h[slot] = dup;
                ch.owned[slot] = true;
                return 0;
            };

            switch (req.in)
            {
            case REDIRECT_PIPE:
            {
                HANDLE r = nullptr, w = nullptr;
                failure = pipe_pair(&r, &w, false);
                if (!failure)
                {
                    ch.h[0] = r;
                    ch.owned[0] = true;
                    parent_in = w;
                }
                break;
            }
            case REDIRECT_DEVNULL:
                failure = open_devnull(&ch);
                ch.h[0] = ch.devnull;
                break;
            case REDIRECT_STREAM:
                failure = duplicate_stream(req.in_stream, 0);
                break;
            default:
                failure = inherit_std(STD_INPUT_HANDLE, true, &ch, 0);
                break;
            }
            if (!failure)
            {
                switch (req.out)
                {
                case REDIRECT_PIPE:
                {
                    HANDLE r = nullptr, w = nullptr;
                    failure = pipe_pair(&r, &w, true);
                    if (!failure)
                    {
                        ch.h[1] = w;
                        ch.owned[1] = true;
                        parent_out = r;
                    }
                    break;
                }
                case REDIRECT_DEVNULL:
                    failure = open_devnull(&ch);
                    ch.h[1] = ch.devnull;
                    break;
                case REDIRECT_STREAM:
                    failure = duplicate_stream(req.out_stream, 1);
                    break;
                default:
                    failure = inherit_std(STD_OUTPUT_HANDLE, false, &ch, 1);
                    break;
                }
            }
            if (!failure)
            {
                switch (req.err)
                {
                case REDIRECT_PIPE:
                {
                    HANDLE r = nullptr, w = nullptr;
                    failure = pipe_pair(&r, &w, true);
                    if (!failure)
                    {
                        ch.h[2] = w;
                        ch.owned[2] = true;
                        parent_err = r;
                    }
                    break;
                }
                case REDIRECT_DEVNULL:
                    failure = open_devnull(&ch);
                    ch.h[2] = ch.devnull;
                    break;
                case REDIRECT_STREAM:
                    failure = duplicate_stream(req.err_stream, 2);
                    break;
                case REDIRECT_TO_STDOUT:
                    ch.h[2] = ch.h[1];
                    break;
                default:
                    failure = inherit_std(STD_ERROR_HANDLE, false, &ch, 2);
                    break;
                }
            }
            auto close_parent_ends = [&]()
            {
                if (parent_in)
                    CloseHandle(parent_in);
                if (parent_out)
                    CloseHandle(parent_out);
                if (parent_err)
                    CloseHandle(parent_err);
                parent_in = parent_out = parent_err = nullptr;
            };
            if (failure)
            {
                close_parent_ends();
                ch.close_all();
                fill_error(err, failure);
                return false;
            }

            /* only these three handles may be inherited: the list, without repeats and without the console's
            ** pseudo handles (their two low bits are set), which the system refuses in it */
            HANDLE inherit[3];
            DWORD inherit_count = 0;
            for (int i = 0; i < 3; i++)
            {
                const HANDLE h = ch.h[i];
                if (!valid_handle(h))
                    continue;
                if (((uintptr_t)h & 3u) == 3u && GetFileType(h) == FILE_TYPE_CHAR)
                    continue;
                bool seen = false;
                for (DWORD k = 0; k < inherit_count; k++)
                    seen = seen || inherit[k] == h;
                if (!seen)
                    inherit[inherit_count++] = h;
            }

            STARTUPINFOEXW si;
            ZeroMemory(&si, sizeof si);
            si.StartupInfo.cb = inherit_count > 0 ? sizeof(STARTUPINFOEXW) : sizeof(STARTUPINFOW);
            si.StartupInfo.dwFlags = STARTF_USESTDHANDLES;
            si.StartupInfo.hStdInput = ch.h[0];
            si.StartupInfo.hStdOutput = ch.h[1];
            si.StartupInfo.hStdError = ch.h[2];
            if (req.shell)
            {
                si.StartupInfo.dwFlags |= STARTF_USESHOWWINDOW;
                si.StartupInfo.wShowWindow = SW_HIDE;
            }

            void *attribute_storage = nullptr;
            bool attributes_ready = false;
            if (inherit_count > 0)
            {
                SIZE_T size = 0;
                InitializeProcThreadAttributeList(nullptr, 1, 0, &size);
                attribute_storage = malloc(size);
                si.lpAttributeList = (LPPROC_THREAD_ATTRIBUTE_LIST)attribute_storage;
                if (!attribute_storage || !InitializeProcThreadAttributeList(si.lpAttributeList, 1, 0, &size))
                {
                    failure = attribute_storage ? GetLastError() : ERROR_NOT_ENOUGH_MEMORY;
                }
                else
                {
                    attributes_ready = true;
                    if (!UpdateProcThreadAttribute(si.lpAttributeList, 0, PROC_THREAD_ATTRIBUTE_HANDLE_LIST, inherit,
                                                   inherit_count * sizeof(HANDLE), nullptr, nullptr))
                        failure = GetLastError();
                }
            }
            if (failure)
            {
                if (attributes_ready)
                    DeleteProcThreadAttributeList(si.lpAttributeList);
                free(attribute_storage);
                close_parent_ends();
                ch.close_all();
                fill_error(err, failure);
                return false;
            }

            DWORD flags = CREATE_NO_WINDOW | CREATE_SUSPENDED;
            if (inherit_count > 0)
                flags |= EXTENDED_STARTUPINFO_PRESENT;
            if (req.env)
                flags |= CREATE_UNICODE_ENVIRONMENT;

            PROCESS_INFORMATION pi;
            ZeroMemory(&pi, sizeof pi);
            const BOOL created = CreateProcessW(application ? wide_app.data() : nullptr, wide_line.data(), nullptr, nullptr,
                                                inherit_count > 0 ? TRUE : FALSE, flags, req.env ? wide_env.data() : nullptr,
                                                req.cwd ? wide_cwd.data() : nullptr, &si.StartupInfo, &pi);
            const DWORD create_error = created ? 0 : GetLastError();
            if (attributes_ready)
                DeleteProcThreadAttributeList(si.lpAttributeList);
            free(attribute_storage);
            ch.close_all();
            if (!created)
            {
                close_parent_ends();
                fill_error(err, create_error);
                return false;
            }

            /* Suspended until it is in the job, so nothing it starts can get out of it. Without a job (the
            ** process is in one that does not nest) the child still runs; only the process is then ended. */
            HANDLE job = CreateJobObjectW(nullptr, nullptr);
            if (job && !AssignProcessToJobObject(job, pi.hProcess))
            {
                CloseHandle(job);
                job = nullptr;
            }
            if (ResumeThread(pi.hThread) == (DWORD)-1)
            {
                const DWORD e = GetLastError();
                TerminateProcess(pi.hProcess, 1);
                CloseHandle(pi.hThread);
                CloseHandle(pi.hProcess);
                if (job)
                    CloseHandle(job);
                close_parent_ends();
                fill_error(err, e);
                return false;
            }
            CloseHandle(pi.hThread);

            Child *c = (Child *)malloc(sizeof(Child));
            Stream *s_in = parent_in ? stream_make(parent_in, true) : nullptr;
            Stream *s_out = parent_out ? stream_make(parent_out, false) : nullptr;
            Stream *s_err = parent_err ? stream_make(parent_err, false) : nullptr;
            if (!c || (parent_in && !s_in) || (parent_out && !s_out) || (parent_err && !s_err))
            {
                if (s_in)
                    stream_unref(s_in);
                else if (parent_in)
                    CloseHandle(parent_in);
                if (s_out)
                    stream_unref(s_out);
                else if (parent_out)
                    CloseHandle(parent_out);
                if (s_err)
                    stream_unref(s_err);
                else if (parent_err)
                    CloseHandle(parent_err);
                TerminateProcess(pi.hProcess, 1);
                CloseHandle(pi.hProcess);
                if (job)
                    CloseHandle(job);
                free(c);
                fill_error(err, ERROR_NOT_ENOUGH_MEMORY);
                return false;
            }
            c->process = pi.hProcess;
            c->job = job;
            c->pid = pi.dwProcessId;
            c->reaped = false;
            c->code = 0;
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

        namespace
        {
            /* The wait decides, not the exit code: a program may end with 259 (STILL_ACTIVE). */
            void record_exit(Child *c)
            {
                DWORD code = 0;
                if (!GetExitCodeProcess(c->process, &code))
                    code = 0xFFFFFFFFu;
                c->reaped = true;
                c->code = (int64_t)code;
            }
        } /* namespace */

        bool child_poll(Child *c, int64_t *code)
        {
            if (!c->reaped)
            {
                const DWORD r = WaitForSingleObject(c->process, 0);
                if (r == WAIT_OBJECT_0 || r == WAIT_FAILED)
                    record_exit(c);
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
            if (!c->reaped)
            {
                DWORD ms = INFINITE;
                if (timeout >= 0)
                {
                    const double want = timeout * 1000.0 + 0.999999;
                    ms = want >= 4294967294.0 ? 4294967294u : (DWORD)want;
                }
                const DWORD r = WaitForSingleObject(c->process, ms);
                if (r == WAIT_TIMEOUT)
                    return false;
                record_exit(c);
            }
            *code = c->code;
            return true;
        }

        void child_terminate(Child *c) { child_kill(c); }

        void child_kill(Child *c)
        {
            int64_t code;
            if (child_poll(c, &code))
                return;
            if (c->job && TerminateJobObject(c->job, 1))
                return;
            TerminateProcess(c->process, 1);
        }

        void child_release(Child *c)
        {
            if (!c)
                return;
            if (c->process)
                CloseHandle(c->process);
            if (c->job)
                CloseHandle(c->job);
            free(c);
        }

        /* =========================================================
        ** streams
        ** ========================================================= */

        struct Worker
        {
            struct Comm *comm;
            Stream *stream;
            ByteBuf *sink; /* a reader's buffer; null for the writer */
            HANDLE thread;
            LONG finished;
        };

        namespace
        {
            /* A reader or writer thread is told to stop by cancelling the I/O it is blocked in, and waited for. */
            void stop_worker(Worker *w)
            {
                if (!w->thread)
                    return;
                while (WaitForSingleObject(w->thread, 0) != WAIT_OBJECT_0)
                {
                    if (w->stream && valid_handle((HANDLE)w->stream->handle))
                        CancelIoEx((HANDLE)w->stream->handle, nullptr);
                    WaitForSingleObject(w->thread, 10);
                }
                CloseHandle(w->thread);
                w->thread = nullptr;
                if (w->stream)
                    w->stream->worker = nullptr;
            }

            void close_handle(Stream *s)
            {
                HANDLE h = (HANDLE)s->handle;
                s->closed = true;
                s->handle = (intptr_t)INVALID_HANDLE_VALUE;
                if (valid_handle(h))
                    CloseHandle(h);
            }
        } /* namespace */

        void stream_ref(Stream *s)
        {
            if (s)
                InterlockedIncrement((volatile LONG *)&s->refs);
        }

        void stream_close(Stream *s)
        {
            if (!s || InterlockedExchange((volatile LONG *)&s->closing, 1))
                return;
            if (s->worker)
                stop_worker((Worker *)s->worker);
            close_handle(s);
        }

        void stream_unref(Stream *s)
        {
            if (!s)
                return;
            if (InterlockedDecrement((volatile LONG *)&s->refs) == 0)
            {
                stream_close(s);
                buf_free(&s->ahead);
                free(s);
            }
        }

        long stream_read(Stream *s, char *buf, size_t n, int *os_error)
        {
            if (n > 0x40000000u)
                n = 0x40000000u;
            DWORD got = 0;
            if (ReadFile((HANDLE)s->handle, buf, (DWORD)n, &got, nullptr))
                return (long)got;
            const DWORD e = GetLastError();
            if (e == ERROR_BROKEN_PIPE || e == ERROR_HANDLE_EOF)
                return 0;
            *os_error = (int)e;
            return -1;
        }

        int stream_write(Stream *s, const char *p, size_t n, int *os_error)
        {
            while (n > 0)
            {
                DWORD chunk = n > 0x40000000u ? 0x40000000u : (DWORD)n;
                DWORD wrote = 0;
                if (!WriteFile((HANDLE)s->handle, p, chunk, &wrote, nullptr))
                {
                    const DWORD e = GetLastError();
                    if (e == ERROR_BROKEN_PIPE || e == ERROR_NO_DATA)
                        return 1;
                    *os_error = (int)e;
                    return -1;
                }
                p += wrote;
                n -= wrote;
            }
            return 0;
        }

        /* =========================================================
        ** communicate: a thread for each pipe, as the reference implementation does on this system
        ** ========================================================= */

        struct Comm
        {
            Stream *in;
            Stream *out;
            Stream *err;
            ByteBuf out_buf;
            ByteBuf err_buf;
            CRITICAL_SECTION lock;
            bool started;
            char *input;
            size_t input_len;
            Worker reader_out;
            Worker reader_err;
            Worker writer;
            LONG too_big;
            LONG write_error;
        };

        namespace
        {
            DWORD WINAPI reader_main(LPVOID arg)
            {
                Worker *w = (Worker *)arg;
                Comm *c = w->comm;
                char *tmp = (char *)malloc(65536);
                if (tmp)
                {
                    for (;;)
                    {
                        if (w->stream->closed)
                            break;
                        int os_error = 0;
                        const long n = stream_read(w->stream, tmp, 65536, &os_error);
                        if (n <= 0)
                            break;
                        EnterCriticalSection(&c->lock);
                        const bool ok = buf_append(w->sink, tmp, (size_t)n) && w->sink->size <= kMaxValueBytes;
                        LeaveCriticalSection(&c->lock);
                        if (!ok)
                        {
                            InterlockedExchange(&c->too_big, 1);
                            break;
                        }
                    }
                    free(tmp);
                }
                InterlockedExchange(&w->finished, 1);
                return 0;
            }

            DWORD WINAPI writer_main(LPVOID arg)
            {
                Worker *w = (Worker *)arg;
                Comm *c = w->comm;
                int os_error = 0;
                if (stream_write(w->stream, c->input, c->input_len, &os_error) < 0)
                    InterlockedExchange(&c->write_error, os_error ? os_error : 1);
                if (!InterlockedExchange((volatile LONG *)&w->stream->closing, 1))
                    close_handle(w->stream);
                InterlockedExchange(&w->finished, 1);
                return 0;
            }

            bool start_worker(Worker *w, Comm *c, Stream *s, ByteBuf *sink, LPTHREAD_START_ROUTINE proc)
            {
                w->comm = c;
                w->stream = s;
                w->sink = sink;
                w->finished = 0;
                w->thread = CreateThread(nullptr, 0, proc, w, 0, nullptr);
                if (!w->thread)
                    return false;
                s->worker = w;
                return true;
            }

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
        } /* namespace */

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
            InitializeCriticalSection(&c->lock);
            return c;
        }

        ByteBuf *comm_out(Comm *c) { return &c->out_buf; }
        ByteBuf *comm_err(Comm *c) { return &c->err_buf; }

        void comm_peek(Comm *c, ByteBuf *out_copy, ByteBuf *err_copy)
        {
            buf_init(out_copy);
            buf_init(err_copy);
            EnterCriticalSection(&c->lock);
            buf_append(out_copy, c->out_buf.data, c->out_buf.size);
            buf_append(err_copy, c->err_buf.data, c->err_buf.size);
            LeaveCriticalSection(&c->lock);
        }

        void comm_destroy(Comm *c)
        {
            if (!c)
                return;
            stop_worker(&c->reader_out);
            stop_worker(&c->reader_err);
            stop_worker(&c->writer);
            DeleteCriticalSection(&c->lock);
            buf_free(&c->out_buf);
            buf_free(&c->err_buf);
            free(c->input);
            stream_unref(c->in);
            stream_unref(c->out);
            stream_unref(c->err);
            free(c);
        }

        int comm_run(Comm *c, const char *input, size_t input_len, double timeout, int *os_error)
        {
            const double endtime = timeout >= 0 ? monotonic_seconds() + timeout : -1.0;

            if (!c->started)
            {
                c->started = true;
                take_ahead(c->out, &c->out_buf);
                take_ahead(c->err, &c->err_buf);
                if (c->in && !c->in->closed && input_len == 0)
                    stream_close(c->in);
                if (c->in && !c->in->closed)
                {
                    c->input = (char *)malloc(input_len);
                    if (!c->input)
                    {
                        *os_error = (int)ERROR_NOT_ENOUGH_MEMORY;
                        return -1;
                    }
                    memcpy(c->input, input, input_len);
                    c->input_len = input_len;
                    if (!start_worker(&c->writer, c, c->in, nullptr, writer_main))
                    {
                        *os_error = (int)GetLastError();
                        return -1;
                    }
                }
                if (c->out && !c->out->closed && !start_worker(&c->reader_out, c, c->out, &c->out_buf, reader_main))
                {
                    *os_error = (int)GetLastError();
                    return -1;
                }
                if (c->err && !c->err->closed && !start_worker(&c->reader_err, c, c->err, &c->err_buf, reader_main))
                {
                    *os_error = (int)GetLastError();
                    return -1;
                }
            }

            Worker *workers[3] = {&c->writer, &c->reader_out, &c->reader_err};
            for (;;)
            {
                HANDLE waiting[3];
                DWORD count = 0;
                for (int i = 0; i < 3; i++)
                {
                    Worker *w = workers[i];
                    if (!w->thread)
                        continue;
                    if (w->finished && WaitForSingleObject(w->thread, 0) == WAIT_OBJECT_0)
                    {
                        stop_worker(w);
                        continue;
                    }
                    waiting[count++] = w->thread;
                }
                if (c->too_big)
                    return 2;
                if (c->write_error)
                {
                    *os_error = (int)c->write_error;
                    return -1;
                }
                if (count == 0)
                    break;
                DWORD ms = INFINITE;
                if (endtime >= 0)
                {
                    const double remaining = endtime - monotonic_seconds();
                    if (remaining < 0)
                        return 1;
                    const double want = remaining * 1000.0 + 0.999999;
                    ms = want >= 4294967294.0 ? 4294967294u : (DWORD)want;
                }
                const DWORD r = WaitForMultipleObjects(count, waiting, FALSE, ms);
                if (r == WAIT_FAILED)
                {
                    *os_error = (int)GetLastError();
                    return -1;
                }
                if (r == WAIT_TIMEOUT)
                {
                    if (monotonic_seconds() >= endtime)
                        return 1;
                }
            }

            if (c->in)
                stream_close(c->in);
            if (c->out)
                stream_close(c->out);
            if (c->err)
                stream_close(c->err);
            return 0;
        }

    } /* namespace proc */
} /* namespace zen */

#endif /* _WIN32 */
