"""
Weather for Night Deliveries
============================
The weather changes by itself between clear nights, light rain and heavy rain
(or press F to pick it yourself). It changes gradually, like real weather:
the clouds roll in first, then the rain starts, and after it stops the road
stays wet, with puddles, for a while before it dries.

  * Weather     - what the weather is doing: how hard it's raining, how cloudy
                  it is, how wet the road is, and the wind.
  * RainEffects - the rain you can see: falling raindrops, splashes on the
                  road and drops on the camera lens.

The wet road, its reflections and the puddles are drawn by renderer3d.py,
because they're part of the road.

At night you can only see rain where light catches it. So every raindrop is
colored by the light underneath it (read from the renderer's light map): drops
sparkle in the headlights and glow orange under the streetlights, and in the
dark they're barely there.
"""

import math
import random

import pygame

from renderer3d import CAMERA_HEIGHT, FOCAL, HORIZON_Y, LIGHT_MAP_SCALE, LITE, NEAR


def move_towards(value, target, step):
    """Move value towards target by at most step."""
    if value < target:
        return min(target, value + step)
    return max(target, value - step)


# ----------------------------------------------------------------------------
# What the weather is doing
# ----------------------------------------------------------------------------

class Weather:
    NAMES = {"clear": "Clear night", "light": "Light rain", "heavy": "Heavy rain"}
    RAIN = {"clear": 0.0, "light": 0.4, "heavy": 1.0}       # how hard it rains (0 to 1)
    CLOUDS = {"clear": 0.1, "light": 0.75, "heavy": 1.0}    # how cloudy it is (0 to 1)
    DURATION = {"clear": (70, 130), "light": (45, 90), "heavy": (35, 70)}   # seconds
    CHANGE_SPEED = 0.06     # how quickly the weather changes by itself (per second)
    QUICK_CHANGE = 0.5      # how quickly it changes when you pick it with F

    def __init__(self, kind="light", seed=None):
        self.rng = random.Random(seed)
        self.kind = kind            # the weather now, or the weather it's turning into
        self.auto = True            # True = the weather changes by itself
        self.rain = self.RAIN[kind]
        self.clouds = self.CLOUDS[kind]
        raining = self.rain > 0
        self.wetness = min(1.0, 0.6 + 0.5 * self.rain) if raining else 0.0   # how wet the road is
        self.puddles = 0.35 + 0.65 * self.rain if raining else 0.0          # how full the puddles are
        self.timer = self.rng.uniform(*self.DURATION[kind])
        self.time = 0.0
        self.wind_x = self.wind_y = 0.0
        self.since_change = 99.0    # seconds since the weather started to change (for the HUD)

    def update(self, dt):
        self.time += dt
        self.since_change += dt
        if self.auto:
            self.timer -= dt
            if self.timer <= 0:
                self.kind = self.next_kind()
                self.timer = self.rng.uniform(*self.DURATION[self.kind])
                self.since_change = 0.0

        step = (self.CHANGE_SPEED if self.auto else self.QUICK_CHANGE) * dt
        # Clouds roll in before the rain starts and clear away after it stops:
        # it can only rain as hard as the clouds allow.
        self.clouds = move_towards(self.clouds, self.CLOUDS[self.kind], step * 1.2)
        most_rain = max(0.0, (self.clouds - 0.4) / 0.6)
        self.rain = min(move_towards(self.rain, self.RAIN[self.kind], step), most_rain)

        # The road gets wet quickly when it rains and dries slowly afterwards.
        # Puddles take longer to fill up, and even longer to dry up.
        quick = 1 if self.auto else 5
        wet_target = min(1.0, 0.6 + 0.5 * self.rain) if self.rain > 0.02 else 0.0
        puddle_target = 0.35 + 0.65 * self.rain if self.rain > 0.02 else 0.0
        wet_speed = 0.05 + 0.15 * self.rain if wet_target > self.wetness else 0.006
        puddle_speed = 0.02 if puddle_target > self.puddles else 0.004
        self.wetness = move_towards(self.wetness, wet_target, wet_speed * dt * quick)
        self.puddles = move_towards(self.puddles, puddle_target, puddle_speed * dt * quick)

        # Wind: blows the rain sideways a little, in slow gusts.
        gust = 0.6 + 0.4 * math.sin(self.time * 0.23) * math.sin(self.time * 0.071 + 1.0)
        strength = (30 + 120 * self.rain) * gust
        direction = 0.5 + 0.35 * math.sin(self.time * 0.013)
        self.wind_x = math.cos(direction) * strength
        self.wind_y = math.sin(direction) * strength

    def next_kind(self):
        """What the weather turns into next (it always goes through light rain)."""
        if self.kind == "light":
            return self.rng.choice(["clear", "heavy"])
        return "light"

    def set_now(self, kind):
        """Switch to this weather straight away and keep it (used when
        loading a saved game where the weather was picked with F)."""
        self.auto, self.kind = False, kind
        self.rain, self.clouds = self.RAIN[kind], self.CLOUDS[kind]
        raining = self.rain > 0
        self.wetness = min(1.0, 0.6 + 0.5 * self.rain) if raining else 0.0
        self.puddles = 0.35 + 0.65 * self.rain if raining else 0.0

    def choose_next(self):
        """The F key: clear -> light rain -> heavy rain -> changes by itself."""
        if self.auto:
            self.auto, self.kind = False, "clear"
        elif self.kind == "clear":
            self.kind = "light"
        elif self.kind == "light":
            self.kind = "heavy"
        else:
            self.auto = True
            self.timer = self.rng.uniform(*self.DURATION[self.kind])
        self.since_change = 0.0
        if self.auto:
            return "Weather changes by itself"
        return self.NAMES[self.kind]

    def describe(self):
        """A few words for the HUD, like "Light rain" or "Rain easing off"."""
        target = self.RAIN[self.kind]
        if self.rain < target - 0.03:
            return "Rain starting" if self.rain < 0.05 else "Rain getting heavier"
        if self.rain > target + 0.03:
            return "Rain stopping" if target == 0 else "Rain easing off"
        if self.kind == "clear" and self.clouds > self.CLOUDS["clear"] + 0.1:
            return "Clouds clearing"
        return self.NAMES[self.kind]


