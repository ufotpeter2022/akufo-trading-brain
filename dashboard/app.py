import json
import os
import sys
import subprocess
import fcntl
from pathlib import Path
from flask import Flask, jsonify, render_template, request
from agents.engine_control import read_control, set_entries_enabled

ROOT = Path(__file__).resolve().parent.parent
LOGS = ROOT / "logs"
CONFIG = ROOT / "config"

app = Flask(__name__)

ENGINE_PID_FILE = LOGS / "engine.pid"
ENGINE_LOCK_FILE = LOGS / "engine.lock"
ENGINE_LOG_FILE = LOGS / "engine.log"


def engine_process_info():
    data = read_json(ENGINE_PID_FILE, {})
    pid = data.get("pid") if isinstance(data, dict) else None

    if not isinstance(pid, int) or pid <= 0:
        return {"running": False, "pid": None}

    try:
        os.kill(pid, 0)
        command = Path(f"/proc/{pid}/cmdline").read_bytes()
        expected = str(ROOT / "main.py").encode()

        if expected not in command:
            return {"running": False, "pid": None}

        return {"running": True, "pid": pid}
    except (OSError, ProcessLookupError):
        return {"running": False, "pid": None}


def toggle_engine():
    LOGS.mkdir(parents=True, exist_ok=True)

    with ENGINE_LOCK_FILE.open("a", encoding="utf-8") as lock_file:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)

        process = engine_process_info()
        control = read_control()

        if process["running"] and control["entries_enabled"]:
            state = set_entries_enabled(False)
            return {
                "success": True,
                "action": "STOPPED",
                "process_running": True,
                "entries_enabled": state["entries_enabled"]
            }

        if not process["running"]:
            set_entries_enabled(False)

            python_executable = ROOT / ".venv" / "bin" / "python"
            if not python_executable.exists():
                python_executable = Path(sys.executable)

            with ENGINE_LOG_FILE.open("a", encoding="utf-8") as log_file:
                child = subprocess.Popen(
                    [str(python_executable), "-u", str(ROOT / "main.py")],
                    cwd=str(ROOT),
                    stdout=log_file,
                    stderr=subprocess.STDOUT,
                    start_new_session=True
                )

            ENGINE_PID_FILE.write_text(
                json.dumps({"pid": child.pid}, indent=4) + "\n",
                encoding="utf-8"
            )

        state = set_entries_enabled(True)

        return {
            "success": True,
            "action": "STARTED",
            "process_running": True,
            "entries_enabled": state["entries_enabled"]
        }


def read_json(path, default):
    try:
        with path.open("r", encoding="utf-8") as file:
            return json.load(file)
    except (OSError, json.JSONDecodeError):
        return default


def read_recent_logs(limit=10):
    path = LOGS / "trading_brain.jsonl"
    events = []

    try:
        with path.open("r", encoding="utf-8") as file:
            for line in file:
                try:
                    events.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    except OSError:
        pass

    return events[-limit:][::-1]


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

VALID_AGENT_STATUSES = {"IDLE", "WORKING", "COMPLETED", "ERROR"}


def read_agent_status():
    data = read_json(LOGS / "agent_status.json", {})
    if not isinstance(data, dict):
        data = {}

    agents = []
    for name in AGENT_NAMES:
        item = data.get(name)
        if not isinstance(item, dict):
            item = {}

        status = item.get("status", "IDLE")
        if status not in VALID_AGENT_STATUSES:
            status = "IDLE"

        agents.append({
            "name": name,
            "status": status,
            "symbol": item.get("symbol"),
            "activity": str(item.get("activity", "Waiting for activity.")),
            "last_updated": item.get("last_updated")
        })

    return agents


@app.route("/api/engine/toggle", methods=["POST"])
def engine_toggle_api():
    try:
        return jsonify(toggle_engine())
    except Exception as error:
        app.logger.exception("Engine toggle failed")
        return jsonify({
            "success": False,
            "error": str(error)
        }), 500




