/*
** compiler.cpp — Infrastructure: compile(), advance, consume, errors,
** variable/name resolution, register management, scope management.
**
** Split:
**   compiler.cpp              — this file (infrastructure + top-level compile)
**   compiler_expressions.cpp  — Pratt expression parser
**   compiler_statements.cpp   — statement/declaration parsing
*/

#include "compiler.h"
#include "dataclass_source.h"
#include "zenconf.h"
#include <ct/vector.hpp>

#include <cctype>
#include <cstdlib>

namespace zen
{

    static bool name_eq(const char *a, int32_t alen, const char *b, int32_t blen)
    {
        return alen == blen && memcmp(a, b, (size_t)alen) == 0;
    }

    /* =========================================================
    ** Top-level: compile source → ObjFunc*
    ** ========================================================= */

    /* A file written on Windows ends its lines with CR LF (and an old Mac file with CR): the lexer sees LF only. */
    static char *normalize_line_ends(const char *source, size_t length, size_t *out_length)
    {
        char *copy = (char *)malloc(length + 1);
        if (!copy)
            return nullptr;
        size_t n = 0;
        for (size_t i = 0; i < length; i++)
        {
            if (source[i] == '\r')
            {
                copy[n++] = '\n';
                if (i + 1 < length && source[i + 1] == '\n')
                    i++;
            }
            else
                copy[n++] = source[i];
        }
        copy[n] = '\0';
        *out_length = n;
        return copy;
    }

    ObjFunc *Compiler::compile(GC *gc, VM *vm, const char *source, const char *filename)
    {
        ObjFunc *fn = compile_unkept(gc, vm, source, filename);
        if (fn)
            vm->keep_function(fn);
        return fn;
    }

    ObjFunc *Compiler::compile(GC *gc, VM *vm, const char *source, size_t length, const char *filename)
    {
        size_t copy_length = length;
        char *copy = normalize_line_ends(source, length, &copy_length); /* a copy anyway: the lexer wants a '\0' after it */
        if (!copy)
            return nullptr;
        ObjFunc *fn = compile_unkept(gc, vm, copy, filename, copy_length);
        free(copy);
        if (fn)
            vm->keep_function(fn);
        return fn;
    }

    ObjFunc *Compiler::compile_unkept(GC *gc, VM *vm, const char *source, const char *filename, size_t length)
    {
        /* Every source comes through here: a program, an import, a module of the host, eval. */
        const size_t size = length == (size_t)-1 ? strlen(source) : length;
        if (memchr(source, '\r', size))
        {
            size_t n;
            char *plain = normalize_line_ends(source, size, &n);
            ObjFunc *fn = plain ? compile_unkept(gc, vm, plain, filename, length == (size_t)-1 ? length : n) : nullptr;
            free(plain);
            return fn;
        }
        expr_depth_ = 0;
        gc_ = gc;
        vm_ = vm;
        vm_->note_script_globals();

        /* Pause GC during compilation — intermediate objects (strings,
           functions, constants) are not yet rooted and would be swept
           by a stress-mode GC cycle. */
        gc_pause(gc_);

        had_error_ = false;
        panic_mode_ = false;
        silent_ = false;
        error_count_ = 0;
        abort_parse_ = false;
        err_buf_[0] = '\0';
        err_buf_used_ = 0;
        err_count_ = 0;
        current_file_ = filename;
        in_class_ = false;
        class_has_parent_ = false;
        class_layout_open_ = false;
        class_body_state_ = nullptr;
        class_names_hidden_ = false;
        pending_decorator_count_ = 0;
        class_field_count_ = 0;
        class_field_default_count_ = 0;
        class_registry_count_ = 0;
        class_written_known_ = false;
        global_type_hint_count_ = 0;
        pending_callee_valid_ = false;
        pending_receiver_valid_ = false;
        pending_subscript_receiver_valid_ = false;
        typed_subscript_reg_ = -1;
        typed_call_reg_ = -1;
        last_expr_ctor_valid_ = false;
        multi_assign_rhs_ = false;
        inject_reg_ = -1;
        inject_end_ = nullptr;
        cmp_chain_end_ = -1;
        cmp_chain_.valid = false;
        imported_global_count_ = 0;
        fn_written_global_count_ = 0;
        fn_written_globals_full_ = false;
        fn_globals_count_ = 0;
        fn_globals_full_ = false;
        last_cmp_.valid = false;

        const char *nul = length == (size_t)-1 ? nullptr : (const char *)memchr(source, '\0', length);
        if (nul)
        {
            Token token;
            token.type = TOK_ERROR;
            token.start = nul;
            token.length = 0;
            token.line = 1;
            for (const char *p = source; p < nul; p++)
                if (*p == '\n')
                    token.line++;
            src_begin_ = src_end_ = nullptr;
            current_fn_name_ = nullptr;
            error_at(token, "source code cannot contain null bytes");
            gc_resume(gc_);
            return nullptr;
        }

        ct::String expanded; /* the source, when it had dataclasses */
        Token dataclass_token;
        if (const char *message = expand_dataclasses(source, filename, expanded, &dataclass_token))
        {
            src_begin_ = source;
            src_end_ = source + strlen(source);
            current_fn_name_ = nullptr;
            error_at(dataclass_token, message);
            gc_resume(gc_);
            return nullptr;
        }
        if (!expanded.empty())
            source = expanded.c_str();

        sigs_ = nullptr; sig_count_ = 0; sig_cap_ = 0;
        sig_params_ = nullptr; sig_param_count_ = 0; sig_param_cap_ = 0;
        sig_classes_ = nullptr; sig_class_count_ = 0; sig_class_cap_ = 0;
        has_nested_ = false;
        prescan_signatures(source, filename);
        has_walrus_ = source && strstr(source, ":=") != nullptr;
        has_nonlocal_ = source && strstr(source, "nonlocal") != nullptr;
        src_begin_ = source;
        annotations_read_ = -1;
        src_end_ = source ? source + strlen(source) : nullptr;
        current_fn_name_ = nullptr;
        module_var_count_ = 0;
        if (private_globals_ && filename)
            scan_module_vars(source);

        lexer_.init(source, filename);
        lexer_.self_is_name = true;

        /* Set up the script-level compiler state */
        CompilerState script_state;
        script_state.parent = nullptr;
        script_state.function = new_func(gc_);
        script_state.emitter = Emitter(gc_);
        script_state.local_count = 0;
        script_state.scope_depth = 0;
        script_state.next_reg = 0;
        script_state.max_reg = 0;
        script_state.upvalue_count = 0;
        script_state.loop_depth = 0;
        script_state.is_method = false;
        script_state.eval_mode = false;
        script_state.had_eval_return = false;
        script_state.is_generator = false;
        script_state.global_count = 0;

        script_state.emitter.begin("<module>", 0, filename);
        state_ = &script_state;

        /* Prime the parser */
        advance();
        while (match(TOK_NEWLINE)) {}
        module_doc_ = current_;
        if (!check(TOK_STRING))
            module_doc_.length = 0;
        module_doc_read_ = true;

        /* Parse top-level declarations until EOF */
        while (!check(TOK_EOF))
        {
            if (abort_parse_)
                break;
            /* Skip stray newlines at top level */
            if (match(TOK_NEWLINE))
                continue;
            declaration();
        }

        /* Implicit return nil at end of script */
        state_->emitter.emit_abc(OP_RETURNNIL, 0, 1, 0, previous_.line);

        check_operands();

        ObjFunc *script = state_->emitter.end(state_->max_reg);
        script->arity = 0;
        store_locvars(script);

        free_signatures();
        gc_resume(gc_);
        return had_error_ ? nullptr : script;
    }

    ObjFunc *Compiler::compile_eval(GC *gc, VM *vm, const char *source, const char *filename, bool silent)
    {
        if (strchr(source, '\r'))
        {
            size_t n;
            char *plain = normalize_line_ends(source, strlen(source), &n);
            ObjFunc *fn = plain ? compile_eval(gc, vm, plain, filename, silent) : nullptr;
            free(plain);
            return fn;
        }
        gc_ = gc;
        vm_ = vm;
        gc_pause(gc_);
        had_error_ = false;
        panic_mode_ = false;
        silent_ = silent;
        error_count_ = 0;
        abort_parse_ = false;
        err_buf_[0] = '\0';
        err_buf_used_ = 0;
        err_count_ = 0;
        current_file_ = filename;
        in_class_ = false;
        class_has_parent_ = false;
        class_layout_open_ = false;
        class_body_state_ = nullptr;
        class_names_hidden_ = false;
        pending_decorator_count_ = 0;
        pending_callee_valid_ = false;
        pending_receiver_valid_ = false;
        pending_subscript_receiver_valid_ = false;
        typed_subscript_reg_ = -1;
        typed_call_reg_ = -1;
        last_expr_ctor_valid_ = false;
        multi_assign_rhs_ = false;
        inject_reg_ = -1;
        inject_end_ = nullptr;
        cmp_chain_end_ = -1;
        cmp_chain_.valid = false;
        fn_written_global_count_ = 0;
        fn_written_globals_full_ = false;
        fn_globals_count_ = 0;
        fn_globals_full_ = false;
        last_cmp_.valid = false;
        global_type_hint_count_ = 0;
        class_written_known_ = false;

        sigs_ = nullptr; sig_count_ = 0; sig_cap_ = 0;
        sig_params_ = nullptr; sig_param_count_ = 0; sig_param_cap_ = 0;
        sig_classes_ = nullptr; sig_class_count_ = 0; sig_class_cap_ = 0;
        has_nested_ = false;
        prescan_signatures(source, filename);
        has_walrus_ = source && strstr(source, ":=") != nullptr;
        has_nonlocal_ = source && strstr(source, "nonlocal") != nullptr;
        src_begin_ = source;
        annotations_read_ = -1;
        src_end_ = source ? source + strlen(source) : nullptr;
        current_fn_name_ = nullptr;
        module_var_count_ = 0;

        lexer_.init(source, filename);
        lexer_.self_is_name = true;

        CompilerState script_state;
        script_state.parent = nullptr;
        script_state.function = new_func(gc_);
        script_state.emitter = Emitter(gc_);
        script_state.local_count = 0;
        script_state.scope_depth = 0;
        script_state.next_reg = 0;
        script_state.max_reg = 0;
        script_state.upvalue_count = 0;
        script_state.loop_depth = 0;
        script_state.is_method = false;
        script_state.eval_mode = true;
        script_state.had_eval_return = false;
        script_state.is_generator = false;
        script_state.global_count = 0;

        script_state.emitter.begin("<eval>", 0, filename);
        module_doc_read_ = false;
        state_ = &script_state;

        advance();

        /* EVAL_MODE: parse a single expression, put result in R[0], return it */
        /* Skip leading newlines */
        while (match(TOK_NEWLINE)) {}

        if (!check(TOK_EOF))
        {
            /* Reserve R[0] as the result register so sub-expressions don't stomp on it */
            state_->next_reg = 1;
            const int value = expression(0);
            if (value != 0)
                emit_move(0, value);

            /* Consume any trailing newline then expect EOF */
            while (match(TOK_NEWLINE)) {}
            if (!check(TOK_EOF))
            {
                /* Leftover tokens — this isn't a pure expression (e.g. "x = 1") */
                had_error_ = true;
            }
            else
            {
                state_->emitter.emit_abc(OP_RETURN, 0, 1, 0, previous_.line);
            }
        }
        else
        {
            state_->emitter.emit_abc(OP_RETURNNIL, 0, 1, 0, previous_.line);
        }

        check_operands();

        ObjFunc *script = state_->emitter.end(state_->max_reg);
        script->arity = 0;
        store_locvars(script);

        free_signatures();
        gc_resume(gc_);
        return had_error_ ? nullptr : script;
    }

    /* =========================================================
    ** Lexer interface
    ** ========================================================= */

    void Compiler::advance()
    {
        previous_ = current_;
        for (;;)
        {
            current_ = lexer_.next_token();
            if (current_.type != TOK_ERROR)
                break;
            error_at_current(current_.start);
        }
    }

    void Compiler::consume(TokenType type, const char *msg)
    {
        if (current_.type == type)
        {
            advance();
            return;
        }
        const bool closing = type == TOK_COLON || type == TOK_RPAREN || type == TOK_RBRACKET || type == TOK_RBRACE;
        error_at_current(closing && current_.type == TOK_EQ ? kNoAssignHere : msg);
    }

    bool Compiler::check(TokenType type) const
    {
        return current_.type == type;
    }

    bool Compiler::match(TokenType type)
    {
        if (!check(type))
            return false;
        advance();
        return true;
    }

    /* =========================================================
    ** Error reporting
    ** ========================================================= */

    Compiler::~Compiler()
    {
        free(class_registry_);
    }

    void Compiler::check_operands()
    {
        const int line = state_->emitter.overflow_line();
        if (line <= 0)
            return;
        char msg[160];
        const char *what = state_->emitter.overflow_what();
        if (strcmp(what, "constants") == 0)
            snprintf(msg, sizeof msg, "Function too large near line %d: more than %d constants; split it.", line,
                     kMaxConstants);
        else
            snprintf(msg, sizeof msg, "Function too large near line %d: %s does not fit its encoding; split it.", line,
                     what);
        error(msg);
    }

    void Compiler::error(const char *msg)
    {
        error_at(previous_, msg);
    }

    bool Compiler::class_has_method(const Token &name)
    {
        if (find_method_in_chain(current_class_.start, current_class_.length, name))
            return true;
        if (!class_vm_root_)
            return false;
        const Value key = val_obj((Obj *)token_string(name));
        for (ObjClass *c = class_vm_root_; c; c = c->parent)
        {
            bool found = false;
            if (c->methods)
                map_get(c->methods, key, &found);
            if (found)
                return true;
        }
        return false;
    }

    /* In a class body, a name the body already gave a value or a `def` comes before a local or a global of that name, as
    ** in Python; not inside a lambda, a method or a comprehension. The last value given to the name, or -1. */
    int Compiler::class_body_field(const Token &name)
    {
        if (state_ != class_body_state_ || class_names_hidden_)
            return -1;
        const ObjString *text = token_string(name);
        for (int i = class_field_default_count_ - 1; i >= 0; i--)
            if (class_field_table_[class_field_defaults_[i].field_index] == text)
                return i;
        return -1;
    }

    bool Compiler::class_body_method(const Token &name) const
    {
        if (state_ != class_body_state_ || class_names_hidden_)
            return false;
        for (int i = 0; i < sig_count_; i++)
        {
            const FuncSig &s = sigs_[i];
            if (s.owner && s.name > class_body_from_ && s.name < class_body_done_ &&
                name_eq(s.name, s.name_len, name.start, name.length) &&
                name_eq(s.owner, s.owner_len, current_class_.start, current_class_.length))
                return true;
        }
        return false;
    }

    void Compiler::error_field_hides_method(const Token &name)
    {
        char msg[320];
        snprintf(msg, sizeof msg, "AttributeError: '%.*s.%.*s' is a method; zenpy instance attributes cannot hide methods",
                 current_class_.length < 120 ? current_class_.length : 120, current_class_.start,
                 name.length < 120 ? name.length : 120, name.start);
        error_at(name, msg);
    }

    void Compiler::error_at_current(const char *msg)
    {
        error_at(current_, msg);
    }

    void Compiler::error_at(const Token &token, const char *msg)
    {
        if (panic_mode_ || abort_parse_)
            return;
        panic_mode_ = true;
        had_error_ = true;
        error_count_++;

        /* An error that lands on a word Python leaves free but zenpy gives a statement of its own (see
        ** Lexer::soft_keyword_here) is almost always that word used as a name: say so instead of only "Expected ...". */
        char kw_msg[640];
        if (token.type == TOK_MATCH || token.type == TOK_ENUM || token.type == TOK_CONST || token.type == TOK_USING ||
            token.type == TOK_RECORD)
        {
            snprintf(kw_msg, sizeof kw_msg, "%s ('%.*s' starts a statement of zenpy here: as a name, write it another way or pick another one)",
                     msg, token.length, token.start);
            msg = kw_msg;
        }

        /* Capture into POD buffer */
        if (err_count_ < kMaxErrorInfos) {
            err_info_[err_count_].line = token.line;
            err_info_[err_count_].offset = err_buf_used_;
            int avail = kErrorBufSize - err_buf_used_;
            if (avail > 1) {
                int n = snprintf(err_buf_ + err_buf_used_, avail, "%s", msg);
                if (n > 0 && n < avail)
                    err_buf_used_ += n + 1; /* include null terminator */
            }
            err_count_++;
        }

        if (!silent_)
        {
            /* Through zen_writeerr, as runtime errors go, so an embedder's
               console gets them; the File line is the runtime trace's, so
               one reader finds the place of either kind of error. */
            char text[768];
            int n;
            if (token.type == TOK_EOF)
                n = snprintf(text, sizeof(text), "[line %d] Error at end: %s\n", token.line, msg);
            else if (token.type != TOK_ERROR)
                n = snprintf(text, sizeof(text), "[line %d] Error at '%.*s': %s\n", token.line, token.length,
                             token.start, msg);
            else
                n = snprintf(text, sizeof(text), "[line %d] Error: %s\n", token.line, msg);
            if (n > 0)
                zen_writeerr(text, (size_t)(n < (int)sizeof(text) ? n : (int)sizeof(text) - 1));
            if (current_file_)
            {
                const char *fname = current_fn_name_ ? current_fn_name_ : "<module>";
                n = snprintf(text, sizeof(text), "  File \"%s\", line %d, in %s\n", current_file_, token.line, fname);
                if (n > 0)
                    zen_writeerr(text, (size_t)(n < (int)sizeof(text) ? n : (int)sizeof(text) - 1));
                /* The line itself, and where in it the compiler stopped */
                if (src_begin_ && token.start >= src_begin_ && token.start <= src_end_)
                {
                    const char *ls = token.start;
                    while (ls > src_begin_ && ls[-1] != '\n')
                        ls--;
                    const char *le = token.start;
                    while (le < src_end_ && *le != '\n' && *le != '\r')
                        le++;
                    const char *shown = ls;
                    while (shown < le && (*shown == ' ' || *shown == '\t'))
                        shown++;
                    const int shown_len = (int)(le - shown) < 300 ? (int)(le - shown) : 300;
                    const int col = (int)(token.start - shown);
                    if (col >= 0 && col <= shown_len)
                    {
                        n = snprintf(text, sizeof(text), "    %.*s\n    %*s^\n", shown_len, shown, col, "");
                        if (n > 0)
                            zen_writeerr(text, (size_t)(n < (int)sizeof(text) ? n : (int)sizeof(text) - 1));
                    }
                }
            }

            if (error_count_ >= kMaxCompileErrors)
            {
                n = snprintf(text, sizeof(text), "Too many compile errors (%d). Aborting parse.\n", error_count_);
                if (n > 0)
                    zen_writeerr(text, (size_t)n);
            }
        }

        /* Fail-fast: stop immediately on first compile error. */
        abort_parse_ = true;
    }

