import pandas as pd
from agents.scanner import exchange


def analyze_market_structure(symbol, timeframe="15m", limit=250):
    try:
        candles = exchange.fetch_ohlcv(
            symbol,
            timeframe=timeframe,
            limit=limit
        )

        if not candles or len(candles) < 50:
            print(f"Insufficient data: {symbol}")
            return None

        df = pd.DataFrame(
            candles,
            columns=[
                "timestamp", "open", "high",
                "low", "close", "volume"
            ]
        )

        # Confirmed swing highs and lows
        df["swing_high"] = (
            (df["high"] > df["high"].shift(1)) &
            (df["high"] > df["high"].shift(2)) &
            (df["high"] > df["high"].shift(-1)) &
            (df["high"] > df["high"].shift(-2))
        )

        df["swing_low"] = (
            (df["low"] < df["low"].shift(1)) &
            (df["low"] < df["low"].shift(2)) &
            (df["low"] < df["low"].shift(-1)) &
            (df["low"] < df["low"].shift(-2))
        )

        highs = df.loc[df["swing_high"], "high"].tail(2).tolist()
        lows = df.loc[df["swing_low"], "low"].tail(2).tolist()

        if len(highs) < 2 or len(lows) < 2:
            return None

        previous_high, latest_high = highs
        previous_low, latest_low = lows

        if latest_high > previous_high and latest_low > previous_low:
            trend = "BULLISH"
        elif latest_high < previous_high and latest_low < previous_low:
            trend = "BEARISH"
        else:
            trend = "RANGING"

        current_price = float(df["close"].iloc[-1])

        previous_trend = None
        if latest_high > previous_high and latest_low > previous_low:
            previous_trend = "BULLISH"
        elif latest_high < previous_high and latest_low < previous_low:
            previous_trend = "BEARISH"

        if current_price > latest_high:
            structure_event = "BULLISH BOS"
        elif current_price < latest_low:
            structure_event = "BEARISH BOS"
        else:
            structure_event = "NO CONFIRMED BOS"

        return {
            "symbol": symbol,
            "timeframe": timeframe,
            "current_price": current_price,
            "trend": trend,
            "latest_swing_high": latest_high,
            "latest_swing_low": latest_low,
            "structure_event": structure_event
        }

    except Exception as error:
        print(f"Market Structure Error ({symbol}): {error}")
        return None
