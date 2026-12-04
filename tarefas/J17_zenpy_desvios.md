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
