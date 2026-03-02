#!/usr/bin/env python3
"""
evaluate.py — Evaluation metrics for the OSINT Profiler pipeline.

Computes precision, recall, TPR, FMR, FPIR across a threshold sweep
when ground truth is available. Finds the optimal operating point
for a target precision level.

Based on the metrics module from the ESRC framework
(Lermen et al., 2026, arXiv:2602.16800).

Usage:
    python evaluate.py --ranked ranked_matches.jsonl --ground-truth ground_truth.jsonl --profiles profiles.jsonl
    python evaluate.py --ranked ranked.jsonl --ground-truth gt.jsonl --profiles profiles.jsonl --target-precision 0.9 --output evaluation.json
"""

import argparse
import json
import sys
from dataclasses import dataclass, asdict
from pathlib import Path


def load_jsonl(path: Path) -> list[dict]:
    """Load records from a JSONL file."""
    records = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


@dataclass(frozen=True)
class EvalPoint:
    """A single evaluation point at a given threshold."""
    threshold: float
    precision: float
    recall: float
    tpr: float       # True Positive Rate = TP / (TP + FN)
    fmr: float       # False Match Rate = FP / (FP + TN)
    fpir: float      # False Positive Identification Rate = FP / total_possible_non_match_pairs
    tp: int
    fp: int
    fn: int
    accepted: int    # Number of pairs above threshold


def make_pair_key(a: str, b: str) -> frozenset:
    """Create an order-independent pair key."""
    return frozenset({a, b})


def load_ground_truth(path: Path) -> set[frozenset]:
    """Load ground truth pairs from JSONL."""
    records = load_jsonl(path)
    gt = set()
    for r in records:
        a = r.get("profile_a", r.get("username_a", ""))
        b = r.get("profile_b", r.get("username_b", ""))
        if a and b:
            gt.add(make_pair_key(a, b))
    return gt


def evaluate_at_threshold(
    scored_pairs: list[tuple[frozenset, float]],
    ground_truth: set[frozenset],
    threshold: float,
    total_non_match_pairs: int,
) -> EvalPoint:
    """Evaluate metrics at a single threshold."""
    tp = 0
    fp = 0
    accepted = 0

    for pair_key, score in scored_pairs:
        if score >= threshold:
            accepted += 1
            if pair_key in ground_truth:
                tp += 1
            else:
                fp += 1

    fn = len(ground_truth) - tp
    total_positive = len(ground_truth)

    precision = tp / accepted if accepted > 0 else 1.0
    recall = tp / total_positive if total_positive > 0 else 0.0
    tpr = recall  # TPR = recall = TP / (TP + FN)
    fmr = fp / (fp + (total_non_match_pairs - fp)) if total_non_match_pairs > 0 else 0.0
    fpir = fp / total_non_match_pairs if total_non_match_pairs > 0 else 0.0

    return EvalPoint(
        threshold=round(threshold, 6),
        precision=round(precision, 6),
        recall=round(recall, 6),
        tpr=round(tpr, 6),
        fmr=round(fmr, 6),
        fpir=round(fpir, 6),
        tp=tp,
        fp=fp,
        fn=fn,
        accepted=accepted,
    )


def evaluate_curve(
    scored_pairs: list[tuple[frozenset, float]],
    ground_truth: set[frozenset],
    total_non_match_pairs: int,
    sweep_steps: int = 100,
) -> list[EvalPoint]:
    """
    Compute evaluation curve across threshold sweep.

    Sweeps from 0.0 to 1.0 in sweep_steps increments,
    plus all unique score values for precise breakpoints.
    """
    # Collect thresholds: regular sweep + unique scores
    thresholds = set()
    for step in range(sweep_steps + 1):
        thresholds.add(round(step / sweep_steps, 6))
    for _, score in scored_pairs:
        thresholds.add(round(score, 6))
        # Add just-below to capture boundary behavior
        thresholds.add(round(score - 0.0001, 6))

    thresholds = sorted(thresholds)

    curve = []
    for t in thresholds:
        point = evaluate_at_threshold(scored_pairs, ground_truth, t, total_non_match_pairs)
        curve.append(point)

    return curve


def best_recall_at_precision(
    points: list[EvalPoint],
    min_precision: float,
) -> EvalPoint | None:
    """
    Find the evaluation point with maximum recall at or above min_precision.

    Returns None if no threshold achieves the target precision.
    """
    candidates = [p for p in points if p.precision >= min_precision and p.accepted > 0]
    if not candidates:
        return None
    return max(candidates, key=lambda p: (p.recall, -p.threshold))


