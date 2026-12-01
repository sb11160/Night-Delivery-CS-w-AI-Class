"""
Fuel and gas stations for Night Deliveries
==========================================
The car has a 50-litre fuel tank that slowly empties as you drive, and
there are four Luna Fuel gas stations around the city where you can fill
it up with the money from deliveries.

  * How much fuel is used: a little just to keep the engine running, and
    more the faster and harder you drive. A full tank lasts about ten
    minutes of normal driving (around fifteen deliveries).
  * Warnings at 20% and 10% (with a chime), and the compass points to the
    nearest gas station while you're low.
  * Running on fumes: in the last litre the engine coughs and loses power
    for a moment now and then.
  * Running out: the engine stops, so the car can't speed up any more
    (brakes and steering still work). Coast to a gas station if one is
    close, or press T to call a tow truck: it takes you to the nearest
    station for $15 (or whatever you have) and leaves you 5 litres, so you
    can never get stuck with no fuel and no money.
  * At a station: stop in the orange box under the canopy and the pump
    opens. Pick $10, $20 or a fill-up. You pay first (like a real
    pay-at-the-pump), then the fuel flows in.

GasStation is where one station is; FuelSystem is the tank, the pump, the
tow truck, and the drawing of the stations (in the 3D view and the pump's screen).
"""

import math
from collections import namedtuple

import pygame

from renderer3d import (CAMERA_HEIGHT, FOCAL, HORIZON_Y, LIGHT_MAP_SCALE, NEAR, REFLECTION_DISTANCE,
                        glow_levels, lerp_color, shade)
from ui import TextCache, glass_panel, neon_frame, neon_text, on_black

TANK = 50.0                # litres in a full tank
PRICE = 1                  # dollars per litre
IDLE_BURN = 0.003          # litres per second just to keep the engine running
DRIVE_BURN = 0.00065       # litres per pixel driven (more with your foot down, see burn())
LOW, VERY_LOW = 0.2, 0.1   # warnings at these fractions of a full tank
FUMES = 1.0                # litres: below this the engine starts to cough
TOW_FEE = 15
TOW_FUEL = 5.0             # litres the tow truck leaves you
PUMP_RATE = 12.0           # litres per second at the pump
ENTER_SPEED = 45           # you have to (almost) stop in the box to use the pump

TEAL = (60, 220, 210)      # Luna Fuel's colours
AMBER = (255, 176, 40)
TEXT = (225, 225, 235)
DIM_TEXT = (150, 152, 170)
MONEY_GREEN = (120, 230, 140)
WARNING_RED = (255, 90, 80)
CANOPY_LIGHT = (235, 238, 245)   # the bright white light under a gas station's canopy

CANOPY_LOW, CANOPY_HIGH = 64, 80      # heights of the canopy roof (above the camera, so you drive under it)
SIGN_LOW, SIGN_HIGH = 70, 104         # the station's sign, on a pole at the end of the forecourt

BUY_KEYS = {pygame.K_1: 0, pygame.K_2: 1, pygame.K_3: 2, pygame.K_KP1: 0, pygame.K_KP2: 1, pygame.K_KP3: 2}
LEAVE_KEYS = (pygame.K_ESCAPE, pygame.K_BACKSPACE)


class GasStation:
    """One gas station, on the sidewalk along one side of a city block.

    The pumps stand on the sidewalk, and a canopy on two pillars reaches
    out over the lane next to them. The box where you stop to fill up is
    in that lane, under the canopy. Positions are worked out from the
    middle of the curb, `along` it and `out` towards the road.
    """

    def __init__(self, name, curb_x, curb_y, out, road_w):
        self.name = name
        self.cx, self.cy = curb_x, curb_y            # the middle of the curb
        self.ox, self.oy = out                       # from the curb out into the road
        self.ax, self.ay = -self.oy, self.ox         # along the curb
        lane = road_w / 2
        self.bay = rect_around([self.point(a, o) for a in (-55, 55) for o in (7, 57)])
        self.canopy = rect_around([self.point(a, o) for a in (-62, 62) for o in (-16, lane)])
        self.pillars = [self.point(a, -9) for a in (-50, 50)]
        self.pumps = [self.point(a, -8) for a in (-22, 22)]
        self.sign = self.point(108, -9)          # (past the streetlight at the end of the forecourt)
        # Cars at the pump face along the lane, with the curb on their right.
        dx, dy = -self.ax, -self.ay
        if (-dy * -self.ox + dx * -self.oy) < 0:     # make sure the curb is on the right
            dx, dy = -dx, -dy
        self.heading = (dx, dy)
        self.lights = [self.point(a, o) for a in (-35, 35) for o in (20,)]

    def point(self, along, out):
        return (self.cx + self.ax * along + self.ox * out, self.cy + self.ay * along + self.oy * out)

    def distance(self, x, y):
        return math.hypot(self.bay.centerx - x, self.bay.centery - y)