    /* =========================================================
    ** Register allocation
    **
    ** Simple bump allocator. Registers are freed in reverse order.
    ** max_reg tracks the high-water mark for the frame size.
    ** ========================================================= */

    int Compiler::alloc_reg()
    {
        int reg = state_->next_reg++;
        if (reg == typed_subscript_reg_)
            typed_subscript_reg_ = -1;
        if (reg == typed_call_reg_)
            typed_call_reg_ = -1;
        if (state_->next_reg > state_->max_reg)
            state_->max_reg = state_->next_reg;
        if (reg >= kMaxRegisters)
        {
            /* It is the function, not the token the parser stopped at, that has
            ** run out: say which one, where it starts and what to do. */
            char text[320];
            if (state_->fn_name)
                snprintf(text, sizeof(text),
                         "Too many registers needed in function '%.100s' (defined at line %d): "
                         "split the function or the literal.",
                         state_->fn_name, state_->start_line);
            else
                snprintf(text, sizeof(text),
                         "Too many registers needed at the top level of the file: "
                         "move the code into functions or split the literal.");
            error(text);
            return 0;
        }
        return reg;
    }

    void Compiler::free_reg(int reg)
    {
        /* Only free if it's the top register AND not a local */
        if (reg == state_->next_reg - 1)
        {
            /* Check it's not a declared local */
            for (int i = 0; i < state_->local_count; i++)
            {
                if (state_->locals[i].reg == reg)
                    return; /* don't free locals */
            }
            state_->next_reg--;
            if (reg == typed_subscript_reg_)
                typed_subscript_reg_ = -1;
        }
    }

    void Compiler::emit_move(int dst, int src)
    {
        if (dst != src)
            state_->emitter.emit_abc(OP_MOVE, dst, src, 0, previous_.line);
    }

    bool Compiler::is_local_reg(int reg) const
    {
        for (int i = 0; i < state_->local_count; i++)
            if (state_->locals[i].reg == reg)
                return true;
        return false;
    }

    /* The end of a block: its temporaries are dead, but a name first assigned inside it is a local of the
    ** whole function (Python has no block scope) and keeps its register, so never drop the top below one. */
    void Compiler::release_regs_to(int top)
    {
        for (int i = 0; i < state_->local_count; i++)
            if (state_->locals[i].reg >= top)
                top = state_->locals[i].reg + 1;
        state_->next_reg = top;
    }

    /* A name first assigned inside a loop, a try or a with is a local of the whole function, so it needs
    ** a register below what those constructs treat as theirs:
    ** - a loop runs again the instructions emitted before the local was declared; a register one of them
    **   wrote as a temporary would be overwritten on the next iteration;
    ** - an exception handler closes the upvalues from its close_reg up; a closure over a local above it
    **   would keep the value of the moment of the exception.
    ** So the outermost of them reserves, before its first instruction, a register for each name it
    ** assigns. */
    void Compiler::enter_reserve_region(bool is_try)
    {
        if (state_->reserve_depth++ == 0)
            reserve_region_locals(is_try);
    }

    void Compiler::leave_reserve_region()
    {
        if (--state_->reserve_depth == 0)
            state_->reserved_count = 0;
    }

    /* A local the read-ahead did not see goes above every register the loop has used: for that, max_reg
    ** counts from the entry of the loop while it is compiled.
    ** Call enter after loop_depth++, leave after loop_depth--. */
    void Compiler::enter_loop_regs()
    {
        if (state_->loop_depth == 1)
        {
            state_->max_reg_before_loop = state_->max_reg;
            state_->max_reg = state_->next_reg;
        }
        enter_reserve_region(false);
    }

    void Compiler::leave_loop_regs()
    {
        leave_reserve_region();
        if (state_->loop_depth == 0 && state_->max_reg < state_->max_reg_before_loop)
            state_->max_reg = state_->max_reg_before_loop;
    }

    void Compiler::skip_regs_used_in_loop()
    {
        if (state_->loop_depth > 0 && state_->next_reg < state_->max_reg)
            state_->next_reg = state_->max_reg;
    }

    static bool is_constant_arith(OpCode op) { return op >= OP_MULI && op <= OP_RSUBK; }

    bool Compiler::number_load(int start, int reg, Value *out) const
    {
        const Emitter &e = state_->emitter;
        if (e.current_offset() != start + 1 || is_local_reg(reg))
            return false;
        const Instruction ins = e.instruction_at(start);
        if ((int)ZEN_A(ins) != reg)
            return false;
        if (ZEN_OP(ins) == OP_LOADI)
            *out = val_int(ZEN_SBX(ins));
        else if (ZEN_OP(ins) == OP_LOADK)
            *out = e.constant_at(ZEN_BX(ins));
        else
            return false;
        return is_int(*out) || is_float(*out);
    }

    bool Compiler::constant_form(OpCode op, Value k, bool k_left, OpCode *form, int *operand)
    {
        const bool imm = is_int(k) && k.as.integer >= -128 && k.as.integer <= 127;
        const bool divisor_ok = is_int(k) ? k.as.integer != 0 && k.as.integer != -1 : k.as.number != 0.0;
        OpCode literal = OP_HALT, constant; /* OP_HALT: no form */
        switch (op)
        {
        case OP_ADD: case OP_ADD_AUG: constant = OP_ADDK; break;
        case OP_SUB: case OP_SUB_AUG: constant = k_left ? OP_RSUBK : OP_SUBK; break;
        case OP_MUL: case OP_MUL_AUG: constant = OP_MULK; literal = OP_MULI; break;
        case OP_MOD: case OP_MOD_AUG: constant = OP_MODK; literal = OP_MODI; if (k_left || !divisor_ok) return false; break;
        case OP_IDIV: case OP_IDIV_AUG: constant = OP_IDIVK; literal = OP_IDIVI; if (k_left || !divisor_ok) return false; break;
        case OP_DIV: case OP_DIV_AUG: constant = OP_DIVK; if (k_left || to_number(k) == 0.0) return false; break;
        default: return false;
        }
        if (imm && literal != OP_HALT)
        {
            *form = literal;
            *operand = (uint8_t)(int8_t)k.as.integer;
            return true;
        }
        const int index = state_->emitter.add_constant(k);
        if (index >= kFarConstantSlot)
            return false;
        *form = constant;
        *operand = index;
        return true;
    }

    void Compiler::emit_constant_arith(OpCode form, int operand, OpCode op, int dst, int x, int s, bool k_left, int line)
    {
        state_->emitter.emit_abc(form, dst, x, operand, line);
        state_->emitter.emit((uint32_t)ZEN_ENCODE(op, dst, k_left ? s : x, k_left ? x : s), line);
    }

    void Compiler::emit_arith(OpCode op, int dst, int x, int rhs, int rhs_start, int line)
    {
        Value k;
        OpCode form;
        int operand;
        if (x != rhs && number_load(rhs_start, rhs, &k) && constant_form(op, k, false, &form, &operand))
        {
            state_->emitter.shrink_to(rhs_start);
            emit_constant_arith(form, operand, op, dst, x, rhs, false, line);
        }
        else
            state_->emitter.emit_abc(op, dst, x, rhs, line);
    }

    bool Compiler::retarget_last_producer(int rhs_start, int jumps_before, int src, int dst)
    {
        if (src == dst)
            return true;
        Emitter &e = state_->emitter;
        int off = e.current_offset() - 1;
        if (off < rhs_start)
            return false; /* the RHS emitted nothing (a bare local) */
        const bool pair = off > rhs_start && e.last_op_start() == off - 1 &&
                          is_constant_arith((OpCode)ZEN_OP(e.instruction_at(off - 1)));
        if (e.last_op_start() != off && !pair)
            return false; /* last instruction is multi-word: its tail is data */
        if (e.jump_count() != jumps_before)
            return false; /* control flow inside the RHS */
        if (is_local_reg(src))
            return false; /* the value lives in a variable, not a temporary */
        Instruction ins = e.instruction_at(off);
        if (ZEN_A(ins) != src)
            return false;
        switch (ZEN_OP(ins))
        {
        /* Every one of these reads its operands, then stores R[A] once. */
        case OP_MOVE: case OP_LOADK: case OP_LOADI: case OP_LOADBOOL: case OP_LOADNIL:
        case OP_GETGLOBAL: case OP_GETUPVAL:
        case OP_ADD: case OP_SUB: case OP_MUL: case OP_DIV: case OP_IDIV: case OP_MOD: case OP_POW:
        case OP_ADDI: case OP_SUBI: case OP_NEG:
        case OP_BAND: case OP_BOR: case OP_BXOR: case OP_BNOT: case OP_SHL: case OP_SHR:
        case OP_EQ: case OP_LT: case OP_LE: case OP_LT_OBJ: case OP_LE_OBJ: case OP_NOT:
        case OP_GETFIELD_IDX: case OP_GETINDEX: case OP_BUILDSTR: case OP_LEN:
            break;
        default:
            return false;
        }
        e.patch_a_at(off, dst);
        if (pair)
            e.patch_a_at(off - 1, dst);
        last_cmp_.valid = false; /* its boolean no longer lives in `src` */
        if (typed_subscript_reg_ == src)
            typed_subscript_reg_ = -1;
        if (typed_call_reg_ == src)
            typed_call_reg_ = -1;
        return true;
    }

    int Compiler::cond_false_jump(int reg, bool &fused)
    {
        Emitter &e = state_->emitter;
        int off = e.current_offset() - 1;
        /* A pending literal comparison (`x != 0`, `x == None`) is emitted
        ** as EQ+NOT too; emit_cond_jump() has the better (immediate) form. */
        const bool literal_cmp_pending = last_cmp_.valid && last_cmp_.end_offset == e.current_offset() &&
                                         last_cmp_.reg == reg;
        if (off >= 0 && e.last_op_start() == off && !is_local_reg(reg) && !literal_cmp_pending &&
            cmp_chain_end_ != e.current_offset())
        {
            Instruction ins = e.instruction_at(off);
            if (ZEN_OP(ins) == OP_NOT && ZEN_A(ins) == reg)
            {
                /* `if not xs[i]:` — the operand was computed into its own
                ** temporary just above `reg` (or is reg itself) and
                ** nothing ran since. */
                int operand = ZEN_B(ins);
                int line = e.line_at(off);
                e.shrink_to(off);
                last_cmp_.valid = false;
                /* `a != b` is EQ + NOT with both on the same register — that
                ** shape only comes from comparison(), which emits the EQ as
                ** the single word right before (so off-1 is a real head
                ** word, not the data word of something longer). Fuse. */
                int off2 = off - 1;
                if (off2 >= 0 && operand == reg && !is_local_reg(operand))
                {
                    Instruction cmp = e.instruction_at(off2);
                    if (ZEN_OP(cmp) == OP_EQ && ZEN_A(cmp) == operand)
                    {
                        int b = ZEN_B(cmp), c = ZEN_C(cmp);
                        int cline = e.line_at(off2);
                        e.shrink_to(off2);
                        fused = true;
                        free_reg(reg);
                        return e.emit_cmpi_jmpifnot(OP_NEJMPIFNOT, b, c, cline);
                    }
                }
                fused = false;
                free_reg(reg);
                return e.emit_jump(OP_JMPIF, operand, line);
            }
        }
        int j = emit_cond_jump(reg, fused);
        free_reg(reg);
        return j;
    }

    /* A two-link chain (`0 <= x < w`) that was the whole operand: each compare becomes its own
    ** compare-and-branch to the false target, instead of two booleans and a jump. The first compare and
    ** its JMPIFNOT are two words, as is the fused form: rewritten in place. */
    bool Compiler::is_imported_global(int gidx) const
    {
        for (int i = 0; i < imported_global_count_; i++)
            if (imported_globals_[i] == gidx)
                return true;
        return false;
    }

    bool Compiler::chain_cond_jumps(int reg, CondJump *jumps, int &n)
    {
        Emitter &e = state_->emitter;
        if (!cmp_chain_.valid || cmp_chain_.reg != reg || cmp_chain_.end != e.current_offset() ||
            is_local_reg(reg) || n + 2 > kMaxCondJumps)
            return false;
        cmp_chain_.valid = false;
        const int first = cmp_chain_.first;
        const int last = e.current_offset() - 1;
        if (first < 0 || last <= first + 1 || e.last_op_start() != last)
            return false;
        const Instruction c1 = e.instruction_at(first);
        const Instruction jmp = e.instruction_at(first + 1);
        const Instruction c2 = e.instruction_at(last);
        const bool greater1 = is_greater_opcode((OpCode)ZEN_OP(c1)), greater2 = is_greater_opcode((OpCode)ZEN_OP(c2));
        const OpCode o1 = order_opcode((OpCode)ZEN_OP(c1));
        const OpCode o2 = order_opcode((OpCode)ZEN_OP(c2));
        if ((o1 != OP_LT && o1 != OP_LE && o1 != OP_EQ) || (o2 != OP_LT && o2 != OP_LE && o2 != OP_EQ) ||
            ZEN_A(c1) != reg || ZEN_A(c2) != reg || ZEN_OP(jmp) != OP_JMPIFNOT || ZEN_A(jmp) != reg)
            return false;
        const OpCode f1 = o1 == OP_EQ ? OP_EQJMPIFNOT : o1 == OP_LE ? OP_LEJMPIFNOT : OP_LTJMPIFNOT;
        e.rewrite_word_at(first, ZEN_ENCODE(f1, greater1 ? 1 : 0, ZEN_B(c1), ZEN_C(c1)));
        e.rewrite_word_at(first + 1, ZEN_ENCODE_SBX(OP_JMP, 0, 0));
        const int line2 = e.line_at(last);
        e.shrink_to(last);
        int second;
        if (o2 == OP_EQ)
            second = e.emit_cmpi_jmpifnot(OP_EQJMPIFNOT, ZEN_B(c2), ZEN_C(c2), line2);
        else
            second = o2 == OP_LE ? e.emit_le_jmpifnot(ZEN_B(c2), ZEN_C(c2), line2, greater2)
                                 : e.emit_lt_jmpifnot(ZEN_B(c2), ZEN_C(c2), line2, greater2);
        jumps[n].offset = first + 1;
        jumps[n].fused = true;
        n++;
        jumps[n].offset = second;
        jumps[n].fused = true;
        n++;
        free_reg(reg);
        return true;
    }

    int Compiler::condition(CondJump *jumps, int &n)
    {
        n = 0;
        int reg = parse_precedence(PREC_AND + 1, -1);
        if (had_error_)
            return reg;
        if (!check(TOK_AND) && !check(TOK_OR))
        {
            /* Plain condition. A ternary is the only operator that binds
            ** looser than `and`/`or` and can still follow. */
            if (check(TOK_IF) && current_.line == previous_.line)
            {
                advance();
                reg = infix_rule(previous_, reg, -1, nullptr); /* no snapshot on this path */
            }
            else if (chain_cond_jumps(reg, jumps, n))
                return -1;
            return reg;
        }

        int true_jumps[kMaxCondJumps];
        int n_true = 0;
        while (true)
        {
            if (n >= kMaxCondJumps || n_true >= kMaxCondJumps)
            {
                error("Condition has too many and/or operands.");
                return -1;
            }
            if (!chain_cond_jumps(reg, jumps, n))
            {
                bool fused = false;
                jumps[n].offset = cond_false_jump(reg, fused);
                jumps[n].fused = fused;
                n++;
            }
            if (match(TOK_AND))
            {
                reg = parse_precedence(PREC_AND + 1, -1);
                if (had_error_)
                    return -1;
                continue;
            }
            if (match(TOK_OR))
            {
                /* The and-chain so far held: straight to the body. Its
                ** false jumps land on the next operand instead. */
                true_jumps[n_true++] = state_->emitter.emit_jump(OP_JMP, 0, previous_.line);
                patch_cond_jumps(jumps, n);
                n = 0;
                reg = parse_precedence(PREC_AND + 1, -1);
                if (had_error_)
                    return -1;
                continue;
            }
            break;
        }
        if (check(TOK_IF) && current_.line == previous_.line)
            error("A conditional expression cannot follow an and/or chain in a condition; parenthesize it.");
        for (int i = 0; i < n_true; i++)
            state_->emitter.patch_jump(true_jumps[i]);
        return -1;
    }

    void Compiler::patch_cond_jumps(const CondJump *jumps, int n)
    {
        for (int i = 0; i < n; i++)
            patch_cond_jump(jumps[i].offset, jumps[i].fused);
    }

    int Compiler::emit_cond_jump(int cond, bool &fused)
    {
        Emitter &e = state_->emitter;
        fused = false;

        /* `x < 2`, `x >= 0`, `x == None`, `x is None` (and negations) as a
        ** branch condition: drop the literal load and the boolean, branch
        ** on the operand and the literal directly. */
        if (last_cmp_.valid && last_cmp_.end_offset == e.current_offset() &&
            last_cmp_.reg == cond && !is_local_reg(cond) && !is_local_reg(last_cmp_.rhs) &&
            last_cmp_.lhs != last_cmp_.rhs && last_cmp_.lhs != cond)
        {
            LastCmp c = last_cmp_;
            last_cmp_.valid = false;
            int line = e.line_at(c.load_offset);
            if (c.imm_kind == 1)
            {
                OpCode op = OP_LTIJMPIFNOT;
                bool ok = true;
                switch (c.op)
                {
                case TOK_LT:   op = OP_LTIJMPIFNOT; break;
                case TOK_LTEQ: op = OP_LEIJMPIFNOT; break;
                case TOK_GT:   op = OP_GTIJMPIFNOT; break;
                case TOK_GTEQ: op = OP_GEIJMPIFNOT; break;
                case TOK_EQEQ: op = OP_EQIJMPIFNOT; break;
                case TOK_BANGEQ: op = OP_NEIJMPIFNOT; break;
                default: ok = false; break;
                }
                if (ok)
                {
                    e.shrink_to(c.load_offset);
                    fused = true;
                    return e.emit_cmpi_jmpifnot(op, c.lhs, c.imm, line);
                }
            }
            else if (c.imm_kind == 3)
            {
                OpCode op = OP_LTKJMPIFNOT;
                bool ok = true;
                switch (c.op)
                {
                case TOK_LT:   op = OP_LTKJMPIFNOT; break;
                case TOK_LTEQ: op = OP_LEKJMPIFNOT; break;
                case TOK_GT:   op = OP_GTKJMPIFNOT; break;
                case TOK_GTEQ: op = OP_GEKJMPIFNOT; break;
                default: ok = false; break;
                }
                if (ok)
                {
                    e.shrink_to(c.load_offset);
                    fused = true;
                    return e.emit_cmpi_jmpifnot(op, c.lhs, c.imm, line);
                }
            }
            else if (c.imm_kind == 2)
            {
                OpCode op = OP_JMPIFNEQNIL;
                bool ok = true;
                switch (c.op)
                {
                case TOK_EQEQ:   op = OP_JMPIFNEQNIL; break; /* `if x == None:` skips when x is not None */
                case TOK_BANGEQ: op = OP_JMPIFEQNIL;  break;
                case TOK_IS:     op = c.negated ? OP_JMPIFNIL : OP_JMPIFNOTNIL; break;
                default: ok = false; break;
                }
                if (ok)
                {
                    e.shrink_to(c.load_offset);
                    return e.emit_jump(op, c.lhs, line);
                }
            }
        }
        last_cmp_.valid = false;

        int off = e.current_offset() - 1;
        if (off >= 0 && e.last_op_start() == off)
        {
            Instruction cmp = e.instruction_at(off);
            const bool greater = is_greater_opcode((OpCode)ZEN_OP(cmp));
            OpCode cop = order_opcode((OpCode)ZEN_OP(cmp));
            if (ZEN_A(cmp) == cond && (cop == OP_LT || cop == OP_LE || cop == OP_EQ) &&
                !is_local_reg(cond) && cmp_chain_end_ != e.current_offset())
            {
                /* The comparison's boolean was only ever going to be
                ** branched on: drop it for the fused compare-and-jump,
                ** whose handler keeps string and overloaded-operator
                ** semantics. */
                int b = ZEN_B(cmp), c = ZEN_C(cmp);
                int line = e.line_at(off);
                e.shrink_to(off);
                fused = true;
                if (cop == OP_EQ)
                    return e.emit_cmpi_jmpifnot(OP_EQJMPIFNOT, b, c, line);
                return cop == OP_LE ? e.emit_le_jmpifnot(b, c, line, greater) : e.emit_lt_jmpifnot(b, c, line, greater);
            }
        }
        return e.emit_jump(OP_JMPIFNOT, cond, previous_.line);
    }

