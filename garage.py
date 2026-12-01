"""
The garage for Night Deliveries
===============================
Midnight Motors is a garage on the ground floor of a building in the city.
Stop in the glowing blue box on the road in front of it to go inside, and
spend the money you've earned from deliveries on upgrades for your car.

  * UPGRADES       - the four kinds of upgrade (engine, acceleration,
                     handling, brakes): their prices and what they change
  * apply_upgrades - changes the car's physics settings to match
  * Performance    - measures what an upgrade really does, by test-driving
                     a copy of the car on an empty road
  * Garage         - where the garage is, going in and out, buying, the
                     garage menu, and the garage itself in the 3D view (a
                     lit doorway with a car up on a lift, and a neon sign)

How upgrades work
-----------------
The car's driving physics (Car in main.py) is controlled by a handful of
settings, like ENGINE (how hard the engine pushes) or BRAKING (how hard the
brakes slow the car down). Every upgrade level adds a little to some of
them, so the upgraded car really drives differently: the same physics, just
with a stronger engine, grippier tyres or bigger brakes.
"""

import math
from collections import namedtuple

import pygame

from renderer3d import (CAMERA_HEIGHT, FOCAL, HORIZON_Y, LIGHT_MAP_SCALE, NEAR, REFLECTION_DISTANCE,
                        glow_levels, lerp_color, reflection_columns, shade)

# ----------------------------------------------------------------------------
# The upgrades
# ----------------------------------------------------------------------------

class Upgrade:
    def __init__(self, key, name, description, prices, changes):
        self.key = key
        self.name = name
        self.description = description
        self.prices = prices        # the price of each level, in order
        self.changes = changes      # car setting -> how much each level adds to it

    @property
    def max_level(self):
        return len(self.prices)


UPGRADES = [
    Upgrade("engine", "Engine", "Tuned engine: more power at high speed",
            [60, 130, 220], {"ENGINE_FADE": 45, "MAX_SPEED": 30}),
    Upgrade("accel", "Acceleration", "Turbo and lighter parts: quicker off the line",
            [50, 110, 190], {"ENGINE": 40}),
    Upgrade("handling", "Handling", "Sports tyres and suspension: more grip, sharper steering",
            [50, 110, 190], {"GRIP": 65, "CORNERING_STIFFNESS": 700, "STEER_FADE": 12}),
    Upgrade("brakes", "Brakes", "Bigger discs and pads: stop in a shorter distance",
            [40, 90, 160], {"BRAKING": 50}),
]


def apply_upgrades(car, levels):
    """Set the car's physics settings for the upgrades it has.

    Each setting is its normal value (from the Car class) plus a bit more for
    every level bought. The values are stored on this one car, so the Car
    class itself (and its normal values) never changes.
    """
    normal = type(car)
    for upgrade in UPGRADES:
        level = levels.get(upgrade.key, 0)
        for setting, per_level in upgrade.changes.items():
            setattr(car, setting, getattr(normal, setting) + per_level * level)


# ----------------------------------------------------------------------------
# Measuring what the upgrades do
# ----------------------------------------------------------------------------

def kmh(speed):
    return speed / 4           # the speedometer shows pixels per second / 4


def metres(distance):
    return distance / 10       # the compass shows pixels / 10


class Performance:
    """Measures how the car performs with some upgrades, by test-driving a
    copy of it with the real physics on an endless empty road. Results are
    remembered, so each one is only measured once."""

    def __init__(self, car_class):
        class TestCar(car_class):
            def collides(self, x, y, angle, solids):
                return False          # nothing to hit on the test road
        self.test_car = TestCar
        self.results = {}

    def car(self, levels):
        car = self.test_car(0.0, 0.0, 0.0)
        apply_upgrades(car, levels)
        return car

    def speed_test(self, engine, accel):
        """(top speed in km/h, seconds from 0 to 80 km/h) with the pedal flat to the floor."""
        key = ("speed", engine, accel)
        if key not in self.results:
            car = self.car({"engine": engine, "accel": accel})
            time, to_80 = 0.0, None
            for _ in range(16 * 60):
                car.update(1 / 60, 1, 0, [])
                time += 1 / 60
                if to_80 is None and kmh(car.speed) >= 80:
                    to_80 = time
            self.results[key] = (kmh(car.speed), to_80)
        return self.results[key]

    def stopping_distance(self, brakes):
        """Metres needed to stop from 100 km/h with the brake pedal pressed hard."""
        key = ("brakes", brakes)
        if key not in self.results:
            car = self.car({"brakes": brakes})
            car.vx, car.gas = 400.0, 1.0        # cruising at 100 km/h
            for _ in range(10 * 60):
                car.update(1 / 60, -1, 0, [])
                if car.speed <= 0.5:
                    break
            self.results[key] = metres(car.x)
        return self.results[key]

    def grip(self, handling):
        """How much the tyres grip, compared to the car with no upgrades (in %)."""
        car = self.car({"handling": handling})
        return 100 * car.GRIP / type(car).GRIP

    def effect(self, upgrade, levels, level):
        """(what's measured, its value with the upgrade at `level`, unit text)."""
        if upgrade.key == "engine":
            return "Top speed", self.speed_test(level, levels["accel"])[0], "{:.0f} km/h"
        if upgrade.key == "accel":
            return "0-80 km/h", self.speed_test(levels["engine"], level)[1], "{:.1f} s"
        if upgrade.key == "handling":
            return "Tyre grip", self.grip(level), "{:.0f}%"
        return "Stopping from 100 km/h", self.stopping_distance(level), "{:.1f} m"


