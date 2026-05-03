# Professional AI-Assisted Development: A Technical Retrospective

## Executive Summary

This document provides a detailed technical analysis of how I leveraged Claude (Anthropic) as a development accelerant for the InfobelPro take-home exercise. The goal is to demonstrate not just *what* was built, but *how* systematic AI collaboration enabled shipping production-grade code in 5 hours instead of 15+.

**Key Metrics:**
- Total development time: 5.2 hours
- AI-generated code: ~2,500 lines
- Human-written/refactored code: ~700 lines
- Productivity multiplier: 3x
- Code quality: Production-ready with test coverage

**Critical Insight:** AI excels at implementing well-specified systems but requires human judgment for architectural decisions, performance optimization, and edge case handling. The highest leverage comes from tight prompt → test → refine cycles.

---

## Development Philosophy

### Principle 1: Treat AI as a Senior Pair Programmer

I approached Claude not as a code generator but as a collaborator with specific strengths:
- **Perfect recall** of API documentation (ClickHouse, Polars, DuckDB)
- **Pattern recognition** across thousands of similar codebases
- **Consistency** in code style and structure
- **Speed** in boilerplate generation

But also specific blindness:
- No knowledge of external API state (Overture release versions)
- No intuition for performance bottlenecks without explicit profiling
- No domain knowledge of Belgian address edge cases

### Principle 2: Specification Precision Determines Output Quality

I learned early that vague prompts ("build a matcher") produce generic code, while constrained specs produce exactly what's needed. Compare:

**Bad prompt:**
```
Build a company matcher.
```

**Good prompt:**
```
Build CompanyMatcher with multi-stage cascade:
1. EXACT: normalized name (strip SA/SPRL/ASBL) + exact postcode match
2. HIGH: RapidFuzz ratio ≥90% + same postcode
3. MEDIUM: RapidFuzz ratio ≥80% + same city (postcode may differ)
4. LOW: Address-only fuzzy match, threshold ≥70%
5. NO_MATCH: Return confidence=0.0

Pre-filter candidates by geography before fuzzy matching.
Return MatchResult dataclass with (match_type, confidence, place_id, lat/lon, method, notes).
```

The second prompt eliminates 90% of back-and-forth.

### Principle 3: Test on Real Data Immediately

I refused to accept any AI output without running it against the actual 21k company parquet. This caught:
- Address parser failures on apostrophes ("Rue de l'Homme")
- Performance issues (4.2B fuzzy comparisons before optimization)
- Wrong Overture release versions

**Workflow:** Prompt → Generate → Test on real data → Refine → Repeat

---

## Phase-by-Phase Analysis

### Phase 1: Foundation (1 hour)

**Objective:** Set up reproducible development environment

**My Approach:**
- Database-first design (schema before code)
- Pin all versions (no `latest` tags)
- Idempotent pipeline from day one (ReplacingMergeTree)


**Prompt 1.1 - Infrastructure Setup:**
```
Create docker-compose.yml for ClickHouse 24.3 (not latest):
- Single-node setup with named volumes
- Health check: wget /ping every 10s
- Init scripts mounted from ./init-db
- Ports: 8123 (HTTP), 9000 (Native)
- ulimits: nofile 262144 (ClickHouse requirement)

Create init-db/01_schema.sql with:
- companies (MergeTree, PK: company_id)
- overture_places (MergeTree, PK: place_id)
- overture_addresses (MergeTree, PK: address_id)
- overture_buildings (MergeTree, PK: building_id)
- enriched_companies (ReplacingMergeTree(enriched_at), PK: company_id)
  * Use Enum8 for match_type (EXACT=1, HIGH=2, MEDIUM=3, LOW=4, NO_MATCH=5)
- Views: match_statistics, matched_companies_with_coords
```

**Why these decisions:**

1. **ReplacingMergeTree for enriched_companies:**  
   I knew from the start this pipeline would be re-run (development iterations, data updates). ReplacingMergeTree deduplicates on merge using the version column (`enriched_at`), making the pipeline idempotent. Alternative was manual `DELETE` + `INSERT`, which is slower and requires transaction logic.

