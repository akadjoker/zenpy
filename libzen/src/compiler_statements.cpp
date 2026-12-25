/*
** compiler_statements.cpp — Statement and declaration parsing.
**
** Handles: def, class, if/elif/else, while, for, return,
** break, continue, pass, print, assignment, expression statements.
**
** Block structure: colon + INDENT ... DEDENT (Python style).
*/

#include "compiler.h"
#include <cctype>
#include <ct/string.hpp>
#include <ct/vector.hpp>
#include <cstdlib>

namespace zen
{

    void Compiler::end_statement()
    {
        /* A compound statement has already consumed the end of its last line. */
        if (match(TOK_NEWLINE) || check(TOK_EOF) || check(TOK_DEDENT) ||
            previous_.type == TOK_NEWLINE || previous_.type == TOK_DEDENT)
            return;
        error_at_current(current_.type == TOK_EQ      ? kNoAssignHere
                         : current_.type == TOK_COMMA ? "A tuple needs parentheses here: write (a, b)."
                                                      : "Expected newline or ';' after statement.");
    }

    /* =========================================================
    ** Top-level dispatcher
    ** ========================================================= */

    void Compiler::declaration()
    {
        if (abort_parse_)
            return;

        if (panic_mode_)
        {
            /* Synchronize: skip until statement boundary */
            panic_mode_ = false;
            while (!check(TOK_EOF))
            {
                if (check(TOK_NEWLINE) || check(TOK_DEDENT))
                {
                    advance();
                    return;
                }
                switch (current_.type)
                {
                case TOK_DEF:
                case TOK_CLASS:
                case TOK_IF:
                case TOK_WHILE:
                case TOK_WITH:
                case TOK_FOR:
                case TOK_RETURN:
                case TOK_IMPORT:
                case TOK_FROM:
                case TOK_USING:
                case TOK_ASYNC:
                case TOK_CONST:
                case TOK_ENUM:
                case TOK_RECORD:
                    return;
                default:
                    advance();
                }
            }
            return;
        }

        if (check(TOK_DEF))
        {
            advance();
            fun_declaration();
        }
        else if (check(TOK_ASYNC))
        {
            advance();
            consume(TOK_DEF, "Expected 'def' after 'async'.");
            fun_declaration(true);
        }
        else if (check(TOK_CLASS))
        {
            advance();
            pending_decorator_count_ = 0;
            decorated_class();
        }
        else if (check(TOK_RECORD))
        {
            advance();
            if (!check(TOK_IDENTIFIER))
                error_at(previous_, "Expected a name after it."); /* the keyword used as a name: error_at says so */
            else
                struct_declaration();
        }
        else if (check(TOK_ENUM))
        {
            advance();
            if (!check(TOK_IDENTIFIER))
                error_at(previous_, "Expected a name after it."); /* the keyword used as a name: error_at says so */
            else
                enum_declaration();
        }
        else if (check(TOK_CONST))
        {
            advance();
            if (!check(TOK_IDENTIFIER))
                error_at(previous_, "Expected a name after it."); /* the keyword used as a name: error_at says so */
            else
                const_declaration();
        }
        else if (check(TOK_AT))
        {
            /* Collect one or more decorators:
            **   @expr NEWLINE
            **   @expr NEWLINE
            **   def name(...): ...
            */
            pending_decorator_count_ = 0;
            const int top = state_->next_reg;
            while (match(TOK_AT))
            {
                if (pending_decorator_count_ >= kMaxDecorators)
                {
                    error("Too many decorators (max 8).");
                    break;
                }
                const int reg = alloc_reg();
                const int value = expression(reg);
                if (value != reg)
                    emit_move(reg, value);
                state_->next_reg = reg + 1;
                if (token_is(previous_, "register") && check(TOK_NEWLINE))
                    register_by_annotation(reg);
                pending_decorator_regs_[pending_decorator_count_++] = reg;
                consume(TOK_NEWLINE, "Expected newline after decorator.");
            }
            /* Now expect def or class */
            if (match(TOK_DEF))
                fun_declaration();
            else if (match(TOK_ASYNC))
            {
                consume(TOK_DEF, "Expected 'def' after 'async'.");
                fun_declaration(true);
            }
            else if (match(TOK_CLASS))
                decorated_class();
            else
            {
                pending_decorator_count_ = 0;
                error("Expected 'def' or 'class' after decorator.");
            }
            release_regs_to(top);
        }
        else if (check(TOK_IMPORT))
        {
            advance();
            import_statement();
        }
        else if (check(TOK_USING))
        {
            advance();
            if (!check(TOK_IDENTIFIER))
                error_at(previous_, "Expected a name after it."); /* the keyword used as a name: error_at says so */
            else
                using_statement();
        }
        else if (check(TOK_FROM))
        {
            advance();
            from_import_statement();
        }
        else if (check(TOK_IDENTIFIER) && current_.length == 4 && memcmp(current_.start, "type", 4) == 0 &&
                 peek_token().type == TOK_IDENTIFIER)
            type_alias_statement();
        else
        {
            statement();
        }

        /* Consume trailing newline or semicolons (semicolon = statement separator) */
        while (match(TOK_SEMICOLON))
        {
            /* After ';', if there's a newline or EOF, stop — otherwise parse next statement */
            if (check(TOK_NEWLINE) || check(TOK_EOF) || check(TOK_DEDENT))
                break;
            /* More statements on same line: re-enter declaration */
            declaration();
            return; /* declaration() will consume its own trailing newline */
        }
        end_statement();
    }

    /* =========================================================
    ** def — function declaration
    **
    ** def name(params):
    **     body
    ** ========================================================= */

    /* `param: Type` — a simple class name or Array[Class] becomes the
    ** parameter's static type, exactly like an annotated local; any other
    ** annotation (dotted, quoted, generic) is accepted and skipped. */
    void Compiler::param_type_hint(int param_reg)
    {
        if (!match(TOK_COLON))
            return;
        if (!check(TOK_IDENTIFIER)) /* 'list[int]', None, (int, float) */
        {
            skip_return_type();
            return;
        }
        advance();
        Token type_tok = previous_;
        bool simple = !check(TOK_DOT) && !check(TOK_LBRACKET);
        while (match(TOK_DOT)) consume(TOK_IDENTIFIER, "Expected type name.");
        if (skip_nullable_suffix() || (!check(TOK_LBRACKET) && !check(TOK_COMMA) && !check(TOK_EQ) && !check(TOK_RPAREN)))
            simple = false; /* a real union (A | B): no single class to promise */
        if (match(TOK_LBRACKET))
        {
            const bool is_array = type_tok.length == 5 && memcmp(type_tok.start, "Array", 5) == 0;
            if (is_array && check(TOK_IDENTIFIER))
            {
                Token elem = current_;
                advance();
                if (check(TOK_RBRACKET) && param_reg >= 0)
                    set_local_array_element_type(param_reg, elem);
            }
            int depth = 1;
            while (depth > 0 && !check(TOK_EOF))
            {
                if (match(TOK_LBRACKET)) depth++;
                else if (match(TOK_RBRACKET)) depth--;
                else advance();
            }
            skip_nullable_suffix(); /* list[int] | None */
            skip_annotation_rest();
            return;
        }
        skip_annotation_rest();
        if (simple && param_reg >= 0)
            set_local_type_hint(param_reg, type_tok);
    }

    static bool is_open_bracket(TokenType t);
    static bool is_close_bracket(TokenType t);

    /* Reads ahead over the loop, try (with all its clauses) or with now starting and keeps a register for
    ** each name it may make a local of the function: the targets of `=`, and what follows `def`, `const`
    ** and `as` (but not `except ... as`, which is a local of its clause). A name kept for nothing only
    ** costs its register; a name missed is placed by skip_regs_used_in_loop(). Nothing becomes visible
    ** here: a name is a local from its first assignment on, as before. */
    void Compiler::reserve_region_locals(bool is_try)
    {
        if (state_->parent == nullptr)
            return;
        static const int kMaxLine = 32;
        Token line[kMaxLine];
        int line_count = 0;
        auto keep = [&](const Token &name) {
            if (state_->reserved_count >= CompilerState::kMaxReserved || state_->next_reg >= kMaxRegisters - 32 ||
                resolve_local(state_, name) != -1 || is_declared_global(name))
                return;
            for (int i = 0; i < state_->reserved_count; i++)
                if (identifiers_equal(state_->reserved[i].name, name))
                    return;
            CompilerState::Reserved &r = state_->reserved[state_->reserved_count++];
            r.name = name;
            r.reg = alloc_reg();
        };

        const LexerState saved_lex = lexer_.save_state();
        int depth = 0;
        /* current_ is the first token of the header (or its ':') and is not read again below */
        int brackets = is_open_bracket(current_.type) ? 1 : 0;
        bool entered = false;
        int skip_depth = -1; /* inside a nested def/class: its names are not ours */
        bool skip_entered = false;
        bool at_line_start = false;
        bool block_header = current_.type != TOK_COLON; /* the line starts with a keyword: its ':' ends the header */
        bool except_header = false;
        bool clause_ended = false; /* a block back at depth 0 closed: a try may go on */
        Token prev = current_;
        for (;;)
        {
            Token t = lexer_.next_token();
            if (clause_ended)
            {
                if (!is_try || (t.type != TOK_EXCEPT && t.type != TOK_ELSE && t.type != TOK_FINALLY))
                    break;
                clause_ended = false;
                entered = false;
                at_line_start = true;
            }
            if (t.type == TOK_EOF || t.type == TOK_ERROR)
                break;
            const bool names_a_binding = prev.type == TOK_DEF || prev.type == TOK_CONST ||
                                         (prev.type == TOK_IDENTIFIER && prev.length == 2 && memcmp(prev.start, "as", 2) == 0);
            if (skip_depth < 0 && t.type == TOK_IDENTIFIER && names_a_binding && !except_header)
                keep(t);
            else if (skip_depth >= 0 && prev.type == TOK_DEF && depth == skip_depth && t.type == TOK_IDENTIFIER)
                keep(t);

            if (t.type == TOK_INDENT)
            {
                depth++;
                if (skip_depth >= 0) skip_entered = true; else entered = true;
                at_line_start = true;
            }
            else if (t.type == TOK_DEDENT)
            {
                depth--;
                if (skip_depth >= 0)
                {
                    if (depth == skip_depth && skip_entered)
                        skip_depth = -1;
                }
                else if (entered && depth == 0)
                    clause_ended = true;
                at_line_start = true;
            }
            else if (t.type == TOK_NEWLINE)
            {
                if (skip_depth >= 0 && !skip_entered && depth == skip_depth)
                    skip_depth = -1;
                else if (!entered && skip_depth < 0 && depth == 0 && prev.type != TOK_COLON)
                    clause_ended = true; /* a one-line body */
                line_count = 0;
                at_line_start = true;
            }
            else if (skip_depth < 0 && (t.type == TOK_DEF || t.type == TOK_CLASS))
            {
                skip_depth = depth;
                skip_entered = false;
                line_count = 0;
            }
            else if (skip_depth < 0)
            {
                if (at_line_start)
                {
                    block_header = t.type == TOK_IF || t.type == TOK_ELIF || t.type == TOK_ELSE ||
                                   t.type == TOK_WHILE || t.type == TOK_FOR || t.type == TOK_TRY ||
                                   t.type == TOK_EXCEPT || t.type == TOK_FINALLY || t.type == TOK_WITH;
                    except_header = t.type == TOK_EXCEPT;
                    at_line_start = false;
                }
                if (prev.type == TOK_IDENTIFIER && t.type != TOK_DOT && t.type != TOK_LPAREN &&
                    t.type != TOK_LBRACKET && line_count < kMaxLine)
                    line[line_count++] = prev;
                if (is_open_bracket(t.type))
                    brackets++;
                else if (is_close_bracket(t.type))
                    brackets--;
                else if (brackets == 0 && t.type == TOK_EQ)
                {
                    for (int i = 0; i < line_count; i++)
                        keep(line[i]);
                    line_count = 0;
                }
                else if (brackets == 0 && (t.type == TOK_SEMICOLON || (t.type == TOK_COLON && block_header)))
                {
                    line_count = 0;
                    block_header = false;
                    except_header = false;
                }
                /* `x.name` is not a binding of `name` */
                if (t.type == TOK_IDENTIFIER && prev.type == TOK_DOT)
                    t.type = TOK_DOT;
            }
            prev = t;
        }
        lexer_.restore_state(saved_lex);
    }

    /* Reads ahead over the loop starting (current_ is the first token after `in`), for the two things that
    ** decide whether its body may use the loop's own register for a loop variable:
    ** - closure: a def, a lambda, a class or a comprehension, which keeps the variable itself;
    ** - rebinds: the body gives one of `names` another value. */
    Compiler::LoopBody Compiler::scan_loop_body(const Token *names, int name_count)
    {
        LoopBody body;
        const LexerState saved_lex = lexer_.save_state();
        int depth = 0;
        int brackets = is_open_bracket(current_.type) ? 1 : 0;
        Token before = current_;
        Token prev = current_;
        for (;;)
        {
            const Token t = lexer_.next_token();
            if (t.type == TOK_EOF || t.type == TOK_ERROR)
                break;
            if (prev.type == TOK_IDENTIFIER && before.type != TOK_DOT)
            {
                const bool op = t.type == TOK_EQ || (t.type >= TOK_PLUS_EQ && t.type <= TOK_RSHIFT_EQ);
                const bool listed = t.type == TOK_COMMA || before.type == TOK_COMMA;
                const bool named = before.type == TOK_FOR || before.type == TOK_DEF || before.type == TOK_CLASS ||
                                   before.type == TOK_IMPORT || before.type == TOK_IDENTIFIER; /* `as` */
                if (t.type == TOK_WALRUS || (brackets == 0 && (op || listed || named)))
                    for (int i = 0; i < name_count; i++)
                        body.rebinds = body.rebinds || identifiers_equal(prev, names[i]);
            }
            if (t.type == TOK_INDENT)
                depth++;
            else if (t.type == TOK_DEDENT && --depth <= 0)
                break;
            else if (t.type == TOK_NEWLINE && depth == 0 && prev.type != TOK_COLON)
                break; /* a one-line body */
            else if (is_open_bracket(t.type))
                brackets++;
            else if (is_close_bracket(t.type))
                brackets--;
            else if (t.type == TOK_DEF || t.type == TOK_LAMBDA || t.type == TOK_CLASS ||
                     (t.type == TOK_FOR && brackets > 0))
                body.closure = true;
            before = prev;
            prev = t;
        }
        lexer_.restore_state(saved_lex);
        return body;
    }

    bool Compiler::declared_global_by_def(const Token &name) const
    {
        for (int i = 0; i < fn_globals_count_; i++)
            if (identifiers_equal(fn_globals_[i], name))
                return true;
        return fn_globals_full_;
    }

    void Compiler::declare_walrus_locals()
    {
        if (!has_walrus_ || state_->parent == nullptr)
            return;
        static const int kMaxWalrusNames = 32;
        Token names[kMaxWalrusNames];
        int name_count = 0;
        ct::Vector<Token> outside; /* global x, nonlocal x: read by the statement itself only later */
        bool scope_line = false;

        const LexerState saved_lex = lexer_.save_state();
        int depth = 0;
        bool entered = false;
        int skip_depth = -1; /* inside a nested def/class: its names are not ours */
        bool skip_entered = false;
        Token prev = current_;
        for (;;)
        {
            Token t = lexer_.next_token();
            if (t.type == TOK_EOF || t.type == TOK_ERROR)
                break;
            if (t.type == TOK_INDENT)
            {
                depth++;
                if (skip_depth >= 0) skip_entered = true; else entered = true;
            }
            else if (t.type == TOK_DEDENT)
            {
                depth--;
                if (skip_depth >= 0)
                {
                    if (depth == skip_depth && skip_entered)
                        skip_depth = -1;
                }
                else if (entered && depth == 0)
                    break;
            }
            else if (t.type == TOK_NEWLINE)
            {
                scope_line = false;
                if (prev.type == TOK_COLON)
                    ; /* the block follows */
                else if (skip_depth >= 0 && !skip_entered && depth == skip_depth)
                    skip_depth = -1;
                else if (!entered && skip_depth < 0 && depth == 0)
                    break; /* a one-line body */
            }
            else if (skip_depth < 0 && (t.type == TOK_DEF || t.type == TOK_CLASS))
            {
                skip_depth = depth;
                skip_entered = false;
            }
            else if (skip_depth < 0 && (t.type == TOK_GLOBAL || t.type == TOK_NONLOCAL))
                scope_line = true;
            else if (scope_line && t.type == TOK_IDENTIFIER)
                outside.push_back(t);
            else if (skip_depth < 0 && t.type == TOK_WALRUS && prev.type == TOK_IDENTIFIER && name_count < kMaxWalrusNames)
            {
                bool known = false;
                for (int i = 0; i < name_count; i++)
                    known = known || identifiers_equal(names[i], prev);
                if (!known)
                    names[name_count++] = prev;
            }
            prev = t;
        }
        lexer_.restore_state(saved_lex);

        for (int i = 0; i < name_count; i++)
        {
            bool ours = true;
            for (const Token &name : outside)
                ours = ours && !identifiers_equal(name, names[i]);
            if (ours)
                declare_function_local(names[i]);
        }
    }

    /* Which reads of a local of the function may come before any assignment (`if a: x = 1` and then `x`): a pass over the
    ** tokens of the body that carries the set of the names that surely have a value, as the statements run. An `if`
    ** leaves what every branch gives, a loop what was there before it, a branch that returns does not count. Only the
    ** names with such a read are declared late, and only those reads are tested: the others cost nothing at run time.
    ** What the pass gets wrong costs a test, or leaves a read as it was: it never makes a script fail. */
    struct Compiler::FlowScan
    {
        struct Set { uint64_t bits[4]; };
        struct Read { int name; const char *at; bool plain, unsure; };
        enum : uint8_t { kBound = 1, kNotOurs = 2, kCaptured = 4, kDeleted = 8 };
        enum Mode { kExpression, kStatement, kTargets };
        static const int kMaxNames = 256, kMaxNest = 60;

        Compiler &c;
        Token t, next, before;
        ct::Vector<Token> names;
        ct::Vector<uint8_t> kinds;
        ct::Vector<Read> reads;
        ct::Vector<Set> loops; /* what is there at every `break` */
        Set live = {{0, 0, 0, 0}};
        Set dropped = {{0, 0, 0, 0}}; /* by a `del` in the loop */
        int nest = 0;
        bool lost = false; /* a shape this pass does not know: nothing is tested */

        explicit FlowScan(Compiler &compiler) : c(compiler)
        {
            t = before = c.current_;
            next = c.lexer_.next_token();
        }

        static Set all() { return {{~0ull, ~0ull, ~0ull, ~0ull}}; }
        static Set both(Set a, const Set &b)
        {
            for (int i = 0; i < 4; i++)
                a.bits[i] &= b.bits[i];
            return a;
        }
        bool has(int name) const { return live.bits[name >> 6] >> (name & 63) & 1; }
        void set(int name, bool on)
        {
            const uint64_t bit = 1ull << (name & 63);
            live.bits[name >> 6] = on ? live.bits[name >> 6] | bit : live.bits[name >> 6] & ~bit;
        }

        void step()
        {
            before = t;
            t = next;
            next = c.lexer_.next_token();
        }
        bool line_ends() const { return t.type == TOK_NEWLINE || t.type == TOK_SEMICOLON || t.type == TOK_EOF || t.type == TOK_ERROR; }
        bool is_as() const { return t.length == 2 && !memcmp(t.start, "as", 2) && before.type != TOK_DOT; }

        /* -1: not a name of this function */
        int id(const Token &name)
        {
            size_t i = 0;
            while (i < names.size() && !c.identifiers_equal(names[i], name))
                i++;
            if (i == names.size())
            {
                if (i == kMaxNames)
                    return -1;
                names.push_back(name);
                kinds.push_back(resolve_local(name) || c.is_declared_global(name) ? kNotOurs : 0);
            }
            return kinds[i] & kNotOurs ? -1 : (int)i;
        }
        bool resolve_local(const Token &name) const { return c.resolve_local(c.state_, name) != -1; }
        void bind(int name)
        {
            if (name >= 0)
            {
                kinds[(size_t)name] |= kBound;
                set(name, true);
            }
        }
        void read(const Token &name, bool plain, bool sure)
        {
            const int i = id(name);
            if (i < 0 || (has(i) && !plain))
                return;
            reads.push_back({i, name.start, plain, !has(i)});
            if (sure)
                set(i, true); /* past this read it has one */
        }
        void not_ours(const Token &name)
        {
            const int i = id(name);
            if (i >= 0)
                kinds[(size_t)i] |= kNotOurs;
        }

        /* A read by a nested function, which may run at any time from here on */
        void captured(const Token &name)
        {
            const int i = id(name);
            if (i < 0)
                return;
            kinds[(size_t)i] |= kCaptured;
            if (!has(i))
                reads.push_back({i, name.start, false, true});
        }

        void fstring(const Token &text, bool nested = false)
        {
            const char *const end = text.start + text.length;
            int depth = 0;
            for (const char *p = text.start; p < end; p++)
            {
                if (*p == '{' || *p == '}')
                    depth += *p == '{' ? 1 : -1;
                else if (depth > 0 && (isalpha((unsigned char)*p) || *p == '_'))
                {
                    Token name = text;
                    name.start = p;
                    while (p + 1 < end && (isalnum((unsigned char)p[1]) || p[1] == '_'))
                        p++;
                    name.length = (int32_t)(p + 1 - name.start);
                    if (name.start[-1] != '.')
                        nested ? captured(name) : read(name, false, false);
                }
            }
        }

        bool starts_parameter() const
        {
            return before.type == TOK_LPAREN || before.type == TOK_COMMA || before.type == TOK_LAMBDA ||
                   before.type == TOK_STAR || before.type == TOK_DSTAR;
        }

        void nested_token(const ct::Vector<Token> &own, bool in_brackets)
        {
            if (t.type == TOK_FSTRING)
                fstring(t, true);
            if (t.type != TOK_IDENTIFIER || before.type == TOK_DOT || (in_brackets && next.type == TOK_EQ))
                return;
            for (const Token &name : own)
                if (c.identifiers_equal(name, t))
                    return;
            captured(t);
        }

        void lambda()
        {
            int depth = 0, bodies = 1;
            ct::Vector<Token> own;
            for (step(); !line_ends(); step())
            {
                if (t.type == TOK_IDENTIFIER && bodies == 1 && depth == 0 && starts_parameter())
                    own.push_back(t);
                else
                    nested_token(own, depth > 0);
                if (t.type == TOK_LAMBDA)
                    bodies++;
                else if (is_open_bracket(t.type))
                    depth++;
                else if (is_close_bracket(t.type) && --depth < 0)
                    return;
                else if (depth == 0 && t.type == TOK_COLON && --bodies < 0)
                    return;
                else if (depth == 0 && bodies == 0 && (t.type == TOK_COMMA || t.type == TOK_FOR))
                    return;
            }
        }

        /* Up to the end of the line, a ':' outside brackets when `colon`, an `as`, or the `in` of kTargets. */
        void expression(Mode mode, bool colon)
        {
            struct Level { size_t reads, targets; bool postfix, in_targets; };
            ct::Vector<Level> levels;
            struct Named { int name; size_t level; };
            ct::Vector<Named> named; /* `name := value`: it is bound where the value ends */
            const auto name_values = [&](size_t level) {
                for (; named.size() > 0 && named[named.size() - 1].level >= level; named.pop_back())
                    bind(named[named.size() - 1].name);
            };
            ct::Vector<int> targets, assigned; /* of the comprehensions around; of this statement */
            size_t segment = reads.size();
            bool sure = true, annotation = false;
            int postfix = 0;
            for (; !line_ends(); step())
            {
                const bool top = levels.size() == 0;
                if (t.type == TOK_IDENTIFIER)
                {
                    if (before.type == TOK_DOT || annotation || (!top && next.type == TOK_EQ))
                        continue;
                    if (is_as() && next.type != TOK_EQ && next.type != TOK_DOT)
                        break;
                    const bool plain = postfix == 0 && next.type != TOK_DOT && next.type != TOK_LPAREN && next.type != TOK_LBRACKET;
                    if (next.type == TOK_WALRUS)
                        named.push_back({id(t), levels.size()});
                    else if (!top && levels[levels.size() - 1].in_targets)
                    {
                        if (const int i = id(t); i >= 0)
                            targets.push_back(i);
                    }
                    else if (mode == kTargets && plain)
                        assigned.push_back(id(t));
                    else
                        read(t, plain, sure && top && !plain);
                    continue;
                }
                if (t.type == TOK_LAMBDA)
                {
                    lambda();
                    if (line_ends())
                        break;
                }
                if (t.type == TOK_FSTRING && !annotation)
                    fstring(t);
                else if (t.type == TOK_AND || t.type == TOK_OR || t.type == TOK_IF)
                    sure = false;
                else if (is_open_bracket(t.type))
                {
                    const bool call = t.type != TOK_LBRACE && (before.type == TOK_IDENTIFIER || before.type == TOK_SELF ||
                                                              is_close_bracket(before.type));
                    levels.push_back({reads.size(), targets.size(), call, false});
                    postfix += call;
                }
                else if (is_close_bracket(t.type))
                {
                    if (top)
                        break;
                    name_values(levels.size());
                    const Level l = levels[levels.size() - 1];
                    levels.pop_back();
                    postfix -= l.postfix;
                    if (targets.size() > l.targets)
                    {
                        size_t kept = l.reads; /* the names of the comprehension are not the function's */
                        for (size_t i = l.reads; i < reads.size(); i++)
                        {
                            bool own = false;
                            for (size_t k = l.targets; k < targets.size(); k++)
                                own = own || targets[k] == reads[i].name;
                            if (!own)
                                reads[kept++] = reads[i];
                        }
                        reads.resize(kept);
                        targets.resize(l.targets);
                    }
                }
                else if (!top)
                {
                    if (t.type == TOK_COMMA)
                        name_values(levels.size());
                    if (t.type == TOK_FOR || t.type == TOK_IN)
                        levels[levels.size() - 1].in_targets = t.type == TOK_FOR;
                }
                else if (t.type == TOK_IN && mode == kTargets)
                    break;
                else if (t.type == TOK_COLON)
                {
                    if (colon)
                        break;
                    annotation = true;
                }
                else if (mode == kStatement && (t.type == TOK_EQ || (t.type >= TOK_PLUS_EQ && t.type <= TOK_RSHIFT_EQ)))
                {
                    size_t kept = segment;
                    for (size_t i = segment; i < reads.size(); i++)
                    {
                        if (reads[i].plain)
                            assigned.push_back(reads[i].name);
                        if (!reads[i].plain || t.type != TOK_EQ)
                            reads[kept++] = reads[i];
                    }
                    reads.resize(kept);
                    segment = kept;
                    annotation = false;
                }
            }
            name_values(0);
            for (size_t i = 0; i < assigned.size(); i++)
                bind(assigned[i]);
        }

        void skip_block() /* a nested def or class, from its name to the end of its body: only what it reads counts */
        {
            ct::Vector<Token> own; /* its parameters */
            step();
            for (int depth = 0; !line_ends() && !(depth == 0 && t.type == TOK_COLON); step())
            {
                if (t.type == TOK_IDENTIFIER && depth == 1 && starts_parameter())
                    own.push_back(t);
                else if (t.type == TOK_IDENTIFIER && before.type == TOK_EQ)
                    read(t, false, false); /* a default: now */
                depth += is_open_bracket(t.type) ? 1 : is_close_bracket(t.type) ? -1 : 0;
            }
            step();
            int brackets = 0;
            bool import_line = false;
            const auto inside = [&] {
                brackets += is_open_bracket(t.type) ? 1 : is_close_bracket(t.type) ? -1 : 0;
                import_line = t.type == TOK_IMPORT || (import_line && t.type != TOK_NEWLINE);
                if (import_line && t.type == TOK_IDENTIFIER)
                    not_ours(t); /* an import binds a global */
                else
                    nested_token(own, brackets > 0);
                step();
            };
            if (t.type != TOK_NEWLINE)
            {
                while (t.type != TOK_NEWLINE && t.type != TOK_EOF && t.type != TOK_ERROR)
                    inside();
                return;
            }
            while (t.type == TOK_NEWLINE)
                step();
            int depth = 0;
            do
            {
                depth += t.type == TOK_INDENT ? 1 : t.type == TOK_DEDENT ? -1 : 0;
                inside();
            } while (depth > 0 && t.type != TOK_EOF && t.type != TOK_ERROR);
        }

        void block() /* from the ':' */
        {
            if (t.type != TOK_COLON || nest >= kMaxNest)
            {
                lost = true;
                return;
            }
            nest++;
            step();
            if (t.type != TOK_NEWLINE)
            {
                while (!lost && t.type != TOK_NEWLINE && t.type != TOK_EOF && t.type != TOK_ERROR)
                    statement();
                if (t.type == TOK_NEWLINE)
                    step();
            }
            else
            {
                while (t.type == TOK_NEWLINE)
                    step();
                lost = lost || t.type != TOK_INDENT;
                step();
                while (!lost && t.type != TOK_DEDENT && t.type != TOK_EOF && t.type != TOK_ERROR)
                    statement();
                step();
            }
            nest--;
        }

        void loop(Set normal) /* the body and the else */
        {
            const LexerState at = c.lexer_.save_state();
            const Token here[] = {t, next, before};
            const Set start = live, dropped_before = dropped;
            const size_t reads_before = reads.size();
            loops.push_back(all());
            dropped = {{0, 0, 0, 0}};
            block();
            bool again = false; /* what a round deletes is not there in the next one */
            Set first = start;
            for (int i = 0; i < 4; i++)
            {
                const uint64_t lost_bits = dropped.bits[i] & ~live.bits[i];
                again = again || (start.bits[i] & lost_bits);
                first.bits[i] &= ~lost_bits;
                normal.bits[i] &= ~lost_bits;
            }
            if (again && !lost && nest < 10)
            {
                c.lexer_.restore_state(at);
                t = here[0], next = here[1], before = here[2];
                reads.resize(reads_before);
                loops[loops.size() - 1] = all();
                live = first;
                block();
            }
            const Set broken = loops[loops.size() - 1];
            loops.pop_back();
            for (int i = 0; i < 4; i++)
                dropped.bits[i] |= dropped_before.bits[i];
            live = normal;
            if (t.type == TOK_ELSE)
            {
                step();
                block();
            }
            live = both(live, broken);
        }

        void with_statement()
        {
            while (!lost && t.type != TOK_COLON && !line_ends())
            {
                const char *const at = t.start;
                expression(kExpression, true);
                while (t.type == TOK_RPAREN || t.type == TOK_COMMA) /* with (a as x, b as y): */
                    step();
                if (t.type == TOK_IDENTIFIER && is_as())
                {
                    step();
                    if (t.type == TOK_IDENTIFIER && next.type != TOK_DOT && next.type != TOK_LBRACKET)
                    {
                        bind(id(t));
                        step();
                    }
                    while (t.type == TOK_RPAREN || t.type == TOK_COMMA)
                        step();
                }
                if (t.start == at)
                    step();
            }
            block();
        }

        void try_statement()
        {
            const Set start = live;
            step();
            block();
            Set body = live, result = all();
            while (t.type == TOK_EXCEPT && !lost)
            {
                step();
                live = start;
                expression(kExpression, true);
                int name = -1;
                if (t.type == TOK_IDENTIFIER)
                {
                    step();
                    name = id(t); /* a variable of the clause alone */
                    step();
                }
                const bool had = name >= 0 && has(name);
                if (name >= 0)
                    set(name, true);
                block();
                if (name >= 0 && !had)
                    set(name, false);
                result = both(result, live);
            }
            if (t.type == TOK_ELSE)
            {
                step();
                live = body;
                block();
                body = live;
            }
            result = both(result, body);
            if (t.type == TOK_FINALLY)
            {
                step();
                live = start;
                block();
                for (int i = 0; i < 4; i++)
                    result.bits[i] |= live.bits[i];
            }
            live = result;
        }

