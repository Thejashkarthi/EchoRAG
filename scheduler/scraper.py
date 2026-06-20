"""
scraper.py
Web scraper for GeeksforGeeks interview experiences + Google Form CSV.
Features: F08
"""

import re
import csv
import json
import logging
import os
import time
import requests
from bs4 import BeautifulSoup
from typing import Optional
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from ingestion.deduplication import generate_hash, get_all_source_ids

logging.basicConfig(level=logging.INFO, format="%(asctime)s [Scraper] %(message)s")
logger = logging.getLogger(__name__)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_PATH = os.path.join(BASE_DIR, "data", "experiences.json")

# GFG Interview Experience search URL (pagination supported)
GFG_BASE_URL = "https://www.geeksforgeeks.org/category/interview-experiences/"

# User-Agent to avoid bot detection
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}

# Known IT companies to look for in article titles
KNOWN_COMPANIES = [
    "TCS", "Infosys", "Wipro", "Cognizant", "Accenture",
    "HCL", "Tech Mahindra", "Capgemini", "IBM", "Amazon",
    "Microsoft", "Google", "Flipkart", "Zoho", "Swiggy",
    "Zomato", "Deloitte", "L&T", "Persistent", "Mindtree",
    "Mphasis", "Hexaware", "NIIT", "Oracle", "SAP",
    "Adobe", "Atlassian", "Freshworks", "Razorpay", "CRED"
]


def clean_text(raw: str) -> str:
    """
    F08: Strip HTML, normalise whitespace, remove special chars.
    Preserves standard punctuation (. , ! ? : ;).

    Args:
        raw: Raw HTML or dirty text string

    Returns:
        str: Cleaned plain text
    """
    # Remove HTML tags
    soup = BeautifulSoup(raw, "lxml")
    text = soup.get_text(separator=" ")

    # Remove non-printable chars
    text = re.sub(r'[^\x20-\x7E\n]', ' ', text)

    # Collapse multiple whitespace
    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r'\n{3,}', '\n\n', text)

    # Strip leading/trailing
    text = text.strip()
    return text


def extract_company_from_title(title: str) -> Optional[str]:
    """Attempt to extract company name from a GFG article title."""
    title_upper = title.upper()
    for company in KNOWN_COMPANIES:
        if company.upper() in title_upper:
            return company
    return None


def extract_role_from_title(title: str) -> str:
    """Extract a role from common role patterns in GFG titles."""
    title_lower = title.lower()
    if "data engineer" in title_lower:
        return "Data Engineer"
    if "data analyst" in title_lower:
        return "Data Analyst"
    if "data scientist" in title_lower:
        return "Data Scientist"
    if "devops" in title_lower:
        return "DevOps Engineer"
    if "backend" in title_lower:
        return "Backend Developer"
    if "frontend" in title_lower or "front-end" in title_lower:
        return "Frontend Developer"
    if "full stack" in title_lower or "fullstack" in title_lower:
        return "Full Stack Developer"
    if "machine learning" in title_lower or " ml " in title_lower:
        return "ML Engineer"
    if "sde" in title_lower or "software development engineer" in title_lower:
        return "Software Engineer"
    return "Software Engineer"


def scrape_gfg_article(url: str) -> Optional[dict]:
    """
    Fetch and parse a single GFG interview experience article.

    Args:
        url: Full GFG article URL

    Returns:
        dict: Parsed experience entry, or None if extraction fails
    """
    try:
        resp = requests.get(url, headers=HEADERS, timeout=10)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "lxml")

        # Get title
        title_tag = soup.find("h1") or soup.find("title")
        title = title_tag.get_text() if title_tag else "Unknown"

        # Extract company from title
        company = extract_company_from_title(title)
        if not company:
            return None  # Skip non-company articles

        role = extract_role_from_title(title)

        # Get article body
        article_div = (
            soup.find("div", class_="article-body") or
            soup.find("div", class_="entry-content") or
            soup.find("article") or
            soup.find("div", class_="text")
        )

        if not article_div:
            return None

        raw_text = article_div.get_text(separator="\n")
        experience_text = clean_text(raw_text)

        if len(experience_text) < 100:
            return None

        # Extract year — look for 4-digit years
        years = re.findall(r'\b(202[0-9]|201[0-9])\b', title + " " + experience_text)
        year = int(years[0]) if years else 2024

        return {
            "company": company,
            "role": role,
            "year": year,
            "rounds": [],
            "questions_asked": [],
            "experience": experience_text[:3000],  # Truncate very long articles
            "source_url": url
        }

    except Exception as e:
        logger.warning(f"Failed to scrape {url}: {e}")
        return None


