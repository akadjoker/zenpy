/* =========================================================
** builtin_subprocess.cpp — "subprocess" module for Zen
**
** The VM side: arguments, Popen/CompletedProcess/pipe objects and the exceptions.
** The operating-system side is process.h, implemented by process_posix.cpp and process_win32.cpp.
**
** Usage:
**   import subprocess
**   r = subprocess.run(["ls", "-l"], capture_output=True)
**   print(r.returncode, r.stdout)
**
**   p = subprocess.Popen(["sort"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
**   out, err = p.communicate("b\na\n")
**
** Not registered by the VM: a host that wants it calls register_lib(&zen_lib_subprocess).
** ========================================================= */

#include "module.h"
#include "vm.h"
#include "memory.h"
#include "process.h"
#include "text_internal.h"
#include <ct/string.hpp>
#include <ct/vector.hpp>
#include <csignal>
#include <cstdio>
#include <cstring>

namespace zen
{
    namespace
    {
        using proc::ByteBuf;

        /* =========================================================
        ** classes: kept in hidden globals, so each VM has its own and the collector sees them
        ** ========================================================= */

        enum ClassId
        {
            CLS_SUBPROCESS_ERROR,
            CLS_CALLED_PROCESS_ERROR,
            CLS_TIMEOUT_EXPIRED,
            CLS_COMPLETED_PROCESS,
            CLS_POPEN,
            CLS_PIPE,
            CLS_COUNT
        };

        const char *const kHiddenNames[CLS_COUNT] = {
            "__zen_subprocess_SubprocessError", "__zen_subprocess_CalledProcessError", "__zen_subprocess_TimeoutExpired",
            "__zen_subprocess_CompletedProcess", "__zen_subprocess_Popen",             "__zen_subprocess_Pipe",
        };

        const char *const kPublicNames[CLS_COUNT] = {"SubprocessError", "CalledProcessError", "TimeoutExpired",
                                                     "CompletedProcess", nullptr,              nullptr};

        enum
        {
            F_ARGS = 0,
            F_TRACE = 1
        };
        enum
        {
            CPE_RETURNCODE = 2,
            CPE_CMD = 3,
            CPE_OUTPUT = 4,
            CPE_STDERR = 5
        };
        enum
        {
            TE_CMD = 2,
            TE_TIMEOUT = 3,
            TE_OUTPUT = 4,
            TE_STDERR = 5
        };
        enum
        {
            CP_ARGS = 0,
            CP_RETURNCODE = 1,
            CP_STDOUT = 2,
            CP_STDERR = 3
        };
        enum
        {
            PO_ARGS = 0,
            PO_PID = 1,
            PO_RETURNCODE = 2,
            PO_STDIN = 3,
            PO_STDOUT = 4,
            PO_STDERR = 5
        };

        ObjClass *class_of(VM *vm, ClassId id)
        {
            const int idx = vm->find_global(kHiddenNames[id]);
            if (idx < 0)
                return nullptr;
            const Value v = vm->get_global(idx);
            return is_class(v) ? as_class(v) : nullptr;
        }

        ObjInstance *new_object(VM *vm, ClassId id)
        {
            ObjClass *k = class_of(vm, id);
            if (!k)
            {
                vm->runtime_error("RuntimeError: the subprocess classes are not defined");
                return nullptr;
            }
            return new_instance(&vm->get_gc(), k);
        }

        bool is_object_of(VM *vm, Value v, ClassId id)
        {
            return is_instance(v) && as_instance(v)->klass == class_of(vm, id);
        }

        /* =========================================================
        ** small helpers
        ** ========================================================= */

        Value text_value(VM *vm, const char *p, size_t n)
        {
            return val_obj((Obj *)create_string(&vm->get_gc(), p, (int)n));
        }

        Value list_of(VM *vm, const Value *items, int n)
        {
            GC *gc = &vm->get_gc();
            ObjArray *a = new_array(gc);
            for (int i = 0; i < n; i++)
                array_push(gc, a, items[i]);
            return val_obj((Obj *)a);
        }

        int fail(VM *vm, const char *cls, const char *msg)
        {
            vm->runtime_error("%s: %s", cls, msg);
            return -1;
        }

        int fail_os(VM *vm, int code)
        {
            char text[300];
            proc::describe_error(code, text, sizeof text);
            return fail(vm, "OSError", text);
        }

        int raise_object(VM *vm, ObjInstance *inst)
        {
            if (!inst)
                return -1;
            vm->raise_value(val_obj((Obj *)inst), false);
            return -1;
        }

        int raise_subprocess_error(VM *vm, const char *msg)
        {
            ObjInstance *inst = new_object(vm, CLS_SUBPROCESS_ERROR);
            if (!inst)
                return -1;
            Value text = val_obj((Obj *)vm->make_string(msg));
            inst->fields[F_ARGS] = list_of(vm, &text, 1);
            return raise_object(vm, inst);
        }

        /* str.__repr__ of a name in an error message */
        void append_repr_str(ct::String &out, const char *s, size_t n)
        {
            char quote = '\'';
            if (memchr(s, '\'', n) && !memchr(s, '"', n))
                quote = '"';
            out += quote;
            for (size_t i = 0; i < n; i++)
            {
                const unsigned char c = (unsigned char)s[i];
                if (c == (unsigned char)quote || c == '\\')
                {
                    out += '\\';
                    out += (char)c;
                }
                else if (c == '\n')
                    out += "\\n";
                else if (c == '\r')
                    out += "\\r";
                else if (c == '\t')
                    out += "\\t";
                else if (c < 0x20 || c == 0x7F)
                {
                    char buf[8];
                    snprintf(buf, sizeof buf, "\\x%02x", c);
                    out += buf;
                }
                else
                    out += (char)c;
            }
            out += quote;
        }

        /* repr() as Python writes it: strings quoted and escaped, also inside lists */
        void append_repr(VM *vm, ct::String &out, Value v)
        {
            if (is_string(v))
            {
                append_repr_str(out, as_string(v)->chars, (size_t)as_string(v)->length);
            }
            else if (is_array(v))
            {
                ObjArray *list = as_array(v);
                out += '[';
                for (int32_t i = 0; i < arr_count(list); i++)
                {
                    if (i)
                        out += ", ";
                    append_repr(vm, out, list->data[i]);
                }
                out += ']';
            }
            else
            {
                zen_append_value(vm, out, v, true);
            }
        }

        /* str() of a value: a string as it is, anything else as its repr */
        void append_str(VM *vm, ct::String &out, Value v)
        {
            if (is_string(v))
                out.append(as_string(v)->chars, (size_t)as_string(v)->length);
            else
                append_repr(vm, out, v);
        }

        double timeout_seconds(Value v, bool *bad)
        {
            *bad = false;
            if (is_nil(v))
                return -1.0;
            if (!(is_int(v) || is_float(v) || is_bool(v)))
            {
                *bad = true;
                return -1.0;
            }
            const double d = to_number(v);
            if (d != d || d < 0)
                return 0.0;
            return d;
        }

        /* "\r\n" and "\r" read as "\n": what text mode does with a child's output */
        void translate_newlines(ByteBuf *b)
        {
            if (b->size == 0)
                return;
            char *first = (char *)memchr(b->data, '\r', b->size);
            if (!first)
                return;
            const char *r = first;
            char *w = first;
            const char *end = b->data + b->size;
            while (r < end)
            {
                const char c = *r++;
                if (c == '\r')
                {
                    if (r < end && *r == '\n')
                        r++;
                    *w++ = '\n';
                }
                else
                {
                    *w++ = c;
                }
            }
            b->size = (size_t)(w - b->data);
        }

        /* A string (text mode) or a Uint8Array from `n` bytes. Nil, with the error raised, when it cannot be built. */
        Value make_data(VM *vm, const char *p, size_t n, bool text)
        {
            if (n > proc::kMaxValueBytes)
            {
                vm->runtime_error("MemoryError: the output is too large");
                return val_nil();
            }
            if (!vm->check_alloc(n))
                return val_nil();
            if (text)
                return text_value(vm, p, n);
            ObjBuffer *buf = new_buffer(&vm->get_gc(), BUF_UINT8, (int32_t)n);
            if (n)
                memcpy(buf->data, p, n);
            return val_obj((Obj *)buf);
        }

