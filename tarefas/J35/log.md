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
- Achado 4: o erro de contagem de argumentos deixava o quadro da funcao chamada na pilha (`line 0, in f`); agora `fiber->frame_count--` antes do erro (ARG_COUNT_ERROR, seis sitios). tests/errors/arg_count_line.py.
- Achado 5: `None.f()` e `x.f()` em tipos sem metodo davam RuntimeError ("cannot invoke method"); agora AttributeError como o CPython. `nofn(k=1)` dava RuntimeError em vez de NameError; `x(k=1)` com x nao chamavel dava RuntimeError. classify(): "takes ... argument" e "unexpected keyword" sao TypeError (sorted() sem argumentos). tests/170, tests/diff/39.
- Achado 6: um NameError de um nome por definir (GETGLOBAL/CHKDEF) e o TypeError de `for i in 5:` davam a linha do comando anterior. GETGLOBAL/CHKDEF avancam o ip antes do erro (o traceback le uma palavra atras); o FOR_NEXT leva a linha do cabecalho do `for`. tests/errors/undefined_name_line.py, undefined_name_in_function_line.py, for_not_iterable_line.py.
- Limitacao conhecida (bugs.md 107, medida na J30: o teste no OP_GETFIELD_IDXC custou 13% de ciclos em `objects`): `self.x` / `obj.x` por indice nao levanta AttributeError para um campo declarado e nunca atribuido; le None. O mutador deixou de trocar nomes de campos lidos.
- Limitacao conhecida (ordem de avaliacao): `v[f()] = g()` avalia `f()` antes de `g()`; o CPython avalia primeiro o lado direito. O gerador escreve `ix = ...` antes da atribuicao.
- Suite release + --bytecode: 248/248.
