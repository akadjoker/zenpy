# J49: estudo dos coletores (Lua 5.4, Ruby RGenGC, Java G1) para o zen   (Opus, 2026-12-11)

**Porquê.** O coletor do zen é um mark-sweep tricolor que pára o programa e faz sempre uma recolha completa, sem
passos incrementais nem gerações. Medido em 2026-12-11 no `main`:
- `physics3d`: o GC leva ~7 % do tempo (marcar 139 ms, varrer 224 ms) em 2400 recolhas, com a pior pausa de 0,79 ms;
- city do motor falso: pior pausa 0,53 ms, e ~70 % do que se marca é código (strings, funções, closures, classes);
- heap grande: ~0,1 ms por MB vivo (48 MB → 8 ms, 362 MB → 39 ms);
- mudar o limiar não ajuda: o varrimento segue o que se aloca.

Antes de qualquer mudança de desenho, queremos saber o que os coletores maduros fariam no nosso lugar.

**É só um estudo, sem código na libzen.** O resultado é o documento `docs/gc_estudo.md`, em PT-PT. Faz-se depois
da J48, com os números novos.

## O que ler
- **Lua 5.4:** `lgc.c` e `lgc.h`. Modo incremental (passos, `GCdebt`, barreiras para a frente e para trás) e modo
  geracional (idades, `minor`/`major`, sem mover objetos). É o mais parecido com o zen: C, sem mover, embutível.
- **Ruby, RGenGC:** gerações sem mover objetos, com os objetos "shady" para as extensões em C que não respeitam a
  barreira, e o incremental que veio depois. É o problema dos nossos nativos e do `zen_bind`.
- **Java G1:** regiões, card marking (o custo da barreira de escrita), SATB, a meta de pausa
  (`MaxGCPauseMillis`) e as TLABs. Explica porque é que o ZGC e o Shenandoah (threads de GC, barreiras de leitura,
  objetos que se movem) não servem ao zen.
- **O zen:** `libzen/src/memory.cpp` (`gc_collect`, `gc_blacken`, `gc_sweep`), `libzen/src/zen_arena.cpp`, e o
  `tarefas/J41/log.md`, onde as recolhas jovens foram postas de parte por causa da barreira.

## O documento
Para cada ideia (gerações sem mover, marcação incremental, varrimento preguiçoso, uma meta de pausa por frame,
congelar o código depois de carregar, alocação por bump), uma secção que diz:
1. como o Lua, o Ruby ou o Java a fazem, em poucas linhas;
2. o que pediria ao zen: que barreira, em que opcodes e funções, quantas linhas, aproximadamente;
3. o que partiria ou obrigaria a mudar nos nativos, no embedding (handles, `zen_bind`), nos `.zbc` e no modo multi-VM;
4. o ganho esperado, calculado a partir dos números acima e dos da J48;
5. uma medida barata para confirmar o ganho antes de a fazer. Por exemplo: contar as escritas de campos, listas e
   dicts num frame do `physics3d` para estimar o custo de uma barreira.

**Fim:** uma tabela-resumo e uma recomendação. Para cada ideia: fazer, não fazer ou esperar por um jogo real, e com
que critério de entrada (por exemplo "só se um jogo tiver mais de 50 MB vivos").

**Regras:**
- Podes correr medições curtas (cada uma abaixo de ~2 min, a partir de uma pasta em ext4) com contadores
  provisórios numa worktree à parte. Esses contadores não entram no `main`.
- Commits em inglês, sem linhas de atribuição.

## Pronto quando
- O `docs/gc_estudo.md` existe, com as secções, a tabela-resumo e a recomendação.
- As medidas usadas estão no documento, com o comando que as deu.
- Um commit no `main` só com o documento e este ficheiro de log (`tarefas/J49/log.md`, se houver medições).