# ----------------------------------------------------------------------------
# The garage
# ----------------------------------------------------------------------------

# Where the garage is. door_x, door_y: the middle of the garage door, at the
# foot of the building's wall. facing: the way the door faces (towards the
# road). bay: the rectangle on the road where you stop to go in.
# building: the rectangle of the building the garage is in.
GarageSpot = namedtuple("GarageSpot", "door_x door_y facing bay building")

ENTER_SPEED = 45               # you have to (almost) stop in the bay to go in: about 11 km/h
DOOR_WIDTH = 74                # the garage door, in pixels
UPRIGHT_LOW, UPRIGHT_HIGH = 40, 112   # the upright sign by the door (heights)
NEON = (70, 225, 255)          # the neon sign and the bay markings
NEON_PINK = (255, 80, 200)
DOOR_LIGHT = (225, 226, 208)   # bright workshop light inside the door
MONEY_GREEN = (120, 230, 140)
WARNING_RED = (255, 110, 100)
TEXT = (225, 225, 235)
DIM_TEXT = (150, 152, 170)

BUY_KEYS = (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE)
LEAVE_KEYS = (pygame.K_ESCAPE, pygame.K_BACKSPACE, pygame.K_g)
ROW_KEYS = {pygame.K_1: 0, pygame.K_2: 1, pygame.K_3: 2, pygame.K_4: 3,
            pygame.K_KP1: 0, pygame.K_KP2: 1, pygame.K_KP3: 2, pygame.K_KP4: 3}