def price_of(litres):
    """What some fuel costs, in whole dollars (to the nearest dollar, and at least $1)."""
    return max(1, round(litres * PRICE))


def rect_around(points):
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return pygame.Rect(int(min(xs)), int(min(ys)), int(max(xs) - min(xs)), int(max(ys) - min(ys)))


Option = namedtuple("Option", "label litres cost usable reason")


class FuelSystem:
    def __init__(self, stations):
        self.stations = stations
        self.fuel = TANK
        self.warned = 0             # 0 = no warning yet, 1 = "low" given, 2 = "very low" given
        self.warnings = 0           # how many warnings so far (the sound system listens for these)
        self.tows = 0
        self.fills = 0
        self.station = None         # the station whose pump is open (None when driving)
        self.ready = True           # after leaving a pump, drive out of the box before it opens again
        self.selected = 2           # the pump's choice: $10, $20, fill up
        self.pumping = 0.0          # litres paid for but not in the tank yet
        self.sale = (0.0, 0)        # litres and dollars of this sale
        self.message = ("", TEXT)
        self.message_time = 0.0
        self.stranded_time = 0.0    # how long the car has been sitting with an empty tank
        self.fade = 0.0             # the screen fades in after a tow
        self.time = 0.0
        self.background = None      # the street, darkened, behind the pump's screen
        self.option_rects, self.leave_rect = [], None
        self.images = None

    @property
    def open(self):
        return self.station is not None

    def level(self):
        return self.fuel / TANK

    def nearest(self, x, y):
        return min(self.stations, key=lambda station: station.distance(x, y))

    # ------------------------------------------------------------------
    # Driving: using fuel, warnings, running out
    # ------------------------------------------------------------------

    def update(self, game, dt):
        """Every frame while driving: burn fuel, set the engine's power,
        warn when it's getting low, and open the pump at a gas station."""
        self.time += dt
        self.fade = max(0.0, self.fade - dt)
        car = game.car
        self.burn(car, dt)
        car.power = self.engine_power()
        self.warn(game, dt)
        self.check_enter(game)

    def burn(self, car, dt):
        """Fuel used: a little to keep the engine running, plus some for every
        pixel driven, more with your foot down (60% when coasting, 140% flat out)."""
        if self.fuel <= 0:
            return
        used = IDLE_BURN + DRIVE_BURN * abs(car.speed) * (0.6 + 0.8 * car.gas)
        self.fuel = max(0.0, self.fuel - used * dt)

    def engine_power(self):
        """1 = normal, 0 = the engine has stopped. On fumes, it coughs now and then."""
        if self.fuel <= 0:
            return 0.0
        if self.fuel < FUMES:
            t = self.time
            if math.sin(t * 23.0) + math.sin(t * 9.7 + 1.3) > 1.1:
                return 0.25
        return 1.0

    def warn(self, game, dt):
        level = self.level()
        if level > LOW:
            self.warned = 0
        station = self.nearest(game.car.x, game.car.y)
        where = f"Nearest gas station: {station.name}, {station.distance(game.car.x, game.car.y) / 10:.0f} m"
        if self.fuel <= 0:
            if self.warned < 3:
                self.warned, self.stranded_time = 3, 0.0
                self.warnings += 1
                game.show_message("Out of fuel!", "Coast to a gas station, or press T to call a tow truck ($15)")
            elif abs(game.car.speed) < 5:
                self.stranded_time += dt
                if self.stranded_time > 8:          # a reminder while you're stuck
                    self.stranded_time = 0.0
                    game.show_message("Out of fuel", "Press T to call a tow truck to the nearest gas station")
        elif level < VERY_LOW and self.warned < 2:
            self.warned = 2
            self.warnings += 1
            game.show_message(f"Fuel very low: {self.fuel:.1f} L left!", where)
        elif level < LOW and self.warned < 1:
            self.warned = 1
            self.warnings += 1
            game.show_message(f"Low fuel: {self.fuel:.0f} L left", where + " (the compass points to it)")

    def tow(self, game):
        """T, when the tank is (nearly) empty: a tow truck takes the car to
        the nearest gas station, and leaves a little fuel in the tank."""
        if self.fuel >= FUMES:
            game.show_message("You don't need a tow truck", "It's only for when you've run out of fuel")
            return False
        car = game.car
        station = self.nearest(car.x, car.y)
        fee = min(game.money, TOW_FEE)
        game.money -= fee
        self.fuel += TOW_FUEL
        self.warned = 2
        car.x, car.y = station.bay.center
        car.angle = math.degrees(math.atan2(-station.heading[1], station.heading[0])) % 360
        car.vx = car.vy = 0.0
        car.gas = car.brake = car.steering = 0.0
        game.renderer.camera.follow(car, 0, game.camera_blocked, snap=True)
        self.ready = True                     # the pump opens straight away
        self.tows += 1
        self.fade = 0.8
        game.show_message(f"Towed to {station.name}" + (f"  -${fee}" if fee else "  (free: you had no money)"),
                          f"The driver left you {TOW_FUEL:.0f} L. Fill up here!")
        return True

    # ------------------------------------------------------------------
    # At the pump
    # ------------------------------------------------------------------

    def check_enter(self, game):
        car = game.car
        here = next((s for s in self.stations if s.bay.collidepoint(car.x, car.y)), None)
        if here is None:
            self.ready = True
        elif self.ready and abs(car.speed) < ENTER_SPEED:
            self.enter(here, game)

    def enter(self, station, game):
        car = game.car
        car.vx = car.vy = 0.0
        car.gas = car.brake = 0.0
        self.station = station
        self.selected = 2
        self.sale = (0.0, 0)
        self.background = None
        if self.fuel < FUMES and game.money < PRICE:
            # No fuel and no money: the attendant helps out, so you can't get stuck.
            self.start_pumping(TOW_FUEL, 0)
            self.say("Running on empty with no money? Have 5 litres on us!", MONEY_GREEN)
        elif self.fuel > TANK - 0.05:
            self.say("Your tank is already full.", DIM_TEXT)
        else:
            self.say(f"Welcome to Luna Fuel. Fuel is ${PRICE}.00 a litre.", TEAL)

    def leave(self):
        """Drive off (any fuel already paid for goes in first)."""
        self.fuel = min(TANK, self.fuel + self.pumping)
        self.pumping = 0.0
        self.station = None
        self.ready = False
        self.background = None

    def say(self, text, color=TEXT):
        self.message = (text, color)
        self.message_time = 4.0

    def options(self, money):
        """The pump's three choices, and whether you can have each one."""
        room = max(0.0, TANK - self.fuel - self.pumping)
        choices = []
        for dollars in (10, 20):
            litres = min(room, dollars / PRICE)
            cost = price_of(litres)
            usable = litres > 0.05 and money >= cost
            reason = "tank full" if litres <= 0.05 else ("" if usable else f"need ${cost - money} more")
            choices.append(Option(f"${dollars} of fuel", litres, cost, usable, reason))
        litres = room
        cost = price_of(litres)
        if cost > money:                       # fill up as far as your money goes
            litres, cost = money / PRICE, money
        usable = litres > 0.05 and cost >= 1
        reason = "tank full" if room <= 0.05 else ("" if usable else "no money")
        label = "Fill up" if litres >= room - 1e-9 else f"Fill up with all your ${money}"
        choices.append(Option(label, litres, cost, usable, reason))
        return choices

    def buy(self, index, game):
        if self.pumping > 0:
            return
        option = self.options(game.money)[index]
        self.selected = index
        if not option.usable:
            self.say("Your tank is full." if option.reason == "tank full" else
                     f"Not enough money: {option.label} costs ${option.cost}.", WARNING_RED)
            return
        game.money -= option.cost
        self.start_pumping(option.litres, option.cost)
        self.say(f"Paid ${option.cost}. Filling up...", AMBER)

    def start_pumping(self, litres, cost):
        self.pumping = litres
        self.sale = (0.0, cost)
        self.total = litres

    def update_panel(self, game, dt):
        """While the pump is open (the rest of the game waits): the fuel flows in."""
        self.time += dt
        self.message_time = max(0.0, self.message_time - dt)
        if self.pumping > 0:
            amount = min(self.pumping, PUMP_RATE * dt)
            self.pumping -= amount
            self.fuel = min(TANK, self.fuel + amount)
            self.sale = (self.sale[0] + amount, self.sale[1])
            if self.pumping <= 1e-9:
                self.pumping = 0.0
                self.fills += 1
                self.warned = 0 if self.level() > LOW else self.warned
                litres, cost = self.sale
                paid = f"for ${cost}" if cost else "on the house"
                self.say(f"Done: {litres:.1f} L {paid}. Drive safe!", MONEY_GREEN)
                game.save()                    # paid and filled: keep it

    def handle_key(self, key, game):
        if key in BUY_KEYS:
            self.buy(BUY_KEYS[key], game)
        elif key in (pygame.K_UP, pygame.K_w):
            self.selected = (self.selected - 1) % 3
        elif key in (pygame.K_DOWN, pygame.K_s):
            self.selected = (self.selected + 1) % 3
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            self.buy(self.selected, game)
        elif key in LEAVE_KEYS:
            self.leave()

    def handle_mouse(self, event, game):
        if event.type not in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
            return
        for index, rect in enumerate(self.option_rects):
            if rect.collidepoint(event.pos):
                self.selected = index
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    self.buy(index, game)
        if (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.leave_rect
                and self.leave_rect.collidepoint(event.pos)):
            self.leave()

    # ------------------------------------------------------------------
    # The gas stations in the 3D view (called by the renderer in renderer3d.py)
    # ------------------------------------------------------------------

    def decorate(self, renderer):
        """The canopy lights shine on cars underneath them, like streetlights do."""
        for station in self.stations:
            for x, y in station.lights:
                renderer.lamp_grid.setdefault((int(x // 200), int(y // 200)), []).append(CanopyLight(x, y))

    def make_images(self, renderer):
        self.images = {
            "pool": glow_levels(64, CANOPY_LIGHT),                    # light on the road (very bright)
            "glare": glow_levels(32, shade(CANOPY_LIGHT, 0.55)),      # the lamps themselves
            "streak": glow_levels(32, shade(CANOPY_LIGHT, 0.55)),     # their reflection
            "teal streak": glow_levels(32, shade(TEAL, 0.5)),
            "halo": glow_levels(64, shade(TEAL, 0.3)),
            "bay": renderer.colored_pool(AMBER),
            "sign": sign_levels(),
        }

    def nearby(self, renderer, reach=1400):
        cam = renderer.camera
        return [s for s in self.stations if abs(s.bay.centerx - cam.x) < reach and abs(s.bay.centery - cam.y) < reach]

    def light_road(self, renderer, light_map):
        """Bright white light under each canopy, and a soft orange glow on the box."""
        if self.images is None:
            self.make_images(renderer)
        for station in self.nearby(renderer):
            for x, y in station.lights:
                renderer.ground_glow(light_map, self.images["pool"], x, y, 95)
            renderer.ground_glow(light_map, self.images["bay"], station.bay.centerx, station.bay.centery, 55)

    def reflect(self, renderer, layer, stretch):
        """The canopy lights and the sign, reflected in the wet road."""
        cam = renderer.camera
        s = LIGHT_MAP_SCALE
        for station in self.nearby(renderer, REFLECTION_DISTANCE):
            for (x, y), height, width, levels in [((lx, ly), CANOPY_LOW, 30, self.images["streak"])
                                                  for lx, ly in station.lights] + \
                                                 [(station.sign, SIGN_LOW + 15, 14, self.images["teal streak"])]:
                side, depth, _ = cam.to_camera(x, y)
                if depth < 60 or depth > REFLECTION_DISTANCE or abs(side) > depth * renderer.view_slope + 60:
                    continue
                px, base_y = renderer.project(side, depth, 0)
                mirror_y = HORIZON_Y + FOCAL * (CAMERA_HEIGHT + height) / depth
                length = (mirror_y - base_y) * stretch
                renderer.add_glow(layer, levels, depth, (px / s, (base_y + length * 0.55 - HORIZON_Y) / s),
                                  max(2.0, FOCAL * width / depth / s), length / s)

    def draw_road_marks(self, screen, renderer):
        """The orange box on the road where you stop to fill up."""
        cam = renderer.camera
        pulse = 0.75 + 0.25 * math.sin(renderer.time * 3)
        for station in self.nearby(renderer, 1300):
            side, depth, _ = cam.to_camera(*station.bay.center)
            if depth < -60 or abs(side) > max(depth, 0) * renderer.view_slope + 150:
                continue
            color = lerp_color(shade(AMBER, pulse), renderer.fog_color, renderer.fog(max(depth, 0)) * 0.5)
            for inset, width in ((0, 3), (8, 1)):
                r = station.bay.inflate(-2 * inset, -2 * inset)
                points = renderer.project_polygon([cam.to_camera(x, y) for x, y in
                                                   (r.topleft, r.topright, r.bottomright, r.bottomleft)])
                if points:
                    pygame.draw.polygon(screen, color, points, width)

    def add_items(self, renderer, items, car):
        """The canopies, pillars, pumps, signs and name tags, into the list of
        things the renderer draws from far to near."""
        cam = renderer.camera
        for station in self.nearby(renderer, renderer.lamp_distance):
            def add(x, y, function, thing, nudge=0.0):
                side, depth, _ = cam.to_camera(x, y)
                if depth > -80 and abs(side) < max(depth, 0) * renderer.view_slope + 160:
                    items.append((math.hypot(side, depth) + nudge, function, thing))
            add(*station.canopy.center, self.draw_canopy, station, 20)
            for x, y in station.pillars:
                add(x, y, self.draw_pillar, (x, y))
            for x, y in station.pumps:
                add(x, y, self.draw_pump, (station, x, y))
            add(*station.sign, self.draw_sign, station)
            side, depth, _ = cam.to_camera(*station.bay.center)
            if 40 < depth < 600 and abs(side) < depth * renderer.view_slope + 60:
                items.append((-2.0, self.draw_label, station))     # (drawn last, on top of everything)
        self.renderer = renderer

    def draw_canopy(self, screen, station):
        """The canopy's roof: its lit underside with two bright lamps, and a teal edge."""
        rend = self.renderer
        r = station.canopy
        haze = rend.fog(max(1.0, rend.camera.to_camera(*r.center)[1]))
        draw_box(screen, rend, r, CANOPY_LOW, CANOPY_HIGH,
                 {"bottom": lerp_color((178, 181, 188), rend.fog_color, haze),
                  "side": lerp_color(TEAL, rend.fog_color, haze * 0.6)})
        # A white stripe along the canopy's edge.
        draw_box(screen, rend, r.inflate(1, 1), 70, 73, {"side": lerp_color((235, 238, 242), rend.fog_color, haze * 0.6)})
        cam = rend.camera
        for x, y in station.lights:
            lamp = pygame.Rect(0, 0, 18, 12)
            lamp.center = (int(x), int(y))
            points = rend.project_polygon([cam.to_camera(px, py, CANOPY_LOW - 0.3) for px, py in
                                           (lamp.topleft, lamp.topright, lamp.bottomright, lamp.bottomleft)])
            if points:
                pygame.draw.polygon(screen, (255, 255, 248), points)
            side, depth, _ = cam.to_camera(x, y)
            if depth > NEAR * 2:
                size = FOCAL * 64 / depth
                rend.add_glow(screen, self.images["glare"], depth, rend.project(side, depth, CANOPY_LOW),
                              size, size * 0.6)

    def draw_pillar(self, screen, point):
        rend = self.renderer
        x, y = point
        haze = rend.fog(max(1.0, rend.camera.to_camera(x, y)[1]))
        draw_box(screen, rend, pygame.Rect(int(x) - 3, int(y) - 3, 6, 6), 0, CANOPY_LOW,
                 {"side": lerp_color((160, 162, 170), rend.fog_color, haze)})

    def draw_pump(self, screen, thing):
        """A pump: a white box with a glowing screen facing the road."""
        station, x, y = thing
        rend = self.renderer
        haze = rend.fog(max(1.0, rend.camera.to_camera(x, y)[1]))
        body = rect_around([(x + station.ax * a + station.ox * o, y + station.ay * a + station.oy * o)
                            for a in (-5, 5) for o in (-3, 3)])
        draw_box(screen, rend, body, 0, 18, {"side": lerp_color((205, 208, 214), rend.fog_color, haze),
                                             "top": lerp_color(TEAL, rend.fog_color, haze)})
        cam = rend.camera
        face = [(x + station.ax * a + station.ox * 3.2, y + station.ay * a + station.oy * 3.2) for a in (-3.5, 3.5)]
        if (cam.x - x) * station.ox + (cam.y - y) * station.oy > 0:      # the screen faces the camera
            (ax_, ay_), (bx, by) = face
            points = rend.project_polygon([cam.to_camera(ax_, ay_, 10), cam.to_camera(bx, by, 10),
                                           cam.to_camera(bx, by, 15), cam.to_camera(ax_, ay_, 15)])
            if points:
                pygame.draw.polygon(screen, lerp_color(AMBER, rend.fog_color, haze * 0.5), points)

    def draw_sign(self, screen, station):
        """The station's sign on a tall pole: a crescent moon, LUNA FUEL and
        the price. It faces along the street, so you see it as you drive up."""
        rend = self.renderer
        cam = rend.camera
        x, y = station.sign
        side, depth, _ = cam.to_camera(x, y)
        if depth < NEAR * 2:
            return
        haze = rend.fog(depth)
        pygame.draw.line(screen, lerp_color((60, 62, 70), rend.fog_color, haze), rend.project(side, depth, 0),
                         rend.project(side, depth, SIGN_LOW), max(1, int(FOCAL * 2.5 / depth)))
        near = cam.to_camera(x - station.ox * 8, y - station.oy * 8)
        far = cam.to_camera(x + station.ox * 8, y + station.oy * 8)
        corners = [(near[0], near[1], SIGN_LOW), (far[0], far[1], SIGN_LOW),
                   (far[0], far[1], SIGN_HIGH), (near[0], near[1], SIGN_HIGH)]
        points = rend.project_polygon(corners)
        if not points:
            return
        pygame.draw.polygon(screen, lerp_color((12, 14, 22), rend.fog_color, haze), points)
        left, right = min(p[0] for p in points), max(p[0] for p in points)
        top, bottom = min(p[1] for p in points), max(p[1] for p in points)
        height = int(bottom - top)
        if height < 6:
            return
        levels = self.images["sign"]
        image = levels[min(len(levels) - 1, int(haze * len(levels)))]
        width = max(int(right - left), int(height * 0.22))   # seen from the side, it gets thinner
        image = pygame.transform.scale(image, (width, height))
        center = ((left + right) / 2, (top + bottom) / 2)
        screen.blit(image, image.get_rect(center=center), special_flags=pygame.BLEND_RGB_ADD)
        rend.add_glow(screen, self.images["halo"], depth, center, height * 0.8, height * 1.2)

    def draw_label(self, screen, station):
        rend = self.renderer
        side, depth, _ = rend.camera.to_camera(*station.bay.center)
        text = rend.labels.get("gas")
        if text is None:
            text = rend.labels["gas"] = rend.label_font.render("GAS: stop in the box", True, (30, 20, 5))
        x, y = rend.project(side, depth, 60)
        box = text.get_rect(midbottom=(x, y)).inflate(12, 6)
        pygame.draw.rect(screen, AMBER, box, border_radius=4)
        screen.blit(text, text.get_rect(center=box.center))

    # ------------------------------------------------------------------
    # On screen: the fuel gauge, and the pump
    # ------------------------------------------------------------------

    def gauge_color(self):
        level = self.level()
        if level < VERY_LOW:
            return WARNING_RED
        if level < LOW:
            return AMBER
        return (130, 220, 150)

    def draw_gauge(self, screen, left, middle_y, font):
        """The fuel gauge next to the speedometer: a pump, a bar from empty
        to full, and the litres left. Orange when low, flashing red when
        very low."""
        level = self.level()
        color = self.gauge_color()
        if level < VERY_LOW and int(self.time * 3) % 2:
            color = shade(color, 0.45)                     # flashing
        draw_pump_icon(screen, (left + 7, middle_y), color)
        bar = pygame.Rect(left + 20, middle_y - 5, 104, 10)
        pygame.draw.rect(screen, (46, 48, 58), bar)
        pygame.draw.rect(screen, color, (bar.x, bar.y, int(bar.width * level), bar.height))
        for quarter in (1, 2, 3):
            x = bar.x + bar.width * quarter // 4
            pygame.draw.line(screen, (12, 12, 16), (x, bar.y), (x, bar.bottom - 1))
        words = "EMPTY" if self.fuel <= 0 else (f"{self.fuel:.0f} L" + ("  LOW" if level < LOW else ""))
        screen.blit(font.render(words, True, color), (bar.right + 8, middle_y - 8))

    def set_background(self, screen):
        self.background = screen.copy()
        self.background.fill((95, 92, 104), special_flags=pygame.BLEND_RGB_MULT)

    def draw_panel(self, screen, money):
        """The pump's screen, in front of the darkened street."""
        if not hasattr(self, "text"):
            def font(size, bold=False):
                return pygame.font.SysFont("consolas,couriernew,arial", size, bold=bold)
            self.text = TextCache({"big": font(26, True), "led": font(22, True), "name": font(20, True),
                                   "text": font(16), "small": font(14)})
            self.title = neon_text(font(36, True), "LUNA FUEL", TEAL, 2, (15, 80, 75))
        width, height = screen.get_size()
        screen.blit(self.background, (0, 0))
        panel = pygame.Rect(0, 0, 640, 560)
        panel.center = (width // 2, height // 2)
        glass_panel(screen, panel, 232)
        neon_frame(screen, panel, TEAL, 12)
        draw_moon(screen, (panel.left + 40, panel.top + 40), 15, AMBER)
        screen.blit(self.title, (panel.left + 52, panel.top + 8), special_flags=pygame.BLEND_RGB_ADD)
        screen.blit(self.text("small", self.station.name.upper(), DIM_TEXT), (panel.left + 74, panel.top + 60))
        money_text = self.text("big", f"MONEY  ${money}", MONEY_GREEN)
        screen.blit(money_text, money_text.get_rect(topright=(panel.right - 26, panel.top + 22)))

        # The pump's own display: amber digits on black, like a real pump.
        display = pygame.Rect(panel.left + 26, panel.top + 92, panel.width - 52, 76)
        pygame.draw.rect(screen, (4, 4, 6), display, border_radius=6)
        pygame.draw.rect(screen, (60, 50, 30), display, 2, border_radius=6)
        litres, cost = self.sale
        screen.blit(self.text("led", f"PRICE PER LITRE        ${PRICE}.00", AMBER), (display.left + 18, display.top + 10))
        screen.blit(self.text("led", f"THIS SALE    {litres:5.1f} L    ${cost:>3}", AMBER),
                    (display.left + 18, display.top + 42))

        # The tank.
        top = panel.top + 186
        screen.blit(self.text("text", f"Tank: {self.fuel:.1f} of {TANK:.0f} litres", TEXT), (panel.left + 26, top))
        bar = pygame.Rect(panel.left + 26, top + 24, panel.width - 52, 24)
        pygame.draw.rect(screen, (40, 42, 52), bar, border_radius=5)
        fill = pygame.Rect(bar.x, bar.y, int(bar.width * self.level()), bar.height)
        pygame.draw.rect(screen, self.gauge_color(), fill, border_radius=5)
        if self.pumping > 0:                       # a shine running along while it fills
            x = fill.x + int((self.time * 300) % max(1, fill.width))
            pygame.draw.rect(screen, (255, 255, 255), (x, bar.y + 3, 6, bar.height - 6))
        for quarter, mark in enumerate(("E", "1/4", "1/2", "3/4", "F")):
            x = bar.x + bar.width * quarter // 4
            label = self.text("small", mark, DIM_TEXT)
            screen.blit(label, label.get_rect(midtop=(x, bar.bottom + 3)))

        # The three choices.
        self.option_rects = []
        for index, option in enumerate(self.options(money)):
            rect = pygame.Rect(panel.left + 26, panel.top + 290 + index * 60, panel.width - 52, 52)
            self.option_rects.append(rect)
            picked = index == self.selected
            pygame.draw.rect(screen, (22, 40, 46) if picked else (14, 16, 24), rect, border_radius=8)
            pygame.draw.rect(screen, TEAL if picked else (44, 56, 70), rect, 2 if picked else 1, border_radius=8)
            name_color = (255, 200, 80) if option.usable else (100, 102, 116)
            screen.blit(self.text("name", f"{index + 1}  {option.label}", name_color), (rect.left + 16, rect.top + 14))
            if option.usable:
                detail, color = f"{option.litres:.1f} L  for  ${option.cost}", MONEY_GREEN
            else:
                detail, color = option.reason, WARNING_RED if option.reason.startswith("need") else DIM_TEXT
            image = self.text("text", detail, color)
            screen.blit(image, image.get_rect(midright=(rect.right - 18, rect.centery)))

        if self.message_time > 0:
            words, color = self.message
            image = self.text("text", words, color)
            screen.blit(image, image.get_rect(midtop=(panel.centerx, panel.bottom - 76)))
        screen.blit(self.text("small", "1-3 or Enter: buy    W/S: choose    Mouse: click", DIM_TEXT),
                    (panel.left + 26, panel.bottom - 36))
        self.leave_rect = pygame.Rect(0, 0, 150, 32)
        self.leave_rect.bottomright = (panel.right - 20, panel.bottom - 22)
        pygame.draw.rect(screen, (14, 30, 34), self.leave_rect, border_radius=6)
        pygame.draw.rect(screen, TEAL, self.leave_rect, 2, border_radius=6)
        leave = self.text("small", "Esc  Drive off", TEXT)
        screen.blit(leave, leave.get_rect(center=self.leave_rect.center))


def draw_pump_icon(screen, center, color):
    """A little fuel pump: a box with a window, and a hose."""
    x, y = center
    pygame.draw.rect(screen, color, (x - 6, y - 7, 9, 14), 2, border_radius=1)
    pygame.draw.rect(screen, color, (x - 4, y - 5, 5, 4))
    pygame.draw.lines(screen, color, False, [(x + 3, y - 4), (x + 6, y - 2), (x + 6, y + 4)], 2)


def draw_moon(screen, center, radius, color):
    x, y = center
    pygame.draw.circle(screen, color, (x, y), radius)
    pygame.draw.circle(screen, (8, 10, 18), (x + radius // 2, y - radius // 3), int(radius * 0.85))


class CanopyLight:
    """A canopy's lamp, so it lights cars like a streetlight does (see Renderer.light_on_car)."""

    def __init__(self, x, y):
        self.hx, self.hy = x, y
        self.color = CANOPY_LIGHT

    def brightness(self, time):
        return 1.15


def draw_box(screen, renderer, rect, low, high, colors):
    """An upright box in the 3D view (a pillar, a pump, the canopy). Only
    the faces turned towards the camera are drawn. colors: "side", and
    optionally "top" and "bottom"."""
    cam = renderer.camera
    x0, y0, x1, y1 = rect.left, rect.top, rect.right, rect.bottom
    faces = []
    for (ax, ay), (bx, by), seen in (((x0, y0), (x0, y1), cam.x < x0), ((x1, y0), (x1, y1), cam.x > x1),
                                     ((x0, y0), (x1, y0), cam.y < y0), ((x0, y1), (x1, y1), cam.y > y1)):
        if seen:
            faces.append((colors["side"], [(ax, ay, low), (bx, by, low), (bx, by, high), (ax, ay, high)]))
    flat = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    if "bottom" in colors and CAMERA_HEIGHT < low:
        faces.append((colors["bottom"], [(x, y, low) for x, y in flat]))
    if "top" in colors and CAMERA_HEIGHT > high:
        faces.append((colors["top"], [(x, y, high) for x, y in flat]))
    for color, corners in faces:
        points = renderer.project_polygon([cam.to_camera(x, y, h) for x, y, h in corners])
        if points:
            pygame.draw.polygon(screen, color, points)


def sign_levels():
    """The sign's picture (a crescent moon, LUNA FUEL and the price), at three strengths."""
    width, height = 120, 230
    sign = pygame.Surface((width, height))
    sign.fill((0, 0, 0))
    pygame.draw.circle(sign, AMBER, (width // 2, 42), 26)
    pygame.draw.circle(sign, (0, 0, 0), (width // 2 + 12, 34), 23)          # a crescent moon
    big = pygame.font.SysFont("consolas,couriernew,arial", 30, bold=True)
    small = pygame.font.SysFont("consolas,couriernew,arial", 24, bold=True)
    for words, y, font, color in (("LUNA", 104, big, TEAL), ("FUEL", 138, big, TEAL),
                                  (f"${PRICE}.00", 182, small, AMBER), ("/ LITRE", 208, small, AMBER)):
        text = on_black(font, words, color)
        sign.blit(text, text.get_rect(center=(width // 2, y)), special_flags=pygame.BLEND_RGB_ADD)
    glow = pygame.transform.smoothscale(pygame.transform.smoothscale(sign, (width // 6, height // 6)), (width, height))
    sign.blit(glow, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
    levels = []
    for strength in (1.0, 0.6, 0.3):
        image = sign.copy()
        k = int(255 * strength)
        image.fill((k, k, k), special_flags=pygame.BLEND_RGB_MULT)
        levels.append(image)
    return levels
