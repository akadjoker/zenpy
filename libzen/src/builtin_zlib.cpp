/*
** builtin_zlib.cpp: the zlib module: crc32(data[, value]), adler32(data[, value]) and decompress(data, wbits=15, bufsize=0).
** data is a str (its bytes) or a Uint8Array. The formats are those of RFC 1952 (gzip) and RFC 1950 (zlib).
** compress is not here: see docs/zenpy_zlib.md.
*/
#include "module.h"
#include "vm.h"
#include "native_args.h"
#include "inflate.h"
#include <cstdio>
#include <cstdlib>

namespace zen
{
    namespace
    {
        /* CRC-32 four bytes at a time: table[k][b] is the CRC of byte b with k zero bytes after it. Made by the
        ** compiler, so there is nothing to start and nothing threads share. */
        struct CrcTable
        {
            uint32_t t[4][256];
            constexpr CrcTable() : t()
            {
                for (uint32_t i = 0; i < 256; i++)
                {
                    uint32_t c = i;
                    for (int k = 0; k < 8; k++)
                        c = c & 1 ? (c >> 1) ^ 0xEDB88320u : c >> 1;
                    t[0][i] = c;
                }
                for (uint32_t i = 0; i < 256; i++)
                    for (int k = 1; k < 4; k++)
                        t[k][i] = (t[k - 1][i] >> 8) ^ t[0][t[k - 1][i] & 0xFF];
            }
        };
        constexpr CrcTable kCrc;

