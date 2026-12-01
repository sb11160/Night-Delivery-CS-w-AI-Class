"""
Traffic for Night Deliveries
============================
Other cars driving around the city at night, and the traffic lights that
control them.

  * TrafficLights - lights at every crossroads. East-west and north-south
                    traffic take turns: green, yellow, then red. At night
                    they notice waiting cars and change for them.
  * Straight/Turn - the pieces of road a car follows: a lane along a road,
                    then a path through a crossroads (straight on, or a curve
                    into the next road), then the next lane, and so on.
  * TrafficCar    - one car and its driver. Every driver is a bit different:
                    how fast they like to go, how much space they leave, how
                    quickly they pull away, and how they treat a yellow light.
  * Traffic       - all the cars together: moves them, keeps them apart,
                    handles bumps with the player's car, and draws them.

How the drivers think
---------------------
Cars drive on the right, in the middle of their lane. Every moment, each
driver looks along the road ahead of them for the nearest thing they might
have to stop for: the car in front (or the player's car), a red light, or a
crossroads that isn't clear yet. Then they pick how hard to speed up or
brake with the "Intelligent Driver Model", a simple formula traffic
engineers use to imitate real drivers:

    acceleration = a * (1 - (v / v0)^4 - (s* / s)^2)

  v   = the car's speed           v0 = the speed the driver would like to go
  s   = the gap to the thing ahead  s* = the gap the driver would like to have
  s* = minimum gap + v * headway + (extra if closing in fast)

With nothing ahead, the car speeds up smoothly towards v0. As the gap
shrinks, it slows down gently, and it comes to a stop a car's length or
so behind whatever is in the way. Drivers also slow down before turning,
signal with their blinkers, and wait a moment before pulling away at a
green light.

It's late at night, so there aren't many cars. Cars that drive far away
from the player are quietly moved back to a road nearer the player (out of
sight), so the streets around you never feel completely empty.
"""

import math
import random

import pygame

from renderer3d import (CAMERA_HEIGHT, FOCAL, HEADLIGHT_LIGHT, HORIZON_Y, LAMP_POST_COLOR, LIGHT_MAP_SCALE,
                        NEAR, REFLECTION_DISTANCE, car_box, decal, glow_levels, lerp_color, shade, side_decal)

# ----------------------------------------------------------------------------
# Settings
# ----------------------------------------------------------------------------
TRAFFIC_CARS = 18          # how many other cars there are (it's 2 AM, so not many)
LANE_OFFSET = 35           # distance from the middle of the road to the middle of a lane
STOP_GAP = 32              # cars stop this far before the crossroads, behind the stop line

# Traffic lights (seconds). At night they notice waiting cars, see TrafficLights.
MIN_GREEN = 5.0            # a green light stays green at least this long
MAX_GREEN = 12.0           # ...and at most this long when cars are waiting on both roads
YELLOW_TIME = 2.5
ALL_RED_TIME = 1.5         # everyone waits a moment, so the crossroads can empty
IDLE_CHANGE = 18.0         # with nobody around, the lights still change now and then
SENSOR_DISTANCE = 260      # the lights notice cars this close to the stop line

TURN_GRIP = 210            # how hard cars corner (sideways acceleration, pixels/s^2)
EMERGENCY_BRAKE = 480      # the hardest any driver can brake
LEFT_TURN_WAIT = 2.6       # a car turning left waits if oncoming traffic arrives sooner than this (s)
PLAYER_GAP = 60            # drivers leave extra room behind the player's car (which also
                           # keeps them from parking right under the camera)

# Directions on the map (y points down): east, south, west, north.
DIRECTIONS = [(1, 0), (0, 1), (-1, 0), (0, -1)]
STRAIGHT, RIGHT, LEFT = "straight", "right", "left"

# What the traffic lights look like: a box with three lights on top of a pole.
HEAD_BOTTOM, HEAD_TOP = 46, 68
SIGNAL_VIEW_ANGLE = 0.45   # seen from further round the side than this (about 63 degrees), the light is hidden
SIGNAL_LAMPS = {"red": (63, (255, 46, 36), (58, 14, 12)),        # height, lit color, unlit color
                "yellow": (57, (255, 176, 30), (58, 42, 10)),
                "green": (51, (40, 255, 150), (10, 46, 30))}

# Car colors that don't change from car to car (lights are drawn bright: they glow).
PART_COLORS = {"glass": (26, 34, 50), "trim": (26, 26, 30), "tire": (14, 14, 16),
               "grille": (22, 22, 26), "cargo": (196, 196, 192)}
SMALL_PARTS = {"plate", "grille", "trim"}
HEAD_COLOR = (255, 246, 214)
TAIL_DIM, TAIL_BRAKING = (150, 20, 22), (255, 44, 40)
BLINK_ON, BLINK_OFF = (255, 168, 36), (90, 58, 20)


# ----------------------------------------------------------------------------
# Traffic lights
# ----------------------------------------------------------------------------

class TrafficLights:
    """The traffic lights at every crossroads (the corners of the city don't need any).

    The two roads take turns: one has green while the other waits. When it's
    time to change, the green light turns yellow, then every light is red for
    a moment so the crossroads can empty, and then the other road gets green.

    Like many real traffic lights late at night, they notice waiting cars
    (real ones have sensors in the road). A road keeps its green until a car
    turns up on the crossing road. Then the lights change as soon as the
    green has lasted MIN_GREEN seconds, or after MAX_GREEN if cars keep
    coming on both roads. That includes the player's car.
    """

    def __init__(self, nodes, rng):
        self.green_road = {}    # 0 = the east-west road has green, 1 = the north-south road
        self.phase = {}         # "green", "yellow" or "all red"
        self.timer = {}         # seconds since the phase started
        for node in nodes:
            self.green_road[node] = rng.randrange(2)
            self.phase[node] = "green"
            self.timer[node] = rng.uniform(0, MAX_GREEN)

    def update(self, dt, waiting):
        """waiting[node] says if cars are coming on each road: (east-west, north-south)."""
        for node, phase in self.phase.items():
            t = self.timer[node] = self.timer[node] + dt
            if phase == "green":
                road = self.green_road[node]
                busy = waiting.get(node, (False, False))
                if t >= MIN_GREEN and ((busy[1 - road] and (not busy[road] or t >= MAX_GREEN))
                                       or (t >= IDLE_CHANGE and not busy[road])):
                    self.phase[node], self.timer[node] = "yellow", 0.0
            elif phase == "yellow" and t >= YELLOW_TIME:
                self.phase[node], self.timer[node] = "all red", 0.0
            elif phase == "all red" and t >= ALL_RED_TIME:
                self.phase[node], self.timer[node] = "green", 0.0
                self.green_road[node] = 1 - self.green_road[node]

    def set_green(self, node, direction):
        """Give cars heading `direction` a fresh green light (used for testing)."""
        self.green_road[node] = direction % 2
        self.phase[node], self.timer[node] = "green", 0.0

    def state(self, node, direction):
        """"green", "yellow" or "red" for cars driving in `direction` (0 to 3) into `node`."""
        phase = self.phase.get(node)
        if phase is None:
            return "green"          # no lights here
        if phase == "all red" or direction % 2 != self.green_road[node]:
            return "red"
        return phase


