"""Reads settings.txt, next to this file, and creates it with the defaults the first time."""
import tomllib
from pathlib import Path

FOLDER = Path(__file__).resolve().parent
FILE = FOLDER / "settings.txt"
DEFAULTS = '''\
# Settings for Subtitles to Chromecast.
# Change a value, save, and start the launcher again. Delete this file to get the defaults back.

# Folders to look for videos in, including their subfolders. "." is the folder this file is in.
# Example: folders = [".", "~/Movies/Series", "/Volumes/My disk/Films"]
folders = ["."]

# The TV to use: part of its name, or its IP address. "" uses the only one, or asks.
tv = ""

# Subtitle to suggest: a language such as "eng", "en" or "English", or "none". "" suggests the first one.
subtitle = ""

# Size of the subtitles. 1.0 is normal, 1.5 is half as big again.
subtitle_size = 1.0

# How many seconds the left and right arrows jump.
jump = 30

# Where your browser saves downloads, for Search online. "" is the normal Downloads folder.
downloads = ""
'''

folders, tv, subtitle, subtitle_size, jump, downloads = [FOLDER], "", "", 1.0, 30, None


def path(text):
    try:
        return (FOLDER / Path(text).expanduser()).resolve()
    except RuntimeError:  # an unknown user after ~
        raise ValueError(f"names a folder that doesn't exist: {text}")


def load():
    """Read the settings into this module. Raises ValueError, with a message for the user, if one is wrong."""
    global folders, tv, subtitle, subtitle_size, jump, downloads
    try:
        with FILE.open("x", encoding="utf-8") as f:
            f.write(DEFAULTS)
    except OSError:
        pass  # it exists, or this folder can't be written to
    try:
        text = FILE.read_text(encoding="utf-8-sig") if FILE.exists() else ""
        # Some editors turn straight quotes into curly ones.
        found = tomllib.loads(text.translate(str.maketrans("“”„", '"""')))
    except tomllib.TOMLDecodeError as e:
        raise ValueError(f"has a mistake in it: {e}. Names and folders need quotes around them.")
    except (OSError, ValueError) as e:
        raise ValueError(f"could not be read: {e}")
    values = tomllib.loads(DEFAULTS)
    for name, value in found.items():
        if name not in values:
            raise ValueError(f"has an unknown setting, {name}. There are: {', '.join(values)}")
        values[name] = value

    if isinstance(values["folders"], str):
        values["folders"] = [values["folders"]]
    listed = values["folders"]
    if not (isinstance(listed, list) and listed and all(isinstance(f, str) and f for f in listed)):
        raise ValueError('needs folders written like this: folders = [".", "~/Movies"]')
    for name in ("tv", "subtitle", "downloads"):
        if not isinstance(values[name], str):
            raise ValueError(f'needs quotes around the value of {name}, like this: {name} = "…"')
    for name, low, high in (("subtitle_size", 0.5, 3), ("jump", 1, 600)):
        if type(values[name]) not in (int, float) or not low <= values[name] <= high:
            raise ValueError(f"needs a number from {low} to {high} for {name}")

    paths = list(dict.fromkeys(path(f) for f in listed))
    # A folder inside another one on the list is already included there.
    folders = [p for p in paths if not any(other in p.parents for other in paths)]
    tv, subtitle = values["tv"].strip(), values["subtitle"].strip().lower()
    subtitle_size, jump = values["subtitle_size"], values["jump"]
    downloads = path(values["downloads"]) if values["downloads"] else None
