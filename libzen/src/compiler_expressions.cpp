/*
** compiler_expressions.cpp — Pratt expression parser.
**
** Handles: number, string, identifier, unary, binary, comparisons,
** logical and/or, function calls, subscript, dot access, array/map literals.
*/

#include "compiler.h"
#include "name_tables.h"
#include <cctype>

namespace zen
{
    /* OP_NEWARRAY or OP_NEWTUPLE at `at` makes room for `count` values inside the list (a literal whose size is known). */
    static void size_array_literal(Emitter &e, int at, int count)
    {
        if (count > 0 && count <= kArrayLiteralInline)
            e.patch_b_at(at, count);
    }


    /* =========================================================
    ** Top-level expression entry point
    ** ========================================================= */

    int Compiler::expression(int dest)
    {
        return parse_precedence(PREC_ASSIGNMENT + 1, dest);
    }

    /* The value of an assignment: `a = b = v`, and a tuple without parentheses (`t = 1, 2`). */
    int Compiler::chain_expression(int dest)
    {
        const int first = check(TOK_STAR) ? -1 : parse_precedence(PREC_ASSIGNMENT, dest);
        return check(TOK_COMMA) || first < 0 ? tuple_items(first, dest, false) : first;
    }

    /* An expression where Python also takes a tuple without parentheses: return, yield, the iterable of a `for`. */
    int Compiler::tuple_expression(int dest)
    {
        const int first = check(TOK_STAR) ? -1 : expression(dest);
        return check(TOK_COMMA) || first < 0 ? tuple_items(first, dest, false) : first;
    }

    /* One item of a list or a tuple: its value goes on the list, `*xs` puts all of xs. The number of values known. */
    int Compiler::display_item(int list)
    {
        const bool star = match(TOK_STAR);
        const int item = star ? parse_precedence(PREC_BITOR, -1) : expression(-1);
        if (star)
            state_->emitter.emit_abc(OP_COLD, list, item, COLD_EXTEND, previous_.line);
        else
            state_->emitter.emit_abc(OP_APPEND, list, item, 0, previous_.line);
        free_reg(item);
        return star ? 0 : 1;
    }

    /* A tuple, once the comma after its first item is seen (first: the register of that item; -1: it starts with a
    ** star, which is not read yet). */
    int Compiler::tuple_items(int first, int dest, bool parens)
    {
        const int line = previous_.line;
        /* Array reg must differ from the first item's to avoid overwriting it */
        const int reg = alloc_reg();
        const int new_at = state_->emitter.current_offset();
        state_->emitter.emit_abc(OP_NEWTUPLE, reg, 0, 0, line);
        int count = 1;
        if (first >= 0)
            state_->emitter.emit_abc(OP_APPEND, reg, first, 0, line);
        else
        {
            count = display_item(reg);
            if (!check(TOK_COMMA))
                error("can't use starred expression here");
        }
        while (match(TOK_COMMA))
        {
            if (tuple_ends())
                break; /* trailing comma */
            count += display_item(reg);
        }
        if (parens)
            consume(TOK_RPAREN, "Expected ')' after tuple.");
        size_array_literal(state_->emitter, new_at, count);
        int result = reg;
        if (dest >= 0 && dest != reg)
        {
            emit_move(dest, reg);
            free_reg(reg);
            result = dest;
        }
        /* The first element's temporary sits just under the array and
        ** nothing frees it any more: a tuple of tuples (or a long list
        ** of them) would burn two registers per tuple until the function
        ** ran out.  Hand the array down into that register. */
        else if (first >= 0 && first == reg - 1 && first != dest && !is_local_reg(first))
        {
            emit_move(first, reg);
            free_reg(reg);
            result = first;
        }
        return result;
    }

    bool Compiler::tuple_ends() const
    {
        switch (current_.type)
        {
        case TOK_NEWLINE: case TOK_SEMICOLON: case TOK_EOF: case TOK_DEDENT: case TOK_EQ: case TOK_COLON:
        case TOK_RPAREN: case TOK_RBRACKET: case TOK_RBRACE:
            return true;
        default:
            return false;
        }
    }

    /* After the '(' that starts an operand: a tuple, a generator expression, or an expression in parentheses. */
    int Compiler::paren_expr(int dest)
    {
        const int line = previous_.line;
        /* sum((x for x in xs)): the call it is the argument of reads all of it (see argument_list) */
        const bool eager = previous_.start == eager_generator_at_;
        eager_generator_at_ = nullptr;
        if (match(TOK_RPAREN)) /* () */
        {
            int reg = (dest >= 0) ? dest : alloc_reg();
            state_->emitter.emit_abc(OP_NEWTUPLE, reg, 0, 0, line);
            return reg;
        }
        const LexerState body_lex = lexer_.save_state();
        const Token body_cur = current_, body_prev = previous_;
        const int start = state_->emitter.current_offset();
        const int regs = state_->next_reg;
        const int globals = vm_->num_globals();
        if (check(TOK_STAR))
            return tuple_items(-1, dest, true);
        const int r = expression(dest);
        if (check(TOK_COMMA))
            return tuple_items(r, dest, true);
        if (check(TOK_FOR))
        {
            state_->emitter.shrink_to(start);
            state_->next_reg = regs;
            vm_->shrink_globals(globals);
            const int g = generator_expression(dest, eager, body_lex, body_cur, body_prev);
            consume(TOK_RPAREN, "Expected ')' after the generator expression.");
            return g;
        }
        consume(TOK_RPAREN, "Expected ')' after expression.");
        return r;
    }

    /* The argument of next(), iter() or len(): `next(x for x in xs if x > 3)` takes the generator without its own
    ** parentheses. */
    int Compiler::only_argument()
    {
        const LexerState body_lex = lexer_.save_state();
        const Token body_cur = current_, body_prev = previous_;
        const int start = state_->emitter.current_offset();
        const int regs = state_->next_reg;
        const int globals = vm_->num_globals();
        const int r = expression(-1);
        if (!check(TOK_FOR))
            return r;
        state_->emitter.shrink_to(start);
        state_->next_reg = regs;
        vm_->shrink_globals(globals);
        return generator_expression(-1, false, body_lex, body_cur, body_prev);
    }

    /* `body for targets in iterable ...` where a value is wanted. On entry current_ is the first `for`, and the code of
    ** the body, read once to find it, is gone. It becomes a hidden generator function called at once, with the first
    ** iterable for argument: that one is evaluated here and now, as in Python. as_list: whoever takes the value reads
    ** all of it before anything else runs, so the list with the same items does, without a fiber. */
    int Compiler::generator_expression(int dest, bool as_list, const LexerState &body_lex, Token body_cur, Token body_prev)
    {
        const int line = current_.line;
        if (as_list)
        {
            const int reg = alloc_reg();
            state_->emitter.emit_abc(OP_NEWARRAY, reg, 0, 0, line);
            comprehension_into(reg, 0, body_lex, body_cur, body_prev, line);
            state_->next_reg = reg + 1;
            if (dest < 0 || dest == reg)
                return reg;
            emit_move(dest, reg);
            free_reg(reg);
            return dest;
        }

        const int base = alloc_reg(); /* the function; then its result, the generator */
        const int arg = alloc_reg();
        const LexerState for_lex = lexer_.save_state();
        const Token for_cur = current_, for_prev = previous_;
        advance();
        skip_for_targets();
        consume(TOK_IN, "Expected 'in' after variable name.");
        const int it = parse_precedence(PREC_OR, arg);
        if (it != arg)
            emit_move(arg, it);
        state_->next_reg = arg + 1;
        const OperandSnapshot after = {lexer_.save_state(), previous_, current_, 0};
        if (abort_parse_ || function_nesting_too_deep())
            return base;
        lexer_.restore_state(for_lex);
        current_ = for_cur;
        previous_ = for_prev;

        CompilerState fn_state;
        fn_state.parent = state_;
        fn_state.function = new_func(gc_);
        fn_state.emitter = Emitter(gc_);
        fn_state.local_count = 0;
        fn_state.scope_depth = 0;
        fn_state.next_reg = 0;
        fn_state.max_reg = 0;
        fn_state.upvalue_count = 0;
        fn_state.loop_depth = 0;
        fn_state.is_method = false;
        fn_state.is_generator = true;
        fn_state.global_count = 0;
        fn_state.emitter.begin("<genexpr>", 1, current_file_);
        fn_state.fn_name = "<genexpr>";
        fn_state.start_line = line;

        const OtherFunction other(*this);
        CompilerState *enclosing = state_;
        state_ = &fn_state;
        begin_scope();
        Token hidden = for_cur;
        hidden.type = TOK_IDENTIFIER;
        hidden.start = ".0"; /* the name CPython gives it; no source can write it */
        hidden.length = 2;
        add_local(hidden);
        comprehension_into(-1, 3, body_lex, body_cur, body_prev, line, &after);
        state_->emitter.emit_abc(OP_RETURNNIL, 0, 1, 0, line);
        check_operands();

        ObjFunc *fn = state_->emitter.end(state_->max_reg);
        fn->arity = 1;
        fn->is_generator = true;
        const int nuv = state_->upvalue_count;
        fn->upvalue_count = nuv;
        if (nuv > 0)
        {
            fn->upval_descs = (UpvalDesc *)zen_alloc(gc_, nuv * sizeof(UpvalDesc));
            for (int i = 0; i < nuv; i++)
            {
                fn->upval_descs[i].index = (uint8_t)state_->upvalues[i].index;
                fn->upval_descs[i].is_local = state_->upvalues[i].is_local ? 1 : 0;
            }
        }
        store_locvars(fn);
        state_ = enclosing;

        state_->emitter.emit_abx(OP_CLOSURE, base, state_->emitter.add_constant(val_obj((Obj *)fn)), line);
        state_->emitter.emit_abc(OP_CALL, base, 1, 1, line);
        free_reg(arg);
        if (dest < 0 || dest == base)
            return base;
        emit_move(dest, base);
        free_reg(base);
        return dest;
    }

    int Compiler::statement_expression(int dest)
    {
        return parse_precedence(PREC_STATEMENT, dest);
    }

    /* =========================================================
    ** Pratt parser: precedence climbing
    ** ========================================================= */

    /* All expression recursion funnels through here — nested parens,
    ** brackets, braces, calls, everything. One depth guard at the funnel
    ** turns what was a C stack overflow (SIGSEGV) into a clean compile
    ** error. 200 is far beyond hand-written code and far below the stack:
    ** the wasm build crashed at ~6000 frames on an 8MB stack. */
    static constexpr int kMaxExprDepth = 200;

    int Compiler::parse_precedence(int prec, int dest)
    {
        /* Once an error is raised, do not descend again. Several literals
        ** (map/set, comprehensions) roll the lexer back and re-parse the
        ** first sub-expression a different way; on malformed input that
        ** retry, driven off a failed parse, is what turned `{{{{...` into an
        ** exponential/endless reparse. Bailing here stops it — the compiler
        ** discards the result on had_error_ regardless. */
        if (panic_mode_ || abort_parse_)
            return dest >= 0 ? dest : alloc_reg();
        if (++expr_depth_ > kMaxExprDepth)
        {
            expr_depth_--;
            error("Expression nested too deeply.");
            abort_parse_ = true; /* unrecoverable: stop the whole parse */
            return dest >= 0 ? dest : alloc_reg();
        }
        int reg = parse_precedence_inner(prec, dest);
        expr_depth_--;
        return reg;
    }

    int Compiler::parse_precedence_inner(int prec, int dest)
    {
        /* Snapshot before consuming anything: `a if c else b` needs to
        ** re-parse `a` inside the true branch, and by the time the `if` is
        ** seen both the tokens and the code for `a` are already behind us. */
        const LexerState operand_lex = lexer_.save_state();
        const Token operand_prev = previous_;
        const Token operand_curr = current_;
        const int operand_code = state_->emitter.current_offset();

        const OperandSnapshot operand_snap = {operand_lex, operand_prev,
                                              operand_curr, operand_code};

        advance();
        Token token = previous_;

        /* Prefix. A local that is the left operand of an operator, or the
        ** object of a field/subscript access, is read where it lives: the
        ** operator or access that follows writes `dest` itself, so copying
        ** the local into `dest` first would only add a MOVE (and lose the
        ** local's static type on the way). */
        int prefix_dest = dest;
        if (dest >= 0 && token.type == TOK_IDENTIFIER &&
            (local_operand_reads_in_place(token) ||
             (current_.type == TOK_LPAREN && dest != fresh_local_reg_ && resolve_local(state_, token) == -1)))
            prefix_dest = -1;
        const AssignLevel can_assign = prec <= PREC_STATEMENT    ? kStatementAssign
                                       : prec == PREC_ASSIGNMENT ? kChainAssign
                                                                 : kNoAssign;
        int reg = prefix_rule(token, prefix_dest, can_assign);
        if (had_error_)
            return reg;
        last_expr_ctor_valid_ = false;

        /* `name(` is the only shape whose callee still has a name at the
        ** point call_expr() runs — remember it for keyword resolution. */
        bool bare_name = token.type == TOK_IDENTIFIER;

        /* Infix — keep parsing while the next operator binds tighter */
        for (;;)
        {
            if (del_stop_at_ && current_.start == del_stop_at_)
                break;
            /* Generic call: fn<Type>(args).  Only treat '<' as generic syntax
            ** when (a) its complete shape is <Identifier[, Identifier]*>( and
            ** (b) `fn` is a name the compiler already knows is a def/method —
            ** never a plain variable.  (b) is what keeps `f<T, U>(h)` from
            ** being read as a generic call when `f` merely happens to hold an
            ** int: without it, punctuation alone can't tell a real generic
            ** call apart from `f < T, U > (h)` (two chained comparisons in a
            ** parenthesized tuple written without spaces by habit). */
            if (current_.type == TOK_LT && bare_name)
            {
                pending_callee_valid_ = true;
                pending_callee_ = token;
                const FuncSig *maybe_sig = callee_signature();
                pending_callee_valid_ = false;
                if (generic_call_ahead(maybe_sig != nullptr))
                {
                    pending_callee_valid_ = true;
                    pending_callee_ = token;
                    bare_name = false;
                    reg = generic_call_expr(reg, dest);
                    pending_callee_valid_ = false;
                    last_expr_ctor_valid_ = false;
                    if (had_error_)
                        return reg;
                    continue;
                }
            }

            int infix_prec = get_precedence(current_.type);

            /* 'not in' compound operator at PREC_COMPARISON */
            if (current_.type == TOK_NOT && infix_prec == PREC_NONE)
            {
                /* Peek if next would be 'in' — treat as PREC_COMPARISON */
                LexerState ls = lexer_.save_state();
                Token saved_cur = current_;
                advance(); /* consume 'not' */
                if (current_.type == TOK_IN && PREC_COMPARISON >= prec)
                {
                    /* 'not in' is the operator — hand to infix_rule with op=TOK_NOT */
                    Token op = previous_; /* the 'not' token */
                    reg = infix_rule(op, reg, dest, &operand_snap);
                    last_expr_ctor_valid_ = false;
                    if (had_error_)
                        return reg;
                    continue;
                }
                /* Not 'not in' — restore and break */
                lexer_.restore_state(ls);
                current_ = saved_cur;
                break;
            }
            if (infix_prec < prec)
                break;
            advance();
            Token op = previous_;
            pending_callee_valid_ = bare_name && op.type == TOK_LPAREN;
            pending_callee_ = token;
            /* `name.field` — remember the bare name so dot_expr() can look
            ** it up in the global class-type-hint table when it isn't a
            ** local with a type hint (receiver_class() only knows locals).
            ** Same idea as pending_callee_, one hop earlier. */
            pending_receiver_valid_ = bare_name && op.type == TOK_DOT;
            pending_receiver_ = token;
            pending_subscript_receiver_valid_ = bare_name && op.type == TOK_LBRACKET;
            pending_subscript_receiver_ = token;
            bare_name = false;
            reg = infix_rule(op, reg, dest, &operand_snap, can_assign);
            /* Only a call can leave "this was ClassName(...)" standing. */
            if (op.type != TOK_LPAREN)
                last_expr_ctor_valid_ = false;
            pending_callee_valid_ = false;
            pending_receiver_valid_ = false;
            pending_subscript_receiver_valid_ = false;
            if (had_error_)
                return reg;
        }

        return reg;
    }

    /* =========================================================
    ** Prefix rules
    ** ========================================================= */

    int Compiler::prefix_rule(Token token, int dest, AssignLevel can_assign)
    {
        switch (token.type)
        {
        case TOK_INT:
        case TOK_FLOAT:
            return number(token, dest);
        case TOK_STRING:
            return string_literal(token, dest);
        case TOK_FSTRING:
            return fstring_literal(token, dest);
        case TOK_TRUE:
        case TOK_FALSE:
        case TOK_NONE:
            return literal(token, dest);
        case TOK_IDENTIFIER:
        case TOK_UNDERSCORE:
            return variable(token, dest, can_assign);
        case TOK_SELF:
            return variable(token, dest, kNoAssign);
        case TOK_SUPER:
            return super_expr(dest);
        case TOK_PLUS:
        case TOK_MINUS:
        case TOK_TILDE:
        case TOK_NOT:
            return unary(token, dest);
        case TOK_LPAREN:
            return paren_expr(dest);
        case TOK_LBRACKET:
            return array_literal(dest);
        case TOK_LBRACE:
            return map_literal(dest);
        case TOK_LAMBDA:
            return lambda_expr(dest);
        case TOK_YIELD:
            return yield_expr(dest);
        case TOK_AWAIT:
            return await_expr(dest);
        case TOK_ELLIPSIS:
        {
            Token name = token;
            name.type = TOK_IDENTIFIER;
            name.start = "Ellipsis";
            name.length = 8;
            return named_variable(name, dest, kNoAssign);
        }
        case TOK_PRINT: /* print as a value, or called inside an expression */
            token.type = TOK_IDENTIFIER;
            return variable(token, dest, can_assign);
        default:
            if (previous_.type == TOK_STAR || previous_.type == TOK_DSTAR)
                error("can't use starred expression here");
            else
                error("Expected expression.");
            return dest >= 0 ? dest : alloc_reg();
        }
    }

    /* =========================================================
    ** Infix rules
    ** ========================================================= */

    /* The opcode of `op=`. */
    OpCode Compiler::augmented_opcode(TokenType op)
    {
        switch (op)
        {
        case TOK_MINUS_EQ: return OP_SUB_AUG;
        case TOK_STAR_EQ: return OP_MUL_AUG;
        case TOK_SLASH_EQ: return OP_DIV_AUG;
        case TOK_PERCENT_EQ: return OP_MOD_AUG;
        case TOK_DSLASH_EQ: return OP_IDIV_AUG;
        case TOK_DSTAR_EQ: return OP_POW_AUG;
        case TOK_AMP_EQ: return OP_BAND_AUG;
        case TOK_PIPE_EQ: return OP_BOR_AUG;
        case TOK_CARET_EQ: return OP_BXOR_AUG;
        case TOK_LSHIFT_EQ: return OP_SHL_AUG;
        case TOK_RSHIFT_EQ: return OP_SHR_AUG;
        default: return OP_ADD_AUG;
        }
    }

    int Compiler::infix_rule(Token op, int left, int dest, const OperandSnapshot *snap, AssignLevel can_assign)
    {
        switch (op.type)
        {
        /* Arithmetic / bitwise */
        case TOK_PLUS:
        case TOK_MINUS:
        case TOK_STAR:
        case TOK_SLASH:
        case TOK_PERCENT:
        case TOK_DSLASH:
        case TOK_DSTAR:
        case TOK_AMP:
        case TOK_PIPE:
        case TOK_CARET:
        case TOK_LSHIFT:
        case TOK_RSHIFT:
            return binary(op, left, dest);
        case TOK_AT:
            return matmul(op, left, dest);

        /* Comparison */
        case TOK_EQEQ:
        case TOK_BANGEQ:
        case TOK_LT:
        case TOK_GT:
        case TOK_LTEQ:
        case TOK_GTEQ:
        case TOK_IS:
        case TOK_IN:
        case TOK_NOT:
            return comparison(op, left, dest);

        /* Logical */
        case TOK_AND:
            return logical_and(left, dest);
        case TOK_OR:
            return logical_or(left, dest);
        case TOK_IF:
            return ternary_expr(left, dest, snap);

        /* Postfix-like (call, subscript, dot) */
        case TOK_LPAREN:
            return call_expr(left, dest);
        case TOK_LBRACKET:
            return subscript_expr(left, dest, can_assign);
        case TOK_DOT:
            return dot_expr(left, dest, can_assign);
        case TOK_QDOT:
            return safe_dot_expr(left, dest);
        case TOK_DQMARK:
            return null_coalesce(left, dest);

        default:
            error("Unexpected infix operator.");
            return left;
        }
    }

