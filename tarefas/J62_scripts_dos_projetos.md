# J62: os scripts dos projetos com o zenpy desta noite (2026-12-25)

Só leitura: nada foi escrito nos outros repositórios e nenhum script de um host foi corrido. Binário novo: nuvem, corrida `51692460797`
(`20cb830`); antigo: `build-release/bin/zen.09a5547`. Cada `.py` foi **compilado** nos dois e, para comparar, no `python3` 3.12.

**Resultado: nenhum ficheiro que compilava deixou de compilar, e 240 que não compilavam já compilam.** Não encontrei nenhum uso que de
certeza parta em execução. Isto é leitura e procura no texto, não execução: o que falta provar é correr os jogos.

## Compilação

3 247 ficheiros diferentes (mais 501 cópias iguais, não repetidas). Sem rebentar nem ficar preso em nenhum.

| | Ficheiros |
|---|---|
| compilava e compila | 2 662 (30 deles nem o CPython compila) |
| **compilava e já não compila** | **0** |
| não compilava e compila | 240 |
| não compila em nenhum, mas compila no CPython | 286 |
| não compila em nenhum dos três | 59 |

| Projeto | compila nos dois | passou a compilar | continua a falhar |
|---|---|---|---|
| kinetix2d-games | 967 | 18 | 32 |
| zenpy_ide (quase tudo cópias do zenpy) | 748 | 56 | 35 |
| prisma3d-games | 322 | 31 | 77 |
| animator | 221 | 16 | 23 |
| prisma3d | 95 | 16 | 22 |
| coco | 82 | 15 | 25 |
| Kinetix2D | 65 | 5 | 7 |
| zenith | 60 | 12 | 18 |
| zenWebView | 54 | 52 | 24 |
| zenforms | 27 | 0 | 0 |
| ZenDAW | 14 | 11 | 8 |
| ZenSFX, zwv-apps, MapShape, deform, ZenMusic, ZenHuman, prisma | 7 | 8 | 15 |

O que ainda trava os 251 que são dos projetos (sem contar `extern`, `deps` e `third_party`). Quase todos são ferramentas escritas para o
`python3`, com numpy e PIL:

| Motivo | Ficheiros | Exemplo |
|---|---|---|
| literais `b"..."` | 108 | `iGUI-projects/animator/tarefas/J14/h_image_ops.py:48` |
| `x[a:b, c]` | cerca de 110 | `iGUI-projects/animator/tarefas/gerador_ref/base.py:14` |
| `from . import x` | 22 | `iGUI-projects/coco/client/cocoshape_chat/__main__.py:4` |
| texto `fr"..."` | 4 | `Kinetix2D/.k2d-tools/vcpkg/ports/webrtc/generate_external_absl.py:230` |
| duas classes de base | 2 | `iGUI-projects/deform/tools/trailer.py:106` |
| um de cada | 5 | `property(lambda ..)` e `eval` com dicionários (`zenith/docs/api/_ext`), `*x` dentro de parênteses (`zenith/games/raid/art/plan.py:76`), `async with`, chamada com argumentos a menos |

O `x[a:b, c]` está a ser feito pelo agente da VM (teste 280).

## Quando é que os projetos recebem isto

Nenhum projeto muda sozinho: cada host traz a sua cópia do zenpy (coco `2414add`, zenforms `16e9d68`, zenpy_ide `45e63c1`, e as pastas de
animator e prisma3d). O que está abaixo só conta quando a cópia for atualizada. Ao atualizar, começar pelo prisma3d e pelos jogos: é onde
`d[k]` em falta muda de `None` para erro. O animator já usava o modo estrito (`ScriptVm.cpp:243`), por isso os scripts dele e os do
kinetix2d-games já corriam com o `KeyError`.

## O que mudou de significado e onde olhar

Por ordem de probabilidade de se notar.

### 1. `d[k]` com a chave em falta dá `KeyError` (dava `None`)

557 usos de `d[k]` em `if`, `or`, `while` ou comparados com `None`. Não li os 557 um a um: segui os dos jogos até ao sítio que enche o
dicionário, e nesses a chave existe sempre.

- **O único dicionário incompleto:** `prisma3d-games/prisma-delta-gr2/assets/scripts/dados.py`, arma "Dragunov Sniper", sem `boca_mira`,
  `mira_pos`, `mira_rot` e `fov_arma`, lidos em `armas.py:460` e `:485-487`. Estão atrás de `if not d["luneta"]` e esta arma tem luneta, por
  isso não rebenta. Se um dia perder a luneta, rebenta.
