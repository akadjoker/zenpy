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
- Achado 7: um erro dentro de `{...}` de uma f-string dava a linha 1 (o sub-lexer comecava em 1); agora comeca na linha da f-string. tests/errors/fstring_expression_line.py.
- Achado 8: `lista.append(a, b)` acrescentava os dois (agora TypeError, `push` continua variadico); `math.sin()` e outros "expected N argument" davam RuntimeError (classify); as funcoes da tabela `base` ignoravam argumentos a mais (`abs(x, 0)`, `set(a, 0)`, `round(x, 1, 0)`...): maximo nos bits altos de `flags` (ZEN_NATIVE_MAX), arity fixa e o seu proprio maximo, variadicas anotadas. `int` estava registado com 1 mas aceita a base: 2. tests/171, tests/diff/40.
- Limitacoes conhecidas que o mutador evita: len/range/super/iter/next verificam os argumentos ao compilar (erro de compilacao em vez de TypeError em execucao); metodos de str/list/dict/set ignoram argumentos a mais (`'x'.title(0)`); `obj.nome_errado(f())` chama `f()` antes de falhar (o CPython falha antes); tuplos vazios imprimem-se `[]`.
- Suite release + --bytecode: 249/249; corpora 201/201 e 710/710.
- Achado 9 (gate com o binario de stress): `val_nil()` nao inicializava o payload; um `None` de `d.get(k)` era lido como nome por definir (10 de 500 programas de maquina de estados, so no binario -O0). Reduzido pelo `reduce.py --mode stress` a 22 linhas. Correcao em value.h, teste no test_embedding, bugs.md 139.
- Gate da bateria: o limite de memoria (RLIMIT_AS) do driver matava o binario ASAN de stress (499 `stress:crash` falsos); agora so se aplica ao CPython e ao zen de release.
- Achado 9, custo: `val_nil()` limpo em todo o lado falhou o gate (+12,01%, `clear_new_regs` virou memset; depois +3,73% por alocacao de registos). Bissecao por ficheiro/sitio com perf: interpretador (`vm_execute.inl`) fica com `val_nil_bare()` como antes (so LOADNIL e os defaults de campos de classe limpos), `clear_new_regs` com `*p = val_nil_bare()`, `invoke_chain.inl:53` bare, `array_get`/campo por omissao bare; o resto limpo. Gate de velocidade: pior +0,86% (game_frame), limite 1%.
- Gates finais (arvore f1ceb90 + teste de int): release 250/250 e --bytecode 250/250; corpora 201/201 e 710/710; ASAN 250/250; switch dispatch --bytecode 250/250 (build-stress reconfigurado e reposto); GC stress sozinho 250/250 e --bytecode 250/250; speed_gate 08307db: pior +0,86% (game_frame); tools/fuzz/gate.sh: 2000 seeds 0, 1000 mutantes 0, 61 s.
- Teste de `int(1.5, 0)` e `int(7, 2)` (TypeError) em tests/171 e tests/diff/40.