    void Compiler::patch_cond_jump(int offset, bool fused)
    {
        if (fused)
            state_->emitter.patch_fused_jump(offset);
        else
            state_->emitter.patch_jump(offset);
    }

    /* =========================================================
    ** Scope management
    ** ========================================================= */

    void Compiler::begin_scope()
    {
        state_->scope_depth++;
    }

    void Compiler::end_scope()
    {
        state_->scope_depth--;

        /* Close locals that go out of scope */
        while (state_->local_count > 0 &&
               state_->locals[state_->local_count - 1].depth > state_->scope_depth)
        {
            Local &local = state_->locals[state_->local_count - 1];
            if (local.captured)
            {
                state_->emitter.emit_abc(OP_CLOSE, local.reg, 0, 0, previous_.line);
            }
            if (local.record >= 0)
                state_->locvar_records[local.record].end_pc = state_->emitter.current_offset();
            state_->local_count--;
            /* Free the register */
            if (local.reg == state_->next_reg - 1)
                state_->next_reg--;
        }

        /* A name first assigned in the block is a local of the function and stays; the block's own locals
        ** declared before it must still go, or their names would hide the function's. */
        int kept = 0;
        for (int i = 0; i < state_->local_count; i++)
        {
            const Local &local = state_->locals[i];
            if (local.depth > state_->scope_depth && !local.captured)
            {
                if (local.record >= 0)
                    state_->locvar_records[local.record].end_pc = state_->emitter.current_offset();
                continue;
            }
            if (kept != i)
                state_->locals[kept] = local;
            kept++;
        }
        state_->local_count = kept;
    }

    /* Emit OP_CLOSE for the lowest captured local register (before return/move) */
    void Compiler::close_captured_locals()
    {
        /* One OP_CLOSE at the lowest captured register closes all above it. The
        ** locals are not in register order: a loop reserves registers ahead. */
        int lowest = -1;
        for (int i = 0; i < state_->local_count; i++)
            if (state_->locals[i].captured && (lowest < 0 || state_->locals[i].reg < lowest))
                lowest = state_->locals[i].reg;
        if (lowest >= 0)
            state_->emitter.emit_abc(OP_CLOSE, lowest, 0, 0, previous_.line);
    }

    /* =========================================================
    ** Local variable management
    ** ========================================================= */

    int Compiler::declare_local(const Token &name)
    {
        /* Check for redeclaration in same scope */
        for (int i = state_->local_count - 1; i >= 0; i--)
        {
            Local &local = state_->locals[i];
            if (local.depth < state_->scope_depth)
                break;
            if (identifiers_equal(local.name, name))
            {
                error("Variable already declared in this scope.");
                return -1;
            }
        }
        return add_local(name);
    }

    int Compiler::add_function_local(const Token &name)
    {
        int kept = -1;
        for (int i = 0; i < state_->reserved_count && kept < 0; i++)
            if (identifiers_equal(state_->reserved[i].name, name))
                kept = state_->reserved[i].reg;
        if (kept < 0)
            skip_regs_used_in_loop();
        const int reg = add_local(name, kept);
        if (reg >= 0)
            state_->locals[state_->local_count - 1].depth = 1;
        return reg;
    }

    void Compiler::store_locvars(ObjFunc *fn)
    {
        const int count = state_->locvar_record_count;
        if (count > 0)
        {
            fn->locvars = (LocVar *)zen_alloc(gc_, sizeof(LocVar) * count);
            for (int i = 0; i < count; i++)
                fn->locvars[i].name = nullptr;
            fn->locvar_count = count;
            for (int i = 0; i < count; i++)
            {
                const LocVarRecord &record = state_->locvar_records[i];
                LocVar &var = fn->locvars[i];
                var.reg = record.reg;
                var.start_pc = record.start_pc < fn->code_count ? record.start_pc : fn->code_count;
                var.end_pc = record.end_pc < 0 || record.end_pc > fn->code_count ? fn->code_count : record.end_pc;
                var.name = token_string(record.name);
            }
        }
        if (state_->locvar_records)
            zen_free(gc_, state_->locvar_records, sizeof(LocVarRecord) * state_->locvar_record_capacity);
        state_->locvar_records = nullptr;
        state_->locvar_record_count = 0;
        state_->locvar_record_capacity = 0;

        if (state_->handler_count > 0)
        {
            fn->handlers = (ExcHandler *)zen_alloc(gc_, sizeof(ExcHandler) * (size_t)state_->handler_count);
            fn->handler_count = state_->handler_count;
            for (int i = 0; i < state_->handler_count; i++)
            {
                const CompilerState::HandlerRec &h = state_->handlers[i];
                fn->handlers[i] = ExcHandler{h.start, h.end, h.target, h.exc_reg, h.close_reg};
            }
        }
        if (state_->handlers)
            zen_free(gc_, state_->handlers, sizeof(CompilerState::HandlerRec) * state_->handler_capacity);
        state_->handlers = nullptr;
        state_->handler_count = 0;
        state_->handler_capacity = 0;
    }

    /* A name this function binds itself (a local, an import) is its own: what it read under that name
    ** before the binding (a target the parser first tried as an expression, a read before the assignment)
    ** was never something an enclosing function should be told about. */
    void Compiler::forget_free_refs(const Token &name)
    {
        if (name.length <= 48 && state_->own_count < CompilerState::kMaxOwnNames)
        {
            memcpy(state_->own_name[state_->own_count], name.start, (size_t)name.length);
            state_->own_len[state_->own_count++] = name.length;
        }
        for (CompilerState *anc = state_->parent; anc && anc->parent; anc = anc->parent)
        {
            int kept = 0;
            for (int k = 0; k < anc->free_ref_count; k++)
            {
                const CompilerState::FreeRef &fr = anc->free_refs[k];
                if (fr.origin == state_ && fr.name_len == name.length &&
                    memcmp(fr.name, name.start, (size_t)name.length) == 0)
                    continue;
                if (kept != k)
                {
                    anc->free_refs[kept] = anc->free_refs[k];
                    anc->free_ref_off[kept] = anc->free_ref_off[k];
                }
                kept++;
            }
            anc->free_ref_count = kept;
        }
    }

    int Compiler::add_local(const Token &name, int reg, bool of_comprehension)
    {
        if (state_->local_count >= kMaxLocals)
        {
            error("Too many local variables.");
            return -1;
        }
        forget_free_refs(name);
        for (int k = 0; k < state_->free_ref_count && !of_comprehension; k++) /* no other function sees that one */
        {
            const CompilerState::FreeRef &fr = state_->free_refs[k];
            if (fr.name_len != name.length || memcmp(fr.name, name.start, (size_t)name.length) != 0)
                continue;
            char text[320];
            snprintf(text, sizeof(text),
                     "'%.*s' is read by the nested function '%s' (line %d) before this function defines it, so that "
                     "function would use a global, not this variable (Python reads it when the nested function "
                     "runs): define '%.*s' before the nested function",
                     (int)name.length, name.start, fr.fn, fr.line, (int)name.length, name.start);
            error_at(name, text);
            break;
        }
        if (reg < 0)
            reg = alloc_reg();
        Local &local = state_->locals[state_->local_count++];
        if (state_->locvar_record_count == state_->locvar_record_capacity)
        {
            const int capacity = state_->locvar_record_capacity ? state_->locvar_record_capacity * 2 : 16;
            state_->locvar_records = (LocVarRecord *)zen_realloc(gc_, state_->locvar_records,
                                                                 sizeof(LocVarRecord) * state_->locvar_record_capacity,
                                                                 sizeof(LocVarRecord) * capacity);
            state_->locvar_record_capacity = capacity;
        }
        local.record = state_->locvar_record_count;
        state_->locvar_records[state_->locvar_record_count++] =
            LocVarRecord{name, reg, state_->emitter.current_offset(), -1};
        local.name = name;
        local.depth = state_->scope_depth;
        local.reg = reg;
        local.captured = false;
        local.is_const = false;
        local.late = local.unset = false;
        local.has_type_hint = false;
        local.has_array_element_type = false;
        local.type_inferred = false;
        local.type_exact = false;
        return reg;
    }

    void Compiler::start_local(int local)
    {
        const int record = state_->locals[local].record;
        if (record >= 0)
            state_->locvar_records[record].start_pc = state_->emitter.current_offset();
    }

    /* =========================================================
    ** Class field table — compile-time O(1) field index lookup
    ** ========================================================= */

    int Compiler::lookup_class_field(ObjString *name) const
    {
        for (int i = 0; i < class_field_count_; i++)
            if (class_field_table_[i] == name) return i;
        return -1;
    }

    int Compiler::add_class_field(ObjString *name)
    {
        int idx = lookup_class_field(name);
        if (idx >= 0) return idx;
        if (class_field_count_ >= kMaxClassFields) return -1;
        class_field_table_[class_field_count_] = name;
        class_field_class_state_[class_field_count_] = 0;
        return class_field_count_++;
    }

    int64_t Compiler::int_literal(const Token &t, bool negate)
    {
        uint64_t mag;
        if (!token_int_magnitude(t, &mag) || mag > (uint64_t)INT64_MAX + (negate ? 1 : 0))
        {
            error_at(t, "Integer literal too large: zenpy ints are 64-bit.");
            return 0;
        }
        return negate ? (int64_t)(0 - mag) : (int64_t)mag;
    }

    bool Compiler::class_field_literal(int &out_const_index)
    {
        bool negate = false;
        if (match(TOK_MINUS))
            negate = true;

        if (match(TOK_INT))
        {
            const int64_t v = int_literal(previous_, negate);
            out_const_index = state_->emitter.add_constant(val_int(v));
            return true;
        }
        if (match(TOK_FLOAT))
        {
            double v = token_float_value(previous_);
            out_const_index = state_->emitter.add_constant(val_float(negate ? -v : v));
            return true;
        }
        if (negate)
            return false; /* "-" followed by something that is not a number */

        if (match(TOK_STRING))
        {
            out_const_index = string_token_constant(previous_);
            return true;
        }
        if (match(TOK_TRUE))
        {
            out_const_index = state_->emitter.add_constant(val_bool(true));
            return true;
        }
        if (match(TOK_FALSE))
        {
            out_const_index = state_->emitter.add_constant(val_bool(false));
            return true;
        }
        if (match(TOK_NONE))
        {
            out_const_index = state_->emitter.add_constant(val_nil());
            return true;
        }
        return false;
    }

    /* Returns true when `reg` holds a known instance of the current class.
    ** Always true for self (reg 0 in any method). */
    bool Compiler::is_current_class_instance(int reg) const
    {
        /* Only `self` earns the unchecked direct index: it is an instance
        ** of this class (or a subclass, whose layout extends it) by
        ** construction. An annotated local or parameter of this class is
        ** a promise, not a fact — it takes the checked form instead. */
        if (!state_->is_method || !in_class_ || state_->receiver_not_self) return false;
        return reg == 0;
    }

    /* Save current class field table to the registry. Called after class_declaration(). */
    void Compiler::save_class_fields(Token class_name)
    {
        if (class_registry_count_ == class_registry_capacity_)
        {
            const int capacity = class_registry_capacity_ ? class_registry_capacity_ * 2 : 8;
            void *grown = realloc(class_registry_, (size_t)capacity * sizeof(ClassFieldRegistry));
            if (!grown)
                return;
            class_registry_ = (ClassFieldRegistry *)grown;
            class_registry_capacity_ = capacity;
        }
        ClassFieldRegistry &reg = class_registry_[class_registry_count_++];
        reg.name = class_name;
        reg.count = class_field_count_;
        reg.open = class_layout_open_;
        reg.vm_root = class_vm_root_;
        for (int i = 0; i < class_field_count_; i++)
        {
            reg.fields[i] = class_field_table_[i];
            reg.field_class[i] = class_field_class_[i];
            reg.field_class_state[i] = class_field_class_state_[i];
        }
    }

    /* `from m import Base`: whatever class has that name now is not the one the code will see. */
    void Compiler::note_imported_class(Token name)
    {
        const int count = class_field_count_;
        const bool open = class_layout_open_;
        class_field_count_ = 0;
        class_layout_open_ = true;
        save_class_fields(name);
        class_field_count_ = count;
        class_layout_open_ = open;
    }

    /* Look up a previously-compiled class's fields and initialise the
    ** class_field_table_ from them.  Returns true if parent was found. */
    bool Compiler::inherit_class_fields(Token parent_name)
    {
        for (int i = class_registry_count_ - 1; i >= 0; i--) /* the last binding of the name */
        {
            if (identifiers_equal(class_registry_[i].name, parent_name))
            {
                if (class_registry_[i].open)
                    return false;
                class_vm_root_ = class_registry_[i].vm_root;
                int cnt = class_registry_[i].count;
                class_field_count_ = cnt;
                for (int j = 0; j < cnt; j++)
                {
                    class_field_table_[j] = class_registry_[i].fields[j];
                    class_field_class_[j] = class_registry_[i].field_class[j];
                    class_field_class_state_[j] = class_registry_[i].field_class_state[j];
                }
                return true;
            }
        }

        /* Fallback: parent may be a C++ class defined via ClassBuilder.
        ** Look it up in the VM globals and copy its field_names. */
        if (vm_)
        {
            char buf[256];
            int len = parent_name.length < (int)sizeof(buf) - 1
                          ? parent_name.length
                          : (int)sizeof(buf) - 1;
            memcpy(buf, parent_name.start, len);
            buf[len] = '\0';
            int idx = find_global_slot(buf, len);
            if (idx >= 0 && is_class(vm_->get_global(idx)))
            {
                ObjClass *pcls = as_class(vm_->get_global(idx));
                /* the fields added at run time are reached by name: not part of the layout a subclass shares */
                int cnt = pcls->num_fields < pcls->first_dynamic_field ? pcls->num_fields : pcls->first_dynamic_field;
                if (cnt > kMaxClassFields)
                    return false; /* the class takes the parent's slots when it is made */
                class_vm_root_ = pcls;
                class_field_count_ = cnt;
                for (int j = 0; j < cnt; j++)
                {
                    class_field_table_[j] = pcls->field_names[j];
                    class_field_class_state_[j] = 0;
                }
                return true;
            }
        }

        return false;
    }

    /* =========================================================
    ** Name resolution — the heart of compile-time work.
    **
    ** Searches: locals → upvalues → globals
    ** Returns the register (or emits load instruction).
    ** ========================================================= */

    int Compiler::resolve_local(CompilerState *state, const Token &name)
    {
        for (int i = state->local_count - 1; i >= 0; i--)
        {
            if (identifiers_equal(state->locals[i].name, name))
                return state->locals[i].reg;
        }
        return -1;
    }

    int Compiler::resolve_upvalue(CompilerState *state, const Token &name)
    {
        if (!state->parent)
            return -1;

        /* Check parent's locals */
        int local = resolve_local(state->parent, name);
        if (local != -1)
        {
            /* resolve_local() returns the REGISTER; find the local that
            ** owns it (indices and registers diverge once temporaries sit
            ** between locals). A closure may rebind it at any time, so a
            ** class inferred from an assignment is no longer a fact. */
            for (int i = state->parent->local_count - 1; i >= 0; i--)
            {
                Local &cap = state->parent->locals[i];
                if (cap.reg != local)
                    continue;
                cap.captured = true;
                if (cap.type_inferred)
                {
                    cap.has_type_hint = false;
                    cap.type_inferred = false;
                    cap.type_exact = false;
                }
                break;
            }
            return add_upvalue(state, local, true);
        }

        /* Check parent's upvalues (recursive) */
        int upvalue = resolve_upvalue(state->parent, name);
        if (upvalue != -1)
            return add_upvalue(state, upvalue, false);

        return -1;
    }

    /* The variable behind an upvalue is one declare_late_locals() declared. */
    bool Compiler::upvalue_is_late(const CompilerState *state, int upval) const
    {
        while (state->parent && !state->upvalues[upval].is_local)
        {
            upval = state->upvalues[upval].index;
            state = state->parent;
        }
        if (!state->parent)
            return false;
        const CompilerState *owner = state->parent;
        for (int i = 0; i < owner->local_count; i++)
            if (owner->locals[i].reg == state->upvalues[upval].index)
                return owner->locals[i].late;
        return false;
    }

    /* Raises when R[reg] has no value yet: only for the variables of declare_late_locals(). */
    void Compiler::need_value(int reg, const Token &name, int kind)
    {
        const int text = alloc_reg();
        state_->emitter.emit_abx(OP_LOADK, text, state_->emitter.add_string_constant(name.start, name.length), name.line);
        state_->emitter.emit_abc(OP_COLD, reg, text, kind, name.line);
        free_reg(text);
    }

    /* An assignment to the local in reg was compiled: from here on a read of it is not tested. */
    void Compiler::has_value(int reg)
    {
        for (int i = 0; i < state_->local_count && has_nested_; i++)
            if (state_->locals[i].reg == reg)
                state_->locals[i].unset = false;
    }

    int Compiler::add_upvalue(CompilerState *state, int index, bool is_local)
    {
        /* Check if already captured */
        for (int i = 0; i < state->upvalue_count; i++)
        {
            if (state->upvalues[i].index == index && state->upvalues[i].is_local == is_local)
                return i;
        }
        if (state->upvalue_count >= kMaxUpvalues)
        {
            error("Too many upvalues in function.");
            return 0;
        }
        state->upvalues[state->upvalue_count].index = index;
        state->upvalues[state->upvalue_count].is_local = is_local;
        return state->upvalue_count++;
    }

