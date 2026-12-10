# J40: JIT, registo

## 2026-12-10: nível 1 (ramo `j40-jit-1-template`)

Build: `cmake -S . -B build-jit -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_COMPILER=clang
-DCMAKE_CXX_COMPILER=clang++ -DZEN_JIT=ON -DZEN_BIN_DIR=$PWD/build-jit/bin`. Sem `ZEN_JIT` (o normal) nada muda no
intérprete: tudo está atrás de `#if ZEN_JIT`.

Ficheiros: `libzen/src/jit.h`, `libzen/src/jit_x64.cpp` (emissor x86-64 à mão + tradutor), o gancho no `OP_FORLOOP`
de `vm_execute.inl` (só `execute_plain`, nunca no `execute_metered` nem com `ZEN_DEBUG_HOOK`), dois campos no
`ObjFunc` (`jit_counter`, `jit`), `jit_free` ao libertar a função, opção `ZEN_JIT` no CMake.

Como funciona:
- Cada `FORLOOP` desconta `fn->jit_counter`; a zero chama `jit_backedge(fn, pc, R)`. O primeiro encontro de um ciclo
  marca-o (morno) e põe o contador no limiar (1000 voltas da função); o seguinte compila-o. Com um ciclo compilado
  na função o contador fica a 1 (cada volta de trás pergunta; o ciclo compilado corre todo lá dentro, por isso é uma
  pergunta por entrada no ciclo).
- O código compilado é `int32_t loop(Value *R)`: começa no `FORLOOP`, corre o corpo, e devolve o pc onde o
  intérprete continua. Cada instrução lê `R[]`, verifica `type == VAL_INT` (guarda), calcula e escreve como o
  caminho int do intérprete; uma guarda que falha devolve o pc dessa instrução com `kGuardExit` e o intérprete
  corre-a. Um ciclo com 64 saídas por guarda é abandonado (ex.: chamado com floats).
- Opcodes: `LOADI`, `MOVE`, `ADD/SUB/MUL` (+ `_AUG`), `BAND/BOR/BXOR` (+ `_AUG`), `ADDI/SUBI/MULI`,
  `ADDK/SUBK/MULK/MODK` (constante int lida ao compilar; `MODK` por potência de 2 é um `and`, por -1 dá 0),
  `LT/LE/EQ/NE JMPIFNOT`, as formas `K` e `I`, `JMP`, `FORLOOP`. Um opcode fora da lista: o ciclo não compila.
- Memória: `mmap` RW, copia, `mprotect` RX (nunca W e X juntos). Uma página por ciclo.
- Ambiente: `ZEN_JIT_THRESHOLD=n` (1 compila à primeira volta), `ZEN_JIT_OFF=1`, `ZEN_JIT_VERBOSE=1` (o que
  compilou e porque não), `ZEN_JIT_DUMP=dir` (o código de cada ciclo; ver com
  `objdump -D -b binary -mi386:x86-64 -M intel dir/f_12.bin`).

Números (user time, 10 M voltas):

| ciclo | CPython | zen interp | zen JIT |
|---|---|---|---|
| `s = s + i*3; if s > 1e6: s -= 1e6` | 1120 ms | 109 ms | 28 ms |
| `lcg` (`* + %` por 2**31, `&`) | 2406 ms | 187 ms | 102 ms (com `idiv`; o `and` da potência de 2 veio depois) |
| microbench `forrange_empty` | 0,29 s | 0,07 s | 0,02 s |

Verificação: teste 209 (guardas a falhar a meio, break, encaixados, reatribuir a variável do ciclo, while dentro,
overflow, módulos negativos, todos os saltos, floats e strings) igual no zen sem JIT, com JIT e limiar 1; os 226
`tests/*.py` iguais com JIT desligado e com limiar 1 (só diferem os que imprimem tempos); demos cas, chess, codec,
game, interp, logpipe, sheet, textkit, cpu, spatial iguais.

O que bloqueia os ciclos reais (contado nas demos com limiar 1): `GETINDEX` (`xs[i]`), `GETFIELD`/`GETFIELD_IDX`
(`obj.x`), `GETGLOBAL`/`SETGLOBAL`, `LOADK` de float/string, `CALLGLOBAL`, `FORPREP` (o ciclo de fora de ciclos
encaixados), `MODI`, `LT` (comparação que dá bool). Nas demos compilou quase nada: o nível 1 é o esqueleto.

Próximo (ainda nível 1, baratos): `LOADK` (cópia de 16 bytes do pool), `MODI`, comparações que dão bool,
`GETINDEX` de lista com índice int (verificar `OBJ_ARRAY`, limites, copiar 16 bytes). Depois nível 2 (guardas só à
entrada, valores em registos da máquina, floats SSE2).

### Mais opcodes no nível 1

`LOADK` (cópia dos 16 bytes da constante, endereço fixo no código), `MODI`, `LT/LE/EQ` que dão bool (`setcc`),
`JMPIF/JMPIFNOT` para bool e int, `GETINDEX` de lista com índice int (verifica `VAL_OBJ` e `OBJ_ARRAY`, índice
negativo somado ao tamanho, fora do alcance sai para o intérprete, que levanta o `IndexError`; um dict sai também).
Teste 209 com índices negativos, fora do alcance apanhado, dict no lugar da lista, floats na lista, constantes,
`% imm`, bools.

Diferencial (JIT desligado contra limiar 1, mesmo binário): 226 testes iguais (fora os 2 que imprimem tempos), 11
demos iguais. Compilam agora 3 ciclos no cas e 1 no cpu; o resto das demos continua bloqueado por `GETFIELD`,
globais e chamadas.

### Campos e globais

`GETFIELD_IDX` (verifica `OBJ_INSTANCE` e `num_fields`), `GETFIELD_MUL`/`GETFIELD_SUB` (a palavra 2 é um `MUL`/`SUB`
inteiro; uma guarda que falha nela sai para pc + 1, como o intérprete faz), `GETGLOBAL` (o ponteiro do array lido a
cada vez por `VM::globals_address()`, porque o array muda de sítio quando cresce; None, global por definir e strings
saem para o intérprete). Teste 209 com `self.x`, globais int/lista/string e uma global definida depois.
Demos iguais com limiar 1; compilam 3 ciclos no cas, 1 no chess (abandonado depois por guardas), 1 no cpu.

Suite completa (uma vez, 2026-12-10, `ZEN=build_release/bin/zen ./run_tests.sh`, 301 s): 337 de 337.

## 2026-12-10: nível 2, passo 1: floats (ramo `j40-jit-2-guardas`)

Cada operação é especializada pelo tipo que cada registo tem quando o ciclo compila (o `R[]` da última volta é o
perfil), sempre com guarda. Caminho float em SSE2 com a semântica do intérprete: mistos int/float convertem o int
(`cvtsi2sd`, como `to_number`); `DIV` dá sempre float e sai com divisor 0 ou NaN; `DIVK` sem verificação (o
intérprete dá inf); `NEG` de float troca o bit do sinal (`-0.0` certo); comparações float com `ucomisd` e `jb/jbe`
(NaN dá falso); comparação mista com constante int só quando |k| <= 2**53 (aí a comparação exata do intérprete é a
dos doubles); mistas registo/registo saem. Floats em `ADD/SUB/MUL(+_AUG)`, `ADDI/SUBI/MULI`, `ADDK/SUBK/MULK`,
`DIVK`, `DIV`, `NEG`, `LT/LE` com bool, saltos `LT/LE` registo/registo, `K` e `I`.

Um ciclo que sai 64 vezes pelas guardas é recompilado com o perfil de agora (até 2 vezes), depois abandonado.

Teste 209: somas float comparadas com o CPython (repr), NaN, ±inf, -0.0 nas comparações, divisão por zero
apanhada, mistos. Diferencial: 226 testes e 12 demos iguais (softbody com 20 frames).
Ciclo float (5 M voltas, 6 operações e 2 ifs): CPython 842 ms, interpretador 235 ms, JIT 68 ms, mesmo resultado.
Nas demos de física ainda não compila nada: `GETFIELD` por nome, ciclos encaixados (`FORPREP`), `SETINDEX`,
chamadas, `LEN`.

