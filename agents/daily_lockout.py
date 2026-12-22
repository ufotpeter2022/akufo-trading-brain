import json
import os

from datetime import datetime, timedelta, time
from pathlib import Path
from zoneinfo import ZoneInfo


NIGERIA_TZ = ZoneInfo("Africa/Lagos")

RESTART_MODES = ("MANUAL", "ALTERNATIVE", "MIDNIGHT")


class DailyLockout:

    def __init__(self, storage_file="logs/daily_lockout.json"):
        self.storage_file = Path(storage_file)
        self.data = {
            "locked": False,
            "locked_at": None,
            "reason": None
        }

        if self.storage_file.exists():
            try:
                with self.storage_file.open("r", encoding="utf-8") as file:
                    saved = json.load(file)

                if (
                    not isinstance(saved, dict)
                    or not isinstance(saved.get("locked"), bool)
                    or (
                        saved["locked"]
                        and not isinstance(saved.get("locked_at"), str)
                    )
                ):
                    raise ValueError("Invalid daily lockout file.")

                self.data.update(saved)

            except (OSError, json.JSONDecodeError):
                raise ValueError("Could not safely load daily lockout state.")

        elif not self.save():
            raise OSError("Could not create daily lockout state.")

    def save(self):
        try:
            self.storage_file.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.storage_file.with_suffix(".tmp")

            with temporary.open("w", encoding="utf-8") as file:
                json.dump(self.data, file, indent=4)

            os.replace(temporary, self.storage_file)
            return True

        except (OSError, TypeError, ValueError):
            return False

    def activate(self, reason="DAILY LOSS LIMIT REACHED"):
        if self.data["locked"]:
            return True

        old_data = self.data.copy()

        self.data = {
            "locked": True,
            "locked_at": datetime.now(NIGERIA_TZ).isoformat(),
            "reason": reason
        }

        if not self.save():
            self.data = old_data
            return False

        return True

    def unlock(self, paper_account):
        old_data = paper_account.data.copy()

        paper_account.data["day_start_equity"] = paper_account.data["equity"]
        paper_account.data["date"] = (
            datetime.now(NIGERIA_TZ).date().isoformat()
        )

        if not paper_account.save():
            paper_account.data = old_data
            return False

        old_lockout = self.data.copy()

        self.data = {
            "locked": False,
            "locked_at": None,
            "reason": None
        }

        if not self.save():
            self.data = old_lockout
            return False

        return True

    def check(self, mode, paper_account):
        if mode not in RESTART_MODES:
            return {
                "locked": True,
                "error": "Invalid lockout restart mode."
            }

        if not self.data["locked"]:
            return {"locked": False}

        try:
            locked_at = datetime.fromisoformat(self.data["locked_at"])

            if locked_at.tzinfo is None:
                locked_at = locked_at.replace(tzinfo=NIGERIA_TZ)

            now = datetime.now(NIGERIA_TZ)

            if mode == "MANUAL":
                should_unlock = False

            elif mode == "ALTERNATIVE":
                should_unlock = now >= (
                    locked_at.astimezone(NIGERIA_TZ) + timedelta(hours=24)
                )

            else:
                next_midnight = datetime.combine(
                    locked_at.astimezone(NIGERIA_TZ).date()
                    + timedelta(days=1),
                    time.min,
                    tzinfo=NIGERIA_TZ
                )
                should_unlock = now >= next_midnight

            if should_unlock:
                if not self.unlock(paper_account):
                    return {
                        "locked": True,
                        "error": "Could not safely save trading restart."
                    }

                return {
                    "locked": False,
                    "restarted": True,
                    "mode": mode
                }

            return {
                "locked": True,
                "mode": mode,
                "locked_at": self.data["locked_at"],
                "reason": self.data["reason"]
            }

        except (TypeError, ValueError, KeyError):
            return {
                "locked": True,
                "error": "Invalid saved lockout timestamp."
            }

    def manual_restart(self, paper_account):
        if not self.data["locked"]:
            return {
                "success": False,
                "message": "Trading is not currently locked."
            }

        if not self.unlock(paper_account):
            return {
                "success": False,
                "message": "Could not safely restart trading."
            }

        return {
            "success": True,
            "message": "Trading lockout manually cleared."
        }
