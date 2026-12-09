# gui: toolkit de widgets em zenpy puro

Um toolkit retido ao estilo do Qt (árvore de widgets, layouts, sinais, foco) escrito só em zenpy.
O mesmo código corre no CPython, e é assim que se testa: o `headless.py` e o `bench.py` têm de
imprimir o mesmo nos dois.

| ficheiro | o que tem |
|---|---|
| `draw.py` | display list (lista plana: opcode + campos), `Painter`, métricas de texto, `digest` |
| `core.py` | `Signal`, `Event`, `Widget`, `Application` (encaminha o input, foco, hover, grab, constrói frames) |
| `layout.py` | `HBox`/`VBox` (`BoxLayout`), `GridLayout` com spans e stretch, `Spacer` |
| `widgets.py` | `Panel`, `Label`, `Button`, `CheckBox`, `Slider`, `ProgressBar`, `LineEdit` (seleção, clipboard, undo), `ListView` (virtual), `UndoStack` |
| `textedit.py` | `TextEdit`: várias linhas, seleção, clipboard, undo, virtual (só pinta as linhas à vista), barra de scroll |
| `menus.py` | `Action`, `Menu` (submenus, checkáveis, separadores), `MenuBar`, `ComboBox`, atalhos |
| `containers.py` | `ScrollBar`, `ScrollArea`, `TabWidget`, `Dialog` (modal, arrasta-se pelo título), `message_box` |
| `settings_demo.py` | a página de definições |
| `app_demo.py` | janela principal: menus, separadores (definições, formulário de 60 linhas em scroll, log), diálogos |
| `headless.py` | conduz as definições com input simulado e imprime estado e digest de cada frame |
| `headless2.py` | o mesmo para a `app_demo` (menus, atalhos, modal, scroll, combo) |
| `headless3.py` | seleção e clipboard no LineEdit, duplo/triplo clique, TextEdit (10 mil linhas), tooltips, com relógio à mão |
| `headless4.py` | undo/redo (Ctrl+Z, Ctrl+Y, Ctrl+Shift+Z) e Shift+clique nos dois campos de texto |
| `views.py` | `RadioButton` + `ButtonGroup`, `SpinBox`, `Splitter`, `TreeView` (virtual), `TableView` (ordena por coluna) |
| `sheet.py` | folha de cálculo: fórmulas, dependências, ciclos, copiar/colar com referências deslocadas, undo; `SheetView` |
| `forms.py` | formulários ligados a um registo: `Field`, validadores, `Form`, `with form.batch()` |
| `graph.py` | editor de grafos de nós: portas, fios em Bézier, pan/zoom, seleção por retângulo, undo por comandos, avaliação, JSON |
| `richtext.py` | texto rico (markdown simples): blocos, estilos inline, quebra de linha, links, seleção, procurar |
| `charts.py` | `DatePicker` (contas de datas, grelha do mês, intervalo com Shift) e `LineChart` (eixos com passos 1/2/5, hover, zoom) |
| `anim.py` | animações como geradores: easing (registadas por decorador), tween, delay, sequence, parallel, repeat, `Animator` |
| `headless5.py` | os widgets do `views.py` |
| `headless6.py` | o motor de fórmulas sozinho e a folha conduzida por teclas e cliques |
| `headless7.py` | validadores, ligação nos dois sentidos, batch, submit |
| `headless8.py` | o editor de grafos: ligar, ciclos, arrastar, zoom, retângulo, apagar/undo, JSON |
| `headless9.py` | o texto rico: parser, larguras, link, seleção, procurar, documento de 300 secções |
| `headless10.py` | o calendário (4 anos dia a dia ida e volta) e o gráfico |
| `headless11.py` | animações em widgets e objetos, cancelar, recomeçar, uma que falha, 2000 geradores vivos |
| `repros/` | bugs do zen que os testes encontraram, um ficheiro por bug, `ok` em cada linha no CPython |
| `window_shot.py` | `window.py` com um menu, diálogo ou combo já abertos, para screenshots |
| `bench.py` | 1000 botões, varrimento de hover, resizes, escrita, lista de 100 mil linhas |
| `window.py` + `host/` | a janela a sério: zen_plataform + GL (r2d para formas, fonte do zen_ui para texto) |

## Como desenha

