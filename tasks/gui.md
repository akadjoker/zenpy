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

- Popups, menus e contentores (2026-12-09, tarde): camada de popups no `Application` (modal /
  transitório / dono), `Menu` com submenus, checkáveis e separadores, `MenuBar` (troca de menu ao passar
  por cima, setas esquerda/direita), atalhos `Ctrl+letra` e `F1..F12`, `ComboBox` (lista em popup, abre
  para cima se não couber), `ScrollBar`/`ScrollArea` (scroll por `translate()`, o foco traz o widget à
  vista), `TabWidget`, `Dialog` modal arrastável e `message_box`. `headless2.py` (32 passos sobre a
  `app_demo`): zen igual ao CPython em Release, ASAN e GC stress `EVERY=7` (35 s). `headless.py` continua
  igual (os digests não mudaram, só menos 1 repaint).
- Layout: `do_layout` passa a voltar a aplicar o layout de todos os contentores (`relayout_tree`, uma vez
  por passo com `lgen`). Antes um contentor aninhado cuja geometria não mudava ficava com a disposição
  velha quando um filho crescia (ex.: `Label.set_text` mais comprido dentro de um painel).
- Janela: screenshots do menu com submenu, do diálogo modal e do formulário com o combo aberto saíram
  certos. MAS as duas sessões com `run_x11_isolated.sh` (14:02 e 14:32) fizeram o xdg-desktop-portal-gnome
  dar segfault ~20 vezes e reiniciaram a extensão DING da sessão real; o utilizador viu o editor crashar.
  Não voltar a usar esse script aqui.

- Texto e relógio (2026-12-09, noite): `LineEdit` com seleção (Shift+setas, Ctrl+setas por palavra,
  arrastar, duplo clique = palavra, triplo = tudo), Ctrl+A/C/X/V, Ctrl+Backspace/Delete por palavra;
  `TextEdit` (`textedit.py`) de várias linhas, virtual, com barra de scroll, coluna-alvo em Cima/Baixo,
  seleção multi-linha, colar com mudanças de linha; tooltips (`widget.tooltip`, `app.tick()`), duplo
  clique (`ev.clicks`). O host dá o relógio (`time_seconds`), o clipboard do zen_plataform e acorda
  para a tooltip (`host_wake_in`). `headless3.py` (19 frames): zen igual ao CPython em Release, ASAN
  (sem relatórios) e GC stress `EVERY=7` (64 s). `headless.py` e `headless2.py` iguais ao CPython; o
  `headless.py` dá os mesmos digests de antes, o `headless2.py` só muda os digests pelo separador Notes.
  Host compilado; janela não aberta (testar à mão: Notes, seleção, Ctrl+C/V entre a janela e outra app,
  tooltip no OK das definições).
- Janela vista (2026-12-09, fim do dia) com `gui_host --shot` e scripts de preparação (sem sessão X
  isolada): seleção multi-linha no Notes, colar 60 linhas com Tab (scroll e barra certos) e a tooltip
  do OK saem certos. Falta à mão: Ctrl+C/V entre a janela e outra app (sem xclip nesta máquina).
- Undo/redo e Shift+clique: `UndoStack` (`widgets.py`) no LineEdit e no TextEdit; Ctrl+Z, Ctrl+Y e
  Ctrl+Shift+Z. Uma palavra escrita com os espaços a seguir é um passo, uma série de Backspace ou
  Delete é um passo, escrever por cima de uma seleção é um passo e o undo devolve a seleção; mexer o
  cursor fecha o passo; 200 passos no máximo. O TextEdit guarda as listas de linhas sem copiar (o
  `insert` nunca altera uma lista, faz outra). O host manda os mods no clique (`key_mods`, o evento
  do rato do zen_plataform não os traz) e o `mouse_press` põe-nos no `Event`. `headless4.py`: zen
  igual ao CPython em Release, ASAN (sem relatórios) e GC stress `EVERY=7` (557 s: 10 mil linhas com
  300 edições). `headless.py`..`headless3.py` iguais ao commit anterior; bench 0,20 s no zen
  (0,37 s no CPython). O CMake do host procura o zen_plataform ao lado do zenpy (já não falha sem
  `-DZEN_PLATFORM_DIR`).
