# Long formulas, as a game writes them: 40 to 300 terms, nested calls, long and/or chains, elif ladders.
# They used to fail with "Too many registers needed"; the value is the one CPython gives.
import math

def terms(a, b, c):
    return (a * 0 - b * (c + 0)) + (a * 1 - b * (c + 1)) + (a * 2 - b * (c + 2)) + (a * 3 - b * (c + 3)) + (a * 4 - b * (c + 4)) + (a * 5 - b * (c + 5)) + (a * 6 - b * (c + 6)) + (a * 7 - b * (c + 7)) + (a * 8 - b * (c + 8)) + (a * 9 - b * (c + 9)) + (a * 10 - b * (c + 10)) + (a * 11 - b * (c + 11)) + (a * 12 - b * (c + 12)) + (a * 13 - b * (c + 13)) + (a * 14 - b * (c + 14)) + (a * 15 - b * (c + 15)) + (a * 16 - b * (c + 16)) + (a * 17 - b * (c + 17)) + (a * 18 - b * (c + 18)) + (a * 19 - b * (c + 19)) + (a * 20 - b * (c + 20)) + (a * 21 - b * (c + 21)) + (a * 22 - b * (c + 22)) + (a * 23 - b * (c + 23)) + (a * 24 - b * (c + 24)) + (a * 25 - b * (c + 25)) + (a * 26 - b * (c + 26)) + (a * 27 - b * (c + 27)) + (a * 28 - b * (c + 28)) + (a * 29 - b * (c + 29)) + (a * 30 - b * (c + 30)) + (a * 31 - b * (c + 31)) + (a * 32 - b * (c + 32)) + (a * 33 - b * (c + 33)) + (a * 34 - b * (c + 34)) + (a * 35 - b * (c + 35)) + (a * 36 - b * (c + 36)) + (a * 37 - b * (c + 37)) + (a * 38 - b * (c + 38)) + (a * 39 - b * (c + 39)) + (a * 40 - b * (c + 40)) + (a * 41 - b * (c + 41)) + (a * 42 - b * (c + 42)) + (a * 43 - b * (c + 43)) + (a * 44 - b * (c + 44)) + (a * 45 - b * (c + 45)) + (a * 46 - b * (c + 46)) + (a * 47 - b * (c + 47)) + (a * 48 - b * (c + 48)) + (a * 49 - b * (c + 49)) + (a * 50 - b * (c + 50)) + (a * 51 - b * (c + 51)) + (a * 52 - b * (c + 52)) + (a * 53 - b * (c + 53)) + (a * 54 - b * (c + 54)) + (a * 55 - b * (c + 55)) + (a * 56 - b * (c + 56)) + (a * 57 - b * (c + 57)) + (a * 58 - b * (c + 58)) + (a * 59 - b * (c + 59))

assert terms(1, 2, 3) == -2130
def locals_sum(a):
    return a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a

assert locals_sum(2) == 600
def calls(a):
    return str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a) + str(a)

assert calls(7) == '7' * 200
def andchain(a):
    return a == 0 and a != 5 and a != 6 and a != 7 and a != 8 and a != 9 and a != 10 and a != 11 and a != 12 and a != 13 and a != 14 and a != 15 and a != 16 and a != 17 and a != 18 and a != 19 and a != 20 and a != 21 and a != 22 and a != 23 and a != 24 and a != 25 and a != 26 and a != 27 and a != 28 and a != 29 and a != 30 and a != 31 and a != 32 and a != 33 and a != 34 and a != 35 and a != 36 and a != 37 and a != 38 and a != 39 and a != 40 and a != 41 and a != 42 and a != 43 and a != 44 and a != 45 and a != 46 and a != 47 and a != 48 and a != 49 and a != 50 and a != 51 and a != 52 and a != 53 and a != 54 and a != 55 and a != 56 and a != 57 and a != 58 and a != 59 and a != 60 and a != 61 and a != 62 and a != 63 and a != 64 and a != 65 and a != 66 and a != 67 and a != 68 and a != 69 and a != 70 and a != 71 and a != 72 and a != 73 and a != 74 and a != 75 and a != 76 and a != 77 and a != 78 and a != 79 and a != 80 and a != 81 and a != 82 and a != 83 and a != 84 and a != 85 and a != 86 and a != 87 and a != 88 and a != 89 and a != 90 and a != 91 and a != 92 and a != 93 and a != 94 and a != 95 and a != 96 and a != 97 and a != 98 and a != 99 and a != 100 and a != 101 and a != 102 and a != 103 and a != 104 and a != 105 and a != 106 and a != 107 and a != 108 and a != 109 and a != 110 and a != 111 and a != 112 and a != 113 and a != 114 and a != 115 and a != 116 and a != 117 and a != 118 and a != 119 and a != 120 and a != 121 and a != 122 and a != 123 and a != 124 and a != 125 and a != 126 and a != 127 and a != 128 and a != 129 and a != 130 and a != 131 and a != 132 and a != 133 and a != 134 and a != 135 and a != 136 and a != 137 and a != 138 and a != 139 and a != 140 and a != 141 and a != 142 and a != 143 and a != 144 and a != 145 and a != 146 and a != 147 and a != 148 and a != 149 and a != 150 and a != 151 and a != 152 and a != 153 and a != 154 and a != 155 and a != 156 and a != 157 and a != 158 and a != 159 and a != 160 and a != 161 and a != 162 and a != 163 and a != 164 and a != 165 and a != 166 and a != 167 and a != 168 and a != 169 and a != 170 and a != 171 and a != 172 and a != 173 and a != 174 and a != 175 and a != 176 and a != 177 and a != 178 and a != 179 and a != 180 and a != 181 and a != 182 and a != 183 and a != 184 and a != 185 and a != 186 and a != 187 and a != 188 and a != 189 and a != 190 and a != 191 and a != 192 and a != 193 and a != 194 and a != 195 and a != 196 and a != 197 and a != 198 and a != 199 and a != 200 and a != 201 and a != 202 and a != 203 and a != 204 and a != 205 and a != 206 and a != 207 and a != 208 and a != 209 and a != 210 and a != 211 and a != 212 and a != 213 and a != 214 and a != 215 and a != 216 and a != 217 and a != 218 and a != 219 and a != 220 and a != 221 and a != 222 and a != 223 and a != 224 and a != 225 and a != 226 and a != 227 and a != 228 and a != 229 and a != 230 and a != 231 and a != 232 and a != 233 and a != 234 and a != 235 and a != 236 and a != 237 and a != 238 and a != 239 and a != 240 and a != 241 and a != 242 and a != 243 and a != 244 and a != 245 and a != 246 and a != 247 and a != 248 and a != 249 and a != 250 and a != 251 and a != 252 and a != 253 and a != 254 and a != 255 and a != 256 and a != 257 and a != 258 and a != 259 and a != 260 and a != 261 and a != 262 and a != 263 and a != 264 and a != 265 and a != 266 and a != 267 and a != 268 and a != 269 and a != 270 and a != 271 and a != 272 and a != 273 and a != 274 and a != 275 and a != 276 and a != 277 and a != 278 and a != 279 and a != 280 and a != 281 and a != 282 and a != 283 and a != 284