### Passo 2: ciclos encaixados, `SETINDEX`, `LEN`

`FORPREP` no código compilado com passo 1 (`range(n)`, `range(a, b)`; outro passo sai), o número de voltas como o
intérprete (uint64, limitado a 2**63 - 1); `FORLOOP` interior volta ao seu corpo ou segue. `SETINDEX` de lista com
índice int, sem barreira (o intérprete não tem: o coletor não é incremental); uma string sai (o intérprete marca-a
partilhada). `LEN` de lista. Teste 209: grelha com ciclos encaixados, intervalos vazios, passo 2, escrita com
índices negativos, fora do alcance, strings, `len` de lista e de string.

Diferencial: 226 testes e 12 demos iguais. Compilam agora 18 ciclos no softbody, 4 no cpu, 1 no interp; o softbody
não acelera (0,47 s nos dois): os ciclos quentes param em `GETFIELD` por nome (8), `CALL` (4), `MOD` (4),
`INVOKE_VT_R` (4), `INVOKE_R` (3).

### Passo 3: `GETFIELD` por nome, `MOD`, `== None`

- `GETFIELD` por nome: o índice do campo vem da instância que o registo tinha ao compilar; em execução a
  verificação é a do próprio intérprete, `klass->field_names[fi] == nome` (string internada, viva nas constantes):
  certo para qualquer classe, também uma reciclada no mesmo endereço. Campo None/em falta, propriedade, método ou
  outro recetor: o intérprete. Sem instância no perfil: a instrução é sempre uma saída.
- `MOD` int/int com o sinal de Python (divisor 0 sai; -1 dá 0 sem `idiv`).
- `JMPIFEQNIL`/`JMPIFNEQNIL` (uma instância sai: pode ter `__eq__`).

Teste 209: duas classes com o mesmo campo em índices diferentes no mesmo ciclo, campo None. Diferencial: 226 testes
e 12 demos iguais. Compilam: cas 9, codec 4, cpu 4, chess 3, interp 1, softbody 18 (12 recompilações, 6
abandonados). O softbody continua igual em tempo (0,46 s / 0,48 s): o que falta nos ciclos quentes são só chamadas
(`CALLGLOBAL` 6, `INVOKE_VT_R` 5, `INVOKE_R` 5, `CALL` 4, `INVOKE` 2).

### Passo 4: chamadas a nativas (`CALLGLOBAL`, `CALLMOD`, `CALL`)

O código compilado chama uma função da VM em C++ (`VM::jit_call_global`, `jit_call_mod`, `jit_call_reg`, em
`vm_dispatch.cpp`) que faz o mesmo que o caminho nativo do intérprete: as mesmas verificações, strings marcadas
partilhadas, `call_native`, resultados copiados (`divmod` desempacotado incluído), o ip do frame guardado onde o
intérprete o guarda. À volta da chamada só se guarda o `rdi` (R), que também alinha a pilha. A resposta:
- feita: segue;
- não é uma nativa simples (função zenpy, classe, método, `*args`, nomes): sai na própria instrução, nada feito;
- erro: sai com `kJitErrorExit` e o intérprete vai direto ao seu caminho de erro (o `try` do mesmo frame ou de cima
  apanha, o traceback tem as mesmas linhas);
- coleta em atraso: sai na instrução seguinte. `jit_backedge` também não entra no código compilado com uma coleta em
  atraso: o `FORLOOP` do intérprete tem o ponto seguro. Antes nenhum ciclo compilado alocava.

Uma nativa pode chamar código zenpy que volta a entrar no mesmo ciclo: `JitLoop::active` conta as execuções em
curso e o código só é libertado para recompilar com zero.

`CALLGLOBAL` compila só se a global for nativa ao compilar; `CALL` e `CALLMOD` sem perfil (o registo do callee tem
o resultado na volta de trás).

Teste 209: `math.sqrt`/`min`/`abs`/`max`, `int("x")` apanhado dentro do ciclo e propagado para fora, `min` trocado
por uma função zenpy e reposto, `divmod` com dois resultados, `str(i)` em 200 mil voltas (memória igual: 6,4 MB
contra 6,3 MB com 3 M voltas). Valores do CPython. Diferencial: 226 testes e 12 demos iguais.
Ciclo com 3 nativas por volta (5 M voltas): intérprete ~330 ms, JIT ~220 ms, CPython 1094 ms. O softbody fica igual
(2,0 s, 240 frames): os ciclos quentes param agora só em métodos e funções zenpy (`INVOKE_R` 7, `INVOKE` 2,
`INVOKE_VT_R` 2, `CALLGLOBAL` de uma função zenpy 1). `try` dentro do ciclo também não compila.

### Correção: ciclo abandonado deixava a função mais lenta

Um ciclo compilado, recompilado 2 vezes e abandonado deixava `JitInfo::any_compiled` a verdadeiro: o contador ficava
em 1 e cada volta chamava `jit_backedge` só para devolver -1. `c = a + b` com `V2.__add__`, 3 M voltas: intérprete
340 ms, JIT 426 ms. Agora `refresh()` recalcula depois de compilar e de abandonar (um ciclo à espera de recompilar
conta); igual ao intérprete. Diferencial: 226 testes e 12 demos iguais (em duas partes, cada uma abaixo de 1 min).

### Medição antes das chamadas a funções zenpy (3 M voltas)

| ciclo | intérprete | JIT | CPython |
|---|---|---|---|
| `t + a.x*b.x + a.y*b.y` escrito no ciclo | 144 | 30 | 171 |
| `t + a.dot(b)` (método) | 186 | 199 | 319 |
| `t + dot(a, b)` (função) | 221 | 181 | 272 |
| `V2(a.x + b.x, ...)` | 245 | 230 | 694 |
| `a + b` (`__add__`) | 340 | 357 | 934 |

A chamada no intérprete custa ~15-25 ns; o resto é o corpo interpretado. Softbody (perf, sem JIT): 75 % no
intérprete, 6 % `invoke_operator`, 6 % GC, 3,5 % `new_instance`. O ganho está em compilar o corpo das funções
chamadas.

### Passo 5a: funções zenpy chamadas do código compilado (`CALL`, `CALLGLOBAL`)

Funções compiladas inteiras (`JitInfo::func`): o código começa no pc 0, o `RETURN` de um valor devolve
`kJitReturn | registo`, outros `RETURN` saem para o intérprete. Os tipos de uma função vêm dos argumentos da chamada
que a compila e seguem as instruções por ordem (`Translator::learn`): um campo lido fica com o valor do campo na
instância de amostra, uma soma de floats é float, uma chamada é desconhecida. Os ciclos continuam com o perfil da
volta de trás.

A chamada (`VM::jit_call_closure`): o caso comum do `op_call_shared` (argumentos certos, sem omissões, não genérica,
não gerador, um resultado). Empilha o frame como o intérprete, com o ip do chamador depois da chamada. Compilada, a
função corre ali e o frame sai como no `OP_RETURN`. Ainda fria (conta chamadas até ao limiar), o frame fica para o
intérprete e o código sai com `kJitReload`: o `FORLOOP` faz `LOAD_STATE` do frame de cima e continua nele. Uma guarda
que falha dentro da função também deixa o frame, com o ip nesse pc; em cada nível o código sai com `kJitReload`. Um
erro dentro sai com `kJitErrorExit` e o intérprete faz `LOAD_STATE` antes do caminho de erro (o traceback tem os
frames todos). Uma função que não compila: `JIT_CALL_NOT`, e o ciclo acaba abandonado pelas guardas.

Teste 209: 15 casos novos (valores do CPython): tipos que mudam dentro da função, erro apanhado e erro a dois
níveis, `fib` recursivo, guarda que falha a meio (`p.tag == None` com uma tag), ciclo dentro da função, global
trocada para outra função. Igual com JIT desligado e com limiares 1, 50 e 1000. Diferencial: 226 testes e 12 demos
iguais.

10 M chamadas a `dot(a, b)`: intérprete 0,57 s, JIT 0,36 s. O corpo compilado custa ~6 ns; a cadeia de funções
auxiliares em C++ (thunk, `jit_call_global`, `jit_call_closure`, `jit_function`, `jit_run_function`) ~30 ns. Próximo:
empilhar o frame e chamar o código em código máquina, o C++ só para os casos raros.
Visto de passagem: `GETFIELD` de um campo None sai sempre para o intérprete (não distingue None de em falta).