        void match_statement()
        {
            step();
            expression(kExpression, true);
            step();
            while (t.type == TOK_NEWLINE)
                step();
            lost = lost || t.type != TOK_INDENT;
            step();
            const Set start = live;
            Set result = all();
            bool rest = false; /* a case that takes everything */
            while (!lost && t.type != TOK_DEDENT && t.type != TOK_EOF && t.type != TOK_ERROR)
            {
                if (t.type == TOK_NEWLINE)
                {
                    step();
                    continue;
                }
                live = start;
                rest = rest || token_is(t, "default");
                step();
                rest = rest || (next.type == TOK_COLON && (t.type == TOK_UNDERSCORE || t.type == TOK_IDENTIFIER));
                for (int depth = 0; !line_ends() && !(depth == 0 && (t.type == TOK_COLON || t.type == TOK_IF)); step())
                {
                    depth += is_open_bracket(t.type) ? 1 : is_close_bracket(t.type) ? -1 : 0;
                    if (t.type == TOK_IDENTIFIER && !is_as() && before.type != TOK_DOT && next.type != TOK_DOT &&
                        next.type != TOK_LPAREN && next.type != TOK_EQ)
                        bind(id(t));
                }
                if (t.type == TOK_IF)
                    expression(kExpression, true);
                block();
                result = both(result, live);
            }
            step();
            live = rest ? result : both(result, start);
        }

        void statement()
        {
            switch (t.type)
            {
            case TOK_IF:
            {
                Set result = all();
                Set start;
                do
                {
                    step();
                    expression(kExpression, true);
                    start = live;
                    block();
                    result = both(result, live);
                    live = start;
                } while (t.type == TOK_ELIF && !lost);
                if (t.type == TOK_ELSE)
                {
                    step();
                    block();
                }
                live = both(result, live);
                return;
            }
            case TOK_WHILE:
            {
                step();
                const bool forever = next.type == TOK_COLON &&
                                     (t.type == TOK_TRUE || (t.type == TOK_INT && t.length == 1 && *t.start == '1'));
                expression(kExpression, true);
                return loop(forever ? all() : live);
            }
            case TOK_FOR:
            {
                step();
                const Set start = live;
                expression(kTargets, false);
                const Set targets = live;
                live = start;
                step();
                expression(kExpression, true);
                const Set normal = live;
                for (int i = 0; i < 4; i++)
                    live.bits[i] |= targets.bits[i];
                return loop(normal);
            }
            case TOK_TRY:
                return try_statement();
            case TOK_WITH:
                step();
                return with_statement();
            case TOK_MATCH:
                return match_statement();
            case TOK_DEF:
            {
                step();
                const int name = id(t);
                skip_block();
                return bind(name);
            }
            case TOK_CLASS:
                step();
                not_ours(t); /* a global, as what an import binds */
                return skip_block();
            case TOK_IMPORT:
            case TOK_FROM:
            case TOK_GLOBAL:
            case TOK_NONLOCAL:
                for (step(); !line_ends(); step())
                    if (t.type == TOK_IDENTIFIER)
                        not_ours(t);
                break;
            case TOK_BREAK:
                if (loops.size())
                    loops[loops.size() - 1] = both(loops[loops.size() - 1], live);
                live = all();
                break;
            case TOK_CONTINUE:
                live = all();
                break;
            case TOK_RETURN:
            case TOK_RAISE:
                step();
                expression(kExpression, false);
                live = all();
                break;
            case TOK_DEL:
            {
                step();
                const size_t from = reads.size();
                expression(kExpression, false);
                for (size_t i = from; i < reads.size(); i++)
                    if (reads[i].plain)
                    {
                        kinds[(size_t)reads[i].name] |= kBound | kDeleted;
                        set(reads[i].name, false);
                        dropped.bits[reads[i].name >> 6] |= 1ull << (reads[i].name & 63);
                    }
                break;
            }
            case TOK_ASYNC:
            case TOK_NEWLINE:
            case TOK_SEMICOLON:
                return step();
            case TOK_INDENT:
            case TOK_DEDENT:
                lost = true;
                return;
            default:
                expression(kStatement, false);
                break;
            }
            while (!line_ends()) /* an `as`, a stray bracket */
                step();
            if (t.type == TOK_SEMICOLON)
                step();
        }
    };

    void Compiler::find_unsure_reads()
    {
        if (state_->parent == nullptr || !check(TOK_COLON))
            return;
        const LexerState saved_lex = lexer_.save_state();
        FlowScan scan(*this);
        scan.block();
        lexer_.restore_state(saved_lex);
        if (scan.lost)
            return;
        int unsure_count = 0;
        for (size_t k = 0; k < scan.reads.size(); k++)
            unsure_count += scan.reads[k].unsure;
        const uint8_t gone = FlowScan::kBound | FlowScan::kCaptured | FlowScan::kDeleted; /* `del x`, and a nested function reads x */
        for (size_t i = 0; i < scan.names.size(); i++)
            if (scan.kinds[i] == gone)
                unsure_count++;
        if (unsure_count == 0)
            return;
        CompilerState::UnsureReads &found = state_->unsure_reads;
        found.at = (const char **)malloc(sizeof(const char *) * (size_t)unsure_count);
        if (!found.at)
        {
            error("Out of memory.");
            return;
        }
        for (size_t i = 0; i < scan.names.size(); i++)
        {
            bool unsure = scan.kinds[i] == gone;
            const bool ours = (scan.kinds[i] & (FlowScan::kBound | FlowScan::kNotOurs)) == FlowScan::kBound;
            for (size_t k = 0; k < scan.reads.size() && ours; k++)
                if (scan.reads[k].name == (int)i && scan.reads[k].unsure)
                {
                    found.at[found.count++] = scan.reads[k].at;
                    unsure = true;
                }
            if (unsure)
                declare_late(scan.names[i], false);
        }
    }

    /* A local from the start of the function, without a value. unset: its reads are tested up to the first assignment,
    ** else only the ones of unsure_reads. */
    void Compiler::declare_late(const Token &name, bool unset)
    {
        if (!declare_function_local(name))
            return;
        has_nested_ = true; /* named_variable looks at `unset` */
        Local &local = state_->locals[state_->local_count - 1];
        local.late = true;
        local.unset = unset;
        state_->emitter.emit_abc(OP_COLD, local.reg, 0, COLD_UNSET, name.line);
    }

    bool Compiler::is_unsure_read(const Token &name) const
    {
        if (name.start < src_begin_ || name.start >= src_end_)
            return true; /* the text of an f-string is a copy */
        for (int i = 0; i < state_->unsure_reads.count; i++)
            if (state_->unsure_reads.at[i] == name.start)
                return true;
        return false;
    }

    /* A nested function may read a name this function only assigns further down (two local functions that call each
    ** other, a callback made before what it uses). Such a name is a local from the start, without a value: reading it too
    ** early raises when it runs. Every other name keeps being declared where it is first assigned. */
    void Compiler::declare_late_locals()
    {
        if (!has_nested_ || state_->parent == nullptr)
            return;
        ct::Vector<Token> early, bound, late; /* read by a nested function so far; assigned so far; both, in that order */
        ct::Vector<Token> imported;           /* by a nested function: an import binds a global */
        auto has = [this](const ct::Vector<Token> &names, const Token &name) {
            for (const Token &t : names)
                if (identifiers_equal(t, name))
                    return true;
            return false;
        };
        auto bind = [&](const Token &name) {
            if (name.type != TOK_IDENTIFIER || has(bound, name))
                return;
            if (has(early, name) && resolve_local(state_, name) == -1)
                late.push_back(name);
            bound.push_back(name);
        };

        const LexerState saved_lex = lexer_.save_state();
        static const int kMaxLine = 32;
        Token line[kMaxLine]; /* the plain names of the statement so far, which `=` makes its targets */
        int line_count = 0;
        int depth = 0, brackets = 0;
        int postfix = 0;            /* the bracket depth of the outermost call or index open now: its names are no targets */
        int nested = -1;            /* inside a nested def or class: the depth of its header */
        bool nested_entered = false, entered = false;
        bool in_lambda = false;     /* up to the end of the line: more than the lambda, which costs nothing */
        bool line_start = true, in_for = false, in_scope_line = false, import_line = false, typed = false, except_line = false, header = false;
        Token before = current_, prev = current_;
        for (;;)
        {
            const Token t = lexer_.next_token();
            if (t.type == TOK_EOF || t.type == TOK_ERROR)
                break;
            const bool attribute = before.type == TOK_DOT;
            /* prev is judged here, when what follows it is known */
            if (prev.type == TOK_IDENTIFIER && !attribute)
            {
                const bool keyword = brackets > 0 && t.type == TOK_EQ;
                if (nested >= 0 || in_lambda)
                {
                    if (import_line)
                        imported.push_back(prev);
                    else if (before.type == TOK_DEF && nested >= 0 && depth == nested && !nested_entered)
                        ; /* its own name, bound below */
                    else if (!keyword && !has(early, prev))
                        early.push_back(prev);
                }
                else if (in_scope_line || import_line) /* global x, nonlocal x, import x */
                {
                    if (!has(bound, prev))
                        bound.push_back(prev);
                }
                else if (in_for || t.type == TOK_WALRUS)
                    bind(prev);
                else if (!except_line && before.type == TOK_IDENTIFIER && before.length == 2 && memcmp(before.start, "as", 2) == 0)
                    bind(prev);
                else if (postfix == 0 && !typed && t.type != TOK_DOT && t.type != TOK_LPAREN && t.type != TOK_LBRACKET &&
                         line_count < kMaxLine)
                    line[line_count++] = prev;
            }

            if (t.type == TOK_INDENT)
            {
                depth++;
                (nested >= 0 ? nested_entered : entered) = true;
            }
            else if (t.type == TOK_DEDENT)
            {
                depth--;
                if (nested >= 0)
                {
                    if (depth == nested && nested_entered)
                        nested = -1;
                }
                else if (entered && depth == 0)
                    break;
            }
            else if (t.type == TOK_NEWLINE)
            {
                if (nested >= 0 && !nested_entered && depth == nested && prev.type != TOK_COLON)
                    nested = -1; /* def f(): return 1 */
                else if (nested < 0 && !entered && depth == 0 && prev.type != TOK_COLON)
                    break; /* a one-line body */
            }
            else if (t.type == TOK_IDENTIFIER && prev.type == TOK_DEF && nested >= 0 && depth == nested && !nested_entered)
                bind(t);
            if (nested < 0 && (t.type == TOK_DEF || t.type == TOK_CLASS))
            {
                nested = depth;
                nested_entered = false;
            }
            else if (t.type == TOK_LAMBDA)
                in_lambda = true;

            if (is_open_bracket(t.type))
            {
                brackets++;
                if (postfix == 0 && t.type != TOK_LBRACE &&
                    (prev.type == TOK_IDENTIFIER || prev.type == TOK_SELF || prev.type == TOK_RPAREN || prev.type == TOK_RBRACKET))
                    postfix = brackets;
            }
            else if (is_close_bracket(t.type))
            {
                if (brackets == postfix)
                    postfix = 0;
                brackets--;
            }
            const bool new_line = t.type == TOK_NEWLINE || t.type == TOK_INDENT || t.type == TOK_DEDENT;
            if (new_line || (brackets == 0 && (t.type == TOK_SEMICOLON || (t.type == TOK_COLON && header && !in_lambda))))
            {
                line_count = 0;
                in_for = in_scope_line = import_line = typed = except_line = header = false;
                if (new_line)
                    in_lambda = false;
                line_start = true;
            }
            else if (brackets == 0 && t.type == TOK_COLON)
                typed = true; /* x: int = 5 */
            else if (brackets == 0 && t.type == TOK_EQ)
            {
                for (int i = 0; i < line_count && nested < 0; i++)
                    bind(line[i]);
                line_count = 0;
            }
            else if (t.type == TOK_IN)
                in_for = false;
            else if (line_start)
            {
                in_for = t.type == TOK_FOR;
                in_scope_line = t.type == TOK_GLOBAL || t.type == TOK_NONLOCAL;
                import_line = t.type == TOK_IMPORT || t.type == TOK_FROM;
                except_line = t.type == TOK_EXCEPT;
                header = t.type == TOK_FOR || t.type == TOK_IF || t.type == TOK_ELIF || t.type == TOK_ELSE ||
                         t.type == TOK_WHILE || t.type == TOK_TRY || t.type == TOK_EXCEPT || t.type == TOK_FINALLY ||
                         t.type == TOK_WITH;
                line_start = false;
            }
            before = prev;
            prev = t;
        }
        lexer_.restore_state(saved_lex);

        for (const Token &name : late)
        {
            if (!has(imported, name))
                declare_late(name, true);
        }
    }

    int Compiler::default_marker_constant()
    {
        static const char marker[] = "\x01<default>";
        ObjString *str = intern_string(gc_, marker, (int)sizeof(marker) - 1, hash_string(marker, (int)sizeof(marker) - 1));
        return state_->emitter.add_constant(val_obj((Obj *)str));
    }

    /* A default that is one literal followed by `,`, `)` or `:` — kept in the defaults array as it is. */
    bool Compiler::simple_default(Value &value, bool &is_string_constant)
    {
        LexerState saved_lex = lexer_.save_state();
        Token saved_prev = previous_;
        Token saved_curr = current_;
        bool ok = true;
        is_string_constant = false;
        uint64_t mag;
        if (match(TOK_MINUS))
        {
            if (check(TOK_INT) && token_int_magnitude(current_, &mag) && mag <= (uint64_t)INT64_MAX + 1)
            {
                advance();
                value = val_int((int64_t)(0 - mag));
            }
            else if (check(TOK_FLOAT)) { advance(); value = val_float(-token_float_value(previous_)); }
            else ok = false;
        }
        else if (check(TOK_INT) && token_int_magnitude(current_, &mag) && mag <= (uint64_t)INT64_MAX)
        {
            advance();
            value = val_int((int64_t)mag);
        }
        else if (check(TOK_FLOAT)) { advance(); value = val_float(token_float_value(previous_)); }
        else if (check(TOK_STRING))
        {
            advance();
            const int ki = string_token_constant(previous_);
            value.type = VAL_INT;
            value.as.integer = ki;
            is_string_constant = true;
        }
        else if (match(TOK_TRUE)) value = val_bool(true);
        else if (match(TOK_FALSE)) value = val_bool(false);
        else if (match(TOK_NONE)) value = val_nil();
        else ok = false;
        if (ok && !(check(TOK_COMMA) || check(TOK_RPAREN) || check(TOK_COLON)))
            ok = false;
        if (!ok)
        {
            lexer_.restore_state(saved_lex);
            previous_ = saved_prev;
            current_ = saved_curr;
            is_string_constant = false;
        }
        return ok;
    }

    /* A name no source can write, for a value the compiled code keeps in a variable. */
    Token Compiler::hidden_name(char kind)
    {
        char name[48];
        const uint32_t file_hash = current_file_ ? hash_string(current_file_, (int)strlen(current_file_)) : 0;
        const int len = snprintf(name, sizeof name, "\x01%c%08x_%u", kind, file_hash, vm_->next_hidden_serial());
        Token hidden = previous_;
        hidden.type = TOK_IDENTIFIER;
        hidden.start = intern_string(gc_, name, len, hash_string(name, len))->chars;
        hidden.length = len;
        return hidden;
    }

    void Compiler::param_default(Value &value, bool &is_string_constant, int param_reg,
                                 DynamicDefault *dyn, int &dyn_count)
    {
        if (simple_default(value, is_string_constant))
            return;
        if (dyn_count >= kMaxDynamicDefaults || state_->parent == nullptr)
        {
            error("Too many parameter defaults that are not literals.");
            value = val_nil();
            return;
        }

        const Token hidden = hidden_name('d');

        /* Evaluate in the function that holds the def, not in the one being built. */
        const OtherFunction other(*this);
        CompilerState *child = state_;
        state_ = child->parent;
        int outer_reg = -1;
        if (state_->scope_depth > 0)
        {
            skip_regs_used_in_loop();
            int reg = add_local(hidden);
            outer_reg = reg;
            int v = expression(reg);
            if (v != reg)
                emit_move(reg, v);
        }
        else
        {
            int reg = alloc_reg();
            int v = expression(reg);
            if (v != reg)
                emit_move(reg, v);
            int gidx = find_or_add_global(hidden.start, hidden.length);
            state_->emitter.emit_abx(OP_SETGLOBAL, reg, gidx, previous_.line);
            free_reg(reg);
        }
        state_ = child;

        dyn[dyn_count].hidden = hidden;
        dyn[dyn_count].param_reg = param_reg;
        dyn[dyn_count].outer_reg = outer_reg;
        dyn_count++;
        value.type = VAL_INT;
        value.as.integer = default_marker_constant();
        is_string_constant = true;
    }

    /* A parameter is a local of the function being built: the same name twice is a SyntaxError in Python. */
    /* `_` is a name here (`lambda _: 0`, `*_`), not the pattern of a match. */
    void Compiler::param_name(const char *expected)
    {
        if (!match(TOK_UNDERSCORE))
            consume(TOK_IDENTIFIER, expected);
        previous_.type = TOK_IDENTIFIER;
    }

    int Compiler::declare_param(const Token &name)
    {
        for (int i = 0; i < state_->local_count; i++)
        {
            if (identifiers_equal(state_->locals[i].name, name))
            {
                char text[200];
                snprintf(text, sizeof(text), "duplicate argument '%.*s' in function definition", name.length,
                         name.start);
                error_at(name, text);
                break;
            }
        }
        return add_local(name);
    }

    void Compiler::parameter_list(ParamList &p, bool lambda)
    {
        const TokenType end = lambda ? TOK_COLON : TOK_RPAREN;
        if (check(end))
            return;
        int default_start_idx = -1;
        bool seen_star = false;
        bool keyword_only = false; /* from here on no parameter can be a plain one */
        do
        {
            if (match(TOK_SLASH))
                continue; /* positional-only marker: the parameters stay as they are */
            if (match(TOK_DSTAR))
            {
                param_name("Expected parameter name after '**'.");
                p.kw_reg = declare_param(previous_);
                p.has_kwargs = true;
                if (!lambda && match(TOK_COLON))
                    skip_return_type();
                match(TOK_COMMA);
                break; /* **kw must be last */
            }
            if (match(TOK_STAR))
            {
                if (seen_star)
                    error("* argument may appear only once.");
                seen_star = true;
                if (check(TOK_COMMA) || check(end))
                {
                    keyword_only = true;
                    continue;
                }
                param_name("Expected parameter name after '*'.");
                declare_param(previous_);
                if (!lambda && match(TOK_COLON))
                    skip_return_type();
                p.arity++;
                p.is_vararg = true;
                keyword_only = true;
                continue;
            }
            if (!match(TOK_SELF)) /* the wrapper of a decorator is written def run(self, *args) */
                param_name("Expected parameter name.");
            const Token name = previous_;
            int param_reg = declare_param(name);
            if (!lambda)
                param_type_hint(param_reg);
            const bool has_default = match(TOK_EQ);
            Value value = val_nil();
            bool is_string_constant = false;
            if (has_default)
                param_default(value, is_string_constant, param_reg, p.dyn, p.dyn_count);
            if (keyword_only)
            {
                if (p.kwonly_count == ParamList::kMaxKeywordOnly)
                {
                    error("Too many keyword-only parameters.");
                    return;
                }
                p.kwonly[p.kwonly_count++] = {name, param_reg, value, is_string_constant, !has_default};
                continue;
            }
            if (p.name_count < kMaxLocals)
                p.names[p.name_count++] = intern_string(gc_, name.start, name.length);
            if (has_default)
            {
                if (default_start_idx < 0) default_start_idx = p.arity;
                const int di = p.arity - default_start_idx;
                /* The loop goes on after "Too many local variables.", so di is not bounded by it. */
                if (di < kMaxLocals)
                {
                    p.default_vals[di] = value;
                    p.default_is_strk[di] = is_string_constant;
                }
            }
            else if (default_start_idx >= 0)
                error("Non-default parameter cannot follow a default parameter.");
            p.arity++;
        } while (match(TOK_COMMA) && !check(end));
        if (default_start_idx >= 0)
            p.default_count = (p.is_vararg ? p.arity - 1 : p.arity) - default_start_idx;
    }

    /* The first instructions of a function: its keyword map, the keyword-only parameters taken out of it, and the
    ** defaults that are not literals. OP_KWTAKE must be the very first one: make_generator() looks for it there. */
    void Compiler::emit_parameters(ParamList &p, int line)
    {
        Emitter &e = state_->emitter;
        const bool only_names = p.kwonly_count > 0 && !p.has_kwargs; /* no **kw: a name left over is an error */
        if (only_names)
        {
            p.kw_reg = alloc_reg();
            p.has_kwargs = true;
        }
        if (p.has_kwargs)
            e.emit_abc(OP_KWTAKE, p.kw_reg, 0, only_names ? 1 : 0, line);
        for (int i = 0; i < p.kwonly_count; i++)
        {
            const ParamList::KeywordOnly &k = p.kwonly[i];
            const int base = alloc_reg(), dflt = alloc_reg(), map = alloc_reg();
            e.emit_abx(OP_LOADK, base, e.add_string_constant(k.name.start, k.name.length), line);
            if (k.is_strk)
                e.emit_abx(OP_LOADK, dflt, (int)k.value.as.integer, line);
            else if (is_nil(k.value))
                e.emit_abc(OP_LOADNIL, dflt, 0, 0, line);
            else if (k.value.type == VAL_BOOL)
                e.emit_abc(OP_LOADBOOL, dflt, k.value.as.boolean ? 1 : 0, 0, line);
            else
                e.emit_abx(OP_LOADK, dflt, e.add_constant(k.value), line);
            emit_move(map, p.kw_reg);
            e.emit_abc(OP_COLD, k.reg, base, k.required ? COLD_KW_NEED : COLD_KW_TAKE, line);
            free_reg(map);
            free_reg(dflt);
            free_reg(base);
        }
        if (only_names)
        {
            e.emit_abc(OP_COLD, 0, p.kw_reg, COLD_KW_END, line);
            free_reg(p.kw_reg);
        }
        emit_default_prologue(p.dyn, p.dyn_count, line);
    }

    /* A default that is not a literal waits in a hidden local of this function, read by the def or the lambda as an
    ** upvalue. The value is taken once, so it is closed as soon as the function is made: in a loop each function keeps
    ** its own (`def f(i=i)`), and in the arguments of a call (or the target of `x.a = ` / `x[i] = `), where that local
    ** sits above live temporaries, nothing writes over it. Above the lowest hidden register there are only this
    ** expression's temporaries and this function's other defaults. */
    void Compiler::close_defaults(const ParamList &p)
    {
        int lowest = -1;
        for (int i = 0; i < p.dyn_count; i++)
            if (p.dyn[i].outer_reg >= 0 && (lowest < 0 || p.dyn[i].outer_reg < lowest))
                lowest = p.dyn[i].outer_reg;
        if (lowest >= 0)
            state_->emitter.emit_abc(OP_CLOSE, lowest, 0, 0, previous_.line);
    }

    void Compiler::store_parameters(ObjFunc *fn, const ParamList &p, const Token *receiver)
    {
        /* Negative arity = variadic: -(required_params + 1)
           e.g. def f(*args) -> arity=-1 (0 required)
                def f(a, *args) -> arity=-2 (1 required) */
        const int extra = receiver ? 1 : 0;
        fn->arity = p.is_vararg ? -(p.arity + extra) : p.arity + extra;
        fn->has_kwargs = p.has_kwargs;
        if (p.name_count + extra > 0)
        {
            ObjString *const first = receiver ? intern_string(gc_, receiver->start, receiver->length) : nullptr;
            fn->param_names = (ObjString **)zen_alloc(gc_, sizeof(ObjString *) * (size_t)(p.name_count + extra));
            if (receiver)
                fn->param_names[0] = first;
            for (int i = 0; i < p.name_count; i++)
                fn->param_names[i + extra] = p.names[i];
            fn->param_name_count = p.name_count + extra;
        }
        /* After an error the list can count more defaults than it holds, and the function is thrown away. */
        if (had_error_ || p.default_count <= 0)
            return;
        fn->default_count = p.default_count;
        fn->defaults = (Value *)zen_alloc(gc_, p.default_count * sizeof(Value));
        for (int i = 0; i < p.default_count; i++)
            fn->defaults[i] = p.default_is_strk[i] ? fn->constants[p.default_vals[i].as.integer] : p.default_vals[i];
    }

    void Compiler::emit_default_prologue(const DynamicDefault *dyn, int dyn_count, int line)
    {
        for (int i = 0; i < dyn_count; i++)
        {
            const int tmp = alloc_reg();
            state_->emitter.emit_abx(OP_LOADK, tmp, default_marker_constant(), line);
            state_->emitter.emit_abc(OP_IS, tmp, dyn[i].param_reg, tmp, line);
            const int hole = state_->emitter.emit_jump(OP_JMPIFNOT, tmp, line);
            const Token &name = dyn[i].hidden;
            int reg = resolve_local(state_, name);
            if (reg != -1)
                emit_move(dyn[i].param_reg, reg);
            else
            {
                int upval = resolve_upvalue(state_, name);
                if (upval != -1)
                    state_->emitter.emit_abc(OP_GETUPVAL, dyn[i].param_reg, upval, 0, line);
                else
                {
                    int gidx = find_or_add_global(name.start, name.length);
                    state_->emitter.emit_abx(OP_GETGLOBAL, dyn[i].param_reg, gidx, line);
                }
            }
            state_->emitter.patch_jump(hole);
            free_reg(tmp);
        }
    }

    /* `@area.register` over `def _(shape: Circle)`: the register() of functools.singledispatch gets the type from the
    ** annotation, which no function keeps: read here from the def that follows. Any other register() is left alone. */
    void Compiler::register_by_annotation(int decorator)
    {
        const LexerState ls = lexer_.save_state();
        const Token cur = current_, prev = previous_;
        advance();
        while (match(TOK_AT)) /* the decorators between them */
        {
            while (!check(TOK_NEWLINE) && !check(TOK_EOF))
                advance();
            match(TOK_NEWLINE);
        }
        if (match(TOK_DEF) && (match(TOK_IDENTIFIER) || match(TOK_UNDERSCORE)) && match(TOK_LPAREN) &&
            (match(TOK_IDENTIFIER) || match(TOK_UNDERSCORE)) && match(TOK_COLON) && !check(TOK_STRING))
        {
            const int made = alloc_reg();
            state_->emitter.emit_abc(OP_COLD, made, decorator, COLD_BY_ANNOTATION, cur.line);
            const int jump = state_->emitter.emit_jump(OP_JMPIFNOT, made, cur.line);
            emit_move(made, decorator);
            const int type = alloc_reg();
            const int value = expression(type);
            if (value != type)
                emit_move(type, value);
            state_->emitter.emit_abc(OP_CALL, made, 1, 1, cur.line);
            emit_move(decorator, made);
            state_->emitter.patch_jump(jump);
            state_->next_reg = decorator + 1;
        }
        lexer_.restore_state(ls);
        current_ = cur;
        previous_ = prev;
    }

    /* The class after its decorators: `C = d1(d2(C))` once the class is made. The decorators are taken off the pending
    ** list first, or the first def inside the class (or after it) would get them. */
    void Compiler::decorated_class()
    {
        const Token name = current_;
        const int count = pending_decorator_count_;
        int regs[kMaxDecorators];
        for (int i = 0; i < count; i++)
            regs[i] = pending_decorator_regs_[i];
        pending_decorator_count_ = 0;
        class_declaration();
        if (had_error_)
            return;
        const int gidx = find_or_add_global(name.start, name.length);
        if (count == 0)
        {
            if (is_nonlocal(name))
            {
                const int made = alloc_reg();
                state_->emitter.emit_abx(OP_GETGLOBAL, made, gidx, name.line);
                store_nonlocal(name, made);
                free_reg(made);
            }
            return;
        }
        const int made = alloc_reg();
        state_->emitter.emit_abx(OP_GETGLOBAL, made, gidx, name.line);
        call_decorators(regs, count, made, name.line);
        state_->emitter.emit_abx(OP_SETGLOBAL, made, gidx, name.line);
        store_nonlocal(name, made);
        free_reg(made);
    }

    /* R[value] = d1(d2(R[value])), the decorators being in regs. The calls are made above every register in use: what a
    ** call has in its window is lost when it returns, and there a def has its name, when it calls itself, and its defaults. */
    void Compiler::call_decorators(const int *regs, int count, int value, int line)
    {
        for (int i = count - 1; i >= 0; i--)
        {
            const int call = alloc_reg(), arg = alloc_reg();
            emit_move(call, regs[i]);
            emit_move(arg, value);
            state_->emitter.emit_abc(OP_CALL, call, 1, 1, line);
            emit_move(value, call);
            free_reg(arg);
            free_reg(call);
        }
    }

    void Compiler::fun_declaration(bool force_async)
    {
        /* This def's own decorators: a def inside its body must not take them. */
        const int decorator_count = pending_decorator_count_;
        int decorator_regs[kMaxDecorators];
        for (int i = 0; i < decorator_count; i++)
            decorator_regs[i] = pending_decorator_regs_[i];
        pending_decorator_count_ = 0;
        if (function_nesting_too_deep())
            return;
        if (!match(TOK_UNDERSCORE))
            consume(TOK_IDENTIFIER, "Expected function name.");
        Token name = previous_;
        name.type = TOK_IDENTIFIER;

        /* `def f<T, U>(...)` receives T and U as hidden leading runtime
        ** parameters.  They may then be used or forwarded inside the body. */
        static const int kMaxGenericParams = 32;
        Token generic_params[kMaxGenericParams];
        int generic_count = 0;
        if (match(TOK_LT))
        {
            do
            {
                consume(TOK_IDENTIFIER, "Expected generic parameter name.");
                if (generic_count >= kMaxGenericParams)
                    error("Too many generic parameters.");
                else
                    generic_params[generic_count++] = previous_;
            } while (match(TOK_COMMA));
            consume(TOK_GT, "Expected '>' after generic parameters.");
        }
        else if (check(TOK_LBRACKET))
            skip_brackets(); /* def f[T](x: T): the names are for a type checker */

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
        fn_state.is_generator = force_async;
        fn_state.global_count = 0;

        char name_buf[256];
        int len = name.length < 255 ? name.length : 255;
        memcpy(name_buf, name.start, len);
        name_buf[len] = '\0';

        fn_state.emitter.begin(name_buf, 0, current_file_);
        const char *saved_fn_name = current_fn_name_;
        current_fn_name_ = name_buf;
        fn_state.fn_name = name_buf;
        fn_state.start_line = name.line;

        /* Pre-declare the function name as a local in the enclosing scope
        ** BEFORE compiling the body, so recursive calls can resolve as upvalue. */
        const bool is_local_fn = state_->parent != nullptr && !is_declared_global(name);
        int local_reg = -1;
        if (is_local_fn)
        {
            /* A name the function already has (a second def in the other branch) keeps its register. */
            local_reg = resolve_local(state_, name);
            if (local_reg < 0)
                local_reg = add_function_local(name);
            else
            {
                last_expr_ctor_valid_ = false;
                infer_assigned_class_local(local_reg);
                has_value(local_reg);
            }
        }

        const OtherFunction other(*this);
        CompilerState *enclosing = state_;
        state_ = &fn_state;

        begin_scope();

        /* Parameters */
        const LexerState signature = lexer_.save_state();
        const Token signature_open = current_;
        consume(TOK_LPAREN, "Expected '(' after function name.");
        /* Type params occupy registers R[0..generic_count-1], ahead of the
        ** value params — but count separately (ObjFunc::generic_arity), NOT
        ** folded into `arity`. A generic call validates the two counts
        ** independently (OP_CALL_GENERIC), unlike the old f<T>(x)==f(T,x)
        ** sugar where they were indistinguishable. */
        for (int gi = 0; gi < generic_count; gi++)
            add_local(generic_params[gi]);
        ParamList params;
        parameter_list(params);
        consume(TOK_RPAREN, "Expected ')' after parameters.");

        /* Ignore return type annotation: -> Type */
        if (match(TOK_ARROW))
            skip_return_type();

        emit_parameters(params, previous_.line); /* before any other instruction */
        find_unsure_reads();
        declare_walrus_locals();
        declare_late_locals();

        /* Body: colon + indented block */
        state_->reads_doc = true;
        colon_block();

        /* Implicit return None */
        state_->emitter.emit_abc(OP_RETURNNIL, 0, 1, 0, previous_.line);

        check_operands();

        ObjFunc *fn = state_->emitter.end(state_->max_reg);
        fn->is_generator = state_->is_generator;
        fn->calls_super_init = state_->calls_super_init;
        fn->doc = state_->doc;
        fn->generic_arity = generic_count;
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
        /* Restore enclosing state */
        state_ = enclosing;
        current_fn_name_ = saved_fn_name;

        /* Store function as closure */
        int ki = state_->emitter.add_constant(val_obj((Obj *)fn));

        if (is_local_fn)
        {
            /* Local function — local_reg was pre-declared before body compilation */
            int reg = local_reg;
            state_->emitter.emit_abx(OP_CLOSURE, reg, ki, name.line);
            close_defaults(params);
            store_annotations(reg, signature, signature_open);

            call_decorators(decorator_regs, decorator_count, reg, name.line);
        }
        else
        {
            /* Global function */
            const int gidx = is_nonlocal(name) ? -1 : find_or_add_global(name.start, name.length);
            int reg = alloc_reg();
            state_->emitter.emit_abx(OP_CLOSURE, reg, ki, name.line);
            close_defaults(params);
            store_annotations(reg, signature, signature_open);

            call_decorators(decorator_regs, decorator_count, reg, name.line);

            if (gidx < 0)
                store_nonlocal(name, reg);
            else
            {
                if (state_->parent != nullptr)
                    note_global_written_in_function(gidx);
                state_->emitter.emit_abx(OP_SETGLOBAL, reg, gidx, name.line);
            }
            free_reg(reg);
        }
    }

