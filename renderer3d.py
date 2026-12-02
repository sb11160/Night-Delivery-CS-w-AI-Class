"""
Pseudo-3D renderer for Night Deliveries
=======================================
The game itself still works in 2D. The car, buildings, roads and delivery
spots all have flat (x, y) positions on a city map, exactly like the
top-down version, so the driving, crashes and missions didn't change.

This file only changes how that map is DRAWN. A camera floats behind the
car, a little above the road, and every point is "projected" onto the
screen: the further away something is, the smaller it gets and the closer
it moves to the horizon. For a point that is `depth` in front of the
camera, `side` to its right and `height` above the road:

    screen_x = center_x  + FOCAL * side / depth
    screen_y = horizon_y + FOCAL * (CAMERA_HEIGHT - height) / depth

Buildings are boxes standing on the map, and the car is built from a few
3D boxes. Everything is drawn back to front (far things first), so nearer
things cover the ones behind them. This is called the "painter's algorithm".

Lighting
--------
The road is lit the way real light works. It is first drawn in its fully lit
colors, then MULTIPLIED by a "light map": a picture of how much light lands
on each part of the road. The light map starts out almost black (just a bit
of blue moonlight), then the headlights, streetlights, shop windows and brake
lights are painted into it as soft glowing shapes. Where the light map is
bright the road shows up; everywhere else stays dark.

Things that give off their own light (windows, lamps, tail lights) are drawn
bright on purpose, and soft glows are ADDED on top of them. Distant things
fade into a dark haze, and the corners of the screen are darkened a little
(a "vignette") to make it feel like a camera at night.

Driving effects
---------------
The car's body leans on its springs (it dips forwards when braking and leans
out in corners), and the front wheels turn with the steering. When the tires
skid they leave dark rubber marks on the road (drawn before the light map,
so you only see them where there's light) and puffs of tire smoke.

Weather
-------
weather.py says how rainy, cloudy and wet it is, and draws the falling rain.
This file draws everything else: a cloudy sky that hides the moon, thicker
haze in the distance, puddles, and reflections in the wet road. Reflections
are soft streaks of light painted into their own half-size picture, which is
dimmed where the road is only damp, brightened in puddles, and then ADDED to
the road before the buildings and the car are drawn on top.

Traffic and the garage ("extras")
---------------------------------
traffic.py draws the other cars and the traffic lights, and garage.py draws
the garage's neon sign and the bay in front of it. The renderer asks each of
these "extras" to add its lights to the light map (light_road) and to the
reflections (reflect), to paint its markings on the road (draw_road_marks),
and to add the things that stand up off the road to the list of things drawn
far to near (add_items). An extra only needs the parts it uses.
"""

import math
import os
import random
import sys
from collections import deque, namedtuple

import pygame

# The web version (made with pygbag) runs Python inside a web browser, about
# four times slower than on a computer. There, to keep it smooth enough to
# drive, the 3D view is drawn at three-quarter size (768 x 540) and smoothly
# stretched to fill the screen (the writing on top, and the name tags over
# places, are drawn at full size, so they stay sharp), and the city is drawn
# less far into the distance (the fog closes in sooner). Setting
# NIGHT_DELIVERIES_LITE=1 does the same on a computer.
LITE = sys.platform == "emscripten" or bool(os.environ.get("NIGHT_DELIVERIES_LITE"))
# The size the 3D view is drawn at, compared to the screen (1 = full size).
# NIGHT_DELIVERIES_SCALE can set it, to try other sizes. (Measured in a
# browser: half size ran at 30 frames a second but looked pixelated; 3/4 runs
# at about 24 and looks much smoother.)
RENDER_SCALE = float(os.environ.get("NIGHT_DELIVERIES_SCALE", 0.75 if LITE else 1))
# How a smaller view is stretched to fill the screen: "scale2x" (doubles the
# size and smooths the edges without blurring: only for exactly half size),
# "smooth" (softer) or "pixels" (blocky). NIGHT_DELIVERIES_STRETCH can set it.
STRETCH = os.environ.get("NIGHT_DELIVERIES_STRETCH", "scale2x" if RENDER_SCALE == 0.5 else "smooth")

# ----------------------------------------------------------------------------
# Camera settings
# ----------------------------------------------------------------------------
FOCAL = 560               # bigger = more zoomed in
HORIZON_Y = 290           # screen row where the road meets the sky
CAMERA_HEIGHT = 58        # how high above the road the camera floats
CAMERA_DISTANCE = 135     # how far behind the car the camera sits
CAMERA_TURN_SPEED = 5.0   # how quickly the camera swings round behind the car
NEAR = 6.0                # anything closer than this to the camera is cut off

VIEW_DISTANCE = 2000      # buildings further than this aren't drawn
GROUND_DISTANCE = 1500    # sidewalks and pools of light further than this aren't drawn
MARKING_DISTANCE = 800    # road stripes further than this aren't drawn (too dark and small to see)
COVERED_GROUND_DISTANCE = 450   # ground under buildings further than this isn't drawn
WINDOW_DISTANCE = 1150    # building windows further than this aren't drawn
LAMP_DISTANCE = 1300      # streetlights further than this aren't drawn
LAMP_HAZE_DISTANCE = 800  # the soft haze around a streetlight is only drawn closer than this
REFLECTION_DISTANCE = 900
LIGHT_MAP_SCALE = 2       # the light map is drawn at half size (light is soft anyway)
FOCAL, HORIZON_Y = round(FOCAL * RENDER_SCALE), round(HORIZON_Y * RENDER_SCALE)   # (to match the view's size)
if LITE:
    VIEW_DISTANCE, GROUND_DISTANCE, MARKING_DISTANCE = 1250, 950, 550
    WINDOW_DISTANCE, LAMP_DISTANCE, LAMP_HAZE_DISTANCE, REFLECTION_DISTANCE = 700, 850, 450, 450

# ----------------------------------------------------------------------------
# Lights
# ----------------------------------------------------------------------------
LAMP_HEIGHT = 78          # height of a streetlight
LAMP_ARM = 20             # how far the light hangs out over the road
POOL_RADIUS = 100         # size of the pool of light under a streetlight
HEADLIGHT_REACH = 400     # how far the headlights reach down the road
HEADLIGHT_SPREAD = 150    # how wide the headlight beam gets at the far end
BEACON_HEIGHT = 320       # height of the beam of light over a delivery marker
MARKER_RADIUS = 45        # matches ARRIVE_RADIUS in main.py

# ----------------------------------------------------------------------------
# Driving effects
# ----------------------------------------------------------------------------
SKID_MARK_DISTANCE = 700  # skid marks further than this aren't drawn
MAX_SKID_MARKS = 900      # the oldest marks disappear after this many
SKID_MARK_WIDTH = 5
MAX_SMOKE = 40            # most puffs of tire smoke at once
BODY_PIVOT_HEIGHT = 8     # the car's body tilts around this height

# ----------------------------------------------------------------------------
# Weather (see weather.py)
# ----------------------------------------------------------------------------
# The weather when none is given: a clear, dry night.
DRY_NIGHT = namedtuple("WeatherState", "rain clouds wetness puddles")(0.0, 0.1, 0.0, 0.0)
WINDOW_REFLECT_DISTANCE = 350 if LITE else 650   # lit windows further than this don't show in the wet road
# Rain makes distant things fade sooner: the fog acts as if they were this
# many times further away. The road's haze is made ready at these levels.
FOG_LEVELS = (1.0, 1.45, 1.9, 2.35)

# How bright the lights are this frame (sent in by the game).
CarLights = namedtuple("CarLights", "headlights brake reversing")

# ----------------------------------------------------------------------------
# Colors
# ----------------------------------------------------------------------------
SKY_TOP = (1, 1, 6)
FOG_COLOR = (20, 15, 28)          # far away things fade into this color
SKYLINE_COLOR = (9, 8, 16)        # far-off buildings painted on the sky
AMBIENT_LIGHT = (40, 44, 66)      # dim blue moonlight that reaches everything
CAR_AMBIENT = (0.42, 0.45, 0.62)  # the same moonlight, for the car's paint

SODIUM = (255, 160, 60)           # classic orange street lamps
LED = (200, 215, 255)             # a few newer, white-blue lamps
WINDOW_COLORS = [(255, 200, 110), (255, 226, 160), (255, 180, 90), (190, 215, 255)]
TV_COLOR = (110, 150, 255)        # windows lit by a TV flicker blue
SHOPFRONT_COLORS = [(255, 170, 90), (120, 230, 255), (255, 120, 170)]
LAMP_POST_COLOR = (44, 46, 54)
TRUNK_COLOR = (30, 22, 18)
HEADLIGHT_LIGHT = (240, 230, 205)

CAR_COLORS = {
    "body": (205, 38, 44),
    "trim": (28, 28, 34),
    "glass": (30, 42, 62),
    "tire": (16, 16, 18),
    "rim": (125, 125, 135),
    "grille": (20, 20, 24),
}
# Parts of the car that give off their own light (not darkened at night).
GLOWING_PARTS = {"tail", "brake3", "reverse", "head", "plate"}
TAIL_DIM, TAIL_BRIGHT = (150, 20, 24), (255, 45, 45)
BRAKE3_OFF, BRAKE3_ON = (50, 10, 12), (255, 50, 50)
REVERSE_OFF, REVERSE_ON = (70, 70, 76), (240, 240, 255)
OVERCAST_TOP = (5, 5, 8)         # a cloudy sky overhead...
OVERCAST_GLOW = (40, 31, 33)     # ...lit from below by the city near the horizon
RAIN_FOG_COLOR = (33, 31, 38)    # distant things fade into this in heavy rain
PUDDLE_COLOR = (21, 23, 30)      # standing water (before lighting)
SKID_COLOR = (30, 30, 34)        # rubber left on the road (before lighting)
SMOKE_COLOR = (34, 34, 40)       # tire smoke in moonlight
RED_SMOKE_COLOR = (66, 20, 22)   # tire smoke lit up by the brake lights


# ----------------------------------------------------------------------------
# Small helpers
# ----------------------------------------------------------------------------

def lerp_color(a, b, t):
    """Blend from color a (t=0) to color b (t=1)."""
    return (int(a[0] + (b[0] - a[0]) * t),
            int(a[1] + (b[1] - a[1]) * t),
            int(a[2] + (b[2] - a[2]) * t))


def shade(color, amount):
    """Make a color darker (amount < 1) or brighter (amount > 1)."""
    return (min(255, int(color[0] * amount)),
            min(255, int(color[1] * amount)),
            min(255, int(color[2] * amount)))


def lit_color(color, boost=2.8):
    """A surface's color when fully lit. The light map then darkens it."""
    return shade(color, min(boost, 255 / max(1, max(color))))


def fog_amount(depth):
    """0 = right in front of the camera, 1 = completely lost in the haze."""
    t = depth / VIEW_DISTANCE
    if t <= 0:
        return 0.0
    if t >= 1:
        return 1.0
    return t ** 1.3


def make_glow(radius, color):
    """A round, soft light that is brightest in the middle.

    Lights are drawn with "additive" blending: the light's color is added to
    whatever is underneath, so black means "no light" and brighter colors
    brighten the scene.
    """
    surf = pygame.Surface((radius * 2, radius * 2))
    surf.fill((0, 0, 0))
    for r in range(radius, 0, -2):
        strength = (1 - r / radius) ** 2   # 0 at the edge, near 1 in the middle
        pygame.draw.circle(surf, shade(color, strength), (radius, radius), r)
    return surf


def glow_levels(radius, color, strengths=(1.0, 0.6, 0.3)):
    """The same glow at a few strengths (used for near, middle and far away)."""
    return [make_glow(radius, shade(color, s)) for s in strengths]


