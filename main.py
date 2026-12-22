"""
AKUFO TRADING BRAIN
Central Multi-Agent Controller
Paper Trading Mode
"""

import time

from agents.supervisor import Supervisor
from agents.gemini_brain import check_gemini
from agents.engine_control import entries_are_enabled


SCAN_LIMIT = 5
SCAN_INTERVAL = 300


def run_operating_loop(brain):

    print("\nOPERATING LOOP STARTED")
    print("Mode: PAPER TRADING ONLY")
    print(f"Maximum symbols per scan: {SCAN_LIMIT}")
    print(f"Scan interval: {SCAN_INTERVAL} seconds")
    print("Press Ctrl+C to stop.\n")

    while True:
        try:
            config_result = brain.reload_config_from_file()
            if config_result.get("success") and config_result.get("changed"):
                print("CENTRAL SETTINGS UPDATED:", config_result["updated"])
            elif not config_result.get("success"):
                print("SETTINGS RELOAD REJECTED:", config_result.get("error"))

            print("\n--- POSITION MONITORING ---")

            monitoring = brain.monitor_open_positions()
            print("Monitoring success:", monitoring["success"])
            print("Positions checked:", monitoring["positions_checked"])
            print("Positions closed:", monitoring["closed_positions"])

            if monitoring.get("errors"):
                print("Monitoring errors:", monitoring["errors"])

            print("\n--- MARKET SCANNING ---")

            if not monitoring["success"]:
                print("Position monitoring failed. New scan skipped for safety.")
            elif not entries_are_enabled():
                print("NEW ENTRIES PAUSED. Existing positions remain under monitoring.")
            elif check_gemini():
                scan = brain.run_scan(max_symbols=SCAN_LIMIT)

                print("Scan success:", scan["success"])
                print("Symbols evaluated:", scan.get("symbols_evaluated", 0))
                print("Open positions:", scan.get("open_positions", 0))

                if not scan["success"]:
                    print("Scan error:", scan.get("error"))
            else:
                print("Gemini unavailable. New scan skipped.")

            print(f"\nNext cycle in {SCAN_INTERVAL} seconds.")
            time.sleep(SCAN_INTERVAL)

        except KeyboardInterrupt:
            print("\nOperating loop stopped by user.")
            break

        except Exception as error:
            print("\nOPERATING LOOP ERROR:", error)
            print("Retrying after 60 seconds.")
            time.sleep(SCAN_INTERVAL)


def main():

    print("\n" + "=" * 48)
    print("          AKUFO TRADING BRAIN")
    print("          MULTI-AGENT SYSTEM")
    print("=" * 48)

    try:
        print("\n[1] Initializing Supervisor...")

        brain = Supervisor()

        print("[OK] Supervisor initialized.")

        print("\n[2] Loading Paper Trading Account...")

        account = brain.paper_account.get_balance()

        print("[OK] Paper account loaded.")
        print(f"Initial capital: {account['initial_capital']:.2f} USDT")
        print(f"Current equity:  {account['equity']:.2f} USDT")
        print(f"Realized P&L:    {account['realized_pnl']:.2f} USDT")

        print("\n[3] Checking Gemini AI Engine...")

        if check_gemini():
            print("[OK] Gemini AI Engine available.")
        else:
            print("[WARNING] Gemini AI Engine unavailable.")
            print("The operating loop will skip new scans until Gemini recovers.")

        print("\n[4] System Configuration")
        print(f"Exchange:          {brain.config['exchange'].upper()}")
        print(f"Margin mode:       {brain.config['margin_mode']}")
        print(f"Maximum risk:      {brain.config['risk_percent']}%")
        print(f"Maximum leverage:  {brain.config['leverage']}x")
        print(f"Maximum positions: {brain.config['max_open_positions']}")
        print(f"Daily loss limit:  {brain.config['max_daily_loss_percent']}%")
        print(f"Minimum RR:        {brain.config['minimum_risk_reward']}:1")
        print(f"Lockout restart:   {brain.config['lockout_restart_mode']}")

        print("\n[5] Multi-Agent Architecture")

        agents = [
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

        for agent in agents:
            print(f"  [READY] {agent}")

        print("\n" + "=" * 48)
        print("SYSTEM INITIALIZATION COMPLETED")
        print("MODE: PAPER TRADING ONLY")
        print("NEW PAPER ENTRIES: CONTROLLED BY DASHBOARD")
        print("AUTOMATIC LIVE TRADING: DISABLED")
        print("=" * 48)

        run_operating_loop(brain)

    except KeyboardInterrupt:
        print("\nSystem stopped safely.")

    except Exception as error:
        print("\n[SYSTEM ERROR]")
        print(error)


if __name__ == "__main__":
    main()