    /* fn.__annotations__ = {...}: only in a file that reads the name, as each def then makes the dict. The signature is
    ** read a second time, `at` its bracket, and the types are worked out where the def stands. */
    void Compiler::store_annotations(int fn, const LexerState &at, const Token &open)
    {
        if (had_error_ || !src_begin_)
            return;
        if (annotations_read_ < 0)
            annotations_read_ = strstr(src_begin_, "__annotations__") != nullptr;
        if (!annotations_read_)
            return;
        const LexerState here = lexer_.save_state();
        const Token cur = current_, prev = previous_;
        lexer_.restore_state(at);
        current_ = open;
        advance();
        const int top = state_->next_reg;
        const int types = alloc_reg(), key = alloc_reg();
        state_->emitter.emit_abc(OP_NEWMAP, types, 0, 0, open.line);
        const auto note = [&](const char *name, int length) {
            state_->emitter.emit_abx(OP_LOADK, key, state_->emitter.add_string_constant(name, length), open.line);
            state_->emitter.emit_abc(OP_SETINDEX, types, key, expression(-1), open.line);
            state_->next_reg = key + 1;
        };
        int depth = 0; /* of the brackets of a default */
        while (!check(TOK_EOF) && !(depth == 0 && check(TOK_RPAREN)) && !had_error_)
        {
            if (match(TOK_LAMBDA)) /* a default: its colon is not a type's */
                while (!check(TOK_COLON) && !check(TOK_EOF))
                    advance();
            const bool name = depth == 0 && (check(TOK_IDENTIFIER) || check(TOK_SELF) || check(TOK_UNDERSCORE));
            const bool first = previous_.type != TOK_EQ && previous_.type != TOK_DOT;
            depth += is_open_bracket(current_.type) ? 1 : is_close_bracket(current_.type) ? -1 : 0;
            advance();
            const Token param = previous_;
            if (name && first && match(TOK_COLON))
                note(param.start, param.length);
        }
        advance();
        if (match(TOK_ARROW))
            note("return", 6);
        const int field = name_operand(state_->emitter.add_string_constant("__annotations__", 15), open.line);
        state_->emitter.emit_abc(OP_SETFIELD, fn, field, types, open.line);
        state_->next_reg = top;
        lexer_.restore_state(here);
        current_ = cur;
        previous_ = prev;
    }

    /* =========================================================
    ** class declaration
    **
    ** class Name:
    **     def method(self):
    **         body
    ** ========================================================= */

    /* A class made inside a method shares the field tables with the class around it: they are put away, and given back
    ** when the inner class is done. On the heap, and only the part in use: a class at module level saves nothing. */
    class Compiler::ClassTables
    {
    public:
        explicit ClassTables(Compiler &c) : c_(c)
        {
            if (!c.in_class_)
                return;
            fields_ = c.class_field_count_;
            defaults_ = c.class_field_default_count_;
            saved_ = (Saved *)malloc(sizeof(Saved));
            if (!saved_)
            {
                c.error("Out of memory.");
                return;
            }
            copy(*saved_, c);
            c.class_field_default_count_ = 0;
        }
        ~ClassTables()
        {
            if (!saved_)
                return;
            memcpy(c_.class_field_table_, saved_->table, sizeof(saved_->table[0]) * (size_t)fields_);
            memcpy(c_.class_field_class_, saved_->field_class, sizeof(saved_->field_class[0]) * (size_t)fields_);
            memcpy(c_.class_field_class_state_, saved_->state, sizeof(saved_->state[0]) * (size_t)fields_);
            memcpy(c_.class_field_defaults_, saved_->defaults, sizeof(saved_->defaults[0]) * (size_t)defaults_);
            c_.class_field_count_ = fields_;
            c_.class_field_default_count_ = defaults_;
            free(saved_);
        }
        ClassTables(const ClassTables &) = delete;
        ClassTables &operator=(const ClassTables &) = delete;

    private:
        struct Saved
        {
            ObjString *table[kMaxClassFields];
            Token field_class[kMaxClassFields];
            uint8_t state[kMaxClassFields];
            ClassFieldDefault defaults[kMaxClassFields];
        };
        void copy(Saved &to, const Compiler &c) const
        {
            memcpy(to.table, c.class_field_table_, sizeof(to.table[0]) * (size_t)fields_);
            memcpy(to.field_class, c.class_field_class_, sizeof(to.field_class[0]) * (size_t)fields_);
            memcpy(to.state, c.class_field_class_state_, sizeof(to.state[0]) * (size_t)fields_);
            memcpy(to.defaults, c.class_field_defaults_, sizeof(to.defaults[0]) * (size_t)defaults_);
        }
        Compiler &c_;
        Saved *saved_ = nullptr;
        int fields_ = 0, defaults_ = 0;
    };

    /* From a '[' to its ']': type parameters, or the arguments of a generic type. */
    void Compiler::skip_brackets()
    {
        int depth = 0;
        do
        {
            if (check(TOK_LBRACKET))
                depth++;
            else if (check(TOK_RBRACKET))
                depth--;
            advance();
        } while (depth > 0 && !check(TOK_EOF));
    }

    /* The bases of a class, after its '(' and up to its ')'. There is one parent at most; `object`, Generic[...],
    ** Protocol[...], metaclass=ABCMeta and an ABC next to a parent say nothing the class needs. The register that holds
    ** the parent, or -1; parent_name is the global super() finds it by. */
    /* After the name of `def __ne__`: is the body only `return not ...`? */
    bool Compiler::ne_is_not_eq()
    {
        const LexerState ls = lexer_.save_state();
        Token t = current_;
        int depth = 0;
        do
        {
            depth += t.type == TOK_LPAREN || t.type == TOK_LBRACKET ? 1 : t.type == TOK_RPAREN || t.type == TOK_RBRACKET ? -1 : 0;
            t = lexer_.next_token();
        } while (t.type != TOK_EOF && t.type != TOK_ERROR && !(depth == 0 && t.type == TOK_COLON));
        do
            t = lexer_.next_token();
        while (t.type == TOK_NEWLINE || t.type == TOK_INDENT || t.type == TOK_STRING);
        const bool same = t.type == TOK_RETURN && lexer_.next_token().type == TOK_NOT;
        lexer_.restore_state(ls);
        return same;
    }

    /* The class of _builtin_bases.py a class that derives from the builtin type gets, or nullptr. */
    const char *Compiler::builtin_base_class(const Token &type)
    {
        return token_is(type, "dict") ? "DictBase" : token_is(type, "list") ? "ListBase"
                                                  : token_is(type, "tuple") ? "TupleBase" : nullptr;
    }

    /* R[reg] = the class `name` of a module of zenpy's own, imported here whatever names the script has. */
    void Compiler::script_module_class(int reg, const char *module, const char *name, int line)
    {
        emit_import(reg, module, (int)strlen(module), line);
        const int ki = state_->emitter.add_string_constant(name, (int)strlen(name));
        state_->emitter.emit_abc(OP_GETFIELD, reg, reg, name_operand(ki, line), line);
    }

    int Compiler::class_parent(Token &parent_name, int &keywords)
    {
        int parent = -1;
        const char *mixed = nullptr; /* the class of enum.py for `(str, Enum)` */
        const auto from_module = [&](const char *module, const char *name, int line) {
            if (parent < 0)
                parent = alloc_reg();
            script_module_class(parent, module, name, line);
            parent_name = hidden_name('p');
            state_->emitter.emit_abx(OP_SETGLOBAL, parent, find_or_add_global(parent_name.start, parent_name.length), line);
        };
        bool parent_is_abc = false;
        while (!check(TOK_RPAREN) && !check(TOK_EOF) && !had_error_)
        {
            if (next_is_keyword_arg())
            {
                const Token key = current_;
                const bool metaclass = token_is(key, "metaclass");
                advance();
                advance();
                if (!metaclass) /* class Square(Shape, tag="sq"): for __init_subclass__ */
                {
                    if (keywords < 0)
                    {
                        keywords = alloc_reg();
                        state_->emitter.emit_abc(OP_NEWMAP, keywords, 0, 0, key.line);
                    }
                    const int name = alloc_reg();
                    state_->emitter.emit_abx(OP_LOADK, name, state_->emitter.add_string_constant(key.start, key.length), key.line);
                    const int value = expression(-1);
                    state_->emitter.emit_abc(OP_SETINDEX, keywords, name, value, key.line);
                    release_regs_to(keywords + 1);
                    if (!match(TOK_COMMA))
                        break;
                    continue;
                }
                Token last = current_;
                while (check(TOK_IDENTIFIER) || check(TOK_DOT))
                {
                    last = current_;
                    advance();
                }
                if (!token_is(last, "ABCMeta"))
                    error_at(last, "Only metaclass=ABCMeta: zenpy has no metaclasses (see __init_subclass__).");
            }
            else
            {
                /* `Name`, `mod.Name`, each with or without `[T]` */
                const LexerState ls = lexer_.save_state();
                const Token first = current_, before = previous_;
                Token last = current_;
                consume(TOK_IDENTIFIER, "Expected parent class name.");
                bool dotted = false;
                while (match(TOK_DOT))
                {
                    dotted = true;
                    last = current_;
                    consume(TOK_IDENTIFIER, "Expected parent class name.");
                }
                dotted = dotted || check(TOK_LPAREN); /* class P(namedtuple("P", "x y")) */
                const bool abc = token_is(last, "ABC");
                const bool builtin = !dotted && (parent < 0 || parent_is_abc) && !name_is_rebound(first);
                if (mixed)
                {
                    if (!token_is(last, "Enum"))
                        error_at(last, "Only an Enum can follow str or int here: class Color(str, Enum).");
                    from_module("enum", mixed, first.line);
                    mixed = nullptr;
                }
                else if (builtin && parent < 0 && check(TOK_COMMA) && (token_is(first, "str") || token_is(first, "int")))
                    mixed = token_is(first, "str") ? "_StrMixin" : "_IntMixin";
                else if (builtin && builtin_base_class(first))
                {
                    if (check(TOK_LBRACKET))
                        skip_brackets(); /* class Scope(dict[str, int]) */
                    from_module("_builtin_bases", builtin_base_class(first), first.line);
                    parent_is_abc = false;
                }
                else if (builtin && (token_is(first, "str") || token_is(first, "int") || token_is(first, "float") ||
                                     token_is(first, "set") || token_is(first, "frozenset")))
                    error_at(first, "A class can derive from dict, list and tuple, not from the other builtin types: keep the "
                                    "value in a field.");
                else if (is_marker_base(last, current_) || (abc && parent >= 0))
                {
                    if (check(TOK_LBRACKET))
                        skip_brackets();
                }
                else if (parent >= 0 && !parent_is_abc)
                {
                    error_at(first, "A class has one parent class: there is no multiple inheritance (mixins); "
                                    "chain them (class B(A), class C(B)) or keep the helper as a field.");
                    return parent;
                }
                else
                {
                    if (parent < 0)
                        parent = alloc_reg();
                    parent_is_abc = abc;
                    if (dotted)
                    {
                        lexer_.restore_state(ls);
                        current_ = first;
                        previous_ = before;
                        const int value = parse_precedence(PREC_CALL, parent);
                        if (value != parent)
                            emit_move(parent, value);
                        parent_name = hidden_name('p');
                        state_->emitter.emit_abx(OP_SETGLOBAL, parent,
                                                 find_or_add_global(parent_name.start, parent_name.length), first.line);
                    }
                    else
                    {
                        parent_name = first;
                        if (in_class_ && class_body_field(first) >= 0) /* a class written before it in the same body */
                        {
                            const Token whole = nested_class_name(current_class_.start, current_class_.length, first);
                            if (find_sig_class(whole.start, whole.length))
                                parent_name = whole;
                        }
                        const int value = named_variable(first, parent, kNoAssign);
                        if (value != parent)
                            emit_move(parent, value);
                        if (check(TOK_LBRACKET))
                            skip_brackets();
                    }
                }
            }
            if (!match(TOK_COMMA))
                break;
        }
        if (mixed)
            error("Only an Enum can follow str or int here: class Color(str, Enum).");
        return parent;
    }

    /* The lines that start with '@' over a method; the token after them is the one that starts the def. */
    bool Compiler::method_decorators(MethodDecorators &d)
    {
        while (check(TOK_AT))
        {
            advance();
            const LexerState ls = lexer_.save_state();
            const Token first = current_, before = previous_;
            Token last = current_, owner = current_; /* `@Base.x.setter`: x */
            bool dotted = false;
            if (match(TOK_IDENTIFIER))
                while (match(TOK_DOT))
                {
                    dotted = true;
                    owner = last;
                    last = current_;
                    consume(TOK_IDENTIFIER, "Expected a name after '.'.");
                }
            const int kind = dotted ? 0 : token_is(last, "staticmethod") ? 1 : token_is(last, "classmethod") ? 2 : 0;
            const int property = !dotted ? (token_is(last, "property") ? 1 : 0)
                                 : token_is(last, "setter") ? 2 : token_is(last, "getter") ? 1 : token_is(last, "deleter") ? 3 : 0;
            if (!check(TOK_NEWLINE))
                ; /* `@name(...)`: a value */
            else if (is_marker_decorator(last))
            {
                d.abstract = d.abstract || token_is(last, "abstractmethod");
                advance();
                continue;
            }
            else if (kind || property)
            {
                if ((kind || property) && (d.kind || d.property))
                    error_at(last, "A method takes one of @staticmethod, @classmethod or @property, not two of them.");
                d.kind = kind;
                d.property = property;
                d.property_name = property && dotted ? owner : Token();
                advance();
                continue;
            }
            if (had_error_)
                return false;
            lexer_.restore_state(ls);
            current_ = first;
            previous_ = before;
            if (d.count == (int)(sizeof d.regs / sizeof d.regs[0]))
            {
                error("Too many decorators (max 8).");
                return false;
            }
            const int reg = alloc_reg();
            const int value = expression(reg);
            if (value != reg)
                emit_move(reg, value);
            state_->next_reg = reg + 1;
            d.regs[d.count++] = reg;
            consume(TOK_NEWLINE, "Expected a new line after the decorator.");
            if (had_error_)
                return false;
        }
        if (!check(TOK_DEF) && !check(TOK_ASYNC) && !check(TOK_CLASS))
        {
            error_at_current("Expected 'def' after the decorator.");
            return false;
        }
        return true;
    }

    /* The string a class body begins with, for Cls.__doc__; the body reads past it as past any other string. */
    void Compiler::class_docstring(int class_reg)
    {
        if (!check(TOK_STRING))
            return;
        const int text = alloc_reg();
        state_->emitter.emit_abx(OP_LOADK, text, string_token_constant(current_), current_.line);
        state_->emitter.emit_abc(OP_COLD, class_reg, text, COLD_CLASS_DOC, current_.line);
        free_reg(text);
    }

    /* `area = property(get_area, set_area)` in a class body: what @property and @area.setter do. */
    bool Compiler::property_call(const Token &name, int class_reg)
    {
        const LexerState ls = lexer_.save_state();
        const Token cur = current_, prev = previous_;
        advance(); /* '=' */
        const bool call = check(TOK_IDENTIFIER) && token_is(current_, "property");
        if (call)
            advance();
        if (!call || !match(TOK_LPAREN))
        {
            lexer_.restore_state(ls);
            current_ = cur;
            previous_ = prev;
            return false;
        }
        static const char *const kParts[] = {"fget", "fset", "fdel", "doc"};
        const int text = alloc_reg(), fn = alloc_reg();
        for (int part = 0; !check(TOK_RPAREN) && !had_error_; part++)
        {
            if (next_is_keyword_arg())
            {
                for (part = 0; part < 4 && !token_is(current_, kParts[part]); part++)
                    ;
                advance();
                advance();
            }
            if (part > 3)
            {
                error("property() takes fget, fset, fdel and doc.");
                break;
            }
            if (!match(TOK_NONE))
            {
                const TokenType after = check(TOK_IDENTIFIER) ? peek_token().type : TOK_ERROR;
                if ((after == TOK_COMMA || after == TOK_RPAREN) && class_body_method(current_))
                {
                    /* the method itself: its name read here is a function that looks for it in the instance's class */
                    advance();
                    emit_move(fn, class_reg);
                    state_->emitter.emit_abx(OP_LOADK, text, state_->emitter.add_string_constant(previous_.start, previous_.length),
                                             name.line);
                    state_->emitter.emit_abc(OP_COLD, fn, text, COLD_METHOD, name.line);
                }
                else
                {
                    const int r = expression(fn);
                    if (r != fn)
                        emit_move(fn, r);
                    if (part < 3)
                        state_->emitter.emit_abc(OP_COLD, 0, fn, COLD_FREE_METHOD, name.line); /* a function: self is its first argument */
                }
                char key[300]; /* `del obj.name` looks for a method that no script can write */
                const int len = snprintf(key, sizeof key, part == 2 ? "%.*s.deleter" : "%.*s", name.length, name.start);
                const int ki = state_->emitter.add_string_constant(key, len);
                state_->emitter.emit_abx(OP_LOADK, text, ki, name.line);
                if (part < 2)
                    state_->emitter.emit_abc(OP_COLD, class_reg, text, part ? COLD_PROP_SET : COLD_PROP_GET, name.line);
                else if (part == 2)
                    state_->emitter.emit_abc(OP_SETFIELD, class_reg, name_operand(ki, name.line), fn, name.line);
            }
            if (!match(TOK_COMMA))
                break;
        }
        consume(TOK_RPAREN, "Expected ')' after arguments.");
        free_reg(fn);
        free_reg(text);
        return true;
    }

    /* `__rmul__ = __mul__` in a class body, with a method defined above it: the class has it under both names. */
    bool Compiler::method_alias(const Token &name, int class_reg)
    {
        const LexerState ls = lexer_.save_state();
        const Token cur = current_, prev = previous_;
        if (match(TOK_EQ) && check(TOK_IDENTIFIER) && class_body_method(current_))
        {
            const Token method = current_;
            advance();
            if ((check(TOK_NEWLINE) || check(TOK_SEMICOLON) || check(TOK_EOF) || check(TOK_DEDENT)) &&
                !native_property_of(current_class_.start, current_class_.length, token_string(method)))
            {
                const int value = alloc_reg();
                const int from = alloc_reg();
                emit_move(value, class_reg);
                state_->emitter.emit_abx(OP_LOADK, from, state_->emitter.add_string_constant(method.start, method.length), name.line);
                state_->emitter.emit_abc(OP_COLD, value, from, COLD_METHOD, name.line);
                free_reg(from);
                const int to = name_operand(state_->emitter.add_string_constant(name.start, name.length), name.line);
                state_->emitter.emit_abc(OP_SETFIELD, class_reg, to, value, name.line);
                free_reg(value);
                return true;
            }
        }
        lexer_.restore_state(ls);
        current_ = cur;
        previous_ = prev;
        return false;
    }

    /* `LEFT, RIGHT = range(2)` and `a = b = 0` in a class body: one value for several fields. */
    bool Compiler::several_fields(const Token &first)
    {
        static const int kMaxNames = 64;
        Token names[kMaxNames];
        names[0] = first;
        int count = 1;
        const bool unpack = check(TOK_COMMA);
        if (unpack)
        {
            while (match(TOK_COMMA) && !check(TOK_EQ))
            {
                consume(TOK_IDENTIFIER, "Expected a name.");
                if (had_error_ || count == kMaxNames)
                {
                    error("Too many names before '='.");
                    return true;
                }
                names[count++] = previous_;
            }
            consume(TOK_EQ, "Expected '=' after the names.");
        }
        else
        {
            const auto another = [this]() {
                const LexerState ls = lexer_.save_state();
                const bool named = check(TOK_EQ) && lexer_.next_token().type == TOK_IDENTIFIER && lexer_.next_token().type == TOK_EQ;
                lexer_.restore_state(ls);
                return named;
            };
            if (!another())
                return false;
            while (another() && count < kMaxNames)
            {
                advance();
                advance();
                names[count++] = previous_;
            }
            consume(TOK_EQ, "Expected '=' after the names.");
        }
        const int value = alloc_reg();
        const int r = tuple_expression(value);
        if (r != value)
            emit_move(value, r);
        const int base = unpack ? unpack_to_temps(value, count) : value;
        for (int i = 0; i < count; i++)
        {
            if (class_has_method(names[i]))
                error_field_hides_method(names[i]);
            const int field = add_class_field(token_string(names[i]));
            if (field < 0 || class_field_default_count_ >= kMaxClassFields)
            {
                error("Too many fields in class body.");
                break;
            }
            ClassFieldDefault &def = class_field_defaults_[class_field_default_count_++];
            def.field_index = field;
            def.const_index = -1;
            def.reg = unpack ? base + i : value;
        }
        return true;
    }

    void Compiler::end_class_item()
    {
        if (!match(TOK_SEMICOLON))
            end_statement();
    }

    /* The name a class written in the body of another has among the globals: `List.Node`, which no script can write or
    ** hide. scan_signatures() records its methods under the same one. */
    Token Compiler::nested_class_name(const char *owner, int owner_len, const Token &name)
    {
        ct::String text;
        text.append(owner, (size_t)owner_len);
        text += ".";
        text.append(name.start, (size_t)name.length);
        Token whole = name;
        whole.start = intern_string(gc_, text.c_str(), (int)text.size(), hash_string(text.c_str(), (int)text.size()))->chars;
        whole.length = (int)text.size();
        return whole;
    }

    /* `class Node:` in a class body: a class like any other, then the value of the field `Node`. */
    void Compiler::nested_class(const MethodDecorators &deco)
    {
        advance();
        const Token name = current_;
        const Token whole = nested_class_name(current_class_.start, current_class_.length, name);
        const int value = alloc_reg();
        class_declaration(&whole);
        if (had_error_)
            return;
        const int gidx = find_or_add_global(whole.start, whole.length);
        state_->emitter.emit_abx(OP_GETGLOBAL, value, gidx, name.line);
        if (deco.count > 0)
        {
            call_decorators(deco.regs, deco.count, value, name.line);
            state_->emitter.emit_abx(OP_SETGLOBAL, value, gidx, name.line);
        }
        if (class_has_method(name))
            error_field_hides_method(name);
        const int field = add_class_field(token_string(name));
        if (field < 0 || class_field_default_count_ >= kMaxClassFields)
        {
            error("Too many fields in class body.");
            return;
        }
        ClassFieldDefault &def = class_field_defaults_[class_field_default_count_++];
        def.field_index = field;
        def.const_index = -1;
        def.reg = value;
        state_->next_reg = def.reg + 1;
    }

