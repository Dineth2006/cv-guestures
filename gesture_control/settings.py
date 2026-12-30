"""Remembers the user's choices between runs."""

import json
import logging
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

log = logging.getLogger(__name__)

CAMERA_COUNT = 4


@dataclass
class Settings:
    camera: int = 0
    smoothing: float = 0.5
    show_preview: bool = False


def default_path():
    if sys.platform == "win32" and os.environ.get("APPDATA"):
        base = Path(os.environ["APPDATA"])
    else:
        base = Path.home() / ".config"
    return base / "GestureControl" / "settings.json"


def load(path):
    """Read settings, using the default for anything missing or invalid."""
    settings = Settings()
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return settings
    except (OSError, ValueError) as error:
        log.warning("Ignoring unreadable settings file: %s", error)
        return settings
    if not isinstance(saved, dict):
        return settings

    camera = saved.get("camera")
    if type(camera) is int and 0 <= camera < CAMERA_COUNT:
        settings.camera = camera
    smoothing = saved.get("smoothing")
    if type(smoothing) in (int, float) and 0 <= smoothing <= 1:
        settings.smoothing = float(smoothing)
    show_preview = saved.get("show_preview")
    if type(show_preview) is bool:
        settings.show_preview = show_preview
    return settings


def save(settings, path):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Replace in one step so a crash can't leave a half-written file.
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(asdict(settings), indent=2), encoding="utf-8")
        temporary.replace(path)
    except OSError as error:
        log.warning("Can't save settings: %s", error)