Cada widget guarda os comandos que pintou da última vez e só volta a pintar depois de `update()`.
O frame é a junção das caches da árvore visível, com um clip à volta dos filhos de quem corta.
Cada widget sabe onde está o seu bloco no frame: se só mudou o aspeto (hover, texto, valor) e o
bloco tem o mesmo tamanho, é copiado por cima no sítio; o frame só se reconstrói quando a estrutura
muda (geometria, árvore, visibilidade). Os contentores com 32 filhos ou mais fazem um índice
espacial (células de 64 px) para o hit test.

Popups (`Application.open_popup`) são widgets de topo desenhados por cima da raiz, pela ordem
em que abriram. Um modal (diálogo) escurece e bloqueia o que está por baixo; um transitório
(menu, lista do combo) fecha com um clique fora, que é comido. O dono de um popup (a barra de
menus, o combo) continua a receber o rato. Escape fecha o de cima; Tab anda só dentro dele.

O scroll não volta a fazer layout nem a pintar: `translate()` desloca posições e caches.

O host desenha só quando há frame novo e dorme em `platform_wait_events` o resto do tempo.

Tempo e clipboard vêm do host (`app.clock`, `app.clip_get`/`clip_set`); sem host, `app.time_ms`
anda à mão e o clipboard fica em memória. `app.tick()` mostra a tooltip (`widget.tooltip`) quando
o rato pára 500 ms num widget e devolve quantos ms faltam; o host dorme no máximo isso
(`host_wake_in`). Duplo e triplo clique: `ev.clicks`, para cliques no mesmo widget a menos de
400 ms e 4 px.

## Correr

    python3 gui/headless.py > /tmp/py.txt; zen gui/headless.py | diff /tmp/py.txt -
    python3 gui/headless2.py > /tmp/py2.txt; zen gui/headless2.py | diff /tmp/py2.txt -
    python3 gui/headless3.py > /tmp/py3.txt; zen gui/headless3.py | diff /tmp/py3.txt -
    python3 gui/headless4.py > /tmp/py4.txt; zen gui/headless4.py | diff /tmp/py4.txt -
    python3 gui/headless5.py > /tmp/py5.txt; zen gui/headless5.py | diff /tmp/py5.txt -
    python3 gui/headless6.py > /tmp/py6.txt; zen gui/headless6.py | diff /tmp/py6.txt -
    python3 gui/headless7.py > /tmp/py7.txt; zen gui/headless7.py | diff /tmp/py7.txt -
    python3 gui/headless8.py > /tmp/py8.txt; zen gui/headless8.py | diff /tmp/py8.txt -
    python3 gui/headless9.py > /tmp/py9.txt; zen gui/headless9.py | diff /tmp/py9.txt -
    python3 gui/headless10.py > /tmp/py10.txt; zen gui/headless10.py | diff /tmp/py10.txt -
    python3 gui/headless11.py > /tmp/py11.txt; zen gui/headless11.py | diff /tmp/py11.txt -
    time python3 gui/bench.py; time zen gui/bench.py

A janela (da raiz do zenpy; usa o libzen daqui e o primeiro zen_plataform que encontrar ao lado do zenpy,
`zen/zen_plataform` ou a cópia do `animator`, `Kinetix2D`, ...; outro com `-DZEN_PLATFORM_DIR=`):

    cmake -S gui/host -B build-gui -G Ninja
    ninja -C build-gui -j2 gui_host
    build-gui/gui_host [--font builtin|ttf] [--size 640x480] [--shot out.png]

Escape vai primeiro ao script (fecha menus e diálogos) e só fecha a janela se ninguém o usar.
Ctrl+letra e F1..F12 chegam como atalhos; o campo com o foco usa primeiro Ctrl+A/C/X/V.

Não usar o `run_x11_isolated.sh` do zen_plataform nesta máquina: o gnome-shell aninhado faz
crashar o xdg-desktop-portal-gnome da sessão real.

## Falta

- Arrastar a seleção para lá da borda salta logo para o fim (sem scroll gradual com relógio).
- Input só ASCII: as strings do zen contam bytes, o LineEdit ainda anda byte a byte.
- O host percorre a display list em zenpy (`present`); um `host_draw_list(frame)` nativo tira esse ciclo.
