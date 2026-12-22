import json
import math
import uuid
from pathlib import Path

from agents.scanner import discover_symbols
from agents.exchange_manager import (
    SUPPORTED_EXCHANGES,
    select_exchange,
    get_exchange_name,
    get_exchange
)
from agents.signal_agent import get_market_data, request_ai_decision
from agents.stop_loss import calculate_stop_loss
from agents.risk_manager import check_trade_risk
from agents.position_sizer import calculate_position_size
from agents.executor import PaperExecutor
from agents.logger import TradingLogger
from agents.equity_monitor import EquityMonitor
from agents.paper_account import PaperAccount
from agents.daily_lockout import DailyLockout, RESTART_MODES
from agents.agent_monitor import agent_monitor
from agents.engine_control import entries_are_enabled


DEFAULT_CONFIG = {
    "minimum_confidence": 70,
    "risk_percent": 3.0,
    "leverage": 15,
    "minimum_risk_reward": 2.0,
    "max_open_positions": 10,
    "max_daily_loss_percent": 25.0,
    "lockout_restart_mode": "MIDNIGHT",
    "margin_mode": "ISOLATED",
    "exchange": "binance",
    "paper_capital": 50.0
}

SAFETY_LIMITS = {
    "max_risk_percent": 3.0,
    "max_leverage": 15,
    "minimum_risk_reward": 2.0,
    "max_open_positions": 10,
    "max_daily_loss_percent": 25.0
}


def valid_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