        uint32_t crc32(uint32_t crc, const uint8_t *p, size_t n)
        {
            crc = ~crc;
            for (; n >= 4; n -= 4, p += 4)
            {
                /* the bytes one by one: right on any byte order and any address */
                crc ^= (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
                crc = kCrc.t[3][crc & 0xFF] ^ kCrc.t[2][(crc >> 8) & 0xFF] ^ kCrc.t[1][(crc >> 16) & 0xFF] ^ kCrc.t[0][crc >> 24];
            }
            for (; n; n--)
                crc = (crc >> 8) ^ kCrc.t[0][(crc ^ *p++) & 0xFF];
            return ~crc;
        }

        uint32_t adler32(uint32_t adler, const uint8_t *p, size_t n)
        {
            const uint32_t kBase = 65521;
            const size_t kRun = 5552; /* the most bytes before b can pass 32 bits */
            uint32_t a = adler & 0xFFFF, b = adler >> 16;
            if (n == 0)
                return adler;
            while (n)
            {
                size_t run = n < kRun ? n : kRun;
                n -= run;
                for (; run; run--)
                {
                    a += *p++;
                    b += a;
                }
                a %= kBase;
                b %= kBase;
            }
            return b << 16 | a;
        }

        int checksum(VM *vm, const char *name, Value *args, int nargs, uint32_t start,
                     uint32_t (*fn)(uint32_t, const uint8_t *, size_t))
        {
            if (nargs < 1 || nargs > 2)
            {
                vm->runtime_error(nargs < 1 ? "TypeError: %s expected at least 1 argument, got %d"
                                            : "TypeError: %s expected at most 2 arguments, got %d",
                                  name, nargs);
                return -1;
            }
            const uint8_t *data;
            size_t size;
            if (!native_bytes(args[0], &data, &size))
            {
                vm->runtime_error("TypeError: a bytes-like object is required, not '%s'", zen_type_name(args[0]));
                return -1;
            }
            if (nargs > 1)
            {
                int64_t v;
                if (!native_int(vm, args[1], &v))
                    return -1;
                start = (uint32_t)(uint64_t)v;
            }
            args[0] = val_int((int64_t)fn(start, data, size));
            return 1;
        }

        int nat_crc32(VM *vm, Value *args, int nargs) { return checksum(vm, "crc32", args, nargs, 0, crc32); }
        int nat_adler32(VM *vm, Value *args, int nargs) { return checksum(vm, "adler32", args, nargs, 1, adler32); }

        /* zlib.error: one class per VM, in a hidden list */
        const char kStateName[] = "__zen_zlib_state";
        thread_local int state_hint = -1;

        void zlib_init(VM *vm)
        {
            ObjArray *state = native_state(vm, kStateName, 1, state_hint);
            if (!state)
            {
                GC *gc = &vm->get_gc();
                gc_pause(gc);
                VM::ClassBuilder b = vm->def_class("error");
                b.parent("Exception").field("args").field("__traceback__");
                state = new_array_inline(gc, 1);
                array_push(gc, state, val_obj((Obj *)b.end(false)));
                vm->def_global(kStateName, val_obj((Obj *)state));
                gc_resume(gc);
            }
            vm->module_define("error", state->data[0]);
        }

        int fail(VM *vm, const char *wrong)
        {
            ObjArray *state = native_state(vm, kStateName, 1, state_hint);
            if (!state)
            {
                vm->runtime_error("RuntimeError: the state of the zlib module is gone");
                return -1;
            }
            char text[128];
            snprintf(text, sizeof text, "Error %d while decompressing data: %s", wrong == kInflateShort ? -5 : -3, wrong);
            GC *gc = &vm->get_gc();
            gc_pause(gc);
            ObjInstance *e = new_instance(gc, as_class(state->data[0]));
            ObjArray *args = new_array_inline(gc, 1);
            array_push(gc, args, val_obj((Obj *)vm->make_string(text)));
            e->fields[0] = val_obj((Obj *)args);
            gc_write_barrier(gc, (Obj *)e, (Obj *)args);
            vm->raise_value(val_obj((Obj *)e), false);
            gc_resume(gc);
            return -1;
        }

        uint32_t number(const uint8_t *p, int n, bool low_first)
        {
            uint32_t v = 0;
            for (int i = 0; i < n; i++)
                v = v << 8 | p[low_first ? n - 1 - i : i];
            return v;
        }

        /* The length of the header before the deflate data; 0 with `wrong` set. */
        size_t zlib_header(const uint8_t *p, size_t n, const char **wrong)
        {
            *wrong = n < 2 ? kInflateShort : "incorrect header check";
            if (n < 2 || ((unsigned)p[0] << 8 | p[1]) % 31 || (p[0] & 15) != 8)
                return 0;
            *wrong = p[0] >> 4 > 7 ? "invalid window size" : "a preset dictionary is needed";
            if (p[0] >> 4 > 7 || p[1] & 0x20)
                return 0;
            *wrong = nullptr;
            return 2;
        }

        size_t gzip_header(const uint8_t *p, size_t n, const char **wrong)
        {
            *wrong = "incorrect header check";
            if (n >= 2 && (p[0] != 0x1f || p[1] != 0x8b))
                return 0;
            *wrong = kInflateShort;
            if (n < 10)
                return 0;
            const int flags = p[3];
            size_t at = 10;
            if (p[2] != 8 || flags & 0xe0)
            {
                *wrong = p[2] != 8 ? "unknown compression method" : "unknown header flags set";
                return 0;
            }
            if (flags & 4) /* an extra field, after its size */
            {
                if (n - at < 2)
                    return 0;
                at += 2 + number(p + at, 2, true);
            }
            for (int text = 8; text <= 16; text *= 2) /* a name and a comment, each up to its '\0' */
                if (flags & text)
                {
                    while (at < n && p[at])
                        at++;
                    at++;
                }
            if (flags & 2)
                at += 2;
            if (at > n)
                return 0;
            *wrong = nullptr;
            return at;
        }

        int nat_decompress(VM *vm, Value *args, int nargs)
        {
            static const NativeSignature kDecompress = {"decompress", {"data", "wbits", "bufsize"}, 3, 1, ARGS_C, 0};
            Value v[3];
            bool given[3];
            if (!native_bind(vm, kDecompress, args, nargs, v, given))
                return -1;
            const uint8_t *in;
            size_t n;
            int64_t wbits = 15, bufsize = 0; /* bufsize is a hint, and not needed */
            if (!native_bytes(v[0], &in, &n))
            {
                vm->runtime_error("TypeError: a bytes-like object is required, not '%s'", zen_type_name(v[0]));
                return -1;
            }
            if ((given[1] && !native_int(vm, v[1], &wbits)) || (given[2] && !native_int(vm, v[2], &bufsize)))
                return -1;
            if (bufsize < 0)
            {
                vm->runtime_error("ValueError: bufsize must be non-negative");
                return -1;
            }
            const bool raw = wbits <= -8 && wbits >= -15;
            const bool any = wbits >= 40 && wbits <= 47;
            const bool gzip = (wbits >= 24 && wbits <= 31) || (any && n && in[0] == 0x1f);
            if (!raw && !gzip && !any && wbits != 0 && (wbits < 8 || wbits > 15))
            {
                vm->runtime_error("ValueError: zlib.decompress: wbits must be 0, 8 to 15, -8 to -15, 24 to 31 or 40 to 47");
                return -1;
            }
            const char *wrong = nullptr;
            const size_t start = raw ? 0 : gzip ? gzip_header(in, n, &wrong) : zlib_header(in, n, &wrong);
            if (wrong)
                return fail(vm, wrong);
            const size_t limit = vm->get_gc().limit;
            InflateOutput out = {nullptr, 0, 0, true, limit && limit < INT32_MAX ? limit : INT32_MAX - 1};
            size_t used = 0;
            wrong = inflate(in + start, n - start, out, &used);
            const uint8_t *tail = in + start + used;
            const size_t left = n - start - used, need = raw ? 0 : gzip ? 8 : 4;
            if (!wrong && left < need)
                wrong = kInflateShort;
            if (!wrong && !raw && number(tail, 4, gzip) != (gzip ? crc32(0, (const uint8_t *)out.data, out.size)
                                                                  : adler32(1, (const uint8_t *)out.data, out.size)))
                wrong = "incorrect data check";
            if (!wrong && gzip && number(tail + 4, 4, true) != (uint32_t)out.size)
                wrong = "incorrect length check";
            int result = -1;
            if (wrong == kInflateNoRoom)
                vm->runtime_error("MemoryError: zlib.decompress: the result is too big");
            else if (wrong)
                fail(vm, wrong);
            else if (vm->check_alloc(out.size))
            {
                args[0] = val_obj((Obj *)vm->make_string(out.data ? out.data : "", (int)out.size));
                result = 1;
            }
            free(out.data);
            return result;
        }

        const NativeReg zlib_functions[] = {
            {"decompress", nat_decompress, -1, 0},
            {"crc32", nat_crc32, -1, 0},
            {"adler32", nat_adler32, -1, 0},
        };
    } /* namespace */

    extern const NativeLib zen_lib_zlib = {
        "zlib",
        zlib_functions,
        (int)(sizeof(zlib_functions) / sizeof(zlib_functions[0])),
        nullptr,
        0,
        zlib_init,
    };

} /* namespace zen */
