"""
test_api.py — Task 1.5
Quick Gemini API verification via direct REST call.
Run: python test_api.py
"""
import os, requests, certifi
from dotenv import load_dotenv

load_dotenv()
api_key = os.getenv("GEMINI_API_KEY", "")
if not api_key or api_key == "your_gemini_api_key_here":
    print("ERROR: Set GEMINI_API_KEY in your .env file first!")
    raise SystemExit(1)

url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={api_key}"
payload = {"contents": [{"parts": [{"text": "Say exactly: Gemini API working for Team Antigravity!"}]}]}
resp = requests.post(url, json=payload, timeout=30, verify=certifi.where())
resp.raise_for_status()
text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
print("OK Gemini API test:", text.strip())
