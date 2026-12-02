"""
Night Deliveries
================
A driving game made with Python and pygame.

You drive a car around a small city at night, seen from a camera behind
the car (a "pseudo-3D" view). Everything is drawn with basic pygame shapes,
so there are no image or sound files to load.

How the code is split up:
  * main.py       - the game: city layout, car physics, delivery jobs, HUD
  * customers.py  - the customers (and what they say), delivery deadlines,
                    and your reputation
  * renderer3d.py - draws the city in 3D from behind the car, plus the
                    lighting, wet-road reflections, skid marks and tire smoke
  * weather.py    - the changing weather and the falling rain
  * traffic.py    - the other cars, their drivers, and the traffic lights
  * garage.py     - Midnight Motors, the garage where you buy car upgrades
  * home.py       - the home screen (Continue, New Game, Quit)
  * audio.py      - the sounds: engine, tyres, rain, the city, and the car radio
  * fuel.py       - the fuel tank, the gas stations and the tow truck
  * savegame.py   - saving your progress to a JSON file, and loading it
  * ui.py         - neon writing and panels shared by the menus

The game logic works on a flat 2D map (like looking down from above), and
the renderer turns that map into the 3D view.

Run it with:  python main.py
"""

import asyncio
import math
import random
import sys
from collections import namedtuple

import pygame

from audio import Audio
from customers import (CUSTOMER_BY_NAME, GIVE_UP, GRADES, KINDS, LATE, PERSONALITIES, RANKS, Reputation,
                       clock, draw_stars, job_pay, time_limit)
from fuel import AMBER as FUEL_COLOR, LOW, TANK as FUEL_TANK, FuelSystem, GasStation, draw_pump_icon
from garage import UPGRADES, Garage, GarageSpot, apply_upgrades
from home import CityBackdrop, HomeScreen
from renderer3d import LITE, RENDER_SCALE, CarLights, Renderer, make_glow
from savegame import SaveFile, summary
from traffic import Traffic
from weather import RainEffects, Weather

# ----------------------------------------------------------------------------
# Settings
# ----------------------------------------------------------------------------
SCREEN_W, SCREEN_H = 1024, 720
FPS = 60
IN_BROWSER = sys.platform == "emscripten"     # the web version (see "The web version" in README.md)
# The size the 3D view is drawn at: the whole screen, or half of it in the
# web version, where it's then stretched to fill the screen (see renderer3d.py).
VIEW_W, VIEW_H = int(SCREEN_W * RENDER_SCALE), int(SCREEN_H * RENDER_SCALE)
# The longest a frame is allowed to count as. In the web version frames take
# longer, so this is longer too, or the whole game would run in slow motion.
MAX_FRAME_TIME = 1 / 15 if LITE else 0.05

# The city is a grid: roads run across and down, and the squares between
# them ("blocks") are filled with buildings or parks.
ROAD_W = 140                    # width of every road, in pixels
CELL = 480                      # distance from the start of one road to the next
COLS, ROWS = 6, 5               # how many blocks across and down
WORLD_W = COLS * CELL + ROAD_W  # total size of the city in pixels
WORLD_H = ROWS * CELL + ROAD_W
SIDEWALK = 16                   # width of the sidewalk around each block

# Colors (R, G, B). Kept dark so it looks like night time.
ROAD_COLOR = (36, 38, 46)
LANE_COLOR = (190, 160, 60)
CROSSWALK_COLOR = (120, 122, 130)
SIDEWALK_COLOR = (62, 64, 74)
CURB_COLOR = (90, 92, 102)
ALLEY_COLOR = (24, 24, 30)
GRASS_COLOR = (18, 44, 28)
PATH_COLOR = (58, 54, 46)
TREE_COLORS = [(16, 64, 34), (20, 76, 40), (14, 56, 30)]
ROOF_COLORS = [(44, 46, 66), (52, 44, 58), (40, 52, 60), (58, 54, 50), (36, 40, 52)]
WINDOW_LIT = [(255, 214, 120), (255, 236, 170), (180, 220, 255)]
WINDOW_DARK = (24, 26, 38)
STREETLIGHT_GLOW = (70, 58, 30)
TEXT_COLOR = (225, 225, 235)
KEY_COLOR = (255, 200, 80)
TITLE_COLOR = (255, 200, 80)
PICKUP_COLOR = (80, 225, 120)     # green markers: where to collect a package
DROPOFF_COLOR = (255, 150, 50)    # orange markers: where to deliver it
MONEY_COLOR = (120, 230, 140)
DIM_TEXT_COLOR = (165, 165, 180)

ARRIVE_RADIUS = 45      # how close (in pixels) the car must get to a marker
MINIMAP_SCALE = 0.07    # the minimap is the city shrunk to 7% of its size


# ----------------------------------------------------------------------------
# Building the city
# ----------------------------------------------------------------------------
# The city is laid out once at the start. It's drawn as a flat map image
# (used for the minimap), and the same layout is also saved as lists of
# shapes (buildings, lamps, trees, road markings) for the 3D renderer.

City = namedtuple("City", "image solids ground markings buildings trees lamps puddles "
                          "road_color sidewalk_color garage")


def draw_lane_line(world, start, end, pos, horizontal, markings):
    """Dashed yellow line down the middle of one stretch of road."""
    dash, gap = 28, 22
    p = start
    while p + dash <= end:
        if horizontal:
            rect = pygame.Rect(p, pos - 2, dash, 4)
        else:
            rect = pygame.Rect(pos - 2, p, 4, dash)
        pygame.draw.rect(world, LANE_COLOR, rect)
        markings.append((rect, LANE_COLOR))
        p += dash + gap


def draw_crosswalks(world, ix, iy, markings):
    """Zebra stripes on each road leading into the intersection at (ix, iy)."""
    stripe, gap, depth = 8, 8, 18
    stripes = []
    # Left and right of the intersection, across the road running sideways.
    for x in (ix - depth - 6, ix + ROAD_W + 6):
        if x >= 0 and x + depth <= WORLD_W:
            for y in range(iy + 10, iy + ROAD_W - 10, stripe + gap):
                stripes.append(pygame.Rect(x, y, depth, stripe))
    # Above and below the intersection, across the road running up and down.
    for y in (iy - depth - 6, iy + ROAD_W + 6):
        if y >= 0 and y + depth <= WORLD_H:
            for x in range(ix + 10, ix + ROAD_W - 10, stripe + gap):
                stripes.append(pygame.Rect(x, y, stripe, depth))
    for rect in stripes:
        pygame.draw.rect(world, CROSSWALK_COLOR, rect)
        markings.append((rect, CROSSWALK_COLOR))


def draw_stop_lines(world, i, j, markings):
    """A line across each lane coming into the crossroads (i, j), just before
    the crosswalk: where cars wait at a red light. The corners of the city
    have no traffic lights, so they don't get any."""
    roads = [(dx, dy) for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1))
             if 0 <= i - dx <= COLS and 0 <= j - dy <= ROWS]     # roads that lead in
    if len(roads) < 3:
        return
    cx, cy = i * CELL + ROAD_W // 2, j * CELL + ROAD_W // 2
    for dx, dy in roads:                 # (dx, dy) is the way the cars are heading
        rx, ry = -dy, dx                 # their lane is on the right-hand side of the road
        xs, ys = [], []
        for along in (97, 100):
            for across in (3, ROAD_W // 2 - 4):
                xs.append(cx - dx * along + rx * across)
                ys.append(cy - dy * along + ry * across)
        rect = pygame.Rect(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))
        pygame.draw.rect(world, CROSSWALK_COLOR, rect)
        markings.append((rect, CROSSWALK_COLOR))


def draw_window(world, x, y, size, rng):
    color = rng.choice(WINDOW_LIT) if rng.random() < 0.4 else WINDOW_DARK
    pygame.draw.rect(world, color, (x, y, size, size))


def draw_building(world, rect, rng):
    """One building seen from above: a roof with lit windows around the edge."""
    roof = rng.choice(ROOF_COLORS)
    edge = tuple(min(255, c + 22) for c in roof)
    pygame.draw.rect(world, roof, rect)

    # Windows along all four outside walls.
    win, step = 6, 14
    for x in range(rect.left + 8, rect.right - 8 - win, step):
        draw_window(world, x, rect.top + 4, win, rng)
        draw_window(world, x, rect.bottom - 4 - win, win, rng)
    for y in range(rect.top + 8 + step, rect.bottom - 8 - win - step, step):
        draw_window(world, rect.left + 4, y, win, rng)
        draw_window(world, rect.right - 4 - win, y, win, rng)
    pygame.draw.rect(world, edge, rect, 2)

    # The middle of the roof, with a few air-conditioning units on top.
    inner = rect.inflate(-28, -28)
    if inner.width > 30 and inner.height > 30:
        pygame.draw.rect(world, tuple(max(0, c - 8) for c in roof), inner)
        pygame.draw.rect(world, edge, inner, 1)
        for _ in range(rng.randint(1, 3)):
            w, h = rng.randint(12, 26), rng.randint(10, 20)
            x = rng.randint(inner.left + 4, max(inner.left + 4, inner.right - w - 4))
            y = rng.randint(inner.top + 4, max(inner.top + 4, inner.bottom - h - 4))
            pygame.draw.rect(world, (70, 72, 82), (x, y, w, h))
            pygame.draw.rect(world, (40, 42, 50), (x, y, w, h), 1)
    return roof


def draw_buildings(world, area, rng):
    """Split a block into 1 to 4 buildings with narrow alleys between them.

    Returns each building's (rectangle, color).
    """
    cols = rng.choice([1, 2, 2])
    rows = rng.choice([1, 2, 2])
    gap = 10
    w = (area.width - gap * (cols - 1)) // cols
    h = (area.height - gap * (rows - 1)) // rows
    pygame.draw.rect(world, ALLEY_COLOR, area)
    buildings = []
    for c in range(cols):
        for r in range(rows):
            rect = pygame.Rect(area.left + c * (w + gap), area.top + r * (h + gap), w, h)
            buildings.append((rect, draw_building(world, rect, rng)))
    return buildings