        /* bytes held by a script value that can be sent to a child: a string or a buffer */
        bool data_of(Value v, const char **p, size_t *n)
        {
            if (is_string(v))
            {
                *p = as_string(v)->chars;
                *n = (size_t)as_string(v)->length;
                return true;
            }
            if (is_buffer(v))
            {
                ObjBuffer *b = as_buffer(v);
                *p = (const char *)b->data;
                *n = (size_t)b->count * (size_t)buffer_elem_size[b->btype];
                return true;
            }
            return false;
        }

        /* =========================================================
        ** keyword arguments
        ** ========================================================= */

        enum Param
        {
            P_ARGS,
            P_BUFSIZE,
            P_EXECUTABLE,
            P_STDIN,
            P_STDOUT,
            P_STDERR,
            P_PREEXEC_FN,
            P_CLOSE_FDS,
            P_SHELL,
            P_CWD,
            P_ENV,
            P_UNIVERSAL_NEWLINES,
            P_STARTUPINFO,
            P_CREATIONFLAGS,
            P_RESTORE_SIGNALS,
            P_START_NEW_SESSION,
            P_PASS_FDS,
            P_USER,
            P_GROUP,
            P_EXTRA_GROUPS,
            P_ENCODING,
            P_ERRORS,
            P_TEXT,
            P_UMASK,
            P_PIPESIZE,
            P_PROCESS_GROUP,
            P_INPUT,
            P_CAPTURE_OUTPUT,
            P_TIMEOUT,
            P_CHECK,
            P_COUNT
        };

        const char *const kParamNames[P_COUNT] = {
            "args",         "bufsize",   "executable",       "stdin",     "stdout",    "stderr",  "preexec_fn",
            "close_fds",    "shell",     "cwd",              "env",       "universal_newlines", "startupinfo",
            "creationflags", "restore_signals", "start_new_session", "pass_fds", "user", "group", "extra_groups",
            "encoding",     "errors",    "text",             "umask",     "pipesize",  "process_group",
            "input",        "capture_output", "timeout",     "check"};

        enum Extras
        {
            X_NONE = 0,
            X_INPUT = 1,
            X_CAPTURE = 2,
            X_TIMEOUT = 4,
            X_CHECK = 8
        };

        unsigned extra_bit(int param)
        {
            switch (param)
            {
            case P_INPUT:
                return X_INPUT;
            case P_CAPTURE_OUTPUT:
                return X_CAPTURE;
            case P_TIMEOUT:
                return X_TIMEOUT;
            case P_CHECK:
                return X_CHECK;
            default:
                return 0;
            }
        }

        struct Bound
        {
            Value v[P_COUNT];
            bool given[P_COUNT];
        };

        /* `args` by position, everything else by name, as the module's functions take them. */
        bool bind_params(VM *vm, Value *args, int nargs, unsigned allowed, Bound *b)
        {
            for (int i = 0; i < P_COUNT; i++)
            {
                b->v[i] = val_nil();
                b->given[i] = false;
            }
            if (nargs > 1)
            {
                vm->runtime_error("TypeError: takes 1 positional argument but %d were given", nargs);
                return false;
            }
            if (nargs == 1)
            {
                b->v[P_ARGS] = args[0];
                b->given[P_ARGS] = true;
            }
            if (ObjMap *kw = vm->kwargs())
            {
                for (int32_t i = 0; i < kw->capacity; i++)
                {
                    if (kw->nodes[i].hash == 0xFFFFFFFFu)
                        continue;
                    const Value key = kw->nodes[i].key;
                    if (!is_string(key))
                    {
                        vm->runtime_error("TypeError: keywords must be strings");
                        return false;
                    }
                    int idx = -1;
                    for (int k = 0; k < P_COUNT; k++)
                    {
                        if (strcmp(kParamNames[k], as_string(key)->chars) == 0)
                        {
                            idx = k;
                            break;
                        }
                    }
                    if (idx < 0 || (idx >= P_INPUT && !(allowed & extra_bit(idx))))
                    {
                        vm->runtime_error("TypeError: Popen.__init__() got an unexpected keyword argument '%s'",
                                          as_string(key)->chars);
                        return false;
                    }
                    if (b->given[idx])
                    {
                        vm->runtime_error("TypeError: Popen.__init__() got multiple values for argument '%s'",
                                          kParamNames[idx]);
                        return false;
                    }
                    b->v[idx] = kw->nodes[i].value;
                    b->given[idx] = true;
                }
            }
            if (!b->given[P_ARGS])
            {
                vm->runtime_error("TypeError: Popen.__init__() missing 1 required positional argument: 'args'");
                return false;
            }
            return true;
        }

        /* =========================================================
        ** what a launch needs, taken from the arguments
        ** ========================================================= */

        struct Launch
        {
            ct::Vector<const char *> argv;
            bool args_is_string;
            bool shell;
            const char *executable;
            const char *cwd;
            ct::Vector<ct::String> env_store;
            ct::Vector<const char *> env;
            bool has_env;
            proc::Redirect in, out, err;
            proc::Stream *in_stream, *out_stream, *err_stream;
            bool text;
            Value args_value;

            Launch()
                : args_is_string(false), shell(false), executable(nullptr), cwd(nullptr), has_env(false),
                  in(proc::REDIRECT_INHERIT), out(proc::REDIRECT_INHERIT), err(proc::REDIRECT_INHERIT), in_stream(nullptr),
                  out_stream(nullptr), err_stream(nullptr), text(true), args_value(val_nil())
            {
            }
        };

        const int kPipe = -1;
        const int kStdout = -2;
        const int kDevnull = -3;

        struct PipeData
        {
            proc::Stream *stream;
            bool text;
        };

        bool path_arg(VM *vm, Value v, const char **out)
        {
            if (!is_string(v))
            {
                vm->runtime_error("TypeError: expected str, bytes or os.PathLike object, not %s", zen_type_name(v));
                return false;
            }
            if (strlen(as_string(v)->chars) != (size_t)as_string(v)->length)
            {
                vm->runtime_error("ValueError: embedded null byte");
                return false;
            }
            *out = as_string(v)->chars;
            return true;
        }

        bool redirect_arg(VM *vm, Value v, const char *name, int which, proc::Redirect *r, proc::Stream **stream)
        {
            *r = proc::REDIRECT_INHERIT;
            *stream = nullptr;
            if (is_nil(v))
                return true;
            if (is_int(v))
            {
                const int64_t n = v.as.integer;
                if (n == kPipe)
                {
                    *r = proc::REDIRECT_PIPE;
                    return true;
                }
                if (n == kDevnull)
                {
                    *r = proc::REDIRECT_DEVNULL;
                    return true;
                }
                if (n == kStdout && which == 2)
                {
                    *r = proc::REDIRECT_TO_STDOUT;
                    return true;
                }
                vm->runtime_error("ValueError: %s must be None, PIPE, DEVNULL%s or a pipe of another process", name,
                                  which == 2 ? ", STDOUT" : "");
                return false;
            }
            if (is_object_of(vm, v, CLS_PIPE))
            {
                PipeData *pd = zen_instance_data<PipeData>(v);
                if (!pd || pd->stream->closed)
                {
                    vm->runtime_error("ValueError: %s is a closed pipe", name);
                    return false;
                }
                if (pd->stream->writable != (which != 0))
                {
                    vm->runtime_error("ValueError: %s is a pipe that goes the wrong way", name);
                    return false;
                }
                *r = proc::REDIRECT_STREAM;
                *stream = pd->stream;
                return true;
            }
            vm->runtime_error("TypeError: %s must be None, PIPE, DEVNULL%s or a pipe of another process", name,
                              which == 2 ? ", STDOUT" : "");
            return false;
        }

