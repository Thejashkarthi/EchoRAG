"""
chunk_embed.py
Load experiences.json → deduplicate → chunk → embed → upsert to ChromaDB.
Features: F01 F02 F03 F06
"""

import json
import os
import sys
import ssl
import certifi

# ── SSL Fix for Windows (HuggingFace Hub) ────────────────────────────────────
os.environ["REQUESTS_CA_BUNDLE"] = certifi.where()
os.environ["SSL_CERT_FILE"] = certifi.where()
os.environ["CURL_CA_BUNDLE"] = certifi.where()
ssl._create_default_https_context = ssl.create_default_context

import chromadb
from sentence_transformers import SentenceTransformer
from langchain_text_splitters import RecursiveCharacterTextSplitter

# Allow imports from parent directory
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from ingestion.deduplication import generate_hash, get_all_source_ids

# ── Paths ────────────────────────────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_PATH = os.path.join(BASE_DIR, "data", "experiences.json")
VECTORDB_PATH = os.path.join(BASE_DIR, "vectordb")
COLLECTION_NAME = "placements"

# ── Config ───────────────────────────────────────────────────────────────────
CHUNK_SIZE = 500        # F02: fallback chunk size for long experience narratives
CHUNK_OVERLAP = 80     # F02: increased overlap to reduce context loss at boundaries
EMBED_MODEL = "all-MiniLM-L6-v2"   # F01: embedding model

# ── Init ─────────────────────────────────────────────────────────────────────
print(f"[chunk_embed] Loading embedding model: {EMBED_MODEL}")
embedder = SentenceTransformer(EMBED_MODEL)

print(f"[chunk_embed] Connecting to ChromaDB at: {VECTORDB_PATH}")
client = chromadb.PersistentClient(path=VECTORDB_PATH)
collection = client.get_or_create_collection(
    name=COLLECTION_NAME,
    metadata={"hnsw:space": "cosine"}   # Use cosine similarity
)

# Fallback splitter for long narrative sections
_narrative_splitter = RecursiveCharacterTextSplitter(
    chunk_size=CHUNK_SIZE,
    chunk_overlap=CHUNK_OVERLAP,
    separators=["\n\n", "\n", ". ", "! ", "? ", " ", ""]
)


def create_structured_chunks(entry: dict) -> list[str]:
    """
    Schema-aware structural chunking: splits the JSON entry by its logical
    sections instead of by raw character count.

    This ensures:
    - All questions stay together in one dedicated chunk (high retrieval precision)
    - Experience narrative is split with overlap (no context loss)
    - Every chunk carries a company/role/year header (LLM always knows the source)
    - Round structure is kept with the overview summary

    Args:
        entry: A single interview experience dict from experiences.json

    Returns:
        list of chunk strings, each prefixed with the entry header
    """
    company = entry.get("company", "Unknown")
    role = entry.get("role", "Unknown")
    year = entry.get("year", 0)
    header = f"Company: {company} | Role: {role} | Year: {year}"

    chunks = []

    # ── Chunk A: Rounds + Experience Overview ──────────────────────────────────
    rounds = " -> ".join(entry.get("rounds", []))
    exp_preview = entry.get("experience", "")[:600]   # First 600 chars as summary
    chunks.append(
        f"{header}\n"
        f"Interview Rounds: {rounds}\n\n"
        f"Experience Summary:\n{exp_preview}"
    )

    # ── Chunk B: Questions Asked (all together, never split) ───────────────────
    questions = entry.get("questions_asked", [])
    if questions:
        q_text = "\n".join([f"- {q}" for q in questions])
        chunks.append(
            f"{header}\n"
            f"Questions Asked in Interview:\n{q_text}"
        )

    # ── Chunks C+: Full Experience Narrative (with overlap) ────────────────────
    exp = entry.get("experience", "")
    if len(exp) > 600:
        # Only split narrative if it's longer than the preview we already stored
        exp_chunks = _narrative_splitter.split_text(exp)
        for ec in exp_chunks:
            chunks.append(
                f"{header}\n"
                f"Experience Detail:\n{ec}"
            )

    return chunks


