# Pipeline Reference

Detailed technical reference for the OSINT Profiler ESRC pipeline.

## Architecture

```
                        ┌──────────────────────────────┐
                        │         INPUT DATASET         │
                        │  (JSON/CSV/JSONL/directory)   │
                        └──────────────┬───────────────┘
                                       │
                              ┌────────▼────────┐
                              │  PREPROCESSING  │
                              │  normalize +    │
                              │  filter         │
                              └────────┬────────┘
                                       │
                    ┌──────────────────▼──────────────────┐
                    │          EXTRACT (per user)          │
                    │  LLM extracts signals from posts     │
                    │  → ProfileSignals JSON               │
                    └──────────────────┬──────────────────┘
                                       │
                    ┌──────────────────▼──────────────────┐
                    │         COMPRESS (per user)          │
                    │  LLM creates dense profile summary   │
                    │  → 200-400 word text                 │
                    └──────────────────┬──────────────────┘
                                       │
                    ┌──────────────────▼──────────────────┐
                    │            EMBED + INDEX             │
                    │  sentence-transformers → vectors     │
                    │  FAISS index build                   │
                    └──────────────────┬──────────────────┘
                                       │
                    ┌──────────────────▼──────────────────┐
                    │          SEARCH (per user)           │
                    │  cosine similarity top-K retrieval   │
                    │  → candidate pairs                   │
                    └──────────────────┬──────────────────┘
                                       │
              ┌────────────────────────▼────────────────────────┐
              │              REASON (per pair)                   │
              │  Stage 1: fast screening → MATCH_LIKELY only    │
              │  Stage 2: deep verification → scored matches     │
              └────────────────────────┬────────────────────────┘
                                       │
                    ┌──────────────────▼──────────────────┐
                    │    CALIBRATE (optional, Step 3.5)    │
                    │  Swiss Tournament Elo calibration    │
                    │  normalizes LLM confidence scores    │
                    │  → calibrated_probability            │
                    └──────────────────┬──────────────────┘
                                       │
                    ┌──────────────────▼──────────────────┐
                    │               RANK                   │
                    │  multi-marker composite scoring      │
                    │  confidence thresholding             │
                    │  → confirmed matches                 │
                    └──────────────────┬──────────────────┘
                                       │
                              ┌────────▼────────┐
                              │    ITERATE?     │
                              │  new matches >  │
                              │  threshold?     │
                              └───┬─────────┬───┘
                                  │ YES     │ NO
                          ┌───────▼──┐  ┌───▼───────┐
                          │  MERGE   │  │  OUTPUT   │
                          │ profiles │  │ results/  │
                          │ re-embed │  └───────────┘
                          └──────────┘
```

## Configuration Parameters

### Global Settings

| Parameter | Default | Description |
|-----------|---------|-------------|
| `max_iterations` | 5 | Maximum enrichment loop iterations |
| `convergence_threshold` | 0.02 | Stop if new matches < 2% of total profiles |
| `min_markers` | 3 | Minimum cross-category markers for a match |
| `min_confidence` | 0.7 | Minimum probability score for confirmed match |
| `top_k` | 50 | Candidates retrieved per query in search step |

### Extraction Settings

| Parameter | Default | Description |
|-----------|---------|-------------|
| `min_post_length` | 20 | Minimum characters for a post to be considered |
| `max_posts_per_user` | 200 | Cap on posts processed per user (most recent) |
| `relevance_filter` | true | Enable LLM-based relevance filtering |
| `batch_size` | 10 | Posts per LLM extraction call |

### Search Settings

| Parameter | Default | Description |
|-----------|---------|-------------|
| `embedding_model` | `all-MiniLM-L6-v2` | Sentence-transformers model |
| `embedding_dim` | 384 | Embedding dimension (model-dependent) |
| `faiss_index_type` | `IndexFlatIP` | FAISS index type (IP = inner product on normalized vectors = cosine) |
| `similarity_threshold` | 0.3 | Minimum cosine similarity to be considered |

### Reasoning Settings

| Parameter | Default | Description |
|-----------|---------|-------------|
| `fast_model` | `haiku` | Model for Stage 1 screening |
| `deep_model` | `opus` | Model for Stage 2 verification |
| `hard_contradiction_veto` | true | Single hard contradiction rejects match |
| `soft_contradiction_penalty` | 0.1 | Score penalty per soft contradiction |

## Scaling Considerations

Based on the ESRC paper's findings:

### Candidate Pool Size vs Performance

The paper showed log-linear degradation:

| Candidate Pool | Expected Recall @90% Precision |
|---------------|-------------------------------|
| 100 | ~80% |
| 1,000 | ~68% |
| 10,000 | ~58% |
| 100,000 | ~45% |
| 1,000,000 | ~35% |

### Cost Optimization