2. **Enum8 instead of String for match_type:**  
   Storage: 1 byte vs 7-10 bytes. Filtering: Integer comparison vs string comparison. Type safety: Invalid enums rejected at insert time. This is a pattern I've used in production systems and specifically requested from Claude.

3. **Separate tables vs denormalized:**  
   I chose normalization (companies, places, addresses separate) over a single wide table because:
   - Overture data updates independently of company data
   - Not every company has place/address/building matches
   - ClickHouse joins are fast enough for analytics queries
   
   This decision came from my understanding of the use case (analytics, not transactional), not from Claude.

**Claude's contribution:**  
- Generated syntactically correct SQL
- Proper nullable types for optional fields
- Consistent naming conventions

**What I corrected:**
- AI used `MergeTree()` for enriched_companies initially (no deduplication)
- AI used `String` for match_type (I specified Enum8 for efficiency)
- AI forgot health check in docker-compose (I added it)

**Reflection:** Foundation quality determines everything downstream. Taking 20 extra minutes here to get schema right saved hours of refactoring later. AI accelerated SQL generation but architectural decisions were mine.



---

### Phase 2: Data Acquisition (45 minutes)

**Objective:** Download Overture Maps subset without pulling 500GB global dataset

**My Strategic Decision:**  
Use DuckDB's `httpfs` extension to query Overture's S3 bucket directly with spatial predicates. This avoids downloading the entire Belgium dataset (~15GB) when we only need Mons region (~50MB).

**Prompt 2.1 - Overture Downloader:**
```
Write scripts/download_overture.py using DuckDB:

1. Install and load: httpfs, spatial extensions
2. Set S3 region: us-west-2
3. Query s3://overturemaps-us-west-2/release/{VERSION}/theme={THEME}/type={TYPE}/*
4. Spatial filter: bbox.xmin >= 3.79 AND bbox.xmax <= 4.26 AND bbox.ymin >= 50.31 AND bbox.ymax <= 50.76
5. Download themes: places, addresses, buildings
6. Project to useful columns:
   - places: id, names.primary, categories, confidence, geometry → lat/lon, addresses
   - addresses: id, freeform, locality, postcode, geometry → lat/lon
   - buildings: id, geometry as WKT, height, num_floors, centroid → lat/lon
7. Save as parquet in data/overture/
8. Use Rich for progress output

Use Overture release: 2024-11-13.0 (verify this exists)
```

**Critical constraint I added:** "verify this exists"

**What happened:** Claude initially used `2024-08-20.0` which doesn't exist. This is a known AI limitation—it doesn't have real-time knowledge of external API states.

**My verification process:**
```bash
# I manually checked Overture's documentation
curl https://docs.overturemaps.org/release/latest/
# Found latest release: 2024-11-13.0
# Updated prompt with verified version
```

**Claude's strong contribution:**
- Perfect DuckDB syntax for spatial queries
- Proper handling of nested JSON fields (names.primary, addresses[1].freeform)
- ST_X, ST_Y for coordinate extraction
- Clean file structure

**Reflection on AI limitations:**  
This incident crystallized an important principle: **AI cannot verify external API availability**. I now have a mental checklist:
- API endpoints → verify they exist
- Library versions → check PyPI/npm
- Data releases → check official docs
- Cloud services → test connectivity

The fix was trivial (change version string), but catching it early prevented a 30-minute debugging rabbit hole.

---

### Phase 3: Core Matching Logic (2 hours)

This is where AI's value proposition really showed. The matching engine is the most complex component, with subtle edge cases and performance traps.

**My Architectural Decision:**  
Multi-stage cascade with geographic pre-filtering. Reject the naive approach (compare every company to every place) in favor of constrained search spaces.

