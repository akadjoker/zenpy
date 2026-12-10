# J40: plano do JIT (para aprender a fazer, e depois partilhar)

Escrito a 2026-12-10, antes de começar. Ordem combinada: primeiro acabam os bugs (J39); o JIT vem depois, num ramo
próprio (`j40-jit`). Eu escrevo o código e explico cada passo; fazemos os dois.

## O que o JIT resolve e o que não resolve

Medido hoje no `logpipe`: o zen já executa menos instruções do que o CPython, mas perde em ciclos por causa dos cache
misses do sweep do GC. Um JIT corta o custo de despacho (ler o opcode, saltar pela tabela, ler e escrever registos na
memória); não corta cache misses nem o custo das funções nativas (`split`, `%`, dicts). Onde ganha muito: ciclos
numéricos (física, ruído, pathfinding, misturas de áudio, contas em grelhas). O `lcg` da microbench já é 13× o CPython
no interpretador; com o JIT deve chegar perto do C.

## O que o interpretador nos dá (e o JIT tem de respeitar)

- Instruções de 32 bits: `opcode(8) | A(8) | B(8) | C(8)`, ou `A | Bx(16)`, ou `A | sBx(16)`; algumas têm 2 ou 3
  palavras (`OP_LTJMPIFNOT` + palavra do salto, `OP_FORPREP`/`OP_FORLOOP`...). 153 opcodes (`opcodes.h`).
- Máquina de registos: `R = frame->base`, constantes `K = frame->constants`, `ip` aponta para a instrução.
- `Value` tem 16 bytes: o tipo num byte no deslocamento 0 (`VAL_INT = 2`, `VAL_FLOAT = 3`), o valor (`int64`/`double`)
  no deslocamento 8. Em código máquina: `cmp byte [R + 16*r], 2` e `mov rax, [R + 16*r + 8]`.
- Inteiros de 64 bits que dão a volta (`(int64)((uint64)a + (uint64)b)`): não há bigints, por isso não há guarda de
  overflow. Isto simplifica muito o nível 1.
- `OP_FORPREP` calcula logo o número de voltas; `OP_FORLOOP` é "decrementa, soma o passo, copia para a variável, salta".
  É o sítio natural para contar voltas e decidir compilar.
- `ZEN_GC_SAFEPOINT()` no `FORLOOP`: se `bytes_allocated > next_gc`, recolhe. O código compilado tem de sair para o
  interpretador nesse caso (ou nunca alocar dentro do ciclo, que é o caso do nível 1).
- `execute_metered` (contagem de instruções, sandbox) e o gancho de depuração: com qualquer um dos dois, sem JIT.
- Plataformas: o motor corre em Linux, Windows (MSVC), Android (arm64) e web (wasm). O JIT é opcional, ligado por uma
  opção de compilação (`ZEN_JIT`), só x86-64 nos níveis 1 e 2; o wasm nunca terá JIT (o browser não deixa); o arm64 vem
  com o copy-and-patch (nível 3).
- Aviso aprendido hoje: mexer no `vm_execute.inl` muda a disposição do laço (+1 instrução por volta em `call_base`).
  Tudo o que o JIT acrescentar ao interpretador fica atrás de `#if ZEN_JIT` e cada passo passa pelo speed gate com o
  JIT desligado.

## Nível 1: JIT de template para um ciclo numérico (uma tarde)

Objetivo: ver código máquina gerado por nós a correr, num ciclo como

    s = 0
    for i in range(n):
        s = s + i * 3
        if s > 1000000:
            s = s - 1000000

Passos:
1. **Buffer executável.** `mmap` de uma página RW, escrever os bytes, `mprotect` para RX (nunca W e X ao mesmo tempo),
   chamar como `int (*)(Value *R, const Value *K)`. Primeiro teste: uma função que devolve 42 (`mov eax, 42; ret`).
   Aprende-se: páginas, permissões, convenção de chamada System V (argumentos em `rdi`, `rsi`; resultado em `rax`).
2. **Um emissor x86-64 pequeno**, à mão: `mov r64, [base+disp32]`, `mov [base+disp32], r64`, `add`/`sub`/`imul`,
   `cmp`, `jcc rel32`, `jmp rel32`, `ret`, `mov byte`. Cada função escreve os bytes de uma instrução. Para ver o que
   saiu: gravar o buffer num ficheiro e `objdump -D -b binary -mi386:x86-64`, ou `x/20i` no gdb.
3. **Tradução opcode a opcode** (é isto o "template"): para cada opcode suportado, um bocado de código fixo com os
   registos A/B/C trocados. Suportados no nível 1: `MOVE`, `LOADI`, `LOADK` (int), `ADD`, `SUB`, `MUL`, `ADDI`, `SUBI`,
   `MULI`, os saltos de comparação (`LTJMPIFNOT`, `LEJMPIFNOT`, as formas com imediato e com constante), `JMP` e
   `FORLOOP`. Cada operação lê os operandos da memória (`R[b]`), verifica o tipo (`cmp byte [..], VAL_INT; jne saida`),
   calcula e escreve `R[a]` (tipo e valor).
