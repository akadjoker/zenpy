# CPU de 16 bits com assembler (teste contra o CPython)

`cpu.py` é um programa normal de Python:

- um CPU de 16 bits: 8 registos, `sp`, flags C Z N V, memória de 64 KB em bytes, saída mapeada em `0xFF00`
  (carácter, decimal com sinal, hexadecimal, fim de linha); ~55 instruções (aritmética com carry e borrow,
  lógica, deslocamentos e rotações, `mul`/`divu`/`modu`, saltos com e sem sinal, `call`/`ret`, `push`/`pop`,
  saltos indiretos);
- um assembler de duas passagens: etiquetas, `.org .equ .word .byte .space .align`, `NOME = expr`, expressões
  com precedência (`| ^ & << >> + - * / % ~`, `$`, `'c'`, `0x`, `0b`, `_`), referências para a frente e mensagens
  de erro com o número da linha;
- um desassemblador.

Programas em assembly: bubble sort com comparação com sinal, crivo de primos, Fibonacci de 32 bits com `adc`,
inversão de strings com sub-rotinas e pilha, multiplicação 16x16 -> 32 por deslocamentos (comparada com `mul`),
CRC-16/CCITT e Fletcher-16, gcd recursivo e divisão com sinal, e o jogo da vida 16x16 em toro semeado por um LCG
de 16 bits (272 mil passos). Cada um imprime a listagem, traços dos registos a cada N passos, a saída do CPU,
despejos de memória em hex e a mesma conta feita pelo hospedeiro. Depois: desassemblagem, tabela de flags de
`add`/`sub` e dos deslocamentos para valores de fronteira, uma tabela de aritmética inteira do hospedeiro
(`//`, `%`, `divmod` com negativos, `>>` de negativos, `hex/oct/bin`, `int(x, base)`, `format`, `%`), e um
programa com 12 erros de assembler.

Correr (com teto de memória): `python3 cpu.py > a; zen cpu.py > b; diff a b`. `CPU_LEVEL=small` traça menos e
corta tabelas.

Igual linha a linha no release, no ASAN e no GC stress (`ZEN_GC_STRESS_EVERY=50`), no nível completo. O zen corre
em 0,17 s, o CPython em 0,3 s (ASAN 4,9 s, GC stress 12 s).

## O que apareceu (2026-12-08)

Valor errado sem aviso:
- Uma fatia cujo fim é uma operação com um índice ou atributo à direita (`mem[a:a + d[0]]`, `xs[0:n * d[k]]`,
  `xs[0:1 + o.v]`, `xs[1:-d[0]]` no módulo) é compilada com o passo no registo errado: o `GETSLICE` lê o passo do
  registo onde ficou a constante do índice. Com `d[2]` dá passo 2 (`[10, 30, 50]` em vez de `[10, 20, 30, 40, 50,
  60]`); com `d[0]` dá `ValueError: slice step cannot be zero`; no módulo, `TypeError: slice indices must be
  integers or None`. Contornado no `disasm_range` com o fim numa variável (`nxt = a + d[0]`).
- Formatação `%` de inteiros: `"%x" % -255` dá `ffffffffffffff01` (o CPython dá `-ff`), o mesmo para `%X`, `%o` e
  `%u`; `"%#o" % 8` dá `010` (CPython `0o10`) e `"%#x" % 0` dá `0` (CPython `0x0`). `format()`, `str.format` e
  `hex()` estão certos. Contornado: com `%` só se formatam valores mascarados (`a & 0xFFFF`), e o `#` só em
  `str.format`.

Não documentado (erro claro):
- `"%*d" % (6, 42)` (largura vinda dos argumentos) dá `ValueError: unsupported format character '*'`. Não usado.

Já conhecidos (contornados): ints de 64 bits (tudo mascarado a 16/32 bits), tuplos impressos como listas,
`d[k]` de chave em falta (usa-se `.get` e `in`), `sys` não existe (o nível vem de `os.getenv`).
