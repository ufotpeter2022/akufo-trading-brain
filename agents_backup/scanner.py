import ccxt


# Binance USDT-M Futures public connection
exchange = ccxt.binanceusdm({
    "enableRateLimit": True,
    "options": {
        "defaultType": "future"
    }
})


def discover_symbols():
    """
    Discover all active USDT-margined perpetual futures.
    No fixed coin limit.
    """

    print("\nConnecting to Binance Futures...")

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
    print(" BINANCE USDT PERPETUAL DISCOVERY")
    print("================================")

    try:
        symbols = discover_symbols()

        print("\nDiscovery successful!")
        print(f"Total eligible markets: {len(symbols)}")

        print("\nFirst 20 markets (preview only):")

        for symbol in symbols[:20]:
            print(f"  {symbol}")

        print("\nAll eligible markets have been discovered.")
        print("No five-token or 30-token restriction.")

    except Exception as error:
        print("\nMarket discovery failed.")
        print(f"Error: {error}")


if __name__ == "__main__":
    run_scanner()
