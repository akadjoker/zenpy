/*
** fuzz_zbc.cpp: libFuzzer harness for the .zbc loader (load_bytecode_buffer).
**
** The loader has to return an error for any input and never crash. Seed it with
** .zbc files dumped from tests/ (tools/fuzz/seed_corpora.sh). The input's last 4 bytes
** are rewritten with its CRC-32 first, so the mutations reach the parser behind the
** checksum (a damaged file with a wrong checksum is refused before anything is read).
**
**   cmake --build build-fuzz --target fuzz_zbc
**   bin/fuzz_zbc corpus_zbc/ -max_len=65536 -timeout=10
*/

#include "vm.h"
#include "bytecode.h"
#include "module.h"

#include <cstdlib>
#include <cstring>

using namespace zen;

extern "C" int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    if (size > (1u << 20))
        return 0;
    VM vm;
    vm.open_lib_globals(&zen_lib_base);
    vm.register_lib(&zen_lib_math);
    vm.register_lib(&zen_lib_struct);
    uint8_t *copy = (uint8_t *)malloc(size ? size : 1);
    if (!copy)
        return 0;
    memcpy(copy, data, size);
    if (size >= 17)
    {
        const uint32_t crc = bytecode_crc32(copy, size - 4);
        for (int i = 0; i < 4; i++)
            copy[size - 4 + i] = (uint8_t)(crc >> (8 * i));
    }
    char err[256];
    err[0] = '\0';
    (void)load_bytecode_buffer(&vm, copy, size, err, sizeof(err));
    free(copy);
    return 0;
}
