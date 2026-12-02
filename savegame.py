"""
Saved games for Night Deliveries
================================
Your progress is kept in a JSON file, savegame.json, in the game's folder.
JSON is plain text, so you can open the file and read it. It holds:

  * your money, the deliveries you've completed and the money you've earned
  * your reputation, how your deliveries went (early, on time, late...),
    your best streak, and the customers you've delivered to before
  * the upgrades you've bought at the garage (and what you've spent there)
  * the job you're doing (its kind and customer), whether the package is
    already in the car, and how long the customer has been waiting
  * the jobs on offer
  * where your car is, and how long you've played
  * whether the headlights are on, and the weather you picked (or "auto")

Game.save_data() and Game.load_save() in main.py turn the game into this
dictionary and back again. This file only reads and writes it.

The game saves by itself: after every delivery (and failed delivery), after
buying an upgrade, when you take, pick up or cancel a job, when you go back
to the home screen or close the window, and every minute while you drive.

In the web version (playing in a browser), there's no folder to save in, so
the same JSON is kept in the browser's own storage ("localStorage") instead.
"""

import datetime
import json
import os
import sys

SAVE_VERSION = 1
DEFAULT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "savegame.json")
IN_BROWSER = sys.platform == "emscripten"      # the web version (pygbag runs Python in the browser)
BROWSER_KEY = "night-deliveries-save"


def browser_storage():
    """The browser's localStorage in the web version (None anywhere else)."""
    if not IN_BROWSER:
        return None
    try:
        import platform
        return platform.window.localStorage
    except Exception:
        return None


class SaveFile:
    """The save file: reading it, and writing it safely."""

    def __init__(self, path=DEFAULT_PATH):
        self.path = path
        self.problem = None      # why the last load failed, if the file exists but couldn't be read
        self.storage = browser_storage() if path == DEFAULT_PATH else None

    def read_text(self):
        """The save's JSON text (raises FileNotFoundError if there's no save)."""
        if self.storage is not None:
            text = self.storage.getItem(BROWSER_KEY)
            if text is None or str(text) in ("", "null", "undefined"):
                raise FileNotFoundError(BROWSER_KEY)
            return str(text)
        with open(self.path, encoding="utf-8") as file:
            return file.read()

    def load(self):
        """The saved progress as a dictionary, or None if there is no save
        (or it couldn't be read: then `problem` says why)."""
        self.problem = None
        try:
            data = json.loads(self.read_text())
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            self.problem = "The saved game is damaged and couldn't be loaded."
            return None
        if not isinstance(data, dict) or not isinstance(data.get("version"), int):
            self.problem = "The saved game is damaged and couldn't be loaded."
            return None
        return data

    def save(self, data):
        """Write the progress to the file. It's written to a temporary file
        first, which then replaces the old save in one go, so if the game
        crashed halfway through saving, the old save would still be there.
        (Raises OSError if the file can't be written.)"""
        data = dict(data, version=SAVE_VERSION,
                    saved_at=datetime.datetime.now().isoformat(timespec="seconds"))
        if self.storage is not None:
            self.storage.setItem(BROWSER_KEY, json.dumps(data))
            return data
        temporary = self.path + ".tmp"
        with open(temporary, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=2)
        os.replace(temporary, self.path)
        return data

    def delete(self):
        if self.storage is not None:
            self.storage.removeItem(BROWSER_KEY)
        elif os.path.exists(self.path):
            os.remove(self.path)


def summary(data):
    """A few words about a save, e.g. "$435 · 12 deliveries · 5 upgrades · reputation 62"."""
    upgrades = data.get("upgrades")
    owned = sum(v for v in upgrades.values() if isinstance(v, int)) if isinstance(upgrades, dict) else 0
    deliveries = data.get("deliveries", 0)
    words = (f"${data.get('money', 0)} · {deliveries} deliver{'y' if deliveries == 1 else 'ies'} · "
             f"{owned} upgrade{'' if owned == 1 else 's'}")
    reputation = data.get("reputation")
    if isinstance(reputation, dict) and isinstance(reputation.get("value"), int):
        words += f" · reputation {reputation['value']}"
    return words


def saved_when(data, now=None):
    """When the game was saved, e.g. "saved today at 22:41" or "saved 28 Nov at 09:05"."""
    try:
        when = datetime.datetime.fromisoformat(data["saved_at"])
    except (KeyError, TypeError, ValueError):
        return ""
    now = now or datetime.datetime.now()
    if when.date() == now.date():
        day = "today"
    elif when.date() == (now - datetime.timedelta(days=1)).date():
        day = "yesterday"
    else:
        day = when.strftime("%d %b").lstrip("0")
    return f"saved {day} at {when:%H:%M}"