# ----------------------------------------------------------------------------
# The rain you can see
# ----------------------------------------------------------------------------

class RainEffects:
    MAX_DROPS = 280 if LITE else 460     # raindrops around the camera in the heaviest rain (fewer in the web version)
    NEAR_DEPTH = 20          # raindrops are only kept this far...
    FAR_DEPTH = 380          # ...to this far in front of the camera,
    TOP = 230                # and up to this height
    FALL_SPEED = 650         # how fast the drops fall (pixels per second)
    STREAK_TIME = 1 / 50     # each drop is drawn as the line it moves along in this time
    MAX_STREAK = 90          # (but never longer than this on screen)
    MAX_SPLASHES = 150
    SPLASH_DISTANCE = 320    # splashes further away than this are too small to see
    MAX_LENS_DROPS = 14
    GRID = 32                # size of the map squares used for quick lookups

    def __init__(self, building_rects, puddles, view_slope, screen_size, seed=3):
        self.rng = random.Random(seed)
        self.view_slope = view_slope
        self.screen_w, self.screen_h = screen_size
        self.drops = []           # each drop: [x, y, height, fall speed]
        self.splashes = []        # each splash: [x, y, age, lifetime, in a puddle?]
        self.lens_drops = []      # each drop on the lens: [x, y, radius, age, lifetime, slide speed]
        self.bands = ([], [])     # streaks to draw: (behind the car, in front of the car)
        self.lens_masks = {}
        self.camera_before = None
        self.camera_velocity = (0.0, 0.0)
        self.camera_turn = 0.0    # how fast the camera is turning (radians per second)
        self.wind = (0.0, 0.0)
        self.puddle_level = 0.0
        self.lens_timer = 0.0

        # Map squares inside buildings: no rain falls indoors.
        g = self.GRID
        self.indoors = set()
        for r in building_rects:
            for gx in range(r.left // g, r.right // g + 1):
                for gy in range(r.top // g, r.bottom // g + 1):
                    if r.collidepoint(gx * g + g // 2, gy * g + g // 2):
                        self.indoors.add((gx, gy))
        # Puddles listed by map square, to quickly find out if a drop landed in one.
        self.puddle_grid = {}
        for px, py, outline, threshold in puddles:
            radius = max(math.hypot(x, y) for x, y in outline) * 0.8
            for gx in range(int(px - radius) // g, int(px + radius) // g + 1):
                for gy in range(int(py - radius) // g, int(py + radius) // g + 1):
                    self.puddle_grid.setdefault((gx, gy), []).append((px, py, radius, threshold))

    # ------------------------------------------------------------------
    # Moving the rain
    # ------------------------------------------------------------------

    def update(self, dt, weather, camera, car_speed):
        """Move the raindrops, splashes and lens drops (once per game update)."""
        if dt <= 0:
            return
        # How the camera moved since last time: the streaks are drawn relative to it.
        if self.camera_before:
            x, y, angle = self.camera_before
            jump = math.hypot(camera.x - x, camera.y - y)
            if jump > 200:
                self.drops.clear()          # the car was reset: start again around it
                self.camera_velocity = (0.0, 0.0)
            else:
                self.camera_velocity = ((camera.x - x) / dt, (camera.y - y) / dt)
            self.camera_turn = math.radians((camera.angle - angle + 180) % 360 - 180) / dt
        self.camera_before = (camera.x, camera.y, camera.angle)
        self.wind = (weather.wind_x, weather.wind_y)
        self.puddle_level = weather.puddles
        rng = self.rng

        # More drops the harder it rains.
        wanted = int(self.MAX_DROPS * weather.rain ** 0.8)
        while len(self.drops) < wanted:
            drop = [0.0, 0.0, 0.0, 1.0]
            self.place(drop, camera, rng.random() * self.TOP)
            self.drops.append(drop)
        del self.drops[wanted:]

        fall = self.FALL_SPEED * dt
        wind_x, wind_y = weather.wind_x * dt, weather.wind_y * dt
        for drop in self.drops:
            drop[0] += wind_x
            drop[1] += wind_y
            drop[2] -= fall * drop[3]
            if drop[2] <= 0:                # it hit the ground
                if len(self.splashes) < self.MAX_SPLASHES and rng.random() < 0.55:
                    self.add_splash(drop[0], drop[1], camera)
                self.place(drop, camera, self.TOP * (0.9 + 0.1 * rng.random()))

        for splash in self.splashes:
            splash[2] += dt
        self.splashes = [s for s in self.splashes if s[2] < s[3]]
        self.update_lens(dt, weather, car_speed)

    def place(self, drop, camera, height):
        """Put a drop at a random spot in front of the camera (not inside a building)."""
        rng = self.rng
        g = self.GRID
        near2, far2 = self.NEAR_DEPTH ** 2, self.FAR_DEPTH ** 2
        for _ in range(5):
            # The view gets wider further away, so put more drops there to
            # keep the rain evenly spread.
            depth = math.sqrt(near2 + (far2 - near2) * rng.random())
            side = (2 * rng.random() - 1) * (depth * self.view_slope + 30)
            x = camera.x + camera.fx * depth + camera.rx * side
            y = camera.y + camera.fy * depth + camera.ry * side
            if (int(x) // g, int(y) // g) not in self.indoors:
                break
        drop[0], drop[1], drop[2], drop[3] = x, y, height, 0.85 + 0.3 * rng.random()

    def add_splash(self, x, y, camera):
        depth = (x - camera.x) * camera.fx + (y - camera.y) * camera.fy
        if depth < 40 or depth > self.SPLASH_DISTANCE:
            return
        if (int(x) // self.GRID, int(y) // self.GRID) in self.indoors:
            return
        in_puddle = self.in_puddle(x, y)
        self.splashes.append([x, y, 0.0, 0.5 if in_puddle else 0.17, in_puddle])

    def in_puddle(self, x, y):
        level = self.puddle_level
        for px, py, radius, threshold in self.puddle_grid.get((int(x) // self.GRID, int(y) // self.GRID), ()):
            if level > threshold:
                fill = (level - threshold) / (1 - threshold)
                if math.hypot(x - px, y - py) < radius * (0.4 + 0.6 * fill):
                    return True
        return False

    def update_lens(self, dt, weather, car_speed):
        """Drops land on the camera lens, sit there a while, then slide off.
        Driving fast makes more of them hit, but blows them away quicker."""
        rng = self.rng
        speed = abs(car_speed)
        self.lens_timer += dt * weather.rain * (0.8 + speed / 300)
        while self.lens_timer >= 1:
            self.lens_timer -= 1
            if len(self.lens_drops) < self.MAX_LENS_DROPS * min(1.0, 0.3 + weather.rain):
                life = rng.uniform(2.5, 6.0) / (1 + speed / 250)
                self.lens_drops.append([rng.uniform(30, self.screen_w - 30), rng.uniform(20, self.screen_h - 60),
                                        rng.uniform(4.5, 11.0), 0.0, life, rng.uniform(-4, 14)])
        for drop in self.lens_drops:
            drop[3] += dt
            if drop[3] > 0.6:     # after a moment the drop starts to run down the lens
                drop[1] += (max(0.0, drop[5]) + speed * 0.05) * dt
        self.lens_drops = [d for d in self.lens_drops if d[3] < d[4] and d[1] < self.screen_h + 20]

    # ------------------------------------------------------------------
    # Drawing the rain
    # ------------------------------------------------------------------

    def prepare(self, renderer, car_distance):
        """Work out each raindrop's streak on screen and how much light catches it.

        Called by the renderer once the road's light map is ready. Drops further
        away than the car go in one list (drawn before the car, so the car hides
        them) and nearer drops in another (drawn after it).
        """
        behind, in_front = [], []
        self.bands = (behind, in_front)
        if not self.drops:
            return
        cam = renderer.camera
        camera_x, camera_y = cam.x, cam.y
        fx, fy, rx, ry = cam.fx, cam.fy, cam.rx, cam.ry
        center_x = renderer.cx
        slope = self.view_slope
        width, height = self.screen_w, self.screen_h
        light_map = renderer.light_map
        last_col, last_row = light_map.get_width() - 1, light_map.get_height() - 1
        s = LIGHT_MAP_SCALE

        # How far a drop moves (compared to the camera) while its streak is drawn.
        t = self.STREAK_TIME
        move_x = (self.wind[0] - self.camera_velocity[0]) * t
        move_y = (self.wind[1] - self.camera_velocity[1]) * t
        move_depth = move_x * fx + move_y * fy
        move_side = move_x * rx + move_y * ry
        fall = self.FALL_SPEED * t
        turn_px = self.camera_turn * t * FOCAL     # turning the camera smears the rain sideways
        max_len = self.MAX_STREAK
        max_len2 = max_len * max_len
        near_depth, far_depth = self.NEAR_DEPTH, self.FAR_DEPTH
        out_depth = far_depth + 30
        ground_row = FOCAL * CAMERA_HEIGHT / s     # (used to find the road under a drop)
        get_light = light_map.get_at
        add_behind, add_in_front = behind.append, in_front.append

        light_map.lock()
        for drop in self.drops:
            x, y, h, speed = drop
            dx, dy = x - camera_x, y - camera_y
            depth = dx * fx + dy * fy
            side = dx * rx + dy * ry
            if depth < near_depth or depth > out_depth or abs(side) > depth * slope + 50:
                self.place(drop, cam, self.rng.random() * self.TOP)   # it drifted out of view
                continue
            k = FOCAL / depth
            head_x = center_x + side * k
            head_y = HORIZON_Y + (CAMERA_HEIGHT - h) * k
            # The tail is where the drop was a moment ago.
            tail_depth = depth - move_depth
            if tail_depth < NEAR:
                tail_depth = NEAR
            tk = FOCAL / tail_depth
            tail_x = center_x + (side - move_side) * tk - turn_px
            tail_y = HORIZON_Y + (CAMERA_HEIGHT - h - fall * speed) * tk
            lx, ly = head_x - tail_x, head_y - tail_y
            length2 = lx * lx + ly * ly
            if length2 > max_len2:
                cut = max_len / math.sqrt(length2)
                tail_x, tail_y = head_x - lx * cut, head_y - ly * cut
            if ((head_x < 0 and tail_x < 0) or (head_x >= width and tail_x >= width)
                    or (head_y < 0 and tail_y < 0) or (head_y >= height and tail_y >= height)):
                continue

            # The light falling on the road under the drop lights the drop too.
            col = int(head_x / s)
            if col < 0:
                col = 0
            elif col > last_col:
                col = last_col
            row = int(ground_row / depth)
            r, g, b, _ = get_light((col, row if row < last_row else last_row))
            # Very close drops are out of focus and far ones fade into the dark;
            # drops high above the road catch less of the light below them.
            k = 0.62 * (1 - 0.55 * depth / far_depth) * (1 - 0.55 * (h / 170 if h < 170 else 1.0))
            if depth < 60:
                k *= (depth - near_depth) / (60 - near_depth)
            streak = (head_x, head_y, tail_x, tail_y,
                      (int(r * k) + 5, int(g * k) + 6, int(b * k) + 9), 2 if depth < 85 else 1)
            if depth < car_distance:
                add_in_front(streak)
            else:
                add_behind(streak)
        light_map.unlock()

    def draw_band(self, screen, index):
        """Draw one band of raindrops (0 = behind the car, 1 = in front of it).

        Each streak brightens whatever is behind it, like light catching a drop.
        """
        streaks = self.bands[index]
        if not streaks:
            return
        width, height = screen.get_size()
        get_at = screen.get_at
        line = pygame.draw.line
        screen.lock()
        last_x, last_y = width - 1, height - 1
        for head_x, head_y, tail_x, tail_y, (ar, ag, ab), thickness in streaks:
            # What's behind the middle of the streak (or the nearest spot on screen).
            mx, my = int((head_x + tail_x) * 0.5), int((head_y + tail_y) * 0.5)
            mx = 0 if mx < 0 else (last_x if mx > last_x else mx)
            my = 0 if my < 0 else (last_y if my > last_y else my)
            br, bg, bb, _ = get_at((mx, my))
            color = (min(255, br + ar), min(255, bg + ag), min(255, bb + ab))
            line(screen, color, (head_x, head_y), (tail_x, tail_y), thickness)
        screen.unlock()

    def draw_splashes(self, screen, renderer):
        """Tiny splashes where drops hit the road, and spreading rings in puddles.
        Like the rest of the road, you only see them where there's light."""
        if not self.splashes:
            return
        cam = renderer.camera
        light_map = renderer.light_map
        last_col, last_row = light_map.get_width() - 1, light_map.get_height() - 1
        s = LIGHT_MAP_SCALE
        width, height = screen.get_size()
        light_map.lock()
        screen.lock()
        for x, y, age, life, in_puddle in self.splashes:
            dx, dy = x - cam.x, y - cam.y
            depth = dx * cam.fx + dy * cam.fy
            if depth < 40:
                continue
            k = FOCAL / depth
            sx = renderer.cx + (dx * cam.rx + dy * cam.ry) * k
            sy = HORIZON_Y + CAMERA_HEIGHT * k
            if not (0 <= sx < width and 0 <= sy < height):
                continue
            t = age / life
            radius = (2.0 + 9.0 * t) if in_puddle else (1.2 + 3.5 * t)
            rw = radius * k
            rh = rw * CAMERA_HEIGHT / depth          # circles on the road look squashed
            r, g, b, _ = light_map.get_at((min(int(sx / s), last_col), min(int((sy - HORIZON_Y) / s), last_row)))
            bright = (1 - t) * (0.55 if in_puddle else 0.9)
            br, bg, bb, _ = screen.get_at((int(sx), int(sy)))
            color = (min(255, br + int(r * bright)), min(255, bg + int(g * bright)), min(255, bb + int(b * bright)))
            if rh < 1.5:
                pygame.draw.line(screen, color, (sx - rw, sy), (sx + rw, sy))
            else:
                pygame.draw.ellipse(screen, color, (sx - rw, sy - rh, rw * 2, rh * 2), 1)
        screen.unlock()
        light_map.unlock()

    def lens_mask(self, radius):
        """The shape of a drop on the lens: see-through at the edge, with a
        darker rim along the bottom (where a real drop bends the light most)."""
        mask = self.lens_masks.get(radius)
        if mask is None:
            size = radius * 2
            mask = pygame.Surface((size, size), pygame.SRCALPHA)
            for y in range(size):
                for x in range(size):
                    dx, dy = (x + 0.5 - radius) / radius, (y + 0.5 - radius) / radius
                    d = math.sqrt(dx * dx + dy * dy)
                    if d >= 1:
                        continue
                    alpha = 205 if d < 0.7 else int(205 * (1 - (d - 0.7) / 0.3))
                    rim = max(0.0, d - 0.55) * max(0.0, dy + 0.2) * 2.2   # darker towards the bottom edge
                    shade = int(255 * max(0.45, 1 - rim))
                    mask.set_at((x, y), (shade, shade, shade, alpha))
            self.lens_masks[radius] = mask
        return mask

    def draw_lens(self, screen):
        """Raindrops on the camera lens. Each one shows a tiny upside-down
        picture of what's behind it (that's how a real water drop bends light),
        with a small glint on top."""
        if not self.lens_drops:
            return
        screen_rect = screen.get_rect()
        for x, y, radius, age, life, _ in self.lens_drops:
            fade = min(1.0, age / 0.2, (life - age) / 0.8)
            if fade < 0.05:
                continue
            r = int(radius)
            area = pygame.Rect(0, 0, r * 5, r * 5)
            area.center = (int(x), int(y))
            area = area.clip(screen_rect)
            if area.width < 4 or area.height < 4:
                continue
            image = pygame.transform.smoothscale(screen.subsurface(area), (r * 2, r * 2))
            image = pygame.transform.flip(image, True, True).convert_alpha()
            image.blit(self.lens_mask(r), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
            if fade < 1:
                image.set_alpha(int(255 * fade))
            screen.blit(image, (int(x) - r, int(y) - r))
            glint, size = int(90 * fade), max(1, r // 4)     # a tiny glint of light on top
            screen.fill((glint, glint, glint), (int(x - r * 0.35), int(y - r * 0.45), size, size),
                        special_flags=pygame.BLEND_RGB_ADD)