@app.route("/api/settings", methods=["POST"])
def update_settings_api():
    updates = request.get_json(silent=True)
    if not isinstance(updates, dict) or not updates:
        return jsonify({"success": False, "error": "Provide a non-empty JSON settings object."}), 400

    allowed = {
        "minimum_confidence", "risk_percent", "leverage",
        "minimum_risk_reward", "max_open_positions",
        "max_daily_loss_percent", "lockout_restart_mode", "margin_mode"
    }
    unknown = set(updates) - allowed
    if unknown:
        return jsonify({"success": False, "error": "Unsupported settings: " + ", ".join(sorted(unknown))}), 400

    settings_path = CONFIG / "settings.json"
    current = read_json(settings_path, None)
    if not isinstance(current, dict):
        return jsonify({"success": False, "error": "Existing settings file is missing or invalid."}), 500

    candidate = dict(current)
    candidate.update(updates)

    def number(value):
        return isinstance(value, (int, float)) and not isinstance(value, bool)

    confidence = candidate.get("minimum_confidence", 70)
    risk = candidate.get("risk_percent", 3.0)
    leverage = candidate.get("leverage", 15)
    reward = candidate.get("minimum_risk_reward", 2.0)
    positions = candidate.get("max_open_positions", 10)
    daily_loss = candidate.get("max_daily_loss_percent", 25.0)
    restart = candidate.get("lockout_restart_mode", "MIDNIGHT")
    margin = candidate.get("margin_mode", "ISOLATED")

    valid = (
        type(confidence) is int and 0 <= confidence <= 100
        and number(risk) and 0 < risk <= 3
        and type(leverage) is int and 1 <= leverage <= 15
        and number(reward) and reward >= 2
        and type(positions) is int and 1 <= positions <= 10
        and number(daily_loss) and 0 < daily_loss <= 25
        and restart in ("MANUAL", "ALTERNATIVE", "MIDNIGHT")
        and margin in ("ISOLATED", "CROSS")
    )
    if not valid:
        return jsonify({"success": False, "error": "Settings rejected. Limits: risk 0-3%, leverage 1-15x, reward ratio at least 2, positions 1-10, daily loss 0-25%, confidence 0-100, valid restart mode and margin mode."}), 400

    temporary_path = settings_path.with_suffix(".tmp")
    try:
        CONFIG.mkdir(parents=True, exist_ok=True)
        with temporary_path.open("w", encoding="utf-8") as file:
            json.dump(candidate, file, indent=4)
            file.write("\n")
        temporary_path.replace(settings_path)
    except OSError:
        app.logger.exception("Settings save failed")
        try:
            temporary_path.unlink(missing_ok=True)
        except OSError:
            pass
        return jsonify({"success": False, "error": "Could not save settings."}), 500

    return jsonify({
        "success": True,
        "message": "Settings saved. The engine will apply them on its next configuration reload.",
        "settings": candidate,
    })

@app.route("/")
def dashboard():
    return render_template("index.html")


@app.route("/api/dashboard")
def dashboard_data():
    account = read_json(LOGS / "paper_account.json", {})
    orders_data = read_json(LOGS / "paper_orders.json", {})
    rotation = read_json(LOGS / "scan_rotation.json", {})
    lockout = read_json(LOGS / "daily_lockout.json", {})
    settings = read_json(CONFIG / "settings.json", {})

    if not isinstance(account, dict):
        account = {}
    if not isinstance(orders_data, dict):
        orders_data = {}
    if not isinstance(rotation, dict):
        rotation = {}
    if not isinstance(lockout, dict):
        lockout = {}
    if not isinstance(settings, dict):
        settings = {}

    orders = list(orders_data.values())
    open_positions = [
        order for order in orders
        if isinstance(order, dict) and order.get("status") == "PAPER_OPEN"
    ]
    closed_positions = [
        order for order in orders
        if isinstance(order, dict) and order.get("status") == "PAPER_CLOSED"
    ]

    agents = read_agent_status()

    return jsonify({
        "account": account,
        "open_positions": open_positions,
        "closed_positions": closed_positions[-10:][::-1],
        "open_position_count": len(open_positions),
        "max_open_positions": settings.get("max_open_positions", 10),
        "rotation": rotation,
        "lockout": lockout,
        "settings": settings,
        "recent_activity": read_recent_logs(),
        "agents": agents,
        "engine": {
            **engine_process_info(),
            "entries_enabled": read_control()["entries_enabled"]
        },
        "system": {
            "mode": "PAPER TRADING ONLY",
            "live_trading": False,
            "exchange": settings.get("exchange", rotation.get("exchange", "binance")).upper(),
            "daily_loss_limit_percent": settings.get("max_daily_loss_percent", 25),
            "max_risk_percent": settings.get("risk_percent", 3),
            "max_leverage": settings.get("leverage", 15),
            "margin_mode": settings.get("margin_mode", "ISOLATED")
        }
    })


if __name__ == "__main__":
    print("AKUFO TRADING BRAIN - WEBSITE DASHBOARD")
    print("Read-only mode. Trading execution is disabled.")
    app.run(host="127.0.0.1", port=5001, debug=False)