    /* =========================================================
    ** Number literal
    ** ========================================================= */

    int Compiler::number(Token token, int dest)
    {
        int reg = (dest >= 0) ? dest : alloc_reg();

        if (token.type == TOK_INT)
        {
            uint64_t mag;
            const bool fits = token_int_magnitude(token, &mag);
            if (!fits || mag > (uint64_t)INT64_MAX)
            {
                if (!fits || mag != (uint64_t)INT64_MAX + 1 || token.start != minus_operand_)
                {
                    error_at(token, "Integer literal too large: zenpy ints are 64-bit.");
                    return reg;
                }
                int_min_pending_ = true;
            }
            const int64_t val = (int64_t)mag;
            /* Try small integer (fits in sBx = signed 16-bit) */
            if (val >= -32768 && val <= 32767)
            {
                state_->emitter.emit_asbx(OP_LOADI, reg, (int)val, token.line);
                return reg;
            }
            /* Large int → constant pool */
            int ki = state_->emitter.add_constant(val_int(val));
            state_->emitter.emit_abx(OP_LOADK, reg, ki, token.line);
            return reg;
        }

        /* Float */
        double val = token_float_value(token);
        int ki = state_->emitter.add_constant(val_float(val));
        state_->emitter.emit_abx(OP_LOADK, reg, ki, token.line);
        return reg;
    }

    /* =========================================================
    ** String literal
    ** ========================================================= */

    int Compiler::string_token_constant(Token token)
    {
        const bool raw = token.start[0] == 'r' || token.start[0] == 'R';
        if (raw)
        {
            token.start++;
            token.length--;
        }

        /* Strip quotes (single or triple) */
        const char *str = token.start + 1;
        int len = token.length - 2;
        if (token.length >= 6 &&
            token.start[0] == token.start[1] && token.start[1] == token.start[2])
        {
            str = token.start + 3;
            len = token.length - 6;
        }

        int ki = raw ? state_->emitter.add_verbatim_string_constant(str, len)
                     : state_->emitter.add_escaped_string_constant(str, len);
        if (state_->emitter.has_escape_error())
        {
            error(state_->emitter.escape_error());
            state_->emitter.clear_escape_error();
        }
        return ki;
    }

    int Compiler::string_literal(Token token, int dest)
    {
        int reg = (dest >= 0) ? dest : alloc_reg();
        int ki = string_token_constant(token);
        state_->emitter.emit_abx(OP_LOADK, reg, ki, token.line);
        adjacent_strings(reg);
        return reg;
    }

    /* "a" "b" and "a" f"{x}": string literals side by side are one string, as in Python (also across lines inside
       brackets): each one after the first is added to reg */
    void Compiler::adjacent_strings(int reg)
    {
        while (check(TOK_STRING) || check(TOK_FSTRING))
        {
            advance();
            const Token next = previous_;
            int tmp = alloc_reg();
            if (next.type == TOK_STRING)
                state_->emitter.emit_abx(OP_LOADK, tmp, string_token_constant(next), next.line);
            else
                fstring_literal_one(next, tmp);
            state_->emitter.emit_abc(OP_ADD, reg, reg, tmp, next.line);
            free_reg(tmp);
        }
    }

    /* =========================================================
    ** F-string: f"hello {expr} world"
    ** Compiles to: str_part + str(expr) + str_part + ...
    ** ========================================================= */

    int Compiler::fstring_literal(Token token, int dest)
    {
        int reg = (dest >= 0) ? dest : alloc_reg();
        fstring_literal_one(token, reg);
        adjacent_strings(reg);
        return reg;
    }

    void Compiler::fstring_literal_one(Token token, int reg)
    {

        /* Content is between f" (or rf") and " */
        const bool verbatim = isalpha((unsigned char)token.start[1]) != 0;
        if (verbatim)
        {
            token.start++;
            token.length--;
        }
        const char *raw = token.start + 2; /* skip f" */
        int raw_len = token.length - 3;    /* skip f" and closing " */
        /* Triple-quoted f-strings: f"""...""" (three of the same quote after the f, not any three equal characters:
        ** f"aaa{x}" and f"   {x}" are plain f-strings). */
        const char q = token.start[1];
        if (token.length >= 7 && token.start[2] == q && token.start[3] == q)
        {
            raw = token.start + 4;
            raw_len = token.length - 7;
        }
        fstring_body(raw, raw_len, token.line, reg, verbatim);
    }

    void Compiler::fstring_body(const char *raw, int raw_len, int line, int reg, bool verbatim)
    {
        /* Accumulate literal chars to emit as string pieces */
        char buf[4096];
        int buf_len = 0;

        /* The pieces wait in registers and OP_BUILDSTR joins them at once; a full
        ** window is joined into its first register and filled again. */
        int parts[kBuildStrMax];
        int part_count = 0;
        auto build = [&](int dst)
        {
            bool contiguous = true;
            for (int k = 1; k < part_count; k++)
                contiguous = contiguous && parts[k] == parts[0] + k;
            int first = parts[0];
            if (!contiguous)
            {
                for (int k = 0; k < part_count; k++)
                {
                    const int r = alloc_reg();
                    if (k == 0)
                        first = r;
                    emit_move(r, parts[k]);
                }
            }
            state_->emitter.emit_abc(OP_BUILDSTR, dst, first, part_count, line);
            if (!contiguous)
                for (int k = part_count - 1; k >= 0; k--)
                    free_reg(first + k);
        };
        auto new_part = [&]()
        {
            if (part_count == kBuildStrMax)
            {
                build(parts[0]);
                for (int k = part_count - 1; k > 0; k--)
                    free_reg(parts[k]);
                part_count = 1;
            }
            const int r = alloc_reg();
            parts[part_count++] = r;
            return r;
        };

        /* Helper: the current buf becomes a literal piece */
        auto flush_literal = [&]()
        {
            if (buf_len == 0)
                return;
            const int ki = verbatim ? state_->emitter.add_verbatim_string_constant(buf, buf_len)
                                    : state_->emitter.add_escaped_string_constant(buf, buf_len);
            state_->emitter.emit_abx(OP_LOADK, new_part(), ki, line);
            buf_len = 0;
        };

        const char *p = raw;
        const char *end = raw + raw_len;
        while (p < end)
        {
            if (buf_len > (int)sizeof(buf) - 16)
                flush_literal();
            if (*p == '{' && p + 1 < end && *(p + 1) == '{')
            {
                buf[buf_len++] = '{';
                p += 2;
                continue;
            }
            if (*p == '}' && p + 1 < end && *(p + 1) == '}')
            {
                buf[buf_len++] = '}';
                p += 2;
                continue;
            }
            if (*p == '{')
            {
                /* Start of a field: {expr[=][!conv][:spec]} */
                flush_literal();
                p++; /* skip { */
                const char *expr_start = p;
                int depth = 0;
                while (p < end)
                {
                    const char c = *p;
                    if (c == '\'' || c == '"')
                    {
                        const char q = c;
                        p++;
                        while (p < end && *p != q)
                        {
                            if (*p == '\\' && p + 1 < end)
                                p++;
                            p++;
                        }
                        if (p < end)
                            p++;
                        continue;
                    }
                    if (c == '(' || c == '[' || c == '{')
                        depth++;
                    else if (c == ')' || c == ']')
                        depth--;
                    else if (c == '}')
                    {
                        if (depth == 0)
                            break;
                        depth--;
                    }
                    else if (depth == 0 && c == '!' && p + 1 < end && p[1] != '=')
                        break;
                    else if (depth == 0 && c == ':')
                        break;
                    p++;
                }
                if (p >= end)
                {
                    error("Unterminated '{' in f-string.");
                    break;
                }
                const char *expr_end = p;

                char conv = 0;
                if (*p == '!')
                {
                    if (p + 1 >= end || (p[1] != 'r' && p[1] != 's' && p[1] != 'a'))
                    {
                        error("f-string: invalid conversion character: expected 's', 'r', or 'a'.");
                        break;
                    }
                    conv = p[1];
                    p += 2;
                    if (p >= end || (*p != ':' && *p != '}'))
                    {
                        error("f-string: expecting '}'.");
                        break;
                    }
                }
                const char *spec_start = nullptr;
                const char *spec_end = nullptr;
                if (*p == ':')
                {
                    p++;
                    spec_start = p;
                    int sdepth = 0;
                    while (p < end)
                    {
                        if (*p == '{')
                            sdepth++;
                        else if (*p == '}')
                        {
                            if (sdepth == 0)
                                break;
                            sdepth--;
                        }
                        p++;
                    }
                    if (p >= end)
                    {
                        error("Unterminated '{' in f-string.");
                        break;
                    }
                    spec_end = p;
                }
                p++; /* skip } */

                /* `{x=}` prints the source text first and defaults to repr. */
                bool self_doc = false;
                {
                    const char *t = expr_end;
                    while (t > expr_start && (t[-1] == ' ' || t[-1] == '\t'))
                        t--;
                    if (t > expr_start && t[-1] == '=' && (t - 1 == expr_start || strchr("=!<>", t[-2]) == nullptr))
                    {
                        self_doc = true;
                        const int doc_len = (int)(expr_end - expr_start);
                        if (buf_len + doc_len < (int)sizeof(buf) - 16)
                        {
                            memcpy(buf + buf_len, expr_start, (size_t)doc_len);
                            buf_len += doc_len;
                        }
                        flush_literal();
                        expr_end = t - 1;
                        if (!conv && !spec_start)
                            conv = 'r';
                    }
                }
                (void)self_doc;

                /* the sub-lexer would take leading blanks for an indented block */
                const char *code = expr_start;
                while (code < expr_end && strchr(" \t\r\n", *code))
                    code++;
                int expr_len = (int)(expr_end - code);

                /* Compile the expression by feeding it to a sub-lexer */
                char expr_buf[1024];
                if (expr_len >= (int)sizeof(expr_buf) - 4)
                {
                    error("F-string expression too long.");
                    break;
                }
                memcpy(expr_buf, code, expr_len);
                expr_buf[expr_len] = '\n';
                expr_buf[expr_len + 1] = '\0';

                /* Save lexer + token state, init sub-lexer for expression */
                LexerState saved_lex = lexer_.save_state();
                Token saved_prev = previous_;
                Token saved_curr = current_;

                const int slot = new_part();

                /* A name declared inside the expression (:=, a comprehension) points into this text until
                ** the compile ends: it goes to the GC heap, which the compiler holds paused. */
                lexer_.init(intern_string(gc_, expr_buf, expr_len + 1)->chars, current_file_);
                {
                    LexerState at_line = lexer_.save_state();
                    at_line.line = line;
                    lexer_.restore_state(at_line);
                }
                advance(); /* prime current_ */

                int expr_reg = tuple_expression(-1); /* f"{a, b}" is a tuple */
                const TokenType left_over = current_.type;

                /* Restore lexer */
                lexer_.restore_state(saved_lex);
                previous_ = saved_prev;
                current_ = saved_curr;
                if (left_over != TOK_NEWLINE && left_over != TOK_EOF)
                    error(left_over == TOK_EQ ? kNoAssignHere : "Unexpected text after the expression in an f-string.");

                emit_move(slot, expr_reg);
                if (expr_reg != slot)
                    free_reg(expr_reg);

                /* The field becomes text through __format__(value[, spec[, conversion]]); an int or, with
                ** no conversion, a str needs no call: OP_BUILDSTR takes them as they are. */
                const bool repr_conv = conv == 'r' || conv == 'a';
                int done = -1;
                if (!spec_start)
                {
                    state_->emitter.emit_abc(OP_FSTRJMP, slot, repr_conv ? 1 : 0, 0, line);
                    done = state_->emitter.emit_jump(OP_JMP, 0, line);
                }
                const int fn_reg = alloc_reg();
                state_->emitter.emit_abx(OP_GETGLOBAL, fn_reg, find_or_add_global("__format__", 10), line);
                const int value_reg = alloc_reg();
                emit_move(value_reg, slot);
                int nargs = 1;
                int spec_reg = -1;
                if (spec_start || conv)
                {
                    spec_reg = alloc_reg();
                    nargs = 2;
                    if (spec_start && memchr(spec_start, '{', (size_t)(spec_end - spec_start)) != nullptr)
                        fstring_body(spec_start, (int)(spec_end - spec_start), line, spec_reg);
                    else
                    {
                        const int ski = state_->emitter.add_escaped_string_constant(
                            spec_start ? spec_start : "", spec_start ? (int)(spec_end - spec_start) : 0);
                        state_->emitter.emit_abx(OP_LOADK, spec_reg, ski, line);
                    }
                }
                int conv_reg = -1;
                if (conv)
                {
                    conv_reg = alloc_reg();
                    nargs = 3;
                    state_->emitter.emit_abx(OP_LOADK, conv_reg,
                                             state_->emitter.add_escaped_string_constant(conv == 's' ? "s" : "r", 1), line);
                }
                state_->emitter.emit_abc(OP_CALL, fn_reg, nargs, 1, line);
                emit_move(slot, fn_reg);
                if (conv_reg >= 0)
                    free_reg(conv_reg);
                if (spec_reg >= 0)
                    free_reg(spec_reg);
                free_reg(value_reg);
                free_reg(fn_reg);
                if (done >= 0)
                    state_->emitter.patch_jump(done);
                continue;
            }
            /* An escape stays as written, both characters: the constant is where it is read, once. */
            if (!verbatim && *p == '\\' && p + 1 < end && p[1] != '{')
                buf[buf_len++] = *p++;
            buf[buf_len++] = *p++;
        }
        flush_literal();

        if (part_count == 0)
        {
            int ki = state_->emitter.add_escaped_string_constant("", 0);
            state_->emitter.emit_abx(OP_LOADK, reg, ki, line);
            return;
        }
        build(reg);
        for (int k = part_count - 1; k >= 0; k--)
            free_reg(parts[k]);
    }

    /* =========================================================
    ** Literals: True, False, None
    ** ========================================================= */

    int Compiler::literal(Token token, int dest)
    {
        int reg = (dest >= 0) ? dest : alloc_reg();
        switch (token.type)
        {
        case TOK_TRUE:
            state_->emitter.emit_abc(OP_LOADBOOL, reg, 1, 0, token.line);
            break;
        case TOK_FALSE:
            state_->emitter.emit_abc(OP_LOADBOOL, reg, 0, 0, token.line);
            break;
        case TOK_NONE:
            state_->emitter.emit_abc(OP_LOADNIL, reg, 0, 0, token.line);
            break;
        default:
            break;
        }
        return reg;
    }

    /* =========================================================
    ** Variable access (identifier)
    ** ========================================================= */

    int Compiler::variable(Token token, int dest, AssignLevel can_assign)
    {
        /* Intercept eval("...") as OP_EVAL intrinsic */
        if (token.length == 4 && memcmp(token.start, "eval", 4) == 0 && check(TOK_LPAREN) &&
            !(vm_ && vm_->sandbox()))
        {
            advance(); /* consume '(' */
            const int top = state_->next_reg;
            int reg = (dest >= 0) ? dest : alloc_reg();
            /* Allocate arg slot one above result */
            int arg_reg = reg + 1;
            while (state_->next_reg <= arg_reg)
                alloc_reg();
            expression(arg_reg);
            consume(TOK_RPAREN, "Expected ')' after eval argument.");
            state_->emitter.emit_abc(OP_EVAL, reg, arg_reg, 0, token.line);
            state_->next_reg = (dest >= 0 && top > reg + 1) ? top : reg + 1;
            return reg;
        }
        if (in_class_ && check(TOK_DOT))
        {
            const int reg = builtin_base_method(token, dest);
            if (reg >= 0)
                return reg;
        }
        return named_variable(token, dest, can_assign);
    }

    /* `dict.__init__(self, ...)` in a method: the class that stands for dict as a parent. -1: it is not that. */
    int Compiler::builtin_base_method(const Token &type, int dest)
    {
        const char *const base = builtin_base_class(type);
        if (!base || !class_has_parent_)
            return -1;
        const LexerState ls = lexer_.save_state();
        const bool receiver = lexer_.next_token().type == TOK_IDENTIFIER && lexer_.next_token().type == TOK_LPAREN;
        const Token first = receiver ? lexer_.next_token() : type;
        lexer_.restore_state(ls);
        if (!receiver || (first.type != TOK_SELF && !token_is(first, "self") && !token_is(first, "cls")) || name_is_rebound(type))
            return -1;
        const int reg = dest >= 0 ? dest : alloc_reg();
        script_module_class(reg, "_builtin_bases", base, type.line);
        return reg;
    }

    /* =========================================================
    ** Unary operators: -x, ~x, not x
    ** ========================================================= */

    int Compiler::unary(Token token, int dest)
    {
        int reg = (dest >= 0) ? dest : alloc_reg();
        const int operand_start = state_->emitter.current_offset();
        const char *outer_minus_operand = minus_operand_;
        if (token.type == TOK_MINUS)
            minus_operand_ = current_.start;
        /* `not` binds looser than comparisons: `not a == b` is
        ** `not (a == b)`, `not x in xs` is `not (x in xs)`. */
        int operand = parse_precedence(token.type == TOK_NOT ? PREC_COMPARISON : PREC_UNARY, -1);
        minus_operand_ = outer_minus_operand;
        if (int_min_pending_)
        {
            /* -9223372036854775808: the literal alone, loaded as INT64_MIN, is already its own negation */
            int_min_pending_ = false;
            const Instruction li = state_->emitter.instruction_at(operand_start);
            if (token.type == TOK_MINUS && operand != reg && !is_local_reg(operand) &&
                state_->emitter.current_offset() == operand_start + 1 && ZEN_OP(li) == OP_LOADK &&
                (int)ZEN_A(li) == operand)
            {
                const int ki = ZEN_BX(li);
                state_->emitter.shrink_to(operand_start);
                state_->emitter.emit_abx(OP_LOADK, reg, ki, token.line);
                free_reg(operand);
                return reg;
            }
            error("Integer literal too large: zenpy ints are 64-bit.");
        }

        switch (token.type)
        {
        case TOK_MINUS:
            /* `-1`, `-0.5`: the literal's own load, negated at compile time */
            if (operand != reg && !is_local_reg(operand) && state_->emitter.current_offset() == operand_start + 1 &&
                state_->emitter.last_label() <= operand_start)
            {
                const Instruction li = state_->emitter.instruction_at(operand_start);
                if ((int)ZEN_A(li) == operand && ZEN_OP(li) == OP_LOADI && ZEN_SBX(li) != -32768)
                {
                    state_->emitter.shrink_to(operand_start);
                    state_->emitter.emit_asbx(OP_LOADI, reg, -ZEN_SBX(li), token.line);
                    free_reg(operand);
                    return reg;
                }
                if ((int)ZEN_A(li) == operand && ZEN_OP(li) == OP_LOADK)
                {
                    const Value k = state_->emitter.constant_at(ZEN_BX(li));
                    if (is_float(k))
                    {
                        const int ki = state_->emitter.add_constant(val_float(-k.as.number));
                        state_->emitter.shrink_to(operand_start);
                        state_->emitter.emit_abx(OP_LOADK, reg, ki, token.line);
                        free_reg(operand);
                        return reg;
                    }
                }
            }
            state_->emitter.emit_abc(OP_NEG, reg, operand, 0, token.line);
            break;
        case TOK_PLUS:
            state_->emitter.emit_abc(OP_COLD, reg, operand, COLD_POS, token.line);
            break;
        case TOK_TILDE:
            state_->emitter.emit_abc(OP_BNOT, reg, operand, 0, token.line);
            break;
        case TOK_NOT:
            state_->emitter.emit_abc(OP_NOT, reg, operand, 0, token.line);
            break;
        default:
            break;
        }
        if (operand != reg)
            free_reg(operand);
        return reg;
    }

    /* =========================================================
    ** Binary operators
    ** ========================================================= */

    /* A binary operator's result register when none was asked for: the left operand's own when that is
    ** a temporary on top of the stack, else a fresh one. */
    int Compiler::result_reg(int dest, int left)
    {
        if (dest >= 0)
            return dest;
        if (left == state_->next_reg - 1 && !is_local_reg(left))
        {
            if (left == typed_subscript_reg_)
                typed_subscript_reg_ = -1;
            if (left == typed_call_reg_)
                typed_call_reg_ = -1;
            return left;
        }
        return alloc_reg();
    }

    /* The same once the right operand has been compiled: its temporary is released first (it is read
    ** by the instruction before the result is written, so the result may land on it). */
    int Compiler::result_reg_after(int dest, int left, int right)
    {
        if (dest < 0)
            free_reg(right);
        return result_reg(dest, left);
    }

