"""
Sound for Night Deliveries
==========================
Everything you hear: the engine, tyres and brakes, the rain and wind, the
city at night, little sounds for the game, and the car radio.

All the sounds are original: tools/make_sounds.py makes every one of them
from scratch (no recordings), so they're royalty-free. They're WAV files in
the sounds/ folder. A file can be swapped for another sound with the same
name (WAV or OGG). If a file is missing or broken, the game just carries on
without that sound, and if the computer can't play sound at all, the game
runs silently.

How it works
------------
Sounds that go on and on (the engine, the tyres, the rain, the wind, the
city) are "loops": each one plays all the time on its own channel, and
every frame its volume is turned up or down to match what's happening.
Nothing starts or stops suddenly, so nothing clicks, and a sound can never
pile up on top of itself.

  * The engine: there are seven recordings of the engine at different
    speeds (rpm). They all play at once, and only the one or two nearest
    the engine's speed are heard, blended together. The engine's speed comes
    from a pretend automatic gearbox, so you hear it rev up and change gear.
  * Tyres rumble more the faster you go, and hiss on a wet road. Brakes
    squeal when you brake hard at speed, and tyres screech when they skid.
  * Rain (light and heavy), wind and the city's hum follow the weather.
  * Now and then something happens far off (a siren, a horn, a train, a
    motorbike, the clock striking two), one at a time, from the left or right.
  * Customers "talk" in little blips while their words appear (a low,
    middle or high voice), a clock ticks in the last 10 seconds before a
    deadline, and a delivery ends with bells (plus a sparkle when you're
    early), a sad "wah-wah" when you're late, or the customer hanging up.
  * The radio streams music from a file (pygame.mixer.music), so only one
    station plays at a time.

Keys: Q radio on/off, E next station (Shift+E: back one), - and = volume,
M mute. The settings are kept in settings.json.
"""

import json
import math
import os
import random
from collections import namedtuple

import pygame

GAME_FOLDER = os.path.dirname(os.path.abspath(__file__))
SOUND_FOLDER = os.path.join(GAME_FOLDER, "sounds")
SETTINGS_PATH = os.path.join(GAME_FOLDER, "settings.json")

Station = namedtuple("Station", "frequency name style file")
STATIONS = [
    Station("88.1", "Midnight FM", "synthwave", "radio_midnight_fm"),
    Station("94.5", "Lo-Fi Lane", "lo-fi beats", "radio_lofi_lane"),
    Station("101.3", "Velvet Jazz", "late-night jazz", "radio_velvet_jazz"),
    Station("106.9", "Night Drift", "ambient", "radio_night_drift"),
]
TITLE_MUSIC = STATIONS[0].file     # played softly on the home screen

ENGINE_RPMS = (900, 1600, 2400, 3300, 4300, 5400, 6500)
IDLE_RPM = ENGINE_RPMS[0]
GEAR_RATIOS = (214, 135, 85, 54, 34)   # engine rpm for each km/h, in gears 1 to 5

# Every looping sound, and the channel it plays on (channel number = position in this list).
LOOPS = [f"engine_{rpm}" for rpm in ENGINE_RPMS] + [
    "road", "wet_road", "brakes", "skid", "other_car", "rain_light", "rain_heavy", "wind", "city"]
# Channels for sounds that play once. Each plays one sound at a time.
ONE_SHOTS = ["ambient", "thunder", "impact", "chime", "ui", "pump", "voice", "tick"]
CHANNEL_COUNT = len(LOOPS) + len(ONE_SHOTS)
FAR_OFF_SOUNDS = [("siren", 3), ("horn", 3), ("train", 2), ("motorbike", 3), ("clock", 1)]   # (name, how often)
# Customers talk in little blips: a low, middle or high voice, three "syllables" each.
VOICE_SOUNDS = [f"voice_{pitch}{n}" for pitch in ("low", "mid", "high") for n in (1, 2, 3)]
OTHER_SOUNDS = ["thunder", "pickup", "delivered", "upgrade", "bump", "crash", "static", "click", "select",
                "fuel_warning", "fuel_pump", "fuel_done", "tow", "tick", "bonus", "late", "failed"] + VOICE_SOUNDS

