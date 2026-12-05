# J24 (zenpy): bateria de testes, parte 2: objectos nativos, os scripts dos packs, fuzz e desempenho

Começa depois de a J23 estar revista e junta no `main`. Ramo `j24-bateria` a partir do `origin/main` nessa altura. Na pasta `/media/projectos/projects/cpp/zenpy`. Um
agente (Sonnet). O Claude revê e faz o merge. Ler a ronda 12 e a ronda 13 do `bugs.md` primeiro. As pastas de build à
parte da J23 (`build-stress/`, `build-asan/`) servem para esta tarefa.

## 1. Objectos nativos libertados pelo GC
Testes em `tests/`, cada um corrido normal, sob stress GC e com ASAN:
- ficheiros abertos sem `close`, `with open` com uma excepção a meio, ler e escrever num ficheiro já fechado;
- structs nativas (`struct`), Images (`image`), módulos com estado (`random` com semente, `json`, `os`);
- os mesmos objectos guardados em listas, dicts, closures e atributos de classes, e libertados numa ordem qualquer;
- milhares de iterações, para o GC correr muitas vezes.
Ver também o `tests/test_embedding`: um host que regista tipos nativos e os deixa ao GC.

## 2. Os scripts dos packs e dos exemplos como bateria
- `bin/zen --check` (só compilar) nos `.py` de `/media/projectos/projects/cpp/kinetix2d-games/packs/**` (hoje 696
  ficheiros) e de `/media/projectos/projects/cpp/iGUI-projects/animator/examples/scripts/`. Só ler: nunca escrever nada dentro de `kinetix2d-games/`.
- Um script `tools/check_corpus.sh` (ou `.py`) que faz isto e diz quantos compilam. Cada um que não compila e devia
  compilar (o CPython compila-o com `python3 -m py_compile`) é um achado.
- Os scripts que só usam Python normal (sem `anim`, sem módulos do host) correm também no `tools/diff_cpython.py`.

## 3. Fuzz do compilador com ASAN
O harness está em `tests/fuzz` (`ZEN_BUILD_FUZZ=ON`, libFuzzer). Usar como sementes os scripts de `tests/` e
`tests/diff/`, e um dicionário com as palavras do Python. Fazer pelo menos 30 minutos de fuzz, com o foco nos registos,
nos `try`/`with`/`except` aninhados e nas funções aninhadas. Cada crash minimizado (`-minimize_crash`) vai para a ronda
14 e fica em `tests/fuzz/crashes/`.

## 4. Desempenho com os scripts reais
O `benchmark_vs_python.py` com os scripts mais pesados dos packs: os que só usam Python normal, ou versões com o
`anim` tirado. Os números ficam guardados num ficheiro do git (por exemplo `bench/packs_baseline.md`), para se ver se
uma mudança piora.

## Achados
`bugs.md`, **«Round 14 — a bateria, parte 2»**, com o mesmo formato da ronda 13 (script mínimo, zen e CPython, onde
parece estar, GRAVE ou menor). Nada se corrige nesta tarefa.

## Regras
Iguais às da J23: não contornar nenhuma falha em silêncio, compilar só o que muda, `git add` só por nome, commits em
português sem acentos, push do ramo e sem merge. No fim: «Falhas encontradas» e «Onde ficou», com os números.

## Falhas encontradas

## Onde ficou
