# J59: criar e limpar objetos mais depressa   (Opus; começa só depois de J55/J56/J53 estarem commitadas)

**De onde vem.** Resposta da sessão do Zenc em 2026-12-24 (a VM dele faz 20 x 200k objetos em 455-527 ms; Lua 1455-1607).
O Zenc não mediu as partes em separado: a ideia é uma hipótese a medir, não um ganho garantido.

**Hoje no zenpy** (`gc_sweep`, `libzen/src/memory.cpp`): páginas de 16 KB por tamanho, mas o sweep lê a cor dentro de cada
objeto, um a um, tudo de uma vez, e passa a lista livre por dentro dos blocos livres.
**No Zenc** (`zenc/runtime/include/zc/alloc.hpp`): bits de alocado e marcado no cabeçalho da página; alocar é `ctz` de uma
palavra de 64 bits; sweep preguiçoso, 64 blocos de cada vez; só toca nos objetos mortos de páginas que têm finalizadores.

**Ponto de partida** (`tarefas/J59_bench/m.py`, `zen.45e63c1`, mínimo de 7, CPU user+sys, carga da máquina 46, por isso só
indicativo): 4 M objetos zen 663 ms, Lua 2003, CPython 2398; o mesmo ciclo sem criar objetos 199 ms.

## Passos, cada um medido antes do seguinte
1. Medir por instruções e falhas de cache quanto custa hoje: alocar, `__init__`, marcar, sweep. Se o sweep e a alocação
   somarem menos de 10 % no `objs.py` e no softbody, parar e escrever porquê.
2. Bits de marca na página e sweep por palavras; páginas só de folhas sem memória própria não são lidas. As strings
   internadas têm de sair da tabela quando morrem: é o caso difícil.
3. Alocar por `ctz` e sweep preguiçoso por página.
Aceitar só com ganho em instruções ou ciclos nos programas pesados, sem perder memória nem portabilidade (MSVC, wasm).

## Outras pistas do Zenc, já vistas no zenpy
- Nops de alinhamento na entrada do `execute` (34 -> 23 ns no Zenc): o nosso binário não os tem.
- `& | ^` com constante da tabela: não temos (só `OP_BAND/BOR/BXOR` com registos). Serve hashes e máscaras; medir.
- Índice de lista com um só opcode: já temos (`OP_GETINDEX`, testa a lista primeiro).
- Métodos pequenos inline no compilador: só onde o alvo já é conhecido; risco médio, fica para depois.

## Não repetir (não deu ganho no Zenc)
`-fcf-protection=none`/`-fno-stack-protector` (ruído); limpar registos inline à entrada da função (melhora uns, piora outros).

## Resultados (2026-12-24)
Alocar + varrer: 27 % objs, 23 % strings, 21 % bigheap, 14 % softbody, 8 % masmorra, 7 % city (ciclos estimados pelo callgrind; 2-9 % em
instruções). Bits de marca na página e alocação por `ctz` escritos: a primeira versão tirou 30-46 % das falhas L2 nos quatro
programas pesados, mas o tempo não melhorou de forma clara e a lista de velocidade falhou. A segunda corrige as causas prováveis e
**não foi medida**. Não juntar antes de correr a lista «Por fazer amanhã» do `J59/log.md`. `& | ^` com constante: retirado.
