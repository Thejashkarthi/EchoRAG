"""
rag_pipeline.py
Core RAG pipeline: embed query → retrieve from ChromaDB → confidence threshold
→ fallback or Gemini call → source citation → return answer.
Features: F01 F04 F05 F07 F11
"""

import os
import sys
import ssl
import certifi
import logging

# ── SSL Fix for Windows ──────────────────────────────────────────────────────
os.environ["REQUESTS_CA_BUNDLE"] = certifi.where()
os.environ["SSL_CERT_FILE"] = certifi.where()
os.environ["CURL_CA_BUNDLE"] = certifi.where()

import requests as http_requests
import chromadb
from sentence_transformers import SentenceTransformer
from dotenv import load_dotenv

# Allow imports from project root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from backend.memory import ConversationMemory

load_dotenv()

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO, format="%(asctime)s [RAG] %(message)s")
logger = logging.getLogger(__name__)

# ── Config ───────────────────────────────────────────────────────────────────
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
EMBED_MODEL = "all-MiniLM-L6-v2"
COLLECTION_NAME = "placements"
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VECTORDB_PATH = os.path.join(BASE_DIR, "vectordb")

# F04: Confidence threshold — cosine distance ≤ 0.70
# Relaxed slightly so project-specific chunks (e.g. RAG pipeline details)
# are captured on broad queries like 'tips for Yubi'
DISTANCE_THRESHOLD = 0.70
TOP_K = 12  # Retrieve more candidates so niche chunks aren't missed

# F05: Fallback message — shown when no chunks pass the threshold
FALLBACK_RESPONSE = (
    "No interview experiences found for your query in our database. "
    "This could be because the company or role hasn't been added yet. "
    "Please use the submission form below to add your experience — "
    "it helps future students like you! 🎓"
)

# ── Singleton instances (loaded once at module import) ────────────────────────
logger.info(f"Loading embedding model: {EMBED_MODEL}")
_embedder = SentenceTransformer(EMBED_MODEL)

logger.info(f"Connecting to ChromaDB: {VECTORDB_PATH}")
_chroma_client = chromadb.PersistentClient(path=VECTORDB_PATH)
_collection = _chroma_client.get_or_create_collection(
    name=COLLECTION_NAME,
    metadata={"hnsw:space": "cosine"}
)

# Configure Gemini (direct REST API — avoids google SDK SSL issues on Windows)
GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"
if GEMINI_API_KEY and GEMINI_API_KEY != "your_gemini_api_key_here":
    _gemini_ready = True
    logger.info("Gemini API key configured (direct REST mode)")
else:
    _gemini_ready = False
    logger.warning("GEMINI_API_KEY not set or is placeholder -- Gemini calls will fail")

# Shared memory instance (singleton for the FastAPI app lifetime)
memory = ConversationMemory(max_turns=3)


def embed_query(query: str) -> list:
    """
    Embed a user query using the same model used during ingestion.
    F01: Same embedding space ensures semantic alignment.

    Args:
        query: User's natural language question

    Returns:
        list: Float embedding vector
    """
    return _embedder.encode(query).tolist()


def retrieve_chunks(
    query_embedding: list,
    n_results: int = TOP_K,
    company_filter: str = None,
    role_filter: str = None
) -> dict:
    """
    Query ChromaDB with optional metadata filters.
    F03: company/role where-filters narrow retrieval scope.

    Args:
        query_embedding: Embedded query vector
        n_results: How many chunks to fetch
        company_filter: Optional company name to filter by
        role_filter: Optional role to filter by

    Returns:
        ChromaDB query result dict
    """
    where_filter = None

    if company_filter and role_filter:
        where_filter = {
            "$and": [
                {"company": {"$eq": company_filter}},
                {"role": {"$eq": role_filter}}
            ]
        }
    elif company_filter:
        where_filter = {"company": {"$eq": company_filter}}
    elif role_filter:
        where_filter = {"role": {"$eq": role_filter}}

    kwargs = dict(
        query_embeddings=[query_embedding],
        n_results=n_results,
        include=["documents", "metadatas", "distances"]
    )
    if where_filter:
        kwargs["where"] = where_filter

    try:
        results = _collection.query(**kwargs)
        return results
    except Exception as e:
        logger.error(f"ChromaDB query error: {e}")
        return {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}