4. **Saídas para o interpretador.** Uma guarda que falha (um float, uma string) ou um opcode não suportado devolvem o
   número da instrução onde o interpretador continua. O interpretador põe `ip` aí e segue como se nada fosse. Por
   isso o código compilado só escreve nos registos da VM o que o interpretador escreveria: a saída fica sempre certa.
5. **Quando compilar.** Num build com `ZEN_JIT`, o `FORLOOP` conta as voltas de cada ciclo; ao fim de N (1000), tenta
   compilar o corpo (do alvo do salto até ao `FORLOOP`). Se houver um opcode fora da lista, marca o ciclo como "não
   compila" e não tenta mais. O código fica guardado na função (`ObjFunc`), indexado pelo `ip` do `FORLOOP`.
6. **Medir**: `forrange`, `lcg`, `for_loop_local`, algo_bench; instruções e tempo, JIT ligado e desligado.

## Nível 2: guardas de tipo à entrada e registos da máquina

O nível 1 lê e escreve a memória a cada operação e verifica o tipo a cada passo. O nível 2:
- **Inferência simples sobre o corpo do ciclo**: se à entrada `s`, `i` e as constantes são `int`, e o corpo só tem
  operações que dão `int` a partir de `int` (soma, subtração, multiplicação, comparação), então os tipos não mudam
  dentro do ciclo. As guardas ficam só à entrada (uma vez), não a cada volta. É o "int + int" do plano.
- **Valores em registos da máquina** (`rbx`, `r12`–`r15`) durante o ciclo; à saída escrevem-se de volta em `R[]`.
- **Floats**: a mesma coisa com SSE2 (`addsd`, `mulsd`, `ucomisd`) quando à entrada são `float`. Atenção: o resultado
  tem de ser bit a bit igual ao do interpretador (mesmas operações, pela mesma ordem; sem FMA).
- Saídas a meio continuam a existir (um `if` que leva a um ramo com uma chamada): antes de sair, escreve os registos.

## Nível 3: copy-and-patch partilhado (zenpy, zenjs, zenx)

Em vez de escrever bytes x86 à mão, cada opcode é escrito em C (um "stencil"), compilado pelo clang com buracos
(símbolos externos para o registo A, B, C, a constante, o próximo stencil). Um script lê o ficheiro objeto (ELF e as
relocações) e gera uma tabela C++: os bytes de cada stencil e os sítios a remendar. Em execução, o JIT copia os bytes
e remenda os buracos: rápido a gerar, código bom (é o clang que o otimiza), e funciona em arm64 compilando os mesmos
stencils para lá (Android). É o que o CPython 3.13 faz.
- Partilhado: o script de extração, o formato da tabela, o copiador/remendador, a gestão da memória executável.
- De cada linguagem: os stencils (conhecem o `Value` dessa VM) e o sítio onde o interpretador entra no JIT.

## Como verificar cada passo

- Modo de teste `ZEN_JIT_THRESHOLD=1`: compila todos os ciclos à primeira volta. Correr `run_tests.sh`, o diferencial
  contra o CPython e as demos (`physics2d`, `cas`, `sqldb`, `logpipe`, `softbody`) com e sem JIT: a saída tem de ser
  igual.
- ASAN e GC stress com o JIT ligado (o stress força a saída pelo safepoint).
- Speed gate com o JIT desligado: o interpretador não pode ficar mais lento.
- Testes próprios: um ciclo por opcode suportado, e um ciclo onde a guarda falha a meio (um float a aparecer na volta
  500), que tem de dar o mesmo que o interpretador.

## Riscos

- Escrever no sítio errado de `R[]` ou esquecer o tipo: valor errado sem erro. Por isso o modo de limiar 1 e o
  diferencial em tudo, desde o primeiro dia.
- W^X: alguns sistemas (SELinux, macOS) recusam `mmap` RWX; usar sempre RW → RX.
- Exceções e geradores (`OP_YIELD`) nunca entram no código compilado nos níveis 1 e 2.

## Ramos (criados a 2026-12-10, de `j42-try-sorted` 521683d)

Um ramo por nível, por ordem; cada um parte do anterior quando este estiver feito.

| ramo | nível |
|---|---|
| `j40-jit-1-template` | 1: JIT de template x86-64 para um ciclo numérico, volta ao interpretador no resto |
| `j40-jit-2-guardas` | 2: guardas de tipo à entrada e registos da máquina |
| `j40-jit-3-copy-patch` | 3: copy-and-patch partilhado (zenpy, zenjs, zenx), arm64 |