    /* `a @ b`: only classes have it, so it is a cold operation and not an opcode. */
    int Compiler::matmul(Token op, int left, int dest)
    {
        const int top = state_->next_reg;
        const int pair = alloc_reg();
        const int second = alloc_reg();
        emit_move(pair, left);
        const int right = parse_precedence(PREC_FACTOR + 1, second);
        if (right != second)
            emit_move(second, right);
        state_->next_reg = top;
        const int reg = result_reg(dest, left);
        state_->emitter.emit_abc(OP_COLD, reg, pair, COLD_MATMUL, op.line);
        if (left != reg)
            free_reg(left);
        return reg;
    }

    int Compiler::binary(Token op, int left, int dest)
    {
        int prec = get_precedence(op.type);
        int adjust = is_right_associative(op.type) ? 0 : 1;
        /* `k + x`, `k - x`, `k * x`: take back the load of k before x is compiled. */
        Value left_k;
        OpCode left_form = OP_HALT; /* none */
        int left_operand = 0;
        const OpCode left_op = op.type == TOK_PLUS ? OP_ADD : op.type == TOK_MINUS ? OP_SUB
                             : op.type == TOK_STAR ? OP_MUL : OP_HALT;
        if (left_op != OP_HALT)
        {
            Emitter &e = state_->emitter;
            const int at = e.current_offset() - 1;
            if (at >= 0 && e.last_op_start() == at && e.last_label() < e.current_offset() &&
                number_load(at, left, &left_k) && constant_form(left_op, left_k, true, &left_form, &left_operand))
                e.shrink_to(at);
        }

        int right_start = state_->emitter.current_offset();
        int right = parse_precedence(prec + adjust, -1);

        if (left_form != OP_HALT)
        {
            /* the constant's load is gone: its register holds the result */
            const int reg = (dest >= 0) ? dest : (is_local_reg(left) ? alloc_reg() : left);
            emit_constant_arith(left_form, left_operand, left_op, reg, right, left, true, op.line);
            if (right != reg)
                free_reg(right);
            if (left != reg)
                free_reg(left);
            return reg;
        }

        /* Peephole: `x + <small int literal>` / `x - <small int literal>`
        ** (the `i + 1` of every loop counter). When the right operand
        ** compiled to exactly one instruction and it is a LOADI into the
        ** operand's own fresh temporary with an immediate that fits the
        ** 8-bit C field, drop that LOADI and emit the immediate form
        ** instead — one instruction and one register fewer. OP_ADDI/OP_SUBI
        ** are defined to behave exactly like OP_ADD/OP_SUB with that int
        ** right operand for every left-operand type (instances with
        ** __add__, strings, ...), so this is purely an encoding change. */
        if ((op.type == TOK_PLUS || op.type == TOK_MINUS) &&
            state_->emitter.current_offset() == right_start + 1)
        {
            Instruction li = state_->emitter.instruction_at(right_start);
            if (ZEN_OP(li) == OP_LOADI && ZEN_A(li) == right)
            {
                int imm = ZEN_SBX(li);
                if (imm >= -128 && imm <= 127)
                {
                    state_->emitter.shrink_to(right_start);
                    free_reg(right); /* the literal's temporary no longer exists */
                    int ireg = result_reg(dest, left);
                    state_->emitter.emit_abc(op.type == TOK_PLUS ? OP_ADDI : OP_SUBI,
                                             ireg, left, (uint8_t)(int8_t)imm, op.line);
                    if (left != ireg)
                        free_reg(left);
                    return ireg;
                }
            }
        }

        /* The result goes where the left operand is when that is a temporary, or where the right
        ** one was: a long chain of operators then needs two registers, not two per term. */
        int reg = (dest >= 0 || right == left) ? (dest >= 0 ? dest : alloc_reg()) : result_reg_after(dest, left, right);

        OpCode opcode;
        switch (op.type)
        {
        case TOK_PLUS:
            opcode = OP_ADD;
            break;
        case TOK_MINUS:
            opcode = OP_SUB;
            break;
        case TOK_STAR:
            opcode = OP_MUL;
            break;
        case TOK_SLASH:
            opcode = OP_DIV;
            break;
        case TOK_PERCENT:
            opcode = OP_MOD;
            break;
        case TOK_DSLASH:
            opcode = OP_IDIV;
            break;
        case TOK_DSTAR:
            opcode = OP_POW;
            break;
        case TOK_AMP:
            opcode = OP_BAND;
            break;
        case TOK_PIPE:
            opcode = OP_BOR;
            break;
        case TOK_CARET:
            opcode = OP_BXOR;
            break;
        case TOK_LSHIFT:
            opcode = OP_SHL;
            break;
        case TOK_RSHIFT:
            opcode = OP_SHR;
            break;
        default:
            opcode = OP_ADD;
            break;
        }

        {
            Value k;
            OpCode form;
            int operand;
            if (left != right && number_load(right_start, right, &k) && constant_form(opcode, k, false, &form, &operand))
            {
                state_->emitter.shrink_to(right_start);
                emit_constant_arith(form, operand, opcode, reg, left, right, false, op.line);
                if (right != reg)
                    free_reg(right);
                if (left != reg)
                    free_reg(left);
                return reg;
            }
        }
        state_->emitter.emit_abc(opcode, reg, left, right, op.line);

        /* `self.field * local` is the innermost operation in the usual game
        ** update (`self.x + self.vx * dt`).  With a local right operand its
        ** bytecode is adjacent GETFIELD_IDX / MUL, so fuse their dispatches.
        ** OP_GETFIELD_MUL keeps the original MUL word and deopts to it for
        ** object/string operands: this changes encoding, not semantics. */
        if (opcode == OP_MUL &&
            state_->emitter.current_offset() == right_start + 1 &&
            right_start > 0)
        {
            Instruction field_load = state_->emitter.instruction_at(right_start - 1);
            if (ZEN_OP(field_load) == OP_GETFIELD_IDX && ZEN_A(field_load) == left)
                state_->emitter.rewrite_opcode_at(right_start - 1, OP_GETFIELD_MUL);
        }
        if (right != reg)
            free_reg(right);
        if (left != reg)
            free_reg(left);
        return reg;
    }

    /* =========================================================
    ** Comparison operators
    ** ========================================================= */

    /* The next token is a comparison operator (`not` only as `not in`): `a op1 b` goes on as a chain. */
    bool Compiler::comparison_follows()
    {
        switch (current_.type)
        {
        case TOK_LT:
        case TOK_GT:
        case TOK_LTEQ:
        case TOK_GTEQ:
        case TOK_EQEQ:
        case TOK_BANGEQ:
        case TOK_IS:
        case TOK_IN:
            return true;
        case TOK_NOT:
            return peek_token().type == TOK_IN;
        default:
            return false;
        }
    }

    /* reg = lhs op rhs; `negated` is `is not` / `not in`. */
    void Compiler::emit_comparison(TokenType t, bool negated, int reg, int lhs, int rhs, int line)
    {
        switch (t)
        {
        case TOK_EQEQ:
            state_->emitter.emit_abc(OP_EQ, reg, lhs, rhs, line);
            break;
        case TOK_BANGEQ:
            state_->emitter.emit_abc(OP_EQ, reg, lhs, rhs, line);
            state_->emitter.emit_abc(OP_NOT, reg, reg, 0, line);
            break;
        case TOK_LT:
            state_->emitter.emit_abc(OP_LT, reg, lhs, rhs, line);
            break;
        case TOK_GT:
            state_->emitter.emit_abc(OP_LT_OBJ, reg, rhs, lhs, line);
            break;
        case TOK_LTEQ:
            state_->emitter.emit_abc(OP_LE, reg, lhs, rhs, line);
            break;
        case TOK_GTEQ:
            state_->emitter.emit_abc(OP_LE_OBJ, reg, rhs, lhs, line);
            break;
        case TOK_IS:
        case TOK_IN:
            state_->emitter.emit_abc(t == TOK_IS ? OP_IS : OP_CONTAINS, reg, lhs, rhs, line);
            if (negated)
                state_->emitter.emit_abc(OP_NOT, reg, reg, 0, line);
            break;
        default:
            break;
        }
    }

    int Compiler::comparison(Token op, int left, int dest)
    {
        /* 'not in' — consume 'in' first, then parse RHS */
        if (op.type == TOK_NOT)
        {
            if (!match(TOK_IN))
            {
                error("Expected 'in' after 'not' in comparison.");
                return left;
            }
            int right = parse_precedence(PREC_COMPARISON + 1, -1);
            if (comparison_follows())
            {
                const int chain_reg = dest >= 0 ? dest : alloc_reg();
                const int first = state_->emitter.current_offset();
                emit_comparison(TOK_IN, true, chain_reg, left, right, op.line);
                last_cmp_.valid = false;
                if (left != chain_reg && left != right)
                    free_reg(left);
                chain_comparisons(chain_reg, right, op.line, first, false);
                return chain_reg;
            }
            int reg = right == left ? (dest >= 0 ? dest : alloc_reg()) : result_reg_after(dest, left, right);
            state_->emitter.emit_abc(OP_CONTAINS, reg, left, right, op.line);
            state_->emitter.emit_abc(OP_NOT, reg, reg, 0, op.line);
            if (right != reg)
                free_reg(right);
            if (left != reg)
                free_reg(left);
            return reg;
        }

        /* `x is not y`: the `not` belongs to the operator, not to y
        ** (otherwise it would read as `x is (not y)` and always be False). */
        const bool is_not = (op.type == TOK_IS) && match(TOK_NOT);

        int right_start = state_->emitter.current_offset();
        const Token right_token = current_;
        int right = parse_precedence(get_precedence(op.type) + 1, -1);

        /* `type(x) is int`: type() gives a name, which == compares with the type and `is` could not */
        TokenType compare = op.type;
        if (op.type == TOK_IS && right_token.length < 16 && !is_local_reg(right))
        {
            char name[16];
            memcpy(name, right_token.start, (size_t)right_token.length);
            name[right_token.length] = 0;
            if (previous_.start == right_token.start ? is_builtin_type_name(name) : !strcmp(name, "type"))
                compare = is_not ? TOK_BANGEQ : TOK_EQEQ;
        }

        /* A literal right operand — a small int or None — loaded by exactly
        ** one instruction into its own temporary. Remembered for
        ** emit_cond_jump(), which turns the comparison into a single
        ** branch when it is used as an if/while condition. */
        int lit_kind = 0;
        int lit_imm = 0;
        if (state_->emitter.current_offset() == right_start + 1 && !is_local_reg(right))
        {
            Instruction li = state_->emitter.instruction_at(right_start);
            if (ZEN_A(li) == right)
            {
                if (ZEN_OP(li) == OP_LOADI && ZEN_SBX(li) >= -128 && ZEN_SBX(li) <= 127)
                {
                    lit_kind = 1;
                    lit_imm = ZEN_SBX(li);
                }
                else if (ZEN_OP(li) == OP_LOADNIL)
                    lit_kind = 2;
                else if (ZEN_OP(li) == OP_LOADK && ZEN_BX(li) <= 255)
                {
                    /* a number constant too big for the immediate (`d < 0.5`, `n > 1000`) */
                    const Value kv = state_->emitter.constant_at(ZEN_BX(li));
                    if (is_float(kv) || is_int(kv))
                    {
                        lit_kind = 3;
                        lit_imm = (int)ZEN_BX(li);
                    }
                }
            }
        }

        /* The boolean lands on a temporary operand when it sits on top of the stack (the right one first: a
        ** literal's load is gone when the comparison is fused into a jump), so a long chain of comparisons
        ** does not use a register per term. A chained comparison reads its right operand again. */
        int reg;
        {
            const bool chained = comparison_follows();
            int reuse = -1;
            if (dest < 0 && !chained && right != left)
            {
                if (right == state_->next_reg - 1 && !is_local_reg(right))
                    reuse = right;
                else if (lit_kind == 0 && left == state_->next_reg - 1 && !is_local_reg(left))
                    reuse = left;
            }
            if (reuse >= 0)
            {
                if (reuse == typed_subscript_reg_)
                    typed_subscript_reg_ = -1;
                if (reuse == typed_call_reg_)
                    typed_call_reg_ = -1;
            }
            reg = dest >= 0 ? dest : (reuse >= 0 ? reuse : alloc_reg());
        }

        const int first_cmp_off = state_->emitter.current_offset();
        emit_comparison(compare, is_not, reg, left, right, op.line);
        const bool first_cmp_single = state_->emitter.current_offset() == first_cmp_off + 1;
        last_cmp_.valid = lit_kind != 0;
        if (lit_kind != 0)
        {
            last_cmp_.end_offset = state_->emitter.current_offset();
            last_cmp_.load_offset = right_start;
            last_cmp_.reg = reg;
            last_cmp_.lhs = left;
            last_cmp_.rhs = right;
            last_cmp_.op = op.type;
            last_cmp_.negated = is_not;
            last_cmp_.imm_kind = lit_kind;
            last_cmp_.imm = lit_imm;
        }
        if (left != reg && left != right)
            free_reg(left);

        chain_comparisons(reg, right, op.line, first_cmp_off, first_cmp_single);
        return reg;
    }

    /* The rest of a chain: 0 < x < 10 → (0 < x) and (x < 10), x read once. reg has the first result, right its right
    ** operand, freed here; `first` is where the first compare is, `first_single` whether it is one instruction. */
    void Compiler::chain_comparisons(int reg, int right, int line, int first, bool first_single)
    {
        int chain_links = 0;
        int chain_jump = -1;
        while (comparison_follows())
        {
            /* Short-circuit: if first comparison false, skip rest */
            int and_jump = state_->emitter.emit_jump(OP_JMPIFNOT, reg, previous_.line);
            if (chain_links++ == 0)
                chain_jump = and_jump;

            /* Advance past the operator */
            TokenType chain_op = current_.type;
            advance();
            bool negated = false;
            if (chain_op == TOK_NOT) /* `not in` */
            {
                advance();
                chain_op = TOK_IN;
                negated = true;
            }
            else if (chain_op == TOK_IS)
                negated = match(TOK_NOT);

            /* Parse next operand; keep right alive as new left */
            int new_right = parse_precedence(PREC_COMPARISON + 1, -1);
            emit_comparison(chain_op, negated, reg, right, new_right, line);

            /* Free old right, new left for next iteration */
            if (right != reg)
                free_reg(right);
            right = new_right;

            state_->emitter.patch_jump(and_jump);
            cmp_chain_end_ = state_->emitter.current_offset();
        }

        /* `a <= b < c` with exactly two links: where its two compares are, for chain_cond_jumps() */
        cmp_chain_.valid = chain_links == 1 && first_single && chain_jump == first + 1;
        cmp_chain_.first = first;
        cmp_chain_.end = cmp_chain_end_;
        cmp_chain_.reg = reg;

        if (right != reg)
            free_reg(right);
    }

    /* =========================================================
    ** Logical and/or (short-circuit)
    ** ========================================================= */

    int Compiler::logical_and(int left, int dest)
    {
        int reg;
        if (dest >= 0)
        {
            reg = dest;
        }
        else
        {
            bool left_is_local = false;
            for (int i = 0; i < state_->local_count; i++)
                if (state_->locals[i].reg == left)
                {
                    left_is_local = true;
                    break;
                }
            reg = left_is_local ? alloc_reg() : left;
        }
        if (left != reg)
            emit_move(reg, left);

        /* If falsy, jump over RHS (short-circuit: keep LHS value) */
        int jump = state_->emitter.emit_jump(OP_JMPIFNOT, reg, previous_.line);

        /* Free left only if it's a different temporary from reg */
        if (left != reg)
            free_reg(left);

        /* Ensure next_reg is above reg so RHS sub-expressions don't overwrite it */
        int saved_next = state_->next_reg;
        if (state_->next_reg <= reg)
            state_->next_reg = reg + 1;

        /* dest=-1, not reg: passing reg here forces named_variable() to
        ** MOVE any bare name read on the RHS (most importantly `self`)
        ** into reg immediately, before a following `.field` gets a chance
        ** to see it — is_current_class_instance() only recognizes literal
        ** register 0 as "this is self", so a copy silently downgrades
        ** `self.field` from OP_GETFIELD_IDX (O(1)) to OP_GETFIELD's
        ** by-name lookup for the rest of the RHS. With dest=-1, a bare
        ** `self`/local on the RHS is returned in its own original
        ** register untouched, and the single MOVE this function already
        ** performs below still happens — just after the RHS finishes
        ** instead of before dot_expr() gets to look at it. */
        int right = parse_precedence(PREC_AND + 1, -1);
        if (right != reg)
        {
            emit_move(reg, right);
            free_reg(right);
        }

        state_->next_reg = saved_next > state_->next_reg ? saved_next : state_->next_reg;
        state_->emitter.patch_jump(jump);
        return reg;
    }

    /* =========================================================
    ** Ternary: true_val if condition else false_val
    ** `left` already holds true_val (evaluated before `if` token)
    ** ========================================================= */

    int Compiler::ternary_expr(int true_val, int dest, const OperandSnapshot *snap)
    {
        int reg = (dest >= 0) ? dest : alloc_reg();

        /* `a if c else b` must not evaluate `a` when c is false. Python
        ** guarantees it and ordinary code leans on it: `x[0] if x else d`,
        ** `n // d if d else 0` — the second raised on division by zero here.
        **
        ** The shape of the syntax is what made this wrong: the value comes
        ** before the condition, so by the time `if` is parsed, `a` has
        ** already been compiled AND emitted. (zenvm's `c ? a : b` puts the
        ** condition first and gets laziness for free.)
        **
        ** Fix: the snapshot says where `a` began, in tokens and in code.
        ** Discard its code, emit the condition and the branch, then rewind
        ** the lexer and parse `a` again inside the true arm. Re-parsing is
        ** what the map/set literals and comprehensions already do. */
        if (snap != nullptr && !panic_mode_ && !abort_parse_ &&
            snap->code_offset <= state_->emitter.current_offset())
        {
            /* Where the condition starts — we come back here after `a`. */
            LexerState cond_lex = lexer_.save_state();
            Token cond_prev = previous_, cond_curr = current_;

            state_->emitter.shrink_to(snap->code_offset);
            /* the value's code is gone: its temporary, just under `reg`, becomes the result */
            if (dest < 0 && true_val == reg - 1 && reg == state_->next_reg - 1 && !is_local_reg(true_val))
            {
                free_reg(reg);
                reg = true_val;
                if (reg == typed_subscript_reg_)
                    typed_subscript_reg_ = -1;
                if (reg == typed_call_reg_)
                    typed_call_reg_ = -1;
            }
            if (true_val != reg)
                free_reg(true_val);

            int cond = parse_precedence(PREC_OR, -1);
            int jump_to_else = state_->emitter.emit_jump(OP_JMPIFNOT, cond, previous_.line);
            free_reg(cond);

            /* True arm: rewind to just before `a` and compile it here. */
            LexerState after_cond = lexer_.save_state();
            Token after_prev = previous_, after_curr = current_;
            lexer_.restore_state(snap->lex);
            previous_ = snap->prev;
            current_ = snap->curr;
            int tv = parse_precedence(PREC_TERNARY + 1, reg);
            if (tv != reg)
            {
                emit_move(reg, tv);
                free_reg(tv);
            }
            /* Skip the `if <cond>` we already consumed above. */
            lexer_.restore_state(after_cond);
            previous_ = after_prev;
            current_ = after_curr;
            (void)cond_lex; (void)cond_prev; (void)cond_curr;

            int jump_over_else = state_->emitter.emit_jump(OP_JMP, 0, previous_.line);
            state_->emitter.patch_jump(jump_to_else);
            consume(TOK_ELSE, "Expected 'else' in ternary expression.");
            int fv = parse_precedence(PREC_TERNARY, -1);
            if (fv != reg)
            {
                emit_move(reg, fv);
                free_reg(fv);
            }
            state_->emitter.patch_jump(jump_over_else);
            return reg;
        }

        /* Move true_val into result reg */
        if (true_val != reg)
            emit_move(reg, true_val);

        /* condition */
        int cond = parse_precedence(PREC_OR, -1);

        /* JMPIFNOT: if cond is false, jump to else branch */
        int jump_to_else = state_->emitter.emit_jump(OP_JMPIFNOT, cond, previous_.line);
        free_reg(cond);

        /* Jump over else branch (taken when condition is true) */
        int jump_over_else = state_->emitter.emit_jump(OP_JMP, 0, previous_.line);

        /* Patch jump_to_else here (else branch) */
        state_->emitter.patch_jump(jump_to_else);

        consume(TOK_ELSE, "Expected 'else' in ternary expression.");

        /* dest=-1, not reg — same reasoning as logical_and()/logical_or():
        ** avoids forcing a premature MOVE of a bare self/local before a
        ** following `.field` can use OP_GETFIELD_IDX's O(1) path. */
        int false_val = parse_precedence(PREC_TERNARY, -1); /* `a if c else b if d else e` nests to the right */
        if (false_val != reg)
            emit_move(reg, false_val);

        /* Patch jump over else */
        state_->emitter.patch_jump(jump_over_else);

        if (true_val != reg)
            free_reg(true_val);
        if (false_val != reg)
            free_reg(false_val);
        return reg;
    }