def apply_confidence_threshold(results: dict) -> list:
    """
    F04: Filter chunks to only those with distance ≤ DISTANCE_THRESHOLD.
    ChromaDB cosine distance: 0 = identical, 1 = completely different.
    distance ≤ 0.3 ≡ cosine similarity ≥ 0.7

    Returns:
        list of dicts with keys: document, metadata, distance
    """
    docs = results["documents"][0]
    metas = results["metadatas"][0]
    dists = results["distances"][0]

    passing = []
    for doc, meta, dist in zip(docs, metas, dists):
        logger.info(f"  Chunk distance: {dist:.4f} | {meta.get('company')} ({meta.get('year')})")
        if dist <= DISTANCE_THRESHOLD:
            passing.append({"document": doc, "metadata": meta, "distance": dist})

    logger.info(f"Confidence filter: {len(passing)}/{len(docs)} chunks passed (threshold ≤ {DISTANCE_THRESHOLD})")
    return passing


def build_prompt(
    query: str,
    context_chunks: list,
    history: str = ""
) -> str:
    """
    Build the grounded Gemini prompt with context and optional history.
    F07: Prepend conversation history for multi-turn capability.
    Improved: Intent-aware structured prompt that enforces specificity.

    Args:
        query: Current user question
        context_chunks: List of dicts with 'document' key
        history: Formatted conversation history string

    Returns:
        str: Complete prompt for Gemini
    """
    context = "\n\n---\n\n".join([c["document"] for c in context_chunks])

    prompt_parts = []

    if history:
        prompt_parts.append(history)
        prompt_parts.append("")  # blank line

    prompt_parts.extend([
        "You are an expert placement advisor helping engineering students prepare for job interviews.",
        "",
        "Using ONLY the interview experience data provided below, answer the student's question.",
        "Your answer MUST follow these rules:",
        "1. Be HIGHLY SPECIFIC and actionable — never give generic advice.",
        "2. Use structured formatting: ## headings, bullet lists, and tables where helpful.",
        "3. When listing topics or questions, name the EXACT concepts tested (e.g., 'XGBoost vs Gradient Boosting', not just 'ML concepts').",
        "4. If tips are requested, give a PRIORITIZED study plan broken down by round or topic area.",
        "5. Always mention specific questions that were asked, if available in the context.",
        "6. Do NOT pad the answer with vague filler like 'prepare ML fundamentals' without specifics.",
        "7. If the answer is genuinely not in the context, clearly say so — do not guess.",
        "",
        "=== INTERVIEW EXPERIENCE DATA ===",
        context,
        "=== END DATA ===",
        "",
        f"Student Question: {query}",
        "",
        "Provide a detailed, well-structured answer:"
    ])

    return "\n".join(prompt_parts)


def call_gemini(prompt: str) -> str:
    """
    Call Gemini 2.0 Flash via direct REST API (bypasses google SDK SSL issues).
    F01: LLM call only happens when context exists (no hallucination).
    """
    if not _gemini_ready:
        return "Gemini API key not configured. Set GEMINI_API_KEY in .env and restart."

    try:
        logger.info("Calling Gemini REST API...")
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.3,
                "maxOutputTokens": 4096  # Allow full tables and detailed structured responses
            }
        }
        # Retry mechanism for transient SSL EOF errors and 503s
        max_retries = 5
        for attempt in range(max_retries):
            try:
                resp = http_requests.post(
                    f"{GEMINI_API_URL}?key={GEMINI_API_KEY}",
                    json=payload,
                    timeout=45,
                    verify=certifi.where()
                )
                resp.raise_for_status()
                break # Success, exit retry loop
            except http_requests.exceptions.RequestException as e:
                if attempt == max_retries - 1:
                    raise # Rethrow on last attempt
                
                delay = 3 * (attempt + 1) # 3s, 6s, 9s, 12s
                logger.warning(f"Gemini API request failed (attempt {attempt+1}/{max_retries}): {e}. Retrying in {delay} seconds...")
                import time
                time.sleep(delay)
        data = resp.json()

        # Extract text from Gemini response
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        logger.info(f"Gemini response received ({len(text)} chars)")
        return text.strip()
    except http_requests.exceptions.HTTPError as e:
        logger.error(f"Gemini HTTP error: {e.response.status_code} {e.response.text[:200]}")
        return f"Gemini API error (HTTP {e.response.status_code}). Check your API key."
    except Exception as e:
        logger.error(f"Gemini API error: {type(e).__name__}: {e}")
        return f"Error calling Gemini API: {str(e)}"


