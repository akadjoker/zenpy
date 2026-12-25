# J65: proposta para `bytes` e `b"..."` (só proposta, nada escrito)

## Hoje

Um `str` da zenpy é uma sequência de bytes UTF-8, por isso serve de `bytes`: `open(p, "rb").read()`, `s.encode()`, `b64decode`,
`digest()` e `struct.pack` dão um `str`. O literal `b"..."` é um erro de sintaxe, e o nome `bytes` não existe. Com o literal o script para
logo; o que preocupa é o que fica errado em silêncio: `data[0]` dá `"\x89"` em vez de `137`, `for b in data` dá strings, `data == "abc"` é
`True` e `print(data)` escreve os bytes em bruto.

## Desenho mais pequeno

1. **Um tipo de objeto novo, `OBJ_BYTES`, com a mesma forma de `ObjString`** (cabeçalho, comprimento, bytes). Não um bit num `str`: com
   um bit, cada caminho que hoje pergunta `is_string` passava a ter de olhar para ele; com um tipo, `is_string` dá falso e o caminho
   rápido fica como está. Nunca entra na tabela de strings únicas (essa compara só texto).
2. **Compilador**: `b"..."` e `rb"..."` dão uma constante deste tipo; só ASCII e `\x..` lá dentro. O `.zbc` ganha uma etiqueta de constante
   (nova versão menor).
3. **VM, só nos ramos de falha** (os mesmos sítios onde hoje sai "unsupported operand"): `b[i]` dá `int`, `b[i:j]`, `+`, `* n`, `==`, `<`, `in`
   (int ou bytes), `for`, `len`, `hash` (chave de dicionário), `repr` (`b'\x89PNG'`). `b"a" == "a"` é `False`; `b"a" + "a"` é `TypeError`.
4. **Métodos**: `decode`, `hex`, `find`, `index`, `count`, `split`, `join`, `replace`, `strip`, `startswith`, `endswith`: as funções de `str` já
   trabalham em bytes, pelo que basta uma entrada que troca o tipo dos argumentos e do resultado. `bytes(n)`, `bytes(lista)`,
   `bytes(s, "utf-8")`, `bytes.fromhex`, `int.from_bytes`, `n.to_bytes`. `bytearray` e `memoryview` ficam de fora: um `bytearray` pequeno
   faz-se com uma lista de ints e `bytes(lista)`.
5. **Módulos**: `open(.., "rb"/"wb"/"ab")`, `str.encode`, `struct`, `base64`, `binascii`, `hashlib`, `hmac`, `zlib`, `subprocess` (sem `text=True`),
   `socket`, `pickle` e `Path.read_bytes/write_bytes` aceitam e devolvem `bytes`. É onde está quase todo o trabalho.

## Custo (estimativa, não medido)

| Parte | Bytes |
|---|---|
| Tipo, recolha, constante, `.zbc` | 2 KB |
| Operações nos ramos de falha | 4 KB |
| Tabela de métodos sobre as funções de `str` | 3 KB |
| Módulos (verificar e devolver o tipo) | 4 a 6 KB |
| **Total** | **13 a 15 KB, +1,2 a +1,4 % do 09a5547** |

Velocidade: nada nos programas que não usam `bytes`. A exceção a medir é o `for`, que ganha um tipo na escolha do iterador (uma vez por ciclo,
não por volta). Memória: igual a um `str` do mesmo tamanho.

## O que muda nos scripts que já existem

- `open(p, "rb").read()` deixa de ser `str`. Quem o usa como texto (`data.split("\n")`, `data + "x"`, `json.loads` continua a aceitar) recebe um
  `TypeError`, como no CPython. Um script que corre no CPython não nota.
- `s.encode()` deixa de se poder juntar a um `str`. `len()` fica igual.
- `s.decode()` num `str` deixa de existir no CPython; aqui pode continuar a dar o próprio texto.
- Código C++ de um host que recebe `str` de um ficheiro binário tem de aceitar os dois: `is_text_or_bytes(v)` na API, com o mesmo acesso
  a dados e comprimento.

## Transição

Num só passo e numa versão menor nova: um meio-termo (`b"..."` novo com `"rb"` a dar `str`) dá comparações sempre falsas, em silêncio.
Antes de juntar, correr os scripts guardados à procura de `"rb"`, `.encode(` e `struct`: em `tests/` são 48 ficheiros que tocam nisto.

## Ordem

1. Tipo, constante, operações e `repr`; 2. métodos; 3. `open`, `encode`, `struct`, `base64`, `hashlib`; 4. o resto dos módulos. Só entra em `main`
depois do 3. Recomendo fazê-lo: é a maior diferença que ainda dá resultados errados sem erro.