    void Compiler::class_declaration(const Token *nested)
    {
        if (function_nesting_too_deep())
            return;
        consume(TOK_IDENTIFIER, "Expected class name.");
        const Token own_name = previous_;
        Token name = nested ? *nested : own_name;

        char name_buf[256];
        int len = name.length < 255 ? name.length : 255;
        memcpy(name_buf, name.start, len);
        name_buf[len] = '\0';

        /* Create the class object */
        int gidx = find_or_add_global(name.start, name.length);
        int class_reg = alloc_reg();

        /* Check for parent class: class Child(Parent): */
        int parent_reg = -1, keywords_reg = -1;
        Token parent_name_tok;
        parent_name_tok.type = TOK_EOF;
        if (check(TOK_LBRACKET))
            skip_brackets(); /* class Stack[T] */
        if (match(TOK_LPAREN))
        {
            parent_reg = class_parent(parent_name_tok, keywords_reg);
            consume(TOK_RPAREN, "Expected ')' after parent class.");
        }
        const ClassTables around(*this); /* the parent can be a name of the class body around this one */

        /* Initialise field index table: inherit from parent or start fresh */
        const bool prev_layout_open = class_layout_open_;
        ObjClass *const prev_vm_root = class_vm_root_;
        class_layout_open_ = false;
        class_vm_root_ = nullptr;
        if (parent_reg < 0)
            class_field_count_ = 0;
        else if (!inherit_class_fields(parent_name_tok)) /* copies parent fields + count */
        {
            class_field_count_ = 0;
            class_layout_open_ = true;
        }

        /* The values are this class body's own - a subclass inherits the
        ** parent's field NAMES above, and the parent's values come with the
        ** parent class at runtime. */
        const int prev_field_default_count = class_field_default_count_;
        class_field_default_count_ = 0;

        ObjString *class_name = token_string(own_name);
        int name_ki = state_->emitter.add_constant(val_obj((Obj *)class_name));
        int c_operand = (parent_reg >= 0) ? parent_reg : 255;
        const int name_operand_b = name_operand(name_ki, name.line);
        state_->emitter.emit_abc(OP_NEWCLASS, class_reg, name_operand_b, c_operand, name.line);

        if (parent_reg >= 0)
            free_reg(parent_reg);

        /* Store as global immediately (so methods can reference the class) */
        state_->emitter.emit_abx(OP_SETGLOBAL, class_reg, gidx, name.line);

        /* Save & set class context for super() resolution */
        bool prev_in_class = in_class_;
        bool prev_has_parent = class_has_parent_;
        Token prev_class = current_class_;
        Token prev_parent = current_class_parent_;
        CompilerState *const prev_body_state = class_body_state_;
        const int prev_body_reg = class_body_reg_;
        const char *const prev_body_done = class_body_done_;
        const char *const prev_body_from = class_body_from_;
        const bool prev_names_hidden = class_names_hidden_;
        class_body_state_ = state_;
        class_body_reg_ = class_reg;
        class_body_done_ = own_name.start;
        class_body_from_ = own_name.start;
        class_names_hidden_ = false;
        in_class_ = true;
        current_class_ = name;
        class_has_parent_ = (parent_reg >= 0);
        if (class_has_parent_) current_class_parent_ = parent_name_tok;

        /* Parse colon + block of methods */
        consume(TOK_COLON, "Expected ':' after class name.");
        /* `class Empty: pass` (or a docstring) on one line has no body block. */
        class_docstring(class_reg);
        const bool one_line = match(TOK_PASS) || match(TOK_STRING) || match(TOK_ELLIPSIS);
        const bool inline_body = !one_line && check(TOK_IDENTIFIER); /* class Empty(Base): code = 5 */
        if (one_line)
        {
            if (!check(TOK_SEMICOLON))
                end_statement();
        }
        else if (!inline_body)
        {
            consume(TOK_NEWLINE, "Expected newline after ':'.");
            consume(TOK_INDENT, "Expected indented class body.");
            class_docstring(class_reg);
        }

        while (!one_line && !check(TOK_DEDENT) && !check(TOK_EOF))
        {
            if (inline_body && (previous_.type == TOK_NEWLINE || match(TOK_NEWLINE)))
                break;
            /* Skip blank lines */
            while (match(TOK_NEWLINE)) {}
            if (check(TOK_DEDENT)) break;

            MethodDecorators deco;
            const int deco_top = state_->next_reg;
            if (check(TOK_AT) && !method_decorators(deco))
            {
                if (abort_parse_)
                    break;
                while (!check(TOK_NEWLINE) && !check(TOK_DEDENT) && !check(TOK_EOF))
                    advance();
                match(TOK_NEWLINE);
                continue;
            }
            const bool is_async = match(TOK_ASYNC);
            if (match(TOK_DEF))
            {
                /* Method definition */
                /* __new__ is static and __init_subclass__ a class method, written or not; so is the one enum calls */
                const int method_kind = token_is(current_, "__new__") || token_is(current_, "_generate_next_value_") ? 1 : token_is(current_, "__init_subclass__") || token_is(current_, "__class_getitem__") ? 2 : deco.kind;
                /* A decorator gets a function it can call as any other: the receiver is its first parameter, and nothing
                ** promises that it is an instance of the class. */
                const bool wrapped = deco.count > 0;
                const bool no_receiver = wrapped && method_kind == 1;
                if (!match(TOK_UNDERSCORE))
                    consume(TOK_IDENTIFIER, "Expected method name.");
                Token method_name = previous_;
                method_name.type = TOK_IDENTIFIER;
                if (deco.property_name.length > 0 && !identifiers_equal(deco.property_name, method_name))
                    error_at(method_name, "The setter or deleter of a property has the name of the property.");
                if (method_kind != 0 && method_kind == deco.kind && !token_is(method_name, "__new__") &&
                    !token_is(method_name, "__init_subclass__") && !token_is(method_name, "__class_getitem__") && method_name.length > 4 && memcmp(method_name.start, "__", 2) == 0 &&
                    memcmp(method_name.start + method_name.length - 2, "__", 2) == 0)
                    error_at(method_name, "A special method (__name__) cannot be a @staticmethod or @classmethod.");
                if (!class_layout_open_ && lookup_class_field(token_string(method_name)) >= 0)
                {
                    if (deco.property)
                        error_at(method_name, "The parent class has an attribute of this name: a property cannot take its "
                                              "place, its value would be found first.");
                    else if (!native_property_of(current_class_.start, current_class_.length, token_string(method_name)))
                        error_field_hides_method(method_name);
                }
                {
                    /* Hooks the VM never calls: defining one would change nothing, silently. */
                    static const struct { const char *name, *why; } kIgnored[] = {
                        {"__ne__", "zenpy computes '!=' as 'not __eq__'; define __eq__ only"},
                        {"__setattr__", "zenpy stores attributes directly; use a method to set them"},
                        {"__getattribute__", "zenpy reads attributes directly; use a method"},
                        {"__delattr__", "zenpy deletes attributes directly; use a method"},
                        {"__get__", "zenpy has no descriptors; use @property"},
                        {"__set__", "zenpy has no descriptors; use @property"},
                        {"__set_name__", "zenpy has no descriptors; use @property"}};
                    for (const auto &ig : kIgnored)
                    {
                        const size_t n = strlen(ig.name);
                        if ((size_t)method_name.length == n && memcmp(method_name.start, ig.name, n) == 0)
                        {
                            if (&ig == kIgnored && ne_is_not_eq())
                                break; /* `return not self == other`: what != does */
                            char msg[256];
                            snprintf(msg, sizeof msg, "%s is not supported: %s.", ig.name, ig.why);
                            error_at(method_name, msg);
                            break;
                        }
                    }
                }

                const bool is_init = method_name.length == 8 && memcmp(method_name.start, "__init__", 8) == 0;
                if (is_init && (wrapped || deco.property))
                    error_at(method_name, "__init__ takes no decorator in zenpy.");

                /* Generic parameters are hidden leading method arguments,
                ** after the implicit `self` receiver. */
                static const int kMaxGenericParams = 32;
                Token generic_params[kMaxGenericParams];
                int generic_count = 0;
                if (match(TOK_LT))
                {
                    do
                    {
                        consume(TOK_IDENTIFIER, "Expected generic parameter name.");
                        if (generic_count >= kMaxGenericParams)
                            error("Too many generic parameters.");
                        else
                            generic_params[generic_count++] = previous_;
                    } while (match(TOK_COMMA));
                    consume(TOK_GT, "Expected '>' after generic parameters.");
                }
                else if (check(TOK_LBRACKET))
                    skip_brackets();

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
                fn_state.is_method = !no_receiver;
                fn_state.receiver_not_self = method_kind != 0 || wrapped;
                fn_state.is_init = is_init;
                fn_state.is_generator = is_async;
                fn_state.global_count = 0;

                char fn_name[512];
                int method_len = method_name.length < 255 ? method_name.length : 255;
                snprintf(fn_name, sizeof(fn_name), "%s.%.*s", name_buf, method_len, method_name.start);

                fn_state.emitter.begin(fn_name, 0, current_file_);
                const char *saved_fn_name = current_fn_name_;
                current_fn_name_ = fn_name;
                fn_state.fn_name = fn_name;
                fn_state.start_line = method_name.line;

                const OtherFunction other(*this);
                CompilerState *enclosing = state_;
                state_ = &fn_state;

                begin_scope();

                /* self is always the first parameter (register 0) */
                Token self_tok;
                self_tok.type = TOK_SELF;
                self_tok.start = "self";
                self_tok.length = 4;
                self_tok.line = method_name.line;
                if (!no_receiver)
                    add_local(self_tok);

                /* Parameters */
                const bool self_was_name = lexer_.self_is_name;
                lexer_.self_is_name = true;
                const LexerState signature = lexer_.save_state();
                const Token signature_open = current_;
                consume(TOK_LPAREN, "Expected '(' after method name.");
                /* Type params counted separately — see fun_declaration. */
                for (int gi = 0; gi < generic_count; gi++)
                    add_local(generic_params[gi]);
                if (no_receiver)
                    ;
                else if (method_kind == 1)
                {
                    /* @staticmethod: R0 still takes the receiver (obj.m(x) is the plain method call), under a name
                    ** no code can write; every written parameter is a parameter. */
                    state_->locals[0].name.start = "$static";
                    state_->locals[0].name.length = 7;
                    state_->locals[0].name.type = TOK_IDENTIFIER;
                }
                /* Skip 'self' if user wrote it explicitly as first param */
                else if (token_is(current_, "self"))
                {
                    lexer_.self_is_name = false;
                    advance();
                    if (match(TOK_COLON))
                        skip_return_type();
                    match(TOK_COMMA); /* consume trailing comma if present */
                }
                else if (check(TOK_IDENTIFIER))
                {
                    /* The first parameter is the receiver whatever it is called (`def __init__(s)`, `cls`,
                    ** `this`), as in Python: register 0 takes its name, so `s.x = 1` is `self.x = 1`. */
                    advance();
                    state_->locals[0].name = previous_;
                    if (match(TOK_COLON))
                        skip_return_type();
                    if (check(TOK_EQ))
                        error("The first parameter of a method is the receiver and takes no default.");
                    match(TOK_COMMA);
                }
                ParamList params;
                parameter_list(params);
                consume(TOK_RPAREN, "Expected ')' after parameters.");

                /* Return type annotation: accepted and skipped, exactly as
                ** on a free def. (`-> Self` is read by the signature
                ** pre-scan, not here.) */
                if (match(TOK_ARROW))
                    skip_return_type();

                emit_parameters(params, previous_.line);
                find_unsure_reads();
                declare_walrus_locals();
                declare_late_locals();
                if (method_kind == 2 && !wrapped)
                {
                    /* @classmethod called on an instance (obj.m(), self.m()): R0 becomes its class. Cls.m() and
                    ** super().m() already pass a class, which __cls_of__ hands back. */
                    const int helper = find_or_add_global("__cls_of__", 10);
                    const int fn_r = alloc_reg();
                    const int arg_r = alloc_reg();
                    state_->emitter.emit_abx(OP_GETGLOBAL, fn_r, helper, method_name.line);
                    emit_move(arg_r, 0);
                    state_->emitter.emit_abc(OP_CALL, fn_r, 1, 1, method_name.line);
                    emit_move(0, fn_r);
                    free_reg(arg_r);
                    free_reg(fn_r);
                }

                /* Body */
                state_->reads_doc = true;
                colon_block();

                /* Implicit return None (or self for __init__) */
                if (is_init)
                {
                    state_->emitter.emit_abc(OP_RETURN, 0, 1, 0, previous_.line);
                }
                else
                {
                    state_->emitter.emit_abc(OP_RETURNNIL, 0, 1, 0, previous_.line);
                }

                check_operands();

                ObjFunc *fn = state_->emitter.end(state_->max_reg);
                fn->is_generator = state_->is_generator;
                fn->calls_super_init = state_->calls_super_init;
                fn->doc = state_->doc;
                fn->generic_arity = generic_count;
                const Token receiver = state_->locals[0].name;
                store_parameters(fn, params, wrapped && !no_receiver ? &receiver : nullptr);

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
                lexer_.self_is_name = self_was_name;
                current_fn_name_ = saved_fn_name;

                /* Store method on class: emit closure, then set on class */
                int ki = state_->emitter.add_constant(val_obj((Obj *)fn));
                const int method_reg = alloc_reg();
                state_->emitter.emit_abx(OP_CLOSURE, method_reg, ki, method_name.line);
                close_defaults(params);
                store_annotations(method_reg, signature, signature_open);
                if (wrapped)
                {
                    call_decorators(deco.regs, deco.count, method_reg, method_name.line);
                    state_->emitter.emit_abc(OP_COLD, 0, method_reg,
                                             method_kind == 1   ? COLD_FREE_STATIC
                                             : method_kind == 2 ? COLD_FREE_CLASSMETHOD
                                                                : COLD_FREE_METHOD,
                                             method_name.line);
                }
                if (deco.abstract)
                    state_->emitter.emit_abc(OP_COLD, method_reg, 0, COLD_ABSTRACT, method_name.line);
                if (deco.property == 3)
                {
                    /* `del obj.name` looks for a method of this name, which no script can write */
                    char hidden[300];
                    const int len = snprintf(hidden, sizeof(hidden), "%.*s.deleter", method_len, method_name.start);
                    const int hidden_ki = state_->emitter.add_string_constant(hidden, len);
                    state_->emitter.emit_abc(OP_SETFIELD, class_reg, name_operand(hidden_ki, method_name.line), method_reg,
                                             method_name.line);
                    release_regs_to(deco_top);
                    class_body_done_ = previous_.start;
                    end_class_item();
                    continue;
                }
                if (deco.property)
                {
                    const int prop_name = alloc_reg();
                    const int prop_fn = alloc_reg();
                    state_->emitter.emit_abx(OP_LOADK, prop_name,
                                             state_->emitter.add_string_constant(method_name.start, method_name.length),
                                             method_name.line);
                    emit_move(prop_fn, method_reg);
                    state_->emitter.emit_abc(OP_COLD, class_reg, prop_name,
                                             deco.property == 2 ? COLD_PROP_SET : COLD_PROP_GET, method_name.line);
                    release_regs_to(deco_top);
                    class_body_done_ = previous_.start;
                    end_class_item();
                    continue;
                }

                /* OP_SETFIELD: class_reg.method_name = method_reg */
                int mname_ki = state_->emitter.add_string_constant(
                    method_name.start, method_name.length);
                const int method_operand = name_operand(mname_ki, method_name.line);
                state_->emitter.emit_abc(OP_SETFIELD, class_reg, method_operand, method_reg,
                                         method_name.line);
                if (method_kind != 0 && !wrapped)
                {
                    /* __method_kind__(method, kind): marks the function, so Cls.m(...) passes the class in R0. */
                    const int helper = find_or_add_global("__method_kind__", 15);
                    const int fn_r = alloc_reg();
                    const int m_r = alloc_reg();
                    const int k_r = alloc_reg();
                    state_->emitter.emit_abx(OP_GETGLOBAL, fn_r, helper, method_name.line);
                    emit_move(m_r, method_reg);
                    state_->emitter.emit_asbx(OP_LOADI, k_r, method_kind, method_name.line);
                    state_->emitter.emit_abc(OP_CALL, fn_r, 2, 1, method_name.line);
                    free_reg(k_r);
                    free_reg(m_r);
                    free_reg(fn_r);
                }
                release_regs_to(deco_top);
                class_body_done_ = previous_.start;

                end_class_item();
            }
            else if (match(TOK_PASS) || match(TOK_STRING) || match(TOK_ELLIPSIS))
            {
                /* `pass`, `...` or a docstring: nothing to compile. */
                end_class_item();
            }
            else if (check(TOK_IDENTIFIER))
            {
                /* Field declaration: "name = <literal>". Declaring a value on
                ** the class means an instance starts with it, so a script
                ** does not have to write a constructor just to give a field
                ** a starting value. Only literals: the class body is not a
                ** place to run code. */
                advance();
                Token field_name = previous_;
                if (check(TOK_EQ) && (property_call(field_name, class_reg) || method_alias(field_name, class_reg)))
                {
                    end_class_item();
                    continue;
                }
                if (several_fields(field_name))
                {
                    if (abort_parse_)
                        break;
                    end_class_item();
                    continue;
                }
                if (class_has_method(field_name) &&
                    !native_property_of(current_class_.start, current_class_.length, token_string(field_name)))
                    error_field_hides_method(field_name);

                /* `name: Class`, `name: Class?`, `name: Class | None`, each
                ** with an optional `= literal`. A class annotation is the
                ** explicit form of what note_field_class() infers from
                ** constructors: `self.left.check()` dispatches through the
                ** vtable and `self.left.item` uses the checked index. Still
                ** only a hint — a wrong one costs speed, never behaviour. */
                bool has_field_class = false;
                Token field_class_tok;
                if (match(TOK_COLON))
                {
                    if (!check(TOK_IDENTIFIER))
                        skip_return_type();
                    else
                    {
                        advance();
                        field_class_tok = previous_;
                        has_field_class = !check(TOK_DOT) && !check(TOK_LBRACKET);
                        while (match(TOK_DOT)) consume(TOK_IDENTIFIER, "Expected type name.");
                        if (skip_nullable_suffix())
                            has_field_class = false;
                        if (match(TOK_LBRACKET))
                        {
                            int depth = 1;
                            while (depth > 0 && !check(TOK_EOF))
                            {
                                if (match(TOK_LBRACKET)) depth++;
                                else if (match(TOK_RBRACKET)) depth--;
                                else advance();
                            }
                            skip_nullable_suffix();
                        }
                        has_field_class = has_field_class && (check(TOK_EQ) || check(TOK_NEWLINE) || check(TOK_SEMICOLON));
                        skip_annotation_rest();
                    }
                }

                int literal_ki = -1;
                int value_reg = -1;
                bool has_default = false;
                if (match(TOK_EQ))
                {
                    const LexerState before = lexer_.save_state();
                    const Token before_cur = current_, before_prev = previous_;
                    bool literal = class_field_literal(literal_ki);
                    if (literal && !check(TOK_NEWLINE) && !check(TOK_DEDENT) && !check(TOK_EOF) &&
                        !check(TOK_SEMICOLON))
                    {
                        lexer_.restore_state(before);
                        current_ = before_cur;
                        previous_ = before_prev;
                        literal = false;
                    }
                    else if (!literal && (previous_.start != before_prev.start || current_.start != before_cur.start))
                    {
                        lexer_.restore_state(before);
                        current_ = before_cur;
                        previous_ = before_prev;
                    }
                    if (!literal && check(TOK_IDENTIFIER) && class_has_method(current_) &&
                        peek_token().type != TOK_LPAREN && /* a call keeps its result, not the method */
                        (class_body_method(current_) || find_global_slot(current_.start, current_.length) < 0))
                    {
                        /* `surface = area`: say what is wrong. A global of that name is what Python reads for a method
                        ** that is inherited or comes further down, so that case is left alone. */
                        char msg[400];
                        snprintf(msg, sizeof msg,
                                 "'%.*s = %.*s' is not supported: a class variable cannot hold a method; define "
                                 "'def %.*s(self, ...)' that returns self.%.*s(...)",
                                 field_name.length < 80 ? field_name.length : 80, field_name.start,
                                 current_.length < 80 ? current_.length : 80, current_.start,
                                 field_name.length < 80 ? field_name.length : 80, field_name.start,
                                 current_.length < 80 ? current_.length : 80, current_.start);
                        error_at_current(msg);
                    }
                    if (!literal)
                    {
                        value_reg = alloc_reg();
                        const int r = tuple_expression(value_reg);
                        if (r != value_reg)
                            state_->emitter.emit_abc(OP_MOVE, value_reg, r, 0, previous_.line);
                        if (had_error_)
                        {
                            while (!check(TOK_NEWLINE) && !check(TOK_DEDENT) && !check(TOK_EOF))
                                advance();
                            match(TOK_NEWLINE);
                            continue;
                        }
                    }
                    has_default = true;
                }
                else if (!has_field_class && !check(TOK_NEWLINE) && !check(TOK_DEDENT))
                {
                    error("Expected '=' after field name in class body.");
                    while (!check(TOK_NEWLINE) && !check(TOK_DEDENT) && !check(TOK_EOF))
                        advance();
                    match(TOK_NEWLINE);
                    continue;
                }

                const int field_idx = add_class_field(token_string(field_name));
                if (field_idx < 0)
                    error("Too many fields in class body.");
                else
                {
                    if (has_default && class_field_default_count_ < kMaxClassFields)
                    {
                        class_field_defaults_[class_field_default_count_].field_index = field_idx;
                        class_field_defaults_[class_field_default_count_].const_index = literal_ki;
                        class_field_defaults_[class_field_default_count_].reg = value_reg;
                        class_field_default_count_++;
                        value_reg = -1;
                    }
                    if (value_reg >= 0)
                    {
                        free_reg(value_reg);
                        value_reg = -1;
                    }
                    if (has_field_class)
                    {
                        class_field_class_[field_idx] = field_class_tok;
                        class_field_class_state_[field_idx] = 3; /* annotated: fixed */
                    }
                }

                end_class_item();
            }
            else if (check(TOK_CLASS))
            {
                if (deco.kind || deco.property || deco.abstract)
                    error_at_current("Expected 'def' after the decorator.");
                nested_class(deco);
                class_body_done_ = previous_.start;
            }
            else
            {
                error_at_current("A class body has names with a value, methods and classes here, no other statement.");
                advance();
            }
        }

        if (!one_line && !inline_body)
            consume(TOK_DEDENT, "Expected end of class body.");

        if (class_layout_open_)
        {
            /* The parent's slots are not known here: the class takes them when it is made, then each class
            ** variable the parent's slot of its name, or a new one. */
            const int helper = find_or_add_global("__class_open__", 14);
            for (int di = -1; di < class_field_default_count_; di++)
            {
                const int fn = alloc_reg();
                const int cls = alloc_reg();
                state_->emitter.emit_abx(OP_GETGLOBAL, fn, helper, previous_.line);
                emit_move(cls, class_reg);
                int nargs = 1;
                if (di >= 0)
                {
                    const ClassFieldDefault &def = class_field_defaults_[di];
                    const ObjString *field = class_field_table_[def.field_index];
                    const int name_ki = state_->emitter.add_string_constant(field->chars, field->length);
                    const int name = alloc_reg();
                    const int value = alloc_reg();
                    state_->emitter.emit_abx(OP_LOADK, name, name_ki, previous_.line);
                    if (def.reg >= 0)
                        emit_move(value, def.reg);
                    else
                        state_->emitter.emit_abx(OP_LOADK, value, def.const_index, previous_.line);
                    nargs = 3;
                }
                state_->emitter.emit_abc(OP_CALL, fn, nargs, 1, previous_.line);
                for (int r = fn + nargs; r >= fn; r--)
                    free_reg(r);
            }
        }

        /* Emit OP_CLASSFIELD for each field — pre-registers names in klass at creation time.
        ** This makes SETFIELD_IDX safe (only needs to grow inst->fields, not klass). */
        for (int fi = 0; fi < class_field_count_ && !class_layout_open_; fi++)
        {
            if (!class_field_table_[fi])
                continue;
            int name_ki = state_->emitter.add_string_constant(
                class_field_table_[fi]->chars, class_field_table_[fi]->length);
            if (fi > 255) continue;
            if (name_ki <= 255)
                state_->emitter.emit_abc(OP_CLASSFIELD, class_reg, fi, name_ki, previous_.line);
            else
            {
                // A big script runs past constant 255: the name goes through a register.
                const int tmp = alloc_reg();
                state_->emitter.emit_abx(OP_LOADK, tmp, name_ki, previous_.line);
                state_->emitter.emit_abc(OP_CLASSFIELD_R, class_reg, fi, tmp, previous_.line);
                free_reg(tmp);
            }
        }

        /* Then the values the class body gave them, after every name is
        ** registered so the field index is already valid at runtime. */
        for (int di = 0; di < class_field_default_count_ && !class_layout_open_; di++)
        {
            const ClassFieldDefault &def = class_field_defaults_[di];
            if (def.field_index > 255) continue;
            if (def.reg >= 0)
                state_->emitter.emit_abc(OP_CLASSFIELDDEF_R, class_reg, def.field_index, def.reg, previous_.line);
            else if (def.const_index <= 255)
                state_->emitter.emit_abc(OP_CLASSFIELDDEF, class_reg, def.field_index,
                                         def.const_index, previous_.line);
            else
            {
                const int tmp = alloc_reg();
                state_->emitter.emit_abx(OP_LOADK, tmp, def.const_index, previous_.line);
                state_->emitter.emit_abc(OP_CLASSFIELDDEF_R, class_reg, def.field_index, tmp,
                                         previous_.line);
                free_reg(tmp);
            }
        }
        for (int di = 0; di < class_field_default_count_; di++)
        {
            const ObjString *field = class_field_table_[class_field_defaults_[di].field_index];
            if (!written_through_class(field->chars, field->length))
                continue;
            const int text = alloc_reg();
            state_->emitter.emit_abx(OP_LOADK, text, state_->emitter.add_string_constant(field->chars, field->length),
                                     previous_.line);
            state_->emitter.emit_abc(OP_COLD, class_reg, text, COLD_CLASS_SHARE, previous_.line);
            free_reg(text);
        }
        for (int di = class_field_default_count_ - 1; di >= prev_field_default_count; di--)
            if (class_field_defaults_[di].reg >= 0)
                free_reg(class_field_defaults_[di].reg);
        release_regs_to((keywords_reg >= 0 ? keywords_reg : class_reg) + 1); /* what several fields were unpacked from */
        class_field_default_count_ = prev_field_default_count;

        /* Flatten the parent's vtable into this class's now-complete vtable
        ** (every OP_SETFIELD from the body above may have grown it): makes
        ** an inherited, non-overridden method resolve in O(1) at every call
        ** site instead of walking ->parent every time. Only classes with a
        ** parent need this — a root class's vtable already IS its own. */
        if (class_has_parent_)
            state_->emitter.emit_abc(OP_CLASSFLATTEN, class_reg, 0, 0, previous_.line);

        /* Game-facing classes are closed after their declaration. This
        ** prevents runtime method replacement from invalidating the static
        ** assumptions used by OP_INVOKE_VT. */
        state_->emitter.emit_abc(OP_CLASSSEAL, class_reg, keywords_reg >= 0 ? keywords_reg : 0, keywords_reg >= 0, name.line);

        release_regs_to(class_reg);

        /* Save the completed class field table for potential subclasses */
        save_class_fields(name);

        /* Restore previous class context */
        class_body_state_ = prev_body_state;
        class_body_reg_ = prev_body_reg;
        class_body_done_ = prev_body_done;
        class_body_from_ = prev_body_from;
        class_names_hidden_ = prev_names_hidden;
        class_layout_open_ = prev_layout_open;
        class_vm_root_ = prev_vm_root;
        in_class_ = prev_in_class;
        class_has_parent_ = prev_has_parent;
        current_class_ = prev_class;
        current_class_parent_ = prev_parent;
    }

    /* =========================================================
    ** struct declaration
    **
    ** struct Name { field1, field2, field3 }
    **
    ** Creates an ObjStructDef registered as a global.
    ** Instances are created by calling Name(arg1, arg2, arg3).
    ** ========================================================= */

    void Compiler::struct_declaration()
    {
        consume(TOK_IDENTIFIER, "Expected struct name.");
        Token name_tok = previous_;

        char name_buf[128];
        int nlen = name_tok.length < 127 ? name_tok.length : 127;
        memcpy(name_buf, name_tok.start, nlen);
        name_buf[nlen] = '\0';

        consume(TOK_LBRACE, "Expected '{' before struct body.");

        /* Collect field names */
        char fields[64][64];
        int field_count = 0;

        while (!check(TOK_RBRACE) && !check(TOK_EOF))
        {
            consume(TOK_IDENTIFIER, "Expected field name.");
            int flen = previous_.length < 63 ? previous_.length : 63;
            memcpy(fields[field_count], previous_.start, flen);
            fields[field_count][flen] = '\0';
            field_count++;

            if (!match(TOK_COMMA))
                break;
        }

        consume(TOK_RBRACE, "Expected '}' after struct body.");

        /* Create the struct def in the VM (registers as global) */
        VM::StructBuilder builder = vm_->def_struct(name_buf);
        for (int i = 0; i < field_count; i++)
            builder.field(fields[i]);
        builder.end();
    }

    /* =========================================================
    ** enum declaration
    **
    ** enum State { Idle, Running, Paused }
    ** enum Keys { Space = 32, Enter = 13 }
    **
    ** Creates an ObjMap registered as a global with is_module=true
    ** so dot access works: State.Idle, State.Running, etc.
    ** Values auto-increment from 0 unless explicitly assigned.
    ** ========================================================= */

    void Compiler::enum_declaration()
    {
        consume(TOK_IDENTIFIER, "Expected enum name.");
        Token name_tok = previous_;

        consume(TOK_LBRACE, "Expected '{' before enum body.");

        ObjMap *emap = new_map(gc_);
        emap->is_module = true; /* so dot access bypasses built-in map methods */

        int64_t next_val = 0;

        while (!check(TOK_RBRACE) && !check(TOK_EOF))
        {
            consume(TOK_IDENTIFIER, "Expected enum member name.");
            Token member = previous_;

            int64_t val = next_val;
            if (match(TOK_EQ))
            {
                /* Explicit value: must be an integer literal */
                bool negate = false;
                if (match(TOK_MINUS)) negate = true;
                consume(TOK_INT, "Expected integer value for enum member.");
                const char *s = previous_.start;
                int slen = previous_.length;
                val = 0;
                for (int i = 0; i < slen; i++)
                    val = val * 10 + (s[i] - '0');
                if (negate) val = -val;
            }

            ObjString *key = intern_string(gc_, member.start, member.length,
                                           hash_string(member.start, member.length));
            map_set(gc_, emap, val_obj((Obj *)key), val_int(val));
            next_val = val + 1;

            if (!match(TOK_COMMA))
                break;
        }

        consume(TOK_RBRACE, "Expected '}' after enum body.");

        vm_->set_global(require_global_slot(name_tok.start, name_tok.length), val_obj((Obj *)emap));
    }

    /* =========================================================
    ** const NAME = expr
    **
    ** Declares a variable and marks it read-only at compile-time.
    ** Works for both local and global scope.
    ** ========================================================= */

    void Compiler::const_declaration()
    {
        consume(TOK_IDENTIFIER, "Expected constant name after 'const'.");
        Token name_tok = previous_;

        consume(TOK_EQ, "Expected '=' after constant name.");

        if (state_->parent != nullptr && !is_declared_global(name_tok))
        {
            /* Local const */
            int reg = add_function_local(name_tok);
            if (reg < 0)
                return;
            const int local = state_->local_count - 1;
            state_->locals[local].is_const = true;
            int val = expression(reg);
            if (val != reg) emit_move(reg, val);
            start_local(local);
        }
        else
        {
            /* Global const — just define as global (no runtime enforcement) */
            int gidx = find_or_add_global(name_tok.start, name_tok.length);
            int reg = alloc_reg();
            int val = expression(reg);
            if (val != reg) emit_move(reg, val);
            state_->emitter.emit_abx(OP_SETGLOBAL, reg, gidx, name_tok.line);
            free_reg(reg);
        }
    }

    /* =========================================================
    ** import <module>
    **
    ** import math          — loads module ObjMap into global "math"
    ** ========================================================= */

    bool Compiler::match_as()
    {
        if (!check(TOK_IDENTIFIER) || current_.length != 2 || memcmp(current_.start, "as", 2) != 0)
            return false;
        advance();
        return true;
    }

    /* A native module wins over a file of its name, which would be ignored without a word: refuse the import and say
    ** which file to rename. Looked for beside the importing file, when it is compiled: no cost when it runs. */
    void Compiler::refuse_shadowed_module(const char *name)
    {
        if (!vm_->find_lib(name) || !current_file_ || current_file_[0] == '<')
            return;
        const char *slash = strrchr(current_file_, '/');
        const int dir = slash ? (int)(slash - current_file_) + 1 : 0;
        char file[1024];
        const int n = snprintf(file, sizeof(file), "%.*s%s.py", dir, current_file_, name);
        const ZenCallbacks &cb = vm_->callbacks();
        if (n < 0 || n >= (int)sizeof(file) || !cb.io.exists(file, cb.userdata))
            return;
        char text[1200];
        snprintf(text, sizeof(text), "'%s' is a native module, so the file '%s' would be ignored: rename the file.", name, file);
        error(text);
    }

    /* R[reg] = the module `path`.  `os.path` is a part of the os module, not a module of its own:
    ** it is read from the os map. */
    void Compiler::emit_import(int reg, const char *path, int len, int line)
    {
        const bool os_path = len == 7 && memcmp(path, "os.path", 7) == 0;
        const bool abc = len == 15 && memcmp(path, "collections.abc", 15) == 0; /* the module typing has them all */
        const char *name = os_path ? "os" : abc ? "typing" : path;
        const int name_len = os_path ? 2 : abc ? 6 : len;
        refuse_shadowed_module(name);
        ObjString *mod_str = intern_string(gc_, name, name_len, hash_string(name, name_len));
        state_->emitter.emit_abx(OP_IMPORT, reg, state_->emitter.add_constant(val_obj((Obj *)mod_str)), line);
        if (os_path)
        {
            ObjString *field = intern_string(gc_, "path", 4, hash_string("path", 4));
            const int fki = state_->emitter.add_constant(val_obj((Obj *)field));
            state_->emitter.emit_abc(OP_GETFIELD, reg, reg, name_operand(fki, line), line);
        }
    }

    void Compiler::import_statement()
    {
        do
        {
            if (!match(TOK_IDENTIFIER))
            {
                error("Expected module name after 'import'.");
                return;
            }

            /* Build dotted module path: "foo.bar.baz" */
            char mod_path[256];
            int mlen = previous_.length < 250 ? previous_.length : 250;
            memcpy(mod_path, previous_.start, mlen);
            const char *alias_start = previous_.start;
            int alias_len = previous_.length;
            int line = previous_.line;
            bool dotted = false;
            while (match(TOK_DOT))
            {
                dotted = true;
                consume(TOK_IDENTIFIER, "Expected identifier after '.' in module path.");
                if (mlen < 254)
                    mod_path[mlen++] = '.';
                int add = previous_.length < (254 - mlen) ? previous_.length : (254 - mlen);
                memcpy(mod_path + mlen, previous_.start, add);
                mlen += add;
            }
            mod_path[mlen] = '\0';
            if (match_as())
            {
                dotted = false;
                consume(TOK_IDENTIFIER, "Expected a name after 'as'.");
                alias_start = previous_.start;
                alias_len = previous_.length;
            }
            else if (mlen == 7 && memcmp(mod_path, "os.path", 7) == 0)
            {
                /* `import os.path` binds os, as in Python */
                memcpy(mod_path, "os", 3);
                mlen = 2;
                dotted = false;
            }

            /* "import pkg.utils" binds "pkg", which has utils; "import pkg.utils as u" binds "u" to the module itself */
            int reg = alloc_reg();
            const int path_reg = dotted ? alloc_reg() : -1;
            if (dotted)
            {
                state_->emitter.emit_abx(OP_LOADK, path_reg, state_->emitter.add_string_constant(mod_path, mlen), line);
                state_->emitter.emit_abc(OP_COLD, reg, path_reg, COLD_IMPORT_OUTER, line);
            }
            emit_import(reg, mod_path, mlen, line);
            if (dotted)
            {
                state_->emitter.emit_abc(OP_COLD, reg, path_reg, COLD_IMPORT_LINK, line);
                free_reg(path_reg);
            }

            Token bound_name = previous_;
            bound_name.start = alias_start;
            bound_name.length = alias_len;
            forget_free_refs(bound_name);
            if (store_nonlocal(bound_name, reg))
            {
                free_reg(reg);
                continue;
            }
            int gidx = find_or_add_global(alias_start, alias_len);
            state_->emitter.emit_abx(OP_SETGLOBAL, reg, gidx, line);
            if (gidx >= 0 && imported_global_count_ < kMaxImportedGlobals && !is_imported_global(gidx))
                imported_globals_[imported_global_count_++] = gidx;
            free_reg(reg);
        } while (match(TOK_COMMA));
    }

    /* =========================================================
    ** from <module> import <name1>, <name2>, ...
    **
    ** from math import sin, cos, pi
    ** ========================================================= */

    void Compiler::from_import_statement()
    {
        /* Build dotted module path: consume "foo.bar.baz" up to "import" keyword */
        char mod_path[256];
        int mlen = 0, levels = 0;
        const int line = current_.line;
        while (check(TOK_DOT) || check(TOK_ELLIPSIS))
        {
            levels += check(TOK_DOT) ? 1 : 3;
            advance();
        }
        if (levels > 0)
        {
            /* `from .x import y`: the package of this file, `levels` - 1 folders up. None: the import that fails says so. */
            const char *const own = module_name_ ? module_name_ : "";
            const char *const base = current_file_ ? strrchr(current_file_, '/') : nullptr;
            mlen = (int)strlen(own) < 200 ? (int)strlen(own) : 0;
            memcpy(mod_path, own, (size_t)mlen);
            for (int up = base && strcmp(base, "/__init__.py") == 0 ? 1 : 0; up < levels; up++)
            {
                while (mlen > 0 && mod_path[mlen - 1] != '.')
                    mlen--;
                mlen -= mlen > 0;
            }
            if (mlen == 0)
                mod_path[mlen++] = '.';
        }
        if (levels == 0 || !check(TOK_IMPORT))
        {
            consume(TOK_IDENTIFIER, "Expected module name after 'from'.");
            if (mlen > 0 && mod_path[mlen - 1] != '.')
                mod_path[mlen++] = '.';
            const int add = previous_.length < 250 - mlen ? previous_.length : 250 - mlen;
            memcpy(mod_path + mlen, previous_.start, add);
            mlen += add;
        }
        while (match(TOK_DOT))
        {
            if (check(TOK_IMPORT))
                break; /* "from foo. import" — unlikely but safe */
            consume(TOK_IDENTIFIER, "Expected identifier after '.' in module path.");
            if (mlen < 254)
                mod_path[mlen++] = '.';
            int add = previous_.length < (254 - mlen) ? previous_.length : (254 - mlen);
            memcpy(mod_path + mlen, previous_.start, add);
            mlen += add;
        }
        mod_path[mlen] = '\0';

        consume(TOK_IMPORT, "Expected 'import' after module name.");

        if (strcmp(mod_path, "__future__") == 0) /* what it turns on is how zenpy is */
        {
            while (!check(TOK_NEWLINE) && !check(TOK_EOF) && !check(TOK_DEDENT) && !check(TOK_SEMICOLON) && !check(TOK_ERROR))
                advance();
            return;
        }

        if (strcmp(mod_path, "collections.abc") == 0) /* names for annotations: the module typing has them all */
        {
            strcpy(mod_path, "typing");
            mlen = 6;
        }

        /* from <module> import *  (native modules/plugins only) */
        if (match(TOK_STAR))
        {
            refuse_shadowed_module(mod_path);
            const NativeLib *lib = vm_->find_lib(mod_path);
            if (!lib)
                lib = vm_->try_load_plugin(mod_path);
            if (!lib)
            {
                /* A script module: its public names are copied into the globals when it has run. */
                ObjString *star_mod = intern_string(gc_, mod_path, mlen, hash_string(mod_path, mlen));
                int star_ki = state_->emitter.add_constant(val_obj((Obj *)star_mod));
                int fn_reg = alloc_reg();
                int arg_reg = alloc_reg();
                int star_gidx = find_or_add_global("__import_star__", 15);
                state_->emitter.emit_abx(OP_GETGLOBAL, fn_reg, star_gidx, line);
                state_->emitter.emit_abx(OP_IMPORT, arg_reg, star_ki, line);
                state_->emitter.emit_abc(OP_CALL, fn_reg, 1, 1, line);
                free_reg(arg_reg);
                free_reg(fn_reg);
                return;
            }

            /* Mirror `using`: open module and inject unqualified names. */
            vm_->open_lib_globals(lib);
            for (int i = 0; i < lib->num_functions; i++)
            {
                const NativeReg &f = lib->functions[i];
                char slot[512];
                global_slot_name(f.name, (int)strlen(f.name), slot);
                ObjString *shown = intern_string(gc_, f.name, (int)strlen(f.name));
                vm_->def_global(slot, val_obj((Obj *)new_native(gc_, f.fn, f.arity, shown)));
            }
            for (int i = 0; i < lib->num_constants; i++)
            {
                char slot[512];
                global_slot_name(lib->constants[i].name, (int)strlen(lib->constants[i].name), slot);
                vm_->def_global(slot, lib->constants[i].value);
            }
            return;
        }

        /* Load the module into a temp register, after the first name was looked for as a module of a package */
        int mod_reg = alloc_reg();
        const bool script_module = !vm_->find_lib(mod_path);
        const bool may_be_folder = script_module && !vm_->find_script_lib(mod_path) && strcmp(mod_path, "os.path") != 0 && mod_path[0] != '.';
        bool loaded = false;

        /* Loop over comma-separated names, which may stand between brackets, over several lines */
        const bool bracketed = match(TOK_LPAREN);
        do {
            if (bracketed && check(TOK_RPAREN))
                break; /* the comma after the last name */
            consume(TOK_IDENTIFIER, "Expected identifier after 'import'.");
            Token field_name = previous_;

            /* Add field name string as constant */
            ObjString *field_str = intern_string(gc_, field_name.start, field_name.length,
                                                  hash_string(field_name.start, field_name.length));
            int fki = state_->emitter.add_constant(val_obj((Obj *)field_str));

            /* dest = mod[field_name]:  R[dest] = R[mod_reg].K[fki] */
            int dest = alloc_reg();
            char full[512];
            const int full_len = snprintf(full, sizeof(full), "%s.%.*s", mod_path, field_name.length, field_name.start);
            if (may_be_folder && full_len < 255)
            {
                state_->emitter.emit_abx(OP_LOADK, dest, state_->emitter.add_string_constant(full, full_len), line);
                state_->emitter.emit_abc(OP_COLD, loaded ? dest : mod_reg, dest, COLD_IMPORT_FROM, line);
            }
            if (!loaded)
                emit_import(mod_reg, mod_path, mlen, line);
            loaded = true;
            const int field_operand = name_operand(fki, field_name.line);
            state_->emitter.emit_abc(OP_GETFIELD, dest, mod_reg, field_operand, field_name.line);

            Token bound = field_name;
            if (match_as())
            {
                consume(TOK_IDENTIFIER, "Expected a name after 'as'.");
                bound = previous_;
            }
            forget_free_refs(bound);
            if (script_module)
                note_imported_class(bound);
            if (!store_nonlocal(bound, dest))
                state_->emitter.emit_abx(OP_SETGLOBAL, dest, find_or_add_global(bound.start, bound.length), field_name.line);
            free_reg(dest);

        } while (match(TOK_COMMA));
        if (bracketed)
            consume(TOK_RPAREN, "Expected ')' after the names to import.");

        free_reg(mod_reg);
    }

