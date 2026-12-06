-- game_frame: what a game script does per entity per frame (shaped on prisma-fps enemy.py)
local function Vec3(x, y, z) return { x = x, y = y, z = z } end

local Enemy = {}
Enemy.__index = Enemy
Enemy.walk_speed = 1.6
Enemy.run_speed = 3.8
Enemy.turn_speed = 420.0
Enemy.gravity = 14.0

function Enemy.new(i)
  local self = setmetatable({}, Enemy)
  self._state = "idle"
  self._time = 0.0
  self._lost = 0.0
  self._alert = 0.0
  self._action = 0.0
  self._think = (i % 7) * 0.02
  self._speed = 0.0
  self._facing = false
  self._dir = Vec3(0.0, 0.0, 0.0)
  self._face = 0.0
  self._yaw = (i % 360) + 0.0
  self._vy = 0.0
  self._px = (i % 50) + 0.0
  self._pz = (i % 31) + 0.0
  self._tx = 25.0
  self._tz = 15.0
  self._last_x = self._px
  self._last_z = self._pz
  self._stride = 0.0
  self._steps = 0
  self._seed = i * 7919 + 13
  self._ground = (i % 3) ~= 0
  self._ammo = 30
  self._flash = 0.0
  self._hud = 0
  self._health = 100.0
  self._dist = 0.0
  self.velocity = Vec3(0.0, 0.0, 0.0)
  return self
end

function Enemy:sense()
  self._seed = (self._seed * 1103515245 + 12345) % 2147483648
  local r = self._seed % 5
  if r == 0 then
    self._state = "idle"
  elseif r == 1 then
    self._state = "alert"
  elseif r == 2 then
    self._state = "chase"
  elseif r == 3 then
    self._state = "attack"
  else
    self._state = "hurt"
  end
  self._tx = (self._seed % 50) + 0.0
  self._tz = ((self._seed // 64) % 31) + 0.0
end

function Enemy:do_idle(delta)
  self._action = math.max(self._action - delta, 0.0)
end

function Enemy:do_alert(delta)
  self._alert = self._alert + delta
  local dx = self._tx - self._px
  local dz = self._tz - self._pz
  self._face = math.deg(math.atan(-dx, -dz))
  self._facing = true
end

function Enemy:do_chase(delta)
  local dx = self._tx - self._px
  local dz = self._tz - self._pz
  local d = math.sqrt(dx * dx + dz * dz)
  self._dist = d
  if d > 0.5 then
    self._dir = Vec3(dx / d, 0.0, dz / d)
    self._speed = self.run_speed
  else
    self._state = "idle"
  end
end

function Enemy:do_attack(delta)
  self._action = self._action + delta
  if self._action > 0.5 and self._ammo > 0 then
    self._ammo = self._ammo - 1
    self._flash = 1.0
    self._action = 0.0
  end
  if self._ammo <= 0 then
    self._ammo = 30
  end
end

function Enemy:do_hurt(delta)
  self._health = math.max(self._health - delta * 10.0, 0.0)
  if self._health <= 0.0 then
    self._health = 100.0
  end
end

function Enemy:move(delta)
  local moving = self._speed > 0.0 and (self._dir.x ~= 0.0 or self._dir.z ~= 0.0)
  if moving and not self._facing then
    self._face = math.deg(math.atan(-self._dir.x, -self._dir.z))
    self._facing = true
  end
  if self._facing then
    local limit = self.turn_speed * delta
    local step = self._face - self._yaw
    if step > limit then
      step = limit
    elseif step < -limit then
      step = -limit
    end
    self._yaw = self._yaw + step
  end
  local vx = 0.0
  local vz = 0.0
  if moving then
    vx = self._dir.x * self._speed
    vz = self._dir.z * self._speed
  end
  if self._ground then
    self._vy = -0.5
  else
    self._vy = self._vy - self.gravity * delta
  end
  self.velocity = Vec3(vx, self._vy, vz)
  self._px = self._px + vx * delta
  self._pz = self._pz + vz * delta
  self:walk_sounds(delta)
end

function Enemy:walk_sounds(delta)
  local ax = self._px - self._last_x
  local az = self._pz - self._last_z
  local moved = math.sqrt(ax * ax + az * az)
  self._last_x = self._px
  self._last_z = self._pz
  if not self._ground or moved < 0.004 then
    return
  end
  self._stride = self._stride + moved
  if self._stride >= 1.6 then
    self._stride = 0.0
    self._steps = self._steps + 1
  end
end

function Enemy:physics(delta)
  if self._state == "dead" then
    return
  end
  self._time = self._time + delta
  self._lost = self._lost + delta
  self._alert = math.max(self._alert - delta, 0.0)
  self._action = math.max(self._action - delta, 0.0)
  self._think = self._think - delta
  if self._think <= 0.0 then
    self._think = 0.12
    self:sense()
  end
  self._dir = Vec3(0.0, 0.0, 0.0)
  self._speed = 0.0
  self._facing = false
  if self._state == "idle" then
    self:do_idle(delta)
  elseif self._state == "alert" then
    self:do_alert(delta)
  elseif self._state == "chase" then
    self:do_chase(delta)
  elseif self._state == "attack" then
    self:do_attack(delta)
  elseif self._state == "hurt" then
    self:do_hurt(delta)
  end
  self:move(delta)
  self._flash = math.max(self._flash - delta * 16.0, 0.0)
  self._hud = #tostring(math.floor(self._px * 7.3 + 0.1 + 0.5))
end

local function trunc(v)
  if v >= 0 then return math.floor(v) end
  return -math.floor(-v)
end

local function run()
  local enemies = {}
  for i = 0, 499 do
    enemies[#enemies + 1] = Enemy.new(i)
  end
  for _ = 1, 2000 do
    for _, e in ipairs(enemies) do
      e:physics(0.016)
    end
  end
  local x, z, steps, hud = 0.0, 0.0, 0, 0
  for _, e in ipairs(enemies) do
    x = x + e._px
    z = z + e._pz
    steps = steps + e._steps
    hud = hud + e._hud
  end
  print(trunc(x * 100) % 1000003, trunc(z * 100) % 1000003, steps, hud)
end

run()
