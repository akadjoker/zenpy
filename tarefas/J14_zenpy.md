# J14 fase 2, parte Z (zenpy): casos 006, 008, 011, 029

Ramo `j14-zenpy-estrito`, a partir do `main`. Tarefa: `tarefas/J14_fase2_mcp_sem_bugs.md` do animator, parte Z.

## Feito

Números do `./run_tests.sh`: antes 119 passam, 0 falham (119); depois 126 passam, 0 falham (126). O mesmo com
`--bytecode`: 126/126. O `test_embedding` passou de 296 para 300 verificações no fim (a subida inclui as do
`set_strict` e do `time.sleep`).

- **Z1 (caso 006), `vm.set_strict(true)`.** Chamada própria que liga o `NameError` de um global nunca definido, o
  `KeyError` de `d[k]` e o `TypeError` de `1 + 'a'`, sem tirar nome nenhum (`open`, `io`, `os` ficam). O
  `set_sandbox(true)` continua a ligá-los (`vm.strict()` é verdadeiro com qualquer um). Vale para os scripts compilados
  depois da chamada.
  - `1 + 'a'`, `'a' + 1`, `s + 1` e um objecto sem `__add__` mais uma string são `TypeError` **só no modo estrito**
    (fora dele continua a concatenar, de propósito: scripts antigos com `"n=" + 5` não partem). Mensagens como a do
    Python: `unsupported operand type(s) for +: 'int' and 'str'` e `can only concatenate str (not "int") to str`.
  - O `ValueError` do desempacotar (`a, b = [1, 2, 3]`) já era **sempre** erro desde o `OP_UNPACK`
    (commit `17f5567`); o `docs/zenpy_sandbox.md` dizia que só com o sandbox. Corrigi a documentação; não há nada
    para ligar. O native `__unpack_check__` ficou sem uso (não o apaguei: tira um slot de globais).
  - `dir(obj)` implementado (builtin novo, no fim da tabela, para não mexer nos slots): módulos, classes e instâncias,
    lista ordenada. Em modo estrito um nome que não existe dá `NameError: name 'x' is not defined`; fora dele
    `dir(1)` deixou de ser `'NoneType' object is not callable` e é `TypeError: dir() supports modules, classes and instances, not 'int'`.
  - Documentado em `docs/zenpy_sandbox.md` (secção nova «Strict mode»), `docs/zenpy_base.md` e `CHANGELOG.md`.
  - Testes: `tests/cpp/test_embedding.cpp` (`test_strict_mode`, 16 verificações) e `tests/98_dir.py`.
- **Z2 (caso 008), json e erro de módulo.** `json.loads(text)` e `json.dumps(value, indent=None)` como o Python:
  `", "` e `": "` numa linha, `indent=N` com N espaços (0..64; 0 só põe cada item numa linha), floats com o
  menor número de dígitos que volta igual e `.0` nos inteiros. `parse` e `stringify` ficam como estavam. Um
  argumento por nome que não existe (`sort_keys=...`) é `TypeError` que o nomeia, não é ignorado.
  O `AttributeError` de um módulo diz o que o módulo tem, para todos os módulos, em leitura e em chamada:
  `module 'json' has no attribute 'dumpz'; it has: parse, stringify, loads, dumps`. Para isso o buffer do texto
  de erro passou de 512 para 1024 (o do `math` tem ~700 caracteres). Testes: `tests/96_json_dumps_loads.py`,
  `tests/97_module_attribute_error.py`. Docs: `docs/zenpy_json.md`.
- **Z3 (caso 011), `with`: implementado, não é só o erro de compilação.** `with a as x, b as y:` sobre o código do
  `try`/`finally` (sem opcode novo, o formato do bytecode não muda): `__enter__` à entrada e `__exit__` à saída,
  seja por fim do bloco, `return`, `break`, `continue` ou excepção. Os ficheiros do `open()` e do `io.File` têm
  `__enter__`/`__exit__` (fecham). `with` passou a palavra reservada. O `finally_dispatch` foi tirado do
  `try_statement` para os dois o partilharem. Testes: `tests/100_with.py`, `tests/errors/with_no_enter.py`,
  `tests/errors/with_tuple_target.py`.
  - O primeiro parâmetro de um método é o receptor com qualquer nome (`def __init__(s)`, `this`, `cls`), também
    com anotação (`this: 'B'`) e nos argumentos por nome (`obj.add(n=1, step=2)`). Teste: `tests/99_receiver_name.py`.
- **Z4 (caso 029), `time.sleep` e o `request_stop`.** Dorme em fatias de 10 ms e olha para o pedido entre elas
  (`VM::poll_stop()`, novo, para qualquer native que espere). Um `time.sleep(5)` acaba ~10 ms depois do
  `request_stop()` com `RuntimeError: execution stopped by the host`. Teste: `test_sleep_stop` no
  `test_embedding.cpp` (falha sem a correcção: o sleep corria os 5 s).

Antes/depois de cada teste novo: sem a correcção, os `tests/96..100` e os dois de `tests/errors/with_*` saem com
erro (verificado com o `libzen` do `main`); o `test_embedding` nem compila sem `set_strict`, e o teste do sleep
falha sozinho com o `builtin_time.cpp` antigo (298 passam, 2 falham).