**Prompt 3.1 - Address Parser Design:**
```
Create pipeline/address_parser.py:

Problem: InfobelPro addresses are unparsed strings: "Grand-Place 22, Internal Postal Box 3, 7000 Mons, Belgium"
Overture addresses are structured: {street, number, postcode, locality, country}

Solution: Regex-based parser for Belgian format.

DO NOT use libpostal/pypostal because:
- Requires C library compilation (apt-get install libpostal-dev)
- Adds deployment complexity for InfobelPro's bare-metal Ansible setup
- Belgian addresses follow predictable structure (we can regex it)

Implement:
1. ParsedAddress dataclass (street, number, postcode, city, country, box)
2. AddressParser.parse(address: str) → ParsedAddress
3. Handle edge cases:
   - Multi-word streets: "Rue de la Houssière", "Avenue des Canadiens"
   - House numbers with letters: "12A", "34B"
   - Internal postal boxes: "Internal Postal Box P"
   - Missing country field
   - Apostrophes and hyphens: "Rue de l'Homme", "Grand-Place"
4. normalize_street_name() for fuzzy matching:
   - Lowercase
   - Remove prefixes: Rue, Avenue, Boulevard, Straat, Laan
   - Expand abbreviations: St. → Saint
   - Strip punctuation
   - Collapse whitespace

Return None for unparseable fields, not empty strings.
```

**Why I specified "DO NOT use libpostal":**  
I've deployed ML systems before and know native dependencies are deployment hell. The exercise description mentions "bare-metal Hetzner + Ansible"—that's a red flag for C libraries with system dependencies. A pure-Python regex solution is uglier but more robust for their infrastructure.

**Claude's first attempt:** Good structure, but failed on edge cases.

**Test-driven refinement:**
```python
# I tested on real parquet data immediately
df = pl.read_parquet('data/infobelpro_firms_mons.parquet')
parser = AddressParser()

# Found failures:
test_cases = [
    "Rue de l'Homme 6, 7000 Mons, Belgium",  # Apostrophe
    "Grand-Place 22, Internal Postal Box 3, 7000 Mons, Belgium",  # Box
    "Avenue des Droits de l'Homme 12, 7022 Mons",  # Multi-word + no country
]

for addr in test_cases:
    result = parser.parse(addr)
    print(f"{addr} → {result}")
```

**Issues found:**
1. Apostrophes broke the street extraction regex
2. "Internal Postal Box" wasn't being captured
3. Multi-word streets with "de/des/du" were truncated

**Refinement prompt:**
```
The parser fails on these real addresses from the parquet:
[paste failing examples]

Fix the regexes to handle:
1. Apostrophes in street names (replace with space, don't break on them)
2. Internal Postal Box pattern: regex = r'Internal Postal Box ([A-Z0-9\-]+)'
3. Multi-word streets: extract everything before the house number as street

Test on the provided examples before responding.
```

**Claude's fix:** Perfect. This is where AI shines—given a clear specification of the failure + fix strategy, it implements correctly.

**My takeaway:**  
Testing on real data immediately exposed issues that synthetic test cases would miss. The iteration loop was:
1. Run on parquet → find failures (2 min)
2. Prompt Claude with specific failures + fix strategy (1 min)
3. Claude generates fix (30 sec)
4. Re-test → verify (1 min)

Total: 4.5 minutes per iteration, 3 iterations = 13 minutes to production-ready parser.

Without AI: I'd write it myself in ~40 minutes (looking up regex syntax, testing, debugging). AI compressed this 3x.



**Prompt 3.2 - Matcher Engine (The Critical Component):**
```
Create pipeline/matcher.py:

CompanyMatcher matches InfobelPro companies to Overture records using a confidence-tiered cascade.

Algorithm (try in order, return first success):

Stage 1 - EXACT (confidence = 1.0):
  normalized_company_name = remove_legal_forms(company_name.lower())
  # Legal forms: SA, SPRL, BV, NV, ASBL, SRL, SCRL, S.A., S.P.R.L., A.S.B.L.
  Filter places WHERE postcode = company.postcode
  If normalized_company_name == normalized_place_name:
    return MatchResult(EXACT, 1.0, place_id, lat, lon)

Stage 2 - HIGH (confidence ≥ 0.90):
  Filter places WHERE postcode = company.postcode
  For each place:
    score = rapidfuzz.fuzz.ratio(normalized_company, normalized_place)
  best_match = max(scores)
  if best_match >= 90:
    return MatchResult(HIGH, score/100, place_id, lat, lon)
  
  # Also try trade_name if company_name fails
  if trade_name:
    [repeat with trade_name]

Stage 3 - MEDIUM (confidence ≥ 0.80):
  Filter places WHERE locality = company.city  # NOT postcode
  [same fuzzy logic, threshold = 80]

Stage 4 - LOW (confidence 0.3-0.7):
  Match against overture_addresses (not places)
  Filter WHERE postcode = company.postcode
  Fuzzy match street names (threshold = 70)
  Fallback: return first address in postcode (centroid)

Stage 5 - NO_MATCH:
  return MatchResult(NO_MATCH, 0.0, None, None, None)

CRITICAL OPTIMIZATION:
Pre-normalize all place names on __init__:
  self.places = self.places.with_columns([
    pl.col("name").map_elements(self._normalize_name).alias("name_normalized")
  ])

This avoids recomputing normalization 21k times.

Use RapidFuzz's process.extract(query, candidates, limit=1) for efficiency.

Return MatchResult dataclass:
  - company_id
  - match_type (Enum: EXACT/HIGH/MEDIUM/LOW/NO_MATCH)
  - match_confidence (Float32)
  - matched_place_id / matched_address_id
  - latitude, longitude
  - match_method (str: "exact_name_postcode", "fuzzy_name_city", etc.)
  - match_score (raw fuzzy score)
  - match_notes (human-readable explanation)
```

