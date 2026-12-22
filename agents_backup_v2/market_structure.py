import math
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

        # Exclude the latest candle because it may still be forming.
        df = df.iloc[:-1].copy()

        price_columns = ["open", "high", "low", "close"]

        for column in price_columns:
            df[column] = pd.to_numeric(
                df[column], errors="coerce"
            )

        if df[price_columns].isna().any().any():
            print("Invalid candle price data.")
            return None

        for column in price_columns:
            if not all(math.isfinite(float(x)) for x in df[column]):
                print("Non-finite candle price data.")
                return None

        # A swing requires two candles on each side.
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
            print("Not enough confirmed swing points.")
            return None

        previous_high, latest_high = map(float, highs)
        previous_low, latest_low = map(float, lows)

        if latest_high > previous_high and latest_low > previous_low:
            trend = "BULLISH"
        elif latest_high < previous_high and latest_low < previous_low:
            trend = "BEARISH"
        else:
            trend = "RANGING"

        # The last row is now the most recent closed candle.
        last_candle = df.iloc[-1]
        current_price = float(last_candle["close"])

        # Breakout must be confirmed by a closed candle.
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
            "previous_swing_high": previous_high,
            "latest_swing_high": latest_high,
            "previous_swing_low": previous_low,
            "latest_swing_low": latest_low,
            "structure_event": structure_event,
            "confirmation": "CLOSED CANDLE"
        }

    except Exception as error:
        print(f"Market Structure Error ({symbol}): {error}")
        return None