### Passo 5b: a chamada a uma função compilada em código máquina

`Translator::script_call`, antes do caminho com a função auxiliar no `CALL`/`CALLGLOBAL` com um resultado: verifica
que o callee é uma closure cuja função está compilada e é chamada da forma simples (`JitLoop::fast_nargs` = aridade
enquanto compilada, -1 de resto), que há frame e pilha; empilha o frame com os mesmos campos que o intérprete (ip do
chamador, closure, constantes, upvalues, func, ip, base, ret_reg, ret_count), limpa os registos novos, conta
`active`, chama o código e, no `kJitReturn`, copia o resultado e tira o frame (`stack_top` volta ao fim do frame do
chamador). Uma coleta em atraso sai depois da chamada. Se não terminou, `jit_unfinished` (C++) guarda o ip na função
de cima e conta a guarda; o código sai com `kJitErrorExit` ou `kJitReload`. Qualquer verificação que falha vai para o
caminho com a função auxiliar, logo a seguir. Novas formas no emissor para os 16 registos (`rm`, `ld`, `st`, ...).

3 M chamadas a `dot(a, b)`: intérprete 173 ms, JIT 58 ms (antes 0,36 s / 10 M; o corpo escrito no ciclo 29 ms).
Teste 209 com limiares 1, 50 e 1000; diferencial: 226 testes e 12 demos iguais.
GC stress com JIT (`build-jit-stress`, clang RelWithDebInfo, `-DZEN_DEBUG_STRESS_GC`, `ZEN_GC_STRESS_EVERY=50`,
limiar 1): teste 209, os 15 casos das chamadas, softbody (10 frames), cas e cpu iguais ao intérprete.

### Passo 5c: métodos zenpy (`INVOKE`, `INVOKE_R`, `INVOKE_VT`, `INVOKE_VT_R`) e strings partilhadas

`script_call` com `CALL_METHOD`: recetor instância, o método no slot da vtable da classe (fora do tamanho ou vazio:
o caminho auxiliar, que procura também nos pais, `VM::jit_call_method`); o frame começa no recetor (self) e o
resultado volta a `R[A]`. As formas `_R` copiam primeiro o recetor, como o intérprete. `jit_call_closure` ganhou
`base`/`so` (self) para servir funções e métodos.

Corrigido de 5a/5b: o intérprete marca como partilhadas as strings passadas a uma função antes de a chamar (a função
pode crescê-las no lugar com `+=`); as duas chamadas do JIT (C++ e código máquina) não o faziam. Agora fazem; o caso
está no teste 209 (`s += "!"` dentro do método, a string de quem chama fica igual).

3 M chamadas a `a.dot(b)`: intérprete 153 ms, JIT 64 ms. Teste 209 com 11 casos de métodos (do CPython), limiares 1,
50 e 1000; diferencial 226 testes e 12 demos iguais; GC stress com JIT igual (testes das chamadas, 209, softbody,
cas, cpu). Softbody igual (1,95 s): compilam `V2.cross` e `V3.dot`; os ciclos quentes são abandonados por guardas
(operadores entre `V2`/`V3` e construção de instâncias) e param em `FOR_NEXT`, `SETFIELD_IDX`, `IS`, `NOT`, `SHR`.

### Passo 5d: construção de instâncias, `SETFIELD_IDX`, `_IDXC`, e tipos seguidos também nos ciclos

- `C(args)`: em C++ (`VM::jit_construct`) para `CALL` e `CALLGLOBAL`, todas as verificações antes de alocar e de
  escrever `R[A]` (o intérprete, num `CALL` que repete, lê a classe de `R[A]`); em código máquina para `CALLGLOBAL`
  (`CALL_CONSTRUCT`): classe construível sem construtor nativo nos pais (ciclo sobre os pais), `__init__` compilado
  no slot da vtable; aloca por `new_instance`, `R[A]` = a instância, e o `__init__` corre como método. Uma
  verificação tardia que falha vai para o caminho auxiliar, que relê a classe da global.
- `SETFIELD_IDX` (string sai), `GETFIELD_IDXC` e `SETFIELD_IDXC` (verificação do nome como o intérprete; a segunda
  palavra, por nome, fica para o intérprete).
- Os ciclos também seguem os tipos instrução a instrução a partir da volta de trás (`learn`): o frame de um
  `__init__` sobrepõe-se aos registos do chamador e limpa-os, e o perfil da volta de trás dizia None onde a meio do
  corpo há um float (o ciclo era abandonado). O resultado de uma chamada fica com o valor da volta de trás.

5 M `V2(a.x + b.x, a.y + b.y)`: intérprete 556 ms, JIT 367 ms (pela função auxiliar era mais lento que o
intérprete: ~25 ns de cadeia C++ por construção). Teste 209 com 8 casos de construção; diferencial 226 testes e 12
demos iguais; GC stress com JIT (`ZEN_GC_STRESS_EVERY` 20 e 50) igual nos testes das chamadas, 209, softbody, cas,
cpu e game. Softbody igual (2,0 s): 11 ciclos abandonados por guardas; falta ver quais.

### Passo 5e: operadores entre instâncias e igualdade entre floats

- `+ - * /` (e `_AUG`) com uma instância no perfil: o método `__add__` & co. do slot de operador da classe, ou o
  refletido (`2.0 * v`: só quando o da esquerda é int ou float, como `try_binary_operator`). O frame vai por cima
  do frame inteiro do chamador, como em `invoke_operator` (self, other), com `ret_reg` = A: se o método parar a meio
  e o intérprete o acabar, o `RETURN` dele escreve no registo certo. Código máquina (`CALL_OPERATOR`) e C++
  (`VM::jit_call_operator`, que conta e compila o método enquanto está frio). As operações com constante
  (`v * 0.5`) fazem o que o `ZEN_CONST_DEOPT` do intérprete faz: a constante no outro registo da palavra 2, e a
  palavra 2 como operador.
- `EQJMPIFNOT`/`NEJMPIFNOT` de dois floats (NaN diferente).
- Visto de passagem, não é do JIT: `NoOp() + 1` não levanta `TypeError` no zen (no CPython levanta).

3 M `a + b` com `__add__`: intérprete ~340 ms, JIT 186 ms; `V2(...)` 108 ms. Teste 209 com 7 casos de operadores;
diferencial 226 testes e 12 demos iguais; GC stress igual (testes das chamadas, 209, softbody, cas, game, physics).
Softbody igual (2,0 s): compilam 15 funções, 12 ciclos ainda abandonados por guardas.

### Passo 5f: aritmética com dois caminhos (int e float) e o campo do `GETFIELD_MUL`

- `num_arith`: `ADD/SUB/MUL(+_AUG)`, `ADDI/SUBI/MULI`, `ADDK/SUBK/MULK` primeiro pelo caminho que o perfil viu e,
  se o tipo for outro, o caminho completo do intérprete (dois ints em int64; um float de qualquer lado, tudo em
  double) em vez de uma saída. Só um valor que não é número sai. `DIV`/`DIVK` convertem qualquer número. Um método
  chamado umas vezes com ints e outras com floats (`V2.__mul__(s)`) deixava de ser abandonado só por isso.
- `GETFIELD_MUL`/`_SUB`: a palavra 2 é especializada com o valor do campo acabado de ler (antes via o valor antigo
  do registo: `self.gravity * h` não era visto como operador de um `V2`).

Teste 209 com 2 casos de tipos alternados; diferencial 226 testes e 12 demos iguais; 209 em GC stress igual.
Softbody: de 12 ciclos abandonados para 4 (`keep_area`, `push_out`, `collide_world`, `collide_bodies`).

### Passo 5g: tipos vistos nas saídas, comparações mistas e os últimos ciclos do softbody

- Recompilar logo na saída: ao fim das 64 saídas, o ciclo é compilado outra vez no momento da saída, enquanto `R`
  tem os valores exatos que falharam (antes era no próximo back edge, que via só o que o registo tinha lá: o
  resultado de uma chamada, como `perp()`, é aí outra coisa).
