"""
main.py
FastAPI backend — /chat, /submit, /companies, /health endpoints.
Features: F01 F03 F04 F05
"""

import json
import os
import uuid
import logging
import tempfile
from contextlib import asynccontextmanager
from datetime import datetime
from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Optional
import requests as http_requests
import certifi

# ── SSL Fix for Windows ──────────────────────────────────────────────────────
os.environ["REQUESTS_CA_BUNDLE"] = certifi.where()
os.environ["SSL_CERT_FILE"] = certifi.where()
os.environ["CURL_CA_BUNDLE"] = certifi.where()
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE" # Prevent OpenMP hard crashes

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO, format="%(asctime)s [FastAPI] %(message)s")
logger = logging.getLogger(__name__)

# ── Pipeline — eagerly loaded at server startup ──────────────────────────────
_run_rag = None
_memory = None


def get_pipeline():
    return _run_rag, _memory


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    FastAPI lifespan: runs startup logic BEFORE the server accepts any requests.
    Loading the SentenceTransformer model here means the first /chat request
    responds instantly instead of timing out (cold-start fix).
    """
    global _run_rag, _memory
    logger.info("[Startup] Loading RAG pipeline and embedding model...")
    from backend.rag_pipeline import run_rag, memory
    _run_rag = run_rag
    _memory = memory
    logger.info("[Startup] RAG pipeline ready — server now accepting requests.")
    yield
    logger.info("[Shutdown] Server shutting down.")


# ── App ───────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="Placement RAG Chatbot API",
    description="RAG-powered chatbot answering student questions about placement drives using real interview experiences.",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan   # lifespan is now defined above — no NameError
)

# Allow all origins for local dev + Streamlit Cloud
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Paths ────────────────────────────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_PATH = os.path.join(BASE_DIR, "data", "experiences.json")


# ── Request / Response Models ─────────────────────────────────────────────────
class ChatRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000, description="User's question")
    session_id: Optional[str] = Field(None, description="Session UUID for multi-turn memory")
    company: Optional[str] = Field(None, description="Filter by company name")
    role: Optional[str] = Field(None, description="Filter by job role")


class ChatResponse(BaseModel):
    answer: str
    source: Optional[list] = None  # Updated: list of all unique sources used
    is_fallback: bool
    chunks_used: int
    session_id: str


class SubmitRequest(BaseModel):
    company: str = Field(..., min_length=1, max_length=100)
    role: str = Field(..., min_length=1, max_length=100)
    year: int = Field(..., ge=2000, le=2030)
    rounds: list[str] = Field(default_factory=list)
    questions_asked: list[str] = Field(default_factory=list)
    experience: str = Field(..., min_length=50, max_length=5000)


class SubmitResponse(BaseModel):
    message: str
    entry_id: str


# ── Endpoints ─────────────────────────────────────────────────────────────────
@app.get("/health")
async def health_check():
    """Health check endpoint for deployment monitoring."""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "version": "1.0.0"
    }


@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """
    Main chat endpoint — runs the full RAG pipeline.
    F01: Full pipeline execution
    F03: company/role filter forwarded to ChromaDB
    F04: Confidence threshold applied inside pipeline
    F05: Fallback returned without calling Gemini
    F07: session_id passed to memory system
    F11: Source citation returned in response
    """
    # Auto-generate session_id if not provided
    session_id = request.session_id or str(uuid.uuid4())

    logger.info(f"POST /chat | query='{request.query[:50]}...' | session={session_id[:8]}")

    try:
        run_rag, _ = get_pipeline()
        result = run_rag(
            query=request.query,
            session_id=session_id,
            company_filter=request.company if request.company != "All" else None,
            role_filter=request.role if request.role != "All" else None,
        )
    except Exception as e:
        logger.error(f"Pipeline error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

    return ChatResponse(
        answer=result["answer"],
        source=result["source"],
        is_fallback=result["is_fallback"],
        chunks_used=result["chunks_used"],
        session_id=session_id
    )


@app.post("/submit", response_model=SubmitResponse)
async def submit_experience(request: SubmitRequest):
    """
    Accept a new interview experience submission.
    Saves to experiences.json for the next scheduled ingestion cycle.
    """
    entry = {
        "company": request.company,
        "role": request.role,
        "year": request.year,
        "rounds": request.rounds,
        "questions_asked": request.questions_asked,
        "experience": request.experience
    }

    # Load existing data
    try:
        with open(DATA_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        data = []

    data.append(entry)

    # Save back
    with open(DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    # Immediately ingest the new entry
    try:
        from ingestion.chunk_embed import ingest_one
        ingested = ingest_one(entry)
        if ingested:
            logger.info(f"Immediately ingested submission: {request.company} - {request.role}")
    except Exception as e:
        logger.warning(f"Could not immediately ingest submission: {e}")

    entry_id = str(uuid.uuid4())
    logger.info(f"POST /submit | {request.company} - {request.role} ({request.year}) | id={entry_id}")

    return SubmitResponse(
        message=f"Thank you! Your experience at {request.company} has been submitted and will appear in the chatbot soon.",
        entry_id=entry_id
    )


@app.get("/companies")
async def get_companies():
    """Return list of all companies available in experiences.json."""
    try:
        with open(DATA_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        companies = sorted(set(e["company"] for e in data))
        roles = sorted(set(e["role"] for e in data))
        return {"companies": companies, "roles": roles}
    except Exception as e:
        return {"companies": [], "roles": [], "error": str(e)}


@app.delete("/memory/{session_id}")
async def clear_memory(session_id: str):
    """Clear conversation memory for a session."""
    _, mem = get_pipeline()
    mem.clear(session_id)
    return {"message": f"Memory cleared for session {session_id}"}


@app.post("/upload")
async def upload_experience(file: UploadFile = File(...)):
    """
    Upload an interview experience document (txt, md, pdf, docx).
    Uses Gemini to parse raw text into structured format, then ingests into ChromaDB.
    """
    # Validate file type
    allowed_exts = {".txt", ".md", ".pdf", ".docx", ".doc"}
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in allowed_exts:
        raise HTTPException(400, f"Unsupported file type '{ext}'. Allowed: {', '.join(allowed_exts)}")

    # Read file content
    raw_bytes = await file.read()

    # Extract text based on file type
    try:
        if ext in (".txt", ".md"):
            text = raw_bytes.decode("utf-8", errors="replace")
        elif ext == ".pdf":
            try:
                import pdfplumber
                import io
                with pdfplumber.open(io.BytesIO(raw_bytes)) as pdf:
                    text = "\n".join(page.extract_text() or "" for page in pdf.pages)
            except ImportError:
                raise HTTPException(500, "PDF support requires 'pdfplumber'. Run: pip install pdfplumber")
        elif ext in (".docx", ".doc"):
            try:
                import docx
                import io
                doc = docx.Document(io.BytesIO(raw_bytes))
                text = "\n".join(p.text for p in doc.paragraphs)
            except ImportError:
                raise HTTPException(500, "DOCX support requires 'python-docx'. Run: pip install python-docx")
        else:
            text = raw_bytes.decode("utf-8", errors="replace")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(400, f"Could not read file: {str(e)}")

    if len(text.strip()) < 50:
        raise HTTPException(400, "File content is too short. Need at least 50 characters of text.")

    logger.info(f"POST /upload | file={file.filename} | {len(text)} chars extracted")

    # Use Gemini to parse raw text into structured JSON
    from dotenv import load_dotenv
    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY", "")
    if not api_key or api_key == "your_gemini_api_key_here":
        raise HTTPException(500, "Gemini API key not configured. Cannot parse uploaded file.")

    parse_prompt = f"""You are a data extraction assistant. Parse the following interview experience text into a structured JSON format.