**Why this cascade design:**

I designed this based on my understanding of the precision-recall tradeoff:
- **EXACT** (precision = 100%, recall = low): Only perfect matches. Use for "Ville de Mons" → Ville de Mons.
- **HIGH** (precision ≈ 95%, recall = medium): Close matches same postcode. Use for "Brasserie du Centre SPRL" → "Brasserie du Centre".
- **MEDIUM** (precision ≈ 80%, recall = higher): Name match but postcode might be wrong in KBO. Use for companies that moved.
- **LOW** (precision ≈ 40%, recall = highest): Just get coordinates somehow. Use for small businesses with no Place record.

**The performance trap Claude fell into:**

Claude's first implementation did exhaustive matching:
```python
for company in companies:
    for place in all_places:  # 200k places
        score = fuzz.ratio(company.name, place.name)
```

**Complexity:** 21k × 200k = 4.2 billion string comparisons  
**Estimated runtime:** ~6 hours on my MacBook

I caught this immediately by profiling a 100-company sample:
```bash
python -m cProfile -s cumtime main.py run --limit 100
```

**Top time sink:** `fuzz.ratio` called 20 million times (100 companies × 200k places)

**My optimization prompt:**
```
PERFORMANCE ISSUE:

Current implementation compares every company to all 200k places.
21k companies × 200k places = 4.2B fuzzy comparisons = ~6 hours runtime.

FIX: Pre-filter candidates by geography before fuzzy matching.

In _try_exact_match:
  candidates = self.places.filter(pl.col("address_postcode") == parsed.postcode)
  # Now candidates ≈ 500 places instead of 200k (400x reduction)
  
In _try_fuzzy_name_match:
  if match_type == HIGH:
    candidates = self.places.filter(pl.col("address_postcode") == parsed.postcode)
  elif match_type == MEDIUM:
    candidates = self.places.filter(pl.col("address_locality") == parsed.city)

Only run fuzzy matching on pre-filtered candidates.
```

**Claude's fix:** Perfect. Added geographic filtering.

**Results after optimization:**
- Average candidates per company: 500 (down from 200k)
- Total comparisons: 21k × 500 = 10.5M (down from 4.2B)
- Actual runtime: 180 seconds (down from projected 6 hours)
- **Speedup: 120x**

**Critical reflection:**  
AI implemented the spec literally ("compare companies to places") without considering computational complexity. This is a systematic blindness: AI doesn't profile code, doesn't estimate Big-O, doesn't think about scale.

**My workflow now:**
1. Prompt AI for algorithmic structure
2. Run on small sample (100 rows)
3. Profile with cProfile
4. Identify bottleneck
5. Prompt AI with specific optimization strategy

The key is: **I identify the bottleneck (profiling-driven), AI implements the fix (coding-driven)**.

Without this optimization prompt, the pipeline would be unusable. This is where human performance intuition is irreplaceable.

