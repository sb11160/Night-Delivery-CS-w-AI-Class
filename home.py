"""
The home screen for Night Deliveries
====================================
It appears whenever the game starts, and when you press Esc while driving.

  * CityBackdrop - the city behind the menu, live: a camera glides slowly
                   round a loop of streets at night, past the traffic, the
                   traffic lights and the garage, in whatever the weather is
  * HomeScreen   - the title and three buttons: Continue (load your saved
                   game), New Game and Quit. If a new game would replace a
                   saved one, it asks first.

What the buttons do is up to the App in main.py: HomeScreen.handle_event
just says which one was chosen.
"""

import math
from types import SimpleNamespace

import pygame

from renderer3d import CarLights
from savegame import saved_when, summary
from ui import TextCache, glass_panel, neon_frame, neon_text

TITLE_COLOR = (255, 190, 70)       # warm neon, like the game's title
NEON = (70, 225, 255)
NEON_PINK = (255, 80, 200)
TEXT = (225, 225, 235)
DIM_TEXT = (150, 152, 170)
OFF_TEXT = (90, 92, 108)           # a button you can't use
SELECTED_TEXT = (255, 200, 80)

CHOOSE_KEYS = (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE)


# ----------------------------------------------------------------------------
# The city behind the menu
# ----------------------------------------------------------------------------

class CityBackdrop:
    """The real city, carrying on at night, seen from a camera gliding
    slowly round a loop of streets (with rounded corners at the crossroads).
    The camera floats over the middle of the road, so it never gets in the
    traffic's way, and the traffic doesn't stop for it."""

    LOOP = [(4, 1), (4, 3), (1, 3), (1, 1)]   # the crossroads it goes round (col, row)
    SPEED = 80                                # pixels per second: a slow cruise
    CORNER = 70                               # how round the corners are

    def __init__(self, game, cell, road_w):
        self.game = game                      # a Game that never saves, just for the view
        half = road_w / 2
        points = [(i * cell + half, j * cell + half) for i, j in self.LOOP]
        self.segments = make_loop(points, self.CORNER)
        self.length = sum(segment[-1] for segment in self.segments)
        # Start on the road where the player starts, with the garage up ahead.
        self.distance = 280
        self.respawn_timer = 0.0
        self.lights = CarLights(0.0, 0.0, False)   # there's no player car to light anything
        self.place_camera()

    def pose(self, distance):
        """Where the camera is on the loop, and which way it faces: (x, y, hx, hy)."""
        distance %= self.length
        for segment in self.segments:
            if distance <= segment[-1]:
                return segment_pose(segment, distance)
            distance -= segment[-1]
        return segment_pose(self.segments[-1], self.segments[-1][-1])

    def place_camera(self):
        x, y, hx, hy = self.pose(self.distance)
        cam = self.game.renderer.camera
        cam.x, cam.y = x, y
        cam.set_angle(math.degrees(math.atan2(-hy, hx)))

    def update(self, dt):
        game = self.game
        game.time += dt
        self.distance = (self.distance + self.SPEED * dt) % self.length
        self.place_camera()
        cam = game.renderer.camera
        game.weather.update(dt)
        game.traffic.update(dt, None, None, cam, game.weather.rain)
        # Now and then, cars that have wandered far away are moved to a road
        # near the camera (out of sight), so there's always some traffic about.
        self.respawn_timer += dt
        if self.respawn_timer > 0.5:
            self.respawn_timer = 0.0
            focus = SimpleNamespace(x=cam.x + cam.fx * 300, y=cam.y + cam.fy * 300)
            game.traffic.respawn_far_cars(focus, cam)
        game.rain.update(dt, game.weather, cam, self.SPEED)

    def draw(self, screen):
        game = self.game
        game.renderer.draw_on(screen, None, None, game.time, self.lights, game.weather, game.rain,
                              (game.traffic, game.garage, game.fuel))