    /* =========================================================
    ** using <module>
    **
    ** using raylib;
    **   - opens module symbols
    **   - injects unqualified function/constant names in globals
    ** ========================================================= */
    void Compiler::using_statement()
    {
        do
        {
            consume(TOK_IDENTIFIER, "Expected module name after 'using'.");

            char mod_name[128];
            int n = previous_.length < 127 ? previous_.length : 127;
            memcpy(mod_name, previous_.start, n);
            mod_name[n] = '\0';

            const NativeLib *lib = vm_->find_lib(mod_name);
            if (!lib)
                lib = vm_->try_load_plugin(mod_name);
            if (!lib)
            {
                error("Unknown module in 'using'.");
                return;
            }

            /* Ensure module is opened (qualified names + init_fn side effects). */
            vm_->open_lib_globals(lib);

            /* Inject unqualified aliases into globals, BuLang-style. */
            for (int i = 0; i < lib->num_functions; i++)
                vm_->def_native(lib->functions[i].name, lib->functions[i].fn, lib->functions[i].arity);

            for (int i = 0; i < lib->num_constants; i++)
                vm_->def_global(lib->constants[i].name, lib->constants[i].value);
        } while (match(TOK_COMMA));
    }

    /* =========================================================
    ** Statement dispatcher
    ** ========================================================= */

    void Compiler::statement()
    {
        if (match(TOK_IF))
        {
            if_statement();
        }
        else if (match(TOK_MATCH))
        {
            match_statement();
        }
        else if (match(TOK_WHILE))
        {
            while_statement();
        }
        else if (match(TOK_FOR))
        {
            for_statement();
        }
        else if (match(TOK_RETURN))
        {
            return_statement();
        }
        else if (match(TOK_TRY))
        {
            try_statement();
        }
        else if (match(TOK_WITH))
        {
            with_statement();
        }
        else if (match(TOK_RAISE))
        {
            raise_statement();
        }
        else if (match(TOK_BREAK))
        {
            break_statement();
        }
        else if (match(TOK_CONTINUE))
        {
            continue_statement();
        }
        else if (match(TOK_PASS))
        {
            pass_statement();
        }
        else if (match(TOK_ASSERT))
        {
            assert_statement();
        }
        else if (match(TOK_DEL))
        {
            del_statement();
        }
        else if (match(TOK_GLOBAL) || match(TOK_NONLOCAL))
        {
            /* Record names so bare assignment writes to global instead of creating local */
            const bool is_global = previous_.type == TOK_GLOBAL;
            do {
                consume(TOK_IDENTIFIER, "Expected variable name.");
                if (state_->global_count < CompilerState::kMaxGlobals)
                {
                    state_->globals[state_->global_count] = previous_;
                    state_->globals[state_->global_count++].type = is_global ? TOK_GLOBAL : TOK_NONLOCAL;
                }
                else
                    error("Too many global declarations in one function.");
                if (is_global && state_->parent != nullptr && !declared_global_by_def(previous_))
                {
                    if (fn_globals_count_ < kMaxFnGlobals)
                        fn_globals_[fn_globals_count_++] = previous_;
                    else
                        fn_globals_full_ = true;
                }
            } while (match(TOK_COMMA));
        }
        else if (check(TOK_PRINT) && print_statement_ahead())
        {
            advance();
            print_statement();
        }
        else
        {
            /* Variable annotation: `name: Type` or `name: Type = expr` — skip type, handle assignment */
            if (check(TOK_IDENTIFIER))
            {
                Token name_tok = current_;
                LexerState saved_lex = lexer_.save_state();
                Token saved_cur = current_;
                Token saved_prev = previous_;
                advance(); /* consume identifier */
                if (check(TOK_COLON))
                {
                    advance(); /* consume ':' */
                    /* Capture a simple (non-dotted, non-subscripted) type name
                    ** so a class annotation — `c: Container = Container()` —
                    ** can feed receiver_class() and let obj.method<T>(...) be
                    ** recognised on `c` later. Also preserve the element
                    ** class in an explicit `Array[Enemy]` annotation so
                    ** `enemies[i].update()` has a known receiver. */
                    bool has_simple_type = false;
                    bool has_array_element_type = false;
                    Token type_tok;
                    Token array_element_tok;
                    if (!check(TOK_IDENTIFIER)) /* 'list[int]', None */
                        skip_return_type();
                    else
                    {
                        type_tok = current_;
                        advance();
                        has_simple_type = !check(TOK_DOT) && !check(TOK_LBRACKET);
                        while (match(TOK_DOT)) consume(TOK_IDENTIFIER, "Expected type name.");
                        if (skip_nullable_suffix())
                            has_simple_type = false;
                        if (match(TOK_LBRACKET))
                        {
                            /* Only Array[Class] is a VM performance hint.
                            ** Other parameterized hints remain syntax we
                            ** accept and skip, as before. */
                            const bool is_array = type_tok.length == 5 &&
                                memcmp(type_tok.start, "Array", 5) == 0;
                            if (is_array && check(TOK_IDENTIFIER))
                            {
                                array_element_tok = current_;
                                advance();
                                has_array_element_type = check(TOK_RBRACKET);
                            }
                            int depth = 1;
                            while (depth > 0 && !check(TOK_EOF))
                            {
                                if (match(TOK_LBRACKET)) depth++;
                                else if (match(TOK_RBRACKET)) depth--;
                                else advance();
                            }
                            if (skip_nullable_suffix())
                                has_array_element_type = false;
                        }
                        has_simple_type = has_simple_type && (check(TOK_EQ) || check(TOK_NEWLINE) || check(TOK_SEMICOLON));
                        skip_annotation_rest();
                    }
                    if (match(TOK_EQ))
                    {
                        /* Compile as assignment: name = expr */
                        int local = resolve_local(state_, name_tok);
                        if (local >= 0)
                        {
                            if (has_simple_type)
                                set_local_type_hint(local, type_tok);
                            else if (has_array_element_type)
                                set_local_array_element_type(local, array_element_tok);
                            int val = tuple_expression(local);
                            if (val != local) emit_move(local, val);
                        }
                        else if (state_->parent != nullptr && !is_declared_global(name_tok))
                        {
                            /* An annotation does not change Python's local
                            ** binding rule. `x: Type = expr` inside a
                            ** function must create the same function-local
                            ** x as `x = expr`, not write a global every time
                            ** through a hot loop. */
                            int local_reg = add_function_local(name_tok);
                            const int local = state_->local_count - 1;
                            if (has_simple_type)
                                set_local_type_hint(local_reg, type_tok);
                            else if (has_array_element_type)
                                set_local_array_element_type(local_reg, array_element_tok);
                            int val = tuple_expression(local_reg);
                            if (val != local_reg) emit_move(local_reg, val);
                            start_local(local);
                        }
                        else
                        {
                            int gidx = find_or_add_global(name_tok.start, name_tok.length);
                            note_global_written_in_function(gidx);
                            if (has_simple_type)
                                set_global_type_hint(gidx, type_tok);
                            else if (has_array_element_type)
                                set_global_array_element_type(gidx, array_element_tok);
                            int val = tuple_expression(-1);
                            state_->emitter.emit_abx(OP_SETGLOBAL, val, gidx, name_tok.line);
                            free_reg(val);
                        }
                    }
                    /* else: pure annotation — no code, but still record the
                    ** type for a bare `c: Container` followed by later
                    ** `c = Container()` plain assignment. */
                    else if (has_simple_type || has_array_element_type)
                    {
                        int local = resolve_local(state_, name_tok);
                        if (local >= 0)
                        {
                            if (has_simple_type)
                                set_local_type_hint(local, type_tok);
                            else
                                set_local_array_element_type(local, array_element_tok);
                        }
                        else
                        {
                            int gidx = find_or_add_global(name_tok.start, name_tok.length);
                            if (has_simple_type)
                                set_global_type_hint(gidx, type_tok);
                            else
                                set_global_array_element_type(gidx, array_element_tok);
                        }
                    }
                    return;
                }
                else
                {
                    /* Not an annotation — restore state and fall through */
                    lexer_.restore_state(saved_lex);
                    current_ = saved_cur;
                    previous_ = saved_prev;
                }
            }

            /* Python semantics: bare `name = expr` inside a function creates/assigns a local.
            ** We detect this BEFORE expression_statement to handle register allocation properly.
            ** Conditions: inside a function, current token is IDENTIFIER, next is '=',
            ** and name is NOT marked with `global`. */
            if (state_->parent != nullptr && check(TOK_IDENTIFIER) && !check(TOK_SELF))
            {
                if (peek_token().type == TOK_EQ)
                {
                    int chain_equals = 0;
                    /* `a = b = v` (kind 1) too: the plain path declared only `a`, so `b` was written as a module
                    ** global and the local `b` read None */
                    const int chain_kind = chain_assign_kind(&chain_equals);
                    if (chain_kind == 1 || chain_kind == 2)
                    {
                        chain_assignment(chain_equals);
                        return;
                    }
                }
                Token name_tok = current_;
                LexerState saved_lex2 = lexer_.save_state();
                Token saved_cur2 = current_;
                Token saved_prev2 = previous_;
                advance(); /* consume identifier */

                if (check(TOK_EQ) && !is_declared_global(name_tok))
                {
                    advance(); /* consume '=' */

                    /* Check if local already exists */
                    int local = resolve_local(state_, name_tok);
                    if (local >= 0)
                    {
                        /* Check const */
                        for (int i = state_->local_count - 1; i >= 0; i--)
                        {
                            if (state_->locals[i].reg == local && state_->locals[i].is_const)
                            {
                                error("Cannot assign to const variable.");
                                return;
                            }
                        }
                        /* Reassign existing local.
                        ** Use dest=-1 because the RHS may reference this same local
                        ** (e.g. `a = a + 1` or `b = temp + b`). Using dest=local would
                        ** overwrite the local before the RHS finishes reading it. */
                        int rhs_start = state_->emitter.current_offset();
                        int jumps_before = state_->emitter.jump_count();
                        int val = chain_expression(-1);
                        if (!retarget_last_producer(rhs_start, jumps_before, val, local))
                            emit_move(local, val);
                        free_reg(val);
                        infer_assigned_class_local(local);
                    }
                    else
                    {
                        /* Create new local at FUNCTION scope depth (depth 1).
                        ** Python has no block scoping — locals created inside if/while/for
                        ** survive after the block ends. */
                        int local_reg = add_function_local(name_tok);
                        const int local = state_->local_count - 1;
                        const int saved_fresh = fresh_local_reg_;
                        fresh_local_reg_ = local_reg;
                        int val = chain_expression(local_reg);
                        fresh_local_reg_ = saved_fresh;
                        if (val != local_reg) emit_move(local_reg, val);
                        start_local(local);
                        infer_assigned_class_local(local_reg);
                    }
                    return;
                }
                else
                {
                    /* Not a simple assignment — restore and fall through to expression_statement */
                    lexer_.restore_state(saved_lex2);
                    current_ = saved_cur2;
                    previous_ = saved_prev2;
                }
            }

            expression_statement();
        }
    }

    /* =========================================================
    ** if / elif / else
    **
    ** if cond:
    **     body
    ** elif cond:
    **     body
    ** else:
    **     body
    ** ========================================================= */

    void Compiler::if_statement()
    {
        /* Condition: a plain expression branches once; an and/or chain
        ** has already been turned into its jumps by condition(). */
        CondJump then_jumps[kMaxCondJumps];
        int n_then = 0;
        int cond = condition(then_jumps, n_then);
        if (cond >= 0)
        {
            then_jumps[0].offset = cond_false_jump(cond, then_jumps[0].fused);
            free_reg(cond);
            n_then = 1;
        }

        /* Then block */
        colon_block();

        /* Jump over else/elif */
        int else_jump = state_->emitter.emit_jump(OP_JMP, 0, previous_.line);
        patch_cond_jumps(then_jumps, n_then);

        /* No elif/else: that jump would be a `JMP +0` executed every time
        ** the body runs. Drop it and land the condition's false jumps here. */
        if (!check(TOK_ELIF) && !check(TOK_ELSE) &&
            state_->emitter.current_offset() == else_jump + 1)
        {
            state_->emitter.shrink_to(else_jump);
            patch_cond_jumps(then_jumps, n_then);
            return;
        }

        /* elif chains */
        while (match(TOK_ELIF))
        {
            CondJump elif_jumps[kMaxCondJumps];
            int n_elif = 0;
            int elif_cond = condition(elif_jumps, n_elif);
            if (elif_cond >= 0)
            {
                elif_jumps[0].offset = cond_false_jump(elif_cond, elif_jumps[0].fused);
                free_reg(elif_cond);
                n_elif = 1;
            }

            colon_block();

            /* Patch previous else_jump to here, set new one */
            state_->emitter.patch_jump(else_jump);
            else_jump = state_->emitter.emit_jump(OP_JMP, 0, previous_.line);
            patch_cond_jumps(elif_jumps, n_elif);
        }

        /* else */
        if (match(TOK_ELSE))
        {
            colon_block();
        }

        state_->emitter.patch_jump(else_jump);
    }

    /* =========================================================
    ** match statement — pattern matching on value
    **
    ** match expr:
    **     case Pattern1:
    **         body
    **     case Pattern2:
    **         body
    **     case _:
    **         default body
    **
    ** Compiles to tests + jumps: == for a value, COLD_MATCH_* for the shape of a list, a dict or an object.
    ** ========================================================= */

    /* A jump left out of a full table was never patched: the case body ran, or the next case did too. */
    void Compiler::MatchFails::add(Compiler &compiler, int jump)
    {
        if (count < kMax)
            jumps[count++] = jump;
        else
            compiler.error("Pattern too large for one case.");
    }

    /* The names the pattern of a case binds take their registers here, below the temporaries of the pattern; after them
    ** the registers their values wait in. */
    void Compiler::declare_captures()
    {
        const LexerState saved_lex = lexer_.save_state();
        const Token saved_cur = current_, saved_prev = previous_;
        MatchCaptures &all = *captures_;
        int depth = 0;
        all.count = 0;
        for (TokenType before = TOK_COMMA; !check(TOK_NEWLINE) && !check(TOK_EOF) && !check(TOK_ERROR);)
        {
            if (depth == 0 && (check(TOK_COLON) || check(TOK_IF)))
                break;
            if (is_open_bracket(current_.type))
                depth++;
            else if (is_close_bracket(current_.type))
                depth--;
            const Token t = current_;
            advance();
            const bool as = t.length == 2 && memcmp(t.start, "as", 2) == 0 && check(TOK_IDENTIFIER);
            if (t.type == TOK_IDENTIFIER && !as && before != TOK_DOT && !check(TOK_DOT) && !check(TOK_LPAREN) &&
                !check(TOK_EQ))
            {
                int at = 0;
                while (at < all.count && !identifiers_equal(all.names[at], t))
                    at++;
                if (at == MatchCaptures::kMax)
                    error("Too many names in one pattern.");
                else if (at == all.count)
                    all.names[all.count++] = t;
            }
            before = t.type;
        }
        lexer_.restore_state(saved_lex);
        current_ = saved_cur;
        previous_ = saved_prev;
        for (int i = 0; i < all.count; i++)
            declare_function_local(all.names[i]);
        bool whole = all.count == 1 && check(TOK_IDENTIFIER) && current_.start == all.names[0].start; /* case x: */
        if (whole)
        {
            const TokenType next = peek_token().type;
            whole = next == TOK_COLON || next == TOK_IF;
        }
        for (int i = 0; i < all.count; i++)
            all.waits[i] = whole ? all.subject : alloc_reg();
    }

    void Compiler::capture(const Token &name, int from)
    {
        for (int i = 0; i < captures_->count; i++)
            if (identifiers_equal(captures_->names[i], name))
            {
                if (captures_->waits[i] != from)
                    emit_move(captures_->waits[i], from);
                return;
            }
        error("This name cannot be bound here.");
    }

    void Compiler::store_captures()
    {
        for (int i = 0; i < captures_->count; i++)
            store_to_lhs(captures_->names[i], captures_->waits[i]);
    }

    /* The items from here to the closing bracket (or, with none, to the ':' or `if` of the case). */
    Compiler::SequenceShape Compiler::sequence_shape(bool bracket)
    {
        const LexerState saved_lex = lexer_.save_state();
        const Token saved_cur = current_, saved_prev = previous_;
        SequenceShape shape;
        bool pending = false;
        for (int depth = 0; !check(TOK_EOF) && !check(TOK_NEWLINE) && !check(TOK_ERROR); advance())
        {
            if (depth == 0 && (bracket ? is_close_bracket(current_.type) : check(TOK_COLON) || check(TOK_IF)))
                break;
            if (depth == 0 && check(TOK_COMMA))
            {
                shape.comma = true;
                shape.count += pending;
                pending = false;
                continue;
            }
            if (depth == 0 && !pending && check(TOK_STAR))
            {
                if (shape.star >= 0)
                    error("multiple starred expressions in sequence pattern");
                shape.star = shape.count;
            }
            if (is_open_bracket(current_.type))
                depth++;
            else if (is_close_bracket(current_.type))
                depth--;
            pending = true;
        }
        shape.count += pending;
        lexer_.restore_state(saved_lex);
        current_ = saved_cur;
        previous_ = saved_prev;
        return shape;
    }

    /* [p, q], (p, *rest) or a bare p, q: the length test comes before any index. */
    void Compiler::sequence_pattern(int subject, const SequenceShape &shape, MatchFails &fails)
    {
        const int line = previous_.line;
        const int top = state_->next_reg;
        const int test = alloc_reg();
        /* wanted: n, or -n for n - 1 items and more */
        state_->emitter.emit_asbx(OP_LOADI, test, shape.star < 0 ? shape.count : -shape.count, line);
        state_->emitter.emit_abc(OP_COLD, test, subject, COLD_MATCH_SEQ, line);
        fails.add(*this, state_->emitter.emit_jump(OP_JMPIFNOT, test, line));
        release_regs_to(top);
        for (int i = 0; i < shape.count && !abort_parse_; i++)
        {
            if (match(TOK_STAR))
            {
                if (!match(TOK_UNDERSCORE))
                {
                    consume(TOK_IDENTIFIER, "Expected a name after '*' in a pattern.");
                    const Token name = previous_;
                    const int bounds = alloc_reg(), end = alloc_reg(), step = alloc_reg(), rest = alloc_reg();
                    const int after = shape.count - 1 - i;
                    state_->emitter.emit_asbx(OP_LOADI, bounds, i, line);
                    if (after)
                        state_->emitter.emit_asbx(OP_LOADI, end, -after, line);
                    else
                        state_->emitter.emit_abc(OP_LOADNIL, end, 0, 0, line);
                    state_->emitter.emit_abc(OP_LOADNIL, step, 0, 0, line);
                    state_->emitter.emit_abc(OP_GETSLICE, rest, subject, bounds, line);
                    state_->emitter.emit_abc(OP_NEWARRAY, bounds, 0, 0, line); /* a list, also out of a tuple */
                    state_->emitter.emit_abc(OP_COLD, bounds, rest, COLD_EXTEND, line);
                    capture(name, bounds);
                }
            }
            else
            {
                const int element = alloc_reg(), index = alloc_reg();
                state_->emitter.emit_asbx(OP_LOADI, index, shape.star < 0 || i < shape.star ? i : i - shape.count, line);
                state_->emitter.emit_abc(OP_GETINDEX, element, subject, index, line);
                match_pattern(element, fails);
            }
            release_regs_to(top);
            if (i + 1 < shape.count)
                consume(TOK_COMMA, "Expected ',' between the patterns of a sequence.");
            else
                match(TOK_COMMA);
        }
    }

    /* {"k": p, mod.KEY: q, **rest}: other keys of the dict do not matter. */
    void Compiler::mapping_pattern(int subject, MatchFails &fails)
    {
        const int line = previous_.line;
        const int top = state_->next_reg;
        const int test = alloc_reg();
        state_->emitter.emit_abc(OP_COLD, test, subject, COLD_MATCH_MAP, line);
        fails.add(*this, state_->emitter.emit_jump(OP_JMPIFNOT, test, line));
        release_regs_to(top);
        ct::Vector<int> keys; /* their registers: a local first named in here may lie between them */
        while (!check(TOK_RBRACE) && !abort_parse_)
        {
            if (match(TOK_DSTAR))
            {
                consume(TOK_IDENTIFIER, "Expected a name after '**' in a pattern.");
                const Token name = previous_;
                const int rest = alloc_reg();
                state_->emitter.emit_abc(OP_COLD, rest, subject, COLD_MATCH_REST, line);
                for (int key : keys)
                    state_->emitter.emit_abc(OP_DELINDEX, rest, key, 0, line);
                capture(name, rest);
                match(TOK_COMMA);
                break;
            }
            const int key = alloc_reg(); /* the keys stay for **rest */
            keys.push_back(key);
            const int k = parse_precedence(PREC_BITXOR, key);
            if (k != key)
                emit_move(key, k);
            release_regs_to(key + 1);
            consume(TOK_COLON, "Expected ':' after a key of a mapping pattern.");
            const int value = alloc_reg();
            state_->emitter.emit_abc(OP_CONTAINS, value, key, subject, line);
            fails.add(*this, state_->emitter.emit_jump(OP_JMPIFNOT, value, line));
            state_->emitter.emit_abc(OP_GETINDEX, value, subject, key, line);
            match_pattern(value, fails);
            release_regs_to(key + 1);
            if (!match(TOK_COMMA))
                break;
        }
        consume(TOK_RBRACE, "Expected '}' after the mapping pattern.");
        release_regs_to(top);
    }

    /* Point(0, y=p), str(), mod.Cls(): the class of the subject, then its attributes; by position the ones of
    ** __match_args__, and for int, str, list... the value itself. */
    void Compiler::class_pattern(int subject, MatchFails &fails)
    {
        const int top = state_->next_reg;
        const int cls = alloc_reg();
        advance();
        const int line = previous_.line;
        const int from = named_variable(previous_, cls, kNoAssign);
        if (from != cls)
            emit_move(cls, from);
        while (match(TOK_DOT))
        {
            consume(TOK_IDENTIFIER, "Expected a name after '.'.");
            const int name = name_operand(state_->emitter.add_string_constant(previous_.start, previous_.length), line);
            state_->emitter.emit_abc(OP_GETFIELD, cls, cls, name, line);
        }
        release_regs_to(cls + 1);
        consume(TOK_LPAREN, "Expected '(' after the class of a pattern.");
        const int test = alloc_reg();
        emit_move(test, cls);
        state_->emitter.emit_abc(OP_COLD, test, subject, COLD_MATCH_CLASS, line);
        fails.add(*this, state_->emitter.emit_jump(OP_JMPIFNOT, test, line));
        release_regs_to(cls + 1);
        for (int position = 0; !check(TOK_RPAREN) && !abort_parse_;)
        {
            const int value = alloc_reg(), which = alloc_reg();
            emit_move(value, cls);
            if (check(TOK_IDENTIFIER) && peek_token().type == TOK_EQ)
            {
                advance();
                state_->emitter.emit_abx(OP_LOADK, which,
                                         state_->emitter.add_string_constant(previous_.start, previous_.length), line);
                advance();
            }
            else
                state_->emitter.emit_asbx(OP_LOADI, which, position++, line);
            state_->emitter.emit_abc(OP_COLD, value, subject, COLD_MATCH_ATTR, line);
            fails.add(*this, state_->emitter.emit_jump(OP_JMPIFNOT, which, line));
            match_pattern(value, fails);
            release_regs_to(cls + 1);
            if (!match(TOK_COMMA))
                break;
        }
        consume(TOK_RPAREN, "Expected ')' after the class pattern.");
        release_regs_to(top);
    }

    /* A pattern with `|` alternatives and `as name`: each alternative's failures go to the next one, the last one's to
    ** the case's; a success skips the rest. */
    void Compiler::match_pattern(int subject, MatchFails &fails)
    {
        static const int kMaxAlt = 32;
        MatchFails alt;
        match_closed_pattern(subject, alt);
        int ok_jumps[kMaxAlt];
        int ok_count = 0;
        while (match(TOK_PIPE))
        {
            if (ok_count < kMaxAlt)
                ok_jumps[ok_count++] = state_->emitter.emit_jump(OP_JMP, 0, previous_.line);
            else
                error("Too many alternatives in one pattern.");
            for (int i = 0; i < alt.count; i++)
                state_->emitter.patch_jump(alt.jumps[i]);
            alt.count = 0;
            match_closed_pattern(subject, alt);
        }
        for (int i = 0; i < alt.count; i++)
            fails.add(*this, alt.jumps[i]);
        for (int i = 0; i < ok_count; i++)
            state_->emitter.patch_jump(ok_jumps[i]);
        if (match_as())
        {
            consume(TOK_IDENTIFIER, "Expected a name after 'as'.");
            capture(previous_, subject);
        }
    }

    /* One pattern: `_`, a capture name, a sequence, a mapping, a class, a group `(p)`, or a value (literal or dotted
    ** name) compared with ==. */
    void Compiler::match_closed_pattern(int subject, MatchFails &fails)
    {
        const int line = current_.line;
        if (match(TOK_UNDERSCORE))
            return;
        if (match(TOK_LBRACE))
            return mapping_pattern(subject, fails);
        if (check(TOK_LBRACKET) || check(TOK_LPAREN))
        {
            const bool is_list = check(TOK_LBRACKET);
            advance();
            const SequenceShape shape = sequence_shape(true);
            if (!is_list && !shape.comma && shape.count == 1 && shape.star < 0)
                match_pattern(subject, fails);
            else
                sequence_pattern(subject, shape, fails);
            consume(is_list ? TOK_RBRACKET : TOK_RPAREN, is_list ? "Expected ']' after the sequence pattern."
                                                                 : "Expected ')' after the pattern.");
            return;
        }

        if (check(TOK_IDENTIFIER))
        {
            /* A bare name captures the subject; `a.b` is a value and `a.b(...)` a class. */
            const LexerState saved_lex = lexer_.save_state();
            const Token saved_cur = current_, saved_prev = previous_;
            advance();
            const Token name = previous_;
            const bool dotted = check(TOK_DOT);
            while (match(TOK_DOT))
                advance();
            const bool is_class = check(TOK_LPAREN);
            if (!dotted && !is_class && !check(TOK_LBRACKET))
            {
                capture(name, subject);
                return;
            }
            lexer_.restore_state(saved_lex);
            current_ = saved_cur;
            previous_ = saved_prev;
            if (is_class)
                return class_pattern(subject, fails);
        }

        const int top = state_->next_reg;
        const bool single = check(TOK_NONE) || check(TOK_TRUE) || check(TOK_FALSE); /* `case True` is not for 1 */
        const int value = parse_precedence(PREC_BITXOR, -1);
        const int test = alloc_reg();
        state_->emitter.emit_abc(single ? OP_IS : OP_EQ, test, subject, value, line);
        fails.add(*this, state_->emitter.emit_jump(OP_JMPIFNOT, test, line));
        release_regs_to(top);
    }

    void Compiler::match_statement()
    {
        const int subject_top = state_->next_reg;
        int subject = expression(-1);
        if (subject < subject_top) /* a local, which a case may bind again */
        {
            const int own = alloc_reg();
            emit_move(own, subject);
            subject = own;
        }
        consume(TOK_COLON, "Expected ':' after match expression.");
        consume(TOK_NEWLINE, "Expected newline after ':'.");
        consume(TOK_INDENT, "Expected indented block after 'match'.");

        /* Collect end-jumps for each case (to skip remaining cases) */
        int end_jumps[128];
        int end_count = 0;

        while (!check(TOK_DEDENT) && !check(TOK_EOF))
        {
            /* Skip blank lines */
            while (match(TOK_NEWLINE)) {}
            if (check(TOK_DEDENT)) break;

            /* 'default:' — wildcard, always matches */
            if (check(TOK_IDENTIFIER) &&
                current_.length == 7 && memcmp(current_.start, "default", 7) == 0)
            {
                advance(); /* consume 'default' */
                colon_block();
                if (end_count < 128)
                    end_jumps[end_count++] = state_->emitter.emit_jump(OP_JMP, 0, previous_.line);
                else
                    error("Too many cases in one match statement.");
                continue;
            }

            /* 'case <pattern>:' — equality test */
            if (!check(TOK_IDENTIFIER) ||
                current_.length != 4 || memcmp(current_.start, "case", 4) != 0)
            {
                error("Expected 'case' or 'default' in match block.");
                return;
            }
            advance(); /* consume 'case' */

            /* Every failed test of the pattern or of its guard jumps to the
            ** next case. */
            MatchFails fails;
            MatchCaptures captures;
            captures.subject = subject;
            captures_ = &captures;
            const int case_top = state_->next_reg;
            declare_captures();
            const SequenceShape shape = sequence_shape(false);
            if (shape.comma || shape.star >= 0) /* case a, *rest: */
                sequence_pattern(subject, shape, fails);
            else
                match_pattern(subject, fails);
            store_captures();
            release_regs_to(case_top);
            if (match(TOK_IF))
            {
                int guard = expression(-1);
                fails.add(*this, state_->emitter.emit_jump(OP_JMPIFNOT, guard, previous_.line));
                free_reg(guard);
            }

            /* Parse body as colon-block (colon_block consumes ':' itself) */
            colon_block();

            /* Jump to end after body */
            if (end_count < 128)
                end_jumps[end_count++] = state_->emitter.emit_jump(OP_JMP, 0, previous_.line);
            else
                error("Too many cases in one match statement.");

            /* Patch every failure to here (next case) */
            for (int fi = 0; fi < fails.count; fi++)
                state_->emitter.patch_jump(fails.jumps[fi]);
        }

        if (check(TOK_DEDENT)) advance();

        /* Patch all end jumps to here */
        for (int i = 0; i < end_count; i++)
            state_->emitter.patch_jump(end_jumps[i]);

        free_reg(subject);
    }

    /* =========================================================
    ** while loop
    **
    ** while cond:
    **     body
    ** ========================================================= */

    /* loops[] holds kMaxLoopNest: the 17th nested loop wrote past it (the compiler's own stack). */
    bool Compiler::loop_nesting_too_deep()
    {
        if (state_->loop_depth < CompilerState::kMaxLoopNest)
            return false;
        error("Loops nested too deeply.");
        abort_parse_ = true;
        return true;
    }

