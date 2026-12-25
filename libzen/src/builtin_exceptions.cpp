/* =========================================================
** builtin_exceptions.cpp — try / except / finally / raise
**
** The exception classes are native classes opened with the base lib.
** A try statement costs nothing while it runs: the compiler leaves a row in
** ObjFunc::handlers, and only an error looks the table up. VM::runtime_error
** turns a runtime error into an exception object when some frame has a
** handler for it; with none, the message is printed on the spot as before.
** ========================================================= */

#include <cerrno>
#include <ct/string.hpp>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include "module.h"
#include "vm.h"
#include "memory.h"
#include "text_internal.h"

namespace zen
{
    namespace
    {
        ZEN_SMALL_BEGIN
        struct ExcSpec
        {
            VM::ExcKind kind;
            const char *name;
            VM::ExcKind parent;
        };

        const ExcSpec kSpecs[] = {
            {VM::EXC_BASE, "BaseException", VM::EXC_BASE},
            {VM::EXC_EXCEPTION, "Exception", VM::EXC_BASE},
            {VM::EXC_ARITHMETIC, "ArithmeticError", VM::EXC_EXCEPTION},
            {VM::EXC_ZERODIV, "ZeroDivisionError", VM::EXC_ARITHMETIC},
            {VM::EXC_OVERFLOW, "OverflowError", VM::EXC_ARITHMETIC},
            {VM::EXC_ASSERTION, "AssertionError", VM::EXC_EXCEPTION},
            {VM::EXC_ATTRIBUTE, "AttributeError", VM::EXC_EXCEPTION},
            {VM::EXC_EOF, "EOFError", VM::EXC_EXCEPTION},
            {VM::EXC_IMPORT, "ImportError", VM::EXC_EXCEPTION},
            {VM::EXC_MODULE_NOT_FOUND, "ModuleNotFoundError", VM::EXC_IMPORT},
            {VM::EXC_LOOKUP, "LookupError", VM::EXC_EXCEPTION},
            {VM::EXC_INDEX, "IndexError", VM::EXC_LOOKUP},
            {VM::EXC_KEY, "KeyError", VM::EXC_LOOKUP},
            {VM::EXC_MEMORY, "MemoryError", VM::EXC_EXCEPTION},
            {VM::EXC_NAME, "NameError", VM::EXC_EXCEPTION},
            {VM::EXC_UNBOUND_LOCAL, "UnboundLocalError", VM::EXC_NAME},
            {VM::EXC_OS, "OSError", VM::EXC_EXCEPTION},
            {VM::EXC_FILE_NOT_FOUND, "FileNotFoundError", VM::EXC_OS},
            {VM::EXC_PERMISSION, "PermissionError", VM::EXC_OS},
            {VM::EXC_FILE_EXISTS, "FileExistsError", VM::EXC_OS},
            {VM::EXC_IS_A_DIRECTORY, "IsADirectoryError", VM::EXC_OS},
            {VM::EXC_NOT_A_DIRECTORY, "NotADirectoryError", VM::EXC_OS},
            {VM::EXC_TIMEOUT, "TimeoutError", VM::EXC_OS},
            {VM::EXC_RUNTIME, "RuntimeError", VM::EXC_EXCEPTION},
            {VM::EXC_NOT_IMPLEMENTED, "NotImplementedError", VM::EXC_RUNTIME},
            {VM::EXC_RECURSION, "RecursionError", VM::EXC_RUNTIME},
            {VM::EXC_STOP_ITERATION, "StopIteration", VM::EXC_EXCEPTION},
            {VM::EXC_SYNTAX, "SyntaxError", VM::EXC_EXCEPTION},
            {VM::EXC_TYPE, "TypeError", VM::EXC_EXCEPTION},
            {VM::EXC_VALUE, "ValueError", VM::EXC_EXCEPTION},
            {VM::EXC_KEYBOARD_INTERRUPT, "KeyboardInterrupt", VM::EXC_BASE},
            {VM::EXC_SYSTEM_EXIT, "SystemExit", VM::EXC_BASE},
            {VM::EXC_GENERATOR_EXIT, "GeneratorExit", VM::EXC_BASE},
        };

        const int kFieldArgs = 0;
        const int kFieldTrace = 1;

        ObjInstance *self_of(Value *args) { return as_instance(args[-1]); }

        Value pack_args(VM *vm, Value *args, int nargs)
        {
            GC *gc = &vm->get_gc();
            ObjArray *list = new_tuple(gc, nargs);
            for (int i = 0; i < nargs; i++)
                *list->end++ = args[i];
            return val_obj((Obj *)list);
        }

        ZEN_SMALL_END
        int exc_init(VM *vm, Value *args, int nargs)
        {
            ObjInstance *self = self_of(args);
            if (self->num_fields <= kFieldArgs)
                return 0;
            if (is_array(self->fields[kFieldArgs])) /* exc_ctor packed the same ones already */
            {
                ObjArray *list = as_array(self->fields[kFieldArgs]);
                int same = 0;
                while (same < nargs && same < arr_count(list) && list->data[same].type == args[same].type &&
                       list->data[same].as.integer == args[same].as.integer)
                    same++;
                if (same == nargs && nargs == arr_count(list))
                    return 0;
            }
            self->fields[kFieldArgs] = pack_args(vm, args, nargs);
            return 0;
        }

