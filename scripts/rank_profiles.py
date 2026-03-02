#!/usr/bin/env python3
"""
rank_profiles.py — Multi-marker ranking and scoring for profile matches.

Part of the OSINT Profiler ESRC pipeline.
Takes verified match pairs and ranks them using multi-marker convergence scoring.

Usage:
    python rank_profiles.py --verified verified_pairs.jsonl --output ranked_matches.jsonl
    python rank_profiles.py --verified verified_pairs.jsonl --output ranked.jsonl --min-markers 3 --min-confidence 0.7
"""

import argparse
import json
import sys
from pathlib import Path
from collections import defaultdict

# Rarity weights matching the signal taxonomy
RARITY_WEIGHTS = {
    "very_high": 5.0,
    "high": 3.0,
    "medium": 2.0,
    "low": 1.0,
}

# Score component weights
COMPONENT_WEIGHTS = {
    "marker_count": 0.4,
    "marker_rarity": 0.3,
    "consistency": 0.2,
    "llm_confidence": 0.1,
}

# Categories for cross-category counting
SIGNAL_CATEGORIES = {
    "profession", "location", "interests",
    "language_patterns", "demographics", "incidental",
}


def load_jsonl(path: Path) -> list[dict]:
    """Load records from a JSONL file."""
    records = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def count_cross_categories(matching_markers: list[dict]) -> int:
    """Count how many distinct signal categories have matching markers."""
    categories = set()
    for marker in matching_markers:
        cat = marker.get("category", "").lower()
        # Normalize category names
        for known_cat in SIGNAL_CATEGORIES:
            if known_cat in cat or cat in known_cat:
                categories.add(known_cat)
                break
        else:
            categories.add(cat)
    return len(categories)


def compute_rarity_score(matching_markers: list[dict]) -> float:
    """Compute a rarity-weighted score from matching markers."""
    if not matching_markers:
        return 0.0

    total_weight = 0.0
    for marker in matching_markers:
        rarity = marker.get("rarity", marker.get("strength", "medium")).lower()
        # Map strength labels to rarity if needed
        strength_to_rarity = {
            "strong": "high",
            "moderate": "medium",
            "weak": "low",
        }
        rarity = strength_to_rarity.get(rarity, rarity)
        total_weight += RARITY_WEIGHTS.get(rarity, 2.0)

    # Normalize: max possible is if all markers were very_high
    max_possible = len(matching_markers) * RARITY_WEIGHTS["very_high"]
    return total_weight / max_possible if max_possible > 0 else 0.0


def compute_consistency_score(contradictions: list[dict]) -> float:
    """Score consistency: 1.0 = no contradictions, decreasing with contradictions."""
    if not contradictions:
        return 1.0

    hard_count = sum(1 for c in contradictions if c.get("severity", "soft") == "hard")
    soft_count = sum(1 for c in contradictions if c.get("severity", "soft") == "soft")

    # Hard contradiction = immediate veto (returns 0)
    if hard_count > 0:
        return 0.0

    # Soft contradictions reduce score
    penalty = soft_count * 0.1
    return max(0.0, 1.0 - penalty)


def compute_composite_score(pair: dict) -> dict:
    """Compute the composite ranking score for a verified pair."""
    matching_markers = pair.get("matching_markers", [])
    contradictions = pair.get("contradictions", [])
    llm_probability = pair.get("calibrated_probability", pair.get("probability", 0.5))

    # Component 1: Cross-category marker count (normalized to 0-1)
    cross_categories = count_cross_categories(matching_markers)
    marker_count_score = min(cross_categories / 6.0, 1.0)  # 6 categories max

    # Component 2: Rarity-weighted score
    rarity_score = compute_rarity_score(matching_markers)

    # Component 3: Consistency (absence of contradictions)
    consistency_score = compute_consistency_score(contradictions)

    # Component 4: LLM confidence
    llm_score = llm_probability

    # Composite score
    composite = (
        COMPONENT_WEIGHTS["marker_count"] * marker_count_score
        + COMPONENT_WEIGHTS["marker_rarity"] * rarity_score
        + COMPONENT_WEIGHTS["consistency"] * consistency_score
        + COMPONENT_WEIGHTS["llm_confidence"] * llm_score
    )

    # Hard contradiction veto
    if consistency_score == 0.0:
        composite = 0.0

    return {
        "composite_score": round(composite, 4),
        "marker_count_score": round(marker_count_score, 4),
        "rarity_score": round(rarity_score, 4),
        "consistency_score": round(consistency_score, 4),
        "llm_confidence_score": round(llm_score, 4),
        "cross_category_count": cross_categories,
        "total_matching_markers": len(matching_markers),
        "total_contradictions": len(contradictions),
        "hard_contradictions": sum(1 for c in contradictions if c.get("severity") == "hard"),
    }


