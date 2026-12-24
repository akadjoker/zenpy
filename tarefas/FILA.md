# FILA: trabalho sem parar até 2026-12-25 07:30

Pedido do utilizador (2026-12-24, 16h): seguir a fila até às 07:30 sem parar e sem perguntas. Objetivo: Python compatível, mas
primeiro **pequeno, rápido e portável**. Este ficheiro é a fonte da verdade: atualizar o **Estado** a cada passo.

## Ciclo de cada tarefa
1. O chefe (sessão «zenpy») lança **um** agente que mexe em `libzen/` e compila. Outro só em paralelo se não tocar nesses
   ficheiros nem compilar. Trabalho mecânico: Sonnet. VM, GC, compilador delicado: Opus.
2. O agente entrega; o chefe lê a diff toda, corre ele próprio os casos novos e um programa real contra o CPython, e só então
   faz commit (um por passo, só com os ficheiros desse passo, sem assinaturas) e push do ramo.
3. Marca o Estado, lança logo a tarefa seguinte. Uma tarefa bloqueada fica anotada com o motivo e passa-se à seguinte.

**Ramos:** um por tarefa, empilhados: `j55-masmorra` -> `j59-alocacao` -> `j62-lacunas` -> `j61-portabilidade` -> `j60-modulos`.
Push do ramo depois de cada commit. Sem force, sem tags, sem releases, sem mudar outros repositórios.
**Tudo com commit e push, sempre:** o que ainda não foi revisto vai a cada batimento para o ramo `wip/noite`, com
`tools/wip_push.sh` (não mexe na árvore nem no índice). Nada de perguntas ao utilizador.
**`main`:** não se junta durante a noite; fica pronto para de manhã, com a lista do que entra.

## Regras fixas (copiar para cada agente)
- Build: `flock -w 3600 /media/projectos/projects/cpp/.build.lock timeout -s INT 480 nice -n 19 ninja -C build-release -j4`.
  Saída 124: passaram 8 minutos, larga a vez e pede outra. Um só pedido na fila por sessão, agentes incluídos. Nunca apagar o
  ficheiro do lock. Lock só durante a
  compilação. Nunca criar pastas de build, worktrees ou cópias. Não matar processos alheios. Disco com ~7 GB livres.
- **Poucos builds** (pedido do utilizador): escrever e rever vários passos seguidos, conferir a sintaxe e só depois compilar tudo
  de uma vez. Nunca um build por correção. Enquanto se espera pela vez, avançar no passo seguinte, nos testes ou na documentação.
- Correr zen com `timeout` e `ulimit -v 4000000`. Sem janelas. Toda a espera tem limite. Verificações até cerca de 1 minuto.
- `run_tests.sh` completo uma vez por tarefa, no fim; nunca dois ao mesmo tempo. Antes disso, `--filter`.
- Valores esperados saem sempre do `python3`. Sem atalhos para passar testes; o que não sair limpo desfaz-se e explica-se.
- Velocidade: instruções no conjunto de `tarefas/J53_bench/gate_list.txt`, contra o binário do início da tarefa: média até
  +0,2 %, nenhum acima de +1 %. Registar `.text`. No `build-release/bin`, só um binário antigo de comparação.
- Diferença para o Python que fique: uma linha em `docs/zenpy_python_compat.md` e erro claro.

## Tarefas
### T1. J55 + J56 + J53 V1 + passo D (a decorrer)
Fecha com commits separados e com os relatórios J57 e J58, `tests/manual/gaps` e `tests/manual/dungeon`.
Trazer também `tests/apps/` de `origin/test/complex-apps` (só os programas).

### T2. J59 (`J59_alocacao_bitmaps.md`), Opus
a) medir alocar / `__init__` / marcar / varrer em `J59_bench/objs.py`, softbody e city. Alocar + varrer < 10 %: parar aqui.
b) marcas e varrimento por bits; c) alocação por bits e varrimento preguiçoso. Commit só do que der ganho.
Se (b) ou (c) não derem ganho: desfazer, escrever os números e seguir. Extra pequeno: `& | ^` com constante, se medir ganho.

