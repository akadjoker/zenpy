-- from the dungeon pack (dungeon_tiles.py): tiles made pixel by pixel, a hash noise, a normal and a shade per pixel
local sqrt, floor, max, min = math.sqrt, math.floor, math.max, math.min

local LIGHT = { -0.45, -0.55, 0.70 }
local RAMP = { 0x1d1620, 0x30252f, 0x463942, 0x605054, 0x7f6d6a }

local function int(v)
  if v >= 0 then return floor(v) end
  return -floor(-v)
end

local function norm(x, y, z)
  local l = sqrt(x * x + y * y + z * z)
  return { x / l, y / l, z / l }
end

local function dot(n)
  return n[1] * LIGHT[1] + n[2] * LIGHT[2] + n[3] * LIGHT[3]
end

local function hash3(i, j, s)
  local h = (i * 73856093) ~ (j * 19349663) ~ (s * 83492791)
  h = (h ~ (h >> 13)) & 0x7fffffff
  return (h % 1000) / 1000.0
end

local function noise(x, y, s)
  local i = floor(x)
  local j = floor(y)
  local fx = x - i
  local fy = y - j
  fx = fx * fx * (3 - 2 * fx)
  fy = fy * fy * (3 - 2 * fy)
  local a = hash3(i, j, s)
  local b = hash3(i + 1, j, s)
  local c = hash3(i, j + 1, s)
  local d = hash3(i + 1, j + 1, s)
  return (a + (b - a) * fx) * (1 - fy) + (c + (d - c) * fx) * fy
end

local function fbm(x, y, octaves, s)
  local v = 0.0
  local amp = 0.5
  for o = 0, octaves - 1 do
    v = v + noise(x, y, s + o) * amp
    x = x * 2.0
    y = y * 2.0
    amp = amp * 0.5
  end
  return v
end

local Tile = {}
Tile.__index = Tile

function Tile.new()
  return setmetatable({ col = {}, nrm = {} }, Tile)
end

function Tile:px(x, y, color, n)
  self.col[y * 16 + x + 1] = color
  self.nrm[#self.nrm + 1] = (int((n[1] * 0.5 + 0.5) * 255) << 16) | (int((-n[2] * 0.5 + 0.5) * 255) << 8)
      | int((n[3] * 0.5 + 0.5) * 255)
end

local function floor_tile(seed)
  local t = Tile.new()
  for y = 0, 15 do
    for x = 0, 15 do
      local h0 = fbm(x / 5.0, y / 5.0, 2, seed)
      local nx = -(fbm((x + 1) / 5.0, y / 5.0, 2, seed) - h0) * 0.8
      local ny = -(fbm(x / 5.0, (y + 1) / 5.0, 2, seed) - h0) * 0.8
      local n = norm(nx, ny, 1)
      local v = 1.6 + dot(n) * 1.4 + fbm(x / 4.5, y / 4.5, 2, seed + 9) * 0.85
      local i = floor(v + 0.5)
      t:px(x, y, RAMP[max(0, min(#RAMP - 1, i)) + 1], n)
    end
  end
  return t
end

local function run()
  local check = 0
  for k = 0, 399 do
    local t = floor_tile(k * 13)
    for i = 1, 256 do
      check = (check * 31 + t.col[i] + t.nrm[i]) % 1000000007
    end
  end
  print(check)
end

run()
