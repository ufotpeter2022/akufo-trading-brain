import json
import math
import os
import uuid

from datetime import datetime, timezone
from pathlib import Path

from agents.agent_monitor import agent_monitor


class PaperExecutor:
    def monitor_price(self, symbol, current_price):
        return self._monitored_operation(
            "monitor_price", symbol, "Monitoring paper positions against TP and SL.",
            symbol, current_price
        )

    def close_order(self, signal_id, exit_price, reason="MANUAL"):
        order = self.orders.get(signal_id, {})
        symbol = order.get("symbol") if isinstance(order, dict) else None
        return self._monitored_operation(
            "close_order", symbol, f"Closing paper order: {reason}.",
            signal_id, exit_price, reason
        )

    def execute(self, trade, risk_result, sizing_result, signal_id):
        symbol = trade.get("symbol") if isinstance(trade, dict) else None
        return self._monitored_operation(
            "execute", symbol, "Executing simulated paper order.",
            trade, risk_result, sizing_result, signal_id
        )


    def _monitored_operation(self, method, symbol, activity, *args):
        try:
            agent_monitor.update(
                "Executor", "WORKING", symbol, activity
            )
        except Exception as error:
            print(f"Monitoring warning: {error}")

        try:
            result = getattr(self, f"_{method}")(*args)

            try:
                if isinstance(result, dict) and result.get("success"):
                    detail = "completed successfully"
                else:
                    detail = (
                        result.get("error", "completed with a rejection")
                        if isinstance(result, dict)
                        else "completed"
                    )

                agent_monitor.update(
                    "Executor", "COMPLETED", symbol,
                    f"{method}: {detail}."
                )
            except Exception as error:
                print(f"Monitoring warning: {error}")

            return result

        except Exception as error:
            try:
                agent_monitor.update(
                    "Executor", "ERROR", symbol, str(error)
                )
            except Exception as monitor_error:
                print(f"Monitoring warning: {monitor_error}")
            raise

    def __init__(self, storage_file="logs/paper_orders.json"):
        self.storage_file = Path(storage_file)
        self.orders = {}
        self.load_orders()

    def save_orders(self):
        try:
            self.storage_file.parent.mkdir(parents=True, exist_ok=True)

            temporary_file = self.storage_file.with_suffix(".tmp")

            with temporary_file.open("w", encoding="utf-8") as file:
                json.dump(self.orders, file, indent=4)

            os.replace(temporary_file, self.storage_file)
            return True

        except (OSError, TypeError, ValueError):
            return False

    def load_orders(self):
        if not self.storage_file.exists():
            return True

        try:
            with self.storage_file.open("r", encoding="utf-8") as file:
                saved_orders = json.load(file)

            if not isinstance(saved_orders, dict):
                return False

            self.orders = saved_orders
            return True

        except (OSError, json.JSONDecodeError):
            return False

    def _execute(self, trade, risk_result, sizing_result, signal_id):

        if not isinstance(trade, dict):
            return {"success": False, "error": "Invalid trade data."}

        if not isinstance(risk_result, dict) or risk_result.get("approved") is not True:
            return {"success": False, "error": "Risk Manager approval required."}

        if not isinstance(sizing_result, dict) or sizing_result.get("valid") is not True:
            return {"success": False, "error": "Valid position sizing required."}

        if not isinstance(signal_id, str) or not signal_id.strip():
            return {"success": False, "error": "A unique signal ID is required."}

        signal_id = signal_id.strip()

        if signal_id in self.orders:
            return {
                "success": False,
                "error": "Duplicate signal. Simulated order already exists."
            }

        required = [
            "symbol", "side", "entry_price",
            "stop_loss", "take_profit",
            "leverage", "margin_mode"
        ]

        for field in required:
            if field not in trade:
                return {
                    "success": False,
                    "error": f"Missing trade field: {field}"
                }

        symbol = trade["symbol"]
        side = trade["side"]
        entry = trade["entry_price"]
        stop = trade["stop_loss"]
        target = trade["take_profit"]
        quantity = sizing_result.get("quantity")
        leverage = trade["leverage"]

        if not isinstance(symbol, str) or not symbol.strip():
            return {"success": False, "error": "Invalid symbol."}

        if side not in ["LONG", "SHORT"]:
            return {"success": False, "error": "Invalid trade direction."}

        numeric_values = [entry, stop, target, quantity, leverage]

        if not all(
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value)
            and value > 0
            for value in numeric_values
        ):
            return {"success": False, "error": "Invalid trade or sizing values."}

        if side == "LONG" and not stop < entry < target:
            return {"success": False, "error": "Invalid LONG price levels."}

        if side == "SHORT" and not target < entry < stop:
            return {"success": False, "error": "Invalid SHORT price levels."}

        if trade.get("margin_mode") not in ("ISOLATED", "CROSS"):
            return {"success": False, "error": "ISOLATED margin is required."}

        if (
            sizing_result.get("side") != side
            or sizing_result.get("entry_price") != entry
            or sizing_result.get("stop_loss") != stop
            or sizing_result.get("leverage") != leverage
            or sizing_result.get("margin_mode") != trade["margin_mode"]
        ):
            return {
                "success": False,
                "error": "Trade and position-sizing data do not match."
            }

        order = {
            "order_id": "PAPER-" + uuid.uuid4().hex[:12].upper(),
            "signal_id": signal_id,
            "symbol": symbol,
            "side": side,
            "status": "PAPER_OPEN",
            "order_type": "SIMULATED_MARKET",
            "quantity": quantity,
            "entry_price": entry,
            "stop_loss": stop,
            "take_profit": target,
            "leverage": leverage,
            "margin_mode": trade["margin_mode"],
            "exchange": trade.get("exchange", "binance"),
            "risk_reward": risk_result.get("risk_reward"),
            "mode": "PAPER_TRADING_ONLY",
            "live_execution": False,
            "opened_at": datetime.now(timezone.utc).isoformat()
        }

        self.orders[signal_id] = order

        if not self.save_orders():
            del self.orders[signal_id]
            return {
                "success": False,
                "error": "Could not persist paper order."
            }

        return {
            "success": True,
            "order": order
        }

    def _close_order(self, signal_id, exit_price, reason="MANUAL"):

        if not isinstance(signal_id, str) or signal_id not in self.orders:
            return {"success": False, "error": "Paper order not found."}

        if (
            isinstance(exit_price, bool)
            or not isinstance(exit_price, (int, float))
            or not math.isfinite(exit_price)
            or exit_price <= 0
        ):
            return {"success": False, "error": "Invalid exit price."}

        if reason not in ["MANUAL", "STOP_LOSS", "TAKE_PROFIT"]:
            return {"success": False, "error": "Invalid closing reason."}

        order = self.orders[signal_id]

        if order.get("status") != "PAPER_OPEN":
            return {"success": False, "error": "Order is not open."}

        entry = order["entry_price"]
        quantity = order["quantity"]
        side = order["side"]

        if side == "LONG":
            pnl = (exit_price - entry) * quantity
        else:
            pnl = (entry - exit_price) * quantity

        order["status"] = "PAPER_CLOSED"
        order["exit_price"] = exit_price
        order["realized_pnl"] = round(pnl, 8)
        order["close_reason"] = reason
        order["closed_at"] = datetime.now(timezone.utc).isoformat()

        if not self.save_orders():
            order["status"] = "PAPER_OPEN"
            order.pop("exit_price", None)
            order.pop("realized_pnl", None)
            order.pop("close_reason", None)
            order.pop("closed_at", None)

            return {
                "success": False,
                "error": "Could not save closed order."
            }

        return {
            "success": True,
            "order": order,
            "realized_pnl": round(pnl, 8),
            "execution": "PAPER TRADING ONLY"
        }

    def _monitor_price(self, symbol, current_price):

        if (
            not isinstance(symbol, str)
            or isinstance(current_price, bool)
            or not isinstance(current_price, (int, float))
            or not math.isfinite(current_price)
            or current_price <= 0
        ):
            return {"success": False, "error": "Invalid symbol or price."}

        closed_orders = []

        for signal_id, order in list(self.orders.items()):

            if (
                order.get("symbol") != symbol
                or order.get("status") != "PAPER_OPEN"
            ):
                continue

            side = order["side"]
            stop = order["stop_loss"]
            target = order["take_profit"]

            exit_price = None
            reason = None

            if side == "LONG":
                if current_price <= stop:
                    exit_price = stop
                    reason = "STOP_LOSS"
                elif current_price >= target:
                    exit_price = target
                    reason = "TAKE_PROFIT"

            elif side == "SHORT":
                if current_price >= stop:
                    exit_price = stop
                    reason = "STOP_LOSS"
                elif current_price <= target:
                    exit_price = target
                    reason = "TAKE_PROFIT"

            if exit_price is not None:
                result = self.close_order(
                    signal_id,
                    exit_price,
                    reason
                )

                if result.get("success"):
                    closed_orders.append(result["order"])

        return {
            "success": True,
            "symbol": symbol,
            "closed_count": len(closed_orders),
            "closed_orders": closed_orders
        }

    def get_order(self, signal_id):
        return self.orders.get(signal_id)

    def get_open_orders(self):
        return [
            order for order in self.orders.values()
            if order.get("status") == "PAPER_OPEN"
        ]

    def get_closed_orders(self):
        return [
            order for order in self.orders.values()
            if order.get("status") == "PAPER_CLOSED"
        ]


if __name__ == "__main__":
    print("AKUFO TRADING BRAIN - EXECUTOR")
    print("Mode: PAPER TRADING ONLY")
    print("Persistent paper orders: ENABLED")
    print("Live exchange execution: DISABLED")
