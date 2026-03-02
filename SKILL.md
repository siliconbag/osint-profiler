---
name: osint-profiler
description: >
  Analyze datasets of social media posts, comments, bios, and usernames to extract identity signals
  (profession, location, interests, language patterns), compress them into structured profiles,
  find similar candidates via embedding search, and iteratively rank matches using multi-marker
  convergence. Based on the ESRC framework (Extract-Search-Reason-Calibrate). Use when the user
  needs to profile users from text datasets, find cross-platform identity overlaps, or build
  structured dossiers from unstructured social data.
license: MIT
compatibility: >
  Requires Python 3.10+, faiss-cpu, numpy, sentence-transformers.
  Designed for Claude Code with Bash and file access.
allowed-tools: Bash(python:*) Bash(pip:*) Read Write Edit Glob Grep
metadata:
  author: srtnk
  version: "2.0"
  based-on: "arxiv.org/abs/2602.16800 (Lermen et al., 2026)"
---

# OSINT Profiler — ESRC Pipeline

You are the orchestrator. You do the LLM work (extraction, reasoning) directly.
You call Python scripts via Bash only for computational work (embeddings, FAISS, scoring).

## Pipeline

```
YOU read dataset
  → YOU extract signals per user
    → SCRIPT embeds + searches (FAISS)
      → YOU reason about candidate pairs
        → SCRIPT ranks and scores
          → YOU merge profiles, loop if needed
            → OUTPUT results/
```

## Before Starting

Install dependencies if not present:

```bash
pip install faiss-cpu numpy sentence-transformers scikit-learn
```

Locate the skill scripts directory — all scripts are at `scripts/` relative to this SKILL.md.

---

## STEP 0: Preprocess

Run the preprocessing script to normalize any input format into `preprocessed_users.jsonl`:

```bash
python {SKILL_DIR}/scripts/preprocess.py --dataset {USER_DATASET} --output {RESULTS_DIR}
```

This handles JSON/JSONL/CSV/TSV, groups records by user, applies heuristic filters (removes
entries < 20 chars, pure URLs, [deleted] posts), caps at 200 posts per user.

Output: `{RESULTS_DIR}/preprocessed_users.jsonl` — one JSON object per user with fields:
`username`, `platform`, `bio`, `posts: [{text, timestamp}]`

Read the output to see how many users and posts survived filtering. Report to the user.

---

## STEP 1: Extract Signals

For each user in `preprocessed_users.jsonl`, YOU extract identity signals.

Read the user's posts, then produce a JSON object with this structure:

```json
{
  "username": "the_user",
  "platform": "reddit",
  "signals": {
    "profession": [{"type": "job_title", "value": "backend engineer", "evidence": "exact quote", "confidence": "high"}],
    "location": [...],
    "interests": [...],
    "language_patterns": [...],
    "demographics": [...],
    "incidental": [...]
  },
  "profile_summary": "Dense 200-400 word biographical summary...",
  "signal_count": 12,
  "strongest_signals": ["top signal 1", "top signal 2", "top signal 3"]
}
```

### Signal categories to extract:

| Category | What to look for |
|----------|-----------------|
| **profession** | job title, industry, company hints, seniority, technical skills, domain expertise |
| **location** | city, country, timezone (posting hours), local place references, commute hints |
| **interests** | hobbies, recurring topics, media preferences, niche interests, sports teams |
| **language_patterns** | formality, sentence length, slang, emoji usage, languages used, catchphrases, typo patterns |
| **demographics** | age range, education level/field, life stage (student, parent, retiree) |
| **incidental** | specific events attended, dates with personal context, unique experiences, pet names/details, username analysis |

### Extraction rules:
- Every signal needs `evidence` (exact quote from posts) and `confidence` (high/medium/low)
- `high` = explicitly stated ("I'm a software engineer in Berlin")
- `medium` = strongly implied ("debugging our k8s cluster at 3am EST")
- `low` = weakly implied, could be interpreted differently
- Do NOT invent signals. If a user has 2 generic posts, extract what's there, even if sparse.
- Sparse profiles (< 3 signals) are fine — flag `signal_count` accordingly.

