"""
live_demo.py — Live demo showing real Gemini answers
"""
import requests, json, certifi, os, time

BASE = "http://localhost:8000"
CA = certifi.where()

def divider(title):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}\n")

def chat(query, company=None, role=None, session_id="demo"):
    payload = {"query": query, "session_id": session_id, "company": company, "role": role}
    r = requests.post(f"{BASE}/chat", json=payload, timeout=60)
    r.raise_for_status()
    return r.json()

# ══════════════════════════════════════════════════
divider("DEMO 1: 'What is the Amazon interview process?'")
# ══════════════════════════════════════════════════
resp = chat("What is the Amazon interview process?", company="Amazon")
print(f"Answer:\n{resp['answer']}")
if resp.get("source"):
    s = resp["source"]
    print(f"\n  Source: {s['company']} | {s['role']} | {s['year']}")
print(f"  Chunks used: {resp['chunks_used']} | Fallback: {resp['is_fallback']}")

time.sleep(2)

# ══════════════════════════════════════════════════
divider("DEMO 2: 'TCS interview rounds and tips'")
# ══════════════════════════════════════════════════
resp = chat("What are the TCS interview rounds and tips?", company="TCS")
print(f"Answer:\n{resp['answer']}")
if resp.get("source"):
    s = resp["source"]
    print(f"\n  Source: {s['company']} | {s['role']} | {s['year']}")
print(f"  Chunks used: {resp['chunks_used']} | Fallback: {resp['is_fallback']}")

time.sleep(2)

# ══════════════════════════════════════════════════
divider("DEMO 3: Multi-turn — Google follow-up")
# ══════════════════════════════════════════════════
sid = "multiturn-demo"
print("Turn 1: 'What is the Google SWE interview like?'")
r1 = chat("What is the Google SWE interview like?", session_id=sid)
print(f"Answer:\n{r1['answer']}\n")

time.sleep(2)

print("Turn 2: 'Tell me more about the coding rounds'")
r2 = chat("Tell me more about the coding rounds", session_id=sid)
print(f"Answer:\n{r2['answer']}")
if r2.get("source"):
    s = r2["source"]
    print(f"\n  Source: {s['company']} | {s['role']} | {s['year']}")

time.sleep(2)

# ══════════════════════════════════════════════════
divider("DEMO 4: Fallback — Unknown company")
# ══════════════════════════════════════════════════
resp = chat("What is the XYZ Corp interview?", company="XYZCorp_NotInDB")
print(f"Answer:\n{resp['answer']}")
print(f"  Fallback: {resp['is_fallback']} | Source: {resp['source']}")

# ══════════════════════════════════════════════════
divider("DEMO COMPLETE")
# ══════════════════════════════════════════════════
print("All features demonstrated successfully!")