        /* OSError(errno, strerror, filename): args keeps the first two, and the class is the one of the number, as in
        ** CPython. The two file names have fields of their own. */
        const int kFieldFilename = 2, kFieldFilename2 = 3;

        ZEN_SMALL_BEGIN
        VM::ExcKind os_kind(int64_t code)
        {
            switch (code)
            {
            case ENOENT: return VM::EXC_FILE_NOT_FOUND;
            case EACCES: case EPERM: return VM::EXC_PERMISSION;
            case EEXIST: return VM::EXC_FILE_EXISTS;
            case EISDIR: return VM::EXC_IS_A_DIRECTORY;
            case ENOTDIR: return VM::EXC_NOT_A_DIRECTORY;
            case ETIMEDOUT: return VM::EXC_TIMEOUT;
            default: return VM::EXC_OS;
            }
        }

        int os_init(VM *vm, Value *args, int nargs)
        {
            ObjInstance *self = self_of(args);
            if (self->num_fields <= kFieldFilename2 || nargs < 2 || nargs > 5)
                return exc_init(vm, args, nargs);
            self->fields[kFieldArgs] = pack_args(vm, args, 2);
            if (nargs > 2)
                self->fields[kFieldFilename] = args[2];
            if (nargs > 4)
                self->fields[kFieldFilename2] = args[4];
            if (is_int(args[0]) && self->klass == vm->exception_class(VM::EXC_OS))
                self->klass = vm->exception_class(os_kind(args[0].as.integer)); /* the same fields */
            return 0;
        }

        ObjArray *os_args(const ObjInstance *self)
        {
            const Value args = self->num_fields > kFieldFilename2 ? self->fields[kFieldArgs] : val_nil();
            return is_array(args) && arr_count(as_array(args)) >= 2 ? as_array(args) : nullptr;
        }

        int os_errno(VM *, Value *args, int)
        {
            const ObjArray *pair = os_args(self_of(args));
            args[0] = pair ? pair->data[0] : val_nil();
            return 1;
        }

        int os_strerror(VM *, Value *args, int)
        {
            const ObjArray *pair = os_args(self_of(args));
            args[0] = pair ? pair->data[1] : val_nil();
            return 1;
        }

        int exc_str(VM *vm, Value *args, int);

        int os_str(VM *vm, Value *args, int nargs)
        {
            const ObjInstance *self = self_of(args);
            const ObjArray *pair = os_args(self);
            if (!pair)
                return exc_str(vm, args, nargs);
            ct::String out = "[Errno ";
            zen_append_value(vm, out, pair->data[0], false);
            out += "] ";
            zen_append_value(vm, out, pair->data[1], false);
            for (int at : {kFieldFilename, kFieldFilename2})
                if (!is_nil(self->fields[at]))
                {
                    out += at == kFieldFilename ? ": " : " -> ";
                    zen_append_value(vm, out, self->fields[at], true);
                }
            args[0] = val_obj((Obj *)vm->make_string(out.c_str(), (int)out.size()));
            return 1;
        }

        /* The error of open() or os.*, whose text is "[Errno 2] No such file: 'a'" or "...: 'a' -> 'b'": its parts. */
        void os_parts(VM *vm, ObjInstance *exc, const char *text)
        {
            int code = 0, used = 0;
            if (exc->num_fields <= kFieldFilename2 || sscanf(text, "[Errno %d] %n", &code, &used) != 1 || used == 0)
                return;
            const char *reason = text + used, *end = reason + strlen(reason);
            const char *name = strstr(reason, ": '");
            const char *reason_end = name && end[-1] == '\'' && end - name > 3 ? name : end;
            Value parts[2] = {val_int(code), val_obj((Obj *)vm->make_string(reason, (int)(reason_end - reason)))};
            if (reason_end != end)
            {
                name += 3;
                const char *second = strstr(name, "' -> '");
                const char *name_end = second ? second : end - 1;
                exc->fields[kFieldFilename] = val_obj((Obj *)vm->make_string(name, (int)(name_end - name)));
                if (second && end - 1 >= second + 6)
                    exc->fields[kFieldFilename2] = val_obj((Obj *)vm->make_string(second + 6, (int)(end - 1 - second - 6)));
            }
            exc->fields[kFieldArgs] = pack_args(vm, parts, 2);
        }

        ZEN_SMALL_END
        /* BaseException.__new__: a script class whose __init__ never calls super().__init__ still has args and str(e).
        ** The VM runs it with the new instance in the register before the arguments; a call from C++ has them
        ** elsewhere, and there the class's __init__ is all that runs. */
        void *exc_ctor(VM *vm, int nargs, Value *args)
        {
            const ObjFiber *fiber = vm->current_fiber();
            const uintptr_t at = (uintptr_t)args;
            if (!fiber || at <= (uintptr_t)fiber->stack || at >= (uintptr_t)fiber->stack_end ||
                !vm->is_exception_instance(args[-1]))
                return nullptr;
            ObjInstance *self = self_of(args);
            if (self->num_fields > kFieldArgs && is_nil(self->fields[kFieldArgs]))
                self->fields[kFieldArgs] = pack_args(vm, args, nargs);
            return nullptr;
        }