class Supervisor:

    def __init__(self, config=None):

        self.config = DEFAULT_CONFIG.copy()

        settings_path = Path("config/settings.json")

        if settings_path.exists():
            try:
                with settings_path.open("r", encoding="utf-8") as file:
                    user_settings = json.load(file)

                if not isinstance(user_settings, dict):
                    raise ValueError("Settings file must contain a JSON object.")

                for key in DEFAULT_CONFIG:
                    if key in user_settings:
                        self.config[key] = user_settings[key]

            except (OSError, json.JSONDecodeError) as error:
                raise ValueError(f"Could not load user settings: {error}")

        if config is not None:
            if not isinstance(config, dict):
                raise ValueError("Configuration must be a dictionary.")
            self.config.update(config)

        confidence = self.config["minimum_confidence"]
        risk = self.config["risk_percent"]
        leverage = self.config["leverage"]
        reward = self.config["minimum_risk_reward"]
        positions = self.config["max_open_positions"]
        daily_loss = self.config["max_daily_loss_percent"]
        restart_mode = self.config["lockout_restart_mode"]
        margin = self.config["margin_mode"]
        paper_capital = self.config["paper_capital"]

        if type(confidence) is not int or not 0 <= confidence <= 100:
            raise ValueError("Minimum confidence must be between 0 and 100.")

        if not valid_number(risk) or not 0 < risk <= 3.0:
            raise ValueError("Risk per trade cannot exceed 3%.")

        if not valid_number(leverage) or not 1 <= leverage <= 15:
            raise ValueError("Leverage must be between 1x and 15x.")

        if not valid_number(reward) or reward < 2.0:
            raise ValueError("Minimum risk/reward cannot be below 2.0.")

        if type(positions) is not int or not 1 <= positions <= 10:
            raise ValueError("Maximum open positions must be between 1 and 10.")

        if not valid_number(daily_loss) or not 0 < daily_loss <= 25.0:
            raise ValueError("Daily loss limit cannot exceed 25%.")

        if restart_mode not in RESTART_MODES:
            raise ValueError("Invalid lockout restart mode.")

        if not valid_number(paper_capital) or paper_capital <= 0:
            raise ValueError("Paper capital must be a positive USDT amount.")

        if margin not in ("ISOLATED", "CROSS"):
            raise ValueError("Margin mode must be ISOLATED or CROSS.")

        exchange_name = self.config["exchange"]

        if not isinstance(exchange_name, str):
            raise ValueError("Exchange must be a valid string.")

        exchange_name = exchange_name.strip().lower()

        if exchange_name not in SUPPORTED_EXCHANGES:
            raise ValueError(
                f"Unsupported exchange: {exchange_name}. "
                f"Choose from: {', '.join(SUPPORTED_EXCHANGES)}"
            )

        self.executor = PaperExecutor()
        self.paper_account = PaperAccount(
            initial_capital=paper_capital
        )
        self.daily_lockout = DailyLockout()

        open_orders = self.open_positions()
        open_exchanges = {
            order.get("exchange", "binance")
            for order in open_orders
        }

        if len(open_exchanges) > 1:
            raise ValueError("Open paper positions belong to different exchanges.")

        if open_exchanges and exchange_name not in open_exchanges:
            raise ValueError(
                "Cannot switch exchanges while paper positions are open."
            )

        select_exchange(exchange_name)
        self.config["exchange"] = exchange_name

        self.logger = TradingLogger()
        self.agent_monitor = agent_monitor

        self.equity_monitor = EquityMonitor(
            self.config["max_daily_loss_percent"]
        )

        self.risk_config = {
            "max_risk_percent": self.config["risk_percent"],
            "max_daily_loss_percent": self.config["max_daily_loss_percent"],
            "max_leverage": self.config["leverage"],
            "minimum_risk_reward": self.config["minimum_risk_reward"],
            "max_open_positions": self.config["max_open_positions"],
            "required_margin_mode": self.config["margin_mode"]
        }

        self.sizing_config = {
            "max_risk_percent": self.config["risk_percent"],
            "max_leverage": self.config["leverage"]
        }

    def reload_config_from_file(self):
        settings_path = Path("config/settings.json")

        try:
            with settings_path.open("r", encoding="utf-8") as file:
                saved = json.load(file)

            if not isinstance(saved, dict):
                return {"success": False, "error": "Settings file must contain a JSON object."}

            candidate = self.config.copy()
            candidate.update({
                key: value for key, value in saved.items()
                if key in DEFAULT_CONFIG
            })

            if candidate["exchange"] != self.config["exchange"]:
                return {"success": False, "error": "Runtime exchange changes are blocked."}

            if candidate["paper_capital"] != self.config["paper_capital"]:
                return {"success": False, "error": "Runtime paper capital changes are blocked."}

            error = self.validate_runtime_config(candidate)
            if error:
                return {"success": False, "error": error}

            changed = [
                key for key in DEFAULT_CONFIG
                if candidate[key] != self.config[key]
            ]

            if not changed:
                return {"success": True, "changed": False}

            self.config = candidate
            self.risk_config = {
                "max_risk_percent": candidate["risk_percent"],
                "max_daily_loss_percent": candidate["max_daily_loss_percent"],
                "max_leverage": candidate["leverage"],
                "minimum_risk_reward": candidate["minimum_risk_reward"],
                "max_open_positions": candidate["max_open_positions"],
                "required_margin_mode": candidate["margin_mode"]
            }
            self.sizing_config = {
                "max_risk_percent": candidate["risk_percent"],
                "max_leverage": candidate["leverage"]
            }
            self.equity_monitor.max_daily_loss_percent = candidate["max_daily_loss_percent"]

            return {
                "success": True,
                "changed": True,
                "updated": sorted(changed)
            }

        except (OSError, json.JSONDecodeError, TypeError, ValueError) as error:
            return {"success": False, "error": f"Settings reload failed: {error}"}

    def validate_runtime_config(self, config=None):
        config = self.config if config is None else config

        if not isinstance(config, dict):
            return "Supervisor configuration is invalid."

        confidence = config.get("minimum_confidence")
        risk = config.get("risk_percent")
        leverage = config.get("leverage")
        reward = config.get("minimum_risk_reward")
        positions = config.get("max_open_positions")
        daily_loss = config.get("max_daily_loss_percent")
        restart_mode = config.get("lockout_restart_mode")
        capital = config.get("paper_capital")
        margin = config.get("margin_mode")
        exchange_name = config.get("exchange")

        if type(confidence) is not int or not 0 <= confidence <= 100:
            return "Invalid minimum confidence setting."

        if not valid_number(risk) or not 0 < risk <= 3.0:
            return "Runtime safety violation: risk must not exceed 3%."

        if not valid_number(leverage) or not 1 <= leverage <= 15:
            return "Runtime safety violation: leverage must not exceed 15x."

        if not valid_number(reward) or reward < 2.0:
            return "Runtime safety violation: minimum reward/risk is 2.0."

        if type(positions) is not int or not 1 <= positions <= 10:
            return "Runtime safety violation: maximum positions must be between 1 and 10."

        if not valid_number(daily_loss) or not 0 < daily_loss <= 25.0:
            return "Runtime safety violation: daily loss limit must not exceed 25%."

        if restart_mode not in RESTART_MODES:
            return "Invalid lockout restart mode."

        if not valid_number(capital) or capital <= 0:
            return "Invalid paper capital setting."

        if margin not in ("ISOLATED", "CROSS"):
            return "Runtime safety violation: Margin mode must be ISOLATED or CROSS."

        if not isinstance(exchange_name, str):
            return "Invalid exchange setting."

        if exchange_name.strip().lower() not in SUPPORTED_EXCHANGES:
            return "Unsupported exchange setting."

        return None

    def open_positions(self):
        return [
            order for order in self.executor.orders.values()
            if order.get("status") == "PAPER_OPEN"
        ]

    def reject(self, decision, reason, symbol=None):
        result = {
            "success": False,
            "decision": decision,
            "reason": reason
        }

        if symbol:
            self.logger.log_event("TRADE_REJECTED", {
                "symbol": symbol,
                "decision": decision,
                "reason": str(reason)
            })

        return result

    def manual_restart_trading(self):
        return self.daily_lockout.manual_restart(self.paper_account)

    def update_config(self, updates):
        if not isinstance(updates, dict) or not updates:
            return {"success": False, "error": "Updates must be a non-empty settings dictionary."}

        allowed = set(DEFAULT_CONFIG)
        unknown = set(updates) - allowed
        if unknown:
            return {"success": False, "error": "Unknown settings: " + ", ".join(sorted(unknown))}

        candidate = self.config.copy()
        candidate.update(updates)

        if candidate["exchange"] != self.config["exchange"]:
            return {"success": False, "error": "Changing exchange through runtime updates is blocked."}

        if candidate["paper_capital"] != self.config["paper_capital"]:
            return {"success": False, "error": "Paper capital cannot be changed after account initialization."}

        error = self.validate_runtime_config(candidate)
        if error:
            return {"success": False, "error": error}

        settings_path = Path("config/settings.json")
        temporary_path = settings_path.with_suffix(".tmp")

        try:
            settings_path.parent.mkdir(parents=True, exist_ok=True)
            saved = {}
            if settings_path.exists():
                with settings_path.open("r", encoding="utf-8") as file:
                    saved = json.load(file)
                if not isinstance(saved, dict):
                    return {"success": False, "error": "Settings file must contain a JSON object."}

            saved.update(candidate)
            with temporary_path.open("w", encoding="utf-8") as file:
                json.dump(saved, file, indent=4)
                file.write("\n")
            temporary_path.replace(settings_path)
        except (OSError, TypeError, ValueError) as error:
            if temporary_path.exists():
                temporary_path.unlink()
            return {"success": False, "error": f"Could not save settings: {error}"}

        self.config = candidate
        self.risk_config = {
            "max_risk_percent": candidate["risk_percent"],
            "max_daily_loss_percent": candidate["max_daily_loss_percent"],
            "max_leverage": candidate["leverage"],
            "minimum_risk_reward": candidate["minimum_risk_reward"],
            "max_open_positions": candidate["max_open_positions"],
            "required_margin_mode": candidate["margin_mode"]
        }
        self.sizing_config = {
            "max_risk_percent": candidate["risk_percent"],
            "max_leverage": candidate["leverage"]
        }
        self.equity_monitor.max_daily_loss_percent = candidate["max_daily_loss_percent"]

        return {
            "success": True,
            "updated": sorted(updates),
            "config": candidate.copy(),
            "agents_updated": [
                "Supervisor", "Risk Manager", "Position Sizer",
                "Equity Monitor", "Executor (per new trade)"
            ]
        }

    def set_lockout_restart_mode(self, mode):
        if not isinstance(mode, str):
            return {"success": False, "message": "Invalid restart mode."}

        mode = mode.strip().upper()
        if mode not in RESTART_MODES:
            return {
                "success": False,
                "message": "Choose MANUAL, ALTERNATIVE, or MIDNIGHT."
            }

        result = self.update_config({"lockout_restart_mode": mode})
        if not result.get("success"):
            return {"success": False, "message": result.get("error")}

        return {
            "success": True,
            "mode": mode,
            "message": "Lockout restart mode saved."
        }

    def _update_agent_status(self, status, symbol=None, activity=""):
        try:
            self.agent_monitor.update(
                "Supervisor", status, symbol, activity
            )
        except Exception as error:
            print(f"Agent monitoring error: {error}")

    def process_symbol(self, symbol):
        self._update_agent_status(
            "WORKING", symbol, "Processing market."
        )

        try:
            result = self._process_symbol(symbol)

            activity = (
                result.get("reason", "Market processing completed.")
                if isinstance(result, dict)
                else "Market processing completed."
            )

            self._update_agent_status(
                "COMPLETED", symbol, str(activity)
            )

            return result

        except Exception as error:
            self._update_agent_status(
                "ERROR", symbol, str(error)
            )
            raise

    def _process_symbol(self, symbol):

        print("\n" + "=" * 50)
        print("AKUFO TRADING BRAIN - SUPERVISOR")
        print(f"Evaluating: {symbol}")
        print("=" * 50)

        config_error = self.validate_runtime_config()
        if config_error:
            return self.reject(
                "BLOCKED",
                config_error,
                symbol if isinstance(symbol, str) else None
            )

        if get_exchange_name() != self.config["exchange"]:
            return self.reject(
                "BLOCKED",
                "Active exchange differs from Supervisor configuration.",
                symbol if isinstance(symbol, str) else None
            )

        if not isinstance(symbol, str) or not symbol.strip():
            return self.reject("REJECTED", "Invalid symbol.")

        sync_result = self.paper_account.sync_closed_orders(
            self.executor.orders
        )

        if not sync_result.get("success"):
            return self.reject(
                "BLOCKED",
                sync_result.get("error", "Paper account synchronization failed."),
                symbol
            )

        try:
            account = self.paper_account.get_balance()
        except Exception as error:
            return self.reject(
                "BLOCKED",
                f"Could not read paper account: {error}",
                symbol
            )

        lockout_status = self.daily_lockout.check(
            self.config["lockout_restart_mode"],
            self.paper_account
        )

        if lockout_status.get("locked"):
            return self.reject(
                "HALT TRADING",
                lockout_status.get("error", "Daily loss lockout is active."),
                symbol
            )

        try:
            account = self.paper_account.get_balance()
        except Exception as error:
            return self.reject(
                "BLOCKED",
                f"Could not reload paper account after lockout check: {error}",
                symbol
            )

        peak_equity = account["peak_equity"]

        positions = self.open_positions()

        if len(positions) >= self.config["max_open_positions"]:
            return self.reject(
                "BLOCKED",
                "Maximum open position limit reached.",
                symbol
            )

        if any(order.get("symbol") == symbol for order in positions):
            return self.reject(
                "BLOCKED",
                "This symbol already has an open paper position.",
                symbol
            )

        equity_check = EquityMonitor(
            self.config["max_daily_loss_percent"]
        ).evaluate(
            account["equity"],
            account["day_start_equity"],
            peak_equity
        )

        if not equity_check.get("valid"):
            return self.reject(
                "BLOCKED",
                equity_check.get("error", "Invalid equity data."),
                symbol
            )

        if not equity_check["trading_allowed"]:
            if not self.daily_lockout.activate():
                return self.reject(
                    "BLOCKED",
                    "Daily loss limit reached, but lockout could not be saved.",
                    symbol
                )

            self.logger.log_event("TRADING_HALTED", equity_check)

            return self.reject(
                "HALT TRADING",
                "Daily loss limit reached.",
                symbol
            )

        try:
            market_data = get_market_data(symbol)
        except Exception as error:
            return self.reject(
                "NO_TRADE",
                f"Market data error: {error}",
                symbol
            )

        if not isinstance(market_data, dict):
            return self.reject(
                "NO_TRADE",
                "Market data unavailable.",
                symbol
            )

        support_data = market_data.get("support_resistance")

        if not isinstance(support_data, dict):
            return self.reject(
                "REJECTED",
                "Support and resistance data is invalid.",
                symbol
            )

        entry = support_data.get("current_price")

        if not valid_number(entry) or entry <= 0:
            return self.reject(
                "REJECTED",
                "Invalid market entry reference.",
                symbol
            )

        try:
            ai_decision = request_ai_decision(symbol, market_data)
            print("GEMINI RAW DECISION:", ai_decision)
        except Exception as error:
            return self.reject(
                "NO_TRADE",
                f"AI decision error: {error}",
                symbol
            )

        if not isinstance(ai_decision, dict):
            return self.reject(
                "NO_TRADE",
                "AI decision unavailable or invalid.",
                symbol
            )

        side = ai_decision.get("decision")
        confidence = ai_decision.get("confidence")
        reason = ai_decision.get("reason", "")

        if side not in ["LONG", "SHORT"]:
            return self.reject(
                "NO_TRADE",
                "AI did not approve a trade direction.",
                symbol
            )

        if (
            type(confidence) is not int
            or not 0 <= confidence <= 100
            or confidence < self.config["minimum_confidence"]
        ):
            return self.reject(
                "REJECTED",
                "AI confidence is below the required threshold.",
                symbol
            )

        if not isinstance(reason, str):
            return self.reject(
                "REJECTED",
                "Invalid AI decision reason.",
                symbol
            )

        try:
            stop_result = calculate_stop_loss(
                symbol,
                side,
                entry_price=entry,
                timeframe="15m"
            )
        except Exception as error:
            return self.reject(
                "REJECTED",
                f"Stop-loss calculation error: {error}",
                symbol
            )

        if not isinstance(stop_result, dict) or stop_result.get("valid") is not True:
            return self.reject(
                "REJECTED",
                "Valid structural stop-loss unavailable.",
                symbol
            )

        if stop_result.get("symbol", symbol) != symbol:
            return self.reject(
                "REJECTED",
                "Stop-loss symbol does not match the trade.",
                symbol
            )

        if stop_result.get("side", side) != side:
            return self.reject(
                "REJECTED",
                "Stop-loss direction does not match the trade.",
                symbol
            )

        stop = stop_result.get("stop_loss")

        if not valid_number(stop) or stop <= 0:
            return self.reject(
                "REJECTED",
                "Invalid stop-loss price.",
                symbol
            )

        if side == "LONG" and stop >= entry:
            return self.reject(
                "REJECTED",
                "LONG stop-loss must be below entry.",
                symbol
            )

        if side == "SHORT" and stop <= entry:
            return self.reject(
                "REJECTED",
                "SHORT stop-loss must be above entry.",
                symbol
            )

        risk_distance = abs(entry - stop)

        reward_distance = (
            risk_distance * self.config["minimum_risk_reward"]
        )

        if side == "LONG":
            target = entry + reward_distance
        else:
            target = entry - reward_distance

        if not valid_number(target) or target <= 0:
            return self.reject(
                "REJECTED",
                "Invalid take-profit price.",
                symbol
            )

        trade = {
            "symbol": symbol,
            "side": side,
            "entry_price": entry,
            "stop_loss": stop,
            "take_profit": target,
            "leverage": self.config["leverage"],
            "risk_percent": self.config["risk_percent"],
            "margin_mode": self.config["margin_mode"],
            "exchange": self.config["exchange"]
        }

        account_data = {
            "equity": account["equity"],
            "day_start_equity": account["day_start_equity"],
            "open_positions_count": len(positions)
        }

        risk_result = check_trade_risk(
            trade,
            account_data,
            config=self.risk_config
        )

        if not isinstance(risk_result, dict) or risk_result.get("approved") is not True:
            return self.reject(
                "REJECTED",
                risk_result.get("reasons", ["Risk check failed."])
                if isinstance(risk_result, dict)
                else "Invalid Risk Manager response.",
                symbol
            )

        sizing_result = calculate_position_size(
            trade,
            account_data,
            config=self.sizing_config
        )

        if not isinstance(sizing_result, dict) or sizing_result.get("valid") is not True:
            return self.reject(
                "REJECTED",
                sizing_result.get("error", "Position sizing failed.")
                if isinstance(sizing_result, dict)
                else "Invalid Position Sizer response.",
                symbol
            )

        if not entries_are_enabled():
            return self.reject(
                "PAUSED",
                "New paper-trade entries are disabled from the dashboard.",
                symbol
            )

        signal_id = symbol + "-" + uuid.uuid4().hex

        execution_result = self.executor.execute(
            trade,
            risk_result,
            sizing_result,
            signal_id
        )

        if not isinstance(execution_result, dict) or not execution_result.get("success"):
            self.logger.log_event("PAPER_EXECUTION_FAILED", {
                "symbol": symbol,
                "error": (
                    execution_result.get("error")
                    if isinstance(execution_result, dict)
                    else "Invalid executor response."
                )
            })

            return execution_result if isinstance(execution_result, dict) else {
                "success": False,
                "decision": "REJECTED",
                "reason": "Invalid executor response."
            }

        order = execution_result["order"]

        self.logger.log_event("PAPER_TRADE_OPENED", {
            "order": order,
            "confidence": confidence,
            "reason": reason,
            "position_size": sizing_result
        })

        return {
            "success": True,
            "decision": side,
            "confidence": confidence,
            "reason": reason,
            "trade": trade,
            "risk": risk_result,
            "position_size": sizing_result,
            "order": order,
            "execution": "PAPER TRADING ONLY"
        }

    def monitor_open_positions(self):

        if get_exchange_name() != self.config["exchange"]:
            return {
                "success": False,
                "error": "Active exchange differs from Supervisor configuration."
            }

        positions = self.open_positions()
        results = []
        errors = []
        checked_symbols = {}

        for order in positions:

            symbol = order.get("symbol")
            order_exchange = order.get("exchange", "binance")

            if order_exchange != self.config["exchange"]:
                errors.append({
                    "symbol": symbol,
                    "error": "Position belongs to another exchange."
                })
                continue

            if symbol not in checked_symbols:
                try:
                    ticker = get_exchange().fetch_ticker(symbol)
                    price = ticker.get("last")

                    if not valid_number(price) or price <= 0:
                        raise ValueError("Invalid latest ticker price.")

                    checked_symbols[symbol] = price

                except Exception as error:
                    checked_symbols[symbol] = None
                    errors.append({
                        "symbol": symbol,
                        "error": str(error)
                    })
                    continue

            price = checked_symbols[symbol]

            if price is None:
                continue

            result = self.executor.monitor_price(symbol, price)

            if not result.get("success"):
                errors.append({
                    "symbol": symbol,
                    "error": result.get("error", "Price monitoring failed.")
                })
                continue

            if result.get("closed_count", 0) > 0:
                for closed_order in result["closed_orders"]:
                    self.logger.log_event("PAPER_TRADE_CLOSED", {
                        "order": closed_order,
                        "reason": closed_order.get("close_reason"),
                        "realized_pnl": closed_order.get("realized_pnl")
                    })

            results.append(result)

        account_sync = self.paper_account.sync_closed_orders(
            self.executor.orders
        )

        if not account_sync.get("success"):
            errors.append({
                "error": account_sync.get(
                    "error",
                    "Paper account synchronization failed."
                )
            })

        account_balance = (
            self.paper_account.get_balance()
            if account_sync.get("success")
            else None
        )

        return {
            "success": len(errors) == 0,
            "exchange": self.config["exchange"],
            "positions_checked": len(positions),
            "closed_positions": sum(
                result.get("closed_count", 0) for result in results
            ),
            "account": account_balance,
            "results": results,
            "errors": errors,
            "execution": "PAPER TRADING ONLY"
        }

    def run_scan(self, symbols=None, max_symbols=None):

        config_error = self.validate_runtime_config()
        if config_error:
            return {"success": False, "error": config_error}

        automatic_scan = symbols is None

        if symbols is None and max_symbols is None:
            return {
                "success": False,
                "error": "Set max_symbols to limit automatic market scanning."
            }

        if symbols is None:
            try:
                symbols = discover_symbols()
            except Exception as error:
                return {
                    "success": False,
                    "error": f"Market scanner failed: {error}"
                }

        if not isinstance(symbols, (list, tuple)):
            return {"success": False, "error": "Invalid symbol list."}

        rotation_path = None
        rotation_start = 0
        rotation_total = 0

        if max_symbols is not None:
            if (
                isinstance(max_symbols, bool)
                or not isinstance(max_symbols, int)
                or max_symbols < 1
            ):
                return {"success": False, "error": "Invalid scan limit."}

            if automatic_scan:
                if not symbols:
                    return {
                        "success": True,
                        "symbols_evaluated": 0,
                        "open_positions": len(self.open_positions()),
                        "results": [],
                        "execution": "PAPER TRADING ONLY"
                    }

                rotation_path = Path("logs/scan_rotation.json")
                rotation_total = len(symbols)

                try:
                    state = json.loads(
                        rotation_path.read_text(encoding="utf-8")
                    )
                    saved_index = state.get("next_index", 0)

                    if (
                        state.get("exchange") == self.config["exchange"]
                        and isinstance(saved_index, int)
                        and not isinstance(saved_index, bool)
                        and 0 <= saved_index < rotation_total
                    ):
                        rotation_start = saved_index

                except (OSError, json.JSONDecodeError, AttributeError):
                    rotation_start = 0

                batch_size = min(max_symbols, rotation_total - rotation_start)
                symbols = [
                    symbols[(rotation_start + i) % rotation_total]
                    for i in range(batch_size)
                ]

                print(
                    f"Rotating market batch: starting at "
                    f"{rotation_start + 1} of {rotation_total}"
                )

            else:
                symbols = symbols[:max_symbols]

        results = []

        for symbol in symbols:

            if len(self.open_positions()) >= self.config["max_open_positions"]:
                print("Maximum open positions reached. Scan stopped.")
                break

            try:
                result = self.process_symbol(symbol)
            except Exception as error:
                result = self.reject(
                    "REJECTED",
                    f"Unexpected processing error: {error}",
                    symbol if isinstance(symbol, str) else None
                )

            results.append({
                "symbol": symbol,
                "result": result
            })

            if rotation_path is not None:
                next_index = (
                    rotation_start + len(results)
                ) % rotation_total

                rotation_path.parent.mkdir(
                    parents=True, exist_ok=True
                )
                temp_path = rotation_path.with_suffix(".tmp")
                temp_path.write_text(
                    json.dumps({
                        "exchange": self.config["exchange"],
                        "next_index": next_index
                    }, indent=2),
                    encoding="utf-8"
                )
                temp_path.replace(rotation_path)

        return {
            "success": True,
            "symbols_evaluated": len(results),
            "open_positions": len(self.open_positions()),
            "results": results,
            "execution": "PAPER TRADING ONLY"
        }


if __name__ == "__main__":
    print("AKUFO TRADING BRAIN - SUPERVISOR")
    print("Agent 10 loaded.")
    print("Mode: PAPER TRADING ONLY")
    print("Live execution: DISABLED")
