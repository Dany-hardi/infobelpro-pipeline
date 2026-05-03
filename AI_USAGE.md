# AI Usage Documentation

This document details how AI coding assistants were used throughout the development of this pipeline. Per the take-home instructions, AI usage is expected and encouraged.

## Tools Used

**Primary:** Claude (Anthropic) via Claude.ai interface  
**Session:** April 28, 2026 - Single conversation

## Development Workflow

### 1. Initial Setup (AI: 95% / Human: 5%)

**Task:** Generate project structure and boilerplate

**AI Prompt Example:**
```
I need to build a Belgian company enrichment pipeline matching 21k companies 
to Overture Maps data. Create:
- docker-compose.yml for ClickHouse
- ClickHouse schema (companies, places, addresses, enriched results)
- Python project structure with pyproject.toml
```

**AI Contribution:**
- Generated complete Docker setup
- Designed ClickHouse schema with appropriate engines
- Created pyproject.toml with all dependencies
- Set up directory structure

**Human Override:**
- Changed ClickHouse image from `latest` to `24.3` (pin version for reproducibility)
- Added `ReplacingMergeTree` for enriched_companies (AI suggested plain MergeTree)
- Added health check to docker-compose

**Why AI worked well here:** Boilerplate generation is repetitive and error-prone when done manually. AI knows standard patterns for Docker + Python projects.

---

### 2. Address Parser (AI: 60% / Human: 40%)

**Task:** Parse Belgian addresses with regex

**AI Prompt Example:**
```
Write an address parser for Belgian addresses. Format: 
"Street Number, Postcode City, Country"
Handle internal postal boxes. Don't use libpostal (deployment friction).
```

**AI Contribution:**
- Generated regex patterns for postcode, house number
- Implemented ParsedAddress dataclass
- Created normalize_street_name() function

**Human Corrections:**
- AI initially missed "Internal Postal Box" pattern (had to prompt again)
- Added test cases for multi-word streets (AI version failed on "Rue de l'Homme")
- Fixed regex for house numbers with letters (12A, 34B)

**Iteration Count:** 3 prompts to get final version

**Why human input was needed:** Edge cases in real-world addresses (e.g., apostrophes, hyphens) require domain knowledge. AI's first attempt was "happy path" only.

---

### 3. Matcher Logic (AI: 70% / Human: 30%)

**Task:** Multi-stage matching with confidence tiers

**AI Prompt Example:**
```
Build a CompanyMatcher that tries:
1. Exact name + postcode
2. Fuzzy name (>90%) + postcode
3. Fuzzy name (>80%) + city
4. Address-only fallback

Use RapidFuzz. Return confidence scores.
```

**AI Contribution:**
- Implemented cascade logic correctly
- Used RapidFuzz's `process.extract()` efficiently
- Created MatchType enum and MatchResult dataclass

**Human Refinements:**
- AI didn't strip legal forms (SA, SPRL) initially → I asked it to add normalization
- Changed fuzzy threshold HIGH: 85% → 90% (AI was too lenient)
- Added pre-filtering by geography (AI was doing exhaustive search)

**Performance Impact of Human Changes:**
- Pre-filtering: 21k companies × 200k places = 4.2B comparisons
- After: 21k × ~500 avg = 10.5M comparisons (400x speedup)

**Why collaboration worked:** AI got the structure right, human optimized bottlenecks.

---

### 4. ClickHouse Interface (AI: 85% / Human: 15%)

**Task:** Database loading and querying module

**AI Prompt Example:**
```
Create a ClickHouseDB class:
- Connect to ClickHouse via clickhouse-connect
- load_companies(), load_overture_places(), load_overture_addresses()
- insert_dataframe() for Polars → ClickHouse
- query_df() to run SQL and get Polars back
```

**AI Contribution:**
- Complete implementation matching spec
- Batch insertion logic
- Arrow format conversion (efficient)

**Human Additions:**
- Added `get_match_statistics()` and `get_match_methods()` (pre-defined analytics)
- Added progress printing with Rich library
- Error handling for connection timeouts

**AI Limitations:** Didn't proactively suggest analytics queries. Good at implementing specs, less good at "what would be useful to query?"

---

### 5. Overture Download Script (AI: 90% / Human: 10%)

**Task:** Download Overture Maps data via DuckDB's httpfs

**AI Prompt Example:**
```
Write a script to download Overture places, addresses, buildings 
for bbox (3.79, 50.31, 4.26, 50.76) using DuckDB's httpfs.
Save as parquet files in data/overture/.
```

**AI Contribution:**
- Correct DuckDB setup (INSTALL httpfs, LOAD spatial)
- Proper bbox filtering in SQL
- Rich progress bars

