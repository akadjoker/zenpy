# J62, lado da biblioteca (2026-12-24): registo

Nada compilado. Todos os ficheiros passaram `tools/check_syntax.sh` (Linux) depois da última edição; `os time file sys path json
math random` também para mingw, `os time file sys path` também para wasm (`methods` e `base` para mingw antes dos últimos
retoques). Os testes 300-315 correram só no python3: a saída esperada é a dele. **Nenhum correu no zen.**

| ponto | o que mudou | onde | commit |
|---|---|---|---|
| A4 | `set.add`, `list.insert`, `list.reverse` dão `None` | `invoke_set.inl`, `invoke_array.inl` | f3b2903 |
| A2 A7 A10 | `map`/`filter`/`zip`/`any`/`all`/`sum` andam pelo iterável em vez de o copiar; `map` com vários; `filter(None)`; `zip(it, it)`, `strict`; `dict(obj)` com `keys()` | `iter_steps.h` (`IterWalk`, `for_each_item`), `builtin_base.cpp` | afe0c92 |
| C, D | `id`, `vars`; `abs round int float divmod pow sum reversed hex` chamam os métodos do objeto; `sum` de floats compensado (3.12); mensagens de `len`, `getattr`, `isinstance`, `divmod`; `input` sem limite e com `EOFError` | `builtin_base.cpp` | afe0c92 |
| C | `for line in f`, `flush`, `closed`, `seek` que falha é `OSError`; a classe File saiu de `builtin_base` e `builtin_io` para um ficheiro | `builtin_file.cpp` | afe0c92 |
| A10 | `str(e)` e `e.args` sem `super().__init__` | `builtin_exceptions.cpp` (`exc_ctor`) | 132920f |
| C | métodos em falta de str, list, dict, set, int, float, range; `str.lower(s)`, `dict.fromkeys(..)`; `startswith`/`endswith` com tuplo, início e fim | `builtin_methods.cpp`, `invoke_*.inl` | 13c09e0, 9165c14 |
| C | `localtime gmtime mktime strftime asctime ctime`, relógios `_ns`, `struct_time` | `builtin_time.cpp` | 8668bcb |
| C | `sys.maxsize platform byteorder version version_info stdin` | `builtin_sys.cpp` | b50b36a |
| C | `nlargest`, `nsmallest`; `random.*` sobre `range` | `builtin_heapq.cpp`, `builtin_random.cpp` | ae94a94 |
| revisão | `os`: `makedirs rmdir unlink replace environ name sep`, `getenv` com omissão, erros com o texto do CPython; `os.path`: `split abspath normpath expanduser getsize`; `dirname("c.png")` é `""` em `os.path` (em `path` continua `"."`); `path.norm` escrevia fora dos buffers fixos | `builtin_os.cpp`, `builtin_path.cpp` | f3534c7 |
| revisão | `math.fsum prod dist` com qualquer iterável | `builtin_math.cpp` | 62fd932 |
| revisão | `json.dumps`: `ensure_ascii separators default`, `indent` texto, NaN; mensagens do CPython | `builtin_json.cpp` | 5dc0d46 |
| revisão | `"{0.x}".format` chega a propriedades e variáveis de classe | `format_spec.cpp` | 7f08606 |
| revisão | `struct`: `s ? l L` | `builtin_struct.cpp` | 83bc32e |
| docs | | `docs/zenpy_*.md` | 4dab37d |

`__copy__`/`__deepcopy__` de `re.Pattern` e `re.Match` já estavam no `builtin_re.cpp` do J60 (8553543): nada a fazer.

## Blocos em ficheiros da VM

- `invoke_chain.inl`: o `else` final tem a etiqueta `op_invoke_extra:`, que chama `zen_extra_method`.
- `invoke_set.inl` (`issubset` a `copy`, e `default`), `invoke_map.inl` (`update`, atributo em falta), `invoke_array.inl` (`index`
  com limites, `extend`, `default`), `invoke_string.inl` (`find startswith endswith count` fora do caso simples, `index rfind
  rindex`, `default`): `goto op_invoke_extra`.
- `native_keywords.cpp`: `getenv`, `makedirs`, `nlargest`, `nsmallest`, `str.expandtabs`.

## Mudanças de comportamento a ver

