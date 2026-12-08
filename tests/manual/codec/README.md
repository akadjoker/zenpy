# Compressão e codificação (teste contra o CPython)

`codec.py` é uma caixa de ferramentas de compressão e codificação, com verificação de ida e volta em tudo:

- textos ASCII gerados com um LCG de 31 bits: inglês, logs, ADN, aleatório, corridas de caracteres, CSV de
  números, e casos pequenos (vazio, um byte, dois bytes, 300 iguais, `"abc" * 40`);
- RLE (pares contagem/byte) e PackBits; LZSS com janela de 4096, correspondências de 3 a 18 bytes, cadeias de
  hash com limite (1, 4, 24, 64) e empacotamento com bytes de flags; Huffman com heap própria, códigos canónicos,
  tabela impressa, desigualdade de Kraft, entropia, bits empacotados em palavras de 32 bits (lista de ints) e
  descodificação por tabela canónica e por um gerador de bits;
- base64 à mão (vetores do RFC 4648, todos os 256 bytes, entradas inválidas com `ValueError`), hexdump, CRC-32 por
  tabela (com valor incremental), Adler-32, FNV-1a, varints LEB128 com zigzag e codificação delta;
- um contentor (magia, tamanhos em varint, CRC-32 dos dados, Adler-32 do conteúdo) e 60 corrupções (bit trocado,
  corte, byte inserido, tamanho estragado, conteúdo alterado com Adler-32 refeito) apanhadas por uma exceção própria
  derivada de `ValueError`;
- inteiros grandes numa lista de dígitos em base 10000 (classe `Big` com `__add__`, `__sub__`, `__mul__`,
  `__floordiv__`, `__mod__`, `__pow__`, `__neg__`, `__eq__`, `__lt__`): 2**200 em decimal e hexadecimal, 60!,
  fib(300), mdc, divisão longa por números grandes, raiz quadrada inteira de 2e60 (Newton), ordenação de `Big`,
  `+=` sem `__iadd__`, e 40 divisões aleatórias verificadas com `q*d + r == n`. Nenhum inteiro nativo passa de 2**62.

Correr (de dentro desta pasta, com teto de memória): `python3 codec.py > a; zen codec.py > b; diff a b`.
`CODEC_SCALE=n` multiplica o tamanho dos textos. Igual linha a linha no release, no ASAN e no binário de GC stress
(`ZEN_GC_STRESS_EVERY=50`), 293 linhas. O zen corre em 0,07 s, o CPython em 0,17 s.

## O que apareceu (2026-12-08)

O programa em si dá o mesmo que o CPython. Erros do zen encontrados ao escrevê-lo (reprodutores em
`scratchpad/bugs/`):
- `"%x" % negativo` imprime o complemento para dois de 64 bits (`-255` dá `ffffffffffffff01`, o CPython `-ff`);
  também `%X`, `%o`, `%08x`, `%#x`; e `"%#x" % 0` dá `0`, `"%#o" % 8` dá `010`. Contornado: os deltas com sinal
  imprimem-se com `format(d, "x")`, que está certo.
- `yield from` dá o erro de compilação "Error at 'from': Expected expression", que não diz que a construção não
  existe (e não está na lista do `zenpy_python_compat.md`). Contornado com `for z in g: yield z`.
- mensagens que enganam para coisas que o zen recusa: `"abc".startswith(("x", "a"))` diz `starts_with() expects a
  string` (nome interno, não diz que tuplos não são aceites; igual em `endswith`), `filter(None, xs)` diz `value is
  not callable`, `sorted(xs, key=str.lower)` diz `'function' object has no attribute 'lower'`,
  `xs.extend(range(2))` diz `extend() expects a list or a string`.
- faltam (com `AttributeError` claro): `int.bit_length`, `str.expandtabs`, `str.isidentifier`, `dict.popitem`.

Já conhecidos / documentados (contornados): não há `sys` (o tamanho vem de `os.getenv("CODEC_SCALE")`), strings
são bytes UTF-8 (o vetor de CRC com `"\xff"` passou a lista de bytes), tuplos imprimem-se como listas (o programa
imprime listas), inteiros de 64 bits (os grandes vivem só na classe `Big`).