# ----------------------------------------------------------------------------
# The pieces of road that cars follow
# ----------------------------------------------------------------------------

class Straight:
    """A straight piece of route: a lane along a road, or straight across a crossroads."""
    curved = False

    def __init__(self, x, y, direction, length, node, in_box=False):
        self.x, self.y = x, y                       # where it starts
        self.direction = self.exit_direction = direction
        self.dx, self.dy = DIRECTIONS[direction]
        self.length = length
        self.node = node        # the crossroads at the end of the lane (or the one it crosses)
        self.in_box = in_box    # True for the part inside a crossroads
        self.turn = STRAIGHT

    def pose(self, s):
        """Position and heading (x, y, hx, hy) at distance s along the piece."""
        return self.x + self.dx * s, self.y + self.dy * s, self.dx, self.dy

    def locate(self, px, py):
        """How far along the piece a point is, how far to the side of it, and the heading there."""
        rx, ry = px - self.x, py - self.y
        return rx * self.dx + ry * self.dy, rx * -self.dy + ry * self.dx, self.dx, self.dy


class Turn:
    """A quarter of a circle through a crossroads, from one road into another."""
    curved = True

    def __init__(self, cx, cy, radius, ux, uy, direction, exit_direction, node, turn):
        self.cx, self.cy, self.radius = cx, cy, radius   # the middle of the circle
        self.ux, self.uy = ux, uy                  # from the middle of the circle to the start
        self.vx, self.vy = DIRECTIONS[direction]   # the way the car is heading at the start
        self.direction, self.exit_direction = direction, exit_direction
        self.length = radius * math.pi / 2
        self.node = node
        self.in_box = True
        self.turn = turn
        self.speed_limit = math.sqrt(TURN_GRIP * radius)   # the fastest a car can take the curve

    def pose(self, s):
        a = s / self.radius
        c, sn = math.cos(a), math.sin(a)
        x = self.cx + self.radius * (c * self.ux + sn * self.vx)
        y = self.cy + self.radius * (c * self.uy + sn * self.vy)
        return x, y, -sn * self.ux + c * self.vx, -sn * self.uy + c * self.vy

    def locate(self, px, py):
        wx, wy = px - self.cx, py - self.cy
        along_u, along_v = wx * self.ux + wy * self.uy, wx * self.vx + wy * self.vy
        rho = math.hypot(wx, wy) or 1.0
        a = math.atan2(along_v, along_u)
        c, sn = along_u / rho, along_v / rho
        return a * self.radius, rho - self.radius, -sn * self.ux + c * self.vx, -sn * self.uy + c * self.vy


class RoadMap:
    """The city's roads as a grid of crossroads ("nodes"), numbered (i, j)
    from the top-left one. Builds the pieces of road the cars follow."""

    def __init__(self, road_w, cell, cols, rows):
        self.road_w, self.cell, self.cols, self.rows = road_w, cell, cols, rows
        self.half = road_w / 2
        self.nodes = [(i, j) for i in range(cols + 1) for j in range(rows + 1)]
        # Crossroads with three or four roads get traffic lights (not the corners).
        self.signalled = [n for n in self.nodes if len(self.exits(n)) >= 3]

    def center(self, node):
        return node[0] * self.cell + self.half, node[1] * self.cell + self.half

    def exits(self, node):
        """The directions you can leave a crossroads in (no road goes past the city's edge)."""
        i, j = node
        return [k for k, (dx, dy) in enumerate(DIRECTIONS)
                if 0 <= i + dx <= self.cols and 0 <= j + dy <= self.rows]

    def lane(self, node, direction):
        """The lane leaving crossroads `node` heading `direction`, up to the next crossroads."""
        cx, cy = self.center(node)
        dx, dy = DIRECTIONS[direction]
        rx, ry = -dy, dx                     # to the right of the direction of travel
        x = cx + dx * self.half + rx * LANE_OFFSET
        y = cy + dy * self.half + ry * LANE_OFFSET
        return Straight(x, y, direction, self.cell - self.road_w, (node[0] + dx, node[1] + dy))

    def crossing(self, node, direction, exit_direction):
        """The path through crossroads `node` for a car arriving heading
        `direction` and leaving heading `exit_direction`."""
        cx, cy = self.center(node)
        half = self.half
        dx, dy = DIRECTIONS[direction]
        rx, ry = -dy, dx
        sx, sy = cx - dx * half + rx * LANE_OFFSET, cy - dy * half + ry * LANE_OFFSET   # where it enters
        if exit_direction == direction:
            return Straight(sx, sy, direction, self.road_w, node, in_box=True)
        if exit_direction == (direction + 1) % 4:
            # Turning right: a tight curve around the near right-hand corner.
            ox, oy = cx - dx * half + rx * half, cy - dy * half + ry * half
            return Turn(ox, oy, half - LANE_OFFSET, -rx, -ry, direction, exit_direction, node, RIGHT)
        # Turning left: a wide curve around the near left-hand corner.
        ox, oy = cx - dx * half - rx * half, cy - dy * half - ry * half
        return Turn(ox, oy, half + LANE_OFFSET, rx, ry, direction, exit_direction, node, LEFT)

    def signal_spots(self):
        """Where each traffic light stands. Every road into a crossroads has a
        light on a pole at the far right-hand corner, facing the cars that are
        coming. Returns (x, y, node, direction the cars are heading)."""
        spots = []
        for node in self.signalled:
            cx, cy = self.center(node)
            for direction in self.exits(node):
                # Cars arrive heading the opposite way to this exit.
                arriving = (direction + 2) % 4
                dx, dy = DIRECTIONS[arriving]
                rx, ry = -dy, dx
                out = self.half + 9      # just round the corner, on the sidewalk
                spots.append((cx + dx * out + rx * out, cy + dy * out + ry * out, node, arriving))
        return spots


# ----------------------------------------------------------------------------
# The cars: what they look like
# ----------------------------------------------------------------------------
# Car models are built from boxes, the same way as the player's car (see
# renderer3d.py). Car coordinates: a = forwards, s = to the car's right,
# h = up. A model is a list of parts, each (where it is along the car, faces).
# Parts further from the camera are drawn first, so a truck's cab and its
# cargo box hide each other the right way round.

def car_lights(hl, hw, low=7.5):
    """Head lights, tail lights, blinkers, number plate, grille and bumper."""
    front, back = hl + 0.15, -hl - 0.15
    return [
        decal(back, -hw, hw, 3, 5, "trim", -1),
        decal(back, -hw + 1, -hw + 5.5, low + 1, low + 4, "tail", -1),
        decal(back, hw - 5.5, hw - 1, low + 1, low + 4, "tail", -1),
        decal(back, -hw + 5.5, -hw + 7.5, low + 1, low + 4, "blink left", -1),
        decal(back, hw - 7.5, hw - 5.5, low + 1, low + 4, "blink right", -1),
        decal(back, -3.5, 3.5, 5, 8, "plate", -1),
        decal(front, -4.5, 4.5, 5, 8.5, "grille", 1),
        decal(front, -hw + 1.5, -hw + 5.5, low, low + 3, "head", 1),
        decal(front, hw - 5.5, hw - 1.5, low, low + 3, "head", 1),
        decal(front, -hw + 0.3, -hw + 1.5, low, low + 3, "blink left", 1),
        decal(front, hw - 1.5, hw - 0.3, low, low + 3, "blink right", 1),
    ]