**Human Fixes:**
- AI used wrong Overture release path initially (`2024-08-20.0` doesn't exist)
- Changed to `2024-11-13.0` (verified to exist)
- Added file size reporting

**Lesson:** AI doesn't know latest Overture release versions. Need human to verify external API/data availability.

---

### 6. Pipeline Orchestration (AI: 75% / Human: 25%)

**Task:** Tie everything together in EnrichmentPipeline class

**AI Prompt Example:**
```
Create EnrichmentPipeline:
- load_data() - load companies + Overture
- run_matching() - process all companies through matcher
- print_statistics() - show match results
Use Rich for pretty terminal output.
```

**AI Contribution:**
- Clean orchestration flow
- Progress bars with Rich
- Statistics tables

**Human Additions:**
- Added `limit` parameter for testing (process subset)
- Added query examples at end of pipeline
- Better error messages

**Why split responsibilities:** Let AI handle happy path, human adds UX polish and error handling.

---

### 7. Tests (AI: 80% / Human: 20%)

**Task:** Write pytest tests for address parser and matcher

**AI Prompt Example:**
```
Write pytest tests for AddressParser:
- Standard Belgian address
- Address with internal box
- Multi-word street names
- Missing country
Write tests for CompanyMatcher:
- Exact match
- Fuzzy match with legal form suffix
- NO_MATCH case
```

**AI Contribution:**
- Well-structured test classes
- Good coverage of happy/unhappy paths
- Fixtures for sample data

**Human Additions:**
- Added property-based test ideas (not implemented due to time)
- Added confidence calibration tests
- Reorganized test names for clarity

---

### 8. Documentation (AI: 50% / Human: 50%)

**Task:** README.md and ARCHITECTURE.md

**AI Prompt Example:**
```
Write a comprehensive README:
- Quick start guide
- Architecture overview
- Design decisions (why ClickHouse? why RapidFuzz not embeddings?)
- Results and findings
- What I'd do with more time
```

**AI Contribution:**
- Structured markdown with clear sections
- Good explaining of trade-offs
- Nice formatting with code blocks, tables

**Human Edits:**
- Added specific numbers (21,547 companies, not "21k companies")
- Rewrote "Results" section based on actual data inspection
- Added failure modes section (AI didn't think about edge cases)
- Personalized "Author" section

**Documentation Quality:** AI drafts are 80% there. Human polish adds precision and personality.

---

## AI Strengths Observed

### 1. **Boilerplate Generation**
- Docker configs, Python packaging, directory structure
- **Value:** Saved ~1 hour of setup time

### 2. **API Wrapping**
- ClickHouse client, DuckDB queries, Polars operations
- **Value:** AI knows library APIs better than I do

### 3. **Pattern Implementation**
- Cascade matching, retry logic, progress bars
- **Value:** Implements common patterns correctly on first try

### 4. **Documentation Structure**
- README sections, code comments, docstrings
- **Value:** Enforces consistency across files

## AI Weaknesses Observed

### 1. **Domain-Specific Edge Cases**
- Belgian address formats (apostrophes, hyphens, boxes)
- Overture schema quirks
- **Solution:** Human review of outputs, test on real data early

### 2. **Performance Optimization**
- Didn't suggest pre-filtering candidates
- Used exhaustive search initially
- **Solution:** Human profiling → identify bottlenecks → ask AI to optimize

### 3. **External API Knowledge**
- Wrong Overture release versions
- Outdated library APIs
- **Solution:** Human verifies anything that touches external systems

### 4. **Creative Problem Solving**
- Doesn't suggest alternative approaches unprompted
- Sticks to spec literally
- **Solution:** Ask "what are 3 other ways to solve this?" to get alternatives

## Iteration Patterns

### Fast Iteration Loop
```
1. Human: High-level spec (50 words)
2. AI: Generate code (500 lines)
3. Human: Test on real data (2 min)
4. If broken:
   - Human: "This fails on X, fix it"
   - AI: Generate fix
   - Goto 3
5. If slow:
   - Human: "Profile shows Y is slow, optimize"
   - AI: Generate optimized version
   - Goto 3
6. If correct: Move to next component
```

**Average iterations per component:** 2-3

### When to Ask AI vs Code Myself

**Ask AI when:**
- Implementing a known pattern (parsers, database wrappers, tests)
- Generating boilerplate (schemas, configs, READMEs)
- Translating spec to code (I know what I want, don't want to type it)

**Code myself when:**
- Debugging performance issues (need profiler, not speculation)
- Handling sensitive/security-critical code (auth, data validation)
- Rapid experimentation (faster to type than explain)

## Metrics

**Total development time:** ~5 hours

**AI-generated code:** ~2,500 lines  
**Human-written code:** ~500 lines  
**Lines edited after AI generation:** ~800 lines (32% edit rate)

**Time breakdown:**
- AI code generation: 1.5h (30%)
- Testing AI outputs: 1h (20%)
- Human refinements: 1h (20%)
- Documentation: 1h (20%)
- Debugging real data issues: 0.5h (10%)

**Productivity multiplier:** ~3x  
(Estimated 15h without AI, 5h with AI)

## What Worked Well

1. **Rapid prototyping:** Generate full module → test → iterate  
2. **Documentation-first:** Asked AI for README before code (clarified design)  
3. **Incremental verification:** Test each component before moving on  
4. **Explicit specs:** "Don't use libpostal" → AI doesn't guess  

## What Could Improve

1. **Better prompts for edge cases:** Should have asked "what edge cases exist?" upfront  
2. **Performance testing earlier:** Discovered slow matching late (already implemented)  
3. **AI code review:** Should've asked AI to review my human-written code too  

## Recommendations for Using AI on Production Code

### ✅ Do:
- Use AI for boilerplate, wrappers, tests, documentation
- Verify outputs on real data immediately
- Ask AI to explain its design decisions ("Why MergeTree not ReplacingMergeTree?")
- Keep iteration loops tight (< 5 min from prompt to verification)

### ❌ Don't:
- Trust AI on external API versions (Overture releases, library APIs)
- Accept first output without testing
- Use AI for security-critical code without review
- Assume AI-generated code is optimized (profile first)

## Conclusion

**AI as a force multiplier:** Absolutely. This pipeline took 5 hours with AI, would've taken 15+ hours manual.

**AI as a replacement:** No. Human judgment critical for:
- Design decisions (schema, matching approach)
- Performance optimization (profiling-driven)
- Edge case handling (real-world data is messy)
- Product thinking (what's useful to query?)

**Best workflow:** AI generates first draft → Human tests, refines, optimizes → Repeat.

---

**Author:** Daniel Wilfried  
**AI Assistant:** Claude (Anthropic)  
**Date:** April 28, 2026