    bool Compiler::sandbox_refuses(const Token &name) const
    {
        static const char *const removed[] = {"open", "input", "gc_pause", "gc_resume", "gc_tune", "collect", "eval"};
        for (const char *r : removed)
            if (name.length == (int)strlen(r) && memcmp(name.start, r, name.length) == 0)
                return true;
        return name.length > 4 && memcmp(name.start, "__", 2) == 0 &&
               memcmp(name.start + name.length - 2, "__", 2) == 0 &&
               !(name.length == 8 && memcmp(name.start, "__name__", 8) == 0);
    }

    bool Compiler::match_name_assign(const Token &name, AssignLevel can_assign, bool &walrus)
    {
        walrus = name.type != TOK_SELF && check(TOK_WALRUS);
        if (!walrus && !(can_assign && check(TOK_EQ)))
            return false;
        advance();
        return true;
    }

    /* `n += 1` in a function that neither has a local `n` nor declares it `global`/`nonlocal`: Python makes `n` a local
    ** without a value, and the statement raises when it runs. (Unless the loop or try around assigns it further down.) */
    void Compiler::augment_unbound(const Token &name)
    {
        bool assigned_below = false;
        for (int i = 0; i < state_->reserved_count; i++)
            assigned_below = assigned_below || identifiers_equal(state_->reserved[i].name, name);
        declare_function_local(name);
        if (assigned_below)
            return;
        const int text = alloc_reg();
        state_->emitter.emit_abx(OP_LOADK, text, state_->emitter.add_string_constant(name.start, name.length), name.line);
        state_->emitter.emit_abc(OP_COLD, 0, text, COLD_UNBOUND, name.line);
        free_reg(text);
    }

    /* The local in reg may get another value in what is left of the statement: `b + (b := 2)`, or `b + f()` where f says
    ** `nonlocal b`. Its reader then takes a copy, Python evaluates from left to right. */
    bool Compiler::local_changes_ahead(int reg, const Token &name)
    {
        bool shared = false;
        for (int i = 0; i < state_->local_count && has_nonlocal_; i++)
            shared = shared || (state_->locals[i].reg == reg && state_->locals[i].captured);
        if (!(has_walrus_ || shared))
            return false;
        const LexerState at = lexer_.save_state();
        bool changes = false;
        Token prev = previous_;
        for (Token t = current_; !changes && t.type != TOK_NEWLINE && t.type != TOK_SEMICOLON && t.type != TOK_EOF &&
                                 t.type != TOK_ERROR; prev = t, t = lexer_.next_token())
            changes = (t.type == TOK_WALRUS && identifiers_equal(prev, name)) ||
                      (shared && t.type == TOK_LPAREN &&
                       (prev.type == TOK_IDENTIFIER || prev.type == TOK_RPAREN || prev.type == TOK_RBRACKET));
        lexer_.restore_state(at);
        return changes;
    }

    int Compiler::named_variable(const Token &name, int dest, AssignLevel can_assign)
    {
        bool walrus = false;
        if (module_doc_read_ && name.length == 7 && memcmp(name.start, "__doc__", 7) == 0)
        {
            if (!check(TOK_EQ))
            {
                const int r = dest >= 0 ? dest : alloc_reg();
                if (module_doc_.length)
                    state_->emitter.emit_abx(OP_LOADK, r, string_token_constant(module_doc_), name.line);
                else
                    state_->emitter.emit_abc(OP_LOADNIL, r, 0, 0, name.line);
                return r;
            }
            module_doc_read_ = false;
        }
        if (state_ == class_body_state_ && name.type == TOK_IDENTIFIER && !check(TOK_WALRUS))
        {
            const int field = class_body_field(name);
            if (field >= 0)
            {
                const ClassFieldDefault &def = class_field_defaults_[field];
                const int r = dest >= 0 ? dest : alloc_reg();
                if (def.reg >= 0)
                    emit_move(r, def.reg);
                else
                    state_->emitter.emit_abx(OP_LOADK, r, def.const_index, name.line);
                return r;
            }
            if (class_body_method(name))
            {
                const int r = dest >= 0 ? dest : alloc_reg();
                const int name_ki = state_->emitter.add_string_constant(name.start, name.length);
                const int operand = name_operand(name_ki, name.line);
                state_->emitter.emit_abc(OP_GETFIELD, r, class_body_reg_, operand, name.line);
                return r;
            }
        }
        int reg = resolve_local(state_, name);
        if (reg == -1 && can_assign == kStatementAssign && augmented_ahead() && state_->parent != nullptr &&
            !is_declared_global(name))
        {
            augment_unbound(name);
            reg = resolve_local(state_, name);
        }

        if (reg != -1)
        {
            for (int i = 0; i < state_->local_count && has_nested_; i++)
                if (Local &l = state_->locals[i]; l.reg == reg && (l.unset || (l.late && state_->unsure_reads.count)))
                {
                    if (check(TOK_EQ) || check(TOK_WALRUS))
                        l.unset = false;
                    else if (l.unset || is_unsure_read(name))
                        need_value(reg, name, COLD_NEED_LOCAL);
                    break;
                }
            /* Local variable */
            if (match_name_assign(name, can_assign, walrus))
            {
                /* Check const */
                for (int i = state_->local_count - 1; i >= 0; i--)
                {
                    Local &l = state_->locals[i];
                    if (l.reg == reg && l.is_const)
                    {
                        error("Cannot assign to const variable.");
                        return reg;
                    }
                }
                /* not made in reg: the value may still have to read the name, `(b := [9, b][-1] + b)` */
                const int start = state_->emitter.current_offset();
                const int jumps = state_->emitter.jump_count();
                const int val = walrus ? expression(-1) : chain_expression(-1);
                const int end = state_->emitter.current_offset();
                /* `x + (b := 2)`: a constant loaded right into b would become the operand of the sum, and b would not get it */
                const bool constant = walrus && end == start + 1 && !is_local_reg(val);
                if (constant || !retarget_last_producer(start, jumps, val, reg))
                    emit_move(reg, val);
                free_reg(val);
                infer_assigned_class_local(reg);
                if (walrus && local_changes_ahead(reg, name))
                {
                    const int copy = dest >= 0 ? dest : alloc_reg();
                    emit_move(copy, reg);
                    return copy;
                }
                return reg;
            }
            /* Augmented assignment */
            if (can_assign == kStatementAssign && (check(TOK_PLUS_EQ) || check(TOK_MINUS_EQ) ||
                              check(TOK_STAR_EQ) || check(TOK_SLASH_EQ) ||
                              check(TOK_PERCENT_EQ) || check(TOK_DSLASH_EQ) ||
                              check(TOK_DSTAR_EQ) || check(TOK_AMP_EQ) || check(TOK_PIPE_EQ) || check(TOK_CARET_EQ) || check(TOK_LSHIFT_EQ) || check(TOK_RSHIFT_EQ)))
            {
                /* Check const */
                for (int i = state_->local_count - 1; i >= 0; i--)
                {
                    Local &l = state_->locals[i];
                    if (l.reg == reg && l.is_const)
                    {
                        error("Cannot assign to const variable.");
                        return reg;
                    }
                }
                Token op = current_;
                advance();
                last_expr_ctor_valid_ = false;
                infer_assigned_class_local(reg); /* drops an inferred class */
                int left = reg;
                if (local_changes_ahead(reg, name))
                    emit_move(left = alloc_reg(), reg);
                int rhs_start = state_->emitter.current_offset();
                int rhs = expression(-1);

                /* The ordinary binary-expression peephole already turns
                ** `x = x + 1` into ADDI. Apply the identical encoding to
                ** the idiomatic `x += 1` form: a loop counter should not
                ** pay a LOADI temporary merely because it uses augmented
                ** assignment. OP_ADDI/SUBI retain the full ADD/SUB contract
                ** (numbers, strings and overloaded instances). */
                if ((op.type == TOK_PLUS_EQ || op.type == TOK_MINUS_EQ) &&
                    state_->emitter.current_offset() == rhs_start + 1)
                {
                    Instruction li = state_->emitter.instruction_at(rhs_start);
                    int imm = ZEN_SBX(li);
                    if (ZEN_OP(li) == OP_LOADI && ZEN_A(li) == rhs &&
                        imm >= -128 && imm <= 127)
                    {
                        state_->emitter.shrink_to(rhs_start);
                        free_reg(rhs);
                        state_->emitter.emit_abc(op.type == TOK_PLUS_EQ ? OP_ADDI_AUG : OP_SUBI_AUG,
                                                 reg, left, (uint8_t)(int8_t)imm, op.line);
                        return reg;
                    }
                }
                OpCode arith = OP_ADD_AUG;
                switch (op.type)
                {
                case TOK_PLUS_EQ:    arith = OP_ADD_AUG;  break;
                case TOK_MINUS_EQ:   arith = OP_SUB_AUG;  break;
                case TOK_STAR_EQ:    arith = OP_MUL_AUG;  break;
                case TOK_SLASH_EQ:   arith = OP_DIV_AUG;  break;
                case TOK_PERCENT_EQ: arith = OP_MOD_AUG;  break;
                case TOK_DSLASH_EQ:  arith = OP_IDIV_AUG; break;
                case TOK_DSTAR_EQ:   arith = OP_POW_AUG;  break;   case TOK_AMP_EQ:   arith = OP_BAND_AUG;   break;   case TOK_PIPE_EQ:   arith = OP_BOR_AUG;   break;   case TOK_CARET_EQ:   arith = OP_BXOR_AUG;   break;   case TOK_LSHIFT_EQ:   arith = OP_SHL_AUG;   break;   case TOK_RSHIFT_EQ:   arith = OP_SHR_AUG;   break;
                default: break;
                }
                emit_arith(arith, reg, left, rhs, rhs_start, previous_.line);
                free_reg(rhs);
                free_reg(left);
                return reg;
            }
            /* Read */
            if (!check(TOK_DOT) && !check(TOK_LPAREN) && local_changes_ahead(reg, name))
            {
                const int copy = dest >= 0 ? dest : alloc_reg();
                emit_move(copy, reg);
                return copy;
            }
            if (dest >= 0 && dest != reg)
            {
                /* `n = self.item`, `v = xs[i]`, `r = f(x)`: the link that
                ** follows reads the local where it lives and puts its own
                ** result in dest — copying the local into dest first only
                ** hid the receiver from the typed/self paths (a MOVE plus a
                ** by-name GETFIELD instead of one GETFIELD_IDX). */
                if (chain_continues())
                    return reg;
                emit_move(dest, reg);
                return dest;
            }
            return reg;
        }

        /* Upvalue */
        int upval = resolve_upvalue(state_, name);
        if (upval != -1)
        {
            int r = (dest >= 0) ? dest : alloc_reg();
            if (match_name_assign(name, can_assign, walrus))
            {
                int val = walrus ? expression(r) : chain_expression(r);
                if (val != r) emit_move(r, val);
                state_->emitter.emit_abc(OP_SETUPVAL, r, upval, 0, previous_.line);
                return r;
            }
            state_->emitter.emit_abc(OP_GETUPVAL, r, upval, 0, previous_.line);
            if (has_nested_ && upvalue_is_late(state_, upval))
                need_value(r, name, COLD_NEED_FREE);
            if (can_assign == kStatementAssign && (check(TOK_PLUS_EQ) || check(TOK_MINUS_EQ) ||
                               check(TOK_STAR_EQ) || check(TOK_SLASH_EQ) ||
                               check(TOK_PERCENT_EQ) || check(TOK_DSLASH_EQ) ||
                               check(TOK_DSTAR_EQ) || check(TOK_AMP_EQ) || check(TOK_PIPE_EQ) ||
                               check(TOK_CARET_EQ) || check(TOK_LSHIFT_EQ) || check(TOK_RSHIFT_EQ)))
            {
                Token op = current_;
                advance();
                int rhs = expression(-1);
                OpCode arith = OP_ADD_AUG;
                switch (op.type)
                {
                case TOK_MINUS_EQ:   arith = OP_SUB_AUG;  break;
                case TOK_STAR_EQ:    arith = OP_MUL_AUG;  break;
                case TOK_SLASH_EQ:   arith = OP_DIV_AUG;  break;
                case TOK_PERCENT_EQ: arith = OP_MOD_AUG;  break;
                case TOK_DSLASH_EQ:  arith = OP_IDIV_AUG; break;
                case TOK_DSTAR_EQ:   arith = OP_POW_AUG;  break;
                case TOK_AMP_EQ:     arith = OP_BAND_AUG; break;
                case TOK_PIPE_EQ:    arith = OP_BOR_AUG;  break;
                case TOK_CARET_EQ:   arith = OP_BXOR_AUG; break;
                case TOK_LSHIFT_EQ:  arith = OP_SHL_AUG;  break;
                case TOK_RSHIFT_EQ:  arith = OP_SHR_AUG;  break;
                default: break;
                }
                state_->emitter.emit_abc(arith, r, r, rhs, previous_.line);
                free_reg(rhs);
                state_->emitter.emit_abc(OP_SETUPVAL, r, upval, 0, previous_.line);
            }
            return r;
        }

        /* Intrinsic: next(g) → OP_NEXT. Generators are fibers and resuming
        ** one has to re-enter execute(), which a native cannot do, so this
        ** is an opcode rather than a builtin function. */
        if (name.length == 4 && memcmp(name.start, "next", 4) == 0 && check(TOK_LPAREN))
        {
            advance(); /* consume '(' */
            const int top = state_->next_reg;
            int r = (dest >= 0) ? dest : alloc_reg();
            int arg = only_argument();
            /* next(it, default): C holds the default's register plus one, 0 for none */
            int dflt = -1;
            if (match(TOK_COMMA) && !check(TOK_RPAREN))
            {
                dflt = expression(-1);
                if (dflt >= 255)
                    error("next(): the default is in a register that is too high.");
                match(TOK_COMMA);
            }
            consume(TOK_RPAREN, "Expected ')' after argument to next().");
            state_->emitter.emit_abc(OP_NEXT, r, arg, dflt >= 0 && dflt < 255 ? dflt + 1 : 0, previous_.line);
            if (dflt >= 0)
                free_reg(dflt);
            free_reg(arg);
            /* A destination the caller picked may sit below registers it
            ** has reserved for later operands (`a, b, c = next(g), x, next(g)`):
            ** only what the argument took above `top` is released. */
            state_->next_reg = (dest >= 0 && top > r + 1) ? top : r + 1;
            if (state_->next_reg > state_->max_reg) state_->max_reg = state_->next_reg;
            return r;
        }

        /* Intrinsic: iter(x) → OP_ITER. Not a native: a native takes a global
        ** slot, and the slots are numbered in a .zbc file. A global the
        ** program or the host defined under that name (found at this point of
        ** the compile) wins, as a local or an upvalue did above. */
        if (name.length == 4 && memcmp(name.start, "iter", 4) == 0 && check(TOK_LPAREN) &&
            (!vm_ || find_global_slot("iter", 4) < 0 || vm_->is_late_builtin(vm_->get_global(find_global_slot("iter", 4)))))
        {
            advance(); /* consume '(' */
            const int top = state_->next_reg;
            int r = (dest >= 0) ? dest : alloc_reg();
            int arg = only_argument();
            if (match(TOK_COMMA) && !check(TOK_RPAREN))
            {
                /* iter(read, ""): calls until the value comes */
                const int last = expression(-1);
                match(TOK_COMMA);
                const int made = alloc_reg(), first = alloc_reg(), second = alloc_reg();
                script_module_class(made, "_builtin_bases", "CallIterator", previous_.line);
                emit_move(first, arg);
                emit_move(second, last);
                state_->emitter.emit_abc(OP_CALL, made, 2, 1, previous_.line);
                emit_move(r, made);
            }
            else
                state_->emitter.emit_abc(OP_ITER, r, arg, 0, previous_.line);
            consume(TOK_RPAREN, "Expected ')' after argument to iter().");
            free_reg(arg);
            state_->next_reg = (dest >= 0 && top > r + 1) ? top : r + 1;
            if (state_->next_reg > state_->max_reg) state_->max_reg = state_->next_reg;
            return r;
        }

        /* Intrinsic: len(x) → OP_LEN */
        if (name.length == 3 && memcmp(name.start, "len", 3) == 0 && check(TOK_LPAREN))
        {
            advance(); /* consume '(' */
            const int top = state_->next_reg;
            int r = (dest >= 0) ? dest : alloc_reg();
            int arg = only_argument();
            match(TOK_COMMA);
            consume(TOK_RPAREN, "Expected ')' after argument to len().");
            state_->emitter.emit_abc(OP_LEN, r, arg, 0, previous_.line);
            free_reg(arg);
            state_->next_reg = (dest >= 0 && top > r + 1) ? top : r + 1;
            if (state_->next_reg > state_->max_reg) state_->max_reg = state_->next_reg;
            return r;
        }

        if (vm_ && vm_->sandbox() && sandbox_refuses(name))
        {
            error("This name is not available in a sandbox.");
            return dest >= 0 ? dest : alloc_reg();
        }

        /* __file__: the path this file was compiled with */
        if (name.length == 8 && memcmp(name.start, "__file__", 8) == 0 && current_file_ && !check(TOK_EQ) &&
            find_global_slot("__file__", 8) < 0)
        {
            const int r = (dest >= 0) ? dest : alloc_reg();
            state_->emitter.emit_abx(OP_LOADK, r, state_->emitter.add_string_constant(current_file_, (int)strlen(current_file_)),
                                     name.line);
            const char *const p = current_file_;
            if (p[0] != '/' && p[0] != '\\' && p[0] != '<' && !(p[0] && p[1] == ':'))
                state_->emitter.emit_abc(OP_COLD, r, r, COLD_FILE, name.line);
            return r;
        }

        /* __import__("name") with the name written there is an import */
        if (name.length == 10 && memcmp(name.start, "__import__", 10) == 0 && check(TOK_LPAREN))
        {
            const Token open = current_, before = previous_;
            const LexerState at = lexer_.save_state();
            advance();
            const Token text = current_;
            bool plain = check(TOK_STRING) && text.length > 2 && text.length < 200;
            for (int i = 1; plain && i < text.length - 1; i++)
                plain = isalnum((unsigned char)text.start[i]) || text.start[i] == '_';
            if (plain)
            {
                advance();
                if (match(TOK_RPAREN))
                {
                    const int r = (dest >= 0) ? dest : alloc_reg();
                    char module[200];
                    memcpy(module, text.start + 1, (size_t)text.length - 2);
                    module[text.length - 2] = '\0';
                    emit_import(r, module, text.length - 2, name.line);
                    return r;
                }
            }
            lexer_.restore_state(at);
            current_ = open;
            previous_ = before;
        }

        /* Global */
        int gidx = find_or_add_global(name.start, name.length);
        int r = (dest >= 0) ? dest : alloc_reg();

        if (match_name_assign(name, can_assign, walrus))
        {
            /* `g = g + x` is the same operation as `g += x`, and the += path
            ** already emits the non-marking AUG pair so ADD can append a
            ** string in place. Written the long way it took OP_GETGLOBAL,
            ** which marks the string shared, so every append copied the whole
            ** accumulator: 200k appends went from 0.01s to 51s, quadratic.
            **
            ** Detect it after the fact: the RHS is one instruction, that
            ** instruction reads the global we are assigning, and it was
            ** loaded by the GETGLOBAL immediately before. Rewrite the pair
            ** rather than re-parse. */
            int rhs_start = state_->emitter.current_offset();
            int val = walrus ? expression(r) : chain_expression(r);
            if (val != r) emit_move(r, val);

            bool aug = false;
            int off = state_->emitter.current_offset() - 1;
            if (off >= rhs_start + 1)
            {
                Instruction last = state_->emitter.instruction_at(off);
                OpCode lop = (OpCode)ZEN_OP(last);
                /* Only the ops whose AUG form is meaningful — a string
                ** accumulator is ADD; the rest are here because += accepts
                ** them and the shape is identical. */
                if ((lop == OP_ADD || lop == OP_SUB || lop == OP_MUL ||
                     lop == OP_DIV || lop == OP_MOD || lop == OP_IDIV ||
                     lop == OP_POW || lop == OP_BAND || lop == OP_BOR ||
                     lop == OP_BXOR || lop == OP_SHL || lop == OP_SHR) &&
                    ZEN_A(last) == r)
                {
                    Instruction first = state_->emitter.instruction_at(rhs_start);
                    if (ZEN_OP(first) == OP_GETGLOBAL &&
                        (int)ZEN_BX(first) == gidx &&
                        ZEN_B(last) == (int)ZEN_A(first))
                    {
                        state_->emitter.rewrite_opcode_at(rhs_start, OP_GETGLOBAL_AUG);
                        aug = true;
                    }
                }
            }

            state_->emitter.emit_abx(aug ? OP_SETGLOBAL_AUG : OP_SETGLOBAL,
                                     r, gidx, previous_.line);
            note_global_written_in_function(gidx);
            infer_assigned_class_global(gidx);
            return r;
        }
        /* Augmented assignment on global */
        if (can_assign == kStatementAssign && (check(TOK_PLUS_EQ) || check(TOK_MINUS_EQ) ||
                           check(TOK_STAR_EQ) || check(TOK_SLASH_EQ) ||
                           check(TOK_PERCENT_EQ) || check(TOK_DSLASH_EQ) ||
                           check(TOK_DSTAR_EQ) || check(TOK_AMP_EQ) || check(TOK_PIPE_EQ) || check(TOK_CARET_EQ) || check(TOK_LSHIFT_EQ) || check(TOK_RSHIFT_EQ)))
        {
            Token op = current_;
            advance();
            note_global_written_in_function(gidx);
            last_expr_ctor_valid_ = false;
            infer_assigned_class_global(gidx); /* drops an inferred class */
            /* Non-marking pair: keeps a global string accumulator unshared
            ** so ADD can append in place — see OP_GETGLOBAL_AUG. */
            state_->emitter.emit_abx(OP_GETGLOBAL_AUG, r, gidx, previous_.line);
            int rhs_start = state_->emitter.current_offset();
            int rhs = expression(-1);

            if ((op.type == TOK_PLUS_EQ || op.type == TOK_MINUS_EQ) &&
                state_->emitter.current_offset() == rhs_start + 1)
            {
                Instruction li = state_->emitter.instruction_at(rhs_start);
                int imm = ZEN_SBX(li);
                if (ZEN_OP(li) == OP_LOADI && ZEN_A(li) == rhs &&
                    imm >= -128 && imm <= 127)
                {
                    state_->emitter.shrink_to(rhs_start);
                    free_reg(rhs);
                    state_->emitter.emit_abc(op.type == TOK_PLUS_EQ ? OP_ADDI_AUG : OP_SUBI_AUG,
                                             r, r, (uint8_t)(int8_t)imm, op.line);
                    state_->emitter.emit_abx(OP_SETGLOBAL_AUG, r, gidx, previous_.line);
                    return r;
                }
            }
            OpCode arith = OP_ADD_AUG;
            switch (op.type)
            {
            case TOK_PLUS_EQ:    arith = OP_ADD_AUG;  break;
            case TOK_MINUS_EQ:   arith = OP_SUB_AUG;  break;
            case TOK_STAR_EQ:    arith = OP_MUL_AUG;  break;
            case TOK_SLASH_EQ:   arith = OP_DIV_AUG;  break;
            case TOK_PERCENT_EQ: arith = OP_MOD_AUG;  break;
            case TOK_DSLASH_EQ:  arith = OP_IDIV_AUG; break;
            case TOK_DSTAR_EQ:   arith = OP_POW_AUG;  break;   case TOK_AMP_EQ:   arith = OP_BAND_AUG;   break;   case TOK_PIPE_EQ:   arith = OP_BOR_AUG;   break;   case TOK_CARET_EQ:   arith = OP_BXOR_AUG;   break;   case TOK_LSHIFT_EQ:   arith = OP_SHL_AUG;   break;   case TOK_RSHIFT_EQ:   arith = OP_SHR_AUG;   break;
            default: break;
            }
            emit_arith(arith, r, r, rhs, rhs_start, previous_.line);
            free_reg(rhs);
            state_->emitter.emit_abx(OP_SETGLOBAL_AUG, r, gidx, previous_.line);
            return r;
        }

        /* Read global.  A function nested in another one may be naming a local the
        ** enclosing function only declares further down: note it for add_local(). */
        bool own = is_declared_global(name);
        for (int k = 0; k < state_->own_count && !own; k++)
            own = state_->own_len[k] == name.length && memcmp(state_->own_name[k], name.start, (size_t)name.length) == 0;
        for (CompilerState *anc = own ? nullptr : state_->parent; anc && anc->parent;
             anc = anc->parent)
        {
            bool known = false;
            for (int k = 0; k < anc->free_ref_count && !known; k++)
                known = anc->free_refs[k].name_len == name.length &&
                        memcmp(anc->free_refs[k].name, name.start, (size_t)name.length) == 0;
            if (known || anc->free_ref_count >= CompilerState::kMaxFreeRefs)
                continue;
            anc->emitter.watch_notes(anc->free_ref_off, &anc->free_ref_count);
            anc->free_ref_off[anc->free_ref_count] = anc->emitter.current_offset();
            CompilerState::FreeRef &fr = anc->free_refs[anc->free_ref_count++];
            fr.origin = state_;
            fr.name_len = name.length < (int)sizeof(fr.name) ? name.length : (int)sizeof(fr.name);
            memcpy(fr.name, name.start, (size_t)fr.name_len);
            fr.line = previous_.line;
            snprintf(fr.fn, sizeof(fr.fn), "%s", state_->fn_name ? state_->fn_name : "?");
        }
        /* The builtin names that take their slot only when a program reads them. */
        if (vm_ && is_undefined_global(vm_->get_global(gidx)) && !is_module_var(name.start, name.length))
        {
            char text[32];
            const int len = name.length < (int)sizeof text ? name.length : 0;
            memcpy(text, name.start, (size_t)len);
            text[len] = '\0';
            const Value late = vm_->late_builtin(text);
            if (!is_undefined_global(late))
                vm_->set_global(gidx, late);
        }
        state_->emitter.emit_abx(OP_GETGLOBAL, r, gidx, previous_.line);
        return r;
    }