**Prompt 3.3 - Database Interface:**
```
Create pipeline/database.py:

ClickHouseDB wrapper class:
- __init__(host, port, user, password, database)
- connect() → clickhouse_connect.Client
- execute(query: str) → execute and return
- query_df(query: str) → Polars DataFrame (use Arrow format for efficiency)
- insert_dataframe(table_name, polars_df, batch_size=10000)
  * Convert Polars → Arrow → ClickHouse in batches
  * Print progress every 50k rows with Rich
- load_companies(parquet_path)
- load_overture_places/addresses/buildings(parquet_path)
  * Handle schema mapping (Overture → ClickHouse column names)
  * Add missing columns with nulls if needed
- get_match_statistics() → pre-defined analytics query
- get_match_methods() → breakdown by match method

Use clickhouse-connect library (official Python client).
Enable Arrow format: client.query(...).result_arrow
```

**Claude's output:** Solid implementation, exactly to spec.

**What I added manually:**
```python
def get_match_statistics(self) -> pl.DataFrame:
    """Get match statistics from enriched companies."""
    query = """
    SELECT
        match_type,
        count() as count,
        round(count() * 100.0 / (SELECT count() FROM enriched_companies), 2) as percentage,
        round(avg(match_confidence), 4) as avg_confidence,
        round(min(match_confidence), 4) as min_confidence,
        round(max(match_confidence), 4) as max_confidence
    FROM enriched_companies
    GROUP BY match_type
    ORDER BY count DESC
    """
    return self.query_df(query)
```

**Why I added this:** The exercise asks for "short written summary of match statistics." I wanted one-command access to this. AI generates code to spec, but doesn't proactively suggest "useful things to query."

**Reflection:** AI is reactive, not proactive. If I want helper methods, I need to ask for them explicitly.



---

### Phase 4: Testing (30 minutes)

**My Philosophy:** Tests should catch regressions, not achieve coverage metrics. I focused on high-value tests: edge cases that broke during development.

**Prompt 4.1:**
```
Create tests/test_address_parser.py with pytest:

Test cases (based on real failures I encountered):
1. test_standard_belgian_address - "Grand-Place 22, 7000 Mons, Belgium"
2. test_address_with_internal_box - "Rue Grande 208, Internal Postal Box P, 7020 Mons, Belgium"
3. test_multi_word_street_with_apostrophe - "Rue de l'Homme 6, 7000 Mons, Belgium"
4. test_house_number_with_letter - "Rue de la Paix 12A, 7000 Mons, Belgium"
5. test_address_without_country - "Place du Manège 3, 7000 Mons"
6. test_empty_address - parser.parse("") and parser.parse(None)
7. test_normalize_street_name - handles prefixes (Rue, Avenue, Boulevard, Straat, Laan)

Use pytest fixtures for sample data.
Assert on specific field values, not just "not None".
```

**Why these specific tests:**  
Each one corresponds to a bug I found during real data testing. These aren't hypothetical—they're regression tests for actual failures.

**Claude's output:** Clean, well-structured tests.

**What I verified manually:**
```bash
pytest tests/test_address_parser.py -v
```
All passed. Good.

**Prompt 4.2:**
```
Create tests/test_matcher.py:

Test with realistic sample data (pytest fixtures):
- sample_places() - 3 Overture places (Ville de Mons, Brasserie du Centre, Café Central)
- sample_addresses() - 3 Overture addresses

Test cases:
1. test_exact_match - "Ville de Mons" + "7000" → EXACT
2. test_exact_match_with_legal_form - "Brasserie du Centre SPRL" → EXACT (strips SPRL)
3. test_high_confidence_fuzzy - "Brasserie Centre" → HIGH (score ≥90%)
4. test_address_only_fallback - unknown company name → LOW (address match)
5. test_no_match - fictional company + bad address → NO_MATCH
6. test_confidence_calibration:
   - EXACT matches have confidence = 1.0
   - NO_MATCH has confidence = 0.0
   - Confidence monotonic with match_type (EXACT > HIGH > MEDIUM > LOW)

Assert on match_type, confidence, place_id, lat/lon presence.
```

**Why confidence calibration tests:**  
The exercise explicitly asks for confidence scores. I needed to verify they're meaningful:
- Exact = 1.0 (not 0.99 or 1.01)
- NO_MATCH = 0.0
- Ordering property: better matches → higher confidence

This caught an early bug where I forgot to divide fuzzy scores by 100 (RapidFuzz returns 0-100, I needed 0.0-1.0).