    int Compiler::logical_or(int left, int dest)
    {
        int reg;
        if (dest >= 0)
        {
            reg = dest;
        }
        else
        {
            bool left_is_local = false;
            for (int i = 0; i < state_->local_count; i++)
                if (state_->locals[i].reg == left)
                {
                    left_is_local = true;
                    break;
                }
            reg = left_is_local ? alloc_reg() : left;
        }
        if (left != reg)
            emit_move(reg, left);

        /* If truthy, jump over RHS (short-circuit: keep LHS value) */
        int jump = state_->emitter.emit_jump(OP_JMPIF, reg, previous_.line);

        /* Free left only if it's a different temporary from reg */
        if (left != reg)
            free_reg(left);

        /* Ensure next_reg is above reg so RHS sub-expressions don't overwrite it */
        int saved_next = state_->next_reg;
        if (state_->next_reg <= reg)
            state_->next_reg = reg + 1;

        /* dest=-1, not reg — same reasoning as logical_and() above. */
        int right = parse_precedence(PREC_OR + 1, -1);
        if (right != reg)
        {
            emit_move(reg, right);
            free_reg(right);
        }

        state_->next_reg = saved_next > state_->next_reg ? saved_next : state_->next_reg;
        state_->emitter.patch_jump(jump);
        return reg;
    }

    /* True when the token immediately following (current_, already
    ** advanced past everything this call/dot/subscript just consumed)
    ** continues the same postfix chain at PREC_CALL — `.`, `(`, `[`, `?.`.
    ** Used to adjourn a call's own move-into-dest: if another link is
    ** coming right after, THAT link will receive this result as its
    ** `callee`/`obj` and do the eventual move into `dest` once it really
    ** is the last one — collapsing what would otherwise be a MOVE-out
    ** here immediately followed by a MOVE-in there. Safe because a
    ** postfix chain never lets anything else observe the intermediate
    ** register by name in between: each link hands its result straight to
    ** the next as an explicit operand, instruction after instruction. */
    bool Compiler::local_operand_reads_in_place(const Token &name) const
    {
        int reg = -1;
        for (int i = state_->local_count - 1; i >= 0; i--)
        {
            if (identifiers_equal(state_->locals[i].name, name))
            {
                /* A captured local can be rebound by a call made while
                ** evaluating the right operand; Python's left-to-right
                ** evaluation must then see the earlier value, so that one
                ** keeps its copy. */
                if (state_->locals[i].captured)
                    return false;
                reg = state_->locals[i].reg;
                break;
            }
        }
        if (reg < 0)
            return false;
        switch (current_.type)
        {
        case TOK_PLUS: case TOK_MINUS: case TOK_STAR: case TOK_SLASH: case TOK_DSLASH:
        case TOK_PERCENT: case TOK_DSTAR:
        case TOK_LT: case TOK_GT: case TOK_LTEQ: case TOK_GTEQ: case TOK_EQEQ: case TOK_BANGEQ:
        case TOK_AMP: case TOK_PIPE: case TOK_CARET: case TOK_LSHIFT: case TOK_RSHIFT:
        case TOK_IS: case TOK_IN:
        case TOK_DOT: case TOK_LBRACKET:
            return true;
        default:
            return false;
        }
    }

    bool Compiler::chain_continues() const
    {
        return current_.type == TOK_DOT || current_.type == TOK_LPAREN ||
               current_.type == TOK_LBRACKET || current_.type == TOK_QDOT;
    }

    /* =========================================================
    ** Function call: callee(args...)
    ** ========================================================= */

    /* The builtins that read their iterable to its end before they do anything else. */
    bool Compiler::reads_all_of_argument(const Token &callee)
    {
        static const char *const names[] = {"sum", "list", "tuple", "set", "frozenset", "sorted", "dict", "max", "min"};
        for (const char *n : names)
            if (callee.length == (int)strlen(n) && memcmp(callee.start, n, (size_t)callee.length) == 0)
                return !name_is_rebound(callee);
        return false;
    }

    int Compiler::call_expr(int callee, int dest)
    {
        /* Resolve the signature before parsing arguments: nested calls in the
        ** argument list overwrite pending_callee_. */
        const FuncSig *sig = callee_signature();

        /* `ClassName(...)` through a bare, unshadowed name: the result is
        ** an instance of exactly that class. Left in last_expr_ctor_* for
        ** an assignment to pick up — decided now, before the argument list
        ** (whose nested calls overwrite pending_callee_). */
        const bool constructs_known_class = pending_callee_valid_ && known_script_class(pending_callee_);
        const Token constructed_class = pending_callee_;
        const bool eager = pending_callee_valid_ && !sig && reads_all_of_argument(pending_callee_);

        /* OP_CALL overwrites R[base] with the result, so a LOCAL's own
        ** register can't serve as base. But the callee is usually not a
        ** local: it's the temporary a GETGLOBAL/GETFIELD/previous call just
        ** produced at the top of the register stack — already exactly where
        ** base needs to be. (The previous `base < next_reg` test here was
        ** true for every live register, so every call paid a MOVE.) Same
        ** rule as dot_expr()'s receiver reuse: not a local AND top of stack. */
        bool callee_is_local = false;
        for (int i = 0; i < state_->local_count; i++)
        {
            if (state_->locals[i].reg == callee && callee != fresh_local_reg_)
            {
                callee_is_local = true;
                break;
            }
        }
        bool callee_is_top = (callee == state_->next_reg - 1);
        int base = (!callee_is_local && callee_is_top) ? callee : alloc_reg();
        if (base != callee)
            emit_move(base, callee);

        /* A direct call to a global name — `fib(n)`, `helper(x)`, any
        ** module-level def or imported function — arrives here as
        ** `GETGLOBAL base` immediately followed by this call. Fold the pair
        ** into OP_CALLGLOBAL: the VM reads the global into R[base] itself
        ** and continues on OP_CALL's path, one dispatch fewer per call. */
        int fused_global_idx = -1;
        if (base == callee && state_->emitter.current_offset() > 0)
        {
            int prev_off = state_->emitter.current_offset() - 1;
            Instruction prev = state_->emitter.instruction_at(prev_off);
            if (ZEN_OP(prev) == OP_GETGLOBAL && (int)ZEN_A(prev) == callee)
            {
                fused_global_idx = (int)ZEN_BX(prev);
                state_->emitter.shrink_to(prev_off);
            }
        }

        /* Parse arguments into consecutive registers after callee */
        eager_args_ = eager;
        int nargs = argument_list(base, 0, sig);

        consume(TOK_RPAREN, "Expected ')' after arguments.");

        /* OP_CALL: R[base](R[base+1]..R[base+nargs]) → R[base] */
        if (fused_global_idx >= 0)
            state_->emitter.emit_callglobal(base, nargs, 1, fused_global_idx, previous_.line);
        else
            state_->emitter.emit_abc(OP_CALL, base, nargs, 1, previous_.line);
        last_expr_ctor_valid_ = constructs_known_class;
        last_expr_ctor_class_ = constructed_class;

        /* Restore registers: call result is in base */
        state_->next_reg = base + 1;
        if (state_->next_reg > state_->max_reg)
            state_->max_reg = state_->next_reg;

        int result = base;
        /* If another link continues the chain right after this call
        ** (`f()()`, `f().x`, `f()[0]`), defer the move into dest — that
        ** next link will receive `result` as its own callee/obj and do the
        ** eventual move once IT turns out to be the chain's last link. */
        if (dest >= 0 && dest != result && !chain_continues())
        {
            emit_move(dest, result);
            free_reg(result);
            return dest;
        }
        return result;
    }

    int Compiler::generic_call_expr(int callee, int dest)
    {
        const FuncSig *sig = callee_signature();

        /* OP_CALL_GENERIC overwrites R[base] with the return value, just
        ** like a normal call — same base-reuse rule as call_expr(). */
        bool callee_is_local = false;
        for (int i = 0; i < state_->local_count; i++)
        {
            if (state_->locals[i].reg == callee)
            {
                callee_is_local = true;
                break;
            }
        }
        bool callee_is_top = (callee == state_->next_reg - 1);
        int base = (!callee_is_local && callee_is_top) ? callee : alloc_reg();
        if (base != callee)
            emit_move(base, callee);

        int ngeneric = 0;
        int nargs = generic_argument_list(base, sig, &ngeneric);
        if (nargs & 0x80)
        {
            error("Cannot spread arguments into a generic call.");
            nargs &= 0x7F;
        }
        state_->emitter.emit_abc(OP_CALL_GENERIC, base, nargs, 1, previous_.line);
        state_->emitter.emit((uint32_t)(ngeneric & 0xFFFF), previous_.line);

        state_->next_reg = base + 1;
        if (state_->next_reg > state_->max_reg)
            state_->max_reg = state_->next_reg;

        if (dest >= 0 && dest != base)
        {
            emit_move(dest, base);
            free_reg(base);
            return dest;
        }
        return base;
    }

    /* True when the next two tokens are `name =` — a keyword argument.
    ** `==` is a different token, so a comparison never looks like one. */
    bool Compiler::next_is_keyword_arg()
    {
        if (current_.type != TOK_IDENTIFIER)
            return false;
        LexerState saved = lexer_.save_state();
        bool eq = lexer_.next_token().type == TOK_EQ;
        lexer_.restore_state(saved);
        return eq;
    }

    int Compiler::argument_list(int base, int initial_nargs, const FuncSig *sig)
    {
        int nargs = initial_nargs;
        bool has_spread = false;
        bool spread_owned = false; /* the list of the star was made here, not given by the program */
        const bool eager = eager_args_;
        eager_args_ = false;
        eager_generator_at_ = eager && check(TOK_LPAREN) ? current_.start : nullptr;

        /* Keyword arguments are resolved here and vanish: each one is
        ** compiled straight into the register its parameter occupies, and
        ** any parameter skipped along the way gets its declared default
        ** emitted in place.  What OP_CALL sees is an ordinary positional
        ** call. */
        uint64_t filled = 0;
        int highest = -1;
        const Token open_paren = previous_; /* the '(' of the call: where an error about the call is placed */
        bool native_kw = false; /* keyword map for a callee without a signature */
        bool saw_mapping = false;
        bool saw_keyword = false;

        /* Fill the gaps the keywords jumped over.  Parameters past the
        ** last one named are left to the VM, which already tops a call
        ** up from ObjFunc::defaults. */
        auto fill_gaps = [&]() -> bool
        {
            if (!saw_keyword || native_kw)
                return true;
            for (int i = nargs; i <= highest; i++)
            {
                if (filled & (1ull << i))
                    continue;
                const SigParam &p = sig_params_[sig->param_start + i];
                if (!p.has_default)
                {
                    /* at the call, naming the function and the parameter the keywords jumped over */
                    char text[256];
                    snprintf(text, sizeof(text), "TypeError: %.*s%s%.*s() missing 1 required positional argument: '%.*s'",
                             sig->owner ? (int)sig->owner_len : 0, sig->owner ? sig->owner : "", sig->owner ? "." : "",
                             (int)sig->name_len, sig->name, (int)p.name_len, p.name);
                    error_at(open_paren, text);
                    return false;
                }
                int arg_reg = base + 1 + i;
                while (state_->next_reg <= arg_reg)
                    alloc_reg();
                emit_sig_default(p, arg_reg);
            }
            nargs = highest + 1;
            return true;
        };

        if (!check(TOK_RPAREN))
        {
            do
            {
                if (check(TOK_DSTAR))
                {
                    /* `**mapping`: its entries join the keyword map, which the
                    ** callee unpacks by name at run time. */
                    advance();
                    if (saw_keyword && !native_kw && highest >= nargs)
                    {
                        /* `f(c=7, **m)`: the names already bound to their
                        ** registers move into the keyword map instead, so
                        ** the parameters they jumped over are left for the
                        ** mapping (filling them with defaults here would
                        ** clash with its entries at run time). */
                        int tmp = base + 1 + highest + 1;
                        if (tmp + 2 >= kMaxRegisters)
                        {
                            error("Too many arguments.");
                            return nargs;
                        }
                        while (state_->next_reg <= tmp)
                            alloc_reg();
                        state_->emitter.emit_abc(OP_NEWMAP, tmp, 0, 0, previous_.line);
                        int kreg = alloc_reg();
                        for (int i = nargs; i <= highest; i++)
                        {
                            if (!(filled & (1ull << i)))
                                continue;
                            const SigParam &p = sig_params_[sig->param_start + i];
                            int name_ki = state_->emitter.add_string_constant(p.name, p.name_len);
                            state_->emitter.emit_abx(OP_LOADK, kreg, name_ki, previous_.line);
                            state_->emitter.emit_abc(OP_SETINDEX, tmp, kreg, base + 1 + i, previous_.line);
                        }
                        emit_move(base + 1 + nargs, tmp);
                        state_->next_reg = base + 1 + nargs + 1;
                        native_kw = true;
                        filled = 0;
                        highest = -1;
                    }
                    if (!fill_gaps())
                        return nargs;
                    int map_reg = base + 1 + nargs;
                    if (map_reg + 4 >= kMaxRegisters)
                    {
                        error("Too many arguments.");
                        return nargs;
                    }
                    if (!native_kw)
                    {
                        while (state_->next_reg <= map_reg)
                            alloc_reg();
                        state_->emitter.emit_abc(OP_NEWMAP, map_reg, 0, 0, current_.line);
                        state_->next_reg = map_reg + 1;
                        native_kw = true;
                    }
                    int fn_reg = alloc_reg();
                    int map_arg = alloc_reg();
                    int src_reg = alloc_reg();
                    int update_gidx = find_or_add_global("__kwupdate__", 12);
                    state_->emitter.emit_abx(OP_GETGLOBAL, fn_reg, update_gidx, previous_.line);
                    emit_move(map_arg, map_reg);
                    int v = expression(src_reg);
                    if (v != src_reg)
                        emit_move(src_reg, v);
                    state_->emitter.emit_abc(OP_CALL, fn_reg, 2, 1, previous_.line);
                    state_->next_reg = map_reg + 1;
                    saw_keyword = saw_mapping = true;
                    continue;
                }
                if (next_is_keyword_arg())
                {
                    /* `name = value` inside a call is a keyword argument, never
                    ** an assignment expression.  Saying so out loud beats
                    ** compiling it as one and passing the wrong positional. */
                    if (!sig || !sig->takes_keywords || native_kw || has_spread)
                    {
                        /* No signature in sight (a native such as sorted(),
                        ** print-like helpers, a value held in a variable):
                        ** `name=value` pairs go into a map passed as the
                        ** last argument, flagged with 0x40 in the count. The
                        ** VM hands it to a native through vm->kwargs() and
                        ** refuses it for a script function. */
                        int map_reg = base + 1 + nargs;
                        if (map_reg >= kMaxRegisters)
                        {
                            error("Too many arguments.");
                            return nargs;
                        }
                        if (!native_kw)
                        {
                            while (state_->next_reg <= map_reg)
                                alloc_reg();
                            state_->emitter.emit_abc(OP_NEWMAP, map_reg, 0, 0, current_.line);
                            state_->next_reg = map_reg + 1;
                            native_kw = true;
                        }
                        advance(); /* the parameter name */
                        Token key = previous_;
                        advance(); /* '=' */
                        /* after a `**mapping` the name may be there already: a map of its own joins as another mapping does */
                        int pair_reg = map_reg, fn_reg = -1;
                        if (saw_mapping)
                        {
                            if (map_reg + 6 >= kMaxRegisters)
                            {
                                error("Too many arguments.");
                                return nargs;
                            }
                            fn_reg = alloc_reg();
                            emit_move(alloc_reg(), map_reg);
                            pair_reg = alloc_reg();
                            state_->emitter.emit_abx(OP_GETGLOBAL, fn_reg, find_or_add_global("__kwupdate__", 12), key.line);
                            state_->emitter.emit_abc(OP_NEWMAP, pair_reg, 0, 0, key.line);
                        }
                        int kreg = alloc_reg();
                        int name_ki = state_->emitter.add_string_constant(key.start, key.length);
                        state_->emitter.emit_abx(OP_LOADK, kreg, name_ki, key.line);
                        int v = expression(-1);
                        state_->emitter.emit_abc(OP_SETINDEX, pair_reg, kreg, v, key.line);
                        if (saw_mapping)
                            state_->emitter.emit_abc(OP_CALL, fn_reg, 2, 1, key.line);
                        state_->next_reg = map_reg + 1;
                        saw_keyword = true;
                        continue;
                    }
                    if (!sig->takes_keywords)
                    {
                        error("This function does not accept keyword arguments.");
                        return nargs;
                    }
                    advance(); /* the parameter name */
                    Token key = previous_;
                    advance(); /* '=' */

                    int idx = sig_param_index(sig, key);
                    if (idx < 0)
                    {
                        error("Unknown parameter name in keyword argument.");
                        return nargs;
                    }
                    if (idx < nargs || (filled & (1ull << idx)))
                    {
                        error("Parameter already given a value.");
                        return nargs;
                    }

                    int arg_reg = base + 1 + idx;
                    if (arg_reg >= kMaxRegisters || idx >= kMaxCallArgs)
                    {
                        error("Too many arguments.");
                        return nargs;
                    }
                    while (state_->next_reg <= arg_reg)
                        alloc_reg();

                    int r = expression(arg_reg);
                    if (r != arg_reg)
                        emit_move(arg_reg, r);
                    filled |= 1ull << idx;
                    if (idx > highest)
                        highest = idx;
                    saw_keyword = true;
                    continue;
                }

                if (saw_keyword)
                {
                    error("Positional argument cannot follow a keyword argument.");
                    return nargs;
                }
                if (has_spread)
                {
                    /* `f(*a, 3)`, `f(*a, *b)`: what follows joins the values of the first star, in a list of its own */
                    const int list = base + nargs;
                    if (!spread_owned)
                    {
                        const int own = alloc_reg();
                        state_->emitter.emit_abc(OP_NEWARRAY, own, 0, 0, previous_.line);
                        state_->emitter.emit_abc(OP_COLD, own, list, COLD_EXTEND, previous_.line);
                        emit_move(list, own);
                        free_reg(own);
                        spread_owned = true;
                    }
                    if (match(TOK_STAR))
                    {
                        const int more = expression(-1);
                        state_->emitter.emit_abc(OP_COLD, list, more, COLD_EXTEND, previous_.line);
                    }
                    else
                        state_->emitter.emit_abc(OP_APPEND, list, expression(-1), 0, previous_.line);
                    state_->next_reg = list + 1;
                    continue;
                }

                int arg_reg = base + 1 + nargs;
                if (arg_reg >= kMaxRegisters || nargs >= kMaxCallArgs)
                {
                    error("Too many arguments.");
                    return nargs;
                }

                if (match(TOK_STAR))
                {
                    /* *expr: the values travel as one list in the last slot */
                    while (state_->next_reg <= arg_reg)
                        alloc_reg();
                    has_spread = true;
                    const int r = expression(arg_reg);
                    if (r != arg_reg)
                        emit_move(arg_reg, r);
                    nargs++;
                    state_->next_reg = arg_reg + 1;
                    continue;
                }

                /* Compile the argument with dest=-1 rather than dest=arg_reg.
                ** arg_reg is the top of the register stack here (base and
                ** the previous arguments sit right below it, nothing live
                ** above), so an expression that allocates its result simply
                ** lands on arg_reg by itself — and one that doesn't (a bare
                ** local, `self`) is copied there afterwards, exactly the MOVE
                ** dest=arg_reg would have emitted anyway. What changes is
                ** WHEN that copy happens: with dest=arg_reg, named_variable()
                ** moved `self` into arg_reg before a following `.field` was
                ** even parsed, and dot_expr()'s self-fast-path only recognizes
                ** register 0, so `f(self.x)` compiled to MOVE + a by-name
                ** OP_GETFIELD instead of a single OP_GETFIELD_IDX. Keyword
                ** arguments keep dest=arg_reg: they can land above other
                ** live arguments, where "nothing above is live" doesn't hold. */
                while (state_->next_reg < arg_reg)
                    alloc_reg();
                /* `f(x for x in xs)`: a generator expression as the only argument. */
                LexerState gen_lex = lexer_.save_state();
                Token gen_cur = current_, gen_prev = previous_;
                int gen_off = state_->emitter.current_offset();
                int gen_regs = state_->next_reg;
                int gen_globals = vm_->num_globals();
                int r = expression(-1);
                if (check(TOK_FOR))
                {
                    state_->emitter.shrink_to(gen_off);
                    state_->next_reg = gen_regs;
                    vm_->shrink_globals(gen_globals);
                    r = generator_expression(-1, eager, gen_lex, gen_cur, gen_prev);
                }
                if (r != arg_reg)
                {
                    while (state_->next_reg <= arg_reg)
                        alloc_reg();
                    emit_move(arg_reg, r);
                }
                /* The value is in arg_reg; any temporaries the expression
                ** left above it are dead. */
                state_->next_reg = arg_reg + 1;
                nargs++;
            } while (match(TOK_COMMA) && !check(TOK_RPAREN));
        }

        if (!fill_gaps())
            return nargs;

        /* Encode spread flag in bit 7 of nargs; a keyword map in bit 6. */
        if (has_spread)
            nargs |= 0x80;
        if (native_kw)
            nargs = (nargs + 1) | 0x40; /* the map is one more argument slot */
        return nargs;
    }

