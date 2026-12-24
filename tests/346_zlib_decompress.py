# J61: zlib.decompress: stored, fixed and dynamic blocks, zlib, gzip and raw data, and damaged data. Runs the same under python3.
import base64
import sys
import zlib

CPYTHON = hasattr(sys, "getrefcount")  # its bytes are another type; in zenpy they are a str

fixed = base64.b64decode("eNrLSM3JyVfIQCcBaAMIsQ==")
stored = base64.b64decode("eAEBCQD2/2FiY2FiY2FiYxE9A3M=")
dynamic = base64.b64decode(
    "eNp91Ul23DAMBNB9TsEjEAAn5DYim/SQjjux40ynT7zrEgQttagHgfwAr08vM8TP4cfjDN/fn8aX0F9vv17Cuv0OMTy/f/32Fm4/5+v/j+v290+43B7e"
    "Pl0/QnQcojnXfY5kH+TjYO193Ae57IPiVKRS6n1SdJ9M/r9Ck5n3yXyclJgz1Cx5nyzHyZRVoc/a9sl6nMyzdzhapX2y+UcLfdZ9UI+DOlShJFsGDp5B"
    "OUOfYiCQQ2jqXHC4yVAgPrGAV2owkOcolT6gbjUcyJNUt7mg3WZAkGOJusSIM2Oi5QQwtEvJZB1OzLMPvFzDghxQXLlUaDdZGI4p7roiHHO2KyKejB30"
    "WwwNdlRJTtrxeg0NdljJVvsF+lVDgx1Wsma/wDmbged0siugXTY02FGVessVyoqhwQ6rTNsivF5Dg70t1agorkZDg9vJhsNFZWk4rErWxVC32QfEYVXG"
    "iIKPj4k6qmqixTi8ZvDl5MXD6WVDQxxVTbRsUDcZGuKwan1b2G42NMRhpSnmDa/X0JBy8ppAv83QEIfVlssgqKuGhjistlkHcjaDL46qXocuXJJ3NP4B"
    "g+IWFA==")
gzip = base64.b64decode(  # with an extra field, a name, a comment and a header check
    "H4sIHgAAAAACAwMAeHl6ZmlsZS50eHQAYSBjb21tZW50ABDVfdVJdtwwDATQfU7BIxAAJ+Q2Ipv0kI47seNMp0+86xIELbWoB4H8AK9PLzPEz+HH4wzf"
    "35/Gl9Bfb79ewrr9DjE8v3/99hZuP+fr/4/r9vdPuNwe3j5dP0J0HKI5132OZB/k42DtfdwHueyD4lSkUup9UnSfTP6/QpOZ98l8nJSYM9QseZ8sx8mU"
    "VaHP2vbJepzMs3c4WqV9svlHC33WfVCPgzpUoSRbBg6eQTlDn2IgkENo6lxwuMlQID6xgFdqMJDnKJU+oG41HMiTVLe5oN1mQJBjibrEiDNjouUEMLRL"
    "yWQdTsyzD7xcw4IcUFy5VGg3WRiOKe66Ihxztisinowd9FsMDXZUSU7a8XoNDXZYyVb7BfpVQ4MdVrJmv8A5m4HndLIroF02NNhRlXrLFcqKocEOq0zb"
    "IrxeQ4O9LdWoKK5GQ4PbyYbDRWVpOKxK1sVQt9kHxGFVxoiCj4+JOqpqosU4vGbw5eTFw+llQ0McVU20bFA3GRrisGp9W9huNjTEYaUp5g2v19CQcvKa"
    "QL/N0BCH1ZbLIKirhoY4rLZZB3I2gy+Oql6HLlySdzT+AdPti/c9CQAA")

lines = ["line %d: the quick brown fox %x jumps over %d lazy dogs" % (i, i * i * 7919, i * 13 % 97) for i in range(40)]
text = "\n".join(lines).encode() if CPYTHON else "\n".join(lines)


def message(f):
    try:
        f()
    except zlib.error as e:
        return "zlib.error: " + str(e)
    except (TypeError, ValueError) as e:
        return type(e).__name__ + ": " + str(e)
    return "no error"


assert len(zlib.decompress(fixed)) == 23 and zlib.crc32(zlib.decompress(fixed)) == 2369606115
assert len(zlib.decompress(stored)) == 9 and zlib.crc32(zlib.decompress(stored)) == 1177372696
assert zlib.decompress(dynamic) == text
assert zlib.decompress(gzip, 31) == text and zlib.decompress(gzip, wbits=47) == text and zlib.decompress(dynamic, 47) == text
assert zlib.decompress(dynamic[2:], -15) == text and zlib.decompress(dynamic, 0) == text
assert zlib.decompress(dynamic + dynamic) == text  # what follows is not looked at

print(message(lambda: zlib.decompress(gzip)))
print(message(lambda: zlib.decompress(dynamic, 31)))
print(message(lambda: zlib.decompress(dynamic[:0])))
print(message(lambda: zlib.decompress(dynamic, bufsize=-1)))
print(message(lambda: zlib.decompress(5)))

# cut anywhere, it says that the end is missing
for data, wbits in ((fixed, 15), (stored, 15), (dynamic, 15), (gzip, 31)):
    for n in range(len(data)):
        assert message(lambda: zlib.decompress(data[:n], wbits)) == "zlib.error: Error -5 while decompressing data: incomplete or truncated stream", n


# with one byte changed it is refused
every_byte = base64.b64decode(
    "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8gISIjJCUmJygpKissLS4vMDEyMzQ1Njc4OTo7PD0+P0BBQkNERUZHSElKS0xNTk9QUVJTVFVW"
    "V1hZWltcXV5fYGFiY2RlZmdoaWprbG1ub3BxcnN0dXZ3eHl6e3x9fn+AgYKDhIWGh4iJiouMjY6PkJGSk5SVlpeYmZqbnJ2en6ChoqOkpaanqKmqq6yt"
    "rq+wsbKztLW2t7i5uru8vb6/wMHCw8TFxsfIycrLzM3Oz9DR0tPU1dbX2Nna29zd3t/g4eLj5OXm5+jp6uvs7e7v8PHy8/T19vf4+fr7/P3+/w==")
assert len(every_byte) == 256
refused = 0
for data in (fixed, stored, dynamic):
    for i in range(len(data)):
        for value in (0, 1, 127, 128, 255):
            other = every_byte[value:value + 1]
            if data[i:i + 1] != other and message(lambda: zlib.decompress(data[:i] + other + data[i + 1:])) != "no error":
                refused += 1
print("refused", refused)
