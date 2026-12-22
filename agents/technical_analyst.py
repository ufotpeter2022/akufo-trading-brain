import pandas as pd
from agents.scanner import exchange
from agents.agent_monitor import agent_monitor


def calculate_indicators(symbol, timeframe="15m", limit=250):
    agent_monitor.update(
        "Technical Analyst",
        "WORKING",
        symbol,
        f"Calculating indicators on {timeframe}."
    )

    try:
        result = _calculate_indicators(symbol, timeframe, limit)

        agent_monitor.update(
            "Technical Analyst",
            "COMPLETED" if result is not None else "ERROR",
            symbol,
            f"Indicator calculation {timeframe}: "
            f"{'completed' if result is not None else 'data unavailable'}."
        )

        return result

    except Exception as error:
        agent_monitor.update(
            "Technical Analyst", "ERROR", symbol, str(error)
        )
        raise


def _calculate_indicators(symbol, timeframe="15m", limit=250):

    try:
        candles = exchange.fetch_ohlcv(
            symbol,
            timeframe=timeframe,
            limit=limit
        )

        if not candles or len(candles) < 200:
            print(f"Insufficient candle data: {symbol}")
            return None

        df = pd.DataFrame(
            candles,
            columns=[
                "timestamp", "open", "high",
                "low", "close", "volume"
            ]
        )

        for period in [20, 50, 200]:
            df[f"ema_{period}"] = (
                df["close"].ewm(
                    span=period,
                    adjust=False
                ).mean()
            )

        delta = df["close"].diff()

        gain = delta.clip(lower=0)
        loss = -delta.clip(upper=0)

        avg_gain = gain.ewm(
            alpha=1/14,
            adjust=False,
            min_periods=14
        ).mean()

        avg_loss = loss.ewm(
            alpha=1/14,
            adjust=False,
            min_periods=14
        ).mean()

        rs = avg_gain / avg_loss.replace(0, float("nan"))

        df["rsi"] = 100 - (100 / (1 + rs))

        ema_fast = df["close"].ewm(
            span=12, adjust=False
        ).mean()

        ema_slow = df["close"].ewm(
            span=26, adjust=False
        ).mean()

        df["macd"] = ema_fast - ema_slow

        df["macd_signal"] = df["macd"].ewm(
            span=9, adjust=False
        ).mean()

        typical_price = (
            df["high"] + df["low"] + df["close"]
        ) / 3

        df["vwap"] = (
            (typical_price * df["volume"]).cumsum()
            / df["volume"].cumsum()
        )

        df["volume_average"] = (
            df["volume"].rolling(20).mean()
        )

        latest = df.iloc[-1]

        return {
            "symbol": symbol,
            "timeframe": timeframe,
            "close": float(latest["close"]),
            "ema_20": float(latest["ema_20"]),
            "ema_50": float(latest["ema_50"]),
            "ema_200": float(latest["ema_200"]),
            "rsi": float(latest["rsi"]),
            "macd": float(latest["macd"]),
            "macd_signal": float(latest["macd_signal"]),
            "vwap": float(latest["vwap"]),
            "volume": float(latest["volume"]),
            "volume_average": float(latest["volume_average"])
        }

    except Exception as error:
        print(f"Technical Analysis Error ({symbol}): {error}")
        return None
