# J60: módulos `deque`, `copy`, `base64`, `hashlib`, `zlib` em C++ — log

Estado: @ESTADO@ **Nada ligado, nenhum ficheiro existente mudado, nada em commit.**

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

@RESULTADOS@
