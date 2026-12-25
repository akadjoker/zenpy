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

Desde 25/12 o que o tradutor escreve já não passa pelo `Parser` do motor: é uma notação em bytes, sem escapes nem flags, e um leitor
pequeno do módulo (`Reader`) faz dela os nós que o `Compiler` do motor recebe. Eram duas leituras completas do mesmo padrão.

| Falta no motor | No módulo |
|---|---|
| Mensagens e posições dos erros do CPython | o tradutor recusa antes de chegar ao motor |
| Condicionais `(?(1)a\|b)` | grupo marcador vazio depois do grupo: `(?:\Na\|(?!\N)b)` |
| Comentário antes de um quantificador, várias flags globais no início | desaparecem na tradução |
| Limite de pilha: a `Vector<Frame>` cresce até o `malloc` falhar, e aí o processo aborta | especialização de `ct::Vector<Frame>` com teto (1 GB; 256 MB em 32 bits; menos com limite de memória): `MemoryError` |
| `finditer` preguiçoso, `lastindex`, `pos`/`endpos` | o módulo usa `detail::re::{Compiler,Runner}` diretamente |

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
- Uma repetição possessiva `x{2,}+` de um grupo leva o item dentro de `(?>...)`: no CPython nunca se volta atrás
  dentro de uma cópia já feita, no motor sim. Apanhado pela comparação aleatória (`(?:.+){2}+` sobre `xy`).
- `\N{NOME}` é recusado: precisava da tabela de nomes do Unicode.

## Resultados

Binário de teste: a `libzen.a` do commit 09a5547 com os dois ficheiros. Os números são desse binário.

- **Comparação aleatória com o CPython 3.12**, 28 sementes: 112 000 padrões (98 739 válidos, 13 261 com erro) e
  2 751 964 linhas de resultado. Iguais: 111 717 padrões. Os outros 283 são recusas declaradas: 281 com `\N{...}` e 2
  de uma condição sobre um grupo ainda aberto. Nenhuma diferença de resultado. As 24 primeiras levam 78 s com a
  máquina ocupada; por omissão chegam 6 (cerca de 20 s).
- `app_re_logs`, `app_re_tokens` e `edge_re` (142 linhas): saída igual à do CPython.
- **ASAN + UBSAN** nos dois ficheiros (a biblioteca não foi instrumentada): apps, `edge_re`, 16 000 padrões, os
  catastróficos, os de memória e os de GC, sem nenhum aviso.
- Compila sem avisos com clang (`-Wall -Wextra`), mingw (`-Wall`) e emcc para wasm32 (`-Wall`). Só compilado, não corrido.
- **Tempo** (100 000 linhas de log, mínimo de 3, máquina ocupada): zen 2,56 s, CPython 3,13 s. Tokenizador com
  2000 cópias: 0,55 s contra 0,80 s. Memória no de logs: 91 MB contra 71 MB.
- Catastróficos: `(a+)+b` com 30 `a`s e `(?:a|a)*b` com 2000 são imediatos (o CPython não acabou em 60 s);
  `(a*)*b` e `(a+)+\1b` crescem em exponencial como lá, em cerca de metade do tempo; `(a|b)*` sobre 2 MB: 137 ms contra 282.
- Pilha no teto: `MemoryError` em 1,2 a 1,8 s, e o mesmo `Pattern` continua bom a seguir. Pico do processo 1,2 GB.
- **Tamanho** do objeto a `-O2`: 89 KB de `.text` puro, 108 KB na coluna `text` do `size` (com constantes e tabelas de
  exceções); 112 KB a `-O3`. Em 25/12 ficou em 58 KB (ver `J61_J60_log.md`, "Tamanho às 02:00").

## Integração

1. `libzen/modules_new/ct/regex.hpp` para `libzen/third_party/ct/regex.hpp` (atualizar o `VERSION` se preciso).
2. `libzen/modules_new/builtin_re.cpp` para `libzen/src/`. Apagar `re_host.cpp` e a pasta `modules_new/ct`.
3. `libzen/CMakeLists.txt`: juntar `re` a `ZEN_OPTIONAL_MODULES`. Dá `ZEN_MODULE_RE` e `ZEN_NO_MODULE_RE`.
4. `libzen/include/zen/module.h`: `extern const NativeLib zen_lib_re; /* import re */`
5. `cli/main.cpp`: `#ifndef ZEN_NO_MODULE_RE` / `vm.register_lib(&zen_lib_re);` / `#endif`
6. Uma linha no `docs/README.md` para `docs/zenpy_re.md`.
7. Anfitriões que usam `ZEN_CT_INCLUDE_DIR` precisam do `regex.hpp` nessa pasta.
8. O `match` como nome depois de `.` (acima).

Até lá, o `tests/manual/modapps/run.sh` mostra `DIFF` nos três programas novos, porque o binário não tem `re`.

## Não verificado

- Compilar e correr contra a `libzen/src` atual, que estava a mudar (`common.h`, `memory.h`, `object.h`, `zen_arena.h`).
  A ver sobretudo o novo `obj_owns`: `Pattern` e `Match` são instâncias que libertam memória própria ao morrer.
- MSVC (não há aqui) e correr em Windows ou wasm32.
- Vários VMs em threads diferentes ao mesmo tempo: o teto da pilha é por thread, mas não há teste.
- Os outros binários e anfitriões, e o custo no arranque do `zen`.
