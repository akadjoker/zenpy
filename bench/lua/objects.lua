-- objects: tables with metatables, methods, inheritance, field access
local Body = {}
Body.__index = Body

function Body.new(x, y, vx, vy)
  return setmetatable({ x = x, y = y, vx = vx, vy = vy, hits = 0 }, Body)
end

function Body:step(g)
  self.vy = self.vy + g
  self.x = self.x + self.vx
  self.y = self.y + self.vy
  if self.y > 1000 then
    self.y = 1000
    self.vy = -self.vy
    self.hits = self.hits + 1
  end
  if self.x < 0 or self.x > 2000 then
    self.vx = -self.vx
  end
end

function Body:energy()
  return self.vx * self.vx + self.vy * self.vy
end

local Drag = setmetatable({}, { __index = Body })
Drag.__index = Drag

function Drag.new(x, y, vx, vy)
  return setmetatable(Body.new(x, y, vx, vy), Drag)
end

function Drag:step(g)
  Body.step(self, g)
  if self.vy > 40 then
    self.vy = self.vy - 1
  end
end

local function run()
  local bodies = {}
  for i = 0, 999 do
    if i % 2 == 0 then
      bodies[#bodies + 1] = Body.new(i, i % 700, i % 13 - 6, 0)
    else
      bodies[#bodies + 1] = Drag.new(i, i % 500, i % 7 - 3, 1)
    end
  end
  for _ = 1, 4000 do
    for _, b in ipairs(bodies) do
      b:step(1)
    end
  end
  local e = 0
  local h = 0
  for _, b in ipairs(bodies) do
    e = e + b:energy()
    h = h + b.hits
  end
  print(e, h)
end

run()