### Profile summary:
After extracting signals, write a dense 200-400 word paragraph that captures everything.
Prioritize rare/distinctive details over common ones. This text will be embedded for similarity search.

### Processing strategy:
- **< 20 users**: process each user individually, read their posts, write the profile
- **20-100 users**: batch in groups of 5-10, write results progressively to `profiles.jsonl`
- **100+ users**: batch in groups of 10-20, use parallel Task agents if available

Write all profiles to `{RESULTS_DIR}/profiles.jsonl` (one JSON per line).

---

## STEP 2: Embedding Search

Run the FAISS search script:

```bash
python {SKILL_DIR}/scripts/embed_search.py \
  --profiles {RESULTS_DIR}/profiles.jsonl \
  --output {RESULTS_DIR}/similarities.jsonl \
  --top-k 50 \
  --threshold 0.3
```

This embeds all profile summaries using sentence-transformers and finds the top-K most
similar pairs via cosine similarity.

Output: `similarities.jsonl` with `{query_username, candidate_username, similarity_score, rank}` per line.

Read the output summary. If 0 pairs found, lower the threshold to 0.2 and re-run.

---

## STEP 3: Reason About Matches

Read `similarities.jsonl`. For each candidate pair, YOU verify if they could be the same person.

### Stage 1 — Fast screening (all pairs):

For each pair, compare their profile summaries. Classify as:
- **MATCH_LIKELY**: 3+ markers from different categories align, no hard contradictions
- **MATCH_POSSIBLE**: 1-2 markers align, no hard contradictions
- **NO_MATCH**: hard contradiction (different countries same timeframe, incompatible jobs) or no overlap

Skip NO_MATCH pairs immediately. Keep MATCH_LIKELY and MATCH_POSSIBLE.

### Stage 2 — Deep verification (MATCH_LIKELY only):

For each MATCH_LIKELY pair, do thorough analysis:

1. List ALL matching markers with category, evidence from both profiles, strength (strong/moderate/weak)
2. List ALL contradictions with severity (hard = logically impossible, soft = unusual but explainable)
3. Count cross-category convergence (how many of the 6 categories have matches)
4. Assess rarity (both like "programming" = weak; both are "FPGA engineers in Zurich who attended EuroRust" = very strong)
5. Assign probability 0.0-1.0

**Decision rules:**
- >= 0.8: confident match (3+ rare cross-category markers, no hard contradictions)
- 0.5-0.79: possible match
- < 0.5: unlikely
- ANY hard contradiction = probability capped at 0.1 regardless of other signals

Write results to `{RESULTS_DIR}/verified_pairs.jsonl`:

```json
{
  "profile_a": "user_1",
  "profile_b": "user_2",
  "matching_markers": [
    {"category": "profession", "signal": "Rust systems engineer", "strength": "strong", "rarity": "high"}
  ],
  "contradictions": [],
  "probability": 0.92,
  "reasoning": "Brief explanation"
}
```

### Processing strategy:
- Deduplicate pairs: if A→B and B→A both appear, process only once
- For large datasets (500+ pairs): screen all in Stage 1 first, then deep-verify only MATCH_LIKELY
- Report progress to user: "Screened 200/500 pairs, 15 MATCH_LIKELY so far"

---

## STEP 3.5: Calibrate Scores (optional)

When you have 10+ verified pairs with variable LLM confidence scores, run Swiss Tournament
calibration to normalize probabilities through Elo-based pairwise ranking:

```bash
python {SKILL_DIR}/scripts/calibrate.py \
  --verified {RESULTS_DIR}/verified_pairs.jsonl \
  --output {RESULTS_DIR}/calibrated_pairs.jsonl \
  --rounds 15 \
  --k-factor 24.0 \
  --blend 0.5
```

This adds a `calibrated_probability` field to each pair. The ranking script (Step 4)
automatically uses `calibrated_probability` when available, falling back to `probability`.

**When to use**: datasets with 10+ candidate pairs where LLM confidence scores are
inconsistently scaled (e.g., one pair at 0.85 and another at 0.92 when they should be closer).

