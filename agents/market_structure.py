import math
import pandas as pd

from agents.scanner import exchange
from agents.agent_monitor import agent_monitor


def analyze_market_structure(symbol, timeframe="15m", limit=250):
    try:
        agent_monitor.update(
            "Market Structure Agent",
            "WORKING",
            symbol,
            f"Analyzing market structure on {timeframe}."
        )
    except Exception as error:
        print(f"Monitoring warning: {error}")

    result = _analyze_market_structure(symbol, timeframe, limit)

    try:
        agent_monitor.update(
            "Market Structure Agent",
            "COMPLETED" if result is not None else "ERROR",
            symbol,
            f"Market structure {timeframe}: "
            f"{'analysis completed' if result is not None else 'data unavailable'}."
        )
    except Exception as error:
        print(f"Monitoring warning: {error}")

    return result


def _analyze_market_structure(symbol, timeframe="15m", limit=250):
    try:
        candles = exchange.fetch_ohlcv(
            symbol,
            timeframe=timeframe,
            limit=limit
        )

        if not candles or len(candles) < 50:
            print("Insufficient market structure data.")
            return None

        df = pd.DataFrame(
            candles,
            columns=[
                "timestamp", "open", "high",
                "low", "close", "volume"
            ]
        )

        # Ignore the potentially incomplete candle.
        df = df.iloc[:-1].copy()

        for column in ["open", "high", "low", "close"]:
            df[column] = pd.to_numeric(
                df[column], errors="coerce"
            )

        if df[["open", "high", "low", "close"]].isna().any().any():
            return None

        for column in ["open", "high", "low", "close"]:
            if not all(
                math.isfinite(float(value))
                for value in df[column]
            ):
                return None

        if len(df) < 10:
            return None

        # Identify confirmed swing highs and lows.
        swing_high = (
            (df["high"] > df["high"].shift(1)) &
            (df["high"] > df["high"].shift(2)) &
            (df["high"] > df["high"].shift(-1)) &
            (df["high"] > df["high"].shift(-2))
        )

        swing_low = (
            (df["low"] < df["low"].shift(1)) &
            (df["low"] < df["low"].shift(2)) &
            (df["low"] < df["low"].shift(-1)) &
            (df["low"] < df["low"].shift(-2))
        )

        highs = df.loc[swing_high, "high"].tolist()
        lows = df.loc[swing_low, "low"].tolist()

        if len(highs) < 2 or len(lows) < 2:
            print("Not enough confirmed swing points.")
            return None

        previous_swing_high = float(highs[-2])
        latest_swing_high = float(highs[-1])

        previous_swing_low = float(lows[-2])
        latest_swing_low = float(lows[-1])

        # Determine the existing market trend.
        higher_high = latest_swing_high > previous_swing_high
        higher_low = latest_swing_low > previous_swing_low

        lower_high = latest_swing_high < previous_swing_high
        lower_low = latest_swing_low < previous_swing_low

        if higher_high and higher_low:
            trend = "BULLISH"
        elif lower_high and lower_low:
            trend = "BEARISH"
        else:
            trend = "RANGING"

        # Use the last two closed candles for break confirmation.
        previous_close = float(df["close"].iloc[-2])
        current_price = float(df["close"].iloc[-1])

        bullish_break = (
            previous_close <= latest_swing_high
            and current_price > latest_swing_high
        )

        bearish_break = (
            previous_close >= latest_swing_low
            and current_price < latest_swing_low
        )

        structure_event = "NO CONFIRMED BOS OR CHoCH"

        if bullish_break:
            if trend == "BEARISH":
                structure_event = "BULLISH CHoCH"
            elif trend == "BULLISH":
                structure_event = "BULLISH BOS"
            else:
                structure_event = "BULLISH RANGE BREAK"

        elif bearish_break:
            if trend == "BULLISH":
                structure_event = "BEARISH CHoCH"
            elif trend == "BEARISH":
                structure_event = "BEARISH BOS"
            else:
                structure_event = "BEARISH RANGE BREAK"

        return {
            "symbol": symbol,
            "timeframe": timeframe,
            "current_price": current_price,
            "previous_close": previous_close,
            "trend": trend,
            "previous_swing_high": previous_swing_high,
            "latest_swing_high": latest_swing_high,
            "previous_swing_low": previous_swing_low,
            "latest_swing_low": latest_swing_low,
            "structure_event": structure_event,
            "confirmation": "CLOSED CANDLE"
        }

    except Exception as error:
        print(f"Market Structure Error ({symbol}): {error}")
        return None


if __name__ == "__main__":
    result = analyze_market_structure("BTC/USDT:USDT", "15m")
    print(result)