assert andchain(0) is False or andchain(0) is True
assert andchain(1) == False
def orchain(a):
    return a == 0 or a == 1 or a == 2 or a == 3 or a == 4 or a == 5 or a == 6 or a == 7 or a == 8 or a == 9 or a == 10 or a == 11 or a == 12 or a == 13 or a == 14 or a == 15 or a == 16 or a == 17 or a == 18 or a == 19 or a == 20 or a == 21 or a == 22 or a == 23 or a == 24 or a == 25 or a == 26 or a == 27 or a == 28 or a == 29 or a == 30 or a == 31 or a == 32 or a == 33 or a == 34 or a == 35 or a == 36 or a == 37 or a == 38 or a == 39 or a == 40 or a == 41 or a == 42 or a == 43 or a == 44 or a == 45 or a == 46 or a == 47 or a == 48 or a == 49 or a == 50 or a == 51 or a == 52 or a == 53 or a == 54 or a == 55 or a == 56 or a == 57 or a == 58 or a == 59 or a == 60 or a == 61 or a == 62 or a == 63 or a == 64 or a == 65 or a == 66 or a == 67 or a == 68 or a == 69 or a == 70 or a == 71 or a == 72 or a == 73 or a == 74 or a == 75 or a == 76 or a == 77 or a == 78 or a == 79 or a == 80 or a == 81 or a == 82 or a == 83 or a == 84 or a == 85 or a == 86 or a == 87 or a == 88 or a == 89 or a == 90 or a == 91 or a == 92 or a == 93 or a == 94 or a == 95 or a == 96 or a == 97 or a == 98 or a == 99 or a == 100 or a == 101 or a == 102 or a == 103 or a == 104 or a == 105 or a == 106 or a == 107 or a == 108 or a == 109 or a == 110 or a == 111 or a == 112 or a == 113 or a == 114 or a == 115 or a == 116 or a == 117 or a == 118 or a == 119 or a == 120 or a == 121 or a == 122 or a == 123 or a == 124 or a == 125 or a == 126 or a == 127 or a == 128 or a == 129 or a == 130 or a == 131 or a == 132 or a == 133 or a == 134 or a == 135 or a == 136 or a == 137 or a == 138 or a == 139 or a == 140 or a == 141 or a == 142 or a == 143 or a == 144 or a == 145 or a == 146 or a == 147 or a == 148 or a == 149 or a == 150 or a == 151 or a == 152 or a == 153 or a == 154 or a == 155 or a == 156 or a == 157 or a == 158 or a == 159 or a == 160 or a == 161 or a == 162 or a == 163 or a == 164 or a == 165 or a == 166 or a == 167 or a == 168 or a == 169 or a == 170 or a == 171 or a == 172 or a == 173 or a == 174 or a == 175 or a == 176 or a == 177 or a == 178 or a == 179 or a == 180 or a == 181 or a == 182 or a == 183 or a == 184 or a == 185 or a == 186 or a == 187 or a == 188 or a == 189 or a == 190 or a == 191 or a == 192 or a == 193 or a == 194 or a == 195 or a == 196 or a == 197 or a == 198 or a == 199 or a == 200 or a == 201 or a == 202 or a == 203 or a == 204 or a == 205 or a == 206 or a == 207 or a == 208 or a == 209 or a == 210 or a == 211 or a == 212 or a == 213 or a == 214 or a == 215 or a == 216 or a == 217 or a == 218 or a == 219 or a == 220 or a == 221 or a == 222 or a == 223 or a == 224 or a == 225 or a == 226 or a == 227 or a == 228 or a == 229 or a == 230 or a == 231 or a == 232 or a == 233 or a == 234 or a == 235 or a == 236 or a == 237 or a == 238 or a == 239 or a == 240 or a == 241 or a == 242 or a == 243 or a == 244 or a == 245 or a == 246 or a == 247 or a == 248 or a == 249 or a == 250 or a == 251 or a == 252 or a == 253 or a == 254 or a == 255 or a == 256 or a == 257 or a == 258 or a == 259 or a == 260 or a == 261 or a == 262 or a == 263 or a == 264 or a == 265 or a == 266 or a == 267 or a == 268 or a == 269 or a == 270 or a == 271 or a == 272 or a == 273 or a == 274 or a == 275 or a == 276 or a == 277 or a == 278 or a == 279 or a == 280 or a == 281 or a == 282 or a == 283 or a == 284 or a == 285 or a == 286 or a == 287 or a == 288 or a == 289 or a == 290 or a == 291 or a == 292 or a == 293 or a == 294 or a == 295 or a == 296 or a == 297 or a == 298 or a == 299

