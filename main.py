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

    def handle_key(self, key):
        if key == pygame.K_r:
            self.car.reset()
        elif key == pygame.K_h:
            self.show_help = not self.show_help

    def update(self, dt, throttle, steer):
        self.car.update(dt, throttle, steer, self.solids)
        # Keep the camera centered on the car, but don't show past the city edge.
        cam_x = min(max(self.car.x - SCREEN_W / 2, 0), WORLD_W - SCREEN_W)
        cam_y = min(max(self.car.y - SCREEN_H / 2, 0), WORLD_H - SCREEN_H)
        self.camera = (int(cam_x), int(cam_y))

    def draw(self, screen):
        cam_x, cam_y = self.camera
        screen.fill(SKY)
        screen.blit(self.world, (0, 0), pygame.Rect(cam_x, cam_y, SCREEN_W, SCREEN_H))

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

        self.draw_hud(screen)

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
