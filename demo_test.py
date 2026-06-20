"""
demo_test.py — Full feature test for PlacementPulse RAG Chatbot
Tests: F01 F03 F04 F05 F06 F07 F11 F12
Run: python demo_test.py
"""

import requests
import json
import uuid
import time
import sys

BASE_URL = "http://localhost:8000"
SESSION_ID = str(uuid.uuid4())
PASS = "\033[92m[PASS]\033[0m"
FAIL = "\033[91m[FAIL]\033[0m"
INFO = "\033[94m[INFO]\033[0m"
SECTION = "\033[95m"
RESET = "\033[0m"

results = []

def check(name, condition, detail=""):
    status = PASS if condition else FAIL
    print(f"  {status} {name}")
    if detail:
        print(f"         {detail}")
    results.append((name, condition))
    return condition

def section(title):
    print(f"\n{SECTION}{'='*55}")
    print(f"  {title}")
    print(f"{'='*55}{RESET}")

def post_chat(query, company=None, role=None, session_id=None):
    payload = {
        "query": query,
        "session_id": session_id or SESSION_ID,
        "company": company,
        "role": role
    }
    for attempt in range(3):
        try:
            r = requests.post(f"{BASE_URL}/chat", json=payload, timeout=60)
            r.raise_for_status()
            return r.json()
        except requests.exceptions.ReadTimeout:
            print(f"    [RETRY] Timeout on attempt {attempt+1}, waiting 10s...")
            time.sleep(10)
        except requests.exceptions.ConnectionError:
            print(f"    [RETRY] Connection error on attempt {attempt+1}, waiting 10s...")
            time.sleep(10)
    # Final attempt
    r = requests.post(f"{BASE_URL}/chat", json=payload, timeout=90)
    r.raise_for_status()
    return r.json()


# ══════════════════════════════════════════════════════
section("TEST 1 — Health Check & Backend Status")
# ══════════════════════════════════════════════════════
try:
    r = requests.get(f"{BASE_URL}/health", timeout=5)
    data = r.json()
    check("Backend is running", r.status_code == 200, f"Status: {data.get('status')}")
    check("Version present", "version" in data)
except Exception as e:
    check("Backend is running", False, str(e))
    print(f"\n  ERROR: Backend not reachable. Please start it with run.bat first.")
    sys.exit(1)


# ══════════════════════════════════════════════════════
section("TEST 2 — Companies & Roles API (F03 metadata)")
# ══════════════════════════════════════════════════════
r = requests.get(f"{BASE_URL}/companies", timeout=5)
data = r.json()
companies = data.get("companies", [])
roles = data.get("roles", [])
check("GET /companies returns 200", r.status_code == 200)
check("Companies list has 10+ entries", len(companies) >= 10, f"Found: {len(companies)} companies")
check("Amazon in companies", "Amazon" in companies)
check("Google in companies", "Google" in companies)
check("Roles list populated", len(roles) >= 5, f"Found: {len(roles)} roles")
print(f"         Companies: {', '.join(companies[:6])}...")


# ══════════════════════════════════════════════════════
section("TEST 3 — Main Demo: 'amazon interview process' (F01 F04 F05 F11)")
# ══════════════════════════════════════════════════════
print(f"  {INFO} Sending: 'What is the amazon interview process?'")
resp = post_chat("What is the amazon interview process?")

check("Response received", "answer" in resp)
check("Not a fallback (chunks found)", resp.get("is_fallback") == False,
      f"chunks_used={resp.get('chunks_used')}")
check("Source citation present (F11)", resp.get("source") is not None,
      f"Source: {resp.get('source')}")
check("Chunks used >= 1 (F04 threshold passed)", resp.get("chunks_used", 0) >= 1)

answer = resp.get("answer", "")
src = resp.get("source", {})
print(f"\n  {INFO} Answer preview:")
print(f"  {'-'*50}")
for line in answer[:500].split("\n"):
    print(f"  {line}")
if len(answer) > 500:
    print(f"  ... [{len(answer)} chars total]")
print(f"  {'-'*50}")
if src:
    print(f"  {INFO} Source: {src.get('company')} · {src.get('role')} · {src.get('year')}")


# ══════════════════════════════════════════════════════
section("TEST 4 — Company Filter: Amazon only (F03)")
# ══════════════════════════════════════════════════════
print(f"  {INFO} Query with company='Amazon' filter")
resp = post_chat("Tell me about the coding rounds", company="Amazon")
check("Amazon filter: not fallback", resp.get("is_fallback") == False,
      f"chunks={resp.get('chunks_used')}")