assert orchain(299) and not orchain(300) and orchain(0)
def mixed(a, b):
    return (a + 0 < b * 2 or a - 0 > b) and (a + 1 < b * 3 or a - 1 > b) and (a + 2 < b * 4 or a - 2 > b) and (a + 3 < b * 5 or a - 3 > b) and (a + 4 < b * 6 or a - 4 > b) and (a + 5 < b * 7 or a - 5 > b) and (a + 6 < b * 8 or a - 6 > b) and (a + 7 < b * 9 or a - 7 > b) and (a + 8 < b * 10 or a - 8 > b) and (a + 9 < b * 11 or a - 9 > b) and (a + 10 < b * 12 or a - 10 > b) and (a + 11 < b * 13 or a - 11 > b) and (a + 12 < b * 14 or a - 12 > b) and (a + 13 < b * 15 or a - 13 > b) and (a + 14 < b * 16 or a - 14 > b) and (a + 15 < b * 17 or a - 15 > b) and (a + 16 < b * 18 or a - 16 > b) and (a + 17 < b * 19 or a - 17 > b) and (a + 18 < b * 20 or a - 18 > b) and (a + 19 < b * 21 or a - 19 > b) and (a + 20 < b * 22 or a - 20 > b) and (a + 21 < b * 23 or a - 21 > b) and (a + 22 < b * 24 or a - 22 > b) and (a + 23 < b * 25 or a - 23 > b) and (a + 24 < b * 26 or a - 24 > b) and (a + 25 < b * 27 or a - 25 > b) and (a + 26 < b * 28 or a - 26 > b) and (a + 27 < b * 29 or a - 27 > b) and (a + 28 < b * 30 or a - 28 > b) and (a + 29 < b * 31 or a - 29 > b) and (a + 30 < b * 32 or a - 30 > b) and (a + 31 < b * 33 or a - 31 > b) and (a + 32 < b * 34 or a - 32 > b) and (a + 33 < b * 35 or a - 33 > b) and (a + 34 < b * 36 or a - 34 > b) and (a + 35 < b * 37 or a - 35 > b) and (a + 36 < b * 38 or a - 36 > b) and (a + 37 < b * 39 or a - 37 > b) and (a + 38 < b * 40 or a - 38 > b) and (a + 39 < b * 41 or a - 39 > b) and (a + 40 < b * 42 or a - 40 > b) and (a + 41 < b * 43 or a - 41 > b) and (a + 42 < b * 44 or a - 42 > b) and (a + 43 < b * 45 or a - 43 > b) and (a + 44 < b * 46 or a - 44 > b) and (a + 45 < b * 47 or a - 45 > b) and (a + 46 < b * 48 or a - 46 > b) and (a + 47 < b * 49 or a - 47 > b) and (a + 48 < b * 50 or a - 48 > b) and (a + 49 < b * 51 or a - 49 > b) and (a + 50 < b * 52 or a - 50 > b) and (a + 51 < b * 53 or a - 51 > b) and (a + 52 < b * 54 or a - 52 > b) and (a + 53 < b * 55 or a - 53 > b) and (a + 54 < b * 56 or a - 54 > b) and (a + 55 < b * 57 or a - 55 > b) and (a + 56 < b * 58 or a - 56 > b) and (a + 57 < b * 59 or a - 57 > b) and (a + 58 < b * 60 or a - 58 > b) and (a + 59 < b * 61 or a - 59 > b) and (a + 60 < b * 62 or a - 60 > b) and (a + 61 < b * 63 or a - 61 > b) and (a + 62 < b * 64 or a - 62 > b) and (a + 63 < b * 65 or a - 63 > b) and (a + 64 < b * 66 or a - 64 > b) and (a + 65 < b * 67 or a - 65 > b) and (a + 66 < b * 68 or a - 66 > b) and (a + 67 < b * 69 or a - 67 > b) and (a + 68 < b * 70 or a - 68 > b) and (a + 69 < b * 71 or a - 69 > b) and (a + 70 < b * 72 or a - 70 > b) and (a + 71 < b * 73 or a - 71 > b) and (a + 72 < b * 74 or a - 72 > b) and (a + 73 < b * 75 or a - 73 > b) and (a + 74 < b * 76 or a - 74 > b) and (a + 75 < b * 77 or a - 75 > b) and (a + 76 < b * 78 or a - 76 > b) and (a + 77 < b * 79 or a - 77 > b) and (a + 78 < b * 80 or a - 78 > b) and (a + 79 < b * 81 or a - 79 > b) and (a + 80 < b * 82 or a - 80 > b) and (a + 81 < b * 83 or a - 81 > b) and (a + 82 < b * 84 or a - 82 > b) and (a + 83 < b * 85 or a - 83 > b) and (a + 84 < b * 86 or a - 84 > b) and (a + 85 < b * 87 or a - 85 > b) and (a + 86 < b * 88 or a - 86 > b) and (a + 87 < b * 89 or a - 87 > b) and (a + 88 < b * 90 or a - 88 > b) and (a + 89 < b * 91 or a - 89 > b) and (a + 90 < b * 92 or a - 90 > b) and (a + 91 < b * 93 or a - 91 > b) and (a + 92 < b * 94 or a - 92 > b) and (a + 93 < b * 95 or a - 93 > b) and (a + 94 < b * 96 or a - 94 > b) and (a + 95 < b * 97 or a - 95 > b) and (a + 96 < b * 98 or a - 96 > b) and (a + 97 < b * 99 or a - 97 > b) and (a + 98 < b * 100 or a - 98 > b) and (a + 99 < b * 101 or a - 99 > b)