def draw_park(world, area, rng):
    """A small park: grass, two crossing footpaths and some trees.

    Returns the trees as (x, y, radius, color).
    """
    trees = []
    pygame.draw.rect(world, GRASS_COLOR, area)
    pygame.draw.rect(world, PATH_COLOR, (area.centerx - 8, area.top, 16, area.height))
    pygame.draw.rect(world, PATH_COLOR, (area.left, area.centery - 8, area.width, 16))
    for _ in range(30):
        r = rng.randint(10, 20)
        x = rng.randint(area.left + r, area.right - r)
        y = rng.randint(area.top + r, area.bottom - r)
        if abs(x - area.centerx) < r + 10 or abs(y - area.centery) < r + 10:
            continue  # keep the paths clear
        color = rng.choice(TREE_COLORS)
        pygame.draw.circle(world, (8, 30, 16), (x + 3, y + 3), r)       # shadow
        pygame.draw.circle(world, color, (x, y), r)                     # leaves
        pygame.draw.circle(world, (30, 92, 50), (x - r // 3, y - r // 3), r // 3)
        trees.append((x, y, r, color))
    pygame.draw.rect(world, (30, 70, 40), area, 3)  # hedge around the edge
    return trees


def sidewalk_lamp(block, side, fraction):
    """A streetlight on the sidewalk along one side of a block.

    Returns (x, y, dx, dy): where the pole stands, and the direction its arm
    leans out over the road.
    """
    inset = 6   # distance from the curb
    if side == "top":
        return block.left + block.width * fraction, block.top + inset, 0, -1
    if side == "bottom":
        return block.left + block.width * fraction, block.bottom - inset, 0, 1
    if side == "left":
        return block.left + inset, block.top + block.height * fraction, -1, 0
    return block.right - inset, block.top + block.height * fraction, 1, 0


def build_city(seed=7):
    """Lay out the whole city.

    Returns a City with the flat map image, the rectangles the car can't
    drive through, and the shapes the 3D renderer needs. Using a fixed seed
    means the city is the same every time you play.
    """
    rng = random.Random(seed)
    height_rng = random.Random(seed + 1)   # separate, so the layout stays the same
    world = pygame.Surface((WORLD_W, WORLD_H)).convert()
    world.fill(ROAD_COLOR)   # start with all road, then add blocks on top
    solids, lamps, ground, markings, buildings, trees = [], [], [], [], [], []

    # Dashed center lines on every stretch of road between intersections.
    for j in range(ROWS + 1):
        for i in range(COLS):
            draw_lane_line(world, i * CELL + ROAD_W + 30, (i + 1) * CELL - 30,
                           j * CELL + ROAD_W // 2, True, markings)
    for i in range(COLS + 1):
        for j in range(ROWS):
            draw_lane_line(world, j * CELL + ROAD_W + 30, (j + 1) * CELL - 30,
                           i * CELL + ROAD_W // 2, False, markings)

    # Crosswalks around every intersection, and stop lines for the traffic lights.
    for i in range(COLS + 1):
        for j in range(ROWS + 1):
            draw_crosswalks(world, i * CELL, j * CELL, markings)
            draw_stop_lines(world, i, j, markings)

    # City blocks: a sidewalk all the way around, buildings or a park inside.
    for i in range(COLS):
        for j in range(ROWS):
            block = pygame.Rect(i * CELL + ROAD_W, j * CELL + ROAD_W,
                                CELL - ROAD_W, CELL - ROAD_W)
            pygame.draw.rect(world, SIDEWALK_COLOR, block)
            pygame.draw.rect(world, CURB_COLOR, block, 3)
            # Ground pieces: (rectangle, color, outline color, mostly hidden under buildings?)
            ground.append((block, SIDEWALK_COLOR, CURB_COLOR, False))

            inner = block.inflate(-SIDEWALK * 2, -SIDEWALK * 2)
            solids.append(inner)
            if rng.random() < 0.18:
                trees += draw_park(world, inner, rng)
                ground.append((inner, GRASS_COLOR, None, False))
                markings.append((pygame.Rect(inner.centerx - 8, inner.top, 16, inner.height), PATH_COLOR))
                markings.append((pygame.Rect(inner.left, inner.centery - 8, inner.width, 16), PATH_COLOR))
            else:
                ground.append((inner, ALLEY_COLOR, None, True))
                # Buildings get taller towards the middle of the city (downtown).
                middle = 1 - math.hypot(block.centerx - WORLD_W / 2,
                                        block.centery - WORLD_H / 2) / math.hypot(WORLD_W / 2, WORLD_H / 2)
                for rect, color in draw_buildings(world, inner, rng):
                    height = height_rng.randint(70, 150) + int(middle * 180)
                    buildings.append((rect, color, height))

            # Streetlights along every side of the block, on the sidewalk, leaning
            # out over the road. The two sides of each road get their lights at
            # different spots, so they alternate down the street.
            for side, fraction in (("top", 0.25), ("top", 0.75), ("bottom", 0.5),
                                   ("left", 0.25), ("left", 0.75), ("right", 0.5)):
                lamps.append(sidewalk_lamp(block, side, fraction))

    # The garage, and the streetlight that stood in front of its door moves aside.
    garage = garage_spot(buildings)
    for i, (x, y, dx, dy) in enumerate(lamps):
        if abs(x - garage.door_x) < 40 and abs(y - garage.door_y) < 40:
            lamps[i] = (garage.building.left - 5, y, dx, dy)

    # Light from the streetlights, then the lamps themselves on top.
    glow = make_glow(80, STREETLIGHT_GLOW)
    for x, y, _, _ in lamps:
        world.blit(glow, glow.get_rect(center=(x, y)), special_flags=pygame.BLEND_RGB_ADD)
    for x, y, _, _ in lamps:
        pygame.draw.circle(world, (30, 30, 34), (x, y), 5)
        pygame.draw.circle(world, (255, 200, 120), (x, y), 3)

    return City(world, solids, ground, markings, buildings, trees, lamps, make_puddles(seed + 2),
                ROAD_COLOR, SIDEWALK_COLOR, garage)


GARAGE_BLOCK = (2, 1)    # the city block the garage is in

# Luna Fuel gas stations, spread round the city: (name, block col, block row,
# side of the block). They're on "top" and "left" sides, where the middle of
# the sidewalk has no streetlight in the way.
GAS_STATIONS = [("Luna Fuel Westside", 0, 2, "top"), ("Luna Fuel Uptown", 4, 0, "left"),
                ("Luna Fuel Southgate", 2, 3, "top"), ("Luna Fuel Eastside", 5, 3, "left")]


def make_gas_stations():
    stations = []
    for name, col, row, side in GAS_STATIONS:
        block = pygame.Rect(col * CELL + ROAD_W, row * CELL + ROAD_W, CELL - ROAD_W, CELL - ROAD_W)
        if side == "top":
            curb, out = (block.centerx, block.top), (0, -1)
        else:
            curb, out = (block.left, block.centery), (-1, 0)
        stations.append(GasStation(name, curb[0], curb[1], out, ROAD_W))
    return stations


def garage_spot(buildings):
    """Where the garage is: on the ground floor of the right-hand building
    along the top of GARAGE_BLOCK, facing the road the player starts on.
    The bay where you stop to go in is in the lane in front of its door."""
    col, row = GARAGE_BLOCK
    block = pygame.Rect(col * CELL + ROAD_W, row * CELL + ROAD_W, CELL - ROAD_W, CELL - ROAD_W)
    inner = block.inflate(-SIDEWALK * 2, -SIDEWALK * 2)
    rect = max((r for r, _, _ in buildings if r.top == inner.top and inner.contains(r)),
               key=lambda r: r.left)
    bay = pygame.Rect(0, 0, 110, 50)
    bay.center = (rect.centerx, block.top - 32)     # in the lane, like the delivery spots
    return GarageSpot(rect.centerx, rect.top, (0, -1), bay, rect)


START = (CELL + ROAD_W + 60, CELL + ROAD_W * 3 // 4)   # where the car starts (facing right)


def make_puddles(seed, count=80):
    """Spots on the roads where puddles form when it rains.

    Each puddle is (x, y, outline, threshold). The outline is a wobbly oval
    (points around the middle of the puddle). threshold is how full the
    puddles have to get before this one appears, so a few show up in light
    rain and more in heavy rain. Most are along the curbs, where water collects.
    (None are right where the car starts, so the first view is clear.)
    """
    rng = random.Random(seed)
    puddles = []
    while len(puddles) < count:
        horizontal = rng.random() < 0.5
        road_start = rng.randint(0, ROWS if horizontal else COLS) * CELL
        along = rng.uniform(20, (WORLD_W if horizontal else WORLD_H) - 20)
        if rng.random() < 0.7:     # next to a curb
            across = road_start + rng.choice([rng.uniform(14, 30), ROAD_W - rng.uniform(14, 30)])
        else:
            across = road_start + rng.uniform(30, ROAD_W - 30)
        long, wide = rng.uniform(16, 46), rng.uniform(9, 22)   # longer along the road
        p1, p2 = rng.uniform(0, math.tau), rng.uniform(0, math.tau)
        outline = []
        for i in range(14):
            a = i * math.tau / 14
            r = 1 + 0.18 * math.sin(2 * a + p1) + 0.1 * math.sin(3 * a + p2)
            along_part, across_part = math.cos(a) * long * r, math.sin(a) * wide * r
            outline.append((along_part, across_part) if horizontal else (across_part, along_part))
        x, y = (along, across) if horizontal else (across, along)
        threshold = rng.uniform(0.0, 0.7)
        if math.hypot(x - START[0], y - START[1]) > 250:
            puddles.append((x, y, outline, threshold))
    return puddles


# ----------------------------------------------------------------------------
# Delivery jobs
# ----------------------------------------------------------------------------

Place = namedtuple("Place", "name x y")
# A delivery job. kind is "relaxed", "standard", "urgent" or "vip"; customer
# is who it's for; time_limit is in seconds (None = no time limit); route is
# the distance by road and turns the number of corners on the way.
Job = namedtuple("Job", "cargo pickup dropoff reward kind customer time_limit route turns")


def curb_spot(col, row, side):
    """A point on the road next to the middle of one side of a city block.

    col and row pick the block (0, 0 is the top-left one), and side is
    "top", "bottom", "left" or "right".
    """
    left = col * CELL + ROAD_W
    top = row * CELL + ROAD_W
    size = CELL - ROAD_W
    offset = 32   # how far out into the road the spot is
    if side == "top":
        return left + size // 2, top - offset
    if side == "bottom":
        return left + size // 2, top + size + offset
    if side == "left":
        return left - offset, top + size // 2
    return left + size + offset, top + size // 2


# Shops where packages are picked up: (name, what they sell, (col, row, side))
SHOPS = [
    ("Luigi's Pizza", "Pizza", (0, 0, "bottom")),
    ("Corner Market", "Groceries", (3, 1, "right")),
    ("Green Leaf Florist", "Flowers", (1, 2, "bottom")),
    ("Night Owl Pharmacy", "Medicine", (4, 3, "left")),
    ("Page Turner Books", "Books", (5, 0, "bottom")),
    ("Quick Parcel Depot", "Parcel", (2, 4, "top")),
]

# Places packages get delivered to: (name, (col, row, side))
DESTINATIONS = [
    ("Maple Apartments", (5, 4, "left")),
    ("City Hospital", (4, 1, "top")),
    ("Riverside House", (0, 4, "top")),
    ("Sunset Hotel", (2, 0, "right")),
    ("Oak Street Office", (1, 3, "right")),
    ("College Dorms", (3, 2, "bottom")),
    ("Fire Station", (5, 2, "top")),
    ("Hilltop Cottage", (0, 2, "right")),
]

PICKUP_PLACES = [(Place(name, *curb_spot(*spot)), cargo) for name, cargo, spot in SHOPS]
DROPOFF_PLACES = [Place(name, *curb_spot(*spot)) for name, spot in DESTINATIONS]
# The same places, found by their names (a saved game stores jobs by place names).
PICKUP_BY_NAME = {place.name: (place, cargo) for place, cargo in PICKUP_PLACES}
DROPOFF_BY_NAME = {place.name: place for place in DROPOFF_PLACES}


def job_reward(pickup, dropoff):
    """Longer trips pay more: the reward grows with the distance between the
    pickup and the destination, rounded to the nearest $5."""
    distance = abs(pickup.x - dropoff.x) + abs(pickup.y - dropoff.y)
    return 5 * round((15 + distance / 50) / 5)


def road_exits(place):
    """The middles of the two crossroads at the ends of the stretch of road a place is on."""
    half = ROAD_W / 2
    i, j = int(place.x // CELL), int(place.y // CELL)
    if place.y % CELL < ROAD_W:          # on a road running across: crossroads to the left and right
        return [(i * CELL + half, j * CELL + half), ((i + 1) * CELL + half, j * CELL + half)]
    return [(i * CELL + half, j * CELL + half), (i * CELL + half, (j + 1) * CELL + half)]   # up and down


def road_route(a, b):
    """The shortest way by road from place a to place b.

    Returns (the points along the way, the distance, the number of corners).
    The roads are a grid, so the way goes from a to a crossroads at one end
    of its road, along one road and then (round one corner) another, to a
    crossroads at one end of b's road, then to b."""
    across = a.y % CELL < ROAD_W           # is a on a road running across?
    choices = []
    if road_exits(a) == road_exits(b):     # on the same stretch of road: straight there
        choices.append([(a.x, a.y), (b.x, b.y)])
    for start in road_exits(a):
        for end in road_exits(b):
            points = [(a.x, a.y), start]
            if start[0] != end[0] and start[1] != end[1]:
                # Keep going the same way at the first crossroads, then turn once.
                points.append((end[0], start[1]) if across else (start[0], end[1]))
            points += [end, (b.x, b.y)]
            choices.append([p for k, p in enumerate(points) if k == 0 or p != points[k - 1]])
    best = None
    for points in choices:
        length = sum(math.dist(p, q) for p, q in zip(points, points[1:]))
        turns = 0
        for p, q, s in zip(points, points[1:], points[2:]):
            first = math.atan2(q[1] - p[1], q[0] - p[0])
            second = math.atan2(s[1] - q[1], s[0] - q[0])
            if abs((second - first + math.pi) % math.tau - math.pi) > math.radians(30):
                turns += 1
        if best is None or (length, turns) < (best[1], best[2]):
            best = (points, length, turns)
    return best


def make_job(cargo, pickup, dropoff, kind, customer, pay_rate):
    """A delivery job: the pay comes from the distance, the kind of job and
    your rank; the time limit from the way by road, the kind of job and the customer."""
    _, route, turns = road_route(pickup, dropoff)
    reward = job_pay(job_reward(pickup, dropoff), kind, pay_rate)
    return Job(cargo, pickup, dropoff, reward, kind, customer, time_limit(route, turns, kind, customer),
               route, turns)


def make_job_offers(rng, reputation=None):
    """Random jobs, each starting at a different shop. Your reputation decides
    how many there are (2 or 3), the kinds of job, the customers and the pay."""
    reputation = reputation or Reputation(rng=rng)
    offers = []
    for pickup, cargo in rng.sample(PICKUP_PLACES, reputation.offer_count()):
        dropoff = rng.choice(DROPOFF_PLACES)
        kind = reputation.choose_kind(rng, cargo)
        customer = reputation.choose_customer(rng, kind, [job.customer for job in offers])
        offers.append(make_job(cargo, pickup, dropoff, kind, customer, reputation.rank().pay))
    return offers


# ----------------------------------------------------------------------------
# The player's car
# ----------------------------------------------------------------------------
# The driving physics is a simple version of how a real car behaves:
#
#   * Momentum. The car has a velocity (vx, vy) that is separate from the way
#     it's pointing. Steering changes where the car POINTS straight away, but
#     the tires need a moment to change where it's GOING. That's what makes
#     it feel heavy.
#   * The engine pushes hardest when pulling away, and its push fades as the
#     car speeds up. Air drag and rolling resistance slow the car down, so
#     the speed builds up and dies away smoothly.
#   * The tires stop the car sliding sideways, but only up to a limit (their
#     "grip"). Turn sharply at speed and the back of the car slides out a
#     little (a drift) until the tires catch it again.
#   * Steering works like real front wheels: how fast the car turns depends
#     on its speed and how far the wheels are turned. At high speed the
#     wheels can't be turned as far, so the car is steadier and less twitchy.
#   * Braking moves the car's weight onto the front wheels (it turns in more
#     sharply and the back gets lighter), accelerating moves it to the back
#     (it turns a little wider).
#   * The pedals and the steering wheel move smoothly rather than instantly,
#     and the body leans on its springs (the renderer draws that).

def whole_number(value, default):
    """A whole number from the save file, never below zero (or `default` if it isn't a number)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return default
    return max(0, int(value))


def number(value, default):
    """A number from the save file (or `default` if it isn't a number)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return default
    return float(value)


def saved_job(data, reputation):
    """A job from the save file, or None if it's missing or doesn't make sense.
    (The reward and time limit are worked out again from the places, the kind
    of job and the customer, the same way as always.)"""
    if not isinstance(data, dict) or not isinstance(data.get("pickup"), str) \
            or not isinstance(data.get("dropoff"), str):
        return None
    shop, dropoff = PICKUP_BY_NAME.get(data["pickup"]), DROPOFF_BY_NAME.get(data["dropoff"])
    if shop is None or dropoff is None:
        return None
    pickup, cargo = shop
    # Saves from before customers and deadlines (version 12) have no kind of
    # job: those jobs carry on with no time limit.
    kind = data.get("kind") if data.get("kind") in KINDS else "relaxed"
    customer = CUSTOMER_BY_NAME.get(data.get("customer"))
    if customer is None or (customer.personality == "celebrity") != (kind == "vip"):
        customer = reputation.choose_customer(random.Random(dropoff.name), kind)
    return make_job(cargo, pickup, dropoff, kind, customer, reputation.rank().pay)


def move_towards(value, target, step):
    """Move value towards target by at most step."""
    if value < target:
        return min(target, value + step)
    return max(target, value - step)


class Car:
    LENGTH = 50
    WIDTH = 26
    WHEELBASE = 32              # distance between the front and back wheels

    # Engine and brakes. Speeds are in pixels per second, and accelerations
    # (how quickly the speed changes) are in pixels per second, per second.
    ENGINE = 250                # the engine's push when pulling away...
    ENGINE_FADE = 505           # ...which fades away towards this speed
    MAX_SPEED = 420
    REVERSE_ENGINE = 160
    MAX_REVERSE_SPEED = 150
    BRAKING = 330               # brake pedal pressed all the way
    HANDBRAKE = 120             # the handbrake locks the back wheels
    ENGINE_BRAKING = 45         # slowing down when you lift off the gas
    ROLLING_RESISTANCE = 25     # tires rolling on the road
    AIR_DRAG = 0.0003           # air resistance, which grows with speed squared
    REVERSE_DELAY = 0.25        # seconds stopped with the brake held before reversing

    # Steering
    MAX_STEER = 32              # how far the front wheels turn (degrees) at low speed
    STEER_FADE = 210            # at this speed they only turn half as far
    STEER_RATE = 3.5            # how fast the steering wheel turns (full lock in about 0.3 s)
    STEER_RETURN = 6.0          # how fast it straightens up when you let go

    # Tires
    GRIP = 560                  # the most sideways push the tires can give
    CORNERING_STIFFNESS = 5700  # how strongly they fight a small sideways slide

    # Body lean (the body sits on springs)
    SPRING = 90                 # how stiff the springs are
    DAMPING = 9                 # how quickly the bouncing dies down

    def __init__(self, x, y, angle=0.0):
        self.start = (x, y, angle)
        self.power = 1.0        # how much push the engine gives: 0 when out of fuel (see fuel.py)
        self.reset()

    def reset(self):
        self.x, self.y, self.angle = self.start
        self.vx = self.vy = 0.0     # velocity: the way the car is actually moving
        self.gear = "D"             # "D" = drive, "R" = reverse
        self.gas = 0.0              # how far the gas pedal is pressed (0 to 1)
        self.brake = 0.0            # how far the brake pedal is pressed (0 to 1)
        self.steering = 0.0         # steering wheel: 1 = full left, -1 = full right
        self.wheel_angle = 0.0      # how far the front wheels are turned, in degrees
        self.stopped_time = 0.0     # time spent stopped with the brake held
        self.acceleration = 0.0     # change in forward speed (for the body lean)
        self.side_force = 0.0       # sideways push from the tires (for the body lean)
        self.sliding = False        # True while the tires have lost grip
        self.skid = 0.0             # how hard the tires are skidding: 0 to 1
        self.pitch = self.pitch_speed = 0.0   # body tipping forwards (degrees, + = nose down)
        self.roll = self.roll_speed = 0.0     # body leaning sideways (degrees, + = to the right)

    @property
    def speed(self):
        """Speed in the direction the car points (negative = going backwards)."""
        fx, fy = self.direction()
        return self.vx * fx + self.vy * fy

    @property
    def braking(self):
        """True while the brake pedal is pressed (the brake lights are on)."""
        return self.brake > 0.05

    @property
    def reversing(self):
        """True while in reverse gear (the reverse lights are on)."""
        return self.gear == "R"

    @property
    def slip_angle(self):
        """Angle between where the car points and where it's going, in degrees."""
        fx, fy = self.direction()
        forward = self.vx * fx + self.vy * fy
        sideways = self.vx * -fy + self.vy * fx
        if abs(forward) + abs(sideways) < 1:
            return 0.0
        return math.degrees(math.atan2(sideways, abs(forward)))

    def direction(self, angle=None):
        """Unit vector the car is facing. Angle 0 is right, 90 is up."""
        rad = math.radians(self.angle if angle is None else angle)
        return math.cos(rad), -math.sin(rad)   # minus because screen y goes down

    def outline(self, x, y, angle):
        """Six points around the edge of the car, used to check for crashes."""
        fx, fy = self.direction(angle)
        sx, sy = -fy, fx                      # points out the car's side
        half_len, half_wid = self.LENGTH / 2, self.WIDTH / 2
        points = []
        for along in (-half_len, 0, half_len):
            for across in (-half_wid, half_wid):
                points.append((x + fx * along + sx * across, y + fy * along + sy * across))
        return points

    def collides(self, x, y, angle, solids):
        """Would the car hit a building or the edge of the city here?"""
        for px, py in self.outline(x, y, angle):
            if not (0 <= px < WORLD_W and 0 <= py < WORLD_H):
                return True
            for rect in solids:
                if rect.collidepoint(px, py):
                    return True
        return False

    def update(self, dt, throttle, steer, solids, handbrake=False):
        """Move the car for one frame.

        throttle:  1 = gas, -1 = brake / reverse, 0 = nothing
        steer:     1 = left, -1 = right, 0 = straight
        handbrake: True while the handbrake is held

        A long frame is split into shorter steps, so the car drives the same
        whatever the frame rate is.
        """
        if dt <= 0:
            return
        steps = max(1, int(dt * 60 + 0.5))
        for _ in range(steps):
            self.step(dt / steps, throttle, steer, solids, handbrake)

    def step(self, dt, throttle, steer, solids, handbrake):
        fx, fy = self.direction()
        sx, sy = -fy, fx                          # points out of the car's right side
        # Split the car's movement into a forwards part and a sideways part.
        forward = self.vx * fx + self.vy * fy
        sideways = self.vx * sx + self.vy * sy    # + = sliding to the right

        self.change_gear(dt, throttle, forward)
        self.move_controls(dt, throttle, steer, forward)

        # --- Engine, brakes and drag change the forward speed ---
        before = forward
        if self.gear == "D":
            fade = max(0.0, 1 - (max(forward, 0.0) / self.ENGINE_FADE) ** 2)
            forward += self.ENGINE * self.power * self.gas * fade * dt
        else:
            fade = max(0.0, 1 - (min(forward, 0.0) / self.MAX_REVERSE_SPEED) ** 2)
            forward -= self.REVERSE_ENGINE * self.power * self.gas * fade * dt
        slowing = (self.BRAKING * self.brake + self.ENGINE_BRAKING * (1 - self.gas)
                   + self.ROLLING_RESISTANCE + self.AIR_DRAG * forward * forward)
        if handbrake:
            slowing += self.HANDBRAKE
        # Slowing down can stop the car, but never push it the other way.
        if forward > 0:
            forward = max(0.0, forward - slowing * dt)
        else:
            forward = min(0.0, forward + slowing * dt)
        forward = max(-self.MAX_REVERSE_SPEED, min(self.MAX_SPEED, forward))
        self.acceleration = (forward - before) / dt

        # --- Steering turns the car ---
        # Like real front wheels: the car turns faster the faster it goes, but
        # at high speed the wheels can't be turned as far. Going backwards
        # turns the car the other way, just like a real car.
        max_angle = self.MAX_STEER / (1 + (forward / self.STEER_FADE) ** 2)
        self.wheel_angle = self.steering * max_angle
        turn = forward * math.tan(math.radians(self.wheel_angle)) / self.WHEELBASE
        if self.gear == "D":
            # Braking puts weight on the front wheels, so they bite harder;
            # accelerating takes weight off them, so the car turns a bit wider.
            turn *= 1 + 0.2 * self.brake - 0.1 * self.gas
        if handbrake:
            turn *= 1.3     # the locked back wheels let the tail swing round
        new_angle = (self.angle + math.degrees(turn * dt)) % 360
        if not self.collides(self.x, self.y, new_angle, solids):
            self.angle = new_angle

        # The car has turned, but its momentum hasn't: it's still moving the
        # way it was going. Split the movement up again for the new direction.
        vx, vy = fx * forward + sx * sideways, fy * forward + sy * sideways
        fx, fy = self.direction()
        sx, sy = -fy, fx
        forward = vx * fx + vy * fy
        sideways = vx * sx + vy * sy

        # --- The tires stop the sideways slide, up to the limit of their grip ---
        grip = self.GRIP
        if self.gear == "D":
            # Braking makes the back of the car light, and a spinning back
            # wheel grips less, so both let the tail slide out more easily.
            grip *= (1 - 0.3 * self.brake) * (1 - 0.1 * self.gas)
        if handbrake:
            grip *= 0.4
        speed = math.hypot(forward, sideways)
        stiffness = self.CORNERING_STIFFNESS / max(speed, 30.0)
        wanted = sideways * (1 - math.exp(-stiffness * dt))   # with perfect grip
        limit = grip * dt
        self.sliding = abs(wanted) > limit
        change = max(-limit, min(limit, wanted))
        sideways -= change
        self.side_force = -change / dt
        self.vx = fx * forward + sx * sideways
        self.vy = fy * forward + sy * sideways

        # How hard the tires are skidding (for skid marks and tire smoke).
        skid = 0.0
        if self.sliding:
            skid = (abs(sideways) - 12) / 70
        if handbrake and abs(forward) > 40:
            skid = max(skid, abs(forward) / 220)
        if self.brake > 0.9 and forward > 230:        # very hard braking at speed
            skid = max(skid, (forward - 230) / 500)
        self.skid = max(0.0, min(1.0, skid))

        self.lean_body(dt)
        self.move(dt, solids)

    def change_gear(self, dt, throttle, forward):
        """A simple automatic gearbox: D (drive) or R (reverse).

        Holding the brake while stopped shifts into reverse after a short
        pause (so it's easy to stop exactly where you want), and pressing the
        gas while stopped shifts back into drive.
        """
        stopped = abs(forward) < 8
        if self.gear == "D" and throttle < 0 and stopped:
            self.stopped_time += dt
            if self.stopped_time >= self.REVERSE_DELAY:
                self.gear = "R"
                self.gas = self.brake = 0.0
        else:
            self.stopped_time = 0.0
            if self.gear == "R" and throttle > 0 and stopped:
                self.gear = "D"
                self.gas = self.brake = 0.0

    def move_controls(self, dt, throttle, steer, forward):
        """The pedals and the steering wheel move smoothly, not instantly."""
        # In reverse, S is the "gas" and W is the brake.
        go = throttle > 0 if self.gear == "D" else throttle < 0
        stop = throttle < 0 if self.gear == "D" else throttle > 0
        self.gas = move_towards(self.gas, 1.0 if go else 0.0, (3.5 if go else 8.0) * dt)
        self.brake = move_towards(self.brake, 1.0 if stop else 0.0, (7.0 if stop else 10.0) * dt)

        # The steering wheel turns more slowly at high speed, and straightens
        # up quickly when you let go.
        if steer == 0 or steer * self.steering < 0:
            rate = self.STEER_RETURN
        else:
            rate = self.STEER_RATE * (1 - 0.35 * min(1.0, abs(forward) / self.MAX_SPEED))
        self.steering = move_towards(self.steering, float(steer), rate * dt)

    def lean_body(self, dt):
        """The body dips forwards when braking, squats when accelerating and
        leans outwards in corners. It sits on springs, so it bounces a little."""
        pitch_target = max(-3.0, min(4.0, -self.acceleration / self.BRAKING * 2.5))
        roll_target = max(-5.0, min(5.0, -self.side_force / self.GRIP * 4.0))
        self.pitch_speed += ((pitch_target - self.pitch) * self.SPRING - self.pitch_speed * self.DAMPING) * dt
        self.pitch += self.pitch_speed * dt
        self.roll_speed += ((roll_target - self.roll) * self.SPRING - self.roll_speed * self.DAMPING) * dt
        self.roll += self.roll_speed * dt

    def move(self, dt, solids):
        """Move the car, sliding along walls and bouncing off them."""
        dx, dy = self.vx * dt, self.vy * dt
        scrape = 0.96 ** (dt * 60)     # scraping along a wall slows the car down
        if not self.collides(self.x + dx, self.y + dy, self.angle, solids):
            self.x += dx
            self.y += dy
        elif not self.collides(self.x + dx, self.y, self.angle, solids):
            self.x += dx            # scrape along a wall sideways
            self.vx *= scrape
            self.vy = 0.0
        elif not self.collides(self.x, self.y + dy, self.angle, solids):
            self.y += dy
            self.vx = 0.0
            self.vy *= scrape
        else:
            # Head-on crash: bounce back a little, and the body jolts forwards.
            impact = math.hypot(self.vx, self.vy)
            self.pitch_speed += min(impact, 400) * 0.12 * (1 if self.speed > 0 else -1)
            self.vx, self.vy = -self.vx * 0.3, -self.vy * 0.3
            if impact * 0.3 < 5:
                self.vx = self.vy = 0.0


# ----------------------------------------------------------------------------
# The game
# ----------------------------------------------------------------------------

def read_controls(keys):
    """Turn the keys being held into throttle, steering and handbrake values."""
    throttle = 0
    if keys[pygame.K_w] or keys[pygame.K_UP]:
        throttle += 1
    if keys[pygame.K_s] or keys[pygame.K_DOWN]:
        throttle -= 1
    steer = 0
    if keys[pygame.K_a] or keys[pygame.K_LEFT]:
        steer += 1
    if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
        steer -= 1
    handbrake = bool(keys[pygame.K_SPACE])
    return throttle, steer, handbrake


class CachedFont:
    """A font that remembers text it has already drawn.

    Turning text into an image is fairly slow, and most HUD text is the same
    every frame, so each piece of text is only drawn once.
    """

    def __init__(self, size, bold=False):
        self.font = pygame.font.SysFont("consolas,couriernew,arial", size, bold=bold)
        self.cache = {}

    def render(self, text, antialias, color):
        key = (text, color)
        image = self.cache.get(key)
        if image is None:
            if len(self.cache) > 300:
                self.cache.clear()
            image = self.cache[key] = self.font.render(text, antialias, color)
        return image


def make_font(size, bold=False):
    return CachedFont(size, bold)


def darken(screen, rect, alpha=170):
    """The see-through dark panels behind the writing: the screen behind is
    darkened, which looks exactly like black laid over it at this opacity
    (0 to 255), but is much quicker than making and blending a see-through
    picture every frame (that matters in the web version)."""
    k = 255 - int(alpha)
    screen.fill((k, k, k), rect, special_flags=pygame.BLEND_RGB_MULT)


def text_layer(width, height):
    """A picture to put a panel's writing on, made once and then reused while
    the writing stays the same (drawing lots of text every frame is slow in
    the web version). It's black, and black counts as see-through."""
    layer = pygame.Surface((width, height))
    layer.fill((0, 0, 0))
    layer.set_colorkey((0, 0, 0))
    return layer


class Game:
    CONTROLS = [
        ("W / Up", "Accelerate"),
        ("S / Down", "Brake / Reverse"),
        ("A D / Left Right", "Steer"),
        ("Space", "Handbrake (drift)"),
        ("1 / 2 / 3", "Choose a job"),
        ("X", "Cancel job"),
        ("Enter", "Talk to the customer"),
        ("L", "Headlights on/off"),
        ("F", "Change weather"),
        ("Q / E", "Radio on-off / station"),
        ("T", "Tow truck (out of fuel)"),
        ("- = / M", "Volume / mute"),
        ("Garage", "Stop in the blue box"),
        ("R", "Reset car"),
        ("H", "Hide this help"),
        ("Esc", "Save, back to home screen"),
    ]
    AUTOSAVE_EVERY = 60.0        # seconds of driving between automatic saves

    def __init__(self, save_file=None):
        """save_file is where progress is saved (a SaveFile from savegame.py).
        Without one, nothing is saved: the home screen's city and the tests
        use games like that."""
        self.save_file = save_file
        self.saved_note = 0.0            # seconds left to show "Progress saved"
        self.autosave_timer = 0.0
        city = build_city()
        self.world, self.solids = city.image, city.solids
        self.building_rects = [rect for rect, _, _ in city.buildings]
        # Start on a road, in the right-hand lane, facing right.
        self.car = Car(START[0], START[1], 0)
        self.renderer = Renderer(city, VIEW_W, VIEW_H, WORLD_W, WORLD_H, ROOF_COLORS)
        self.renderer.camera.follow(self.car, 0, self.camera_blocked, snap=True)

        # Weather: it starts out raining lightly, then changes by itself.
        self.weather = Weather("light")
        self.rain = RainEffects([b.rect for b in self.renderer.buildings], city.puddles,
                                self.renderer.view_slope, (VIEW_W, VIEW_H))
        # Other cars and the traffic lights (none start right next to the player).
        self.traffic = Traffic(ROAD_W, CELL, COLS, ROWS, avoid=START)
        # The garage, where delivery money buys upgrades for the car.
        self.garage = Garage(city.garage, Car)
        self.garage.decorate(self.renderer)
        # The fuel tank, and the gas stations where you fill it up.
        self.fuel = FuelSystem(make_gas_stations())
        self.fuel.decorate(self.renderer)
        self.title_font = make_font(38, bold=True)
        self.font = make_font(18)
        self.big_font = make_font(28, bold=True)
        self.show_help = True

        # Car lights. The headlights switch on by themselves just after the start.
        self.headlights_on = True
        self.headlight_timer = 0.0   # seconds since the headlights were switched on
        self.brake_level = 0.0       # 0 = brake lights dim, 1 = fully bright

        # Delivery missions
        self.rng = random.Random()
        self.money = 0
        self.deliveries = 0
        self.total_earned = 0        # all the money ever earned from deliveries
        self.reputation = Reputation(rng=self.rng)   # and what the customers think of you (customers.py)
        self.job_offers = make_job_offers(self.rng, self.reputation)
        self.job = None              # the job being worked on right now
        self.has_package = False     # True once the package is in the car
        self.job_clock = 0.0         # seconds since the package was picked up (the customer is waiting)
        self.deadline_warned = 0     # warnings given so far: 1 = hurry, 2 = late, 3 = very late
        self.abandon_time = 0.0      # seconds left to press X again to abandon the package
        self.chat = None             # the customer at the door after a delivery (the game waits)
        self.chat_background = None
        self.after_chat = ("", "")   # the message to show once the customer has finished
        self.reputation_note = (0, 0.0)     # a change in reputation, shown by the stars for a moment
        self.message = ("", "")      # pop-up message and a smaller line under it
        self.message_time = 0.0      # seconds left to show the message
        self.time = 0.0              # total time played, used to animate markers
        self.small_font = make_font(15)
        self.minimap = pygame.transform.smoothscale(
            self.world, (int(WORLD_W * MINIMAP_SCALE), int(WORLD_H * MINIMAP_SCALE)))
        self.show_message("Choose a delivery job", "Press 1, 2 or 3 (jobs are listed top right)")

    JOB_KEYS = {
        pygame.K_1: 0, pygame.K_2: 1, pygame.K_3: 2,
        pygame.K_KP1: 0, pygame.K_KP2: 1, pygame.K_KP3: 2,
    }

    def handle_key(self, key):
        if self.chat is not None:
            # The customer is talking: Enter or Space shows all the words, then carries on.
            if key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.press_chat()
            elif key == pygame.K_ESCAPE:
                self.press_chat(close=True)
            return
        if self.garage.open:
            # In the garage the keys work the menu (buying uses the money from deliveries).
            owned = self.garage.upgrades_owned()
            self.money = self.garage.handle_key(key, self.money, self.car)
            self.after_garage(owned)
            return
        if self.fuel.open:
            self.fuel.handle_key(key, self)      # at the pump
            if not self.fuel.open:
                self.save()
            return
        if key == pygame.K_t:
            if self.fuel.tow(self):
                self.save()
        elif key == pygame.K_r:
            self.car.reset()
            self.renderer.camera.follow(self.car, 0, self.camera_blocked, snap=True)
        elif key == pygame.K_h:
            self.show_help = not self.show_help
        elif key in self.JOB_KEYS:
            if self.job is not None:
                self.show_message("You already have a job", "Finish it, or press X to cancel it")
            elif self.JOB_KEYS[key] < len(self.job_offers):
                self.start_job(self.JOB_KEYS[key])
            else:
                self.show_message("Only 2 jobs are offered to you",
                                  f"Your reputation is too low: reach {RANKS[1].lowest} for a 3rd")
        elif key == pygame.K_x and self.job is not None:
            self.cancel_job()
        elif key == pygame.K_l:
            self.headlights_on = not self.headlights_on
            self.headlight_timer = 0.5   # skip the start-up wait, just flicker on
            self.show_message("Headlights on" if self.headlights_on else "Headlights off")
        elif key == pygame.K_f:
            self.show_message(self.weather.choose_next(), "Press F again to change the weather")

    def handle_mouse(self, event):
        if self.chat is not None:
            if event.type == pygame.MOUSEBUTTONDOWN:
                self.press_chat()
            return
        if self.fuel.open:
            self.fuel.handle_mouse(event, self)
            if not self.fuel.open:
                self.save()
        if self.garage.open:
            owned = self.garage.upgrades_owned()
            self.money = self.garage.handle_mouse(event, self.money, self.car)
            self.after_garage(owned)

    def after_garage(self, owned_before):
        """Save after buying an upgrade, and when driving out of the garage."""
        if self.garage.upgrades_owned() != owned_before or not self.garage.open:
            self.save()

    def update(self, dt, throttle, steer, handbrake=False):
        self.saved_note = max(0.0, self.saved_note - dt)
        if self.chat is not None:
            # The game waits while the customer talks.
            self.chat.update(dt)
            return
        if self.garage.open:
            # The game waits while you're in the garage.
            self.garage.update(dt)
            return
        if self.fuel.open:
            self.fuel.update_panel(self, dt)     # (and at the pump: the fuel flows in)
            return
        self.autosave_timer += dt
        if self.autosave_timer >= self.AUTOSAVE_EVERY:
            self.save(quietly=True)      # (this also remembers where the car is)
        # The player's car moves in short steps, checking for bumps with the
        # traffic after each one, so it can't pass through another car even
        # when a frame takes a while. Then the traffic drives on.
        steps = max(1, int(dt * 60 + 0.5))
        for _ in range(steps):
            self.car.update(dt / steps, throttle, steer, self.solids, handbrake)
            self.traffic.bump_player(self.car, self.solids)
        self.traffic.update(dt, self.car, self.solids, self.renderer.camera, self.weather.rain)
        self.time += dt
        self.message_time = max(0.0, self.message_time - dt)
        self.abandon_time = max(0.0, self.abandon_time - dt)
        change, seconds = self.reputation_note
        self.reputation_note = (change, max(0.0, seconds - dt))
        self.update_mission(dt)
        self.garage.check_enter(self.car)
        self.fuel.update(self, dt)               # burn fuel, warnings, and the pumps
        self.renderer.camera.follow(self.car, dt, self.camera_blocked)
        self.weather.update(dt)
        # Skid marks, tire smoke and spray, then the rain (it falls around the camera).
        self.renderer.update_effects(self.car, dt, self.weather)
        self.rain.update(dt, self.weather, self.renderer.camera, self.car.speed)

        # Brake lights fade up quickly when braking and back down when you let go.
        self.headlight_timer += dt
        target = 1.0 if self.car.braking else 0.0
        self.brake_level += (target - self.brake_level) * min(1.0, dt * 16)

    def headlight_level(self):
        """How bright the headlights are: 0 = off, 1 = fully on.

        Right after they're switched on they flicker once, like real lamps
        warming up, then fade up to full brightness.
        """
        if not self.headlights_on:
            return 0.0
        t = self.headlight_timer
        if t < 0.6:
            return 0.0
        if t < 0.68:
            return 0.8
        if t < 0.8:
            return 0.1
        return min(1.0, 0.6 + (t - 0.8) * 2)

    def car_lights(self):
        return CarLights(self.headlight_level(), self.brake_level, self.car.reversing)

    def camera_blocked(self, x, y):
        """Is this spot inside a building (or too far outside the city) for the camera?

        Parks don't count: the camera floats above the trees there.
        """
        if not (-25 <= x <= WORLD_W + 25 and -25 <= y <= WORLD_H + 25):
            return True
        return any(rect.collidepoint(x, y) for rect in self.building_rects)

    def menu_open(self):
        """True while the garage, a gas pump or a customer is showing (the game waits)."""
        return self.garage.open or self.fuel.open or self.chat is not None

    def draw(self, screen):
        if self.chat is not None:
            # The customer, in front of the darkened street (drawn once, then kept).
            if self.chat_background is None:
                self.draw_street(screen)
                self.chat_background = screen.copy()
                self.chat_background.fill((120, 118, 128), special_flags=pygame.BLEND_RGB_MULT)
            screen.blit(self.chat_background, (0, 0))
            self.chat.draw(screen)
            return
        if self.fuel.open:
            if self.fuel.background is None:
                self.draw_view(screen)
                self.fuel.set_background(screen)
            self.fuel.draw_panel(screen, self.money)
            return
        if self.garage.open:
            # The garage menu, in front of the street (drawn once, then kept).
            if self.garage.background is None:
                self.draw_view(screen)
                self.garage.set_background(screen)
            self.garage.draw_menu(screen, self.money)
            return
        self.draw_street(screen)

    def draw_street(self, screen):
        """The normal view while driving: the 3D city..."""
        # (The two big panels are made ready first. In the web version the
        # renderer darkens the places they go on its smaller picture, before
        # stretching it: the same look, but far fewer pixels to darken.)
        self.prepare_help()
        self.prepare_mission_panel()
        self.renderer.panels = [self.help_rect, self.panel_rect]
        self.draw_view(screen)
        # ...then the flat information on top of it.
        self.draw_compass(screen)
        self.draw_hud(screen)
        self.draw_weather(screen)
        self.draw_minimap(screen)
        self.draw_panel(screen, self.panel_layer, self.panel_rect)     # (the money and jobs panel)
        self.draw_message(screen)
        self.draw_saved_note(screen)

    def draw_saved_note(self, screen):
        """A small note at the bottom of the screen for a moment after saving."""
        if self.saved_note <= 0:
            return
        text = self.small_font.render("Progress saved", True, MONEY_COLOR)
        box = text.get_rect(midbottom=(SCREEN_W // 2, SCREEN_H - 14)).inflate(20, 8)
        darken(screen, box, 170 * min(1.0, self.saved_note))
        screen.blit(text, text.get_rect(center=box.center))

    def make_help_layer(self):
        """The title, and the controls (or a hint about H), as one picture."""
        title = self.title_font.render("NIGHT DELIVERIES", True, TITLE_COLOR)
        if self.show_help:
            rows = [(self.font.render(k, True, KEY_COLOR), self.font.render(a, True, TEXT_COLOR))
                    for k, a in self.CONTROLS]
            key_col = max(k.get_width() for k, _ in rows) + 24
            width = max(title.get_width(), key_col + max(a.get_width() for _, a in rows)) + 32
            height = title.get_height() + 30 + len(rows) * 24
        else:
            rows, key_col = [], 0
            hint = self.font.render("H  Show controls", True, TEXT_COLOR)
            width = max(title.get_width(), hint.get_width()) + 32
            height = title.get_height() + 50
        layer = text_layer(width, height)
        layer.blit(title, (16, 10))
        y = 10 + title.get_height() + 14
        for key_text, action_text in rows:
            layer.blit(key_text, (16, y))
            layer.blit(action_text, (16 + key_col, y))
            y += 24
        if not self.show_help:
            layer.blit(hint, (16, y))
        return layer

    def draw_view(self, screen):
        """The 3D view of the city, the car, the traffic, the garage and the current marker."""
        marker = None
        target = self.target()
        if target is not None:
            label = ("DELIVER: " if self.has_package else "PICKUP: ") + target.name
            marker = (target.x, target.y, self.target_color(), label)
        self.renderer.draw_on(screen, self.car, marker, self.time, self.car_lights(),
                              self.weather, self.rain, (self.traffic, self.garage, self.fuel))

    def prepare_help(self):
        """The title and the controls (the same every frame, so made once)."""
        if getattr(self, "help_key", None) != self.show_help:
            self.help_key = self.show_help
            self.help_layer = self.make_help_layer()
            self.help_rect = pygame.Rect(16, 16, self.help_layer.get_width(), self.help_layer.get_height())

    def draw_panel(self, screen, layer, rect):
        """A panel's see-through dark background (unless the renderer has
        already darkened it), then its writing."""
        if rect not in self.renderer.panels_done:
            darken(screen, rect)
        screen.blit(layer, rect)

    def draw_hud(self, screen):
        self.prepare_help()
        self.draw_panel(screen, self.help_layer, self.help_rect)

        # Speedometer and fuel gauge in the bottom-right corner.
        kmh = abs(self.car.speed) / 4
        speed_text = self.big_font.render(f"{kmh:3.0f} km/h  {self.car.gear}", True, TEXT_COLOR)
        box = speed_text.get_rect(bottomright=(SCREEN_W - 28, SCREEN_H - 24))
        frame = box.inflate(28, 16)
        frame.width = max(frame.width, 208)
        frame.right = SCREEN_W - 14
        frame.top -= 30                          # room for the fuel gauge
        frame.height += 30
        darken(screen, frame)
        screen.blit(speed_text, box)
        self.fuel.draw_gauge(screen, frame.left + 14, frame.top + 19, self.small_font)

    def draw_weather(self, screen):
        """The weather, above the speedometer. The box is outlined for a few
        seconds when the weather starts to change."""
        weather = self.weather
        text = weather.describe() + ("" if weather.auto else "  (F)")
        label = self.font.render(text, True, TEXT_COLOR)
        box = label.get_rect(bottomright=(SCREEN_W - 28, SCREEN_H - 112))
        box.width += 30           # room for the icon
        box.x -= 30
        frame = box.inflate(28, 12)
        darken(screen, frame)
        if weather.since_change < 4:   # (just changed)
            pygame.draw.rect(screen, KEY_COLOR, frame, 1)
        screen.blit(label, (box.x + 30, box.y))

        # A little picture: a moon on clear nights, a cloud with raindrops when it rains.
        x, y = box.x + 10, box.centery
        if weather.rain < 0.05 and weather.clouds < 0.5:
            pygame.draw.circle(screen, (230, 225, 200), (x, y), 8)
            pygame.draw.circle(screen, (12, 12, 16), (x + 4, y - 3), 7)
        else:
            cloud = (170, 175, 190)
            for dx, dy, r in ((-5, -1, 5), (1, -5, 6), (6, -1, 5)):
                pygame.draw.circle(screen, cloud, (x + dx, y + dy), r)
            pygame.draw.rect(screen, cloud, (x - 9, y - 1, 19, 5))
            drops = 0 if weather.rain < 0.05 else (2 if weather.rain < 0.6 else 4)
            for i in range(drops):
                dx = -6 + i * 12 // max(1, drops - 1)
                pygame.draw.line(screen, (120, 170, 255), (x + dx, y + 7), (x + dx - 2, y + 12), 2)


    # ------------------------------------------------------------------
    # Delivery missions
    # ------------------------------------------------------------------
    # A job has two steps: drive to the green pickup marker to collect the
    # package, then drive to the orange marker to deliver it and get paid.
    # Most jobs have a time limit, which starts when you pick the package up.
    # When you arrive, the customer comes to the door (customers.py).

    def job_keys(self):
        return "1, 2 or 3" if len(self.job_offers) == 3 else "1 or 2"

    def start_job(self, index):
        self.job = self.job_offers[index]
        self.has_package = False
        self.job_clock = 0.0
        self.deadline_warned = 0
        job = self.job
        label = KINDS[job.kind].label
        if job.time_limit is None:
            detail = f"Pick it up at {job.pickup.name} (green marker) - no rush"
        else:
            detail = f"Pick it up at {job.pickup.name}: then you have {clock(job.time_limit)}"
        self.show_message(f"{label + ' j' if label else 'J'}ob accepted: {job.cargo} (${job.reward})", detail)
        self.save()

    def cancel_job(self):
        """X: cancel the job. Before the pickup it costs a little reputation.
        With the package in the car it's a failed delivery, so X has to be
        pressed twice."""
        job = self.job
        if self.has_package:
            if self.abandon_time <= 0:
                self.abandon_time = 3.0
                loss = -round(GRADES["failed"].reputation * KINDS[job.kind].stakes)
                self.show_message(f"Abandon the {job.cargo.lower()}?",
                                  f"Press X again: it counts as a failed delivery (-{loss} reputation)")
            else:
                self.fail_delivery("abandoned")
            return
        change = self.reputation.cancel()
        self.end_job()
        self.note_reputation(change)
        self.show_message("Job cancelled" + (f"  ({change} reputation)" if change else ""),
                          f"Choose another job with {self.job_keys()}")
        self.save()

    def end_job(self):
        """The job is over: new jobs are offered (to suit your reputation now)."""
        self.job = None
        self.has_package = False
        self.job_clock = 0.0
        self.deadline_warned = 0
        self.abandon_time = 0.0
        self.job_offers = make_job_offers(self.rng, self.reputation)

    def time_left(self):
        """Seconds left to deliver the package (negative when late), or None
        if there's no clock running."""
        if self.job is None or not self.has_package or self.job.time_limit is None:
            return None
        return self.job.time_limit - self.job_clock

    def target(self):
        """The place the player should drive to next (None if no job)."""
        if self.job is None:
            return None
        return self.job.dropoff if self.has_package else self.job.pickup

    def target_color(self):
        return DROPOFF_COLOR if self.has_package else PICKUP_COLOR

    def distance_to_target(self):
        target = self.target()
        return math.hypot(target.x - self.car.x, target.y - self.car.y)

    def update_mission(self, dt=0.0):
        if self.job is None:
            return
        job = self.job
        if self.has_package:
            self.job_clock += dt
            if self.check_deadline():
                return               # (the customer gave up waiting)
        if self.distance_to_target() > ARRIVE_RADIUS:
            return
        if not self.has_package:
            self.has_package = True
            self.job_clock = 0.0
            if job.time_limit is None:
                detail = f"Deliver it to {job.dropoff.name} (orange marker) - no rush"
            else:
                detail = f"Deliver it to {job.dropoff.name} within {clock(job.time_limit)} (orange marker)"
            self.show_message(f"Picked up the {job.cargo}!", detail)
            self.save()
        else:
            self.deliver()

    def check_deadline(self):
        """Warnings as the time runs out, and the customer giving up at twice
        the time limit. Returns True if they gave up."""
        limit = self.job.time_limit
        if limit is None:
            return False
        left = limit - self.job_clock
        if self.job_clock >= limit * GIVE_UP:
            self.fail_delivery("gave_up")
            return True
        if self.job_clock > limit * LATE and self.deadline_warned < 3:
            self.deadline_warned = 3
            self.show_message("Very late!", f"Deliver it in {clock(limit * GIVE_UP - self.job_clock)} "
                                            "or the customer will cancel the order")
        elif left < 0 and self.deadline_warned < 2:
            self.deadline_warned = 2
            self.show_message("You're late!", "The customer is waiting, and the pay is going down")
        elif left <= min(15, limit / 3) and self.deadline_warned < 1:
            self.deadline_warned = 1
            self.show_message("Hurry!", f"{clock(left)} left to reach {self.job.dropoff.name}")
        return False

    def deliver(self):
        """At the door: the customer works out how it went (customers.py), pays, and talks to you."""
        result = self.reputation.finish(self.job, self.job_clock)
        self.money += result.total
        self.total_earned += result.total
        self.deliveries += 1
        self.car.vx = self.car.vy = 0.0          # you pull up at the door
        self.open_chat(result)

    def fail_delivery(self, reason):
        """The customer gave up waiting ("gave_up"), or you abandoned the package ("abandoned")."""
        self.open_chat(self.reputation.fail(self.job, self.job_clock, reason))

    def open_chat(self, result):
        rank = self.reputation.rank()
        old_rank = [r for r in RANKS if r.lowest <= self.reputation.value - result.reputation_change][-1]
        self.end_job()
        self.chat = self.reputation.conversation(result)
        self.chat_background = None
        self.message_time = 0.0
        self.note_reputation(result.reputation_change)
        # What to say once the customer has finished: a new rank, or the new jobs.
        if rank.lowest > old_rank.lowest:
            self.after_chat = (f"Promoted: {rank.name}!", f"Your reputation unlocked {rank.unlocks}")
        elif rank.lowest < old_rank.lowest:
            self.after_chat = (f"Your reputation fell to {rank.name}",
                               "You'll be offered fewer, lower-paying jobs until it's back up")
        else:
            self.after_chat = ("New jobs are ready", f"Press {self.job_keys()} (jobs are listed top right)")
        self.save()                  # (after every delivery, and failed delivery)

    def press_chat(self, close=False):
        """Enter, Space or a click while the customer is talking."""
        if self.chat.press() or close:
            self.chat = None
            self.chat_background = None
            self.show_message(*self.after_chat)

    def note_reputation(self, change):
        if change:
            self.reputation_note = (change, 4.0)

    def show_message(self, text, detail=""):
        self.message = (text, detail)
        self.message_time = 3.5

    # ------------------------------------------------------------------
    # Saving and loading (the file itself is handled by savegame.py)
    # ------------------------------------------------------------------

    def save(self, quietly=False):
        """Save the progress, if this game has a save file. Returns True if it worked."""
        self.autosave_timer = 0.0
        if self.save_file is None:
            return False
        try:
            self.save_file.save(self.save_data())
        except OSError:
            self.show_message("Couldn't save the game", "Is the game's folder read-only?")
            return False
        if not quietly:
            self.saved_note = 2.0
        return True

    def save_data(self):
        """Everything worth keeping between games, as a dictionary for the JSON save file."""
        def job_data(job):
            return {"cargo": job.cargo, "pickup": job.pickup.name, "dropoff": job.dropoff.name,
                    "reward": job.reward, "kind": job.kind, "customer": job.customer.name,
                    "time_limit": job.time_limit}

        job = None
        if self.job is not None:
            job = dict(job_data(self.job), has_package=self.has_package, clock=round(self.job_clock, 1))
        return {
            "money": self.money,
            "deliveries": self.deliveries,
            "total_earned": self.total_earned,
            "play_time": round(self.time, 1),
            "reputation": self.reputation.save_data(),
            "upgrades": dict(self.garage.levels),
            "spent_at_garage": self.garage.spent,
            "job": job,
            "job_offers": [job_data(job) for job in self.job_offers],
            "car": {"x": round(self.car.x, 1), "y": round(self.car.y, 1), "angle": round(self.car.angle, 1)},
            "fuel": round(self.fuel.fuel, 2),
            "headlights": self.headlights_on,
            "weather": "auto" if self.weather.auto else self.weather.kind,
        }

    def load_save(self, data):
        """Carry on from a saved game (a dictionary from the save file).

        Every value is checked: anything missing or broken (for example
        after editing the file by hand) gets the value a new game would have.
        """
        self.money = whole_number(data.get("money"), 0)
        self.deliveries = whole_number(data.get("deliveries"), 0)
        self.total_earned = whole_number(data.get("total_earned"), self.money)
        self.time = number(data.get("play_time"), 0.0)

        # Garage upgrades: set the car's physics again to match.
        upgrades = data.get("upgrades") if isinstance(data.get("upgrades"), dict) else {}
        for upgrade in UPGRADES:
            self.garage.levels[upgrade.key] = min(upgrade.max_level, whole_number(upgrades.get(upgrade.key), 0))
        apply_upgrades(self.car, self.garage.levels)
        self.garage.spent = whole_number(data.get("spent_at_garage"), 0)

        # Reputation, and the record of your deliveries (an old save starts on 50).
        self.reputation.load(data.get("reputation"), whole_number)

        # The job in progress, and the jobs on offer. (Offers from a save made
        # before there were kinds of job are replaced with new ones.)
        offers = data.get("job_offers") if isinstance(data.get("job_offers"), list) else []
        current = all(isinstance(job, dict) and job.get("kind") in KINDS for job in offers)
        offers = [job for job in (saved_job(job, self.reputation) for job in offers) if job]
        if current and len(offers) == self.reputation.offer_count():
            self.job_offers = offers
        else:
            self.job_offers = make_job_offers(self.rng, self.reputation)
        self.job = saved_job(data.get("job"), self.reputation)
        self.has_package = bool(self.job and data["job"].get("has_package") is True)
        self.job_clock = number(data["job"].get("clock"), 0.0) if self.has_package else 0.0
        self.job_clock = max(0.0, self.job_clock)
        self.deadline_warned = 0

        # The car goes back where it was, if that's on the road.
        car = data.get("car") if isinstance(data.get("car"), dict) else {}
        x, y = number(car.get("x"), -1.0), number(car.get("y"), -1.0)
        angle = number(car.get("angle"), 0.0) % 360
        if not self.car.collides(x, y, angle, self.solids):
            self.car.x, self.car.y, self.car.angle = x, y, angle
        self.renderer.camera.follow(self.car, 0, self.camera_blocked, snap=True)
        if self.garage.spot.bay.collidepoint(self.car.x, self.car.y):
            self.garage.ready = False     # parked in the garage's bay: drive out before it opens again

        # Fuel (an old save without any gets a full tank).
        self.fuel.fuel = min(FUEL_TANK, number(data.get("fuel"), FUEL_TANK))
        self.fuel.warned = 0

        # Settings: the headlights, and the weather if you picked one with F.
        self.headlights_on = data.get("headlights") is not False
        if data.get("weather") in Weather.NAMES:
            self.weather.set_now(data["weather"])
        self.show_message("Welcome back!", summary(self.save_data()))

    # ------------------------------------------------------------------
    # Drawing the missions
    # ------------------------------------------------------------------

    def draw_compass(self, screen):
        """An arrow at the top of the screen pointing towards the marker
        (straight up means "straight ahead", down means "behind you"). When
        fuel is low, an orange pump on the ring points to the nearest gas station."""
        target = self.target()
        low_fuel = self.fuel.level() < LOW
        if target is None and not low_fuel:
            return
        cam = self.renderer.camera

        def bearing(x, y):
            dx, dy = x - self.car.x, y - self.car.y
            side = dx * cam.rx + dy * cam.ry        # how far to the right of the view
            ahead = dx * cam.fx + dy * cam.fy       # how far in front of the view
            return math.atan2(side, ahead)

        cx, cy, radius = SCREEN_W // 2, 58, 36
        backing = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
        pygame.draw.circle(backing, (0, 0, 0, 170), (radius, radius), radius)
        screen.blit(backing, (cx - radius, cy - radius))
        pygame.draw.circle(screen, self.target_color() if target else FUEL_COLOR, (cx, cy), radius, 2)

        def point(a, length):
            return cx + math.sin(a) * length, cy - math.cos(a) * length

        labels = []
        if target is not None:
            angle = bearing(target.x, target.y)
            arrow = [point(angle, radius * 0.78), point(angle + 2.5, radius * 0.5),
                     point(angle, radius * 0.15), point(angle - 2.5, radius * 0.5)]
            pygame.draw.polygon(screen, self.target_color(), arrow)
            labels.append((f"{self.distance_to_target() / 10:.0f} m", TEXT_COLOR))
            left = self.time_left()
            if left is not None:
                labels.append(self.countdown(left))
        if low_fuel:
            station = self.fuel.nearest(self.car.x, self.car.y)
            x, y = point(bearing(*station.bay.center), radius)
            pygame.draw.circle(screen, (30, 20, 5), (int(x), int(y)), 10)
            pygame.draw.circle(screen, FUEL_COLOR, (int(x), int(y)), 10, 2)
            draw_pump_icon(screen, (int(x) + 1, int(y)), FUEL_COLOR)
            labels.append((f"Gas {station.distance(self.car.x, self.car.y) / 10:.0f} m", FUEL_COLOR))
        y = cy + radius + 8
        for words, color in labels:
            text = self.small_font.render(words, True, color)
            box = text.get_rect(midtop=(cx, y)).inflate(10, 4)
            darken(screen, box)
            screen.blit(text, text.get_rect(center=box.center))
            y = box.bottom + 2

    def draw_minimap(self, screen):
        """A small map of the whole city in the bottom-left corner."""
        mm = self.minimap
        left, top = 20, SCREEN_H - mm.get_height() - 20
        frame = pygame.Rect(left - 4, top - 4, mm.get_width() + 8, mm.get_height() + 8)
        pygame.draw.rect(screen, (0, 0, 0), frame)
        screen.blit(mm, (left, top))
        pygame.draw.rect(screen, (110, 110, 125), frame, 2)

        def to_map(x, y):
            return left + x * MINIMAP_SCALE, top + y * MINIMAP_SCALE

        if self.job is None:
            # Show where each offered job starts, numbered like the job list.
            for number, job in enumerate(self.job_offers, start=1):
                pos = to_map(job.pickup.x, job.pickup.y)
                pygame.draw.circle(screen, PICKUP_COLOR, pos, 8)
                num = self.small_font.render(str(number), True, (10, 10, 10))
                screen.blit(num, num.get_rect(center=pos))
        else:
            target = self.target()
            radius = 6 + 2 * math.sin(self.time * 5)
            pygame.draw.circle(screen, self.target_color(), to_map(target.x, target.y), radius)

        # The other cars are small grey dots.
        for other in self.traffic.cars:
            pygame.draw.circle(screen, (150, 150, 165), to_map(other.x, other.y), 2)

        # Gas stations are small orange pumps (the nearest one flashes when fuel is low).
        nearest = self.fuel.nearest(self.car.x, self.car.y)
        for station in self.fuel.stations:
            pos = to_map(*station.bay.center)
            flash = self.fuel.level() < LOW and station is nearest and int(self.time * 3) % 2 == 0
            pygame.draw.circle(screen, (60, 40, 5) if flash else (30, 20, 5), pos, 9 if flash else 7)
            draw_pump_icon(screen, (int(pos[0]) + 1, int(pos[1])), FUEL_COLOR)

        # The garage is a blue "G".
        spot = to_map(*self.garage.spot.bay.center)
        pygame.draw.circle(screen, (70, 225, 255), spot, 8)
        letter = self.small_font.render("G", True, (10, 20, 30))
        screen.blit(letter, letter.get_rect(center=spot))

        # The car is a white arrow pointing the way it's facing.
        px, py = to_map(self.car.x, self.car.y)
        fx, fy = self.car.direction()
        arrow = [(px + fx * 8, py + fy * 8),
                 (px - fx * 5 - fy * 5, py - fy * 5 + fx * 5),
                 (px - fx * 5 + fy * 5, py - fy * 5 - fx * 5)]
        pygame.draw.polygon(screen, (255, 255, 255), arrow)
        pygame.draw.polygon(screen, (0, 0, 0), arrow, 1)

    def countdown(self, left):
        """The time left to deliver, as words and a color: green, then amber
        in the last third, then flashing red when you're late."""
        limit = self.job.time_limit
        if left < 0:
            red = (255, 90, 80) if int(self.time * 3) % 2 == 0 else (255, 170, 160)
            return f"LATE {clock(-left)}", red
        color = (120, 230, 140) if left > limit / 3 else (255, 190, 70)
        return f"{clock(left)} left", color

    def draw_mission_panel(self, screen):
        """Money, reputation, and either the job list or the current job, top right."""
        self.prepare_mission_panel()
        self.draw_panel(screen, self.panel_layer, self.panel_rect)

    def prepare_mission_panel(self):
        """Work out the panel's rows. Each row is made of pieces, put side by
        side: (words, font, color), or "stars" for the reputation stars."""
        upgrades = self.garage.upgrades_owned()
        rep = self.reputation
        rank = rep.rank()
        stats = rep.stats
        small, font = self.small_font, self.font
        delivered = [(f"Deliveries: {self.deliveries}", small, TEXT_COLOR)]
        if rep.streak >= 2:
            delivered.append((f"   Streak: {rep.streak} good in a row", small, KEY_COLOR))
        reputation = [("REPUTATION ", font, KEY_COLOR), "stars", (f" {rep.value} {rank.name}", font, TEXT_COLOR)]
        change, seconds = self.reputation_note
        if seconds > 0:
            reputation.append((f"  {change:+d}", font, (120, 230, 140) if change > 0 else (255, 110, 90)))
        rows = [
            [(f"MONEY  ${self.money}", self.big_font, MONEY_COLOR)],
            delivered,
            [(f"Car upgrades: {upgrades}" if upgrades else "Spend money at the garage (G on the map)",
              small, DIM_TEXT_COLOR)],
            reputation,
            [(f"Early {stats['early']}  On time {stats['on_time'] + stats['relaxed']}  "
              f"Late {stats['late'] + stats['very_late']}  Failed {stats['failed']}", small, DIM_TEXT_COLOR)],
            [(" ", small, TEXT_COLOR)],
        ]
        if self.job is None:
            rows.append([(f"CHOOSE A JOB (press {self.job_keys()})", font, KEY_COLOR)])
            for number, job in enumerate(self.job_offers, start=1):
                rows += self.job_rows(job, f"[{number}] ")
            if len(self.job_offers) < 3:
                rows.append([(f"[3] Locked: reach {RANKS[1].lowest} reputation", small, DIM_TEXT_COLOR)])
            later = rep.next_rank()
            if later:
                rows.append([(f"Next: {later.unlocks} at {later.lowest}", small, DIM_TEXT_COLOR)])
        else:
            job = self.job
            rows += self.job_rows(job, "ACTIVE JOB: ", KEY_COLOR)
            if self.has_package:
                rows.append([(f"Deliver to {job.dropoff.name}", font, DROPOFF_COLOR)])
            else:
                rows.append([(f"Pick up at {job.pickup.name}", font, PICKUP_COLOR)])
            left = self.time_left()
            if left is not None:
                words, color = self.countdown(left)
                rows.append([("Time: ", font, TEXT_COLOR), (words, font, color)])
            elif job.time_limit is not None:
                rows.append([(f"Time limit {clock(job.time_limit)}, from the pickup", small, TEXT_COLOR)])
            rows.append([(f"Distance: {self.distance_to_target() / 10:.0f} m", small, TEXT_COLOR)])
            if self.abandon_time > 0:
                rows.append([("Press X again to abandon it", small, (255, 110, 90))])
            elif self.has_package:
                rows.append([("X  Abandon (a failed delivery)", small, DIM_TEXT_COLOR)])
            else:
                rows.append([("X  Cancel job", small, DIM_TEXT_COLOR)])

        # The panel's writing is only drawn again when it changes.
        key = (rep.value, tuple(tuple(piece if piece == "stars" else (piece[0], id(piece[1]), piece[2])
                                      for piece in row) for row in rows))
        if key != getattr(self, "panel_key", None):
            self.panel_key = key
            self.panel_layer = self.make_panel_layer(rows)
        layer = self.panel_layer
        left = SCREEN_W - layer.get_width() - 16
        self.panel_rect = pygame.Rect(left, 16, layer.get_width(), layer.get_height())

    def make_panel_layer(self, rows):
        """The panel's rows as one picture: each row's pieces side by side."""
        stars_width = 5 * 17 - 3
        rendered = []
        for row in rows:
            pieces = [piece if piece == "stars" else piece[1].render(piece[0], True, piece[2]) for piece in row]
            height = max(piece.get_height() for piece in pieces if piece != "stars")
            width = sum(stars_width if piece == "stars" else piece.get_width() for piece in pieces)
            rendered.append((pieces, width, height))
        layer = text_layer(max(w for _, w, _ in rendered) + 32, sum(h + 4 for _, _, h in rendered) + 24)
        y = 12
        for pieces, _, h in rendered:
            x = 16
            for piece in pieces:
                if piece == "stars":
                    draw_stars(layer, x, y + h // 2, self.reputation.value, 7)
                    x += stars_width
                else:
                    layer.blit(piece, (x, y))
                    x += piece.get_width()
            y += h + 4
        return layer

    def job_rows(self, job, start, color=TEXT_COLOR):
        """A job in the panel: its kind, cargo, pay and time limit; the way; and the customer."""
        kind = KINDS[job.kind]
        personality = PERSONALITIES[job.customer.personality]
        first = [(start, self.font, KEY_COLOR if start.startswith("[") else color)]
        if kind.label:
            first.append((kind.label + " ", self.font, kind.color))
        first.append((f"{job.cargo}  ${job.reward}", self.font, color))
        if self.job is None:
            limit = "  no rush" if job.time_limit is None else f"  {clock(job.time_limit)}"
            first.append((limit, self.small_font, kind.color if kind.label else DIM_TEXT_COLOR))
        indent = "    " if self.job is None else ""
        rows = [first]
        if self.job is None:
            rows.append([(f"{indent}{job.pickup.name} -> {job.dropoff.name}", self.small_font, DIM_TEXT_COLOR)])
        rows.append([(f"{indent}for {job.customer.name} ", self.small_font, TEXT_COLOR),
                     (f"({personality.label})", self.small_font, personality.color)])
        return rows

    def draw_message(self, screen):
        """Pop-up message above the car, e.g. "Delivered! +$45"."""
        if self.message_time <= 0:
            return
        text, detail = self.message
        parts = [self.big_font.render(text, True, (255, 255, 255))]
        if detail:
            parts.append(self.font.render(detail, True, TEXT_COLOR))
        width = max(p.get_width() for p in parts) + 40
        height = sum(p.get_height() + 6 for p in parts) + 18
        rect = pygame.Rect(0, 0, width, height)
        rect.center = (SCREEN_W // 2, SCREEN_H // 2 - 10)
        jobs = getattr(self, "panel_rect", None)        # (move left, off the job list)
        if jobs and rect.colliderect(jobs):
            rect.right = max(rect.width + 16, jobs.left - 12)
        darken(screen, rect, 190)
        pygame.draw.rect(screen, self.target_color() if self.job else MONEY_COLOR, rect, 2)
        y = rect.top + 12
        for p in parts:
            screen.blit(p, p.get_rect(midtop=(rect.centerx, y)))
            y += p.get_height() + 6


class App:
    """The whole program: the home screen first, then the game once you've
    chosen Continue or New Game. Esc while driving saves and goes back to
    the home screen; closing the window saves too."""

    def __init__(self, screen, save_file, audio=None):
        self.screen = screen
        self.save_file = save_file
        self.audio = audio           # the sound (audio.py); None plays nothing
        # The city behind the home screen is a game of its own, which never saves.
        backdrop = CityBackdrop(Game(), CELL, ROAD_W)
        self.home = HomeScreen(save_file, backdrop, (SCREEN_W, SCREEN_H))
        self.game = None             # the game being played (None on the home screen)
        self.waiting = None          # "continue" or "new": done next frame, after "Loading..." shows
        self.running = True

    def handle_event(self, event):
        if event.type == pygame.QUIT:
            self.quit()
        elif (event.type == pygame.KEYDOWN and self.audio
              and self.audio.handle_key(event.key, driving=self.game is not None)):
            pass                     # a sound key: volume, mute, the radio
        elif self.game is None:
            before = (self.home.selected, self.home.confirming)
            choice = self.home.handle_event(event)
            if self.audio and choice:
                self.audio.play_once("ui", "select", 0.5)
            elif self.audio and (self.home.selected, self.home.confirming) != before:
                self.audio.play_once("ui", "click", 0.4)
            if choice == "quit":
                self.quit()
            elif choice in ("continue", "new"):
                self.waiting = choice
                self.home.loading = "Loading your game..." if choice == "continue" else "Starting a new game..."
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE and not self.game.menu_open():
                self.back_to_home()
            else:
                selected = self.game.garage.selected
                self.game.handle_key(event.key)      # (in the garage or at a pump, Esc drives back out)
                if self.audio and self.game.garage.open and self.game.garage.selected != selected:
                    self.audio.play_once("ui", "click", 0.4)
        elif event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
            self.game.handle_mouse(event)

    def update(self, dt, keys):
        if self.waiting:
            choice, self.waiting = self.waiting, None
            if choice == "continue":
                self.continue_game()
            else:
                self.new_game()
        elif self.game is None:
            self.home.update(dt)
            if self.audio:
                self.audio.update_home(self.home.backdrop.game.weather, dt)
        else:
            throttle, steer, handbrake = read_controls(keys)
            self.game.update(dt, throttle, steer, handbrake)
            if self.audio:
                self.audio.update_driving(self.game, dt)

    def draw(self):
        if self.game is None:
            self.home.draw(self.screen)
        else:
            self.game.draw(self.screen)
        if self.audio:
            self.audio.draw(self.screen, driving=self.game is not None)

    def continue_game(self):
        """Carry on from the saved game."""
        data = self.save_file.load()
        if data is None:             # (the save has gone since the home screen looked)
            self.home.refresh()
            return
        self.game = Game(self.save_file)
        self.game.load_save(data)

    def new_game(self):
        """A fresh game: $0, no deliveries, no upgrades. It's saved straight
        away, replacing the old save (the home screen has already asked)."""
        self.game = Game(self.save_file)
        self.game.save(quietly=True)

    def back_to_home(self):
        self.game.save()
        self.game = None
        self.home.refresh()

    def quit(self):
        if self.game is not None:
            self.game.save()
        self.running = False


def run_javascript(code):
    """Run a little JavaScript in the web page (web version only)."""
    try:
        import platform
        platform.window.eval(code)
    except Exception:
        pass


# In a browser, the game stops whenever the page isn't on screen (its tab is
# hidden, or the window is), but the sound would carry on playing the rain
# and engine over and over. So the game counts its frames (in
# window.nightDeliveriesFrames), and this watchdog pauses the sound whenever
# the count stops going up for a moment, and starts it again when it moves.
PAUSE_SOUND_WHEN_HIDDEN = """
window.nightDeliveriesPausesSound = true;
(function () {
    var seen = -1, changed = Date.now();
    setInterval(function () {
        var sound = window.Module && Module.SDL2 && Module.SDL2.audioContext;
        if (!sound || window.nightDeliveriesQuit) return;
        if (window.nightDeliveriesFrames !== seen) { seen = window.nightDeliveriesFrames; changed = Date.now(); }
        var stopped = document.hidden || Date.now() - changed > 600;
        if (stopped && sound.state === "running") sound.suspend();
        else if (!stopped && sound.state === "suspended") sound.resume();
    }, 200);
})();
"""
STOP_SOUND = """window.nightDeliveriesQuit = true;
var s = window.Module && Module.SDL2 && Module.SDL2.audioContext; if (s) s.suspend();"""


def count_frame(frames):
    """Web version: tell the sound watchdog the game is still running (every 4th frame is enough)."""
    if frames % 4 == 0:
        try:
            import platform
            platform.window.nightDeliveriesFrames = frames
        except Exception:
            pass


async def main():
    """The game loop. It's "async" so the same code also runs in a web
    browser (the web version, made with pygbag): at the end of every frame,
    `await asyncio.sleep(0)` hands control back to the browser so it can show
    the frame. On a computer it makes no difference."""
    # Sound settings. On a computer: the sounds' own rate (22,050 samples a
    # second) and a small buffer, so sounds play promptly. In a browser: the
    # rate browsers play at (48,000: the web version's sounds are made at that
    # rate, so nothing has to be converted while playing, which added a hiss),
    # and a much bigger buffer (about a fifth of a second), because the sound
    # is mixed between frames, which take longer: a small buffer crackles.
    if IN_BROWSER:
        pygame.mixer.pre_init(48000, -16, 2, 8192)
    else:
        pygame.mixer.pre_init(22050, -16, 2, 512)
    pygame.init()
    screen = pygame.display.set_mode((SCREEN_W, SCREEN_H))
    pygame.display.set_caption("Night Deliveries")
    clock = pygame.time.Clock()
    app = App(screen, SaveFile(), Audio())
    if IN_BROWSER:
        run_javascript(PAUSE_SOUND_WHEN_HIDDEN)

    frames = 0
    while app.running:
        # Time since the last frame, in seconds (capped so a hiccup can't
        # make the car jump through a wall).
        dt = min(clock.tick(FPS) / 1000, MAX_FRAME_TIME)
        for event in pygame.event.get():
            app.handle_event(event)
        app.update(dt, pygame.key.get_pressed())
        app.draw()
        pygame.display.flip()
        if IN_BROWSER:
            frames += 1
            count_frame(frames)
        await asyncio.sleep(0)

    if IN_BROWSER:
        # A web page can't close its own tab: stop all the sound and say goodbye.
        pygame.mixer.stop()
        pygame.mixer.music.stop()
        run_javascript(STOP_SOUND)
        screen.fill((9, 11, 20))
        words = make_font(28, bold=True).render("Thanks for playing! You can close this tab now.", True, TITLE_COLOR)
        screen.blit(words, words.get_rect(center=(SCREEN_W // 2, SCREEN_H // 2)))
        pygame.display.flip()
        await asyncio.sleep(0)
        return                       # (pygame.quit() would blank the page, so it's left as it is)
    pygame.quit()


if __name__ == "__main__":
    asyncio.run(main())
