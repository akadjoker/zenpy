# J17 (zenpy): os desvios que deixam os modelos a fazer arte errada sem erro

Ramo `j17-desvios` a partir do `main`. Um agente (Sonnet), só nesta pasta. O Claude revê e faz o merge.
Fonte: as notas dos packs feitos pelos modelos (`/media/projectos/projects/cpp/kinetix2d-games/packs/*/PROGRESS.md`,
`packs/_common/CHEATSHEET.md`). Ler, não mexer lá.

## Pontos, por ordem de valor
1. **Um argumento por nome vai para o parâmetro errado** (topdown-hero/PROGRESS.md ~72-76: «a 60-px tall line»). Duas
   classes com um método do mesmo nome e listas de parâmetros diferentes (`HeroPen.line(self, x0, y0, x1, y1, color, z=60)`
   no script e `toon.Figure.line(self, x0, y0, x1, y1, color, width=1, z=50)` num módulo importado):
   `self.f.line(..., color, z=z)` põe o valor em `width`. Com dois ficheiros: `zz_mod.ZzA().line(1, 2, z=7)` dá
   `[1, 2, 7, 50]` se o script também tiver uma classe com `line(self, x, color, z=60)`, e `[1, 2, 1, 7]` sem ela. Parece
   uma cache de chamada (inline cache ou resolução dos nomes na compilação) indexada pelo nome do método e não pela
   função. Achar a causa e corrigir; teste com os dois ficheiros.
2. **«Too many registers needed» aponta uma linha errada e não diz a função** (dungeon ~251, icons ~65, CHEATSHEET ~60).
   O erro tem de dizer a função, a linha onde ela começa e o que fazer («split the function or the literal»). Melhor
   ainda, se for razoável: subir o limite ou deixar de rebentar com literais grandes. Dizer o que se fez.
3. **`module.attr = v` falha** (lit-props ~131, CHEATSHEET ~57). Atribuir a um atributo de um módulo `.py` importado
   tem de funcionar como em Python (e ser visto pelas funções do módulo).
4. **Uma função dentro de outra captura o valor na definição** (lit-props ~133). Em Python, a função interior vê o valor
   da variável de fora na altura em que corre. Ver o que o zenpy faz, corrigir se for razoável; se não, um erro ou aviso
   claro e o desvio documentado.
5. **Depois de `except OSError as e:` a variável fica estragada** (dungeon ~261). Reproduzir e corrigir.
6. **Não há `os.path.exists`/`os.path.isfile`** (dungeon ~258, CHEATSHEET ~59; só `os.isfile`). Acrescentar
   `os.path` com `exists`, `isfile`, `isdir`, `join`, `basename`, `dirname`, `splitext` (o que o módulo `path` já tiver,
   reaproveitar).
7. **Documentação**: a secção «zenpy is Python with a few differences» (ou equivalente nas docs do zenpy) fica certa
   com o que mudou. Dizer no relatório que linhas do `docs/SCRIPTS.md` do animator (~594, «`d[k]` of a missing key is
   `None`», que no modo estrito é `KeyError`) e do CHEATSHEET dos packs ficam desactualizadas: não as editar.

## Regras
- Contentores: os que o código à volta já usa. Sem excepções C++ nem RTTI no código novo.
- Cada ponto: um teste que falha antes e passa depois, em `tests/` como os outros.
- **Compilar uma vez por ponto, só o que mudou; correr só os testes do ponto. O `run_tests.sh` inteiro só uma vez, no
  fim.** Nada de compilar e testar tudo repetidas vezes.
- `git add` só por nome. Um commit por ponto, em português sem acentos, como o histórico. Push do ramo. Não fazer merge.
- Nada contornado em silêncio: o que não se corrigir vai para «Falhas encontradas» com a razão.

## Fim
No fim deste ficheiro: «Falhas encontradas» e «Onde ficou» (commits, números do `run_tests.sh` antes e depois).

## Falhas encontradas

- **Ponto 5 (`except OSError as e:` estraga a variavel): nao se reproduziu so no zenpy.** Testado com `except OSError as e` em funcoes,
  ciclos com `continue`, `finally`, aninhados, no topo de um modulo importado, com receptor local, global, upvalue e `self.x`, com
  nativos que falham (funcao e metodo de um mapa-modulo como o `anim` do animator, fornecido por um programa C++ de teste, em modo
  normal e estrito): a variavel e o receptor ficam sempre intactos. O que o modelo viu (`a.open` do animator, a chamada seguinte falha)
  e o `Anim.open` do animator, que nao esta nesta pasta; se o caso real continuar a falhar, e preciso um script real com o animator.
  O que se achou e se corrigiu ao procurar: `open()`, `io.*` e `os.*` que falhavam levantavam `RuntimeError`, e `except OSError`
  nao os apanhava (o programa terminava); agora sao `FileNotFoundError` (leitura, `listdir`, `chdir`) ou `OSError` (escrita, `mkdir`,
  `remove`). Teste 105. Continua: ler/escrever num ficheiro ja fechado e `RuntimeError` (Python: `ValueError`).
