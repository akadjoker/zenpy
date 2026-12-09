# Álgebra simbólica (teste contra o CPython)

`cas.py` é um pequeno sistema de álgebra computacional num só ficheiro, sem módulos além de `math` e `os`:

- frações exatas (`Frac`) com `__add__`/`__radd__`/`__sub__`/`__rsub__`/`__mul__`/`__rmul__`/`__truediv__`/
  `__pow__`/`__neg__`, comparações, `__eq__` com ints, `__hash__` (igual ao do int quando o denominador é 1),
  `__bool__`; numeradores e denominadores ficam abaixo de 2**30 (um `OverflowError` próprio acima disso), para os
  produtos caberem em 64 bits nas duas linguagens;
- polinómios sobre os racionais: divisão com resto, `//` e `%`, mdc de Euclides, derivada, composição,
  fatorização sem quadrados (Yun), raízes racionais, sequências de Sturm (contagem de raízes reais num intervalo),
  interpolação de Lagrange; `__len__`, `__getitem__`, `__iter__` (gerador), `__bool__`, polinómios como chaves;
- expressões simbólicas (`Num Sym Add Mul Pow Fn`) sempre em forma canónica (termos e fatores agrupados num dict
  com chaves que são expressões, `__eq__`/`__hash__` pela estrutura); parser Pratt com produto implícito (`2x`,
  `3(x + 1)`), `sqrt`, `**`, erros com a coluna; impressão com o mínimo de parênteses e ida e volta
  `parse(str(e)) == e`; derivada simbólica conferida com diferenças finitas, `expand`, `subs`, `to_poly`;
- matrizes de frações: eliminação de Gauss, determinante, característica, inversa, sistemas, polinómio
  característico por interpolação (a matriz de Hilbert 4×4 passa o limite e dá o `OverflowError` próprio);
- 300 tentativas aleatórias (LCG de 31 bits) com expressões, polinómios e matrizes e uma soma de controlo do texto.

Correr (de dentro desta pasta, com teto de memória): `python3 cas.py > a; zen cas.py > b; diff a b`.
`CAS_TRIALS=n` muda o número de tentativas. Igual linha a linha no release, no ASAN e no binário de GC stress
(`ZEN_GC_STRESS_EVERY=50`), 186 linhas; com `CAS_TRIALS=3000` também igual. O zen corre em 0,2 s, o CPython em 0,35 s.

## O que apareceu (2026-12-09)

Bug corrigido:
- `hash(obj)` não era o que `obj.__hash__()` devolvia (o resultado voltava a ser misturado) e `hash(5)` não era `5`.
  Pior: uma instância igual a `2` (`__eq__` com ints, `__hash__` = `hash(2)`) não encontrava a chave `2` de um dict
  ou set, nem o contrário, porque o hash da instância era outro e a comparação só chamava o `__eq__` quando as duas
  chaves eram objetos. Agora `hash(n)` é `n`, `hash(obj)` é o `__hash__`, o hash de chave de uma instância é o do
  int que o `__hash__` devolve, e a comparação de chaves chama o `__eq__` da instância também contra um int, um
  float ou uma string (só quando os hashes coincidem e a comparação direta falhou: o caminho rápido não muda).
  Teste `tests/203_hash_matches_eq.py`.

Mensagem melhorada:
- `abs(obj)` com `__abs__` dava `bad operand type for abs()`; agora diz que o `__abs__` não é chamado e que se chama
  o método (`tests/errors/abs_of_instance.py`).

Limitações já documentadas em que o programa tropeçou (mensagens claras, o programa foi adaptado):
`@staticmethod`/`@classmethod`/`@property` dentro de uma classe, `yield from`, `const` é palavra reservada,
`sum()` de objetos, tuplos impressos como listas.