### T3. J62 (`J62_lacunas_linguagem.md`), Opus nos bugs, Sonnet na biblioteca
a0) **primeiro de tudo:** um `return` dentro de `__init__` faz o construtor devolver `None` (também no build de 24/12 17:38);
instância com `__hash__`/`__eq__` não encontra chaves `str` nem lista (`{"s": 1}.get(N("s"))`); `del obj[k]` não chama
`__delitem__`; `obj[1:2]` não chama `__getitem__`; `dict(obj)` parte strings de 2 letras em pares; `File.flush()`.
**crash:** `collect()` dentro de uma função passada a `map` liberta a lista em construção (binário antigo também); classe definida num
método de uma classe com campos destrói os campos da de fora; `def f(a, b=2, *r)` chamada por uma nativa exige o `b`;
`Signal.emit` com ouvinte nativo estraga o argumento dos seguintes; `make_instance` com mais de 16 argumentos (lido, não corrido).
a) bugs: `+=` sem `global`, `zip(it, it)`, `str(e)` sem `super()`, `True & True`, `class C(object)`, `in` gerador, ternário em várias
linhas, `elif` 249 no topo; argumentos por nome a uma função decorada seguem a assinatura errada (`f(a=1)` chega ao decorador como
`[1] {}`); `map`/`filter` sobre um gerador sem fim (no mínimo documentar); `StopIteration` que sai de um gerador.
b) compilador: `*a` em literais, `else` em ciclos, `yield from`, `yield a, b`, `t = 1, 2`, `...`, `__file__`, `typing`/`__future__`
ignorados, `class C[T]` e alias de tipo, parâmetros só por nome, gerador como valor, `del`/atribuição a fatia.
   **Primeiro estes cinco, pedidos pela sessão Animator** (2026-12-24, uso real; objetivo: um modelo escrever o script à primeira):
   `f(*a, 3)` e `f(*a, *b)`; `class K(mod.Base)`; `[*a, 3]` e `{**d, "y": 2}`; `g = (x for x in xs)`; `mod._private()`.
   **E da sessão cocoshape:** `__call__` numa instância (`d(1, 2)`, valores por omissão e nomes, herdado, como `key=`, guardada num
   atributo ou lista), só no ramo de falha do `OP_CALL`, sem custo para as outras chamadas; `f(1, *q, 4)`, `f(*q, 5, e=7)`.
   Avisar o Animator e o cocoshape do commit quando estiverem feitos.
c) biblioteca: `set.update/pop`, `removeprefix/suffix`, `casefold`, `startswith` com tuplo e início, `popitem`, `fromkeys`,
`bit_length`, `id`, `vars`, `map` com vários, `filter(None)`, `dict | dict`, `sys.maxsize/platform`, `for line in f`.
d) estudo com medição, sem adotar sozinho se custar: bit de tuplo (`(1, 2)` escrito como tuplo); `@property` no ramo de falha.
No fim: TheAlgorithms uma vez (`tests/manual/thealgorithms/run.py --stubs`, ~15 min, de noite) e comparar SAME com 542.

### T4. J61 (`J61_portabilidade_tamanho.md`), Opus na portabilidade, Sonnet no CI
a) causas do CI vermelho, uma a uma; b) lançar o workflow `CI` à mão no ramo (`gh workflow run ci.yml --ref j61-portabilidade`;
o repositório é público e só o `CI`, nunca o `Release`) e corrigir até ficar verde, no máximo 6 corridas;
c) tamanho e arranque, uma mudança de cada vez, com números antes e depois.

### T5. J60 (`J60_modulos.md` + `J43_modulos.md`)
a) infraestrutura (perfis, `xml` com opção, módulos na linguagem embutidos), Opus; b) `string`, `operator`, `functools`, `itertools`,
`bisect`, `copy`; c) `collections`; d) `re` sobre `ct::regex`, Opus; e) `base64`, `hashlib`, `csv`; f) `datetime`, `statistics`,
`textwrap`, `logging`. Uma app real por grupo, igual no `python3`. O `zlib` fica para o fim: miniz é decisão do utilizador.

### T6. Se sobrar tempo
Dois programas reais novos em Python natural (ferramenta de linha de comandos com ficheiros; simulação com muitos objetos) contra o
CPython; corrigir o que aparecer. Depois, perfil dos 3 programas pesados e atacar o maior custo sem JIT.

## Às 07:30
Parar de lançar trabalho, deixar a árvore limpa ou descrita, tudo com push. Resumo curto para o utilizador: feito, números antes e
depois, o que não deu, decisões dele (juntar em `main`, miniz, tuplos).

## Estado
- [x] T1 feita e com push às 18:15 (51914d1..09a5547): 372 testes passam, instruções -2,1 % em média; acima do limite só
  `method_call` +1,26 % e `call_m_typed` +1,21 % (registos do clang), aceite; `.text` +15 KB
- [ ] **T2 (J59) a decorrer** desde as 18:15, ramo `j59-alocacao`, base `build-release/bin/zen.09a5547`
- [x] T5b escrita e revista: `string`, `operator`, `functools`, `itertools`, `bisect`, `textwrap`, `statistics` (11 programas iguais ao
  CPython, `tests/manual/modapps/run.sh`). Falta embutir (T5a). O `copy.py` é provisório: o `deepcopy` marca as listas de origem
  enquanto corre e não copia instâncias; refazer em C++ (tabela por endereço, sem tocar na origem) antes de embutir.
- [x] T5e/f em parte: `csv`, `datetime`, `logging`, `collections` (sem `deque`) escritos, 17 programas iguais ao CPython. Por fazer
  em C++: hora local em `time` (`localtime`, `strftime`) para `datetime.now()`; `deque`; rever `collections` depois do `__delitem__`.
- [ ] T6 adiantada: caça a bugs com scripts naturais em `tests/manual/natural2/`, sem builds (Sonnet), 17:55
- [ ] T3  - [ ] T4  - [ ] T5  - [ ] T6
