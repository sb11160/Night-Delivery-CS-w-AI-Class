"""
Builds the web version of Night Deliveries (playable in a browser)
==================================================================
pygbag turns a pygame game into a web page. It runs Python itself inside
the browser (Python compiled to WebAssembly), so the game's own code runs
there unchanged. This script:

  1. copies the game's code into build/night-deliveries/
  2. converts every sound to OGG, because browsers can't use the WAV files
     (done with the soundfile library; the WAVs stay as they are). The
     sounds are also changed from 22,050 to 48,000 samples a second, the
     rate browsers play at (see convert_sounds)
  3. draws a small icon for the browser tab
  4. runs pygbag, which packs it all into build/night-deliveries/build/web/:
     an index.html page and the game in a .apk file (really a zip file)

That folder is what goes on the website (GitHub Pages, on the gh-pages branch).

Run it with:      python tools/build_web.py
Try it locally:   python -m pygbag build/night-deliveries   (then open http://localhost:8000)
It needs:         pip install pygbag soundfile
"""

import os
import shutil
import subprocess
import sys

import numpy
import soundfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "build", "night-deliveries")
CODE = ["main.py", "customers.py", "renderer3d.py", "weather.py", "traffic.py", "garage.py", "home.py",
        "audio.py", "fuel.py", "savegame.py", "ui.py"]
WEB_RATE = 48000      # samples a second: what browsers play at (main.py opens the sound at this rate)
OGG_LEVEL = 0.2       # OGG compression: 0 = best quality, 1 = smallest file (0.2 keeps the rain's detail)

sys.path.insert(0, ROOT)
from audio import LOOPS     # noqa: E402  (the sounds that repeat over and over)

REPEATING = set(LOOPS) | {"fuel_pump"}    # (and the radio stations, whose names start with "radio_")


def resample(samples, rate, repeats):
    """The sound at WEB_RATE samples a second, done with a Fourier transform
    (FFT): the sound is turned into the list of pitches it's made of, and
    rebuilt from them at the new rate. That adds no new pitches at all,
    unlike the quick stretching a browser does as it plays, which adds a
    faint hiss of high, false pitches (that's what sounded like static).
    For a sound that repeats, the FFT treats it as going round and round, so
    its end still joins its start perfectly."""
    count = len(samples)
    if not repeats:
        samples = numpy.concatenate([samples, numpy.zeros(4096)])   # (room, so the end doesn't wrap round)
    spectrum = numpy.fft.rfft(samples)
    spectrum[-1] = 0                     # (the very highest pitch: nothing should be there)
    size = round(len(samples) * WEB_RATE / rate)
    out = numpy.fft.irfft(spectrum, size) * (size / len(samples))
    return out[:round(count * WEB_RATE / rate)]


def copy_code():
    if os.path.exists(APP):
        shutil.rmtree(APP)
    os.makedirs(os.path.join(APP, "sounds"))
    for name in CODE:
        shutil.copy(os.path.join(ROOT, name), APP)
    print(f"copied {len(CODE)} code files")


def convert_sounds():
    """Every sounds/*.wav becomes sounds/*.ogg (Ogg Vorbis), at 48,000 samples a second."""
    folder = os.path.join(ROOT, "sounds")
    before = after = 0
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".wav"):
            continue
        samples, rate = soundfile.read(os.path.join(folder, name))
        base = name[:-4]
        samples = resample(samples, rate, base in REPEATING or base.startswith("radio_"))
        # Rebuilt sharp sounds (raindrops) can peak a little higher than before. A sound
        # file can't go past 1, and clipping the peaks off would crackle, so turn it down a touch.
        peak = numpy.abs(samples).max()
        if peak > 0.98:
            samples *= 0.98 / peak
            print(f"  {base}: turned down {20 * numpy.log10(peak / 0.98):.1f} dB (so it never clips)")
        target = os.path.join(APP, "sounds", base + ".ogg")
        # (written a block at a time: on Windows, the encoder crashes if given a whole long sound at once)
        with soundfile.SoundFile(target, "w", WEB_RATE, 1, format="OGG", subtype="VORBIS",
                                 compression_level=OGG_LEVEL) as out:
            for start in range(0, len(samples), 4096):
                out.write(samples[start:start + 4096])
        before += os.path.getsize(os.path.join(folder, name))
        after += os.path.getsize(target)
    print(f"sounds: {before / 1e6:.1f} MB of WAV -> {after / 1e6:.1f} MB of OGG")


def make_icon():
    """A 32x32 icon: an orange streetlight-coloured crescent moon on the night sky."""
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    import pygame
    pygame.init()
    icon = pygame.Surface((32, 32))
    icon.fill((9, 11, 20))
    pygame.draw.circle(icon, (255, 200, 80), (16, 16), 11)
    pygame.draw.circle(icon, (9, 11, 20), (21, 12), 10)
    pygame.image.save(icon, os.path.join(APP, "favicon.png"))


def run_pygbag():
    # (run from inside the app's folder, so pygbag finds our favicon.png there)
    command = [sys.executable, "-m", "pygbag", "--build", "--title", "Night Deliveries",
               "--width", "1024", "--height", "720", "--package", "web.night.deliveries", "."]
    subprocess.run(command, check=True, cwd=APP)
    web = os.path.join(APP, "build", "web")
    for name in sorted(os.listdir(web)):
        print(f"  {name}: {os.path.getsize(os.path.join(web, name)) / 1e6:.1f} MB")
    print("built:", web)


if __name__ == "__main__":
    copy_code()
    convert_sounds()
    make_icon()
    run_pygbag()