    /* =========================================================
    ** Global slot management
    ** ========================================================= */

    /* Which names this file's top level makes its own, read ahead with a
    ** lexer of its own so a function above the assignment already knows. A
    ** line is read whole; its scope is the stack of the blocks it is in (a
    ** def's, a class's or a plain if/for/while's). */
    /* Reads the text and not the tokens: a comment or a string that looks like such a write only makes that variable
    ** take the slower way, which means the same. */
    bool Compiler::written_through_class(const char *name, int len)
    {
        struct Write { TextSpan owner, field; };
        const auto letter = [](char c) {
            return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' || (c & 0x80);
        };
        const auto same = [](const TextSpan &a, const char *s, int n) { return a.length == n && !memcmp(a.start, s, (size_t)n); };
        if (!class_written_known_)
        {
            class_written_known_ = true;
            class_written_count_ = 0;
            ct::Vector<Write> writes;
            ct::Vector<TextSpan> classes;
            const char *const end = src_end_;
            const auto blank = [end](const char *p) {
                while (p < end && (*p == ' ' || *p == '\t'))
                    p++;
                return p;
            };
            const auto word = [&](const char *p) {
                const char *q = p;
                while (q < end && letter(*q))
                    q++;
                return TextSpan{p, (int)(q - p)};
            };
            const auto assigns = [&](const char *p) {
                p = blank(p);
                if (p < end && *p == '=')
                    return p + 1 >= end || p[1] != '=';
                if (p >= end || !strchr("+-*/%&|^<>", *p) || *p == '\0')
                    return false;
                const char *q = p + 1;
                const bool twice = q < end && *q == *p;
                if ((*p == '<' || *p == '>') && !twice)
                    return false;
                q += twice;
                return q < end && *q == '=';
            };
            /* C.x, C.y = 1, 2   C.x: int = 5   for C.x in xs   with f() as C.x: -- owner: where C starts, p: after x */
            const auto is_target = [&](const char *owner, const char *p) {
                const char *line = owner;
                while (line > src_begin_ && line[-1] != '\n')
                    line--;
                line = blank(line);
                const char *before = owner;
                while (before > line && (before[-1] == ' ' || before[-1] == '\t'))
                    before--;
                const auto after_word = [&](const char *s, int n) {
                    return before - line >= n && !memcmp(before - n, s, (size_t)n) && (before - line == n || !letter(before[-n - 1]));
                };
                p = blank(p);
                const bool loop = same(word(p), "in", 2);
                if (after_word("for", 3) || (loop && before > line && before[-1] == ','))
                    return true;
                if (after_word("as", 2) || p >= end || !strchr(",:)]", *p) || *p == '\0')
                    return after_word("as", 2);
                for (const char *q = line; q < owner; q++)
                    if (!letter(*q) && !strchr(" \t.,*[(", *q))
                        return false;
                    else if (*q == '(' && q > line && letter(q[-1]))
                        return false;
                for (; p < end && *p != '\n'; p++)
                    if (*p == '=')
                        return p + 1 >= end || p[1] != '=';
                return false;
            };
            struct Alias { TextSpan name, of; };
            ct::Vector<Alias> aliases;
            for (const char *p = src_begin_; p && p < end;)
            {
                if (!letter(*p))
                {
                    p++;
                    continue;
                }
                const TextSpan w = word(p);
                p += w.length;
                if (w.start > src_begin_ && w.start[-1] == '.')
                {
                    const char *o = w.start - 1;
                    const char *at = o;
                    while (at > src_begin_ && letter(at[-1]))
                        at--;
                    if (!assigns(p) && !is_target(at, p))
                        continue;
                    if (o > src_begin_ && o[-1] == ')')
                    {
                        /* type(x).name */
                        const char *q = o - 1;
                        while (q > src_begin_ && *q != '(' && *q != '\n')
                            q--;
                        if (q - src_begin_ >= 4 && !memcmp(q - 4, "type", 4))
                            writes.push_back({{"cls", 3}, w});
                        continue;
                    }
                    const char *q = o;
                    while (q > src_begin_ && letter(q[-1]))
                        q--;
                    const TextSpan owner = {q, (int)(o - q)};
                    if (owner.length > 0 && !same(owner, "self", 4))
                        writes.push_back({owner, w});
                }
                else if (same(w, "class", 5))
                {
                    const TextSpan c = word(blank(p));
                    if (c.length > 0)
                        classes.push_back(c);
                }
                else if (same(w, "setattr", 7))
                {
                    const char *q = blank(p);
                    if (q >= end || *q != '(')
                        continue;
                    const TextSpan owner = word(blank(q + 1));
                    q = blank(owner.start + owner.length);
                    if (q >= end || *q != ',')
                        continue;
                    q = blank(q + 1);
                    if (q < end && (*q == '"' || *q == '\''))
                        writes.push_back({owner, word(q + 1)});
                }
                else if (const char *q = blank(p); q < end && *q == '=' && q[1] != '=')
                {
                    /* cls_of_it = type(x) */
                    q = blank(q + 1);
                    if ((end - q > 5 && !memcmp(q, "type(", 5)) || (end - q >= 14 && !memcmp(q, "self.__class__", 14)))
                        classes.push_back(w);
                    else if (const TextSpan of = word(q); of.length > 0) /* K = C */
                    {
                        q = blank(of.start + of.length);
                        if (q >= end || strchr("\r\n#;", *q))
                            aliases.push_back({w, of});
                    }
                }
            }
            for (size_t k = 0; k < aliases.size(); k++)
                for (size_t i = 0; i < classes.size(); i++)
                    if (same(classes[i], aliases[k].of.start, aliases[k].of.length))
                    {
                        classes.push_back(aliases[k].name);
                        break;
                    }
            for (const Write &one : writes)
            {
                bool of_class = same(one.owner, "cls", 3) || same(one.owner, "__class__", 9);
                for (size_t i = 0; i < classes.size() && !of_class; i++)
                    of_class = same(classes[i], one.owner.start, one.owner.length);
                if (of_class && class_written_count_ < kMaxClassWritten)
                    class_written_[class_written_count_++] = one.field;
            }
        }
        for (int i = 0; i < class_written_count_; i++)
            if (same(class_written_[i], name, len))
                return true;
        return class_written_count_ == kMaxClassWritten;
    }

    /* `from math import *` in a module: the names that are something else outside it (the builtin pow, a function of the
    ** program) are the module's own; the others stay shared, one global for all the modules that do the same. */
    template <typename Add>
    void Compiler::own_star_names(const Token &module, const Add &add)
    {
        char path[256];
        if (module.length >= (int)sizeof(path))
            return;
        memcpy(path, module.start, (size_t)module.length);
        path[module.length] = '\0';
        const NativeLib *lib = vm_->find_lib(path);
        const auto check = [&](const char *name, bool same) {
            if (same)
                return;
            Token t = module;
            t.start = name;
            t.length = (int)strlen(name);
            add(t);
        };
        for (int i = 0; lib && i < lib->num_functions; i++)
        {
            const int at = vm_->find_global(lib->functions[i].name);
            const Value v = at >= 0 ? vm_->get_global(at) : val_nil();
            check(lib->functions[i].name, at < 0 || (is_native(v) && as_native(v)->fn == lib->functions[i].fn));
        }
        for (int i = 0; lib && i < lib->num_constants; i++)
        {
            const int at = vm_->find_global(lib->constants[i].name);
            check(lib->constants[i].name, at < 0 || values_equal(vm_->get_global(at), lib->constants[i].value));
        }
    }

    void Compiler::scan_module_vars(const char *source)
    {
        module_var_count_ = 0;
        Token defined[kMaxModuleNames];
        int defined_count = 0;
        Lexer lex;
        lex.init(source, current_file_);

        static const int kMaxDepth = 128;
        static const int kMaxLine = 512;
        unsigned char kinds[kMaxDepth]; /* 0 plain block, 1 def, 2 class */
        int depth = 0, defs = 0, classes = 0;
        unsigned char pending = 0;
        Token line[kMaxLine];
        int count = 0;
        bool done = false;

        auto add = [&](Token *list, int &n, const Token &t)
        {
            for (int i = 0; i < n; i++)
                if (identifiers_equal(list[i], t))
                    return;
            if (n < kMaxModuleNames)
                list[n++] = t;
        };
        auto is_assign = [](TokenType type)
        {
            return type == TOK_EQ || type == TOK_PLUS_EQ || type == TOK_MINUS_EQ || type == TOK_STAR_EQ ||
                   type == TOK_SLASH_EQ || type == TOK_PERCENT_EQ || type == TOK_DSTAR_EQ ||
                   type == TOK_DSLASH_EQ || type == TOK_AMP_EQ || type == TOK_PIPE_EQ ||
                   type == TOK_CARET_EQ || type == TOK_LSHIFT_EQ || type == TOK_RSHIFT_EQ;
        };
        /* The names a target binds: plain names in a list or tuple, a name
        ** with an annotation; a.b or a[i] bind none. */
        auto bind_targets = [&](int from, int to)
        {
            if (from < to && line[from].type == TOK_CONST)
                from++;
            if (from + 1 < to && line[from].type == TOK_IDENTIFIER && line[from + 1].type == TOK_COLON)
            {
                add(module_vars_, module_var_count_, line[from]);
                return;
            }
            for (int i = from; i < to; i++)
            {
                const TokenType type = line[i].type;
                if (type != TOK_IDENTIFIER && type != TOK_COMMA && type != TOK_LPAREN && type != TOK_RPAREN &&
                    type != TOK_LBRACKET && type != TOK_RBRACKET && type != TOK_STAR && type != TOK_UNDERSCORE)
                    return;
            }
            for (int i = from; i < to; i++)
                if (line[i].type == TOK_IDENTIFIER)
                    add(module_vars_, module_var_count_, line[i]);
        };
        /* One simple statement at module level: every segment before an
        ** assignment at bracket depth 0 is a target. */
        auto simple_statement = [&](int from, int to)
        {
            if (from >= to)
                return;
            /* Each comma-separated part binds its last name: the module's
            ** last component, or what follows `as`. */
            if (line[from].type == TOK_IMPORT)
            {
                int last = -1;
                for (int i = from + 1; i <= to; i++)
                {
                    if (i == to || line[i].type == TOK_COMMA)
                    {
                        if (last >= 0)
                            add(defined, defined_count, line[last]);
                        last = -1;
                    }
                    else if (line[i].type == TOK_IDENTIFIER && line[i - 1].type != TOK_DOT) /* import a.b binds a */
                        last = i;
                }
                return;
            }
            if (line[from].type == TOK_FROM)
            {
                bool names = false;
                for (int i = from + 1; i < to; i++)
                {
                    if (line[i].type == TOK_IMPORT)
                        names = true;
                    else if (names && line[i].type == TOK_STAR)
                    {
                        if (module_namespace_ && i == from + 3)
                            own_star_names(line[from + 1], [&](const Token &t) { add(defined, defined_count, t); });
                    }
                    else if (names && line[i].type == TOK_IDENTIFIER)
                    {
                        const bool renamed = i + 1 < to && line[i + 1].type == TOK_IDENTIFIER &&
                                             line[i + 1].length == 2 && memcmp(line[i + 1].start, "as", 2) == 0;
                        const bool is_as = line[i].length == 2 && memcmp(line[i].start, "as", 2) == 0 &&
                                           i + 1 < to && line[i + 1].type == TOK_IDENTIFIER;
                        if (!renamed && !is_as)
                            add(defined, defined_count, line[i]);
                    }
                }
                return;
            }
            if (line[from].type == TOK_USING)
                return;
            int nesting = 0, segment = from;
            for (int i = from; i < to; i++)
            {
                const TokenType type = line[i].type;
                if (type == TOK_LPAREN || type == TOK_LBRACKET || type == TOK_LBRACE)
                    nesting++;
                else if (type == TOK_RPAREN || type == TOK_RBRACKET || type == TOK_RBRACE)
                    nesting--;
                else if (nesting == 0 && type == TOK_LAMBDA)
                    break;
                else if (nesting == 0 && is_assign(type))
                {
                    bind_targets(segment, i);
                    segment = i + 1;
                }
            }
        };
        auto read_line = [&]()
        {
            if (count == 0)
                return;
            int at = 0;
            if (line[at].type == TOK_ASYNC && count > 1)
                at++;
            const bool module_level = defs == 0 && classes == 0;
            const TokenType head = line[at].type;
            const bool ends_block = line[count - 1].type == TOK_COLON;
            if (head == TOK_AT)
                return;
            if (head == TOK_DEF || head == TOK_CLASS || head == TOK_RECORD || head == TOK_ENUM)
            {
                if (module_level && at + 1 < count && line[at + 1].type == TOK_IDENTIFIER)
                    add(defined, defined_count, line[at + 1]);
                pending = ends_block ? (head == TOK_DEF ? 1 : 2) : 0;
                return;
            }
            pending = 0;
            if (!module_level)
            {
                /* A def's `global` names, also after a one-line header. */
                if (defs > 0)
                    for (int i = at; i < count; i++)
                        if (line[i].type == TOK_GLOBAL)
                            for (int j = i + 1; j < count && line[j].type != TOK_SEMICOLON; j++)
                                if (line[j].type == TOK_IDENTIFIER)
                                    add(module_vars_, module_var_count_, line[j]);
                return;
            }
            /* A for's own variable is the loop's, not a global. */
            int body = at;
            if (head == TOK_IF || head == TOK_ELIF || head == TOK_ELSE || head == TOK_WHILE || head == TOK_FOR ||
                head == TOK_MATCH || head == TOK_WITH)
            {
                /* What follows the header's colon on the same line is a body. */
                if (ends_block)
                    return;
                int nesting = 0;
                body = count;
                for (int i = at; i < count; i++)
                {
                    const TokenType type = line[i].type;
                    if (type == TOK_LPAREN || type == TOK_LBRACKET || type == TOK_LBRACE)
                        nesting++;
                    else if (type == TOK_RPAREN || type == TOK_RBRACKET || type == TOK_RBRACE)
                        nesting--;
                    else if (nesting == 0 && type == TOK_COLON)
                    {
                        body = i + 1;
                        break;
                    }
                }
            }
            int from = body;
            for (int i = body; i <= count; i++)
                if (i == count || line[i].type == TOK_SEMICOLON)
                {
                    simple_statement(from, i);
                    from = i + 1;
                }
        };

        while (!done)
        {
            const Token t = lex.next_token();
            switch (t.type)
            {
            case TOK_EOF:
            case TOK_ERROR:
                read_line();
                done = true;
                break;
            case TOK_NEWLINE:
                read_line();
                count = 0;
                break;
            case TOK_INDENT:
                read_line();
                count = 0;
                if (depth < kMaxDepth)
                {
                    kinds[depth++] = pending;
                    defs += pending == 1;
                    classes += pending == 2;
                }
                pending = 0;
                break;
            case TOK_DEDENT:
                read_line();
                count = 0;
                if (depth > 0)
                {
                    const unsigned char kind = kinds[--depth];
                    defs -= kind == 1;
                    classes -= kind == 2;
                }
                break;
            default:
                if (count < kMaxLine)
                    line[count++] = t;
                break;
            }
        }

        if (module_namespace_)
        {
            for (int d = 0; d < defined_count; d++)
                add(module_vars_, module_var_count_, defined[d]);
            return;
        }

        /* What def, class or import binds stays shared. */
        int kept = 0;
        for (int i = 0; i < module_var_count_; i++)
        {
            bool shared = false;
            for (int d = 0; d < defined_count && !shared; d++)
                shared = identifiers_equal(module_vars_[i], defined[d]);
            if (!shared)
                module_vars_[kept++] = module_vars_[i];
        }
        module_var_count_ = kept;
    }

