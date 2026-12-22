import json
import math

from agents.gemini_brain import ask_gemini
from agents.agent_monitor import agent_monitor
from agents.technical_analyst import calculate_indicators
from agents.market_structure import analyze_market_structure
from agents.support_resistance import analyze_support_resistance


TIMEFRAMES = ["5m", "15m", "1h", "4h"]


def valid_data(data):
    if not isinstance(data, dict):
        return False

    required = [
        "close", "ema_20", "ema_50", "ema_200",
        "rsi", "macd", "macd_signal", "vwap",
        "volume", "volume_average"
    ]

    for key in required:
        value = data.get(key)

        if not isinstance(value, (int, float)):
            return False

        if not math.isfinite(value):
            return False

    return True


def get_market_data(symbol):
    results = {}

    for timeframe in TIMEFRAMES:
        print(f"Collecting {symbol} data on {timeframe}...")

        data = calculate_indicators(symbol, timeframe)

        if not valid_data(data):
            print(f"Missing or invalid indicator data: {timeframe}")
            return None

        results[timeframe] = data

    structure = analyze_market_structure(symbol, "15m")

    if not structure:
        print("Market structure data unavailable.")
        return None

    results["market_structure"] = structure

    levels = analyze_support_resistance(symbol, "15m")

    if not isinstance(levels, dict):
        print("Support and resistance data unavailable.")
        return None

    current_price = levels.get("current_price")

    if (
        not isinstance(current_price, (int, float))
        or not math.isfinite(current_price)
        or current_price <= 0
    ):
        print("Invalid support and resistance price data.")
        return None

    results["support_resistance"] = levels

    return results


def request_ai_decision(symbol, market_data):
    try:
        agent_monitor.update(
            "AI Signal Agent",
            "WORKING",
            symbol,
            "Requesting and validating Gemini trading decision."
        )
    except Exception as error:
        print(f"Monitoring warning: {error}")

    try:
        result = _request_ai_decision(symbol, market_data)

        try:
            agent_monitor.update(
                "AI Signal Agent",
                "COMPLETED" if result is not None else "ERROR",
                symbol,
                (
                    f"Gemini decision: {result['decision']} "
                    f"({result['confidence']}% confidence)."
                    if result is not None
                    else "Gemini response unavailable or invalid."
                )
            )
        except Exception as error:
            print(f"Monitoring warning: {error}")

        return result

    except Exception as error:
        try:
            agent_monitor.update(
                "AI Signal Agent", "ERROR", symbol, str(error)
            )
        except Exception as monitor_error:
            print(f"Monitoring warning: {monitor_error}")
        raise


def _request_ai_decision(symbol, market_data):
    prompt = f"""
You are the decision engine of Akufo Trading Brain.

Evaluate the following cryptocurrency futures market data.

SYMBOL: {symbol}

MARKET DATA:
{json.dumps(market_data, allow_nan=False)}

Evaluate:
1. 4h major trend.
2. 1h broader trend.
3. 15m short-term trend and market structure.
4. 5m entry conditions.
5. EMA alignment, RSI, MACD, VWAP and volume.
6. Nearest support and resistance levels.
7. Distance between current price and nearby support or resistance.
8. Whether the evidence supports a LONG or SHORT setup.

Support and resistance levels are historical reaction areas,
not guaranteed reversal points.

Return ONLY a valid JSON object in this exact format:

{{
  "decision": "LONG",
  "confidence": 75,
  "reason": "Brief explanation"
}}

Allowed decisions: LONG, SHORT, NO_TRADE.

Rules:
- Do not invent prices.
- Do not invent missing market data.
- Do not force a trade.
- Return NO_TRADE when timeframes conflict or evidence is weak.
- Consider nearby resistance before suggesting LONG.
- Consider nearby support before suggesting SHORT.
- Do not generate entry, stop-loss or take-profit prices.
- Confidence must be a whole number from 0 to 100.
- Be conservative. Protect capital.
"""

    response = ask_gemini(prompt)

    if not response:
        print("Gemini did not return a decision.")
        return None

    try:
        cleaned = response.strip()

        if cleaned.startswith("```"):
            cleaned = cleaned.split("\n", 1)[1]
            cleaned = cleaned.rsplit("```", 1)[0].strip()

        decision = json.loads(cleaned)

        if not isinstance(decision, dict):
            return None

        if decision.get("decision") not in ["LONG", "SHORT", "NO_TRADE"]:
            return None

        confidence = decision.get("confidence")

        if type(confidence) is not int or not 0 <= confidence <= 100:
            return None

        reason = decision.get("reason")

        if not isinstance(reason, str) or not reason.strip():
            return None

        return {
            "decision": decision["decision"],
            "confidence": confidence,
            "reason": reason.strip()
        }

    except (ValueError, TypeError, IndexError):
        print("Gemini returned an invalid response.")
        return None


def analyze_symbol(symbol):
    print("\n" + "=" * 45)
    print("AKUFO TRADING BRAIN - SIGNAL AGENT")
    print("=" * 45)

    market_data = get_market_data(symbol)

    if market_data is None:
        print("SIGNAL: NO_TRADE")
        print("Reason: Essential market data is unavailable.")
        return None

    ai_decision = request_ai_decision(symbol, market_data)

    if ai_decision is None:
        print("SIGNAL: NO_TRADE")
        print("Reason: AI decision could not be validated.")
        return None

    result = {
        "symbol": symbol,
        "decision": ai_decision["decision"],
        "confidence": ai_decision["confidence"],
        "reason": ai_decision["reason"],
        "execution": "DISABLED - ANALYSIS ONLY"
    }

    print("\nSIGNAL RESULT")
    print("-" * 45)
    print(f"Symbol: {result['symbol']}")
    print(f"Decision: {result['decision']}")
    print(f"Confidence: {result['confidence']}%")
    print(f"Reason: {result['reason']}")
    print(f"Execution: {result['execution']}")

    return result


if __name__ == "__main__":
    analyze_symbol("BTC/USDT:USDT")