RADIO_LEVEL = 0.55           # the radio, compared to everything else
TITLE_LEVEL = 0.4            # the music on the home screen
DEFAULT_SETTINGS = {"volume": 0.7, "muted": False, "radio_on": False, "station": 0}


class Audio:
    def __init__(self, folder=SOUND_FOLDER, settings_path=SETTINGS_PATH, seed=None):
        self.folder = folder
        self.settings_path = settings_path
        self.rng = random.Random(seed)
        self.load_settings()
        self.working = self.start_mixer()
        self.sounds = {}
        self.missing = []
        if self.working:
            for name in LOOPS + [name for name, _ in FAR_OFF_SOUNDS] + OTHER_SOUNDS:
                self.sounds[name] = self.load(name)
        self.channels = {}
        self.levels = {name: 0.0 for name in LOOPS}     # each loop's volume right now
        self.pans = {name: 0.0 for name in LOOPS}       # -1 = left, 1 = right
        self.one_shot_levels = {name: (0.0, 0.0) for name in ONE_SHOTS}
        if self.working:
            for index, name in enumerate(LOOPS + ONE_SHOTS):
                self.channels[name] = pygame.mixer.Channel(index)
            for name in LOOPS:
                sound = self.sounds.get(name)
                if sound:
                    self.channels[name].play(sound, loops=-1)
                    self.channels[name].set_volume(0.0)
        # The engine and the pretend gearbox
        self.rpm = float(IDLE_RPM)
        self.gear = 0
        # Timers and things to keep track of
        self.brake_time = 0.0
        self.far_off_timer = self.rng.uniform(10, 25)
        self.last_far_off = None
        self.thunder_timer = self.rng.uniform(8, 20)
        self.impact_timer = 0.0
        self.watched = None              # the game being listened to (to notice deliveries etc.)
        self.last_speed = 0.0
        self.music_file = None           # the music playing now (a file name in sounds/)
        self.no_signal = False           # True if the chosen station's file is missing
        self.mode = "home"
        # Messages on screen ("Volume 70%", "Radio: 88.1 Midnight FM"...)
        self.note = ("", "")
        self.note_time = 0.0
        self.fonts = None

    # ------------------------------------------------------------------
    # Setting up
    # ------------------------------------------------------------------

    def start_mixer(self):
        """Get the sound going. Returns False if this computer can't play sound."""
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(22050, -16, 2, 512)
            pygame.mixer.set_num_channels(CHANNEL_COUNT)
            pygame.mixer.set_reserved(CHANNEL_COUNT)
            return True
        except pygame.error:
            return False

    def find(self, name):
        """The file for a sound (WAV or OGG), or None if there isn't one."""
        for extension in (".wav", ".ogg"):
            path = os.path.join(self.folder, name + extension)
            if os.path.isfile(path):
                return path
        return None

    def load(self, name):
        path = self.find(name)
        try:
            if path:
                return pygame.mixer.Sound(path)
        except (pygame.error, OSError):
            pass                           # a broken file: carry on without it
        self.missing.append(name)
        return None

    def load_settings(self):
        settings = dict(DEFAULT_SETTINGS)
        try:
            with open(self.settings_path, encoding="utf-8") as file:
                saved = json.load(file)
            if isinstance(saved, dict):
                settings.update(saved)
        except (OSError, ValueError):
            pass
        volume = settings["volume"]
        self.volume = min(1.0, max(0.0, float(volume))) if isinstance(volume, (int, float)) else 0.7
        self.muted = settings["muted"] is True
        self.radio_on = settings["radio_on"] is True
        station = settings["station"]
        self.station = station if isinstance(station, int) and 0 <= station < len(STATIONS) else 0

    def save_settings(self):
        try:
            with open(self.settings_path, "w", encoding="utf-8") as file:
                json.dump({"volume": round(self.volume, 2), "muted": self.muted,
                           "radio_on": self.radio_on, "station": self.station}, file, indent=2)
        except OSError:
            pass

    @property
    def master(self):
        return 0.0 if self.muted else self.volume

    # ------------------------------------------------------------------
    # Keys
    # ------------------------------------------------------------------

    def handle_key(self, key, driving=True):
        """Volume and mute work everywhere, the radio while driving.
        Returns True if the key was a sound key."""
        if key == pygame.K_m:
            self.muted = not self.muted
            self.show("Sound off" if self.muted else "Sound on", "Press M to turn it back on" if self.muted else "")
        elif key in (pygame.K_MINUS, pygame.K_KP_MINUS, pygame.K_EQUALS, pygame.K_PLUS, pygame.K_KP_PLUS):
            step = -0.1 if key in (pygame.K_MINUS, pygame.K_KP_MINUS) else 0.1
            self.volume = round(min(1.0, max(0.0, self.volume + step)), 2)
            self.muted = False
            self.show(f"Volume {round(self.volume * 100)}%", "volume")
            self.play_once("ui", "click", 0.5)
        elif driving and key == pygame.K_q:
            self.radio_on = not self.radio_on
            self.play_once("ui", "click", 0.5)
            self.show_station() if self.radio_on else self.show("Radio off")
        elif driving and key == pygame.K_e:
            back = pygame.key.get_mods() & pygame.KMOD_SHIFT
            if self.radio_on:
                self.station = (self.station + (-1 if back else 1)) % len(STATIONS)
            self.radio_on = True
            self.play_once("ui", "static", 0.5)          # the hiss of tuning between stations
            self.show_station()
        else:
            return False
        self.save_settings()
        return True

    def show(self, text, detail=""):
        self.note = (text, detail)
        self.note_time = 2.2

    def show_station(self):
        station = STATIONS[self.station]
        self.show(f"Radio: {station.frequency} {station.name}", station.style)

    # ------------------------------------------------------------------
    # Every frame
    # ------------------------------------------------------------------

    def update_driving(self, game, dt):
        """Match the sounds to what's happening in the game."""
        self.mode = "driving"
        self.note_time = max(0.0, self.note_time - dt)
        if not self.working:
            return
        car, weather = game.car, game.weather
        speed = abs(car.speed)
        target = {name: 0.0 for name in LOOPS}
        self.engine_sound(car, dt, target)
        wet = weather.wetness
        target["road"] = 0.5 * min(1.0, speed / 420)
        target["wet_road"] = 0.55 * wet * min(1.0, speed / 350)
        # Brakes squeal when you brake hard at speed (once you've held them a moment).
        hard = car.brake > 0.55 and speed > 90 and not car.reversing
        self.brake_time = self.brake_time + dt if hard else 0.0
        if self.brake_time > 0.15:
            target["brakes"] = 0.28 * min(1.0, speed / 260) * (1 - 0.5 * wet)
        # Tyres screech when they skid (less on a wet road: water, not rubber).
        if speed > 40 and car.skid > 0.12:
            target["skid"] = 0.55 * min(1.0, (car.skid - 0.12) / 0.6) * (1 - 0.55 * wet)
        self.nearby_traffic(game, target)
        self.weather_sounds(weather, target)
        if game.menu_open():              # in the garage or at a pump, the street sounds are muffled
            for name in target:
                target[name] *= 0.45
        self.apply(target, dt)
        self.game_events(game, speed)
        self.far_off_sounds(dt, weather)
        self.update_music()

    def update_home(self, weather, dt):
        """On the home screen: the city and the weather, and soft music."""
        self.mode = "home"
        self.note_time = max(0.0, self.note_time - dt)
        self.watched = None
        if not self.working:
            return
        target = {name: 0.0 for name in LOOPS}
        self.weather_sounds(weather, target)
        for name in target:
            target[name] *= 0.8
        self.rpm, self.gear = float(IDLE_RPM), 0
        self.apply(target, dt)
        self.far_off_sounds(dt, weather)
        self.update_music()

    def engine_sound(self, car, dt, target):
        """Work out the engine's speed (rpm), then blend the two nearest engine loops."""
        rpm = self.engine_rpm(car, dt)
        loudness = 0.32 + 0.2 * (rpm - IDLE_RPM) / (ENGINE_RPMS[-1] - IDLE_RPM) + 0.22 * car.gas
        # Out of fuel the engine is silent; running on fumes, it coughs (its power dips).
        loudness *= 0.0 if car.power <= 0 else 0.35 + 0.65 * car.power
        for loop_rpm, weight in engine_blend(rpm).items():
            target[f"engine_{loop_rpm}"] = loudness * weight

    def engine_rpm(self, car, dt):
        """A pretend automatic gearbox: the engine's speed comes from the car's
        speed and the gear. It changes up when the engine revs high (later
        when you're accelerating hard), and down when it's turning too slowly."""
        kmh = abs(car.speed) / 4
        if car.reversing:
            wanted = kmh * GEAR_RATIOS[0]
        else:
            change_up = 5600 if car.gas > 0.6 else 3000
            # (decided on the revs you can hear, so the engine audibly revs up before each change)
            if self.gear < len(GEAR_RATIOS) - 1 and min(self.rpm, kmh * GEAR_RATIOS[self.gear]) > change_up:
                self.gear += 1
            elif self.gear > 0 and kmh * GEAR_RATIOS[self.gear] < 1500:
                self.gear -= 1
            wanted = kmh * GEAR_RATIOS[self.gear]
        if kmh < 15:                       # pulling away: the engine revs before the car gets going
            wanted = max(wanted, IDLE_RPM + 2300 * car.gas)
        wanted = min(ENGINE_RPMS[-1], max(IDLE_RPM, wanted))
        self.rpm += (wanted - self.rpm) * min(1.0, dt * 12)
        return self.rpm

    def nearby_traffic(self, game, target):
        """The nearest other car, if it's close: louder the closer it is,
        from the side it's on."""
        cam = game.renderer.camera
        best = None
        for other in game.traffic.cars:
            distance = math.hypot(other.x - game.car.x, other.y - game.car.y)
            if distance < 320 and (best is None or distance < best[0]):
                best = (distance, other)
        if best:
            distance, other = best
            target["other_car"] = 0.45 * (1 - distance / 320) ** 2 * (0.4 + 0.6 * min(1.0, other.speed / 200))
            side = (other.x - cam.x) * cam.rx + (other.y - cam.y) * cam.ry
            self.pans["other_car"] = max(-0.8, min(0.8, side / 150))

    def weather_sounds(self, weather, target):
        rain = weather.rain
        target["rain_light"] = 0.5 * min(1.0, rain / 0.4) * (1 - 0.6 * max(0.0, rain - 0.4) / 0.6)
        target["rain_heavy"] = 0.65 * max(0.0, (rain - 0.3) / 0.7)
        wind = math.hypot(weather.wind_x, weather.wind_y) / 150
        target["wind"] = 0.06 + 0.22 * min(1.0, wind) + 0.08 * rain
        target["city"] = 0.28 * (1 - 0.45 * rain)       # heavy rain drowns out the city

    def apply(self, target, dt):
        """Turn each loop smoothly towards its new volume (quickly for the
        engine and tyres, slowly for the weather), then set the channels."""
        master = self.master
        for name in LOOPS:
            speed = 4.0 if name in ("rain_light", "rain_heavy", "wind", "city") else 12.0
            level = self.levels[name] + (target[name] - self.levels[name]) * min(1.0, dt * speed)
            self.levels[name] = level
            channel = self.channels.get(name)
            if channel:
                set_volume(channel, level * master, self.pans[name])
        for name, (level, pan) in self.one_shot_levels.items():
            channel = self.channels.get(name)
            if channel and channel.get_busy():
                set_volume(channel, level * master, pan)

    def play_once(self, channel_name, sound_name, volume, pan=0.0, loop=False):
        """Play a sound once (or over and over, with loop) on one of the
        one-shot channels, replacing whatever was playing on it, so sounds
        never pile up."""
        sound = self.sounds.get(sound_name)
        channel = self.channels.get(channel_name)
        if not (self.working and sound and channel):
            return False
        channel.play(sound, loops=-1 if loop else 0)
        self.one_shot_levels[channel_name] = (volume, pan)
        set_volume(channel, volume * self.master, pan)
        return True

    def game_events(self, game, speed):
        """Little sounds for things that happen in the game."""
        car = game.car
        fuel = game.fuel
        if game is not self.watched:       # a new game: start counting from now
            self.watched = game
            self.counts = (game.reputation.results, game.has_package, game.garage.upgrades_owned(),
                           game.traffic.bumps, fuel.warnings, fuel.fills, fuel.tows)
            self.last_speed = speed
            self.last_place = (car.x, car.y)
            self.last_tick = None
            self.chat, self.next_blip = None, 0
            return
        results, had_package, owned, bumps, warnings, fills, tows = self.counts
        self.customer_sounds(game)
        # Fuel: a chime for each warning, the pump humming while fuel flows,
        # a clunk when it's done, and the tow truck.
        if fuel.warnings > warnings:
            self.play_once("ui", "fuel_warning", 0.7)
        pump = self.channels.get("pump")
        if fuel.pumping > 0 and pump and not pump.get_busy():
            self.play_once("pump", "fuel_pump", 0.45, loop=True)
        elif fuel.pumping <= 0 and pump and pump.get_busy() and self.one_shot_levels["pump"][0] > 0:
            pump.stop()
            self.one_shot_levels["pump"] = (0.0, 0.0)
        if fuel.fills > fills:
            self.play_once("chime", "fuel_done", 0.6)
        if fuel.tows > tows:
            self.play_once("impact", "tow", 0.6)
        if game.reputation.results > results:
            # A delivery finished: the till and bells (and a sparkle when early), a sad
            # "wah-wah" when late, or the customer hanging up when it failed.
            grade = game.reputation.last.grade
            if grade == "failed":
                self.play_once("chime", "failed", 0.55)
            elif grade in ("late", "very_late"):
                self.play_once("chime", "late", 0.6)
            else:
                self.play_once("chime", "delivered", 0.7)
                if grade == "early":
                    self.play_once("ui", "bonus", 0.45)
        elif game.has_package and not had_package:
            self.play_once("chime", "pickup", 0.6)
        if game.garage.upgrades_owned() > owned:
            self.play_once("chime", "upgrade", 0.7)
        # A bump: another car, or a wall (lots of speed lost at once without
        # braking hard). Not when the car was moved somewhere else (reset, or towed).
        self.impact_timer = max(0.0, self.impact_timer - 1 / 60)
        lost = self.last_speed - speed
        jumped = math.hypot(car.x - self.last_place[0], car.y - self.last_place[1]) > 60
        hit_wall = lost > 110 and car.brake < 0.5 and not jumped
        if (game.traffic.bumps > bumps or hit_wall) and self.impact_timer <= 0:
            self.play_once("impact", "crash" if lost > 220 else "bump", min(1.0, 0.4 + lost / 400))
            self.impact_timer = 0.4
        self.counts = (game.reputation.results, game.has_package, game.garage.upgrades_owned(),
                       game.traffic.bumps, fuel.warnings, fuel.fills, fuel.tows)
        self.last_speed = speed
        self.last_place = (car.x, car.y)

    def customer_sounds(self, game):
        """A clock ticking in the last 10 seconds before a deadline (a little
        louder each second), and the customer's voice while they talk: a blip
        every few letters, in their own voice (low, middle or high)."""
        left = game.time_left()
        if left is not None and 0 < left <= 10:
            second = math.ceil(left)
            if second != self.last_tick:
                self.last_tick = second
                self.play_once("tick", "tick", 0.3 + 0.04 * (10 - second))
        else:
            self.last_tick = None
        chat = game.chat
        if chat is not self.chat:            # someone new is talking
            self.chat, self.next_blip = chat, 0
        if chat is not None and chat.talking:
            letters = int(chat.letters)
            if letters >= self.next_blip:
                self.next_blip = letters + self.rng.randint(2, 4)
                if chat.words[letters].isalpha():
                    name = f"voice_{chat.voice}{self.rng.randint(1, 3)}"
                    self.play_once("voice", name, self.rng.uniform(0.22, 0.3))

    def far_off_sounds(self, dt, weather):
        """Every so often, one sound far off in the city, from the left or
        right (never two at once, and never the same one twice in a row).
        Thunder rolls now and then in heavy rain."""
        self.far_off_timer -= dt
        if self.far_off_timer <= 0:
            self.far_off_timer = self.rng.uniform(20, 45)
            if not self.channels["ambient"].get_busy():
                choices = [(name, often) for name, often in FAR_OFF_SOUNDS
                           if name != self.last_far_off and self.sounds.get(name)]
                if choices:
                    names, weights = zip(*choices)
                    name = self.rng.choices(names, weights)[0]
                    self.play_once("ambient", name, self.rng.uniform(0.25, 0.45), self.rng.uniform(-0.8, 0.8))
                    self.last_far_off = name
        if weather.rain > 0.65:
            self.thunder_timer -= dt
            if self.thunder_timer <= 0:
                self.thunder_timer = self.rng.uniform(18, 45)
                self.play_once("thunder", "thunder", self.rng.uniform(0.35, 0.6), self.rng.uniform(-0.6, 0.6))

    # ------------------------------------------------------------------
    # The radio (and the home screen's music)
    # ------------------------------------------------------------------

    def wanted_music(self):
        if self.mode == "home":
            return TITLE_MUSIC
        return STATIONS[self.station].file if self.radio_on else None

    def update_music(self):
        wanted = self.wanted_music()
        if wanted != self.music_file:
            self.music_file = wanted
            self.no_signal = False
            if wanted is None:
                pygame.mixer.music.fadeout(500)
            else:
                path = self.find(wanted)
                try:
                    if path is None:
                        raise pygame.error("missing")
                    pygame.mixer.music.load(path)
                    pygame.mixer.music.play(-1)
                except pygame.error:
                    pygame.mixer.music.stop()
                    self.no_signal = True          # no file for this station: nothing but static
        level = TITLE_LEVEL if self.mode == "home" else RADIO_LEVEL
        pygame.mixer.music.set_volume(level * self.master)

    # ------------------------------------------------------------------
    # On screen
    # ------------------------------------------------------------------

    def draw(self, screen, driving=True):
        """The radio's display while it's on (or "Sound off" when muted), and
        a message for a moment after changing the volume or the station."""
        if self.fonts is None:
            self.fonts = (pygame.font.SysFont("consolas,couriernew,arial", 16, bold=True),
                          pygame.font.SysFont("consolas,couriernew,arial", 14))
        bold, small = self.fonts
        width, height = screen.get_size()
        if driving and (self.muted or self.radio_on):
            if self.muted:
                lines = [("Sound off", (255, 120, 110)), ("M: turn it back on", (165, 165, 180))]
            else:
                station = STATIONS[self.station]
                lines = [(f"{station.frequency}  {station.name}", (255, 200, 80)),
                         ("No signal" if self.no_signal else station.style, (165, 165, 180))]
            images = [bold.render(lines[0][0], True, lines[0][1]), small.render(lines[1][0], True, lines[1][1])]
            box = pygame.Rect(0, 0, max(i.get_width() for i in images) + 52, 48)
            box.bottomright = (width - 14, height - 148)
            panel = pygame.Surface(box.size, pygame.SRCALPHA)
            panel.fill((0, 0, 0, 170))
            screen.blit(panel, box)
            draw_radio_icon(screen, (box.left + 20, box.centery), lines[0][1], self.muted)
            screen.blit(images[0], (box.left + 40, box.top + 6))
            screen.blit(images[1], (box.left + 40, box.top + 26))
        if self.note_time > 0:
            text, detail = self.note
            image = bold.render(text, True, (240, 240, 245))
            box = image.get_rect(midbottom=(width // 2, height - 44)).inflate(30, 14)
            if detail == "volume":
                box.width += 110
            elif detail:
                extra = small.render(detail, True, (165, 165, 180))
                box.width = max(box.width, extra.get_width() + 30)
                box.height += 18
            box.centerx = width // 2
            panel = pygame.Surface(box.size, pygame.SRCALPHA)
            panel.fill((0, 0, 0, int(190 * min(1.0, self.note_time * 2))))
            screen.blit(panel, box)
            screen.blit(image, (box.left + 15, box.top + 7))
            if detail == "volume":           # a bar showing the volume
                bar = pygame.Rect(box.right - 115, box.centery - 5, 100, 10)
                pygame.draw.rect(screen, (60, 62, 72), bar)
                pygame.draw.rect(screen, (70, 225, 255), (bar.x, bar.y, int(100 * self.volume), 10))
            elif detail:
                screen.blit(extra, (box.left + 15, box.top + 27))


def engine_blend(rpm):
    """How loud each engine loop should be for this rpm: the two nearest
    loops, blended so the total loudness stays the same ("equal power")."""
    if rpm <= ENGINE_RPMS[0]:
        return {ENGINE_RPMS[0]: 1.0}
    if rpm >= ENGINE_RPMS[-1]:
        return {ENGINE_RPMS[-1]: 1.0}
    for low, high in zip(ENGINE_RPMS, ENGINE_RPMS[1:]):
        if low <= rpm <= high:
            t = (rpm - low) / (high - low)
            return {low: math.cos(t * math.pi / 2), high: math.sin(t * math.pi / 2)}
    return {}


def set_volume(channel, volume, pan=0.0):
    """Set a channel's volume, a bit more to the left (pan < 0) or right (pan > 0)."""
    volume = max(0.0, min(1.0, volume))
    if pan == 0 or volume == 0:
        channel.set_volume(volume)         # (one value: the same in both speakers, no panning)
    else:
        channel.set_volume(volume * min(1.0, 1 - pan), volume * min(1.0, 1 + pan))


def draw_radio_icon(screen, center, color, muted):
    """A little radio (or a crossed-out speaker when the sound is off)."""
    x, y = center
    if muted:
        pygame.draw.polygon(screen, color, [(x - 9, y - 4), (x - 4, y - 4), (x + 2, y - 10), (x + 2, y + 10),
                                            (x - 4, y + 4), (x - 9, y + 4)])
        pygame.draw.line(screen, color, (x + 5, y - 5), (x + 11, y + 5), 2)
        pygame.draw.line(screen, color, (x + 11, y - 5), (x + 5, y + 5), 2)
    else:
        pygame.draw.rect(screen, color, (x - 11, y - 6, 22, 15), 2, border_radius=3)
        pygame.draw.circle(screen, color, (x - 4, y + 1), 3, 1)
        pygame.draw.line(screen, color, (x + 2, y - 2), (x + 7, y - 2), 1)
        pygame.draw.line(screen, color, (x + 2, y + 3), (x + 7, y + 3), 1)
        pygame.draw.line(screen, color, (x - 8, y - 6), (x + 6, y - 13), 2)    # the aerial
