"""
Builds the web version of Night Deliveries (playable in a browser)
==================================================================
pygbag turns a pygame game into a web page. It runs Python itself inside
the browser (Python compiled to WebAssembly), so the game's own code runs
there unchanged. This script:

  1. copies the game's code into build/night-deliveries/
  2. converts every sound to OGG, because browsers can't use the WAV files
     (done with the soundfile library; the WAVs stay as they are)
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

import soundfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "build", "night-deliveries")
CODE = ["main.py", "customers.py", "renderer3d.py", "weather.py", "traffic.py", "garage.py", "home.py",
        "audio.py", "fuel.py", "savegame.py", "ui.py"]


def copy_code():
    if os.path.exists(APP):
        shutil.rmtree(APP)
    os.makedirs(os.path.join(APP, "sounds"))
    for name in CODE:
        shutil.copy(os.path.join(ROOT, name), APP)
    print(f"copied {len(CODE)} code files")


def convert_sounds():
    """Every sounds/*.wav becomes sounds/*.ogg (Ogg Vorbis): about a tenth of the size."""
    folder = os.path.join(ROOT, "sounds")
    before = after = 0
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".wav"):
            continue
        samples, rate = soundfile.read(os.path.join(folder, name))
        target = os.path.join(APP, "sounds", name[:-4] + ".ogg")
        # (written a block at a time: on Windows, the encoder crashes if given a whole long sound at once)
        with soundfile.SoundFile(target, "w", rate, 1, format="OGG", subtype="VORBIS") as out:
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