        void args_text(VM *vm, ObjInstance *self, ct::String &out, bool key_repr)
        {
            if (self->num_fields <= kFieldArgs || !is_array(self->fields[kFieldArgs]))
                return;
            ObjArray *list = as_array(self->fields[kFieldArgs]);
            const int n = arr_count(list);
            if (n == 0)
                return;
            if (n == 1)
            {
                zen_append_value(vm, out, list->data[0], key_repr);
                return;
            }
            out += '(';
            for (int i = 0; i < n; i++)
            {
                if (i)
                    out += ", ";
                zen_append_value(vm, out, list->data[i], true);
            }
            out += ')';
        }

        int exc_str(VM *vm, Value *args, int)
        {
            ct::String out;
            args_text(vm, self_of(args), out, false);
            args[0] = val_obj((Obj *)vm->make_string(out.c_str(), (int)out.size()));
            return 1;
        }

        ZEN_SMALL_BEGIN
        int key_error_str(VM *vm, Value *args, int)
        {
            ct::String out;
            args_text(vm, self_of(args), out, true);
            args[0] = val_obj((Obj *)vm->make_string(out.c_str(), (int)out.size()));
            return 1;
        }

        /* SystemExit.code: the argument, None without one, all of them when there are several */
        Value exit_code(const ObjInstance *exc)
        {
            if (exc->num_fields <= kFieldArgs || !is_array(exc->fields[kFieldArgs]))
                return val_nil();
            ObjArray *list = as_array(exc->fields[kFieldArgs]);
            const int n = arr_count(list);
            return n == 0 ? val_nil() : n == 1 ? list->data[0] : val_obj((Obj *)list);
        }

        int system_exit_code(VM *, Value *args, int)
        {
            args[0] = exit_code(self_of(args));
            return 1;
        }

        int stop_value(VM *, Value *args, int)
        {
            const ObjInstance *exc = self_of(args);
            const Value list = exc->num_fields > kFieldArgs ? exc->fields[kFieldArgs] : val_nil();
            args[0] = is_array(list) && arr_count(as_array(list)) > 0 ? as_array(list)->data[0] : val_nil();
            return 1;
        }

        int exc_repr(VM *vm, Value *args, int)
        {
            ObjInstance *self = self_of(args);
            ct::String out;
            out += self->klass->name->chars;
            out += '(';
            if (self->num_fields > kFieldArgs && is_array(self->fields[kFieldArgs]))
            {
                ObjArray *list = as_array(self->fields[kFieldArgs]);
                for (int i = 0; i < arr_count(list); i++)
                {
                    if (i)
                        out += ", ";
                    zen_append_value(vm, out, list->data[i], true);
                }
            }
            out += ')';
            args[0] = val_obj((Obj *)vm->make_string(out.c_str(), (int)out.size()));
            return 1;
        }

        /* __exc_match__(exc, types): `except T:` and `except (A, B):` */
        int nat_exc_match(VM *vm, Value *args, int)
        {
            args[0] = val_bool(vm->exception_matches(args[0], args[1]));
            return 1;
        }

        /* The class for a runtime error's message and the text without any "Name: " prefix. */
        VM::ExcKind classify(const char *msg, const char **text)
        {
            *text = msg;
            for (const ExcSpec &spec : kSpecs)
            {
                if (msg[0] != spec.name[0])
                    continue;
                const size_t n = strlen(spec.name);
                if (strncmp(msg, spec.name, n) != 0)
                    continue;
                if (msg[n] == 0)
                {
                    *text = msg + n;
                    return spec.kind;
                }
                if (msg[n] == ':' && (msg[n + 1] == ' ' || msg[n + 1] == 0))
                {
                    *text = msg[n + 1] ? msg + n + 2 : msg + n + 1;
                    return spec.kind;
                }
            }
            if (strstr(msg, "division by zero") || strstr(msg, "modulo by zero"))
                return VM::EXC_ZERODIV;
            if (strstr(msg, "stack overflow"))
                return VM::EXC_RECURSION;
            if (strstr(msg, "shift amount") || strstr(msg, "step cannot") || strstr(msg, "substring not found") ||
                strstr(msg, "invalid literal") || strstr(msg, "cannot convert") || strstr(msg, "not in set") ||
                strstr(msg, "could not convert") || strstr(msg, "argument is empty") || strstr(msg, "must not be zero") ||
                strstr(msg, "not in list") || strstr(msg, "not enough values") || strstr(msg, "too many values"))
                return VM::EXC_VALUE;
            if (strstr(msg, "is not defined"))
                return VM::EXC_NAME;
            if (strstr(msg, "out of bounds") || strstr(msg, "out of range") || strstr(msg, "on empty array") || strstr(msg, "pop from empty") ||
                strstr(msg, "pop index"))
                return VM::EXC_INDEX;
            if (strstr(msg, "key not found"))
                return VM::EXC_KEY;
            if (strstr(msg, "has no attribute") || strstr(msg, "has no field") || strstr(msg, "has no method") ||
                strstr(msg, "no method '") || strstr(msg, "cannot set field"))
                return VM::EXC_ATTRIBUTE;
            if (strstr(msg, "module") && strstr(msg, "not found"))
                return VM::EXC_MODULE_NOT_FOUND;
            if (strstr(msg, "unsupported operand") || strstr(msg, "not callable") || strstr(msg, "expects") ||
                (strstr(msg, "takes") && strstr(msg, "argument")) || (strstr(msg, "expected") && strstr(msg, "argument")) || strstr(msg, "unexpected keyword") ||
                strstr(msg, "must be") || strstr(msg, "requires") || strstr(msg, "has no len") ||
                strstr(msg, "not iterable") || strstr(msg, "not subscriptable") || strstr(msg, "not supported between") ||
                strstr(msg, "indices must be") || strstr(msg, "can only concatenate") || strstr(msg, "bad operand type") || strstr(msg, "argument unpacking") || strstr(msg, "must return") ||
                strstr(msg, "cannot be instantiated") || strstr(msg, "object does not implement"))
                return VM::EXC_TYPE;
            if (strstr(msg, "memory limit"))
                return VM::EXC_MEMORY;
            return VM::EXC_RUNTIME;
        }

