import ccxt


SUPPORTED_EXCHANGES = {
    "binance": "binanceusdm",
    "mexc": "mexc",
    "bybit": "bybit",
    "okx": "okx"
}


class ExchangeManager:

    def __init__(self, preferred="binance"):
        self.name = None
        self.client = None
        self.select(preferred)

    def select(self, name):

        if not isinstance(name, str):
            raise ValueError("Exchange name must be a string.")

        name = name.strip().lower()

        if name not in SUPPORTED_EXCHANGES:
            raise ValueError(
                f"Unsupported exchange: {name}. "
                f"Choose from: {', '.join(SUPPORTED_EXCHANGES)}"
            )

        exchange_class = getattr(ccxt, SUPPORTED_EXCHANGES[name])

        options = {
            "enableRateLimit": True,
            "options": {
                "defaultType": "future" if name == "binance" else "swap"
            }
        }

        new_client = exchange_class(options)

        self.client = new_client
        self.name = name

        print(f"Selected exchange: {name.upper()}")

        return True


class ExchangeProxy:

    def __init__(self, manager):
        self.manager = manager

    def __getattr__(self, attribute):
        return getattr(self.manager.client, attribute)


exchange_manager = ExchangeManager("binance")
exchange = ExchangeProxy(exchange_manager)


def select_exchange(name):
    return exchange_manager.select(name)


def get_exchange_name():
    return exchange_manager.name


def get_exchange():
    return exchange_manager.client