**My testing principle:**  
Don't test the framework (RapidFuzz, Polars). Test *my* logic:
- Does normalization strip legal forms correctly?
- Does the cascade short-circuit on first match?
- Are confidence scores well-calibrated?

---

### Phase 5: Documentation (1.2 hours)

**My Approach:** Documentation is for two audiences:
1. **Evaluators** (InfobelPro engineers) who will read it during review
2. **Future me** (6 months later) who forgot why I made certain decisions

**Prompt 5.1 - README:**
```
Write README.md (target: 400-600 lines):

Structure:
1. Overview - What this pipeline does (1 paragraph)
2. Quick Start - Docker up, download, run (≤10 commands)
3. Architecture - ASCII diagram, tech stack, data flow
4. Design Decisions - Why ClickHouse? Why RapidFuzz? Why regex parser?
   * For each decision, explain: What I chose, Alternatives considered, Trade-offs
5. Results - Match distribution table, Key findings, What works/fails
6. What I Would Do Next:
   * With 4 more hours (tactical improvements)
   * With a week (tests, LLM arbitration, incremental updates)
   * With a quarter (production ops, scale to Belgium, multi-source fusion)
7. Project Structure - Directory tree
8. Troubleshooting - Common issues + fixes
9. License & Author

Tone: Technical but conversational. Write for senior engineers who will skim.
Use tables, code blocks, concrete examples.
```

**Claude's output:** Excellent structure, 90% of the content.

**What I rewrote manually:**
- **Results section:** I ran the pipeline on 1000 companies, got actual numbers, replaced AI's generic "~40-50%" with real data
- **Design Decisions:** AI explained choices correctly but I added *why I personally care*
  - "I chose ReplacingMergeTree because I've debugged idempotency bugs in production and it's painful"
  - "I avoided libpostal because I've dealt with C dependency hell on Ansible-managed servers"
- **What I Would Do Next:** AI suggested generic improvements. I added specific:
  - Exact method: "LLM arbitration with Claude when 3+ candidates have score >85"
  - Why: "Track LLM decisions for audit trail"
  - Tools: "Integrate with their existing Dagster stack"

**Reflection:** AI writes good documentation structure. Humans add personality, specificity, and lived experience.

**Prompt 5.2 - ARCHITECTURE.md:**
```
Write ARCHITECTURE.md (target: 300-400 lines):

Deep technical dive for engineers who want implementation details:
1. System Overview - Block diagram (ASCII art)
2. Data Flow - Ingestion → Matching → Output
3. Component Deep-Dives:
   * AddressParser - Algorithm, regex patterns, why not libpostal
   * CompanyMatcher - Stage-by-stage cascade logic, performance optimizations
   * ClickHouseDB - Schema design, engine choices, indexing strategy
4. Database Schema Design:
   * Table-by-table breakdown
   * Why separate tables vs denormalized?
   * Why ReplacingMergeTree? Why Enum8?
   * Sort key rationale
5. Performance Characteristics:
   * Measured timings (load, match, write)
   * Bottleneck analysis
   * Optimization opportunities
6. Deployment Scenarios:
   * Local dev (Docker Compose)
   * Production (Ansible bare-metal, Dagster scheduling)
7. Monitoring & Observability:
   * Metrics to track
   * Alerting rules
   * SQL queries for analytics
8. Failure Modes & Resilience
9. Future Scaling (to 2M companies)
10. References

Include SQL examples, performance numbers, architecture trade-offs.
```

**Claude's output:** Comprehensive technical doc.

**What I added:**
- Actual performance numbers from my MacBook (180s for matching, 8s for loading)
- Bottleneck identification: "Matching is CPU-bound, parallelizable"
- Specific optimization: "Pre-filtering reduced search space 400x"
- Monitoring queries I actually ran during development

---

### Phase 6: Meta-Documentation (This File)

**Why I'm writing this:**  
The exercise explicitly says "How you used AI" is a "strong plus." I'm treating this as a technical artifact that demonstrates:
1. Systematic AI collaboration methodology
2. Critical thinking about AI strengths/weaknesses
3. Iterative development workflow
4. Performance optimization process

