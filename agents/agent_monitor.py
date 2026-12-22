import json
import os
import threading
from pathlib import Path
from datetime import datetime, timezone


AGENT_NAMES = [
    "Market Scanner",
    "Technical Analyst",
    "Market Structure Agent",
    "AI Signal Agent",
    "Risk Manager",
    "Position Sizer",
    "Executor",
    "Logger",
    "Equity Monitor",
    "Supervisor"
]

VALID_STATUSES = {
    "IDLE",
    "WORKING",
    "COMPLETED",
    "ERROR"
}


class AgentMonitor:

    def __init__(self, status_file="logs/agent_status.json"):
        self.status_file = Path(status_file)
        self.status_file.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()

        self._initialize()

    @staticmethod
    def timestamp():
        return datetime.now(timezone.utc).isoformat()

    def _read(self):
        try:
            with self.status_file.open("r", encoding="utf-8") as file:
                data = json.load(file)

            if isinstance(data, dict):
                return data

        except (OSError, json.JSONDecodeError):
            pass

        return {}

    def _write(self, data):
        temporary_file = self.status_file.with_name(
            self.status_file.name + ".tmp"
        )

        with temporary_file.open("w", encoding="utf-8") as file:
            json.dump(data, file, indent=4)

        os.replace(temporary_file, self.status_file)

    def _initialize(self):
        with self.lock:
            data = self._read()
            now = self.timestamp()

            for name in AGENT_NAMES:
                if not isinstance(data.get(name), dict):
                    data[name] = {
                        "status": "IDLE",
                        "symbol": None,
                        "activity": "Waiting for activity.",
                        "last_updated": now
                    }

                elif data[name].get("status") == "WORKING":
                    data[name].update({
                        "status": "IDLE",
                        "symbol": None,
                        "activity": "Recovered after process restart.",
                        "last_updated": now
                    })

            self._write(data)

    def update(self, agent, status, symbol=None, activity=""):
        if agent not in AGENT_NAMES:
            raise ValueError(f"Unknown agent: {agent}")

        if status not in VALID_STATUSES:
            raise ValueError(f"Invalid agent status: {status}")

        with self.lock:
            data = self._read()

            data[agent] = {
                "status": status,
                "symbol": symbol,
                "activity": str(activity),
                "last_updated": self.timestamp()
            }

            self._write(data)

            return data[agent]


# One shared monitor for the entire trading system.
agent_monitor = AgentMonitor()