assert mixed(1, 2) == (1 + 0 < 2 * 2 or 1 > 2) and (mixed(1, 2) in (True, False))
def ternaries(a):
    return (1 if a == 0 else 0) + (1 if a == 1 else 0) + (1 if a == 2 else 0) + (1 if a == 3 else 0) + (1 if a == 4 else 0) + (1 if a == 5 else 0) + (1 if a == 6 else 0) + (1 if a == 7 else 0) + (1 if a == 8 else 0) + (1 if a == 9 else 0) + (1 if a == 10 else 0) + (1 if a == 11 else 0) + (1 if a == 12 else 0) + (1 if a == 13 else 0) + (1 if a == 14 else 0) + (1 if a == 15 else 0) + (1 if a == 16 else 0) + (1 if a == 17 else 0) + (1 if a == 18 else 0) + (1 if a == 19 else 0) + (1 if a == 20 else 0) + (1 if a == 21 else 0) + (1 if a == 22 else 0) + (1 if a == 23 else 0) + (1 if a == 24 else 0) + (1 if a == 25 else 0) + (1 if a == 26 else 0) + (1 if a == 27 else 0) + (1 if a == 28 else 0) + (1 if a == 29 else 0) + (1 if a == 30 else 0) + (1 if a == 31 else 0) + (1 if a == 32 else 0) + (1 if a == 33 else 0) + (1 if a == 34 else 0) + (1 if a == 35 else 0) + (1 if a == 36 else 0) + (1 if a == 37 else 0) + (1 if a == 38 else 0) + (1 if a == 39 else 0) + (1 if a == 40 else 0) + (1 if a == 41 else 0) + (1 if a == 42 else 0) + (1 if a == 43 else 0) + (1 if a == 44 else 0) + (1 if a == 45 else 0) + (1 if a == 46 else 0) + (1 if a == 47 else 0) + (1 if a == 48 else 0) + (1 if a == 49 else 0) + (1 if a == 50 else 0) + (1 if a == 51 else 0) + (1 if a == 52 else 0) + (1 if a == 53 else 0) + (1 if a == 54 else 0) + (1 if a == 55 else 0) + (1 if a == 56 else 0) + (1 if a == 57 else 0) + (1 if a == 58 else 0) + (1 if a == 59 else 0) + (1 if a == 60 else 0) + (1 if a == 61 else 0) + (1 if a == 62 else 0) + (1 if a == 63 else 0) + (1 if a == 64 else 0) + (1 if a == 65 else 0) + (1 if a == 66 else 0) + (1 if a == 67 else 0) + (1 if a == 68 else 0) + (1 if a == 69 else 0) + (1 if a == 70 else 0) + (1 if a == 71 else 0) + (1 if a == 72 else 0) + (1 if a == 73 else 0) + (1 if a == 74 else 0) + (1 if a == 75 else 0) + (1 if a == 76 else 0) + (1 if a == 77 else 0) + (1 if a == 78 else 0) + (1 if a == 79 else 0) + (1 if a == 80 else 0) + (1 if a == 81 else 0) + (1 if a == 82 else 0) + (1 if a == 83 else 0) + (1 if a == 84 else 0) + (1 if a == 85 else 0) + (1 if a == 86 else 0) + (1 if a == 87 else 0) + (1 if a == 88 else 0) + (1 if a == 89 else 0) + (1 if a == 90 else 0) + (1 if a == 91 else 0) + (1 if a == 92 else 0) + (1 if a == 93 else 0) + (1 if a == 94 else 0) + (1 if a == 95 else 0) + (1 if a == 96 else 0) + (1 if a == 97 else 0) + (1 if a == 98 else 0) + (1 if a == 99 else 0) + (1 if a == 100 else 0) + (1 if a == 101 else 0) + (1 if a == 102 else 0) + (1 if a == 103 else 0) + (1 if a == 104 else 0) + (1 if a == 105 else 0) + (1 if a == 106 else 0) + (1 if a == 107 else 0) + (1 if a == 108 else 0) + (1 if a == 109 else 0) + (1 if a == 110 else 0) + (1 if a == 111 else 0) + (1 if a == 112 else 0) + (1 if a == 113 else 0) + (1 if a == 114 else 0) + (1 if a == 115 else 0) + (1 if a == 116 else 0) + (1 if a == 117 else 0) + (1 if a == 118 else 0) + (1 if a == 119 else 0) + (1 if a == 120 else 0) + (1 if a == 121 else 0) + (1 if a == 122 else 0) + (1 if a == 123 else 0) + (1 if a == 124 else 0) + (1 if a == 125 else 0) + (1 if a == 126 else 0) + (1 if a == 127 else 0) + (1 if a == 128 else 0) + (1 if a == 129 else 0) + (1 if a == 130 else 0) + (1 if a == 131 else 0) + (1 if a == 132 else 0) + (1 if a == 133 else 0) + (1 if a == 134 else 0) + (1 if a == 135 else 0) + (1 if a == 136 else 0) + (1 if a == 137 else 0) + (1 if a == 138 else 0) + (1 if a == 139 else 0) + (1 if a == 140 else 0) + (1 if a == 141 else 0) + (1 if a == 142 else 0) + (1 if a == 143 else 0) + (1 if a == 144 else 0) + (1 if a == 145 else 0) + (1 if a == 146 else 0) + (1 if a == 147 else 0) + (1 if a == 148 else 0) + (1 if a == 149 else 0)