def main():
    parser = argparse.ArgumentParser(
        description="Evaluate OSINT Profiler results against ground truth"
    )
    parser.add_argument("--ranked", required=True, help="Path to ranked matches (JSONL)")
    parser.add_argument("--ground-truth", required=True, help="Path to ground truth pairs (JSONL)")
    parser.add_argument("--profiles", default=None, help="Path to profiles (JSONL) for total pair count")
    parser.add_argument("--target-precision", type=float, default=0.9, help="Target minimum precision (default: 0.9)")
    parser.add_argument("--output", default=None, help="Output path for evaluation results (JSON)")
    parser.add_argument("--sweep-steps", type=int, default=100, help="Number of threshold sweep steps (default: 100)")
    args = parser.parse_args()

    # Load ranked matches
    ranked = load_jsonl(Path(args.ranked))
    print(f"Loaded {len(ranked)} ranked matches")

    # Load ground truth
    ground_truth = load_ground_truth(Path(args.ground_truth))
    print(f"Loaded {len(ground_truth)} ground truth pairs")

    if not ground_truth:
        print("ERROR: No ground truth pairs found", file=sys.stderr)
        sys.exit(1)

    # Count total profiles for FPIR denominator
    if args.profiles:
        profiles = load_jsonl(Path(args.profiles))
        total_profiles = len(profiles)
    else:
        # Infer from ranked matches
        all_usernames = set()
        for r in ranked:
            all_usernames.add(r.get("profile_a", ""))
            all_usernames.add(r.get("profile_b", ""))
        for gt_pair in ground_truth:
            all_usernames.update(gt_pair)
        all_usernames.discard("")
        total_profiles = len(all_usernames)

    total_possible_pairs = total_profiles * (total_profiles - 1) // 2
    total_non_match_pairs = total_possible_pairs - len(ground_truth)

    print(f"Total profiles: {total_profiles}")
    print(f"Total possible pairs: {total_possible_pairs}")
    print(f"Total non-match pairs: {total_non_match_pairs}")

    # Build scored pairs list
    scored_pairs = []
    for r in ranked:
        a = r.get("profile_a", "")
        b = r.get("profile_b", "")
        score = r.get("ranking", {}).get("composite_score", r.get("composite_score", 0.0))
        if a and b:
            scored_pairs.append((make_pair_key(a, b), score))

    # Also add ground truth pairs not in ranked (they were missed = score 0)
    ranked_keys = {pk for pk, _ in scored_pairs}
    for gt_pair in ground_truth:
        if gt_pair not in ranked_keys:
            scored_pairs.append((gt_pair, 0.0))

    # Evaluate
    curve = evaluate_curve(scored_pairs, ground_truth, total_non_match_pairs, args.sweep_steps)

    # Find best operating point
    best = best_recall_at_precision(curve, args.target_precision)

    # Per-pair breakdown
    per_pair = []
    for pk, score in scored_pairs:
        pair_sorted = sorted(pk)
        per_pair.append({
            "pair": pair_sorted,
            "score": score,
            "is_ground_truth": pk in ground_truth,
        })
    per_pair.sort(key=lambda x: x["score"], reverse=True)

    # Build output
    output = {
        "summary": {
            "total_ranked_pairs": len(ranked),
            "ground_truth_pairs": len(ground_truth),
            "total_profiles": total_profiles,
            "total_possible_pairs": total_possible_pairs,
            "target_precision": args.target_precision,
            "best_at_target_precision": asdict(best) if best else None,
        },
        "curve": [asdict(p) for p in curve],
        "per_pair": per_pair,
    }

    # Print summary
    print(f"\n{'='*50}")
    print(f"Evaluation Summary")
    print(f"{'='*50}")
    print(f"  Ranked pairs:       {len(ranked)}")
    print(f"  Ground truth pairs: {len(ground_truth)}")
    print(f"  Total profiles:     {total_profiles}")

    if best:
        print(f"\n  Best at precision >= {args.target_precision}:")
        print(f"    Threshold:  {best.threshold:.4f}")
        print(f"    Precision:  {best.precision:.4f}")
        print(f"    Recall:     {best.recall:.4f}")
        print(f"    TPR:        {best.tpr:.4f}")
        print(f"    FMR:        {best.fmr:.6f}")
        print(f"    FPIR:       {best.fpir:.6f}")
        print(f"    TP={best.tp}  FP={best.fp}  FN={best.fn}  Accepted={best.accepted}")
    else:
        print(f"\n  No threshold achieves target precision >= {args.target_precision}")

    # Show per-pair details
    if per_pair:
        print(f"\n  Per-pair scores:")
        for pp in per_pair:
            gt_mark = "GT" if pp["is_ground_truth"] else "  "
            a, b = pp["pair"]
            print(f"    [{gt_mark}] {a} <-> {b}: {pp['score']:.4f}")

    # Write output
    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(output, f, indent=2, ensure_ascii=False)
        print(f"\n  Wrote evaluation results to {args.output}")


if __name__ == "__main__":
    main()