def wheels(axles, hw, height=9):
    """Dark tires on both sides of the car, at each axle."""
    faces = []
    for a in axles:
        for s, facing in ((-hw - 0.2, -1), (hw + 0.2, 1)):
            faces.append(side_decal(s, a - height * 0.55, a + height * 0.55, 0, height, "tire", facing))
    return faces


def sedan_model(length, width, taxi=False):
    """An ordinary car: a low body with a glass cabin on top. A taxi has a lit sign on the roof."""
    hl, hw = length / 2, width / 2
    faces = car_box(-hl, hl, -hw, hw, 3, 12, "body")
    faces += car_box(-hl + 0.5, hl - 0.5, -hw, hw, 12, 14.5, "body", top=(-hl + 2, hl - 2, -hw + 1, hw - 1))
    faces += car_box(-hl * 0.5, hl * 0.36, -hw + 1, hw - 1, 14.5, 23, {"top": "body", "other": "glass"},
                     top=(-hl * 0.32, hl * 0.18, -hw + 3, hw - 3))
    if taxi:
        faces += car_box(-3.5, 3.5, -5.5, 5.5, 23, 27, "sign")
    faces += wheels((-hl + 9, hl - 9), hw) + car_lights(hl, hw)
    return [(0.0, faces)]


def hatchback_model(length, width):
    """A small car with a short tail: the cabin goes almost all the way to the back."""
    hl, hw = length / 2, width / 2
    faces = car_box(-hl, hl, -hw, hw, 3, 12.5, "body")
    faces += car_box(-hl + 1, hl * 0.3, -hw + 1, hw - 1, 12.5, 23, {"top": "body", "other": "glass"},
                     top=(-hl + 4, hl * 0.08, -hw + 3, hw - 3))
    faces += wheels((-hl + 8, hl - 8), hw, 8.5) + car_lights(hl, hw)
    return [(0.0, faces)]


def van_model(length, width):
    """A tall delivery van with a short, sloping nose."""
    hl, hw = length / 2, width / 2
    nose = hl - 11
    back = car_box(-hl, nose, -hw, hw, 3, 31, {"front": "glass", "other": "body"},
                   top=(-hl, nose - 5, -hw + 1, hw - 1))
    back += [side_decal(s, nose - 13, nose - 4, 18, 27, "glass", f) for s, f in ((-hw - 0.1, -1), (hw + 0.1, 1))]
    back += wheels((-hl + 10,), hw, 10)
    back += [f for f in car_lights(hl, hw, 9) if f.normal[0] < 0]       # lights on the back
    front = car_box(nose, hl, -hw, hw, 3, 16, "body", top=(nose, hl - 2, -hw + 1, hw - 1))
    front += wheels((hl - 9,), hw, 10)
    front += [f for f in car_lights(hl, hw) if f.normal[0] > 0]         # lights on the front
    return [((-hl + nose) / 2, back), ((nose + hl) / 2, front)]


def truck_model(length, width):
    """A small box truck: a cab at the front and a tall cargo box behind it."""
    hl, hw = length / 2, width / 2
    split = hl - 20
    cargo = car_box(-hl, split, -hw, hw, 6, 44, "cargo")
    cargo += [decal(-hl - 0.15, -0.6, 0.6, 7, 43, "trim", -1)]          # the line between the back doors
    cargo += wheels((-hl + 11, -hl + 22), hw, 10)
    cargo += [f for f in car_lights(hl, hw, 6) if f.normal[0] < 0]
    cab = car_box(split + 1, hl, -hw + 1, hw - 1, 3, 30, "body", top=(split + 1, hl - 3, -hw + 2, hw - 2))
    cab.append(decal(hl - 2.9, -hw + 3, hw - 3, 18, 28, "glass", 1))
    cab += [side_decal(s, split + 5, hl - 4, 18, 27, "glass", f) for s, f in ((-hw + 0.9, -1), (hw - 0.9, 1))]
    cab += wheels((hl - 9,), hw - 1, 10)
    cab += [f for f in car_lights(hl, hw - 1) if f.normal[0] > 0]
    return [((-hl + split) / 2, cargo), ((split + hl) / 2, cab)]


class VehicleType:
    """One kind of vehicle, and the kind of driver that usually drives it.
    Speeds are in pixels per second (divide by 4 for km/h)."""

    def __init__(self, name, length, width, chance, colors, speed, accel, headway, weight, model):
        self.name, self.length, self.width = name, length, width
        self.chance = chance            # how common it is
        self.colors = colors
        self.speed = speed              # the speed its drivers like to cruise at (lowest, highest)
        self.accel = accel              # how quickly they pull away (lowest, highest)
        self.headway = headway          # seconds of space they leave behind the car in front
        self.weight = weight            # compared to the player's car (for bumps)
        self.model = model


CAR_PAINTS = [(150, 152, 160), (72, 74, 82), (24, 24, 28), (200, 200, 205), (34, 46, 90),
              (114, 28, 34), (36, 74, 54), (150, 138, 112), (46, 86, 152), (96, 60, 110)]
VEHICLE_TYPES = [
    VehicleType("sedan", 48, 24, 0.42, CAR_PAINTS, (165, 225), (95, 140), (1.1, 1.7), 1.0,
                sedan_model(48, 24)),
    VehicleType("hatchback", 40, 23, 0.2, CAR_PAINTS, (160, 215), (95, 135), (1.0, 1.6), 0.85,
                hatchback_model(40, 23)),
    VehicleType("taxi", 48, 24, 0.13, [(232, 176, 24)], (205, 245), (130, 165), (0.8, 1.2), 1.0,
                sedan_model(48, 24, taxi=True)),
    VehicleType("van", 54, 26, 0.15, [(205, 205, 210), (150, 152, 160), (40, 60, 104)], (150, 200),
                (80, 110), (1.3, 1.9), 1.5, van_model(54, 26)),
    VehicleType("truck", 66, 28, 0.1, [(205, 205, 210), (168, 42, 38), (42, 72, 132)], (130, 175),
                (60, 85), (1.5, 2.2), 2.6, truck_model(66, 28)),
]


# ----------------------------------------------------------------------------
# The cars: how they drive
# ----------------------------------------------------------------------------