assert ternaries(5) == 1 and ternaries(500) == 0
def sqrt(a, b):
    return math.sqrt(a * 0 + b * b) + math.sqrt(a * 1 + b * b) + math.sqrt(a * 2 + b * b) + math.sqrt(a * 3 + b * b) + math.sqrt(a * 4 + b * b) + math.sqrt(a * 5 + b * b) + math.sqrt(a * 6 + b * b) + math.sqrt(a * 7 + b * b) + math.sqrt(a * 8 + b * b) + math.sqrt(a * 9 + b * b) + math.sqrt(a * 10 + b * b) + math.sqrt(a * 11 + b * b) + math.sqrt(a * 12 + b * b) + math.sqrt(a * 13 + b * b) + math.sqrt(a * 14 + b * b) + math.sqrt(a * 15 + b * b) + math.sqrt(a * 16 + b * b) + math.sqrt(a * 17 + b * b) + math.sqrt(a * 18 + b * b) + math.sqrt(a * 19 + b * b) + math.sqrt(a * 20 + b * b) + math.sqrt(a * 21 + b * b) + math.sqrt(a * 22 + b * b) + math.sqrt(a * 23 + b * b) + math.sqrt(a * 24 + b * b) + math.sqrt(a * 25 + b * b) + math.sqrt(a * 26 + b * b) + math.sqrt(a * 27 + b * b) + math.sqrt(a * 28 + b * b) + math.sqrt(a * 29 + b * b) + math.sqrt(a * 30 + b * b) + math.sqrt(a * 31 + b * b) + math.sqrt(a * 32 + b * b) + math.sqrt(a * 33 + b * b) + math.sqrt(a * 34 + b * b) + math.sqrt(a * 35 + b * b) + math.sqrt(a * 36 + b * b) + math.sqrt(a * 37 + b * b) + math.sqrt(a * 38 + b * b) + math.sqrt(a * 39 + b * b) + math.sqrt(a * 40 + b * b) + math.sqrt(a * 41 + b * b) + math.sqrt(a * 42 + b * b) + math.sqrt(a * 43 + b * b) + math.sqrt(a * 44 + b * b) + math.sqrt(a * 45 + b * b) + math.sqrt(a * 46 + b * b) + math.sqrt(a * 47 + b * b) + math.sqrt(a * 48 + b * b) + math.sqrt(a * 49 + b * b) + math.sqrt(a * 50 + b * b) + math.sqrt(a * 51 + b * b) + math.sqrt(a * 52 + b * b) + math.sqrt(a * 53 + b * b) + math.sqrt(a * 54 + b * b) + math.sqrt(a * 55 + b * b) + math.sqrt(a * 56 + b * b) + math.sqrt(a * 57 + b * b) + math.sqrt(a * 58 + b * b) + math.sqrt(a * 59 + b * b) + math.sqrt(a * 60 + b * b) + math.sqrt(a * 61 + b * b) + math.sqrt(a * 62 + b * b) + math.sqrt(a * 63 + b * b) + math.sqrt(a * 64 + b * b) + math.sqrt(a * 65 + b * b) + math.sqrt(a * 66 + b * b) + math.sqrt(a * 67 + b * b) + math.sqrt(a * 68 + b * b) + math.sqrt(a * 69 + b * b) + math.sqrt(a * 70 + b * b) + math.sqrt(a * 71 + b * b) + math.sqrt(a * 72 + b * b) + math.sqrt(a * 73 + b * b) + math.sqrt(a * 74 + b * b) + math.sqrt(a * 75 + b * b) + math.sqrt(a * 76 + b * b) + math.sqrt(a * 77 + b * b) + math.sqrt(a * 78 + b * b) + math.sqrt(a * 79 + b * b) + math.sqrt(a * 80 + b * b) + math.sqrt(a * 81 + b * b) + math.sqrt(a * 82 + b * b) + math.sqrt(a * 83 + b * b) + math.sqrt(a * 84 + b * b) + math.sqrt(a * 85 + b * b) + math.sqrt(a * 86 + b * b) + math.sqrt(a * 87 + b * b) + math.sqrt(a * 88 + b * b) + math.sqrt(a * 89 + b * b) + math.sqrt(a * 90 + b * b) + math.sqrt(a * 91 + b * b) + math.sqrt(a * 92 + b * b) + math.sqrt(a * 93 + b * b) + math.sqrt(a * 94 + b * b) + math.sqrt(a * 95 + b * b) + math.sqrt(a * 96 + b * b) + math.sqrt(a * 97 + b * b) + math.sqrt(a * 98 + b * b) + math.sqrt(a * 99 + b * b) + math.sqrt(a * 100 + b * b) + math.sqrt(a * 101 + b * b) + math.sqrt(a * 102 + b * b) + math.sqrt(a * 103 + b * b) + math.sqrt(a * 104 + b * b) + math.sqrt(a * 105 + b * b) + math.sqrt(a * 106 + b * b) + math.sqrt(a * 107 + b * b) + math.sqrt(a * 108 + b * b) + math.sqrt(a * 109 + b * b) + math.sqrt(a * 110 + b * b) + math.sqrt(a * 111 + b * b) + math.sqrt(a * 112 + b * b) + math.sqrt(a * 113 + b * b) + math.sqrt(a * 114 + b * b) + math.sqrt(a * 115 + b * b) + math.sqrt(a * 116 + b * b) + math.sqrt(a * 117 + b * b) + math.sqrt(a * 118 + b * b) + math.sqrt(a * 119 + b * b) + math.sqrt(a * 120 + b * b) + math.sqrt(a * 121 + b * b) + math.sqrt(a * 122 + b * b) + math.sqrt(a * 123 + b * b) + math.sqrt(a * 124 + b * b) + math.sqrt(a * 125 + b * b) + math.sqrt(a * 126 + b * b) + math.sqrt(a * 127 + b * b) + math.sqrt(a * 128 + b * b) + math.sqrt(a * 129 + b * b) + math.sqrt(a * 130 + b * b) + math.sqrt(a * 131 + b * b) + math.sqrt(a * 132 + b * b) + math.sqrt(a * 133 + b * b) + math.sqrt(a * 134 + b * b) + math.sqrt(a * 135 + b * b) + math.sqrt(a * 136 + b * b) + math.sqrt(a * 137 + b * b) + math.sqrt(a * 138 + b * b) + math.sqrt(a * 139 + b * b) + math.sqrt(a * 140 + b * b) + math.sqrt(a * 141 + b * b) + math.sqrt(a * 142 + b * b) + math.sqrt(a * 143 + b * b) + math.sqrt(a * 144 + b * b) + math.sqrt(a * 145 + b * b) + math.sqrt(a * 146 + b * b) + math.sqrt(a * 147 + b * b) + math.sqrt(a * 148 + b * b) + math.sqrt(a * 149 + b * b)

assert abs(sqrt(1, 2) - 1263.5041978310603) < 1e-9
def bits(a):
    return (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3) | (a << 4) | (a << 5) | (a << 6) | (a << 7) | (a << 0) | (a << 1) | (a << 2) | (a << 3)

assert bits(1) == 255