    void Compiler::while_statement()
    {
        if (loop_nesting_too_deep())
            return;
        /* Set up loop info */
        int loop_idx = state_->loop_depth++;
        enter_loop_regs();
        LoopInfo &loop = state_->loops[loop_idx];
        loop.break_count = 0;
        loop.drop_reg = -1;
        loop.continue_count = 0;
        loop.continue_forward = false;
        loop.scoped = false;
        loop.scope_depth = state_->scope_depth;

        int loop_start = state_->emitter.current_offset();
        loop.start_offset = loop_start;
        int jumps_at_start = state_->emitter.jump_count();
        int regs_at_start = state_->next_reg;

        /* Condition (an and/or chain is already compiled to jumps) */
        CondJump exit_jumps[kMaxCondJumps];
        int n_exit = 0;
        int cond = condition(exit_jumps, n_exit);

        /* Loop-invariant literal: `while i < 5000000` reloads the constant
        ** on every iteration. When the condition is exactly
        **     [one single-word load of the left operand, or nothing]
        **     LOADK/LOADI  tmp
        **     LT/LE/EQ     cond, left, tmp
        ** load the literal once before the loop instead and keep its
        ** register reserved for the body. Same code, one dispatch fewer
        ** per iteration. */
        int hoisted_reg = -1;
        if (cond >= 0)
        {
            Emitter &e = state_->emitter;
            int off = e.current_offset() - 1;
            int ncond = e.current_offset() - loop_start;
            if ((ncond == 2 || ncond == 3) && e.jump_count() == jumps_at_start && e.last_op_start() == off)
            {
                Instruction cmp = e.instruction_at(off);
                Instruction ld = e.instruction_at(off - 1);
                OpCode cop = (OpCode)ZEN_OP(cmp);
                OpCode lop = (OpCode)ZEN_OP(ld);
                bool left_ok = true;
                if (ncond == 3)
                {
                    OpCode fop = (OpCode)ZEN_OP(e.instruction_at(loop_start));
                    left_ok = fop == OP_GETGLOBAL || fop == OP_GETUPVAL || fop == OP_MOVE ||
                              fop == OP_GETFIELD_IDX || fop == OP_LEN;
                }
                /* An int8 literal is better served by the compare-immediate
                ** branch (no register at all): leave that to emit_cond_jump. */
                bool small_imm = lop == OP_LOADI && ZEN_SBX(ld) >= -128 && ZEN_SBX(ld) <= 127 &&
                                 (order_opcode(cop) == OP_LT || order_opcode(cop) == OP_LE);
                /* the same for a number constant: compare-with-constant branch */
                if (last_cmp_.valid && last_cmp_.imm_kind == 3 && last_cmp_.end_offset == e.current_offset())
                    small_imm = true;
                if (left_ok && !small_imm && (order_opcode(cop) == OP_LT || order_opcode(cop) == OP_LE || cop == OP_EQ) &&
                    ZEN_A(cmp) == cond && (lop == OP_LOADK || lop == OP_LOADI) &&
                    ZEN_A(ld) == ZEN_C(cmp) && ZEN_B(cmp) != ZEN_C(cmp) && !is_local_reg(ZEN_C(cmp)))
                {
                    Instruction first = e.instruction_at(loop_start);
                    int first_line = e.line_at(loop_start);
                    int ld_line = e.line_at(off - 1);
                    int cmp_line = e.line_at(off);
                    e.shrink_to(loop_start);
                    if (lop == OP_LOADK)
                        e.emit_abx(OP_LOADK, ZEN_A(ld), (int)(ld & 0xFFFF), ld_line);
                    else
                        e.emit_asbx(OP_LOADI, ZEN_A(ld), ZEN_SBX(ld), ld_line);
                    loop_start = e.current_offset();
                    loop.start_offset = loop_start;
                    if (ncond == 3)
                        e.emit_abc((OpCode)ZEN_OP(first), ZEN_A(first), ZEN_B(first), ZEN_C(first), first_line);
                    e.emit_abc(cop, ZEN_A(cmp), ZEN_B(cmp), ZEN_C(cmp), cmp_line);
                    hoisted_reg = ZEN_C(cmp);
                }
            }
        }

        if (cond >= 0)
        {
            exit_jumps[0].offset = cond_false_jump(cond, exit_jumps[0].fused);
            n_exit = 1;
        }
        /* Keep the hoisted literal's register out of the body's reach. */
        if (hoisted_reg >= 0 && state_->next_reg <= hoisted_reg)
            state_->next_reg = hoisted_reg + 1;

        /* Body */
        colon_block();

        /* Loop back */
        state_->emitter.emit_loop(loop_start, 0, previous_.line);

        /* Patch exit */
        patch_cond_jumps(exit_jumps, n_exit);
        if (hoisted_reg >= 0 && state_->next_reg == hoisted_reg + 1)
            state_->next_reg = regs_at_start;
        const int to_else = check(TOK_ELSE) ? loop_ended() : -1;

        /* Patch breaks */
        for (int i = 0; i < loop.break_count; i++)
            state_->emitter.patch_jump(loop.breaks[i]);

        state_->loop_depth--;
        leave_loop_regs();
        if (to_else >= 0)
            loop_else(to_else);
    }

    /* The loop ended by itself and an `else` follows: the way there does by itself what end_scope() does for `break`. */
    int Compiler::loop_ended()
    {
        for (int i = state_->local_count - 1; i >= 0 && state_->locals[i].depth >= state_->scope_depth; i--)
            if (state_->locals[i].captured && state_->scope_depth > 0 && state_->loops[state_->loop_depth - 1].scoped)
                state_->emitter.emit_abc(OP_CLOSE, state_->locals[i].reg, 0, 0, previous_.line);
        return state_->emitter.emit_jump(OP_JMP, 0, previous_.line);
    }

    /* The `else` of a loop, once the loop is closed; `break` goes past it. */
    void Compiler::loop_else(int to_else)
    {
        const int end = state_->emitter.emit_jump(OP_JMP, 0, previous_.line);
        state_->emitter.patch_jump(to_else);
        advance();
        colon_block();
        state_->emitter.patch_jump(end);
    }

    /* =========================================================
    ** for loop (for x in iterable)
    **
    ** for x in expr:
    **     body
    **
    ** Compiles to: get iterator, loop with GETINDEX
    ** (simplified: iterates array indices for now)
    ** ========================================================= */

    void Compiler::for_statement()
    {
        if (loop_nesting_too_deep())
            return;
        const int for_line = previous_.line;
        begin_scope();

        /* Loop variable(s): `for v` and `for k, v` (plain names, no star): the
        ** element is unpacked straight into the locals by one OP_UNPACK. */
        Token var_names[8];
        int var_count = 0;

        /* Anything else (an attribute or an index `for p.x, xs[i] in pairs`,
        ** a star, brackets) is stored like a multi-assign target, from the
        ** source text again at the top of each iteration. */
        const bool general = for_targets_complex();
        const LexerState tgt_lex = lexer_.save_state();
        const Token tgt_cur = current_;
        const Token tgt_prev = previous_;
        if (general)
            skip_for_targets();
        else
        {
            do
            {
                if (!match(TOK_UNDERSCORE))
                    consume(TOK_IDENTIFIER, var_count == 0 ? "Expected variable name after 'for'."
                                                           : "Expected variable name in for-unpack.");
                if (var_count < 8)
                    var_names[var_count++] = previous_;
            } while (match(TOK_COMMA) && !check(TOK_IN));
        }
        const bool unpack = general || var_count > 1 || previous_.type == TOK_COMMA; /* `for a, in xs` */

        consume(TOK_IN, "Expected 'in' after variable name.");

        /* Python's loop variable outlives the loop: a function-level local the
        ** loop writes itself, or (numeric loops, whose counter is a register of
        ** their own, and the top level) a copy made where the loop is left. */
        int outer_reg = -1;
        int outer_global = -1;
        if (!unpack && var_names[0].type != TOK_UNDERSCORE)
        {
            if (state_->parent != nullptr && !is_declared_global(var_names[0]))
            {
                outer_reg = resolve_local(state_, var_names[0]);
                if (outer_reg < 0 && declare_function_local(var_names[0]))
                    outer_reg = resolve_local(state_, var_names[0]);
            }
            else
                outer_global = find_or_add_global(var_names[0].start, var_names[0].length);
        }

        /* `for a, b in ...`: the names outlive the loop too. In a function they are function locals
        ** the unpack writes itself when their registers are consecutive (new names always are); else
        ** a copy is made each iteration. At the top level each iteration also sets the globals. */
        int unpack_outer[8];
        int unpack_base = -1;
        bool unpack_copy = false;
        bool unpack_globals = false;
        if (unpack && !general)
        {
            if (state_->parent != nullptr)
            {
                bool consecutive = true;
                bool all_resolved = true;
                for (int vi = 0; vi < var_count; vi++)
                {
                    unpack_outer[vi] = -1;
                    if (var_names[vi].type == TOK_UNDERSCORE || is_declared_global(var_names[vi]))
                    {
                        consecutive = false;
                        continue;
                    }
                    unpack_outer[vi] = resolve_local(state_, var_names[vi]);
                    if (unpack_outer[vi] < 0 && declare_function_local(var_names[vi]))
                        unpack_outer[vi] = resolve_local(state_, var_names[vi]);
                    if (unpack_outer[vi] < 0)
                        all_resolved = false;
                    else if (vi > 0 && unpack_outer[vi] != unpack_outer[vi - 1] + 1)
                        consecutive = false;
                }
                if (all_resolved)
                {
                    if (consecutive)
                        unpack_base = unpack_outer[0];
                    else
                        unpack_copy = true;
                }
            }
            else
                unpack_globals = true;
        }

        /* Numeric loop: `for i in range(a, b, step)`.
        **
        ** Instead of allocating a range object and stepping it through the
        ** generic FOR_ITER protocol, keep the schedule in three registers
        ** and let one FORLOOP per iteration advance the counter, refresh
        ** the loop variable and branch:
        **
        **     R[base]   counter        R[base+1] stop → iterations left
        **     R[base+2] step           R[base+3] the loop variable
        **
        **     <args into base..base+2>
        **     FORPREP base -> exit        ; validates, counts, sets R[base+3]
        **   body:
        **     ...                         ; `continue` jumps to FORLOOP
        **     FORLOOP base -> body
        **   exit:
        **
        ** Same observable behaviour as iterating the range object: the
        ** iteration count is fixed on entry, rebinding `i` in the body
        ** does not alter the schedule, and step 0 is the same error. */
        /* The names the body assigns stay after the loop: reserved below the loop's own registers, which are
        ** given back at its end. */
        const int top_before = state_->next_reg;
        enter_reserve_region(false);

        /* When the loop's register would not be the variable the rest of the program sees, the body uses the
        ** variable itself: its local of the function or its global, written at the start of each iteration. */
        bool own_variable = false;
        if (outer_reg >= 0)
        {
            own_variable = state_->try_body_depth > 0 || scan_loop_body(var_names, 0).closure;
            for (int i = 0; i < state_->local_count; i++) /* a function made before the loop reads it */
                own_variable = own_variable || (state_->locals[i].reg == outer_reg && state_->locals[i].captured);
        }
        else if (outer_global >= 0 || unpack_globals)
        {
            for (int vi = 0; vi < var_count && state_->parent == nullptr && !own_variable; vi++)
                own_variable = declared_global_by_def(var_names[vi]);
            own_variable = own_variable || scan_loop_body(var_names, var_count).rebinds;
        }

        if (!unpack && builtin_range_call_ahead())
        {
            advance(); /* range */
            advance(); /* ( */
            int base = alloc_reg();
            int stop_reg = alloc_reg();
            int step_reg = alloc_reg();
            int args[3];
            int nargs = 0;
            if (!check(TOK_RPAREN))
            {
                do
                {
                    if (nargs == 3)
                    {
                        error("range() expects 1-3 arguments.");
                        break;
                    }
                    args[nargs++] = expression(-1);
                } while (match(TOK_COMMA) && !check(TOK_RPAREN));
            }
            consume(TOK_RPAREN, "Expected ')' after range() arguments.");
            if (nargs == 0)
                error("range() expects 1-3 arguments.");
            int line = previous_.line;
            if (nargs == 1)
            {
                state_->emitter.emit_asbx(OP_LOADI, base, 0, line);
                emit_move(stop_reg, args[0]);
                state_->emitter.emit_asbx(OP_LOADI, step_reg, 1, line);
            }
            else if (nargs >= 2)
            {
                emit_move(base, args[0]);
                emit_move(stop_reg, args[1]);
                if (nargs == 3)
                    emit_move(step_reg, args[2]);
                else
                    state_->emitter.emit_asbx(OP_LOADI, step_reg, 1, line);
            }
            /* Argument temporaries are dead now; the loop variable must be
            ** the register right above step. */
            state_->next_reg = step_reg + 1;
            int var_reg = add_local(var_names[0]);
            if (var_reg != base + 3)
                error("internal: numeric for register layout.");
            if (own_variable)
                state_->locals[state_->local_count - 1].name.length = 0;

            int loop_idx = state_->loop_depth++;
            enter_loop_regs();
            LoopInfo &loop = state_->loops[loop_idx];
            loop.break_count = 0;
            loop.drop_reg = -1;
            loop.continue_count = 0;
            loop.continue_forward = true;
            loop.scoped = true;
            loop.scope_depth = state_->scope_depth;

            int prep = state_->emitter.emit_asbx(OP_FORPREP, base, 0, line);
            int loop_start = state_->emitter.current_offset();
            loop.start_offset = loop_start;
            const bool copy_each = outer_global >= 0 || own_variable;
            if (copy_each && outer_reg >= 0)
                emit_move(outer_reg, var_reg);
            else if (copy_each)
                state_->emitter.emit_abx(OP_SETGLOBAL, var_reg, outer_global, previous_.line);

            colon_block();

            for (int i = 0; i < loop.continue_count; i++)
                state_->emitter.patch_jump(loop.continues[i]);
            int back = loop_start - (state_->emitter.current_offset() + 1);
            state_->emitter.emit_asbx(OP_FORLOOP, base, back, previous_.line);

            int to_else = -1;
            if (check(TOK_ELSE))
            {
                if (!copy_each && outer_reg >= 0)
                    emit_move(outer_reg, var_reg);
                state_->emitter.patch_jump(prep);
                to_else = loop_ended();
            }
            /* Leaving by the end or by `break` hands the last value on; a loop that never ran skips it. */
            for (int i = 0; i < loop.break_count; i++)
                state_->emitter.patch_jump(loop.breaks[i]);
            if (!copy_each && outer_reg >= 0)
                emit_move(outer_reg, var_reg);
            if (to_else < 0)
                state_->emitter.patch_jump(prep);

            state_->loop_depth--;
            leave_loop_regs();
            leave_reserve_region();
            end_scope();
            release_regs_to(top_before);
            if (to_else >= 0)
                loop_else(to_else);
            return;
        }

        /* `for ... in zip(a, b)` / `enumerate(a)`: the loop steps the arguments itself, OP_ZIPNEXT on 3n slots. */
        bool zip_counts = false;
        const int zip_n = builtin_zip_call_ahead(&zip_counts, false);
        int iter_reg;
        bool made_by_call = false;
        if (zip_n > 0)
        {
            iter_reg = zip_call_arguments(zip_n, zip_counts);
        }
        else
        {
            /* Iterable expression — R[iter_reg] */
            iter_reg = alloc_reg();
            int iter_result = tuple_expression(iter_reg);
            if (iter_result != iter_reg) emit_move(iter_reg, iter_result);
            made_by_call = previous_.type == TOK_RPAREN;
            /* Whatever the iterable expression allocated above iter_reg (an
            ** array literal's element temps, for one) is dead now; the index
            ** MUST land in iter_reg + 1 or FOR_NEXT reads a stale register. */
            state_->next_reg = iter_reg + 1;

            /* Index counter — R[iter_reg+1] (used by FOR_ITER for arrays) */
            int idx_reg = alloc_reg(); /* must be iter_reg + 1 */
            state_->emitter.emit_asbx(OP_LOADI, idx_reg, 0, previous_.line);
        }
        /* plain names that match the sources take the items directly, with no pair in between */
        const bool zip_spread = zip_n > 1 && !general && var_count == zip_n;

        /* Loop variable(s) */
        int var_reg;
        if (!unpack)
        {
            var_reg = outer_reg >= 0 ? outer_reg : add_local(var_names[0]);
            if (outer_reg < 0 && own_variable)
                state_->locals[state_->local_count - 1].name.length = 0;
        }
        else
        {
            /* Tuple unpack: use a temp reg for the iterated value, then unpack */
            var_reg = alloc_reg(); /* temp — holds the array/tuple from iterator */
            if (general)
            {
                const LexerState after_lex = lexer_.save_state();
                const Token after_cur = current_;
                const Token after_prev = previous_;
                lexer_.restore_state(tgt_lex);
                current_ = tgt_cur;
                previous_ = tgt_prev;
                bool declared = false;
                star_index_ = -1;
                if (state_->parent != nullptr) /* at the top level the names are globals, as after any other loop */
                    scan_target_list(kTargetsLoopLocals, &declared);
                star_index_ = -1;
                lexer_.restore_state(after_lex);
                current_ = after_cur;
                previous_ = after_prev;
            }
            else if (unpack_base < 0)
            {
                for (int vi = 0; vi < var_count; vi++)
                {
                    add_local(var_names[vi]);
                    if ((unpack_copy || own_variable) && var_names[vi].type != TOK_UNDERSCORE)
                        state_->locals[state_->local_count - 1].name.length = 0;
                }
            }
        }

        /* Loop info */
        int loop_idx = state_->loop_depth++;
        enter_loop_regs();
        LoopInfo &loop = state_->loops[loop_idx];
        loop.break_count = 0;
        loop.drop_reg = made_by_call ? iter_reg : -1;
        loop.continue_count = 0;
        loop.continue_forward = false;
        loop.scoped = true;
        loop.scope_depth = state_->scope_depth;

        /* The step lives at the bottom (OP_FOR_NEXT): enter through a jump
        ** to it, which yields the first element or leaves at once. One
        ** dispatch per iteration instead of FOR_ITER + JMP. */
        loop.continue_forward = true;
        int entry_jump = state_->emitter.emit_jump(OP_JMP, 0, previous_.line);
        int loop_start = state_->emitter.current_offset();
        loop.start_offset = loop_start;
        if (outer_global >= 0)
            state_->emitter.emit_abx(OP_SETGLOBAL, var_reg, outer_global, previous_.line);

        if (general)
        {
            const LexerState after_lex = lexer_.save_state();
            const Token after_cur = current_;
            const Token after_prev = previous_;
            lexer_.restore_state(tgt_lex);
            current_ = tgt_cur;
            previous_ = tgt_prev;
            const int top = state_->next_reg;
            bool declared = false;
            star_index_ = -1;
            const int count = scan_target_list(kTargetsKeep, &declared);
            const bool comma_ended = previous_.type == TOK_COMMA;
            const int star = star_index_;
            star_index_ = -1;
            lexer_.restore_state(tgt_lex);
            current_ = tgt_cur;
            previous_ = tgt_prev;
            store_target_list(count == 1 && star < 0 && !comma_ended ? var_reg : unpack_to_temps(var_reg, count, star));
            state_->next_reg = top;
            lexer_.restore_state(after_lex);
            current_ = after_cur;
            previous_ = after_prev;
        }
        /* Plain names: the locals were added right after var_reg, so they
        ** are the registers OP_UNPACK writes. */
        else if (unpack)
        {
            if (!zip_spread)
                state_->emitter.emit_abc(OP_UNPACK, unpack_base >= 0 ? unpack_base : var_reg + 1, var_reg, var_count,
                                         previous_.line);
            if (unpack_copy) /* registers not consecutive: unpacked to the loop's own, copied out */
                for (int vi = 0; vi < var_count; vi++)
                {
                    if (unpack_outer[vi] >= 0)
                        emit_move(unpack_outer[vi], var_reg + 1 + vi);
                    else if (var_names[vi].type != TOK_UNDERSCORE) /* declared global */
                        state_->emitter.emit_abx(OP_SETGLOBAL, var_reg + 1 + vi,
                                                 find_or_add_global(var_names[vi].start, var_names[vi].length),
                                                 previous_.line);
                }
            if (unpack_globals)
                for (int vi = 0; vi < var_count; vi++)
                    if (var_names[vi].type != TOK_UNDERSCORE)
                        state_->emitter.emit_abx(OP_SETGLOBAL, var_reg + 1 + vi,
                                                 find_or_add_global(var_names[vi].start, var_names[vi].length),
                                                 previous_.line);
        }

        /* Body */
        colon_block();

        /* `continue` and the loop entry both land on the step. */
        for (int i = 0; i < loop.continue_count; i++)
            state_->emitter.patch_jump(loop.continues[i]);
        state_->emitter.patch_jump(entry_jump);
        if (zip_n > 0)
        {
            const int dst = !zip_spread ? var_reg : unpack_base >= 0 ? unpack_base : var_reg + 1;
            state_->emitter.emit_zip_next(dst, iter_reg,
                                          zip_n | (zip_counts ? ZIP_COUNTS : 0) | (zip_spread ? ZIP_SPREAD : 0),
                                          loop_start, for_line);
        }
        else
            state_->emitter.emit_for_next(var_reg, iter_reg, loop_start, for_line);
        const int to_else = check(TOK_ELSE) ? loop_ended() : -1;

        /* Patch breaks */
        for (int i = 0; i < loop.break_count; i++)
            state_->emitter.patch_jump(loop.breaks[i]);

        state_->loop_depth--;
        leave_loop_regs();
        leave_reserve_region();
        end_scope();
        release_regs_to(top_before);
        if (to_else >= 0)
            loop_else(to_else);
    }

    /* =========================================================
    ** return [expr]
    ** ========================================================= */

    void Compiler::return_statement()
    {
        if (state_->finally_depth > 0)
        {
            /* Inside try/finally: the value waits in the try's register while the finally body runs. */
            CompilerState::FinallyCtx &ctx = state_->finallies[state_->finally_depth - 1];
            if (check(TOK_NEWLINE) || check(TOK_EOF) || check(TOK_DEDENT) || check(TOK_SEMICOLON))
                state_->emitter.emit_abc(OP_LOADNIL, ctx.val_reg, 0, 0, previous_.line);
            else
            {
                int reg = tuple_expression(-1);
                emit_move(ctx.val_reg, reg);
                free_reg(reg);
            }
            ctx.saw_return = true;
            drop_iterators(ctx.loop_depth, previous_.line);
            finally_jump(2, previous_.line);
            return;
        }
        const bool bare = check(TOK_NEWLINE) || check(TOK_EOF) || check(TOK_DEDENT) || check(TOK_SEMICOLON);
        if (state_->is_init)
        {
            const int top = state_->next_reg;
            emit_init_return(bare ? -1 : tuple_expression(-1), previous_.line);
            state_->next_reg = top;
        }
        else if (bare)
        {
            /* return None */
            drop_iterators(0, previous_.line);
            close_captured_locals();
            state_->emitter.emit_abc(OP_RETURNNIL, 0, 1, 0, previous_.line);
        }
        else
        {
            int ret_rhs_start = state_->emitter.current_offset();
            int ret_jumps_before = state_->emitter.jump_count();
            static const int kMaxReturn = 8;
            int reg = tuple_needs_list(kMaxReturn) ? tuple_expression(-1) : expression(-1);

            /* Tuple return: return a, b, c
               Evaluate all expressions into temps FIRST, then move to R[0..N-1]
               to avoid clobbering locals used in subsequent expressions. */
            if (check(TOK_COMMA))
            {
                int tmps[kMaxReturn];
                int count = 0;
                tmps[count++] = reg; /* first expr already evaluated */

                while (count < kMaxReturn && match(TOK_COMMA)) /* more go in a list, see tuple_needs_list */
                    tmps[count++] = expression(-1);

                drop_iterators(0, previous_.line);
                close_captured_locals();

                /* Move all temps to R[0..count-1], or to new registers when one of them would be overwritten before it is read. */
                int from = 0;
                if (state_->max_reg < count) /* `return a, a, a`: more values than registers */
                    state_->max_reg = count;
                bool needs_move = false;
                for (int i = 0; i < count; i++)
                {
                    if (tmps[i] != i)
                    {
                        needs_move = true;
                        break;
                    }
                }
                
                if (needs_move)
                {
                    /* Detect register cycles: destination also used as source */
                    bool has_cycle = false;
                    for (int i = 0; i < count && !has_cycle; i++)
                    {
                        if (tmps[i] != i)
                        {
                            for (int j = 0; j < count; j++)
                            {
                                if (tmps[j] == i)
                                {
                                    has_cycle = true;
                                    break;
                                }
                            }
                        }
                    }
                    
                    if (has_cycle)
                    {
                        /* The values go side by side in registers of their own, and are returned from there. The registers
                        ** are reserved: fixed high ones lay past the frame, which in a generator is past its stack. */
                        from = state_->next_reg;
                        for (int i = 0; i < count; i++)
                            emit_move(alloc_reg(), tmps[i]);
                        state_->next_reg = from;
                    }
                    else
                    {
                        /* No cycles: straightforward forward moves are safe */
                        for (int i = 0; i < count; i++)
                        {
                            if (tmps[i] != i)
                                emit_move(i, tmps[i]);
                        }
                    }
                }
                state_->emitter.emit_abc(OP_RETURN, from, count, 0, previous_.line);
            }
            else
            {
                /* Write the value into R[0] from its producer instead of a
                ** MOVE — but never ahead of an OP_CLOSE: a captured R[0]
                ** must be closed over with its own value, not the result. */
                const int value_end = state_->emitter.current_offset();
                drop_iterators(0, previous_.line);
                bool any_captured = state_->emitter.current_offset() != value_end;
                for (int i = 0; i < state_->local_count; i++)
                    if (state_->locals[i].captured) any_captured = true;
                bool placed = !any_captured &&
                              retarget_last_producer(ret_rhs_start, ret_jumps_before, reg, 0);
                close_captured_locals();
                if (!placed && reg != 0) emit_move(0, reg);
                state_->emitter.emit_abc(OP_RETURN, 0, 1, 0, previous_.line);
                free_reg(reg);
            }
        }
    }

    /* =========================================================
    ** break / continue
    ** ========================================================= */

    bool Compiler::finally_crossing() const
    {
        return state_->finally_depth > 0 &&
               state_->finallies[state_->finally_depth - 1].loop_depth == state_->loop_depth;
    }

    /* Leaves the try body for its finally: the action in act_reg, a jump the finally body will be patched into. */
    void Compiler::finally_jump(int action, int line)
    {
        CompilerState::FinallyCtx &ctx = state_->finallies[state_->finally_depth - 1];
        if (ctx.jump_count >= 64)
        {
            error("Too many return, break or continue statements in one try/finally.");
            return;
        }
        state_->emitter.emit_asbx(OP_LOADI, ctx.act_reg, action, line);
        ctx.jumps[ctx.jump_count++] = state_->emitter.emit_jump(OP_JMP, 0, line);
    }

    void Compiler::emit_break(int line)
    {
        if (finally_crossing())
        {
            state_->finallies[state_->finally_depth - 1].saw_break = true;
            finally_jump(3, line);
            return;
        }
        LoopInfo &loop = state_->loops[state_->loop_depth - 1];
        if (loop.break_count >= 64)
        {
            error("Too many break statements in loop.");
            return;
        }
        if (loop.drop_reg >= 0)
            state_->emitter.emit_abc(OP_COLD, loop.drop_reg, 0, COLD_DROP_ITER, line);
        loop.breaks[loop.break_count++] = state_->emitter.emit_jump(OP_JMP, 0, line);
    }

    /* A `return` leaves these loops, the inner one first. */
    void Compiler::drop_iterators(int from_loop, int line)
    {
        for (int i = state_->loop_depth - 1; i >= from_loop; i--)
            if (state_->loops[i].drop_reg >= 0)
                state_->emitter.emit_abc(OP_COLD, state_->loops[i].drop_reg, 0, COLD_DROP_ITER, line);
    }

    void Compiler::emit_continue(int line)
    {
        if (finally_crossing())
        {
            state_->finallies[state_->finally_depth - 1].saw_continue = true;
            finally_jump(4, line);
            return;
        }
        LoopInfo &loop = state_->loops[state_->loop_depth - 1];
        if (loop.continue_forward)
        {
            if (loop.continue_count >= 64)
            {
                error("Too many continue statements in loop.");
                return;
            }
            loop.continues[loop.continue_count++] = state_->emitter.emit_jump(OP_JMP, 0, line);
            return;
        }
        state_->emitter.emit_loop(loop.start_offset, 0, line);
    }

    /* The return a finally body ends with when a `return` led into it. */
    void Compiler::emit_return_value(int val_reg, int line)
    {
        if (state_->finally_depth > 0)
        {
            CompilerState::FinallyCtx &outer = state_->finallies[state_->finally_depth - 1];
            emit_move(outer.val_reg, val_reg);
            outer.saw_return = true;
            finally_jump(2, line);
            return;
        }
        if (state_->is_init)
        {
            emit_init_return(val_reg, line);
            return;
        }
        drop_iterators(0, line);
        close_captured_locals();
        emit_move(0, val_reg);
        state_->emitter.emit_abc(OP_RETURN, 0, 1, 0, line);
    }

    /* `return` in __init__: the call gives the new object. A value other than None is an error when it runs. */
    void Compiler::emit_init_return(int val_reg, int line)
    {
        if (val_reg >= 0)
            state_->emitter.emit_abc(OP_COLD, val_reg, 0, COLD_INIT_RETURN, line);
        close_captured_locals();
        state_->emitter.emit_abc(OP_RETURN, 0, 1, 0, line);
    }

    void Compiler::break_statement()
    {
        if (state_->loop_depth == 0)
        {
            error("'break' outside loop.");
            return;
        }
        emit_break(previous_.line);
    }

    void Compiler::continue_statement()
    {
        if (state_->loop_depth == 0)
        {
            error("'continue' outside loop.");
            return;
        }
        emit_continue(previous_.line);
    }

    /* =========================================================
    ** try / except / else / finally, raise
    ** ========================================================= */

    void Compiler::add_handler(int start, int end, int target, int exc_reg, int close_reg)
    {
        CompilerState &st = *state_;
        if (st.handler_count == st.handler_capacity)
        {
            const int capacity = st.handler_capacity ? st.handler_capacity * 2 : 4;
            st.handlers = (CompilerState::HandlerRec *)zen_realloc(gc_, st.handlers,
                                                                   sizeof(CompilerState::HandlerRec) * st.handler_capacity,
                                                                   sizeof(CompilerState::HandlerRec) * capacity);
            st.handler_capacity = capacity;
        }
        st.handlers[st.handler_count++] = CompilerState::HandlerRec{start, end, target, exc_reg, close_reg};
    }

    /* Does the try statement starting at the ':' now current end in a finally clause? The tokens ahead are skipped, not compiled. */
    bool Compiler::try_has_finally()
    {
        const LexerState saved = lexer_.save_state();
        bool result = false;
        Token t = current_;
        for (;;)
        {
            t = lexer_.next_token();
            if (t.type == TOK_NEWLINE)
            {
                Token n = lexer_.next_token();
                if (n.type == TOK_INDENT)
                {
                    int depth = 1;
                    while (depth > 0)
                    {
                        n = lexer_.next_token();
                        if (n.type == TOK_INDENT) depth++;
                        else if (n.type == TOK_DEDENT) depth--;
                        else if (n.type == TOK_EOF || n.type == TOK_ERROR) goto done;
                    }
                    t = lexer_.next_token();
                }
                else
                    t = n;
            }
            else
            {
                while (t.type != TOK_NEWLINE && t.type != TOK_EOF && t.type != TOK_ERROR)
                    t = lexer_.next_token();
                t = lexer_.next_token();
            }
            if (t.type == TOK_FINALLY)
            {
                result = true;
                break;
            }
            if (t.type == TOK_EXCEPT || t.type == TOK_ELSE)
            {
                int d = 0;
                while (!(t.type == TOK_COLON && d == 0) && t.type != TOK_EOF && t.type != TOK_ERROR)
                {
                    if (is_open_bracket(t.type)) d++;
                    else if (is_close_bracket(t.type)) d--;
                    t = lexer_.next_token();
                }
                continue;
            }
            break;
        }
    done:
        lexer_.restore_state(saved);
        return result;
    }

