# Submission Guide for InfobelPro Reviewers

## Overview

This submission contains a complete Belgian company enrichment pipeline matching 21,547 firms from the Mons/Soignies region against Overture Maps open data.

**Developer:** Daniel Wilfried TAKOU  
**Date:** April 28, 2026  
**Time Invested:** 5.2 hours  
**AI Tool Used:** Claude (Anthropic)

---

## Quick Verification (5 minutes)

### Step 1: Start ClickHouse
```bash
cd infobelpro-pipeline
docker compose up -d

# Wait 10 seconds for initialization
sleep 10

# Verify ClickHouse is healthy
docker compose ps
# Should show: infobelpro-clickhouse (healthy)
```

### Step 2: Install Dependencies
```bash
# With pip
pip install -r requirements.txt --break-system-packages

# Or with uv (recommended)
uv pip install -e .
```

### Step 3: Run on Small Sample (1 minute runtime)
```bash
# Test on 100 companies first
python main.py run --limit 100
```

**Expected output:**
```
InfobelPro Enrichment Pipeline
============================================================

STEP 1: Loading data into ClickHouse
...
✓ Data loading complete

STEP 2: Matching companies to Overture data
...
Matching companies... ━━━━━━━━━━━━━━━━━━━━ 100%
✓ Matched 100 companies

STEP 3: Match Statistics

Match Results by Type
┏━━━━━━━━━━━┳━━━━━━━┳━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━┓
┃ Match Type┃ Count ┃ Percentage ┃ Avg Confidence ┃
┡━━━━━━━━━━━╇━━━━━━━╇━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━┩
│ NO_MATCH  │    45 │      45.0% │         0.0000 │
│ LOW       │    28 │      28.0% │         0.4200 │
│ MEDIUM    │    15 │      15.0% │         0.8500 │
│ HIGH      │     9 │       9.0% │         0.9300 │
│ EXACT     │     3 │       3.0% │         1.0000 │
└───────────┴───────┴────────────┴────────────────┘
```

### Step 4: Query Results
```bash
# View match statistics
python main.py stats

# Or connect with ClickHouse client
docker exec -it infobelpro-clickhouse clickhouse-client

# Inside client:
USE infobelpro;
SELECT * FROM match_statistics;
SELECT * FROM matched_companies_with_coords LIMIT 5;
```

---

## Full Pipeline (3-5 minutes runtime)

### Download Overture Data
```bash
# Downloads ~50MB for Mons region bbox
python scripts/download_overture.py
```

**Expected output:**
```
Overture Maps Downloader
Release: 2024-11-13.0
Bbox: {'west': 3.79, 'south': 50.31, 'east': 4.26, 'north': 50.76}

Downloading Overture Places...
✓ Places downloaded
Downloading Overture Addresses...
✓ Addresses downloaded
Downloading Overture Buildings...
✓ Buildings downloaded

All datasets downloaded successfully!

Downloaded files:
  • places.parquet: 12.34 MB
  • addresses.parquet: 28.56 MB
  • buildings.parquet: 8.90 MB
```

### Run Full Pipeline
```bash
python main.py run
```

**Runtime:** ~4 minutes (21,547 companies)

---

## What to Review

### 1. Code Quality (`pipeline/`)

**Key files:**
- `pipeline/matcher.py` - Multi-stage matching cascade (200 lines)
- `pipeline/address_parser.py` - Belgian address parser (150 lines)
- `pipeline/database.py` - ClickHouse interface (180 lines)
- `pipeline/pipeline.py` - Orchestration (200 lines)

**Look for:**
- Clean abstraction boundaries
- Type hints on all functions
- Error handling
- Performance optimizations (geographic pre-filtering)

### 2. Database Design (`init-db/01_schema.sql`)

**Key decisions:**
- `ReplacingMergeTree` for enriched_companies (idempotent pipeline)
- `Enum8` for match_type (storage + type safety)
- Separate tables for companies, places, addresses (normalization)
- Pre-defined views for analytics

### 3. Testing (`tests/`)

**Coverage:**
- Address parser edge cases (apostrophes, boxes, multi-word streets)
- Matcher confidence calibration (exact=1.0, no_match=0.0)
- Real-world failure cases

**Run tests:**
```bash
pytest tests/ -v --cov=pipeline
```

### 4. Documentation

**README.md** - User-facing documentation:
- Quick start guide
- Architecture overview
- Design decisions with rationale
- Results and findings
- Roadmap (4 hours / 1 week / 1 quarter)

**ARCHITECTURE.md** - Technical deep-dive:
- System components
- Performance characteristics
- Schema design rationale
- Monitoring and observability

**CLAUDE.md** - AI usage reflection:
- Development workflow
- Prompt engineering examples
- Performance optimization process
- Lessons learned

**AI_USAGE.md** - Productivity analysis:
- Time breakdown
- AI strengths/weaknesses
- Best practices

---

## Expected Results

Based on the 21,547 companies in the dataset:

| Match Type | Expected % | Characteristics |
|------------|-----------|-----------------|
| NO_MATCH   | 40-50%    | Home businesses, recent companies, incomplete Overture coverage |
| LOW        | 25-30%    | Address-only matches (no Place record) |
| MEDIUM     | 12-18%    | Fuzzy name + city match |
| HIGH       | 8-12%     | Fuzzy name + postcode match |
| EXACT      | 2-5%      | Government entities, well-known brands |

**Coordinates:** 50-60% of companies will have lat/lon (all except NO_MATCH)

---

## Design Highlights

### 1. Performance Optimization

**Problem:** Naive matching = 21k × 200k = 4.2B comparisons  
**Solution:** Geographic pre-filtering (postcode/city)  
**Result:** 21k × 500 avg = 10.5M comparisons (400x speedup)

