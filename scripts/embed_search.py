#!/usr/bin/env python3
"""
embed_search.py — Embedding generation and FAISS similarity search.

Part of the OSINT Profiler ESRC pipeline.
Generates embeddings for profile summaries and finds similar profiles
using cosine similarity via FAISS.

Usage:
    python embed_search.py --profiles profiles.jsonl --output similarities.jsonl --top-k 50
    python embed_search.py --profiles profiles.jsonl --output similarities.jsonl --model openai --api-key $OPENAI_API_KEY
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Optional

import numpy as np

try:
    import faiss
except ImportError:
    print("ERROR: faiss-cpu not installed. Run: pip install faiss-cpu", file=sys.stderr)
    sys.exit(1)


def load_profiles(path: Path) -> list[dict]:
    """Load profiles from JSONL, JSON array, or CSV."""
    suffix = path.suffix.lower()

    if suffix == ".jsonl":
        profiles = []
        with open(path) as f:
            for line in f:
                line = line.strip()
                if line:
                    profiles.append(json.loads(line))
        return profiles

    elif suffix == ".json":
        with open(path) as f:
            data = json.load(f)
        if isinstance(data, list):
            return data
        elif isinstance(data, dict) and "profiles" in data:
            return data["profiles"]
        else:
            raise ValueError("JSON file must contain a list or {profiles: [...]}")

    elif suffix in (".csv", ".tsv"):
        import csv
        delimiter = "\t" if suffix == ".tsv" else ","
        profiles = []
        with open(path, newline="") as f:
            reader = csv.DictReader(f, delimiter=delimiter)
            for row in reader:
                profile = dict(row)
                # Parse JSON fields if present
                for key in ("signals", "embedding"):
                    if key in profile and isinstance(profile[key], str):
                        try:
                            profile[key] = json.loads(profile[key])
                        except json.JSONDecodeError:
                            pass
                profiles.append(profile)
        return profiles

    else:
        raise ValueError(f"Unsupported file format: {suffix}")


def get_profile_text(profile: dict) -> str:
    """Extract the text to embed from a profile."""
    # Prefer pre-computed summary
    if "profile_summary" in profile and profile["profile_summary"]:
        return profile["profile_summary"]

    # Fall back to concatenating available text fields
    parts = []
    if "bio" in profile and profile["bio"]:
        parts.append(profile["bio"])
    if "signals" in profile and isinstance(profile["signals"], dict):
        for category, signals in profile["signals"].items():
            if isinstance(signals, list):
                for sig in signals:
                    if isinstance(sig, dict) and "value" in sig:
                        parts.append(f"{sig.get('type', category)}: {sig['value']}")
    if "strongest_signals" in profile:
        parts.extend(profile["strongest_signals"])

    return " ".join(parts) if parts else profile.get("username", "")


def embed_local(texts: list[str], model_name: str = "sentence-transformers/all-MiniLM-L6-v2") -> np.ndarray:
    """Generate embeddings using a local sentence-transformers model."""
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        print("ERROR: sentence-transformers not installed. Run: pip install sentence-transformers", file=sys.stderr)
        sys.exit(1)

    print(f"Loading model: {model_name}")
    model = SentenceTransformer(model_name)
    print(f"Embedding {len(texts)} profiles...")
    embeddings = model.encode(texts, show_progress_bar=True, normalize_embeddings=True)
    return np.array(embeddings, dtype=np.float32)


def embed_openai(texts: list[str], model: str = "text-embedding-3-small", api_key: Optional[str] = None) -> np.ndarray:
    """Generate embeddings using OpenAI API."""
    try:
        from openai import OpenAI
    except ImportError:
        print("ERROR: openai not installed. Run: pip install openai", file=sys.stderr)
        sys.exit(1)

    client = OpenAI(api_key=api_key)
    all_embeddings = []
    batch_size = 100

    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]
        print(f"Embedding batch {i // batch_size + 1}/{(len(texts) + batch_size - 1) // batch_size}...")
        response = client.embeddings.create(input=batch, model=model)
        batch_embeddings = [item.embedding for item in response.data]
        all_embeddings.extend(batch_embeddings)

    embeddings = np.array(all_embeddings, dtype=np.float32)
    # Normalize for cosine similarity
    norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
    norms[norms == 0] = 1
    embeddings = embeddings / norms
    return embeddings


def embed_anthropic(texts: list[str], api_key: Optional[str] = None) -> np.ndarray:
    """Generate embeddings using Anthropic's Voyage embeddings via API."""
    try:
        import voyageai
    except ImportError:
        print("ERROR: voyageai not installed. Run: pip install voyageai", file=sys.stderr)
        sys.exit(1)

    client = voyageai.Client(api_key=api_key)
    all_embeddings = []
    batch_size = 128

    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]
        print(f"Embedding batch {i // batch_size + 1}/{(len(texts) + batch_size - 1) // batch_size}...")
        result = client.embed(batch, model="voyage-3-lite")
        all_embeddings.extend(result.embeddings)

    embeddings = np.array(all_embeddings, dtype=np.float32)
    norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
    norms[norms == 0] = 1
    embeddings = embeddings / norms
    return embeddings


