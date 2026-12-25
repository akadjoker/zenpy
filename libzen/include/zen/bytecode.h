#ifndef ZEN_BYTECODE_H
#define ZEN_BYTECODE_H

#include "common.h"
#include <cstddef>
#include <cstdint>

namespace zen
{

    struct GC;
    struct ObjString;

    static constexpr uint8_t ZEN_BYTECODE_MAGIC[5] = {'Z', 'E', 'N', 'B', 'C'};
    static constexpr uint16_t ZEN_BYTECODE_VERSION_MAJOR = 2;
    /* minor 2: class field defaults (a class body's "name = literal").
    ** minor 3: operator slot table grew 15->16 (added __len__/SLOT_LEN) —
    **          see kOperatorSlotCountV1 and read_class() in bytecode.cpp.
    ** minor 4: ObjFunc gained generic_arity (reified generics, f<T>(...)) —
    **          written at the end of write_func(); read_func() defaults it
    **          to 0 for minor < 4. See read_func()/write_func(). */
    static constexpr uint16_t ZEN_BYTECODE_VERSION_MINOR = 26; /* 26: OP_MUL_AUG .. OP_SUBI_AUG and OP_COLD (an older VM would run them as unknown opcodes); 25: CRC-32 of the file in its last 4 bytes (a damaged file is refused before anything in it is read); 24: OP_ZIPNEXT (an older VM would run it as an unknown opcode); 23: OP_SUB_AUG, OP_BAND_AUG, OP_BOR_AUG, OP_BXOR_AUG (an older VM would run them as unknown opcodes); 22: OP_CALLMOD, OP_LTKJMPIFNOT .. OP_GEKJMPIFNOT (an older VM would run them as unknown opcodes); 21: operator slots __bool__ and __hash__ (table 20->22); 20: calls_super_init in the **kw flag byte; 19: OP_DELFIELD (del obj.name); 18: arithmetic with a constant operand, OP_MULI .. OP_RSUBK; 17: OP_BUILDSTR and OP_FSTRJMP (in the slots of the never emitted OP_CONCAT and OP_TOSTRING); 16: operator slot table grew 18->20 (__floordiv__, __pow__), OP_ADD_AUG; 15: OP_ITER (an older VM would run it as an unknown opcode); 14: OP_INVOKE_N (an older VM would run it as an unknown opcode); 13: OP_UNPACK, OP_UNPACK_STAR (an older VM would run them as unknown opcodes); 12: handler tables, OP_RAISE; 11: parameter names and **kw, OP_KWTAKE; 7: EQJMPIFNOT / NEJMPIFNOT, RETURNNIL; 8: record and enum globals; 9: BC_VEC2 / BC_VEC3 constants */

    struct BytecodeStats
    {
        uint32_t functions = 0;
        uint32_t classes = 0;
        uint32_t closures = 0;
        uint32_t strings = 0;
        uint32_t constants = 0;
        uint32_t instructions = 0;
        uint32_t globals = 0;
        uint32_t selectors = 0;
        size_t bytes = 0;
    };

    bool is_bytecode_buffer(const uint8_t *data, size_t size);

    bool dump_bytecode_file(ObjFunc *func, const char *path, bool strip_debug = false,
                            char *err = nullptr, int err_len = 0);

    bool dump_bytecode_file(VM *vm, ObjFunc *func, const char *path, bool strip_debug = false,
                            char *err = nullptr, int err_len = 0);

    bool dump_bytecode_file(VM *vm, ObjFunc *func, const char *path, bool strip_debug,
                            BytecodeStats *stats, char *err = nullptr, int err_len = 0);

    ObjFunc *load_bytecode_buffer(VM *vm, const uint8_t *data, size_t size,
                                  char *err = nullptr, int err_len = 0);

    /* In every function of the file `source`, global i becomes global to[i] where to[i] >= 0 (`import *` in a module). */
    void repoint_globals(GC *gc, const ObjString *source, const int32_t *to, int count);

    /* CRC-32 (IEEE) of data: the last 4 bytes of a .zbc from minor 25 on. */
    uint32_t bytecode_crc32(const uint8_t *data, size_t size, uint32_t crc = 0);

} /* namespace zen */

#endif /* ZEN_BYTECODE_H */
