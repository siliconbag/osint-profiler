#!/usr/bin/env python3
"""
calibrate.py — Swiss Tournament Elo calibration for verified match pairs.

Part of the OSINT Profiler ESRC pipeline (optional Step 3.5).
Takes verified pairs from Step 3 and calibrates their probabilities using
Elo-based pairwise ranking. This normalizes inconsistent LLM confidence
scores and improves ranking quality for large datasets (10+ pairs).

Based on the Swiss Tournament calibration from the ESRC framework
(Lermen et al., 2026, arXiv:2602.16800).

Usage:
    python calibrate.py --verified verified_pairs.jsonl --output calibrated_pairs.jsonl
    python calibrate.py --verified pairs.jsonl --output cal.jsonl --rounds 15 --k-factor 24 --blend 0.5
"""

import argparse
import json
import math
import sys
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


def pair_key(pair: dict) -> str:
    """Generate a stable key for a pair."""
    a = pair.get("profile_a", "")
    b = pair.get("profile_b", "")
    return f"{a}::{b}"


class SwissTournamentCalibrator:
    """
    Elo-based pairwise ranking calibrator.

    Runs a Swiss-style tournament where pairs compete based on their
    LLM-assigned probabilities. After multiple rounds, the Elo ratings
    are converted to calibrated probabilities via sigmoid and blended
    with the original scores.
    """

    def __init__(self, rounds: int = 15, k_factor: float = 24.0, blend: float = 0.5):
        """
        Args:
            rounds: Number of tournament rounds (default: 15)
            k_factor: Elo K-factor controlling rating volatility (default: 24.0)
            blend: Weight for original probability in final blend (default: 0.5)
                   Final = blend * original + (1-blend) * sigmoid(elo)
        """
        self.rounds = rounds
        self.k_factor = k_factor
        self.blend = blend

    def calibrate(self, pairs: list[dict]) -> list[dict]:
        """
        Calibrate probabilities for all pairs using Swiss Tournament.

        Args:
            pairs: List of verified pair dicts with 'probability' field

        Returns:
            Same list with added 'calibrated_probability' field
        """
        # Filter to pairs that are actual candidates (non-zero probability with markers)
        active = []
        active_keys = set()
        for p in pairs:
            prob = p.get("probability", 0.0)
            markers = p.get("matching_markers", [])
            if prob > 0.0 and markers:
                active.append(p)
                active_keys.add(pair_key(p))

        # Edge case: 0 or 1 active pairs — nothing to calibrate
        if len(active) <= 1:
            for pair in pairs:
                pair["calibrated_probability"] = pair.get("probability", 0.0)
            return pairs

        # Initialize Elo ratings
        ratings = {pair_key(p): 1500.0 for p in active}

        # Run tournament rounds
        for _ in range(self.rounds):
            # Sort by current rating (Swiss pairing: adjacent players compete)
            ordered = sorted(active, key=lambda p: ratings[pair_key(p)], reverse=True)

            # Pair adjacent entries
            for i in range(0, len(ordered) - 1, 2):
                left = ordered[i]
                right = ordered[i + 1]
                winner, loser = self._judge(left, right)
                self._elo_update(ratings, pair_key(winner), pair_key(loser))

        # Convert Elo ratings to calibrated probabilities
        for pair in pairs:
            key = pair_key(pair)
            if key in active_keys:
                elo_score = self._sigmoid(ratings[key] - 1500.0)
                original = pair.get("probability", 0.0)
                pair["calibrated_probability"] = round(
                    self.blend * original + (1.0 - self.blend) * elo_score, 6
                )
            else:
                # Non-active pairs (probability=0 or no markers) stay at their original
                pair["calibrated_probability"] = pair.get("probability", 0.0)

        return pairs

    def _judge(self, left: dict, right: dict) -> tuple[dict, dict]:
        """
        Determine winner between two pairs.

        Primary: higher probability wins.
        Tie-break: more matching markers wins.
        Second tie-break: lexicographic pair key.
        """
        prob_l = left.get("probability", 0.0)
        prob_r = right.get("probability", 0.0)

        if prob_l != prob_r:
            return (left, right) if prob_l > prob_r else (right, left)

        # Tie-break by marker count
        markers_l = len(left.get("matching_markers", []))
        markers_r = len(right.get("matching_markers", []))

        if markers_l != markers_r:
            return (left, right) if markers_l > markers_r else (right, left)

        # Second tie-break: lexicographic
        if pair_key(left) <= pair_key(right):
            return left, right
        return right, left

    def _elo_update(self, ratings: dict, winner_key: str, loser_key: str):
        """Apply standard Elo update formula."""
        ra = ratings[winner_key]
        rb = ratings[loser_key]

        # Expected scores
        expected_a = 1.0 / (1.0 + 10.0 ** ((rb - ra) / 400.0))
        expected_b = 1.0 - expected_a

        # Update ratings (winner gets actual=1.0, loser gets actual=0.0)
        ratings[winner_key] = ra + self.k_factor * (1.0 - expected_a)
        ratings[loser_key] = rb + self.k_factor * (0.0 - expected_b)

    @staticmethod
    def _sigmoid(x: float, scale: float = 400.0) -> float:
        """Sigmoid function for converting Elo delta to probability."""
        return 1.0 / (1.0 + math.exp(-x / scale))