    void Compiler::raise_statement()
    {
        const int line = previous_.line;
        if (check(TOK_NEWLINE) || check(TOK_EOF) || check(TOK_DEDENT) || check(TOK_SEMICOLON))
        {
            if (state_->except_depth == 0)
            {
                error("No active exception to re-raise.");
                return;
            }
            state_->emitter.emit_abc(OP_RAISE, state_->except_regs[state_->except_depth - 1], 1, 0, line);
            return;
        }
        const int top = state_->next_reg;
        int reg = expression(-1);
        if (match(TOK_FROM))
        {
            const int raised = alloc_reg(); /* not a variable: a class becomes its instance there */
            emit_move(raised, reg);
            reg = raised;
            state_->emitter.emit_abc(OP_COLD, reg, expression(-1), COLD_CAUSE, line);
        }
        state_->emitter.emit_abc(OP_RAISE, reg, 0, 0, line);
        state_->next_reg = top;
    }

    void Compiler::try_statement()
    {
        const int line = previous_.line;
        const int saved_reg = state_->next_reg;
        const bool has_finally = try_has_finally();
        enter_reserve_region(true); /* below val_reg and close_reg */

        const int val_reg = alloc_reg();
        int act_reg = -1;
        if (has_finally)
        {
            act_reg = alloc_reg();
            state_->emitter.emit_asbx(OP_LOADI, act_reg, 0, line);
        }
        const int close_reg = state_->next_reg;

        if (has_finally)
        {
            if (state_->finally_depth >= CompilerState::kMaxFinally)
            {
                error("try/finally nested too deeply.");
                return;
            }
            CompilerState::FinallyCtx &ctx = state_->finallies[state_->finally_depth++];
            ctx.act_reg = act_reg;
            ctx.val_reg = val_reg;
            ctx.loop_depth = state_->loop_depth;
            ctx.jump_count = 0;
            ctx.saw_return = ctx.saw_break = ctx.saw_continue = false;
        }

        /* A harmless instruction between whatever came before and the body: a call there reports
        ** its frame's ip as the instruction after it (the first of the body, but for this one), and
        ** the handler ranges are closed at the end, so that position would otherwise read as inside. */
        state_->emitter.emit_abc(OP_MOVE, val_reg, val_reg, 0, line);
        const int body_start = state_->emitter.current_offset();
        state_->try_body_depth++;
        colon_block();
        state_->try_body_depth--;
        const int body_end = state_->emitter.current_offset();
        const int over_handlers = state_->emitter.emit_jump(OP_JMP, 0, line);

        int end_jumps[32];
        int end_jump_count = 0;
        bool saw_except = false;
        if (check(TOK_EXCEPT))
        {
            saw_except = true;
            const int handler_target = state_->emitter.current_offset();
            add_handler(body_start, body_end, handler_target, val_reg, close_reg);
            bool caught_all = false;
            while (match(TOK_EXCEPT))
            {
                const int clause_line = previous_.line;
                int skip_clause = -1;
                if (caught_all)
                    error("A bare 'except:' must be the last clause.");
                if (!check(TOK_COLON))
                {
                    const int top = state_->next_reg;
                    int fn_reg = alloc_reg();
                    int exc_arg = alloc_reg();
                    int types_arg = alloc_reg();
                    state_->emitter.emit_abx(OP_GETGLOBAL, fn_reg, find_or_add_global("__exc_match__", 13), clause_line);
                    emit_move(exc_arg, val_reg);
                    int t = expression(types_arg);
                    if (t != types_arg)
                        emit_move(types_arg, t);
                    state_->emitter.emit_abc(OP_CALL, fn_reg, 2, 1, clause_line);
                    skip_clause = state_->emitter.emit_jump(OP_JMPIFNOT, fn_reg, clause_line);
                    state_->next_reg = top;
                }
                else
                    caught_all = true;

                begin_scope();
                Token outer_name;
                outer_name.length = 0;
                if (match_as())
                {
                    consume(TOK_IDENTIFIER, "Expected a name after 'as'.");
                    if (store_nonlocal(previous_, val_reg))
                        outer_name = previous_;
                    else
                    {
                        const int bound = add_local(previous_);
                        start_local(state_->local_count - 1);
                        emit_move(bound, val_reg);
                    }
                }
                if (state_->except_depth < 16)
                    state_->except_regs[state_->except_depth++] = val_reg;
                else
                    error("except clauses nested too deeply.");
                const int clause_start = state_->emitter.current_offset();
                colon_block();
                add_handler(clause_start, state_->emitter.current_offset(), -1, val_reg, close_reg);
                if (state_->except_depth > 0)
                    state_->except_depth--;
                if (outer_name.length)
                    del_nonlocal(outer_name);
                end_scope();
                if (end_jump_count < 32)
                    end_jumps[end_jump_count++] = state_->emitter.emit_jump(OP_JMP, 0, clause_line);
                else
                    error("Too many except clauses.");
                if (skip_clause >= 0)
                    state_->emitter.patch_jump(skip_clause);
            }
            if (!caught_all)
                state_->emitter.emit_abc(OP_RAISE, val_reg, 1, 0, line);
        }

        state_->emitter.patch_jump(over_handlers);
        bool saw_else = false;
        if (check(TOK_ELSE))
        {
            if (!saw_except)
                error("'else' needs an except clause.");
            advance();
            saw_else = true;
            colon_block();
        }
        const int protected_end = state_->emitter.current_offset();
        for (int i = 0; i < end_jump_count; i++)
            state_->emitter.patch_jump(end_jumps[i]);
        (void)saw_else;

        if (!has_finally)
        {
            if (!saw_except)
                error("A 'try' needs an 'except' or a 'finally' clause.");
            leave_reserve_region();
            release_regs_to(saved_reg);
            return;
        }

        /* The normal end of the body and of the clauses runs the finally body; an exception in any of them
        ** arrives at `catch_all` and runs it with act = 1. */
        CompilerState::FinallyCtx ctx = state_->finallies[state_->finally_depth - 1];
        state_->finally_depth--;
        const int to_finally = state_->emitter.emit_jump(OP_JMP, 0, line);
        const int catch_all = state_->emitter.current_offset();
        state_->emitter.emit_asbx(OP_LOADI, act_reg, 1, line);
        state_->emitter.patch_jump(to_finally);
        add_handler(body_start, protected_end, catch_all, val_reg, close_reg);
        for (int i = 0; i < ctx.jump_count; i++)
            state_->emitter.patch_jump(ctx.jumps[i]);

        consume(TOK_FINALLY, "Expected 'finally'.");
        colon_block();

        finally_dispatch(ctx, act_reg, val_reg, line);
        leave_reserve_region();
        release_regs_to(saved_reg);
    }

    /* What the finally body does after it: carry out the action that brought control here. */
    void Compiler::finally_dispatch(const CompilerState::FinallyCtx &ctx, int act_reg, int val_reg, int line)
    {
        const int saved_top = state_->next_reg;
        const int tmp = alloc_reg();
        state_->emitter.emit_asbx(OP_LOADI, tmp, 0, line);
        state_->emitter.emit_abc(OP_EQ, tmp, act_reg, tmp, line);
        const int normal = state_->emitter.emit_jump(OP_JMPIF, tmp, line);

        state_->emitter.emit_asbx(OP_LOADI, tmp, 1, line);
        state_->emitter.emit_abc(OP_EQ, tmp, act_reg, tmp, line);
        int not_raise = state_->emitter.emit_jump(OP_JMPIFNOT, tmp, line);
        state_->emitter.emit_abc(OP_RAISE, val_reg, 1, 0, line);
        state_->emitter.patch_jump(not_raise);

        if (ctx.saw_return)
        {
            state_->emitter.emit_asbx(OP_LOADI, tmp, 2, line);
            state_->emitter.emit_abc(OP_EQ, tmp, act_reg, tmp, line);
            int skip = state_->emitter.emit_jump(OP_JMPIFNOT, tmp, line);
            emit_return_value(val_reg, line);
            state_->emitter.patch_jump(skip);
        }
        if (ctx.saw_break)
        {
            state_->emitter.emit_asbx(OP_LOADI, tmp, 3, line);
            state_->emitter.emit_abc(OP_EQ, tmp, act_reg, tmp, line);
            int skip = state_->emitter.emit_jump(OP_JMPIFNOT, tmp, line);
            emit_break(line);
            state_->emitter.patch_jump(skip);
        }
        if (ctx.saw_continue)
        {
            state_->emitter.emit_asbx(OP_LOADI, tmp, 4, line);
            state_->emitter.emit_abc(OP_EQ, tmp, act_reg, tmp, line);
            int skip = state_->emitter.emit_jump(OP_JMPIFNOT, tmp, line);
            emit_continue(line);
            state_->emitter.patch_jump(skip);
        }
        state_->emitter.patch_jump(normal);
        state_->next_reg = saved_top;
    }

    /* Anything that rebinds the name in this file makes it not the builtin: a local or enclosing local, a `global`
    ** statement, a def or class of that name. A module-level `range = ...` assignment is not visible to a single pass
    ** and is not supported. */
    bool Compiler::name_is_rebound(const Token &name)
    {
        for (CompilerState *s = state_; s != nullptr; s = s->parent)
        {
            for (int i = s->local_count - 1; i >= 0; i--)
                if (identifiers_equal(s->locals[i].name, name))
                    return true;
        }
        return is_declared_global(name) || find_signature(nullptr, 0, name.start, name.length) ||
               find_sig_class(name.start, name.length);
    }

    /* current_ is `zip` / `enumerate`: reads the call into the 3n slots OP_ZIPNEXT steps, returns the first. */
    int Compiler::zip_call_arguments(int zip_n, bool zip_counts)
    {
        advance(); /* zip / enumerate */
        advance(); /* ( */
        const int iter_reg = alloc_reg();
        for (int k = 1; k < 3 * zip_n; k++)
            alloc_reg();
        auto argument = [&](int dst) {
            const int r = expression(-1);
            if (r != dst)
                emit_move(dst, r);
            free_reg(r);
        };
        if (zip_counts)
        {
            argument(iter_reg + 1);
            if (match(TOK_COMMA) && !check(TOK_RPAREN))
            {
                if (check(TOK_IDENTIFIER) && peek_token().type == TOK_EQ)
                {
                    advance(); /* start */
                    advance(); /* = */
                }
                argument(iter_reg);
                match(TOK_COMMA);
            }
            else
                state_->emitter.emit_asbx(OP_LOADI, iter_reg, 0, previous_.line);
        }
        else
        {
            for (int k = 0; k < zip_n; k++)
            {
                argument(iter_reg + k);
                match(TOK_COMMA);
            }
        }
        consume(TOK_RPAREN, "Expected ')' after the arguments.");
        for (int k = zip_n; k < 3 * zip_n; k++)
            state_->emitter.emit_abc(OP_LOADNIL, iter_reg + k, 0, 0, previous_.line);
        state_->next_reg = iter_reg + 3 * zip_n;
        return iter_reg;
    }

    /* `zip(a, ...)` or `enumerate(a[, start])` as the whole iterable of a `for`: the number of sources OP_ZIPNEXT
    ** steps, or 0 to call the builtin as in any other expression. In a comprehension the call ends at an `if`, a
    ** `for` or the closing bracket; in a statement, at the ':'. */
    int Compiler::builtin_zip_call_ahead(bool *counts, bool comprehension)
    {
        if (!check(TOK_IDENTIFIER))
            return 0;
        const Token name = current_;
        const bool zip = name.length == 3 && memcmp(name.start, "zip", 3) == 0;
        *counts = name.length == 9 && memcmp(name.start, "enumerate", 9) == 0;
        if ((!zip && !*counts) || name_is_rebound(name))
            return 0;

        LexerState saved_lex = lexer_.save_state();
        Token saved_cur = current_;
        Token saved_prev = previous_;
        advance();
        int args = 0;
        bool ok = check(TOK_LPAREN);
        if (ok)
        {
            advance();
            int depth = 0;
            bool at_start = true;
            for (;; advance())
            {
                if (check(TOK_EOF) || check(TOK_NEWLINE) || check(TOK_ERROR))
                {
                    ok = false;
                    break;
                }
                if (depth == 0 && check(TOK_RPAREN))
                    break;
                if (depth == 0 && at_start)
                {
                    args++;
                    at_start = false;
                    /* the one keyword taken here is enumerate's `start=` */
                    if (check(TOK_STAR) || check(TOK_DSTAR) ||
                        (check(TOK_IDENTIFIER) && peek_token().type == TOK_EQ &&
                         !(*counts && args == 2 && current_.length == 5 && memcmp(current_.start, "start", 5) == 0)))
                    {
                        ok = false;
                        break;
                    }
                }
                if (check(TOK_LPAREN) || check(TOK_LBRACKET) || check(TOK_LBRACE))
                    depth++;
                else if (check(TOK_RPAREN) || check(TOK_RBRACKET) || check(TOK_RBRACE))
                    depth--;
                else if (depth == 0 && check(TOK_FOR))
                {
                    ok = false; /* a generator expression */
                    break;
                }
                else if (depth == 0 && check(TOK_COMMA))
                    at_start = true;
            }
            if (ok)
            {
                advance();
                ok = comprehension ? (check(TOK_IF) || check(TOK_FOR) || check(TOK_RBRACKET) || check(TOK_RBRACE) ||
                                      check(TOK_RPAREN))
                                   : check(TOK_COLON);
            }
        }
        lexer_.restore_state(saved_lex);
        current_ = saved_cur;
        previous_ = saved_prev;
        if (!ok || args < 1 || args > (*counts ? 2 : 8))
            return 0;
        return *counts ? 2 : args;
    }

    bool Compiler::builtin_range_call_ahead()
    {
        if (!check(TOK_IDENTIFIER) || current_.length != 5 ||
            memcmp(current_.start, "range", 5) != 0 || name_is_rebound(current_))
            return false;

        /* Shape: `range(` with plain positional arguments — no spread, no
        ** keyword — closed on the same logical line. */
        LexerState saved_lex = lexer_.save_state();
        Token saved_cur = current_;
        Token saved_prev = previous_;
        advance();
        bool ok = check(TOK_LPAREN);
        if (ok)
        {
            int depth = 0;
            for (;;)
            {
                advance();
                if (check(TOK_EOF) || check(TOK_NEWLINE) || check(TOK_ERROR))
                {
                    ok = false;
                    break;
                }
                if (check(TOK_LPAREN) || check(TOK_LBRACKET) || check(TOK_LBRACE))
                    depth++;
                else if (check(TOK_RPAREN) || check(TOK_RBRACKET) || check(TOK_RBRACE))
                {
                    if (depth == 0)
                        break;
                    depth--;
                }
                else if (depth == 0 && (check(TOK_STAR) || check(TOK_DSTAR) || check(TOK_EQ)))
                {
                    ok = false;
                    break;
                }
            }
        }
        if (ok) /* `range(3) if c else ()`, `range(3)[1:]`: the call is only a part of what is iterated */
        {
            advance();
            ok = check(TOK_COLON);
        }
        lexer_.restore_state(saved_lex);
        current_ = saved_cur;
        previous_ = saved_prev;
        return ok;
    }

    /* =========================================================
    ** pass — do nothing (empty body placeholder)
    ** ========================================================= */

    void Compiler::pass_statement()
    {
        /* Nothing to emit */
    }

    /* =========================================================
    ** assert expr [, msg]
    ** ========================================================= */

    void Compiler::assert_statement()
    {
        int saved = state_->next_reg;
        int cond = expression(-1);
        int msg  = alloc_reg();
        if (match(TOK_COMMA))
        {
            int v = expression(msg);
            if (v != msg) emit_move(msg, v);
        }
        else
        {
            state_->emitter.emit_abc(OP_LOADNIL, msg, 0, 0, previous_.line);
        }
        state_->emitter.emit_abc(OP_ASSERT, cond, msg, 0, previous_.line);
        free_reg(msg);
        free_reg(cond);
        state_->next_reg = saved;
    }

    /* =========================================================
    ** del expr[key], obj.name, name
    ** ========================================================= */

    void Compiler::del_statement()
    {
        do
            del_target();
        while (match(TOK_COMMA) && !check(TOK_NEWLINE) && !check(TOK_SEMICOLON) && !check(TOK_EOF));
    }

    /* `del x`: the variable has no value from here on. A read below asks (need_value); a global always does. */
    bool Compiler::del_name()
    {
        if (!check(TOK_IDENTIFIER))
            return false;
        const TokenType next = peek_token().type;
        if (next != TOK_NEWLINE && next != TOK_SEMICOLON && next != TOK_COMMA && next != TOK_EOF && next != TOK_DEDENT &&
            next != TOK_RPAREN && next != TOK_RBRACKET)
            return false;
        advance();
        const Token name = previous_;
        const int reg = is_declared_global(name) ? -1 : resolve_local(state_, name);
        if (reg >= 0)
        {
            has_nested_ = true; /* named_variable looks at `unset` */
            for (int i = 0; i < state_->local_count; i++)
                if (Local &l = state_->locals[i]; l.reg == reg)
                {
                    if (l.unset || (l.late && is_unsure_read(name)))
                        need_value(reg, name, COLD_NEED_LOCAL);
                    l.unset = true;
                }
            state_->emitter.emit_abc(OP_COLD, reg, 0, COLD_UNSET, name.line);
            return true;
        }
        if (is_nonlocal(name))
        {
            del_nonlocal(name);
            return true;
        }
        if (state_->parent != nullptr && !is_declared_global(name))
        {
            error("'del' of a name takes a variable of the function itself, or one it declares global.");
            return true;
        }
        const int none = alloc_reg();
        state_->emitter.emit_abc(OP_COLD, none, 0, COLD_UNSET, name.line);
        state_->emitter.emit_abx(OP_SETGLOBAL, none, find_or_add_global(name.start, name.length), name.line);
        free_reg(none);
        return true;
    }

    /* The reads that are compiled after this one look whether the variable has a value, also in the function it is of. */
    void Compiler::del_nonlocal(const Token &name)
    {
        const int none = alloc_reg();
        state_->emitter.emit_abc(OP_COLD, none, 0, COLD_UNSET, name.line);
        store_nonlocal(name, none);
        free_reg(none);
        has_nested_ = true;
        for (CompilerState *s = state_->parent; s; s = s->parent)
            for (int i = s->local_count - 1; i >= 0; i--)
                if (identifiers_equal(s->locals[i].name, name))
                {
                    s->locals[i].late = s->locals[i].unset = true;
                    return;
                }
    }

    void Compiler::del_target()
    {
        if (del_name())
            return;
        if (target_group_ahead()) /* del (a, b[0]) */
        {
            advance();
            do
                del_target();
            while (match(TOK_COMMA) && !check(TOK_RPAREN) && !check(TOK_RBRACKET));
            if (!match(TOK_RPAREN) && !match(TOK_RBRACKET))
                error_at_current("Expected a closing bracket after the targets.");
            return;
        }
        /* `del obj.name` ends in `. identifier` and `del a[k]` in `[ ... ]`: found by a scan ahead. */
        const char *last_dot = nullptr;
        const char *last_open = nullptr;
        {
            const LexerState saved_lex = lexer_.save_state();
            const Token saved_cur = current_;
            const Token saved_prev = previous_;
            int depth = 0;
            TokenType t1 = TOK_EOF, t2 = TOK_EOF;
            const char *dot_at = nullptr;
            const char *open_at = nullptr;
            bool closes_target = false;
            for (Token t = current_; t.type != TOK_EOF; t = lexer_.next_token())
            {
                if (depth == 0 && (t.type == TOK_NEWLINE || t.type == TOK_SEMICOLON || t.type == TOK_COMMA))
                    break;
                const int before = depth;
                if (t.type == TOK_LPAREN || t.type == TOK_LBRACKET || t.type == TOK_LBRACE)
                    depth++;
                else if ((t.type == TOK_RPAREN || t.type == TOK_RBRACKET || t.type == TOK_RBRACE) && --depth < 0)
                    break; /* of `del (a, b)` */
                t2 = t1;
                t1 = t.type;
                if (depth == 0 && t.type == TOK_DOT)
                    dot_at = t.start;
                if (before == 0)
                {
                    if (t.type == TOK_LBRACKET)
                        open_at = t.start;
                    closes_target = false;
                }
                else if (depth == 0 && t.type == TOK_RBRACKET)
                    closes_target = true;
            }
            if (t2 == TOK_DOT && t1 == TOK_IDENTIFIER)
                last_dot = dot_at;
            else if (closes_target)
                last_open = open_at;
            lexer_.restore_state(saved_lex);
            current_ = saved_cur;
            previous_ = saved_prev;
        }
        if (last_dot)
        {
            del_stop_at_ = last_dot;
            int obj = parse_precedence(PREC_CALL, -1);
            del_stop_at_ = nullptr;
            consume(TOK_DOT, "Expected '.' in 'del' target.");
            consume(TOK_IDENTIFIER, "Expected attribute name after '.'.");
            const int name_ki = state_->emitter.add_string_constant(previous_.start, previous_.length);
            if (name_ki > 0xFFFF)
                error("Too many constants.");
            else
                state_->emitter.emit_abx(OP_DELFIELD, obj, name_ki, previous_.line);
            free_reg(obj);
            return;
        }

        /* `del target[key]`: the container is everything before the last '[' of the target */
        int container;
        if (last_open)
        {
            del_stop_at_ = last_open;
            container = parse_precedence(PREC_CALL, -1);
            del_stop_at_ = nullptr;
        }
        else
            container = parse_precedence(PREC_CALL + 1, -1);

        consume(TOK_LBRACKET, "Expected '[' after 'del' target.");
        int key = check(TOK_COLON) ? -1 : expression(-1);
        if (check(TOK_COLON) && slice_in_tuple_ahead())
            key = slice_object(key);
        else if (check(TOK_COLON))
        {
            const int base = slice_operands(key);
            state_->emitter.emit_abc(OP_COLD, container, base, COLD_DEL_SLICE, previous_.line);
            state_->next_reg = base;
            free_reg(container);
            return;
        }
        key = subscript_tuple_tail(key);
        consume(TOK_RBRACKET, "Expected ']' after index.");
        state_->emitter.emit_abc(OP_DELINDEX, container, key, 0, previous_.line);
        free_reg(key);
        free_reg(container);
    }

    /* =========================================================
    ** print(args) — built-in statement (temporary)
    ** ========================================================= */

    static bool is_open_bracket(TokenType t)
    {
        return t == TOK_LPAREN || t == TOK_LBRACKET || t == TOK_LBRACE;
    }

    static bool is_close_bracket(TokenType t)
    {
        return t == TOK_RPAREN || t == TOK_RBRACKET || t == TOK_RBRACE;
    }

    /* `print(...)` and nothing after it, with print still the builtin. Otherwise it is a name: `print(x) or f()`. */
    bool Compiler::print_statement_ahead()
    {
        Token name = current_;
        name.type = TOK_IDENTIFIER;
        /* a slot that does not hold the builtin was made by `print = f` */
        const int slot = find_global_slot(name.start, name.length);
        if (name_is_rebound(name) || (slot >= 0 && !vm_->is_late_builtin(vm_->get_global(slot))))
            return false;
        const LexerState ls = lexer_.save_state();
        int depth = 0;
        TokenType t;
        do
        {
            t = lexer_.next_token().type;
            depth += is_open_bracket(t) ? 1 : is_close_bracket(t) ? -1 : 0;
        } while (depth > 0 && t != TOK_EOF && t != TOK_ERROR);
        if (depth == 0)
            t = lexer_.next_token().type;
        lexer_.restore_state(ls);
        /* an error in the arguments is best told by the statement */
        return t == TOK_NEWLINE || t == TOK_SEMICOLON || t == TOK_EOF || t == TOK_ERROR || t == TOK_DEDENT;
    }

    void Compiler::print_statement()
    {
        consume(TOK_LPAREN, "Expected '(' after 'print'.");

        if (check(TOK_RPAREN))
        {
            /* print() — just newline */
            advance();
            int reg = alloc_reg();
            state_->emitter.emit_abc(OP_PRINT, reg, 1, 1, previous_.line); /* C=1: no value */
            free_reg(reg);
            return;
        }

        /* Values first, then `sep=` / `end=` keywords (any order); all the
        ** registers stay live until everything is emitted. */
        int saved_next = state_->next_reg;
        static const int kMaxPrintArgs = 64;
        int vals[kMaxPrintArgs];
        bool starred[kMaxPrintArgs];
        bool any_star = false;
        int nvals = 0;
        int sep_reg = -1, end_reg = -1, file_reg = -1;
        do
        {
            if (next_is_keyword_arg())
            {
                Token kw = current_;
                advance(); /* name */
                advance(); /* '=' */
                int r = expression(-1);
                if (kw.length == 3 && memcmp(kw.start, "sep", 3) == 0)
                    sep_reg = r;
                else if (kw.length == 3 && memcmp(kw.start, "end", 3) == 0)
                    end_reg = r;
                else if (kw.length == 4 && memcmp(kw.start, "file", 4) == 0)
                    file_reg = r;
                else if (kw.length == 5 && memcmp(kw.start, "flush", 5) == 0)
                    continue; /* the output is not held back */
                else
                    error("print() only accepts the keywords sep=, end=, file= and flush=.");
                continue;
            }
            if (nvals >= kMaxPrintArgs)
            {
                error("Too many arguments to print().");
                return;
            }
            starred[nvals] = match(TOK_STAR); /* print(*xs): each item of xs is one value (bug 170) */
            any_star = any_star || starred[nvals];
            vals[nvals] = expression(-1);
            if (starred[nvals]) /* a copy: the __str__ of an item may change the list */
            {
                const int own = alloc_reg();
                state_->emitter.emit_abc(OP_NEWARRAY, own, 0, 0, previous_.line);
                state_->emitter.emit_abc(OP_COLD, own, vals[nvals], COLD_EXTEND, previous_.line);
                vals[nvals] = own;
            }
            nvals++;
        } while (match(TOK_COMMA) && !check(TOK_RPAREN));
        consume(TOK_RPAREN, "Expected ')' after print arguments.");

        /* One value alone (C=2), or written to file=. */
        auto print_value = [&](int reg, int line) {
            if (file_reg < 0)
            {
                state_->emitter.emit_abc(OP_PRINT, reg, 0, 2, line);
                return;
            }
            const int top = state_->next_reg;
            const int fn_reg = alloc_reg();
            const int value_arg = alloc_reg();
            const int file_arg = alloc_reg();
            state_->emitter.emit_abx(OP_GETGLOBAL, fn_reg, find_or_add_global("__print_to__", 12), line);
            emit_move(value_arg, reg);
            emit_move(file_arg, file_reg);
            state_->emitter.emit_abc(OP_CALL, fn_reg, 2, 1, line);
            state_->next_reg = top;
        };
        if (file_reg >= 0 && end_reg < 0)
        {
            end_reg = alloc_reg();
            state_->emitter.emit_abx(OP_LOADK, end_reg, state_->emitter.add_string_constant("\n", 1), previous_.line);
        }

        if (any_star)
        {
            /* How many values there are is known only when it runs: each one is printed alone (C=2), with the
            ** separator before it once a value has been printed (a flag register). A starred argument is a loop
            ** over its iterable, compiled as a `for` is (iterable, index, item; FOR_NEXT at the bottom). */
            const int line = previous_.line;
            if (sep_reg < 0)
            {
                sep_reg = alloc_reg();
                state_->emitter.emit_abx(OP_LOADK, sep_reg, state_->emitter.add_string_constant(" ", 1), line);
            }
            const int printed = alloc_reg();
            state_->emitter.emit_abc(OP_LOADBOOL, printed, 0, 0, line);
            auto print_one = [&](int reg) {
                const int skip = state_->emitter.emit_jump(OP_JMPIFNOT, printed, line);
                print_value(sep_reg, line);
                state_->emitter.patch_jump(skip);
                state_->emitter.emit_abc(OP_LOADBOOL, printed, 1, 0, line);
                print_value(reg, line);
            };
            for (int i = 0; i < nvals; i++)
            {
                if (!starred[i])
                {
                    print_one(vals[i]);
                    continue;
                }
                const int top = state_->next_reg;
                const int iter_reg = alloc_reg();
                emit_move(iter_reg, vals[i]);
                const int idx_reg = alloc_reg(); /* iter_reg + 1, FOR_NEXT's position */
                state_->emitter.emit_asbx(OP_LOADI, idx_reg, 0, line);
                const int item = alloc_reg();
                const int entry = state_->emitter.emit_jump(OP_JMP, 0, line);
                const int body = state_->emitter.current_offset();
                print_one(item);
                state_->emitter.patch_jump(entry);
                state_->emitter.emit_for_next(item, iter_reg, body, line);
                state_->next_reg = top;
            }
            if (end_reg >= 0)
                print_value(end_reg, line);
            else
                state_->emitter.emit_abc(OP_PRINT, 0, 1, 1, line); /* just the newline */
        }
        else if (sep_reg < 0 && end_reg < 0)
        {
            for (int i = 0; i < nvals; i++)
                state_->emitter.emit_abc(OP_PRINT, vals[i], i == nvals - 1 ? 1 : 0, 0, previous_.line);
        }
        else
        {
            /* C=2: the value alone; the separator and the end are printed as
            ** values themselves (a string prints raw). */
            int space_reg = -1;
            if (sep_reg < 0 && nvals > 1)
            {
                space_reg = alloc_reg();
                int ki = state_->emitter.add_string_constant(" ", 1);
                state_->emitter.emit_abx(OP_LOADK, space_reg, ki, previous_.line);
                sep_reg = space_reg;
            }
            for (int i = 0; i < nvals; i++)
            {
                print_value(vals[i], previous_.line);
                if (i < nvals - 1)
                    print_value(sep_reg, previous_.line);
            }
            if (end_reg >= 0)
                print_value(end_reg, previous_.line);
            else
                state_->emitter.emit_abc(OP_PRINT, 0, 1, 1, previous_.line); /* just the newline */
        }
        state_->next_reg = saved_next;
    }

    /* =========================================================
    ** Expression statement (assignment or bare expression)
    ** ========================================================= */

    bool Compiler::declare_function_local(const Token &name)
    {
        if (state_->parent == nullptr || name.type == TOK_UNDERSCORE ||
            resolve_local(state_, name) != -1 || is_declared_global(name))
            return false;
        add_function_local(name);
        start_local(state_->local_count - 1);
        return true;
    }

    void Compiler::store_to_lhs(const Token &name, int src_reg)
    {
        /* Unpacked values have no single constructor expression behind
        ** them: an inferred class on the target is dropped. */
        last_expr_ctor_valid_ = false;
        int local = resolve_local(state_, name);
        if (local != -1)
        {
            if (local != src_reg) emit_move(local, src_reg);
            infer_assigned_class_local(local);
            has_value(local);
            return;
        }
        int upval = resolve_upvalue(state_, name);
        if (upval != -1)
        {
            state_->emitter.emit_abc(OP_SETUPVAL, src_reg, upval, 0, name.line);
            return;
        }
        /* Global */
        int gidx = find_or_add_global(name.start, name.length);
        state_->emitter.emit_abx(OP_SETGLOBAL, src_reg, gidx, name.line);
        note_global_written_in_function(gidx);
        infer_assigned_class_global(gidx);
    }

    static const int kMaxAssignTargets = 64;

    static bool is_target_end(TokenType t)
    {
        return t == TOK_COMMA || t == TOK_EQ || t == TOK_COLON || t == TOK_RPAREN || t == TOK_RBRACKET ||
               t == TOK_IN || t == TOK_NEWLINE || t == TOK_EOF || t == TOK_SEMICOLON;
    }

    bool Compiler::assignment_ahead()
    {
        const LexerState ls = lexer_.save_state();
        int depth = 0;
        bool found = false;
        for (Token t = current_;; t = lexer_.next_token())
        {
            if (t.type == TOK_EOF || t.type == TOK_ERROR || t.type == TOK_NEWLINE || t.type == TOK_SEMICOLON)
                break;
            if (is_open_bracket(t.type))
                depth++;
            else if (is_close_bracket(t.type))
                depth--;
            else if (depth == 0 && t.type == TOK_EQ)
            {
                found = true;
                break;
            }
        }
        lexer_.restore_state(ls);
        return found;
    }