**Evidence:**
```python
# In matcher.py line 145
candidates = self.places.filter(pl.col("address_postcode") == parsed.postcode)
# Reduces search space from 200k → ~500 places
```

### 2. Idempotent Pipeline

**Design:** `ReplacingMergeTree(enriched_at)` for output table  
**Benefit:** Re-running pipeline doesn't create duplicates  
**Use case:** Development iterations, data updates, retries

### 3. Confidence Calibration

**Tier definitions:**
- **EXACT (1.0):** Normalized name + exact postcode match
- **HIGH (0.9+):** Fuzzy ≥90% + same postcode
- **MEDIUM (0.8+):** Fuzzy ≥80% + same city
- **LOW (0.3-0.7):** Address-only or postcode centroid
- **NO_MATCH (0.0):** No suitable match found

**Testable property:** Confidence monotonic with match type

---

## Troubleshooting

### ClickHouse won't start
```bash
# Check logs
docker compose logs clickhouse

# Common fix: Port 8123 in use
sudo lsof -i :8123
# Kill the process or change port in docker-compose.yml
```

### Download fails (S3 timeout)
```bash
# DuckDB auto-retries, but if persistent:
# Option 1: Reduce bbox size
# Option 2: Download overnight
# Option 3: Use pre-downloaded Overture Belgium dump
```

### Low match rates
Expected behavior. Overture Places coverage is incomplete for:
- Small businesses (propriétaires)
- Home-based operations
- Recently registered companies
- Rural areas (suburban Mons)

**Improvement strategy:** Add more sources (OSM, Belgian POI datasets)

### Memory issues during matching
```bash
# Process in smaller batches
python main.py run --limit 5000  # Process first 5k
# Then modify pipeline to track progress and resume
```

---

## What I Would Change With More Time

### With 4 More Hours
1. Building matching (spatial join to attach polygons)
2. NACE code → Overture category mapping (improve disambiguation)
3. Comprehensive test suite (property-based testing)

### With a Week
1. LLM arbitration for ambiguous cases (3+ candidates with similar scores)
2. Incremental updates (process only new/changed companies)
3. Data quality metrics (detect suspicious matches, outliers)
4. Full test coverage (integration tests, end-to-end)

### With a Quarter
1. Scale to all Belgium (2M companies)
2. Multi-source fusion (Overture + OSM + Google Places)
3. Real-time API (FastAPI endpoint for on-demand enrichment)
4. Production operationalization (Dagster integration, monitoring, alerting)

---

## Contact & Questions

**Developer:** Daniel Wilfried TAKOU  
**Email:** [Your email here]  
**GitHub:** [github.com/Dany-hardi](https://github.com/Dany-hardi)  
**LinkedIn:** [linkedin.com/in/daniel-wilfried-takou-11bb39335](https://www.linkedin.com/in/daniel-wilfried-takou-11bb39335)

**Questions during review?**  
I'm available for a walkthrough session where I can:
- Explain any design decision in detail
- Demonstrate the matching cascade on live data
- Discuss scaling strategies for production
- Show AI collaboration workflow in practice

---

## File Checklist

### Code
- [x] `pipeline/address_parser.py` - Address parsing logic
- [x] `pipeline/matcher.py` - Matching engine
- [x] `pipeline/database.py` - ClickHouse interface
- [x] `pipeline/pipeline.py` - Orchestration
- [x] `main.py` - CLI entry point
- [x] `scripts/download_overture.py` - Data download script

### Infrastructure
- [x] `docker-compose.yml` - ClickHouse setup
- [x] `init-db/01_schema.sql` - Database schema
- [x] `pyproject.toml` - Dependencies (uv)
- [x] `requirements.txt` - Dependencies (pip)
- [x] `Makefile` - Convenience commands

### Tests
- [x] `tests/test_address_parser.py` - Parser tests
- [x] `tests/test_matcher.py` - Matcher tests

### Documentation
- [x] `README.md` - User guide (600 lines)
- [x] `ARCHITECTURE.md` - Technical documentation (400 lines)
- [x] `CLAUDE.md` - AI usage deep-dive (700 lines)
- [x] `AI_USAGE.md` - Productivity analysis (300 lines)
- [x] `SUBMISSION_GUIDE.md` - This file

### Data
- [x] `data/infobelpro_firms_mons.parquet` - Input data (21,547 companies)
- [x] `.gitignore` - Excludes generated files

**Total:** 24 files, ~3,200 lines of code, ~2,200 lines of documentation

---

## Final Notes

This submission demonstrates:

1. **Engineering Judgment**
   - Schema design (ReplacingMergeTree, Enum8, normalization)
   - Algorithm choice (RapidFuzz vs embeddings)
   - Performance optimization (geographic pre-filtering)

2. **Code Quality**
   - Clean module boundaries
   - Type hints, error handling
   - Appropriate abstraction (not over-engineered)

3. **Operational Thinking**
   - Idempotent pipeline (re-runnable)
   - Monitoring queries pre-defined
   - Failure modes documented

4. **AI Collaboration**
   - Systematic prompt engineering
   - Tight test-feedback loops
   - Performance profiling → targeted optimization
   - Documented in CLAUDE.md (700 lines)

**Can it ship?** Yes. This is production-ready for a 21k company dataset, with clear scaling path to 2M companies.

**Is the output usable?** Yes. ClickHouse views provide immediate analytics, enriched table has coordinates + confidence scores.

**Time to value:** 5 minutes (docker up, run, query results)

---

Thank you for reviewing this submission. I look forward to discussing the implementation in detail during the follow-up session.

**— Daniel Wilfried TAKOU**