Com `./run_tests.sh --stress-gc` (GC em cada alocação): 125 passam; o `92_in_instance_gc.py` (já existia, não
toca no código novo) leva mais de 6 minutos nesse modo e matei-o, por isso conta como falha dessa corrida só por
tempo. Depois repus a build normal (126/126).

A comparação com o CPython (`tools/diff_cpython.py --zen bin/zen`) dá o mesmo antes e depois do Z3:
590 iguais, 44 diferentes (as que já havia).

## Falhas encontradas

1. **`1 + 'a'` só é `TypeError` no modo estrito**, não sempre. Fora dele concatena como antes (decisão de
   compatibilidade; o animator tem de chamar `vm.set_strict(true)` para o ter).
2. **O animator não foi tocado**: a chamada `vm.set_strict(true)` e a subida do submódulo ficam para a revisão.
3. **Mudança de comportamento do receptor.** Um método escrito à moda antiga do Zen, sem receptor
   (`def area(w, h)` dentro de uma classe, que queria dizer `self, w, h`), agora toma `w` como o objecto. Só achei um
   caso no repositório (`tests/diff/07_classes.py` com `@classmethod def named(cls)`, que dá o mesmo resultado que
   antes). Está no `CHANGELOG.md` e no `docs/zenpy_python_compat.md`. O receptor não aceita valor por omissão
   (erro de compilação).
4. **`with` incompleto em três coisas:** (a) o `__exit__` recebe sempre `None, None, None`, a excepção não lhe é
   passada; (b) o que o `__exit__` devolve não suprime a excepção; (c) o nome depois de `as` tem de ser um nome
   simples (tuplo, atributo ou índice dão erro de compilação na linha certa com «'with ... as' takes a plain name»).
   Também: `with` é palavra reservada, uma variável chamada `with` deixa de compilar.
5. **O `with` à entrada de um ficheiro que não existe** continua a dar o erro do `open`, e um objecto sem
   `__enter__` dá `'N' has no method '__enter__'` (não a frase do Python sobre o context manager).
6. **`dir` só para módulos, classes e instâncias.** `dir("s")`, `dir([])`, `dir({})`, `dir(1)` são `TypeError`: os
   métodos dos tipos embutidos não estão numa tabela que se possa listar (despacham por nome em `invoke_*.inl`).
   Numa instância saem os campos da classe (e dos pais), as propriedades nativas e os métodos.
7. **`json.dumps` não tem** `sort_keys`, `separators`, `ensure_ascii`, `default`, `cls` nem `indent` em string, e o
   texto fora do ASCII sai em UTF-8, não `\uXXXX`. Também não há `json.load`/`json.dump` (ficheiros). O segundo
   argumento por posição é lido como `indent` (no Python seria `skipkeys`).
8. **A lista do `AttributeError` de um módulo corta-se com `...`** passados ~900 caracteres (o `math` cabe inteiro;
   um módulo maior ficaria cortado).
9. **O modo estrito não vê** `for a, b in ...` com o número errado de alvos (já não via com o sandbox), nem
   comparações como `1 < 'a'`. Só liga o que a tarefa pedia.
10. **Só o `time.sleep` olha para o `request_stop()`** entre os natives que esperam. `net`, `http` e `subprocess`
    não: um anfitrião que corre scripts não confiáveis não os regista (está dito em `docs/zenpy_sandbox.md`).
11. **Fronteira com `std`:** o código novo da biblioteca não usa `std` (só `ct::String` que o `builtin_json.cpp` já
    usava). Os testes novos em `tests/cpp/test_embedding.cpp` usam `std::string`, `std::thread` e `std::chrono`,
    como o resto desse ficheiro, que é todo em `std`.
12. **Misturas de commits:** o texto do `with` no `docs/zenpy_python_compat.md` ficou no commit do receptor
    (`6a6695a`), porque o ficheiro é o mesmo; o código do `with` está todo no commit seguinte.

## Onde ficou

- Repositório: `/media/projectos/projects/cpp/zenpy`, ramo `j14-zenpy-estrito` (a partir do `main`, sem merge,
  publicado com `git push -u origin j14-zenpy-estrito`).
- Commits (um por item): Z1 `4afe233` e `8453ff7` (código e documentação), Z2 `1ecc26d`, Z3 `6a6695a` (receptor) e
  `667c167` (with), Z4 `0300641`; mais o que aparecer a seguir a este ficheiro (ver `git log`).
- Código: `libzen/src/vm_execute.inl` (strict), `libzen/src/compiler_statements.cpp` (`with_item`,
  `finally_dispatch`, receptor), `libzen/src/builtin_json.cpp`, `libzen/src/vm.cpp` (`module_missing_attr_text`,
  `set_strict`), `libzen/src/builtin_exceptions.cpp` (`poll_stop`), `libzen/src/builtin_time.cpp`,
  `libzen/src/builtin_base.cpp` (`dir`, `File.__enter__/__exit__`).
- Para o animator, na revisão: subir o submódulo, chamar `vm.set_strict(true)` depois de abrir as bibliotecas e antes
  de compilar o script, e correr os casos 006, 008, 011 e 029.
