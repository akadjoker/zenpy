# J60 (43e): módulo `re` — log

Estado: escrito e testado fora do build. **Nada ligado, nenhum ficheiro existente mudado, nada em commit.**

Ficheiros novos:

| Ficheiro | O que é |
|---|---|
| `libzen/modules_new/builtin_re.cpp` | o módulo (`zen_lib_re`) |
| `libzen/modules_new/ct/regex.hpp` | cópia sem mudanças de `containers/include/ct/regex.hpp` |
| `libzen/modules_new/re_host.cpp` | anfitrião de teste, para apagar na integração |
| `docs/zenpy_re.md` | referência |
| `tests/manual/modapps/app_re_logs.py`, `app_re_tokens.py`, `edge_re.py` | duas apps e os casos de fronteira |

## Motor: `ct/regex.hpp`, e não `ct/jsregex.hpp`

- O `regex.hpp` já tem a semântica do Python: `(?P<n>)`, `(?P=n)`, `\A`, `\Z`, possessivos, `(?>...)`, `fullmatch`,
  lookbehind de largura fixa, flags com âmbito, a regra das correspondências vazias do 3.7+, `.` que leva um carácter
  UTF-8 inteiro. A pilha é explícita e a memoização torna `(a+)+b` linear nos padrões simples.
- O `jsregex.hpp` tem semântica do JavaScript: as capturas são limpas em cada volta de um `*`, não há `\A \Z (?P<>)`,
  possessivos, atómicos nem `fullmatch`, e traz as tabelas Unicode (tamanho). Só ganha num ponto: tem limites de
  passos e de pilha (`Limits`).

## O que o motor não tinha, e onde ficou resolvido

O módulo tem um **tradutor**: um porte do `Lib/re/_parser.py` do CPython 3.12, sem recursão em C++. Lê o padrão com as
regras do CPython (daí virem as mensagens e as posições dos erros) e escreve um padrão simples para o motor.

| Falta no motor | No módulo |
|---|---|
| Mensagens e posições dos erros do CPython | o tradutor recusa antes de chegar ao motor |
| Condicionais `(?(1)a\|b)` | grupo marcador vazio depois do grupo: `(?:\Na\|(?!\N)b)` |
| Comentário antes de um quantificador, várias flags globais no início | desaparecem na tradução |
| Limite de pilha: a `Vector<Frame>` cresce até o `malloc` falhar, e aí o processo aborta | especialização de `ct::Vector<Frame>` com teto (1 GB; 256 MB em 32 bits; menos com limite de memória): `MemoryError` |
| `finditer` preguiçoso, `lastindex`, `pos`/`endpos` | o módulo usa `detail::re::{Parser,Compiler,Runner}` diretamente |

O `#include` do motor está entre `#define re zen_re_engine` e `#undef`, para a especialização não chocar com outro
`ct::Regex` do anfitrião.

### Mudanças propostas para o `ct/regex.hpp` (não feitas)

1. **Erro real**: em `Compiler::unroll` (linha 1590), `long copies` com `copies * known` (1592) e `copies * body`
   (1596). Com `long` de 32 bits (Windows, wasm32) o produto dá a volta e um `(ab){0,2147483647}` pode passar no teste
   e ser desenrolado. Trocar por `long long` ou `std::int64_t`. Visto por leitura, não corrido em 32 bits. O módulo
   não o apanha: repetições com mais de 2048 cópias vão embrulhadas de modo a nunca serem desenroladas.
2. **Limite de pilha no `Runner`** (`max_stack` e um estado "sem espaço", como o `Limits` do `jsregex.hpp`). Tirava
   ao módulo a especialização da `Vector` e o `#define`. É a mais útil.
3. Um `scan` público, uma correspondência de cada vez.
4. Opcional: condicional no motor e referências dentro de lookbehind.

## Bloqueio: `match` é palavra reservada

`re.match(...)`, a função mais usada, **não compila**, nem `p.match(...)`, `def match(...)` numa classe ou
`from re import match`. Não se resolve no módulo. Onde é recusado (linhas do commit 09a5547):

- `libzen/src/compiler_expressions.cpp:2349` (`.`), `:2923` (`?.`), `:3872` (`super().`)
- `libzen/src/compiler_statements.cpp:1055` (nome de método), `:1921` (nome no `from ... import`)

Nos três primeiros e no método basta aceitar também `TOK_MATCH`, porque depois de `.` ou de `def` não há dúvida:
`if (!match(TOK_MATCH)) consume(TOK_IDENTIFIER, "...");`, e o nome lê-se de `previous_` como hoje. Não experimentado.
Até lá: `getattr(re, "match")(p, s)`, que é o que os testes usam. **Convém entrar antes ou com o módulo.**

## Decisões

- Posições em bytes, também em `pos`, `endpos` e `re.error.pos`.
- `\w \d \s \b` e `re.I` só ASCII, como manda a 43e. Atenção: `\w+` parte `João`; está em destaque na página.
- Listas em vez de tuplos (`groups()`, `span()`, `subn()`, linhas do `findall`).
- Cache de 128 padrões, numa lista global escondida `__zen_re_state`, com as classes do módulo.