    /* Parse <T, U>(args) after a callee.  Type arguments are normal runtime
    ** values (classes, checked against at runtime by OP_CALL_GENERIC /
    ** OP_INVOKE_GENERIC) placed before the explicit value arguments — but,
    ** unlike the old f<T>(x) == f(T,x) sugar, they are counted separately
    ** (ObjFunc::generic_arity) rather than folded into the same arity as
    ** the value parameters. */
    int Compiler::generic_argument_list(int base, const FuncSig *sig, int *out_ngeneric)
    {
        consume(TOK_LT, "Expected '<' before generic arguments.");

        int ngeneric = 0;
        do
        {
            consume(TOK_IDENTIFIER, "Expected generic type name.");
            Token type_name = previous_;

            int arg_reg = base + 1 + ngeneric;
            if (arg_reg >= kMaxRegisters)
            {
                error("Too many generic arguments.");
                *out_ngeneric = ngeneric;
                return ngeneric;
            }
            while (state_->next_reg <= arg_reg)
                alloc_reg();

            int type_reg = named_variable(type_name, arg_reg, kNoAssign);
            if (type_reg != arg_reg)
                emit_move(arg_reg, type_reg);
            ngeneric++;
        } while (match(TOK_COMMA));

        consume(TOK_GT, "Expected '>' after generic arguments.");

        /* Compile-time check when the callee's signature is visible: catches
        ** `def f<T>(x)` called as `f<T,U>()`, and (via sig->generic_count==0)
        ** a non-generic function called with `<...>` — both used to silently
        ** compile as extra/misplaced positional arguments. */
        if (sig && sig->generic_count != ngeneric)
        {
            if (sig->generic_count == 0)
                error("Function is not generic.");
            else
                error("Wrong number of type arguments for generic function.");
        }

        consume(TOK_LPAREN, "Expected '(' after generic arguments.");

        int nvalue = argument_list(base + ngeneric, 0, sig);
        consume(TOK_RPAREN, "Expected ')' after arguments.");

        *out_ngeneric = ngeneric;
        /* nvalue may carry the spread flag in bit 7 (see argument_list) —
        ** preserve it untouched, only the low 7 bits are an actual count.
        ** ngeneric + (nvalue's count) must itself stay under 128: past
        ** that, the sum spills into bit 7 and gets misread as a spread
        ** flag by every caller's `if (nargs & 0x80)` check — reject before
        ** that arithmetic can produce a bogus count. kMaxRegisters (250)
        ** bounds each half individually but not their sum, so this can't
        ** be caught earlier by the per-register checks alone. */
        int total = ngeneric + (nvalue & 0x7F);
        if (total > 0x7F)
        {
            error("Too many combined type and value arguments in a generic call.");
            total &= 0x7F;
        }
        return total | (nvalue & 0x80);
    }

    /* Two tokens are "adjacent" when nothing (not even a space) separates
    ** them in the source — comparing the raw pointers avoids needing a
    ** whitespace-aware lexer mode just for this. */
    static inline bool tokens_adjacent(const Token &a, const Token &b)
    {
        return b.start == a.start + a.length;
    }

    /* `f<T>(...)` is generic call syntax ONLY when (a) `f` is already known
    ** to be generic — a script def/method (FuncSig) or a native class
    ** method (ObjNative::generic_arity > 0); `callee_is_generic=false` means
    ** "no, it's a plain variable/expression" and this returns false without
    ** even looking at the tokens — and (b) its complete shape is punctuation
    ** that cannot also be a comparison: the opening '<' glued to the callee
    ** and directly followed by an identifier with no space (`f<T` yes,
    ** `f < T` no), and the closing '>' directly followed by '(' with no
    ** space (`>(` yes, `> (` no). Both conditions are needed: adjacency
    ** alone still reads `f<T, U>(h)` as generic syntax when `f` merely holds
    ** an int — indistinguishable from `f < T, U > (h)` written without
    ** spaces, two chained comparisons in a parenthesized tuple. Ordinary
    ** whitespace is still allowed *inside* the type-argument list
    ** (`f<T, U>(...)`, comma-space is normal style) — only the two boundary
    ** tokens that actually collide with comparison syntax are held to
    ** strict adjacency. */
    bool Compiler::generic_call_ahead(bool callee_is_generic)
    {
        if (!callee_is_generic)
            return false;
        if (!check(TOK_LT))
            return false;
        Token lt = current_;

        LexerState saved = lexer_.save_state();
        Token token = lexer_.next_token();
        if (token.type != TOK_IDENTIFIER || !tokens_adjacent(lt, token))
        {
            lexer_.restore_state(saved);
            return false;
        }

        for (;;)
        {
            token = lexer_.next_token();
            if (token.type != TOK_COMMA)
                break;
            token = lexer_.next_token();
            if (token.type != TOK_IDENTIFIER)
            {
                lexer_.restore_state(saved);
                return false;
            }
        }

        bool is_generic_call = false;
        if (token.type == TOK_GT)
        {
            Token gt = token;
            Token lparen = lexer_.next_token();
            is_generic_call = lparen.type == TOK_LPAREN && tokens_adjacent(gt, lparen);
        }
        lexer_.restore_state(saved);
        return is_generic_call;
    }

    /* =========================================================
    ** Dot access: obj.field or obj.method(args)
    ** ========================================================= */

    /* Looks at the instruction that produced `obj` (always the last one
    ** emitted when a postfix operator follows) and records where it was read
    ** from. Nothing is emitted here. NONE for anything the inverse store
    ** can't be proved safe for: locals (their own register is the home),
    ** call results and every other expression (a value returned by a call is
    ** a copy), a join point right at the end (`(a if c else b.p).x = 1` --
    ** two ways to have produced `obj`), and a parent register the read
    ** clobbered or the allocator already gave back. */
    void Compiler::capture_receiver_origin(int obj, ReceiverOrigin &o) const
    {
        o.kind = ReceiverOrigin::NONE;
        const Emitter &e = state_->emitter;
        const int end = e.current_offset();
        const int start = e.last_op_start();
        if (start < 0 || start >= end || is_local_reg(obj) || e.last_label() >= end)
            return;
        auto parent_ok = [&](int r) { return r != obj && (is_local_reg(r) || r < state_->next_reg); };
        Instruction ins = e.instruction_at(start);
        if (start == end - 1)
        {
            if ((int)ZEN_A(ins) != obj)
                return;
            switch (ZEN_OP(ins))
            {
            case OP_GETFIELD:
            case OP_GETFIELD_IDX:
                if (!parent_ok(ZEN_B(ins)))
                    return;
                o.kind = ZEN_OP(ins) == OP_GETFIELD ? ReceiverOrigin::FIELD : ReceiverOrigin::FIELD_IDX;
                o.parent = ZEN_B(ins);
                o.c = ZEN_C(ins);
                if (ZEN_OP(ins) == OP_GETFIELD && o.c == kFarConstantSlot)
                    o.c = ZEN_BX(e.instruction_at(start - 1));
                break;
            case OP_GETINDEX:
                /* The index register must still hold the index: a local, or
                ** a temporary that is still allocated. */
                if (!parent_ok(ZEN_B(ins)) || !parent_ok(ZEN_C(ins)))
                    return;
                o.kind = ReceiverOrigin::INDEX;
                o.parent = ZEN_B(ins);
                o.c = ZEN_C(ins);
                break;
            case OP_GETGLOBAL:
                o.kind = ReceiverOrigin::GLOBAL;
                o.bx = ZEN_BX(ins);
                break;
            case OP_GETUPVAL:
                o.kind = ReceiverOrigin::UPVAL;
                o.bx = ZEN_B(ins);
                break;
            default:
                break;
            }
        }
        else if (start == end - 2 && ZEN_OP(ins) == OP_GETFIELD_IDXC)
        {
            Instruction w2 = e.instruction_at(end - 1);
            if ((int)ZEN_A(ins) != obj || ZEN_OP(w2) != OP_GETFIELD ||
                ZEN_A(w2) != ZEN_A(ins) || ZEN_B(w2) != ZEN_B(ins) || !parent_ok(ZEN_B(ins)))
                return;
            o.kind = ReceiverOrigin::FIELD_IDXC;
            o.parent = ZEN_B(ins);
            o.c = ZEN_C(ins);
            o.name_ki = ZEN_C(w2);
            if (o.name_ki == kFarConstantSlot)
                o.name_ki = ZEN_BX(e.instruction_at(start - 1));
        }
    }

    /* The inverse store of the read captured above: parent.field = obj,
    ** G = obj, upvalue = obj, parent[idx] = obj. For a heap object this writes the very
    ** reference back (a no-op); for a Vec it stores the modified copy. */
    int Compiler::name_operand(int name_ki, int line)
    {
        if (name_ki < kFarConstantSlot)
            return name_ki;
        state_->emitter.emit_abx(OP_LOADNAME, 0, name_ki, line);
        return kFarConstantSlot;
    }

    void Compiler::emit_receiver_writeback(const ReceiverOrigin &o, int obj, int line)
    {
        Emitter &e = state_->emitter;
        switch (o.kind)
        {
        case ReceiverOrigin::FIELD:
        {
            const int name = name_operand(o.c, line);
            e.emit_abc(OP_SETFIELD_BACK, o.parent, name, obj, line);
            break;
        }
        case ReceiverOrigin::FIELD_IDX:
            e.emit_abc(OP_SETFIELD_IDX, o.parent, o.c, obj, line);
            break;
        case ReceiverOrigin::FIELD_IDXC:
        {
            const int name = name_operand(o.name_ki, line);
            e.emit_abc(OP_SETFIELD_IDXC, o.parent, o.c, obj, line);
            e.emit((uint32_t)ZEN_ENCODE(OP_SETFIELD_BACK, o.parent, name, obj), line);
            break;
        }
        case ReceiverOrigin::GLOBAL:
            e.emit_abx(OP_SETGLOBAL, obj, o.bx, line);
            break;
        case ReceiverOrigin::UPVAL:
            e.emit_abc(OP_SETUPVAL, obj, o.bx, 0, line);
            break;
        case ReceiverOrigin::INDEX:
            e.emit_abc(OP_SETINDEX_BACK, o.parent, o.c, obj, line);
            break;
        case ReceiverOrigin::NONE:
            break;
        }
    }

    /* obj.__dict__ is a copy. What a script writes through it goes to the object here: `obj.__dict__.update(d)` (one dict,
    ** or `**d`) and `obj.__dict__[k] = v`. False: neither, nothing was read. */
    bool Compiler::write_through_dict(int obj, int reg)
    {
        const LexerState ls = lexer_.save_state();
        const Token cur = current_, prev = previous_;
        const int line = previous_.line;
        const int saved = state_->next_reg;
        if (match(TOK_DOT))
        {
            if (match(TOK_IDENTIFIER) && previous_.length == 6 && !memcmp(previous_.start, "update", 6) && match(TOK_LPAREN) &&
                !check(TOK_RPAREN) && peek_token().type != TOK_EQ)
            {
                match(TOK_DSTAR);
                const int from = expression(-1);
                consume(TOK_RPAREN, "obj.__dict__.update() takes one dict: update(d) or update(**d).");
                state_->emitter.emit_abc(OP_COLD, obj, from, COLD_VARS_UPDATE, line);
                state_->next_reg = saved;
                state_->emitter.emit_abc(OP_LOADNIL, reg, 0, 0, line);
                if (obj != reg)
                    free_reg(obj);
                return true;
            }
        }
        else
        {
            int depth = 0;
            Token t = current_;
            do
            {
                if (t.type == TOK_LBRACKET || t.type == TOK_LPAREN || t.type == TOK_LBRACE)
                    depth++;
                else if (t.type == TOK_RBRACKET || t.type == TOK_RPAREN || t.type == TOK_RBRACE)
                    depth--;
                t = lexer_.next_token();
            } while (depth > 0 && t.type != TOK_EOF && t.type != TOK_ERROR);
            lexer_.restore_state(ls);
            if (t.type == TOK_EQ)
            {
                advance(); /* [ */
                const int pair = alloc_reg(), value = alloc_reg();
                const int key = expression(pair);
                if (key != pair)
                    emit_move(pair, key);
                consume(TOK_RBRACKET, "Expected ']' after index.");
                consume(TOK_EQ, "Expected '='.");
                const int got = expression(value);
                if (got != value)
                    emit_move(value, got);
                state_->emitter.emit_abc(OP_COLD, obj, pair, COLD_VARS_SET, line);
                state_->next_reg = saved;
                state_->emitter.emit_abc(OP_LOADNIL, reg, 0, 0, line);
                if (obj != reg)
                    free_reg(obj);
                return true;
            }
        }
        lexer_.restore_state(ls);
        current_ = cur;
        previous_ = prev;
        return false;
    }