- Binários: o `bin/zen` do zenpy é velho (não compila o `widgets.py`: "Default value must be a
  constant"). Os do j37 estavam no scratchpad da sessão anterior (`zen-rel`, `zen-asan`, `zen-stress`).

- Mais widgets e dois programas por cima (2026-12-09, noite; binários de `build_release`, `build-asan`,
  `build-stress` da árvore do j37 com as alterações por fazer commit):
  - `views.py`: `RadioButton` + `ButtonGroup` (setas andam no grupo e saltam o desativado), `SpinBox`
    (botões, roda, teclas, texto lido no Enter com sufixo, texto mau repõe o valor), `Splitter`
    (arrastar a pega, mínimos, o último painel absorve o resize), `TreeView` (virtual, gerador das
    linhas visíveis, abrir/fechar por teclas e duplo clique, o atual sai de um ramo fechado),
    `TableView` (ordenar por coluna com `sort(key=..., reverse=...)` estável, a linha atual segue os
    dados). `headless5.py`.
  - `sheet.py`: folha de cálculo (lexer, parser de precedência, `$A$1`, intervalos, funções, erros como
    valores, ordem topológica das dependências, `#CYCLE!`, copiar/colar com referências deslocadas,
    undo/redo, editor por cima da célula). `headless6.py`.
  - `forms.py`: formulários ligados a um registo (schema de `Field`, validadores com herança e
    `super()`, `**kw`, `*validators`, `__lt__`/`__eq__`/`__hash__`, `with form.batch()` com
    `__enter__`/`__exit__` e saída por exceção, `ValidationError`). `headless7.py`.
  - `headless5..7`: zen igual ao CPython em Release, Debug ASAN (sem relatórios) e GC stress
    `EVERY=1` (2,4 s, 2,3 s, 2,1 s). `headless..headless4` continuam iguais.
  - `graph.py`: editor de grafos de nós (portas, fios em Bézier com hit test, pan e zoom em float à
    volta do rato, retângulo de seleção, Shift+clique, comandos de undo, Kahn com desempate por id,
    ciclos recusados, `json.dumps`/`loads` ida e volta, cadeia de 200 nós até `inf`). `headless8.py`:
    igual em Release e ASAN; GC stress `EVERY=50` igual (29 s); `EVERY=1` passa dos 600 s na cadeia
    de 200 nós (`upstream` recursivo em cada ligação), iguais as 34 linhas até lá.
  - `richtext.py`: markdown simples (títulos, listas com níveis e números, citações, código, negrito,
    itálico, código inline, links, escapes), quebra de linha por largura com estilos de larguras
    diferentes, palavras cortadas por caracteres, links com hover e clique, seleção por arrasto entre
    blocos, procurar com realce, documento gerado de 300 secções. `headless9.py`: igual em Release,
    ASAN e GC stress `EVERY=7` (82 s).
  - `charts.py`: `DatePicker` (bissextos, Zeller, número do dia e volta, somar dias/meses com o dia
    cortado ao fim do mês, grelha de 6 semanas, intervalo com Shift, título muda o mês) e `LineChart`
    (passos 1/2/5 com `log10`/`floor`, rótulos com casas decimais pelo passo, 3 séries, ponto mais
    próximo, zoom por arrasto, duplo clique repõe). `headless10.py`: igual em Release, ASAN e GC stress
    `EVERY=1` (15,7 s).
  - `anim.py`: animações como geradores conduzidos por `next()` (7 curvas de easing registadas por um
    decorador de função, tween por atributo ou por setter, delay, sequence/parallel/repeat feitos à mão
    sem `yield from`, `Animator` com nomes, recomeço, paragem, falhas apanhadas, animações que começam
    outras). `headless11.py`: igual em Release e ASAN; GC stress `EVERY=1` igual até aos 2000
    geradores vivos, onde passa dos 500 s (cada gerador tem a sua pilha de 256 registos); `EVERY=50`
    igual no programa inteiro (15 s).
  - Sondas dirigidas (scratchpad): closures sem default dentro de argumentos de chamadas (18 formas,
    aninhadas, keywords, `*args`, walrus, compreensões, métodos) e `def` com default em blocos: certas.
    Lambdas com default em atributos e itens: erradas (ponto 4).
  - Sondas de exceções (callbacks com `finally`, `return`/`break`/`continue` no `finally`, `raise` sem
    argumento, `except` com tuplo, 50 níveis desenrolados) e de geradores (closures entre `yield`s,
    métodos geradores recursivos, `try`/`finally` com `yield`, `return` sem valor, `next` à mão): certas.
    O bug 4 também acontece dentro de um gerador. O `__exit__` com três `None` e sem engolir a exceção
    é diferença documentada.
  - Sondas de despacho (3 níveis de substituição, `super()` em cadeia, métodos guardados como valores,
    funções em instâncias, chamadas polimórficas), formatação (f-strings com especificações
    aninhadas, `__format__`, `str.format` com índices/atributos/keywords, `%` com todas as flags,
    `format()`, arredondamentos), alvos de atribuição (`a[i][j] += f()`, `self.r.inner.x -= ...`,
    encadeadas, desempacotar com `*` para atributos e itens, ordem de avaliação de argumentos, chaves
    e valores) e lambdas com default dentro de compreensões em chamadas: certas.

## Números (bench.py, `taskset -c 2`, Release)

| versão do toolkit | CPython 3 | zen j37 Release |
|---|---|---|
| frame reconstruído inteiro a cada mudança, hit test linear | 5.18 s | 4.61 s |
| patch no sítio + índice espacial | 0.35 s | **0.20 s** |
| + popups, `relayout_tree` com `lgen` | 0.36 s | 0.22 s |
| + seleção, TextEdit, tooltips | 0.36 s | 0.23 s |

O perfil (cProfile) da primeira versão: 80% em `emit_tree` (montar 19k elementos por frame), 17% em
`widget_at` (1000 filhos por movimento). Os digests de todos os frames são iguais antes e depois.

Memória máxima no bench: zen 37 MB, CPython 20 MB. Por objeto o zen é igual ou menor (100k strings:
15.5 vs 16.7 MB; 100k instâncias: 25.5 vs 25.9 MB; script vazio: 5.0 vs 9.4 MB), por isso a diferença é
lixo por frame à espera da coleta seguinte, não uma fuga. Por ver: o pico com o coletor afinado para UI.

## Bugs e lacunas do zen que a GUI encontrou

Bugs novos: 4 (compilador, valor errado sem erro); o 2 (parser) não se reproduz com os binários atuais. O toolkit e os programas (~4700 linhas de
zenpy) correm iguais ao CPython; tudo contornado no lado do script, nada mexido na VM:

1. `del xs[:]` é erro de compilação ("'del' of a slice is not supported"). Documentado em
   `docs/zenpy_python_compat.md`; contornado com `xs.clear()`. Lacuna, baixa.
2. **Bug do parser:** dentro de uma função, uma condição entre parênteses partida em linhas não
   compila ("Expected ':' before block"); no nível do módulo compila. Repro:

       def g(a):
           if (a > 0
                   and a < 4):
               return 2
           return 1

   Contornado no `core.py` com uma variável (`near`). Média: é o estilo normal do PEP 8.
   **Não se reproduz (2026-12-09, noite)** com o `build_release` da árvore do j37: o repro acima, a
   forma original do `core.py` (posta numa cópia, `headless3` igual) e variantes (`while`, `elif`,
   `return`, método, `is`, índices) compilam e dão o valor do CPython. A correção do lexer para
   parênteses em linhas de continuação (`4f4910a`, 2/12) já está no HEAD; o binário com que foi visto
   seria mais velho. Fica fechado salvo novo repro.
3. `lista.__setitem__` não existe (AttributeError). Contornado com uma função em vez de lambda.
   Lacuna, baixa.
4. **[CORRIGIDO na J39]** **Bug do compilador (GRAVE, valor errado sem erro): o default não literal de uma `lambda` escrita
   dentro dos argumentos de uma chamada, numa função, lê lixo.** Encontrado no `forms.py`
   (`ed.text_changed.connect(lambda t, name=f.name: self.pull(name))` -> `pull(None)`). Repro:

       def call(fn):
           return fn(1)

       def a1(n):
           return call(lambda t, name=n: name)      # zen: <object>   CPython: a

       def a2(n):
           return call(lambda t, a=n, b=n + "!": a + b)   # zen: TypeError 'function' + 'int'

       def a5(n):
           out = []
           out.append(lambda t, name=n: name)
           return out[0](1)                          # zen: 1 (o argumento t)   CPython: a

       def ok(n):
           def inner(t, name=n):
               return name
           return call(inner)                        # certo nos dois

   Certo no nível do módulo, numa atribuição (`f = lambda t, name=n: name`) e quando a lambda só é
   chamada depois de a função que a criou retornar. Causa provável: `param_default`
   (`compiler_statements.cpp` ~496) põe o valor num local escondido com `add_local` no registo livre
   seguinte da função de fora; dentro dos argumentos de uma chamada esse registo fica na janela da
   chamada, e o frame do chamado (ou os temporários seguintes) escrevem por cima antes de o upvalue
   fechar. Parente do bug 41 do `bugs.md` (o mesmo local escondido, na compreensão), que a J31 fechou
   só para as compreensões. Vem do `b81e7a4` (defaults não literais, 2026-11-29), não das alterações do
   j37 por fazer commit. Contornado no `forms.py` com um método `slot(name)` que devolve a lambda.
   Também nos builtins que recebem uma função, o caso mais comum:

       def scaled(xs, k):
           return list(map(lambda v, f=k * 2: v * f, xs))   # zen: [[1, 2], [1, 2, 1, 2]]  (f é xs)
       def pick(xs, lo):
           return list(filter(lambda v, m=lo: v > m, xs))    # zen: TypeError '<' list e int

   (`sorted(xs, key=lambda p, c=cx: ...)` saiu certo por acaso do registo.)
   **E em atribuições a um atributo ou a um item** (2026-12-09, mais tarde), o padrão normal de
   callbacks numa GUI:

       def to_attr(n):
           w = W()
           w.cb = lambda t, v=n: t + v
           return w.cb(1)          # zen: '1\x01<default>' (o marcador interno do default chega ao script)
       def to_item(n):
           fs = [None]
           fs[0] = lambda t, v=n: t + v
           return fs[0](1)         # zen: 2   CPython: 6

   (`self.on_click = lambda ev, who=n: ...` no `__init__` saiu certo.) Repro com os 8 casos, que no
   CPython imprime `ok` em todas as linhas: `gui/repros/b4_lambda_default.py`. Causa comum provável: o
   local escondido do default é criado no registo livre seguinte quando há temporários vivos por baixo
   (a janela da chamada, ou o objeto/índice do alvo da atribuição); quando esses temporários se
   libertam, o registo volta a ser usado e o upvalue aberto lê o que lá ficar. Certos: `def` com
   default dentro de `for`/`try`/`with`/`if`/`while`, lambda com default numa atribuição a um nome,
   num literal de lista/dict que não é argumento, numa condicional e num `return`.
5. **[doc na J39]** `"%s" % [x]` espalha a lista (`"%s" % [1]` dá `1`, `"%s" % [1, 2]` é TypeError). Está no `bugs.md`
   como diferença de desenho (tuplos são listas) mas **não** no `docs/zenpy_python_compat.md`; o caso
   de uma lista de um elemento é valor errado sem erro. Contornado com `% (xs,)`. Apanhou dois dos
   quatro programas novos (`"block=%s" % view.block()`, `"selected=%s" % sorted(ids)`): é a armadilha
   mais frequente do lado do script.
6. **[doc na J39]** `__call__` numa classe não existe (`'A' object is not callable`). Está no `bugs.md` em "Em falta,
   não proposto", mas **não** no `docs/zenpy_python_compat.md`. Contornado com um método `validate()`.

7. **[mensagem clara e doc na J39]** **Geradores sem `send`, `close` e `throw`, e `type(g).__name__` é `object`**, por isso a mensagem
   é `'object' object has no attribute 'send'` (não diz que é um gerador). Não está no
   `docs/zenpy_python_compat.md`. Lacuna (média para corrotinas); a mensagem devia dizer `generator`.
   O `anim.py` só usa `next()`.
8. **[mensagem clara e doc na J39]** **`yield` sozinho (sem valor) não compila**: "Expected expression." na linha do `yield`, sem dizer
   que falta o valor. Python dá `None`. É a forma normal de uma corrotina que só cede a vez
   (`while ...: ...; yield`). Não está no `docs/zenpy_python_compat.md` (o `test/complex-apps` anotou
   só o `yield t, e`). Contornado com `yield None`.

9. **[mensagem clara e doc na J39]** **`self` não pode ser parâmetro de uma função que não é método** (`def f(self):` no módulo,
   `lambda self: ...`, `def f(a, self=2)`): "Expected parameter name.", sem dizer que `self` é
   reservado fora de um método. A doc (linha ~76) só fala do recetor dos métodos. Lacuna com mensagem
   pouco clara; baixa.
10. **[mensagem clara e doc na J39]** **Herança múltipla** (`class Icon(Hoverable, Draggable, Widget)`, os mixins de uma GUI): "Expected
   ')' after parent class.", sem dizer que só há um pai. Está numa nota antiga do `bugs.md`, não no
   `docs/zenpy_python_compat.md`. Lacuna com mensagem pouco clara; média para toolkits.
11. **[doc na J39]** Trocar um método de uma classe depois de criada (`A.size = f`) é `RuntimeError: class 'A' is closed;
   methods cannot be changed at runtime`: mensagem clara, mas não está no `docs/zenpy_python_compat.md`.

Lacunas já documentadas que os programas novos encontraram (erro claro, contornadas): `yield from`,
expressão geradora fora de uma chamada, `record` como nome de atributo (`form.record`), `d[k]` de uma
chave que falta é `None` fora do strict, tuplos impressos como listas.

Escrito de propósito à volta de lacunas já conhecidas (ver `tasks/apps-bughunt.md` no ramo
`test/complex-apps`), para não as encontrar outra vez:

- Decoradores em métodos (`@property`, `@x.setter`, `@staticmethod`): o toolkit usa `set_text()`,
  `set_value()`, ... em vez de propriedades. É o que mais falta faz para uma API ao estilo do Qt/PySide.
- `Classe.atributo += 1` recusado no j37 (N1): contadores partilhados ficam em listas do módulo.
- `match` é palavra reservada: nenhum método se chama `match`.
- Tuplos são listas: os `size_hint()` devolvem listas `[w, h]` (iguais nos dois ao imprimir).

## Próximo

- À mão na janela: Ctrl+C/V entre a janela e outra app, Shift+clique e Ctrl+Z com teclado real.
- Scroll gradual ao arrastar a seleção para fora do campo.
- `host_draw_list(frame)` nativo em vez do ciclo `present()` em zenpy.
- Texto UTF-8 no LineEdit (as strings do zen contam bytes).
- Ver o pico de memória do coletor com frames (`app.frames` por coleta).