        bool fill_launch(VM *vm, const Bound &b, Launch *L)
        {
            /* arguments the system could do and this module does not */
            static const int kUnsupported[] = {P_PREEXEC_FN, P_STARTUPINFO, P_USER,    P_GROUP,
                                               P_EXTRA_GROUPS, P_PIPESIZE,   P_PROCESS_GROUP};
            for (int param : kUnsupported)
            {
                if (b.given[param] && !is_nil(b.v[param]) && !(param == P_PIPESIZE && is_int(b.v[param]) &&
                                                               b.v[param].as.integer == -1))
                {
                    vm->runtime_error("NotImplementedError: the '%s' argument of subprocess is not supported",
                                      kParamNames[param]);
                    return false;
                }
            }
            if (b.given[P_CREATIONFLAGS] && is_truthy_full(b.v[P_CREATIONFLAGS]))
            {
                vm->runtime_error("NotImplementedError: the 'creationflags' argument of subprocess is not supported");
                return false;
            }
            if (b.given[P_START_NEW_SESSION] && is_truthy_full(b.v[P_START_NEW_SESSION]))
            {
                vm->runtime_error("NotImplementedError: the 'start_new_session' argument of subprocess is not supported");
                return false;
            }
            if (b.given[P_PASS_FDS] && is_truthy_full(b.v[P_PASS_FDS]))
            {
                vm->runtime_error("NotImplementedError: the 'pass_fds' argument of subprocess is not supported");
                return false;
            }
            if (b.given[P_UMASK] && !(is_int(b.v[P_UMASK]) && b.v[P_UMASK].as.integer == -1) && !is_nil(b.v[P_UMASK]))
            {
                vm->runtime_error("NotImplementedError: the 'umask' argument of subprocess is not supported");
                return false;
            }
            if (b.given[P_BUFSIZE] && !is_nil(b.v[P_BUFSIZE]) && !is_int(b.v[P_BUFSIZE]))
            {
                vm->runtime_error("TypeError: bufsize must be an integer");
                return false;
            }

            /* text mode: encoding, errors, text or universal_newlines; plain text when none is said */
            if (b.given[P_TEXT] && !is_nil(b.v[P_TEXT]) && b.given[P_UNIVERSAL_NEWLINES] && !is_nil(b.v[P_UNIVERSAL_NEWLINES]) &&
                is_truthy_full(b.v[P_TEXT]) != is_truthy_full(b.v[P_UNIVERSAL_NEWLINES]))
            {
                raise_subprocess_error(vm, "Cannot disambiguate when both text and universal_newlines are supplied but "
                                           "different. Pass one or the other.");
                return false;
            }
            bool text = true;
            if (b.given[P_UNIVERSAL_NEWLINES] && !is_nil(b.v[P_UNIVERSAL_NEWLINES]))
                text = is_truthy_full(b.v[P_UNIVERSAL_NEWLINES]);
            if (b.given[P_TEXT] && !is_nil(b.v[P_TEXT]))
                text = is_truthy_full(b.v[P_TEXT]);
            static const int kTextParams[] = {P_ENCODING, P_ERRORS};
            for (int param : kTextParams)
            {
                if (b.given[param] && !is_nil(b.v[param]))
                {
                    if (!is_string(b.v[param]))
                    {
                        vm->runtime_error("TypeError: %s must be a str or None, not %s", kParamNames[param],
                                          zen_type_name(b.v[param]));
                        return false;
                    }
                    text = true;
                }
            }
            L->text = text;

            L->shell = b.given[P_SHELL] && is_truthy_full(b.v[P_SHELL]);

            /* args: a string, or a list of strings */
            L->args_value = b.v[P_ARGS];
            const Value av = b.v[P_ARGS];
            if (is_string(av))
            {
                const char *s;
                if (!path_arg(vm, av, &s))
                    return false;
                L->args_is_string = true;
                L->argv.push_back(s);
            }
            else if (is_array(av))
            {
                ObjArray *list = as_array(av);
                for (int32_t i = 0; i < arr_count(list); i++)
                {
                    const char *s;
                    if (!path_arg(vm, list->data[i], &s))
                        return false;
                    L->argv.push_back(s);
                }
            }
            else
            {
                vm->runtime_error("TypeError: '%s' object is not iterable", zen_type_name(av));
                return false;
            }
            if (L->argv.empty() && !L->shell)
            {
                vm->runtime_error("IndexError: list index out of range");
                return false;
            }

            if (b.given[P_EXECUTABLE] && !is_nil(b.v[P_EXECUTABLE]) && !path_arg(vm, b.v[P_EXECUTABLE], &L->executable))
                return false;
            if (b.given[P_CWD] && !is_nil(b.v[P_CWD]) && !path_arg(vm, b.v[P_CWD], &L->cwd))
                return false;

            if (b.given[P_ENV] && !is_nil(b.v[P_ENV]))
            {
                if (!is_map(b.v[P_ENV]))
                {
                    vm->runtime_error("TypeError: env must be a dict or None, not %s", zen_type_name(b.v[P_ENV]));
                    return false;
                }
                ObjMap *m = as_map(b.v[P_ENV]);
                L->has_env = true;
                for (int32_t i = 0; i < m->capacity; i++)
                {
                    if (m->nodes[i].hash == 0xFFFFFFFFu)
                        continue;
                    const char *k;
                    const char *v;
                    if (!path_arg(vm, m->nodes[i].key, &k) || !path_arg(vm, m->nodes[i].value, &v))
                        return false;
                    if (strchr(k, '='))
                    {
                        vm->runtime_error("ValueError: illegal environment variable name");
                        return false;
                    }
                    ct::String entry;
                    entry += k;
                    entry += '=';
                    entry += v;
                    L->env_store.push_back(entry);
                }
                for (size_t i = 0; i < L->env_store.size(); i++)
                    L->env.push_back(L->env_store[i].c_str());
            }

            if (!redirect_arg(vm, b.v[P_STDIN], "stdin", 0, &L->in, &L->in_stream) ||
                !redirect_arg(vm, b.v[P_STDOUT], "stdout", 1, &L->out, &L->out_stream) ||
                !redirect_arg(vm, b.v[P_STDERR], "stderr", 2, &L->err, &L->err_stream))
                return false;
            return true;
        }

        /* =========================================================
        ** a running child, as the objects and run() hold it
        ** ========================================================= */

        struct PopenState
        {
            proc::Child *child;
            proc::Stream *in;
            proc::Stream *out;
            proc::Stream *err;
            proc::Comm *comm;
            bool text;
            bool done;
            int64_t code;
        };

        void destroy_state(PopenState *st)
        {
            if (!st)
                return;
            proc::comm_destroy(st->comm);
            proc::stream_unref(st->in);
            proc::stream_unref(st->out);
            proc::stream_unref(st->err);
            proc::child_release(st->child);
            free(st);
        }

        void popen_dtor(VM *, void *data) { destroy_state((PopenState *)data); }

        void pipe_dtor(VM *, void *data)
        {
            PipeData *pd = (PipeData *)data;
            if (pd)
            {
                proc::stream_unref(pd->stream);
                free(pd);
            }
        }

        int raise_spawn_error(VM *vm, const Launch &L, const proc::SpawnError &se)
        {
            const char *cls = "OSError";
            if (se.kind == proc::ERR_NOT_FOUND)
                cls = "FileNotFoundError";
            else if (se.kind == proc::ERR_PERMISSION)
                cls = "PermissionError";
            else if (se.kind == proc::ERR_VALUE)
                cls = "ValueError";
            ct::String msg = se.message;
            if (!se.no_filename && se.kind != proc::ERR_VALUE)
            {
                const char *name = se.filename_is_cwd ? L.cwd : nullptr;
                if (!se.filename_is_cwd)
                {
                    if (L.executable)
                        name = L.executable;
                    else if (L.shell)
                        name = "/bin/sh";
                    else if (!L.argv.empty())
                        name = L.argv[0];
                }
                if (name)
                {
                    msg += ": ";
                    append_repr_str(msg, name, strlen(name));
                }
            }
            return fail(vm, cls, msg.c_str());
        }

        PopenState *start_child(VM *vm, const Launch &L)
        {
            zen_write_out_files(vm); /* the child may read them */
            proc::SpawnRequest rq;
            rq.argv = L.argv.data();
            rq.argc = (int)L.argv.size();
            rq.args_is_string = L.args_is_string;
            rq.shell = L.shell;
            rq.executable = L.executable;
            rq.cwd = L.cwd;
            static const char *const kNoEnvironment[1] = {nullptr};
            rq.env = L.has_env ? (L.env.empty() ? kNoEnvironment : L.env.data()) : nullptr;
            rq.env_count = (int)L.env.size();
            rq.in = L.in;
            rq.out = L.out;
            rq.err = L.err;
            rq.in_stream = L.in_stream;
            rq.out_stream = L.out_stream;
            rq.err_stream = L.err_stream;

            proc::Spawned sp;
            proc::SpawnError se;
            if (!proc::spawn(rq, &sp, &se))
            {
                raise_spawn_error(vm, L, se);
                return nullptr;
            }
            PopenState *st = (PopenState *)calloc(1, sizeof(PopenState));
            if (!st)
            {
                proc::child_kill(sp.child);
                int64_t code;
                proc::child_wait(sp.child, -1.0, &code);
                proc::child_release(sp.child);
                proc::stream_unref(sp.in);
                proc::stream_unref(sp.out);
                proc::stream_unref(sp.err);
                vm->runtime_error("MemoryError: out of memory");
                return nullptr;
            }
            st->child = sp.child;
            st->in = sp.in;
            st->out = sp.out;
            st->err = sp.err;
            st->text = L.text;
            return st;
        }