        /* classify() of a runtime_error message, remembered per format: the class comes from the format's own
        ** words, and a caught error raised in a loop (an IndexError, a ZeroDivisionError) would otherwise run the
        ** whole strstr chain each time. Only formats with no %s or %c are kept (an argument could bring the words
        ** that decide), and the format's address is checked with its length and hash (it may be a reused buffer). */
        VM::ExcKind classify_format(const char *fmt, const char *msg, const char **text)
        {
            struct Entry
            {
                const char *fmt;
                uint32_t hash, len;
                uint16_t text_off;
                uint8_t kind;
            };
            static thread_local Entry cache[64];
            uint32_t h = 2166136261u;
            size_t len = 0, first_conv = (size_t)-1;
            bool keep = true;
            for (const char *p = fmt; *p; p++, len++)
            {
                h = (h ^ (uint8_t)*p) * 16777619u;
                if (*p != '%')
                    continue;
                if (first_conv == (size_t)-1)
                    first_conv = len;
                const char *c = p + 1;
                while (*c && strchr("-+ #0123456789.*lhzjtL", *c))
                    c++;
                if (*c == 's' || *c == 'c' || *c == 0)
                    keep = false;
            }
            Entry &e = cache[(((uintptr_t)fmt >> 3) ^ h) & 63];
            if (keep && e.fmt == fmt && e.hash == h && e.len == (uint32_t)len)
            {
                *text = msg + e.text_off;
                return (VM::ExcKind)e.kind;
            }
            const VM::ExcKind kind = classify(msg, text);
            const size_t off = (size_t)(*text - msg);
            if (keep && off <= first_conv && off <= len && off < 65536)
                e = Entry{fmt, h, (uint32_t)len, (uint16_t)off, (uint8_t)kind};
            return kind;
        }

        const char *kind_name(VM::ExcKind kind)
        {
            for (const ExcSpec &spec : kSpecs)
                if (spec.kind == kind)
                    return spec.name;
            return "RuntimeError";
        }

        void trace_text(VM *vm, ct::String &out)
        {
            ObjFiber *fiber = vm->current_fiber();
            if (!fiber)
                return;
            for (int i = fiber->frame_count - 1; i >= 0; i--)
            {
                CallFrame *frame = &fiber->frames[i];
                ObjFunc *func = frame->func;
                const int offset = frame_pc(fiber, i);
                const int line = (offset >= 0 && offset < func->code_count) ? func->lines[offset] : 0;
                const char *fname = func->name ? func->name->chars : "<script>";
                const char *src = func->source ? func->source->chars : "?";
                char buf[256];
                const int n = snprintf(buf, sizeof buf, "  File \"%s\", line %d, in %s\n", src, line, fname);
                out.append(buf, (size_t)(n < (int)sizeof buf ? n : (int)sizeof buf - 1));
            }
        }

        ZEN_SMALL_END
        /* The frames of a raise, innermost first, as one flat list [file, line, function, ...]
        ** (file and function a str or None): one allocation and no formatting, because most
        ** exceptions are caught and their trace never shown. trace_render makes the text. */
        Value trace_capture(VM *vm)
        {
            ObjFiber *fiber = vm->current_fiber();
            if (!fiber || fiber->frame_count <= 0)
                return val_nil();
            GC *gc = &vm->get_gc();
            gc_pause(gc);
            ObjArray *list = new_array_inline(gc, fiber->frame_count * 3);
            gc_resume(gc);
            Value *out = list->data;
            for (int i = fiber->frame_count - 1; i >= 0; i--)
            {
                const CallFrame *frame = &fiber->frames[i];
                const ObjFunc *func = frame->func;
                const int offset = frame_pc(fiber, i);
                *out++ = func->source ? val_obj((Obj *)func->source) : val_nil();
                *out++ = val_int((offset >= 0 && offset < func->code_count) ? func->lines[offset] : 0);
                *out++ = func->name ? val_obj((Obj *)func->name) : val_nil();
            }
            list->end = out;
            return val_obj((Obj *)list);
        }

        ZEN_SMALL_BEGIN
        /* The text of a trace_capture list, the same lines trace_text writes; a str is shown as it is. */
        void trace_render(Value trace, ct::String &out)
        {
            if (is_string(trace))
            {
                out.append(as_string(trace)->chars, (size_t)as_string(trace)->length);
                return;
            }
            if (!is_array(trace))
                return;
            const ObjArray *list = as_array(trace);
            for (int32_t i = 0; i + 2 < arr_count(list); i += 3)
            {
                const Value src = list->data[i], line = list->data[i + 1], name = list->data[i + 2];
                char buf[256];
                const int n = snprintf(buf, sizeof buf, "  File \"%s\", line %d, in %s\n",
                                       is_string(src) ? as_string(src)->chars : "?",
                                       is_int(line) ? (int)line.as.integer : 0,
                                       is_string(name) ? as_string(name)->chars : "<script>");
                out.append(buf, (size_t)(n < (int)sizeof buf ? n : (int)sizeof buf - 1));
            }
        }
        ZEN_SMALL_END
    } /* namespace */

