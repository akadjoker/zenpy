#ifndef ZEN_EMITTER_H
#define ZEN_EMITTER_H

#include "memory.h"
#include "opcodes.h"

namespace zen
{

    /*
    ** Emitter — Gera bytecode para um ObjFunc.
    **
    ** Responsável por:
    **   1. Crescer code[] e lines[] em paralelo (realloc seguro)
    **   2. Crescer constants[] (pool de constantes)
    **   3. Backpatching de jumps
    **   4. Tracking de linhas para debug
    **
    ** SEGURANÇA DE MEMÓRIA:
    **   - code[] pode ser realocado durante emit (muda de endereço)
    **   - Nunca guardes ponteiro directo para code[] durante compilação
    **   - Usa sempre índices (int offset), não Instruction*
    **   - Após compilação: ObjFunc.code[] NUNCA mais muda
    **   - O IP da VM só aponta para code[] DEPOIS de compilar → seguro
    **
    ** Uso:
    **   Emitter e(&gc);
    **   e.begin("my_func", 2);          // nome, arity
    **   e.emit(ZEN_ENCODE(...), line);   // emite instrução
    **   int hole = e.emit_jump(OP_JMPIFNOT, reg, line);
    **   // ... código do then ...
    **   e.patch_jump(hole);              // backpatch
    **   ObjFunc* fn = e.end(num_regs);   // finaliza, devolve func
    */
    /* Owns its memory and moves, so an Emitter can still be assigned from a
    ** temporary when a nested function starts. */
    struct ConstantSlots
    {
        int *table = nullptr;
        int count = 0;

        ConstantSlots() = default;
        ~ConstantSlots();
        ConstantSlots(const ConstantSlots &) = delete;
        ConstantSlots &operator=(const ConstantSlots &) = delete;
        ConstantSlots(ConstantSlots &&other) noexcept;
        ConstantSlots &operator=(ConstantSlots &&other) noexcept;
    };

    class Emitter
    {
    public:
        Emitter() : gc_(nullptr) {}
        explicit Emitter(GC *gc);

        /* Inicia nova função */
        void begin(const char *name, int arity, const char *source = nullptr);

        /* --- Emitir instruções --- */
        int emit(Instruction instr, int line);
        int emit_abc(OpCode op, int a, int b, int c, int line);
        int emit_abx(OpCode op, int a, int bx, int line);
        int emit_asbx(OpCode op, int a, int sbx, int line);
        int overflow_line() const { return overflow_line_; }
        /* what the first overflow was: "constants", "an operand" or "a jump" */
        const char *overflow_what() const { return overflow_what_; }

        /* --- Constantes --- */
        int add_constant(Value val); /* retorna índice na pool */
        int add_string_constant(const char *str, int len = -1);
        int add_escaped_string_constant(const char *str, int len);
        int add_verbatim_string_constant(const char *str, int len);

        /* --- Jumps (backpatching) --- */
        int emit_jump(OpCode op, int a, int line);      /* retorna offset do hole */
        void patch_jump(int offset);                    /* preenche com distância actual */
        void patch_jump_to(int offset, int target);     /* preenche com destino explícito */
        int emit_loop(int loop_start, int a, int line); /* jump para trás */

        /* --- Fused compare+jump (2-word superinstructions) --- */
        /* greater: the source has the operands the other way round (`c > b`); only an error looks at it */
        int emit_lt_jmpifnot(int b, int c, int line, bool greater = false); /* retorna offset do sBx word */
        int emit_le_jmpifnot(int b, int c, int line, bool greater = false);
        /* OP_LTIJMPIFNOT..OP_GEIJMPIFNOT: R[b] against the 8-bit literal imm */
        int emit_cmpi_jmpifnot(OpCode op, int b, int imm, int line);
        void patch_fused_jump(int sbx_offset); /* patch the sBx word */

        /* --- FOR_ITER (2-word: word1=ABC, word2=jump offset) --- */
        int emit_for_iter(int a, int b, int line); /* returns offset of word2 for patching */
        void emit_for_next(int a, int b, int body_start, int line); /* word2 = back offset */
        void emit_zip_next(int a, int b, int cfg, int body_start, int line); /* word2 = back offset */
        void patch_for_iter(int word2_offset);     /* patches word2 with jump distance */