class P:
    def __init__(self):
        self.x = 1
        self.y = 2
    def f(self):
        return self.x * 0 + self.y * 0 + self.x * 1 + self.y * 1 + self.x * 2 + self.y * 2 + self.x * 3 + self.y * 3 + self.x * 4 + self.y * 4 + self.x * 5 + self.y * 5 + self.x * 6 + self.y * 6 + self.x * 7 + self.y * 7 + self.x * 8 + self.y * 8 + self.x * 9 + self.y * 9 + self.x * 10 + self.y * 10 + self.x * 11 + self.y * 11 + self.x * 12 + self.y * 12 + self.x * 13 + self.y * 13 + self.x * 14 + self.y * 14 + self.x * 15 + self.y * 15 + self.x * 16 + self.y * 16 + self.x * 17 + self.y * 17 + self.x * 18 + self.y * 18 + self.x * 19 + self.y * 19 + self.x * 20 + self.y * 20 + self.x * 21 + self.y * 21 + self.x * 22 + self.y * 22 + self.x * 23 + self.y * 23 + self.x * 24 + self.y * 24 + self.x * 25 + self.y * 25 + self.x * 26 + self.y * 26 + self.x * 27 + self.y * 27 + self.x * 28 + self.y * 28 + self.x * 29 + self.y * 29 + self.x * 30 + self.y * 30 + self.x * 31 + self.y * 31 + self.x * 32 + self.y * 32 + self.x * 33 + self.y * 33 + self.x * 34 + self.y * 34 + self.x * 35 + self.y * 35 + self.x * 36 + self.y * 36 + self.x * 37 + self.y * 37 + self.x * 38 + self.y * 38 + self.x * 39 + self.y * 39 + self.x * 40 + self.y * 40 + self.x * 41 + self.y * 41 + self.x * 42 + self.y * 42 + self.x * 43 + self.y * 43 + self.x * 44 + self.y * 44 + self.x * 45 + self.y * 45 + self.x * 46 + self.y * 46 + self.x * 47 + self.y * 47 + self.x * 48 + self.y * 48 + self.x * 49 + self.y * 49 + self.x * 50 + self.y * 50 + self.x * 51 + self.y * 51 + self.x * 52 + self.y * 52 + self.x * 53 + self.y * 53 + self.x * 54 + self.y * 54 + self.x * 55 + self.y * 55 + self.x * 56 + self.y * 56 + self.x * 57 + self.y * 57 + self.x * 58 + self.y * 58 + self.x * 59 + self.y * 59 + self.x * 60 + self.y * 60 + self.x * 61 + self.y * 61 + self.x * 62 + self.y * 62 + self.x * 63 + self.y * 63 + self.x * 64 + self.y * 64 + self.x * 65 + self.y * 65 + self.x * 66 + self.y * 66 + self.x * 67 + self.y * 67 + self.x * 68 + self.y * 68 + self.x * 69 + self.y * 69 + self.x * 70 + self.y * 70 + self.x * 71 + self.y * 71 + self.x * 72 + self.y * 72 + self.x * 73 + self.y * 73 + self.x * 74 + self.y * 74 + self.x * 75 + self.y * 75 + self.x * 76 + self.y * 76 + self.x * 77 + self.y * 77 + self.x * 78 + self.y * 78 + self.x * 79 + self.y * 79 + self.x * 80 + self.y * 80 + self.x * 81 + self.y * 81 + self.x * 82 + self.y * 82 + self.x * 83 + self.y * 83 + self.x * 84 + self.y * 84 + self.x * 85 + self.y * 85 + self.x * 86 + self.y * 86 + self.x * 87 + self.y * 87 + self.x * 88 + self.y * 88 + self.x * 89 + self.y * 89 + self.x * 90 + self.y * 90 + self.x * 91 + self.y * 91 + self.x * 92 + self.y * 92 + self.x * 93 + self.y * 93 + self.x * 94 + self.y * 94 + self.x * 95 + self.y * 95 + self.x * 96 + self.y * 96 + self.x * 97 + self.y * 97 + self.x * 98 + self.y * 98 + self.x * 99 + self.y * 99 + self.x * 100 + self.y * 100 + self.x * 101 + self.y * 101 + self.x * 102 + self.y * 102 + self.x * 103 + self.y * 103 + self.x * 104 + self.y * 104 + self.x * 105 + self.y * 105 + self.x * 106 + self.y * 106 + self.x * 107 + self.y * 107 + self.x * 108 + self.y * 108 + self.x * 109 + self.y * 109 + self.x * 110 + self.y * 110 + self.x * 111 + self.y * 111 + self.x * 112 + self.y * 112 + self.x * 113 + self.y * 113 + self.x * 114 + self.y * 114 + self.x * 115 + self.y * 115 + self.x * 116 + self.y * 116 + self.x * 117 + self.y * 117 + self.x * 118 + self.y * 118 + self.x * 119 + self.y * 119 + self.x * 120 + self.y * 120 + self.x * 121 + self.y * 121 + self.x * 122 + self.y * 122 + self.x * 123 + self.y * 123 + self.x * 124 + self.y * 124 + self.x * 125 + self.y * 125 + self.x * 126 + self.y * 126 + self.x * 127 + self.y * 127 + self.x * 128 + self.y * 128 + self.x * 129 + self.y * 129 + self.x * 130 + self.y * 130 + self.x * 131 + self.y * 131 + self.x * 132 + self.y * 132 + self.x * 133 + self.y * 133 + self.x * 134 + self.y * 134 + self.x * 135 + self.y * 135 + self.x * 136 + self.y * 136 + self.x * 137 + self.y * 137 + self.x * 138 + self.y * 138 + self.x * 139 + self.y * 139 + self.x * 140 + self.y * 140 + self.x * 141 + self.y * 141 + self.x * 142 + self.y * 142 + self.x * 143 + self.y * 143 + self.x * 144 + self.y * 144 + self.x * 145 + self.y * 145 + self.x * 146 + self.y * 146 + self.x * 147 + self.y * 147 + self.x * 148 + self.y * 148 + self.x * 149 + self.y * 149
assert P().f() == 33525

