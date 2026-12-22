import os
from pathlib import Path
from dotenv import load_dotenv
from google import genai

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")

MODEL = "gemini-3.5-flash-lite"

api_key = os.getenv("GEMINI_API_KEY")

client = genai.Client(api_key=api_key) if api_key else None


def ask_gemini(prompt):
    if client is None:
        return None

    try:
        response = client.models.generate_content(
            model=MODEL,
            contents=prompt
        )
        return response.text

    except Exception as error:
        print(f"Gemini API Error: {error}")
        return None


def check_gemini():
    if client is None:
        return False

    response = ask_gemini(
        "Reply with exactly: GEMINI BRAIN ONLINE"
    )

    if response:
        print("GEMINI BRAIN: ONLINE")
        print("AI RESPONSE:", response)
        return True

    print("GEMINI BRAIN: OFFLINE")
    return False
