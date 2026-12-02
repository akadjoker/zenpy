# Tarefa: cada módulo importado tem as suas globais

Para o Sonnet, zenpy, `high`, janela nova e **só isto**. Ramo `modulos-globais` a partir de `main` (`6ab9dc9`). Não compilas nem corres nada: escreves, fazes commit e push, e deixas o relatório em `docs/tarefa-modulos-globais-relatorio.md` (com commit no ramo). Quem compila e testa sou eu.

O defeito foi reproduzido por mim no `6ab9dc9`, comparado com o CPython 3. É independente da tarefa do lexer (`docs/tarefa-lexer-continuacao.md`), que corre noutra janela.

## O defeito: cada módulo importado tem as suas globais
`ma.py`:
```python
W = 64
def f(): return W
def draw(): return "a"
def h(): return draw()
```
O `mb.py` é igual, com `W = 128` e `"b"`. O `main.py` faz `import ma`, `import mb` e `print(ma.f(), mb.f(), ma.draw(), mb.draw(), ma.h(), mb.h())`.
- zen: `128 128 a b b b`
- CPython: `64 128 a b a b`

O `ma.draw()` já está certo, porque passa pelo objeto do módulo. O que falha são os nomes sem prefixo dentro do módulo, porque resolvem para o slot global partilhado.

**O que já existe:** o `set_private_globals` (`ec4b65a`, `compiler.cpp:73`, `:1385-1640`, `require_global_slot`). Vem desligado, e só cobre as variáveis: `def`, `class`, `record`, `enum`, `import` e a variável do `for` continuam partilhados. Lê no commit e nos testes (`tests/cpp/test_embedding.cpp:2750-2935`) **porque** ficaram de fora. Escreve a razão no relatório, com ficheiro e linha, antes de mudar alguma coisa.

**Fazer:**
1. **Só leitura, no relatório:** como o `OP_IMPORT` monta o objeto do módulo e de onde lê os nomes (é por isso que o `ma.draw()` funciona). Como funcionam o `from m import x` e o `__import_star__`. Como o host chama funções pelo nome (`draw`, `update` no animator e no prisma3d), com ficheiro e linha.
2. **Num módulo importado**, todos os nomes que o ficheiro liga ao nível do módulo ficam do módulo: variáveis, `def`, `class`, `record`, `enum`, `import` e o `for` de topo. O `global x` dentro de uma função também. Os nomes que o ficheiro não liga continuam a ir aos builtins e aos nativos, como hoje.
3. **O script principal** fica como está: o host encontra lá as funções pelo nome.
4. `ma.W`, `ma.W = 5` de fora, `from ma import W` e `from ma import *` funcionam como no CPython: depois de `ma.W = 5`, o `ma.f()` vê 5.
5. **Custo zero em execução:** os slots resolvem-se ao compilar, como hoje. Nada de procurar pelo nome em cada leitura. O formato `.zbc` não muda; se tiver de mudar, para e escreve no relatório porquê.
6. Casos no `tests/diff/` com dois módulos com nomes iguais: variável, função, classe e uma função que chama outra do mesmo módulo, mais `global` e `from ... import`. O resultado tem de ser igual ao do CPython.

**Prova (minha):** os casos acima; o `run_tests` todo; os `T42_prova` (g1 a g6) e o 304/4459 iguais; um `.zbc` do `334368b` continua a carregar; os geradores do animator e do Coco (`J4c`, `geo_check.py`) dão o mesmo; o `text` cresce no máximo +2 KB; o tempo do `m42.py` e do `inst.py` medido em voltas alternadas contra o `6ab9dc9`; ASan e GC em stress.
