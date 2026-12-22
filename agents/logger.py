import json
from pathlib import Path
from datetime import datetime, timezone

from agents.agent_monitor import agent_monitor


class TradingLogger:
    def __init__(self, log_file="logs/trading_brain.jsonl"):
        self.log_file = Path(log_file)
        self.log_file.parent.mkdir(parents=True, exist_ok=True)

    def log_event(self, event_type, data=None):
        event_data = data if isinstance(data, dict) else {}
        symbol = event_data.get("symbol")

        try:
            agent_monitor.update(
                "Logger", "WORKING", symbol,
                f"Recording event: {event_type}."
            )
        except Exception as error:
            print(f"Monitoring warning: {error}")

        try:
            result = self._log_event(event_type, data)

            try:
                success = (
                    isinstance(result, dict)
                    and result.get("success") is True
                )
                agent_monitor.update(
                    "Logger",
                    "COMPLETED" if success else "ERROR",
                    symbol,
                    (
                        f"Event saved: {event_type}."
                        if success
                        else f"Event logging failed: {result.get('error', 'Unknown error')}."
                    )
                )
            except Exception as error:
                print(f"Monitoring warning: {error}")

            return result

        except Exception as error:
            try:
                agent_monitor.update(
                    "Logger", "ERROR", symbol, str(error)
                )
            except Exception as monitor_error:
                print(f"Monitoring warning: {monitor_error}")
            raise

    def _log_event(self, event_type, data=None):
        if not isinstance(event_type, str) or not event_type.strip():
            return {"success": False, "error": "Invalid event type."}

        if data is not None and not isinstance(data, dict):
            return {"success": False, "error": "Event data must be a dictionary."}

        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event_type": event_type.strip(),
            "data": data or {}
        }

        try:
            with self.log_file.open("a", encoding="utf-8") as file:
                file.write(json.dumps(record, default=str) + "\n")

            return {"success": True, "record": record}

        except OSError as error:
            return {"success": False, "error": str(error)}


if __name__ == "__main__":
    logger = TradingLogger()
    result = logger.log_event(
        "LOGGER_TEST",
        {"message": "AKUFO TRADING BRAIN logger initialized."}
    )
    print(result)