- **Ponto 4 (closure): corrigido so como erro claro, nao como semantica de Python.** Uma funcao aninhada que le uma variavel que a de
  fora so atribui depois da `def` (ou uma funcao aninhada `b` definida depois de `a` que a chama) da erro de compilacao com o nome,
  a funcao aninhada e a linha, em vez de ler um global (`None`). Dar a semantica certa pediria declarar antes todas as variaveis de uma
  funcao (hoisting de locais) ou recompilar a funcao aninhada, e isso mexe nos registos de cada funcao: fica como desvio documentado
  (`docs/zenpy_python_compat.md`). O erro tambem apanha um global com o mesmo nome que a de fora so declara depois (em Python seria
  a variavel local), por isso um script que o usava por engano deixa de compilar. Ver mais de 24 nomes distintos nesta situacao numa
  funcao: so os 24 primeiros sao vigiados.
- **Ponto 3: `m.novo = v` (atributo que o modulo nao tinha) fica no mapa do modulo, mas o codigo do modulo nao o ve como nome** (nao
  existe no seu espaco de globais); `getattr(m, 'x')` e `from m import *` leem o valor que o mapa guardou, que pode estar atrasado
  se o modulo mudou o global entretanto (`m.x` e `m.f()` leem sempre o valor actual). `m.x = v` num modulo nativo (`math.pi = 3`)
  continua a dar `cannot set field` (so os modulos `.py` ganharam o mapa de slots; as enumeracoes tambem sao mapas-modulo e ficam fechadas).
- **Ponto 1: uma chamada com argumentos por nome a um receptor sem tipo conhecido passa a ser resolvida em execucao** (antes, se so uma
  classe do ficheiro tinha o metodo, era resolvida na compilacao com essa classe). Perde-se o erro de compilacao para um nome de
  parametro errado nessas chamadas (agora e erro em execucao, com a mensagem de Python); as chamadas com receptor tipado (`self`,
  `x = Classe()`, anotacao) mantem a verificacao na compilacao. Verificado a falhar antes com a reproducao do enunciado
  (`[1, 2, 7, 50]` com a classe do script, `[1, 2, 1, 7]` sem ela).
- **Ponto 2: o limite continua a ser 250 registos por funcao** (os operandos tem 8 bits), nao se subiu. O erro tem agora a funcao, a
  linha onde comeca e «split the function or the literal». A causa real do caso do dungeon/icons era uma fuga de registos: cada tupla
  `(a, b)` deixava o registo do primeiro elemento ocupado, 2 registos por tupla numa lista de tuplas; corrigido (uma lista de 400 tuplas
  de tuplas compila). Os erros «Too many arguments» e «Too many local variables» continuam a nao nomear a funcao.
- Ainda nao testado fora do zenpy: o animator e os packs (nao se mexeu neles); os testes foram os desta pasta.

### Linhas desactualizadas fora do zenpy (nao editadas)

- `animator/docs/SCRIPTS.md` ~595: «`d[k]` of a missing key is `None`, not a `KeyError`.» (no animator corre em modo estrito: e `KeyError`;
  ja contradiz a linha 40 do mesmo ficheiro). ~593 «Differences that matter» deve juntar: `os.path`, `module.attr = v`, closure
  (erro claro), `except OSError`. ~597 «`xs.remove(i)` removes by index» nao foi tocado por esta tarefa.
- `kinetix2d-games/packs/_common/CHEATSHEET.md`, secao 5 «Traps hit»: l.55 («toon keywords bind the wrong param ... call toon by
  position»: corrigido, ja nao e preciso), l.56 («Nested def sees only variables assigned before the def»: continua verdade, mas agora
  e erro de compilacao e nao um `None`), l.57 («`module.attr = v` fails»: funciona), l.59 («No `os.path`»: existe `os.path.exists/isfile/
  isdir/join/basename/dirname/splitext`), l.60 («Too many registers needed at a wrong line»: nomeia a funcao e a linha onde comeca).
- `packs/*/PROGRESS.md` (lit-props ~131-133, dungeon ~251-261, topdown-hero ~72-76, icons ~65): descrevem estes desvios como em aberto.

## Onde ficou

Ramo `j17-desvios` (a partir do main, sem merge), enviado para `origin`.

| Ponto | Commit |
|-------|--------|
| 1 keywords no parametro errado | 089a203 |
| 2 «Too many registers» (funcao, linha, fuga das tuplas) | 0fd4b43 |
| 3 `module.attr = v` | 526c095 |
| 4 closure: erro claro (e dos lambdas em comprehensions, sem falsos positivos) | 4a4d99d |
| 5 `OSError` apanhado (FileNotFoundError/OSError nos ficheiros e no os) | b22eb71 |
| 6 `os.path` + `import os.path`, `from os.path import ...`, `path.splitext` | 897579a |
| 7 docs do zenpy | 13287e8 |

Testes novos: 101_kwargs_two_classes (+ mod101_helper), 102_tuple_registers, 103_module_attr_assign (+ mod103_helper), 104_closure_capture,
105_oserror_caught, 106_os_path, errors/too_many_registers, errors/nested_def_forward_local.

`run_tests.sh`: antes 126 (134 menos os 8 testes novos; nao se correu no inicio), depois **134/134**. Uma primeira corrida inteira, antes
de corrigir os lambdas dentro de comprehensions no ponto 4, deu 133/134 (65_python_semantics); depois da correcao, 134/134.