    ZEN_SMALL_BEGIN
    const char *zen_type_name(Value v)
    {
        if (is_nil(v)) return "NoneType";
        if (is_bool(v)) return "bool";
        if (is_int(v)) return "int";
        if (is_float(v)) return "float";
        if (is_string(v)) return "str";
        if (is_array(v)) return is_tuple(v) ? "tuple" : "list";
        if (is_map(v)) return "dict";
        if (is_set(v)) return "set";
        if (is_instance(v)) return as_instance(v)->klass->name->chars;
        if (is_closure(v) || is_native(v)) return "function";
        if (is_class(v)) return "type";
        if (is_range(v)) return "range";
        if (is_bound_method(v)) return "method";
        if (is_fiber(v)) return "generator";
        if (is_vec2(v)) return "Vec2";
        if (is_vec3(v)) return "Vec3";
        if (is_buffer(v))
        {
            static const char *const names[] = {"Int8Array", "Int16Array", "Int32Array", "Uint8Array",
                                                "Uint16Array", "Uint32Array", "Float32Array", "Float64Array"};
            return names[as_buffer(v)->btype];
        }
        return "object";
    }

    /* None until something sets them, not undefined: e.__traceback__, e.filename, e.filename2 */
    void VM::exception_defaults(ObjClass *klass)
    {
        const int32_t count = klass->num_fields;
        klass->field_defaults = (Value *)zen_alloc(&gc_, sizeof(Value) * (size_t)count);
        for (int32_t i = 0; i < count; i++)
            klass->field_defaults[i] = i == kFieldArgs ? val_unset_default() : val_nil();
        klass->num_field_defaults = count;
    }

    /* Classes a script names in `except`, `raise` or `class X(...)` and nothing here raises: made when one is read. */
    ObjClass *VM::late_exception(const char *name)
    {
        static const struct { const char *name; ExcKind parent; const char *late_parent; } kLate[kLateExceptions] = {
            {"UnicodeError", EXC_VALUE, nullptr},
            {"UnicodeDecodeError", EXC_VALUE, "UnicodeError"},
            {"UnicodeEncodeError", EXC_VALUE, "UnicodeError"},
            {"ConnectionError", EXC_OS, nullptr},
            {"ConnectionRefusedError", EXC_OS, "ConnectionError"},
            {"ConnectionResetError", EXC_OS, "ConnectionError"},
            {"ConnectionAbortedError", EXC_OS, "ConnectionError"},
            {"BrokenPipeError", EXC_OS, "ConnectionError"},
            {"BlockingIOError", EXC_OS, nullptr},
            {"InterruptedError", EXC_OS, nullptr},
            {"ChildProcessError", EXC_OS, nullptr},
            {"ProcessLookupError", EXC_OS, nullptr},
            {"BufferError", EXC_EXCEPTION, nullptr},
            {"ReferenceError", EXC_EXCEPTION, nullptr},
            {"SystemError", EXC_EXCEPTION, nullptr},
            {"StopAsyncIteration", EXC_EXCEPTION, nullptr},
            {"FloatingPointError", EXC_ARITHMETIC, nullptr},
            {"IndentationError", EXC_SYNTAX, nullptr},
            {"TabError", EXC_SYNTAX, "IndentationError"},
            {"Warning", EXC_EXCEPTION, nullptr},
            {"UserWarning", EXC_EXCEPTION, "Warning"},
            {"DeprecationWarning", EXC_EXCEPTION, "Warning"},
            {"PendingDeprecationWarning", EXC_EXCEPTION, "Warning"},
            {"RuntimeWarning", EXC_EXCEPTION, "Warning"},
            {"FutureWarning", EXC_EXCEPTION, "Warning"},
            {"SyntaxWarning", EXC_EXCEPTION, "Warning"},
            {"ImportWarning", EXC_EXCEPTION, "Warning"},
            {"ResourceWarning", EXC_EXCEPTION, "Warning"},
            {"UnicodeWarning", EXC_EXCEPTION, "Warning"},
            {"BytesWarning", EXC_EXCEPTION, "Warning"},
        };
        for (int i = 0; i < kLateExceptions; i++)
        {
            if (strcmp(name, kLate[i].name) != 0)
                continue;
            if (!late_exceptions_[i])
            {
                ObjClass *parent = kLate[i].late_parent ? late_exception(kLate[i].late_parent) : exception_classes_[kLate[i].parent];
                ClassBuilder b = def_class(name);
                b.parent(parent).field("args").field("__traceback__");
                if (kLate[i].parent == EXC_OS)
                    b.field("filename").field("filename2");
                late_exceptions_[i] = b.end(false);
                exception_defaults(late_exceptions_[i]);
            }
            return late_exceptions_[i];
        }
        return nullptr;
    }

