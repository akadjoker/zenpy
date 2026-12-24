# J60: módulos `deque`, `copy`, `base64`, `hashlib`, `zlib` em C++ — log

Estado: escrito e revisto; **nunca foi ligado a um binário nem corrido em zen**. Na noite de 24-12 não houve builds. **Nada ligado, nenhum ficheiro existente mudado, nada em commit.**

| Ficheiro | O que é |
|---|---|
| `libzen/modules_new/builtin_deque.cpp` | `zen_lib_deque`, o módulo escondido `_collections` |
| `libzen/modules_new/builtin_copy.cpp` | `zen_lib_copy`, para o lugar de `libzen/stdlib/copy.py` |
| `libzen/modules_new/builtin_base64.cpp` | `zen_lib_base64` |
| `libzen/modules_new/builtin_hashlib.cpp` | `zen_lib_hashlib` |
| `libzen/modules_new/builtin_zlib.cpp` | `zen_lib_zlib`, só `crc32` e `adler32` |
| `libzen/modules_new/native_args.h` | o que os cinco partilham: argumentos por nome, `str` ou `Uint8Array`, raízes para o coletor |
| `libzen/modules_new/modules_host.cpp` | anfitrião de teste, para apagar na integração |
| `docs/zenpy_{deque,copy,base64,hashlib,zlib}.md` | referência (a de `copy` foi reescrita) |
| `tests/manual/modapps/app_archive_index.py`, `app_undo_history.py` | as apps |
| `tests/manual/modapps/edge_{deque,copy_hooks,copy_deque_gc,base64,hashlib}.py` | casos de fronteira |
| `tests/manual/modapps/edge_{deque,copy,base64,hashlib}_random.py` | comparação aleatória: `[semente] [quantas] [passos]` |

## Decisões

- **Os resultados são `str`, não `Uint8Array`** (`digest`, `b64decode`, `b64encode`). Visto no binário de 09a5547: uma
  `str` guarda qualquer byte, e `len`, `==`, `<`, `in`, chave de dict, e ler e escrever ficheiros em modo binário tratam
  bem os zeros e os bytes acima de 127. É também o que `open(p, "rb").read()` dá. À entrada servem os dois.
- **`deque` e `collections.py`**: a classe está no módulo nativo `_collections` (como no CPython), e o `collections.py`
  ganha a linha `from _collections import deque`. Assim `from collections import deque` e `class X(deque)` não mudam.
- O anel do `deque` é uma `ObjArray` num campo escondido da instância: o coletor vê os valores sem código novo e com a
  barreira normal. Os índices ficam num bloco com `dtor`.
- `copy`: percurso com pilha própria (nada de recursão em C++). `memo` é um dict com o endereço como chave. Instâncias
  feitas com `new_instance`, sem `__init__`. Tudo o que está a meio está enraizado, porque um `collect()` no script corre
  mesmo com o GC em pausa.
- `base64`: `ValueError` onde o CPython dá `binascii.Error`, que é subclasse dela. Mensagens iguais.
- Raízes por `NativeRoots`: `call_native_from_cpp` (operadores, `for`, `in`, `d[i]`) não larga as raízes de `vm->root()`.

## Origem

- `md5`, `sha256`: porte do nosso `zenvm/libzen/src/builtin_crypto.cpp` e `zenjs/runtime/src/builtin_crypto.cpp`.
- `sha1`, `sha512`: nenhum dos nossos os tem. Escritos a partir do FIPS 180-4, com os vetores oficiais nos testes.
- `base64`: o codificador vem do `zenjs/runtime/src/builtin_crypto.cpp` (igual ao do zenvm). Os descodificadores de lá
  tratam a entrada errada de outra maneira, por isso o daqui segue as regras do CPython 3.12.
- `deque` e `copy`: comportamento do `Modules/_collectionsmodule.c` e do `Lib/copy.py`.

## Falta

- `zlib.compress` e `decompress`: decisão do dono sobre uma biblioteca de terceiros. Não escritos.
- `hashlib`: `sha224`, `sha384`, `sha3`, `blake2`, `pbkdf2_hmac`, `file_digest`. `base64`: `b32hex*`, `a85`, `b85`,
  `standard_*`, `encodebytes`. `copy`: `replace` e a tabela do `copyreg`.

## Diferenças para o CPython que ficam

- `del d[i]`: a VM não chama `__delitem__`. O método está escrito e passa a servir quando a VM o chamar.
- `d += it` faz um `deque` novo: a VM só chama `__add__`.
- `copy.deepcopy` sem limite de profundidade; conjunto num ciclo com o seu objeto dá um só conjunto (o CPython faz dois).
- Sem `id()`, um `__deepcopy__` não pode registar a cópia a meio no `memo`. Um futuro `id()` tem de dar o endereço do
  objeto, para `memo[id(self)]` funcionar.

## O que foi mesmo corrido e visto

- **Sintaxe**: `tools/check_syntax.sh` nos cinco `.cpp`, com os cabeçalhos da `libzen` de hoje: `ok` nos cinco. O
  `builtin_deque.cpp` foi verificado outra vez depois da última correção. É só a frente do compilador: não gera código.
- **python3 3.12.3** correu os programas de teste, sem falhas: serve para saber que os programas estão certos e o que
  devem imprimir. **Não diz nada sobre os módulos.**
