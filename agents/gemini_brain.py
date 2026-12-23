import os
import json
import urllib.request
import urllib.error
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

MODEL = "gemini-3.5-flash-lite"
api_key = os.getenv("GEMINI_API_KEY")


def ask_gemini(prompt):
    if not api_key:
        return None

    try:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/"
            f"models/{MODEL}:generateContent"
        )

        payload = {
            "contents": [
                {"parts": [{"text": prompt}]}
            ]
        }

        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": api_key
            },
            method="POST"
        )

        with urllib.request.urlopen(request, timeout=60) as response:
            result = json.loads(response.read().decode("utf-8"))

        parts = result["candidates"][0]["content"]["parts"]
        return "".join(part.get("text", "") for part in parts) or None

    except urllib.error.HTTPError as error:
        print(f"Gemini API HTTP Error: {error.code}")
        return None

    except Exception as error:
        print(f"Gemini API Error: {error}")
        return None


def check_gemini():
    if not api_key:
        print("GEMINI API KEY: MISSING")
        return False

    response = ask_gemini("Reply with exactly: GEMINI BRAIN ONLINE")

    if response:
        print("GEMINI BRAIN: ONLINE")
        print("AI RESPONSE:", response)
        return True

    print("GEMINI BRAIN: OFFLINE")
    return False