- Dicas por função (`JitInfo::hints`, até 24): os registos B e C da instrução que falhou, guardados e usados em
  todas as compilações seguintes da função (ciclos e função inteira). Sem isto a 2.ª recompilação esquecia a 1.ª
  e voltava a falhar lá. Os valores são marcados pelo GC com a função (`jit_mark`), com barreira de escrita.
- Comparações mistas int/float (`LT/LE/EQ`, `*JMPIFNOT`, `*KJMPIFNOT`, `*IJMPIFNOT`): os dois em double, um int só
  se |i| <= 2^53 (aí a comparação exata do intérprete é a mesma em double), senão sai. `EQ` com NaN dá False. As
  versões com imediato: o caminho int primeiro, o float a seguir em vez de saída.
- `xs.append(v)` / `push` no helper dos métodos (`invoke_array.inl` é código do intérprete, não se chama).
- Um método que não compila (`inside`: `LOADBOOL`) já não faz o chamador sair: o frame é posto e o intérprete
  corre-o (`kJitReload`), como uma função fria.
- Novos opcodes: `LOADBOOL`, `NOT` (bool, int, None; uma instância sai por causa do `__bool__`), `IS`
  (mesmo tipo e mesmo objeto/int/bool, None is None; um float sai), `LOADNIL`.
- Fica de fora: `"s" + str(i)` (soma de strings sai sempre), `FOR_NEXT`, `SHR`, `SETGLOBAL`.

Diferencial 238: iguais (bench_full e bench_math imprimem tempos; o 137 passou do timeout de 40 s nos dois modos com a máquina carregada, load 11). Tempo do softbody por medir: máquina carregada.
Softbody: nenhum ciclo abandonado (eram 4). Teste 209 com 9 casos novos (valores do CPython), igual com o JIT
desligado, limiar 1, limiar 50 e GC stress.

### Passo 6a: entrar no código compilado a partir do intérprete, e `for x in xs`

Medido com perf antes: só ~9 % do tempo do softbody corria em código compilado, ~70 % no intérprete. Entrava-se
no JIT só pelos `for i in range` e as funções só corriam compiladas se chamadas de código compilado. Ganho: ~7 %.

- `jit_enter`: o `ENTER_FRAME` do intérprete (todas as chamadas de funções de script passam lá) decrementa
  `ObjFunc::jit_calls`; a zero chama `jit_enter`, que compila a função quando quente e a corre. O `RETURN` compilado
  devolve `kJitReturn | pc << 8 | reg` e o intérprete corre ele próprio esse `RETURN` (resultados, pop do frame,
  tudo como sempre). Função compilada: o contador fica em 1, todas as chamadas entram.
- `FOR_NEXT` (`for x in lista`): compilado dentro de funções e como entrada de ciclos (`jit_backedge` no
  `FOR_NEXT` do intérprete, como no `FORLOOP`). Só listas; outra coisa (gerador, string) sai antes dele e o
  intérprete corre esse `FOR_NEXT` (sem voltar a pedir ao JIT no mesmo pc). Um ciclo sobre um não-lista não compila.
- `SHR` (dois ints, 0 <= shift < 64), `RSUBK` (`1.5 - x`), `NEWARRAY` e `UNPACK` (helper `VM::jit_op`), os
  `*KJMPIFNOT` com constante int: caminho int e depois float (antes só com perfil float ou não compilava).
- Até 4 recompilações (eram 2): cada uma junta dicas de mais um pc.

Softbody: **JIT 1156 ms, intérprete 2120 ms (1,8x)**; antes deste passo 1819 contra 1949 ms. Mesma saída.
- Bug encontrado pelo diferencial (demo `cas` com segfault no limiar 1): o `JitInfo` criado no back edge (`calloc`)
  ficava com `func.fast_nargs` 0, não -1; uma função sem argumentos cujo ciclo aqueceu primeiro parecia compilada
  inteira e o código compilado chamava o seu `code` nulo. Já existia; a entrada pelo intérprete tornou-o visível.
  Caso no 209.
Diferencial 238 iguais (só bench_full e bench_math, que imprimem tempos); GC stress igual em 209, softbody e cas.

### Passo 6b: listas, strings, verdade, `__neg__`, `SETFIELD` e a regra de abandono

- `APPEND` (construção de listas do compilador): em código máquina enquanto há espaço e o valor não é um objeto
  (um objeto precisa da barreira de escrita do GC); senão o helper `VM::jit_op`.
- `LEN` de strings, dicts e sets pelo helper (listas em código máquina). Soma de strings (`ADD`/`ADD_AUG` com o
  perfil de duas strings) pelo helper, como o intérprete: no próprio sítio só se `A == B` e nada mais no frame
  aponta para a string.
- `JMPIFNOT`/`JMPIF`: a verdade de None e de listas (vazia = falso), além de bool e int; o resto sai.
  `EQJMPIFNOT`/`NEJMPIFNOT` de dois bools (`(a.y < p.y) != (b.y < p.y)`).
- `NEG` de uma instância: o `__neg__` pelo helper (`try_unary_operator`, como o intérprete; a pilha da fibra
  nunca muda de sítio, o `R` do código compilado continua válido).
- `SETFIELD` por nome: o índice do campo tirado da instância do perfil, verificado em execução (nome no
  `field_names[fi]`); uma string guardada num campo é marcada partilhada, também no `SETFIELD_IDX` (que antes saía
  para strings).
- Dicas guardadas em todas as saídas, não só na 64.ª.
- Regra de abandono: uma função inteira só encontra o pc seguinte que falha depois de os anteriores passarem
  (cada saída deixa o resto ao intérprete), por isso recompilar para um pc novo é progresso e não conta (até 16
  pcs); só conta voltar a falhar num pc já visto (2 vezes). Softbody: nenhuma função ou ciclo abandonado.
- Visto de passagem, não é do JIT: `len("héllo")` dá 6 no zen (conta bytes), 5 no CPython.

Softbody: **JIT 1036 ms, intérprete 2033 ms (2,0x)**. Teste 209 com 12 casos novos, igual nos 4 modos.
Diferencial 238 iguais (só bench_full e bench_math); GC stress igual em 209, softbody e cas.

### Antes do item 4: apps de teste (`tests/manual/jitapps`)

typechaos, raytrace, forth e ecosim, iguais ao CPython com JIT desligado, no limiar 1, por omissão, em GC stress e em ASAN.
- Bug 167 (do intérprete, não do JIT): um gerador retomado por baixo de uma chamada nativa parava a meio (stop depth da
  fibra errada). Corrigido em `bfe64f4`, teste 210.
- raytrace 240×120: JIT 346 ms, sem JIT 478 ms (CPython 1125 ms).
- forth: 732 → 682 ms. O ciclo quente é um `while True` numa função chamada ~30 vezes, e o salto para trás de um
  `while` nunca chama o JIT (só o `FORLOOP` e o `FOR_NEXT`). Próximo passo antes do item 4: entrada no JIT pelos
  `while`.

### Passo 6c: `while`, `raise`, `return` em ciclos, `//`, `<<`, `is None`, `xs.pop()`

As apps mostraram o que faltava ao JIT:
- Entrada pelos `while`: o `JMP` para trás do intérprete conta e chama `jit_backedge` como o `FORLOOP`. A região é
  `[alvo, JMP]` e fecha com um salto para o alvo. Um `continue` (também é um `JMP` para trás) faz uma região menor, também certa.
- `RAISE`: saída simples (não é uma guarda falhada, por isso um `raise` apanhado em cada volta não faz desistir). Um troço
  em linha reta (sem saltos, até 32 instruções) que acaba num `RAISE` é frio: cada instrução vira saída, cada uma com
  o seu label (`cold_run`, `instruction_word_count` exportado de `bytecode.cpp`). Assim o `E("msg")` antes do
  `raise` já não conta como guarda falhada.
- `return` dentro da região de um ciclo: saída simples (o intérprete faz o `RETURN`).
- `IDIV` (dois ints, divisão inteira por baixo como no Python; divisor 0 é saída simples; -1 é `neg` e só sai no
  overflow), `IDIVI` (potência de 2 com `sar`), `SHL` (0..63 e sem bits perdidos; o resto vai ao intérprete), `JMPIFNIL`/`JMPIFNOTNIL`.