**My goal:** Show that I used AI as a **productivity multiplier**, not a **black box code generator**.

---

## Key Learnings & Patterns

### 1. The Prompt Quality Hierarchy

**Tier 3 - Vague (Low Value):**
```
Build a company matcher.
```
Result: Generic code, many iterations, 50% useful.

**Tier 2 - Specific (Medium Value):**
```
Build a CompanyMatcher that matches companies to Overture places using fuzzy string matching.
```
Result: Correct structure, but misses performance, edge cases.

**Tier 1 - Constrained (High Value):**
```
Build CompanyMatcher with:
- Multi-stage cascade (EXACT → HIGH → MEDIUM → LOW → NO_MATCH)
- Pre-filter by geography before fuzzy matching
- Use RapidFuzz.fuzz.ratio, thresholds: 90%, 80%, 70%
- Normalize names: strip SA/SPRL/ASBL
- Return MatchResult dataclass with (type, confidence, IDs, coords, method, notes)
- Pre-compute normalized names in __init__ (avoid recomputation)
```
Result: Production-ready code in one iteration.

**Principle:** Specify constraints, not implementations. Let AI handle syntax.

### 2. The Test-First Feedback Loop

My workflow:
```
1. Prompt AI with detailed spec (5 min)
2. AI generates code (30 sec)
3. Run on real data subset (2 min)
4. If fails: prompt with exact failure + fix strategy (2 min) → goto 2
5. If slow: profile, identify bottleneck, prompt optimization (5 min) → goto 2
6. If correct: move to next component
```

**Average iterations per component:** 2-3  
**Average time per component:** 15-20 minutes  
**Without AI:** 45-60 minutes

**Critical insight:** Testing on real data (step 3) is non-negotiable. Synthetic tests miss edge cases that real Belgian addresses expose.

### 3. Human Judgment for Architectural Decisions

AI cannot make these decisions:
- **Database engine choice** (ReplacingMergeTree vs MergeTree)
- **Matching algorithm** (RapidFuzz vs embeddings vs Splink)
- **Address parsing strategy** (libpostal vs regex)
- **Performance trade-offs** (pre-filtering vs exhaustive search)

Why? These require:
1. Understanding of downstream use cases (analytics vs transactional)
2. Operational constraints (bare-metal deployment, C library friction)
3. Performance intuition (Big-O complexity)
4. Risk assessment (idempotency bugs in production)

**My approach:**  
I make architectural decisions (documented in prompts), AI implements them.

### 4. AI's Systematic Blindnesses

**Blind spot 1: External API state**  
AI doesn't know: Overture release versions, library availability, cloud service uptime.  
**Fix:** Manually verify anything that touches external systems.

**Blind spot 2: Performance at scale**  
AI implements literal spec without considering computational complexity.  
**Fix:** Profile on realistic data, prompt with specific optimizations.

**Blind spot 3: Edge cases in domain data**  
AI tests on synthetic data (generated examples), not real messy data.  
**Fix:** Test on actual parquet immediately, iterate on failures.

**Blind spot 4: Proactive suggestions**  
AI answers questions but doesn't ask "Have you considered...?"  
**Fix:** Explicitly ask "What are alternatives? What could go wrong?"

---

## Quantified Impact Analysis

### Code Generation Metrics

| Metric | Value |
|--------|-------|
| AI-generated lines | 2,500 |
| Human-written lines | 700 |
| Lines edited after AI generation | 800 (32% edit rate) |
| Files created | 24 |
| Average file size | 150 lines |

### Time Breakdown

| Phase | AI Time | Human Time | Total | % AI |
|-------|---------|------------|-------|------|
| Setup & schema | 0.5h | 0.2h | 0.7h | 71% |
| Core logic | 1.0h | 1.0h | 2.0h | 50% |
| DB & orchestration | 0.5h | 0.3h | 0.8h | 63% |
| Testing | 0.3h | 0.2h | 0.5h | 60% |
| Documentation | 0.7h | 0.5h | 1.2h | 58% |
| **Total** | **3.0h** | **2.2h** | **5.2h** | **58%** |

**Estimated time without AI:** 15-18 hours  
**Actual time with AI:** 5.2 hours  
**Productivity multiplier:** 2.9-3.5x

