# GUI em zenpy: estado e bugs encontrados (2026-12-09)

Ramo `j38-gui`, a partir de `origin/j37-estabilidade` (45645dd). Bugs só anotados, sem mexer na VM.

## Estado

- `gui/headless.py`: 18 passos (layout, Tab/Shift-Tab, slider com rato/teclas/roda, LineEdit, ListView de
  1000 linhas, botão desativado, esconder widget, resize) — zen igual ao CPython em Release, Debug ASAN/UBSan
  e GC stress (`-DZEN_DEBUG_STRESS_GC`, `ZEN_GC_STRESS_EVERY=7`). Sem relatórios do sanitizer.
- `gui/bench.py` (1000 botões, 20k movimentos de rato, 143 cliques, 40 resizes, 3000 teclas, 5000 passos na
  lista de 100k): zen igual ao CPython. Em GC stress (`EVERY=50`) o bench inteiro passa dos 10 min (cada
  coleta marca o heap todo: lento, não errado; as 3 linhas que imprime batem). Versão pequena (10x10 botões,
  lista de 1000, iterações /10, cópia no scratchpad): as 6 linhas iguais ao CPython em GC stress `EVERY=50`,
  3.6 s, sem relatórios do sanitizer.
- Janela: `gui/host` (zen_plataform + GL) desenha a demo à primeira; screenshot com `--shot` numa sessão X
  isolada, fonte TTF (DejaVu, proporcional, medida pelo host) e a bitmap embutida.

## Números (bench.py, `taskset -c 2`, Release)

| versão do toolkit | CPython 3 | zen j37 Release |
|---|---|---|
| frame reconstruído inteiro a cada mudança, hit test linear | 5.18 s | 4.61 s |
| patch no sítio + índice espacial | 0.35 s | **0.22 s** |

O perfil (cProfile) da primeira versão: 80% em `emit_tree` (montar 19k elementos por frame), 17% em
`widget_at` (1000 filhos por movimento). Os digests de todos os frames são iguais antes e depois.

Memória máxima no bench: zen 37 MB, CPython 20 MB. Por objeto o zen é igual ou menor (100k strings:
15.5 vs 16.7 MB; 100k instâncias: 25.5 vs 25.9 MB; script vazio: 5.0 vs 9.4 MB), por isso a diferença é
lixo por frame à espera da coleta seguinte, não uma fuga. Por ver: o pico com o coletor afinado para UI.

## Bugs e lacunas do zen que a GUI encontrou

Nenhum bug novo: o toolkit (~1900 linhas de zenpy) correu igual ao CPython sem contornar nada da VM, exceto:

1. `del xs[:]` é erro de compilação ("'del' of a slice is not supported"). Documentado em
   `docs/zenpy_python_compat.md`; contornado com `xs.clear()`. Lacuna, baixa.

Escrito de propósito à volta de lacunas já conhecidas (ver `tasks/apps-bughunt.md` no ramo
`test/complex-apps`), para não as encontrar outra vez:

- Decoradores em métodos (`@property`, `@x.setter`, `@staticmethod`): o toolkit usa `set_text()`,
  `set_value()`, ... em vez de propriedades. É o que mais falta faz para uma API ao estilo do Qt/PySide.
- `Classe.atributo += 1` recusado no j37 (N1): contadores partilhados ficam em listas do módulo.
- `match` é palavra reservada: nenhum método se chama `match`.
- Tuplos são listas: os `size_hint()` devolvem listas `[w, h]` (iguais nos dois ao imprimir).

## Próximo

- Popups/menus/diálogos (camada por cima), ScrollArea, TextEdit, seleção e clipboard no LineEdit.
- `host_draw_list(frame)` nativo em vez do ciclo `present()` em zenpy.
- Texto UTF-8 no LineEdit (as strings do zen contam bytes).
- Ver o pico de memória do coletor com frames (`app.frames` por coleta).