class TrafficCar:
    """One car in the traffic, and its driver. Every driver is a little different."""

    def __init__(self, kind, rng, pieces, s):
        self.kind = kind
        self.length, self.width = kind.length, kind.width
        self.color = rng.choice(kind.colors)
        self.cruise = rng.uniform(*kind.speed)        # the speed they like to drive at
        self.max_accel = rng.uniform(*kind.accel)     # how quickly they pull away
        self.headway = rng.uniform(*kind.headway)     # seconds of space they leave
        self.comfort_brake = rng.uniform(150, 220)    # how hard they like to brake
        self.min_gap = rng.uniform(16, 28)            # space left when stopped behind a car
        self.reaction = rng.uniform(0.35, 1.1)        # seconds to react when it's time to go
        # The hardest they'd brake to stop at a yellow light (taxi drivers are in a hurry).
        self.yellow_brake = rng.uniform(140, 190) if kind.name == "taxi" else rng.uniform(220, 320)
        self.turn_chance = rng.uniform(0.25, 0.6)     # how often they turn at a crossroads
        self.phase = rng.uniform(0, 10)
        self.pieces = pieces      # the route: the piece the car is on, then the next ones
        self.s = s                # how far along the current piece the car is
        self.speed = 0.0
        self.accel = 0.0
        self.wait = 0.0           # how long it has wanted to pull away (see `reaction`)
        self.stopped_time = 0.0   # how long it has been standing still
        self.waiting_for = None   # what it's slowing down for: "light", "car", "player"...
        self.decision = None      # at a yellow light: "go" or "stop"
        self.hazard = 0.0         # the hazard lights flash for this long after a bump
        self.shaken = 0.0         # after a bump the driver stays stopped for this long
        self.booked = None        # the crossroads it has started to go into
        self.place()

    def place(self):
        """Work out where the car is on the map, and which way it's facing."""
        self.x, self.y, self.hx, self.hy = self.pieces[0].pose(self.s)

    @property
    def braking(self):
        """True while the brake lights are on (also when standing still)."""
        return self.accel < -35 or self.speed < 3

    def blinker(self):
        """Which blinker is on: -1 = left, 1 = right, 0 = none. Drivers signal
        a little before a turn and keep signalling until they're round it."""
        piece = self.pieces[0]
        if piece.in_box:
            turn = piece.turn
        elif piece.length - self.s < 170:
            turn = self.pieces[1].turn
        else:
            return 0
        return 1 if turn == RIGHT else (-1 if turn == LEFT else 0)


def separation(ax, ay, afx, afy, a_len, a_wid, bx, by, bfx, bfy, b_len, b_wid):
    """Do two cars overlap? Each car is a rectangle: its middle, the way it
    faces, half its length and half its width. Returns the shortest push
    (nx, ny, depth) that moves car A out of car B, or None if they don't touch.

    This is the "separating axis" test: two rectangles overlap only if their
    shadows overlap along each of their four edge directions.
    """
    dx, dy = ax - bx, ay - by
    best = None
    for ux, uy in ((afx, afy), (-afy, afx), (bfx, bfy), (-bfy, bfx)):
        ra = a_len * abs(afx * ux + afy * uy) + a_wid * abs(-afy * ux + afx * uy)
        rb = b_len * abs(bfx * ux + bfy * uy) + b_wid * abs(-bfy * ux + bfx * uy)
        dist = dx * ux + dy * uy
        overlap = ra + rb - abs(dist)
        if overlap <= 0:
            return None
        if best is None or overlap < best[2]:
            sign = 1 if dist >= 0 else -1
            best = (ux * sign, uy * sign, overlap)
    return best


def lane_key(piece):
    """Which lane (or crossroads) a piece of road belongs to, to look up the cars on it."""
    return ("box", piece.node) if piece.in_box else ("lane", piece.node, piece.direction)