        /* the child has ended: remember how */
        bool state_poll(PopenState *st, int64_t *code)
        {
            if (!st->done && proc::child_poll(st->child, &st->code))
                st->done = true;
            if (st->done)
            {
                *code = st->code;
                return true;
            }
            return false;
        }

        bool state_wait(PopenState *st, double timeout, int64_t *code)
        {
            if (!st->done && proc::child_wait(st->child, timeout, &st->code))
                st->done = true;
            if (st->done)
            {
                *code = st->code;
                return true;
            }
            return false;
        }

        /* =========================================================
        ** the exceptions
        ** ========================================================= */

        int raise_called_process_error(VM *vm, int64_t rc, Value cmd, Value output, Value errout)
        {
            ObjInstance *inst = new_object(vm, CLS_CALLED_PROCESS_ERROR);
            if (!inst)
                return -1;
            const Value pair[2] = {val_int(rc), cmd};
            inst->fields[F_ARGS] = list_of(vm, pair, 2);
            inst->fields[CPE_RETURNCODE] = val_int(rc);
            inst->fields[CPE_CMD] = cmd;
            inst->fields[CPE_OUTPUT] = output;
            inst->fields[CPE_STDERR] = errout;
            return raise_object(vm, inst);
        }

        int raise_timeout_expired(VM *vm, Value cmd, Value timeout, Value output, Value errout)
        {
            ObjInstance *inst = new_object(vm, CLS_TIMEOUT_EXPIRED);
            if (!inst)
                return -1;
            const Value pair[2] = {cmd, timeout};
            inst->fields[F_ARGS] = list_of(vm, pair, 2);
            inst->fields[TE_CMD] = cmd;
            inst->fields[TE_TIMEOUT] = timeout;
            inst->fields[TE_OUTPUT] = output;
            inst->fields[TE_STDERR] = errout;
            return raise_object(vm, inst);
        }

        /* TimeoutExpired with whatever the child had written so far */
        int raise_timeout_with_output(VM *vm, PopenState *st, Value cmd, Value timeout)
        {
            Value out = val_nil();
            Value errout = val_nil();
            if (st->comm)
            {
                ByteBuf po, pe;
                proc::comm_peek(st->comm, &po, &pe);
                if (st->out && po.size)
                {
                    if (st->text)
                        translate_newlines(&po);
                    out = make_data(vm, po.data, po.size, st->text);
                }
                if (st->err && pe.size)
                {
                    if (st->text)
                        translate_newlines(&pe);
                    errout = make_data(vm, pe.data, pe.size, st->text);
                }
                proc::buf_free(&po);
                proc::buf_free(&pe);
            }
            return raise_timeout_expired(vm, cmd, timeout, out, errout);
        }

        struct SignalName
        {
            int number;
            const char *name;
        };

        const SignalName kSignalNames[] = {
#ifdef SIGHUP
            {SIGHUP, "SIGHUP"},
#endif
#ifdef SIGINT
            {SIGINT, "SIGINT"},
#endif
#ifdef SIGQUIT
            {SIGQUIT, "SIGQUIT"},
#endif
#ifdef SIGILL
            {SIGILL, "SIGILL"},
#endif
#ifdef SIGTRAP
            {SIGTRAP, "SIGTRAP"},
#endif
#ifdef SIGABRT
            {SIGABRT, "SIGABRT"},
#endif
#ifdef SIGBUS
            {SIGBUS, "SIGBUS"},
#endif
#ifdef SIGFPE
            {SIGFPE, "SIGFPE"},
#endif
#ifdef SIGKILL
            {SIGKILL, "SIGKILL"},
#endif
#ifdef SIGUSR1
            {SIGUSR1, "SIGUSR1"},
#endif
#ifdef SIGSEGV
            {SIGSEGV, "SIGSEGV"},
#endif
#ifdef SIGUSR2
            {SIGUSR2, "SIGUSR2"},
#endif
#ifdef SIGPIPE
            {SIGPIPE, "SIGPIPE"},
#endif
#ifdef SIGALRM
            {SIGALRM, "SIGALRM"},
#endif
#ifdef SIGTERM
            {SIGTERM, "SIGTERM"},
#endif
#ifdef SIGSTKFLT
            {SIGSTKFLT, "SIGSTKFLT"},
#endif
#ifdef SIGCHLD
            {SIGCHLD, "SIGCHLD"},
#endif
#ifdef SIGCONT
            {SIGCONT, "SIGCONT"},
#endif
#ifdef SIGSTOP
            {SIGSTOP, "SIGSTOP"},
#endif
#ifdef SIGTSTP
            {SIGTSTP, "SIGTSTP"},
#endif
#ifdef SIGTTIN
            {SIGTTIN, "SIGTTIN"},
#endif
#ifdef SIGTTOU
            {SIGTTOU, "SIGTTOU"},
#endif
#ifdef SIGURG
            {SIGURG, "SIGURG"},
#endif
#ifdef SIGXCPU
            {SIGXCPU, "SIGXCPU"},
#endif
#ifdef SIGXFSZ
            {SIGXFSZ, "SIGXFSZ"},
#endif
#ifdef SIGVTALRM
            {SIGVTALRM, "SIGVTALRM"},
#endif
#ifdef SIGPROF
            {SIGPROF, "SIGPROF"},
#endif
#ifdef SIGWINCH
            {SIGWINCH, "SIGWINCH"},
#endif
#ifdef SIGIO
            {SIGIO, "SIGIO"},
#endif
#ifdef SIGPWR
            {SIGPWR, "SIGPWR"},
#endif
#ifdef SIGSYS
            {SIGSYS, "SIGSYS"},
#endif
            {0, nullptr}};

        /* ---- CalledProcessError ---- */

        int called_process_error_init(VM *vm, Value *args, int nargs)
        {
            ObjInstance *self = as_instance(args[-1]);
            if (nargs < 2 || nargs > 4)
            {
                vm->runtime_error("TypeError: CalledProcessError() takes from 2 to 4 arguments but %d were given", nargs);
                return -1;
            }
            self->fields[F_ARGS] = list_of(vm, args, nargs);
            self->fields[CPE_RETURNCODE] = args[0];
            self->fields[CPE_CMD] = args[1];
            self->fields[CPE_OUTPUT] = nargs > 2 ? args[2] : val_nil();
            self->fields[CPE_STDERR] = nargs > 3 ? args[3] : val_nil();
            if (ObjMap *kw = vm->kwargs())
            {
                bool found = false;
                Value v = map_get(kw, val_obj((Obj *)vm->make_string("output")), &found);
                if (found)
                    self->fields[CPE_OUTPUT] = v;
                v = map_get(kw, val_obj((Obj *)vm->make_string("stderr")), &found);
                if (found)
                    self->fields[CPE_STDERR] = v;
            }
            return 0;
        }

        int called_process_error_str(VM *vm, Value *args, int)
        {
            ObjInstance *self = as_instance(args[-1]);
            ct::String out = "Command '";
            append_str(vm, out, self->fields[CPE_CMD]);
            const Value rc = self->fields[CPE_RETURNCODE];
            const int64_t code = is_int(rc) ? rc.as.integer : 0;
            char buf[96];
            if (code < 0)
            {
                const char *name = nullptr;
                for (const SignalName *s = kSignalNames; s->name; s++)
                    if (s->number == -code)
                        name = s->name;
                if (name)
                    snprintf(buf, sizeof buf, "' died with <Signals.%s: %d>.", name, (int)-code);
                else
                    snprintf(buf, sizeof buf, "' died with unknown signal %d.", (int)-code);
            }
            else
            {
                snprintf(buf, sizeof buf, "' returned non-zero exit status %lld.", (long long)code);
            }
            out += buf;
            args[0] = val_obj((Obj *)vm->make_string(out.c_str(), (int)out.size()));
            return 1;
        }

