"""
Night Deliveries
================
A simple 2D top-down driving game made with pygame.

You drive a car around a small city at night. Everything is drawn with
basic pygame shapes, so there are no image or sound files to load.

Run it with:  python main.py
"""

import math
import random
from collections import namedtuple

import pygame

# ----------------------------------------------------------------------------
# Settings
# ----------------------------------------------------------------------------
SCREEN_W, SCREEN_H = 1024, 720
FPS = 60

# The city is a grid: roads run across and down, and the squares between
# them ("blocks") are filled with buildings or parks.
ROAD_W = 140                    # width of every road, in pixels
CELL = 480                      # distance from the start of one road to the next
COLS, ROWS = 6, 5               # how many blocks across and down
WORLD_W = COLS * CELL + ROAD_W  # total size of the city in pixels
WORLD_H = ROWS * CELL + ROAD_W
SIDEWALK = 16                   # width of the sidewalk around each block

# Colors (R, G, B). Kept dark so it looks like night time.
SKY = (6, 8, 16)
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
HEADLIGHT_GLOW = (95, 90, 65)
BRAKE_GLOW = (90, 10, 10)
CAR_COLOR = (220, 70, 60)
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
# Lights
# ----------------------------------------------------------------------------
# Lights are drawn with "additive" blending: the light's color is added to
# whatever is underneath, so black means "no light" and brighter colors
# brighten the scene. That gives a cheap but nice night-time glow.

def make_glow(radius, color):
    """A round, soft light that is brightest in the middle."""
    surf = pygame.Surface((radius * 2, radius * 2))
    surf.fill((0, 0, 0))
    for r in range(radius, 0, -2):
        strength = (1 - r / radius) ** 2   # 0 at the edge, near 1 in the middle
        shade = tuple(int(c * strength) for c in color)
        pygame.draw.circle(surf, shade, (radius, radius), r)
    return surf


def make_headlight_cone(length, color):
    """A cone of light pointing right.

    The tip of the cone sits in the middle of the surface, so when the surface
    is rotated the tip stays in place (at the front of the car).
    """
    surf = pygame.Surface((length * 2, length * 2))
    surf.fill((0, 0, 0))
    tip_x = tip_y = length
    steps = 40
    # Draw from the biggest (dimmest) cone down to the smallest (brightest),
    # so the light fades out the further it reaches.
    for i in range(steps, 0, -1):
        t = i / steps
        reach = length * t
        spread = length * 0.42 * t + 10
        shade = tuple(int(c * (1 - t)) for c in color)
        pygame.draw.polygon(surf, shade, [
            (tip_x, tip_y - 10),
            (tip_x + reach, tip_y - spread),
            (tip_x + reach, tip_y + spread),
            (tip_x, tip_y + 10),
        ])
    return surf


# ----------------------------------------------------------------------------
# Building the city
# ----------------------------------------------------------------------------

def draw_lane_line(world, start, end, pos, horizontal):
    """Dashed yellow line down the middle of one stretch of road."""
    dash, gap = 28, 22
    p = start
    while p + dash <= end:
        if horizontal:
            rect = (p, pos - 2, dash, 4)
        else:
            rect = (pos - 2, p, 4, dash)
        pygame.draw.rect(world, LANE_COLOR, rect)
        p += dash + gap


def draw_crosswalks(world, ix, iy):
    """Zebra stripes on each road leading into the intersection at (ix, iy)."""
    stripe, gap, depth = 8, 8, 18
    # Left and right of the intersection, across the road running sideways.
    for x in (ix - depth - 6, ix + ROAD_W + 6):
        if x >= 0 and x + depth <= WORLD_W:
            for y in range(iy + 10, iy + ROAD_W - 10, stripe + gap):
                pygame.draw.rect(world, CROSSWALK_COLOR, (x, y, depth, stripe))
    # Above and below the intersection, across the road running up and down.
    for y in (iy - depth - 6, iy + ROAD_W + 6):
        if y >= 0 and y + depth <= WORLD_H:
            for x in range(ix + 10, ix + ROAD_W - 10, stripe + gap):
                pygame.draw.rect(world, CROSSWALK_COLOR, (x, y, stripe, depth))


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