class Traffic:
    """All the other cars in the city, and the traffic lights."""

    def __init__(self, road_w, cell, cols, rows, avoid=(0, 0), count=TRAFFIC_CARS, seed=21):
        self.roads = RoadMap(road_w, cell, cols, rows)
        self.rng = random.Random(seed)
        self.lights = TrafficLights(self.roads.signalled, self.rng)
        self.signals = self.roads.signal_spots()
        self.cars = []
        self.where = {}           # the cars on each lane and in each crossroads
        self.booked = {}          # cars that have started to go into each crossroads
        self.time = 0.0
        self.rain = 0.0
        self.respawn_timer = 0.0
        self.bumps = 0            # how many times the player has bumped into a car
        self.images = None        # glow images, made the first time the traffic is drawn
        # A few cars start not far from the player, the rest anywhere in the city.
        ax, ay = avoid
        for i in range(count):
            low, high = (260, 1000) if i < count // 3 else (260, 99999)
            spot = self.random_spot(lambda x, y: low < math.hypot(x - ax, y - ay) < high)
            if spot:
                self.add_car(*spot)

    # ------------------------------------------------------------------
    # Adding cars and planning their routes
    # ------------------------------------------------------------------

    def random_spot(self, ok):
        """A random spot in a lane, with room for a car, where ok(x, y) is True.
        Returns (lane, distance along it), or None if none was found."""
        rng = self.rng
        for _ in range(40):
            node = rng.choice(self.roads.nodes)
            direction = rng.choice(self.roads.exits(node))
            lane = self.roads.lane(node, direction)
            s = rng.uniform(40, lane.length - STOP_GAP - 40)
            x, y, _, _ = lane.pose(s)
            if not ok(x, y):
                continue
            if any(abs(other.x - x) < 120 and abs(other.y - y) < 120 for other in self.cars):
                continue          # too close to another car
            return lane, s
        return None

    def add_car(self, lane, s):
        rng = self.rng
        kind = rng.choices(VEHICLE_TYPES, [t.chance for t in VEHICLE_TYPES])[0]
        car = TrafficCar(kind, rng, [lane], s)
        car.speed = car.cruise * 0.8
        self.extend_route(car)
        self.cars.append(car)
        self.where.setdefault(lane_key(lane), []).append(car)

    def move_car(self, car, lane, s):
        """Take a car off the road and put it somewhere else."""
        self.where[lane_key(car.pieces[0])].remove(car)
        self.unbook(car)
        car.pieces, car.s = [lane], s
        car.speed = car.cruise * 0.8
        car.decision, car.waiting_for = None, None
        car.stopped_time = car.wait = car.shaken = car.hazard = 0.0
        self.extend_route(car)
        car.place()
        self.where.setdefault(lane_key(lane), []).append(car)

    def extend_route(self, car):
        """Keep each car's route planned a few pieces ahead. At every
        crossroads the driver picks a way to go (but never back the way they came)."""
        rng = self.rng
        while len(car.pieces) < 4:
            last = car.pieces[-1]
            if last.in_box:
                car.pieces.append(self.roads.lane(last.node, last.exit_direction))
                continue
            node, d = last.node, last.direction
            options = [k for k in self.roads.exits(node) if k != (d + 2) % 4]
            if d in options and rng.random() > car.turn_chance:
                choice = d
            else:
                choice = rng.choice([k for k in options if k != d] or options)
            car.pieces.append(self.roads.crossing(node, d, choice))

    # ------------------------------------------------------------------
    # Moving the traffic
    # ------------------------------------------------------------------

    def update(self, dt, player=None, solids=None, camera=None, rain=0.0):
        """Move all the cars. Called every game update, after the player's car has moved."""
        if dt <= 0:
            return
        self.time += dt
        self.rain = rain
        self.lights.update(dt, self.waiting_cars(player))
        obstacles = self.obstacles(player)
        for car in self.cars:
            self.drive(car, dt, obstacles)
        if player is not None:
            self.bump_player(player, solids)
            self.respawn_timer += dt
            if self.respawn_timer > 0.5:
                self.respawn_timer = 0.0
                self.respawn_far_cars(player, camera)

    def waiting_cars(self, player):
        """What the traffic lights' sensors notice: for each crossroads, are
        cars (or the player) coming up to it on the east-west road, and on
        the north-south road?"""
        waiting = {}
        for key, cars in self.where.items():
            if key[0] != "lane":
                continue
            node, direction = key[1], key[2]
            for car in cars:
                if car.pieces[0].length - car.s < SENSOR_DISTANCE:
                    waiting.setdefault(node, [False, False])[direction % 2] = True
                    break
        if player is not None:
            roads = self.roads
            half = roads.half
            node = (min(roads.cols, max(0, round((player.x - half) / roads.cell))),
                    min(roads.rows, max(0, round((player.y - half) / roads.cell))))
            if node in self.lights.phase:
                cx, cy = roads.center(node)
                dx, dy = cx - player.x, cy - player.y
                fx, fy = player.direction()
                if abs(dy) < half and half < abs(dx) < half + SENSOR_DISTANCE and dx * fx > 0:
                    waiting.setdefault(node, [False, False])[0] = True
                elif abs(dx) < half and half < abs(dy) < half + SENSOR_DISTANCE and dy * fy > 0:
                    waiting.setdefault(node, [False, False])[1] = True
        return waiting

    def obstacles(self, player):
        """Everything a driver might have to stop for: every car, and the player's car.
        Each is (x, y, facing x, facing y, length, width, velocity x, velocity y, who)."""
        items = [(c.x, c.y, c.hx, c.hy, c.length, c.width, c.hx * c.speed, c.hy * c.speed, c)
                 for c in self.cars]
        if player is not None:
            fx, fy = player.direction()
            items.append((player.x, player.y, fx, fy, player.LENGTH, player.WIDTH,
                          player.vx, player.vy, "player"))
        return items

    def drive(self, car, dt, obstacles):
        """One driver decides how hard to speed up or brake, then drives on."""
        car.hazard = max(0.0, car.hazard - dt)
        if car.shaken > 0:              # just had a bump: stay stopped for a moment
            car.shaken -= dt
            accel = -EMERGENCY_BRAKE
            car.waiting_for = "bump"
        else:
            accel = self.choose_acceleration(car, obstacles)

        # A driver standing still takes a moment to react before pulling away
        # (keeping the brake on until then).
        if car.speed < 2:
            car.stopped_time += dt
            if accel > 0:
                car.wait += dt
                if car.wait < car.reaction:
                    accel, car.speed = 0.0, 0.0
            else:
                car.wait = 0.0
        else:
            car.stopped_time = car.wait = 0.0

        car.accel = accel
        car.speed = max(0.0, car.speed + accel * dt)
        car.s += car.speed * dt
        while car.s >= car.pieces[0].length:      # on to the next piece of road
            old = car.pieces.pop(0)
            car.s -= old.length
            self.where[lane_key(old)].remove(car)
            self.where.setdefault(lane_key(car.pieces[0]), []).append(car)
            car.decision = None
            if old.in_box:
                self.unbook(car)                  # it's out of the crossroads
            self.extend_route(car)
        car.place()

    def unbook(self, car):
        if car.booked is not None:
            self.booked[car.booked].remove(car)
            car.booked = None

    def choose_acceleration(self, car, obstacles):
        """The Intelligent Driver Model (see the top of this file): speed up
        towards the speed the driver likes, but slow down for turns, for
        whatever is in the way, and for red lights."""
        v = car.speed
        piece = car.pieces[0]
        # The speed the driver would like: a bit slower in the rain, and slow
        # enough to get round the next corner (braking gently before it).
        wanted = car.cruise * (1 - 0.18 * self.rain) * (1 + 0.04 * math.sin(self.time * 0.4 + car.phase))
        if piece.curved:
            wanted = min(wanted, piece.speed_limit)
        elif car.pieces[1].curved:
            room = piece.length - car.s
            wanted = min(wanted, math.sqrt(car.pieces[1].speed_limit ** 2 + 1.2 * car.comfort_brake * room))
        accel = car.max_accel * (1 - (v / wanted) ** 4)
        car.waiting_for = None

        look = 150 + v * 2.2          # how far ahead the driver is paying attention
        gap, other_speed, who = self.nearest_obstacle(car, obstacles, look)
        if gap is not None:
            a = self.follow(car, gap, other_speed, PLAYER_GAP if who == "player" else 0.0)
            if a < accel:
                accel, car.waiting_for = a, ("player" if who == "player" else "car")
        stop = self.stop_distance(car, look)
        if stop is not None:
            # Pull up right at the line (not a whole car-length gap before it).
            a = self.follow(car, stop + car.min_gap - 3, 0.0)
            if a < accel:
                accel, car.waiting_for = a, "light"
        return max(accel, -EMERGENCY_BRAKE)

    def follow(self, car, gap, other_speed, extra_gap=0.0):
        """How hard to speed up (+) or brake (-) with a gap of `gap` pixels to
        something ahead moving at `other_speed`."""
        v = car.speed
        closing = v - other_speed
        wanted_gap = car.min_gap + extra_gap + max(0.0, v * car.headway
                                       + v * closing / (2 * math.sqrt(car.max_accel * car.comfort_brake)))
        return car.max_accel * (1 - (v / car.cruise) ** 4 - (wanted_gap / max(gap, 0.5)) ** 2)

    def nearest_obstacle(self, car, obstacles, look):
        """The nearest car (or the player's car) in this car's way, looking
        along its route up to `look` pixels ahead. Returns (gap from this
        car's front to its back, its speed along the road, who), or
        (None, 0, None) if the road ahead is clear."""
        best = None
        half_len, half_wid = car.length / 2, car.width / 2
        reach = look + 70
        x, y = car.x, car.y
        for ox, oy, ohx, ohy, olen, owid, ovx, ovy, who in obstacles:
            if who is car or abs(ox - x) > reach or abs(oy - y) > reach:
                continue
            start = -car.s            # distance from this car to the start of each piece
            for piece in car.pieces:
                if start > look:
                    break
                along, across, hx, hy = piece.locate(ox, oy)
                # How much road the other car takes up, along and across this
                # piece (a car crossing in front takes up more road than one ahead).
                c = abs(ohx * hx + ohy * hy)
                sn = math.sqrt(max(0.0, 1 - c * c))
                ext_along = (olen * c + owid * sn) / 2
                ext_across = (olen * sn + owid * c) / 2
                if -ext_along <= along <= piece.length + ext_along and abs(across) < half_wid + ext_across + 3:
                    ahead = start + along
                    if ahead > 0:
                        gap = ahead - ext_along - half_len
                        if gap < look and (best is None or gap < best[0]):
                            best = (gap, ovx * hx + ovy * hy, who)
                    break
                start += piece.length
        return best or (None, 0.0, None)

    def stop_distance(self, car, look):
        """If the car has to stop at the next crossroads, the distance from its
        front to where it has to stop. Otherwise None.

        It stops at a red light, and at a yellow light if it can do that
        without braking too hard (each driver judges that differently). It
        also waits if the crossroads isn't clear (see crossroads_clear).
        """
        piece = car.pieces[0]
        if piece.in_box:
            return None               # already crossing: keep going
        front = car.s + car.length / 2
        to_line = piece.length - STOP_GAP - front
        if to_line > look:
            return None
        node, d = piece.node, piece.direction
        if to_line > -1:
            light = self.lights.state(node, d)
            if light == "green":
                car.decision = None
            elif car.decision != "go":
                need = car.speed * car.speed / (2 * max(to_line, 0.5))   # braking needed to stop
                limit = car.yellow_brake if light == "yellow" else EMERGENCY_BRAKE * 0.9
                if car.decision == "stop" or need <= limit:
                    car.decision = "stop"
                    self.unbook(car)
                    return max(to_line, 0.0)
                car.decision = "go"    # too late to stop safely: keep going
        if self.crossroads_clear(car, node, d, car.pieces[1]):
            if to_line < 20 and car.booked is None:
                # Going in: from now on, cars that would cross its path wait for it.
                self.booked.setdefault(node, []).append(car)
                car.booked = node
            return None
        if to_line > -1:
            return max(to_line, 0.0)
        to_box = piece.length - front
        return to_box if to_box > 0 else None

    def crossroads_clear(self, car, node, d, crossing):
        """Can this car drive into the crossroads now?

        Not while a car from a crossing road is in it (or has just started
        to go in: see `booked`). When turning left, it waits for oncoming
        cars to pass. And it doesn't go in if there's no room on the road on
        the other side (so it can't get stuck in the middle and block everyone).
        """
        if car.booked == node:
            return True
        for other in self.booked.get(node, []) + self.where.get(("box", node), []):
            path = other.pieces[0] if other.pieces[0].in_box else other.pieces[1]
            if path.direction == d:
                continue              # going the same way: just follow it
            if path.direction == (d + 2) % 4 and crossing.turn != LEFT and path.turn != LEFT:
                continue              # oncoming, and neither turns across the other
            return False
        opposite = (d + 2) % 4
        if crossing.turn == LEFT:
            for other in self.where.get(("lane", node, opposite), ()):
                if other.pieces[1].turn == LEFT:
                    continue          # also turning left: whoever gets there first goes first
                to_box = other.pieces[0].length - other.s - other.length / 2
                if other.speed > 15:
                    if to_box / other.speed < LEFT_TURN_WAIT:
                        return False
                elif to_box < 45 and self.lights.state(node, opposite) == "green":
                    return False      # it's at the line and about to go
        ex, ey = DIRECTIONS[crossing.exit_direction]
        for other in self.where.get(("lane", (node[0] + ex, node[1] + ey), crossing.exit_direction), ()):
            if other.s - other.length / 2 < car.length + car.min_gap:
                return False
        return True

    # ------------------------------------------------------------------
    # Bumps with the player's car
    # ------------------------------------------------------------------

    def bump_player(self, player, solids):
        """Basic crashes between the player's car and the traffic. The two
        cars are pushed apart and the player's car bounces off (a van or a
        truck pushes harder than a small car). The other driver stops for a
        moment and switches the hazard lights on."""
        fx, fy = player.direction()
        sx, sy = -fy, fx
        for car in self.cars:
            if abs(car.x - player.x) > 70 or abs(car.y - player.y) > 70:
                continue
            hit = separation(player.x, player.y, fx, fy, player.LENGTH / 2, player.WIDTH / 2,
                             car.x, car.y, car.hx, car.hy, car.length / 2, car.width / 2)
            if hit is None:
                continue
            nx, ny, depth = hit
            # Push the player's car out (the other car stays in its lane). If
            # a wall is in the way, slide it along the wall instead.
            for px, py in ((nx, ny), (nx, 0.0), (0.0, ny)):
                new_x, new_y = player.x + px * depth, player.y + py * depth
                if (px or py) and (solids is None or not player.collides(new_x, new_y, player.angle, solids)):
                    player.x, player.y = new_x, new_y
                    break
            # How fast the two cars were moving into each other.
            closing = (player.vx - car.hx * car.speed) * nx + (player.vy - car.hy * car.speed) * ny
            if closing >= 0:
                continue
            share = car.kind.weight / (1 + car.kind.weight)
            kick = -1.35 * closing * share
            player.vx += nx * kick
            player.vy += ny * kick
            impact = -closing
            if impact > 25:
                jolt = min(impact, 400) * 0.12        # the bump jolts the car's body on its springs
                player.pitch_speed -= jolt * (nx * fx + ny * fy)
                player.roll_speed -= jolt * (nx * sx + ny * sy)
                car.speed *= 0.2
                car.shaken = 1.5 + min(2.0, impact / 150)
                car.hazard = 7.0
                self.bumps += 1

    # ------------------------------------------------------------------
    # Keeping the traffic near the player
    # ------------------------------------------------------------------

    def in_view(self, x, y, camera, margin=80):
        """Could the camera see this spot?"""
        if camera is None:
            return False
        dx, dy = x - camera.x, y - camera.y
        depth = dx * camera.fx + dy * camera.fy
        side = dx * camera.rx + dy * camera.ry
        return depth > -margin and abs(side) < depth * 1.05 + margin

    def respawn_far_cars(self, player, camera):
        """A car that has driven far away from the player (or got stuck
        somewhere out of sight) is moved to a road nearer the player, where
        the camera can't see it appear. One car at a time."""
        for car in self.cars:
            far = math.hypot(car.x - player.x, car.y - player.y) > 1500
            stuck = car.stopped_time > 25 and car.waiting_for != "light"
            if (far or stuck) and not self.in_view(car.x, car.y, camera):
                spot = self.random_spot(
                    lambda x, y: 450 < math.hypot(x - player.x, y - player.y) < 1300
                    and not self.in_view(x, y, camera, 150))
                if spot:
                    self.move_car(car, *spot)
                return

    # ------------------------------------------------------------------
    # Drawing (called by the renderer in renderer3d.py)
    # ------------------------------------------------------------------

    def make_images(self):
        """Soft glows for the lights, made once."""
        self.images = {
            "head": glow_levels(32, (235, 228, 200)),                  # glare of headlights
            "beam": glow_levels(64, shade(HEADLIGHT_LIGHT, 0.62)),     # their light on the road
            "head streak": glow_levels(32, shade(HEADLIGHT_LIGHT, 0.7)),
            "amber": glow_levels(24, (255, 150, 30)),
            "sign": glow_levels(24, (190, 160, 80)),
        }
        for name, (_, color, _) in SIGNAL_LAMPS.items():
            self.images[name] = glow_levels(32, color)
            self.images[name + " haze"] = glow_levels(64, shade(color, 0.22))
            self.images[name + " streak"] = glow_levels(32, shade(color, 0.75))

    def light_road(self, renderer, light_map):
        """The other cars' headlights light up the road in front of them, and
        their tail lights cast a little red light behind them."""
        if self.images is None:
            self.make_images()
        cam = renderer.camera
        for car in self.cars:
            dx, dy = abs(car.x - cam.x), abs(car.y - cam.y)
            if dx > 1100 or dy > 1100:
                continue
            fx, fy = car.hx, car.hy
            half = car.length / 2
            renderer.ground_beam(light_map, self.images["beam"], car.x + fx * half, car.y + fy * half,
                                 fx, fy, 170, 90)
            if dx < 700 and dy < 700:
                level = 2 if car.braking else 0
                renderer.ground_glow(light_map, [renderer.red_pools[level]],
                                     car.x - fx * (half + 14), car.y - fy * (half + 14), 26 + 8 * car.braking)

    def reflect(self, renderer, layer, stretch):
        """Lights in the wet road: other cars' headlights and tail lights, and
        the traffic lights (long red, yellow and green streaks)."""
        cam = renderer.camera
        s = LIGHT_MAP_SCALE
        slope = renderer.view_slope
        for car in self.cars:
            side, depth, _ = cam.to_camera(car.x, car.y)
            if depth < 40 or depth > REFLECTION_DISTANCE or abs(side) > depth * slope + 60:
                continue
            toward = (cam.x - car.x) * car.hx + (cam.y - car.y) * car.hy   # + = the car faces the camera
            hl, hw = car.length / 2, car.width / 2
            if toward > 0:
                a, height, levels = hl, 9.0, self.images["head streak"]
            else:
                a, height = -hl, 10.0
                levels = [renderer.red_glows[3 if car.braking else 1]]
            for off in (-hw + 3.5, hw - 3.5):
                lx = car.x + car.hx * a - car.hy * off
                ly = car.y + car.hy * a + car.hx * off
                side, depth, _ = cam.to_camera(lx, ly)
                if depth < 40:
                    continue
                x, _ = renderer.project(side, depth, 0)
                mirror_y = HORIZON_Y + FOCAL * (CAMERA_HEIGHT + height) / depth
                length = FOCAL * 18 * stretch / depth
                renderer.add_glow(layer, levels, depth, (x / s, (mirror_y + length * 0.2 - HORIZON_Y) / s),
                                  FOCAL * 7 / depth / s, length / s)
        for hx, hy, node, direction in self.signals:
            side, depth, _ = cam.to_camera(hx, hy)
            if depth < 60 or depth > REFLECTION_DISTANCE or abs(side) > depth * slope + 40:
                continue
            dx, dy = DIRECTIONS[direction]
            toward = -((cam.x - hx) * dx + (cam.y - hy) * dy)
            if toward < SIGNAL_VIEW_ANGLE * math.hypot(cam.x - hx, cam.y - hy):
                continue          # we're looking at it from the side or the back
            state = self.lights.state(node, direction)
            height = SIGNAL_LAMPS[state][0]
            x, base_y = renderer.project(side, depth, 0)
            mirror_y = HORIZON_Y + FOCAL * (CAMERA_HEIGHT + height) / depth
            length = (mirror_y - base_y) * stretch
            renderer.add_glow(layer, self.images[state + " streak"], depth,
                              (x / s, (base_y + length * 0.55 - HORIZON_Y) / s),
                              max(3, FOCAL * 10 / depth) / s, length / s)

    def add_items(self, renderer, items, player):
        """Put the cars and the traffic lights into the renderer's list of
        things to draw (it draws them all from far to near)."""
        if self.images is None:
            self.make_images()
        self.renderer, self.player = renderer, player
        cam = renderer.camera
        slope = renderer.view_slope
        for car in self.cars:
            side, depth, _ = cam.to_camera(car.x, car.y)
            if -40 < depth < renderer.view_distance and abs(side) < depth * slope + 150:
                items.append((math.hypot(side, depth), self.draw_car, car))
        reach = min(renderer.lamp_distance, 1150)
        for spot in self.signals:
            x, y, _, direction = spot
            dx, dy = x - cam.x, y - cam.y
            depth = dx * cam.fx + dy * cam.fy
            if depth < NEAR * 2 or depth > reach or abs(dx * cam.rx + dy * cam.ry) > depth * slope + 60:
                continue
            # Far-away lights are only worth drawing if we can see them shining.
            hx, hy = DIRECTIONS[direction]
            if depth > 650 and dx * hx + dy * hy < SIGNAL_VIEW_ANGLE * depth:
                continue
            items.append((math.hypot(dx, dy), self.draw_signal, spot))

    def light_on(self, car):
        """How much light falls on a car: moonlight and streetlights (like the
        player's car), plus the player's headlights if it's in front of them."""
        r, g, b = self.renderer.light_on_car(car)
        player, level = self.player, self.renderer.lights.headlights
        if player is not None and level > 0.1:
            fx, fy = player.direction()
            dx, dy = car.x - player.x, car.y - player.y
            ahead = dx * fx + dy * fy
            if 20 < ahead < 420 and abs(dx * -fy + dy * fx) < ahead * 0.45 + 25:
                k = level * 1.2 * (1 - ahead / 420)
                r, g, b = r + 0.95 * k, g + 0.92 * k, b + 0.82 * k
        return min(r, 1.6), min(g, 1.6), min(b, 1.6)

    def draw_car(self, screen, car):
        """One of the other cars, made of boxes (like the player's car), with its lights."""
        rend = self.renderer
        cam = rend.camera
        fx, fy = car.hx, car.hy
        rx, ry = -fy, fx
        # Where the camera is, seen from the car (a = forwards, s = to the right).
        ox, oy = cam.x - car.x, cam.y - car.y
        cam_a, cam_s = ox * fx + oy * fy, ox * rx + oy * ry
        # Each point on the car (a, s, h) is turned into (side, depth, h) as seen by the camera.
        bx, by = -ox, -oy
        side0, depth0 = bx * cam.rx + by * cam.ry, bx * cam.fx + by * cam.fy
        a_side, a_depth = fx * cam.rx + fy * cam.ry, fx * cam.fx + fy * cam.fy
        s_side, s_depth = rx * cam.rx + ry * cam.ry, rx * cam.fx + ry * cam.fy
        haze = rend.fog(max(depth0, 0.0))
        fog_color = rend.fog_color
        hl, hw = car.length / 2, car.width / 2

        def to_camera(points):
            return [(side0 + a * a_side + s * s_side, depth0 + a * a_depth + s * s_depth, h) for a, s, h in points]

        if depth0 < 700:      # a dark shadow under the car
            points = rend.project_polygon(to_camera([(-hl - 3, -hw - 2, 0), (hl + 3, -hw - 2, 0),
                                                     (hl + 3, hw + 2, 0), (-hl - 3, hw + 2, 0)]))
            if points:
                pygame.draw.polygon(screen, (4, 4, 7), points)

        # Colors: the paint is lit by the moon, the streetlights and the
        # player's headlights; the lights glow by themselves.
        lr, lg, lb = self.light_on(car)
        blink_on = (self.time * 3 + car.phase) % 2 < 1
        blinker = car.blinker()
        colors = {}
        for key, c in PART_COLORS.items():
            colors[key] = (c[0] * lr, c[1] * lg, c[2] * lb)
        colors["body"] = (car.color[0] * lr, car.color[1] * lg, car.color[2] * lb)
        glowing = {
            "head": HEAD_COLOR,
            "tail": TAIL_BRAKING if car.braking else TAIL_DIM,
            "plate": (150, 150, 138),
            "sign": (255, 226, 140),
            "blink left": BLINK_ON if blink_on and (blinker < 0 or car.hazard > 0) else BLINK_OFF,
            "blink right": BLINK_ON if blink_on and (blinker > 0 or car.hazard > 0) else BLINK_OFF,
        }
        cache = {}
        far = depth0 > 450      # far away, the smallest details are left out
        # If the whole car is in front of the camera, nothing needs cutting off,
        # so the corners can be put on screen directly (quicker).
        in_front = depth0 > hl + hw + NEAR + 2
        center_x = rend.cx
        parts = car.kind.model
        if len(parts) > 1:      # the part further from the camera first
            parts = sorted(parts, key=lambda part: -abs(cam_a - part[0]))
        for _, faces in parts:
            for face in faces:
                if far and face.color in SMALL_PARTS:
                    continue
                na, ns, nh = face.normal
                a, s, h = face.points[0]
                if na * (cam_a - a) + ns * (cam_s - s) + nh * (CAMERA_HEIGHT - h) <= 0:
                    continue      # facing away from the camera
                if in_front:
                    points = []
                    for a, s, h in face.points:
                        k = FOCAL / (depth0 + a * a_depth + s * s_depth)
                        points.append((center_x + (side0 + a * a_side + s * s_side) * k,
                                       HORIZON_Y + (CAMERA_HEIGHT - h) * k))
                else:
                    points = rend.project_polygon(to_camera(face.points))
                    if not points:
                        continue
                key = (face.color, face.brightness)
                color = cache.get(key)
                if color is None:
                    if face.color in glowing:
                        color = lerp_color(glowing[face.color], fog_color, haze * 0.5)
                    else:
                        color = lerp_color(shade(colors[face.color], face.brightness), fog_color, haze)
                    cache[key] = color
                pygame.draw.polygon(screen, color, points)

        # Glows around the lights.
        def glow(levels, a, s, h, size_w, size_h):
            side, depth, _ = to_camera([(a, s, h)])[0]
            if depth > NEAR * 2:
                rend.add_glow(screen, levels, depth, rend.project(side, depth, h),
                              max(3, FOCAL * size_w / depth), max(3, FOCAL * size_h / depth))

        distance = math.hypot(cam_a, cam_s) or 1.0
        if cam_a > hl:          # facing the camera: headlight glare, brightest head-on
            facing = cam_a / distance
            size = 8 + 26 * facing ** 3
            for s in (-hw + 3.5, hw - 3.5):
                glow(self.images["head"], hl + 1, s, 9, size, size * 0.8)
        elif cam_a < -hl:       # from behind: tail lights
            size = 22 if car.braking else 13
            levels = [rend.red_glows[3 if car.braking else 1]]
            for s in (-hw + 3.2, hw - 3.2):
                glow(levels, -hl - 1, s, 10, size, size * 0.8)
        for side, on in ((-1, glowing["blink left"] is BLINK_ON), (1, glowing["blink right"] is BLINK_ON)):
            if on:      # (the blinkers are at the corners at the front, next to the tail lights at the back)
                if cam_a > 0:
                    glow(self.images["amber"], hl + 1, side * (hw - 1), 9, 14, 11)
                else:
                    glow(self.images["amber"], -hl - 1, side * (hw - 6.5), 10, 14, 11)
        if car.kind.name == "taxi":
            glow(self.images["sign"], 0, 0, 25, 16, 9)

    def draw_signal(self, screen, spot):
        """A traffic light: a pole on the corner with the box of lights on top."""
        rend = self.renderer
        cam = rend.camera
        hx, hy, node, direction = spot
        side, depth, _ = cam.to_camera(hx, hy)
        if depth < NEAR * 2:
            return
        dx, dy = DIRECTIONS[direction]       # the lights face back towards the cars (-dx, -dy)
        rx, ry = -dy, dx
        toward = -((cam.x - hx) * dx + (cam.y - hy) * dy)   # + = we can see the lights
        far = depth > 650
        if far and toward <= 0:
            return                # the back of a far-away light: too small and dark to see
        haze = rend.fog(depth)
        post = lerp_color(LAMP_POST_COLOR, rend.fog_color, haze)
        pygame.draw.line(screen, post, rend.project(side, depth, 0), rend.project(side, depth, HEAD_BOTTOM),
                         max(1, int(FOCAL * 2.4 / depth)))

        box = lerp_color((20, 20, 23), rend.fog_color, haze)
        if depth > 350:
            # Further away, the box is just a small dark rectangle.
            x, top = rend.project(side, depth, HEAD_TOP)
            width = FOCAL * 8 / depth
            pygame.draw.rect(screen, box, (x - width / 2, top, width, FOCAL * (HEAD_TOP - HEAD_BOTTOM) / depth))
        else:
            # The box: the side facing the camera, and its front or back.
            end = -3 if toward > 0 else 3                                      # its front or its back
            across = 4 if (cam.x - hx) * rx + (cam.y - hy) * ry > 0 else -4    # the side we can see
            for (a0, b0), (a1, b1) in (((end, -4), (end, 4)), ((-3, across), (3, across))):
                p = cam.to_camera(hx + dx * a0 + rx * b0, hy + dy * a0 + ry * b0)
                q = cam.to_camera(hx + dx * a1 + rx * b1, hy + dy * a1 + ry * b1)
                points = rend.project_polygon([(p[0], p[1], HEAD_BOTTOM), (q[0], q[1], HEAD_BOTTOM),
                                               (q[0], q[1], HEAD_TOP), (p[0], p[1], HEAD_TOP)])
                if points:
                    pygame.draw.polygon(screen, box, points)
        if toward <= 0:
            return
        # The three lights: only the one that's on is bright. Each light has a
        # little hood over it, so from the side you can't see which one is on.
        state = self.lights.state(node, direction)
        facing = toward / (math.hypot(cam.x - hx, cam.y - hy) or 1.0)
        side, depth, _ = cam.to_camera(hx - dx * 3.2, hy - dy * 3.2)
        radius = max(1, int(FOCAL * 2.6 / depth))
        for name, (height, lit, unlit) in SIGNAL_LAMPS.items():
            on = name == state and facing > SIGNAL_VIEW_ANGLE
            if far and not on:
                continue          # lights that are off are too small to see from far away
            center = rend.project(side, depth, height)
            pygame.draw.circle(screen, lerp_color(lit if on else unlit, rend.fog_color, haze * 0.5), center, radius)
            if on:
                size = min(70.0, FOCAL * 30 * (facing - SIGNAL_VIEW_ANGLE) / (1 - SIGNAL_VIEW_ANGLE) / depth)
                rend.add_glow(screen, self.images[name], depth, center, size, size)
                if self.rain > 0.25 and depth < 800:      # rain in the air makes a hazy halo
                    rend.add_glow(screen, self.images[name + " haze"], depth, center, size * 2.5, size * 2.5)
