# Tarefa: parênteses em várias linhas seguidos de `[` ou `(` dentro de um bloco

Para o Sonnet, zenpy, `high`, janela nova e **só isto**. Ramo `lexer-continuacao` a partir de `main` (`6ab9dc9`). Não compilas nem corres nada: escreves, fazes commit e push, e deixas o relatório em `docs/tarefa-lexer-continuacao-relatorio.md` (com commit no ramo). Quem compila e testa sou eu.

O defeito foi reproduzido por mim no `6ab9dc9`, comparado com o CPython 3.

## O defeito: parênteses em várias linhas seguidos de `[` ou `(`, dentro de um bloco
```python
def r(n):
    a = {"x": 1,
         "y": 2}[n]      # zen: [line 4] Expected expression   CPython: 2
    return a
```
O mesmo acontece com `[1,\n 2][n]`, com `({...})[n]` e dentro de `if`. Ao nível do módulo funciona, e também quando tudo está numa só linha.

**Causa:** em `lexer.cpp:150-160`, o `\n` dentro de parênteses põe `at_line_start_ = true` antes de ver o `bracket_level_`. Quando o `}` fecha (`bracket_level_` volta a 0), o token seguinte (`[`) entra no bloco das indentações (`:56`), que conta 0 espaços a meio da linha e emite DEDENT. Ao nível do módulo a indentação já é 0, por isso o erro não se vê.

**Fazer:** o `\n` suprimido dentro de parênteses não marca o início de linha. Numa linha de continuação, a indentação nunca conta, como no CPython. Confirma que as linhas em branco e os comentários dentro de parênteses continuam a ser saltados, e que o `save_state`/`restore_state` (`:676-694`) não precisa de mudar. Acrescenta os casos acima ao `tests/diff/` (pelo menos dentro de `def`, de `if` e de método, com `{}`, `[]` e `()`, e com chamada a seguir: `{"x": f,\n "y": g}[n](3)`). O resultado tem de ser igual ao do CPython.

**Prova (minha):** os casos acima e o `run_tests` todo; o `text` não cresce mais do que umas dezenas de bytes; o tempo de compilação de um ficheiro grande não muda.
