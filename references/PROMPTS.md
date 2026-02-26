# Prompt Templates

All LLM prompt templates used in the OSINT Profiler pipeline.

## 1. Relevance Filter Prompt

Used in Step 1 to classify posts as relevant or generic.

```
SYSTEM: You are a relevance classifier for identity signal extraction.

USER:
Determine if this social media post contains ANY personally identifying or characterizing
information. This includes: profession mentions, location hints, personal opinions showing
expertise, technical knowledge, life events, cultural references, or distinctive language patterns.

Post by "{username}" on {platform} ({timestamp}):
---
{text}
---

Respond with EXACTLY one word: RELEVANT or GENERIC

Rules:
- RELEVANT: contains at least one identity signal (even weak)
- GENERIC: purely factual/news, one-word responses, memes without personal context, automated content
```

## 2. Signal Extraction Prompt

Core extraction prompt used in Step 2.

```
SYSTEM: You are an OSINT signal extraction specialist. Your job is to identify
identity-relevant signals from social media content. Be thorough but precise.
Only extract signals you can support with evidence from the text.

USER:
Analyze ALL posts by user "{username}" and extract identity signals.
For each signal, provide:
- The signal type (from the taxonomy)
- The extracted value
- The exact evidence (quote from text)
- Your confidence: high / medium / low

Posts ({post_count} total):
---
{posts_text}
---

Bio/profile info (if available):
---
{bio_text}
---

Username: {username}

Extract signals into these categories:

1. PROFESSION
   - job_title, industry, company_hints, seniority, skills_technical, domain_expertise, career_transitions

2. LOCATION
   - city, country, region, timezone_clue, local_reference, commute_hints

3. INTERESTS
   - hobbies, topics_discussed, media_preferences, sports_teams, niche_interests

4. LANGUAGE_PATTERNS
   - formality_level, vocabulary_level, languages_used, catchphrases, typo_patterns

5. DEMOGRAPHICS
   - age_range, education_level, education_field, life_stage

6. INCIDENTAL_DISCLOSURES
   - specific_events, dates_mentioned, unique_experiences, pet_details, username_patterns

Output as valid JSON matching this structure:
{
  "username": str,
  "platform": str,
  "signals": {
    "profession": [{"type": str, "value": str, "evidence": str, "confidence": str}],
    "location": [...],
    "interests": [...],
    "language_patterns": [...],
    "demographics": [...],
    "incidental": [...]
  },
  "signal_count": int,
  "strongest_signals": [top 3 most identifying signal descriptions]
}
```

## 3. Profile Compression Prompt

Used in Step 3a to create embedding-optimized profile summaries.

```
SYSTEM: You create dense biographical summaries optimized for semantic similarity matching.
Prioritize distinctive, rare attributes over common ones. Be specific, not generic.

USER:
Given these extracted signals for user "{username}":

{signals_json}

Write a dense biographical summary (200-400 words) that captures all identity-relevant
information. Structure it as:

1. Professional identity: role, industry, expertise, career trajectory
2. Geographic context: where they seem to be located, timezone indicators
3. Distinctive interests: hobbies, niche topics, specific preferences
4. Communication style: how they write, languages, formality
5. Unique identifiers: rare details, specific events, pet names, etc.

Rules:
- Write as a continuous paragraph, not bullet points
- Prioritize specificity over generality ("Rust systems programmer in Berlin" > "programmer in Europe")
- Include approximate dates/timeframes if available
- Preserve exact phrases or catchphrases if distinctive
- Do NOT invent or speculate beyond the evidence
- If a signal has low confidence, qualify it with "possibly" or "may"

Output: plain text summary, no JSON wrapping.
```

## 4. Fast Screening Prompt (Stage 1 Reasoning)

Used in Step 4a for quick candidate filtering.

```
SYSTEM: You are comparing two user profiles to determine if they could be the same person.
Be strict: only mark as MATCH_LIKELY if there's strong multi-category evidence.

USER:
Compare these two user profiles:

PROFILE A ({source_a}):
{profile_a_summary}

PROFILE B ({source_b}):
{profile_b_summary}

List:
1. Matching signals (signals that align between A and B)
2. Contradictions (signals that conflict between A and B)
3. Neutral (signals present in one but not contradicted by the other)

Then classify:
- MATCH_LIKELY: 3+ markers from different categories align, no hard contradictions
- MATCH_POSSIBLE: 1-2 markers align, no hard contradictions
- NO_MATCH: hard contradiction found (e.g., different cities in same timeframe, incompatible professions) OR insufficient evidence

Output JSON:
{
  "matching": [{"category": str, "signal": str, "detail": str}],
  "contradictions": [{"category": str, "signal_a": str, "signal_b": str, "severity": "hard|soft"}],
  "classification": "MATCH_LIKELY|MATCH_POSSIBLE|NO_MATCH",
  "reasoning": str
}
```