        /* --- Fused global call (2-word: CALLGLOBAL + global_idx) --- */
        void emit_callglobal(int a, int nargs, int nresults, int global_idx, int line);

        /* --- Finalizar --- */
        ObjFunc *end(int num_regs);

        /* --- Accessors --- */
        int current_offset() const { return func_->code_count; }
        void shrink_to(int offset)
        {
            if (offset < func_->code_count)
                func_->code_count = offset;
            /* A label past the new end no longer exists; keep the join
            ** conservative (it now sits at the end) rather than forget it. */
            if (last_label_ > offset)
                last_label_ = offset;
            /* what the compiler noted at code that no longer exists goes with it */
            while (watch_count_ && *watch_count_ > 0 && watch_offsets_[*watch_count_ - 1] >= offset)
                --*watch_count_;
        }
        /* The compiler's notes (FreeRef) are made at the current offset, in increasing order: shrink_to()
        ** drops the ones at or past the new end, so a parse that was rolled back leaves none behind. */
        void watch_notes(int *offsets, int *count)
        {
            watch_offsets_ = offsets;
            watch_count_ = count;
        }
        /* Highest offset any jump patched so far lands on (-1: none). If it
        ** equals current_offset(), control can reach the next instruction
        ** from somewhere other than the one just emitted -- the value that
        ** instruction produced is not the only way into the following code
        ** (ternary / and / or / ?. / ?? joins). */
        int last_label() const { return last_label_; }
        int last_line() const { return last_line_; }
        Instruction instruction_at(int offset) const { return func_->code[offset]; }
        void rewrite_word_at(int offset, Instruction word) { func_->code[offset] = word; }
        int line_at(int offset) const { return func_->lines[offset]; }
        Value constant_at(int index) const { return func_->constants[index]; }
        /* Offset of the first word of the most recently emitted instruction
        ** (multi-word instructions add their data words through emit()
        ** itself, which leaves this on the head word). So the last emitted
        ** instruction is single-word iff last_op_start() == current_offset()-1. */
        int last_op_start() const { return last_op_start_; }
        /* Number of jump-family instructions emitted so far in this
        ** function; unchanged across a stretch of code means it is
        ** straight-line (no branch lands inside or right after it). */
        int jump_count() const { return jump_count_; }
        void patch_a_at(int offset, int a)
        {
            func_->code[offset] = (func_->code[offset] & 0xFF00FFFFu) | ((uint32_t)(a & 0xFF) << 16);
        }
        void rewrite_opcode_at(int offset, OpCode new_op)
        {
            func_->code[offset] = (func_->code[offset] & 0x00FFFFFF) | ((uint32_t)new_op << 24);
        }
        void patch_b_at(int offset, int b)
        {
            func_->code[offset] = (func_->code[offset] & 0xFFFF00FFu) | ((uint32_t)(b & 0xFF) << 8);
        }
        void patch_c_at(int offset, int c)
        {
            func_->code[offset] = (func_->code[offset] & 0xFFFFFF00) | (uint32_t)(c & 0xFF);
        }

        /* Error from escape processing */
        bool has_escape_error() const { return escape_error_[0] != '\0'; }
        const char *escape_error() const { return escape_error_; }
        void clear_escape_error() { escape_error_[0] = '\0'; }

    private:
        int *watch_offsets_ = nullptr;
        int *watch_count_ = nullptr;
        void note_label(int target) { if (target > last_label_) last_label_ = target; }
        void grow_code();
        void grow_constants();
        int find_constant(const Value &val);

        GC *gc_;
        ObjFunc *func_; /* func em construção */
        int last_line_;
        int last_op_start_;
        int overflow_line_ = 0; /* first line past an encoding limit, 0 if none */
        const char *overflow_what_ = "";
        void overflow(int line, const char *what);
        int sbx(int v, int line); /* v, after noting an offset that does not fit in 16 bits */
        ConstantSlots slots_; /* open addressing, built past kLinearConstants */
        int jump_count_;
        int last_label_ = -1;
        char escape_error_[128] = {};
    };

} /* namespace zen */

#endif /* ZEN_EMITTER_H */
