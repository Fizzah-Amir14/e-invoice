"""Check that both API keys work and list the models each account can use.

Usage:  python scripts/check_apis.py
"""
import os

from dotenv import load_dotenv

load_dotenv()


def check_gemini() -> None:
    from google import genai

    key = os.getenv("GEMINI_API_KEY")
    if not key:
        print("Gemini: GEMINI_API_KEY missing in .env")
        return
    try:
        client = genai.Client(api_key=key)
        names = [
            m.name for m in client.models.list()
            if "generateContent" in (getattr(m, "supported_actions", None) or [])
        ]
        print(f"Gemini OK - {len(names)} text models:")
        for name in names:
            print("  ", name)
    except Exception as e:
        print(f"Gemini FAILED: {type(e).__name__}: {e}")


def check_groq() -> None:
    from groq import Groq

    key = os.getenv("GROQ_API_KEY")
    if not key:
        print("Groq: GROQ_API_KEY missing in .env")
        return
    try:
        client = Groq(api_key=key)
        ids = sorted(m.id for m in client.models.list().data)
        print(f"Groq OK - {len(ids)} models:")
        for model_id in ids:
            print("  ", model_id)
    except Exception as e:
        print(f"Groq FAILED: {type(e).__name__}: {e}")


if __name__ == "__main__":
    check_gemini()
    print()
    check_groq()