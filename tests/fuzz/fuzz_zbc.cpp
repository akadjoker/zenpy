/*
** fuzz_zbc.cpp: libFuzzer harness for the .zbc loader (load_bytecode_buffer).
**
** The loader has to return an error for any input and never crash. Seed it with
** .zbc files dumped from tests/ (tools/fuzz/zbc_corpus.sh).
**
**   cmake --build build-fuzz --target fuzz_zbc
**   bin/fuzz_zbc corpus_zbc/ -max_len=65536 -timeout=10
*/

#include "vm.h"
#include "bytecode.h"
#include "module.h"

using namespace zen;

extern "C" int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    if (size > (1u << 20))
        return 0;
    VM vm;
    vm.open_lib_globals(&zen_lib_base);
    vm.register_lib(&zen_lib_math);
    vm.register_lib(&zen_lib_struct);
    char err[256];
    err[0] = '\0';
    (void)load_bytecode_buffer(&vm, data, size, err, sizeof(err));
    return 0;
}