    bool Compiler::is_module_var(const char *name, int len) const
    {
        for (int i = 0; i < module_var_count_; i++)
            if (module_vars_[i].length == len && memcmp(module_vars_[i].start, name, (size_t)len) == 0)
                return true;
        return false;
    }

    /* buf holds at least 512 bytes: a file of 240, ':', a name of 255. */
    void Compiler::global_slot_name(const char *name, int len, char *buf) const
    {
        int n = len < 255 ? len : 255;
        if (eval_file_)
        {
            snprintf(buf, 512, "%.240s:%.*s", eval_file_, n, name);
            if (vm_->find_global(buf) >= 0)
                return;
        }
        if (private_globals_ && current_file_ && is_module_var(name, len))
        {
            const int file = (int)strlen(current_file_) < 240 ? (int)strlen(current_file_) : 240;
            memcpy(buf, current_file_, (size_t)file);
            buf[file] = ':';
            memcpy(buf + file + 1, name, (size_t)n);
            buf[file + 1 + n] = '\0';
        }
        else
        {
            memcpy(buf, name, n);
            buf[n] = '\0';
        }
    }

    int Compiler::find_global_slot(const char *name, int len) const
    {
        char buf[512];
        global_slot_name(name, len, buf);
        return vm_->find_global(buf);
    }

    int Compiler::require_global_slot(const char *name, int len)
    {
        char buf[512];
        global_slot_name(name, len, buf);

        int gidx = vm_->find_global(buf);
        if (gidx >= 0)
            return gidx;
        return vm_->def_global(buf, val_undefined_global());
    }

    int Compiler::find_or_add_global(const char *name, int len)
    {
        return require_global_slot(name, len);
    }

    /* =========================================================
    ** Helpers
    ** ========================================================= */

    bool Compiler::identifiers_equal(const Token &a, const Token &b) const
    {
        if (a.length != b.length)
            return false;
        return memcmp(a.start, b.start, a.length) == 0;
    }

    ObjString *Compiler::token_string(const Token &t)
    {
        return intern_string(gc_, t.start, t.length);
    }

    bool Compiler::is_declared_global(const Token &name) const
    {
        for (int i = 0; i < state_->global_count; i++)
        {
            if (identifiers_equal(state_->globals[i], name))
                return true;
        }
        return false;
    }

    bool Compiler::is_nonlocal(const Token &name) const
    {
        for (int i = 0; i < state_->global_count; i++)
            if (state_->globals[i].type == TOK_NONLOCAL && identifiers_equal(state_->globals[i], name))
                return true;
        return false;
    }

    /* The statements that bind a name without an `=` (for, def, class, import, except, del). False: the name is not
    ** declared nonlocal here. */
    bool Compiler::store_nonlocal(const Token &name, int reg)
    {
        const int upval = is_nonlocal(name) ? resolve_upvalue(state_, name) : -1;
        if (upval < 0)
            return false;
        state_->emitter.emit_abc(OP_SETUPVAL, reg, upval, 0, name.line);
        return true;
    }

    /* =========================================================
    ** Operator precedence table
    ** ========================================================= */

    int Compiler::get_precedence(TokenType type) const
    {
        switch (type)
        {
        case TOK_IF:        return PREC_TERNARY;
        case TOK_OR:        return PREC_OR;
        case TOK_AND:       return PREC_AND;
        case TOK_EQEQ:
        case TOK_BANGEQ:
        case TOK_LT:
        case TOK_GT:
        case TOK_LTEQ:
        case TOK_GTEQ:
        case TOK_IS:
        case TOK_IN:        return PREC_COMPARISON;
        case TOK_PIPE:      return PREC_BITOR;
        case TOK_CARET:     return PREC_BITXOR;
        case TOK_AMP:       return PREC_BITAND;
        case TOK_LSHIFT:
        case TOK_RSHIFT:    return PREC_SHIFT;
        case TOK_PLUS:
        case TOK_MINUS:     return PREC_TERM;
        case TOK_STAR:
        case TOK_SLASH:
        case TOK_PERCENT:
        case TOK_AT:
        case TOK_DSLASH:    return PREC_FACTOR;
        case TOK_DSTAR:     return PREC_POWER;
        case TOK_LPAREN:
        case TOK_LBRACKET:
        case TOK_DOT:
        case TOK_QDOT:      return PREC_CALL;
        case TOK_DQMARK:    return PREC_OR; /* ?? at same level as 'or' */
        default:            return PREC_NONE;
        }
    }

    bool Compiler::is_right_associative(TokenType type) const
    {
        return type == TOK_DSTAR; /* ** is right-associative */
    }

    /* =========================================================
    ** Keyword arguments — the compile-time signature registry.
    **
    ** The parser is single-pass, so a call written before the `def` it
    ** targets has nothing to resolve against.  A cheap token-only
    ** pre-scan runs first and records every signature, which also makes
    ** `self.helper(x=1)` work regardless of where `helper` sits in the
    ** class body.
    ** ========================================================= */

    bool Compiler::sig_reserve(int extra_sigs, int extra_params)
    {
        if (sig_count_ + extra_sigs > sig_cap_)
        {
            int cap = sig_cap_ ? sig_cap_ * 2 : 64;
            while (cap < sig_count_ + extra_sigs)
                cap *= 2;
            FuncSig *n = (FuncSig *)zen_alloc_now(gc_, (size_t)cap * sizeof(FuncSig));
            if (!n)
                return false;
            if (sigs_)
            {
                memcpy(n, sigs_, (size_t)sig_count_ * sizeof(FuncSig));
                zen_free(gc_, sigs_, (size_t)sig_cap_ * sizeof(FuncSig));
            }
            sigs_ = n;
            sig_cap_ = cap;
        }
        if (sig_param_count_ + extra_params > sig_param_cap_)
        {
            int cap = sig_param_cap_ ? sig_param_cap_ * 2 : 256;
            while (cap < sig_param_count_ + extra_params)
                cap *= 2;
            SigParam *n = (SigParam *)zen_alloc_now(gc_, (size_t)cap * sizeof(SigParam));
            if (!n)
                return false;
            if (sig_params_)
            {
                memcpy(n, sig_params_, (size_t)sig_param_count_ * sizeof(SigParam));
                zen_free(gc_, sig_params_, (size_t)sig_param_cap_ * sizeof(SigParam));
            }
            sig_params_ = n;
            sig_param_cap_ = cap;
        }
        return true;
    }

    void Compiler::free_signatures()
    {
        if (sigs_)
            zen_free(gc_, sigs_, (size_t)sig_cap_ * sizeof(FuncSig));
        if (sig_params_)
            zen_free(gc_, sig_params_, (size_t)sig_param_cap_ * sizeof(SigParam));
        if (sig_classes_)
            zen_free(gc_, sig_classes_, (size_t)sig_class_cap_ * sizeof(SigClass));
        sigs_ = nullptr;
        sig_params_ = nullptr;
        sig_classes_ = nullptr;
        sig_count_ = sig_cap_ = 0;
        sig_param_count_ = sig_param_cap_ = 0;
        sig_class_count_ = sig_class_cap_ = 0;
    }

    const FuncSig *Compiler::find_signature(const char *owner, int owner_len,
                                            const char *name, int name_len) const
    {
        for (int i = 0; i < sig_count_; i++)
        {
            const FuncSig &s = sigs_[i];
            if (!name_eq(s.name, s.name_len, name, name_len))
                continue;
            if ((owner == nullptr) != (s.owner == nullptr))
                continue;
            if (owner && !name_eq(s.owner, s.owner_len, owner, owner_len))
                continue;
            return &s;
        }
        return nullptr;
    }

    const SigClass *Compiler::find_sig_class(const char *name, int name_len) const
    {
        for (int i = 0; i < sig_class_count_; i++)
            if (name_eq(sig_classes_[i].name, sig_classes_[i].name_len, name, name_len))
                return &sig_classes_[i];
        return nullptr;
    }

    /* Walk the token stream of one `def` header and record its parameters.
    ** Returns the first token after the closing ')'. */
    Token Compiler::scan_signature(Lexer &scan, const char *owner, int owner_len,
                                   const Token &name, uint8_t decorated)
    {
        if (owner && token_is(name, "__new__")) /* static without saying so: cls is a parameter */
            decorated |= kSigStatic;
        const bool static_method = (decorated & kSigStatic) != 0;
        SigParam tmp[kMaxSigParams];
        int n = 0;
        int generic_count = 0;
        bool usable = (decorated & (kSigDecorator | kSigProperty)) == 0;

        Token t = scan.next_token();
        if (t.type == TOK_LBRACKET) /* def f[T](x) */
        {
            while (t.type != TOK_RBRACKET && t.type != TOK_EOF && t.type != TOK_ERROR)
                t = scan.next_token();
            t = scan.next_token();
        }

        /* Generic type params: def f<T, U>(...). Counted separately from
        ** value params (generic_count), NOT stored in the value-param pool —
        ** a type argument at a call site is validated against generic_count,
        ** never mixed into keyword/positional value resolution. */
        if (t.type == TOK_LT)
        {
            for (;;)
            {
                t = scan.next_token();
                if (t.type != TOK_IDENTIFIER)
                {
                    usable = false;
                    break;
                }
                generic_count++;
                t = scan.next_token();
                if (t.type != TOK_COMMA)
                    break;
            }
            if (t.type == TOK_GT)
                t = scan.next_token();
            else
                usable = false;
        }

        if (t.type != TOK_LPAREN)
            return t; /* malformed — the real parser will report it */

        t = scan.next_token();
        bool first = !static_method; /* a static method has no receiver: its first parameter is a parameter */
        while (t.type != TOK_RPAREN && t.type != TOK_EOF && t.type != TOK_ERROR)
        {
            if (t.type == TOK_STAR)
            {
                usable = false; /* *args: positions stop being fixed */
                break;
            }
            if (first && owner && t.type == TOK_SELF)
            {
                /* explicit `self` is not a parameter */
                t = scan.next_token();
                if (t.type == TOK_COMMA)
                    t = scan.next_token();
                first = false;
                continue;
            }
            if (t.type != TOK_IDENTIFIER && t.type != TOK_UNDERSCORE)
            {
                usable = false;
                break;
            }

            const bool receiver = first && owner; /* the first parameter of a method is the receiver, whatever its name */
            SigParam p;
            p.name = t.start;
            p.name_len = t.length;
            p.has_default = false;
            p.default_negate = false;
            p.default_dynamic = false;
            p.default_tok = t;

            t = scan.next_token();

            /* Type hint: skip to the ',', '=' or ')' that closes it.  The
            ** hint may itself carry brackets (`list[int]`). */
            if (t.type == TOK_COLON)
            {
                int bracket = 0;
                t = scan.next_token();
                while (t.type != TOK_EOF && t.type != TOK_ERROR)
                {
                    if (t.type == TOK_LBRACKET || t.type == TOK_LPAREN)
                        bracket++;
                    else if (t.type == TOK_RBRACKET)
                        bracket--;
                    else if (t.type == TOK_RPAREN)
                    {
                        if (bracket == 0)
                            break;
                        bracket--;
                    }
                    else if (bracket == 0 && (t.type == TOK_COMMA || t.type == TOK_EQ))
                        break;
                    t = scan.next_token();
                }
            }

            if (t.type == TOK_EQ)
            {
                t = scan.next_token();
                if (t.type == TOK_MINUS)
                {
                    p.default_negate = true;
                    t = scan.next_token();
                }
                p.has_default = true;
                p.default_tok = t;
                const bool literal_start = t.type == TOK_INT || t.type == TOK_FLOAT || t.type == TOK_STRING ||
                                           t.type == TOK_TRUE || t.type == TOK_FALSE || t.type == TOK_NONE;
                t = scan.next_token();
                if (!literal_start || (t.type != TOK_COMMA && t.type != TOK_RPAREN))
                {
                    p.default_dynamic = true;
                    p.default_negate = false;
                    int depth = (p.default_tok.type == TOK_LPAREN || p.default_tok.type == TOK_LBRACKET ||
                                 p.default_tok.type == TOK_LBRACE) ? 1 : 0;
                    while (t.type != TOK_EOF && t.type != TOK_ERROR)
                    {
                        if (t.type == TOK_LPAREN || t.type == TOK_LBRACKET || t.type == TOK_LBRACE)
                            depth++;
                        else if (t.type == TOK_RPAREN || t.type == TOK_RBRACKET || t.type == TOK_RBRACE)
                        {
                            if (depth == 0)
                                break;
                            depth--;
                        }
                        else if (t.type == TOK_COMMA && depth == 0)
                            break;
                        t = scan.next_token();
                    }
                }
            }

            if (!receiver)
            {
                if (n < kMaxSigParams)
                    tmp[n] = p;
                n++;
            }
            first = false;

            if (t.type != TOK_COMMA)
                break;
            t = scan.next_token();
        }

        /* Skip whatever is left of the header (return hint, stray tokens). */
        while (t.type != TOK_RPAREN && t.type != TOK_EOF && t.type != TOK_ERROR &&
               t.type != TOK_NEWLINE)
            t = scan.next_token();
        if (t.type == TOK_RPAREN)
            t = scan.next_token();

        /* `-> Self` / `-> OwnClass` on a method: it returns its receiver. */
        bool returns_self = false;
        if (t.type == TOK_ARROW)
        {
            t = scan.next_token();
            if (owner && t.type == TOK_IDENTIFIER &&
                ((t.length == 4 && memcmp(t.start, "Self", 4) == 0) ||
                 name_eq(t.start, t.length, owner, owner_len)))
                returns_self = true;
        }

        if (n > kMaxSigParams)
            usable = false;

        /* A second `def` under the same key makes the position of a name
        ** unknowable — refuse keywords on both rather than guess. */
        for (int i = 0; i < sig_count_; i++)
        {
            FuncSig &e = sigs_[i];
            if (!name_eq(e.name, e.name_len, name.start, name.length))
                continue;
            if ((owner == nullptr) != (e.owner == nullptr))
                continue;
            if (owner && !name_eq(e.owner, e.owner_len, owner, owner_len))
                continue;
            e.takes_keywords = false;
            e.returns_self = false;
            e.decorated |= decorated;
            return t;
        }

        int keep = n > kMaxSigParams ? kMaxSigParams : n;
        if (!sig_reserve(1, keep))
            return t;

        FuncSig sig;
        sig.owner = owner;
        sig.owner_len = owner_len;
        sig.name = name.start;
        sig.name_len = name.length;
        sig.param_start = sig_param_count_;
        sig.param_count = keep;
        sig.generic_count = generic_count;
        sig.takes_keywords = usable;
        sig.returns_self = returns_self && decorated == 0;
        sig.decorated = decorated;
        for (int i = 0; i < keep; i++)
            sig_params_[sig_param_count_++] = tmp[i];
        sigs_[sig_count_++] = sig;
        return t;
    }

    bool Compiler::token_is(const Token &t, const char *text)
    {
        return t.type == TOK_IDENTIFIER && t.length == (int)strlen(text) && memcmp(t.start, text, (size_t)t.length) == 0;
    }

    /* Markers of the typing and abc modules that change nothing here: the method stays the plain one. */
    bool Compiler::is_marker_decorator(const Token &t)
    {
        return token_is(t, "abstractmethod") || token_is(t, "override") || token_is(t, "final") || token_is(t, "overload");
    }

