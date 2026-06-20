"""
deduplication.py
Hash-based deduplication to prevent re-ingesting the same experience.
Feature: F06
"""

import hashlib
import chromadb
import os

# Path to vectordb folder (relative to project root)
VECTORDB_PATH = os.path.join(os.path.dirname(__file__), "..", "vectordb")


def generate_hash(company: str, role: str, year: int, experience_text: str) -> str:
    """
    Generate a deterministic MD5 hash from the first 100 chars of experience text
    combined with company, role, and year. Used as the unique document ID in ChromaDB.

    Args:
        company: Company name (e.g., "TCS")
        role: Job role (e.g., "Software Engineer")
        year: Year of experience (e.g., 2024)
        experience_text: Full experience paragraph

    Returns:
        str: 32-character MD5 hex digest
    """
    raw = f"{company.lower()}|{role.lower()}|{year}|{experience_text[:100].lower()}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def is_duplicate(hash_id: str, collection_name: str = "placements") -> bool:
    """
    Check if the given hash ID already exists in ChromaDB.

    Args:
        hash_id: The MD5 hash string to check
        collection_name: ChromaDB collection name

    Returns:
        bool: True if duplicate (already exists), False if new
    """
    try:
        client = chromadb.PersistentClient(path=os.path.abspath(VECTORDB_PATH))
        collection = client.get_or_create_collection(name=collection_name)
        # ChromaDB stores chunk IDs like hash_chunk0, hash_chunk1, etc.
        # Check for any ID that starts with the base hash
        existing = collection.get(ids=[hash_id])
        if existing and existing.get("ids") and len(existing["ids"]) > 0:
            return True
        # Also check for chunk IDs
        results = collection.get(where={"source_id": hash_id})
        if results and results.get("ids") and len(results["ids"]) > 0:
            return True
        return False
    except Exception:
        # If collection doesn't exist yet, nothing is duplicate
        return False


def get_all_source_ids(collection_name: str = "placements") -> set:
    """
    Retrieve all unique source_id metadata values from ChromaDB.
    Used for bulk dedup checks during ingestion loops.

    Args:
        collection_name: ChromaDB collection name

    Returns:
        set: Set of all existing source_id strings
    """
    try:
        client = chromadb.PersistentClient(path=os.path.abspath(VECTORDB_PATH))
        collection = client.get_or_create_collection(name=collection_name)
        all_docs = collection.get(include=["metadatas"])
        source_ids = set()
        for meta in all_docs.get("metadatas", []):
            if meta and "source_id" in meta:
                source_ids.add(meta["source_id"])
        return source_ids
    except Exception:
        return set()
