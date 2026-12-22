import json
import threading
from pathlib import Path
from datetime import datetime, timezone


CONTROL_FILE = Path(__file__).resolve().parent.parent / "logs" / "engine_control.json"
_lock = threading.Lock()


def _default_state():
    return {
        "entries_enabled": False,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "updated_by": "system"
    }


def read_control():
    with _lock:
        try:
            with CONTROL_FILE.open("r", encoding="utf-8") as file:
                data = json.load(file)

            if not isinstance(data, dict):
                return _default_state()

            return {
                "entries_enabled": data.get("entries_enabled") is True,
                "updated_at": data.get("updated_at"),
                "updated_by": data.get("updated_by", "unknown")
            }

        except (OSError, json.JSONDecodeError):
            return _default_state()


def set_entries_enabled(enabled, updated_by="dashboard"):
    if type(enabled) is not bool:
        raise ValueError("entries_enabled must be True or False.")

    state = {
        "entries_enabled": enabled,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "updated_by": updated_by
    }

    with _lock:
        CONTROL_FILE.parent.mkdir(parents=True, exist_ok=True)
        temporary_file = CONTROL_FILE.with_suffix(".tmp")

        with temporary_file.open("w", encoding="utf-8") as file:
            json.dump(state, file, indent=4)
            file.write("\n")

        temporary_file.replace(CONTROL_FILE)

    return state


def entries_are_enabled():
    return read_control()["entries_enabled"]
