# J35 log

Branch `j35-bateria` from `origin/main` (a8417f0, J34 merged).

## Feito
- 1. `list.remove(x)` remove o primeiro elemento igual a `x` (com `__eq__`), devolve `None`, `ValueError: list.remove(x): x not in list`, `TypeError` sem argumento. Teste 166, `tests/diff/35_list_remove.py`; `tests/67` usava o indice; `consumidores.md` linha 39 com os quatro sitios do prisma3d-games; bugs.md 127 CORRIGIDO.

## Item 2-4 (ferramentas) e primeiros achados

- tools/fuzz: gen.py, difftool.py, run.py/run.sh, reduce.py, mutate.py, gate.sh; tools/speed_gate.sh reescrito (base em build-speedgate/, nunca `ninja -t clean`); teste a seco contra 08307db: 30 programas, pior +0,06%.
- Achado 1: `list.insert(i, x)` levantava IndexError fora de [0, len]; agora o indice e cortado como no CPython (negativo conta desde o fim). tests/167, tests/diff/36.
- Achado 2: `del a.b[k]`, `del a[i][j]`, `del d["k"][0]` nao compilavam ("Expected '[' after 'del' target"); so `del nome[k]` funcionava. O alvo agora e tudo ate ao ultimo `[`. tests/168, tests/diff/37.
- Achado 3: `|=`, `&=`, `-=`, `^=` em sets criavam um set novo (o alias nao via a mudanca; `def merge(dst, src): dst |= src` nao mudava o do chamador). Quatro opcodes novos que partilham o handler de OP_SUB/BAND/BOR/BXOR e trocam o conteudo do set da esquerda; bytecode 2.23. Com inteiros o caminho rapido e o mesmo. tests/169, tests/diff/38; consumidores.md linhas 41-43.
- tests/cpp/test_embedding.cpp: o caso `xs.insert(2**32, 9)` deixa de esperar erro (agora vai para o fim) e um teste novo confirma fim/inicio.
- Suite release + --bytecode: 243/243 (test_embedding 331/331).