    void VM::define_exceptions()
    {
        for (const ExcSpec &spec : kSpecs)
        {
            ClassBuilder b = def_class(spec.name);
            if (spec.kind != EXC_BASE)
                b.parent(kSpecs[spec.parent].name);
            b.field("args").field("__traceback__");
            if (spec.kind == EXC_OS || spec.parent == EXC_OS)
                b.field("filename").field("filename2");
            if (spec.kind == EXC_BASE)
                b.ctor(exc_ctor).method("__init__", exc_init, -1).method("__str__", exc_str, 1).method("__repr__", exc_repr, 1);
            else if (spec.kind == EXC_KEY)
                b.method("__str__", key_error_str, 1);
            else if (spec.kind == EXC_SYSTEM_EXIT)
                b.property("code", system_exit_code);
            else if (spec.kind == EXC_STOP_ITERATION)
                b.property("value", stop_value);
            else if (spec.kind == EXC_OS)
                b.method("__init__", os_init, -1).method("__str__", os_str, 1)
                    .property("errno", os_errno).property("strerror", os_strerror);
            ObjClass *klass = b.end();
            exception_classes_[spec.kind] = klass;
            exception_defaults(klass);
        }
        def_native("__exc_match__", nat_exc_match, 2);
        /* Aliases Python code uses */
        def_global("IOError", val_obj((Obj *)exception_classes_[EXC_OS]));
        def_global("EnvironmentError", val_obj((Obj *)exception_classes_[EXC_OS]));
    }

    bool VM::is_exception_instance(Value v) const
    {
        if (!is_instance(v) || !exception_classes_[EXC_BASE])
            return false;
        for (ObjClass *k = as_instance(v)->klass; k; k = k->parent)
            if (k == exception_classes_[EXC_BASE])
                return true;
        return false;
    }

    bool VM::exception_matches(Value exc, Value types) const
    {
        if (!is_instance(exc))
            return false;
        if (is_array(types))
        {
            ObjArray *list = as_array(types);
            for (int i = 0; i < arr_count(list); i++)
                if (exception_matches(exc, list->data[i]))
                    return true;
            return false;
        }
        if (!is_class(types))
            return false;
        for (ObjClass *k = as_instance(exc)->klass; k; k = k->parent)
            if (k == as_class(types))
                return true;
        return false;
    }

    const char *zen_os_error_class(int code)
    {
        switch (code)
        {
        case ENOENT: return "FileNotFoundError";
        case EACCES: case EPERM: return "PermissionError";
        case EEXIST: return "FileExistsError";
        case EISDIR: return "IsADirectoryError";
        case ENOTDIR: return "NotADirectoryError";
        default: return "OSError";
        }
    }

    Value VM::make_exception(ExcKind kind, const char *message)
    {
        ObjClass *klass = exception_classes_[kind];
        if (!klass)
            return val_nil();
        gc_pause(&gc_);
        ObjInstance *inst = new_instance(&gc_, klass); /* not make_instance: an error is already set here, and it gives up on one */
        ObjArray *list = new_tuple(&gc_, 1);
        if (*message || kind == EXC_KEY) /* raise_key_error puts the key there */
            *list->end++ = val_obj((Obj *)make_string(message));
        if (inst->num_fields > kFieldArgs)
            inst->fields[kFieldArgs] = val_obj((Obj *)list);
        gc_resume(&gc_);
        return val_obj((Obj *)inst);
    }

    void VM::raise_stop_iteration(Value returned)
    {
        gc_pause(&gc_);
        const Value exc = make_exception(EXC_STOP_ITERATION, "");
        if (is_instance(exc) && as_instance(exc)->num_fields > kFieldArgs)
        {
            if (!is_nil(returned))
                as_instance(exc)->fields[kFieldArgs] = pack_args(this, &returned, 1);
            raise_value(exc, false);
        }
        else
            runtime_error("StopIteration: ");
        gc_resume(&gc_);
    }

    void VM::raise_iteration_end(Value it, Value returned)
    {
        if (is_instance(it) && as_instance(it)->klass != iterator_class_)
        {
            gc_pause(&gc_); /* nothing else holds it until it is raised */
            raise_value(iteration_end_, false);
            gc_resume(&gc_);
        }
        else
            raise_stop_iteration(returned);
    }

    void VM::raise_key_error(Value key)
    {
        gc_pause(&gc_);
        Value exc = make_exception(EXC_KEY, "");
        if (is_instance(exc) && as_instance(exc)->num_fields > kFieldArgs)
        {
            as_array(as_instance(exc)->fields[kFieldArgs])->data[0] = key;
            raise_value(exc, false);
        }
        else
            runtime_error("KeyError: key not found");
        gc_resume(&gc_);
    }

    void VM::emit_error_text(const char *text, int len)
    {
        if (callbacks_.print_err)
            callbacks_.print_err(text, len, callbacks_.userdata);
        else
            fwrite(text, 1, (size_t)len, stderr);
    }

    /* Is there a try around some frame the error could unwind to? */
    bool VM::handler_in_reach()
    {
        if (fatal_error_)
            return false;
        if (exception_probe_)
            return true;
        for (ObjFiber *fiber = current_fiber_; fiber; fiber = fiber->caller)
        {
            for (int i = fiber->frame_count - 1; i >= 0; i--)
            {
                CallFrame *frame = &fiber->frames[i];
                ObjFunc *fn = frame->func;
                if (!fn->handler_count)
                    continue;
                const int pc = (int)(frame->ip - fn->code);
                for (int h = 0; h < fn->handler_count; h++)
                {
                    const ExcHandler &eh = fn->handlers[h];
                    /* A frame's ip is the failing instruction or the one after a call: the ranges are
                    ** closed at the end for that, and open at the start by the compiler's guard. */
                    if (pc >= eh.start && pc <= eh.end && eh.target >= 0)
                        return true;
                }
            }
        }
        return false;
    }