    int Compiler::dot_expr(int obj, int dest, AssignLevel can_assign)
    {
        /* Before anything is emitted: where was `obj` read from? */
        ReceiverOrigin origin;
        if (can_assign)
            capture_receiver_origin(obj, origin);
        if (!match(TOK_UNDERSCORE))
            consume(TOK_IDENTIFIER, "Expected field name after '.'.");
        Token field = previous_;
        field.type = TOK_IDENTIFIER;

        /* `self.x: int = 5`: the annotation of an attribute is read and dropped, then the `=` is taken as usual */
        if (can_assign == kStatementAssign && check(TOK_COLON) && !inject_here())
        {
            advance();
            skip_type_atom();
            skip_nullable_suffix();
            if (!check(TOK_EQ))
                error_at_current("An annotated attribute needs a value: 'self.x: int = 0'.");
        }

        int reg = (dest >= 0) ? dest : alloc_reg();

        if (field.length == 9 && memcmp(field.start, "__class__", 9) == 0)
        {
            /* type(obj) */
            const int fn = alloc_reg();
            const int arg = alloc_reg();
            state_->emitter.emit_abx(OP_GETGLOBAL, fn, find_or_add_global("type", 4), field.line);
            emit_move(arg, obj);
            state_->emitter.emit_abc(OP_CALL, fn, 1, 1, field.line);
            emit_move(reg, fn);
            free_reg(arg);
            free_reg(fn);
            if (obj != reg)
                free_reg(obj);
            return reg;
        }

        if (field.length == 8 && memcmp(field.start, "__dict__", 8) == 0 && (check(TOK_DOT) || check(TOK_LBRACKET)) &&
            write_through_dict(obj, reg))
            return reg;

        /* Resolved once, reused by both generic_call_ahead() checks below —
        ** a null sig (method name not seen by the pre-scan, or `obj` isn't
        ** provably an instance of a known class) means `<` after `field`
        ** can never be read as a generic call, only as a comparison —
        ** UNLESS the receiver's static class is a native class with this
        ** name registered as a generic method (ClassBuilder::generic_method,
        ** which script pre-scan knows nothing about). */
        bool sig_guessed = false;
        const FuncSig *method_sig = method_signature(obj, field, &sig_guessed);
        int native_generic_arity = 0;
        bool is_native_generic = false;
        const char *receiver_class_name = nullptr;
        int32_t receiver_class_len = 0;
        bool receiver_exact = false;
        const bool receiver_has_static_class =
            receiver_static_class(obj, receiver_class_name, receiver_class_len, &receiver_exact);
        const bool receiver_is_typed_subscript = (obj == typed_subscript_reg_);
        if (receiver_is_typed_subscript)
            typed_subscript_reg_ = -1; /* type belongs to this one dot only */
        typed_call_reg_ = -1;          /* likewise: consumed by this dot or gone */
        /* The declaration the receiver's static class resolves `field` to
        ** (method_signature() only knows locals and self). */
        const FuncSig *static_sig = receiver_has_static_class
                                        ? find_method_in_chain(receiver_class_name, receiver_class_len, field)
                                        : nullptr;
        if (!method_sig)
        {
            if (receiver_has_static_class)
                is_native_generic = native_generic_method_arity(receiver_class_name, receiver_class_len,
                                                                  field, native_generic_arity);
            else
                is_native_generic = native_generic_method_any(field, native_generic_arity);
        }
        bool method_is_generic = method_sig || is_native_generic;

        /* `self.name` where name is a method of this class (or an ancestor)
        ** and is only read -- called, or taken as a value (`cb = self.on_x`,
        ** a bound method) -- is not a field access. The field fast path
        ** below would register `name` as a class field (a nil slot that
        ** then shadows the method) and read it. Assignment still takes the
        ** field path. */
        bool self_method_use = false;
        if (is_current_class_instance(obj))
        {
            const bool own = class_has_method(field);
            /* a method only a subclass declares: by name, so a subclass instance finds the method */
            const bool below = !own && in_class_ &&
                               method_overridden_below(current_class_.start, current_class_.length, field);
            if (own || below)
            {
                const bool assign_ahead =
                    can_assign && (check(TOK_EQ) || inject_here() || check(TOK_PLUS_EQ) || check(TOK_MINUS_EQ) ||
                                   check(TOK_STAR_EQ) || check(TOK_SLASH_EQ) || check(TOK_PERCENT_EQ) ||
                                   check(TOK_DSLASH_EQ) || check(TOK_DSTAR_EQ) || check(TOK_AMP_EQ) ||
                                   check(TOK_PIPE_EQ) || check(TOK_CARET_EQ) || check(TOK_LSHIFT_EQ) ||
                                   check(TOK_RSHIFT_EQ));
                if (own && assign_ahead &&
                    !native_property_of(current_class_.start, current_class_.length, token_string(field)))
                    error_field_hides_method(field);
                self_method_use = !assign_ahead || below;
            }
        }

        /* `self.name` where name is a native property of an engine ancestor
        ** (ClassBuilder::property, e.g. Node3D.position) -- read, written,
        ** augmented or called -- is not a field of this class either. The
        ** field fast path would register `name` as a class field, and the
        ** runtime looks fields up before properties, so that phantom slot
        ** would shadow the C++ member. Stay on the by-name GETFIELD /
        ** SETFIELD, whose slow path finds the property. */
        const bool own_attribute = field.length > 6 && !memcmp(field.start, "__", 2) && /* answered by the VM, never a field */
                                   (token_is(field, "__dict__") || token_is(field, "__doc__") || token_is(field, "__cause__") ||
                                    token_is(field, "__context__"));
        const bool self_property_use =
            is_current_class_instance(obj) && in_class_ &&
            (own_attribute || native_property_of(current_class_.start, current_class_.length, token_string(field)));

        /* --- Fast path: self.field inside a method → OP_GETFIELD_IDX / OP_SETFIELD_IDX --- */
        if (is_current_class_instance(obj) && !self_method_use && !self_property_use && !class_layout_open_)
        {
            ObjString *fname = token_string(field);
            /* `self.f(...)` calls whatever `f` is by name: it does not make `f` a field */
            const bool call_ahead = check(TOK_LPAREN) || generic_call_ahead(method_is_generic);
            int fidx = call_ahead ? lookup_class_field(fname) : add_class_field(fname);
            if (fidx >= 0 && fidx <= 255)
            {
                /* Assignment: self.field = expr */
                if (can_assign && match_assign())
                {
                    int rhs_start = state_->emitter.current_offset();
                    const bool injected = inject_reg_ >= 0;
                    int val = assigned_value();
                    {
                        bool rhs_none = state_->emitter.current_offset() == rhs_start + 1 &&
                                        ZEN_OP(state_->emitter.instruction_at(rhs_start)) == OP_LOADNIL &&
                                        (int)ZEN_A(state_->emitter.instruction_at(rhs_start)) == val;
                        note_field_class(fidx, rhs_none);
                    }
                    state_->emitter.emit_abc(OP_SETFIELD_IDX, obj, fidx, val, field.line);

                    /* Fuse the exact bytecode shape produced by
                    **   self.x = self.x + self.vx * dt
                    ** into one numeric hot path. Its four following words
                    ** are deliberately retained: if a field becomes a
                    ** string or an overloaded object, the VM runs those
                    ** ordinary instructions unchanged. */
                    int rhs_end = state_->emitter.current_offset();
                    if (rhs_end == rhs_start + 5)
                    {
                        Instruction load_x = state_->emitter.instruction_at(rhs_start);
                        Instruction load_v = state_->emitter.instruction_at(rhs_start + 1);
                        Instruction mul = state_->emitter.instruction_at(rhs_start + 2);
                        Instruction add = state_->emitter.instruction_at(rhs_start + 3);
                        Instruction store_x = state_->emitter.instruction_at(rhs_start + 4);
                        if (ZEN_OP(load_x) == OP_GETFIELD_IDX &&
                            ZEN_OP(load_v) == OP_GETFIELD_MUL &&
                            ZEN_OP(mul) == OP_MUL &&
                            ZEN_OP(add) == OP_ADD &&
                            ZEN_OP(store_x) == OP_SETFIELD_IDX &&
                            ZEN_B(load_x) == obj &&
                            ZEN_B(load_v) == obj &&
                            ZEN_A(load_x) == ZEN_B(add) &&
                            ZEN_A(load_v) == ZEN_B(mul) &&
                            ZEN_A(mul) == ZEN_C(add) &&
                            ZEN_A(add) == ZEN_C(store_x) &&
                            ZEN_A(store_x) == obj &&
                            ZEN_C(load_x) == fidx &&
                            ZEN_B(store_x) == fidx)
                        {
                            state_->emitter.rewrite_opcode_at(rhs_start, OP_FIELD_MULADD);
                        }
                    }
                    if (can_assign == kChainAssign)
                        emit_move(reg, val); /* the value of `a.n = v` is v, for the `x = a.n = v` around it */
                    if (val != reg && !injected)
                        free_reg(val);
                    if (obj != reg)
                        free_reg(obj);
                    return reg;
                }
                /* Augmented assign: self.field += expr  */
                if (can_assign == kStatementAssign && (check(TOK_PLUS_EQ) || check(TOK_MINUS_EQ) ||
                                   check(TOK_STAR_EQ) || check(TOK_SLASH_EQ) || check(TOK_PERCENT_EQ) ||
                                   check(TOK_DSLASH_EQ) || check(TOK_DSTAR_EQ) || check(TOK_AMP_EQ) || check(TOK_PIPE_EQ) || check(TOK_CARET_EQ) || check(TOK_LSHIFT_EQ) || check(TOK_RSHIFT_EQ)))
                {
                    Token op = current_;
                    advance();
                    OpCode arith;
                    switch (op.type)
                    {
                    case TOK_PLUS_EQ:   arith = OP_ADD_AUG;  break;
                    case TOK_MINUS_EQ:  arith = OP_SUB_AUG;  break;
                    case TOK_STAR_EQ:   arith = OP_MUL_AUG;  break;
                    case TOK_SLASH_EQ:  arith = OP_DIV_AUG;  break;
                    case TOK_DSLASH_EQ: arith = OP_IDIV_AUG; break;
                    case TOK_DSTAR_EQ:  arith = OP_POW_AUG;  break;  case TOK_AMP_EQ:  arith = OP_BAND_AUG;  break;  case TOK_PIPE_EQ:  arith = OP_BOR_AUG;  break;  case TOK_CARET_EQ:  arith = OP_BXOR_AUG;  break;  case TOK_LSHIFT_EQ:  arith = OP_SHL_AUG;  break;  case TOK_RSHIFT_EQ:  arith = OP_SHR_AUG;  break;
                    default:            arith = OP_MOD_AUG;  break;
                    }
                    int tmp = alloc_reg();
                    state_->emitter.emit_abc(OP_GETFIELD_IDX, tmp, obj, fidx, field.line);
                    int rhs_start = state_->emitter.current_offset();
                    int rhs = expression(-1);
                    note_field_class(fidx, false);
                    /* `self.hp -= 1`: the same ADDI/SUBI folding locals get. */
                    bool folded = false;
                    if ((arith == OP_ADD_AUG || arith == OP_SUB_AUG) &&
                        state_->emitter.current_offset() == rhs_start + 1)
                    {
                        Instruction li = state_->emitter.instruction_at(rhs_start);
                        int imm = ZEN_SBX(li);
                        if (ZEN_OP(li) == OP_LOADI && (int)ZEN_A(li) == rhs && imm >= -128 && imm <= 127)
                        {
                            state_->emitter.shrink_to(rhs_start);
                            free_reg(rhs);
                            state_->emitter.emit_abc(arith == OP_ADD_AUG ? OP_ADDI_AUG : OP_SUBI_AUG,
                                                     tmp, tmp, (uint8_t)(int8_t)imm, op.line);
                            folded = true;
                        }
                    }
                    if (!folded)
                    {
                        emit_arith(arith, tmp, tmp, rhs, rhs_start, op.line);
                        free_reg(rhs);
                    }
                    state_->emitter.emit_abc(OP_SETFIELD_IDX, obj, fidx, tmp, op.line);
                    free_reg(tmp);
                    if (obj != reg)
                        free_reg(obj);
                    return reg;
                }
                /* Method call: self.method(args) — fall through to normal path */
                if (!check(TOK_LPAREN) && !generic_call_ahead(method_is_generic))
                {
                    /* Read field */
                    state_->emitter.emit_abc(OP_GETFIELD_IDX, reg, obj, fidx, field.line);
                    /* `self.left.check()`: if every constructor ever stored
                    ** in this field was a Tree, the next link dispatches as
                    ** one (checked forms: a wrong guess only costs speed). */
                    Token fcls;
                    if (current_.type == TOK_DOT &&
                        field_class_guess(current_class_.start, current_class_.length, fidx, fcls))
                    {
                        typed_call_reg_ = reg;
                        typed_call_class_ = fcls;
                        typed_call_exact_ = false;
                    }
                    if (obj != reg)
                        free_reg(obj);
                    return reg;
                }
            }
        }

        /* A receiver of statically known class other than the one being
        ** compiled (annotated parameter, inferred local, Array[T] element,
        ** self-returning chain): use the checked direct-index form, whose
        ** second word is the by-name access it falls back to. */
        int checked_fidx = -1;
        if (receiver_has_static_class)
        {
            checked_fidx = registry_field_index(receiver_class_name, receiver_class_len, token_string(field));
            if (checked_fidx > 255)
                checked_fidx = -1;
        }

        /* `Enemy.speed = v` on a script class whose variable written_through_class did not find: refused (see
        ** ZEN_CLASS_VAR_WRITE_MSG); a class reached through a variable is caught by the VM. */
        if (can_assign && origin.kind == ReceiverOrigin::GLOBAL && vm_ &&
            (check(TOK_EQ) || check(TOK_PLUS_EQ) || check(TOK_MINUS_EQ) || check(TOK_STAR_EQ) ||
             check(TOK_SLASH_EQ) || check(TOK_PERCENT_EQ) || check(TOK_DSLASH_EQ) || check(TOK_DSTAR_EQ) ||
             check(TOK_AMP_EQ) || check(TOK_PIPE_EQ) || check(TOK_CARET_EQ) || check(TOK_LSHIFT_EQ) ||
             check(TOK_RSHIFT_EQ)))
        {
            const char *gname = vm_->global_name(origin.bx);
            if (gname && script_class_field(gname, (int32_t)strlen(gname), token_string(field)) &&
                !written_through_class(field.start, field.length))
            {
                char msg[512];
                snprintf(msg, sizeof msg, ZEN_CLASS_VAR_WRITE_MSG, (int)strlen(gname), gname, field.length,
                         field.start);
                error_at(field, msg);
            }
        }

        /* Assignment: obj.field = expr */
        if (can_assign && match_assign())
        {
            const bool injected = inject_reg_ >= 0;
            int val = assigned_value();
            int name_ki = state_->emitter.add_string_constant(field.start, field.length);
            const int name = name_operand(name_ki, previous_.line);
            if (checked_fidx >= 0)
            {
                state_->emitter.emit_abc(OP_SETFIELD_IDXC, obj, checked_fidx, val, previous_.line);
                state_->emitter.emit((uint32_t)ZEN_ENCODE(OP_SETFIELD, obj, name, val), previous_.line);
            }
            else
                state_->emitter.emit_abc(OP_SETFIELD, obj, name, val, previous_.line);
            emit_receiver_writeback(origin, obj, previous_.line);
            if (can_assign == kChainAssign)
                emit_move(reg, val);
            if (!injected)
                free_reg(val);
            if (obj != reg)
                free_reg(obj);
            return reg;
        }

        /* Augmented assignment on any other receiver: obj.field += expr */
        if (can_assign == kStatementAssign && (check(TOK_PLUS_EQ) || check(TOK_MINUS_EQ) ||
                           check(TOK_STAR_EQ) || check(TOK_SLASH_EQ) || check(TOK_PERCENT_EQ) ||
                           check(TOK_DSLASH_EQ) || check(TOK_DSTAR_EQ) || check(TOK_AMP_EQ) || check(TOK_PIPE_EQ) || check(TOK_CARET_EQ) || check(TOK_LSHIFT_EQ) || check(TOK_RSHIFT_EQ)))
        {
            Token op = current_;
            advance();
            OpCode arith;
            switch (op.type)
            {
            case TOK_PLUS_EQ:   arith = OP_ADD_AUG;  break;
            case TOK_MINUS_EQ:  arith = OP_SUB_AUG;  break;
            case TOK_STAR_EQ:   arith = OP_MUL_AUG;  break;
            case TOK_SLASH_EQ:  arith = OP_DIV_AUG;  break;
            case TOK_DSLASH_EQ: arith = OP_IDIV_AUG; break;
            case TOK_DSTAR_EQ:  arith = OP_POW_AUG;  break;  case TOK_AMP_EQ:  arith = OP_BAND_AUG;  break;  case TOK_PIPE_EQ:  arith = OP_BOR_AUG;  break;  case TOK_CARET_EQ:  arith = OP_BXOR_AUG;  break;  case TOK_LSHIFT_EQ:  arith = OP_SHL_AUG;  break;  case TOK_RSHIFT_EQ:  arith = OP_SHR_AUG;  break;
            default:            arith = OP_MOD_AUG;  break;
            }
            int name_ki = state_->emitter.add_string_constant(field.start, field.length);
            int tmp = alloc_reg();
            const int read_name = name_operand(name_ki, field.line);
            if (checked_fidx >= 0)
            {
                state_->emitter.emit_abc(OP_GETFIELD_IDXC, tmp, obj, checked_fidx, field.line);
                state_->emitter.emit((uint32_t)ZEN_ENCODE(OP_GETFIELD, tmp, obj, read_name), field.line);
            }
            else
                state_->emitter.emit_abc(OP_GETFIELD, tmp, obj, read_name, field.line);
            int rhs_start = state_->emitter.current_offset();
            int rhs = expression(-1);
            bool folded = false;
            if ((arith == OP_ADD_AUG || arith == OP_SUB_AUG) &&
                state_->emitter.current_offset() == rhs_start + 1)
            {
                Instruction li = state_->emitter.instruction_at(rhs_start);
                int imm = ZEN_SBX(li);
                if (ZEN_OP(li) == OP_LOADI && (int)ZEN_A(li) == rhs && imm >= -128 && imm <= 127)
                {
                    state_->emitter.shrink_to(rhs_start);
                    free_reg(rhs);
                    state_->emitter.emit_abc(arith == OP_ADD_AUG ? OP_ADDI_AUG : OP_SUBI_AUG,
                                             tmp, tmp, (uint8_t)(int8_t)imm, op.line);
                    folded = true;
                }
            }
            if (!folded)
            {
                emit_arith(arith, tmp, tmp, rhs, rhs_start, op.line);
                free_reg(rhs);
            }
            const int write_name = name_operand(name_ki, op.line);
            if (checked_fidx >= 0)
            {
                state_->emitter.emit_abc(OP_SETFIELD_IDXC, obj, checked_fidx, tmp, op.line);
                state_->emitter.emit((uint32_t)ZEN_ENCODE(OP_SETFIELD, obj, write_name, tmp), op.line);
            }
            else
                state_->emitter.emit_abc(OP_SETFIELD, obj, write_name, tmp, op.line);
            emit_receiver_writeback(origin, obj, op.line);
            free_reg(tmp);
            if (obj != reg)
                free_reg(obj);
            return reg;
        }

        /* Method call: obj.method(args) */
        if (check(TOK_LPAREN) || generic_call_ahead(method_is_generic))
        {
            /* We need a contiguous [receiver, arg1, arg2, ...] block, with
            ** arguments landing at base+1, base+2, ... — so reusing obj as
            ** base is only safe when obj is BOTH (a) not a local (the call
            ** result would clobber it) AND (b) the top of the register
            ** stack (anything below the top between obj and next_reg is
            ** still-live state argument placement would overwrite). Case
            ** (b) is exactly the unnamed temporary a previous call/
            ** sub-expression just produced with nothing allocated after it
            ** — the common shape of a chained `x.a().b()` — where reusing
            ** it in place skips both the MOVE in (obj -> base) and,
            ** correspondingly, the MOVE out below. Same trick already used
            ** by logical_and()/logical_or() for their left operand, plus
            ** the top-of-stack check free_reg() itself relies on. */
            /* `reg` was allocated speculatively at the top of dot_expr for
            ** the field-read shape; a method call's result lands in `base`
            ** instead, so that register is dead here. Give it back BEFORE
            ** the top-of-stack test below — otherwise it sits above obj and
            ** makes a receiver that really is the newest temporary (e.g.
            ** `xs[i].m()`, `f().m()` as a statement) look like it isn't,
            ** costing a fresh base + MOVE on every such call. */
            if (dest < 0)
                free_reg(reg);
            bool obj_is_local = false;
            bool obj_captured = false;
            for (int i = 0; i < state_->local_count; i++)
            {
                if (state_->locals[i].reg == obj)
                {
                    obj_is_local = true;
                    obj_captured = state_->locals[i].captured;
                    break;
                }
            }
            bool obj_is_top = (obj == state_->next_reg - 1);
            int base = (!obj_is_local && obj_is_top) ? obj : alloc_reg();
            /* A local receiver of a plain call (`b.m(...)`, `self.m(...)`)
            ** is copied into `base` by OP_INVOKE_R / OP_INVOKE_VT_R itself,
            ** saving the MOVE dispatch. Not when a closure could reassign
            ** the local while the arguments are evaluated (captured local:
            ** the copy must happen before them, as it would in Python), nor
            ** inside a multi-assign RHS (C must stay the result count). */
            bool receiver_in_c = obj_is_local && !obj_captured && !multi_assign_rhs_ &&
                                 check(TOK_LPAREN) && obj <= 255;
            if (base != obj && !receiver_in_c)
                emit_move(base, obj);
            /* A signature found only by name (the one class in this file that
            ** declares the method) says nothing about what the receiver
            ** really is: it may be an instance of a class from an imported
            ** module with the same method name and other parameters.
            ** Keywords then go to the callee by name at run time. */
            const FuncSig *sig = sig_guessed ? nullptr : method_sig;
            int sel = vm_->intern_selector(field.start, field.length);
            int name_ki = state_->emitter.add_string_constant(field.start, field.length);
            bool plain_call = false;

            /* `math.sqrt(x)`: the receiver was just read from a global that `import` bound */
            bool module_receiver = false;
            if (check(TOK_LPAREN) && (receiver_in_c || base == obj))
            {
                Emitter &em = state_->emitter;
                const int last = em.current_offset() - 1;
                if (last >= 0 && em.last_op_start() == last)
                {
                    const Instruction gi = em.instruction_at(last);
                    module_receiver = ZEN_OP(gi) == OP_GETGLOBAL && (int)ZEN_A(gi) == obj &&
                                      is_imported_global((int)ZEN_BX(gi));
                }
            }

            if (check(TOK_LPAREN))
            {
                plain_call = true;
                advance(); /* consume '(' */
                eager_args_ = !method_sig && ((field.length == 4 && memcmp(field.start, "join", 4) == 0) ||
                                              (field.length == 6 && memcmp(field.start, "extend", 6) == 0));
                int nargs = argument_list(base, 0, sig);
                consume(TOK_RPAREN, "Expected ')' after arguments.");

                /* A call whose receiver has a declared class (including
                   `self`) can use its selector slot directly. Classes are
                   closed after their definition, so this is stable; retain
                   OP_INVOKE for arrays, maps and unknown values. */
                /* `method_sig` exists for ordinary methods too: it is also
                ** used to parse keyword arguments. Only a declaration with
                ** actual type parameters needs OP_INVOKE_GENERIC; those are
                ** the calls OP_INVOKE_VT cannot represent. */
                const bool method_has_type_params =
                    (method_sig && method_sig->generic_count > 0) || is_native_generic;
                /* Array[T][i].method(...) can take the fully static opcode
                ** when the scanner knows every value argument is present.
                ** It is intentionally opt-in through Array[T]: a plain
                ** dynamic receiver keeps the checked call semantics. */
                const bool exact_typed_array_call = receiver_is_typed_subscript &&
                    method_sig && method_sig->takes_keywords &&
                    !method_has_type_params && !(nargs & 0xC0) &&
                    nargs == method_sig->param_count && sel <= 255;
                if (exact_typed_array_call)
                {
                    state_->emitter.emit_abc(OP_INVOKE_VT_FAST, base, nargs, sel, field.line);
                }
                else if (receiver_has_static_class && !method_has_type_params)
                {
                    /* Same two words as OP_INVOKE; the VM tries the vtable
                    ** slot first and re-enters OP_INVOKE for anything else. */
                    if (receiver_in_c)
                        state_->emitter.emit_abc(OP_INVOKE_VT_R, base, nargs, obj, field.line);
                    else
                        state_->emitter.emit_abc(OP_INVOKE_VT, base, nargs, 1, field.line);
                    state_->emitter.emit((uint32_t)((sel << 16) | (name_ki & 0xFFFF)), field.line);
                }
                else
                {
                    if (module_receiver && !(nargs & 0xC0))
                        state_->emitter.emit_abc(OP_CALLMOD, base, nargs, receiver_in_c ? obj : base, field.line);
                    if (receiver_in_c)
                        state_->emitter.emit_abc(OP_INVOKE_R, base, nargs, obj, field.line);
                    else
                        state_->emitter.emit_abc(OP_INVOKE, base, nargs, 1, field.line);
                    state_->emitter.emit((uint32_t)((sel << 16) | (name_ki & 0xFFFF)), field.line);
                }
            }
            else
            {
                int ngeneric = 0;
                int nargs = generic_argument_list(base, method_sig, &ngeneric);
                if (nargs & 0x80)
                {
                    error("Cannot spread arguments into a generic call.");
                    nargs &= 0x7F;
                }
                /* generic_argument_list only cross-checks ngeneric against a
                ** script FuncSig (sig!=null); a native generic method has no
                ** FuncSig, so check its ObjNative::generic_arity here — same
                ** "wrong number of type arguments" error either way. */
                if (is_native_generic && ngeneric != native_generic_arity)
                {
                    error("Wrong number of type arguments for generic function.");
                }

                /* 3-word instruction: OP_INVOKE_GENERIC + name constant + ngeneric */
                state_->emitter.emit_abc(OP_INVOKE_GENERIC, base, nargs, 1, field.line);
                state_->emitter.emit((uint32_t)((sel << 16) | (name_ki & 0xFFFF)), field.line);
                state_->emitter.emit((uint32_t)ngeneric, field.line);
            }

            state_->next_reg = base + 1;
            /* A self-returning method on a receiver of known class leaves a
            ** value of that same class in `base`: the next link of the
            ** chain (`a.b().c()`) can dispatch statically as well. Recorded
            ** only when a dot follows at once — the fact never outlives
            ** this chain. A receiver known only by annotation may be a
            ** subclass instance, so its override must not change the
            ** promise. */
            if (plain_call && receiver_has_static_class && current_.type == TOK_DOT &&
                static_sig && static_sig->returns_self &&
                (receiver_exact || !method_overridden_below(receiver_class_name, receiver_class_len, field)))
            {
                typed_call_reg_ = base;
                typed_call_class_.type = TOK_IDENTIFIER;
                typed_call_class_.start = receiver_class_name;
                typed_call_class_.length = receiver_class_len;
                typed_call_class_.line = field.line;
                typed_call_exact_ = receiver_exact;
            }
            /* Defer the move into dest when another link continues the
            ** chain right after (`a.b().c()`, `a.b()[0]`, `a.b()(x)`) —
            ** see call_expr()'s identical comment and chain_continues(). */
            if (dest >= 0 && dest != base && !chain_continues())
            {
                emit_move(dest, base);
                free_reg(base);
                return dest;
            }
            return base;
        }

        /* Field read */
        int name_ki = state_->emitter.add_string_constant(field.start, field.length);
        if (checked_fidx >= 0)
        {
            const int name = name_operand(name_ki, field.line);
            state_->emitter.emit_abc(OP_GETFIELD_IDXC, reg, obj, checked_fidx, field.line);
            state_->emitter.emit((uint32_t)ZEN_ENCODE(OP_GETFIELD, reg, obj, name), field.line);
            Token fcls;
            if (current_.type == TOK_DOT &&
                field_class_guess(receiver_class_name, receiver_class_len, checked_fidx, fcls))
            {
                typed_call_reg_ = reg;
                typed_call_class_ = fcls;
                typed_call_exact_ = false;
            }
        }
        else
        {
            const int name = name_operand(name_ki, field.line);
            state_->emitter.emit_abc(OP_GETFIELD, reg, obj, name, field.line);
        }
        if (obj != reg)
            free_reg(obj);
        return reg;
    }