def make_loop(points, radius):
    """A closed path through the crossroads in `points`: straight along the
    roads, with a quarter circle at each corner. Each piece is
    ("line", start, direction, length) or ("arc", centre, u, v, radius, length)."""
    segments = []
    count = len(points)
    for k in range(count):
        (x0, y0), (x1, y1), (x2, y2) = points[k - 1], points[k], points[(k + 1) % count]
        din = unit(x1 - x0, y1 - y0)
        dout = unit(x2 - x1, y2 - y1)
        start = (x0 + din[0] * radius, y0 + din[1] * radius)
        end = (x1 - din[0] * radius, y1 - din[1] * radius)
        segments.append(("line", start, din, math.hypot(end[0] - start[0], end[1] - start[1])))
        centre = (end[0] + dout[0] * radius, end[1] + dout[1] * radius)
        u = ((end[0] - centre[0]) / radius, (end[1] - centre[1]) / radius)
        segments.append(("arc", centre, u, din, radius, radius * math.pi / 2))
    return segments


def unit(dx, dy):
    length = math.hypot(dx, dy)
    return dx / length, dy / length


def segment_pose(segment, distance):
    """Position and heading (x, y, hx, hy) at `distance` along one piece of the loop."""
    if segment[0] == "line":
        _, (x, y), (dx, dy), _ = segment
        return x + dx * distance, y + dy * distance, dx, dy
    _, (cx, cy), (ux, uy), (vx, vy), radius, _ = segment
    a = distance / radius
    c, s = math.cos(a), math.sin(a)
    return (cx + radius * (c * ux + s * vx), cy + radius * (c * uy + s * vy),
            -s * ux + c * vx, -s * uy + c * vy)


# ----------------------------------------------------------------------------
# The menu
# ----------------------------------------------------------------------------