def ingest_one(entry: dict) -> bool:
    """
    Ingest a single experience entry into ChromaDB.
    Returns True if ingested, False if duplicate/skipped.

    Steps:
      1. Generate hash (F06)
      2. Check dedup against existing source_ids
      3. Create structured chunks by JSON section (replaces flat char-split)
      4. Attach metadata to each chunk (F03)
      5. Embed chunks with SentenceTransformer
      6. Upsert to ChromaDB
    """
    company = entry.get("company", "Unknown")
    role = entry.get("role", "Unknown")
    year = entry.get("year", 0)
    experience_text = entry.get("experience", "")

    if not experience_text.strip():
        print(f"  [SKIP] Empty experience for {company} - {role}")
        return False

    # F06: Generate deterministic hash
    source_id = generate_hash(company, role, year, experience_text)

    # F06: Check if already ingested
    existing_ids = get_all_source_ids(COLLECTION_NAME)
    if source_id in existing_ids:
        print(f"  [SKIP] Duplicate: {company} - {role} ({year}) -> {source_id[:8]}...")
        return False

    # Structured chunking: split by JSON schema sections, not by character count
    chunks = create_structured_chunks(entry)
    print(f"  [INGEST] {company} - {role} ({year}) -> {len(chunks)} structured chunks | hash: {source_id[:8]}...")

    # F03: Metadata for each chunk
    ids = []
    documents = []
    embeddings = []
    metadatas = []

    for i, chunk in enumerate(chunks):
        chunk_id = f"{source_id}_chunk{i}"
        embedding = embedder.encode(chunk).tolist()

        ids.append(chunk_id)
        documents.append(chunk)
        embeddings.append(embedding)
        metadatas.append({
            "company": company,
            "role": role,
            "year": str(year),
            "source_id": source_id,
            "chunk_index": i,
            "total_chunks": len(chunks)
        })

    # Upsert to ChromaDB (upsert = insert or update)
    collection.upsert(
        ids=ids,
        documents=documents,
        embeddings=embeddings,
        metadatas=metadatas
    )
    return True


def ingest_all(data_path: str = DATA_PATH) -> dict:
    """
    Load all experiences from JSON and ingest new ones into ChromaDB.
    Returns stats dict with new_count and skipped_count.
    """
    print(f"\n[chunk_embed] Loading data from: {data_path}")
    with open(data_path, "r", encoding="utf-8") as f:
        experiences = json.load(f)

    print(f"[chunk_embed] Found {len(experiences)} experiences in JSON\n")

    new_count = 0
    skipped_count = 0

    for entry in experiences:
        result = ingest_one(entry)
        if result:
            new_count += 1
        else:
            skipped_count += 1

    total = collection.count()
    print(f"\n[chunk_embed] -------------------------------------")
    print(f"[chunk_embed] New entries ingested : {new_count}")
    print(f"[chunk_embed] Skipped (duplicates) : {skipped_count}")
    print(f"[chunk_embed] Total chunks in DB   : {total}")
    print(f"[chunk_embed] -------------------------------------\n")

    return {"new": new_count, "skipped": skipped_count, "total": total}


def test_query(query: str = "What was the TCS interview process?"):
    """Run a quick sanity-check query and print top result."""
    print(f"\n[chunk_embed] Test query: '{query}'")
    embedding = embedder.encode(query).tolist()
    results = collection.query(
        query_embeddings=[embedding],
        n_results=1,
        include=["documents", "metadatas", "distances"]
    )
    if results["ids"][0]:
        print(f"  Top result: {results['metadatas'][0][0].get('company')} "
              f"({results['metadatas'][0][0].get('year')}) "
              f"- distance: {results['distances'][0][0]:.4f}")
        print(f"  Excerpt: {results['documents'][0][0][:200]}...")
    else:
        print("  No results found.")


if __name__ == "__main__":
    stats = ingest_all()
    test_query()
    test_query("Google SDE interview rounds")