def draw_buildings(world, area, rng):
    """Split a block into 1 to 4 buildings with narrow alleys between them."""
    cols = rng.choice([1, 2, 2])
    rows = rng.choice([1, 2, 2])
    gap = 10
    w = (area.width - gap * (cols - 1)) // cols
    h = (area.height - gap * (rows - 1)) // rows
    pygame.draw.rect(world, ALLEY_COLOR, area)
    for c in range(cols):
        for r in range(rows):
            rect = pygame.Rect(area.left + c * (w + gap), area.top + r * (h + gap), w, h)
            draw_building(world, rect, rng)


def draw_park(world, area, rng):
    """A small park: grass, two crossing footpaths and some trees."""
    pygame.draw.rect(world, GRASS_COLOR, area)
    pygame.draw.rect(world, PATH_COLOR, (area.centerx - 8, area.top, 16, area.height))
    pygame.draw.rect(world, PATH_COLOR, (area.left, area.centery - 8, area.width, 16))
    for _ in range(30):
        r = rng.randint(10, 20)
        x = rng.randint(area.left + r, area.right - r)
        y = rng.randint(area.top + r, area.bottom - r)
        if abs(x - area.centerx) < r + 10 or abs(y - area.centery) < r + 10:
            continue  # keep the paths clear
        pygame.draw.circle(world, (8, 30, 16), (x + 3, y + 3), r)       # shadow
        pygame.draw.circle(world, rng.choice(TREE_COLORS), (x, y), r)   # leaves
        pygame.draw.circle(world, (30, 92, 50), (x - r // 3, y - r // 3), r // 3)
    pygame.draw.rect(world, (30, 70, 40), area, 3)  # hedge around the edge


def build_city(seed=7):
    """Draw the whole city once onto one big image.

    Returns that image and a list of rectangles the car can't drive through.
    Using a fixed seed means the city looks the same every time you play.
    """
    rng = random.Random(seed)
    world = pygame.Surface((WORLD_W, WORLD_H)).convert()
    world.fill(ROAD_COLOR)   # start with all road, then add blocks on top
    solids = []
    lamps = []

    # Dashed center lines on every stretch of road between intersections.
    for j in range(ROWS + 1):
        for i in range(COLS):
            draw_lane_line(world, i * CELL + ROAD_W + 30, (i + 1) * CELL - 30,
                           j * CELL + ROAD_W // 2, horizontal=True)
    for i in range(COLS + 1):
        for j in range(ROWS):
            draw_lane_line(world, j * CELL + ROAD_W + 30, (j + 1) * CELL - 30,
                           i * CELL + ROAD_W // 2, horizontal=False)

    # Crosswalks around every intersection.
    for i in range(COLS + 1):
        for j in range(ROWS + 1):
            draw_crosswalks(world, i * CELL, j * CELL)

    # City blocks: a sidewalk all the way around, buildings or a park inside.
    for i in range(COLS):
        for j in range(ROWS):
            block = pygame.Rect(i * CELL + ROAD_W, j * CELL + ROAD_W,
                                CELL - ROAD_W, CELL - ROAD_W)
            pygame.draw.rect(world, SIDEWALK_COLOR, block)
            pygame.draw.rect(world, CURB_COLOR, block, 3)

            inner = block.inflate(-SIDEWALK * 2, -SIDEWALK * 2)
            solids.append(inner)
            if rng.random() < 0.18:
                draw_park(world, inner, rng)
            else:
                draw_buildings(world, inner, rng)

            # Streetlights on two opposite corners of each block.
            lamps.append((block.left + 8, block.top + 8))
            lamps.append((block.right - 8, block.bottom - 8))

    # Light from the streetlights, then the lamps themselves on top.
    glow = make_glow(110, STREETLIGHT_GLOW)
    for x, y in lamps:
        world.blit(glow, glow.get_rect(center=(x, y)), special_flags=pygame.BLEND_RGB_ADD)
    for x, y in lamps:
        pygame.draw.circle(world, (30, 30, 34), (x, y), 6)
        pygame.draw.circle(world, (255, 230, 160), (x, y), 4)

    return world, solids


# ----------------------------------------------------------------------------
# Delivery jobs
# ----------------------------------------------------------------------------

Place = namedtuple("Place", "name x y")
Job = namedtuple("Job", "cargo pickup dropoff reward")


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


def make_job_offers(rng, count=3):
    """Make `count` random jobs, each starting at a different shop.

    Longer trips pay more: the reward grows with the distance between the
    pickup and the destination, rounded to the nearest $5.
    """
    offers = []
    for pickup, cargo in rng.sample(PICKUP_PLACES, count):
        dropoff = rng.choice(DROPOFF_PLACES)
        distance = abs(pickup.x - dropoff.x) + abs(pickup.y - dropoff.y)
        reward = 5 * round((15 + distance / 50) / 5)
        offers.append(Job(cargo, pickup, dropoff, reward))
    return offers


# ----------------------------------------------------------------------------
# The player's car
# ----------------------------------------------------------------------------

class Car:
    LENGTH = 50
    WIDTH = 26

    # Driving feel. Speeds are in pixels per second.
    ACCELERATION = 260
    BRAKING = 560
    REVERSE_ACCELERATION = 170
    MAX_SPEED = 420
    MAX_REVERSE_SPEED = 150
    FRICTION = 150        # how quickly the car rolls to a stop on its own
    TURN_SPEED = 160      # degrees per second when moving fast enough

    def __init__(self, x, y, angle=0.0):
        self.start = (x, y, angle)
        self.reset()

    def reset(self):
        self.x, self.y, self.angle = self.start
        self.speed = 0.0        # positive = forwards, negative = backwards
        self.braking = False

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

    def update(self, dt, throttle, steer, solids):
        """Move the car for one frame.

        throttle: 1 = gas, -1 = brake / reverse, 0 = nothing
        steer:    1 = left, -1 = right, 0 = straight
        """
        # --- Speed ---
        self.braking = throttle < 0
        if throttle > 0:
            # Pressing gas while rolling backwards brakes first.
            rate = self.BRAKING if self.speed < 0 else self.ACCELERATION
            self.speed += rate * dt
        elif throttle < 0:
            rate = self.BRAKING if self.speed > 0 else self.REVERSE_ACCELERATION
            self.speed -= rate * dt
        elif self.speed > 0:
            self.speed = max(0.0, self.speed - self.FRICTION * dt)
        else:
            self.speed = min(0.0, self.speed + self.FRICTION * dt)
        self.speed = max(-self.MAX_REVERSE_SPEED, min(self.MAX_SPEED, self.speed))

        # --- Steering ---
        # A real car can't turn on the spot, so steering gets stronger as the
        # car speeds up. When reversing, the steering is flipped, like a real car.
        if steer:
            grip = min(1.0, abs(self.speed) / 140)
            if self.speed < 0:
                grip = -grip
            new_angle = (self.angle + steer * self.TURN_SPEED * grip * dt) % 360
            if not self.collides(self.x, self.y, new_angle, solids):
                self.angle = new_angle

        # --- Movement and crashes ---
        fx, fy = self.direction()
        dx, dy = fx * self.speed * dt, fy * self.speed * dt
        if not self.collides(self.x + dx, self.y + dy, self.angle, solids):
            self.x += dx
            self.y += dy
        elif not self.collides(self.x + dx, self.y, self.angle, solids):
            self.x += dx            # scrape along a wall sideways
            self.speed *= 0.96
        elif not self.collides(self.x, self.y + dy, self.angle, solids):
            self.y += dy
            self.speed *= 0.96
        else:
            # Head-on crash: bounce back a little.
            self.speed = -self.speed * 0.3
            if abs(self.speed) < 5:
                self.speed = 0.0


def make_car_sprite(braking):
    """The car seen from above, pointing right (the front is on the right)."""
    L, W = Car.LENGTH, Car.WIDTH
    surf = pygame.Surface((L, W), pygame.SRCALPHA)
    # Wheels
    for x in (8, L - 17):
        for y in (0, W - 4):
            pygame.draw.rect(surf, (15, 15, 18), (x, y, 9, 4), border_radius=1)
    # Body
    pygame.draw.rect(surf, (90, 25, 22), (0, 2, L, W - 4), border_radius=7)
    pygame.draw.rect(surf, CAR_COLOR, (1, 3, L - 2, W - 6), border_radius=7)
    # Roof and windows
    pygame.draw.rect(surf, (170, 50, 45), (14, 5, L - 32, W - 10), border_radius=3)
    pygame.draw.rect(surf, (40, 60, 90), (L - 18, 5, 7, W - 10), border_radius=2)  # windshield
    pygame.draw.rect(surf, (35, 50, 75), (7, 6, 6, W - 12), border_radius=2)       # rear window
    # Headlights (front) and tail lights (back)
    tail = (255, 70, 70) if braking else (140, 20, 20)
    for y in (4, W - 8):
        pygame.draw.rect(surf, (255, 250, 210), (L - 4, y, 3, 4))
        pygame.draw.rect(surf, tail, (1, y, 3, 4))
    return surf


# ----------------------------------------------------------------------------
# The game
# ----------------------------------------------------------------------------

def read_controls(keys):
    """Turn the keys being held into throttle and steering values."""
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
    return throttle, steer


def make_font(size, bold=False):
    return pygame.font.SysFont("consolas,couriernew,arial", size, bold=bold)


class Game:
    CONTROLS = [
        ("W / Up", "Accelerate"),
        ("S / Down", "Brake / Reverse"),
        ("A D / Left Right", "Steer"),
        ("1 / 2 / 3", "Choose a job"),
        ("X", "Cancel job"),
        ("R", "Reset car"),
        ("H", "Hide this help"),
        ("Esc", "Quit"),
    ]

    def __init__(self):
        self.world, self.solids = build_city()
        # Start on a road, in the right-hand lane, facing right.
        self.car = Car(CELL + ROAD_W + 60, CELL + ROAD_W * 3 // 4, 0)
        self.car_sprite = make_car_sprite(braking=False)
        self.car_sprite_braking = make_car_sprite(braking=True)
        self.headlights = make_headlight_cone(260, HEADLIGHT_GLOW)
        self.brake_glow = make_glow(28, BRAKE_GLOW)
        self.title_font = make_font(38, bold=True)
        self.font = make_font(18)
        self.big_font = make_font(28, bold=True)
        self.show_help = True
        self.camera = (0, 0)

        # Delivery missions
        self.rng = random.Random()
        self.money = 0
        self.deliveries = 0
        self.job_offers = make_job_offers(self.rng)
        self.job = None              # the job being worked on right now
        self.has_package = False     # True once the package is in the car
        self.message = ("", "")      # pop-up message and a smaller line under it
        self.message_time = 0.0      # seconds left to show the message
        self.time = 0.0              # total time played, used to animate markers
        self.small_font = make_font(15)
        self.minimap = pygame.transform.smoothscale(
            self.world, (int(WORLD_W * MINIMAP_SCALE), int(WORLD_H * MINIMAP_SCALE)))
        self.marker_glows = {color: make_glow(80, tuple(c // 3 for c in color))
                             for color in (PICKUP_COLOR, DROPOFF_COLOR)}
        self.show_message("Choose a delivery job", "Press 1, 2 or 3 (jobs are listed top right)")

    JOB_KEYS = {
        pygame.K_1: 0, pygame.K_2: 1, pygame.K_3: 2,
        pygame.K_KP1: 0, pygame.K_KP2: 1, pygame.K_KP3: 2,
    }

    def handle_key(self, key):
        if key == pygame.K_r:
            self.car.reset()
        elif key == pygame.K_h:
            self.show_help = not self.show_help
        elif key in self.JOB_KEYS:
            if self.job is None:
                self.start_job(self.JOB_KEYS[key])
            else:
                self.show_message("You already have a job", "Finish it, or press X to cancel it")
        elif key == pygame.K_x and self.job is not None:
            self.cancel_job()

    def update(self, dt, throttle, steer):
        self.car.update(dt, throttle, steer, self.solids)
        self.time += dt
        self.message_time = max(0.0, self.message_time - dt)
        self.update_mission()
        # Keep the camera centered on the car, but don't show past the city edge.
        cam_x = min(max(self.car.x - SCREEN_W / 2, 0), WORLD_W - SCREEN_W)
        cam_y = min(max(self.car.y - SCREEN_H / 2, 0), WORLD_H - SCREEN_H)
        self.camera = (int(cam_x), int(cam_y))

    def draw(self, screen):
        cam_x, cam_y = self.camera
        screen.fill(SKY)
        screen.blit(self.world, (0, 0), pygame.Rect(cam_x, cam_y, SCREEN_W, SCREEN_H))
        self.draw_world_marker(screen)

        car = self.car
        sx, sy = car.x - cam_x, car.y - cam_y
        fx, fy = car.direction()

        # Headlight beam in front of the car.
        cone = pygame.transform.rotate(self.headlights, car.angle)
        front = (sx + fx * car.LENGTH / 2, sy + fy * car.LENGTH / 2)
        screen.blit(cone, cone.get_rect(center=front), special_flags=pygame.BLEND_RGB_ADD)

        # Red glow behind the car when braking or reversing.
        if car.braking:
            back = (sx - fx * car.LENGTH / 2, sy - fy * car.LENGTH / 2)
            screen.blit(self.brake_glow, self.brake_glow.get_rect(center=back),
                        special_flags=pygame.BLEND_RGB_ADD)

        sprite = self.car_sprite_braking if car.braking else self.car_sprite
        sprite = pygame.transform.rotate(sprite, car.angle)
        screen.blit(sprite, sprite.get_rect(center=(sx, sy)))

        self.draw_target_arrow(screen)
        self.draw_hud(screen)
        self.draw_minimap(screen)
        self.draw_mission_panel(screen)
        self.draw_message(screen)

    def draw_hud(self, screen):
        title = self.title_font.render("NIGHT DELIVERIES", True, TITLE_COLOR)

        if self.show_help:
            rows = [(self.font.render(k, True, KEY_COLOR), self.font.render(a, True, TEXT_COLOR))
                    for k, a in self.CONTROLS]
            key_col = max(k.get_width() for k, _ in rows) + 24
            width = max(title.get_width(), key_col + max(a.get_width() for _, a in rows)) + 32
            height = title.get_height() + 30 + len(rows) * 24
        else:
            hint = self.font.render("H  Show controls", True, TEXT_COLOR)
            width = max(title.get_width(), hint.get_width()) + 32
            height = title.get_height() + 50

        panel = pygame.Surface((width, height), pygame.SRCALPHA)
        panel.fill((0, 0, 0, 170))
        screen.blit(panel, (16, 16))
        screen.blit(title, (32, 26))

        y = 26 + title.get_height() + 14
        if self.show_help:
            for key_text, action_text in rows:
                screen.blit(key_text, (32, y))
                screen.blit(action_text, (32 + key_col, y))
                y += 24
        else:
            screen.blit(hint, (32, y))

        # Speedometer in the bottom-right corner.
        kmh = abs(self.car.speed) / 4
        gear = "R" if self.car.speed < -1 else "D"
        speed_text = self.big_font.render(f"{kmh:3.0f} km/h  {gear}", True, TEXT_COLOR)
        box = speed_text.get_rect(bottomright=(SCREEN_W - 28, SCREEN_H - 24))
        panel = pygame.Surface(box.inflate(28, 16).size, pygame.SRCALPHA)
        panel.fill((0, 0, 0, 170))
        screen.blit(panel, box.inflate(28, 16))
        screen.blit(speed_text, box)


    # ------------------------------------------------------------------
    # Delivery missions
    # ------------------------------------------------------------------
    # A job has two steps: drive to the green pickup marker to collect the
    # package, then drive to the orange marker to deliver it and get paid.

    def start_job(self, index):
        self.job = self.job_offers[index]
        self.has_package = False
        self.show_message(f"Job accepted: {self.job.cargo} (${self.job.reward})",
                          f"Pick it up at {self.job.pickup.name} (green marker)")

    def cancel_job(self):
        self.job = None
        self.has_package = False
        self.show_message("Job cancelled", "Choose another job with 1, 2 or 3")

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

    def update_mission(self):
        if self.job is None or self.distance_to_target() > ARRIVE_RADIUS:
            return
        job = self.job
        if not self.has_package:
            self.has_package = True
            self.show_message(f"Picked up the {job.cargo}!",
                              f"Deliver it to {job.dropoff.name} (orange marker)")
        else:
            self.money += job.reward
            self.deliveries += 1
            self.job = None
            self.has_package = False
            self.job_offers = make_job_offers(self.rng)
            self.show_message(f"Delivered!  +${job.reward}",
                              "New jobs are ready: press 1, 2 or 3")

    def show_message(self, text, detail=""):
        self.message = (text, detail)
        self.message_time = 3.5

    # ------------------------------------------------------------------
    # Drawing the missions
    # ------------------------------------------------------------------

    def draw_world_marker(self, screen):
        """A glowing, pulsing circle on the road where the player must go."""
        target = self.target()
        if target is None:
            return
        cam_x, cam_y = self.camera
        x, y = target.x - cam_x, target.y - cam_y
        if not (-150 < x < SCREEN_W + 150 and -150 < y < SCREEN_H + 150):
            return   # too far off screen to see
        color = self.target_color()

        glow = self.marker_glows[color]
        screen.blit(glow, glow.get_rect(center=(x, y)), special_flags=pygame.BLEND_RGB_ADD)
        fill = pygame.Surface((ARRIVE_RADIUS * 2, ARRIVE_RADIUS * 2), pygame.SRCALPHA)
        pygame.draw.circle(fill, (*color, 60), (ARRIVE_RADIUS, ARRIVE_RADIUS), ARRIVE_RADIUS)
        screen.blit(fill, fill.get_rect(center=(x, y)))
        pulse = 3 * math.sin(self.time * 5)
        pygame.draw.circle(screen, color, (x, y), ARRIVE_RADIUS + pulse, 3)

        label = ("DELIVER: " if self.has_package else "PICKUP: ") + target.name
        text = self.small_font.render(label, True, (15, 15, 20))
        box = text.get_rect(midbottom=(x, y - ARRIVE_RADIUS - 10)).inflate(12, 6)
        pygame.draw.rect(screen, color, box, border_radius=4)
        screen.blit(text, text.get_rect(center=box.center))

    def draw_target_arrow(self, screen):
        """When the marker is off screen, an arrow at the edge points to it."""
        target = self.target()
        if target is None:
            return
        cam_x, cam_y = self.camera
        tx, ty = target.x - cam_x, target.y - cam_y
        if 0 <= tx <= SCREEN_W and 0 <= ty <= SCREEN_H:
            return
        cx, cy = SCREEN_W / 2, SCREEN_H / 2
        dx, dy = tx - cx, ty - cy
        margin = 60
        scale = min((cx - margin) / abs(dx) if dx else math.inf,
                    (cy - margin) / abs(dy) if dy else math.inf)
        ax, ay = cx + dx * scale, cy + dy * scale
        a = math.atan2(dy, dx)
        points = [(ax + math.cos(a) * 22, ay + math.sin(a) * 22),
                  (ax + math.cos(a + 2.4) * 16, ay + math.sin(a + 2.4) * 16),
                  (ax + math.cos(a - 2.4) * 16, ay + math.sin(a - 2.4) * 16)]
        pygame.draw.polygon(screen, self.target_color(), points)
        pygame.draw.polygon(screen, (15, 15, 20), points, 2)
        meters = self.distance_to_target() / 10
        text = self.small_font.render(f"{meters:.0f} m", True, TEXT_COLOR)
        screen.blit(text, text.get_rect(center=(ax - math.cos(a) * 30, ay - math.sin(a) * 30)))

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

        car_pos = to_map(self.car.x, self.car.y)
        pygame.draw.circle(screen, (255, 255, 255), car_pos, 4)
        pygame.draw.circle(screen, (0, 0, 0), car_pos, 4, 1)

    def draw_mission_panel(self, screen):
        """Earnings, plus either the job list or the current job, top right."""
        lines = [
            (f"EARNINGS  ${self.money}", self.big_font, MONEY_COLOR),
            (f"Deliveries completed: {self.deliveries}", self.small_font, TEXT_COLOR),
            (" ", self.small_font, TEXT_COLOR),
        ]
        if self.job is None:
            lines.append(("CHOOSE A JOB (press 1, 2 or 3)", self.font, KEY_COLOR))
            for number, job in enumerate(self.job_offers, start=1):
                lines.append((f"[{number}] {job.cargo}  ${job.reward}", self.font, TEXT_COLOR))
                lines.append((f"    {job.pickup.name} -> {job.dropoff.name}",
                              self.small_font, DIM_TEXT_COLOR))
        else:
            job = self.job
            lines.append((f"ACTIVE JOB: {job.cargo}  (${job.reward})", self.font, KEY_COLOR))
            if self.has_package:
                lines.append((f"Deliver to {job.dropoff.name}", self.font, DROPOFF_COLOR))
            else:
                lines.append((f"Pick up at {job.pickup.name}", self.font, PICKUP_COLOR))
            lines.append((f"Distance: {self.distance_to_target() / 10:.0f} m",
                          self.small_font, TEXT_COLOR))
            lines.append(("X  Cancel job", self.small_font, DIM_TEXT_COLOR))

        rendered = [font.render(text, True, color) for text, font, color in lines]
        width = max(r.get_width() for r in rendered) + 32
        height = sum(r.get_height() + 4 for r in rendered) + 24
        left = SCREEN_W - width - 16
        panel = pygame.Surface((width, height), pygame.SRCALPHA)
        panel.fill((0, 0, 0, 170))
        screen.blit(panel, (left, 16))
        y = 28
        for r in rendered:
            screen.blit(r, (left + 16, y))
            y += r.get_height() + 4

    def draw_message(self, screen):
        """Pop-up message below the car, e.g. "Delivered! +$45"."""
        if self.message_time <= 0:
            return
        text, detail = self.message
        parts = [self.big_font.render(text, True, (255, 255, 255))]
        if detail:
            parts.append(self.font.render(detail, True, TEXT_COLOR))
        width = max(p.get_width() for p in parts) + 40
        height = sum(p.get_height() + 6 for p in parts) + 18
        rect = pygame.Rect(0, 0, width, height)
        rect.center = (SCREEN_W // 2, SCREEN_H // 2 + 120)
        panel = pygame.Surface(rect.size, pygame.SRCALPHA)
        panel.fill((0, 0, 0, 190))
        screen.blit(panel, rect)
        pygame.draw.rect(screen, self.target_color() if self.job else MONEY_COLOR, rect, 2)
        y = rect.top + 12
        for p in parts:
            screen.blit(p, p.get_rect(midtop=(rect.centerx, y)))
            y += p.get_height() + 6


def main():
    pygame.init()
    screen = pygame.display.set_mode((SCREEN_W, SCREEN_H))
    pygame.display.set_caption("Night Deliveries")
    clock = pygame.time.Clock()
    game = Game()

    running = True
    while running:
        # Time since the last frame, in seconds (capped so a hiccup can't
        # make the car jump through a wall).
        dt = min(clock.tick(FPS) / 1000, 0.05)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                else:
                    game.handle_key(event.key)

        throttle, steer = read_controls(pygame.key.get_pressed())
        game.update(dt, throttle, steer)
        game.draw(screen)
        pygame.display.flip()

    pygame.quit()


if __name__ == "__main__":
    main()
