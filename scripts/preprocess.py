#!/usr/bin/env python3
"""
preprocess.py — Data ingestion and preprocessing for the OSINT Profiler.

Normalizes any input format (JSON/JSONL/CSV/TSV) into a uniform
preprocessed_users.jsonl where each line is one user with all their posts.

Usage:
    python preprocess.py --dataset input.jsonl --output results/
    python preprocess.py --dataset data.csv --output results/ --min-length 30 --max-posts 100
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path


def load_dataset(path: Path) -> list[dict]:
    """Load records from any supported format."""
    suffix = path.suffix.lower()

    if suffix == ".jsonl":
        records = []
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    records.append(json.loads(line))
        return records

    elif suffix == ".json":
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            for key in ("data", "records", "users", "profiles", "posts", "messages", "comments"):
                if key in data and isinstance(data[key], list):
                    return data[key]
            return [data]
        return []

    elif suffix in (".csv", ".tsv"):
        import csv
        delimiter = "\t" if suffix == ".tsv" else ","
        records = []
        with open(path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f, delimiter=delimiter)
            for row in reader:
                records.append(dict(row))
        return records

    else:
        raise ValueError(f"Unsupported format: {suffix}. Use .jsonl, .json, .csv, or .tsv")


def extract_field(record: dict, *candidates: str, default="") -> str:
    """Try multiple field names, return first non-empty match."""
    for key in candidates:
        val = record.get(key)
        if val and str(val).strip():
            return str(val).strip()
    return default


def preprocess(records: list[dict], min_length: int = 20, max_posts: int = 200) -> dict[str, dict]:
    """
    Group records by user, apply heuristic filters.
    Returns {username: {username, platform, bio, posts: [{text, timestamp}]}}.
    """
    users: dict[str, dict] = {}
    skipped = Counter()

    for record in records:
        username = extract_field(
            record,
            "username", "user", "author", "nick", "handle",
            "screen_name", "from", "sender", "from_user",
            default=f"anon_{hash(json.dumps(record, sort_keys=True)) % 100000}",
        )

        if username not in users:
            users[username] = {
                "username": username,
                "platform": extract_field(record, "platform", "source", "network", default="unknown"),
                "bio": extract_field(record, "bio", "description", "about", "profile_bio"),
                "posts": [],
            }

        text = extract_field(
            record,
            "text", "body", "content", "message", "comment", "post", "note",
        )

        # Heuristic pre-filters
        if not text:
            skipped["empty"] += 1
            continue

        if len(text) < min_length:
            skipped["too_short"] += 1
            continue

        if text.startswith("http") and " " not in text:
            skipped["pure_url"] += 1
            continue

        if text.lower() in ("[deleted]", "[removed]", "[удалено]", "[удалён]"):
            skipped["deleted"] += 1
            continue

        users[username]["posts"].append({
            "text": text,
            "timestamp": extract_field(record, "timestamp", "date", "created_at", "time", "datetime"),
        })

    # Cap posts per user (keep most recent)
    for user in users.values():
        if len(user["posts"]) > max_posts:
            user["posts"] = sorted(
                user["posts"],
                key=lambda p: p.get("timestamp", ""),
                reverse=True,
            )[:max_posts]

    return users, skipped


def main():
    parser = argparse.ArgumentParser(description="Preprocess dataset for OSINT Profiler")
    parser.add_argument("--dataset", required=True, help="Input dataset path")
    parser.add_argument("--output", required=True, help="Output directory")
    parser.add_argument("--min-length", type=int, default=20, help="Min post length in chars (default: 20)")
    parser.add_argument("--max-posts", type=int, default=200, help="Max posts per user (default: 200)")
    args = parser.parse_args()

    dataset_path = Path(args.dataset)
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Load
    records = load_dataset(dataset_path)
    print(f"Loaded {len(records)} records from {dataset_path}")

    if not records:
        print("ERROR: No records found", file=sys.stderr)
        sys.exit(1)

    # Preprocess
    users, skipped = preprocess(records, min_length=args.min_length, max_posts=args.max_posts)

    # Write output
    output_path = output_dir / "preprocessed_users.jsonl"
    with open(output_path, "w", encoding="utf-8") as f:
        for user in users.values():
            f.write(json.dumps(user, ensure_ascii=False) + "\n")

    # Report
    total_posts = sum(len(u["posts"]) for u in users.values())
    users_with_posts = sum(1 for u in users.values() if u["posts"])
    users_empty = sum(1 for u in users.values() if not u["posts"])

    print(f"\nPreprocessing complete:")
    print(f"  Users found:      {len(users)}")
    print(f"  Users with posts: {users_with_posts}")
    print(f"  Users empty:      {users_empty}")
    print(f"  Total posts:      {total_posts}")
    print(f"  Avg posts/user:   {total_posts / max(users_with_posts, 1):.1f}")

    if skipped:
        print(f"\n  Filtered out:")
        for reason, count in skipped.most_common():
            print(f"    {reason}: {count}")

    # Top users by post count
    top_users = sorted(users.values(), key=lambda u: len(u["posts"]), reverse=True)[:10]
    print(f"\n  Top users by post count:")
    for u in top_users:
        if u["posts"]:
            print(f"    {u['username']}: {len(u['posts'])} posts ({u['platform']})")

    print(f"\n  Output: {output_path}")


if __name__ == "__main__":
    main()
