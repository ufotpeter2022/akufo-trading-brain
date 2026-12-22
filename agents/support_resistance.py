import math
import pandas as pd

from agents.scanner import exchange


def cluster_levels(levels, tolerance=0.002):
    if not levels:
        return []

    levels = sorted(float(x) for x in levels)
    clusters = [[levels[0]]]

    for level in levels[1:]:
        average = sum(clusters[-1]) / len(clusters[-1])

        if abs(level - average) / average <= tolerance:
            clusters[-1].append(level)
        else:
            clusters.append([level])

    return [
        round(sum(group) / len(group), 8)
        for group in clusters
    ]


def analyze_support_resistance(
    symbol,
    timeframe="15m",
    limit=250,
    tolerance=0.002
):
    try:
        candles = exchange.fetch_ohlcv(
            symbol,
            timeframe=timeframe,
            limit=limit
        )

        if not candles or len(candles) < 50:
            print("Insufficient market data.")
            return None

        df = pd.DataFrame(
            candles,
            columns=[
                "timestamp", "open", "high",
                "low", "close", "volume"
            ]
        )

        # Exclude the potentially incomplete candle.
        df = df.iloc[:-1].copy()

        if df.empty:
            return None

        for column in ["high", "low", "close"]:
            df[column] = pd.to_numeric(
                df[column], errors="coerce"
            )

        if df[["high", "low", "close"]].isna().any().any():
            return None

        if not all(
            math.isfinite(float(value))
            for column in ["high", "low", "close"]
            for value in df[column]
        ):
            return None

        current_price = float(df["close"].iloc[-1])

        if current_price <= 0:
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

        resistance_levels = cluster_levels(
            df.loc[swing_high, "high"].tolist(),
            tolerance
        )

        support_levels = cluster_levels(
            df.loc[swing_low, "low"].tolist(),
            tolerance
        )

        supports_below = [
            level for level in support_levels
            if level < current_price
        ]

        resistances_above = [
            level for level in resistance_levels
            if level > current_price
        ]

        nearest_support = (
            max(supports_below)
            if supports_below else None
        )

        nearest_resistance = (
            min(resistances_above)
            if resistances_above else None
        )

        support_distance = (
            round(
                (current_price - nearest_support)
                / current_price * 100, 3
            )
            if nearest_support is not None else None
        )

        resistance_distance = (
            round(
                (nearest_resistance - current_price)
                / current_price * 100, 3
            )
            if nearest_resistance is not None else None
        )

        return {
            "symbol": symbol,
            "timeframe": timeframe,
            "current_price": current_price,
            "nearest_support": nearest_support,
            "nearest_resistance": nearest_resistance,
            "support_distance_percent": support_distance,
            "resistance_distance_percent": resistance_distance,
            "support_levels": supports_below[-5:],
            "resistance_levels": resistances_above[:5]
        }

    except Exception as error:
        print(f"Support/Resistance Error ({symbol}): {error}")
        return None


if __name__ == "__main__":
    result = analyze_support_resistance("BTC/USDT:USDT", "15m")
    print(result)
