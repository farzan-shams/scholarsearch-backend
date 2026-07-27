"""
Runs Semantic Scholar ingestion sequentially across topics, so a full
scale-up across all 4 original topics is one command instead of four.

If one topic fails outright (e.g. exhausts retries on a fetch), it's logged
and skipped -- the remaining topics still run rather than the whole script
aborting.

Usage:
    python -m scripts.run_all_semantic_scholar --limit 3000
    python -m scripts.run_all_semantic_scholar --limit 3000 --topics "machine learning,quantum computing"
    python -m scripts.run_all_semantic_scholar --limit 3000 --debug-refs
"""
import os
import sys
import time
import argparse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.ingest_semantic_scholar import run_ingestion

DEFAULT_TOPICS = [
    "transformer neural networks",
    "machine learning",
    "quantum computing",
    "climate change adaptation",
]


def run_all(limit: int, topics: list[str], debug_refs: bool, fetch_references: bool) -> None:
    print(f"Running Semantic Scholar ingestion across {len(topics)} topic(s), limit={limit} each")
    print(f"Topics: {topics}\n")
    print("=" * 70)

    failed_topics = []

    for i, topic in enumerate(topics, start=1):
        print(f"\n[{i}/{len(topics)}] Topic: {topic!r}")
        print("-" * 70)
        try:
            run_ingestion(topic, limit, debug_refs=debug_refs, fetch_references=fetch_references)
        except Exception as exc:
            import traceback
            traceback.print_exc()
            print(f"\n[TOPIC FAILED] {topic!r} - {exc}")
            print("Continuing to the next topic...")
            failed_topics.append(topic)
        print("=" * 70)

        if i < len(topics):
            time.sleep(2)  # brief pause between topics

    print("\nAll topics finished.")
    if failed_topics:
        print(f"Topics that failed outright and may need a manual re-run: {failed_topics}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Semantic Scholar ingestion across multiple topics sequentially.")
    parser.add_argument("--limit", type=int, default=3000, help="Max papers to ingest PER topic (default: 3000)")
    parser.add_argument(
        "--topics", default=None,
        help="Comma-separated topics to override the default 4 (e.g. 'machine learning,quantum computing')",
    )
    parser.add_argument("--debug-refs", action="store_true", help="Print per-paper reference debug info")
    parser.add_argument("--no-fetch-references", action="store_true", help="Skip per-paper reference fetching entirely")
    args = parser.parse_args()

    topics = [t.strip() for t in args.topics.split(",")] if args.topics else DEFAULT_TOPICS
    run_all(args.limit, topics, args.debug_refs, fetch_references=not args.no_fetch_references)