def get_source_citation(passing_chunks: list) -> list | None:
    """
    F11: Extract all unique sources used from passing chunks' metadata.
    Improved: Returns ALL unique company/year/role combinations instead of
    just the top-1 chunk, giving the user an honest picture of sources used.

    Returns:
        list of dicts with 'company', 'year', 'role' — one per unique source.
        Returns None if no chunks passed.
    """
    if not passing_chunks:
        return None

    seen = set()
    sources = []
    for chunk in passing_chunks:
        meta = chunk["metadata"]
        key = (meta.get("company"), meta.get("year"))
        if key not in seen:
            seen.add(key)
            sources.append({
                "company": meta.get("company", "Unknown"),
                "year": meta.get("year", "Unknown"),
                "role": meta.get("role", "Unknown")
            })
    return sources


def run_rag(
    query: str,
    session_id: str = "default",
    company_filter: str = None,
    role_filter: str = None
) -> dict:
    """
    Main RAG pipeline entry point.
    F01: Full pipeline — embed → retrieve → threshold → fallback/generate → cite

    Args:
        query: User's question
        session_id: Session ID for multi-turn memory
        company_filter: Optional company name filter
        role_filter: Optional role filter

    Returns:
        dict: {
            "answer": str,
            "source": dict | None,
            "is_fallback": bool,
            "chunks_used": int
        }
    """
    logger.info(f"RAG query: '{query}' | session: {session_id} | company: {company_filter} | role: {role_filter}")

    # F07: Augment vague follow-up queries with context from previous turn
    # If the query is short/vague and we have history, prepend the last question
    search_query = query
    prev_turns = memory.get_turns(session_id)
    if prev_turns and len(query.split()) < 8:
        last_q = prev_turns[-1][0]
        search_query = f"{last_q} {query}"
        logger.info(f"Augmented search query: '{search_query}'")

    # Step 1: Embed the (possibly augmented) query for retrieval (F01)
    query_embedding = embed_query(search_query)

    # Step 2: Retrieve top-K chunks from ChromaDB (F03 metadata filter)
    results = retrieve_chunks(query_embedding, n_results=TOP_K,
                              company_filter=company_filter, role_filter=role_filter)

    # Step 3: Apply confidence threshold (F04)
    passing_chunks = apply_confidence_threshold(results)

    # Step 4: Fallback if no chunks pass threshold (F05 + F12)
    if not passing_chunks:
        logger.info("No chunks passed threshold — returning fallback (no Gemini call)")
        return {
            "answer": FALLBACK_RESPONSE,
            "source": None,
            "is_fallback": True,
            "chunks_used": 0
        }

    # Step 5: Get source citation (F11)
    source = get_source_citation(passing_chunks)

    # Step 6: Get conversation history (F07)
    history = memory.get(session_id)

    # Step 7: Build grounded prompt
    prompt = build_prompt(query, passing_chunks, history)

    # Step 8: Call Gemini Flash (F01)
    answer = call_gemini(prompt)

    # Step 9: Store this turn in memory (F07)
    memory.add(session_id, query, answer)

    logger.info(f"Answer generated | source: {source} | chunks: {len(passing_chunks)}")

    return {
        "answer": answer,
        "source": source,
        "is_fallback": False,
        "chunks_used": len(passing_chunks)
    }
