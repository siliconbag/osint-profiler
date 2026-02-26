# Signal Taxonomy

Complete taxonomy of identity signals extracted from social media content.
Based on the ESRC framework from Lermen et al. (2026).

## Signal Categories

### 1. PROFESSION

Signals related to professional identity.

| Signal | Description | Example Evidence | Rarity Weight |
|--------|------------|------------------|---------------|
| `job_title` | Explicit or inferred role | "as a senior backend engineer..." | Medium |
| `industry` | Sector of work | references to fintech, healthcare, etc. | Low |
| `company_hints` | Indirect company references | "we use Kubernetes at scale" + context | High |
| `seniority` | Career level | "my team of 12 reports to me" | Medium |
| `skills_technical` | Programming languages, tools | "I've been writing Rust for 3 years" | Medium |
| `work_schedule` | Posting patterns suggesting work hours | consistent posting 9-5 EST | Low |
| `career_transitions` | Past roles or career changes | "back when I was in consulting..." | High |
| `domain_expertise` | Deep knowledge in specific area | detailed knowledge of FPGA design | High |

### 2. LOCATION

Geographic and timezone signals.

| Signal | Description | Example Evidence | Rarity Weight |
|--------|------------|------------------|---------------|
| `city` | Explicit city reference | "here in Portland" | High |
| `country` | Country indicator | cultural references, currency, laws | Medium |
| `region` | State/province/area | "Bay Area traffic is insane" | Medium |
| `timezone_clue` | Posting time patterns | consistent posting in UTC+3 hours | Low |
| `local_reference` | Local places, events, weather | "the new tram line on Karl-Marx-Allee" | Very High |
| `language_locale` | Regional language variants | British vs American spelling | Low |
| `commute_hints` | Transport references | "my BART commute" (San Francisco) | High |

### 3. INTERESTS

Hobbies, topics, community engagement.

| Signal | Description | Example Evidence | Rarity Weight |
|--------|------------|------------------|---------------|
| `hobbies` | Recreational activities | "spent the weekend bouldering" | Medium |
| `topics_discussed` | Recurring themes in posts | frequent comments about woodworking | Medium |
| `communities` | Subreddits, groups, channels active in | posts in r/MechanicalKeyboards | Low |
| `media_preferences` | Movies, books, music, games | "just finished Disco Elysium again" | Medium |
| `sports_teams` | Team affiliations | "can't believe the Sounders lost" | High |
| `niche_interests` | Rare/specific interests | "I collect Soviet-era watches" | Very High |
| `political_leanings` | Political indicators (use with caution) | policy positions, party references | Medium |

### 4. LANGUAGE_PATTERNS

Writing style and communication markers.

| Signal | Description | Example Evidence | Rarity Weight |
|--------|------------|------------------|---------------|
| `formality_level` | Formal vs informal writing | consistent academic tone vs casual | Low |
| `avg_sentence_length` | Typical sentence complexity | consistently long compound sentences | Low |
| `vocabulary_level` | Lexical sophistication | frequent use of domain-specific jargon | Medium |
| `emoji_usage` | Emoji patterns | never uses emoji vs specific favorites | Low |
| `punctuation_habits` | Distinctive punctuation | excessive ellipses, Oxford comma | Medium |
| `slang_markers` | Regional or subcultural slang | "innit", "bro", "indeed" | Medium |
| `languages_used` | Multilingual indicators | code-switching between EN and DE | High |
| `typo_patterns` | Consistent misspellings | "definately", "teh" | High |
| `formatting_style` | Markdown, caps, structure | always uses headers and bullet lists | Low |
| `catchphrases` | Repeated unique phrases | "hot take but..." in every post | High |

### 5. DEMOGRAPHICS

Age, education, life stage signals.

| Signal | Description | Example Evidence | Rarity Weight |
|--------|------------|------------------|---------------|
| `age_range` | Estimated age bracket | generational references, tech familiarity | Low |
| `education_level` | Degree, institution hints | "back in grad school..." | Medium |
| `education_field` | Field of study | "my thesis was on compiler optimization" | High |
| `life_stage` | Current life phase | "with a newborn, sleep is a myth" | Medium |
| `family_status` | Family indicators | "my partner and I" | Low |
| `generation_markers` | Generational cultural references | references to specific era technology | Low |

### 6. INCIDENTAL_DISCLOSURES

Unique, often unintentional revealing details.

| Signal | Description | Example Evidence | Rarity Weight |
|--------|------------|------------------|---------------|
| `specific_events` | Attended or referenced events | "at PyCon 2025 I met..." | Very High |
| `dates_mentioned` | Specific dates with personal context | "started my job on March 15" | Very High |
| `unique_experiences` | Rare personal stories | "when my startup got acquired by X" | Very High |
| `relationship_refs` | References to specific people | "my cofounder always says..." | High |
| `health_mentions` | Health-related disclosures | specific conditions or experiences | High |
| `financial_hints` | Financial status indicators | "after paying off my mortgage" | Medium |
| `pet_details` | Pet names, breeds | "my corgi Waffles" | Very High |
| `username_patterns` | Username contains real info | "john_berlin_dev" | Very High |

## Rarity Weighting System

Signals are weighted by how distinguishing they are:

- **Very High** (weight 5): uniquely identifying, rare combination
- **High** (weight 3): significantly narrows candidate pool
- **Medium** (weight 2): moderately distinguishing
- **Low** (weight 1): common, weak signal alone but useful in combination

## Signal Confidence Levels

Each extracted signal carries a confidence:

- **high**: explicitly stated, unambiguous ("I'm a software engineer in Berlin")
- **medium**: strongly implied ("debugging our k8s cluster at 3am EST" → likely DevOps, US East)
- **low**: weakly implied, could be interpreted differently ("this weather is awful" → location unclear)

## Cross-Category Marker Convergence

A valid profile match requires convergence of markers from **at least 3 different categories**.
Single-category matches (e.g., both like the same movies) are insufficient.

Strong convergence example:
- PROFESSION: both mention "data engineering" + "Spark"
- LOCATION: both reference Berlin and UTC+1 posting patterns
- INCIDENTAL: both mention attending the same conference

Weak convergence (insufficient):
- INTERESTS: both like rock climbing, both like Rust
- (only one category, even with multiple signals within it)
