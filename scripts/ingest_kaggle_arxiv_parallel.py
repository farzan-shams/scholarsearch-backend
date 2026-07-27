import os
import sys
import json
import argparse
import multiprocessing as mp

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def count_lines(file_path: str) -> int:
    count = 0
    with open(file_path, "r", encoding="utf-8") as f:
        for _ in f:
            count += 1
    return count


def worker_main(args) -> dict:

    partition_id, total_partitions, file_path, start_line, end_line, limit = args

    import app.models
    from datetime import datetime
    from app.database import SessionLocal
    from app.ingestion.kaggle_arxiv_mapper import map_kaggle_arxiv_record
    from app.ingestion.ingest_core import ingest_canonical_work

    COMMIT_BATCH_SIZE = 200
    CHECKPOINT_EVERY = 200

    checkpoint_file = f"kaggle_partition_{partition_id}_of_{total_partitions}.json"
    log_path = f"kaggle_partition_{partition_id}_of_{total_partitions}.log"
    log_file = open(log_path, "a", encoding="utf-8")

    def log(msg: str) -> None:
        line = f"[{datetime.now().isoformat(timespec='seconds')}] {msg}"
        print(line, flush=True)
        log_file.write(line + "\n")
        log_file.flush()

    def load_checkpoint() -> int:
        if not os.path.exists(checkpoint_file):
            return start_line
        with open(checkpoint_file, "r") as f:
            return json.load(f).get("last_line_processed", start_line)
        
    def save_checkpoint(line_number: int) -> None:
        with open(checkpoint_file, "w") as f:
            json.dump({"last_line_processed": line_number}, f)
        
    resume_from = max(start_line, load_checkpoint())

    db = SessionLocal()
    venue_cache: dict = {}
    total_created = 0
    total_merged = 0
    total_skipped_no_oa = 0
    total_skipped_existing = 0
    total_malformed = 0
    pending_commits = 0
    processed_this_call = 0
    line_number = 0

    log(f"partition {partition_id}/{total_partitions} STARTING -- range {start_line}-{end_line}, resuming from {resume_from}")

    try:
        with open(file_path, "r", encoding="utf-8") as f:
            for line in f:
                line_number += 1

                if line_number < resume_from:
                    continue
                if line_number > end_line:
                    break
                if limit is not None and processed_this_call >= limit:
                    break

                processed_this_call += 1

                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    total_malformed += 1
                    continue

                try:
                    mapped = map_kaggle_arxiv_record(record)
                    paper, action = ingest_canonical_work(db, mapped, venue_cache=venue_cache)
                except Exception:
                    total_malformed += 1
                    db.rollback()
                    continue

                if action == "created":
                    total_created += 1
                    pending_commits += 1
                elif action.startswith("merged"):
                    total_merged += 1
                    pending_commits += 1
                elif action == "no_oa_pdf":
                    total_skipped_no_oa += 1
                elif action == "already_ingested":
                    total_skipped_existing += 1
                else:
                    total_malformed += 1
                
                if pending_commits >= COMMIT_BATCH_SIZE:
                    db.commit()
                    pending_commits = 0

                if processed_this_call % CHECKPOINT_EVERY == 0:
                    save_checkpoint(line_number)
                    log(f"partition {partition_id} at line {line_number}/{end_line} "
                        f"({total_created} created, {total_merged} merged, "
                        f"{total_skipped_no_oa} no-oa, {total_skipped_existing} already, "
                        f"{total_malformed} malformed)")
        
        if pending_commits > 0:
            db.commit()
        save_checkpoint(line_number)
    
    finally:
        db.close()
        log(f"partition {partition_id} FINISHED at line {line_number}")
        log_file.close()

    result = {
        "partition_id": partition_id,
        "processed": processed_this_call,
        "created": total_created,
        "merged": total_merged,
        "skipped_no_oa": total_skipped_no_oa,
        "skipped_existing": total_skipped_existing,
        "malformed": total_malformed,
        "final_line": line_number,
    }


def run(file_path: str, total_partitions: int, concurrency: int, start_line: int, limit_per_partition: int | None):
    print("Counting total lines in file (one-time scan)...")
    total_lines = count_lines(file_path)
    remaining = total_lines - start_line + 1
    partition_size = remaining // total_partitions
    print(f"Total lines: {total_lines}, {total_partitions} fixed partitions of ~{partition_size} lines each, "
          f"running {concurrency} at a time\n")
    
    tasks = []
    for i in range(total_partitions):
        p_start = start_line + i * partition_size
        p_end = total_lines if i == total_partitions - 1 else start_line + (i + 1) * partition_size - 1
        tasks.append((i, total_partitions, file_path, p_start, p_end, limit_per_partition))

    pending_tasks = []
    for task in tasks:
        i, _, _, p_start, p_end, _ = task
        checkpoint_file = f"kaggle_partition_{i}_of_{total_partitions}.json"
        if os.path.exists(checkpoint_file):
            with open(checkpoint_file, "r") as f:
                done = json.load(f).get("last_line_processed", p_start)
            if done >= p_end:
                print(f"  partition {i} already completed (checkpoint {done} >= end {p_end}) -- skipping")
                continue
        pending_tasks.append(task)
    
    print(f"\n{len(pending_tasks)}/{total_partitions} partitions remaining to process this run.\n")

    if not pending_tasks:
        print("Nothing to do -- all partitions already complete.")
        return 
    
    with mp.Pool(processes=concurrency) as pool:
        results = pool.map(worker_main, pending_tasks)

    failed = [r for r in results if r is None or "error" in r]
    succeeded = [r for r in results if r is not None and "error" not in r]

    if failed:
        print(f"\n=== {len(failed)} partition(s) FAILED this run ===")
        for r in results:
            if r is None:
                print("  (unknown partition -- worker returned no result at all, check console output above for a traceback)")
            elif "error" in r:
                print(f"  partition {r['partition_id']}: {r['error']}")
        print("Re-running the same command will retry failed partitions (their checkpoints weren't advanced).\n")

    print("\n=== Combined Summary (this run only) ===")
    totals = {"processed": 0, "created": 0, "merged": 0, "skipped_no_oa": 0, "skipped_existing": 0, "malformed": 0}
    for r in sorted(results, key=lambda r: r["partition_id"]):
        print(f"  partition {r['partition_id']}: {r}")
        for k in totals:
            totals[k] += r[k]
        print(f"\n Totals across this run's partitions: {totals}")
    

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Parallel Kaggle arXiv ingestion with fixed partitions, variable concurrency.")
    parser.add_argument("--file", required=True, help="Path to arxiv-metadata-oai-snapshot.json")
    parser.add_argument("--total-partitions", type=int, required=True, help="How many pieces to split the file into. PICK ONCE, NEVER CHANGE -- changing this "
                        "invalidates existing checkpoint files, same problem as the previous.")
    parser.add_argument("--concurrency", type=int, default=8, help="How many partitions to process simultaneously THIS run (default: 8). "
                        "Safe to change between runs")
    parser.add_argument("--start-line", type=int, default=1,
                        help="Split only from this line onward PICK ONCE alongside --tital-partitions.")
    parser.add_argument("--limit-per-worker", type=int, default=None, dest="limit_per_partition", 
                        help="Cap records processed per partition per run ")

    args = parser.parse_args()

    run(args.file, args.total_partitions, args.concurrency, args.start_line, args.limit_per_partition)