- Vistos e bem: `weapon.py` e `weapon_data.py` (prisma-fps), `battle.py` (prisma-tank), `player_car.py` (prisma-car, -burnout e -racer),
  `fios.py`, `missao.py`; no zenith, `men.py` e `view.py` usam `.get`.
- Por ver: `prisma3d-games/prims-gjam-nypd/nullprotocol/Assets/Scripts/game.py` e `player.py`, em que não deu para seguir as chaves.

### 2. Um tuplo já não é uma lista

`isinstance((1, 2), list)` era `True`. Também valia para os pares de `items()`, `zip()` e `enumerate()`. Estes sítios tratam um tuplo como
número se alguém passar um; os que segui recebem listas.

- `iGUI-projects/animator/tarefas/esqueleto2d/esqueleto.py:32`, `:35`, `:61`: as poses do ficheiro usam `[x, y]`.
- `kinetix2d-games/packs/bone-brawl/scripts/rig.py:128`: o exemplo do pack usa `[x, y]`. `kinetix2d-games/packs/fight_riot/scripts/rig.py:134`:
  a mesma função. São scripts de packs: **quem escrever uma pose com `(x, y)` passa a ter um erro na conta**.
- `kinetix2d-games/packs/pixel-wilds/scripts/wanderer_paint.py:145`.
- `zenith/editor/samples/demo-project/Tools/make_sceneflow_demo.py:187`: cores em tuplo iriam para `color` em vez de `vertexColors`.
- `iGUI-projects/ZenDAW/examples/tools/make_techno.py:197`: um `mode` em tuplo passaria a ser um só elemento.

Emenda, quando for altura: `isinstance(v, (list, tuple))`.

### 3. `os.path.dirname("a.png")` dá `""` (dava `"."`)

Só com um nome sem pasta. O módulo `path` continua a dar `"."`.

- `dirname(dirname(__file__)) + "/"` passa a `"/"` se o script for corrido com um caminho relativo curto. No animator o `__file__` vem
  completo, por isso lá não acontece. No kinetix2d-games: canopy-runner `sources/explorer.py:8`, `import_illustrated_motions.py:4`,
  `import_illustrated_run.py:3`, `import_illustration.py:3`; deform-motion-lab `sources/paint_explorer.py:10`; tutorial-farol-de-sucata
  `sources/assets.py:8`, `paint_guide.py:6`, `showcase.py:5`. É o que o CPython faz.
- `os.makedirs(os.path.dirname(caminho))` falha com um nome sem pasta, como no CPython: em `zenith/editor/samples/demo-project/Tools`,
  `make_sceneflow_demo.py:302`, `make_sdf_demo.py:146`, `make_viewports_demo.py:294`, `make_water_demo.py:267`.
- `prisma3d-games/props-militares/assets/torre/tools/colisao.py:27`: `dirname(B) + "/chao.glb"` iria para a raiz se `B` não tivesse pasta.
- `iGUI-projects/zenforms/examples/downloader/downloader.py:55-56` fica melhor do que estava.

### 4. `json.dumps` escreve os acentos como `\u00e3`

Quem ler com um leitor de JSON não nota. Nota-se em ficheiros para ler a olho ou comparados byte a byte:
`iGUI-projects/coco/tarefas/prova_J3/t_prova.py:17`, `:33` e `t_visual.py:14`, `:39`. Outros 112 usos estão em ficheiros sem acentos, mas os
dados podem tê-los. Para o texto de antes: `ensure_ascii=False`.

### 5. `readlines()` guarda o `"\n"`

`prisma3d/tarefas/T33_prova/cases/14_readline_slow.py:22` e `:36`: a saída passa a ter um `\n` a mais. É um caso de prova, não um programa.

### 6. O que não apanhou ninguém

- `set.add()` já não devolve `True`/`False`, `list.insert()` o comprimento nem `list.reverse()` a lista: ninguém usa o valor. Os três
  `x = s.add(..)` encontrados são métodos `add` próprios (`animator/tarefas/zenpy_vs_zenc/vecgc.py:20`, `the-last-spark/tools/build_json.py:57`, `:80`).
- `return valor` no `__init__` e `x += 1` num nome da função de fora: nenhum.
- Nomes que agora são módulos (`enum`, `copy`, `glob`, `re`, `string`, `argparse`, `types`, `queue`, `platform`...): nenhum ficheiro dos projetos
  se chama assim; só os `stubs/` do zenpy_ide, que ninguém importa. Um `.py` ao lado do script continua a ganhar ao módulo do binário.
- `print` de um tuplo escreve `(1, 2)` e não `[1, 2]`: só muda texto.