def make_beam(color, width=40, height=200):
    """A soft vertical beam of light, brightest at the bottom and center."""
    surf = pygame.Surface((width, height))
    half = width / 2
    for y in range(height):
        up = (y / height) ** 1.5
        for x in range(width):
            across = max(0.0, 1 - abs(x + 0.5 - half) / half) ** 1.5
            surf.set_at((x, y), shade(color, 0.8 * up * across))
    return surf


def make_panorama(screen_w, rng):
    """The sky all the way around: stars, a moon and a far-off skyline.

    It is 360 degrees wide, so as the camera turns we just slide it sideways.
    A second, cloudy version (no stars or moon, and the clouds lit orange-brown
    from below by the city) is faded in when it rains. Both have the same skyline.
    """
    fov = 2 * math.degrees(math.atan((screen_w / 2) / FOCAL))
    px_per_degree = screen_w / fov
    width = int(360 * px_per_degree)
    surf = pygame.Surface((width, HORIZON_Y))
    cloudy = pygame.Surface((width, HORIZON_Y))
    for y in range(HORIZON_Y):
        t = (y / (HORIZON_Y - 1)) ** 2.6
        pygame.draw.line(surf, lerp_color(SKY_TOP, FOG_COLOR, t), (0, y), (width, y))
        t = (y / (HORIZON_Y - 1)) ** 1.8
        pygame.draw.line(cloudy, lerp_color(OVERCAST_TOP, OVERCAST_GLOW, t), (0, y), (width, y))

    # Soft lighter and darker patches in the clouds. (They have their own random
    # numbers, so the rest of the city is still built exactly the same.)
    cloud_rng = random.Random(4)
    patch = make_glow(32, (10, 8, 8))
    for _ in range(width // 45):
        size = (cloud_rng.randint(120, 320), cloud_rng.randint(20, 60))
        x, y = cloud_rng.randrange(width), cloud_rng.randint(0, HORIZON_Y - 70)
        image = pygame.transform.smoothscale(patch, size)
        flag = pygame.BLEND_RGB_ADD if cloud_rng.random() < 0.6 else pygame.BLEND_RGB_SUB
        for wrap in (0, -width):          # the sky wraps round, so the patches do too
            cloudy.blit(image, (x + wrap - size[0] // 2, y), special_flags=flag)

    # City light washes out most stars, so there are only a few faint ones.
    for _ in range(int(width * 0.05)):
        x, y = rng.randrange(width), rng.randrange(int(HORIZON_Y * 0.75))
        b = int(rng.randint(50, 190) * (1 - y / HORIZON_Y))
        surf.set_at((x, y), (b, b, min(255, b + 25)))

    moon_x, moon_y = int(width * 0.32), 64
    halo = make_glow(46, (26, 26, 30))
    surf.blit(halo, halo.get_rect(center=(moon_x, moon_y)), special_flags=pygame.BLEND_RGB_ADD)
    pygame.draw.circle(surf, (225, 222, 200), (moon_x, moon_y), 17)
    sky_at_moon = lerp_color(SKY_TOP, FOG_COLOR, (moon_y / HORIZON_Y) ** 2.6)
    pygame.draw.circle(surf, sky_at_moon, (moon_x + 8, moon_y - 5), 15)   # crescent

    # The skyline, on both skies (a little hazier on the cloudy one).
    hazy_skyline = lerp_color(SKYLINE_COLOR, OVERCAST_GLOW, 0.3)
    x = 0
    while x < width:
        bw, bh = rng.randint(18, 70), rng.randint(14, 85)
        pygame.draw.rect(surf, SKYLINE_COLOR, (x, HORIZON_Y - bh, bw, bh))
        pygame.draw.rect(cloudy, hazy_skyline, (x, HORIZON_Y - bh, bw, bh))
        for _ in range(bw * bh // 140):
            if rng.random() < 0.4:
                wx = x + rng.randint(2, max(2, bw - 3))
                wy = HORIZON_Y - rng.randint(3, max(3, bh - 2))
                surf.set_at((wx, wy), (85, 66, 36))
                cloudy.set_at((wx, wy), (64, 50, 34))
        x += bw + rng.randint(0, 5)
        if rng.random() < 0.05:   # a red light blinking on top of a tower
            pygame.draw.circle(surf, (140, 20, 20), (x - bw // 2, HORIZON_Y - bh - 2), 1)
            pygame.draw.circle(cloudy, (110, 22, 22), (x - bw // 2, HORIZON_Y - bh - 2), 1)
    return surf.convert(), cloudy.convert(), px_per_degree


def make_sky_sheens(width, rows=40):
    """The glow of the sky reflected in the far end of a wet road. (Looking
    along a wet road at a low angle, it reflects much more, like a mirror.)
    Made at four strengths, for a clear sky up to a cloudy one."""
    sheens = []
    for strength in (0.3, 0.55, 0.8, 1.0):
        surf = pygame.Surface((width, rows))
        for row in range(rows):
            surf.fill(shade(OVERCAST_GLOW, 0.9 * strength * (1 - row / rows) ** 2), (0, row, width, 1))
        sheens.append(surf)
    return sheens


def make_ground_layers(screen_w, screen_h, fog_scale=1.0, fog_color=FOG_COLOR):
    """Two layers for the road, worked out once, row by row.

    Every row of the screen below the horizon is a fixed distance away, so we
    know how much moonlight reaches it and how much haze is in front of it.
    The moonlight layer is the starting point of the (half-size) light map.
    In rain the haze is thicker (fog_scale) and a lighter color.
    """
    height = screen_h - HORIZON_Y
    s = LIGHT_MAP_SCALE
    moonlight = pygame.Surface((screen_w // s, height // s))
    haze = pygame.Surface((screen_w, height))
    hazy_rows = 1
    for row in range(height):
        depth = FOCAL * CAMERA_HEIGHT / (row + 0.5)
        f = fog_amount(depth * fog_scale)
        color = shade(fog_color, f)
        haze.fill(color, (0, row, screen_w, 1))
        if color != (0, 0, 0):
            hazy_rows = row + 1
        if row % s == 0:
            moonlight.fill(shade(AMBIENT_LIGHT, 1 - f), (0, row // s, screen_w // s, 1))
    # The haze is added to the road, and near the camera there's none at all,
    # so only the rows that have some are kept (less to add up every frame).
    return moonlight, haze.subsurface((0, 0, screen_w, hazy_rows)).copy()


def make_vignette(screen_w, screen_h):
    """Darker corners, like looking through a camera lens at night."""
    small_w, small_h = 64, 45
    small = pygame.Surface((small_w, small_h))
    for y in range(small_h):
        for x in range(small_w):
            dx = (x + 0.5) / (small_w / 2) - 1
            dy = (y + 0.5) / (small_h / 2) - 1
            r = min(1.0, math.sqrt(dx * dx + dy * dy) / 1.3)
            v = int(255 * (1 - 0.5 * r ** 2.4))
            small.set_at((x, y), (v, v, v))
    return pygame.transform.smoothscale(small, (screen_w, screen_h))


SIZE_STEP = math.log(1.08)


def round_size(v):
    """Round a size to the nearest step of about 8% (small sizes exactly)."""
    if v < 12:
        return max(2, int(v))
    return int(math.exp(round(math.log(v) / SIZE_STEP) * SIZE_STEP))


def ray_hits_rect(ox, oy, dx, dy, rect):
    """How far along a ray (from ox, oy going dx, dy) it first hits a rectangle."""
    t_near, t_far = 0.0, math.inf
    for origin, direction, low, high in ((ox, dx, rect.left, rect.right),
                                         (oy, dy, rect.top, rect.bottom)):
        if abs(direction) < 1e-9:
            if origin < low or origin > high:
                return None
            continue
        t1, t2 = (low - origin) / direction, (high - origin) / direction
        if t1 > t2:
            t1, t2 = t2, t1
        t_near, t_far = max(t_near, t1), min(t_far, t2)
        if t_near > t_far:
            return None
    return t_near


# ----------------------------------------------------------------------------
# Camera
# ----------------------------------------------------------------------------

class Camera:
    """Floats behind the car and swings round smoothly when the car turns."""

    def __init__(self):
        self.x = self.y = 0.0
        self.distance = CAMERA_DISTANCE
        self.set_angle(0.0)

    def set_angle(self, angle):
        self.angle = angle % 360
        rad = math.radians(self.angle)
        self.fx, self.fy = math.cos(rad), -math.sin(rad)   # forward direction
        self.rx, self.ry = -self.fy, self.fx               # direction to the right

    def follow(self, car, dt, blocked, snap=False):
        """Move behind the car. `blocked(x, y)` says if a spot is inside a wall."""
        if snap:
            self.set_angle(car.angle)
        else:
            turn = (car.angle - self.angle + 180) % 360 - 180   # shortest way round
            self.set_angle(self.angle + turn * min(1.0, dt * CAMERA_TURN_SPEED))

        # Don't put the camera inside a building: move it closer to the car.
        wanted = CAMERA_DISTANCE
        while wanted > 30 and blocked(car.x - self.fx * wanted, car.y - self.fy * wanted):
            wanted -= 10
        if snap or wanted < self.distance:
            self.distance = wanted
        else:
            self.distance += (wanted - self.distance) * min(1.0, dt * 3)
        self.x = car.x - self.fx * self.distance
        self.y = car.y - self.fy * self.distance

    def to_camera(self, x, y, h=0.0):
        """Map position -> (side, depth, height) as seen from the camera."""
        dx, dy = x - self.x, y - self.y
        return (dx * self.rx + dy * self.ry, dx * self.fx + dy * self.fy, h)


# ----------------------------------------------------------------------------
# Streetlights
# ----------------------------------------------------------------------------

class StreetLamp:
    def __init__(self, x, y, dx, dy, rng):
        self.x, self.y = x, y                                      # bottom of the pole
        self.hx, self.hy = x + dx * LAMP_ARM, y + dy * LAMP_ARM    # the light itself
        self.px, self.py = x + dx * 34, y + dy * 34                # middle of its pool of light
        self.color = SODIUM if rng.random() < 0.8 else LED
        self.faulty = rng.random() < 0.04    # a few old lamps sputter
        self.phase = rng.random() * 10

    def brightness(self, time):
        if not self.faulty:
            return 1.0
        wave = (math.sin(time * 13 + self.phase) + math.sin(time * 7.7 + self.phase * 1.7)
                + math.sin(time * 2.1 + self.phase * 0.3))
        return 0.15 if wave > 1.6 else 1.0


# ----------------------------------------------------------------------------
# Buildings
# ----------------------------------------------------------------------------

def make_windows(length, height, rng):
    """Lit windows for one wall: (start, end, bottom, top, color, tv_phase).

    start and end are fractions (0 to 1) of the way along the wall. It's 2 AM,
    so most windows are dark, and dark windows aren't stored at all. A few
    windows flicker blue from a TV (tv_phase is None for the rest).
    Also returns the color of the lit shop window at street level, if any.
    """
    windows = []
    cols = int((length - 12) // 22)
    floors = int((height - 24) // 26)
    if cols < 1:
        return windows, None
    margin = (length - cols * 22) / 2
    for floor in range(floors):
        chance = rng.choice([0.04, 0.18, 0.3, 0.45])   # some floors are all asleep
        bottom = 30 + floor * 26
        for c in range(cols):
            if rng.random() < chance:
                start = margin + c * 22 + 6
                tv = rng.random() < 0.12
                color = TV_COLOR if tv else rng.choice(WINDOW_COLORS)
                windows.append((start / length, (start + 10) / length, bottom, bottom + 12,
                                color, rng.random() * 10 if tv else None))
    shop = None
    if rng.random() < 0.3:
        shop = rng.choice(SHOPFRONT_COLORS)
        windows.append((0.08, 0.92, 4, 17, shop, None))
    return windows, shop


def reflection_columns(windows):
    """The lit windows near the ground, for their reflections in the wet road.

    For each column of windows, only the lowest lit one is used: higher
    windows reflect so far down the road that a wet road smears them away.
    Returns (start, end, bottom, top, color, is it a shop front?).
    """
    lowest = {}
    for u0, u1, h0, h1, color, _ in windows:
        if h0 <= 60 and ((u0, u1) not in lowest or h0 < lowest[(u0, u1)][0]):
            lowest[(u0, u1)] = (h0, h1, color)
    return [(u0, u1, h0, h1, color, h1 < 20) for (u0, u1), (h0, h1, color) in lowest.items()]


class Wall:
    def __init__(self, a, b, normal, brightness, color, windows):
        self.ax, self.ay = a
        self.bx, self.by = b
        self.nx, self.ny = normal          # points out of the building
        self.color = shade(color, brightness)
        self.edge = shade(color, brightness * 1.6)
        self.windows = windows
        self.reflections = reflection_columns(windows)


class Building:
    """A box standing on the map, with lit windows on its walls."""

    def __init__(self, rect, color, height, rng):
        self.rect = rect
        self.height = height
        self.shop_lights = []      # light spilling from shop windows onto the sidewalk
        wall_color = shade(color, 0.85)
        l, t, r, b = rect.left, rect.top, rect.right, rect.bottom
        # Each wall faces a different way, so give each its own brightness.
        sides = [((l, t), (r, t), (0, -1), 0.62),   # north
                 ((r, t), (r, b), (1, 0), 0.85),    # east
                 ((r, b), (l, b), (0, 1), 1.0),     # south
                 ((l, b), (l, t), (-1, 0), 0.75)]   # west
        self.walls = []
        for a, b2, normal, brightness in sides:
            length = math.hypot(b2[0] - a[0], b2[1] - a[1])
            windows, shop = make_windows(length, height, rng)
            self.walls.append(Wall(a, b2, normal, brightness, wall_color, windows))
            if shop:
                mx, my = (a[0] + b2[0]) / 2, (a[1] + b2[1]) / 2
                self.shop_lights.append((mx + normal[0] * 26, my + normal[1] * 26, shop))


def make_outskirts(world_w, world_h, rng, colors):
    """A ring of buildings just outside the city edge, so the city feels closed in."""
    rects = []
    depth, gap = 260, 14
    x = -depth - 30
    while x < world_w + depth + 30:
        w = rng.randint(120, 260)
        rects.append(pygame.Rect(x, -depth - 30, w, depth))      # north edge
        rects.append(pygame.Rect(x, world_h + 30, w, depth))     # south edge
        x += w + gap
    y = -30
    while y < world_h + 30:
        h = min(rng.randint(120, 260), world_h + 30 - y)
        rects.append(pygame.Rect(-depth - 30, y, depth, h))      # west edge
        rects.append(pygame.Rect(world_w + 30, y, depth, h))     # east edge
        y += h + gap
    return [Building(r, rng.choice(colors), rng.randint(120, 360), rng) for r in rects]


# ----------------------------------------------------------------------------
# The player's car, built from simple 3D boxes
# ----------------------------------------------------------------------------
# Car coordinates: a = forwards along the car, s = to the car's right,
# h = up from the road. The car is 50 long and about 26 wide.

FACE_BRIGHTNESS = {"top": 1.0, "back": 0.82, "front": 0.82, "left": 0.62, "right": 0.62}


class Face:
    def __init__(self, points, normal, color, brightness, part="body", pivot=None):
        self.points = points
        self.normal = normal       # which way the face points (out of the car)
        self.color = color         # a key into CAR_COLORS, or a light
        self.brightness = brightness
        # "body" (tilts on the springs), "front wheel" (turns with the
        # steering, around `pivot`) or "rear wheel" (stays put).
        self.part = part
        self.pivot = pivot


def face_normal(points, inside):
    """Direction a flat face points, turned so it points away from `inside`."""
    (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = points[0], points[1], points[2]
    ux, uy, uz = x1 - x0, y1 - y0, z1 - z0
    vx, vy, vz = x2 - x0, y2 - y0, z2 - z0
    nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    cx = sum(p[0] for p in points) / len(points) - inside[0]
    cy = sum(p[1] for p in points) / len(points) - inside[1]
    cz = sum(p[2] for p in points) / len(points) - inside[2]
    if nx * cx + ny * cy + nz * cz < 0:
        nx, ny, nz = -nx, -ny, -nz
    length = math.sqrt(nx * nx + ny * ny + nz * nz) or 1
    return (nx / length, ny / length, nz / length)


def car_box(a0, a1, s0, s1, h0, h1, colors, top=None, part="body", pivot=None):
    """Faces of a box (or a box that gets narrower at the top)."""
    ta0, ta1, ts0, ts1 = top if top else (a0, a1, s0, s1)
    b = [(a0, s0, h0), (a1, s0, h0), (a1, s1, h0), (a0, s1, h0)]
    t = [(ta0, ts0, h1), (ta1, ts0, h1), (ta1, ts1, h1), (ta0, ts1, h1)]
    sides = {
        "top": t,
        "left": [b[0], b[1], t[1], t[0]],
        "right": [b[3], b[2], t[2], t[3]],
        "front": [b[1], b[2], t[2], t[1]],
        "back": [b[0], b[3], t[3], t[0]],
    }
    inside = (sum(p[0] for p in b + t) / 8, sum(p[1] for p in b + t) / 8,
              sum(p[2] for p in b + t) / 8)
    faces = []
    for name, points in sides.items():
        color = colors if isinstance(colors, str) else colors.get(name, colors["other"])
        faces.append(Face(points, face_normal(points, inside), color, FACE_BRIGHTNESS[name],
                          part, pivot))
    return faces


def decal(a, s0, s1, h0, h1, color, facing):
    """A flat detail (light, number plate...) on the front or back of the car."""
    return Face([(a, s0, h0), (a, s1, h0), (a, s1, h1), (a, s0, h1)],
                (facing, 0.0, 0.0), color, 1.0)


def side_decal(s, a0, a1, h0, h1, color, facing, part="body", pivot=None):
    """A flat detail on the left or right side of the car (wheel rims)."""
    return Face([(a0, s, h0), (a1, s, h0), (a1, s, h1), (a0, s, h1)],
                (0.0, facing, 0.0), color, 1.0, part, pivot)


def build_car_model():
    """All the faces of the car, in the order they should be drawn."""
    faces = []
    # Tires, with silver rims on the outside. The front ones turn with the steering.
    for a in (-16, 16):
        part = "front wheel" if a > 0 else "rear wheel"
        for s0, s1, rim_s, facing in ((-14, -9, -14.05, -1), (9, 14, 14.05, 1)):
            pivot = (a, (s0 + s1) / 2)
            faces += car_box(a - 5, a + 5, s0, s1, 0, 10, "tire", part=part, pivot=pivot)
            faces.append(side_decal(rim_s, a - 2.5, a + 2.5, 2.5, 7.5, "rim", facing, part, pivot))
    # Lower body, then a slightly narrower "shoulder" on top of it.
    faces += car_box(-25, 25, -12.5, 12.5, 3, 12, "body")
    faces += car_box(-24.5, 24.5, -12.5, 12.5, 12, 15, "body", top=(-23, 23, -11.5, 11.5))
    # Side mirrors (drawn before the cabin, so the cabin hides the far one).
    faces += car_box(5, 8, -13.5, -11, 14, 17, "body")
    faces += car_box(5, 8, 11, 13.5, 14, 17, "body")
    # Cabin: glass all round with a painted roof. It narrows towards the top.
    faces += car_box(-12, 9, -11, 11, 15, 24, {"top": "body", "other": "glass"},
                     top=(-8, 5, -8.5, 8.5))
    # Small rear spoiler, with a third brake light on the back of it.
    faces += car_box(-25, -21, -11.5, 11.5, 15.5, 17, "trim")
    faces.append(decal(-25.2, -4, 4, 15.7, 16.8, "brake3", -1))
    # Back of the car: bumper, tail lights, reverse lights, number plate.
    back = -25.15
    faces.append(decal(back, -12.5, 12.5, 3, 5.5, "trim", -1))
    faces.append(decal(back, -12, -6.5, 9, 12, "tail", -1))
    faces.append(decal(back, 6.5, 12, 9, 12, "tail", -1))
    faces.append(decal(back, -5.5, -4, 9.5, 11.5, "reverse", -1))
    faces.append(decal(back, 4, 5.5, 9.5, 11.5, "reverse", -1))
    faces.append(decal(back, -3.5, 3.5, 5.5, 8.5, "plate", -1))
    # Front of the car: grille and headlights.
    front = 25.15
    faces.append(decal(front, -5, 5, 5, 9, "grille", 1))
    faces.append(decal(front, -11.5, -7, 8, 11, "head", 1))
    faces.append(decal(front, 7, 11.5, 8, 11, "head", 1))
    return faces


# ----------------------------------------------------------------------------
# The renderer
# ----------------------------------------------------------------------------

class Grid:
    """Things in the city sorted into squares of the map, so the renderer
    only has to look at the ones near the camera each frame, not all of
    them (there are about 1,700 road markings, for a start).

    position(thing) gives where a thing is. Very big things (always(thing)
    is True) are always included. near() keeps the things in their original
    order, so they're drawn in the same order as before. If things are added
    to the list later (the garage adds the light from its doorway), the
    squares are sorted out again."""
    SIZE = 400

    def __init__(self, things, position, always=lambda thing: False):
        self.things, self.position, self.is_big = things, position, always
        self.sort_out()

    def sort_out(self):
        self.cells = {}
        self.always = []
        self.count = len(self.things)
        for index, thing in enumerate(self.things):
            if self.is_big(thing):
                self.always.append((index, thing))
            else:
                x, y = self.position(thing)
                self.cells.setdefault((int(x // self.SIZE), int(y // self.SIZE)), []).append((index, thing))

    def near(self, x, y, reach):
        """Everything within `reach` of (x, y), at least (whole squares, so sometimes a little more)."""
        if len(self.things) != self.count:
            self.sort_out()
        size = self.SIZE
        found = list(self.always)
        for i in range(int((x - reach) // size), int((x + reach) // size) + 1):
            for j in range(int((y - reach) // size), int((y + reach) // size) + 1):
                found += self.cells.get((i, j), ())
        found.sort(key=lambda pair: pair[0])
        return [thing for _, thing in found]


class Renderer:
    def __init__(self, city, screen_w, screen_h, world_w, world_h, building_colors):
        self.w, self.h = screen_w, screen_h
        self.cx = screen_w / 2
        # A point is on screen sideways if |side| < depth * view_slope.
        self.view_slope = (self.cx + 40) / FOCAL
        self.camera = Camera()
        self.time = 0.0
        self.lights = CarLights(1.0, 0.0, False)
        self.splash = None
        rng = random.Random(11)

        # Ground: stored in fully-lit colors (the light map darkens them).
        self.road_color = lit_color(city.road_color)
        sidewalk = lit_color(city.sidewalk_color)
        # Ground under buildings only shows through the narrow alleys, so it's
        # only drawn when it's close enough for the alleys to be seen.
        self.ground = [(r, lit_color(c), lit_color(o) if o else None,
                        COVERED_GROUND_DISTANCE if covered else GROUND_DISTANCE)
                       for r, c, o, covered in city.ground]
        big = 400   # sidewalks just outside the city edge, under the outskirts buildings
        self.ground[:0] = [
            (pygame.Rect(-big, -big, world_w + 2 * big, big), sidewalk, None, GROUND_DISTANCE),
            (pygame.Rect(-big, world_h, world_w + 2 * big, big), sidewalk, None, GROUND_DISTANCE),
            (pygame.Rect(-big, 0, big, world_h), sidewalk, None, GROUND_DISTANCE),
            (pygame.Rect(world_w, 0, big, world_h), sidewalk, None, GROUND_DISTANCE),
        ]
        # Road markings: keep their center and size so far ones can be skipped quickly.
        self.markings = [(r.centerx, r.centery, math.hypot(r.width, r.height) / 2, r, lit_color(c))
                         for r, c in city.markings]

        self.buildings = [Building(r, c, h, rng) for r, c, h in city.buildings]
        self.buildings += make_outskirts(world_w, world_h, rng, building_colors)
        self.shop_lights = [light for b in self.buildings for light in b.shop_lights]
        self.trees = [(x, y, r, shade(c, 0.7)) for x, y, r, c in city.trees]
        self.lamps = [StreetLamp(x, y, dx, dy, rng) for x, y, dx, dy in city.lamps]
        # The lamps sorted into squares of the map, to quickly find the ones near a car.
        self.lamp_grid = {}
        for lamp in self.lamps:
            self.lamp_grid.setdefault((int(lamp.hx // 200), int(lamp.hy // 200)), []).append(lamp)
        # The same idea for drawing: each frame, only the things in the squares
        # near the camera are looked at, instead of everything in the city.
        self.ground_near = Grid(self.ground, lambda g: g[0].center, lambda g: max(g[0].size) > 1000)
        self.markings_near = Grid(self.markings, lambda m: (m[0], m[1]))
        self.shop_lights_near = Grid(self.shop_lights, lambda light: (light[0], light[1]))
        self.lamps_near = Grid(self.lamps, lambda lamp: (lamp.x, lamp.y))
        self.trees_near = Grid(self.trees, lambda tree: (tree[0], tree[1]))

        # Pictures made once at the start.
        self.panorama, self.cloudy_panorama, self.px_per_degree = make_panorama(screen_w, rng)
        # The road's moonlight and haze, for clear nights and for thicker rain fog.
        self.ground_layers = [make_ground_layers(screen_w, screen_h, scale,
                                                 lerp_color(FOG_COLOR, RAIN_FOG_COLOR, i / (len(FOG_LEVELS) - 1)))
                              for i, scale in enumerate(FOG_LEVELS)]
        self.moonlight, self.haze = self.ground_layers[0]
        self.light_map = pygame.Surface(self.moonlight.get_size())               # half size
        self.light_map_full = pygame.Surface((screen_w, screen_h - HORIZON_Y))   # stretched up
        self.vignette = make_vignette(screen_w, screen_h)

        # Weather: rain haze, puddles, and reflections in the wet road.
        self.weather = DRY_NIGHT
        self.set_fog()
        self.mixed_sky = None      # (how cloudy, the clear and cloudy skies mixed together)
        self.puddles = [(x, y, outline, threshold, max(math.hypot(px, py) for px, py in outline))
                        for x, y, outline, threshold in city.puddles]
        self.puddle_color = lit_color(PUDDLE_COLOR)
        self.frame_puddles = []    # the puddles on screen this frame
        self.reflections = pygame.Surface(self.light_map.get_size())        # half size, like the light map
        self.reflection_mask = pygame.Surface(self.light_map.get_size())
        self.reflections_full = pygame.Surface(self.light_map_full.get_size())
        self.sky_sheens = make_sky_sheens(self.light_map.get_width())

        # Glows for each kind of light, each at a few strengths.
        self.lamp_glows = {}
        for color in (SODIUM, LED):
            self.lamp_glows[color] = {
                "pool": glow_levels(64, shade(color, 0.78)),      # light on the road
                "core": glow_levels(32, shade(color, 0.95)),      # the bright bulb
                "wash": glow_levels(64, shade(color, 0.2)),       # soft haze around it
                "rain wash": glow_levels(64, shade(color, 0.33)), # ...which is brighter in rain
                "streak": glow_levels(32, shade(color, 0.75)),    # reflection in the road
            }
        self.colored_pools = {}   # shop windows and delivery markers
        self.headlight_hotspot = glow_levels(64, shade(HEADLIGHT_LIGHT, 0.55))
        self.splash_glows = [make_glow(64, shade(HEADLIGHT_LIGHT, s)) for s in (0.2, 0.35, 0.5, 0.65)]
        self.red_glows = [make_glow(32, shade((255, 40, 40), s)) for s in (0.22, 0.45, 0.7, 1.0)]
        self.red_pools = [make_glow(64, shade((255, 30, 30), s)) for s in (0.12, 0.25, 0.4, 0.55)]
        self.white_glow = make_glow(32, (110, 110, 120))
        self.white_pool = make_glow(64, (90, 90, 100))
        self.beams = {}
        self.car_faces = build_car_model()
        self.label_font = pygame.font.SysFont("consolas,couriernew,arial", 15, bold=True)
        self.canvas = pygame.Surface((screen_w, screen_h))   # (see draw_on)
        self.stretching = False      # True while drawing onto the canvas, to be stretched
        self.late_tags = []          # name tags to draw after the stretch (see name_tag)
        self.panels = []             # screen areas the HUD will cover with see-through panels (see draw_on)
        self.panels_done = []        # ...the ones darkened already this frame
        self.labels = {}
        self.scaled_cache = {}
        self.big_images = 0

        # Driving effects: skid marks on the road and puffs of tire smoke.
        self.skid_marks = deque(maxlen=MAX_SKID_MARKS)   # (x, y, corners, color)
        self.skid_from = None      # where the back wheels were when the last mark was made
        self.skid_colors = [lerp_color(self.road_color, SKID_COLOR, t) for t in (0.4, 0.6, 0.8)]
        self.smoke = []            # each puff: [x, y, height, vx, vy, age, lifetime, size, strength]
        self.smoke_timer = 0.0
        self.spray_timer = 0.0
        self.effects_rng = random.Random(5)
        strengths = (0.3, 0.55, 0.8, 1.0)
        self.smoke_glows = [make_glow(32, shade(SMOKE_COLOR, s)) for s in strengths]
        self.red_smoke_glows = [make_glow(32, shade(RED_SMOKE_COLOR, s)) for s in strengths]
        self.car_rear = (0.0, 0.0)

    # ------------------------------------------------------------------
    # Projection helpers
    # ------------------------------------------------------------------

    def project(self, side, depth, height):
        return (self.cx + FOCAL * side / depth,
                HORIZON_Y + FOCAL * (CAMERA_HEIGHT - height) / depth)

    def project_polygon(self, points):
        """Project a flat shape given in camera space onto the screen.

        Any part behind the camera is cut off first (otherwise it would be
        drawn upside down). Returns None if nothing is left.
        """
        if all(p[1] >= NEAR for p in points):
            clipped = points
        else:
            clipped = []
            prev = points[-1]
            for cur in points:
                cur_in, prev_in = cur[1] >= NEAR, prev[1] >= NEAR
                if cur_in != prev_in:
                    t = (NEAR - prev[1]) / (cur[1] - prev[1])
                    clipped.append((prev[0] + (cur[0] - prev[0]) * t, NEAR,
                                    prev[2] + (cur[2] - prev[2]) * t))
                if cur_in:
                    clipped.append(cur)
                prev = cur
            if len(clipped) < 3:
                return None
        cx = self.cx
        return [(cx + FOCAL * s / d, HORIZON_Y + FOCAL * (CAMERA_HEIGHT - h) / d)
                for s, d, h in clipped]

    def project_segment(self, p, q):
        """Project a line, cutting off any part behind the camera."""
        if p[1] < NEAR and q[1] < NEAR:
            return None
        if p[1] < NEAR or q[1] < NEAR:
            if q[1] < NEAR:
                p, q = q, p
            t = (NEAR - p[1]) / (q[1] - p[1])
            p = (p[0] + (q[0] - p[0]) * t, NEAR, p[2] + (q[2] - p[2]) * t)
        return self.project(*p), self.project(*q)

    def off_to_one_side(self, points):
        """True if every point is in front of the camera but outside the view."""
        slope = self.view_slope
        if any(d <= 0 for _, d, _ in points):
            return False
        return (all(s > d * slope for s, d, _ in points) or
                all(s < -d * slope for s, d, _ in points))

    def scaled(self, surf, w, h):
        """A resized copy of a light image, remembered so it's only made once.

        Resizing is slow, so sizes are rounded in steps of about 8% (a glow
        that's 8% bigger or smaller looks the same). That way the same copies
        get reused frame after frame instead of making new ones.
        """
        w, h = round_size(w), round_size(h)
        key = (id(surf), w, h)
        image = self.scaled_cache.get(key)
        if image is None:
            big = w * h > 150_000
            # Keep lots of small copies, but only a few big ones (they use lots of memory).
            if big and self.big_images > 60 or len(self.scaled_cache) > 3000:
                self.scaled_cache.clear()
                self.big_images = 0
            image = pygame.transform.scale(surf, (w, h))
            self.scaled_cache[key] = image
            self.big_images += big
        return image

    def add_glow(self, target, levels, depth, center, w, h):
        """Add a glow image (picked by distance) centered on a screen point."""
        level = min(len(levels) - 1, int(self.fog(depth) * len(levels)))
        image = self.scaled(levels[level], w, h)
        target.blit(image, image.get_rect(center=center), special_flags=pygame.BLEND_RGB_ADD)

    # ------------------------------------------------------------------
    # Drawing a frame
    # ------------------------------------------------------------------

    def draw_on(self, screen, *args, **kwargs):
        """Draw the 3D view onto the screen (the same as draw). In the web
        version the view is smaller than the screen: it's drawn at its own
        size, then stretched to fill the screen."""
        panels, self.panels, self.panels_done = self.panels, [], []
        if self.canvas.get_size() == screen.get_size():
            self.draw(screen, *args, **kwargs)
            return
        self.stretching, self.late_tags = True, []
        try:
            self.draw(self.canvas, *args, **kwargs)
        finally:
            self.stretching = False
        # The HUD's see-through panels darken what's behind them. Doing it here,
        # on the smaller picture, means far fewer pixels (and looks the same).
        s = self.w / screen.get_width()
        for rect in panels:
            left, top = round(rect.left * s), round(rect.top * s)
            area = pygame.Rect(left, top, round(rect.right * s) - left, round(rect.bottom * s) - top)
            self.canvas.fill((85, 85, 85), area, special_flags=pygame.BLEND_RGB_MULT)
            self.panels_done.append(rect)
        if STRETCH == "scale2x" and screen.get_size() == (self.w * 2, self.h * 2):
            pygame.transform.scale2x(self.canvas, screen)
        elif STRETCH == "pixels":
            pygame.transform.scale(self.canvas, screen.get_size(), screen)
        else:
            pygame.transform.smoothscale(self.canvas, screen.get_size(), screen)
        # The name tags, sharp, on top (dimmed where a panel covers them, as before).
        k = screen.get_width() / self.w
        for words, text_color, box_color, (x, y) in self.late_tags:
            box = self.draw_tag(screen, self.label_font, words, text_color, box_color, (x * k, y * k))
            for rect in panels:
                screen.fill((85, 85, 85), box.clip(rect), special_flags=pygame.BLEND_RGB_MULT)

    def draw(self, screen, car, marker, time, lights, weather=None, rain=None, extras=()):
        """Draw the whole 3D view.

        marker is None or (x, y, color, label); lights is a CarLights.
        weather says how rainy, cloudy and wet it is, and rain draws the
        raindrops (both from weather.py; without them it's a clear, dry night).
        extras are other things in the city with their own drawing code: the
        traffic (traffic.py) and the garage (garage.py). See the top of this file.
        car can be None: the home screen shows the city without the player's car.
        """
        self.time = time
        self.lights = lights
        self.weather = weather or DRY_NIGHT
        self.set_fog()
        self.draw_sky(screen)
        self.draw_ground(screen)
        self.light_ground(screen, car, marker, extras)
        self.draw_reflections(screen, car, marker, extras)
        if rain:
            rain.draw_splashes(screen, self)
        for extra in extras:
            if hasattr(extra, "draw_road_marks"):
                extra.draw_road_marks(screen, self)
        if marker:
            self.draw_marker_ring(screen, marker, time)
        self.splash = None
        if car is not None:
            self.find_headlight_splash(car)

        # Everything that stands up off the road, sorted far to near.
        cam = self.camera
        items = []
        for b in self.buildings:
            r = b.rect
            nearest_x = min(max(cam.x, r.left), r.right)
            nearest_y = min(max(cam.y, r.top), r.bottom)
            dist = math.hypot(nearest_x - cam.x, nearest_y - cam.y)
            if dist > self.view_distance:
                continue
            corners = [cam.to_camera(x, y) for x, y in
                       ((r.left, r.top), (r.right, r.top), (r.right, r.bottom), (r.left, r.bottom))]
            if all(d < NEAR for _, d, _ in corners) or self.off_to_one_side(corners):
                continue
            items.append((dist + 30, self.draw_building, b))
        for lamp in self.lamps_near.near(cam.x, cam.y, self.reach(self.lamp_distance, 160)):
            self.add_point_item(items, lamp.x, lamp.y, self.draw_lamp, lamp, self.lamp_distance)
        for tree in self.trees_near.near(cam.x, cam.y, self.reach(self.view_distance, 160)):
            self.add_point_item(items, tree[0], tree[1], self.draw_tree, tree, self.view_distance)
        if marker:
            self.add_point_item(items, marker[0], marker[1], self.draw_beacon, marker, VIEW_DISTANCE)
        car_distance = CAMERA_DISTANCE       # (where the car would be, for the rain)
        self.car_rear = (1e9, 1e9)
        if car is not None:
            fx, fy = car.direction()
            self.car_rear = (car.x - fx * 26, car.y - fy * 26)
            car_distance = math.hypot(car.x - cam.x, car.y - cam.y)
            items.append((car_distance, self.draw_car, car))
        for puff in self.smoke:
            self.add_point_item(items, puff[0], puff[1], self.draw_smoke, puff, SKID_MARK_DISTANCE)
        for extra in extras:
            if hasattr(extra, "add_items"):
                extra.add_items(self, items, car)
        # The rain: drops behind the car are drawn before it (so it hides
        # them), and drops between the camera and the car are drawn last.
        if rain:
            rain.prepare(self, car_distance)
            items.append((car_distance + 1, rain.draw_band, 0))
            items.append((-1.0, rain.draw_band, 1))

        items.sort(key=lambda item: item[0], reverse=True)
        for _, draw_function, thing in items:
            draw_function(screen, thing)

        screen.blit(self.vignette, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        if rain:
            rain.draw_lens(screen)     # drops on the camera lens, on top of everything

    def overcast(self):
        """How cloudy it is, from 0 (a clear night) to 1 (thick rain clouds)."""
        return max(0.0, (self.weather.clouds - 0.1) / 0.9)

    def set_fog(self):
        """Rain makes the distance hazy: things fade out sooner, into a lighter
        haze, and anything lost in the haze isn't drawn at all (which also
        saves the time needed to draw the rain). The delivery beacon is
        never hidden, so the rain can't make you lose your way."""
        rain = self.weather.rain
        self.fog_scale = 1 + (FOG_LEVELS[-1] - 1) * rain ** 0.75
        self.fog_color = lerp_color(FOG_COLOR, RAIN_FOG_COLOR, rain)
        self.moonlight, self.haze = self.ground_layers[round(rain * (len(FOG_LEVELS) - 1))]
        self.view_distance = VIEW_DISTANCE * min(1.0, 1.05 / self.fog_scale)
        self.window_distance = min(WINDOW_DISTANCE, VIEW_DISTANCE * 0.85 / self.fog_scale)
        self.lamp_distance = min(LAMP_DISTANCE, VIEW_DISTANCE * 0.9 / self.fog_scale)
        self.wall_shade = 1 - 0.3 * self.overcast()      # less moonlight on the walls

    def fog(self, depth):
        """How much a thing this far away has faded into the haze (0 to 1)."""
        return fog_amount(depth * self.fog_scale)

    def reach(self, depth, extra):
        """How far from the camera something can be and still be drawn, if things
        up to `depth` ahead are drawn: off to the side of the view it can be
        further away in a straight line (plus `extra` for its own size)."""
        return depth * math.hypot(1, self.view_slope) + extra

    def add_point_item(self, items, x, y, draw_function, thing, max_distance):
        side, depth, _ = self.camera.to_camera(x, y)
        if NEAR * 2 < depth < max_distance and abs(side) < depth * self.view_slope + 120:
            items.append((math.hypot(side, depth), draw_function, thing))

    def draw_sky(self, screen):
        """The clear sky (stars and moon), or the cloudy sky, or a mix of the two."""
        overcast = self.overcast()
        if overcast <= 0.02:
            image = self.panorama
        elif overcast >= 0.98:
            image = self.cloudy_panorama
        else:
            # Mixing the two skies is slow, so the mix is kept and only made
            # again when the clouds have changed a little.
            if self.mixed_sky is None or abs(self.mixed_sky[0] - overcast) > 0.02:
                sky = self.panorama.copy()
                self.cloudy_panorama.set_alpha(int(255 * overcast))
                sky.blit(self.cloudy_panorama, (0, 0))
                self.cloudy_panorama.set_alpha(None)
                self.mixed_sky = (overcast, sky)
            image = self.mixed_sky[1]
        width = image.get_width()
        x = self.cx - (-self.camera.angle * self.px_per_degree) % width
        while x > 0:
            x -= width
        while x < self.w:
            screen.blit(image, (x, 0))
            x += width

    # ------------------------------------------------------------------
    # The road and its lighting
    # ------------------------------------------------------------------

    def draw_ground(self, screen):
        """Road, sidewalks, grass and markings, in their fully lit colors."""
        cam = self.camera
        screen.fill(self.road_color, (0, HORIZON_Y, self.w, self.h - HORIZON_Y))
        for rect, color, outline, max_depth in self.ground_near.near(cam.x, cam.y, self.reach(GROUND_DISTANCE, 260)):
            points = self.ground_points(rect, max_depth)
            if points:
                pygame.draw.polygon(screen, color, points)
                if outline:
                    pygame.draw.polygon(screen, outline, points, 2)
        slope = self.view_slope
        for mx, my, radius, rect, color in self.markings_near.near(cam.x, cam.y, self.reach(MARKING_DISTANCE, 120)):
            side, depth, _ = cam.to_camera(mx, my)
            if depth < -radius or depth > MARKING_DISTANCE or abs(side) > depth * slope + radius:
                continue
            points = self.ground_points(rect)
            if points:
                pygame.draw.polygon(screen, color, points)
        self.draw_skid_marks(screen)
        self.draw_puddles(screen)

    def draw_puddles(self, screen):
        """Puddles of rain water. They fill up while it rains (small ones
        appear first) and slowly dry up afterwards. Water is darker than the
        road, but it's also a mirror: see draw_reflections."""
        self.frame_puddles = []
        level = self.weather.puddles
        if level < 0.05:
            return
        cam = self.camera
        slope = self.view_slope
        for x, y, outline, threshold, radius in self.puddles:
            if level <= threshold:
                continue
            side, depth, _ = cam.to_camera(x, y)
            if depth < -radius or depth > MARKING_DISTANCE or abs(side) > depth * slope + radius:
                continue
            size = 0.4 + 0.6 * (level - threshold) / (1 - threshold)
            points = self.project_polygon([cam.to_camera(x + px * size, y + py * size)
                                           for px, py in outline])
            if points:
                pygame.draw.polygon(screen, self.puddle_color, points)
                self.frame_puddles.append(points)

    def ground_points(self, rect, max_depth=GROUND_DISTANCE):
        cam = self.camera
        corners = [cam.to_camera(x, y) for x, y in
                   ((rect.left, rect.top), (rect.right, rect.top),
                    (rect.right, rect.bottom), (rect.left, rect.bottom))]
        depths = [d for _, d, _ in corners]
        if max(depths) < NEAR or min(depths) > max_depth or self.off_to_one_side(corners):
            return None
        return self.project_polygon(corners)

    def light_ground(self, screen, car, marker, extras=()):
        """Build the light map for the road, then use it to light the road."""
        lm = self.light_map
        lm.blit(self.moonlight, (0, 0))
        overcast = self.overcast()
        if overcast > 0.01:
            # Clouds hide the moon, so it's darker wherever the lamps don't reach.
            k = int(255 * (1 - 0.45 * overcast))
            lm.fill((k, k, k), special_flags=pygame.BLEND_RGB_MULT)
        time = self.time

        cam = self.camera
        for lamp in self.lamps_near.near(cam.x, cam.y, self.reach(GROUND_DISTANCE, POOL_RADIUS * 3)):
            b = lamp.brightness(time)
            if b > 0.5:
                self.ground_glow(lm, self.lamp_glows[lamp.color]["pool"], lamp.px, lamp.py, POOL_RADIUS)
        for x, y, color in self.shop_lights_near.near(cam.x, cam.y, self.reach(GROUND_DISTANCE, 200)):
            self.ground_glow(lm, self.colored_pool(color), x, y, 60)
        if marker:
            self.ground_glow(lm, self.colored_pool(marker[2]), marker[0], marker[1], 85)
        for extra in extras:                   # e.g. other cars' headlights and tail lights
            if hasattr(extra, "light_road"):
                extra.light_road(self, lm)

        if car is not None:
            fx, fy = car.direction()
            lights = self.lights
            # Red light on the road behind the car (much stronger when braking),
            # or white when reversing.
            behind_x, behind_y = car.x - fx * 42, car.y - fy * 42
            if lights.reversing:
                self.ground_glow(lm, [self.white_pool], behind_x, behind_y, 50)
            elif lights.headlights > 0.1 or lights.brake > 0.05:
                level = min(3, int(lights.brake * 3.99))
                self.ground_glow(lm, [self.red_pools[level]], behind_x, behind_y, 40 + 25 * lights.brake)
            if lights.headlights > 0.01:
                self.draw_headlight_beam(lm, car, lights.headlights)
        wetness = self.weather.wetness
        if wetness > 0.01:
            # A wet road looks darker: the water bounces the light away (as
            # reflections) instead of spreading it around.
            k = int(255 * (1 - 0.25 * wetness))
            lm.fill((k, k, k), special_flags=pygame.BLEND_RGB_MULT)

        # Light the road: stretch the light map to full size, multiply the road
        # by it, then add the distance haze. (In the web version it's stretched
        # the quicker way, repeating pixels: light is soft, so it looks the same.)
        stretch = pygame.transform.scale if LITE else pygame.transform.smoothscale
        stretch(lm, self.light_map_full.get_size(), self.light_map_full)
        screen.blit(self.light_map_full, (0, HORIZON_Y), special_flags=pygame.BLEND_RGB_MULT)
        screen.blit(self.haze, (0, HORIZON_Y), special_flags=pygame.BLEND_RGB_ADD)

    def colored_pool(self, color):
        pools = self.colored_pools.get(color)
        if pools is None:
            pools = self.colored_pools[color] = glow_levels(64, shade(color, 0.5))
        return pools

    def ground_glow(self, target, levels, x, y, radius):
        """Paint a soft circle of light on the road, centered on map point (x, y).

        The circle is squashed to fit the road's perspective. Very close lights
        are just stretched over the part of the screen they cover.
        """
        cam = self.camera
        # Quick check first: skip lights that are far away, behind or off to the side.
        center_side, center_depth, _ = cam.to_camera(x, y)
        if (center_depth > GROUND_DISTANCE or center_depth < -radius
                or abs(center_side) > center_depth * self.view_slope + radius * 1.5):
            return
        corners = [cam.to_camera(x + dx, y + dy) for dx, dy in
                   ((-radius, -radius), (radius, -radius), (radius, radius), (-radius, radius))]
        self.glow_over(target, levels, corners, center_depth)

    def ground_beam(self, target, levels, x, y, fx, fy, length, width):
        """Light thrown forwards along the road, like a car's headlights: a
        soft glow stretched over a strip that starts at (x, y), points along
        (fx, fy) and gets wider further out."""
        cam = self.camera
        side, depth, _ = cam.to_camera(x + fx * length / 2, y + fy * length / 2)
        if depth > GROUND_DISTANCE or depth < -length or abs(side) > depth * self.view_slope + length:
            return
        rx, ry = -fy, fx
        corners = [cam.to_camera(x + fx * a + rx * s, y + fy * a + ry * s) for a, s in
                   ((0, -width * 0.3), (0, width * 0.3), (length, width / 2), (length, -width / 2))]
        self.glow_over(target, levels, corners, depth)

    def glow_over(self, target, levels, corners, depth):
        """Stretch a glow over the part of the (half-size) light map that a
        patch of road covers. corners are the patch's corners as seen from
        the camera, and depth (how far away it is) picks the glow's strength."""
        if max(d for _, d, _ in corners) < NEAR:
            return
        if self.off_to_one_side(corners):
            return
        points = self.project_polygon(corners)
        if not points:
            return
        s = LIGHT_MAP_SCALE   # the light map is smaller than the screen
        xs = [p[0] / s for p in points]
        ys = [(p[1] - HORIZON_Y) / s for p in points]
        area = pygame.Rect(int(min(xs)), int(min(ys)), int(max(xs) - min(xs)) + 1,
                           int(max(ys) - min(ys)) + 1)
        visible = area.clip(target.get_rect())
        if visible.width < 2 or visible.height < 2:
            return
        level = min(len(levels) - 1, int(self.fog(depth) * len(levels)))
        glow = levels[level]
        if area.width > target.get_width() * 1.3 or area.height > target.get_height() * 1.6:
            # Very close light: stretching the whole glow would make a huge image,
            # so only stretch the part of it that's actually on screen.
            gw, gh = glow.get_size()
            part = pygame.Rect(int((visible.x - area.x) * gw / area.width),
                               int((visible.y - area.y) * gh / area.height),
                               max(1, int(visible.width * gw / area.width)),
                               max(1, int(visible.height * gh / area.height))).clip(glow.get_rect())
            if part.width < 1 or part.height < 1:
                return
            image = pygame.transform.scale(glow.subsurface(part), visible.size)
            target.blit(image, visible.topleft, special_flags=pygame.BLEND_RGB_ADD)
            return
        image = self.scaled(glow, area.width, area.height)
        target.blit(image, image.get_rect(center=area.center), special_flags=pygame.BLEND_RGB_ADD)

    def draw_headlight_beam(self, light_map, car, level):
        """Two headlights' worth of light thrown onto the road ahead.

        The beam is drawn as cones inside cones (brightest near the car), at a
        small size, then smoothly stretched back up. Stretching blurs it, which
        gives the soft edges real headlights have.
        """
        s = LIGHT_MAP_SCALE
        cam = self.camera
        fx, fy = car.direction()
        rx, ry = -fy, fx
        shapes = []
        steps = 9
        for i in range(steps, 0, -1):          # biggest and dimmest first
            t = i / steps
            reach = 24 + HEADLIGHT_REACH * t
            spread = 10 + HEADLIGHT_SPREAD * t ** 1.1
            corners = [(24, -10), (24, 10), (reach, spread), (reach, -spread)]
            points = self.project_polygon([cam.to_camera(car.x + fx * a + rx * s,
                                                         car.y + fy * a + ry * s)
                                           for a, s in corners])
            if points:
                # Like real low beams: strongest a little way ahead of the car,
                # fading out towards the far end.
                strength = 1.3 * level * (1 - t) ** 0.6 * min(1.0, 0.6 + t * 1.4)
                shapes.append((points, shade(HEADLIGHT_LIGHT, strength)))
        if not shapes:
            return
        xs = [p[0] / s for p in shapes[0][0]]
        ys = [(p[1] - HORIZON_Y) / s for p in shapes[0][0]]
        area = pygame.Rect(int(min(xs)) - 4, int(min(ys)) - 4, int(max(xs) - min(xs)) + 8,
                           int(max(ys) - min(ys)) + 8).clip(light_map.get_rect())
        if area.width < 4 or area.height < 4:
            return
        small = pygame.Surface((area.width // 2 + 1, area.height // 2 + 1))
        for points, color in shapes:
            pygame.draw.polygon(small, color, [((x / s - area.x) / 2, ((y - HORIZON_Y) / s - area.y) / 2)
                                               for x, y in points])
        soft = pygame.transform.smoothscale(small, area.size)
        light_map.blit(soft, area.topleft, special_flags=pygame.BLEND_RGB_ADD)
        # A brighter spot where the two beams overlap, a little ahead of the car.
        if level > 0.3:
            self.ground_glow(light_map, self.headlight_hotspot,
                             car.x + fx * 110, car.y + fy * 110, 85)

    def draw_reflections(self, screen, car, marker, extras=()):
        """Reflections in the road: streetlights, lit windows and shop fronts,
        the delivery beacon, the car's own lights, and the other cars and
        traffic lights.

        A wet road isn't a perfect mirror: it smears every light into a long
        streak, below where the light is. The streaks are painted into a
        half-size picture, which is then made faint where the road is only
        damp, stronger where it's wet and strongest in puddles (like mirrors),
        stretched to full size and ADDED to the road. It's done before the
        buildings and the car are drawn, so they hide what's behind them.
        """
        layer = self.reflections
        layer.fill((0, 0, 0))
        wet = self.weather.wetness
        s = LIGHT_MAP_SCALE
        cam = self.camera
        slope = self.view_slope
        stretch = 1.5 + 0.6 * wet          # the wetter the road, the longer the streaks

        # The sky's glow along the far end of a wet road, then lit windows and
        # shop fronts (simple blocks of color, painted over it).
        if wet > 0.05:
            level = min(3, int((0.25 + 0.75 * self.overcast()) * wet * 3.99))
            layer.blit(self.sky_sheens[level], (0, 0))
            self.reflect_windows(layer, stretch)

        # The lights are soft glows, added on top: streetlights, the delivery
        # beacon and the car's own lights.
        for lamp in self.lamps_near.near(cam.x, cam.y, self.reach(REFLECTION_DISTANCE, 120)):
            side, depth, _ = cam.to_camera(lamp.hx, lamp.hy)
            if depth < 60 or depth > REFLECTION_DISTANCE or abs(side) > depth * slope + 40:
                continue
            if lamp.brightness(self.time) < 0.5:
                continue
            x, base_y = self.project(side, depth, 0)
            mirror_y = HORIZON_Y + FOCAL * (CAMERA_HEIGHT + LAMP_HEIGHT) / depth
            length = (mirror_y - base_y) * stretch
            width = max(3, FOCAL * 14 / depth)
            self.add_glow(layer, self.lamp_glows[lamp.color]["streak"], depth,
                          (x / s, (base_y + length * 0.55 - HORIZON_Y) / s), width / s, length / s)
        if marker:
            side, depth, _ = cam.to_camera(marker[0], marker[1])
            if 60 < depth < REFLECTION_DISTANCE and abs(side) < depth * slope + 60:
                x, base_y = self.project(side, depth, 0)
                length = FOCAL * 100 * stretch / depth
                self.add_glow(layer, self.colored_pool(marker[2]), depth,
                              (x / s, (base_y + length * 0.5 - HORIZON_Y) / s), FOCAL * 18 / depth / s, length / s)
        if car is not None:
            self.reflect_car_lights(layer, car, stretch, wet)
        for extra in extras:
            if hasattr(extra, "reflect"):
                extra.reflect(self, layer, stretch)

        # How shiny the road is: a little when dry, more when wet, puddles most.
        mask = self.reflection_mask
        k = int(255 * (0.3 + 0.35 * wet))
        mask.fill((k, k, k))
        for points in self.frame_puddles:
            pygame.draw.polygon(mask, (255, 255, 255), [(x / s, (y - HORIZON_Y) / s) for x, y in points])
        layer.blit(mask, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        # Stretch it to full size. (Plain pixel doubling is plenty: the glows
        # are soft already, and it's many times quicker than smoothing.)
        pygame.transform.scale(layer, self.reflections_full.get_size(), self.reflections_full)
        screen.blit(self.reflections_full, (0, HORIZON_Y), special_flags=pygame.BLEND_RGB_ADD)

    def add_streak(self, layer, x, top, bottom, width, color):
        """A lit window's reflection (in screen coordinates): a block of color
        that fades out downwards in three steps."""
        s = LIGHT_MAP_SCALE
        height = layer.get_height()
        y0, y1 = (top - HORIZON_Y) / s, min(height, (bottom - HORIZON_Y) / s)
        if y0 >= height or y1 <= y0 + 0.5:
            return
        width = max(1, int(width / s + 0.5))
        left = int(x / s - width / 2)
        step = (y1 - y0) / 3
        for i, k in enumerate((1.0, 0.55, 0.25)):
            top_row = int(y0 + step * i)
            layer.fill(shade(color, k), (left, top_row, width, max(1, int(y0 + step * (i + 1)) - top_row)))

    def reflect_windows(self, layer, stretch):
        """Lit shop fronts and low windows reflected in the wet road (see
        reflection_columns). Further away they fade out."""
        cam = self.camera
        cx, w = self.cx, self.w
        slope = self.view_slope
        reach = WINDOW_REFLECT_DISTANCE
        for b in self.buildings:
            r = b.rect
            if (abs(min(max(cam.x, r.left), r.right) - cam.x) > reach
                    or abs(min(max(cam.y, r.top), r.bottom) - cam.y) > reach):
                continue
            for wall in b.walls:
                if not wall.reflections:
                    continue
                if (cam.x - wall.ax) * wall.nx + (cam.y - wall.ay) * wall.ny <= 0:
                    continue    # facing away from the camera
                sa, da, _ = cam.to_camera(wall.ax, wall.ay)
                sb, db, _ = cam.to_camera(wall.bx, wall.by)
                if max(da, db) < 30 or min(da, db) > reach:
                    continue
                if (sa > da * slope and sb > db * slope) or (sa < -da * slope and sb < -db * slope):
                    continue    # off the side of the screen
                ds, dd = sb - sa, db - da
                for u0, u1, low, high, color, shop in wall.reflections:
                    d0, d1 = da + dd * u0, da + dd * u1
                    if d0 < 30 or d1 < 30:
                        continue
                    x0 = cx + FOCAL * (sa + ds * u0) / d0
                    x1 = cx + FOCAL * (sa + ds * u1) / d1
                    if (x0 < 0 and x1 < 0) or (x0 > w and x1 > w):
                        continue
                    d = (d0 + d1) / 2
                    fade = 1 - d / reach
                    if fade <= 0:
                        continue
                    base = HORIZON_Y + FOCAL * CAMERA_HEIGHT / d
                    # The mirror image of a window is as far below the foot of
                    # the wall as the window is above it, then smeared downwards.
                    top = base + FOCAL * low / d
                    length = FOCAL * (high - low) * stretch / d
                    if shop:
                        # A big lit shop window: a soft glow of its color.
                        s = LIGHT_MAP_SCALE
                        length *= 1.6
                        self.add_glow(layer, self.colored_pool(color), d,
                                      ((x0 + x1) / 2 / s, (top + length * 0.4 - HORIZON_Y) / s),
                                      max(2.0, abs(x1 - x0) * 1.1 / s), length / s)
                    else:
                        self.add_streak(layer, (x0 + x1) / 2, top, top + length,
                                        abs(x1 - x0), shade(color, 0.22 * fade))

    def reflect_car_lights(self, layer, car, stretch, wet):
        """The car's tail lights reflected in the road behind it (red streaks
        running towards the camera), and a sheen where the headlights hit the
        wet road ahead."""
        lights = self.lights
        cam = self.camera
        s = LIGHT_MAP_SCALE
        fx, fy = car.direction()
        rx, ry = -fy, fx
        if lights.reversing:
            glow = self.white_glow
        else:
            strength = (0.45 if lights.headlights > 0.5 else 0.15) + 0.55 * lights.brake
            glow = self.red_glows[min(3, int(strength * 3.99))]
        for offset in (-9.25, 9.25):
            side, depth, _ = cam.to_camera(car.x - fx * 26 + rx * offset, car.y - fy * 26 + ry * offset)
            if depth > NEAR * 2:
                x, _ = self.project(side, depth, 0)
                mirror_y = HORIZON_Y + FOCAL * (CAMERA_HEIGHT + 10.5) / depth   # the light's mirror image
                length = FOCAL * 16 * stretch / depth
                image = self.scaled(glow, FOCAL * 7 / depth / s, length / s)
                layer.blit(image, image.get_rect(center=(x / s, (mirror_y + length * 0.2 - HORIZON_Y) / s)),
                           special_flags=pygame.BLEND_RGB_ADD)
        if lights.headlights > 0.3 and wet > 0.2:
            side, depth, _ = cam.to_camera(car.x + fx * 120, car.y + fy * 120)
            if depth > NEAR * 2:
                x, y = self.project(side, depth, 0)
                size = FOCAL * 90 / depth / s
                self.add_glow(layer, self.headlight_hotspot[2:], 0, (x / s, (y - HORIZON_Y) / s + size * 0.3),
                              size, size * 1.3 * wet * lights.headlights)

    def draw_marker_ring(self, screen, marker, time):
        """A glowing circle painted on the road at the pickup or delivery spot."""
        x, y, color, _ = marker
        cam = self.camera
        if cam.to_camera(x, y)[1] > GROUND_DISTANCE:
            return
        for radius, width in ((MARKER_RADIUS + 3 * math.sin(time * 5), 4),
                              (MARKER_RADIUS * 0.55, 2)):
            ring = [cam.to_camera(x + math.cos(a) * radius, y + math.sin(a) * radius)
                    for a in (i * math.tau / 28 for i in range(28))]
            points = self.project_polygon(ring)
            if points:
                pygame.draw.polygon(screen, color, points, width)

    def find_headlight_splash(self, car):
        """Find where the headlights hit a wall, if one is close in front."""
        self.splash = None
        level = self.lights.headlights
        if level < 0.05:
            return
        fx, fy = car.direction()
        ox, oy = car.x + fx * 25, car.y + fy * 25
        best = None
        for b in self.buildings:
            r = b.rect
            if abs(r.centerx - ox) > 600 or abs(r.centery - oy) > 600:
                continue
            t = ray_hits_rect(ox, oy, fx, fy, r)
            if t is not None and t < HEADLIGHT_REACH and (best is None or t < best[1]):
                best = (b, t)
        if best:
            b, t = best
            self.splash = (b, ox + fx * t, oy + fy * t, level * (1 - t / HEADLIGHT_REACH))

    # ------------------------------------------------------------------
    # Skid marks and tire smoke
    # ------------------------------------------------------------------

    def update_effects(self, car, dt, weather=None):
        """Leave skid marks and puff out tire smoke while the tires skid, and
        throw up spray from a wet road.

        Called once per game update, after the car has moved.
        """
        fx, fy = car.direction()
        rx, ry = -fy, fx
        wheels = [(car.x - fx * 16 + rx * s, car.y - fy * 16 + ry * s) for s in (-11.5, 11.5)]

        # Skid marks: a dark strip behind each back wheel, a short piece at a time.
        if car.skid < 0.12:
            self.skid_from = None            # stopped skidding: the marks end here
        elif self.skid_from is None:
            self.skid_from = wheels          # start a new pair of marks
        else:
            (ox, oy), (nx, ny) = self.skid_from[0], wheels[0]
            moved = math.hypot(nx - ox, ny - oy)
            if moved > 80:
                self.skid_from = wheels      # the car jumped (it was reset), don't join up
            elif moved >= 9:
                color = self.skid_colors[min(2, int(car.skid * 3))]
                for (x0, y0), (x1, y1) in zip(self.skid_from, wheels):
                    self.add_skid_mark(x0, y0, x1, y1, color)
                self.skid_from = wheels

        # Tire smoke: puffs from the back wheels while they skid hard.
        rng = self.effects_rng
        if car.skid > 0.35 and abs(car.speed) > 30:
            self.smoke_timer += dt * 28 * car.skid
            while self.smoke_timer >= 1:
                self.smoke_timer -= 1
                x, y = rng.choice(wheels)
                self.smoke.append([x, y, 5.0,
                                   car.vx * 0.3 + rng.uniform(-20, 20),
                                   car.vy * 0.3 + rng.uniform(-20, 20),
                                   0.0, rng.uniform(0.9, 1.4), rng.uniform(7, 10), 1.0])
        else:
            self.smoke_timer = 0.0

        # Spray: on a wet road the tires throw up a fine mist of water behind
        # the car, which the tail lights light up red.
        wet = weather.wetness if weather else 0.0
        speed = abs(car.speed)
        if wet > 0.3 and speed > 120:
            self.spray_timer += dt * 24 * (wet - 0.3) / 0.7 * min(1.0, (speed - 120) / 250)
            while self.spray_timer >= 1:
                self.spray_timer -= 1
                x, y = rng.choice(wheels)
                self.smoke.append([x, y, 3.0,
                                   car.vx * 0.55 + rng.uniform(-25, 25),
                                   car.vy * 0.55 + rng.uniform(-25, 25),
                                   0.0, rng.uniform(0.35, 0.6), rng.uniform(5, 8), 0.45])
        drag = 0.25 ** dt
        for puff in self.smoke:
            puff[0] += puff[3] * dt
            puff[1] += puff[4] * dt
            puff[2] += 10 * dt               # smoke drifts slowly upwards
            puff[3] *= drag
            puff[4] *= drag
            puff[5] += dt
        self.smoke = [puff for puff in self.smoke if puff[5] < puff[6]][-MAX_SMOKE:]

    def add_skid_mark(self, x0, y0, x1, y1, color):
        """One short strip of rubber on the road, from (x0, y0) to (x1, y1)."""
        length = math.hypot(x1 - x0, y1 - y0) or 1
        nx = -(y1 - y0) / length * SKID_MARK_WIDTH / 2
        ny = (x1 - x0) / length * SKID_MARK_WIDTH / 2
        corners = [(x0 + nx, y0 + ny), (x1 + nx, y1 + ny), (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)]
        self.skid_marks.append(((x0 + x1) / 2, (y0 + y1) / 2, corners, color))

    def draw_skid_marks(self, screen):
        """Skid marks are drawn with the road, before the lighting, so (just
        like the road) they only show up where light falls on them."""
        cam = self.camera
        slope = self.view_slope
        for mx, my, corners, color in self.skid_marks:
            side, depth, _ = cam.to_camera(mx, my)
            # (Closer than 60 is below the bottom of the screen.)
            if depth < 60 or depth > SKID_MARK_DISTANCE or abs(side) > depth * slope + 20:
                continue
            points = self.project_polygon([cam.to_camera(x, y) for x, y in corners])
            if points:
                pygame.draw.polygon(screen, color, points)

    def draw_smoke(self, screen, puff):
        """A soft puff of tire smoke (or water spray). Close behind the car,
        the tail lights light it up red."""
        x, y, h, _, _, age, life, size, puff_strength = puff
        side, depth, _ = self.camera.to_camera(x, y)
        t = age / life
        # Puffs fade as they get old, and also as the camera drives through
        # them (otherwise one would suddenly fill the whole screen).
        strength = puff_strength * (1 - t) ** 1.5 * min(1.0, (depth - 20) / 80)
        if strength < 0.06:
            return
        radius = size * (1 + 2.5 * t)          # it spreads out as it fades
        glows = self.smoke_glows
        spray = puff_strength < 1
        lit = self.lights.brake > 0.4 or (spray and self.lights.headlights > 0.5)
        if lit and math.hypot(x - self.car_rear[0], y - self.car_rear[1]) < 70:
            glows = self.red_smoke_glows
        image = self.scaled(glows[min(3, int(strength * 4))],
                            FOCAL * radius * 2 / depth, FOCAL * radius * 1.7 / depth)
        screen.blit(image, image.get_rect(center=self.project(side, depth, h + radius * 0.5)),
                    special_flags=pygame.BLEND_RGB_ADD)

    # ------------------------------------------------------------------
    # Things that stand up off the road
    # ------------------------------------------------------------------

    def draw_building(self, screen, b):
        cam = self.camera
        top = b.height
        cx, w = self.cx, self.w
        time = self.time
        for wall in b.walls:
            # Only draw walls that face the camera.
            if (cam.x - wall.ax) * wall.nx + (cam.y - wall.ay) * wall.ny <= 0:
                continue
            sa, da, _ = cam.to_camera(wall.ax, wall.ay)
            sb, db, _ = cam.to_camera(wall.bx, wall.by)
            if da < NEAR and db < NEAR:
                continue
            depth = (max(da, NEAR) + max(db, NEAR)) / 2
            haze = self.fog(depth)
            points = self.project_polygon([(sa, da, 0), (sb, db, 0), (sb, db, top), (sa, da, top)])
            if not points:
                continue
            wall_color = wall.color if self.wall_shade >= 1 else shade(wall.color, self.wall_shade)
            pygame.draw.polygon(screen, lerp_color(wall_color, self.fog_color, haze), points)

            # Faint line along the roof edge so the building's shape stands out.
            roof = self.project_segment((sa, da, top), (sb, db, top))
            if roof:
                pygame.draw.line(screen, lerp_color(wall.edge, self.fog_color, haze), roof[0], roof[1], 2)

            if depth > self.window_distance or not wall.windows:
                continue
            # Windows: work out where each one lands on the (slanted) wall.
            window_colors = {}
            ds, dd = sb - sa, db - da
            for u0, u1, h0, h1, color, tv in wall.windows:
                d0, d1 = da + dd * u0, da + dd * u1
                if d0 < NEAR or d1 < NEAR:
                    continue
                x0 = cx + FOCAL * (sa + ds * u0) / d0
                x1 = cx + FOCAL * (sa + ds * u1) / d1
                if (x0 < 0 and x1 < 0) or (x0 > w and x1 > w):
                    continue
                if tv is None:
                    c = window_colors.get(color)
                    if c is None:
                        c = window_colors[color] = lerp_color(color, self.fog_color, haze * 0.85)
                else:
                    # A TV: the blue light flickers as the picture changes.
                    flicker = 0.45 + 0.55 * abs(math.sin(time * 3.1 + tv) * math.sin(time * 7.3 + tv * 2))
                    c = lerp_color(shade(color, flicker), self.fog_color, haze * 0.85)
                bottom0 = HORIZON_Y + FOCAL * (CAMERA_HEIGHT - h0) / d0
                top0 = HORIZON_Y + FOCAL * (CAMERA_HEIGHT - h1) / d0
                bottom1 = HORIZON_Y + FOCAL * (CAMERA_HEIGHT - h0) / d1
                top1 = HORIZON_Y + FOCAL * (CAMERA_HEIGHT - h1) / d1
                if abs(bottom1 - bottom0) < 1.5 and abs(x1 - x0) < 14:
                    # Small or seen straight on: a plain rectangle looks the same
                    # and is much quicker to draw than a slanted shape.
                    pygame.draw.rect(screen, c, (min(x0, x1), top0, max(1, abs(x1 - x0)),
                                                 max(1, bottom0 - top0)))
                else:
                    pygame.draw.polygon(screen, c, [(x0, bottom0), (x1, bottom1),
                                                    (x1, top1), (x0, top0)])

        if self.splash and self.splash[0] is b:
            self.draw_splash(screen)

    def draw_splash(self, screen):
        """The patch of light where the headlights hit a wall."""
        _, x, y, strength = self.splash
        side, depth, _ = self.camera.to_camera(x, y)
        if depth < NEAR * 2:
            return
        image = self.splash_glows[min(3, int(strength * 4))]
        image = self.scaled(image, 2 * FOCAL * 75 / depth, 2 * FOCAL * 32 / depth)
        center = self.project(side, depth, 13)
        screen.blit(image, image.get_rect(center=center), special_flags=pygame.BLEND_RGB_ADD)

    def draw_lamp(self, screen, lamp):
        """A streetlight: a pole, an arm over the road and a glowing lamp."""
        cam = self.camera
        s0, d0, _ = cam.to_camera(lamp.x, lamp.y)
        s1, d1, _ = cam.to_camera(lamp.hx, lamp.hy)
        if d1 < NEAR * 2:
            return
        haze = self.fog(d0)
        post = lerp_color(LAMP_POST_COLOR, self.fog_color, haze)
        base = self.project(s0, d0, 0)
        pole_top = self.project(s0, d0, LAMP_HEIGHT + 4)
        head = self.project(s1, d1, LAMP_HEIGHT)
        width = max(1, int(FOCAL * 2.2 / d0))
        pygame.draw.line(screen, post, base, pole_top, width)
        pygame.draw.line(screen, post, pole_top, head, max(1, width - 1))

        glows = self.lamp_glows[lamp.color]
        on = lamp.brightness(self.time) > 0.5
        if on:
            size = 2 * FOCAL * 70 / d1
            if size >= 8 and d1 < LAMP_HAZE_DISTANCE:
                # Rain in the air makes the haze around the lamp brighter.
                wash = glows["rain wash" if self.weather.rain > 0.25 else "wash"]
                self.add_glow(screen, wash, d1, head, size, size)
            core = 2 * FOCAL * 18 / d1
            if core >= 4:
                self.add_glow(screen, glows["core"], d1, head, core, core * 0.8)
        bulb = lamp.color if on else (60, 50, 40)
        radius = max(1, int(FOCAL * 3.5 / d1))
        pygame.draw.ellipse(screen, lerp_color(bulb, self.fog_color, haze * 0.5),
                            (head[0] - radius * 1.4, head[1] - radius * 0.5,
                             radius * 2.8, radius * 1.2))

    def draw_tree(self, screen, tree):
        x, y, r, color = tree
        side, depth, _ = self.camera.to_camera(x, y)
        haze = self.fog(depth)
        crown_height = r * 1.6 + 12
        base = self.project(side, depth, 0)
        crown = self.project(side, depth, crown_height)
        pygame.draw.line(screen, lerp_color(TRUNK_COLOR, self.fog_color, haze), base, crown,
                         max(1, int(FOCAL * 3 / depth)))
        radius = max(1, int(FOCAL * r * 1.1 / depth))
        pygame.draw.circle(screen, lerp_color(color, self.fog_color, haze), crown, radius)
        highlight = (crown[0] - radius * 0.3, crown[1] - radius * 0.3)
        pygame.draw.circle(screen, lerp_color(shade(color, 1.3), self.fog_color, haze),
                           highlight, max(1, radius // 2))

    def draw_beacon(self, screen, marker):
        """A tall beam of light over the marker, visible from far away."""
        x, y, color, label = marker
        side, depth, _ = self.camera.to_camera(x, y)
        base = self.project(side, depth, 0)
        if depth > 80:
            top = self.project(side, depth, BEACON_HEIGHT)
            beam = self.beams.get(color)
            if beam is None:
                beam = self.beams[color] = make_beam(color)
            width = max(4, FOCAL * 30 / depth)
            image = self.scaled(beam, width, base[1] - top[1])
            screen.blit(image, (base[0] - image.get_width() / 2, top[1]),
                        special_flags=pygame.BLEND_RGB_ADD)
        # Name tag floating above the marker.
        if depth < GROUND_DISTANCE:
            self.name_tag(screen, label, (15, 15, 20), color, self.project(side, depth, 70))

    def name_tag(self, screen, words, text_color, box_color, anchor):
        """A name tag floating in the city: over a delivery marker, the garage
        or a gas station. anchor is where its bottom middle goes. When the
        view is drawn smaller and stretched (the web version), the tags are
        kept and drawn after the stretch, at full size, so the writing stays sharp."""
        if self.stretching:
            self.late_tags.append((words, text_color, box_color, anchor))
        else:
            self.draw_tag(screen, self.label_font, words, text_color, box_color, anchor)

    def draw_tag(self, screen, font, words, text_color, box_color, anchor):
        text = self.labels.get((words, text_color, font))
        if text is None:
            text = self.labels[words, text_color, font] = font.render(words, True, text_color)
        box = text.get_rect(midbottom=(anchor[0], anchor[1])).inflate(12, 6)
        pygame.draw.rect(screen, box_color, box, border_radius=4)
        screen.blit(text, text.get_rect(center=box.center))
        return box

    def light_on_car(self, car):
        """How much light falls on the car: moonlight plus nearby streetlights."""
        moon = 1 - 0.35 * self.overcast()        # clouds hide the moon
        r, g, b = (c * moon for c in CAR_AMBIENT)
        reach = 190                              # (less than the 200-pixel squares of lamp_grid)
        gx, gy = int(car.x // 200), int(car.y // 200)
        for cell in ((gx - 1, gy - 1), (gx, gy - 1), (gx + 1, gy - 1), (gx - 1, gy), (gx, gy),
                     (gx + 1, gy), (gx - 1, gy + 1), (gx, gy + 1), (gx + 1, gy + 1)):
            for lamp in self.lamp_grid.get(cell, ()):
                d = math.hypot(lamp.hx - car.x, lamp.hy - car.y)
                if d < reach:
                    k = (1 - d / reach) ** 2 * 1.1 * lamp.brightness(self.time)
                    r += lamp.color[0] / 255 * k
                    g += lamp.color[1] / 255 * k
                    b += lamp.color[2] / 255 * k
        return min(r, 1.4), min(g, 1.4), min(b, 1.4)

    def draw_car(self, screen, car):
        cam = self.camera
        fx, fy = car.direction()
        rx, ry = -fy, fx
        x0, y0 = car.x, car.y
        lights = self.lights

        # Dark shadow under the car.
        shadow = [cam.to_camera(x0 + fx * a + rx * s, y0 + fy * a + ry * s)
                  for a, s in ((-28, -15), (28, -15), (28, 15), (-28, 15))]
        points = self.project_polygon(shadow)
        if points:
            pygame.draw.polygon(screen, (4, 4, 7), points)

        # Paint colors, lit by the moon and any streetlights overhead.
        lr, lg, lb = self.light_on_car(car)
        colors = {key: (min(255, int(c[0] * lr)), min(255, int(c[1] * lg)), min(255, int(c[2] * lb)))
                  for key, c in CAR_COLORS.items()}
        # Lights glow on their own. Tail lights are dim while driving and
        # bright when braking.
        running = 1.0 if lights.headlights > 0.5 else 0.5
        colors["tail"] = lerp_color(shade(TAIL_DIM, running), TAIL_BRIGHT, lights.brake)
        colors["brake3"] = lerp_color(BRAKE3_OFF, BRAKE3_ON, lights.brake)
        colors["reverse"] = REVERSE_ON if lights.reversing else REVERSE_OFF
        colors["head"] = lerp_color((120, 120, 110), (255, 252, 230), lights.headlights)
        colors["plate"] = (200, 200, 185) if lights.headlights > 0.5 else (90, 90, 85)

        # The body sits on springs: it tips forwards when braking, backwards
        # when accelerating and leans out in corners. The front wheels turn
        # with the steering.
        pitch, roll = math.radians(car.pitch), math.radians(car.roll)
        cp, sp = math.cos(pitch), math.sin(pitch)
        cr, sr = math.cos(roll), math.sin(roll)
        steer = math.radians(car.wheel_angle)
        cw, sw = math.cos(steer), math.sin(steer)

        def tilt(a, s, h, pivot=BODY_PIVOT_HEIGHT):
            """Lean a point on the body sideways (roll), then forwards (pitch)."""
            h -= pivot
            s, h = s * cr + h * sr, h * cr - s * sr
            a, h = a * cp + h * sp, h * cp - a * sp
            return a, s, h + pivot

        cam_h = CAMERA_HEIGHT
        for face in self.car_faces:
            if face.part == "body":
                face_points = [tilt(a, s, h) for a, s, h in face.points]
                na, ns, nh = tilt(*face.normal, pivot=0)
            elif face.part == "front wheel":
                pa, ps = face.pivot      # turn around the middle of the wheel
                face_points = [(pa + (a - pa) * cw + (s - ps) * sw,
                                ps - (a - pa) * sw + (s - ps) * cw, h) for a, s, h in face.points]
                na, ns, nh = face.normal
                na, ns = na * cw + ns * sw, ns * cw - na * sw
            else:
                face_points = face.points
                na, ns, nh = face.normal
            nx, ny = fx * na + rx * ns, fy * na + ry * ns
            a, s, h = face_points[0]
            px, py = x0 + fx * a + rx * s, y0 + fy * a + ry * s
            # Skip faces pointing away from the camera.
            if nx * (cam.x - px) + ny * (cam.y - py) + nh * (cam_h - h) <= 0:
                continue
            corners = [cam.to_camera(x0 + fx * a + rx * s, y0 + fy * a + ry * s, h)
                       for a, s, h in face_points]
            points = self.project_polygon(corners)
            if points:
                color = colors[face.color]
                if face.color not in GLOWING_PARTS:
                    color = shade(color, face.brightness)
                pygame.draw.polygon(screen, color, points)

        # Glow around the tail lights: soft while driving, big and bright when braking.
        if lights.reversing:
            glow, size = self.white_glow, 30
        else:
            strength = lights.brake + (0.3 if lights.headlights > 0.5 else 0.0)
            if strength < 0.05:
                return
            glow = self.red_glows[min(3, int(strength * 3.99))]
            size = 18 + 30 * lights.brake
        for s in (-9.25, 9.25):
            a, s, h = tilt(-26, s, 10.5)     # the lights tilt with the body
            side, depth, _ = cam.to_camera(x0 + fx * a + rx * s, y0 + fy * a + ry * s)
            if depth > NEAR:
                image = self.scaled(glow, FOCAL * size / depth, FOCAL * size * 0.8 / depth)
                screen.blit(image, image.get_rect(center=self.project(side, depth, h)),
                            special_flags=pygame.BLEND_RGB_ADD)
        if lights.brake > 0.3:
            a, s, h = tilt(-25.5, 0, 16.3)
            side, depth, _ = cam.to_camera(x0 + fx * a + rx * s, y0 + fy * a + ry * s)
            if depth > NEAR:
                image = self.scaled(self.red_glows[2], FOCAL * 22 / depth, FOCAL * 9 / depth)
                screen.blit(image, image.get_rect(center=self.project(side, depth, h)),
                            special_flags=pygame.BLEND_RGB_ADD)