        int called_process_error_get_stdout(VM *, Value *args, int)
        {
            args[0] = as_instance(args[-1])->fields[CPE_OUTPUT];
            return 1;
        }

        int called_process_error_set_stdout(VM *, Value *args, int)
        {
            as_instance(args[-1])->fields[CPE_OUTPUT] = args[0];
            return 0;
        }

        /* ---- TimeoutExpired ---- */

        int timeout_expired_init(VM *vm, Value *args, int nargs)
        {
            ObjInstance *self = as_instance(args[-1]);
            if (nargs < 2 || nargs > 4)
            {
                vm->runtime_error("TypeError: TimeoutExpired() takes from 2 to 4 arguments but %d were given", nargs);
                return -1;
            }
            self->fields[F_ARGS] = list_of(vm, args, nargs);
            self->fields[TE_CMD] = args[0];
            self->fields[TE_TIMEOUT] = args[1];
            self->fields[TE_OUTPUT] = nargs > 2 ? args[2] : val_nil();
            self->fields[TE_STDERR] = nargs > 3 ? args[3] : val_nil();
            if (ObjMap *kw = vm->kwargs())
            {
                bool found = false;
                Value v = map_get(kw, val_obj((Obj *)vm->make_string("output")), &found);
                if (found)
                    self->fields[TE_OUTPUT] = v;
                v = map_get(kw, val_obj((Obj *)vm->make_string("stderr")), &found);
                if (found)
                    self->fields[TE_STDERR] = v;
            }
            return 0;
        }

        int timeout_expired_str(VM *vm, Value *args, int)
        {
            ObjInstance *self = as_instance(args[-1]);
            ct::String out = "Command '";
            append_str(vm, out, self->fields[TE_CMD]);
            out += "' timed out after ";
            zen_append_value(vm, out, self->fields[TE_TIMEOUT], false);
            out += " seconds";
            args[0] = val_obj((Obj *)vm->make_string(out.c_str(), (int)out.size()));
            return 1;
        }

        int timeout_expired_get_stdout(VM *, Value *args, int)
        {
            args[0] = as_instance(args[-1])->fields[TE_OUTPUT];
            return 1;
        }

        int timeout_expired_set_stdout(VM *, Value *args, int)
        {
            as_instance(args[-1])->fields[TE_OUTPUT] = args[0];
            return 0;
        }

        /* ---- CompletedProcess ---- */

        int completed_process_init(VM *vm, Value *args, int nargs)
        {
            ObjInstance *self = as_instance(args[-1]);
            if (nargs < 2 || nargs > 4)
            {
                vm->runtime_error("TypeError: CompletedProcess() takes from 2 to 4 arguments but %d were given", nargs);
                return -1;
            }
            self->fields[CP_ARGS] = args[0];
            self->fields[CP_RETURNCODE] = args[1];
            self->fields[CP_STDOUT] = nargs > 2 ? args[2] : val_nil();
            self->fields[CP_STDERR] = nargs > 3 ? args[3] : val_nil();
            return 0;
        }

        int completed_process_str(VM *vm, Value *args, int)
        {
            ObjInstance *self = as_instance(args[-1]);
            ct::String out = "CompletedProcess(args=";
            append_repr(vm, out, self->fields[CP_ARGS]);
            out += ", returncode=";
            append_repr(vm, out, self->fields[CP_RETURNCODE]);
            if (!is_nil(self->fields[CP_STDOUT]))
            {
                out += ", stdout=";
                append_repr(vm, out, self->fields[CP_STDOUT]);
            }
            if (!is_nil(self->fields[CP_STDERR]))
            {
                out += ", stderr=";
                append_repr(vm, out, self->fields[CP_STDERR]);
            }
            out += ')';
            args[0] = val_obj((Obj *)vm->make_string(out.c_str(), (int)out.size()));
            return 1;
        }

        int completed_process_check_returncode(VM *vm, Value *args, int)
        {
            ObjInstance *self = as_instance(args[-1]);
            if (is_truthy_full(self->fields[CP_RETURNCODE]))
                return raise_called_process_error(vm, to_integer(self->fields[CP_RETURNCODE]), self->fields[CP_ARGS],
                                                  self->fields[CP_STDOUT], self->fields[CP_STDERR]);
            return 0;
        }

        /* =========================================================
        ** one exchange with the child: input, outputs, and the wait for its end
        ** ========================================================= */

        enum Exchange
        {
            EX_OK,
            EX_TIMEOUT,
            EX_FAILED
        };

        int exchange(VM *vm, PopenState *st, const char *in, size_t in_len, double timeout)
        {
            const double endtime = timeout >= 0 ? proc::monotonic_seconds() + timeout : -1.0;
            if (st->in || st->out || st->err)
            {
                if (!st->comm)
                {
                    st->comm = proc::comm_create(st->in, st->out, st->err);
                    if (!st->comm)
                    {
                        vm->runtime_error("MemoryError: out of memory");
                        return EX_FAILED;
                    }
                }
                int os_error = 0;
                const int r = proc::comm_run(st->comm, in, in_len, timeout, &os_error);
                if (r == 1)
                    return EX_TIMEOUT;
                if (r == 2)
                {
                    vm->runtime_error("MemoryError: the output of the child is too large");
                    return EX_FAILED;
                }
                if (r < 0)
                {
                    fail_os(vm, os_error);
                    return EX_FAILED;
                }
            }
            double remaining = -1.0;
            if (endtime >= 0)
            {
                remaining = endtime - proc::monotonic_seconds();
                if (remaining < 0)
                    remaining = 0;
            }
            int64_t code;
            if (!state_wait(st, remaining, &code))
                return EX_TIMEOUT;
            return EX_OK;
        }

        /* what the pipes gave, as the values communicate() and run() hand back */
        bool collect_outputs(VM *vm, PopenState *st, Value *out, Value *errout)
        {
            *out = val_nil();
            *errout = val_nil();
            if (!st->comm)
            {
                if (st->out)
                    *out = make_data(vm, "", 0, st->text);
                if (st->err)
                    *errout = make_data(vm, "", 0, st->text);
                return !vm->had_error();
            }
            if (st->out)
            {
                ByteBuf *b = proc::comm_out(st->comm);
                if (st->text)
                    translate_newlines(b);
                *out = make_data(vm, b->data ? b->data : "", b->size, st->text);
            }
            if (st->err)
            {
                ByteBuf *b = proc::comm_err(st->comm);
                if (st->text)
                    translate_newlines(b);
                *errout = make_data(vm, b->data ? b->data : "", b->size, st->text);
            }
            return !vm->had_error();
        }

        void kill_and_reap(PopenState *st)
        {
            proc::child_kill(st->child);
            int64_t code;
            state_wait(st, -1.0, &code);
        }

        /* =========================================================
        ** run, call, check_call, check_output
        ** ========================================================= */

        enum RunMode
        {
            MODE_RUN,
            MODE_CHECK_OUTPUT
        };