class HomeScreen:
    OPTIONS = ("continue", "new", "quit")
    NAMES = {"continue": "CONTINUE", "new": "NEW GAME", "quit": "QUIT"}

    def __init__(self, save_file, backdrop, size):
        self.save_file = save_file
        self.backdrop = backdrop
        self.width, self.height = size
        self.time = 0.0
        self.loading = None            # e.g. "Loading your game..." while the game is being set up
        def font(size, bold=False):
            return pygame.font.SysFont("consolas,couriernew,arial", size, bold=bold)
        self.text = TextCache({"name": font(30, True), "info": font(15), "small": font(14),
                               "dialog": font(18), "button": font(19, True)})
        # A crisp title with a deep orange glow round it.
        self.title = neon_text(font(66, True), "NIGHT DELIVERIES", TITLE_COLOR, 2, (150, 60, 10))
        self.dialog_title = neon_text(font(30, True), "START A NEW GAME?", NEON_PINK)
        self.shade = make_shade(self.width, self.height)
        self.buttons, self.yes_rect, self.no_rect = [], None, None
        self.refresh()

    def refresh(self):
        """Look at the save file again (it changes while you play)."""
        self.saved = self.save_file.load()
        self.selected = 0 if self.saved is not None else 1
        self.confirming = False        # True while asking "start a new game?"
        self.confirm_yes = False       # which answer is picked (No, to be safe)
        self.loading = None

    def available(self, option):
        """Continue is only there if there's a saved game to continue."""
        return option != "continue" or self.saved is not None

    def update(self, dt):
        self.time += dt
        self.backdrop.update(dt)

    # ------------------------------------------------------------------
    # Keys and mouse
    # ------------------------------------------------------------------

    def handle_event(self, event):
        """Returns "continue", "new" or "quit" once the player has chosen, otherwise None."""
        if self.loading:
            return None
        if self.confirming:
            return self.handle_question(event)
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_UP, pygame.K_w):
                self.move(-1)
            elif event.key in (pygame.K_DOWN, pygame.K_s):
                self.move(1)
            elif event.key in CHOOSE_KEYS:
                return self.choose(self.OPTIONS[self.selected])
            elif event.key == pygame.K_ESCAPE:
                return "quit"
        elif event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
            for index, rect in enumerate(self.buttons):
                option = self.OPTIONS[index]
                if rect.collidepoint(event.pos) and self.available(option):
                    self.selected = index
                    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        return self.choose(option)
        return None

    def move(self, step):
        """Pick the next button up or down, skipping one you can't use."""
        index = self.selected
        for _ in self.OPTIONS:
            index = (index + step) % len(self.OPTIONS)
            if self.available(self.OPTIONS[index]):
                self.selected = index
                return

    def choose(self, option):
        if not self.available(option):
            return None
        if option == "new" and self.saved is not None:
            self.confirming, self.confirm_yes = True, False   # ask first: it would replace the save
            return None
        return option

    def handle_question(self, event):
        """The "start a new game?" question: Yes starts one, No goes back."""
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_a, pygame.K_d, pygame.K_TAB,
                             pygame.K_UP, pygame.K_DOWN, pygame.K_w, pygame.K_s):
                self.confirm_yes = not self.confirm_yes
            elif event.key == pygame.K_y:
                return self.answer(True)
            elif event.key in (pygame.K_n, pygame.K_ESCAPE, pygame.K_BACKSPACE):
                return self.answer(False)
            elif event.key in CHOOSE_KEYS:
                return self.answer(self.confirm_yes)
        elif event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN) and self.yes_rect:
            for answer, rect in ((True, self.yes_rect), (False, self.no_rect)):
                if rect.collidepoint(event.pos):
                    self.confirm_yes = answer
                    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        return self.answer(answer)
        return None

    def answer(self, yes):
        self.confirming = False
        return "new" if yes else None

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------

    def draw(self, screen):
        self.backdrop.draw(screen)
        screen.blit(self.shade, (0, 0))

        # The title in warm neon (old neon flickers now and then).
        title = self.title
        if flicker(self.time):
            title = title.copy()
            title.fill((120, 120, 120), special_flags=pygame.BLEND_RGB_MULT)
        screen.blit(title, (40, 52), special_flags=pygame.BLEND_RGB_ADD)
        screen.blit(self.text("info", "Deliver packages across the city at 2 AM, in any weather.", NEON),
                    (64, 150))
        for grow, strength in ((3, 0.2), (1, 0.45), (0, 1.0)):
            color = tuple(int(c * strength) for c in NEON)
            pygame.draw.line(screen, color, (64, 182 - grow), (560, 182 - grow), 1)
            pygame.draw.line(screen, color, (64, 182 + grow), (560, 182 + grow), 1)

        # The three buttons.
        self.buttons = []
        for index, option in enumerate(self.OPTIONS):
            rect = pygame.Rect(56, 226 + index * 96, 540, 78)
            self.buttons.append(rect)
            self.draw_button(screen, rect, option, index == self.selected)

        screen.blit(self.text("small", "W/S or arrows: choose   Enter: select   M: mute   - =: volume   "
                                       "Esc: quit", DIM_TEXT), (64, self.height - 40))
        note = self.text("small", "Your progress is saved automatically", DIM_TEXT)
        screen.blit(note, note.get_rect(bottomright=(self.width - 24, self.height - 26)))

        if self.confirming:
            self.draw_question(screen)
        if self.loading:
            self.draw_loading(screen)

    def draw_button(self, screen, rect, option, selected):
        usable = self.available(option)
        if selected:
            glass_panel(screen, rect, 200)
            pulse = 0.8 + 0.2 * math.sin(self.time * 4)
            neon_frame(screen, rect, tuple(int(c * pulse) for c in NEON), 10)
            x, y = rect.left + 22, rect.top + 20       # a little arrow pointing at it
            pygame.draw.polygon(screen, SELECTED_TEXT, [(x, y), (x + 12, y + 9), (x, y + 18)])
        color = SELECTED_TEXT if selected else (TEXT if usable else OFF_TEXT)
        screen.blit(self.text("name", self.NAMES[option], color), (rect.left + 46, rect.top + 10))

        if option == "continue":
            if self.saved is not None:
                info = summary(self.saved)
                when = self.text("small", saved_when(self.saved), DIM_TEXT)       # (on the right, by the name)
                screen.blit(when, when.get_rect(topright=(rect.right - 20, rect.top + 20)))
            elif self.save_file.problem:
                info = self.save_file.problem
            else:
                info = "No saved game yet"
        elif option == "new":
            info = "Start again with $0, a car with no upgrades and no deliveries"
        else:
            info = "Close the game"
        screen.blit(self.text("info", info, TEXT if selected else (DIM_TEXT if usable else OFF_TEXT)),
                    (rect.left + 46, rect.top + 48))

    def draw_question(self, screen):
        """"Start a new game?" in a box in the middle of the screen."""
        dim = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 150))
        screen.blit(dim, (0, 0))
        panel = pygame.Rect(0, 0, 640, 280)
        panel.center = (self.width // 2, self.height // 2)
        glass_panel(screen, panel, 238)
        neon_frame(screen, panel, NEON_PINK, 12)
        screen.blit(self.dialog_title, self.dialog_title.get_rect(midtop=(panel.centerx, panel.top + 8)),
                    special_flags=pygame.BLEND_RGB_ADD)
        lines = [("Your saved game will be replaced:", TEXT),
                 (summary(self.saved) if self.saved else "", SELECTED_TEXT),
                 ("This can't be undone.", DIM_TEXT)]
        for i, (words, color) in enumerate(lines):
            image = self.text("dialog", words, color)
            screen.blit(image, image.get_rect(midtop=(panel.centerx, panel.top + 78 + i * 30)))

        self.yes_rect = pygame.Rect(0, 0, 250, 52)
        self.no_rect = pygame.Rect(0, 0, 250, 52)
        self.yes_rect.bottomright = (panel.centerx - 14, panel.bottom - 26)
        self.no_rect.bottomleft = (panel.centerx + 14, panel.bottom - 26)
        for answer, rect, words, color in ((True, self.yes_rect, "YES, START OVER  (Y)", NEON_PINK),
                                           (False, self.no_rect, "NO, GO BACK  (N)", NEON)):
            picked = answer == self.confirm_yes
            pygame.draw.rect(screen, tuple(c // 5 for c in color) if picked else (12, 14, 22), rect,
                             border_radius=8)
            pygame.draw.rect(screen, color, rect, 3 if picked else 1, border_radius=8)
            image = self.text("button", words, color if picked else DIM_TEXT)
            screen.blit(image, image.get_rect(center=rect.center))

    def draw_loading(self, screen):
        image = self.text("dialog", self.loading, TEXT)
        box = image.get_rect(center=(self.width // 2, self.height - 110)).inflate(40, 20)
        glass_panel(screen, box, 220)
        neon_frame(screen, box, NEON, 8)
        screen.blit(image, image.get_rect(center=box.center))


def make_shade(width, height):
    """Darkens the left of the screen (behind the writing) and the bottom
    edge, fading out towards the middle, so the city still shows through."""
    shade = pygame.Surface((width, height), pygame.SRCALPHA)
    for x in range(0, 720, 4):
        alpha = int(215 * (1 - x / 720) ** 1.4)
        shade.fill((4, 5, 12, alpha), (x, 0, 4, height))
    for y in range(80):
        bottom = pygame.Surface((width, 1), pygame.SRCALPHA)
        bottom.fill((4, 5, 12, int(150 * (y / 80) ** 2)))
        shade.blit(bottom, (0, height - 80 + y))
    return shade


def flicker(time):
    """True for a moment now and then, like an old neon sign."""
    wave = math.sin(time * 9.0) + math.sin(time * 5.3 + 1.0) + math.sin(time * 1.7 + 2.0)
    return wave > 2.55