Extract these fields:
- "company": The company name (string)
- "role": The job role/position (string)  
- "year": The year of the interview (integer, use current year if not mentioned)
- "rounds": List of interview round names (array of strings)
- "questions_asked": List of specific questions asked during the interview (array of strings, extract as many as possible)
- "experience": A comprehensive summary of the full interview experience, including process description, tips, and takeaways (string, at least 200 characters)

IMPORTANT: Return ONLY valid JSON, no markdown, no code fences, no explanation.

Text to parse:
---
{text[:8000]}
---

JSON:"""

    try:
        gemini_url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"
        payload = {
            "contents": [{"parts": [{"text": parse_prompt}]}],
            "generationConfig": {
                "temperature": 0.1, 
                "maxOutputTokens": 4096,
                "responseMimeType": "application/json"
            }
        }
        
        # Retry mechanism for transient SSL EOF errors and 503s
        max_retries = 5
        for attempt in range(max_retries):
            try:
                resp = http_requests.post(
                    f"{gemini_url}?key={api_key}",
                    json=payload, timeout=45, verify=certifi.where()
                )
                resp.raise_for_status()
                break # Success, exit retry loop
            except http_requests.exceptions.RequestException as e:
                if attempt == max_retries - 1:
                    raise # Rethrow on last attempt
                
                delay = 3 * (attempt + 1) # 3s, 6s, 9s, 12s
                logger.warning(f"Gemini API request failed (attempt {attempt+1}/{max_retries}): {e}. Retrying in {delay} seconds...")
                import asyncio
                await asyncio.sleep(delay)

        gemini_text = resp.json()["candidates"][0]["content"]["parts"][-1]["text"].strip()

        # Robust JSON extraction: strip code fences and find the JSON object
        import re
        # Remove ```json or ``` fences (handles \r\n and \n)
        gemini_text = re.sub(r'^```(?:json)?[\s]*', '', gemini_text)
        gemini_text = re.sub(r'[\s]*```[\s]*$', '', gemini_text)
        gemini_text = gemini_text.strip()
        
        # If still not starting with {, extract the first JSON object
        if not gemini_text.startswith('{'):
            brace_match = re.search(r'\{.*\}', gemini_text, re.DOTALL)
            if brace_match:
                gemini_text = brace_match.group(0)

        logger.info(f"Gemini parse output (first 200): {gemini_text[:200]}")
        with open("crash_debug_gemini_text.txt", "w", encoding="utf-8") as f:
            f.write(gemini_text)
        
        parsed = json.loads(gemini_text)
    except json.JSONDecodeError:
        logger.error(f"Gemini returned invalid JSON: {gemini_text[:200]}")
        raise HTTPException(422, "Could not parse the document into structured data. Please try the manual form instead.")
    except http_requests.exceptions.HTTPError as e:
        logger.error(f"Gemini parse error: {e.response.status_code}")
        raise HTTPException(502, f"Gemini API error ({e.response.status_code}). Try again later.")
    except Exception as e:
        logger.error(f"Upload parse error: {e}")
        raise HTTPException(500, f"Error parsing file: {str(e)}")

    # Validate parsed output
    entry = {
        "company": parsed.get("company", "Unknown"),
        "role": parsed.get("role", "Unknown"),
        "year": int(parsed.get("year", datetime.now().year)),
        "rounds": parsed.get("rounds", []),
        "questions_asked": parsed.get("questions_asked", []),
        "experience": parsed.get("experience", text[:2000])
    }

    if len(entry["experience"]) < 50:
        entry["experience"] = text[:2000]

    # Save to experiences.json
    try:
        with open(DATA_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        data = []

    data.append(entry)
    with open(DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    # Immediately ingest into ChromaDB
    try:
        from ingestion.chunk_embed import ingest_one
        from starlette.concurrency import run_in_threadpool
        ingested = await run_in_threadpool(ingest_one, entry)
        if ingested:
            logger.info(f"Ingested upload: {entry['company']} - {entry['role']}")
    except Exception as e:
        logger.warning(f"Could not immediately ingest upload: {e}")

    entry_id = str(uuid.uuid4())
    logger.info(f"POST /upload | Parsed: {entry['company']} - {entry['role']} ({entry['year']}) | "
                f"{len(entry['rounds'])} rounds, {len(entry['questions_asked'])} questions | id={entry_id}")

    return {
        "message": f"Successfully parsed and ingested experience at {entry['company']}!",
        "entry_id": entry_id,
        "parsed": {
            "company": entry["company"],
            "role": entry["role"],
            "year": entry["year"],
            "rounds": entry["rounds"],
            "questions_count": len(entry["questions_asked"]),
            "experience_length": len(entry["experience"])
        }
    }
