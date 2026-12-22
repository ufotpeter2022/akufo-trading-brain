import math

from agents.agent_monitor import agent_monitor


DEFAULT_CONFIG = {
    "max_risk_percent": 3.0,
    "max_daily_loss_percent": 25.0,
    "max_leverage": 15,
    "minimum_risk_reward": 2.0,
    "max_open_positions": 10,
    "required_margin_mode": "ISOLATED"
}


def valid_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def check_trade_risk(trade, account, config=None):
    symbol = trade.get("symbol") if isinstance(trade, dict) else None

    try:
        agent_monitor.update(
            "Risk Manager",
            "WORKING",
            symbol,
            "Evaluating trade risk and safety limits."
        )
    except Exception as error:
        print(f"Monitoring warning: {error}")

    try:
        result = _check_trade_risk(trade, account, config)

        try:
            decision = result.get("decision", "REJECTED")
            agent_monitor.update(
                "Risk Manager",
                "COMPLETED",
                symbol,
                f"Risk evaluation completed: {decision}."
            )
        except Exception as error:
            print(f"Monitoring warning: {error}")

        return result

    except Exception as error:
        try:
            agent_monitor.update(
                "Risk Manager", "ERROR", symbol, str(error)
            )
        except Exception as monitor_error:
            print(f"Monitoring warning: {monitor_error}")
        raise


def _check_trade_risk(trade, account, config=None):
    settings = DEFAULT_CONFIG.copy()

    if config is not None:
        if not isinstance(config, dict):
            return {
                "approved": False,
                "reasons": ["Invalid risk configuration."]
            }
        settings.update(config)

    reasons = []

    if not isinstance(trade, dict) or not isinstance(account, dict):
        return {
            "approved": False,
            "reasons": ["Invalid trade or account data."]
        }

    required_trade_fields = [
        "symbol", "side", "entry_price",
        "stop_loss", "take_profit",
        "leverage", "risk_percent", "margin_mode"
    ]

    required_account_fields = [
        "equity", "day_start_equity",
        "open_positions_count"
    ]

    for field in required_trade_fields:
        if field not in trade:
            reasons.append(f"Missing trade field: {field}")

    for field in required_account_fields:
        if field not in account:
            reasons.append(f"Missing account field: {field}")

    if reasons:
        return {"approved": False, "reasons": reasons}

    symbol = trade["symbol"]
    side = trade["side"]

    if not isinstance(symbol, str) or not symbol.strip():
        reasons.append("Invalid trading symbol.")

    if side not in ["LONG", "SHORT"]:
        reasons.append("Invalid trade direction.")

    price_fields = ["entry_price", "stop_loss", "take_profit"]

    for field in price_fields:
        if not valid_number(trade[field]) or trade[field] <= 0:
            reasons.append(f"Invalid {field}.")

    if not valid_number(trade["leverage"]):
        reasons.append("Invalid leverage.")
    elif not 1 <= trade["leverage"] <= settings["max_leverage"]:
        reasons.append("Leverage exceeds the permitted limit.")

    if not valid_number(trade["risk_percent"]):
        reasons.append("Invalid risk percentage.")
    elif not 0 < trade["risk_percent"] <= settings["max_risk_percent"]:
        reasons.append("Risk per trade exceeds the permitted limit.")

    if trade["margin_mode"] != settings["required_margin_mode"]:
        reasons.append("Isolated margin is required.")

    equity = account["equity"]
    starting_equity = account["day_start_equity"]
    open_positions = account["open_positions_count"]

    if not valid_number(equity) or equity <= 0:
        reasons.append("Invalid account equity.")

    if not valid_number(starting_equity) or starting_equity <= 0:
        reasons.append("Invalid starting daily equity.")

    if (
        isinstance(open_positions, bool)
        or not isinstance(open_positions, int)
        or open_positions < 0
    ):
        reasons.append("Invalid open position count.")
    elif open_positions >= settings["max_open_positions"]:
        reasons.append("Maximum open position limit reached.")

    daily_loss_percent = None

    if (
        valid_number(equity)
        and equity > 0
        and valid_number(starting_equity)
        and starting_equity > 0
    ):
        daily_loss_percent = max(
            0.0,
            (starting_equity - equity) / starting_equity * 100
        )

        if daily_loss_percent >= settings["max_daily_loss_percent"]:
            reasons.append("Daily loss limit reached. Trading blocked.")

    risk_reward = None

    if all(valid_number(trade[field]) for field in price_fields):
        entry = trade["entry_price"]
        stop = trade["stop_loss"]
        target = trade["take_profit"]

        if entry > 0 and stop > 0 and target > 0:
            if side == "LONG":
                valid_prices = stop < entry < target
                risk = entry - stop
                reward = target - entry

            elif side == "SHORT":
                valid_prices = target < entry < stop
                risk = stop - entry
                reward = entry - target

            else:
                valid_prices = False
                risk = 0
                reward = 0

            if not valid_prices:
                reasons.append("Entry, stop-loss and take-profit are incorrectly positioned.")
            elif risk > 0:
                risk_reward = reward / risk

                if risk_reward < settings["minimum_risk_reward"]:
                    reasons.append("Risk-to-reward ratio is below the minimum.")

    return {
        "approved": len(reasons) == 0,
        "symbol": symbol,
        "decision": "APPROVED" if not reasons else "REJECTED",
        "risk_reward": (
            round(risk_reward, 2)
            if risk_reward is not None else None
        ),
        "daily_loss_percent": (
            round(daily_loss_percent, 3)
            if daily_loss_percent is not None else None
        ),
        "reasons": reasons
    }


if __name__ == "__main__":
    print("AKUFO TRADING BRAIN - RISK MANAGER")
    print("Risk Manager module loaded.")
    print("Execution: DISABLED")