    /* The exception whose except clause is running, in the innermost frame that is in one; None outside. *below: how many
    ** frames of the trace lie under the one that caught it, which Python leaves out of the traceback. */
    Value VM::handled_exception(int *below)
    {
        for (const ObjFiber *fiber = current_fiber_; fiber; fiber = fiber->caller)
            for (int i = fiber->frame_count - 1; i >= 0; i--)
            {
                const CallFrame *frame = &fiber->frames[i];
                const ObjFunc *fn = frame->func;
                const int pc = (int)(frame->ip - fn->code);
                for (int h = 0; h < fn->handler_count; h++)
                {
                    const ExcHandler &eh = fn->handlers[h];
                    if (eh.target >= 0 || pc < eh.start || pc > eh.end)
                        continue;
                    *below = i;
                    return frame->base[eh.exc_reg];
                }
            }
        *below = 0;
        return val_nil();
    }

    /* The exception in flight is one of the two kinds: forget it and carry on. */
    bool VM::take_exception(ExcKind a, ExcKind b)
    {
        if (!had_error_ || fatal_error_ || is_nil(pending_exception_))
            return false;
        for (ExcKind kind : {a, b})
            if (exception_classes_[kind] && exception_matches(pending_exception_, val_obj((Obj *)exception_classes_[kind])))
            {
                discard_error();
                return true;
            }
        return false;
    }

    bool VM::unwind_to_handler(ObjFiber *fiber)
    {
        if (fatal_error_)
            return false;
        const int floor = (external_call_stop_depth_ >= 0 && external_call_stop_depth_ < fiber->frame_count)
                              ? external_call_stop_depth_ : 0;
        for (int fi = fiber->frame_count - 1; fi >= floor; fi--)
        {
            CallFrame *frame = &fiber->frames[fi];
            ObjFunc *fn = frame->func;
            if (!fn->handler_count)
                continue;
            const int pc = (int)(frame->ip - fn->code);
            const ExcHandler *found = nullptr;
            for (int h = 0; h < fn->handler_count && !found; h++)
            {
                const ExcHandler &eh = fn->handlers[h];
                if (pc >= eh.start && pc <= eh.end && eh.target >= 0)
                    found = &eh;
            }
            if (!found)
                continue;
            close_upvalues(fiber, frame->base + found->close_reg);
            fiber->frame_count = fi + 1;
            frame->ip = fn->code + found->target;
            fiber->stack_top = frame->base + fn->num_regs;
            frame->base[found->exc_reg] = pending_exception_;
            pending_exception_ = val_nil();
            had_error_ = false;
            key_error_ = false;
            kw_extras_ = nullptr;
            return true;
        }
        return false;
    }

    void VM::report_uncaught(Value exc)
    {
        if (handle_exit_ && exception_classes_[EXC_SYSTEM_EXIT] &&
            exception_matches(exc, val_obj((Obj *)exception_classes_[EXC_SYSTEM_EXIT])))
            take_exit(exc);
        else
            write_uncaught(exc);
        if (current_fiber_ && current_fiber_ != main_fiber_)
            current_fiber_->state = FIBER_ERROR;
    }

    /* The run ends with SystemExit(code): None is 0, a number is itself, anything else goes to stderr and is 1. */
    void VM::take_exit(Value exc)
    {
        const Value code = exit_code(as_instance(exc));
        exit_requested_ = true;
        exit_status_ = 1;
        if (is_nil(code))
            exit_status_ = 0;
        else if (is_int(code))
            exit_status_ = (int)code.as.integer;
        else if (is_bool(code))
            exit_status_ = code.as.boolean ? 1 : 0;
        else
        {
            ct::String text;
            had_error_ = false;
            zen_append_value(this, text, exc, false);
            text += '\n';
            emit_error_text(text.c_str(), (int)text.size());
            had_error_ = true;
        }
    }

    /* Bug 172: an exception held for a try above a native, which the host clears, would be lost. The host may be
    ** clearing it inside a coroutine that goes on, so only the text is written, the fiber state stays. */
    void VM::clear_error()
    {
        if (had_error_ && !fatal_error_ && !is_nil(pending_exception_))
            write_uncaught(pending_exception_);
        discard_error();
    }

    void VM::write_uncaught(Value exc)
    {
        ct::String header = "[zen runtime error] ";
        if (is_instance(exc))
        {
            ObjInstance *inst = as_instance(exc);
            header += inst->klass->name->chars;
            ct::String text;
            const bool failed = had_error_;
            had_error_ = false;
            zen_append_value(this, text, exc, false);
            had_error_ = failed;
            if (!text.empty())
            {
                header += ": ";
                header += text;
            }
            header += '\n';
            emit_error_text(header.c_str(), (int)header.size());
            ct::String trace;
            if (inst->num_fields > kFieldTrace && (is_string(inst->fields[kFieldTrace]) || is_array(inst->fields[kFieldTrace])))
                trace_render(inst->fields[kFieldTrace], trace);
            else
                trace_text(this, trace);
            emit_error_text(trace.c_str(), (int)trace.size());
        }
    }

