#!/usr/bin/env python3
"""
run_test.py — End-to-end test for the OSINT Profiler pipeline.

Simulates what Claude Code does: preprocess → extract (mock) → embed → reason (mock) → rank.

Tests with a synthetic dataset containing 4 known cross-platform matches:
  rustacean_berlin  <-> krust_dev        (Rust, Berlin, corgi, EuroRust, Ohio)
  data_maria        <-> ml_masha_msk     (DS, Moscow, Yandex, RecSys, MLOps)
  tokyo_frontender  <-> shibuya_coder    (Frontend, Tokyo, React 19, Three.js, team of 8)
  alpine_hiker_42   <-> bergsteiger_muc  (MechEng, Munich, TMB, daughter via ferrata)
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL_DIR = Path(__file__).parent.parent
SCRIPT_DIR = SKILL_DIR / "scripts"
TEST_DIR = Path(__file__).parent
DATASET = TEST_DIR / "test_dataset.jsonl"

GROUND_TRUTH = {
    frozenset({"rustacean_berlin", "krust_dev"}),
    frozenset({"data_maria", "ml_masha_msk"}),
    frozenset({"tokyo_frontender", "shibuya_coder"}),
    frozenset({"alpine_hiker_42", "bergsteiger_muc"}),
}


def banner(text: str):
    print(f"\n{'='*60}\n  {text}\n{'='*60}\n")


def run_script(script: str, args: list[str]) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(SCRIPT_DIR / script)] + args
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"  STDERR: {result.stderr}")
    return result


def test_step0_preprocess(output_dir: Path) -> bool:
    """STEP 0: preprocess.py"""
    banner("STEP 0: Preprocess")

    result = run_script("preprocess.py", [
        "--dataset", str(DATASET),
        "--output", str(output_dir),
    ])
    print(result.stdout)

    preprocessed = output_dir / "preprocessed_users.jsonl"
    assert preprocessed.exists(), "preprocessed_users.jsonl not created"

    with open(preprocessed) as f:
        users = [json.loads(l) for l in f if l.strip()]

    print(f"  Result: {len(users)} users preprocessed")
    assert len(users) >= 8, f"Expected >= 8 users with posts, got {len(users)}"
    print("  PASSED")
    return True


def test_step1_extract_mock(output_dir: Path) -> bool:
    """STEP 1: Mock what Claude Code would do — extract signals and write profiles."""
    banner("STEP 1: Extract Signals (mock — simulates Claude Code)")

    # In real usage, Claude reads each user's posts and extracts signals.
    # Here we simulate that output.
    profiles = {
        "rustacean_berlin": {
            "profile_summary": "Systems programmer specializing in Rust for 3 years, working at a fintech startup in Berlin, Germany. Senior-level engineer processing millions of financial transactions daily. Originally from Ohio in the US Midwest. Attended EuroRust 2025 conference in Paris. Interested in async runtime design and embedded systems. Commutes using Berlin's excellent mass transit. Has a pet corgi named Pretzel who chews USB cables.",
            "signals": {"profession": [{"type": "job_title", "value": "systems programmer", "confidence": "high"}], "location": [{"type": "city", "value": "Berlin", "confidence": "high"}]},
        },
        "krust_dev": {
            "profile_summary": "Senior systems engineer at a payments company in Germany, based in Berlin. Extensively uses Rust for transaction processing handling millions of daily transactions. Originally from the US Midwest. Attended EuroRust conference, particularly enjoyed talks on io_uring integration. Commutes daily via U-Bahn. Has a corgi who destroys mechanical keyboards.",
            "signals": {"profession": [{"type": "job_title", "value": "senior systems engineer", "confidence": "high"}], "location": [{"type": "city", "value": "Berlin", "confidence": "high"}]},
        },
        "data_maria": {
            "profile_summary": "Data scientist with 2 years experience at Yandex. Based in Moscow, Russia. Specializes in recommendation systems and MLOps. Completed MLOps certification on Coursera. Presented at Yandex ML conference about recommendation systems. Works on feature stores for ML pipelines. Has a cat named Bayes. Speaks Russian natively.",
            "signals": {"profession": [{"type": "job_title", "value": "data scientist", "confidence": "high"}], "location": [{"type": "city", "value": "Moscow", "confidence": "high"}]},
        },
        "ml_masha_msk": {
            "profile_summary": "Data scientist for 2 years at a large Russian technology company. Works on recommendation engine serving 50 million users. Presented at a Moscow ML conference about RecSys and cold start problems. Strong advocate of MLOps certifications, particularly Coursera MLOps specialization. Expertise in feature stores and ML deployment.",
            "signals": {"profession": [{"type": "job_title", "value": "data scientist", "confidence": "high"}], "location": [{"type": "city", "value": "Moscow", "confidence": "high"}]},
        },
        "tokyo_frontender": {
            "profile_summary": "Frontend developer with 5 years of experience, working in Shibuya, Tokyo on an e-commerce platform. Leading a team of 8 engineers. Expert in React 19 server components, CSS Grid, and Three.js. Built a Three.js visualization of Tokyo's train network with 200+ stations. Passionate about web performance.",
            "signals": {"profession": [{"type": "job_title", "value": "frontend developer", "confidence": "high"}], "location": [{"type": "city", "value": "Tokyo", "confidence": "high"}]},
        },
        "shibuya_coder": {
            "profile_summary": "Frontend lead at an e-commerce startup in Tokyo, near Shibuya crossing. Team of 8 engineers. 5 years of frontend experience, from jQuery through Angular to React 19. Created a 3D map of Tokyo Metro using Three.js, featuring the Yamanote Line. Passionate about web performance optimization.",
            "signals": {"profession": [{"type": "job_title", "value": "frontend lead", "confidence": "high"}], "location": [{"type": "city", "value": "Tokyo", "confidence": "high"}]},
        },
        "alpine_hiker_42": {
            "profile_summary": "Mechanical engineer working in automotive in Munich, Germany. Completed the Tour du Mont Blanc 170km in 11 days. Lives near the Alps and hikes every weekend. Has a 7-year-old daughter learning to climb who completed her first via ferrata.",
            "signals": {"profession": [{"type": "job_title", "value": "mechanical engineer", "confidence": "high"}], "location": [{"type": "city", "value": "Munich", "confidence": "high"}]},
        },
        "bergsteiger_muc": {
            "profile_summary": "Automotive engineer based in Munich working on brake-by-wire systems. Completed the Tour du Mont Blanc in August, 11 days on the trail. Swiss section between Champex and La Fouly was the highlight. Has a 7-year-old daughter who recently completed her first via ferrata.",
            "signals": {"profession": [{"type": "job_title", "value": "automotive engineer", "confidence": "high"}], "location": [{"type": "city", "value": "Munich", "confidence": "high"}]},
        },
        "random_lurker": {
            "profile_summary": "Unknown user with minimal activity. Only posts very short reactions.",
            "signals": {},
        },
        "crypto_chad_99": {
            "profile_summary": "Cryptocurrency enthusiast posting about Bitcoin price predictions and memecoin investments. Uses internet slang and meme culture references.",
            "signals": {},
        },
        "quiet_reader": {
            "profile_summary": "Occasional commenter who reads articles but rarely shares personal information.",
            "signals": {},
        },
    }

    profiles_path = output_dir / "profiles.jsonl"
    with open(profiles_path, "w") as f:
        for username, data in profiles.items():
            record = {"username": username, "signal_count": len(data.get("signals", {})), **data}
            f.write(json.dumps(record) + "\n")

    print(f"  Wrote {len(profiles)} mock profiles to {profiles_path}")
    print("  PASSED (mock extraction — in real usage Claude Code does this)")
    return True


def test_step2_embed_search(output_dir: Path) -> bool:
    """STEP 2: embed_search.py"""
    banner("STEP 2: Embedding Search (FAISS)")

    result = run_script("embed_search.py", [
        "--profiles", str(output_dir / "profiles.jsonl"),
        "--output", str(output_dir / "similarities.jsonl"),
        "--top-k", "5",
        "--threshold", "0.2",
    ])

    if result.returncode != 0:
        if "faiss" in result.stderr.lower() or "sentence_transformers" in result.stderr.lower():
            print("  SKIP: missing dependency (faiss-cpu or sentence-transformers)")
            return False
        raise RuntimeError(f"embed_search.py failed:\n{result.stderr}")

    print(result.stdout)

    with open(output_dir / "similarities.jsonl") as f:
        pairs = [json.loads(l) for l in f if l.strip()]

    # Check ground truth recall
    found = set()
    for pair in pairs:
        match = frozenset({pair["query_username"], pair["candidate_username"]})
        if match in GROUND_TRUTH:
            found.add(match)

    print(f"  Ground truth in top-5 search results: {len(found)}/{len(GROUND_TRUTH)}")
    for gt in GROUND_TRUTH:
        a, b = sorted(gt)
        status = "FOUND" if gt in found else "MISSED"
        # Find the score
        score = next((p["similarity_score"] for p in pairs
                      if frozenset({p["query_username"], p["candidate_username"]}) == gt), None)
        score_str = f" (score: {score:.4f})" if score else ""
        print(f"    [{status}] {a} <-> {b}{score_str}")

    assert len(found) == len(GROUND_TRUTH), f"Expected all 4 ground truth pairs, found {len(found)}"
    print("  PASSED")
    return True


def test_step3_reason_mock(output_dir: Path) -> bool:
    """STEP 3: Mock what Claude Code would do — reason about candidate pairs."""
    banner("STEP 3: Reason About Matches (mock — simulates Claude Code)")

    verified = [
        {
            "profile_a": "rustacean_berlin", "profile_b": "krust_dev",
            "matching_markers": [
                {"category": "profession", "signal": "Rust systems engineer at fintech/payments", "strength": "strong", "rarity": "high"},
                {"category": "location", "signal": "Berlin, Germany", "strength": "strong", "rarity": "high"},
                {"category": "location", "signal": "Originally US Midwest/Ohio", "strength": "strong", "rarity": "very_high"},
                {"category": "incidental", "signal": "EuroRust 2025 attendee", "strength": "strong", "rarity": "very_high"},
                {"category": "incidental", "signal": "Has a corgi that destroys peripherals", "strength": "strong", "rarity": "very_high"},
            ],
            "contradictions": [], "probability": 0.95,
        },
        {
            "profile_a": "data_maria", "profile_b": "ml_masha_msk",
            "matching_markers": [
                {"category": "profession", "signal": "Data scientist 2yr at major Russian tech", "strength": "strong", "rarity": "high"},
                {"category": "location", "signal": "Moscow", "strength": "strong", "rarity": "high"},
                {"category": "interests", "signal": "RecSys + MLOps Coursera", "strength": "strong", "rarity": "very_high"},
                {"category": "incidental", "signal": "Presented at Moscow ML conference", "strength": "strong", "rarity": "very_high"},
            ],
            "contradictions": [], "probability": 0.92,
        },
        {
            "profile_a": "tokyo_frontender", "profile_b": "shibuya_coder",
            "matching_markers": [
                {"category": "profession", "signal": "Frontend 5yr, React 19, team of 8, e-commerce", "strength": "strong", "rarity": "very_high"},
                {"category": "location", "signal": "Shibuya, Tokyo", "strength": "strong", "rarity": "high"},
                {"category": "interests", "signal": "Three.js Tokyo train visualization", "strength": "strong", "rarity": "very_high"},
            ],
            "contradictions": [], "probability": 0.94,
        },
        {
            "profile_a": "alpine_hiker_42", "profile_b": "bergsteiger_muc",
            "matching_markers": [
                {"category": "profession", "signal": "Automotive/mechanical engineer Munich", "strength": "strong", "rarity": "high"},
                {"category": "location", "signal": "Munich, near Alps", "strength": "strong", "rarity": "high"},
                {"category": "incidental", "signal": "TMB 11 days, Swiss section Champex-La Fouly", "strength": "strong", "rarity": "very_high"},
                {"category": "demographics", "signal": "7yo daughter, first via ferrata", "strength": "strong", "rarity": "very_high"},
                {"category": "interests", "signal": "Weekend Alpine hiking", "strength": "moderate", "rarity": "medium"},
            ],
            "contradictions": [], "probability": 0.96,
        },
        # False positive — should be filtered
        {
            "profile_a": "rustacean_berlin", "profile_b": "tokyo_frontender",
            "matching_markers": [
                {"category": "profession", "signal": "Both software engineers", "strength": "weak", "rarity": "low"},
            ],
            "contradictions": [
                {"category": "location", "signal_a": "Berlin", "signal_b": "Tokyo", "severity": "hard"},
            ],
            "probability": 0.05,
        },
    ]

    verified_path = output_dir / "verified_pairs.jsonl"
    with open(verified_path, "w") as f:
        for v in verified:
            f.write(json.dumps(v) + "\n")

    print(f"  Wrote {len(verified)} mock verified pairs (4 real + 1 false positive)")
    print("  PASSED (mock reasoning — in real usage Claude Code does this)")
    return True


def test_step4_rank(output_dir: Path) -> bool:
    """STEP 4: rank_profiles.py"""
    banner("STEP 4: Rank Matches")

    result = run_script("rank_profiles.py", [
        "--verified", str(output_dir / "verified_pairs.jsonl"),
        "--output", str(output_dir / "ranked_matches.jsonl"),
        "--graph-output", str(output_dir / "match_graph.json"),
        "--min-markers", "2",
        "--min-confidence", "0.5",
    ])

    if result.returncode != 0:
        raise RuntimeError(f"rank_profiles.py failed:\n{result.stderr}")

    print(result.stdout)

    with open(output_dir / "ranked_matches.jsonl") as f:
        ranked = [json.loads(l) for l in f if l.strip()]

    with open(output_dir / "match_graph.json") as f:
        graph = json.load(f)

    # Verify results
    found = set()
    for r in ranked:
        pair = frozenset({r["profile_a"], r["profile_b"]})
        if pair in GROUND_TRUTH:
            found.add(pair)

    false_positives = [r for r in ranked if frozenset({r["profile_a"], r["profile_b"]}) not in GROUND_TRUTH]

    print(f"  Ground truth in ranked output: {len(found)}/{len(GROUND_TRUTH)}")
    print(f"  False positives: {len(false_positives)}")
    print(f"  Graph clusters: {graph['stats']['total_components']}")

    assert len(found) == len(GROUND_TRUTH), f"Missing ground truth matches"
    assert len(false_positives) == 0, f"False positive not filtered: {false_positives}"
    print("  PASSED")
    return True


def test_step3_5_calibrate(output_dir: Path) -> bool:
    """STEP 3.5: calibrate.py"""
    banner("STEP 3.5: Calibrate Scores (Swiss Tournament)")

    result = run_script("calibrate.py", [
        "--verified", str(output_dir / "verified_pairs.jsonl"),
        "--output", str(output_dir / "calibrated_pairs.jsonl"),
        "--rounds", "15",
        "--k-factor", "24.0",
        "--blend", "0.5",
    ])

    if result.returncode != 0:
        raise RuntimeError(f"calibrate.py failed:\n{result.stderr}")

    print(result.stdout)

    with open(output_dir / "calibrated_pairs.jsonl") as f:
        calibrated = [json.loads(l) for l in f if l.strip()]

    # Verify all pairs have calibrated_probability
    for pair in calibrated:
        assert "calibrated_probability" in pair, f"Missing calibrated_probability in pair {pair.get('profile_a')}<->{pair.get('profile_b')}"
        cp = pair["calibrated_probability"]
        assert 0.0 <= cp <= 1.0, f"calibrated_probability {cp} out of [0,1] range"

    # Verify ordering: ground truth pairs should still score higher than false positive
    gt_scores = []
    fp_scores = []
    for pair in calibrated:
        pk = frozenset({pair["profile_a"], pair["profile_b"]})
        cp = pair["calibrated_probability"]
        if pk in GROUND_TRUTH:
            gt_scores.append(cp)
        else:
            fp_scores.append(cp)

    if gt_scores and fp_scores:
        assert min(gt_scores) > max(fp_scores), \
            f"Ground truth min ({min(gt_scores):.4f}) should exceed false positive max ({max(fp_scores):.4f})"

    print(f"  All {len(calibrated)} pairs have valid calibrated_probability")
    print(f"  Ordering preserved: GT min={min(gt_scores):.4f} > FP max={max(fp_scores):.4f}")
    print("  PASSED")
    return True


def test_evaluation(output_dir: Path) -> bool:
    """EVALUATION: evaluate.py"""
    banner("EVALUATION: Evaluate Against Ground Truth")

    gt_path = TEST_DIR / "test_ground_truth.jsonl"
    assert gt_path.exists(), f"Ground truth fixture not found: {gt_path}"

    result = run_script("evaluate.py", [
        "--ranked", str(output_dir / "ranked_matches.jsonl"),
        "--ground-truth", str(gt_path),
        "--profiles", str(output_dir / "profiles.jsonl"),
        "--target-precision", "0.9",
        "--output", str(output_dir / "evaluation.json"),
    ])

    if result.returncode != 0:
        raise RuntimeError(f"evaluate.py failed:\n{result.stderr}")

    print(result.stdout)

    with open(output_dir / "evaluation.json") as f:
        evaluation = json.load(f)

    summary = evaluation["summary"]
    best = summary.get("best_at_target_precision")

    assert best is not None, "No threshold achieves target precision 0.9"
    assert best["precision"] >= 0.9, f"Precision {best['precision']} < 0.9"
    assert best["recall"] == 1.0, f"Recall {best['recall']} != 1.0 (missed ground truth pairs)"
    assert best["fp"] == 0, f"False positives: {best['fp']} (expected 0)"

    print(f"  Precision: {best['precision']:.4f}")
    print(f"  Recall:    {best['recall']:.4f}")
    print(f"  Threshold: {best['threshold']:.4f}")
    print("  PASSED")
    return True


def main():
    banner("OSINT Profiler — End-to-End Test")
    print("  This simulates what Claude Code does when running the skill.")
    print("  Steps 1 and 3 are mocked (Claude does them natively).")
    print("  Steps 0, 2, and 4 run the actual Python scripts.")
    print("  Steps 3.5 (calibrate) and evaluation are also tested.")

    with tempfile.TemporaryDirectory(prefix="osint_test_") as tmpdir:
        output_dir = Path(tmpdir)

        results = {}
        for name, test_fn in [
            ("STEP 0: Preprocess", lambda: test_step0_preprocess(output_dir)),
            ("STEP 1: Extract (mock)", lambda: test_step1_extract_mock(output_dir)),
            ("STEP 2: Embed + Search", lambda: test_step2_embed_search(output_dir)),
            ("STEP 3: Reason (mock)", lambda: test_step3_reason_mock(output_dir)),
            ("STEP 3.5: Calibrate", lambda: test_step3_5_calibrate(output_dir)),
            ("STEP 4: Rank", lambda: test_step4_rank(output_dir)),
            ("EVALUATION", lambda: test_evaluation(output_dir)),
        ]:
            try:
                results[name] = test_fn()
            except Exception as e:
                results[name] = False
                print(f"  FAILED: {e}")

    banner("RESULTS")
    all_passed = True
    for name, passed in results.items():
        status = "PASS" if passed else ("SKIP" if passed is False else "FAIL")
        if not passed:
            all_passed = False
        print(f"  [{status}] {name}")

    print()
    if all_passed:
        print("  ALL TESTS PASSED")
    else:
        print("  SOME TESTS FAILED OR SKIPPED")
        sys.exit(1)


if __name__ == "__main__":
    main()