- `json.dumps` escreve `\uXXXX` fora do ASCII, como o CPython; antes escrevia UTF-8. `ensure_ascii=False` dá o de antes.
- `input()` no fim da entrada é `EOFError`; antes dava `None`.
- Apagados de `tests/errors/` (já não são erros): `abs_of_instance extend_range file_not_iterable filter_none getenv_default
  list_index_start startswith_tuple sum_of_objects`. Alterados: `isinstance_bad`, `tests/96` e `tests/106`.

## Por provar

- A2 depende de `VM::collect_from_script` (77d5170): sem ele, `collect()` dentro de `map` ainda liberta a lista.
- `exc_ctor` reconhece que os argumentos estão na pilha da fibra e lê `args[-1]`: só a execução o prova.
- `goto op_invoke_extra` para dentro do `else` de `execute()`: pode mexer no tempo do ciclo; medir.
- `set.issubset`, `union`, `copy`... e `str.index`/`rfind` saíram do `execute()` para uma procura por nome: mais lentos por
  chamada; medir se um jogo os usa num ciclo.
- `set.pop` e `popitem` em ciclo (O(1) por leitura do código, não medido).
- `localtime`/`mktime` com hora de verão e no Windows.
- **Bisect**: 77d5170, bb62e33, 9b5b013, 83bc32e e 4dab37d não compilam sozinhos. O 77d5170 levou uma linha minha do
  `builtin_base.cpp` que usa `zen_has_extra_method`, declarada só em 9165c14. Usar `git bisect skip` neles.

## Falta, em ficheiros da VM (não toquei)

1. `d1 | d2` e `d1 |= d2`: em `bitwise_slow` (`vm_dispatch.cpp`), antes do teste `is_bit_operand`:

```cpp
        if (kind == 0 && is_map(b) && is_map(c) && !as_map(b)->is_module && !as_map(c)->is_module)
        {
            gc_pause(gc);
            ObjMap *m = in_place ? as_map(b) : new_map(gc);
            for (ObjMap *from : {as_map(b), as_map(c)})
                for (int32_t i = 0; from != m && i < from->capacity; i++)
                    if (from->nodes[i].hash != 0xFFFFFFFFu)
                        map_set(gc, m, from->nodes[i].key, from->nodes[i].value);
            gc_resume(gc);
            *out = val_obj((Obj *)m);
            return true;
        }
```

2. Os métodos novos como valor (`f = s.casefold`, `map(str.strip, xs)`, `key=str.lower`): em `VM::builtin_method_value`, para o nome
   que as tabelas não têm, aceitar `zen_has_extra_method(receiver, name->chars)`; para um nativo chamado `str`, `list`, `dict`
   ou `set`, consultar também `str_method`, `arr_method`, `map_method`, `set_method`; `sel < 0` passa 0 a `invoke_wrapper`. O erro
   "is not supported" de OP_GETFIELD (`vm_execute.inl`) tem de vir depois. Até lá `hasattr(5, "bit_length")` é `True` e
   `getattr(5, "bit_length")` falha.
3. `FileExistsError`, `IsADirectoryError`, `NotADirectoryError`: precisam de um `EXC_` em `vm.h`; hoje são `OSError`.
4. As dicas "read its lines with f.readlines()" em `vm_dispatch.cpp` já não são alcançadas.
5. `for` sobre um `Uint8Array` (o resultado de `struct.pack`) não existe.

## Não feito

- `frozenset`, `time.strptime`, `os.walk`, largura `*` em `%`, `heapq.merge`.
- `File.readlines()` continua a tirar o `"\n"` (documentado, diferente do CPython sem aviso): decidir.
- Não revistos: `http`, `net`, `xml`, `image`, `numpy`, `subprocess`.

## Amanhã

```
tools/build.sh
for t in tests/3[01][0-9]_*.py; do
  python3 $t > /tmp/py.txt; tools/run_capped.sh build-release/bin/zen $t > /tmp/zen.txt; cmp /tmp/py.txt /tmp/zen.txt && echo "ok $t"
done
tests/manual/natural2/run.sh build-release/bin/zen
```

Depois `tests/errors`, `tests/diff`, os testes 27, 28, 29, 96, 105, 106, 164, 214, 219 e o portão de velocidade.