    /* =========================================================
    ** Optional chaining: obj?.field
    **
    ** If obj is nil, result is nil (no error).
    ** Read-only — cannot assign through ?.
    ** ========================================================= */

    int Compiler::safe_dot_expr(int obj, int dest)
    {
        int line = previous_.line;
        int reg = dest >= 0 ? dest : alloc_reg();
        if (obj != reg)
            emit_move(reg, obj);

        /* If reg is nil (falsy), skip field access — result stays nil */
        int jump = state_->emitter.emit_jump(OP_JMPIFNOT, reg, line);

        /* Parse field name */
        consume(TOK_IDENTIFIER, "Expected field name after '?.'.");
        Token field = previous_;
        int name_ki = state_->emitter.add_string_constant(field.start, field.length);

        const int name = name_operand(name_ki, line);
        state_->emitter.emit_abc(OP_GETFIELD, reg, reg, name, line);
        state_->emitter.patch_jump(jump);

        if (obj != reg)
            free_reg(obj);
        return reg;
    }

    /* =========================================================
    ** Null coalescing: left ?? right
    **
    ** If left is truthy, result is left. Otherwise, result is right.
    ** ========================================================= */

    int Compiler::null_coalesce(int left, int dest)
    {
        int line = previous_.line;
        int reg = dest >= 0 ? dest : alloc_reg();
        if (left != reg)
            emit_move(reg, left);

        /* If reg is truthy (not nil/false), skip right side */
        int jump = state_->emitter.emit_jump(OP_JMPIF, reg, line);

        /* Parse right operand. dest=-1, not reg — same reasoning as
        ** logical_and()/logical_or(): avoids forcing a premature MOVE of a
        ** bare self/local before a following `.field` can use
        ** OP_GETFIELD_IDX's O(1) path. */
        int right = parse_precedence(PREC_OR + 1, -1);
        if (right != reg)
        {
            emit_move(reg, right);
            free_reg(right);
        }

        state_->emitter.patch_jump(jump);

        if (left != reg)
            free_reg(left);
        return reg;
    }

    /* =========================================================
    ** Subscript: obj[index] or obj[index] = val
    ** ========================================================= */

    /* a[x, y] is a[(x, y)]: with a comma after the first index, the index becomes a tuple. */
    int Compiler::subscript_tuple_tail(int index)
    {
        if (!check(TOK_COMMA))
            return index;
        int tup = alloc_reg();
        const int new_at = state_->emitter.current_offset();
        state_->emitter.emit_abc(OP_NEWTUPLE, tup, 0, 0, previous_.line);
        state_->emitter.emit_abc(OP_APPEND, tup, index, 0, previous_.line);
        int count = 1;
        while (match(TOK_COMMA))
        {
            if (check(TOK_RBRACKET))
                break;
            int elem = check(TOK_COLON) ? -1 : expression(-1);
            if (check(TOK_COLON))
                elem = slice_object(elem);
            state_->emitter.emit_abc(OP_APPEND, tup, elem, 0, previous_.line);
            free_reg(elem);
            count++;
        }
        size_array_literal(state_->emitter, new_at, count);
        if (index == tup - 1 && !is_local_reg(index))
        {
            emit_move(index, tup);
            free_reg(tup);
            return index;
        }
        return tup;
    }

    int Compiler::subscript_expr(int obj, int dest, AssignLevel can_assign)
    {
        int index = check(TOK_COLON) ? -1 : expression(-1);

        /* Slice: a[start:stop:step]; m[1:, 0] is an index that has a slice in it. */
        if (check(TOK_COLON))
        {
            if (!slice_in_tuple_ahead())
                return slice_expr(obj, dest, index, can_assign);
            index = slice_object(index);
        }

        index = subscript_tuple_tail(index);

        consume(TOK_RBRACKET, "Expected ']' after subscript.");

        const char *element_class_name = nullptr;
        int32_t element_class_len = 0;
        const bool has_typed_element =
            array_element_class(obj, element_class_name, element_class_len);

        int reg = (dest >= 0) ? dest : alloc_reg();

        /* Assignment: obj[idx] = expr */
        if (can_assign && match_assign())
        {
            /* Preserve a container/index that lives in a temporary across
            ** the RHS evaluation. A local needs no copy: it is read after
            ** the RHS, which is also the order Python evaluates
            ** `a[i] = f()` in (RHS first, then the target). This is the
            ** `dist[nb] = d` / `keys[i] = keys[p]` shape of every array
            ** algorithm — two MOVEs per store otherwise. */
            int obj_hold = obj;
            int idx_hold = index;
            const bool injected = inject_reg_ >= 0;
            if (!injected && !is_local_reg(obj))
            {
                obj_hold = alloc_reg();
                emit_move(obj_hold, obj);
            }
            if (!injected && !is_local_reg(index))
            {
                idx_hold = alloc_reg();
                emit_move(idx_hold, index);
            }

            int val = assigned_value();
            state_->emitter.emit_abc(OP_SETINDEX, obj_hold, idx_hold, val, previous_.line);
            if (can_assign == kChainAssign)
                emit_move(reg, val);
            if (!injected)
                free_reg(val);
            if (idx_hold != index)
                free_reg(idx_hold);
            if (obj_hold != obj)
                free_reg(obj_hold);
            free_reg(index);
            if (obj != reg)
                free_reg(obj);
            return reg;
        }

        /* Augmented assignment: obj[idx] += expr etc. */
        if (can_assign == kStatementAssign && (check(TOK_PLUS_EQ) || check(TOK_MINUS_EQ) ||
                           check(TOK_STAR_EQ) || check(TOK_SLASH_EQ) ||
                           check(TOK_PERCENT_EQ) || check(TOK_DSLASH_EQ) ||
                           check(TOK_DSTAR_EQ) || check(TOK_AMP_EQ) || check(TOK_PIPE_EQ) || check(TOK_CARET_EQ) || check(TOK_LSHIFT_EQ) || check(TOK_RSHIFT_EQ)))
        {
            Token op = current_;
            advance();
            /* Read current value */
            state_->emitter.emit_abc(OP_GETINDEX, reg, obj, index, previous_.line);
            int rhs_start = state_->emitter.current_offset();
            int rhs = expression(-1);
            const OpCode arith = augmented_opcode(op.type);
            emit_arith(arith, reg, reg, rhs, rhs_start, previous_.line);
            free_reg(rhs);
            state_->emitter.emit_abc(OP_SETINDEX, obj, index, reg, previous_.line);
            free_reg(index);
            if (obj != reg)
                free_reg(obj);
            return reg;
        }

        /* Read */
        state_->emitter.emit_abc(OP_GETINDEX, reg, obj, index, previous_.line);
        if (has_typed_element)
        {
            typed_subscript_reg_ = reg;
            typed_subscript_class_.start = element_class_name;
            typed_subscript_class_.length = element_class_len;
        }
        else
        {
            typed_subscript_reg_ = -1;
        }
        free_reg(index);
        if (obj != reg)
            free_reg(obj);
        return reg;
    }

    /* =========================================================
    ** Slice: container[start:stop:step]
    ** start_reg >= 0  → already evaluated start
    ** start_reg == -1 → start omitted (None)
    ** R[base]=start, R[base+1]=stop, R[base+2]=step
    ** ========================================================= */

    int Compiler::slice_operands(int start_reg)
    {
        const int base = slice_parts(start_reg);
        consume(TOK_RBRACKET, "Expected ']' after slice.");
        return base;
    }

    /* current_ is the ':' of a slice: does a comma come before the ']' that ends the index? */
    bool Compiler::slice_in_tuple_ahead()
    {
        const LexerState ls = lexer_.save_state();
        int depth = 0;
        bool comma = false;
        for (;;)
        {
            const TokenType t = lexer_.next_token().type;
            if (t == TOK_EOF || t == TOK_ERROR || (depth == 0 && t == TOK_RBRACKET))
                break;
            if (t == TOK_LAMBDA)
            {
                /* the commas of its parameters */
                TokenType p;
                do
                    p = lexer_.next_token().type;
                while (p != TOK_COLON && p != TOK_EOF && p != TOK_ERROR);
                continue;
            }
            if (t == TOK_LPAREN || t == TOK_LBRACKET || t == TOK_LBRACE)
                depth++;
            else if (t == TOK_RPAREN || t == TOK_RBRACKET || t == TOK_RBRACE)
                depth--;
            else if (t == TOK_COMMA && depth == 0)
            {
                comma = true;
                break;
            }
        }
        lexer_.restore_state(ls);
        return comma;
    }

    /* start:stop:step as an object of the class slice, for an index of several parts */
    int Compiler::slice_object(int start_reg)
    {
        const bool reuse = start_reg >= 0 && !is_local_reg(start_reg);
        const int base = slice_parts(start_reg);
        const int reg = reuse ? start_reg : base;
        state_->emitter.emit_abc(OP_COLD, reg, base, COLD_MAKE_SLICE, previous_.line);
        state_->next_reg = reg + 1;
        return reg;
    }

    int Compiler::slice_parts(int start_reg)
    {
        int line = previous_.line;
        int base = alloc_reg(); /* start */

        if (start_reg >= 0)
        {
            if (start_reg != base)
                emit_move(base, start_reg);
            free_reg(start_reg);
        }
        else
        {
            state_->emitter.emit_abc(OP_LOADNIL, base, 0, 0, line);
        }

        advance(); /* consume ':' */

        int stop_reg = alloc_reg(); /* must be base+1 */

        /* stop */
        if (check(TOK_RBRACKET) || check(TOK_COLON) || check(TOK_COMMA))
        {
            state_->emitter.emit_abc(OP_LOADNIL, stop_reg, 0, 0, line);
        }
        else
        {
            int v = expression(stop_reg);
            if (v != stop_reg)
                emit_move(stop_reg, v);
            state_->next_reg = stop_reg + 1;
        }

        /* step */
        int step_reg = alloc_reg(); /* must be base+2 */
        if (match(TOK_COLON))
        {
            if (check(TOK_RBRACKET) || check(TOK_COMMA))
                state_->emitter.emit_abc(OP_LOADNIL, step_reg, 0, 0, line);
            else
            {
                int v = expression(step_reg);
                if (v != step_reg)
                    emit_move(step_reg, v);
                state_->next_reg = step_reg + 1;
            }
        }
        else
        {
            state_->emitter.emit_abc(OP_LOADNIL, step_reg, 0, 0, line);
        }
        return base;
    }

    int Compiler::slice_expr(int obj, int dest, int start_reg, AssignLevel can_assign)
    {
        const int line = previous_.line;
        const int base = slice_operands(start_reg);

        const bool store = can_assign && match_assign();
        if (store || (can_assign == kStatementAssign && augmented_ahead()))
        {
            const int val = alloc_reg(); /* base+3, where the store reads it */
            int held = obj;
            if (!is_local_reg(obj))
            {
                held = alloc_reg();
                emit_move(held, obj);
            }
            if (store)
            {
                const int v = assigned_value();
                if (v != val)
                    emit_move(val, v);
            }
            else
            {
                const TokenType op = current_.type;
                advance();
                state_->emitter.emit_abc(OP_GETSLICE, val, held, base, line);
                const int rhs_start = state_->emitter.current_offset();
                const int rhs = tuple_expression(-1);
                emit_arith(augmented_opcode(op), val, val, rhs, rhs_start, previous_.line);
            }
            state_->emitter.emit_abc(OP_COLD, held, base, COLD_SET_SLICE, line);
            const int reg = dest >= 0 ? dest : base;
            if (can_assign == kChainAssign)
                emit_move(reg, val);
            state_->next_reg = base;
            release_regs_to(dest >= 0 ? base : base + 1);
            return reg;
        }

        int reg = (dest >= 0) ? dest : alloc_reg();
        state_->emitter.emit_abc(OP_GETSLICE, reg, obj, base, line);

        free_reg(base + 2);
        free_reg(base + 1);
        free_reg(base);
        if (obj != reg)
            free_reg(obj);
        return reg;
    }

    /* =========================================================
    ** Array literal: [a, b, c]  or  [expr for var in iterable [if cond]]
    ** ========================================================= */


    /* The targets of a comprehension's `for` that are not plain names, read again from the source: with src < 0 they
    ** become locals, else they take the element in R[src]. */
    void Compiler::comprehension_targets(const LexerState &lex, Token cur, Token prev, int src)
    {
        const LexerState after_lex = lexer_.save_state();
        const Token after_cur = current_;
        const Token after_prev = previous_;
        lexer_.restore_state(lex);
        current_ = cur;
        previous_ = prev;
        const int saved_star = star_index_;
        const int saved_depth = target_depth_;
        star_index_ = -1;
        target_depth_ = 0;
        bool declared = false;
        const int count = scan_target_list(src < 0 ? kTargetsFresh : kTargetsKeep, &declared);
        const bool lone = count == 1 && star_index_ < 0 && previous_.type != TOK_COMMA;
        const int star = star_index_;
        star_index_ = saved_star;
        target_depth_ = saved_depth;
        if (src >= 0 && !abort_parse_)
        {
            lexer_.restore_state(lex);
            current_ = cur;
            previous_ = prev;
            const int top = state_->next_reg;
            store_target_list(lone ? src : unpack_to_temps(src, count, star));
            state_->next_reg = top;
        }
        lexer_.restore_state(after_lex);
        current_ = after_cur;
        previous_ = after_prev;
    }

    /* Shared by list/set/dict comprehensions and by a generator expression
    ** used as a call argument. On entry the caller has: parsed the body once
    ** and found `for` (current_ is TOK_FOR), rolled the emitter, registers
    ** and speculative globals back to before it, saved the lexer state at
    ** the body's start, and emitted the empty container into `reg`. Any
    ** number of `for` clauses (nested loops, tuple targets allowed), each
    ** with any number of `if` filters; the body is re-parsed inside the
    ** innermost loop. kind: 0 list, 1 set, 2 dict (`key: value` body), 3 the
    ** body of a generator expression, whose first iterable is in R0 (first_iter
    ** is the place in the source after it). */
    void Compiler::comprehension_into(int reg, int kind, const LexerState &body_lex, Token body_cur, Token body_prev,
                                      int line, const OperandSnapshot *first_iter)
    {
        struct Clause
        {
            int iter_reg, var_reg, entry_jump, loop_start;
            int zip_cfg; /* 0: the iterable is a value; else OP_ZIPNEXT's C operand */
            CondJump filters[8];
            int nfilters;
        };
        static const int kMaxClauses = 4;
        Clause clauses[kMaxClauses];
        int nc = 0;
        /* In a class body only the first iterable sees the names of the class, as in Python. */
        struct Hide
        {
            bool &flag;
            const bool before;
            ~Hide() { flag = before; }
        } hide{class_names_hidden_, class_names_hidden_};
        while (check(TOK_FOR))
        {
            class_names_hidden_ = nc > 0 || hide.before;
            if (nc >= kMaxClauses)
            {
                error("Too many 'for' clauses in a comprehension.");
                return;
            }
            advance();
            Clause &c = clauses[nc++];
            c.nfilters = 0;
            begin_scope();
            /* Plain names go straight into their locals. Anything else (brackets, a star, more names) is stored like
            ** the targets of an assignment, from the source text again at the top of each iteration. */
            Token names[8];
            int nnames = 0;
            const bool general = for_targets_complex();
            const LexerState tgt_lex = lexer_.save_state();
            const Token tgt_cur = current_;
            const Token tgt_prev = previous_;
            if (general)
                skip_for_targets();
            else
                do
                {
                    if (!match(TOK_UNDERSCORE)) consume(TOK_IDENTIFIER, "Expected variable name after 'for'.");
                    if (nnames < 8) /* more are `general` */
                        names[nnames++] = previous_;
                } while (match(TOK_COMMA) && !check(TOK_IN));
            const bool comma_ended = previous_.type == TOK_COMMA;
            consume(TOK_IN, "Expected 'in' after variable name.");
            /* `for a, in xs`: a name and a comma take a sequence of one */
            const bool unpack = general || nnames > 1 || comma_ended;

            /* `zip(a, b)` / `enumerate(a)` as the iterable are stepped live by OP_ZIPNEXT, as in a `for` statement */
            bool zip_counts = false;
            const bool given = first_iter && nc == 1;
            const int zip_n = given ? 0 : builtin_zip_call_ahead(&zip_counts, true);
            const bool zip_spread = zip_n > 1 && !general && nnames == zip_n;
            c.zip_cfg = zip_n > 0 ? zip_n | (zip_counts ? ZIP_COUNTS : 0) | (zip_spread ? ZIP_SPREAD : 0) : 0;
            if (zip_n > 0)
                c.iter_reg = zip_call_arguments(zip_n, zip_counts);
            else if (given)
            {
                /* a generator expression: its caller evaluated the first iterable, which is the parameter R0 */
                c.iter_reg = 0;
                lexer_.restore_state(first_iter->lex);
                current_ = first_iter->curr;
                previous_ = first_iter->prev;
                state_->emitter.emit_asbx(OP_LOADI, alloc_reg(), 0, line);
            }
            else
            {
                c.iter_reg = alloc_reg();
                int ir = parse_precedence(PREC_OR, c.iter_reg); /* PREC_OR: a following `if` is a filter */
                if (ir != c.iter_reg)
                    emit_move(c.iter_reg, ir);
                state_->next_reg = c.iter_reg + 1; /* the index MUST be iter_reg + 1 */
                int idx_reg = alloc_reg();
                state_->emitter.emit_asbx(OP_LOADI, idx_reg, 0, line);
            }
            class_names_hidden_ = true;
            if (!unpack)
                c.var_reg = add_local(names[0], -1, true);
            else
            {
                c.var_reg = alloc_reg(); /* the tuple; the names follow it */
                for (int vi = 0; vi < nnames; vi++)
                    add_local(names[vi], -1, true);
                if (general)
                    comprehension_targets(tgt_lex, tgt_cur, tgt_prev, -1);
            }
            c.entry_jump = state_->emitter.emit_jump(OP_JMP, 0, line);
            c.loop_start = state_->emitter.current_offset();
            if (general)
                comprehension_targets(tgt_lex, tgt_cur, tgt_prev, c.var_reg);
            else if (unpack && !zip_spread)
                state_->emitter.emit_abc(OP_UNPACK, c.var_reg + 1, c.var_reg, nnames, line);
            while (match(TOK_IF))
            {
                int cond = parse_precedence(PREC_OR, -1); /* `if a if b`: two filters, not a ternary */
                bool fused = false;
                int j = cond_false_jump(cond, fused);
                if (c.nfilters < 8)
                {
                    c.filters[c.nfilters].offset = j;
                    c.filters[c.nfilters].fused = fused;
                    c.nfilters++;
                }
            }
        }

        /* The body, re-parsed here so it runs inside the innermost loop. */
        LexerState lex_after = lexer_.save_state();
        Token cur_after = current_;
        Token prev_after = previous_;
        lexer_.restore_state(body_lex);
        current_ = body_cur;
        previous_ = body_prev;
        /* One scope per element: a closure's default (`lambda i=i: ...`) lives in a hidden local that is closed when
        ** the element is done, so each closure keeps its own value. */
        begin_scope();
        if (kind == 2)
        {
            int k = expression(-1);
            consume(TOK_COLON, "Expected ':' in dict comprehension.");
            int v = expression(-1);
            state_->emitter.emit_abc(OP_SETINDEX, reg, k, v, line);
            free_reg(v);
            free_reg(k);
        }
        else if (kind == 3)
        {
            const int body = expression(-1);
            const int sent = alloc_reg(); /* what send() gives: nobody reads it */
            state_->emitter.emit_abc(OP_YIELD, sent, body, 0, line);
            free_reg(sent);
            free_reg(body);
        }
        else
        {
            int body = expression(-1);
            state_->emitter.emit_abc(kind == 1 ? OP_SETADD : OP_APPEND, reg, body, 0, line);
            free_reg(body);
        }
        end_scope();
        lexer_.restore_state(lex_after);
        current_ = cur_after;
        previous_ = prev_after;

        for (int k = nc - 1; k >= 0; k--)
        {
            Clause &c = clauses[k];
            patch_cond_jumps(c.filters, c.nfilters);
            state_->emitter.patch_jump(c.entry_jump);
            if (c.zip_cfg != 0)
                state_->emitter.emit_zip_next((c.zip_cfg & ZIP_SPREAD) ? c.var_reg + 1 : c.var_reg, c.iter_reg, c.zip_cfg,
                                              c.loop_start, line);
            else
                state_->emitter.emit_for_next(c.var_reg, c.iter_reg, c.loop_start, line);
            end_scope();
        }
    }