class Garage:
    def __init__(self, spot, car_class):
        self.spot = spot
        self.levels = {upgrade.key: 0 for upgrade in UPGRADES}   # what the player has bought
        self.performance = Performance(car_class)
        self.open = False          # True while the garage menu is showing
        self.ready = True          # False after leaving, until the car has driven out of the bay
        self.selected = 0          # the upgrade picked in the menu
        self.message = ("", TEXT)
        self.message_time = 0.0
        self.flash = [0.0] * len(UPGRADES)   # a row lights up for a moment when it's bought
        self.time = 0.0
        self.spent = 0
        self.background = None     # the street, frozen and darkened, behind the menu
        self.row_rects, self.leave_rect = [], None
        self.images = None         # neon glows and fonts, made the first time they're needed

    # ------------------------------------------------------------------
    # Going in and out
    # ------------------------------------------------------------------

    def check_enter(self, car):
        """Open the garage when the car (nearly) stops in the bay in front of it.
        After leaving, you have to drive out of the bay before it opens again."""
        if not self.spot.bay.collidepoint(car.x, car.y):
            self.ready = True
        elif self.ready and abs(car.speed) < ENTER_SPEED:
            self.enter(car)

    def enter(self, car):
        car.vx = car.vy = 0.0           # parked
        car.gas = car.brake = 0.0
        self.open = True
        self.background = None
        self.say("Welcome to Midnight Motors! What can we do for your car?", NEON)

    def leave(self):
        self.open = False
        self.ready = False
        self.background = None

    def update(self, dt):
        """Animations while the menu is open (the rest of the game is paused)."""
        self.time += dt
        self.message_time = max(0.0, self.message_time - dt)
        self.flash = [max(0.0, f - dt * 1.5) for f in self.flash]

    def say(self, text, color=TEXT):
        self.message = (text, color)
        self.message_time = 4.0

    # ------------------------------------------------------------------
    # Buying
    # ------------------------------------------------------------------

    def price(self, upgrade):
        """The price of the next level, or None if it's fully upgraded."""
        level = self.levels[upgrade.key]
        return upgrade.prices[level] if level < upgrade.max_level else None

    def buy(self, index, money, car):
        """Buy the next level of an upgrade, if there's enough money.
        Returns the money left."""
        upgrade = UPGRADES[index]
        level = self.levels[upgrade.key]
        price = self.price(upgrade)
        if price is None:
            self.say(f"{upgrade.name} is already fully upgraded.", DIM_TEXT)
            return money
        if money < price:
            self.say(f"Not enough money: {upgrade.name} level {level + 1} costs ${price}, "
                     f"you need ${price - money} more.", WARNING_RED)
            return money
        self.levels[upgrade.key] = level + 1
        apply_upgrades(car, self.levels)          # the car really drives differently now
        self.spent += price
        self.flash[index] = 1.0
        self.say(f"{upgrade.name} upgraded to level {level + 1}!  Paid ${price}.", MONEY_GREEN)
        return money - price

    def handle_key(self, key, money, car):
        """Keys while the garage menu is open. Returns the money left."""
        if key in (pygame.K_UP, pygame.K_w):
            self.selected = (self.selected - 1) % len(UPGRADES)
        elif key in (pygame.K_DOWN, pygame.K_s):
            self.selected = (self.selected + 1) % len(UPGRADES)
        elif key in ROW_KEYS:
            self.selected = ROW_KEYS[key]
        elif key in BUY_KEYS:
            money = self.buy(self.selected, money, car)
        elif key in LEAVE_KEYS:
            self.leave()
        return money

    def handle_mouse(self, event, money, car):
        """Point at an upgrade to pick it, click it to buy it. Returns the money left."""
        if event.type not in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
            return money
        for index, rect in enumerate(self.row_rects):
            if rect.collidepoint(event.pos):
                self.selected = index
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    money = self.buy(index, money, car)
        if (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.leave_rect
                and self.leave_rect.collidepoint(event.pos)):
            self.leave()
        return money

    def upgrades_owned(self):
        return sum(self.levels.values())

    # ------------------------------------------------------------------
    # The garage in the 3D view (called by the renderer in renderer3d.py)
    # ------------------------------------------------------------------

    def decorate(self, renderer):
        """Turn the ground floor of the building into the garage: a wide, lit
        doorway with a car up on a lift inside, and a dark panel above it for
        the neon sign. These are added to the wall's windows, so the renderer
        draws them (and their reflections in the wet road) like any window."""
        spot = self.spot
        building = next(b for b in renderer.buildings if b.rect == spot.building)
        wall = next(w for w in building.walls if (w.nx, w.ny) == spot.facing)
        wx, wy = wall.bx - wall.ax, wall.by - wall.ay
        length = math.hypot(wx, wy)
        middle = ((spot.door_x - wall.ax) * wx + (spot.door_y - wall.ay) * wy) / length ** 2
        u0, u1 = middle - DOOR_WIDTH / 2 / length, middle + DOOR_WIDTH / 2 / length
        # Take away the windows that would be in the way.
        wall.windows = [w for w in wall.windows if w[2] >= 60 or w[1] < u0 - 0.1 or w[0] > u1 + 0.1]
        width = u1 - u0

        def part(a, b, low, high, color):     # a, b: from 0 (one side of the door) to 1 (the other)
            return (u0 + width * a, u0 + width * b, low, high, color, None)

        wall.windows += [
            part(0, 1, 0, 30, DOOR_LIGHT),                 # the open door: a brightly lit workshop
            part(0.15, 0.2, 0, 21, (52, 54, 62)),          # the two posts of a car lift
            part(0.8, 0.85, 0, 21, (52, 54, 62)),
            part(0.13, 0.87, 9, 11, (74, 76, 84)),         # the lift's arms
            part(0.22, 0.78, 11, 17, (40, 110, 150)),      # a blue car up on the lift...
            part(0.34, 0.64, 17, 22, (24, 50, 70)),        # ...and its cabin
            part(-0.04, 1.04, 30, 33, (46, 48, 56)),       # the rolled-up door
            part(-0.12, 1.12, 36, 51, (14, 14, 22)),       # the panel behind the neon sign
        ]
        wall.reflections = reflection_columns(wall.windows)
        # Light from the doorway spills out onto the sidewalk.
        fx, fy = spot.facing
        renderer.shop_lights.append((spot.door_x + fx * 26, spot.door_y + fy * 26, (200, 210, 230)))
        self.sign = (wall, u0 - width * 0.1, u1 + width * 0.1)
        u = u0 - width * 0.2
        self.upright = (wall.ax + wx * u, wall.ay + wy * u)

    def make_images(self, renderer):
        """The neon sign's writing (bright letters with a soft glow round
        them), at three strengths for near, middle and far away."""
        font = pygame.font.SysFont("consolas,couriernew,arial", 48, bold=True)
        text = on_black(font, "G A R A G E", NEON)
        w, h = text.get_size()
        sign = pygame.Surface((w + 28, h + 18))
        sign.fill((0, 0, 0))
        glow = pygame.transform.smoothscale(pygame.transform.smoothscale(text, (w // 7, h // 7)), (w, h))
        sign.blit(glow, (14, 9), special_flags=pygame.BLEND_RGB_ADD)
        for _ in range(2):
            sign.blit(text, (14, 9), special_flags=pygame.BLEND_RGB_ADD)

        # The upright sign that sticks out from the wall: the letters one above the other.
        letters = [on_black(font, letter, NEON) for letter in "GARAGE"]
        cell_w, cell_h = max(l.get_width() for l in letters), int(letters[0].get_height() * 0.82)
        upright = pygame.Surface((cell_w + 24, cell_h * 6 + 24))
        upright.fill((0, 0, 0))
        for i, letter in enumerate(letters):
            upright.blit(letter, letter.get_rect(center=(12 + cell_w // 2, 12 + cell_h * i + cell_h // 2)),
                         special_flags=pygame.BLEND_RGB_ADD)
        w, h = upright.get_size()
        glow = pygame.transform.smoothscale(pygame.transform.smoothscale(upright, (w // 7, h // 7)), (w, h))
        upright.blit(glow, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

        def strengths(image):
            levels = []
            for strength in (1.0, 0.6, 0.3):
                copy = image.copy()
                k = int(255 * strength)
                copy.fill((k, k, k), special_flags=pygame.BLEND_RGB_MULT)
                levels.append(copy)
            return levels

        self.images = {
            "sign": strengths(sign),
            "upright": strengths(upright),
            "halo": glow_levels(64, shade(NEON, 0.35)),
            "streak": glow_levels(32, shade(NEON, 0.6)),
            "bay": renderer.colored_pool(NEON),
        }

    def neon_brightness(self, time):
        """Old neon tubes flicker now and then."""
        wave = math.sin(time * 11.0) + math.sin(time * 7.3 + 1.0) + math.sin(time * 2.9 + 2.0)
        return 0.35 if wave > 2.5 else 1.0

    def facing_camera(self, cam):
        fx, fy = self.spot.facing
        return (cam.x - self.spot.door_x) * fx + (cam.y - self.spot.door_y) * fy > 0

    def light_road(self, renderer, light_map):
        """A soft blue glow on the road around the bay."""
        if self.images is None:
            self.make_images(renderer)
        bay = self.spot.bay
        renderer.ground_glow(light_map, self.images["bay"], bay.centerx, bay.centery, 70)

    def reflect(self, renderer, layer, stretch):
        """The neon sign reflected in the wet road: a long blue streak."""
        cam = renderer.camera
        if not self.facing_camera(cam):
            return
        side, depth, _ = cam.to_camera(self.spot.door_x, self.spot.door_y)
        if depth < 60 or depth > REFLECTION_DISTANCE or abs(side) > depth * renderer.view_slope + 80:
            return
        s = LIGHT_MAP_SCALE
        x, base_y = renderer.project(side, depth, 0)
        mirror_y = HORIZON_Y + FOCAL * (CAMERA_HEIGHT + 44) / depth
        length = (mirror_y - base_y) * stretch
        width = FOCAL * DOOR_WIDTH / depth
        renderer.add_glow(layer, self.images["streak"], depth, (x / s, (base_y + length * 0.55 - HORIZON_Y) / s),
                          width / s, length * self.neon_brightness(renderer.time) / s)
        # ...and the upright sign: a tall, thin streak.
        fx, fy = self.spot.facing
        ux, uy = self.upright
        side, depth, _ = cam.to_camera(ux + fx * 11, uy + fy * 11)
        if depth > 60:
            x, base_y = renderer.project(side, depth, 0)
            mirror_y = HORIZON_Y + FOCAL * (CAMERA_HEIGHT + UPRIGHT_LOW + 30) / depth
            length = (mirror_y - base_y) * stretch
            renderer.add_glow(layer, self.images["streak"], depth,
                              (x / s, (base_y + length * 0.55 - HORIZON_Y) / s),
                              max(2.0, FOCAL * 14 / depth / s), length * 0.8 / s)

    def draw_road_marks(self, screen, renderer):
        """The bay on the road: a glowing blue box where you stop to go in."""
        bay = self.spot.bay
        cam = renderer.camera
        side, depth, _ = cam.to_camera(*bay.center)
        if depth > 1300 or depth < -bay.width or abs(side) > depth * renderer.view_slope + 150:
            return
        pulse = 0.75 + 0.25 * math.sin(renderer.time * 3)
        color = lerp_color(shade(NEON, pulse), renderer.fog_color, renderer.fog(max(depth, 0)) * 0.5)
        for inset, line_width in ((0, 3), (8, 1)):
            r = bay.inflate(-2 * inset, -2 * inset)
            points = renderer.project_polygon([cam.to_camera(x, y) for x, y in
                                               (r.topleft, r.topright, r.bottomright, r.bottomleft)])
            if points:
                pygame.draw.polygon(screen, color, points, line_width)

    def add_items(self, renderer, items, car):
        """Put the neon signs and the bay's name tag into the renderer's list
        of things to draw, far to near. They all go on the building, so they
        must be drawn after it: the renderer sorts a building by the distance
        to its nearest corner, plus 30."""
        cam = renderer.camera
        r = self.spot.building
        building = math.hypot(min(max(cam.x, r.left), r.right) - cam.x,
                              min(max(cam.y, r.top), r.bottom) - cam.y) + 30
        if self.facing_camera(cam):
            side, depth, _ = cam.to_camera(self.spot.door_x, self.spot.door_y)
            if NEAR * 2 < depth < renderer.lamp_distance and abs(side) < depth * renderer.view_slope + 200:
                items.append((building - 0.5, self.draw_sign, renderer))
        side, depth, _ = cam.to_camera(*self.upright)
        upright = min(math.hypot(side, depth), building - 0.4)
        if NEAR * 2 < depth < renderer.lamp_distance and abs(side) < depth * renderer.view_slope + 100:
            items.append((upright, self.draw_upright, renderer))
        # The name tag is drawn last, on top of everything, so it can always be read.
        bay = self.spot.bay
        side, depth, _ = cam.to_camera(*bay.center)
        if 40 < depth < 700 and abs(side) < depth * renderer.view_slope + 60:
            items.append((-2.0, self.draw_label, renderer))

    def draw_upright(self, screen, renderer):
        """The upright neon sign sticking out from the wall next to the door,
        with the letters one above the other. It faces along the street, so
        you can read it as you drive towards the garage from either way."""
        cam = renderer.camera
        fx, fy = self.spot.facing
        ux, uy = self.upright
        inner = cam.to_camera(ux + fx * 3, uy + fy * 3)
        outer = cam.to_camera(ux + fx * 19, uy + fy * 19)
        if inner[1] < NEAR * 2 or outer[1] < NEAR * 2:
            return
        corners = [(inner[0], inner[1], UPRIGHT_LOW), (outer[0], outer[1], UPRIGHT_LOW),
                   (outer[0], outer[1], UPRIGHT_HIGH), (inner[0], inner[1], UPRIGHT_HIGH)]
        points = renderer.project_polygon(corners)
        if not points:
            return
        depth = (inner[1] + outer[1]) / 2
        haze = renderer.fog(depth)
        pygame.draw.polygon(screen, lerp_color((14, 14, 22), renderer.fog_color, haze), points)
        # A bracket holding it to the wall.
        top = renderer.project_segment((inner[0], inner[1], UPRIGHT_HIGH + 4),
                                       (outer[0], outer[1], UPRIGHT_HIGH + 4))
        if top:
            pygame.draw.line(screen, lerp_color((60, 62, 70), renderer.fog_color, haze), top[0], top[1], 2)
        left, right = min(p[0] for p in points), max(p[0] for p in points)
        top_y = (points[2][1] + points[3][1]) / 2
        bottom_y = (points[0][1] + points[1][1]) / 2
        width, height = int(right - left), int(bottom_y - top_y)
        if width < 2 or height < 4:
            return
        levels = self.images["upright"]
        image = levels[min(len(levels) - 1, int(haze * len(levels)))]
        # The letters keep their shape: the sign gets thinner when seen from the side.
        image = pygame.transform.scale(image, (max(width, int(height * 0.24)), height))
        flicker = self.neon_brightness(renderer.time + 1.7)
        if flicker < 1:
            image.fill((90, 90, 90), special_flags=pygame.BLEND_RGB_MULT)
        screen.blit(image, image.get_rect(center=((left + right) / 2, (top_y + bottom_y) / 2)),
                    special_flags=pygame.BLEND_RGB_ADD)
        renderer.add_glow(screen, self.images["halo"], depth, ((left + right) / 2, (top_y + bottom_y) / 2),
                          height * 0.6 * flicker, height * 1.3 * flicker)

    def draw_sign(self, screen, renderer):
        """The neon "GARAGE" sign above the door. It's drawn in a few
        upright strips, each squeezed to the size of that part of the wall,
        so the writing gets smaller towards the far end, like the wall."""
        wall, ua, ub = self.sign
        cam = renderer.camera
        fx, fy = self.spot.facing
        rx, ry = fy, -fx                  # "right", for someone looking at the sign
        if (wall.bx - wall.ax) * rx + (wall.by - wall.ay) * ry < 0:
            ua, ub = ub, ua               # so the writing reads left to right
        strips = 6
        columns = []
        for k in range(strips + 1):
            u = ua + (ub - ua) * k / strips
            side, depth, _ = cam.to_camera(wall.ax + (wall.bx - wall.ax) * u + fx * 0.6,
                                           wall.ay + (wall.by - wall.ay) * u + fy * 0.6)
            if depth < NEAR * 2:
                return
            columns.append((renderer.cx + FOCAL * side / depth,
                            HORIZON_Y + FOCAL * (CAMERA_HEIGHT - 49.5) / depth,
                            HORIZON_Y + FOCAL * (CAMERA_HEIGHT - 37.5) / depth, depth))
        middle_depth = columns[strips // 2][3]
        levels = self.images["sign"]
        image = levels[min(len(levels) - 1, int(renderer.fog(middle_depth) * len(levels)))]
        image_w, image_h = image.get_size()
        flicker = self.neon_brightness(renderer.time)
        for k in range(strips):
            (x0, top0, bottom0, _), (x1, top1, bottom1, _) = columns[k], columns[k + 1]
            if x1 - x0 < 1:
                continue
            top, bottom = (top0 + top1) / 2, (bottom0 + bottom1) / 2
            piece = image.subsurface((image_w * k // strips, 0,
                                      image_w * (k + 1) // strips - image_w * k // strips, image_h))
            piece = pygame.transform.scale(piece, (int(x1 - x0) + 1, max(1, int(bottom - top))))
            if flicker < 1:
                piece.fill((90, 90, 90), special_flags=pygame.BLEND_RGB_MULT)
            screen.blit(piece, (x0, top), special_flags=pygame.BLEND_RGB_ADD)
        # A soft blue haze round the sign.
        x_left, x_right = columns[0][0], columns[-1][0]
        height = columns[strips // 2][2] - columns[strips // 2][1]
        renderer.add_glow(screen, self.images["halo"], middle_depth,
                          ((x_left + x_right) / 2, columns[strips // 2][1] + height / 2),
                          (x_right - x_left) * 1.5 * flicker, height * 4 * flicker)

    def draw_label(self, screen, renderer):
        """A name tag floating over the bay."""
        bay = self.spot.bay
        side, depth, _ = renderer.camera.to_camera(*bay.center)
        text = renderer.labels.get("garage")
        if text is None:
            text = renderer.labels["garage"] = renderer.label_font.render(
                "GARAGE: stop in the box", True, (10, 20, 30))
        x, y = renderer.project(side, depth, 60)
        box = text.get_rect(midbottom=(x, y)).inflate(12, 6)
        pygame.draw.rect(screen, NEON, box, border_radius=4)
        screen.blit(text, text.get_rect(center=box.center))

    # ------------------------------------------------------------------
    # The garage menu
    # ------------------------------------------------------------------

    def set_background(self, screen):
        """Keep a darkened, blue-tinted copy of the street to show behind the menu."""
        self.background = screen.copy()
        self.background.fill((85, 90, 118), special_flags=pygame.BLEND_RGB_MULT)

    def make_menu_images(self):
        def font(size, bold=False):
            return pygame.font.SysFont("consolas,couriernew,arial", size, bold=bold)
        self.fonts = {"title": font(40, True), "big": font(26, True), "name": font(21, True),
                      "text": font(17), "small": font(15)}
        self.texts = {}
        self.title = neon_text(self.fonts["title"], "MIDNIGHT MOTORS", NEON_PINK)

    def text(self, font, words, color):
        """Turn words into a picture (each one is only made once)."""
        key = (font, words, color)
        image = self.texts.get(key)
        if image is None:
            if len(self.texts) > 400:
                self.texts.clear()
            image = self.texts[key] = self.fonts[font].render(words, True, color)
        return image

    def effect_text(self, upgrade):
        """What the next level does, e.g. "Top speed: 105 km/h -> 112 km/h"."""
        level = self.levels[upgrade.key]
        label, now, unit = self.performance.effect(upgrade, self.levels, level)
        if level >= upgrade.max_level:
            return f"{label}: {unit.format(now)}  (fully upgraded)", None
        _, after, _ = self.performance.effect(upgrade, self.levels, level + 1)
        return f"{label}: {unit.format(now)}  ->  ", unit.format(after)

    def draw_menu(self, screen, money):
        if not hasattr(self, "fonts"):
            self.make_menu_images()
        width, height = screen.get_size()
        screen.blit(self.background, (0, 0))
        panel = pygame.Rect(0, 0, 840, 640)
        panel.center = (width // 2, height // 2)
        glass = pygame.Surface(panel.size, pygame.SRCALPHA)
        glass.fill((6, 8, 16, 228))
        screen.blit(glass, panel)
        neon_frame(screen, panel, NEON, 12)

        # The garage's name in pink neon, and your money.
        flicker = 1.0 if self.neon_brightness(self.time * 0.7) == 1.0 else 0.6
        title = self.title
        if flicker < 1:
            title = title.copy()
            title.fill((150, 150, 150), special_flags=pygame.BLEND_RGB_MULT)
        screen.blit(title, title.get_rect(midtop=(panel.centerx, panel.top + 6)), special_flags=pygame.BLEND_RGB_ADD)
        subtitle = self.text("small", "GARAGE  -  UPGRADES FOR YOUR DELIVERY CAR", NEON)
        screen.blit(subtitle, subtitle.get_rect(midtop=(panel.centerx, panel.top + 64)))
        money_text = self.text("big", f"MONEY  ${money}", MONEY_GREEN)
        screen.blit(money_text, money_text.get_rect(topright=(panel.right - 26, panel.top + 96)))

        # How the car performs right now.
        perf, levels = self.performance, self.levels
        top_speed, to_80 = perf.speed_test(levels["engine"], levels["accel"])
        lines = [f"Your car:  top speed {top_speed:.0f} km/h   0-80 km/h in {to_80:.1f} s",
                 f"stops from 100 km/h in {perf.stopping_distance(levels['brakes']):.1f} m   "
                 f"tyre grip {perf.grip(levels['handling']):.0f}%"]
        for i, line in enumerate(lines):
            image = self.text("small", line if i == 0 else " " * 11 + line, DIM_TEXT)
            screen.blit(image, (panel.left + 26, panel.top + 92 + i * 19))

        # One row for each upgrade.
        self.row_rects = []
        for i, upgrade in enumerate(UPGRADES):
            rect = pygame.Rect(panel.left + 20, panel.top + 140 + i * 104, panel.width - 40, 94)
            self.row_rects.append(rect)
            self.draw_row(screen, rect, i, upgrade, money)

        # The last message (or what the keys do), and the way out.
        y = panel.bottom - 70
        if self.message_time > 0:
            words, color = self.message
            image = self.text("text", words, color)
            screen.blit(image, image.get_rect(midtop=(panel.centerx, y)))
        hint = self.text("small", "W/S: choose   Enter/Space: buy   1-4: pick   Mouse: click to buy",
                         DIM_TEXT)
        screen.blit(hint, (panel.left + 26, panel.bottom - 34))
        self.leave_rect = pygame.Rect(0, 0, 150, 34)
        self.leave_rect.bottomright = (panel.right - 20, panel.bottom - 22)
        pygame.draw.rect(screen, (30, 16, 34), self.leave_rect, border_radius=6)
        pygame.draw.rect(screen, NEON_PINK, self.leave_rect, 2, border_radius=6)
        leave = self.text("small", "Esc  Drive out", TEXT)
        screen.blit(leave, leave.get_rect(center=self.leave_rect.center))

    def draw_row(self, screen, rect, index, upgrade, money):
        selected = index == self.selected
        level = self.levels[upgrade.key]
        price = self.price(upgrade)
        card = pygame.Surface(rect.size, pygame.SRCALPHA)
        card.fill((24, 40, 58, 235) if selected else (14, 16, 26, 220))
        screen.blit(card, rect)
        edge = NEON if selected else (44, 56, 74)
        if self.flash[index] > 0:        # just bought: the edge flashes white
            edge = lerp_color(edge, (255, 255, 255), self.flash[index])
        pygame.draw.rect(screen, edge, rect, 2 if selected or self.flash[index] > 0 else 1, border_radius=8)

        draw_icon(screen, upgrade.key, (rect.left + 46, rect.centery), NEON if selected else (110, 150, 180))
        x = rect.left + 92
        name = self.text("name", f"{index + 1}  {upgrade.name.upper()}", (255, 200, 80))
        screen.blit(name, (x, rect.top + 10))
        # One box per level: filled for the levels you've bought.
        for k in range(upgrade.max_level):
            box = pygame.Rect(x + name.get_width() + 18 + k * 22, rect.top + 14, 16, 16)
            if k < level:
                pygame.draw.rect(screen, NEON, box, border_radius=3)
            else:
                pygame.draw.rect(screen, (70, 80, 98), box, 2, border_radius=3)
        screen.blit(self.text("small", upgrade.description, DIM_TEXT), (x, rect.top + 39))
        before, after = self.effect_text(upgrade)
        image = self.text("text", before, TEXT)
        screen.blit(image, (x, rect.top + 62))
        if after:
            screen.blit(self.text("text", after, NEON), (x + image.get_width(), rect.top + 62))

        # The price of the next level: green if you can afford it, red if not.
        button = pygame.Rect(0, 0, 130, 56)
        button.midright = (rect.right - 16, rect.centery)
        if price is None:
            color, words, below = DIM_TEXT, "MAX", "fully upgraded"
        elif money >= price:
            color, words, below = MONEY_GREEN, f"${price}", f"buy level {level + 1}"
        else:
            color, words, below = WARNING_RED, f"${price}", f"need ${price - money} more"
        pygame.draw.rect(screen, (10, 12, 20), button, border_radius=8)
        pygame.draw.rect(screen, color, button, 2, border_radius=8)
        image = self.text("big", words, color)
        screen.blit(image, image.get_rect(center=(button.centerx, button.centery - 8)))
        image = self.text("small", below, color)
        screen.blit(image, image.get_rect(center=(button.centerx, button.centery + 15)))


def on_black(font, words, color):
    """Writing on a black background, as a full-color picture (so it can be smoothly resized)."""
    text = font.render(words, True, color, (0, 0, 0))
    image = pygame.Surface(text.get_size())
    image.blit(text, (0, 0))
    return image


def neon_text(font, words, color):
    """Bright writing with a soft glow round it (add it to the screen with BLEND_RGB_ADD)."""
    text = on_black(font, words, color)
    w, h = text.get_size()
    image = pygame.Surface((w + 40, h + 24))
    image.fill((0, 0, 0))
    glow = pygame.transform.smoothscale(pygame.transform.smoothscale(text, (w // 8, h // 8)), (w, h))
    for _ in range(2):
        image.blit(glow, (20, 12), special_flags=pygame.BLEND_RGB_ADD)
    image.blit(text, (20, 12), special_flags=pygame.BLEND_RGB_ADD)
    return image


def neon_frame(screen, rect, color, radius):
    """A glowing neon tube round a rectangle: a bright line with fainter ones outside it."""
    for grow, strength in ((8, 0.12), (5, 0.25), (2, 0.5)):
        pygame.draw.rect(screen, shade(color, strength), rect.inflate(grow * 2, grow * 2), 3,
                         border_radius=radius + grow)
    pygame.draw.rect(screen, color, rect, 2, border_radius=radius)


def draw_icon(screen, key, center, color):
    """A small picture for each upgrade, drawn with simple shapes."""
    x, y = center
    dark = shade(color, 0.35)
    if key == "engine":           # an engine block with three cylinders
        pygame.draw.rect(screen, color, (x - 22, y - 8, 44, 24), 2, border_radius=3)
        for dx in (-14, -3, 8):
            pygame.draw.rect(screen, color, (x + dx, y - 18, 7, 10), 2)
        pygame.draw.line(screen, color, (x - 22, y + 4), (x - 30, y + 4), 3)
        pygame.draw.circle(screen, dark, (x, y + 4), 5)
    elif key == "accel":          # a speedometer with the needle near the top
        pygame.draw.arc(screen, color, (x - 24, y - 20, 48, 48), 0.0, math.pi, 3)
        for i in range(5):
            a = math.pi * i / 4
            pygame.draw.line(screen, dark, (x + math.cos(a) * 17, y + 4 - math.sin(a) * 17),
                             (x + math.cos(a) * 22, y + 4 - math.sin(a) * 22), 2)
        pygame.draw.line(screen, color, (x, y + 4), (x + 15, y - 11), 3)
        pygame.draw.circle(screen, color, (x, y + 4), 4)
    elif key == "handling":       # a tyre
        pygame.draw.circle(screen, color, (x, y), 22, 6)
        pygame.draw.circle(screen, dark, (x, y), 10)
        for i in range(8):
            a = math.tau * i / 8
            pygame.draw.line(screen, color, (x + math.cos(a) * 22, y + math.sin(a) * 22),
                             (x + math.cos(a) * 26, y + math.sin(a) * 26), 2)
    else:                         # a brake disc with its caliper
        pygame.draw.circle(screen, color, (x, y), 21, 2)
        pygame.draw.circle(screen, dark, (x, y), 9)
        for i in range(6):
            a = math.tau * i / 6
            pygame.draw.circle(screen, color, (int(x + math.cos(a) * 15), int(y + math.sin(a) * 15)), 2)
        pygame.draw.rect(screen, (230, 60, 60), (x + 8, y - 24, 14, 18), border_radius=3)