**When to skip**: small datasets (< 5 pairs) or when LLM confidence is already well-calibrated.

Parameters:
- `--rounds`: tournament rounds (default 15, more rounds = more stable rankings)
- `--k-factor`: Elo volatility (default 24.0, higher = faster convergence, less stable)
- `--blend`: weight for original probability in final score (default 0.5 = equal blend)

---

## STEP 4: Rank Matches

Run the ranking script:

```bash
python {SKILL_DIR}/scripts/rank_profiles.py \
  --verified {RESULTS_DIR}/verified_pairs.jsonl \
  --output {RESULTS_DIR}/ranked_matches.jsonl \
  --graph-output {RESULTS_DIR}/match_graph.json \
  --min-markers 3 \
  --min-confidence 0.7
```

This computes a composite score (marker count × 0.4 + rarity × 0.3 + consistency × 0.2 + LLM confidence × 0.1),
filters by thresholds, and builds a match graph.

Read the output and report to the user:
- Total confirmed matches
- Top matches by score
- Connected clusters from the graph

---

## Evaluation (optional, when ground truth available)

When ground truth is available, run formal evaluation to measure pipeline quality:

```bash
python {SKILL_DIR}/scripts/evaluate.py \
  --ranked {RESULTS_DIR}/ranked_matches.jsonl \
  --ground-truth {GROUND_TRUTH_FILE} \
  --profiles {RESULTS_DIR}/profiles.jsonl \
  --target-precision 0.9 \
  --output {RESULTS_DIR}/evaluation.json
```

Ground truth format: JSONL with `{"profile_a": "user1", "profile_b": "user2"}` per line.

Output includes:
- **Precision-recall curve** across threshold sweep
- **Best operating point** at target precision
- **Per-pair breakdown** showing score and ground truth status
- **Biometric rates**: TPR, FMR (False Match Rate), FPIR (False Positive Identification Rate)

Use to compare different parameter settings, validate prompt changes, or report quality metrics.

---

## STEP 5: Iterate (if applicable)

Iteration improves results when matched profiles can be merged to find new matches.

### When to iterate:
- Some matches were found AND dataset has 50+ users
- User explicitly asks for deeper analysis
- Matched profiles have complementary signals (A has profession info, B has location info)

### Iteration loop:

1. For each confirmed match, merge the two profiles:
   - Union all signals, keep highest-confidence version of duplicates
   - Regenerate the profile summary with combined signals
   - Write merged profiles to `profiles_enriched.jsonl`

2. Re-run STEP 2 (embed_search.py) with enriched profiles
3. Re-run STEP 3 on NEW pairs only (skip already-verified pairs)
4. Re-run STEP 4 (rank_profiles.py)
5. Check convergence: if new_matches < 2% of total profiles → stop

Maximum 5 iterations. Report each iteration's yield to the user.

---

## Final Output

Present results to the user:

1. **Summary**: total profiles, total matches found, iterations run
2. **Top matches**: list the highest-confidence matches with key markers
3. **Match clusters**: connected components from match_graph.json
4. **Files created**:
   - `profiles.jsonl` — all extracted profiles
   - `ranked_matches.jsonl` — scored matches
   - `match_graph.json` — connection graph
   - `summary.md` — report

---

## Edge Cases

- **User has 1-2 posts**: extract what you can, mark as low_confidence
- **All posts are generic**: report "insufficient signal" for that user, skip from matching
- **Multilingual content**: treat language as a signal, extract from all languages
- **Bot/spam detection**: if a user posts 50+ times/day with repetitive content, flag and exclude
- **Username analysis**: "john_berlin_92" → possible name John, location Berlin, birth year 1992 — extract as low confidence signals
- **Same platform matching**: if all users are from one platform, cross-user matching still works (temporal splits, community-based)

## Reference Files

- [Signal taxonomy with rarity weights](references/SIGNALS.md)
- [Detailed prompt templates](references/PROMPTS.md)
- [Pipeline configuration and scaling notes](references/PIPELINE.md)
- [Profile JSON schema](assets/profile_schema.json)