- `xs.pop()` / `xs.pop(i)` no helper dos métodos (`VM::jit_call_method`); um erro volta ao intérprete antes de mudar
  alguma coisa. Antes, cada `pop` era uma guarda falhada e o laço do forth desistia.

forth: 815 → 290 ms (2,8×). luabench `dispatch`: 109 → 38 ms. softbody: 1,85× (máquina carregada, 3105/1682 ms).
Testes 211 (`while`) e 212 (`//`, `raise`, `is None`, `<<`, `pop`), valores do CPython, passam nos 4 modos e em GC stress.
As 4 apps iguais ao CPython nos 4 modos, em GC stress e em ASAN. As 12 demos: diferencial sem diferenças.
Falta: `IDIVK` (`//` com constante float), `GETSLICE`.

### Passo 7 (item 4): tipos conhecidos, valores em registos da máquina, divisão por constante

**7a, tipos conhecidos (`a547670`).** O tradutor sabe o tipo de cada registo em cada ponto do código (`kt[]`):
- Factos vêm de um tipo que o próprio código escreve (LOADI, soma de dois ints conhecidos, MOVE de um registo
  conhecido, LOADK), de uma verificação que passou (sai quando falha) e das verificações à entrada do código
  (ciclo: os ints/floats dos registos no salto para trás; função: os argumentos).
- Dentro de uma instrução, um registo que ela já escreveu não é conhecido (`Emitter::wt`). Depois dela, os registos
  que escreve (`writes()`) ficam com o tipo escrito em todos os caminhos; uma instrução que chama fora esquece tudo
  (uma closure pode mudar qualquer registo).
- Um alvo de salto junta os factos de todas as entradas. Um salto para trás só se conhece no fim, por isso o
  `translate` repete passagens até nenhum alvo assumir mais do que as entradas lhe dão (os factos só diminuem; ao
  fim de 8 passagens, nenhum facto). A primeira passagem de um ciclo é otimista: o início do corpo tem os tipos da
  entrada.
- Verificação à entrada que falha: saída com `kEntryExit`; a compilação seguinte não assume nada à entrada
  (`entry_off`), para não desistir de um ciclo cujos tipos variam à entrada.
- Com tipos conhecidos: `num_arith` só com o caminho certo (sem verificação nem recurso), guardas omitidas, o tipo
  não é reescrito quando já é o mesmo, saltos com constante sem o caminho float.
- `intloop`: o corpo ficou sem nenhuma verificação; `mandel`: o ciclo interior passou de 1777 para 647 bytes.

**7b, valores em registos da máquina (escrita direta).** Os registos mais usados enquanto se sabe que são ints
(rbx, r12–r15, guardados no prólogo) ou floats (xmm8–xmm15) ficam também num registo da máquina:
- `R[]` em memória continua a ser a verdade: toda a escrita vai para lá e o registo da máquina segue-a
  (`store_int`/`store_float`/`st_payload`), ou é carregado de novo no fim da instrução (outra escrita, uma
  chamada). Por isso as saídas não precisam de nada, só do epílogo que repõe os GPRs.
- As leituras usam o registo da máquina enquanto está em dia (`mr`). Um salto condicional com um registo
  desatualizado nunca acontece hoje; se acontecer, a compilação desiste dos registos (`cache_broken`).
- A escolha: contagens de uso de cada registo enquanto conhecido int/float na última passagem.