        int run_impl(VM *vm, Value *args, int nargs, RunMode mode)
        {
            unsigned allowed = X_INPUT | X_TIMEOUT | X_CHECK;
            if (mode == MODE_RUN)
                allowed |= X_CAPTURE;
            Bound b;
            if (!bind_params(vm, args, nargs, allowed, &b))
                return -1;

            if (mode == MODE_CHECK_OUTPUT)
            {
                if (b.given[P_STDOUT])
                    return fail(vm, "ValueError", "stdout argument not allowed, it will be overridden.");
                if (b.given[P_CHECK])
                    return fail(vm, "ValueError", "check argument not allowed, it will be overridden.");
            }

            const bool has_input = b.given[P_INPUT] && (!is_nil(b.v[P_INPUT]) || mode == MODE_CHECK_OUTPUT);
            if (has_input)
            {
                if (b.given[P_STDIN] && !is_nil(b.v[P_STDIN]))
                    return fail(vm, "ValueError", "stdin and input arguments may not both be used.");
                b.v[P_STDIN] = val_int(kPipe);
            }
            if (mode == MODE_RUN && b.given[P_CAPTURE_OUTPUT] && is_truthy_full(b.v[P_CAPTURE_OUTPUT]))
            {
                if ((b.given[P_STDOUT] && !is_nil(b.v[P_STDOUT])) || (b.given[P_STDERR] && !is_nil(b.v[P_STDERR])))
                    return fail(vm, "ValueError", "stdout and stderr arguments may not be used with capture_output.");
                b.v[P_STDOUT] = val_int(kPipe);
                b.v[P_STDERR] = val_int(kPipe);
            }
            if (mode == MODE_CHECK_OUTPUT)
                b.v[P_STDOUT] = val_int(kPipe);

            bool bad = false;
            const double timeout = timeout_seconds(b.v[P_TIMEOUT], &bad);
            if (bad)
                return fail(vm, "TypeError", "timeout must be a number or None");

            Launch L;
            if (!fill_launch(vm, b, &L))
                return -1;

            const char *in_data = "";
            size_t in_len = 0;
            if (has_input && !is_nil(b.v[P_INPUT]) && !data_of(b.v[P_INPUT], &in_data, &in_len))
            {
                vm->runtime_error("TypeError: input must be a string or a Uint8Array, not %s", zen_type_name(b.v[P_INPUT]));
                return -1;
            }

            PopenState *st = start_child(vm, L);
            if (!st)
                return -1;

            const int ex = exchange(vm, st, in_data, in_len, timeout);
            if (ex == EX_TIMEOUT)
            {
                kill_and_reap(st);
                raise_timeout_with_output(vm, st, L.args_value, b.v[P_TIMEOUT]);
                destroy_state(st);
                return -1;
            }
            if (ex == EX_FAILED)
            {
                kill_and_reap(st);
                destroy_state(st);
                return -1;
            }

            Value out, errout;
            const bool ok = collect_outputs(vm, st, &out, &errout);
            const int64_t code = st->code;
            destroy_state(st);
            if (!ok)
                return -1;

            if (mode == MODE_CHECK_OUTPUT)
            {
                if (code)
                    return raise_called_process_error(vm, code, L.args_value, out, errout);
                args[0] = out;
                return 1;
            }
            if (b.given[P_CHECK] && is_truthy_full(b.v[P_CHECK]) && code)
                return raise_called_process_error(vm, code, L.args_value, out, errout);

            ObjInstance *cp = new_object(vm, CLS_COMPLETED_PROCESS);
            if (!cp)
                return -1;
            cp->fields[CP_ARGS] = L.args_value;
            cp->fields[CP_RETURNCODE] = val_int(code);
            cp->fields[CP_STDOUT] = out;
            cp->fields[CP_STDERR] = errout;
            args[0] = val_obj((Obj *)cp);
            return 1;
        }

        int nat_run(VM *vm, Value *args, int nargs) { return run_impl(vm, args, nargs, MODE_RUN); }
        int nat_check_output(VM *vm, Value *args, int nargs) { return run_impl(vm, args, nargs, MODE_CHECK_OUTPUT); }

        int call_impl(VM *vm, Value *args, int nargs, bool check)
        {
            Bound b;
            if (!bind_params(vm, args, nargs, X_TIMEOUT, &b))
                return -1;
            bool bad = false;
            const double timeout = timeout_seconds(b.v[P_TIMEOUT], &bad);
            if (bad)
                return fail(vm, "TypeError", "timeout must be a number or None");
            Launch L;
            if (!fill_launch(vm, b, &L))
                return -1;
            PopenState *st = start_child(vm, L);
            if (!st)
                return -1;
            int64_t code = 0;
            if (!state_wait(st, timeout, &code))
            {
                kill_and_reap(st);
                raise_timeout_expired(vm, L.args_value, b.v[P_TIMEOUT], val_nil(), val_nil());
                destroy_state(st);
                return -1;
            }
            destroy_state(st);
            if (check)
            {
                if (code)
                    return raise_called_process_error(vm, code, L.args_value, val_nil(), val_nil());
                args[0] = val_int(0);
                return 1;
            }
            args[0] = val_int(code);
            return 1;
        }

        int nat_call(VM *vm, Value *args, int nargs) { return call_impl(vm, args, nargs, false); }
        int nat_check_call(VM *vm, Value *args, int nargs) { return call_impl(vm, args, nargs, true); }

        int nat_list2cmdline(VM *vm, Value *args, int nargs)
        {
            if (nargs != 1 || !is_array(args[0]))
            {
                vm->runtime_error("TypeError: list2cmdline() expects a list of strings");
                return -1;
            }
            ObjArray *list = as_array(args[0]);
            ct::Vector<const char *> parts;
            for (int32_t i = 0; i < arr_count(list); i++)
            {
                const char *s;
                if (!path_arg(vm, list->data[i], &s))
                    return -1;
                parts.push_back(s);
            }
            ByteBuf out;
            proc::buf_init(&out);
            if (!proc::list2cmdline(parts.data(), (int)parts.size(), &out))
            {
                proc::buf_free(&out);
                vm->runtime_error("MemoryError: out of memory");
                return -1;
            }
            args[0] = val_obj((Obj *)vm->make_string(out.data ? out.data : "", (int)out.size));
            proc::buf_free(&out);
            return 1;
        }

        /* =========================================================
        ** pipes the script holds: p.stdin, p.stdout, p.stderr
        ** ========================================================= */

        Value make_pipe_object(VM *vm, proc::Stream *s, bool text)
        {
            if (!s)
                return val_nil();
            ObjInstance *inst = new_object(vm, CLS_PIPE);
            if (!inst)
                return val_nil();
            PipeData *pd = (PipeData *)malloc(sizeof(PipeData));
            if (!pd)
                return val_nil();
            proc::stream_ref(s);
            pd->stream = s;
            pd->text = text;
            inst->native_data = pd;
            return val_obj((Obj *)inst);
        }

        PipeData *pipe_of(VM *vm, Value *args, bool need_open)
        {
            PipeData *pd = is_instance(args[-1]) ? zen_instance_data<PipeData>(args[-1]) : nullptr;
            if (!pd)
            {
                vm->runtime_error("ValueError: not a pipe");
                return nullptr;
            }
            if (need_open && pd->stream->closed)
            {
                vm->runtime_error("ValueError: I/O operation on closed file.");
                return nullptr;
            }
            return pd;
        }

        /* Reads until `want` bytes are in `out` (all of them when want < 0), first from what readline read ahead. */
        bool pipe_fill(VM *vm, proc::Stream *s, ByteBuf *out, long want)
        {
            ByteBuf &ahead = s->ahead;
            const size_t held = ahead.size - s->ahead_pos;
            if (held)
            {
                const size_t take = want < 0 || (size_t)want > held ? held : (size_t)want;
                proc::buf_append(out, ahead.data + s->ahead_pos, take);
                s->ahead_pos += take;
                if (s->ahead_pos == ahead.size)
                {
                    ahead.size = 0;
                    s->ahead_pos = 0;
                }
                if (want >= 0)
                    want -= (long)take;
            }
            while (want != 0)
            {
                size_t chunk = 65536;
                if (want > 0 && (size_t)want < chunk)
                    chunk = (size_t)want;
                if (!proc::buf_reserve(out, chunk))
                {
                    vm->runtime_error("MemoryError: out of memory");
                    return false;
                }
                int os_error = 0;
                const long n = proc::stream_read(s, out->data + out->size, chunk, &os_error);
                if (n < 0)
                {
                    fail_os(vm, os_error);
                    return false;
                }
                if (n == 0)
                    break;
                out->size += (size_t)n;
                if (out->size > proc::kMaxValueBytes)
                {
                    vm->runtime_error("MemoryError: the output of the child is too large");
                    return false;
                }
                if (want > 0)
                    want -= n;
            }
            return true;
        }

        int pipe_read(VM *vm, Value *args, int nargs)
        {
            PipeData *pd = pipe_of(vm, args, true);
            if (!pd)
                return -1;
            long want = -1;
            if (nargs >= 1 && !is_nil(args[0]))
            {
                if (!is_int(args[0]))
                {
                    vm->runtime_error("TypeError: read() argument must be an integer or None");
                    return -1;
                }
                want = (long)args[0].as.integer;
                if (want < 0)
                    want = -1;
            }
            ByteBuf out;
            proc::buf_init(&out);
            if (!pipe_fill(vm, pd->stream, &out, want))
            {
                proc::buf_free(&out);
                return -1;
            }
            if (pd->text)
                translate_newlines(&out);
            const Value v = make_data(vm, out.data ? out.data : "", out.size, pd->text);
            proc::buf_free(&out);
            if (vm->had_error())
                return -1;
            args[0] = v;
            return 1;
        }

