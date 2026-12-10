# J41 registo

## 2026-12-11: P0+P1+P2 juntos (páginas de objetos, sweep por página, sem `gc_next`)

Feito num só passo, porque os 13 sítios que registavam objetos à mão tinham de mudar de qualquer forma:
- `Arena`: páginas de 16 KB só de objetos (`arena_alloc_obj`), com as classes de tamanho de sempre; bloco livre com
  `0xFF` no byte da cor e o elo da lista livre no offset 8; objetos acima de 640 bytes com `malloc` e a lista `big`.
- `gc_new_obj` (público) em vez dos registos à mão (`vm.cpp`, `vm_execute.inl`, `vm_dispatch.cpp`, `bytecode.cpp`).
- `gc_sweep` percorre as páginas por ordem de endereço; só chama `free_obj_contents` para quem tem memória própria;
  a lista livre de cada classe fica por ordem de endereço; páginas vazias além de 4 por classe voltam ao sistema.
- `Obj` sem `gc_next` e `GC` sem `objects`: cabeçalho de 16 para 8 bytes. `gc_for_each_obj` para `mem_info`,
  `gc_stats`, o verificador de vtables e o `test_embedding`.
- `gc->bytes_allocated` conta o bloco dos objetos, não o tamanho pedido (o "heap" do fakeengine sobe 5-20 %).
- O offset 8 é `name` nas classes e nos `NativeStructDef`: os destrutores que leem uma classe já morta no mesmo
  sweep leem `parent`/`native_dtor`/`dtor`, que ficam intactos.

Números (melhor de 3, `cycles:u`, load 4-7; nos dois sentidos):

| programa | base 9b33a80 | J41 | |
|---|---|---|---|
| softbody (120 frames) | 5,17e9 | 4,03e9 | −22 % |
| physics2d `physics.py` | 2,86e10 | 2,48e10 | −13 % |
| sqldb | 1,09e10 | 1,00e10 | −8 % |
| logpipe | 1,85e8 | 1,87e8 | igual |

softbody: instruções −3,2 %, cache misses 31 M → 8 M. RSS máximo −4 % (softbody 7,9 → 7,5 MB, sqldb 14,2 → 13,7 MB).

fakeengine, 3000 frames (`--session times`):

| jogo | frames com GC (mediana) | p99 | pior | engasgos |
|---|---|---|---|---|
| strategy base | 12,1 ms | 12,7 | 15,0 | 75 |
| strategy J41 | 4,0 ms | 4,4 | 5,8 | 0 |
| city base | 5,5 ms | 6,5 | 15,8 | 297 |
| city J41 | 5,2 ms | 6,0 | 13,8 | 299 |

O city quase não muda: aí pesa a marcação do heap grande (bug 161), que é o que as recolhas jovens atacariam (P3).

Tentado e posto de parte antes: `__builtin_prefetch` do seguinte no sweep da lista (ruído).

Verificação: as 13 demos de `tests/manual` iguais ao CPython em release (interp só com os tuplos impressos como
listas, igual à base); ASAN (tamanhos pequenos; physics.py sem tamanho pequeno passa dos 120 s e ficou de fora);
GC stress em engine, spatial, softbody (2 frames), logpipe, cas, game, textkit, codec, sqldb (`EVERY=100`, base
15,5 s, J41 14,0 s). Testes C++ todos (release; `test_gc_native`, `test_embedding`, `test_bind` no ASAN).
`test_embedding` tinha 1 falha desde o 9b33a80 (esperava o limiar de 4 MB): corrigido para 512 KB.