**7c, `%` e `//` por constante sem `idiv`.** Multiplicação pelo número mágico (Hacker's Delight, com sinal) e a
correção para o chão do Python. Verificado em C contra a divisão exata (128 bits) em ~10 milhões de pares, as
pontas incluídas; teste 214 com valores do CPython.

Testes 213 (tipos que mudam onde o código compilado podia assumir o antigo: a meio do ciclo, depois de um `if`,
por uma closure, à entrada de uma função polimórfica, num `continue`) e 214.

Medição (máquina carregada, load ~15; as proporções contam), luabench zen JIT / Lua 5.4: intloop 0,28× (era ~0,6×),
mandel 0,25× (0,40×), dispatch 0,23×, vec3 0,22×, fib 0,5×, sieve 0,7×, poly 0,24×, strings 0,4×, listops 0,55×.
forth 0,33 → 0,28 s; softbody igual (custo em chamadas e instâncias). Diferencial 243 casos sem diferenças (só
bench_full e bench_math, que imprimem tempos); testes 209–214, as 4 apps e softbody iguais em GC stress + ASAN.
Próximo: instâncias temporárias (V3) e custo por chamada, onde estão vec3/poly/softbody.

### Passo 8a: construtor em linha; o JIT passa a correr em ASAN (e um erro de ligação que isso mostrou)

**Medir primeiro.** `ZEN_JIT_PERFMAP=1` escreve `/tmp/perf-<pid>.map`: o `perf report` passa a dar nome ao código
compilado (`zen:V3.__sub__:func0`, `zen:Soft2.step:loop@147`). `ZEN_JIT_DUMP` grava também as funções inteiras. No
softbody, 65 % do tempo está no código compilado; os métodos pequenos de vetores (`V3.__sub__`, `__add__`, `__mul__`,
`Quat.__mul__`, `V2.*`) somam ~30 %, e o GC com a criação de instâncias ~23 % (1183 coleções, heap ~1 MB: ~25–30 ns
por temporário, entre `new_instance` e o sweep).

**Construtor em linha.** Um `__init__` que só copia argumentos para campos (`SETFIELD_IDX R0.fields[k] = R[arg]`,
depois `return self`) já não abre frame: o código compilado cria a instância (`new_instance`), escreve os campos e
segue. Verifica a cada chamada que a global ainda é essa classe e o `__init__` ainda é essa closure; os dois ficam
vivos enquanto o código existir (`JitInfo::pins`, marcados pelo `jit_mark`). Senão, a chamada geral de antes.
softbody: instruções 9,22 G → 7,55 G (−18 %), ciclos −10 a −19 % (máquina carregada). luabench vec3 0,23× → 0,19× do
Lua, poly 0,25× → 0,23×. Teste 215 (global trocada a meio do ciclo, valores por omissão da classe, `__init__`
herdado, strings, muitos temporários com coleções a meio), valores do CPython.

**ASAN.** O `build-jit-stress` dos passos anteriores só tem GC stress (RelWithDebInfo), não ASAN. Novo
`build-jit-asan` (Debug, clang, ASAN+UBSan, `ZEN_DEBUG_STRESS_GC`, `ZEN_BIN_DIR` próprio: sem isso escreve por
cima de `bin/zen`). Mostrou duas coisas:
- O UBSan `-fsanitize=function` lê uma assinatura antes de cada função chamada por ponteiro; o código do JIT não a
  tem e começa numa página nova: falha de segmentação. `jit_backedge`/`jit_run_function` levam
  `no_sanitize("function")` (`ZEN_JIT_CALLER`).
- **Erro real:** o compilador de bytecode tem um `zen::Emitter` (`include/zen/emitter.h`) e o JIT outro. Os
  destrutores inline têm o mesmo nome; o linker ficou com o do compilador, que corria sobre o `Emitter` do JIT (fuga
  do buffer de cada compilação; podia ser pior). O emissor e o tradutor do JIT estão agora num namespace anónimo.
Testes 209–215, as 4 apps e o softbody iguais em ASAN + GC stress (`ZEN_GC_STRESS_EVERY=50`), limiares 1 e 50.

### Passo 8b: métodos pequenos em linha

Um operador (`a + b`, `a * k`, com o método na classe de `a`) ou um método (`a.dot(b)`) pequeno corre dentro do código
de quem chama, sem frame:
- **Que métodos:** até 64 instruções, sem upvalues nem closures. Só campos, contas, comparações, saltos, `return`
  e construtores simples (8a). Uma chamada com frame lá dentro seria posta em cima da frame errada, por isso é uma
  saída.
- **Como:** um segundo `Translator` em modo em linha (`inl`) traduz o método com as amostras de quem chama (sem
  registos da máquina) e os bytes são copiados para o sítio da chamada, com `rdi` na base que a chamada do
  intérprete usaria. Antes, verifica-se que `self` é uma instância da classe vista (as classes são fechadas, a
  classe fixa o método), que há frame e pilha livres, e os registos do método ficam a None (como
  `clear_new_regs`). Se falhar, a chamada geral de antes.
- **Saída de dentro do método** (uma guarda, uma divisão por zero, um atributo que falta): `exit_tail` cria a frame
  do método como a chamada a teria feito (o `ip` de quem chama é o depois da chamada), o `jit_inline_exit` dá-lhe o
  pc (e uma dica para o método, sem contar contra o código do próprio método) e sai com `kJitReload`. O intérprete
  continua dentro do método, com a pilha de chamadas certa.
- **Saídas que se repetem** contam no código que as contém (`JitLoop::inline_exits`). Ao fim de 64, esse código é
  compilado outra vez, uma vez com as dicas e depois sem métodos em linha (`drop_inline`). Uma função chamada
  diretamente por código compilado perde o `fast_nargs` para a chamada seguinte passar por lá.
- A coleção devida depois de um construtor em linha é verificada por quem chama, depois do método (não é saída).
- **Amostras:** o resultado de um operador numa instância passa a ter como amostra uma instância da classe de
  `self` (antes era o que o salto para trás deixava naquele registo). Num argumento sem amostra, a classe do recetor
  (`a + b`, `a.cross(b)`). Um número só entra como tipo do argumento se quem chama o souber.

softbody: instruções 7,55 G → 6,67 G (−12 %), ciclos −10 %. luabench vec3 0,18× → 0,13× do Lua, poly 0,26× →
0,19×. Teste 216 (classe do recetor a mudar no mesmo sítio, divisão por zero e atributo em falta dentro do método
em linha, ints depois floats, ramos, strings, muitos temporários), valores do CPython, nos 4 modos. 209–216, as 4
apps e o softbody iguais em ASAN + GC stress.

### Passo 8c: `math.sqrt` como uma instrução

`math.sqrt(x)` no código compilado é `sqrtsd`, enquanto o registo do módulo for o módulo visto e o nó `sqrt` dele
ainda tiver o mesmo nativo (a capacidade, o nó não apagado e o valor verificados; módulo e nativo em `pins`). O
nativo do zen é `::sqrt` do número como double (sem `ValueError` para negativos), por isso o resultado é o mesmo bit
a bit; um int passa por `cvtsi2sd`. Um método em linha pode ter `math.sqrt` (`V3.length`). Um ciclo de 3 M
`sqrt`: instruções 1,25 G → 0,31 G. softbody 6,67 G → 6,57 G. Teste 217 (float, int, bool, num método em linha).
209–217, as 4 apps e o softbody iguais em ASAN + GC stress.

**Balanço 8a–8c no softbody** (antes do 8a contra `aa88317`, a mesma saída): instruções 9,21 G → 6,57 G (−29 %),
ciclos −24 %, tempo 1,78 → 1,45 s (máquina com load ~15).

**Próximo (8d): temporários sem objeto.** O perfil depois do 8c: `new_instance` 10 %, `gc_collect` 10 %,
`arena_alloc_obj` 3 %. Agora que os métodos correm em linha, o `V3` que um operador devolve e o operador seguinte
lê pode ficar só em registos:
- **Objeto virtual:** o método em linha devolve a classe e onde estão os campos (registos do seu frame), em vez de
  fazer `new_instance`. Quem chama guarda os campos num espaço próprio acima do frame e lê `o.x` daí.
- **Escape:** guardar num campo ou numa lista, passar a uma chamada que não está em linha, `return`, o salto para
  trás, a junção de dois caminhos ou qualquer saída para o intérprete obrigam a criar o objeto nesse ponto. Cada
  saída com virtuais vivos leva o seu próprio código de materialização.
- Primeiro passo útil: métodos em linha dentro de métodos em linha (profundidade 2: `length` → `dot`,
  `normalized`). Sem isso, a cadeia `a.normalized().dot(b)` não fica toda num só código.

### Passo 8d (em curso)

**8d-1, métodos em linha dentro de métodos em linha** (até 3 níveis: `normalized` → `length` → `dot`). Antes, uma
chamada dentro de um método em linha era saída, por isso `length`/`normalized` nunca ficavam em linha. Agora:
- `inline_call` aceita `inl` até `kMaxInlineDepth`; o `exit_tail` do método de dentro cria todas as frames da cadeia
  (a de fora parada depois da chamada, `ret_reg` de cada uma), e o seu `kJitReload` vai para o fim do de fora
  (`inl_reloads`). Verificação de frames: `kMaxFrames - inl_depth`.
- Um INVOKE/operador num corpo em linha que não ficou em linha (`inl_call_exit`) sairia sempre: o de fora não é posto em linha.
- Amostras: o resultado de um método em linha tem a amostra dos seus `return` (`ret_merge`, um `return` sem amostra
  não apaga a dos outros); `math.sqrt` em linha dá float. Sem isso o `sqrt` dentro de `length` saía sempre (adivinhava int).
softbody: instruções 6,57 G → 6,44 G (−2 %), ciclos −5 %, mesma saída.

**8d-2, objetos virtuais (feito).** O desenho abaixo ficou, com estas diferenças e acrescentos:
- Sem a condição de campos numéricos conhecidos: com virtuais vivos o código não coleta (materializar usa `new_instance`,
  que não coleta; a coleta devida é verificada depois, na raiz), por isso qualquer valor pode ficar na área; strings
  marcadas partilhadas ao entrar.
- Liveness da função inteira (`liveness`, `live_at`): um virtual morto nunca é materializado, nem nas saídas nem nos
  saltos. Sem tabela (opcode desconhecido, `OP_CLOSURE`): tudo conta como vivo.
- Retorno virtual de um método em linha (`vret`): o resultado fica na área do método; retornos mistos (virtual e real)
  tentam outra vez com todos reais. Argumento que precisa de ser real (`v_arg_escaped`): materializado antes da chamada
  e nova tentativa.
- Com virtuais vivos na raiz, a chamada geral não pode seguir um método em linha que falha uma verificação: as
  verificações falhadas passam a saídas (`whole`).
- `ZEN_JIT_NOVIRT=1` desliga os virtuais, para comparar.

Bugs encontrados (todos no teste 219, que falha no binário de antes):
- `MULK` com instância: a constante é escrita no outro registo da palavra 2, que ainda constava como virtual (o
  `__mul__` recebia o `V2` em vez de -0.5). `konst_operator` limpa-o.
- `INVOKE_R`: a cópia do recetor (`R[a] = R[c]`) era emitida antes de `inline_call`; quando o método pedia o self real
  (nova tentativa), o `R[a]` ficava com o valor antigo e `perp()` corria sobre o vetor errado. A cópia é refeita
  depois de materializar.
- Saídas de um método em linha diretamente na raiz perdiam os virtuais da raiz: `inl_parent` só era posto quando o
  de fora também era em linha, e o snap segue `inl_parent`. Agora é sempre posto (o `exit_tail` para em `!t->inl`).
  Era o `TypeError: ... 'NoneType' and 'float'` do softbody, visto só com as saídas forçadas.
- Depois de uma chamada geral (`v_apply` com escrita desconhecida) o `shp` ficava antigo: R3 dizia Quat com um V3
  dentro, e o `GETFIELD .x` verificava contra a classe errada e saía sempre.
- Lista vazia no `make_snap` (os registos todos de fora do `v_clobber`) era tratada como "listas cheias" e fazia
  desistir da compilação do método (`snap_full` separa os dois casos).
- `math.sqrt` sem amostra do argumento (resultado de `dot` com self virtual) supunha int e saía sempre: agora float.
- Um `getenv` de depuração no `jit_materialize` custava 32 % do softbody: removido.

Resultados (mesmo binário, `ZEN_JIT_NOVIRT=1` contra o normal): softbody instruções 6,44 G → 5,86 G (−9 %; 6,57 G no
8c); v1 (soma de vetores, 3 M voltas) 93 M → 63 M (−32 %). Medido no mesmo dia, um núcleo, melhor de 3: softbody
CPython 49,2 G instruções / 5,2 s, intérprete 21,7 G / 2,8 s, JIT 5,9 G / 1,0 s. luabench (ms, CPython 3.12 / Lua 5.4 /
zen intérprete / zen JIT): intloop 304/31/37/11, mandel 135/44/60/13, dispatch 353/84/79/14, vec3 692/691/272/105,
fib 31/14/15/8, sieve 371/240/225/154, poly 204/193/89/33, strings 118/129/49/45, listops 217/45/50/27.
Teste 219 (valores do CPython) nos modos JIT desligado, limiar 1, 50, normal e NOVIRT; 209–219, as 4 apps e o
softbody iguais; em ASAN + GC stress (`ZEN_GC_STRESS_EVERY=50`, limiares 1 e 50) os 209–219, as 4 apps e o softbody iguais ao JIT desligado (29 de 29).

**8d-2, objetos virtuais (o desenho, escrito antes):**
- Área de rascunho por função de raiz (`JitInfo::varea`, 256 slots, endereço fixo): com virtuais vivos o código não
  chama nada (materializa antes), por isso ninguém mais a usa; fora da pilha da VM (a pilha das fibras não cresce).
- Só em modo `inl`: `inline_construct` com todos os campos numéricos conhecidos escreve os campos na área em vez de
  `new_instance`. Estado por registo: `vr[r]`, `varea[r]` (slot), `shp[r]` (classe + tipos dos campos).
- Cientes de virtuais: MOVE (alias), GETFIELD* (lê da área, tipo conhecido), operadores e INVOKE em linha (self/args
  virtuais passam ao método como aliases; o resultado pode voltar virtual: `vret`), RETURN em `inl`.
- Tudo o resto que lê um virtual, ou pode chamar código, materializa antes (raiz: todos; método em linha: os seus, e um
  argumento virtual materializado = `v_arg_escaped`, o de fora tenta outra vez com os argumentos reais).
- Saídas: cada uma leva a sua lista de materialização (`VSnap`, agrupada por slot: aliases dão um só objeto), incluindo
  os virtuais vivos dos métodos de fora na cadeia. `jit_materialize` não coleta (`alloc_obj`).
- Saltos: o estado virtual junta-se nos alvos como os factos de tipo (suposição da passagem anterior; uma aresta com
  menos baixa a suposição e obriga a outra passagem; uma com mais materializa os extra no caminho, com verificação de GC na raiz).

## Passo 8e: custo de compilar + min/max em código máquina (feito)

Perfil do softbody depois do 8d: código compilado à frente; alocação+GC ~24 % (escapes verdadeiros para listas, limitado
pela memória); compilar 7,3 %; os nativos `min`/`max` 3,5 %.

- Compilar: os ciclos por registo (`vlive`, `v_state`, `make_snap`, `materialize*`, `v_edge`, limpezas do `v_apply`,
  `wt` no `after_instruction`) iam até `num_regs` a cada instrução; agora até ao mais alto tocado (`vhi` no tradutor,
  `whi` no emissor). O código do sub-tradutor em linha é copiado de uma vez (`Emitter::bytes`). 5,87 G → 5,53 G
  instruções no softbody, compilar 7,3 % → 3,1 %.
- `min(x, y)`/`max(x, y)` com dois floats (conhecidos ou amostrados, não virtuais) e o global ainda o nativo:
  verificação do global (tipo + ponteiro), `ucomisd` e fica o primeiro salvo o segundo ser estritamente menor (maior),
  como o CPython (NaN de qualquer lado e -0.0/0.0 ficam com o primeiro). Um argumento não float é saída de guarda
  (nada que aloque corre com virtuais vivos). Escreve só R[A] (`pure_a`): os factos e os virtuais sobrevivem, e é
  permitido dentro de métodos em linha. 5,53 G → 5,23 G instruções, ciclos −3 %.

Teste 220 (valores do CPython: NaN, -0.0, clamp com ints, `min` trocado a meio do ciclo, dentro de um método em linha
com virtuais) nos modos JIT desligado, limiar 1, 50, normal e NOVIRT; 209–220, as 4 apps e o softbody iguais; ASAN +
GC stress 31 de 31.

**Amostra de `C(...)`.** No vec3 o `v.dot(v)` em linha saía sempre na verificação de entrada (128 vezes, depois
recompilado sem ele): o `V3(...)` do ramo `if` escreve em R[11], cuja amostra vinha de `back[11]`, o float que o `dot`
lá deixa no fim da volta; o `MOVE R[2] = R[11]` passava-o ao `v`, e o `dot` verificava `self` como float. Agora um
`CALLGLOBAL` de uma classe tem como amostra uma instância dela vista nos registos (`instance_sample`), ou nada; e o
`self` de um método em linha só leva amostra de número onde o tipo é conhecido (como os outros argumentos).
vec3 94 → 65 ms.

## Passo 8f: virtuais que passam de uma volta à seguinte (feito)

Depois do 8d o `v = v + g` do vec3 já não alocava dentro da volta, mas no fim de cada volta os objetos que seguem
para a próxima (`v`, `p`) eram materializados (2 alocações por volta), e a volta seguinte começava com objetos reais
e desconhecidos: cada leitura de campo com as verificações todas e soma int/float escolhida em tempo de execução.

- O ciclo exterior aprende, numa passagem, que registos chegam virtuais ao fim da volta (na primeira: os que são
  virtuais em algum caminho e lidos depois, `anyv`; a seguir: os que todos os caminhos trazem, `cand`). Na passagem
  seguinte a entrada do ciclo verifica cada um (instância, classe, número e tipo dos campos, nenhum par o mesmo objeto),
  copia os campos para o slot e guarda o objeto em `JitInfo::vorigin[slot]`; esses registos ficam virtuais desde a
  entrada (`carry_in`). Se não assentar até à passagem 4, nada é levado nesta compilação.
- Identidade: enquanto o slot não for construído de novo (o `inline_construct` põe `vorigin` a zero), o virtual é
  aquele objeto: materializado, é ele (`VSnapEnt::orig`), e não uma cópia (`p is start` continua verdadeiro).
- Escritas: um `SETFIELD` num objeto real com virtuais levados vivos compara-o com os objetos de origem; se for um
  deles, sai antes (`v_store_check`), e o intérprete escreve depois de os materializar.
- Junções com o registo em slots diferentes (o `v = V(...)` do `if` contra o `v + g` do outro caminho): os campos são
  copiados para o slot que a etiqueta espera (`VMove`, só no código de fora).
- Construir uma instância com `__init__` simples na raiz (`CALLGLOBAL`) é virtual também, sem chamada geral com
  virtuais vivos (uma verificação falhada sai) e sem os materializar (só os argumentos).
- Um slot é construído outra vez só se nenhum registo vivo da cadeia ainda o usa (`vslot_busy`).

Erros encontrados pelo caminho (alguns já vinham de antes):
- A liveness marcava A nos saltos com comparação (`LTKJMPIFNOT` e família leem R[B]; `LTJMPIFNOT` lê B e C), e não
  matava o R[A] de uma chamada com um resultado: um virtual lido só pela comparação podia ser largado sem ser feito
  real. As segundas palavras de uma instrução não tinham liveness (o operador de um `MULK` corre na segunda): o
  `materialize_all` largava o virtual e a chamada geral lia memória velha (`o_mixed` do teste 209).
- A liveness ignorava os `try` (os handlers são uma tabela, não código): uma função com handlers fica sem tabela.
- O `v_check` lia o C imediato de `ADDI` & co. como registo (o `n += 1` materializava o R[1]); o `NEG` de um número
  materializava tudo. Registos acima de `num_regs` (quadros de operadores) nunca estão vivos.
- `flow()` conhece agora `NEWARRAY`, `NEWMAP`, `SETGLOBAL`, `RAISE`, `POW`, `CONTAINS`, `GETSLICE` e outros (antes,
  qualquer um deles tirava a liveness à função inteira).

Resultados (mesma saída): vec3 96 → 36 ms (2,52 G → 1,11 G instruções sem alocações na volta); softbody 5,23 G → 4,67 G
instruções, ciclos −6 %. Teste 221 (valores do CPython: bounce, identidade ao sair antes de reconstruir, dois nomes
para o mesmo objeto, escrita por outro nome e pela lista, escrita no próprio, tipos que mudam, ciclo interior com GC,
`while`; o `store3` falha se a verificação das escritas for desligada) nos modos JIT desligado, limiar 1, 50, normal e
NOVIRT; 209–221, as 4 apps e o softbody iguais; diferencial de todos os testes igual; ASAN + GC stress 33 de 33.

## Passo 8g: objetos que o ciclo só lê, e tipos dos campos à partida (feito)

- Um registo que o ciclo nunca escreve (nem como resultado nem como quadro de uma chamada), vivo no fim da volta, com
  uma instância de 1 a 8 campos na amostra, entra no primeiro carry (`find_invariants`) num slot do fim da área
  (`kInvSlots`, 64; as construções ficam abaixo). É levado como os outros: verificado e copiado uma vez à entrada, as
  leituras de campo vêm da área com o tipo conhecido. O `g` do vec3 deixou de ser lido por nome com as verificações.
  Uma escrita por outro nome é a verificação do 8f (sai); uma chamada ou escrita direta torna-o real e a passagem
  seguinte tira-o.
- Tipos dos campos à partida: o primeiro carry toma-os do objeto que lá está agora (antes: o que a passagem viu chegar,
  e como `v.x` era desconhecido a soma também era, e o `V3` construído também: ficava desconhecido para sempre). As
  passagens só os baixam. No vec3 as somas passam a ser só `addsd`, e o código desce de 8,7 KB para 7,1 KB.

vec3 (2 M voltas) 1,11 G → 0,87 G instruções, ciclos −6 %; softbody igual (4,70 G, mesma saída). Teste 221 com
`reads`, `reads2` (chamada, `is`, escrita por lista), `reads3` (ints, escrita direta), `reads4` (levado e escrito por
uma lista); modos JIT desligado, limiar 1, 50, normal e NOVIRT; 209–221, apps e softbody iguais; diferencial igual;
ASAN + GC stress 33 de 33. (Builds com `nice -j2`, um de cada vez: a máquina é partilhada.)

## Passo 8h: leituras de 16 bytes em duas metades (store forwarding)

Medido com `perf record -e instructions:u` por endereço no código do vec3: as amostras amontoavam-se logo a seguir aos
`movups` que leem um registo inteiro (construção de um objeto, argumentos de um método em linha, `MOVE`). O código
escreve o tipo (`movq $T`) e o valor (`movsd`/`mov`) de um registo em separado, 8 bytes cada; uma leitura de 16 bytes
sobre duas escritas assim não pode ser servida pelo store buffer e espera que elas cheguem à cache (~12 ciclos).
`Emitter::movups_load` (e o `copy16`, que o usa) lê agora as duas metades (`movq` + `movhps`): cada uma cabe numa
escrita (ou dentro de uma de 16 bytes), e é servida logo. vec3: ciclos 551 M → 404 M (−27 %), instruções +4 %.
Resultados (mesma saída): luabench vec3 35,5 → 24,9 ms, mandel 11,9 → 8,0, listops 25,0 → 18,5, os outros iguais;
softbody ciclos 2,48 G → 2,37 G (−4 %). 209–221 nos modos todos, apps e softbody iguais; diferencial igual; ASAN + GC
stress 33 de 33. (Esperar por outros builds: `pgrep -x` com os nomes dos processos; `pgrep -f` apanha as shells das
outras sessões que só mencionam "ninja" e nunca acaba.)
O mesmo do outro lado: antes de um helper em C, os registos que a instrução lê são escritos de novo como um só
`movups` (`fuse_reads`), porque o C lê um `Value` em 16 bytes. strings: ciclos ~400 M → 388 M (ainda ~3 % atrás do
intérprete: o caminho genérico do `jit_call_global` custa ~60 ciclos por `str()`).

## Passo 8i: `len` de uma string em linha; chamadas a uma função conhecida

- `len(s)` de uma string era o helper (`jit_op`) a cada volta: no kernel strings, uma chamada de C por volta só para
  ler `length`. Agora é `movsxd` do campo (bytes, como o intérprete conta); dicts e sets continuam no helper.
  strings: ciclos ~423 M → ~379 M (o intérprete ~442 M: o JIT passa à frente).
- Uma chamada a um global que tem agora uma closure (`fib(n - 1)`): a closure fica presa ao código (`pin`) e a
  verificação passa a ser "é esta closure" (um `cmp` com o endereço, em vez de tipo do objeto e depois a função).
  Com isso o tamanho da moldura, `constants` e `code` são constantes: os registos novos são limpos com um `movups` de
  zeros cada, sem ciclo (antes: um ciclo de duas escritas de 8 bytes por registo, ~30 % das amostras do fib). Outra
  closure no global: a verificação falha e vai pelo caminho geral, que chama a nova.
- Depois de uma chamada (`CALL`, `CALLGLOBAL`, `CALLMOD`, `INVOKE*`), os tipos conhecidos dos registos abaixo de R[A]
  ficam, se a função não tem nenhum `OP_CLOSURE`: só uma closure com upvalue aberto alcança os registos do chamador
  (o `capture_upvalue` só é chamado no `OP_CLOSURE`). Antes, qualquer chamada esquecia tudo: no fib o `n` era verificado
  de novo, com um caminho float, depois da primeira chamada.

fib(32): ciclos 327 M → 267 M (−18 %), instruções 873 M → 732 M; luabench fib 7,2 → 6,0 ms. Teste 222 (len de strings,
listas, dicts, sets, tuplos, um registo que tem cada um à vez) e 223 (fib, molduras pequenas e grandes, um global
trocado a meio de um ciclo compilado, tipos que mudam no chamado, uma closure com `nonlocal` que muda um local do
chamador: hoje essa closure não compila e a chamada sai do ciclo, o caso fica para quando compilar). Modos JIT
desligado, limiar 1, 50, normal e NOVIRT iguais ao CPython; 209–223, apps e softbody iguais; diferencial igual; ASAN +
GC stress 37 de 37.
- O mesmo nas chamadas em linha: os registos da moldura de um método em linha passam a `None` com um `movups` de
  zeros cada (`Emitter::store_zero16`, que conta a escrita como o `store_imm32`), em vez de duas escritas imediatas de
  8 bytes. vec3: ciclos ~401 M → ~379 M (com o resto do 8i); poly igual. Verificações iguais (ASAN 37 de 37).

## Passo 9e: funções que criam closures compiladas inteiras

- `OP_CLOSURE` e `OP_CLOSE` vão pelo `VM::jit_op`, como o `NEWARRAY`: a closure é feita como no intérprete (captura
  `&R[i]` da moldura do topo, que é a deste código; o corpo em linha recusa-os). No fluxo, o `OP_CLOSURE` lê os
  registos que captura e o `OP_CLOSE` todos a partir de A. Os objetos virtuais passam a reais nos dois (caso por
  omissão), e a análise de vivos já se desligava em funções com closures.
- Retorno: o compilador põe um `OP_CLOSE` antes de um `return` explícito, mas não no fim implícito (`RETURNNIL`). Uma
  função inteira com `OP_CLOSURE` fecha os upvalues da sua moldura antes de sair (`close_frame_upvalues`: só chama C
  se o upvalue aberto mais recente aponta para R[]), porque quem tira a moldura (`jit_call_closure`, `script_call`)
  não os fecha.
- As chamadas já não guardavam factos nem registos de máquina numa função com `OP_CLOSURE` (`no_capture`, 8i).

Kernel com uma closure feita a cada chamada: ciclos 572 M → 500 M, instruções 1425 M → 1152 M (o intérprete 2334 M).
Teste 228 (closures devolvidas pelo `return` e pelo fim implícito, int e float quentes do chamador mudados pela
closure, closure dentro de closure, instância e string capturadas, exceção depois de capturar, contadores); igual ao
CPython nos modos JIT desligado, limiar 1, 50, normal e NOVIRT. Com o fecho no retorno desligado o caso `nones` falha.
Quick ALL OK, diferencial igual (só bench_full/bench_math), ASAN + GC stress 47 de 47. Os 13 "opcode 44" da cobertura
saíram; `strings`/`string_stored` param agora mais à frente, no `GETSLICE`.