    /* 0: not a chain, or one the single-assignment code handles; 1: a chain of plain names; 2: a chain with a
    ** subscript, an attribute or a list of names for a target */
    int Compiler::chain_assign_kind(int *equals_out)
    {
        const LexerState ls = lexer_.save_state();
        int depth = 0;
        int equals = 0;
        int segment_tokens = 0;
        bool complex = false;
        bool listed = false;
        bool comma = false;
        bool malformed = false;
        /* a single assignment: how many loads the target takes and whether either side calls */
        int dots = 0, subscripts = 0;
        bool lhs_calls = false, rhs_calls = false, lhs_ends_in_subscript = false, lhs_listed = false;
        Token last = current_;
        for (Token t = current_;; last = t, t = lexer_.next_token())
        {
            if (t.type == TOK_EOF || t.type == TOK_ERROR || t.type == TOK_NEWLINE || t.type == TOK_SEMICOLON)
                break;
            if (depth == 0 && (t.type == TOK_COLON || t.type == TOK_LAMBDA))
                break;
            if (t.type == TOK_LPAREN)
                (equals ? rhs_calls : lhs_calls) = true;
            if (equals == 0 && depth == 0)
            {
                dots += t.type == TOK_DOT;
                subscripts += t.type == TOK_LBRACKET;
                if (t.type == TOK_EQ)
                {
                    lhs_ends_in_subscript = last.type == TOK_RBRACKET;
                    lhs_listed = comma;
                }
            }
            if (depth == 0 && t.type == TOK_EQ)
            {
                if (malformed || segment_tokens == 0)
                {
                    equals = 0;
                    break;
                }
                complex = complex || segment_tokens != 1;
                listed = listed || comma;
                comma = false;
                malformed = false;
                equals++;
                segment_tokens = 0;
                continue;
            }
            if (is_open_bracket(t.type))
                depth++;
            else if (is_close_bracket(t.type))
                depth--;
            else if (depth == 0 && t.type == TOK_COMMA)
                comma = true;
            else if (depth == 0 && t.type != TOK_IDENTIFIER && t.type != TOK_SELF && t.type != TOK_DOT &&
                     t.type != TOK_UNDERSCORE &&
                     !(t.type == TOK_STAR && (segment_tokens == 0 || last.type == TOK_COMMA)))
                malformed = true;
            segment_tokens++;
        }
        lexer_.restore_state(ls);
        *equals_out = equals;
        /* `v[f()] = g()`: Python runs the right-hand side first, then the container and the index. One pass has the
        ** target's code before it sees the `=`, so such a statement takes the same route as a chain. */
        if (equals == 1 && !lhs_listed && (lhs_calls || rhs_calls) &&
            (lhs_ends_in_subscript || dots >= 2 || (dots == 1 && (subscripts > 0 || lhs_calls))))
            return 2;
        if (equals < 2)
            return 0;
        return complex || listed ? 2 : 1;
    }

    /* `t1 = t2 = value`: the value first, then the targets left to right, as CPython does */
    void Compiler::chain_assignment(int equals)
    {
        int saved = state_->next_reg;
        const LexerState start_lex = lexer_.save_state();
        const Token start_cur = current_;
        const Token start_prev = previous_;
        bool declared = false;
        bool listed = false;
        for (int k = 0; k < equals && !abort_parse_; k++)
        {
            star_index_ = -1;
            target_depth_ = 0;
            const bool bracketed = target_group_ahead();
            listed = scan_target_list(kTargetsFunctionLocals, &declared) > 1 || bracketed ||
                     previous_.type == TOK_COMMA || listed;
            consume(TOK_EQ, "Expected '=' in chained assignment.");
        }
        if (abort_parse_)
        {
            state_->next_reg = saved;
            return;
        }
        if (declared)
            saved = state_->next_reg;
        int value = tuple_expression(-1);
        if (listed && is_local_reg(value))
        {
            /* `a, b = c = a`: the first targets may write the variable the value is read from */
            const int held = alloc_reg();
            emit_move(held, value);
            value = held;
        }
        const LexerState end_lex = lexer_.save_state();
        const Token end_cur = current_;
        const Token end_prev = previous_;
        lexer_.restore_state(start_lex);
        current_ = start_cur;
        previous_ = start_prev;
        for (int k = 0; k < equals && !abort_parse_; k++)
        {
            const LexerState target_lex = lexer_.save_state();
            const Token target_cur = current_;
            const Token target_prev = previous_;
            star_index_ = -1;
            target_depth_ = 0;
            const int count = scan_target_list(kTargetsKeep, &declared);
            const int star = star_index_;
            const bool lone = count == 1 && star < 0 && previous_.type != TOK_COMMA;
            star_index_ = -1;
            lexer_.restore_state(target_lex);
            current_ = target_cur;
            previous_ = target_prev;
            if (abort_parse_)
                break;
            const int top = state_->next_reg;
            store_target_list(lone ? value : unpack_to_temps(value, count, star));
            state_->next_reg = top;
            consume(TOK_EQ, "Expected '=' in chained assignment.");
        }
        lexer_.restore_state(end_lex);
        current_ = end_cur;
        previous_ = end_prev;
        state_->next_reg = saved;
    }

    /* The values ahead, up to the end of the statement, cannot each go to a register of their own: one of them is
    ** starred, there is a comma after the last, or they are more than max_items. */
    bool Compiler::tuple_needs_list(int max_items)
    {
        if (check(TOK_STAR))
            return true;
        const LexerState ls = lexer_.save_state();
        int depth = 0, commas = 0;
        bool needs = false;
        TokenType last = TOK_EOF;
        for (Token t = current_; !needs; last = t.type, t = lexer_.next_token())
        {
            if (t.type == TOK_EOF || t.type == TOK_ERROR ||
                (depth == 0 && (t.type == TOK_NEWLINE || t.type == TOK_SEMICOLON || t.type == TOK_EQ)))
            {
                needs = depth == 0 && last == TOK_COMMA;
                break;
            }
            if (is_open_bracket(t.type))
                depth++;
            else if (is_close_bracket(t.type))
                depth--;
            else if (depth == 0 && t.type == TOK_COMMA)
                needs = ++commas >= max_items;
            else if (depth == 0 && t.type == TOK_STAR && last == TOK_COMMA)
                needs = true;
        }
        lexer_.restore_state(ls);
        return needs;
    }

    Token Compiler::peek_token()
    {
        const LexerState ls = lexer_.save_state();
        const Token t = lexer_.next_token();
        lexer_.restore_state(ls);
        return t;
    }

    bool Compiler::target_group_ahead()
    {
        if (!check(TOK_LPAREN) && !check(TOK_LBRACKET))
            return false;
        const bool paren = check(TOK_LPAREN);
        const LexerState ls = lexer_.save_state();
        int depth = 1;
        bool comma = false;
        for (;;)
        {
            const Token t = lexer_.next_token();
            if (t.type == TOK_EOF || t.type == TOK_ERROR)
            {
                depth = -1;
                break;
            }
            if (is_open_bracket(t.type))
                depth++;
            else if (is_close_bracket(t.type) && --depth == 0)
                break;
            else if (depth == 1 && t.type == TOK_COMMA)
                comma = true;
        }
        /* `(a)` is only a parenthesised target; `(a,)` and `[a]` unpack. */
        const bool group = depth == 0 && (!paren || comma) && is_target_end(lexer_.next_token().type);
        lexer_.restore_state(ls);
        return group;
    }

    /* `(a, b) = ...` / `[a, b] = ...` at the start of a statement: a bracketed
    ** target list followed directly by '='. */
    bool Compiler::group_assign_ahead()
    {
        if (!check(TOK_LPAREN) && !check(TOK_LBRACKET))
            return false;
        const bool paren = check(TOK_LPAREN);
        const LexerState ls = lexer_.save_state();
        int depth = 1;
        bool comma = false;
        for (;;)
        {
            const Token t = lexer_.next_token();
            if (t.type == TOK_EOF || t.type == TOK_ERROR)
            {
                depth = -1;
                break;
            }
            if (is_open_bracket(t.type))
                depth++;
            else if (is_close_bracket(t.type) && --depth == 0)
                break;
            else if (depth == 1 && t.type == TOK_COMMA)
                comma = true;
        }
        const bool group = depth == 0 && (!paren || comma) && lexer_.next_token().type == TOK_EQ;
        lexer_.restore_state(ls);
        return group;
    }

    void Compiler::skip_target()
    {
        int depth = 0;
        while (!check(TOK_EOF))
        {
            const TokenType t = current_.type;
            if (is_open_bracket(t))
                depth++;
            else if (is_close_bracket(t))
            {
                if (depth == 0)
                    break;
                depth--;
            }
            else if (depth == 0 && is_target_end(t))
                break;
            advance();
        }
    }

    int Compiler::scan_target_list(int declare, bool *declared)
    {
        int count = 0;
        for (;;)
        {
            if (match(TOK_STAR))
            {
                /* `a, *rest = seq`: one starred target takes whatever the others leave */
                if (star_index_ >= 0 || target_depth_ > 0)
                    error("Only one starred target is allowed, and not inside brackets.");
                else
                    star_index_ = count;
            }
            if (is_target_end(current_.type) || is_close_bracket(current_.type))
            {
                error_at_current("Expected an assignment target.");
                return count;
            }
            if (target_group_ahead())
            {
                advance();
                target_depth_++;
                scan_target_list(declare, declared);
                target_depth_--;
                if (!match(TOK_RPAREN) && !match(TOK_RBRACKET))
                    error_at_current("Expected a closing bracket after the targets.");
            }
            else
            {
                const Token first = current_;
                const bool plain = (first.type == TOK_IDENTIFIER || first.type == TOK_UNDERSCORE) &&
                                   is_target_end(peek_token().type);
                if (plain && declare == kTargetsFunctionLocals && declare_function_local(first))
                    *declared = true;
                else if (plain && declare == kTargetsFresh)
                    add_local(first);
                else if (plain && declare == kTargetsLoopLocals)
                {
                    /* in a function the names outlive the loop: function locals, not the loop's own */
                    if (state_->parent == nullptr || first.type != TOK_IDENTIFIER)
                        add_local(first);
                    else if (!is_declared_global(first)) /* else each iteration stores it where `global` or `nonlocal` says */
                        declare_function_local(first);
                    *declared = true;
                }
                skip_target();
            }
            count++;
            if (abort_parse_ || !match(TOK_COMMA) || is_target_end(current_.type))
                break;
        }
        return count;
    }

    int Compiler::unpack_to_temps(int src, int count, int star)
    {
        const int base = alloc_reg();
        for (int j = 1; j < count; j++)
            alloc_reg();
        if (star < 0)
            state_->emitter.emit_abc(OP_UNPACK, base, src, count, previous_.line);
        else
        {
            const int cfg = alloc_reg();
            state_->emitter.emit_asbx(OP_LOADI, cfg, count * 256 + star, previous_.line);
            state_->emitter.emit_abc(OP_UNPACK_STAR, base, src, cfg, previous_.line);
            free_reg(cfg);
        }
        return base;
    }

    bool Compiler::for_targets_complex()
    {
        const LexerState ls = lexer_.save_state();
        int depth = 0;
        int commas = 0;
        bool complex = false;
        for (Token t = current_;; t = lexer_.next_token())
        {
            if (t.type == TOK_EOF || t.type == TOK_ERROR || t.type == TOK_NEWLINE || t.type == TOK_COLON)
                break;
            if (t.type == TOK_COMMA && ++commas == 8)
                complex = true; /* the tables of plain names hold 8 */
            if (t.type == TOK_IN && depth == 0)
                break;
            if (t.type == TOK_DOT || t.type == TOK_LBRACKET || t.type == TOK_STAR || t.type == TOK_LPAREN || is_nonlocal(t))
                complex = true;
            if (is_open_bracket(t.type))
                depth++;
            else if (is_close_bracket(t.type))
                depth--;
        }
        lexer_.restore_state(ls);
        return complex;
    }

    void Compiler::skip_for_targets()
    {
        int depth = 0;
        while (!check(TOK_EOF) && !check(TOK_NEWLINE) && !(depth == 0 && check(TOK_IN)))
        {
            if (is_open_bracket(current_.type))
                depth++;
            else if (is_close_bracket(current_.type))
                depth--;
            advance();
        }
    }

    void Compiler::store_target_list(int src_base)
    {
        for (int i = 0;; i++)
        {
            match(TOK_STAR);
            store_one_target(src_base + i);
            if (abort_parse_ || !match(TOK_COMMA) || is_target_end(current_.type))
                break;
        }
    }

    void Compiler::store_one_target(int src)
    {
        if (!target_group_ahead())
        {
            store_target(src);
            return;
        }
        advance();
        const LexerState ls = lexer_.save_state();
        const Token cur = current_;
        const Token prev = previous_;
        bool declared = false;
        const int saved_star = star_index_;
        const int count = scan_target_list(kTargetsKeep, &declared);
        star_index_ = saved_star;
        lexer_.restore_state(ls);
        current_ = cur;
        previous_ = prev;
        if (abort_parse_)
            return;

        const int top = state_->next_reg;
        store_target_list(unpack_to_temps(src, count));
        state_->next_reg = top;
        if (!match(TOK_RPAREN) && !match(TOK_RBRACKET))
            error_at_current("Expected a closing bracket after the targets.");
    }

    void Compiler::store_target(int src)
    {
        const Token first = current_;
        if ((first.type == TOK_IDENTIFIER || first.type == TOK_UNDERSCORE) &&
            is_target_end(peek_token().type))
        {
            advance();
            store_to_lhs(first, src);
            return;
        }

        const LexerState ls = lexer_.save_state();
        const Token cur = current_;
        const Token prev = previous_;
        skip_target();
        const char *end = current_.start;
        lexer_.restore_state(ls);
        current_ = cur;
        previous_ = prev;

        const int top = state_->next_reg;
        inject_reg_ = src;
        inject_end_ = end;
        statement_expression(-1);
        if (inject_reg_ >= 0)
        {
            inject_reg_ = -1;
            error("Cannot assign to this expression.");
        }
        inject_end_ = nullptr;
        state_->next_reg = top;
    }

    bool Compiler::inject_here() const
    {
        return inject_reg_ >= 0 && current_.start == inject_end_;
    }

    bool Compiler::match_assign()
    {
        if (inject_reg_ >= 0)
            return inject_here();
        return match(TOK_EQ);
    }

    int Compiler::assigned_value()
    {
        if (inject_reg_ < 0)
            return chain_expression(-1);
        const int reg = inject_reg_;
        inject_reg_ = -1;
        last_expr_ctor_valid_ = false;
        return reg;
    }

    void Compiler::expression_statement()
    {
        int saved = state_->next_reg;
        int code_saved = state_->emitter.current_offset();
        LexerState lex_saved = lexer_.save_state();
        Token cur_saved = current_;
        Token prev_saved = previous_;
        int glob_saved = vm_->num_globals();

        int chain_equals = 0;
        const int chain_kind = chain_assign_kind(&chain_equals);
        if (chain_kind == 2)
        {
            chain_assignment(chain_equals);
            return;
        }

        /* `(a, b) = seq` and `[a, b] = seq`: the brackets only group the targets */
        const bool group_outer = !check(TOK_STAR) && group_assign_ahead();
        const bool star_first = check(TOK_STAR) || group_outer; /* `*a, b = seq` */
        int reg = star_first ? -1 : statement_expression(-1);

        /* Multi-assign detected when next token is ',' */
        bool is_subscript_lhs = (previous_.type == TOK_RBRACKET);
        bool is_name_lhs      = (previous_.type == TOK_IDENTIFIER);

        if (star_first || (check(TOK_COMMA) && (is_name_lhs || is_subscript_lhs || assignment_ahead())))
        {
            /* Rewind all emitted code for the first LHS expression */
            state_->emitter.shrink_to(code_saved);
            state_->next_reg = saved;
            vm_->shrink_globals(glob_saved);
            lexer_.restore_state(lex_saved);
            current_  = cur_saved;
            previous_ = prev_saved;

            /* New names inside a function are its locals, not globals. They
            ** take their registers now, below the right-hand side's. */
            bool declared = false;
            star_index_ = -1;
            target_depth_ = 0;
            if (group_outer)
                advance();
            const int lhs_count = scan_target_list(kTargetsFunctionLocals, &declared);
            const int star_idx = star_index_;
            star_index_ = -1;
            if (group_outer && !match(TOK_RPAREN) && !match(TOK_RBRACKET))
                error_at_current("Expected a closing bracket after the targets.");
            if (lhs_count > kMaxAssignTargets)
                error("Too many targets in multi-assign.");
            consume(TOK_EQ, "Expected '=' in multi-assign.");
            if (abort_parse_)
            {
                state_->next_reg = saved;
                return;
            }
            if (declared)
                saved = state_->next_reg;

            /* ---- Evaluate RHS into temps above lhs infra regs ---- */
            int rhs_base = state_->next_reg;
            int rhs_start = state_->emitter.current_offset();
            state_->next_reg = rhs_base + lhs_count;
            if (state_->next_reg > state_->max_reg) state_->max_reg = state_->next_reg;
            bool saved_multi_rhs = multi_assign_rhs_;
            multi_assign_rhs_ = true; /* keep the call patchable: see patch_c_at below */
            /* a star or a trailing comma among the values: they are one list, taken apart below */
            const bool gathered = tuple_needs_list(0x7FFFFFFF);
            int r0 = gathered ? tuple_expression(-1) : parse_precedence(PREC_ASSIGNMENT, rhs_base);
            multi_assign_rhs_ = saved_multi_rhs;

            int src_base = rhs_base;
            if (star_idx >= 0)
            {
                /* The right-hand side is one sequence (several values are gathered into a list);
                ** each plain target takes its element, the starred one the slice between. */
                int holder = alloc_reg();
                if (check(TOK_COMMA))
                {
                    state_->emitter.emit_abc(OP_NEWARRAY, holder, 0, 0, previous_.line);
                    state_->emitter.emit_abc(OP_APPEND, holder, r0, 0, previous_.line);
                    while (match(TOK_COMMA))
                        display_item(holder);
                }
                else
                    holder = r0;
                const int cfg = alloc_reg();
                state_->emitter.emit_asbx(OP_LOADI, cfg, lhs_count * 256 + star_idx, previous_.line);
                state_->emitter.emit_abc(OP_UNPACK_STAR, rhs_base, holder, cfg, previous_.line);
                free_reg(cfg);
            }
            else if (check(TOK_COMMA))
            {
                /* Tuple RHS */
                if (r0 != rhs_base) emit_move(rhs_base, r0);
                int rhs_count = 1;
                int holder = -1;
                auto gather = [&](int upto) {
                    holder = alloc_reg();
                    state_->emitter.emit_abc(OP_NEWARRAY, holder, 0, 0, previous_.line);
                    for (int k = 0; k < upto; k++)
                        state_->emitter.emit_abc(OP_APPEND, holder, rhs_base + k, 0, previous_.line);
                };
                while (match(TOK_COMMA))
                {
                    if (rhs_count < lhs_count)
                    {
                        int r = rhs_base + rhs_count;
                        int res = expression(r);
                        if (res != r) emit_move(r, res);
                    }
                    else
                    {
                        /* More values than targets: all are evaluated, then
                        ** OP_UNPACK raises the ValueError. */
                        if (holder < 0) gather(lhs_count);
                        int e = expression(-1);
                        state_->emitter.emit_abc(OP_APPEND, holder, e, 0, previous_.line);
                        free_reg(e);
                    }
                    rhs_count++;
                }
                if (rhs_count < lhs_count)
                    gather(rhs_count);
                if (holder >= 0)
                    state_->emitter.emit_abc(OP_UNPACK, rhs_base, holder, lhs_count, previous_.line);
                int needed = rhs_base + lhs_count;
                if (needed > state_->max_reg) state_->max_reg = needed;
            }
            else
            {
                /* Single-expression RHS. A call that ends it gives its
                ** results straight into the targets (patch its nresults);
                ** anything else is a sequence, indexed element by element. */
                int call_offset = -1;
                auto is_call = [](Instruction instr) {
                    const uint32_t op = instr >> 24;
                    return op == (uint32_t)OP_CALL || op == (uint32_t)OP_CALLGLOBAL ||
                           op == (uint32_t)OP_INVOKE || op == (uint32_t)OP_INVOKE_VT;
                };
                /* The start of the last instruction: a call may carry
                ** extra words after it. */
                const int last = state_->emitter.last_op_start();
                if (last >= rhs_start)
                {
                    Instruction instr = state_->emitter.instruction_at(last);
                    if (is_call(instr))
                        call_offset = last;
                    else if ((OpCode)ZEN_OP(instr) == OP_MOVE)
                    {
                        /* `call; MOVE dest, result`: the call still ends the
                        ** expression, its first result copied to dest. Only
                        ** the few words a call takes are searched. */
                        for (int off = last - 1; off >= rhs_start && off >= last - 3; off--)
                        {
                            Instruction prev = state_->emitter.instruction_at(off);
                            if (is_call(prev) && (int)ZEN_A(prev) == (int)ZEN_B(instr))
                            {
                                call_offset = off;
                                break;
                            }
                        }
                    }
                }
                if (lhs_count < 2 || gathered)
                    call_offset = -1; /* `a, = f()`: one result, a sequence of one */
                /* `t or f()`, `t if c else f()`: a jump past the call brings a value that is not the call's */
                if (state_->emitter.last_label() > call_offset)
                    call_offset = -1;
                if (call_offset < 0)
                {
                    state_->emitter.emit_abc(OP_UNPACK, rhs_base, r0, lhs_count, previous_.line);
                }
                else
                {
                    state_->emitter.patch_c_at(call_offset, lhs_count);
                    if ((OpCode)ZEN_OP(state_->emitter.instruction_at(call_offset)) == OP_INVOKE)
                        state_->emitter.rewrite_opcode_at(call_offset, OP_INVOKE_N);
                    src_base = (int)ZEN_A(state_->emitter.instruction_at(call_offset));
                    int needed = src_base + lhs_count;
                    if (needed > state_->max_reg) state_->max_reg = needed;
                }
            }

            /* Whatever is left above the values is scratch for the targets. */
            if (state_->next_reg < src_base + lhs_count)
                state_->next_reg = src_base + lhs_count;

            /* The targets come first in the source but are compiled last:
            ** a target's own sub-expressions (`xs[i]`, `obj().f`) run after
            ** the right-hand side and after the targets to their left, as
            ** in CPython. */
            const LexerState rhs_end_lex = lexer_.save_state();
            const Token rhs_end_cur = current_;
            const Token rhs_end_prev = previous_;
            lexer_.restore_state(lex_saved);
            current_  = cur_saved;
            previous_ = prev_saved;
            if (group_outer)
                advance();
            store_target_list(src_base);
            lexer_.restore_state(rhs_end_lex);
            current_  = rhs_end_cur;
            previous_ = rhs_end_prev;

            state_->next_reg = saved;
            return;
        }

        if (reg >= 0)
            free_reg(reg);
        state_->next_reg = saved;
        if (!check(TOK_COMMA) || inject_reg_ >= 0)
            return;
        /* `next(it), next(it)`: a tuple nobody keeps. Not after an assignment, where the comma belongs to the value. */
        const LexerState here = lexer_.save_state();
        const char *const end = current_.start;
        lexer_.restore_state(lex_saved);
        int depth = 0;
        bool assigns = false;
        for (Token t = cur_saved; t.start < end && t.type != TOK_EOF && t.type != TOK_ERROR; t = lexer_.next_token())
        {
            depth += is_open_bracket(t.type) ? 1 : is_close_bracket(t.type) ? -1 : 0;
            assigns = assigns || (depth == 0 && t.length > 0 && t.start[t.length - 1] == '=' &&
                                  (t.length != 2 || !strchr("=!<>:", t.start[0])));
        }
        lexer_.restore_state(here);
        while (!assigns && match(TOK_COMMA) && !check(TOK_NEWLINE) && !check(TOK_EOF) && !check(TOK_SEMICOLON))
        {
            expression(-1);
            state_->next_reg = saved;
        }
    }

    /* =========================================================
    ** Block parsing: colon + INDENT ... DEDENT
    ** ========================================================= */

    void Compiler::colon_block()
    {
        consume(TOK_COLON, "Expected ':' before block.");
        const bool body = state_->reads_doc;
        state_->reads_doc = false;

        /* Single-line block: `if cond: stmt` or `if cond: stmt; stmt2` */
        if (!check(TOK_NEWLINE) && !check(TOK_EOF))
        {
            if (body && check(TOK_STRING))
            {
                const TokenType next = peek_token().type;
                if (next == TOK_SEMICOLON || next == TOK_NEWLINE)
                    state_->doc = string_token_constant(current_) + 1;
            }
            begin_scope();
            declaration();
            while (match(TOK_SEMICOLON) && !check(TOK_NEWLINE) && !check(TOK_EOF))
                declaration();
            end_scope();
            return;
        }

        consume(TOK_NEWLINE, "Expected newline after ':'.");
        consume(TOK_INDENT, "Expected indented block.");
        if (body && check(TOK_STRING) && peek_token().type == TOK_NEWLINE)
            state_->doc = string_token_constant(current_) + 1;

        begin_scope();

        while (!abort_parse_ && !check(TOK_DEDENT) && !check(TOK_EOF))
        {
            if (match(TOK_NEWLINE))
                continue;
            declaration();
            if (abort_parse_)
                break;
        }

        if (!abort_parse_)
            consume(TOK_DEDENT, "Expected end of block.");
        end_scope();
    }

    /* =========================================================
    ** with <expr> [as name] [, <expr> [as name]]: <block>
    **
    ** mgr = <expr>; name = mgr.__enter__(); <block>; mgr.__exit__(None, None, None)
    **
    ** Built over the machinery of try/finally, so `return`, `break` and `continue` in the block run __exit__ too. An
    ** exception goes to a handler of its own: mgr.__exit__(type, exc, trace), and a true answer ends it there.
    ** What stands after `as` is any single target of an assignment.
    ** ========================================================= */

    /* R[base].name(R[base+1] .. R[base+nargs]) -> R[base] */
    void Compiler::emit_invoke_named(int base, int nargs, const char *name, int line)
    {
        const int len = (int)strlen(name);
        const int sel = vm_->intern_selector(name, len);
        const int name_ki = state_->emitter.add_string_constant(name, len);
        state_->emitter.emit_abc(OP_INVOKE, base, nargs, 1, line);
        state_->emitter.emit((uint32_t)((sel << 16) | (name_ki & 0xFFFF)), line);
    }

    /* type Name[T] = ...: what is on the right is for a type checker (it may name what comes later), so it is not read;
    ** the name is a class that can stand in annotations. */
    void Compiler::type_alias_statement()
    {
        advance(); /* type */
        advance();
        const Token name = previous_;
        if (check(TOK_LBRACKET))
            skip_brackets();
        consume(TOK_EQ, "Expected '=' after the name in a type statement.");
        while (!check(TOK_NEWLINE) && !check(TOK_EOF) && !check(TOK_DEDENT) && !check(TOK_SEMICOLON) && !check(TOK_ERROR))
            advance();
        declare_function_local(name);
        const int top = state_->next_reg;
        const int reg = alloc_reg();
        Token object = name;
        object.start = "object";
        object.length = 6;
        const int value = named_variable(object, reg, kNoAssign);
        store_to_lhs(name, value);
        state_->next_reg = top;
    }

    void Compiler::with_statement()
    {
        const int line = previous_.line;
        /* `with (a as x, b as y):` - brackets around the items, not around a value */
        bool bracketed = false;
        if (check(TOK_LPAREN))
        {
            const LexerState ls = lexer_.save_state();
            int depth = 1;
            while (depth > 0)
            {
                const Token t = lexer_.next_token();
                if (t.type == TOK_EOF || t.type == TOK_ERROR)
                    break;
                if (is_open_bracket(t.type))
                    depth++;
                else if (is_close_bracket(t.type))
                    depth--;
                else if (depth == 1 && (t.type == TOK_COMMA || token_is(t, "as")))
                    bracketed = true;
            }
            bracketed = bracketed && depth == 0 && lexer_.next_token().type == TOK_COLON;
            lexer_.restore_state(ls);
        }
        if (bracketed)
            advance();
        with_item(line, bracketed);
    }

    void Compiler::with_item(int line, bool bracketed)
    {
        /* The name after `as`, read ahead so that it takes its register before the temporaries do. */
        Token target = current_;
        bool has_target = false;
        {
            const LexerState ls = lexer_.save_state();
            const Token cur = current_;
            const Token prev = previous_;
            int depth = 0;
            for (Token t = current_;; t = lexer_.next_token())
            {
                if (t.type == TOK_EOF || t.type == TOK_ERROR || t.type == TOK_NEWLINE)
                    break;
                if (is_open_bracket(t.type))
                    depth++;
                else if (is_close_bracket(t.type))
                {
                    if (--depth < 0)
                        break;
                }
                else if (depth == 0 && (t.type == TOK_COLON || t.type == TOK_COMMA))
                    break;
                else if (depth == 0 && t.type == TOK_IDENTIFIER && t.length == 2 && memcmp(t.start, "as", 2) == 0)
                {
                    current_ = lexer_.next_token();
                    target = current_;
                    has_target = current_.type == TOK_IDENTIFIER && is_target_end(peek_token().type);
                    if (!has_target && target_group_ahead())
                    {
                        advance();
                        bool declared = false;
                        const int saved_star = star_index_;
                        scan_target_list(kTargetsFunctionLocals, &declared);
                        star_index_ = saved_star;
                    }
                    break;
                }
            }
            lexer_.restore_state(ls);
            current_ = cur;
            previous_ = prev;
        }

        if (has_target)
            declare_function_local(target);
        const int keep_reg = state_->next_reg;
        enter_reserve_region(false); /* below close_reg */

        const int mgr = alloc_reg();
        const int e = expression(mgr);
        if (e != mgr)
            emit_move(mgr, e);
        state_->next_reg = mgr + 1;

        const int entered = alloc_reg();
        emit_move(entered, mgr);
        emit_invoke_named(entered, 0, "__enter__", line);
        if (match_as())
        {
            if (has_target)
            {
                advance(); /* the name */
                store_to_lhs(target, entered);
            }
            else
                store_one_target(entered);
        }
        state_->next_reg = mgr + 1;

        const int val_reg = alloc_reg();
        const int act_reg = alloc_reg();
        state_->emitter.emit_asbx(OP_LOADI, act_reg, 0, line);
        const int close_reg = state_->next_reg;
        if (state_->finally_depth >= CompilerState::kMaxFinally)
        {
            error("try/finally and with nested too deeply.");
            return;
        }
        CompilerState::FinallyCtx &fctx = state_->finallies[state_->finally_depth++];
        fctx.act_reg = act_reg;
        fctx.val_reg = val_reg;
        fctx.loop_depth = state_->loop_depth;
        fctx.jump_count = 0;
        fctx.saw_return = fctx.saw_break = fctx.saw_continue = false;

        state_->emitter.emit_abc(OP_MOVE, val_reg, val_reg, 0, line);
        const int body_start = state_->emitter.current_offset();
        if (match(TOK_COMMA) && !(bracketed && check(TOK_RPAREN)))
            with_item(line, bracketed);
        else
        {
            if (bracketed)
                consume(TOK_RPAREN, "Expected ')' after the items of 'with'.");
            colon_block();
        }
        const int protected_end = state_->emitter.current_offset();

        const CompilerState::FinallyCtx ctx = state_->finallies[state_->finally_depth - 1];
        state_->finally_depth--;
        const int to_finally = state_->emitter.emit_jump(OP_JMP, 0, line);
        const int catch_all = state_->emitter.current_offset();
        add_handler(body_start, protected_end, catch_all, val_reg, close_reg);
        int suppressed;
        {
            const int told = alloc_reg();
            for (int j = 0; j < 3; j++)
                alloc_reg();
            emit_move(told, mgr);
            state_->emitter.emit_abc(OP_COLD, told + 1, val_reg, COLD_EXC_INFO, line);
            emit_invoke_named(told, 3, "__exit__", line);
            suppressed = state_->emitter.emit_jump(OP_JMPIF, told, line);
            state_->emitter.emit_abc(OP_RAISE, val_reg, 1, 0, line);
            release_regs_to(close_reg);
        }
        state_->emitter.patch_jump(to_finally);
        for (int i = 0; i < ctx.jump_count; i++)
            state_->emitter.patch_jump(ctx.jumps[i]);

        /* the "finally" body: mgr.__exit__(None, None, None) */
        const int call = alloc_reg();
        emit_move(call, mgr);
        for (int k = 0; k < 3; k++)
            state_->emitter.emit_abc(OP_LOADNIL, alloc_reg(), 0, 0, line);
        emit_invoke_named(call, 3, "__exit__", line);
        release_regs_to(close_reg);

        finally_dispatch(ctx, act_reg, val_reg, line);
        state_->emitter.patch_jump(suppressed);
        leave_reserve_region();
        release_regs_to(keep_reg);
    }

    void Compiler::block()
    {
        while (!abort_parse_ && !check(TOK_DEDENT) && !check(TOK_EOF))
        {
            if (match(TOK_NEWLINE))
                continue;
            declaration();
            if (abort_parse_)
                break;
        }
    }

} /* namespace zen */