- **Sondas no binário de teste do `re`** (commit 09a5547, sem estes módulos): uma `str` aguenta qualquer byte em `len`,
  `==`, `<`, `in`, chave de dict e ficheiros binários. Foi o que decidiu o tipo dos resultados.
- **Revisão por leitura** dos seis ficheiros: raízes, barreiras, caminhos de erro. O coletor para tudo e não tem
  gerações, por isso as escritas diretas entre coletas estão certas. O `new_instance` de hoje marca `obj_owns` nas
  classes com `dtor`. Dois erros achados e corrigidos, ambos no `deque`:
  - `d.extend(d)` numa subclasse dava `RuntimeError`; agora junta primeiro o que o `__iter__` dela dá, como o CPython.
  - `__reduce__` inventava um campo a `None` quando a classe ganhava campos depois de o objeto ser feito.

O pedido de compilação feito às 20:03 ficou na fila até ao corte das 20:26 e nunca correu.

## O que falta correr (amanhã)

Nada disto foi feito: a ligação, qualquer execução em zen, a comparação com o CPython, os vetores oficiais dos hashes
(estão no `edge_hashlib.py`), o `collect()` dentro dos hooks, ASAN/UBSAN, mingw e emcc, MSVC, tempos e tamanhos.

Primeiro a integração (abaixo). Depois, na raiz do projeto, por esta ordem:

```bash
tools/build.sh zen      # o CMakeLists.txt mudou, o ninja volta a correr o cmake sozinho
R=$PWD; Z=$R/build-release/bin/zen; T=$PWD/tests/manual/modapps
W=$(mktemp -d); cp libzen/stdlib/*.py $T/*.py $W; cd $W

# 1. o que pode rebentar: collect() nos hooks do deepcopy e durante o `for` de um deque
# 2. os casos de fronteira, com os vetores oficiais; 3. as duas apps; 4. a edge_copy.py antiga
for f in edge_copy_deque_gc edge_deque edge_copy_hooks edge_base64 edge_hashlib app_archive_index app_undo_history edge_copy; do
  python3 -B $T/$f.py > py.txt 2>&1; MEM=1G SECS=30 $R/tools/run_capped.sh $Z $f.py > zen.txt 2>&1
  cmp -s py.txt zen.txt && echo "SAME $f" || { echo "DIFF $f"; diff py.txt zen.txt | head; }
done
```

Quando isso estiver igual, a comparação aleatória (igual ao de cima, com estes nomes; os argumentos são a primeira
semente e quantas): `edge_deque_random.py 1 20`, `edge_copy_random.py 1 20`, `edge_base64_random.py 1 20`,
`edge_hashlib_random.py 1 20`. Conta com `random.Random(semente)` a dar em zen os números do CPython; se não der, a
diferença aparece logo na primeira linha.

ASAN/UBSAN: a build Debug do projeto já os liga (`ZEN_SANITIZE`); correr nela os mesmos oito programas.

## Integração

1. Mover os cinco `builtin_*.cpp` e o `native_args.h` de `libzen/modules_new/` para `libzen/src/`. Apagar
   `modules_host.cpp`.
2. `libzen/CMakeLists.txt`, linha 43: juntar `deque copy base64 hashlib zlib` a `ZEN_OPTIONAL_MODULES`. Dá
   `ZEN_MODULE_X` e `ZEN_NO_MODULE_X` a cada um.
3. `libzen/include/zen/module.h`: `extern const NativeLib zen_lib_deque, zen_lib_copy, zen_lib_base64, zen_lib_hashlib,
   zen_lib_zlib;`
4. `cli/main.cpp`: para cada um `#ifndef ZEN_NO_MODULE_X` / `vm.register_lib(&zen_lib_x);` / `#endif`.
5. Apagar `libzen/stdlib/copy.py`. Enquanto existir ao lado de um script, pode ganhar ao módulo nativo (não verificado).
6. `libzen/stdlib/collections.py`: `from _collections import deque` no topo, e tirar "No deque here" do comentário.
   Sem o módulo `deque` na build, o `import collections` falha: ou se exige, ou se põe em `try/except ImportError`.
7. `docs/README.md`: linhas para `deque`, `base64`, `hashlib`, `zlib`. `docs/zenpy_collections.md`: tirar que não há `deque`, se lá estiver.
8. `VM::MAX_LIBS` é 32: a CLI chega a 22 com estes e o `re`.

## Coisas da VM a tratar à parte (só lidas ou vistas em sondas, não mexidas)

- **`super().__init__(xs, maxlen=3)` sobre um `__init__` nativo perde os nomes sem avisar**: em `vm_execute.inl`, no
  ramo `is_native(mval)` da chamada por `super()`, o `call_native` não recebe `skw`. Visto por leitura. Com `deque`:
  `class H(deque): def __init__(self): super().__init__([], maxlen=3)` fica sem limite.
- `del d[i]` numa instância não chama `__delitem__`.
- `d += x` não procura `__iadd__`.
- `call_native_from_cpp` faz um `ct::Vector` por chamada: `for`, `in` e `d[i]` sobre classes nativas pagam um `malloc`.
- `builtin_re.cpp` reconhece os seus objetos só pelo `dtor`; um linker que junte funções iguais (ICF) pode confundi-los
  com os de outro módulo. Aqui vê-se também o nome da classe ou do campo.
- `re.Pattern` e `re.Match` não se copiam (`TypeError`), e no CPython sim: basta dar-lhes `__copy__` e `__deepcopy__`
  que devolvam o próprio.