def fetch_gfg(max_articles: int = 10) -> list:
    """
    Scrape GFG interview experience listing page and fetch article details.
    F08: Auto scraper using BeautifulSoup4.

    Args:
        max_articles: Maximum number of articles to scrape

    Returns:
        list: Parsed experience entries
    """
    logger.info(f"Scraping GFG — max {max_articles} articles")
    results = []

    try:
        resp = requests.get(GFG_BASE_URL, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "lxml")

        # Find article links
        article_links = []
        for a_tag in soup.find_all("a", href=True):
            href = a_tag["href"]
            if "interview-experience" in href and href.startswith("https://"):
                article_links.append(href)

        article_links = list(set(article_links))[:max_articles]
        logger.info(f"Found {len(article_links)} article links")

        for url in article_links:
            entry = scrape_gfg_article(url)
            if entry:
                results.append(entry)
                logger.info(f"  Scraped: {entry['company']} - {entry['role']} ({entry['year']})")
            time.sleep(1)  # Polite crawling delay

    except Exception as e:
        logger.error(f"GFG scrape error: {e}")

    return results


def fetch_csv(csv_path: str) -> list:
    """
    Parse a Google Form CSV export into experience records.
    F08: Google Form CSV support.

    Expected CSV columns (flexible mapping):
        Timestamp, Company, Role, Year, Rounds, Questions Asked, Experience

    Args:
        csv_path: Path to the CSV file

    Returns:
        list: Parsed experience entries
    """
    if not os.path.exists(csv_path):
        logger.warning(f"CSV file not found: {csv_path}")
        return []

    results = []
    try:
        with open(csv_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                # Flexible column name mapping
                company = (row.get("Company") or row.get("company") or
                           row.get("Company Name") or "Unknown").strip()
                role = (row.get("Role") or row.get("role") or
                        row.get("Job Role") or "Software Engineer").strip()
                year_str = (row.get("Year") or row.get("year") or "2024").strip()
                rounds_str = (row.get("Rounds") or row.get("rounds") or "").strip()
                questions_str = (row.get("Questions Asked") or
                                 row.get("questions_asked") or "").strip()
                experience = (row.get("Experience") or row.get("experience") or "").strip()

                if not company or not experience or len(experience) < 50:
                    continue

                try:
                    year = int(re.search(r'\d{4}', year_str).group())
                except Exception:
                    year = 2024

                rounds = [r.strip() for r in rounds_str.split(",") if r.strip()]
                questions = [q.strip() for q in questions_str.split("\n") if q.strip()]

                results.append({
                    "company": company,
                    "role": role,
                    "year": year,
                    "rounds": rounds,
                    "questions_asked": questions,
                    "experience": clean_text(experience)
                })
    except Exception as e:
        logger.error(f"CSV parse error: {e}")

    logger.info(f"Parsed {len(results)} entries from CSV: {csv_path}")
    return results


def dedup_and_filter(entries: list) -> list:
    """
    F08 + F06: Filter out entries that already exist in ChromaDB.
    Logs each skipped entry.

    Args:
        entries: List of experience dicts

    Returns:
        list: Only new (non-duplicate) entries
    """
    existing_ids = get_all_source_ids()
    new_entries = []
    skipped = 0

    for entry in entries:
        hash_id = generate_hash(
            entry["company"], entry["role"],
            entry["year"], entry["experience"]
        )
        if hash_id in existing_ids:
            logger.info(f"  [SKIP] Duplicate: {entry['company']} - {entry['role']} ({entry['year']})")
            skipped += 1
        else:
            new_entries.append(entry)

    logger.info(f"Dedup result: {len(new_entries)} new, {skipped} skipped")
    return new_entries


def fetch_all(csv_path: str = None, max_gfg_articles: int = 10) -> list:
    """
    Orchestrate fetching from all sources.

    Args:
        csv_path: Optional path to Google Form CSV
        max_gfg_articles: Max GFG articles to scrape

    Returns:
        list: Combined new experiences after dedup
    """
    all_entries = []

    # Source 1: GFG
    gfg_entries = fetch_gfg(max_articles=max_gfg_articles)
    all_entries.extend(gfg_entries)
    logger.info(f"GFG entries: {len(gfg_entries)}")

    # Source 2: CSV (Google Form export)
    if csv_path:
        csv_entries = fetch_csv(csv_path)
        all_entries.extend(csv_entries)
        logger.info(f"CSV entries: {len(csv_entries)}")

    # Dedup against ChromaDB
    new_entries = dedup_and_filter(all_entries)

    logger.info(f"Total new entries to ingest: {len(new_entries)}")
    return new_entries


if __name__ == "__main__":
    # Quick test
    entries = fetch_all(max_gfg_articles=5)
    print(f"\nFetched {len(entries)} new entries")
    for e in entries[:2]:
        print(f"  - {e['company']} | {e['role']} | {e['year']}")
