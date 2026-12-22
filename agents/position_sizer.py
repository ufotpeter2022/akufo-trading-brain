import math

from agents.agent_monitor import agent_monitor


DEFAULT_CONFIG = {
    "max_risk_percent": 3.0,
    "max_leverage": 15
}


def valid_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def calculate_position_size(trade, account, config=None):
    symbol = trade.get("symbol") if isinstance(trade, dict) else None

    try:
        agent_monitor.update(
            "Position Sizer",
            "WORKING",
            symbol,
            "Calculating position size from account equity and stop distance."
        )
    except Exception as error:
        print(f"Monitoring warning: {error}")

    try:
        result = _calculate_position_size(trade, account, config)

        try:
            activity = (
                f"Position sizing completed: quantity {result.get('quantity')}."
                if result.get("valid")
                else f"Position sizing rejected: {result.get('error', 'Invalid inputs')}."
            )
            agent_monitor.update(
                "Position Sizer", "COMPLETED", symbol, activity
            )
        except Exception as error:
            print(f"Monitoring warning: {error}")

        return result

    except Exception as error:
        try:
            agent_monitor.update(
                "Position Sizer", "ERROR", symbol, str(error)
            )
        except Exception as monitor_error:
            print(f"Monitoring warning: {monitor_error}")
        raise


def _calculate_position_size(trade, account, config=None):
    settings = DEFAULT_CONFIG.copy()

    if config is not None:
        if not isinstance(config, dict):
            return {"valid": False, "error": "Invalid configuration."}
        settings.update(config)

    if not isinstance(trade, dict) or not isinstance(account, dict):
        return {"valid": False, "error": "Invalid trade or account data."}

    required_trade = [
        "side", "entry_price", "stop_loss",
        "leverage", "risk_percent"
    ]

    for field in required_trade:
        if field not in trade:
            return {
                "valid": False,
                "error": f"Missing trade field: {field}"
            }

    if "equity" not in account:
        return {"valid": False, "error": "Missing account equity."}

    margin_mode = trade.get("margin_mode", "ISOLATED")
    if margin_mode not in ("ISOLATED", "CROSS"):
        return {"valid": False, "error": "Invalid margin mode."}

    side = trade["side"]
    entry = trade["entry_price"]
    stop = trade["stop_loss"]
    leverage = trade["leverage"]
    risk_percent = trade["risk_percent"]
    equity = account["equity"]

    if side not in ["LONG", "SHORT"]:
        return {"valid": False, "error": "Invalid trade direction."}

    values = {
        "entry price": entry,
        "stop loss": stop,
        "leverage": leverage,
        "risk percentage": risk_percent,
        "account equity": equity
    }

    for name, value in values.items():
        if not valid_number(value) or value <= 0:
            return {
                "valid": False,
                "error": f"Invalid {name}."
            }

    if entry == stop:
        return {"valid": False, "error": "Entry and stop-loss cannot be equal."}

    if side == "LONG" and stop >= entry:
        return {"valid": False, "error": "LONG stop-loss must be below entry."}

    if side == "SHORT" and stop <= entry:
        return {"valid": False, "error": "SHORT stop-loss must be above entry."}

    if leverage < 1 or leverage > settings["max_leverage"]:
        return {"valid": False, "error": "Leverage exceeds permitted limits."}

    if risk_percent > settings["max_risk_percent"]:
        return {"valid": False, "error": "Risk percentage exceeds permitted limits."}

    risk_amount = equity * risk_percent / 100
    stop_distance = abs(entry - stop)

    quantity = risk_amount / stop_distance
    notional_value = quantity * entry
    required_margin = notional_value / leverage

    if required_margin > equity:
        return {
            "valid": False,
            "error": "Required margin exceeds available account equity."
        }

    return {
        "valid": True,
        "side": side,
        "risk_amount": round(risk_amount, 8),
        "risk_percent": risk_percent,
        "entry_price": entry,
        "stop_loss": stop,
        "stop_distance": round(stop_distance, 8),
        "quantity": round(quantity, 8),
        "notional_value": round(notional_value, 8),
        "leverage": leverage,
        "required_margin": round(required_margin, 8),
        "remaining_equity": round(equity - required_margin, 8),
        "margin_mode": margin_mode,
        "execution": "DISABLED - CALCULATION ONLY"
    }


if __name__ == "__main__":
    print("AKUFO TRADING BRAIN - POSITION SIZER")
    print("Position Sizer module loaded.")
    print("Execution: DISABLED")