def assign_confidence_label(score: float) -> str:
    """Assign a human-readable confidence label based on composite score."""
    if score >= 0.9:
        return "very_high"
    elif score >= 0.8:
        return "high"
    elif score >= 0.7:
        return "medium"
    elif score >= 0.5:
        return "low"
    else:
        return "unlikely"


def build_match_graph(ranked_matches: list[dict]) -> dict:
    """Build a graph structure from ranked matches."""
    nodes = set()
    edges = []

    for match in ranked_matches:
        a = match.get("profile_a", match.get("query_username", ""))
        b = match.get("profile_b", match.get("candidate_username", ""))
        nodes.add(a)
        nodes.add(b)
        edges.append({
            "source": a,
            "target": b,
            "weight": match["ranking"]["composite_score"],
            "confidence": match["confidence"],
        })

    # Find connected components (simple BFS)
    adjacency = defaultdict(set)
    for edge in edges:
        adjacency[edge["source"]].add(edge["target"])
        adjacency[edge["target"]].add(edge["source"])

    visited = set()
    components = []

    for node in nodes:
        if node in visited:
            continue
        component = []
        queue = [node]
        while queue:
            current = queue.pop(0)
            if current in visited:
                continue
            visited.add(current)
            component.append(current)
            for neighbor in adjacency[current]:
                if neighbor not in visited:
                    queue.append(neighbor)
        components.append(sorted(component))

    return {
        "nodes": sorted(nodes),
        "edges": edges,
        "components": components,
        "stats": {
            "total_nodes": len(nodes),
            "total_edges": len(edges),
            "total_components": len(components),
            "largest_component_size": max(len(c) for c in components) if components else 0,
        },
    }


def main():
    parser = argparse.ArgumentParser(description="Rank verified profile matches using multi-marker scoring")
    parser.add_argument("--verified", required=True, help="Path to verified pairs (JSONL)")
    parser.add_argument("--output", required=True, help="Output path for ranked matches (JSONL)")
    parser.add_argument("--graph-output", default=None, help="Output path for match graph (JSON)")
    parser.add_argument("--min-markers", type=int, default=3, help="Minimum cross-category markers for inclusion")
    parser.add_argument("--min-confidence", type=float, default=0.7, help="Minimum composite score for inclusion")
    parser.add_argument("--include-all", action="store_true", help="Include all pairs (ignore min thresholds)")
    args = parser.parse_args()

    # Load verified pairs
    pairs = load_jsonl(Path(args.verified))
    print(f"Loaded {len(pairs)} verified pairs")

    if not pairs:
        print("No pairs to rank", file=sys.stderr)
        sys.exit(0)

    # Score each pair
    ranked = []
    for pair in pairs:
        scores = compute_composite_score(pair)
        confidence = assign_confidence_label(scores["composite_score"])

        result = {
            **pair,
            "ranking": scores,
            "confidence": confidence,
        }
        ranked.append(result)

    # Sort by composite score (descending)
    ranked.sort(key=lambda x: x["ranking"]["composite_score"], reverse=True)

    # Filter by thresholds
    if not args.include_all:
        before = len(ranked)
        ranked = [
            r for r in ranked
            if r["ranking"]["cross_category_count"] >= args.min_markers
            and r["ranking"]["composite_score"] >= args.min_confidence
        ]
        filtered_out = before - len(ranked)
        print(f"Filtered out {filtered_out} pairs below thresholds")

    # Write output
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w") as f:
        for r in ranked:
            f.write(json.dumps(r) + "\n")

    print(f"Wrote {len(ranked)} ranked matches to {args.output}")

    # Build and write match graph
    if args.graph_output and ranked:
        graph = build_match_graph(ranked)
        with open(args.graph_output, "w") as f:
            json.dump(graph, f, indent=2)
        print(f"Wrote match graph to {args.graph_output}")
        print(f"  Components: {graph['stats']['total_components']}")
        print(f"  Largest cluster: {graph['stats']['largest_component_size']} profiles")

    # Summary statistics
    if ranked:
        scores = [r["ranking"]["composite_score"] for r in ranked]
        categories = [r["ranking"]["cross_category_count"] for r in ranked]
        confidence_dist = defaultdict(int)
        for r in ranked:
            confidence_dist[r["confidence"]] += 1

        print(f"\nRanking Summary:")
        print(f"  Total matches: {len(ranked)}")
        print(f"  Score range: {min(scores):.4f} - {max(scores):.4f}")
        print(f"  Mean score: {sum(scores)/len(scores):.4f}")
        print(f"  Category convergence range: {min(categories)} - {max(categories)}")
        print(f"  Confidence distribution:")
        for level in ["very_high", "high", "medium", "low", "unlikely"]:
            if confidence_dist[level]:
                print(f"    {level}: {confidence_dist[level]}")


if __name__ == "__main__":
    main()
