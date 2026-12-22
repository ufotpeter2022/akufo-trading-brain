import copy
import json
import math
import os

from datetime import datetime
from pathlib import Path


class PaperAccount:

    def __init__(self, initial_capital=50.0, storage_file="logs/paper_account.json"):

        if (
            isinstance(initial_capital, bool)
            or not isinstance(initial_capital, (int, float))
            or not math.isfinite(initial_capital)
            or initial_capital <= 0
        ):
            raise ValueError("Initial capital must be a positive number.")

        self.storage_file = Path(storage_file)
        self.data = {}

        if self.storage_file.exists():
            if not self.load():
                raise ValueError("Could not load existing paper account.")
        else:
            self.data = {
                "initial_capital": float(initial_capital),
                "realized_pnl": 0.0,
                "equity": float(initial_capital),
                "day_start_equity": float(initial_capital),
                "peak_equity": float(initial_capital),
                "date": datetime.now().astimezone().date().isoformat(),
                "processed_orders": []
            }

            if not self.save():
                raise OSError("Could not save new paper account.")

    def save(self):
        try:
            self.storage_file.parent.mkdir(parents=True, exist_ok=True)

            temporary_file = self.storage_file.with_suffix(".tmp")

            with temporary_file.open("w", encoding="utf-8") as file:
                json.dump(self.data, file, indent=4)

            os.replace(temporary_file, self.storage_file)
            return True

        except (OSError, TypeError, ValueError):
            return False

    def load(self):
        try:
            with self.storage_file.open("r", encoding="utf-8") as file:
                data = json.load(file)

            required = [
                "initial_capital",
                "realized_pnl",
                "equity",
                "day_start_equity",
                "peak_equity",
                "date",
                "processed_orders"
            ]

            if not isinstance(data, dict):
                return False

            if not all(field in data for field in required):
                return False

            numeric_fields = required[:5]

            for field in numeric_fields:
                value = data[field]

                if (
                    isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    or not math.isfinite(value)
                ):
                    return False

            if (
                data["initial_capital"] <= 0
                or data["equity"] <= 0
                or data["day_start_equity"] <= 0
                or data["peak_equity"] <= 0
                or not isinstance(data["date"], str)
                or not isinstance(data["processed_orders"], list)
            ):
                return False

            self.data = data
            return True

        except (OSError, json.JSONDecodeError):
            return False

    def ensure_current_day(self):

        today = datetime.now().astimezone().date().isoformat()

        if self.data["date"] == today:
            return True

        old_data = copy.deepcopy(self.data)

        self.data["date"] = today
        self.data["day_start_equity"] = self.data["equity"]

        if not self.save():
            self.data = old_data
            return False

        return True

    def sync_closed_orders(self, orders):

        if not self.ensure_current_day():
            return {
                "success": False,
                "error": "Could not update paper account day."
            }

        if not isinstance(orders, dict):
            return {"success": False, "error": "Invalid order history."}

        processed = set(self.data["processed_orders"])
        new_pnl = 0.0
        new_ids = []

        for signal_id, order in orders.items():

            if not isinstance(order, dict):
                continue

            if order.get("status") != "PAPER_CLOSED":
                continue

            if signal_id in processed:
                continue

            pnl = order.get("realized_pnl")

            if (
                isinstance(pnl, bool)
                or not isinstance(pnl, (int, float))
                or not math.isfinite(pnl)
            ):
                return {
                    "success": False,
                    "error": f"Invalid realized P&L for order {signal_id}."
                }

            new_pnl += pnl
            new_ids.append(signal_id)

        old_data = copy.deepcopy(self.data)

        self.data["realized_pnl"] += new_pnl
        self.data["equity"] = (
            self.data["initial_capital"] + self.data["realized_pnl"]
        )

        if self.data["equity"] <= 0:
            self.data = old_data
            return {
                "success": False,
                "error": "Paper account equity is depleted."
            }

        self.data["processed_orders"].extend(new_ids)
        self.data["peak_equity"] = max(
            self.data["peak_equity"],
            self.data["equity"]
        )

        if not self.save():
            self.data = old_data
            return {
                "success": False,
                "error": "Could not save paper account."
            }

        return {
            "success": True,
            "newly_processed_orders": len(new_ids),
            "new_realized_pnl": round(new_pnl, 8),
            "account": self.get_balance()
        }

    def get_balance(self):

        if not self.ensure_current_day():
            raise OSError("Could not update paper account day.")

        return {
            "initial_capital": self.data["initial_capital"],
            "equity": self.data["equity"],
            "realized_pnl": self.data["realized_pnl"],
            "day_start_equity": self.data["day_start_equity"],
            "peak_equity": self.data["peak_equity"],
            "date": self.data["date"],
            "currency": "USDT",
            "mode": "PAPER TRADING ONLY"
        }
