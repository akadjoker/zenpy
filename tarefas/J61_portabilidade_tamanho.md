# J61: voltar a pôr o CI verde e cortar tamanho   (depois da J59, antes da J60)

Detalhe e linhas: `tarefas/J58_tamanho_portabilidade.md`. Confirmado com `gh` em 2026-12-24: na tag v2.0.0 (2026-12-11) falharam
CI (48815204567) e Release (48815204583), e o publish não correu; o release público mais recente é o v0.1.1.

1. **CI:** `run_tests.sh` procura `build-release/bin`, o CI compila para `bin/`; mensagem antiga no job trimmed; teste 116 em wasm.
2. **MSVC:** `__builtin_frame_address` (o `__builtin_mul_overflow` vai com a J53 V1). **macOS:** `sigtimedwait`.
   **MinGW:** `mkdtemp`, `/STACK`.
3. **Certos por leitura:** `seek`/`tell` com `long`, caminhos UTF-8 em Windows, stack C em wasm, locale em `strtod`/`printf`.
4. **Tamanho e arranque, medir um a um:** `strip` no release, sem `libstdc++`, `-fno-exceptions -fno-rtti` sem unwind, lista de
   exportação em vez de `-rdynamic`, stack da main fiber acima do limiar do GC, frames de fiber a pedido.
5. **Bug:** cadeia de `elif` no topo do ficheiro falha no 249.º ramo ("Too many registers"); dentro de uma função não.

Sem tag nem release novos: isso é decisão do utilizador. O CI corre em tags ou por `workflow_dispatch`.