def build_faiss_index(embeddings: np.ndarray) -> faiss.IndexFlatIP:
    """Build a FAISS index for inner product search (cosine on normalized vectors)."""
    dim = embeddings.shape[1]
    index = faiss.IndexFlatIP(dim)
    index.add(embeddings)
    print(f"FAISS index built: {index.ntotal} vectors, dim={dim}")
    return index


def search_similar(
    index: faiss.IndexFlatIP,
    embeddings: np.ndarray,
    top_k: int = 50,
    similarity_threshold: float = 0.3,
) -> list[dict]:
    """Search for similar profiles. Returns list of {query_idx, candidate_idx, score}."""
    # Search all profiles against all (self-match excluded later)
    scores, indices = index.search(embeddings, top_k + 1)  # +1 to account for self-match

    results = []
    for query_idx in range(len(embeddings)):
        for rank in range(scores.shape[1]):
            candidate_idx = int(indices[query_idx, rank])
            score = float(scores[query_idx, rank])

            # Skip self-match
            if candidate_idx == query_idx:
                continue

            # Skip below threshold
            if score < similarity_threshold:
                continue

            results.append({
                "query_idx": query_idx,
                "candidate_idx": candidate_idx,
                "similarity_score": round(score, 4),
                "rank": rank,
            })

    print(f"Found {len(results)} candidate pairs above threshold {similarity_threshold}")
    return results


def main():
    parser = argparse.ArgumentParser(description="Embed profiles and search for similar ones via FAISS")
    parser.add_argument("--profiles", required=True, help="Path to profiles file (JSONL/JSON/CSV)")
    parser.add_argument("--output", required=True, help="Output path for similarity results (JSONL)")
    parser.add_argument("--top-k", type=int, default=50, help="Number of similar candidates per profile")
    parser.add_argument("--threshold", type=float, default=0.3, help="Minimum cosine similarity")
    parser.add_argument("--model", default="sentence-transformers/all-MiniLM-L6-v2",
                        help="Embedding model: local model name, 'openai', or 'voyageai'")
    parser.add_argument("--api-key", default=None, help="API key for OpenAI or Voyage embeddings")
    parser.add_argument("--save-embeddings", default=None, help="Path to save embeddings as .npy")
    parser.add_argument("--load-embeddings", default=None, help="Path to load pre-computed embeddings")
    args = parser.parse_args()

    # Load profiles
    profiles = load_profiles(Path(args.profiles))
    print(f"Loaded {len(profiles)} profiles from {args.profiles}")

    if not profiles:
        print("ERROR: No profiles found", file=sys.stderr)
        sys.exit(1)

    # Get or compute embeddings
    if args.load_embeddings:
        print(f"Loading pre-computed embeddings from {args.load_embeddings}")
        embeddings = np.load(args.load_embeddings)
    else:
        texts = [get_profile_text(p) for p in profiles]
        empty_count = sum(1 for t in texts if not t.strip())
        if empty_count:
            print(f"WARNING: {empty_count} profiles have empty text, embeddings will be zero vectors")

        if args.model == "openai":
            embeddings = embed_openai(texts, api_key=args.api_key)
        elif args.model == "voyageai":
            embeddings = embed_anthropic(texts, api_key=args.api_key)
        else:
            embeddings = embed_local(texts, model_name=args.model)

    if args.save_embeddings:
        np.save(args.save_embeddings, embeddings)
        print(f"Saved embeddings to {args.save_embeddings}")

    # Build index and search
    index = build_faiss_index(embeddings)
    results = search_similar(index, embeddings, top_k=args.top_k, similarity_threshold=args.threshold)

    # Enrich results with usernames
    for r in results:
        r["query_username"] = profiles[r["query_idx"]].get("username", f"user_{r['query_idx']}")
        r["candidate_username"] = profiles[r["candidate_idx"]].get("username", f"user_{r['candidate_idx']}")

    # Write output
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w") as f:
        for r in results:
            f.write(json.dumps(r) + "\n")

    print(f"Wrote {len(results)} similarity pairs to {args.output}")

    # Summary statistics
    unique_queries = len(set(r["query_idx"] for r in results))
    avg_candidates = len(results) / max(unique_queries, 1)
    print(f"\nSummary:")
    print(f"  Profiles with matches: {unique_queries}/{len(profiles)}")
    print(f"  Average candidates per profile: {avg_candidates:.1f}")
    if results:
        scores = [r["similarity_score"] for r in results]
        print(f"  Score range: {min(scores):.4f} - {max(scores):.4f}")
        print(f"  Median score: {sorted(scores)[len(scores)//2]:.4f}")


if __name__ == "__main__":
    main()
