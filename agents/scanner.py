from agents.agent_monitor import agent_monitor

from agents.exchange_manager import (
    exchange,
    select_exchange,
    get_exchange_name
)


def discover_symbols():
    try:
        agent_monitor.update(
            "Market Scanner",
            "WORKING",
            activity="Discovering eligible USDT perpetual markets."
        )
    except Exception as error:
        print(f"Monitoring warning: {error}")

    try:
        symbols = _discover_symbols()

        try:
            agent_monitor.update(
                "Market Scanner",
                "COMPLETED",
                activity=f"Market discovery completed: {len(symbols)} eligible markets."
            )
        except Exception as error:
            print(f"Monitoring warning: {error}")

        return symbols

    except Exception as error:
        try:
            agent_monitor.update(
                "Market Scanner", "ERROR", activity=str(error)
            )
        except Exception as monitor_error:
            print(f"Monitoring warning: {monitor_error}")
        raise


def _discover_symbols():
    """
    Discover active USDT-settled perpetual futures
    on the currently selected exchange.
    """

    print(f"\nConnecting to {get_exchange_name().upper()} Futures...")

    markets = exchange.load_markets(reload=True)

    symbols = []

    for symbol, market in markets.items():

        if (
            market.get("swap") is True
            and market.get("linear") is True
            and market.get("contract") is True
            and market.get("quote") == "USDT"
            and market.get("settle") == "USDT"
            and market.get("active") is not False
            and market.get("expiry") is None
        ):
            symbols.append(symbol)

    return sorted(set(symbols))


def run_scanner():

    print("\n================================")
    print(" GROK MARKET SCANNER")
    print(f" {get_exchange_name().upper()} USDT PERPETUAL DISCOVERY")
    print("================================")

    try:
        symbols = discover_symbols()

        print("\nDiscovery successful!")
        print(f"Total eligible markets: {len(symbols)}")

        print("\nFirst 20 markets (preview only):")

        for symbol in symbols[:20]:
            print(f"  {symbol}")

    except Exception as error:
        print("\nMarket discovery failed.")
        print(f"Error: {error}")


if __name__ == "__main__":
    run_scanner()