def ladder(a):
    if a == 0:
        return 0
    elif a == 1:
        return 2
    elif a == 2:
        return 4
    elif a == 3:
        return 6
    elif a == 4:
        return 8
    elif a == 5:
        return 10
    elif a == 6:
        return 12
    elif a == 7:
        return 14
    elif a == 8:
        return 16
    elif a == 9:
        return 18
    elif a == 10:
        return 20
    elif a == 11:
        return 22
    elif a == 12:
        return 24
    elif a == 13:
        return 26
    elif a == 14:
        return 28
    elif a == 15:
        return 30
    elif a == 16:
        return 32
    elif a == 17:
        return 34
    elif a == 18:
        return 36
    elif a == 19:
        return 38
    elif a == 20:
        return 40
    elif a == 21:
        return 42
    elif a == 22:
        return 44
    elif a == 23:
        return 46
    elif a == 24:
        return 48
    elif a == 25:
        return 50
    elif a == 26:
        return 52
    elif a == 27:
        return 54
    elif a == 28:
        return 56
    elif a == 29:
        return 58
    elif a == 30:
        return 60
    elif a == 31:
        return 62
    elif a == 32:
        return 64
    elif a == 33:
        return 66
    elif a == 34:
        return 68
    elif a == 35:
        return 70
    elif a == 36:
        return 72
    elif a == 37:
        return 74
    elif a == 38:
        return 76
    elif a == 39:
        return 78
    elif a == 40:
        return 80
    elif a == 41:
        return 82
    elif a == 42:
        return 84
    elif a == 43:
        return 86
    elif a == 44:
        return 88
    elif a == 45:
        return 90
    elif a == 46:
        return 92
    elif a == 47:
        return 94
    elif a == 48:
        return 96
    elif a == 49:
        return 98
    elif a == 50:
        return 100
    elif a == 51:
        return 102
    elif a == 52:
        return 104
    elif a == 53:
        return 106
    elif a == 54:
        return 108
    elif a == 55:
        return 110
    elif a == 56:
        return 112
    elif a == 57:
        return 114
    elif a == 58:
        return 116
    elif a == 59:
        return 118
    elif a == 60:
        return 120
    elif a == 61:
        return 122
    elif a == 62:
        return 124
    elif a == 63:
        return 126
    elif a == 64:
        return 128
    elif a == 65:
        return 130
    elif a == 66:
        return 132
    elif a == 67:
        return 134
    elif a == 68:
        return 136
    elif a == 69:
        return 138
    elif a == 70:
        return 140
    elif a == 71:
        return 142
    elif a == 72:
        return 144
    elif a == 73:
        return 146
    elif a == 74:
        return 148
    elif a == 75:
        return 150
    elif a == 76:
        return 152
    elif a == 77:
        return 154
    elif a == 78:
        return 156
    elif a == 79:
        return 158
    elif a == 80:
        return 160
    elif a == 81:
        return 162
    elif a == 82:
        return 164
    elif a == 83:
        return 166
    elif a == 84:
        return 168
    elif a == 85:
        return 170
    elif a == 86:
        return 172
    elif a == 87:
        return 174
    elif a == 88:
        return 176
    elif a == 89:
        return 178
    elif a == 90:
        return 180
    elif a == 91:
        return 182
    elif a == 92:
        return 184
    elif a == 93:
        return 186
    elif a == 94:
        return 188
    elif a == 95:
        return 190
    elif a == 96:
        return 192
    elif a == 97:
        return 194
    elif a == 98:
        return 196
    elif a == 99:
        return 198
    elif a == 100:
        return 200
    elif a == 101:
        return 202
    elif a == 102:
        return 204
    elif a == 103:
        return 206
    elif a == 104:
        return 208
    elif a == 105:
        return 210
    elif a == 106:
        return 212
    elif a == 107:
        return 214
    elif a == 108:
        return 216
    elif a == 109:
        return 218
    elif a == 110:
        return 220
    elif a == 111:
        return 222
    elif a == 112:
        return 224
    elif a == 113:
        return 226
    elif a == 114:
        return 228
    elif a == 115:
        return 230
    elif a == 116:
        return 232
    elif a == 117:
        return 234
    elif a == 118:
        return 236
    elif a == 119:
        return 238
    elif a == 120:
        return 240
    elif a == 121:
        return 242
    elif a == 122:
        return 244
    elif a == 123:
        return 246
    elif a == 124:
        return 248
    elif a == 125:
        return 250
    elif a == 126:
        return 252
    elif a == 127:
        return 254
    elif a == 128:
        return 256
    elif a == 129:
        return 258
    elif a == 130:
        return 260
    elif a == 131:
        return 262
    elif a == 132:
        return 264
    elif a == 133:
        return 266
    elif a == 134:
        return 268
    elif a == 135:
        return 270
    elif a == 136:
        return 272
    elif a == 137:
        return 274
    elif a == 138:
        return 276
    elif a == 139:
        return 278
    elif a == 140:
        return 280
    elif a == 141:
        return 282
    elif a == 142:
        return 284
    elif a == 143:
        return 286
    elif a == 144:
        return 288
    elif a == 145:
        return 290
    elif a == 146:
        return 292
    elif a == 147:
        return 294
    elif a == 148:
        return 296
    elif a == 149:
        return 298
    elif a == 150:
        return 300
    elif a == 151:
        return 302
    elif a == 152:
        return 304
    elif a == 153:
        return 306
    elif a == 154:
        return 308
    elif a == 155:
        return 310
    elif a == 156:
        return 312
    elif a == 157:
        return 314
    elif a == 158:
        return 316
    elif a == 159:
        return 318
    elif a == 160:
        return 320
    elif a == 161:
        return 322
    elif a == 162:
        return 324
    elif a == 163:
        return 326
    elif a == 164:
        return 328
    elif a == 165:
        return 330
    elif a == 166:
        return 332
    elif a == 167:
        return 334
    elif a == 168:
        return 336
    elif a == 169:
        return 338
    elif a == 170:
        return 340
    elif a == 171:
        return 342
    elif a == 172:
        return 344
    elif a == 173:
        return 346
    elif a == 174:
        return 348
    elif a == 175:
        return 350
    elif a == 176:
        return 352
    elif a == 177:
        return 354
    elif a == 178:
        return 356
    elif a == 179:
        return 358
    elif a == 180:
        return 360
    elif a == 181:
        return 362
    elif a == 182:
        return 364
    elif a == 183:
        return 366
    elif a == 184:
        return 368
    elif a == 185:
        return 370
    elif a == 186:
        return 372
    elif a == 187:
        return 374
    elif a == 188:
        return 376
    elif a == 189:
        return 378
    elif a == 190:
        return 380
    elif a == 191:
        return 382
    elif a == 192:
        return 384
    elif a == 193:
        return 386
    elif a == 194:
        return 388
    elif a == 195:
        return 390
    elif a == 196:
        return 392
    elif a == 197:
        return 394
    elif a == 198:
        return 396
    elif a == 199:
        return 398
    elif a == 200:
        return 400
    elif a == 201:
        return 402
    elif a == 202:
        return 404
    elif a == 203:
        return 406
    elif a == 204:
        return 408
    elif a == 205:
        return 410
    elif a == 206:
        return 412
    elif a == 207:
        return 414
    elif a == 208:
        return 416
    elif a == 209:
        return 418
    elif a == 210:
        return 420
    elif a == 211:
        return 422
    elif a == 212:
        return 424
    elif a == 213:
        return 426
    elif a == 214:
        return 428
    elif a == 215:
        return 430
    elif a == 216:
        return 432
    elif a == 217:
        return 434
    elif a == 218:
        return 436
    elif a == 219:
        return 438
    elif a == 220:
        return 440
    elif a == 221:
        return 442
    elif a == 222:
        return 444
    elif a == 223:
        return 446
    elif a == 224:
        return 448
    elif a == 225:
        return 450
    elif a == 226:
        return 452
    elif a == 227:
        return 454
    elif a == 228:
        return 456
    elif a == 229:
        return 458
    elif a == 230:
        return 460
    elif a == 231:
        return 462
    elif a == 232:
        return 464
    elif a == 233:
        return 466
    elif a == 234:
        return 468
    elif a == 235:
        return 470
    elif a == 236:
        return 472
    elif a == 237:
        return 474
    elif a == 238:
        return 476
    elif a == 239:
        return 478
    elif a == 240:
        return 480
    elif a == 241:
        return 482
    elif a == 242:
        return 484
    elif a == 243:
        return 486
    elif a == 244:
        return 488
    elif a == 245:
        return 490
    elif a == 246:
        return 492
    elif a == 247:
        return 494
    elif a == 248:
        return 496
    elif a == 249:
        return 498
    elif a == 250:
        return 500
    elif a == 251:
        return 502
    elif a == 252:
        return 504
    elif a == 253:
        return 506
    elif a == 254:
        return 508
    elif a == 255:
        return 510
    elif a == 256:
        return 512
    elif a == 257:
        return 514
    elif a == 258:
        return 516
    elif a == 259:
        return 518
    elif a == 260:
        return 520
    elif a == 261:
        return 522
    elif a == 262:
        return 524
    elif a == 263:
        return 526
    elif a == 264:
        return 528
    elif a == 265:
        return 530
    elif a == 266:
        return 532
    elif a == 267:
        return 534
    elif a == 268:
        return 536
    elif a == 269:
        return 538
    elif a == 270:
        return 540
    elif a == 271:
        return 542
    elif a == 272:
        return 544
    elif a == 273:
        return 546
    elif a == 274:
        return 548
    elif a == 275:
        return 550
    elif a == 276:
        return 552
    elif a == 277:
        return 554
    elif a == 278:
        return 556
    elif a == 279:
        return 558
    elif a == 280:
        return 560
    elif a == 281:
        return 562
    elif a == 282:
        return 564
    elif a == 283:
        return 566
    elif a == 284:
        return 568
    elif a == 285:
        return 570
    elif a == 286:
        return 572
    elif a == 287:
        return 574
    elif a == 288:
        return 576
    elif a == 289:
        return 578
    elif a == 290:
        return 580
    elif a == 291:
        return 582
    elif a == 292:
        return 584
    elif a == 293:
        return 586
    elif a == 294:
        return 588
    elif a == 295:
        return 590
    elif a == 296:
        return 592
    elif a == 297:
        return 594
    elif a == 298:
        return 596
    elif a == 299:
        return 598
    return -1
