"""
scheduler.py
Daily midnight scheduler — scrapes new data and ingests into ChromaDB.
Features: F09
Run: python scheduler/scheduler.py
"""

import schedule
import time
import logging
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_FILE = os.path.join(BASE_DIR, "scheduler.log")

# ── Logging to file + console ─────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [Scheduler] %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, mode="a", encoding="utf-8"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


def scrape_and_ingest(csv_path: str = None) -> dict:
    """
    F09: Main scheduled job — fetch new data and ingest to ChromaDB.

    Steps:
      1. Call scraper.fetch_all() for GFG + optional CSV
      2. For each new entry, call chunk_embed.ingest_one()
      3. Log results with timestamp

    Returns:
        dict: {new_count, skipped_count, total_in_db, timestamp}
    """
    from scheduler.scraper import fetch_all
    from ingestion.chunk_embed import ingest_one, collection

    start_time = datetime.utcnow()
    logger.info("=" * 60)
    logger.info(f"Scheduled run started at: {start_time.isoformat()}")

    new_count = 0
    skipped_count = 0

    try:
        # Step 1: Fetch new entries from all sources
        new_entries = fetch_all(csv_path=csv_path, max_gfg_articles=20)

        # Step 2: Ingest each new entry
        for entry in new_entries:
            try:
                result = ingest_one(entry)
                if result:
                    new_count += 1
                else:
                    skipped_count += 1
            except Exception as e:
                logger.error(f"Ingest failed for {entry.get('company')}: {e}")
                skipped_count += 1

    except Exception as e:
        logger.error(f"Scrape phase failed: {e}")

    # Get total count from ChromaDB
    try:
        total_in_db = collection.count()
    except Exception:
        total_in_db = -1

    end_time = datetime.utcnow()
    duration = (end_time - start_time).total_seconds()

    # F09: Log run statistics
    log_entry = {
        "timestamp": end_time.isoformat(),
        "new_count": new_count,
        "skipped_count": skipped_count,
        "total_in_db": total_in_db,
        "duration_seconds": round(duration, 2),
        "csv_path": csv_path or "None"
    }

    logger.info(f"Run complete: new={new_count}, skipped={skipped_count}, total_in_db={total_in_db}, duration={duration:.1f}s")
    logger.info("=" * 60)

    return log_entry


def run_once(csv_path: str = None):
    """
    Run the scrape-and-ingest job once immediately (for manual testing / Task 5.8).
    """
    logger.info("Running scrape_and_ingest() manually (one-shot mode)")
    result = scrape_and_ingest(csv_path=csv_path)
    logger.info(f"Manual run complete: {result}")
    return result


def start_scheduler(csv_path: str = None):
    """
    F09: Start the daily midnight scheduler.
    schedule.every().day.at("00:00").do(scrape_and_ingest)
    """
    logger.info("Scheduler starting...")
    logger.info(f"Scheduled job: scrape_and_ingest() at 00:00 every day")
    logger.info(f"Log file: {LOG_FILE}")

    # Schedule daily at midnight
    schedule.every().day.at("00:00").do(scrape_and_ingest, csv_path=csv_path)

    # Also run once at startup to verify
    logger.info("Running initial job at startup...")
    scrape_and_ingest(csv_path=csv_path)

    logger.info("Scheduler running — press Ctrl+C to stop")
    while True:
        schedule.run_pending()
        time.sleep(60)  # Check every minute


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Placement RAG Scheduler")
    parser.add_argument("--once", action="store_true",
                        help="Run the job once immediately and exit")
    parser.add_argument("--csv", type=str, default=None,
                        help="Path to Google Form CSV export")
    args = parser.parse_args()

    if args.once:
        run_once(csv_path=args.csv)
    else:
        start_scheduler(csv_path=args.csv)
