/*
** builtin_zlib.cpp: the zlib module, checksums only: crc32(data[, value]) and adler32(data[, value]).
** data is a str (its bytes) or a Uint8Array. The definitions are those of RFC 1952 (section 8) and RFC 1950 (section 9).
** compress and decompress are not here: see docs/zenpy_zlib.md.
*/
#include "module.h"
#include "vm.h"
#include "native_args.h"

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

        const NativeReg zlib_functions[] = {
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
        nullptr,
    };

} /* namespace zen */