    uint8_t Compiler::scan_decorator(Lexer &scan, Token &t)
    {
        Token name = scan.next_token();
        t = scan.next_token();
        bool dotted = false;
        while (name.type == TOK_IDENTIFIER && t.type == TOK_DOT)
        {
            dotted = true;
            name = scan.next_token();
            t = scan.next_token();
        }
        if (t.type != TOK_NEWLINE)
            return kSigDecorator;
        if (is_marker_decorator(name))
            return 0;
        if (dotted)
            return token_is(name, "setter") || token_is(name, "getter") || token_is(name, "deleter") ? kSigProperty
                                                                                                     : kSigDecorator;
        return token_is(name, "staticmethod")  ? kSigStatic
               : token_is(name, "classmethod") ? kSigClassMethod
               : token_is(name, "property")    ? kSigProperty
                                               : kSigDecorator;
    }

    /* Bases that say something to a type checker only. next: the token after the name. */
    bool Compiler::is_marker_base(const Token &name, const Token &next)
    {
        return token_is(name, "object") ||
               (next.type == TOK_LBRACKET && (token_is(name, "Generic") || token_is(name, "Protocol")));
    }

    /* The bases of a class, from its '(' in t to the ')': the one class_parent() takes, as it is written. */
    void Compiler::scan_parent(Lexer &scan, Token &t, const char *&parent, int32_t &parent_len)
    {
        int depth = 1;
        bool base_start = true, parent_is_abc = false;
        t = scan.next_token();
        while (t.type != TOK_EOF && t.type != TOK_ERROR && t.type != TOK_NEWLINE)
        {
            if (base_start && t.type == TOK_IDENTIFIER)
            {
                const Token first = t;
                Token name = t;
                t = scan.next_token();
                while (t.type == TOK_DOT)
                {
                    name = scan.next_token();
                    t = scan.next_token();
                }
                base_start = false;
                const bool abc = token_is(name, "ABC");
                if (t.type != TOK_EQ && !is_marker_base(name, t) && (!parent || (parent_is_abc && !abc)))
                {
                    parent = first.start;
                    parent_len = (int32_t)(name.start + name.length - first.start);
                    parent_is_abc = abc;
                }
                continue;
            }
            if (t.type == TOK_LPAREN || t.type == TOK_LBRACKET || t.type == TOK_LBRACE)
                depth++;
            else if (t.type == TOK_RPAREN || t.type == TOK_RBRACKET || t.type == TOK_RBRACE)
            {
                if (--depth == 0)
                    return;
            }
            base_start = depth == 1 && t.type == TOK_COMMA;
            t = scan.next_token();
        }
    }

    /* `__rmul__ = __mul__` in a class body: the class has the method under both names. */
    void Compiler::alias_signature(const char *owner, int owner_len, const Token &alias, const Token &method)
    {
        const FuncSig *found = nullptr;
        for (int i = 0; i < sig_count_; i++)
        {
            const FuncSig &e = sigs_[i];
            if (!e.owner || !name_eq(e.owner, e.owner_len, owner, owner_len))
                continue;
            if (name_eq(e.name, e.name_len, alias.start, alias.length))
                return;
            if (name_eq(e.name, e.name_len, method.start, method.length) && !(e.decorated & kSigProperty))
                found = &e;
        }
        if (!found)
            return;
        FuncSig sig = *found; /* the table may move */
        if (!sig_reserve(1, 0))
            return;
        sig.name = alias.start;
        sig.name_len = alias.length;
        sigs_[sig_count_++] = sig;
    }

    void Compiler::prescan_signatures(const char *source, const char *filename)
    {
        Lexer scan;
        scan.init(source, filename);

        /* Innermost classes and the depth their bodies live at. */
        static const int kMaxClassNest = 8;
        struct { const char *name; int32_t len; int body_depth; } stack[kMaxClassNest];
        int nest = 0;
        int depth = 0;

        /* "Returns self" analysis of the method body being scanned: every
        ** `return` in it must be literally `return self`, and the body's
        ** last statement at its own depth must be one too — then every
        ** path hands the receiver back. `yield`/`await` (the call does not
        ** produce the value) or a rebinding of `self` disqualify. Nested
        ** defs only ever make the answer more conservative. */
        int body_sig = -1;
        int body_depth = 0;
        bool body_all_self = true;
        bool body_last_self = false;
        bool body_any_return = false;
        TokenType prev_type = TOK_NEWLINE;
        uint8_t decorated = 0; /* kSig flags of the next def */

        Token t = scan.next_token();
        while (t.type != TOK_EOF && t.type != TOK_ERROR)
        {
            if (t.type == TOK_AT)
            {
                const bool at_stmt = prev_type == TOK_NEWLINE || prev_type == TOK_INDENT || prev_type == TOK_DEDENT;
                if (at_stmt) /* not `a @ b` */
                    decorated |= scan_decorator(scan, t);
                else
                    t = scan.next_token();
                prev_type = TOK_AT;
                continue;
            }
            /* a class written on one line had no block to end it */
            if (prev_type == TOK_NEWLINE && t.type != TOK_INDENT && t.type != TOK_NEWLINE)
                while (nest > 0 && depth < stack[nest - 1].body_depth)
                    nest--;
            if (t.type == TOK_INDENT)
            {
                depth++;
                prev_type = TOK_INDENT;
                t = scan.next_token();
                continue;
            }
            if (t.type == TOK_DEDENT)
            {
                if (depth > 0)
                    depth--;
                while (nest > 0 && depth < stack[nest - 1].body_depth)
                    nest--;
                if (body_sig >= 0 && depth < body_depth)
                {
                    if (body_any_return && body_all_self && body_last_self)
                        sigs_[body_sig].returns_self = true;
                    body_sig = -1;
                }
                prev_type = TOK_DEDENT;
                t = scan.next_token();
                continue;
            }
            if (body_sig >= 0 && depth >= body_depth)
            {
                bool stmt_start = prev_type == TOK_NEWLINE || prev_type == TOK_INDENT ||
                                  prev_type == TOK_DEDENT || prev_type == TOK_SEMICOLON;
                bool at_body_level = stmt_start && depth == body_depth;
                if (t.type == TOK_RETURN)
                {
                    body_any_return = true;
                    Token n1 = scan.next_token();
                    if (n1.type == TOK_SELF)
                    {
                        Token n2 = scan.next_token();
                        bool is_self = n2.type == TOK_NEWLINE || n2.type == TOK_EOF ||
                                       n2.type == TOK_DEDENT || n2.type == TOK_SEMICOLON;
                        if (!is_self)
                            body_all_self = false;
                        if (at_body_level)
                            body_last_self = is_self;
                        prev_type = TOK_SELF;
                        t = n2;
                        continue;
                    }
                    body_all_self = false;
                    if (at_body_level)
                        body_last_self = false;
                    prev_type = TOK_RETURN;
                    t = n1;
                    continue;
                }
                if (t.type == TOK_YIELD || t.type == TOK_AWAIT)
                    body_all_self = false;
                if (at_body_level)
                    body_last_self = false;
                if (stmt_start && t.type == TOK_SELF)
                {
                    Token n1 = scan.next_token();
                    if (n1.type == TOK_EQ)
                        body_all_self = false;
                    prev_type = TOK_SELF;
                    t = n1;
                    continue;
                }
            }
            if (t.type == TOK_IDENTIFIER && nest > 0 && depth == stack[nest - 1].body_depth &&
                (prev_type == TOK_NEWLINE || prev_type == TOK_INDENT || prev_type == TOK_DEDENT))
            {
                const Token alias = t;
                prev_type = TOK_IDENTIFIER;
                t = scan.next_token();
                if (t.type != TOK_EQ)
                    continue;
                prev_type = TOK_EQ;
                const Token method = scan.next_token();
                t = method;
                if (method.type != TOK_IDENTIFIER)
                    continue;
                prev_type = TOK_IDENTIFIER;
                t = scan.next_token();
                if (t.type == TOK_LPAREN && token_is(method, "property") && sig_reserve(1, 0))
                {
                    FuncSig sig = {};
                    sig.owner = stack[nest - 1].name;
                    sig.owner_len = stack[nest - 1].len;
                    sig.name = alias.start;
                    sig.name_len = alias.length;
                    sig.decorated = kSigProperty;
                    sigs_[sig_count_++] = sig;
                }
                else if (t.type == TOK_NEWLINE || t.type == TOK_SEMICOLON || t.type == TOK_EOF)
                    alias_signature(stack[nest - 1].name, stack[nest - 1].len, alias, method);
                continue;
            }
            if (depth > 0 && (t.type == TOK_LAMBDA || t.type == TOK_CLASS))
                has_nested_ = true;
            if (t.type == TOK_CLASS)
            {
                decorated = 0;
                Token cname = scan.next_token();
                if (cname.type != TOK_IDENTIFIER)
                {
                    t = cname;
                    continue;
                }
                if (nest > 0 && depth == stack[nest - 1].body_depth)
                    cname = nested_class_name(stack[nest - 1].name, stack[nest - 1].len, cname);
                const char *parent = nullptr;
                int32_t parent_len = 0;
                t = scan.next_token();
                if (t.type == TOK_LBRACKET) /* class Stack[T] */
                {
                    while (t.type != TOK_RBRACKET && t.type != TOK_EOF && t.type != TOK_ERROR)
                        t = scan.next_token();
                    t = scan.next_token();
                }
                if (t.type == TOK_LPAREN)
                    scan_parent(scan, t, parent, parent_len);
                if (nest < kMaxClassNest)
                {
                    stack[nest].name = cname.start;
                    stack[nest].len = cname.length;
                    stack[nest].body_depth = depth + 1;
                    nest++;
                }
                if (sig_class_count_ + 1 > sig_class_cap_)
                {
                    int cap = sig_class_cap_ ? sig_class_cap_ * 2 : 32;
                    SigClass *nc = (SigClass *)zen_alloc_now(gc_, (size_t)cap * sizeof(SigClass));
                    if (nc)
                    {
                        if (sig_classes_)
                        {
                            memcpy(nc, sig_classes_, (size_t)sig_class_count_ * sizeof(SigClass));
                            zen_free(gc_, sig_classes_, (size_t)sig_class_cap_ * sizeof(SigClass));
                        }
                        sig_classes_ = nc;
                        sig_class_cap_ = cap;
                    }
                }
                if (sig_class_count_ < sig_class_cap_)
                {
                    SigClass &c = sig_classes_[sig_class_count_++];
                    c.name = cname.start;
                    c.name_len = cname.length;
                    c.parent = parent;
                    c.parent_len = parent_len;
                }
                prev_type = TOK_IDENTIFIER;
                continue;
            }
            if (t.type == TOK_DEF)
            {
                bool is_async = prev_type == TOK_ASYNC;
                Token fname = scan.next_token();
                if (fname.type != TOK_IDENTIFIER)
                {
                    prev_type = TOK_DEF;
                    t = fname;
                    continue;
                }
                bool is_method = nest > 0 && depth == stack[nest - 1].body_depth;
                bool is_free = depth == 0;
                const uint8_t dec = decorated;
                decorated = 0;
                if (is_method)
                {
                    int before = sig_count_;
                    t = scan_signature(scan, stack[nest - 1].name, stack[nest - 1].len, fname, dec);
                    /* A duplicate def (nothing appended) or a coroutine is
                    ** left unknown. */
                    body_sig = (sig_count_ > before && !is_async) ? sig_count_ - 1 : -1;
                    body_depth = depth + 1;
                    body_all_self = dec == 0; /* a static or class method does not hand back an instance */
                    body_last_self = false;
                    body_any_return = false;
                }
                else if (is_free)
                    t = scan_signature(scan, nullptr, 0, fname, dec ? kSigDecorator : 0);
                else
                {
                    has_nested_ = true;
                    t = scan.next_token(); /* nested def: not addressable by name */
                }
                prev_type = TOK_IDENTIFIER;
                continue;
            }
            prev_type = t.type;
            t = scan.next_token();
        }
    }

    /* --- Resolving a call site to a signature --- */

    bool Compiler::receiver_class(int reg, const char *&name, int32_t &len, bool *exact) const
    {
        if (exact)
            *exact = false;
        if (state_->is_method && in_class_ && reg == 0 && !state_->receiver_not_self)
        {
            name = current_class_.start;
            len = current_class_.length;
            return true; /* self may be a subclass instance: not exact */
        }
        for (int i = 0; i < state_->local_count; i++)
        {
            if (state_->locals[i].reg == reg && state_->locals[i].has_type_hint)
            {
                name = state_->locals[i].type_hint.start;
                len = state_->locals[i].type_hint.length;
                if (exact)
                    *exact = state_->locals[i].type_exact;
                return true;
            }
        }
        return false;
    }

    /* One type in an annotation: None, a quoted type, or Name(.Name)*[...]. */
    void Compiler::skip_type_atom()
    {
        if (match(TOK_NONE) || match(TOK_STRING) || match(TOK_FSTRING))
            return;
        if (!match(TOK_IDENTIFIER))
        {
            skip_annotation_rest();
            return;
        }
        while (match(TOK_DOT)) consume(TOK_IDENTIFIER, "Expected type name.");
        if (match(TOK_LBRACKET))
        {
            int depth = 1;
            while (depth > 0 && !check(TOK_EOF))
            {
                if (match(TOK_LBRACKET)) depth++;
                else if (match(TOK_RBRACKET)) depth--;
                else advance();
            }
        }
    }

    /* `-> Type` after the parameters: None, `A | B`, `list[int] | None` are all read and dropped. */
    void Compiler::skip_return_type()
    {
        skip_type_atom();
        skip_nullable_suffix();
        skip_annotation_rest();
    }

    /* An annotation is any expression (`(int, float)`, `int or None`); past the forms the compiler learns from, the rest
    ** of it up to the `,`, `=`, `)`, `:` or end of line that closes it. */
    void Compiler::skip_annotation_rest()
    {
        int depth = 0;
        while (!check(TOK_EOF) && !check(TOK_NEWLINE) && !check(TOK_ERROR))
        {
            const TokenType t = current_.type;
            if (t == TOK_LPAREN || t == TOK_LBRACKET || t == TOK_LBRACE)
                depth++;
            else if (depth == 0 && (t == TOK_COMMA || t == TOK_EQ || t == TOK_RPAREN || t == TOK_COLON || t == TOK_SEMICOLON))
                return;
            else if (t == TOK_RPAREN || t == TOK_RBRACKET || t == TOK_RBRACE)
                depth--;
            advance();
        }
    }

    /* Returns true when a member other than None followed (a real union). */
    bool Compiler::skip_nullable_suffix()
    {
        if (match(TOK_QMARK))
            return false;
        bool real_union = false;
        while (match(TOK_PIPE))
        {
            if (!check(TOK_NONE))
                real_union = true;
            skip_type_atom();
        }
        return real_union;
    }

    void Compiler::set_local_type_hint(int reg, const Token &type_tok)
    {
        for (int i = state_->local_count - 1; i >= 0; i--)
        {
            if (state_->locals[i].reg == reg)
            {
                state_->locals[i].has_type_hint = true;
                state_->locals[i].type_hint = type_tok;
                state_->locals[i].type_inferred = false;
                state_->locals[i].type_exact = false;
                return;
            }
        }
    }

    void Compiler::set_global_type_hint(int gidx, const Token &type_tok)
    {
        /* A second annotation for the same global (re-annotated, or a
        ** second `def`-like redeclaration) replaces the first rather than
        ** growing the table — the most recent annotation wins, same as
        ** re-assigning any other compile-time fact about a name. */
        for (int i = 0; i < global_type_hint_count_; i++)
        {
            if (global_type_hints_[i].gidx == gidx)
            {
                global_type_hints_[i].type_tok = type_tok;
                global_type_hints_[i].has_class_type = true;
                global_type_hints_[i].inferred = false;
                global_type_hints_[i].exact = false;
                return;
            }
        }
        if (global_type_hint_count_ < kMaxGlobalTypeHints)
        {
            global_type_hints_[global_type_hint_count_].gidx = gidx;
            global_type_hints_[global_type_hint_count_].type_tok = type_tok;
            global_type_hints_[global_type_hint_count_].has_class_type = true;
            global_type_hints_[global_type_hint_count_].has_array_element_type = false;
            global_type_hints_[global_type_hint_count_].inferred = false;
            global_type_hints_[global_type_hint_count_].exact = false;
            global_type_hint_count_++;
        }
        /* Table full: silently not tracked — worst case obj.method<T>(...)
        ** on this particular global falls back to being read as a plain
        ** comparison, same as any other receiver with no known type. */
    }

    bool Compiler::global_type_hint(int gidx, const char *&name, int32_t &len, bool *exact) const
    {
        if (exact)
            *exact = false;
        for (int i = 0; i < global_type_hint_count_; i++)
        {
            if (global_type_hints_[i].gidx == gidx && global_type_hints_[i].has_class_type)
            {
                name = global_type_hints_[i].type_tok.start;
                len = global_type_hints_[i].type_tok.length;
                if (exact)
                    *exact = global_type_hints_[i].exact;
                return true;
            }
        }
        return false;
    }

    void Compiler::set_local_array_element_type(int reg, const Token &type_tok)
    {
        for (int i = state_->local_count - 1; i >= 0; i--)
        {
            if (state_->locals[i].reg == reg)
            {
                state_->locals[i].has_array_element_type = true;
                state_->locals[i].array_element_type = type_tok;
                return;
            }
        }
    }

    void Compiler::set_global_array_element_type(int gidx, const Token &type_tok)
    {
        for (int i = 0; i < global_type_hint_count_; i++)
        {
            if (global_type_hints_[i].gidx == gidx)
            {
                global_type_hints_[i].has_array_element_type = true;
                global_type_hints_[i].array_element_type = type_tok;
                return;
            }
        }
        if (global_type_hint_count_ < kMaxGlobalTypeHints)
        {
            GlobalTypeHint &hint = global_type_hints_[global_type_hint_count_++];
            hint.gidx = gidx;
            hint.has_class_type = false;
            hint.has_array_element_type = true;
            hint.array_element_type = type_tok;
        }
    }

    bool Compiler::array_element_class(int reg, const char *&name, int32_t &len) const
    {
        for (int i = 0; i < state_->local_count; i++)
        {
            const Local &local = state_->locals[i];
            if (local.reg == reg && local.has_array_element_type)
            {
                name = local.array_element_type.start;
                len = local.array_element_type.length;
                return true;
            }
        }
        if (!pending_subscript_receiver_valid_)
            return false;

        /* The bare array may be an upvalue; use its nearest lexical binding. */
        for (CompilerState *s = state_; s != nullptr; s = s->parent)
        {
            for (int i = s->local_count - 1; i >= 0; i--)
            {
                const Local &local = s->locals[i];
                if (identifiers_equal(local.name, pending_subscript_receiver_))
                {
                    if (!local.has_array_element_type)
                        return false;
                    name = local.array_element_type.start;
                    len = local.array_element_type.length;
                    return true;
                }
            }
        }
        char buf[256];
        int n = pending_subscript_receiver_.length < 255 ? pending_subscript_receiver_.length : 255;
        memcpy(buf, pending_subscript_receiver_.start, n);
        buf[n] = '\0';
        int gidx = find_global_slot(buf, n);
        if (gidx < 0)
            return false;
        for (int i = 0; i < global_type_hint_count_; i++)
        {
            const GlobalTypeHint &hint = global_type_hints_[i];
            if (hint.gidx == gidx && hint.has_array_element_type)
            {
                name = hint.array_element_type.start;
                len = hint.array_element_type.length;
                return true;
            }
        }
        return false;
    }

