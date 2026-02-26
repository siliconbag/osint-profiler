# osint-profiler

Agent Skill for profiling and matching identities across social media datasets using the **ESRC framework** (Extract → Search → Reason → Calibrate).

Based on the research paper ["Large-scale online deanonymization with LLMs"](https://arxiv.org/abs/2602.16800) (Lermen et al., 2026, ETH Zurich / Anthropic).

## What it does

Given a dataset of social media posts, comments, bios, and usernames, this skill:

1. **Extracts identity signals** — profession, location, interests, language patterns, demographics, incidental disclosures
2. **Compresses profiles** into dense summaries and finds similar candidates via FAISS embedding search
3. **Reasons about matches** using multi-marker cross-category convergence (3+ independent signals must align)
4. **Ranks matches** with composite scoring and builds a connection graph
5. **Iterates** — merging matched profiles to discover new connections

## Quick start

### Install in Claude Code

Clone into your project or `.claude/skills/`:

```bash
git clone https://github.com/srtnk/osint-profiler.git .claude/skills/osint-profiler
```

Install Python dependencies:

```bash
pip install faiss-cpu numpy sentence-transformers scikit-learn
```

### Use

Tell Claude Code:

> Analyze this dataset using the osint-profiler skill: `data/posts.jsonl`

Claude will follow the SKILL.md instructions — preprocess data, extract signals from each user's posts, run embedding search, reason about candidate matches, and rank results.

### Input format

Any of: JSON, JSONL, CSV, TSV. The skill auto-detects format and field names (`username`/`user`/`author`, `text`/`body`/`content`, etc.).

Minimal example:

```jsonl
{"username": "alice", "text": "Working as a data engineer in Berlin...", "platform": "reddit"}
{"username": "bob", "text": "Senior DE here, love the Berlin tech scene...", "platform": "hackernews"}
```

### Output

```
results/
├── profiles.jsonl          # Extracted profiles with signals
├── ranked_matches.jsonl    # Scored matches
├── match_graph.json        # Connection graph
└── summary.md              # Human-readable report
```

## Architecture

```
Claude Code (LLM)              Python scripts (compute)
─────────────────              ────────────────────────
STEP 0: ──────────────────────→ preprocess.py
STEP 1: Extract signals         (Claude does natively)
STEP 2: ──────────────────────→ embed_search.py (FAISS)
STEP 3: Reason about matches    (Claude does natively)
STEP 4: ──────────────────────→ rank_profiles.py
STEP 5: Iterate                 (Claude orchestrates)
```

Claude Code is the orchestrator and the LLM. It reads posts, extracts signals, and reasons about matches directly. It calls Python scripts only for computational work (embeddings, vector search, scoring).

## Testing

```bash
cd osint-profiler
python tests/run_test.py
```

Runs an end-to-end test with a synthetic dataset of 11 users containing 4 planted cross-platform matches. Steps 1 and 3 (LLM work) are mocked; steps 0, 2, and 4 (scripts) run for real.

Expected output: 4/4 ground truth matches found, 0 false positives.

## File structure

```
osint-profiler/
├── SKILL.md                  # Main skill — Claude Code reads this
├── scripts/
│   ├── preprocess.py         # Data normalization and filtering
│   ├── embed_search.py       # FAISS embedding search
│   └── rank_profiles.py      # Multi-marker scoring + graph
├── references/
│   ├── SIGNALS.md            # Signal taxonomy (6 categories, 40+ types)
│   ├── PROMPTS.md            # Prompt templates
│   └── PIPELINE.md           # Configuration and scaling notes
├── assets/
│   └── profile_schema.json   # JSON Schema for profiles
└── tests/
    ├── test_dataset.jsonl    # Synthetic test data
    └── run_test.py           # End-to-end test
```

## Signal categories

| Category | Examples |
|----------|---------|
| Profession | job title, industry, company hints, seniority, skills |
| Location | city, country, timezone, local references |
| Interests | hobbies, topics, niche interests, media preferences |
| Language patterns | formality, slang, emoji, multilingual signals |
| Demographics | age range, education, life stage |
| Incidental disclosures | events attended, specific dates, pet names |

## How matching works

A match requires **convergence of 3+ independent markers from different categories**. A single hard contradiction (e.g., different countries in the same timeframe) vetoes the match.

Composite score = marker count (0.4) + rarity (0.3) + consistency (0.2) + LLM confidence (0.1)

## Requirements

- Python 3.10+
- faiss-cpu, numpy, sentence-transformers, scikit-learn
- Claude Code (or any AgentSkills-compatible agent)

## License

MIT

## References

- Lermen, S., Paleka, D., et al. "Large-scale online deanonymization with LLMs." arXiv:2602.16800 (2026).
- [Agent Skills specification](https://agentskills.io/specification)
