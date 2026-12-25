/*
** builtin_base64.cpp: the base64 module: b64, urlsafe_b64, b32 and b16, both ways. Data and results are str: a string
** holds any byte. A Uint8Array is taken as data too.
** The encoder comes from zenjs/runtime/src/builtin_crypto.cpp (base64_encode; the same code as in
** zenvm/libzen/src/builtin_crypto.cpp). The decoders there and in zenjs/runtime/src/builtin_base64.cpp take bad input in
** silence, or by the rules of the web, so decoding follows binascii_a2b_base64_impl (Modules/binascii.c) and
** Lib/base64.py of CPython 3.12.
*/
#include "module.h"
#include "vm.h"
#include "memory.h"
#include "native_args.h"
#include <cstdlib>

namespace zen
{
    namespace
    {
        const char kAlphabet64[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
        const char kAlphabet32[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
        const char kAlphabet16[] = "0123456789ABCDEF";

        ZEN_SMALL_BEGIN
        struct Bytes
        {
            const uint8_t *p;
            size_t n;
        };

        /* What an encoder takes. */
        bool data_arg(VM *vm, Value v, const char *prefix, Bytes *out)
        {
            if (native_bytes(v, &out->p, &out->n))
                return true;
            vm->runtime_error("TypeError: %sa bytes-like object is required, not '%s'", prefix, zen_type_name(v));
            return false;
        }

        /* What a decoder takes: a str must be ASCII, as in CPython; in a Uint8Array the other bytes are only strangers. */
        bool text_arg(VM *vm, Value v, Bytes *out)
        {
            if (!native_bytes(v, &out->p, &out->n))
            {
                vm->runtime_error("TypeError: argument should be a bytes-like object or ASCII string, not '%s'", zen_type_name(v));
                return false;
            }
            if (is_string(v))
                for (size_t i = 0; i < out->n; i++)
                    if (out->p[i] >= 0x80)
                    {
                        vm->runtime_error("ValueError: string argument should contain only ASCII characters");
                        return false;
                    }
            return true;
        }

        int wrong_length(VM *vm, Value v)
        {
            ct::String shown;
            zen_append_value(vm, shown, v, true);
            if (!vm->had_error())
                vm->runtime_error("AssertionError: %s", shown.c_str());
            return -1;
        }

        /* A string of n bytes to be filled; nullptr with the error set. Never collects. */
        ObjString *result_string(VM *vm, uint64_t n)
        {
            if (n > (uint64_t)INT32_MAX - 64)
            {
                vm->runtime_error("MemoryError: the result is too long");
                return nullptr;
            }
            return new_string_uninit(&vm->get_gc(), (int)n);
        }

        /* A buffer to decode into, freed at the end of the scope. */
        class Scratch
        {
        public:
            Scratch(VM *vm, size_t n) : p((uint8_t *)malloc(n ? n : 1))
            {
                if (!p)
                    vm->runtime_error("MemoryError: out of memory");
            }
            ~Scratch() { free(p); }
            Scratch(const Scratch &) = delete;
            Scratch &operator=(const Scratch &) = delete;
            uint8_t *const p;
        };

        int give(VM *vm, Value *args, const uint8_t *p, size_t n)
        {
            args[0] = val_obj((Obj *)create_string(&vm->get_gc(), (const char *)p, (int)n));
            return 1;
        }

        int digit32(uint8_t c) { return c >= 'A' && c <= 'Z' ? c - 'A' : c >= '2' && c <= '7' ? c - '2' + 26 : -1; }
        int digit16(uint8_t c) { return c >= '0' && c <= '9' ? c - '0' : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1; }
        uint8_t upper(uint8_t c) { return c >= 'a' && c <= 'z' ? (uint8_t)(c - 'a' + 'A') : c; }

        /* =========================================================
        ** base 64
        ** ========================================================= */

        ZEN_SMALL_END
        int encode64(VM *vm, Value *args, Value data, char c62, char c63)
        {
            Bytes in;
            if (!data_arg(vm, data, "", &in))
                return -1;
            ObjString *s = result_string(vm, ((uint64_t)in.n + 2) / 3 * 4);
            if (!s)
                return -1;
            char alphabet[64];
            memcpy(alphabet, kAlphabet64, 62);
            alphabet[62] = c62;
            alphabet[63] = c63;
            char *out = s->chars;
            size_t i = 0;
            for (; i + 3 <= in.n; i += 3)
            {
                const uint32_t v = (uint32_t)in.p[i] << 16 | (uint32_t)in.p[i + 1] << 8 | in.p[i + 2];
                *out++ = alphabet[v >> 18];
                *out++ = alphabet[(v >> 12) & 63];
                *out++ = alphabet[(v >> 6) & 63];
                *out++ = alphabet[v & 63];
            }
            if (i < in.n)
            {
                const bool two = i + 2 == in.n;
                const uint32_t v = (uint32_t)in.p[i] << 16 | (two ? (uint32_t)in.p[i + 1] << 8 : 0);
                *out++ = alphabet[v >> 18];
                *out++ = alphabet[(v >> 12) & 63];
                *out++ = two ? alphabet[(v >> 6) & 63] : '=';
                *out++ = '=';
            }
            args[0] = val_obj((Obj *)s);
            return 1;
        }

        ZEN_SMALL_BEGIN
        /* map: 0..63, or 64 for a byte that is not a digit */
        void digits64(uint8_t map[256])
        {
            memset(map, 64, 256);
            for (int i = 0; i < 64; i++)
                map[(uint8_t)kAlphabet64[i]] = (uint8_t)i;
        }

        int fail(VM *vm, const char *text)
        {
            vm->runtime_error("ValueError: %s", text);
            return -1;
        }

        ZEN_SMALL_END
        int decode64(VM *vm, Value *args, Bytes in, const uint8_t map[256], bool pad_is_digit, bool strict)
        {
            Scratch out(vm, in.n / 4 * 3 + 3);
            if (!out.p)
                return -1;
            size_t n = 0, i = 0;
            /* whole groups of four digits, most of any input */
            for (; i + 4 <= in.n; i += 4)
            {
                const uint8_t a = map[in.p[i]], b = map[in.p[i + 1]], c = map[in.p[i + 2]], d = map[in.p[i + 3]];
                if ((a | b | c | d) & 64)
                    break;
                out.p[n++] = (uint8_t)(a << 2 | b >> 4);
                out.p[n++] = (uint8_t)(b << 4 | c >> 2);
                out.p[n++] = (uint8_t)(c << 6 | d);
            }
            if (strict && i == 0 && in.n && in.p[0] == '=' && !pad_is_digit)
                return fail(vm, "Leading padding not allowed");
            int quad = 0, pads = 0;
            bool padding = false;
            uint8_t left = 0;
            for (; i < in.n; i++)
            {
                const uint8_t c = in.p[i];
                if (c == '=' && !pad_is_digit)
                {
                    padding = true;
                    if (quad >= 2 && quad + ++pads >= 4)
                    {
                        if (strict && i + 1 < in.n)
                            return fail(vm, "Excess data after padding");
                        return give(vm, args, out.p, n);
                    }
                    continue;
                }
                const uint8_t v = map[c];
                if (v == 64)
                {
                    if (strict)
                        return fail(vm, "Only base64 data is allowed");
                    continue;
                }
                if (strict && padding)
                    return fail(vm, "Discontinuous padding not allowed");
                pads = 0;
                if (quad == 0)
                    left = v;
                else if (quad == 1)
                {
                    out.p[n++] = (uint8_t)(left << 2 | v >> 4);
                    left = v & 15;
                }
                else if (quad == 2)
                {
                    out.p[n++] = (uint8_t)(left << 4 | v >> 2);
                    left = v & 3;
                }
                else
                    out.p[n++] = (uint8_t)(left << 6 | v);
                quad = (quad + 1) & 3;
            }
            if (quad == 1)
            {
                vm->runtime_error("ValueError: Invalid base64-encoded string: number of data characters (%llu) cannot be 1 more "
                                  "than a multiple of 4",
                                  (unsigned long long)n / 3 * 4 + 1);
                return -1;
            }
            if (quad)
                return fail(vm, "Incorrect padding");
            return give(vm, args, out.p, n);
        }

        ZEN_SMALL_BEGIN
        int nat_b64encode(VM *vm, Value *args, int nargs)
        {
            static const NativeSignature sig = {"b64encode", {"s", "altchars"}, 2, 1, ARGS_DEF, 0};
            Value v[2];
            bool given[2];
            Bytes alt = {(const uint8_t *)"+/", 2}, in;
            if (!native_bind(vm, sig, args, nargs, v, given) || !data_arg(vm, v[0], "", &in))
                return -1;
            if (!is_nil(v[1]))
            {
                if (!data_arg(vm, v[1], "", &alt))
                    return -1;
                if (alt.n != 2)
                    return wrong_length(vm, v[1]);
            }
            return encode64(vm, args, v[0], (char)alt.p[0], (char)alt.p[1]);
        }

        int nat_b64decode(VM *vm, Value *args, int nargs)
        {
            static const NativeSignature sig = {"b64decode", {"s", "altchars", "validate"}, 3, 1, ARGS_DEF, 0};
            Value v[3];
            bool given[3];
            Bytes in, alt;
            if (!native_bind(vm, sig, args, nargs, v, given) || !text_arg(vm, v[0], &in))
                return -1;
            uint8_t map[256];
            digits64(map);
            bool pad_is_digit = false;
            if (!is_nil(v[1]))
            {
                if (!text_arg(vm, v[1], &alt))
                    return -1;
                if (alt.n != 2)
                    return wrong_length(vm, v[1]);
                /* s.translate(maketrans(altchars, "+/")): the second one wins when they are the same; "+" and "/" stay */
                map[alt.p[0]] = 62;
                map[alt.p[1]] = 63;
                pad_is_digit = alt.p[0] == '=' || alt.p[1] == '=';
            }
            return decode64(vm, args, in, map, pad_is_digit, given[2] && is_truthy_full(v[2]));
        }

        int nat_urlsafe_b64encode(VM *vm, Value *args, int nargs)
        {
            static const NativeSignature sig = {"urlsafe_b64encode", {"s"}, 1, 1, ARGS_DEF, 0};
            Value v;
            bool given;
            return native_bind(vm, sig, args, nargs, &v, &given) ? encode64(vm, args, v, '-', '_') : -1;
        }

        int nat_urlsafe_b64decode(VM *vm, Value *args, int nargs)
        {
            static const NativeSignature sig = {"urlsafe_b64decode", {"s"}, 1, 1, ARGS_DEF, 0};
            Value v;
            bool given;
            Bytes in;
            if (!native_bind(vm, sig, args, nargs, &v, &given) || !text_arg(vm, v, &in))
                return -1;
            uint8_t map[256];
            digits64(map);
            map['-'] = 62;
            map['_'] = 63;
            return decode64(vm, args, in, map, false, false);
        }

        /* =========================================================
        ** base 32
        ** ========================================================= */

        int nat_b32encode(VM *vm, Value *args, int nargs)
        {
            static const NativeSignature sig = {"b32encode", {"s"}, 1, 1, ARGS_DEF, 0};
            Value v;
            bool given;
            Bytes in;
            if (!native_bind(vm, sig, args, nargs, &v, &given) || !data_arg(vm, v, "memoryview: ", &in))
                return -1;
            ObjString *s = result_string(vm, ((uint64_t)in.n + 4) / 5 * 8);
            if (!s)
                return -1;
            char *out = s->chars;
            for (size_t i = 0; i < in.n; i += 5)
            {
                const size_t have = in.n - i < 5 ? in.n - i : 5;
                uint64_t word = 0;
                for (size_t k = 0; k < 5; k++)
                    word = word << 8 | (k < have ? in.p[i + k] : 0);
                const size_t digits = (have * 8 + 4) / 5;
                for (size_t k = 0; k < 8; k++)
                    *out++ = k < digits ? kAlphabet32[(word >> (35 - 5 * k)) & 31] : '=';
            }
            args[0] = val_obj((Obj *)s);
            return 1;
        }

        int nat_b32decode(VM *vm, Value *args, int nargs)
        {
            static const NativeSignature sig = {"b32decode", {"s", "casefold", "map01"}, 3, 1, ARGS_DEF, 0};
            Value v[3];
            bool given[3];
            Bytes in, one = {nullptr, 0};
            if (!native_bind(vm, sig, args, nargs, v, given) || !text_arg(vm, v[0], &in))
                return -1;
            if (in.n % 8)
                return fail(vm, "Incorrect padding");
            const bool map01 = !is_nil(v[2]);
            if (map01)
            {
                if (!text_arg(vm, v[2], &one))
                    return -1;
                if (one.n != 1)
                    return wrong_length(vm, v[2]);
            }
            const bool casefold = given[1] && is_truthy_full(v[1]);
            const auto at = [&](size_t i) {
                uint8_t c = in.p[i];
                if (map01 && (c == '0' || c == '1'))
                    c = c == '0' ? (uint8_t)'O' : one.p[0];
                return casefold ? upper(c) : c;
            };
            size_t digits = in.n;
            while (digits && at(digits - 1) == '=')
                digits--;
            const size_t pads = in.n - digits;
            Scratch out(vm, in.n / 8 * 5);
            if (!out.p)
                return -1;
            size_t n = 0;
            for (size_t i = 0; i < digits; i += 8)
            {
                const size_t have = digits - i < 8 ? digits - i : 8;
                uint64_t word = 0;
                for (size_t k = 0; k < have; k++)
                {
                    const int d = digit32(at(i + k));
                    if (d < 0)
                        return fail(vm, "Non-base32 digit found");
                    word = word << 5 | (uint64_t)d;
                }
                word <<= 5 * (8 - have);
                for (size_t k = 0; k < have * 5 / 8; k++)
                    out.p[n++] = (uint8_t)(word >> (32 - 8 * k));
            }
            if (pads != 0 && pads != 1 && pads != 3 && pads != 4 && pads != 6)
                return fail(vm, "Incorrect padding");
            return give(vm, args, out.p, n);
        }

        /* =========================================================
        ** base 16
        ** ========================================================= */

        int nat_b16encode(VM *vm, Value *args, int nargs)
        {
            static const NativeSignature sig = {"b16encode", {"s"}, 1, 1, ARGS_DEF, 0};
            Value v;
            bool given;
            Bytes in;
            if (!native_bind(vm, sig, args, nargs, &v, &given) || !data_arg(vm, v, "", &in))
                return -1;
            ObjString *s = result_string(vm, (uint64_t)in.n * 2);
            if (!s)
                return -1;
            for (size_t i = 0; i < in.n; i++)
            {
                s->chars[i * 2] = kAlphabet16[in.p[i] >> 4];
                s->chars[i * 2 + 1] = kAlphabet16[in.p[i] & 15];
            }
            args[0] = val_obj((Obj *)s);
            return 1;
        }

        int nat_b16decode(VM *vm, Value *args, int nargs)
        {
            static const NativeSignature sig = {"b16decode", {"s", "casefold"}, 2, 1, ARGS_DEF, 0};
            Value v[2];
            bool given[2];
            Bytes in;
            if (!native_bind(vm, sig, args, nargs, v, given) || !text_arg(vm, v[0], &in))
                return -1;
            const bool casefold = given[1] && is_truthy_full(v[1]);
            Scratch out(vm, in.n / 2 + 1);
            if (!out.p)
                return -1;
            for (size_t i = 0; i < in.n; i++)
            {
                const int d = digit16(casefold ? upper(in.p[i]) : in.p[i]);
                if (d < 0)
                    return fail(vm, "Non-base16 digit found");
                out.p[i / 2] = (uint8_t)(i % 2 ? out.p[i / 2] | d : d << 4);
            }
            if (in.n % 2)
                return fail(vm, "Odd-length string");
            return give(vm, args, out.p, in.n / 2);
        }
        ZEN_SMALL_END

        const NativeReg base64_functions[] = {
            {"b64encode", nat_b64encode, -1, 0},
            {"b64decode", nat_b64decode, -1, 0},
            {"urlsafe_b64encode", nat_urlsafe_b64encode, -1, 0},
            {"urlsafe_b64decode", nat_urlsafe_b64decode, -1, 0},
            {"b32encode", nat_b32encode, -1, 0},
            {"b32decode", nat_b32decode, -1, 0},
            {"b16encode", nat_b16encode, -1, 0},
            {"b16decode", nat_b16decode, -1, 0},
        };
    } /* namespace */

    extern const NativeLib zen_lib_base64 = {
        "base64",
        base64_functions,
        (int)(sizeof(base64_functions) / sizeof(base64_functions[0])),
        nullptr,
        0,
        nullptr,
    };

} /* namespace zen */
