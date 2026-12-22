import math
import pandas as pd

from agents.scanner import exchange
from agents.market_structure import analyze_market_structure


def calculate_stop_loss(
    symbol,
    side,
    entry_price=None,
    timeframe="15m",
    atr_period=14,
    buffer_atr=0.5
):
    if side not in ["LONG", "SHORT"]:
        return {"valid": False, "error": "Invalid trade direction."}

    if (
        isinstance(atr_period, bool)
        or not isinstance(atr_period, int)
        or atr_period < 2
    ):
        return {"valid": False, "error": "Invalid ATR period."}

    if (
        isinstance(buffer_atr, bool)
        or not isinstance(buffer_atr, (int, float))
        or not math.isfinite(buffer_atr)
        or buffer_atr <= 0
    ):
        return {"valid": False, "error": "Invalid ATR buffer."}

    try:
        structure = analyze_market_structure(symbol, timeframe)

        if not structure:
            return {
                "valid": False,
                "error": "Market structure data unavailable."
            }

        if entry_price is None:
            entry_price = structure["current_price"]

        if (
            isinstance(entry_price, bool)
            or not isinstance(entry_price, (int, float))
            or not math.isfinite(entry_price)
            or entry_price <= 0
        ):
            return {"valid": False, "error": "Invalid entry price."}

        candles = exchange.fetch_ohlcv(
            symbol,
            timeframe=timeframe,
            limit=atr_period + 30
        )

        if not candles or len(candles) < atr_period + 3:
            return {"valid": False, "error": "Insufficient ATR data."}

        df = pd.DataFrame(
            candles,
            columns=[
                "timestamp", "open", "high",
                "low", "close", "volume"
            ]
        )

        # Exclude the potentially incomplete candle.
        df = df.iloc[:-1].copy()

        for column in ["high", "low", "close"]:
            df[column] = pd.to_numeric(
                df[column], errors="coerce"
            )

        if df[["high", "low", "close"]].isna().any().any():
            return {"valid": False, "error": "Invalid candle data."}

        if not all(
            math.isfinite(float(value))
            for column in ["high", "low", "close"]
            for value in df[column]
        ):
            return {"valid": False, "error": "Non-finite candle data."}

        previous_close = df["close"].shift(1)

        true_range = pd.concat(
            [
                df["high"] - df["low"],
                (df["high"] - previous_close).abs(),
                (df["low"] - previous_close).abs()
            ],
            axis=1
        ).max(axis=1)

        atr = float(true_range.iloc[-atr_period:].mean())

        if not math.isfinite(atr) or atr <= 0:
            return {"valid": False, "error": "ATR calculation failed."}

        buffer = atr * buffer_atr

        if side == "LONG":
            candidates = [
                structure.get("previous_swing_low"),
                structure.get("latest_swing_low")
            ]
            valid_levels = [
                float(level) for level in candidates
                if isinstance(level, (int, float))
                and not isinstance(level, bool)
                and math.isfinite(level)
                and 0 < level < entry_price
            ]

            if not valid_levels:
                return {
                    "valid": False,
                    "error": "No confirmed swing low below entry."
                }

            swing_level = valid_levels[-1]
            stop_loss = swing_level - buffer

        else:
            candidates = [
                structure.get("previous_swing_high"),
                structure.get("latest_swing_high")
            ]
            valid_levels = [
                float(level) for level in candidates
                if isinstance(level, (int, float))
                and not isinstance(level, bool)
                and math.isfinite(level)
                and level > entry_price
            ]

            if not valid_levels:
                return {
                    "valid": False,
                    "error": "No confirmed swing high above entry."
                }

            swing_level = valid_levels[-1]
            stop_loss = swing_level + buffer

        distance = abs(entry_price - stop_loss)

        return {
            "valid": True,
            "symbol": symbol,
            "side": side,
            "entry_price": round(float(entry_price), 8),
            "stop_loss": round(stop_loss, 8),
            "structure_level": round(float(swing_level), 8),
            "atr": round(atr, 8),
            "buffer": round(buffer, 8),
            "buffer_atr": buffer_atr,
            "stop_distance": round(distance, 8),
            "stop_distance_percent": round(
                distance / entry_price * 100, 3
            ),
            "timeframe": timeframe,
            "method": "CONFIRMED SWING + ATR BUFFER"
        }

    except Exception as error:
        return {
            "valid": False,
            "error": f"Stop-loss calculation failed: {error}"
        }


if __name__ == "__main__":
    for direction in ["LONG", "SHORT"]:
        print(
            direction,
            calculate_stop_loss(
                "BTC/USDT:USDT",
                direction,
                timeframe="15m"
            )
        )
