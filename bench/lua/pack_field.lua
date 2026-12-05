-- from the vfx pack (vfx.py): effect frames as a field of light, painted into levels
local sqrt, floor, cos, sin, max, min = math.sqrt, math.floor, math.cos, math.sin, math.max, math.min

local BAYER = { 0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5 }

local function int(v)
  if v >= 0 then return floor(v) end
  return -floor(-v)
end

local Field = {}
Field.__index = Field

function Field.new(w, h)
  local v = {}
  for i = 1, w * h do
    v[i] = 0.0
  end
  return setmetatable({ w = w, h = h, v = v }, Field)
end

function Field:vmax(x, y, val)
  if x < 0 or y < 0 or x >= self.w or y >= self.h then
    return
  end
  local i = y * self.w + x + 1
  if val > self.v[i] then
    self.v[i] = val
  end
end

local function clamp(v, lo, hi)
  if v < lo then return lo elseif v > hi then return hi end
  return v
end

local function disc(fld, cx, cy, r, val, core)
  core = core or 0.5
  local m = int(r) + 2
  for y = int(cy) - m, int(cy) + m do
    for x = int(cx) - m, int(cx) + m do
      local dx = x + 0.5 - cx
      local dy = y + 0.5 - cy
      local d = sqrt(dx * dx + dy * dy) / max(0.01, r)
      if d < 1 then
        local k = 1.0
        if d >= core then k = 1.0 - 0.75 * (d - core) / (1 - core) end
        fld:vmax(x, y, val * k)
      end
    end
  end
end

local function seg(fld, x0, y0, x1, y1, r0, r1, v0, v1)
  local r = max(r0, r1) + 1
  local dx = x1 - x0
  local dy = y1 - y0
  local ll = dx * dx + dy * dy
  for y = int(min(y0, y1) - r) - 1, int(max(y0, y1) + r) + 1 do
    for x = int(min(x0, x1) - r) - 1, int(max(x0, x1) + r) + 1 do
      local px = x + 0.5 - x0
      local py = y + 0.5 - y0
      local t = 0.0
      if ll > 0.0001 then
        t = clamp((px * dx + py * dy) / ll, 0.0, 1.0)
      end
      local ex = px - dx * t
      local ey = py - dy * t
      local rr = r0 + (r1 - r0) * t
      if rr > 0 then
        local d = sqrt(ex * ex + ey * ey) / rr
        if d < 1 then
          fld:vmax(x, y, (v0 + (v1 - v0) * t) * (1 - 0.45 * d * d))
        end
      end
    end
  end
end

local function levels(fld, cuts, dither)
  local w, h = fld.w, fld.h
  local lv = {}
  for y = 0, h - 1 do
    for x = 0, w - 1 do
      local v = fld.v[y * w + x + 1]
      if v < cuts[1] then
        lv[#lv + 1] = -1
      else
        local vd = v + ((BAYER[(y % 4) * 4 + x % 4 + 1] + 0.5) / 16 - 0.5) * dither
        local k = 0
        for j = 1, #cuts do
          if vd >= cuts[j] then k = j - 1 end
        end
        lv[#lv + 1] = k
      end
    end
  end
  local out = { table.unpack(lv) }
  for y = 0, h - 1 do
    for x = 0, w - 1 do
      local i = y * w + x + 1
      if lv[i] >= 0 then
        local alone = true
        for oy = -1, 1 do
          for ox = -1, 1 do
            if (ox ~= 0 or oy ~= 0) and 0 <= x + ox and x + ox < w and 0 <= y + oy and y + oy < h
                and lv[i + oy * w + ox] >= 0 then
              alone = false
            end
          end
        end
        if alone then out[i] = -1 end
      end
    end
  end
  return out
end

local function run()
  local check = 0
  for frame = 0, 199 do
    local f = Field.new(64, 64)
    local t = (frame % 60) / 60.0
    disc(f, 32, 32, 6 + 20 * t, 1.0 - 0.5 * t)
    for k = 0, 7 do
      local a = k * 0.785398 + t * 3.0
      seg(f, 32, 32, 32 + cos(a) * 28, 32 + sin(a) * 28, 4, 1, 0.9, 0.2)
    end
    local lv = levels(f, { 0.12, 0.3, 0.5, 0.72, 0.9 }, 0.18)
    for _, v in ipairs(lv) do
      check = (check * 31 + v + 2) % 1000000007
    end
  end
  print(check)
end

run()
