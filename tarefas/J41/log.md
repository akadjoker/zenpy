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

## 2026-12-10: P3, medido de novo; as recolhas jovens ficam de fora; listas com os valores dentro do objeto

Contador provisório (rdtsc) no `gc_collect`, d48196e:

| programa | recolhas | marcar | varrer (com `free_obj_contents`) | total do programa |
|---|---|---|---|---|
| fakeengine city (3000 frames) | 187 | 265 M (5,8 %) | 317 M (7,0 %) | 4,55e9 |
| fakeengine strategy | 110 | 187 M | 230 M | 2,56e10 (GC 1,6 %) |
| fakeengine roguelike | 87 | 135 M | 193 M | 2,49e9 |
| softbody (120 frames) | 587 | 160 M (2,7 %) | 245 M (4,1 %) | 6,0e9 |

Uma recolha jovem só corta parte da marcação (no máximo ~6 % no city, ~3 % no softbody) e pede uma barreira em todas
as escritas de campos, listas e dicts. Não compensa: posta de parte.

Contando os mortos no sweep: no city morrem 4,3 M listas, 4,06 M delas tuplos de 2 com capacidade 8 (32 B de objeto
+ 128 B de dados à parte, duas alocações, e um `free_obj_contents` + `arena_free` cada); no physics.py 1,37 M pares
iguais. `free_obj_contents` era 9,8 % do perfil do city.

Feito: `OP_NEWARRAY` com B > 0 (o compilador põe o número de itens de um literal de lista ou tuplo até 8, também
`a[x, y]`) cria a lista com os valores logo a seguir ao cabeçalho (`new_array_inline`, `arr_is_inline`): uma só
alocação, um par ocupa 64 B, e o sweep liberta-a sem chamar `free_obj_contents`. Crescer além disso passa os valores
para um bloco próprio (`array_regrow`; o espaço interno fica sem uso). Também os pares de `enumerate`, `zip` (até 8),
`dict.items()`, `os.path.splitext` e o `for a, b in zip/enumerate`. Bytecode: um `.zbc` antigo tem B = 0 e corre igual.

Números (melhor de 3, `cycles:u`, load 7-9, base d48196e compilada com clang):

| programa | base | novo | |
|---|---|---|---|
| fakeengine city | 5,42e9 | 4,14e9 | −23,6 % |
| physics2d `physics.py` | 2,95e10 | 2,88e10 | −2,1 % |
| softbody (120 frames) | 4,85e9 | 4,79e9 | −1,3 % |
| logpipe | 1,93e8 | 1,88e8 | −2,4 % |
| sqldb | 1,07e10 | 1,05e10 | igual (instruções +0,1 %) |

Verificação: as 13 demos em release iguais ao zen base (e ao CPython, fora os tuplos impressos como listas). Teste 207.

fakeengine, 3000 frames, `--session times` (load 5):

| jogo | frames com GC | mediana | p99 do jogo | pior | heap |
|---|---|---|---|---|---|
| city base | 183 | 7,0 ms | 8,6 | 18,1 | 7,9 MB |
| city novo | 89 | 5,1 ms | 4,9 | 10,4 | 6,7 MB |
| strategy base | 79 | 5,9 ms | 5,7 | 7,9 | 8,6 MB |
| strategy novo | 73 | 4,0 ms | 4,1 | 6,5 | 5,5 MB |

ASAN (sem `ulimit -v`, tecto do systemd) e GC stress `EVERY=100`: as demos (fora physics.py) iguais ao zen base, sem
relatórios. Testes C++ todos no release; `test_gc_native`, `test_embedding`, `test_bind` no ASAN.