        /* One line, up to and including its end. In text mode a line ends at "\n", "\r" or "\r\n" and ends in "\n". */
        bool pipe_next_line(VM *vm, PipeData *pd, ByteBuf *line)
        {
            proc::Stream *s = pd->stream;
            ByteBuf &ahead = s->ahead;
            size_t scan = s->ahead_pos;
            size_t end = 0;
            bool found = false;
            for (;;)
            {
                bool pending_cr = false;
                for (size_t i = scan; i < ahead.size && !found; i++)
                {
                    const char c = ahead.data[i];
                    if (c == '\n')
                    {
                        end = i + 1;
                        found = true;
                    }
                    else if (pd->text && c == '\r')
                    {
                        if (i + 1 < ahead.size)
                        {
                            end = ahead.data[i + 1] == '\n' ? i + 2 : i + 1;
                            found = true;
                        }
                        else
                        {
                            scan = i;
                            pending_cr = true;
                            break;
                        }
                    }
                }
                if (found)
                    break;
                if (!pending_cr)
                    scan = ahead.size;
                if (s->ahead_pos > 0)
                {
                    memmove(ahead.data, ahead.data + s->ahead_pos, ahead.size - s->ahead_pos);
                    ahead.size -= s->ahead_pos;
                    scan -= s->ahead_pos;
                    s->ahead_pos = 0;
                }
                if (!proc::buf_reserve(&ahead, 65536))
                {
                    vm->runtime_error("MemoryError: out of memory");
                    return false;
                }
                int os_error = 0;
                const long n = proc::stream_read(s, ahead.data + ahead.size, 65536, &os_error);
                if (n < 0)
                {
                    fail_os(vm, os_error);
                    return false;
                }
                if (n == 0)
                {
                    end = ahead.size;
                    break;
                }
                ahead.size += (size_t)n;
                if (ahead.size - s->ahead_pos > proc::kMaxValueBytes)
                {
                    vm->runtime_error("MemoryError: the line is too long");
                    return false;
                }
            }
            proc::buf_append(line, ahead.data + s->ahead_pos, end - s->ahead_pos);
            s->ahead_pos = end;
            if (s->ahead_pos == ahead.size)
            {
                ahead.size = 0;
                s->ahead_pos = 0;
            }
            if (pd->text)
                translate_newlines(line);
            return true;
        }

        int pipe_readline(VM *vm, Value *args, int)
        {
            PipeData *pd = pipe_of(vm, args, true);
            if (!pd)
                return -1;
            ByteBuf line;
            proc::buf_init(&line);
            if (!pipe_next_line(vm, pd, &line))
            {
                proc::buf_free(&line);
                return -1;
            }
            const Value v = make_data(vm, line.data ? line.data : "", line.size, pd->text);
            proc::buf_free(&line);
            if (vm->had_error())
                return -1;
            args[0] = v;
            return 1;
        }

        int pipe_readlines(VM *vm, Value *args, int)
        {
            PipeData *pd = pipe_of(vm, args, true);
            if (!pd)
                return -1;
            GC *gc = &vm->get_gc();
            ObjArray *list = new_array(gc);
            for (;;)
            {
                ByteBuf line;
                proc::buf_init(&line);
                if (!pipe_next_line(vm, pd, &line))
                {
                    proc::buf_free(&line);
                    return -1;
                }
                if (line.size == 0)
                {
                    proc::buf_free(&line);
                    break;
                }
                const Value v = make_data(vm, line.data, line.size, pd->text);
                proc::buf_free(&line);
                if (vm->had_error())
                    return -1;
                array_push(gc, list, v);
            }
            args[0] = val_obj((Obj *)list);
            return 1;
        }

        int pipe_write(VM *vm, Value *args, int nargs)
        {
            PipeData *pd = pipe_of(vm, args, true);
            if (!pd)
                return -1;
            const char *p;
            size_t n;
            if (nargs != 1 || !data_of(args[0], &p, &n))
            {
                vm->runtime_error("TypeError: write() argument must be a string or a Uint8Array");
                return -1;
            }
            if (!pd->stream->writable)
            {
                vm->runtime_error("OSError: [Errno 9] Bad file descriptor");
                return -1;
            }
            int os_error = 0;
            const int r = proc::stream_write(pd->stream, p, n, &os_error);
            if (r > 0)
                return fail_os(vm, proc::kBrokenPipeCode);
            if (r < 0)
                return fail_os(vm, os_error);
            args[0] = val_int((int64_t)n);
            return 1;
        }

        int pipe_flush(VM *vm, Value *args, int)
        {
            return pipe_of(vm, args, true) ? 0 : -1;
        }

        int pipe_close(VM *vm, Value *args, int)
        {
            PipeData *pd = pipe_of(vm, args, false);
            if (!pd)
                return -1;
            proc::stream_close(pd->stream);
            return 0;
        }

        int pipe_get_closed(VM *vm, Value *args, int)
        {
            PipeData *pd = pipe_of(vm, args, false);
            if (!pd)
                return -1;
            args[0] = val_bool(pd->stream->closed);
            return 1;
        }

        int pipe_fileno(VM *vm, Value *args, int)
        {
            PipeData *pd = pipe_of(vm, args, true);
            if (!pd)
                return -1;
            args[0] = val_int((int64_t)pd->stream->handle);
            return 1;
        }

        /* =========================================================
        ** Popen
        ** ========================================================= */

        PopenState *state_of(VM *vm, Value *args)
        {
            PopenState *st = is_instance(args[-1]) ? zen_instance_data<PopenState>(args[-1]) : nullptr;
            if (!st)
                vm->runtime_error("ValueError: not a Popen object");
            return st;
        }

        void record_returncode(Value self, int64_t code)
        {
            as_instance(self)->fields[PO_RETURNCODE] = val_int(code);
        }

        int nat_popen(VM *vm, Value *args, int nargs)
        {
            Bound b;
            if (!bind_params(vm, args, nargs, X_NONE, &b))
                return -1;
            Launch L;
            if (!fill_launch(vm, b, &L))
                return -1;
            ObjClass *klass = class_of(vm, CLS_POPEN);
            if (!klass)
                return fail(vm, "RuntimeError", "the subprocess classes are not defined");
            PopenState *st = start_child(vm, L);
            if (!st)
                return -1;
            ObjInstance *inst = new_instance(&vm->get_gc(), klass);
            inst->native_data = st;
            inst->fields[PO_ARGS] = L.args_value;
            inst->fields[PO_PID] = val_int(proc::child_pid(st->child));
            inst->fields[PO_STDIN] = make_pipe_object(vm, st->in, st->text);
            inst->fields[PO_STDOUT] = make_pipe_object(vm, st->out, st->text);
            inst->fields[PO_STDERR] = make_pipe_object(vm, st->err, st->text);
            args[0] = val_obj((Obj *)inst);
            return 1;
        }

        int popen_poll(VM *vm, Value *args, int)
        {
            PopenState *st = state_of(vm, args);
            if (!st)
                return -1;
            int64_t code;
            if (state_poll(st, &code))
            {
                record_returncode(args[-1], code);
                args[0] = val_int(code);
                return 1;
            }
            return 0;
        }

        int popen_wait(VM *vm, Value *args, int nargs)
        {
            PopenState *st = state_of(vm, args);
            if (!st)
                return -1;
            Value tv = nargs >= 1 ? args[0] : val_nil();
            if (nargs > 1)
                return fail(vm, "TypeError", "wait() takes at most 1 argument");
            if (ObjMap *kw = vm->kwargs())
            {
                bool found = false;
                const Value v = map_get(kw, val_obj((Obj *)vm->make_string("timeout")), &found);
                if (found)
                    tv = v;
                if (kw->count > (found ? 1 : 0))
                    return fail(vm, "TypeError", "wait() got an unexpected keyword argument");
            }
            bool bad = false;
            const double timeout = timeout_seconds(tv, &bad);
            if (bad)
                return fail(vm, "TypeError", "timeout must be a number or None");
            const Value self = args[-1];
            const Value cmd = as_instance(self)->fields[PO_ARGS];
            int64_t code;
            if (!state_wait(st, timeout, &code))
                return raise_timeout_expired(vm, cmd, tv, val_nil(), val_nil());
            record_returncode(self, code);
            args[0] = val_int(code);
            return 1;
        }