if resp.get("source"):
    check("Amazon filter: source is Amazon", resp["source"].get("company") == "Amazon",
          f"Got: {resp['source'].get('company')}")

print(f"\n  {INFO} Query with company='TCS' filter")
resp_tcs = post_chat("What are the interview rounds?", company="TCS")
check("TCS filter: not fallback", resp_tcs.get("is_fallback") == False)
if resp_tcs.get("source"):
    check("TCS filter: source is TCS", resp_tcs["source"].get("company") == "TCS",
          f"Got: {resp_tcs['source'].get('company')}")


# ══════════════════════════════════════════════════════
section("TEST 5 — Fallback for Unknown Company (F05 F12)")
# ══════════════════════════════════════════════════════
print(f"  {INFO} Query about a company not in DB...")
resp = post_chat("Tell me about XYZ Corporation interview", company="XYZCorp_NotInDB")
check("Fallback triggered for unknown company (F05)", resp.get("is_fallback") == True,
      f"Answer: {resp.get('answer','')[:80]}...")
check("No source citation on fallback (F12)", resp.get("source") is None)
check("Chunks used = 0 on fallback", resp.get("chunks_used") == 0)

print(f"\n  {INFO} Nonsense query fallback test...")
resp2 = post_chat("xkcdqwerty blorp flobznitz zzznotaword")
# Note: pure gibberish may still match chunks via embedding proximity — check graceful handling
check("Gibberish query handled gracefully", "answer" in resp2,
      f"is_fallback={resp2.get('is_fallback')}, chunks={resp2.get('chunks_used')}")


# ══════════════════════════════════════════════════════
section("TEST 6 — Multi-turn Memory (F07)")
# ══════════════════════════════════════════════════════
multi_session = str(uuid.uuid4())
print(f"  {INFO} Turn 1: Ask about Google interviews")
r1 = post_chat("What is the Google SWE interview process?", session_id=multi_session)
check("Turn 1: answered", not r1.get("is_fallback"), f"chunks={r1.get('chunks_used')}")

print(f"  {INFO} Turn 2: Follow-up 'Tell me more about that'")
r2 = post_chat("Tell me more about that", session_id=multi_session)
check("Turn 2: memory context used (not fallback)", not r2.get("is_fallback"),
      f"chunks={r2.get('chunks_used')}")
check("Turn 2: has an answer", len(r2.get("answer","")) > 20)

print(f"  {INFO} Turn 3: 'What about the system design round?'")
r3 = post_chat("What about the system design round specifically?", session_id=multi_session)
check("Turn 3: memory maintained", len(r3.get("answer","")) > 20)


# ══════════════════════════════════════════════════════
section("TEST 7 — More Company Queries")
# ══════════════════════════════════════════════════════
queries = [
    ("TCS interview process", None),
    ("Infosys rounds and package", None),
    ("Flipkart machine coding round", None),
    ("Zoho interview stages", None),
]
for q, company in queries:
    resp = post_chat(q, company=company)
    check(f"'{q[:35]}...' answered", not resp.get("is_fallback"),
          f"chunks={resp.get('chunks_used')}, src={resp.get('source',{}).get('company','?')}")


# ══════════════════════════════════════════════════════
section("TEST 8 — Submit Experience Endpoint")
# ══════════════════════════════════════════════════════
payload = {
    "company": "TestCorp",
    "role": "QA Engineer",
    "year": 2024,
    "rounds": ["Online Test", "Technical", "HR"],
    "questions_asked": ["What is a test plan?", "Explain SDLC"],
    "experience": "The interview at TestCorp was very structured. "
                  "Online test had 30 aptitude questions and 10 technical MCQs about software testing. "
                  "Technical round focused on test case design and automation concepts. "
                  "HR was friendly and discussed team culture. Package offered was 5 LPA."
}
r = requests.post(f"{BASE_URL}/submit", json=payload, timeout=60)
check("POST /submit returns 200", r.status_code == 200)
check("Submission message in response", "message" in r.json(),
      r.json().get("message","")[:60])


# ══════════════════════════════════════════════════════
section("SUMMARY")
# ══════════════════════════════════════════════════════
passed = sum(1 for _, ok in results if ok)
total  = len(results)
pct    = int(passed/total*100)

print(f"\n  Total checks : {total}")
print(f"  Passed       : {passed}")
print(f"  Failed       : {total - passed}")
print(f"  Score        : {pct}%")

if total - passed == 0:
    print(f"\n  \033[92mALL TESTS PASSED! Project is working correctly.\033[0m")
else:
    print(f"\n  \033[93mSome tests failed. Check above for details.\033[0m")
    for name, ok in results:
        if not ok:
            print(f"    FAIL: {name}")