    void VM::raise_value(Value value, bool reraise)
    {
        had_error_ = true;
        if (is_class(value))
        {
            ObjClass *klass = as_class(value);
            bool is_exc = false;
            for (ObjClass *k = klass; k; k = k->parent)
                is_exc = is_exc || k == exception_classes_[EXC_BASE];
            if (!is_exc)
            {
                runtime_error("TypeError: exceptions must derive from BaseException");
                return;
            }
            had_error_ = false; /* make_instance takes an error already set for one of the constructor */
            value = make_instance(klass, nullptr, 0);
            if (had_error_ && !is_nil(pending_exception_))
                return;
            had_error_ = true;
        }
        if (!is_exception_instance(value))
        {
            runtime_error("TypeError: exceptions must derive from BaseException");
            return;
        }
        ObjInstance *inst = as_instance(value);
        if (!reraise && inst->num_fields > kFieldTrace)
        {
            if (is_nil(inst->fields[kFieldArgs]))
                inst->fields[kFieldArgs] = pack_args(this, nullptr, 0);
            inst->fields[kFieldTrace] = trace_capture(this);
        }
        had_error_ = true;
        if (handler_in_reach())
        {
            pending_exception_ = value;
            return;
        }
        report_uncaught(value);
        pending_exception_ = val_nil();
        had_error_ = true;
    }

    void VM::runtime_error(const char *fmt, ...)
    {
        had_error_ = true;
        if (!is_nil(pending_exception_))
            return;

        va_list args;
        va_start(args, fmt);
        char msg[1024];
        vsnprintf(msg, sizeof(msg), fmt, args);
        va_end(args);

        /* Populate fiber->error so callers (e.g. await) can read the message.
           Pause GC to avoid a collection between new_string() and the store. */
        if (current_fiber_)
        {
            int mlen = (int)strlen(msg);
            gc_.pause_depth++;
            current_fiber_->error = new_string(&gc_, msg, mlen);
            gc_.pause_depth--;
        }

        if (exception_classes_[EXC_BASE] && handler_in_reach())
        {
            const char *text;
            const ExcKind kind = classify_format(fmt, msg, &text);
            Value exc = make_exception(kind, text);
            if (!is_nil(exc))
            {
                ObjInstance *inst = as_instance(exc);
                if (inst->num_fields > kFieldTrace)
                    inst->fields[kFieldTrace] = trace_capture(this);
                if (text[0] == '[')
                {
                    gc_pause(&gc_);
                    os_parts(this, inst, text);
                    gc_resume(&gc_);
                }
                pending_exception_ = exc;
                return;
            }
        }

        char header[1100];
        const char *shown;
        const ExcKind shown_kind = classify(msg, &shown);
        int hlen = snprintf(header, sizeof(header), "[zen runtime error] %s: %s\n", kind_name(shown_kind), shown);
        emit_error_text(header, hlen);

        if (current_fiber_)
        {
            ct::String trace;
            trace_text(this, trace);
            emit_error_text(trace.c_str(), (int)trace.size());
        }

        if (current_fiber_ && current_fiber_ != main_fiber_)
        {
            current_fiber_->state = FIBER_ERROR;
        }
    }

    /* ---- the metered loop: instruction budget and stop requests ---- */

    static const int64_t kMeterChunk = 4096;

    void VM::set_instruction_budget(int64_t n)
    {
        budget_enabled_ = n > 0;
        budget_left_ = n;
        meter_chunk_ = budget_enabled_ && n < kMeterChunk ? n : kMeterChunk;
        meter_left_ = meter_chunk_;
        metered_ = budget_enabled_ || stop_enabled_;
    }

    void VM::enable_stop_requests(bool on)
    {
        stop_enabled_ = on;
        if (!on)
            stop_requested_.store(false, std::memory_order_release);
        if (on && meter_chunk_ <= 0)
        {
            meter_chunk_ = kMeterChunk;
            meter_left_ = kMeterChunk;
        }
        metered_ = budget_enabled_ || stop_enabled_;
    }

    bool VM::request_stop()
    {
        if (!stop_enabled_)
            return false;
        stop_requested_.store(true, std::memory_order_release);
        return true;
    }

    bool VM::poll_stop()
    {
        if (!stop_enabled_ || !stop_requested_.load(std::memory_order_acquire))
            return false;
        stop_requested_.store(false, std::memory_order_release);
        fatal_error_ = true;
        runtime_error("RuntimeError: execution stopped by the host");
        return true;
    }

    /* A chunk of instructions has run: charge it to the budget, look for a stop request, start the next chunk. */
    bool VM::meter_refill()
    {
        if (budget_enabled_)
        {
            budget_left_ -= meter_chunk_;
            if (budget_left_ <= 0)
            {
                fatal_error_ = true;
                runtime_error("RuntimeError: instruction budget exceeded");
                return false;
            }
        }
        if (stop_enabled_ && stop_requested_.load(std::memory_order_acquire))
        {
            stop_requested_.store(false, std::memory_order_release);
            fatal_error_ = true;
            runtime_error("RuntimeError: execution stopped by the host");
            return false;
        }
        meter_chunk_ = budget_enabled_ && budget_left_ < kMeterChunk ? budget_left_ : kMeterChunk;
        meter_left_ = meter_chunk_;
        return true;
    }

    void VM::memory_exceeded()
    {
        if (fatal_error_)
            return;
        fatal_error_ = true;
        runtime_error("MemoryError: memory limit exceeded (%zu bytes)", gc_.limit);
    }

    bool VM::check_alloc(size_t bytes)
    {
        if (gc_.limit == 0 || gc_.bytes_allocated + bytes <= gc_.limit)
            return true;
        memory_exceeded();
        return false;
    }
    ZEN_SMALL_END

} /* namespace zen */
