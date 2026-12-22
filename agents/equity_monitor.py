import math
from datetime import datetime, timezone

from agents.agent_monitor import agent_monitor


class EquityMonitor:
    def __init__(self, max_daily_loss_percent=10.0):
        self.max_daily_loss_percent = max_daily_loss_percent

    def evaluate(self, equity, day_start_equity, peak_equity=None):
        try:
            agent_monitor.update(
                "Equity Monitor", "WORKING", None,
                "Evaluating account equity and daily drawdown."
            )
        except Exception as error:
            print(f"Monitoring warning: {error}")

        try:
            result = self._evaluate(equity, day_start_equity, peak_equity)
            try:
                status = "COMPLETED" if result.get("valid") else "ERROR"
                activity = (
                    f"Daily loss: {result.get('daily_loss_percent')}%. "
                    f"Decision: {result.get('decision')}."
                    if result.get("valid")
                    else result.get("error", "Equity evaluation failed.")
                )
                agent_monitor.update("Equity Monitor", status, None, activity)
            except Exception as error:
                print(f"Monitoring warning: {error}")
            return result
        except Exception as error:
            try:
                agent_monitor.update("Equity Monitor", "ERROR", None, str(error))
            except Exception as monitor_error:
                print(f"Monitoring warning: {monitor_error}")
            raise

    def _evaluate(self, equity, day_start_equity, peak_equity=None):
        values = [equity, day_start_equity]

        if peak_equity is not None:
            values.append(peak_equity)

        if not all(
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value)
            and value > 0
            for value in values
        ):
            return {
                "valid": False,
                "error": "Equity values must be positive finite numbers."
            }

        if (
            not isinstance(self.max_daily_loss_percent, (int, float))
            or isinstance(self.max_daily_loss_percent, bool)
            or not math.isfinite(self.max_daily_loss_percent)
            or self.max_daily_loss_percent <= 0
        ):
            return {
                "valid": False,
                "error": "Invalid daily loss limit."
            }

        if peak_equity is None:
            peak_equity = max(equity, day_start_equity)

        peak_equity = max(peak_equity, equity)

        daily_loss = max(
            0.0,
            (day_start_equity - equity) / day_start_equity * 100
        )

        drawdown = max(
            0.0,
            (peak_equity - equity) / peak_equity * 100
        )

        trading_allowed = daily_loss < self.max_daily_loss_percent

        return {
            "valid": True,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "equity": equity,
            "day_start_equity": day_start_equity,
            "peak_equity": peak_equity,
            "daily_loss_percent": round(daily_loss, 4),
            "drawdown_percent": round(drawdown, 4),
            "daily_loss_limit_percent": self.max_daily_loss_percent,
            "trading_allowed": trading_allowed,
            "decision": "ALLOW TRADING" if trading_allowed else "HALT TRADING"
        }


if __name__ == "__main__":
    monitor = EquityMonitor()
    print(monitor.evaluate(10, 10, 10))