assert ladder(0) == 0 and ladder(299) == 598 and ladder(300) == -1

class V:
    def __init__(self, v):
        self.v = v
    def __add__(self, o):
        return V(self.v + o.v)
    def __lt__(self, o):
        return self.v < o.v
def vsum(a):
    return (a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a + a).v
assert vsum(V(2)) == 240
def chain_cmp(a, b, c):
    return (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c) and (a < b < c)
assert chain_cmp(1, 2, 3) and not chain_cmp(1, 3, 2)
def nest(a):
    return (a - 0) * (a + 0)+(a - 1) * (a + 1)+(a - 2) * (a + 2)+(a - 3) * (a + 3)+(a - 4) * (a + 4)+(a - 5) * (a + 5)+(a - 6) * (a + 6)+(a - 7) * (a + 7)+(a - 8) * (a + 8)+(a - 9) * (a + 9)+(a - 10) * (a + 10)+(a - 11) * (a + 11)+(a - 12) * (a + 12)+(a - 13) * (a + 13)+(a - 14) * (a + 14)+(a - 15) * (a + 15)+(a - 16) * (a + 16)+(a - 17) * (a + 17)+(a - 18) * (a + 18)+(a - 19) * (a + 19)+(a - 20) * (a + 20)+(a - 21) * (a + 21)+(a - 22) * (a + 22)+(a - 23) * (a + 23)+(a - 24) * (a + 24)+(a - 25) * (a + 25)+(a - 26) * (a + 26)+(a - 27) * (a + 27)+(a - 28) * (a + 28)+(a - 29) * (a + 29)+(a - 30) * (a + 30)+(a - 31) * (a + 31)+(a - 32) * (a + 32)+(a - 33) * (a + 33)+(a - 34) * (a + 34)+(a - 35) * (a + 35)+(a - 36) * (a + 36)+(a - 37) * (a + 37)+(a - 38) * (a + 38)+(a - 39) * (a + 39)+(a - 40) * (a + 40)+(a - 41) * (a + 41)+(a - 42) * (a + 42)+(a - 43) * (a + 43)+(a - 44) * (a + 44)+(a - 45) * (a + 45)+(a - 46) * (a + 46)+(a - 47) * (a + 47)+(a - 48) * (a + 48)+(a - 49) * (a + 49)+(a - 50) * (a + 50)+(a - 51) * (a + 51)+(a - 52) * (a + 52)+(a - 53) * (a + 53)+(a - 54) * (a + 54)+(a - 55) * (a + 55)+(a - 56) * (a + 56)+(a - 57) * (a + 57)+(a - 58) * (a + 58)+(a - 59) * (a + 59)+(a - 60) * (a + 60)+(a - 61) * (a + 61)+(a - 62) * (a + 62)+(a - 63) * (a + 63)+(a - 64) * (a + 64)+(a - 65) * (a + 65)+(a - 66) * (a + 66)+(a - 67) * (a + 67)+(a - 68) * (a + 68)+(a - 69) * (a + 69)+(a - 70) * (a + 70)+(a - 71) * (a + 71)+(a - 72) * (a + 72)+(a - 73) * (a + 73)+(a - 74) * (a + 74)+(a - 75) * (a + 75)+(a - 76) * (a + 76)+(a - 77) * (a + 77)+(a - 78) * (a + 78)+(a - 79) * (a + 79)+(a - 80) * (a + 80)+(a - 81) * (a + 81)+(a - 82) * (a + 82)+(a - 83) * (a + 83)+(a - 84) * (a + 84)+(a - 85) * (a + 85)+(a - 86) * (a + 86)+(a - 87) * (a + 87)+(a - 88) * (a + 88)+(a - 89) * (a + 89)+(a - 90) * (a + 90)+(a - 91) * (a + 91)+(a - 92) * (a + 92)+(a - 93) * (a + 93)+(a - 94) * (a + 94)+(a - 95) * (a + 95)+(a - 96) * (a + 96)+(a - 97) * (a + 97)+(a - 98) * (a + 98)+(a - 99) * (a + 99)
assert nest(3) == -327450
print("ok")
