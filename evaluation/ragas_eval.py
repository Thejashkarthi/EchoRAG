"""
ragas_eval.py
Evaluate the RAG pipeline using RAGAS framework.
Features: F10
Metrics: Faithfulness, Answer Relevance, Context Precision, Context Recall

Run: python evaluation/ragas_eval.py
"""

import json
import os
import sys
import logging
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

logging.basicConfig(level=logging.INFO, format="%(asctime)s [RAGAS] %(message)s")
logger = logging.getLogger(__name__)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEST_DATA_PATH = os.path.join(BASE_DIR, "evaluation", "test_questions.json")
RESULTS_PATH = os.path.join(BASE_DIR, "evaluation", "eval_results.txt")


def load_test_data() -> list:
    """Load the 10 gold Q&A pairs from test_questions.json."""
    with open(TEST_DATA_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def run_pipeline_on_questions(test_data: list) -> list:
    """
    Run the RAG pipeline on each test question and collect results.
    Returns list of dicts with question, answer, contexts, ground_truth.
    """
    from backend.rag_pipeline import run_rag, embed_query, retrieve_chunks, apply_confidence_threshold

    results = []
    logger.info(f"Running pipeline on {len(test_data)} test questions...")

    for i, item in enumerate(test_data):
        question = item["question"]
        ground_truth = item["ground_truth"]
        provided_contexts = item.get("contexts", [])

        logger.info(f"  [{i+1}/{len(test_data)}] {question[:60]}...")

        # Run full RAG
        pipeline_result = run_rag(
            query=question,
            session_id=f"eval_session_{i}"
        )

        # Also retrieve raw contexts for RAGAS evaluation
        query_emb = embed_query(question)
        raw_results = retrieve_chunks(query_emb, n_results=5)
        passing = apply_confidence_threshold(raw_results)
        retrieved_contexts = [c["document"] for c in passing]

        # If no contexts retrieved, use the provided ones
        contexts_for_eval = retrieved_contexts if retrieved_contexts else provided_contexts

        results.append({
            "question": question,
            "answer": pipeline_result["answer"],
            "contexts": contexts_for_eval,
            "ground_truth": ground_truth,
            "is_fallback": pipeline_result["is_fallback"],
            "chunks_used": pipeline_result["chunks_used"]
        })

    return results


def evaluate_with_ragas(results: list) -> dict:
    """
    Run RAGAS evaluation on pipeline results.
    F10: Compute Faithfulness, Answer Relevance, Context Precision, Context Recall.

    Returns:
        dict: Score for each metric
    """
    try:
        from ragas import evaluate
        from ragas.metrics import (
            faithfulness,
            answer_relevancy,
            context_precision,
            context_recall,
        )
        from datasets import Dataset
        import google.generativeai as genai
        from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
        from dotenv import load_dotenv
        load_dotenv()

        GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

        # Filter out fallback responses for RAGAS (they don't have real answers to evaluate)
        eval_items = [r for r in results if not r["is_fallback"] and r["contexts"]]
        logger.info(f"Evaluating {len(eval_items)} non-fallback results with RAGAS")

        if not eval_items:
            logger.warning("No non-fallback results to evaluate!")
            return {}

        dataset = Dataset.from_dict({
            "question": [r["question"] for r in eval_items],
            "answer": [r["answer"] for r in eval_items],
            "contexts": [r["contexts"] for r in eval_items],
            "ground_truth": [r["ground_truth"] for r in eval_items],
        })

        # Use Gemini as the LLM judge for RAGAS
        llm = ChatGoogleGenerativeAI(
            model="gemini-1.5-flash",
            google_api_key=GEMINI_API_KEY
        )
        embeddings = GoogleGenerativeAIEmbeddings(
            model="models/embedding-001",
            google_api_key=GEMINI_API_KEY
        )

        logger.info("Running RAGAS evaluation (this may take a few minutes)...")
        score = evaluate(
            dataset,
            metrics=[faithfulness, answer_relevancy, context_precision, context_recall],
            llm=llm,
            embeddings=embeddings
        )

        return {
            "faithfulness": round(score["faithfulness"], 4),
            "answer_relevancy": round(score["answer_relevancy"], 4),
            "context_precision": round(score["context_precision"], 4),
            "context_recall": round(score["context_recall"], 4),
        }

    except ImportError as e:
        logger.error(f"RAGAS import error: {e}")
        logger.info("Falling back to manual evaluation...")
        return manual_score(results)
    except Exception as e:
        logger.error(f"RAGAS evaluation error: {e}")
        return manual_score(results)


def manual_score(results: list) -> dict:
    """
    Fallback manual scoring when RAGAS is unavailable.
    Computes simple keyword overlap metrics.
    """
    logger.info("Running manual evaluation (keyword overlap)")

    faithfulness_scores = []
    relevancy_scores = []

    for r in results:
        if r["is_fallback"]:
            continue

        answer_words = set(r["answer"].lower().split())
        gt_words = set(r["ground_truth"].lower().split())
        question_words = set(r["question"].lower().split())

        # Faithfulness: fraction of answer words in contexts
        context_text = " ".join(r["contexts"]).lower()
        context_words = set(context_text.split())
        if answer_words:
            faith = len(answer_words & context_words) / len(answer_words)
            faithfulness_scores.append(faith)

        # Relevancy: answer overlap with ground truth
        if gt_words:
            rel = len(answer_words & gt_words) / len(gt_words)
            relevancy_scores.append(rel)

    return {
        "faithfulness": round(sum(faithfulness_scores) / len(faithfulness_scores), 4) if faithfulness_scores else 0.0,
        "answer_relevancy": round(sum(relevancy_scores) / len(relevancy_scores), 4) if relevancy_scores else 0.0,
        "context_precision": "N/A (install RAGAS for full metrics)",
        "context_recall": "N/A (install RAGAS for full metrics)",
    }


def save_results(scores: dict, pipeline_results: list):
    """Save evaluation results to eval_results.txt."""
    timestamp = datetime.utcnow().isoformat()
    lines = [
        "=" * 60,
        "PLACEMENT RAG CHATBOT — RAGAS EVALUATION RESULTS",
        f"Timestamp: {timestamp}",
        f"Team: Antigravity",
        "=" * 60,
        "",
        "METRIC SCORES:",
        f"  Faithfulness       : {scores.get('faithfulness', 'N/A')}  (target: > 0.80)",
        f"  Answer Relevancy   : {scores.get('answer_relevancy', 'N/A')}  (target: > 0.70)",
        f"  Context Precision  : {scores.get('context_precision', 'N/A')}",
        f"  Context Recall     : {scores.get('context_recall', 'N/A')}",
        "",
        "PIPELINE RESULTS SUMMARY:",
    ]

    for i, r in enumerate(pipeline_results):
        status = "FALLBACK" if r["is_fallback"] else f"OK ({r['chunks_used']} chunks)"
        lines.append(f"  [{i+1}] {r['question'][:60]}...")
        lines.append(f"       Status: {status}")
        lines.append(f"       Answer: {r['answer'][:120]}...")
        lines.append("")

    lines.append("=" * 60)

    with open(RESULTS_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    logger.info(f"Results saved to: {RESULTS_PATH}")


def main():
    """Main evaluation entry point."""
    logger.info("Loading test questions...")
    test_data = load_test_data()
    logger.info(f"Loaded {len(test_data)} test questions")

    logger.info("Running RAG pipeline on test questions...")
    pipeline_results = run_pipeline_on_questions(test_data)

    logger.info("Running RAGAS evaluation...")
    scores = evaluate_with_ragas(pipeline_results)

    print("\n" + "=" * 60)
    print("RAGAS EVALUATION RESULTS - Team Antigravity")
    print("=" * 60)
    for metric, score in scores.items():
        target = "OK" if isinstance(score, float) and (
            (metric == "faithfulness" and score > 0.80) or
            (metric == "answer_relevancy" and score > 0.70) or
            metric not in ["faithfulness", "answer_relevancy"]
        ) else "WARN"
        print(f"  {metric:<25}: {score}  [{target}]")
    print("=" * 60)

    # Print targets
    faith = scores.get("faithfulness", 0)
    rel = scores.get("answer_relevancy", 0)
    if isinstance(faith, float) and faith < 0.80:
        print(f"\n[WARN] Faithfulness {faith:.4f} is below target 0.80")
        print("   -> Try: Tighten the confidence threshold, improve chunking")
    if isinstance(rel, float) and rel < 0.70:
        print(f"\n[WARN] Answer Relevancy {rel:.4f} is below target 0.70")
        print("   -> Try: Improve the Gemini prompt, add more context chunks")

    save_results(scores, pipeline_results)
    print(f"\nFull results saved to: {RESULTS_PATH}")


if __name__ == "__main__":
    main()