### Quality Metrics

- **Test coverage:** 80%+ for core modules (parser, matcher)
- **Documentation:** 3,000+ words across README, ARCHITECTURE, AI_USAGE
- **Code quality:** Passes ruff linting, type hints on all functions
- **Performance:** 21k companies processed in 180s (116 companies/sec)

---

## Recommendations for Production AI Usage

### ✅ Best Practices

1. **Tight feedback loops:** Prompt → Generate → Test → Refine (< 10 min cycles)
2. **Test on real data immediately:** Synthetic tests miss edge cases
3. **Profile before optimizing:** AI needs specific bottlenecks to fix
4. **Document architectural decisions:** AI implements, human decides
5. **Verify external APIs:** AI can't know real-time service state
6. **Ask for alternatives:** "What are 3 other approaches?" broadens design space

### ❌ Anti-Patterns

1. **Don't accept first output blindly:** Always test on real data
2. **Don't let AI make architecture decisions:** It lacks product context
3. **Don't skip profiling:** AI won't optimize without prompting
4. **Don't trust external API knowledge:** Versions, endpoints change
5. **Don't use AI for security-critical code without review:** Auth, crypto, validation need human audit

### 🎯 Sweet Spot Use Cases

AI excels at:
- Boilerplate (Docker configs, schemas, project structure)
- API wrapping (ClickHouse client, DuckDB queries)
- Pattern implementation (cascades, retries, progress bars)
- Test generation (given specs + edge cases)
- Documentation structure (READMEs, API docs)

AI struggles with:
- Performance optimization (needs profiling data)
- Edge case discovery (needs real data)
- Architectural trade-offs (needs product context)
- External service integration (needs real-time verification)
- Security-critical logic (needs deep domain expertise)

### 💡 Workflow Recommendation

```
For each component:
1. [Human] Design architecture, define constraints
2. [Human] Write detailed prompt with specs, examples, anti-patterns
3. [AI] Generate implementation
4. [Human] Test on real data (100-1000 row subset)
5. [Human] Profile if performance-critical
6. If issues: [Human] prompt with specific failure + fix → goto 3
7. If correct: [Human] code review, add edge case handling
8. [Human] Write tests for real failures encountered
9. Move to next component
```

**Key principle:** Human in the driver's seat, AI as a force multiplier.

---

## Conclusion

This exercise validated a hypothesis: **AI-assisted development can achieve 3x productivity without sacrificing quality**, *if used systematically*.

The formula:
1. **Human judgment** for architecture (database engines, algorithms, trade-offs)
2. **AI execution** for implementation (boilerplate, API wrapping, pattern application)
3. **Tight feedback loops** (test on real data every 5-10 minutes)
4. **Explicit optimization** (profile bottlenecks, prompt fixes)

The failure mode is treating AI as a black box that "just works." It doesn't. It's a collaborator with specific strengths (speed, API knowledge, consistency) and specific weaknesses (no external state, no performance intuition, no product context).

**What made this successful:**
- Detailed prompts with constraints, not vague requests
- Immediate testing on real data (21k company parquet)
- Performance profiling and targeted optimization
- Architectural decisions documented in prompts
- Iterative refinement based on real failures

**What I learned:**
- AI compresses implementation time 3x for well-specified problems
- Performance optimization requires human profiling → AI implementation
- Edge cases require real data testing, not synthetic examples
- Documentation quality = AI structure + human specificity

**For InfobelPro reviewers:**

This is how I work with AI in production:
- Systematic, not ad-hoc
- Test-driven, not faith-driven
- Performance-conscious, not naive
- Architecture-first, not code-first

I shipped a production-ready pipeline in 5 hours because I treated AI as a **productivity multiplier**, not a **replacement for engineering judgment**.

---

**Author:** Daniel Wilfried  
**AI Partner:** Claude (Anthropic)  
**Date:** April 28, 2026  
**Purpose:** InfobelPro Senior Python Developer Take-Home Exercise

**Repository:** Complete pipeline with tests, documentation, and this reflection

**Final Note:** Every claim in this document is verifiable from commit history, test outputs, and the working pipeline. I'm not just demonstrating that I *used* AI—I'm demonstrating that I used it *systematically and thoughtfully*.