    bool Compiler::script_class_field(const char *cls, int32_t cls_len, ObjString *fname) const
    {
        if (in_class_ && name_eq(current_class_.start, current_class_.length, cls, cls_len))
            return lookup_class_field(fname) >= 0;
        for (int i = class_registry_count_ - 1; i >= 0; i--) /* the last binding of the name */
        {
            const ClassFieldRegistry &r = class_registry_[i];
            if (!name_eq(r.name.start, r.name.length, cls, cls_len))
                continue;
            for (int j = 0; j < r.count; j++)
                if (r.fields[j] == fname)
                    return true;
            return false;
        }
        return false;
    }

    int Compiler::registry_field_index(const char *cls, int32_t cls_len, ObjString *fname) const
    {
        /* The class being compiled is not in the registry yet: its fields
        ** seen so far are in class_field_table_. */
        if (in_class_ && name_eq(current_class_.start, current_class_.length, cls, cls_len))
            return lookup_class_field(fname);
        for (int i = 0; i < class_registry_count_; i++)
        {
            const ClassFieldRegistry &r = class_registry_[i];
            if (!name_eq(r.name.start, r.name.length, cls, cls_len))
                continue;
            for (int j = 0; j < r.count; j++)
                if (r.fields[j] == fname)
                    return j;
            return -1;
        }
        /* Not a script class: it may be an engine class registered through
        ** ClassBuilder, whose field_names are interned in the same GC table
        ** as the compiler's tokens (pointer compare, like the registry). */
        if (vm_)
        {
            char buf[256];
            int n = cls_len < 255 ? cls_len : 255;
            memcpy(buf, cls, n);
            buf[n] = '\0';
            int gidx = find_global_slot(buf, n);
            if (gidx >= 0 && is_class(vm_->get_global(gidx)))
            {
                ObjClass *klass = as_class(vm_->get_global(gidx));
                for (int j = 0; j < klass->num_fields; j++)
                    if (klass->field_names[j] == fname)
                        return j;
            }
        }
        return -1;
    }

    bool Compiler::native_property_of(const char *cls, int32_t cls_len, ObjString *fname) const
    {
        if (!vm_)
            return false;
        for (int hop = 0; hop < 8 /* = kMaxSigInherit */ && cls; hop++)
        {
            if (const FuncSig *s = find_signature(cls, cls_len, fname->chars, fname->length)) /* @property in this file */
                return (s->decorated & kSigProperty) != 0;
            const SigClass *c = find_sig_class(cls, cls_len);
            if (!c)
                break; /* not declared in this file: an engine class (or unknown) */
            cls = c->parent;
            cls_len = c->parent_len;
        }
        if (!cls)
            return false;
        char buf[256];
        int n = cls_len < 255 ? cls_len : 255;
        memcpy(buf, cls, n);
        buf[n] = '\0';
        int gidx = find_global_slot(buf, n);
        if (gidx < 0 || !is_class(vm_->get_global(gidx)))
            return false;
        return class_find_property(as_class(vm_->get_global(gidx)), fname) != nullptr;
    }

    void Compiler::note_field_class(int fidx, bool rhs_is_none)
    {
        if (fidx < 0 || fidx >= kMaxClassFields)
            return;
        uint8_t &st = class_field_class_state_[fidx];
        if (st == 3)
            return; /* declared in the class body: the annotation wins */
        if (last_expr_ctor_valid_)
        {
            if (st == 0)
            {
                class_field_class_[fidx] = last_expr_ctor_class_;
                st = 1;
            }
            else if (st == 1 && !identifiers_equal(class_field_class_[fidx], last_expr_ctor_class_))
                st = 2;
        }
        else if (!rhs_is_none)
            st = 2;
    }

    bool Compiler::field_class_guess(const char *cls, int32_t cls_len, int fidx, Token &out) const
    {
        if (fidx < 0 || fidx >= kMaxClassFields)
            return false;
        if (in_class_ && name_eq(current_class_.start, current_class_.length, cls, cls_len))
        {
            if (fidx >= class_field_count_ ||
                (class_field_class_state_[fidx] != 1 && class_field_class_state_[fidx] != 3))
                return false;
            out = class_field_class_[fidx];
            return true;
        }
        for (int i = 0; i < class_registry_count_; i++)
        {
            const ClassFieldRegistry &r = class_registry_[i];
            if (!name_eq(r.name.start, r.name.length, cls, cls_len))
                continue;
            if (fidx >= r.count || (r.field_class_state[fidx] != 1 && r.field_class_state[fidx] != 3))
                return false;
            out = r.field_class[fidx];
            return true;
        }
        return false;
    }

    bool Compiler::receiver_static_class(int reg, const char *&name, int32_t &len, bool *exact) const
    {
        if (exact)
            *exact = false;
        if (reg == typed_subscript_reg_)
        {
            name = typed_subscript_class_.start;
            len = typed_subscript_class_.length;
            return true;
        }
        if (reg == typed_call_reg_)
        {
            name = typed_call_class_.start;
            len = typed_call_class_.length;
            if (exact)
                *exact = typed_call_exact_;
            return true;
        }
        if (receiver_class(reg, name, len, exact))
            return true;
        /* Fall back to a global's class-type annotation, ONLY when this
        ** dot_expr's receiver is literally the bare name the Pratt loop
        ** just saw (pending_receiver_) — a temporary/expression result in
        ** the same register has no such name and must not borrow one. */
        if (!pending_receiver_valid_)
            return false;
        /* A bare receiver can be an upvalue. Find the nearest matching local
        ** in the lexical chain without calling resolve_upvalue() (which has
        ** side effects). Its annotation remains true after the closure has
        ** captured it; importantly, an unannotated nearer local still
        ** shadows a similarly named annotated global. */
        for (CompilerState *s = state_; s != nullptr; s = s->parent)
        {
            for (int i = s->local_count - 1; i >= 0; i--)
            {
                if (identifiers_equal(s->locals[i].name, pending_receiver_))
                {
                    if (!s->locals[i].has_type_hint)
                        return false;
                    name = s->locals[i].type_hint.start;
                    len = s->locals[i].type_hint.length;
                    if (exact)
                        *exact = s->locals[i].type_exact;
                    return true;
                }
            }
        }
        char buf[256];
        int n = pending_receiver_.length < 255 ? pending_receiver_.length : 255;
        memcpy(buf, pending_receiver_.start, n);
        buf[n] = '\0';
        int gidx = find_global_slot(buf, n);
        if (gidx < 0)
            return false;
        return global_type_hint(gidx, name, len, exact);
    }

    bool Compiler::native_generic_method_arity(const char *cls_name, int32_t cls_len,
                                               const Token &method, int &out_arity) const
    {
        char buf[256];
        int n = cls_len < 255 ? cls_len : 255;
        memcpy(buf, cls_name, n);
        buf[n] = '\0';

        int gidx = find_global_slot(buf, n);
        if (gidx < 0)
            return false;
        Value cls_val = vm_->get_global(gidx);
        if (!is_class(cls_val))
            return false;
        ObjClass *klass = as_class(cls_val);

        int slot = vm_->find_selector(method.start, method.length);
        if (slot < 0)
            return false;

        for (ObjClass *search = klass; search != nullptr; search = search->parent)
        {
            if (slot >= search->vtable_size)
                continue;
            Value mval = search->vtable[slot];
            if (is_nil(mval))
                continue;
            if (!is_native(mval))
                return false; /* a script method shadows/overrides — not this path */
            ObjNative *nat = as_native(mval);
            if (nat->generic_arity <= 0)
                return false;
            out_arity = nat->generic_arity;
            return true;
        }
        return false;
    }

    bool Compiler::native_generic_method_any(const Token &method, int &out_arity) const
    {
        int slot = vm_->find_selector(method.start, method.length);
        if (slot < 0)
            return false;
        const int count = vm_->num_globals();
        for (int g = 0; g < count; g++)
        {
            Value cls_val = vm_->get_global(g);
            if (!is_class(cls_val))
                continue;
            ObjClass *klass = as_class(cls_val);
            if (slot >= klass->vtable_size)
                continue;
            Value mval = klass->vtable[slot];
            if (!is_native(mval))
                continue;
            ObjNative *nat = as_native(mval);
            if (nat->generic_arity <= 0)
                continue;
            out_arity = nat->generic_arity;
            return true;
        }
        return false;
    }

    /* Look up `name` on `owner`, then on what `owner` inherits from. */
    static const int kMaxSigInherit = 8;

    /* Fallback for a receiver with no static type: if exactly one class in
    ** the file declares a method by this name, its parameter names are the
    ** only ones a keyword could have meant.  Two classes declaring it makes
    ** the position of a name unknowable, and the call site says so rather
    ** than picking one. */
    const FuncSig *Compiler::unique_method_signature(const Token &method) const
    {
        const FuncSig *found = nullptr;
        for (int i = 0; i < sig_count_; i++)
        {
            const FuncSig &s = sigs_[i];
            if (!s.owner || !name_eq(s.name, s.name_len, method.start, method.length))
                continue;
            if (found)
                return nullptr; /* ambiguous */
            found = &s;
        }
        return found;
    }

    const FuncSig *Compiler::method_signature(int recv_reg, const Token &method, bool *guessed) const
    {
        const char *cls = nullptr;
        int32_t cls_len = 0;
        if (guessed)
            *guessed = false;
        if (!receiver_class(recv_reg, cls, cls_len))
        {
            const FuncSig *u = unique_method_signature(method);
            if (u && guessed)
                *guessed = true;
            return u;
        }

        for (int hop = 0; hop < kMaxSigInherit && cls; hop++)
        {
            const FuncSig *s = find_signature(cls, cls_len, method.start, method.length);
            if (s)
                return s;
            const SigClass *c = find_sig_class(cls, cls_len);
            if (!c || !c->parent)
            {
                const FuncSig *u = unique_method_signature(method);
                if (u && guessed)
                    *guessed = true;
                return u;
            }
            cls = c->parent;
            cls_len = c->parent_len;
        }
        return nullptr;
    }

    const FuncSig *Compiler::super_signature(const Token &method) const
    {
        if (!in_class_ || !class_has_parent_)
            return nullptr;
        const char *cls = current_class_parent_.start;
        int32_t cls_len = current_class_parent_.length;
        for (int hop = 0; hop < kMaxSigInherit && cls; hop++)
        {
            const FuncSig *s = find_signature(cls, cls_len, method.start, method.length);
            if (s)
                return s;
            const SigClass *c = find_sig_class(cls, cls_len);
            if (!c || !c->parent)
                return nullptr;
            cls = c->parent;
            cls_len = c->parent_len;
        }
        return nullptr;
    }

    /* A bare `name(...)`: either a free function, or a class, in which case
    ** the arguments are its init()'s. */
    const FuncSig *Compiler::callee_signature()
    {
        if (!pending_callee_valid_)
            return nullptr;
        const Token &n = pending_callee_;

        /* A local or upvalue of the same name shadows the declaration the
        ** pre-scan saw, and we cannot know what it holds. */
        if (resolve_local(state_, n) != -1 || class_body_field(n) >= 0 || class_body_method(n))
            return nullptr;

        const FuncSig *s = find_signature(nullptr, 0, n.start, n.length);
        if (s)
            return s;

        if (find_sig_class(n.start, n.length))
        {
            const char *cls = n.start;
            int32_t cls_len = n.length;
            for (int hop = 0; hop < kMaxSigInherit && cls; hop++)
            {
                const FuncSig *init = find_signature(cls, cls_len, "__init__", 8);
                if (init)
                    return init;
                const SigClass *c = find_sig_class(cls, cls_len);
                if (!c || !c->parent)
                    return nullptr;
                cls = c->parent;
                cls_len = c->parent_len;
            }
        }
        return nullptr;
    }

    const FuncSig *Compiler::find_method_in_chain(const char *cls, int32_t cls_len,
                                                  const Token &method) const
    {
        for (int hop = 0; hop < kMaxSigInherit && cls; hop++)
        {
            const FuncSig *s = find_signature(cls, cls_len, method.start, method.length);
            if (s)
                return s;
            const SigClass *c = find_sig_class(cls, cls_len);
            if (!c || !c->parent)
                return nullptr;
            cls = c->parent;
            cls_len = c->parent_len;
        }
        return nullptr;
    }

    /* Does any class in this file that descends from `cls` declare `method`
    ** itself? If so, a receiver that is only known to be *some* `cls` may
    ** run the override, and nothing the base declaration promises (such as
    ** returning self) can be assumed of it. */
    bool Compiler::method_overridden_below(const char *cls, int32_t cls_len,
                                           const Token &method) const
    {
        for (int i = 0; i < sig_class_count_; i++)
        {
            const SigClass &c = sig_classes_[i];
            if (name_eq(c.name, c.name_len, cls, cls_len))
                continue;
            const char *p = c.parent;
            int32_t plen = c.parent_len;
            bool descends = false;
            for (int hop = 0; hop < kMaxSigInherit && p; hop++)
            {
                if (name_eq(p, plen, cls, cls_len))
                {
                    descends = true;
                    break;
                }
                const SigClass *pc = find_sig_class(p, plen);
                if (!pc)
                    break;
                p = pc->parent;
                plen = pc->parent_len;
            }
            if (descends && find_signature(c.name, c.name_len, method.start, method.length))
                return true;
        }
        return false;
    }

    /* A bare name that is a class declared in this file, shadowed by no
    ** local or enclosing local, and not also the name of a free def. */
    bool Compiler::known_script_class(const Token &name)
    {
        if (class_body_field(name) >= 0 || class_body_method(name))
            return false;
        for (CompilerState *s = state_; s != nullptr; s = s->parent)
        {
            for (int i = s->local_count - 1; i >= 0; i--)
                if (identifiers_equal(s->locals[i].name, name))
                    return false;
        }
        if (find_signature(nullptr, 0, name.start, name.length))
            return false;
        if (find_sig_class(name.start, name.length) != nullptr)
            return true;
        /* Engine classes come from ClassBuilder before the script compiles,
        ** so they are visible in the VM globals. Treating them like script
        ** classes lets e.x / e.m() use the IDXC / INVOKE_VT opcodes; those
        ** are checked at runtime, so a rebound global still behaves. */
        if (vm_)
        {
            char buf[256];
            int n = name.length < 255 ? name.length : 255;
            memcpy(buf, name.start, n);
            buf[n] = '\0';
            int gidx = find_global_slot(buf, n);
            if (gidx >= 0 && is_class(vm_->get_global(gidx)))
                return true;
        }
        return false;
    }

    void Compiler::infer_assigned_class_local(int reg)
    {
        for (int i = state_->local_count - 1; i >= 0; i--)
        {
            Local &l = state_->locals[i];
            if (l.reg != reg)
                continue;
            if (l.has_type_hint && !l.type_inferred)
                return; /* an annotation is the user's promise; keep it */
            if (last_expr_ctor_valid_ && !l.captured)
            {
                l.has_type_hint = true;
                l.type_hint = last_expr_ctor_class_;
                l.type_inferred = true;
                l.type_exact = true;
            }
            else
            {
                l.has_type_hint = false;
                l.type_inferred = false;
                l.type_exact = false;
            }
            return;
        }
    }

    void Compiler::infer_assigned_class_global(int gidx)
    {
        bool written_in_fn = fn_written_globals_full_;
        for (int i = 0; i < fn_written_global_count_; i++)
            if (fn_written_globals_[i] == gidx)
                written_in_fn = true;
        bool infer = last_expr_ctor_valid_ && !written_in_fn;
        for (int i = 0; i < global_type_hint_count_; i++)
        {
            GlobalTypeHint &h = global_type_hints_[i];
            if (h.gidx != gidx)
                continue;
            if (h.has_class_type && !h.inferred)
                return;
            h.has_class_type = infer;
            h.inferred = infer;
            h.exact = infer;
            if (infer)
                h.type_tok = last_expr_ctor_class_;
            return;
        }
        if (!infer || global_type_hint_count_ >= kMaxGlobalTypeHints)
            return;
        GlobalTypeHint &h = global_type_hints_[global_type_hint_count_++];
        h.gidx = gidx;
        h.type_tok = last_expr_ctor_class_;
        h.has_class_type = true;
        h.has_array_element_type = false;
        h.inferred = true;
        h.exact = true;
    }

    void Compiler::note_global_written_in_function(int gidx)
    {
        if (state_->parent == nullptr)
            return;
        for (int i = 0; i < fn_written_global_count_; i++)
            if (fn_written_globals_[i] == gidx)
                return;
        if (fn_written_global_count_ < kMaxFnWrittenGlobals)
            fn_written_globals_[fn_written_global_count_++] = gidx;
        else
            fn_written_globals_full_ = true;
        for (int i = 0; i < global_type_hint_count_; i++)
        {
            GlobalTypeHint &h = global_type_hints_[i];
            if (h.gidx == gidx && h.inferred)
            {
                h.has_class_type = false;
                h.inferred = false;
                h.exact = false;
            }
        }
    }

    int Compiler::sig_param_index(const FuncSig *sig, const Token &name) const
    {
        for (int i = 0; i < sig->param_count; i++)
        {
            const SigParam &p = sig_params_[sig->param_start + i];
            if (name_eq(p.name, p.name_len, name.start, name.length))
                return i;
        }
        return -1;
    }

    void Compiler::emit_sig_default(const SigParam &p, int reg)
    {
        if (p.default_dynamic)
        {
            state_->emitter.emit_abx(OP_LOADK, reg, default_marker_constant(), p.default_tok.line);
            return;
        }
        switch (p.default_tok.type)
        {
        case TOK_INT:
        {
            const int64_t v = int_literal(p.default_tok, p.default_negate);
            if (v >= -32768 && v <= 32767)
                state_->emitter.emit_asbx(OP_LOADI, reg, (int)v, p.default_tok.line);
            else
            {
                int ki = state_->emitter.add_constant(val_int(v));
                state_->emitter.emit_abx(OP_LOADK, reg, ki, p.default_tok.line);
            }
            break;
        }
        case TOK_FLOAT:
        {
            double v = token_float_value(p.default_tok);
            if (p.default_negate)
                v = -v;
            int ki = state_->emitter.add_constant(val_float(v));
            state_->emitter.emit_abx(OP_LOADK, reg, ki, p.default_tok.line);
            break;
        }
        case TOK_STRING:
            string_literal(p.default_tok, reg);
            break;
        case TOK_TRUE:
        case TOK_FALSE:
        case TOK_NONE:
            literal(p.default_tok, reg);
            break;
        default:
            error("Default value of skipped parameter is not a literal.");
            state_->emitter.emit_abc(OP_LOADNIL, reg, 0, 0, p.default_tok.line);
            break;
        }
    }

} /* namespace zen */