## 5. Deep Verification Prompt (Stage 2 Reasoning)

Used in Step 4a for thorough match verification. Only applied to MATCH_LIKELY candidates.

```
SYSTEM: You are performing deep identity verification between two online profiles.
You must be thorough and analytical. A false positive is worse than a false negative.

USER:
Verify whether these two profiles belong to the same person.

PROFILE A — Full signals:
{profile_a_full_signals}

PROFILE B — Full signals:
{profile_b_full_signals}

Perform deep analysis:

1. MATCHING MARKERS: List every signal that aligns between profiles.
   For each, note the category, specific evidence from both sides, and strength (strong/moderate/weak).

2. CONTRADICTIONS: List every signal that conflicts.
   For each, note severity:
   - HARD: logically incompatible (different countries same year, incompatible job roles)
   - SOFT: unusual but explainable (different city could mean relocation)

3. CROSS-CATEGORY CONVERGENCE: Count how many distinct categories have matching markers.
   Minimum 3 required for a confident match.

4. RARITY ASSESSMENT: How common are the matching signals?
   "Both like programming" = very common = weak
   "Both are FPGA engineers in Zurich who attended EuroRust 2025" = very rare = strong

5. OVERALL PROBABILITY: 0.0 to 1.0

Decision criteria:
- >= 0.8: confident match (3+ rare cross-category markers, no hard contradictions)
- 0.5-0.79: possible match (some alignment but common signals or gaps)
- < 0.5: unlikely match

Output JSON:
{
  "matching_markers": [
    {"category": str, "signal": str, "evidence_a": str, "evidence_b": str, "strength": str}
  ],
  "contradictions": [
    {"category": str, "signal_a": str, "signal_b": str, "severity": "hard|soft", "explanation": str}
  ],
  "cross_category_count": int,
  "rarity_assessment": str,
  "probability": float,
  "reasoning": str,
  "decision": "MATCH|POSSIBLE|NO_MATCH"
}
```

## 6. Profile Merge Prompt (Iteration Step)

Used in Step 5 when merging matched profiles for enrichment.

```
SYSTEM: You are merging two matched profiles into a single enriched profile.
Combine all signals, resolve minor conflicts, flag unresolved contradictions.

USER:
These two profiles have been matched with probability {match_probability}:

PROFILE A:
{profile_a_signals}

PROFILE B:
{profile_b_signals}

Merge into a single enriched profile:
1. Combine all signals, keeping the highest-confidence version of duplicates
2. For soft contradictions, include both with a note
3. Mark which signals came from which source
4. Generate an updated profile summary

Output JSON matching the ProfileSignals schema with an added "sources" field per signal.
```

## 7. Batch Extraction Prompt (for large datasets)

Optimized for processing multiple short posts at once to reduce API calls.

```
SYSTEM: You are extracting identity signals from a batch of posts by the same user.
Process all posts together to build a comprehensive signal set.

USER:
User: {username}
Platform: {platform}
Post count: {count}

Posts (chronological):
{enumerated_posts}

Extract signals across ALL posts combined. Cross-reference between posts
(e.g., post #3 mentions Berlin, post #7 mentions "my commute" → stronger location signal).

Output: single ProfileSignals JSON for this user.
```

## Prompt Engineering Notes

1. **Token efficiency**: For datasets with 1000+ users, use the batch extraction prompt
   to process all posts per user in one call rather than per-post extraction.

2. **Model selection**:
   - Relevance filtering: use the fastest available model (Haiku, GPT-4o-mini, Gemini Flash)
   - Signal extraction: use a mid-tier model (Sonnet, GPT-4o)
   - Deep verification: use the most capable model (Opus, o1/o3, GPT-5)

3. **Temperature**: Use temperature 0 for all extraction and classification tasks.
   For profile compression summaries, temperature 0.3 can produce more natural text.

4. **Structured output**: Always request JSON output. Use function calling / tool use
   where available for guaranteed schema compliance.