    /* The items of a list display up to its ']'. The number of values known. */
    int Compiler::list_items(int list)
    {
        int count = 0;
        do
        {
            if (check(TOK_RBRACKET))
                break;
            count += display_item(list);
        } while (match(TOK_COMMA));
        return count;
    }

    /* The entries of a dict display up to its '}': `key: value` or `**mapping`. */
    void Compiler::dict_items(int map)
    {
        do
        {
            if (check(TOK_RBRACE))
                break;
            if (match(TOK_DSTAR))
            {
                const int from = parse_precedence(PREC_BITOR, -1);
                state_->emitter.emit_abc(OP_COLD, map, from, COLD_MAP_UPDATE, previous_.line);
                free_reg(from);
                continue;
            }
            int k = expression(-1);
            consume(TOK_COLON, "Expected ':' after map key.");
            int v = expression(-1);
            state_->emitter.emit_abc(OP_SETINDEX, map, k, v, previous_.line);
            free_reg(v);
            free_reg(k);
        } while (match(TOK_COMMA));
    }

    void Compiler::set_items(int set)
    {
        do
        {
            if (check(TOK_RBRACE))
                break;
            const bool star = match(TOK_STAR);
            const int item = star ? parse_precedence(PREC_BITOR, -1) : expression(-1);
            if (star)
                state_->emitter.emit_abc(OP_COLD, set, item, COLD_SET_UPDATE, previous_.line);
            else
                state_->emitter.emit_abc(OP_SETADD, set, item, 0, previous_.line);
            free_reg(item);
        } while (match(TOK_COMMA));
    }

    int Compiler::array_literal(int dest)
    {
        int reg;
        if (dest >= 0)
        {
            reg = dest;
            /* Ensure next_reg is past dest so element expressions don't reuse it */
            if (state_->next_reg <= dest)
                state_->next_reg = dest + 1;
        }
        else
        {
            reg = alloc_reg();
        }
        int line = previous_.line;
        const int new_at = state_->emitter.current_offset();
        state_->emitter.emit_abc(OP_NEWARRAY, reg, 0, 0, line);
        int count = 0;

        if (!check(TOK_RBRACKET))
        {
            while (match(TOK_NEWLINE))
            {
            }
            if (check(TOK_STAR))
                count = list_items(reg);
            else if (!check(TOK_RBRACKET))
            {
                /* Save state before parsing first expression — may be a comprehension */
                LexerState lex_save = lexer_.save_state();
                Token cur_save = current_;
                Token prev_save = previous_;
                int off_save = state_->emitter.current_offset();
                int reg_save = state_->next_reg;
                int glob_save = vm_->num_globals();

                int first = expression(-1);

                /* List comprehension: [expr for var in iterable [if cond]] */
                if (check(TOK_FOR))
                {
                    /* Rollback emitted code AND any speculatively-added global slots */
                    state_->emitter.shrink_to(off_save);
                    state_->next_reg = reg_save;
                    vm_->shrink_globals(glob_save);

                    comprehension_into(reg, 0, lex_save, cur_save, prev_save, line);
                    /* Restore next_reg to just above the result array reg */
                    state_->next_reg = reg_save;
                    while (match(TOK_NEWLINE))
                    {
                    }
                    consume(TOK_RBRACKET, "Expected ']' after list comprehension.");
                    return reg;
                }

                /* Regular array literal */
                state_->emitter.emit_abc(OP_APPEND, reg, first, 0, line);
                free_reg(first);
                count = 1;
                if (match(TOK_COMMA))
                    count += list_items(reg);
            }
        }
        while (match(TOK_NEWLINE))
        {
        }
        consume(TOK_RBRACKET, "Expected ']' after array elements.");
        size_array_literal(state_->emitter, new_at, count);
        return reg;
    }

    /* =========================================================
    ** Map/dict literal: {k: v, k: v}
    ** Set literal:      {a, b, c}
    ** Dict/set comprehension: {k: v for x in iter} / {expr for x in iter}
    ** ========================================================= */

    int Compiler::map_literal(int dest)
    {
        int reg;
        if (dest >= 0)
        {
            reg = dest;
            if (state_->next_reg <= dest)
                state_->next_reg = dest + 1;
        }
        else
            reg = alloc_reg();
        int line = previous_.line;

        /* Empty: {} → empty map */
        if (check(TOK_RBRACE))
        {
            advance();
            state_->emitter.emit_abc(OP_NEWMAP, reg, 0, 0, line);
            return reg;
        }

        while (match(TOK_NEWLINE))
        {
        }

        if (check(TOK_DSTAR) || check(TOK_STAR))
        {
            const bool dict = check(TOK_DSTAR);
            state_->emitter.emit_abc(dict ? OP_NEWMAP : OP_NEWSET, reg, 0, 0, line);
            if (dict)
                dict_items(reg);
            else
                set_items(reg);
            consume(TOK_RBRACE, dict ? "Expected '}' after map entries." : "Expected '}' after set literal.");
            return reg;
        }

        /* Save state before first expression to detect set vs map vs comprehension */
        LexerState lex_save = lexer_.save_state();
        Token cur_save = current_;
        Token prev_save = previous_;
        int off_save = state_->emitter.current_offset();
        int reg_save = state_->next_reg;
        int glob_save = vm_->num_globals();

        int first_key = expression(-1);

        /* Dict comprehension: {key: val for var in iter} */
        if (check(TOK_COLON))
        {
            advance();
            state_->emitter.emit_abc(OP_NEWMAP, reg, 0, 0, line);

            int first_val = expression(-1);

            if (check(TOK_FOR))
            {
                /* Dict comprehension */
                state_->emitter.shrink_to(off_save);
                state_->next_reg = reg_save;
                vm_->shrink_globals(glob_save);

                /* NEWMAP was rolled back — re-emit it */
                state_->emitter.emit_abc(OP_NEWMAP, reg, 0, 0, line);

                comprehension_into(reg, 2, lex_save, cur_save, prev_save, line);
                while (match(TOK_NEWLINE))
                {
                }
                consume(TOK_RBRACE, "Expected '}' after dict comprehension.");
                return reg;
            }

            /* Regular dict */
            state_->emitter.emit_abc(OP_SETINDEX, reg, first_key, first_val, line);
            free_reg(first_val);
            free_reg(first_key);
            if (match(TOK_COMMA))
                dict_items(reg);
            while (match(TOK_NEWLINE))
            {
            }
            consume(TOK_RBRACE, "Expected '}' after map entries.");
            return reg;
        }

        /* Set literal or set comprehension: first expr not followed by ':' */
        state_->emitter.shrink_to(off_save);
        state_->next_reg = reg_save;
        vm_->shrink_globals(glob_save);
        state_->emitter.emit_abc(OP_NEWSET, reg, 0, 0, line);
        (void)first_key;

        /* Check for set comprehension: {expr for var in iter} */
        /* Re-parse first expression inside the set logic */
        LexerState lex_before_first = lex_save;
        Token cur_before = cur_save;
        Token prev_before = prev_save;

        lexer_.restore_state(lex_before_first);
        current_ = cur_before;
        previous_ = prev_before;

        int elem0 = expression(-1);
        if (check(TOK_FOR))
        {
            /* Set comprehension */
            state_->emitter.shrink_to(off_save + 1); /* keep NEWSET */
            state_->next_reg = reg_save;
            (void)elem0;

            comprehension_into(reg, 1, lex_before_first, cur_before, prev_before, line);
            while (match(TOK_NEWLINE))
            {
            }
            consume(TOK_RBRACE, "Expected '}' after set comprehension.");
            return reg;
        }

        /* Regular set */
        state_->emitter.emit_abc(OP_SETADD, reg, elem0, 0, line);
        free_reg(elem0);
        if (match(TOK_COMMA))
            set_items(reg);
        while (match(TOK_NEWLINE))
        {
        }
        consume(TOK_RBRACE, "Expected '}' after set literal.");
        return reg;
    }

    /* =========================================================
    ** Lambda: lambda params: expr
    ** ========================================================= */

    /* =========================================================
    ** yield expression: yield expr
    ** ========================================================= */

    int Compiler::yield_expr(int dest)
    {
        int reg = (dest >= 0) ? dest : alloc_reg();

        /* Mark this function as a generator */
        state_->is_generator = true;

        if (match(TOK_FROM))
        {
            /* Every item of the iterable, and what send() gives to the one below; the value is what a generator
            ** returned. Four registers in a row (iterable, position, sent, item) and the answer of the step. */
            const int line = previous_.line;
            const int it = alloc_reg();
            const int v = expression(it);
            if (v != it)
                emit_move(it, v);
            state_->next_reg = it + 1;
            const int pos = alloc_reg();
            const int sent = alloc_reg();
            const int item = alloc_reg();
            const int more = alloc_reg();
            state_->emitter.emit_asbx(OP_LOADI, pos, 0, line);
            state_->emitter.emit_abc(OP_LOADNIL, sent, 0, 0, line);
            const int top = state_->emitter.current_offset();
            state_->emitter.emit_abc(OP_COLD, more, it, COLD_DELEGATE, line);
            const int done = state_->emitter.emit_jump(OP_JMPIFNOT, more, line);
            state_->emitter.emit_abc(OP_YIELD, sent, item, 0, line);
            state_->emitter.emit_loop(top, 0, line);
            state_->emitter.patch_jump(done);
            emit_move(reg, item);
            state_->next_reg = it;
            return reg;
        }
        if (tuple_ends() || check(TOK_COMMA)) /* `yield` alone */
            state_->emitter.emit_abc(OP_LOADNIL, reg, 0, 0, previous_.line);
        else
        {
            const int val = tuple_expression(reg);
            if (val != reg)
                emit_move(reg, val);
        }

        /* Emit OP_YIELD: A=dest for resumed value, B=value to yield */
        state_->emitter.emit_abc(OP_YIELD, reg, reg, 0, previous_.line);

        return reg;
    }

    int Compiler::await_expr(int dest)
    {
        int reg = (dest >= 0) ? dest : alloc_reg();

        /* Parse the fiber/value to await */
        int val = expression(reg);
        if (val != reg)
            emit_move(reg, val);

        /* Emit OP_AWAIT: A=dest, B=fiber */
        state_->emitter.emit_abc(OP_AWAIT, reg, reg, 0, previous_.line);

        return reg;
    }

    /* A CompilerState is ~40 KB of C stack: lambdas, which need no indentation, nested a few hundred deep overflowed it. */
    bool Compiler::function_nesting_too_deep()
    {
        int depth = 0;
        for (const CompilerState *s = state_; s; s = s->parent)
            depth++;
        /* each level keeps a CompilerState (~50 KB) on the C stack: on a small stack that, not 64, is the limit. A class in a
        ** class is no level here and nests all the same, so the stack is always asked. */
        if (depth < 64 && !c_stack_low())
            return false;
        error("Functions nested too deeply.");
        abort_parse_ = true;
        return true;
    }

    int Compiler::lambda_expr(int dest)
    {
        int reg = (dest >= 0) ? dest : alloc_reg();
        if (function_nesting_too_deep())
            return reg;

        CompilerState fn_state;
        fn_state.parent = state_;
        fn_state.function = new_func(gc_);
        fn_state.emitter = Emitter(gc_);
        fn_state.local_count = 0;
        fn_state.scope_depth = 0;
        fn_state.next_reg = 0;
        fn_state.max_reg = 0;
        fn_state.upvalue_count = 0;
        fn_state.loop_depth = 0;
        fn_state.is_method = false;
        fn_state.is_generator = false;
        fn_state.global_count = 0;

        fn_state.emitter.begin("<lambda>", 0, current_file_);
        fn_state.fn_name = "<lambda>";
        fn_state.start_line = previous_.line;

        const OtherFunction other(*this);
        CompilerState *enclosing = state_;
        state_ = &fn_state;

        begin_scope();

        /* Parameters, with defaults as a def has them */
        ParamList params;
        parameter_list(params, true);
        consume(TOK_COLON, "Expected ':' after lambda parameters.");
        emit_parameters(params, previous_.line);

        /* Body: one expression into a temporary above the parameters —
        ** compiled with dest 0 it clobbered parameter 0 (`lambda x: f(g(x))`
        ** read the upvalue f into R[0] before x was used). */
        int result = expression(-1);
        state_->emitter.emit_abc(OP_RETURN, result, 1, 0, previous_.line);

        check_operands();

        ObjFunc *fn = state_->emitter.end(state_->max_reg);
        store_parameters(fn, params);

        /* Copy upvalue descriptors */
        int nuv = state_->upvalue_count;
        fn->upvalue_count = nuv;
        if (nuv > 0)
        {
            fn->upval_descs = (UpvalDesc *)zen_alloc(gc_, nuv * sizeof(UpvalDesc));
            for (int i = 0; i < nuv; i++)
            {
                fn->upval_descs[i].index = (uint8_t)state_->upvalues[i].index;
                fn->upval_descs[i].is_local = state_->upvalues[i].is_local ? 1 : 0;
            }
        }

        store_locvars(fn);
        state_ = enclosing;

        int ki = state_->emitter.add_constant(val_obj((Obj *)fn));
        state_->emitter.emit_abx(OP_CLOSURE, reg, ki, previous_.line);
        /* A default that is not a literal waits in a hidden local of this function, read by the lambda as an
        ** upvalue. Inside the arguments of a call (or the target of `x.a = ` / `x[i] = `) that local sits above
        ** live temporaries: the call's frame or the next temporaries wrote over it while the upvalue was still
        ** open, and the lambda read garbage. The value is taken once, here, so close it now: above the lowest
        ** hidden register there are only this expression's temporaries and this lambda's other defaults. */
        int lowest_hidden = -1;
        for (int i = 0; i < params.dyn_count; i++)
            if (params.dyn[i].outer_reg >= 0 && (lowest_hidden < 0 || params.dyn[i].outer_reg < lowest_hidden))
                lowest_hidden = params.dyn[i].outer_reg;
        if (lowest_hidden >= 0)
            state_->emitter.emit_abc(OP_CLOSE, lowest_hidden, 0, 0, previous_.line);
        return reg;
    }

    /* =========================================================
    ** super().method(args) — parent class method invocation
    **
    ** Emits OP_SUPER_INVOKE (3-word instruction):
    **   word1: [OP_SUPER_INVOKE | base | argc | 0]
    **   word2: (selector_slot << 16) | name_ki
    **   word3: parent_class_constant_index
    ** ========================================================= */

    int Compiler::super_expr(int dest)
    {
        if (!in_class_)
        {
            error("Cannot use 'super' outside of a class.");
            return dest >= 0 ? dest : alloc_reg();
        }
        /* The method around: a lambda, a generator expression or a def inside it reads its receiver as any other name. */
        const CompilerState *method = state_;
        while (method && !method->is_method)
            method = method->parent;
        if (!method)
        {
            error("super() needs a method around it.");
            return dest >= 0 ? dest : alloc_reg();
        }

        consume(TOK_LPAREN, "Expected '(' after 'super'.");
        if (match(TOK_IDENTIFIER)) /* super(Child, self), the old form */
        {
            consume(TOK_COMMA, "super() takes no argument, or the class and self.");
            if (!match(TOK_SELF))
                consume(TOK_IDENTIFIER, "super() takes no argument, or the class and self.");
        }
        consume(TOK_RPAREN, "Expected ')' after 'super('.");

        /* Must be followed by .method(...) or by .property */
        consume(TOK_DOT, "Expected '.method(...)' after 'super()'.");
        consume(TOK_IDENTIFIER, "Expected method name after 'super().'.");
        Token method_name = previous_;

        if (!class_has_parent_)
        {
            /* the __init__ of object: nothing to do */
            if (method_name.length == 8 && memcmp(method_name.start, "__init__", 8) == 0 && check(TOK_LPAREN) &&
                peek_token().type == TOK_RPAREN)
            {
                advance();
                advance();
                const int none = dest >= 0 ? dest : alloc_reg();
                state_->emitter.emit_abc(OP_LOADNIL, none, 0, 0, previous_.line);
                return none;
            }
            const bool makes = token_is(method_name, "__new__");
            if (makes || token_is(method_name, "__init_subclass__"))
            {
                /* the ones object has: object.__new__(cls), and nothing to do */
                const int base = alloc_reg();
                Token object = method_name;
                object.start = "object";
                object.length = 6;
                const int r = named_variable(object, base, kNoAssign);
                if (r != base)
                    emit_move(base, r);
                consume(TOK_LPAREN, "Expected '(' after the method of super().");
                const int nargs = argument_list(base);
                consume(TOK_RPAREN, "Expected ')' after arguments.");
                if (makes)
                {
                    const int name_ki = state_->emitter.add_string_constant(method_name.start, method_name.length);
                    const int sel = vm_->intern_selector(method_name.start, method_name.length);
                    state_->emitter.emit_abc(OP_INVOKE, base, nargs, 1, method_name.line);
                    state_->emitter.emit((uint32_t)((sel << 16) | (name_ki & 0xFFFF)), method_name.line);
                }
                else
                    state_->emitter.emit_abc(OP_LOADNIL, base, 0, 0, method_name.line);
                state_->next_reg = base + 1;
                if (dest < 0 || dest == base)
                    return base;
                emit_move(dest, base);
                free_reg(base);
                return dest;
            }
        }

        /* self is the receiver — copy to temp base reg */
        int base = alloc_reg();
        Token parent = current_class_parent_;
        if (!class_has_parent_) /* what object has: super().__repr__(). Read as a name, to have its global. */
        {
            parent = method_name;
            parent.start = "object";
            parent.length = 6;
            named_variable(parent, base, kNoAssign);
        }
        if (method == state_)
            emit_move(base, 0); /* reg 0 = self */
        else
        {
            const int r = named_variable(method->locals[0].name, base, kNoAssign);
            if (r != base)
                emit_move(base, r);
        }

        if (!match(TOK_LPAREN))
        {
            /* super().size: the parent's property, or its method as a value */
            const int cls = alloc_reg();
            const int name_reg = alloc_reg();
            state_->emitter.emit_abx(OP_GETGLOBAL, cls,
                                     find_or_add_global(parent.start, parent.length), method_name.line);
            state_->emitter.emit_abx(OP_LOADK, name_reg,
                                     state_->emitter.add_string_constant(method_name.start, method_name.length),
                                     method_name.line);
            state_->emitter.emit_abc(OP_COLD, base, cls, COLD_SUPER_GET, method_name.line);
            state_->next_reg = base + 1;
            if (dest < 0 || dest == base)
                return base;
            emit_move(dest, base);
            free_reg(base);
            return dest;
        }

        /* Arguments */
        int nargs = argument_list(base, 0, super_signature(method_name));
        consume(TOK_RPAREN, "Expected ')' after arguments.");

        /* The parent is read from its global when the call runs. */
        int parent_gidx = find_or_add_global(parent.start, parent.length);

        int sel = vm_->intern_selector(method_name.start, method_name.length);
        int name_ki = state_->emitter.add_string_constant(
            method_name.start, method_name.length);
        if (method_name.length == 8 && memcmp(method_name.start, "__init__", 8) == 0)
            state_->calls_super_init = true;

        state_->emitter.emit_abc(OP_SUPER_INVOKE, base, nargs, 0, method_name.line);
        state_->emitter.emit((uint32_t)((sel << 16) | (name_ki & 0xFFFF)), method_name.line);
        state_->emitter.emit((uint32_t)parent_gidx, method_name.line);

        state_->next_reg = base + 1;
        if (dest >= 0 && dest != base)
        {
            emit_move(dest, base);
            free_reg(base);
            return dest;
        }
        return base;
    }

} /* namespace zen */
