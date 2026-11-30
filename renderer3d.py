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
Things far away fade into a dark purple haze ("fog"), which hides the edge
of what we draw and makes the night feel deep.
"""

import math
import random

import pygame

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
GROUND_DISTANCE = 1500    # sidewalks and lights on the road further than this aren't drawn
MARKING_DISTANCE = 950    # road stripes further than this aren't drawn (too small to see)
WINDOW_DISTANCE = 1150    # building windows further than this aren't drawn

LAMP_HEIGHT = 80          # streetlight height
POOL_RADIUS = 95          # size of the pool of light under each streetlight
BEACON_HEIGHT = 320       # height of the beam of light over a delivery marker
MARKER_RADIUS = 45        # matches ARRIVE_RADIUS in main.py

# ----------------------------------------------------------------------------
# Colors
# ----------------------------------------------------------------------------
SKY_TOP = (2, 3, 10)
FOG_COLOR = (28, 22, 42)          # far away things fade into this color
SKYLINE_COLOR = (13, 12, 24)      # far-off buildings painted on the sky
WINDOW_COLORS = [(255, 214, 120), (255, 236, 170), (180, 220, 255)]
SHOPFRONT_COLORS = [(255, 170, 90), (120, 230, 255), (255, 120, 170)]
LAMP_COLOR = (255, 228, 160)
LAMP_POST_COLOR = (70, 72, 84)
TRUNK_COLOR = (52, 38, 28)
POOL_COLOR = (64, 52, 26)         # light on the road under a streetlight
HALO_COLOR = (90, 76, 40)         # glow around a streetlight bulb
HEADLIGHT_COLOR = (110, 104, 76)

CAR_COLORS = {
    "body": (205, 38, 44),
    "trim": (28, 28, 34),
    "glass": (30, 42, 62),
    "tire": (16, 16, 18),
    "rim": (125, 125, 135),
    "plate": (215, 215, 200),
    "head": (255, 250, 220),
    "grille": (20, 20, 24),
}
TAIL_OFF, TAIL_ON = (120, 14, 18), (255, 45, 45)
REVERSE_OFF, REVERSE_ON = (70, 70, 76), (240, 240, 255)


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
    """
    fov = 2 * math.degrees(math.atan((screen_w / 2) / FOCAL))
    px_per_degree = screen_w / fov
    width = int(360 * px_per_degree)
    surf = pygame.Surface((width, HORIZON_Y))
    for y in range(HORIZON_Y):
        t = (y / (HORIZON_Y - 1)) ** 2.2
        pygame.draw.line(surf, lerp_color(SKY_TOP, FOG_COLOR, t), (0, y), (width, y))

    for _ in range(int(width * 0.08)):
        x, y = rng.randrange(width), rng.randrange(int(HORIZON_Y * 0.8))
        b = int(rng.randint(70, 230) * (1 - y / HORIZON_Y))
        surf.set_at((x, y), (b, b, min(255, b + 25)))

    moon_x, moon_y = int(width * 0.32), 70
    pygame.draw.circle(surf, (238, 234, 212), (moon_x, moon_y), 20)
    sky_at_moon = lerp_color(SKY_TOP, FOG_COLOR, (moon_y / HORIZON_Y) ** 2.2)
    pygame.draw.circle(surf, sky_at_moon, (moon_x + 9, moon_y - 5), 18)   # crescent

    x = 0
    while x < width:
        bw, bh = rng.randint(18, 70), rng.randint(14, 85)
        pygame.draw.rect(surf, SKYLINE_COLOR, (x, HORIZON_Y - bh, bw, bh))
        for _ in range(bw * bh // 120):
            if rng.random() < 0.5:
                wx = x + rng.randint(2, max(2, bw - 3))
                wy = HORIZON_Y - rng.randint(3, max(3, bh - 2))
                surf.set_at((wx, wy), (95, 80, 48))
        x += bw + rng.randint(0, 5)
    return surf.convert(), px_per_degree


def make_ground_fog(screen_w, screen_h):
    """A see-through layer that darkens the road more the further away it is.

    Every row of the screen below the horizon is a fixed distance away, so the
    haze can be worked out once, row by row, and reused every frame.
    """
    height = screen_h - HORIZON_Y
    surf = pygame.Surface((screen_w, height), pygame.SRCALPHA)
    for row in range(height):
        depth = FOCAL * CAMERA_HEIGHT / (row + 0.5)
        alpha = int(255 * fog_amount(depth))
        surf.fill((*FOG_COLOR, alpha), (0, row, screen_w, 1))
    return surf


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
# Buildings
# ----------------------------------------------------------------------------

def make_windows(length, height, rng):
    """Lit windows for one wall: (start, end, bottom, top, color).

    start and end are fractions (0 to 1) of the way along the wall.
    Dark windows aren't stored at all, since the wall is already dark.
    """
    windows = []
    cols = int((length - 12) // 22)
    floors = int((height - 24) // 26)
    if cols < 1:
        return windows
    margin = (length - cols * 22) / 2
    for floor in range(floors):
        bottom = 30 + floor * 26
        for c in range(cols):
            if rng.random() < 0.33:
                start = margin + c * 22 + 6
                windows.append((start / length, (start + 10) / length,
                                bottom, bottom + 12, rng.choice(WINDOW_COLORS)))
    if rng.random() < 0.35:   # a lit shop window at street level
        windows.append((0.08, 0.92, 4, 17, rng.choice(SHOPFRONT_COLORS)))
    return windows


class Wall:
    def __init__(self, a, b, normal, brightness, color, windows):
        self.ax, self.ay = a
        self.bx, self.by = b
        self.nx, self.ny = normal          # points out of the building
        self.color = shade(color, brightness)
        self.edge = shade(color, brightness * 1.7)
        self.windows = windows


class Building:
    """A box standing on the map, with lit windows on its walls."""

    def __init__(self, rect, color, height, rng):
        self.rect = rect
        self.height = height
        wall_color = shade(color, 1.3)
        l, t, r, b = rect.left, rect.top, rect.right, rect.bottom
        # Each wall faces a different way, so give each its own brightness.
        sides = [((l, t), (r, t), (0, -1), 0.62),   # north
                 ((r, t), (r, b), (1, 0), 0.85),    # east
                 ((r, b), (l, b), (0, 1), 1.0),     # south
                 ((l, b), (l, t), (-1, 0), 0.75)]   # west
        self.walls = []
        for a, b2, normal, brightness in sides:
            length = math.hypot(b2[0] - a[0], b2[1] - a[1])
            self.walls.append(Wall(a, b2, normal, brightness, wall_color,
                                   make_windows(length, height, rng)))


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
    def __init__(self, points, normal, color, brightness):
        self.points = points
        self.normal = normal       # which way the face points (out of the car)
        self.color = color         # a key into CAR_COLORS, or a light
        self.brightness = brightness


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


def car_box(a0, a1, s0, s1, h0, h1, colors, top=None):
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
        faces.append(Face(points, face_normal(points, inside), color, FACE_BRIGHTNESS[name]))
    return faces


def decal(a, s0, s1, h0, h1, color, facing):
    """A flat detail (light, number plate...) on the front or back of the car."""
    return Face([(a, s0, h0), (a, s1, h0), (a, s1, h1), (a, s0, h1)],
                (facing, 0.0, 0.0), color, 1.0)


def side_decal(s, a0, a1, h0, h1, color, facing):
    """A flat detail on the left or right side of the car (wheel rims)."""
    return Face([(a0, s, h0), (a1, s, h0), (a1, s, h1), (a0, s, h1)],
                (0.0, facing, 0.0), color, 1.0)


def build_car_model():
    """All the faces of the car, in the order they should be drawn."""
    faces = []
    # Tires, with silver rims on the outside.
    for a in (-16, 16):
        for s0, s1, rim_s, facing in ((-14, -9, -14.05, -1), (9, 14, 14.05, 1)):
            faces += car_box(a - 5, a + 5, s0, s1, 0, 10, "tire")
            faces.append(side_decal(rim_s, a - 2.5, a + 2.5, 2.5, 7.5, "rim", facing))
    # Lower body, then a slightly narrower "shoulder" on top of it.
    faces += car_box(-25, 25, -12.5, 12.5, 3, 12, "body")
    faces += car_box(-24.5, 24.5, -12.5, 12.5, 12, 15, "body", top=(-23, 23, -11.5, 11.5))
    # Side mirrors (drawn before the cabin, so the cabin hides the far one).
    faces += car_box(5, 8, -13.5, -11, 14, 17, "body")
    faces += car_box(5, 8, 11, 13.5, 14, 17, "body")
    # Cabin: glass all round with a painted roof. It narrows towards the top.
    faces += car_box(-12, 9, -11, 11, 15, 24, {"top": "body", "other": "glass"},
                     top=(-8, 5, -8.5, 8.5))
    # Small rear spoiler.
    faces += car_box(-25, -21, -11.5, 11.5, 15.5, 17, "trim")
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

class Renderer:
    def __init__(self, city, screen_w, screen_h, world_w, world_h, building_colors):
        self.w, self.h = screen_w, screen_h
        self.cx = screen_w / 2
        # A point is on screen sideways if |side| < depth * view_slope.
        self.view_slope = (self.cx + 40) / FOCAL
        self.camera = Camera()
        rng = random.Random(11)

        self.road_color = city.road_color
        self.ground = [(r, c, o) for r, c, o in city.ground]
        # Sidewalks just outside the city edge, under the outskirts buildings.
        big = 400
        self.ground[:0] = [
            (pygame.Rect(-big, -big, world_w + 2 * big, big), city.sidewalk_color, None),
            (pygame.Rect(-big, world_h, world_w + 2 * big, big), city.sidewalk_color, None),
            (pygame.Rect(-big, 0, big, world_h), city.sidewalk_color, None),
            (pygame.Rect(world_w, 0, big, world_h), city.sidewalk_color, None),
        ]
        # Road markings: keep their center and size so far ones can be skipped quickly.
        self.markings = [(r.centerx, r.centery, math.hypot(r.width, r.height) / 2, r, c)
                         for r, c in city.markings]
        self.buildings = [Building(r, c, h, rng) for r, c, h in city.buildings]
        self.buildings += make_outskirts(world_w, world_h, rng, building_colors)
        self.trees = city.trees
        self.lamps = city.lamps

        self.panorama, self.px_per_degree = make_panorama(screen_w, rng)
        self.ground_fog = make_ground_fog(screen_w, screen_h)
        # Each light comes in 3 strengths, used for near, middle and far away.
        self.pool_glows = [make_glow(64, shade(POOL_COLOR, s)) for s in (1.0, 0.6, 0.3)]
        self.halo_glows = [make_glow(64, shade(HALO_COLOR, s)) for s in (1.0, 0.6, 0.3)]
        self.small_glow = make_glow(32, (150, 30, 30))
        self.white_glow = make_glow(32, (110, 110, 120))
        self.beams = {}
        self.car_faces = build_car_model()
        self.label_font = pygame.font.SysFont("consolas,couriernew,arial", 15, bold=True)
        self.labels = {}
        self.scaled_cache = {}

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

    def off_to_one_side(self, points):
        """True if every point is in front of the camera but outside the view."""
        slope = self.view_slope
        if any(d <= 0 for _, d, _ in points):
            return False
        return (all(s > d * slope for s, d, _ in points) or
                all(s < -d * slope for s, d, _ in points))

    def scaled(self, surf, key, w, h):
        """A resized copy of a light image, remembered so it's only made once.

        Sizes are rounded (big lights more roughly) so the same few copies get
        reused instead of making a new one every frame.
        """
        step_w, step_h = max(4, int(w) // 10), max(4, int(h) // 10)
        w, h = max(4, int(w) // step_w * step_w), max(4, int(h) // step_h * step_h)
        cache_key = (key, w, h)
        image = self.scaled_cache.get(cache_key)
        if image is None:
            if len(self.scaled_cache) > 500:
                self.scaled_cache.clear()
            image = pygame.transform.scale(surf, (w, h))
            self.scaled_cache[cache_key] = image
        return image

    def add_light(self, screen, glows, depth, center, w, h):
        level = min(2, int(fog_amount(depth) * 3))
        image = self.scaled(glows[level], (id(glows), level), w, h)
        screen.blit(image, image.get_rect(center=center), special_flags=pygame.BLEND_RGB_ADD)

    # ------------------------------------------------------------------
    # Drawing a frame
    # ------------------------------------------------------------------

    def draw(self, screen, car, marker, time):
        """Draw the whole 3D view. marker is None or (x, y, color, label)."""
        self.draw_sky(screen)
        self.draw_ground(screen)
        self.draw_light_pools(screen)
        self.draw_headlight_beam(screen, car)
        if marker:
            self.draw_marker_ring(screen, marker, time)

        # Everything that stands up off the road, sorted far to near.
        cam = self.camera
        items = []
        for b in self.buildings:
            r = b.rect
            nearest_x = min(max(cam.x, r.left), r.right)
            nearest_y = min(max(cam.y, r.top), r.bottom)
            dist = math.hypot(nearest_x - cam.x, nearest_y - cam.y)
            if dist > VIEW_DISTANCE:
                continue
            corners = [cam.to_camera(x, y) for x, y in
                       ((r.left, r.top), (r.right, r.top), (r.right, r.bottom), (r.left, r.bottom))]
            if all(d < NEAR for _, d, _ in corners) or self.off_to_one_side(corners):
                continue
            items.append((dist + 30, self.draw_building, b))
        for lamp in self.lamps:
            self.add_point_item(items, lamp[0], lamp[1], self.draw_lamp, lamp)
        for tree in self.trees:
            self.add_point_item(items, tree[0], tree[1], self.draw_tree, tree)
        if marker:
            self.add_point_item(items, marker[0], marker[1], self.draw_beacon, (marker, time))
        items.append((math.hypot(car.x - cam.x, car.y - cam.y), self.draw_car, car))

        items.sort(key=lambda item: item[0], reverse=True)
        for _, draw_function, thing in items:
            draw_function(screen, thing)

    def add_point_item(self, items, x, y, draw_function, thing):
        side, depth, _ = self.camera.to_camera(x, y)
        if NEAR * 2 < depth < VIEW_DISTANCE and abs(side) < depth * self.view_slope + 120:
            items.append((math.hypot(side, depth), draw_function, thing))

    def draw_sky(self, screen):
        width = self.panorama.get_width()
        offset = (-self.camera.angle * self.px_per_degree) % width
        x = self.cx - offset
        while x > 0:
            x -= width
        while x < self.w:
            screen.blit(self.panorama, (x, 0))
            x += width

    def draw_ground(self, screen):
        cam = self.camera
        screen.fill(self.road_color, (0, HORIZON_Y, self.w, self.h - HORIZON_Y))
        for rect, color, outline in self.ground:
            points = self.ground_points(rect)
            if points:
                pygame.draw.polygon(screen, color, points)
                if outline:
                    pygame.draw.polygon(screen, outline, points, 2)
        slope = self.view_slope
        for mx, my, radius, rect, color in self.markings:
            side, depth, _ = cam.to_camera(mx, my)
            if depth < -radius or depth > MARKING_DISTANCE or abs(side) > depth * slope + radius:
                continue
            points = self.ground_points(rect)
            if points:
                pygame.draw.polygon(screen, color, points)
        screen.blit(self.ground_fog, (0, HORIZON_Y))

    def ground_points(self, rect):
        cam = self.camera
        corners = [cam.to_camera(x, y) for x, y in
                   ((rect.left, rect.top), (rect.right, rect.top),
                    (rect.right, rect.bottom), (rect.left, rect.bottom))]
        depths = [d for _, d, _ in corners]
        if max(depths) < NEAR or min(depths) > GROUND_DISTANCE or self.off_to_one_side(corners):
            return None
        return self.project_polygon(corners)

    def draw_light_pools(self, screen):
        """Puddles of warm light on the road under each streetlight."""
        for x, y in self.lamps:
            side, depth, _ = self.camera.to_camera(x, y)
            if depth < 90 or depth > GROUND_DISTANCE or abs(side) > depth * self.view_slope + 200:
                continue
            w = 2 * FOCAL * POOL_RADIUS / depth
            h = max(4, w * CAMERA_HEIGHT / depth)   # flattened, because we see it at an angle
            self.add_light(screen, self.pool_glows, depth, self.project(side, depth, 0), w, h)

    def draw_headlight_beam(self, screen, car):
        """Cones of light on the road in front of the car."""
        cam = self.camera
        fx, fy = car.direction()
        rx, ry = -fy, fx
        shapes = []
        steps = 6
        for i in range(steps, 0, -1):          # biggest and dimmest first
            t = i / steps
            reach = 26 + 280 * t
            spread = 9 + 120 * t
            corners = [(26, -9), (26, 9), (reach, spread), (reach, -spread)]
            points = self.project_polygon([cam.to_camera(car.x + fx * a + rx * s,
                                                         car.y + fy * a + ry * s)
                                           for a, s in corners])
            if points:
                shapes.append((points, shade(HEADLIGHT_COLOR, 1 - t + 1 / steps)))
        if not shapes:
            return
        xs = [p[0] for p in shapes[0][0]]
        ys = [p[1] for p in shapes[0][0]]
        area = pygame.Rect(int(min(xs)), int(min(ys)), int(max(xs) - min(xs)) + 2,
                           int(max(ys) - min(ys)) + 2).clip(screen.get_rect())
        if area.width <= 0 or area.height <= 0:
            return
        layer = pygame.Surface(area.size)
        for points, color in shapes:
            pygame.draw.polygon(layer, color, [(x - area.x, y - area.y) for x, y in points])
        screen.blit(layer, area.topleft, special_flags=pygame.BLEND_RGB_ADD)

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

    # ------------------------------------------------------------------
    # Things that stand up off the road
    # ------------------------------------------------------------------

    def draw_building(self, screen, b):
        cam = self.camera
        top = b.height
        cx, w = self.cx, self.w
        for wall in b.walls:
            # Only draw walls that face the camera.
            if (cam.x - wall.ax) * wall.nx + (cam.y - wall.ay) * wall.ny <= 0:
                continue
            sa, da, _ = cam.to_camera(wall.ax, wall.ay)
            sb, db, _ = cam.to_camera(wall.bx, wall.by)
            if da < NEAR and db < NEAR:
                continue
            depth = (max(da, NEAR) + max(db, NEAR)) / 2
            haze = fog_amount(depth)
            points = self.project_polygon([(sa, da, 0), (sb, db, 0), (sb, db, top), (sa, da, top)])
            if not points:
                continue
            pygame.draw.polygon(screen, lerp_color(wall.color, FOG_COLOR, haze), points)

            # Bright line along the roof edge so the building's shape stands out.
            roof = self.project_segment((sa, da, top), (sb, db, top))
            if roof:
                pygame.draw.line(screen, lerp_color(wall.edge, FOG_COLOR, haze), roof[0], roof[1], 2)

            if depth > WINDOW_DISTANCE or not wall.windows:
                continue
            # Windows: work out where each one lands on the (slanted) wall.
            window_colors = {}
            ds, dd = sb - sa, db - da
            for u0, u1, h0, h1, color in wall.windows:
                d0, d1 = da + dd * u0, da + dd * u1
                if d0 < NEAR or d1 < NEAR:
                    continue
                x0 = cx + FOCAL * (sa + ds * u0) / d0
                x1 = cx + FOCAL * (sa + ds * u1) / d1
                if (x0 < 0 and x1 < 0) or (x0 > w and x1 > w):
                    continue
                c = window_colors.get(color)
                if c is None:
                    c = window_colors[color] = lerp_color(color, FOG_COLOR, haze * 0.85)
                bottom0 = HORIZON_Y + FOCAL * (CAMERA_HEIGHT - h0) / d0
                top0 = HORIZON_Y + FOCAL * (CAMERA_HEIGHT - h1) / d0
                bottom1 = HORIZON_Y + FOCAL * (CAMERA_HEIGHT - h0) / d1
                top1 = HORIZON_Y + FOCAL * (CAMERA_HEIGHT - h1) / d1
                if abs(bottom1 - bottom0) < 1.5 and abs(x1 - x0) < 14:
                    # Small or seen straight on: a plain rectangle looks the same
                    # and is much quicker to draw than a slanted shape.
                    left = min(x0, x1)
                    pygame.draw.rect(screen, c, (left, top0, max(1, abs(x1 - x0)),
                                                 max(1, bottom0 - top0)))
                else:
                    pygame.draw.polygon(screen, c, [(x0, bottom0), (x1, bottom1),
                                                    (x1, top1), (x0, top0)])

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

    def draw_lamp(self, screen, lamp):
        side, depth, _ = self.camera.to_camera(*lamp)
        haze = fog_amount(depth)
        base = self.project(side, depth, 0)
        top = self.project(side, depth, LAMP_HEIGHT)
        width = max(1, int(FOCAL * 2.5 / depth))
        pygame.draw.line(screen, lerp_color(LAMP_POST_COLOR, FOG_COLOR, haze), base, top, width)
        size = 2 * FOCAL * 55 / depth
        if size >= 6:
            self.add_light(screen, self.halo_glows, depth, top, size, size)
        radius = max(1, int(FOCAL * 3.5 / depth))
        pygame.draw.circle(screen, lerp_color(LAMP_COLOR, FOG_COLOR, haze * 0.6), top, radius)

    def draw_tree(self, screen, tree):
        x, y, r, color = tree
        side, depth, _ = self.camera.to_camera(x, y)
        haze = fog_amount(depth)
        crown_height = r * 1.6 + 12
        base = self.project(side, depth, 0)
        crown = self.project(side, depth, crown_height)
        pygame.draw.line(screen, lerp_color(TRUNK_COLOR, FOG_COLOR, haze), base, crown,
                         max(1, int(FOCAL * 3 / depth)))
        radius = max(1, int(FOCAL * r * 1.1 / depth))
        pygame.draw.circle(screen, lerp_color(color, FOG_COLOR, haze), crown, radius)
        highlight = (crown[0] - radius * 0.3, crown[1] - radius * 0.3)
        pygame.draw.circle(screen, lerp_color(shade(color, 1.35), FOG_COLOR, haze),
                           highlight, max(1, radius // 2))

    def draw_beacon(self, screen, item):
        """A tall beam of light over the marker, visible from far away."""
        (x, y, color, label), time = item
        side, depth, _ = self.camera.to_camera(x, y)
        base = self.project(side, depth, 0)
        if depth > 80:
            top = self.project(side, depth, BEACON_HEIGHT)
            beam = self.beams.get(color)
            if beam is None:
                beam = self.beams[color] = make_beam(color)
            width = max(4, FOCAL * 30 / depth)
            image = self.scaled(beam, ("beam", color), width, base[1] - top[1])
            screen.blit(image, (base[0] - image.get_width() / 2, top[1]),
                        special_flags=pygame.BLEND_RGB_ADD)
        # Name tag floating above the marker.
        if depth < GROUND_DISTANCE:
            text = self.labels.get(label)
            if text is None:
                text = self.labels[label] = self.label_font.render(label, True, (15, 15, 20))
            anchor = self.project(side, depth, 70)
            box = text.get_rect(midbottom=(anchor[0], anchor[1])).inflate(12, 6)
            pygame.draw.rect(screen, color, box, border_radius=4)
            screen.blit(text, text.get_rect(center=box.center))

    def draw_car(self, screen, car):
        cam = self.camera
        fx, fy = car.direction()
        rx, ry = -fy, fx
        x0, y0 = car.x, car.y

        # Dark shadow under the car.
        shadow = [cam.to_camera(x0 + fx * a + rx * s, y0 + fy * a + ry * s)
                  for a, s in ((-28, -15), (28, -15), (28, 15), (-28, 15))]
        points = self.project_polygon(shadow)
        if points:
            pygame.draw.polygon(screen, (8, 8, 12), points)

        reversing = car.braking and car.speed < 0
        colors = dict(CAR_COLORS)
        colors["tail"] = TAIL_ON if car.braking else TAIL_OFF
        colors["reverse"] = REVERSE_ON if reversing else REVERSE_OFF
        cam_h = CAMERA_HEIGHT
        for face in self.car_faces:
            na, ns, nh = face.normal
            nx, ny = fx * na + rx * ns, fy * na + ry * ns
            a, s, h = face.points[0]
            px, py = x0 + fx * a + rx * s, y0 + fy * a + ry * s
            # Skip faces pointing away from the camera.
            if nx * (cam.x - px) + ny * (cam.y - py) + nh * (cam_h - h) <= 0:
                continue
            corners = [cam.to_camera(x0 + fx * a + rx * s, y0 + fy * a + ry * s, h)
                       for a, s, h in face.points]
            points = self.project_polygon(corners)
            if points:
                pygame.draw.polygon(screen, shade(colors[face.color], face.brightness), points)

        # Glowing tail lights when braking, white lights when reversing.
        if car.braking:
            glow = self.white_glow if reversing else self.small_glow
            for s in (-9.25, 9.25):
                side, depth, _ = cam.to_camera(x0 - fx * 26 + rx * s, y0 - fy * 26 + ry * s)
                if depth > NEAR:
                    size = FOCAL * 26 / depth
                    image = self.scaled(glow, ("tail", id(glow)), size, size)
                    screen.blit(image, image.get_rect(center=self.project(side, depth, 10.5)),
                                special_flags=pygame.BLEND_RGB_ADD)