        int popen_communicate(VM *vm, Value *args, int nargs)
        {
            PopenState *st = state_of(vm, args);
            if (!st)
                return -1;
            Value input = nargs >= 1 ? args[0] : val_nil();
            Value tv = nargs >= 2 ? args[1] : val_nil();
            if (nargs > 2)
                return fail(vm, "TypeError", "communicate() takes at most 2 arguments");
            if (ObjMap *kw = vm->kwargs())
            {
                bool found = false;
                int used = 0;
                Value v = map_get(kw, val_obj((Obj *)vm->make_string("input")), &found);
                if (found)
                {
                    input = v;
                    used++;
                }
                v = map_get(kw, val_obj((Obj *)vm->make_string("timeout")), &found);
                if (found)
                {
                    tv = v;
                    used++;
                }
                if (kw->count > used)
                    return fail(vm, "TypeError", "communicate() got an unexpected keyword argument");
            }
            bool bad = false;
            const double timeout = timeout_seconds(tv, &bad);
            if (bad)
                return fail(vm, "TypeError", "timeout must be a number or None");
            const char *in_data = "";
            size_t in_len = 0;
            if (!is_nil(input) && !data_of(input, &in_data, &in_len))
            {
                vm->runtime_error("TypeError: input must be a string or a Uint8Array, not %s", zen_type_name(input));
                return -1;
            }
            if (st->comm && in_len > 0)
                return fail(vm, "ValueError", "Cannot send input after starting communication");

            const Value self = args[-1];
            const Value cmd = as_instance(self)->fields[PO_ARGS];
            const int ex = exchange(vm, st, in_data, in_len, timeout);
            if (ex == EX_FAILED)
                return -1;
            if (ex == EX_TIMEOUT)
                return raise_timeout_with_output(vm, st, cmd, tv);

            record_returncode(self, st->code);
            Value out, errout;
            if (!collect_outputs(vm, st, &out, &errout))
                return -1;
            const Value pair[2] = {out, errout};
            args[0] = list_of(vm, pair, 2);
            return 1;
        }

        int popen_terminate(VM *vm, Value *args, int)
        {
            PopenState *st = state_of(vm, args);
            if (!st)
                return -1;
            proc::child_terminate(st->child);
            return 0;
        }

        int popen_kill(VM *vm, Value *args, int)
        {
            PopenState *st = state_of(vm, args);
            if (!st)
                return -1;
            proc::child_kill(st->child);
            return 0;
        }

        int popen_str(VM *vm, Value *args, int)
        {
            ObjInstance *self = as_instance(args[-1]);
            ct::String out = "<Popen: returncode: ";
            append_str(vm, out, self->fields[PO_RETURNCODE]);
            out += " args: ";
            append_repr(vm, out, self->fields[PO_ARGS]);
            out += '>';
            if (out.size() > 80)
            {
                ct::String shown;
                shown.append(out.c_str(), 76);
                shown += "...>";
                args[0] = val_obj((Obj *)vm->make_string(shown.c_str(), (int)shown.size()));
                return 1;
            }
            args[0] = val_obj((Obj *)vm->make_string(out.c_str(), (int)out.size()));
            return 1;
        }

        /* =========================================================
        ** the classes
        ** ========================================================= */

        ObjClass *define_hidden(VM *vm, ClassId id, VM::ClassBuilder &builder)
        {
            ObjClass *k = builder.end(false);
            vm->def_global(kHiddenNames[id], val_obj((Obj *)k));
            return k;
        }

        void define_classes(VM *vm)
        {
            {
                VM::ClassBuilder b = vm->def_class("SubprocessError");
                b.parent("Exception").field("args").field("__traceback__");
                define_hidden(vm, CLS_SUBPROCESS_ERROR, b);
            }
            {
                VM::ClassBuilder b = vm->def_class("CalledProcessError");
                b.parent(kHiddenNames[CLS_SUBPROCESS_ERROR])
                    .field("args")
                    .field("__traceback__")
                    .field("returncode")
                    .field("cmd")
                    .field("output")
                    .field("stderr")
                    .method("__init__", called_process_error_init, -1)
                    .method("__str__", called_process_error_str, 1)
                    .property("stdout", called_process_error_get_stdout, called_process_error_set_stdout);
                define_hidden(vm, CLS_CALLED_PROCESS_ERROR, b);
            }
            {
                VM::ClassBuilder b = vm->def_class("TimeoutExpired");
                b.parent(kHiddenNames[CLS_SUBPROCESS_ERROR])
                    .field("args")
                    .field("__traceback__")
                    .field("cmd")
                    .field("timeout")
                    .field("output")
                    .field("stderr")
                    .method("__init__", timeout_expired_init, -1)
                    .method("__str__", timeout_expired_str, 1)
                    .property("stdout", timeout_expired_get_stdout, timeout_expired_set_stdout);
                define_hidden(vm, CLS_TIMEOUT_EXPIRED, b);
            }
            {
                VM::ClassBuilder b = vm->def_class("CompletedProcess");
                b.field("args")
                    .field("returncode")
                    .field("stdout")
                    .field("stderr")
                    .method("__init__", completed_process_init, -1)
                    .method("__str__", completed_process_str, 1)
                    .method("__repr__", completed_process_str, 1)
                    .method("check_returncode", completed_process_check_returncode, 0);
                define_hidden(vm, CLS_COMPLETED_PROCESS, b);
            }
            {
                VM::ClassBuilder b = vm->def_class("Popen");
                b.field("args")
                    .field("pid")
                    .field("returncode")
                    .field("stdin")
                    .field("stdout")
                    .field("stderr")
                    .dtor(popen_dtor)
                    .constructable(false)
                    .method("poll", popen_poll, 0)
                    .method("wait", popen_wait, -1)
                    .method("communicate", popen_communicate, -1)
                    .method("terminate", popen_terminate, 0)
                    .method("kill", popen_kill, 0)
                    .method("__str__", popen_str, 1)
                    .method("__repr__", popen_str, 1);
                define_hidden(vm, CLS_POPEN, b);
            }
            {
                VM::ClassBuilder b = vm->def_class("Pipe");
                b.dtor(pipe_dtor)
                    .constructable(false)
                    .method("read", pipe_read, -1)
                    .method("readline", pipe_readline, 0)
                    .method("readlines", pipe_readlines, 0)
                    .method("write", pipe_write, 1)
                    .method("flush", pipe_flush, 0)
                    .method("close", pipe_close, 0)
                    .method("fileno", pipe_fileno, 0)
                    .property("closed", pipe_get_closed);
                define_hidden(vm, CLS_PIPE, b);
            }
        }

        void subprocess_init(VM *vm)
        {
            if (!class_of(vm, CLS_PIPE))
                define_classes(vm);
            for (int i = 0; i < CLS_COUNT; i++)
                if (kPublicNames[i])
                    vm->module_define(kPublicNames[i], val_obj((Obj *)class_of(vm, (ClassId)i)));
        }

        const NativeReg subprocess_functions[] = {
            {"run", nat_run, -1, 0},
            {"call", nat_call, -1, 0},
            {"check_call", nat_check_call, -1, 0},
            {"check_output", nat_check_output, -1, 0},
            {"Popen", nat_popen, -1, 0},
            {"list2cmdline", nat_list2cmdline, 1, 0},
        };

        NativeConst subprocess_constants[] = {
            {"PIPE", val_int(-1)},
            {"STDOUT", val_int(-2)},
            {"DEVNULL", val_int(-3)},
        };
    } /* namespace */

    extern const NativeLib zen_lib_subprocess = {
        "subprocess",
        subprocess_functions,
        (int)(sizeof(subprocess_functions) / sizeof(subprocess_functions[0])),
        subprocess_constants,
        (int)(sizeof(subprocess_constants) / sizeof(subprocess_constants[0])),
        subprocess_init,
    };

} /* namespace zen */
