# gui: toolkit de widgets em zenpy puro

Um toolkit retido ao estilo do Qt (árvore de widgets, layouts, sinais, foco) escrito só em zenpy.
O mesmo código corre no CPython, e é assim que se testa: o `headless.py` e o `bench.py` têm de
imprimir o mesmo nos dois.

| ficheiro | o que tem |
|---|---|
| `draw.py` | display list (lista plana: opcode + campos), `Painter`, métricas de texto, `digest` |
| `core.py` | `Signal`, `Event`, `Widget`, `Application` (encaminha o input, foco, hover, grab, constrói frames) |
| `layout.py` | `HBox`/`VBox` (`BoxLayout`), `GridLayout` com spans e stretch, `Spacer` |
| `widgets.py` | `Panel`, `Label`, `Button`, `CheckBox`, `Slider`, `ProgressBar`, `LineEdit`, `ListView` (virtual) |
| `menus.py` | `Action`, `Menu` (submenus, checkáveis, separadores), `MenuBar`, `ComboBox`, atalhos |
| `containers.py` | `ScrollBar`, `ScrollArea`, `TabWidget`, `Dialog` (modal, arrasta-se pelo título), `message_box` |
| `settings_demo.py` | a página de definições |
| `app_demo.py` | janela principal: menus, separadores (definições, formulário de 60 linhas em scroll, log), diálogos |
| `headless.py` | conduz as definições com input simulado e imprime estado e digest de cada frame |
| `headless2.py` | o mesmo para a `app_demo` (menus, atalhos, modal, scroll, combo) |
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

## Correr

    python3 gui/headless.py > /tmp/py.txt; zen gui/headless.py | diff /tmp/py.txt -
    python3 gui/headless2.py > /tmp/py2.txt; zen gui/headless2.py | diff /tmp/py2.txt -
    time python3 gui/bench.py; time zen gui/bench.py

A janela (da raiz do zenpy; usa o libzen daqui e o zen_plataform ao lado do zenpy, ou `-DZEN_PLATFORM_DIR=`):

    cmake -S gui/host -B build-gui -G Ninja
    ninja -C build-gui -j2 gui_host
    build-gui/gui_host [--font builtin|ttf] [--size 640x480] [--shot out.png]

Escape vai primeiro ao script (fecha menus e diálogos) e só fecha a janela se ninguém o usar.
Ctrl+letra e F1..F12 chegam como atalhos.

Não usar o `run_x11_isolated.sh` do zen_plataform nesta máquina: o gnome-shell aninhado faz
crashar o xdg-desktop-portal-gnome da sessão real.

## Falta

- Tooltips e duplo clique (precisam de um relógio vindo do host).
- TextEdit de várias linhas, seleção de texto e clipboard no LineEdit.
- Input só ASCII: as strings do zen contam bytes, o LineEdit ainda anda byte a byte.
- O host percorre a display list em zenpy (`present`); um `host_draw_list(frame)` nativo tira esse ciclo.