The two-stage reasoning approach reduces costs dramatically:

1. **Search** (cheap): embedding generation + FAISS retrieval → O(N) embeddings, O(1) search
2. **Stage 1** (cheap model): only top-K candidates per query → K * N_queries calls
3. **Stage 2** (expensive model): only MATCH_LIKELY pairs → typically 5-15% of Stage 1

For a 10,000-user dataset with top-50 search:
- Extraction: ~10,000 LLM calls (mid-tier model)
- Compression: ~10,000 LLM calls (mid-tier model)
- Embeddings: ~10,000 vectors (local model or API)
- Stage 1 screening: ~500,000 calls (fast model) — this is the bottleneck
- Stage 2 verification: ~25,000-75,000 calls (capable model)

**Optimization**: Use embedding similarity gap to pre-filter before Stage 1.
If the gap between similarity rank 1 and rank 2 is large, skip Stage 1 for that pair.

### Memory Requirements

- FAISS index for 100K profiles (384-dim): ~150 MB RAM
- FAISS index for 1M profiles (384-dim): ~1.5 GB RAM
- Profile data (signals + summaries): ~5 KB per profile avg

## Iteration Strategy

### When Iteration Helps

Iteration is most effective when:
- Profiles have partial signal sets that become richer when merged
- Cross-platform data exists where platform A has profession info, platform B has location info
- Transitive matches: A matches B, B matches C, merged ABC profile matches D

### When to Stop

Stop iterating when:
1. New matches per iteration < `convergence_threshold` * total profiles
2. Reached `max_iterations`
3. No new signal categories are being added to merged profiles

### Merge Strategy

When merging matched profiles:
1. Union of all signals from both profiles
2. For duplicate signals, keep the one with higher confidence
3. For contradictory signals with different confidence, keep higher confidence; flag if both high
4. Recalculate profile summary with merged signals
5. Re-embed the merged summary

## Calibration (Step 3.5)

Swiss Tournament Elo calibration normalizes raw LLM probabilities through pairwise competition.

### Algorithm

1. Each verified pair starts at Elo rating 1500
2. Over N rounds, adjacent-rated pairs compete (Swiss pairing)
3. Winner determined by higher `probability`; tie-break by marker count
4. Elo update: `expected = 1/(1+10^((Rb-Ra)/400))`, `update = Ra + K*(actual-expected)`
5. Final: `calibrated = blend × original + (1-blend) × sigmoid(elo-1500)`

### Parameters

| Parameter | Default | Description |
|-----------|---------|-------------|
| `rounds` | 15 | Tournament rounds (more = more stable) |
| `k_factor` | 24.0 | Elo volatility (higher = faster convergence) |
| `blend` | 0.5 | Weight for original probability in final score |

### When to Use

- 10+ candidate pairs with inconsistent LLM confidence scaling
- Large datasets where relative ranking matters more than absolute scores
- When comparing results across different LLM models or prompt versions

## Evaluation Metrics

When ground truth is available, `evaluate.py` computes formal quality metrics.

### EvalPoint Fields

| Field | Description |
|-------|-------------|
| `precision` | TP / (TP + FP) — fraction of accepted pairs that are correct |
| `recall` | TP / (TP + FN) — fraction of ground truth pairs found |
| `tpr` | True Positive Rate = recall |
| `fmr` | False Match Rate = FP / (FP + TN) |
| `fpir` | False Positive Identification Rate = FP / total_non_match_pairs |
| `threshold` | Composite score threshold used for this evaluation point |

### Interpreting Results

- **High precision, low recall**: pipeline is conservative — finds fewer matches but they're correct
- **High recall, low precision**: pipeline is permissive — finds most matches but includes false positives
- **best_at_target_precision**: the threshold that maximizes recall while maintaining target precision
- **FPIR** is the key biometric rate from the ESRC paper — measures false alarm rate per non-matching pair

---

## Output Interpretation

### Confidence Levels

| Score Range | Label | Interpretation |
|-------------|-------|---------------|
| 0.9 - 1.0 | `very_high` | Strong match, 4+ rare cross-category markers |
| 0.8 - 0.89 | `high` | Confident match, 3+ cross-category markers |
| 0.7 - 0.79 | `medium` | Probable match, markers present but some common |
| 0.5 - 0.69 | `low` | Possible match, worth manual review |
| < 0.5 | `unlikely` | Insufficient evidence, not reported by default |

### Match Graph

The `match_graph.json` represents profiles as nodes and matches as weighted edges.
Connected components in the graph represent likely same-person clusters.

Use graph analysis to find:
- **Strongly connected clusters**: high confidence same-person groups
- **Bridge nodes**: profiles that connect otherwise separate clusters (investigate carefully)
- **Isolated high-degree nodes**: profiles matching many others (possible false positives or very public figures)