def main():
    parser = argparse.ArgumentParser(
        description="Calibrate match pair probabilities using Swiss Tournament Elo ranking"
    )
    parser.add_argument("--verified", required=True, help="Path to verified pairs (JSONL)")
    parser.add_argument("--output", required=True, help="Output path for calibrated pairs (JSONL)")
    parser.add_argument("--rounds", type=int, default=15, help="Tournament rounds (default: 15)")
    parser.add_argument("--k-factor", type=float, default=24.0, help="Elo K-factor (default: 24.0)")
    parser.add_argument("--blend", type=float, default=0.5, help="Original probability weight in final blend (default: 0.5)")
    args = parser.parse_args()

    # Load verified pairs
    pairs = load_jsonl(Path(args.verified))
    print(f"Loaded {len(pairs)} verified pairs")

    if not pairs:
        print("No pairs to calibrate", file=sys.stderr)
        sys.exit(0)

    # Count active pairs (non-zero probability with markers)
    active_count = sum(
        1 for p in pairs
        if p.get("probability", 0.0) > 0.0 and p.get("matching_markers", [])
    )
    print(f"Active pairs for calibration: {active_count}")

    if active_count <= 1:
        print("Note: <= 1 active pair — calibration has no effect, copying probabilities")

    # Run calibration
    calibrator = SwissTournamentCalibrator(
        rounds=args.rounds,
        k_factor=args.k_factor,
        blend=args.blend,
    )
    calibrated = calibrator.calibrate(pairs)

    # Write output
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        for pair in calibrated:
            f.write(json.dumps(pair, ensure_ascii=False) + "\n")

    print(f"Wrote {len(calibrated)} calibrated pairs to {args.output}")

    # Summary
    if calibrated:
        originals = [p.get("probability", 0.0) for p in calibrated]
        calibrateds = [p.get("calibrated_probability", 0.0) for p in calibrated]

        print(f"\nCalibration Summary:")
        print(f"  Original probabilities:   min={min(originals):.4f}  max={max(originals):.4f}  mean={sum(originals)/len(originals):.4f}")
        print(f"  Calibrated probabilities: min={min(calibrateds):.4f}  max={max(calibrateds):.4f}  mean={sum(calibrateds)/len(calibrateds):.4f}")

        # Show per-pair changes
        print(f"\n  Per-pair changes:")
        for pair in calibrated:
            a = pair.get("profile_a", "?")
            b = pair.get("profile_b", "?")
            orig = pair.get("probability", 0.0)
            cal = pair.get("calibrated_probability", 0.0)
            delta = cal - orig
            print(f"    {a} <-> {b}: {orig:.4f} -> {cal:.4f} ({'+' if delta >= 0 else ''}{delta:.4f})")


if __name__ == "__main__":
    main()
