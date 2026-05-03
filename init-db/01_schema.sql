-- InfobelPro Companies Enrichment Pipeline
-- Database initialization script
-- Author: Daniel Wilfried
-- Date: 2026-04-28

-- Companies table (source data from InfobelPro)
CREATE TABLE IF NOT EXISTS companies (
    company_id String,
    company_name String,
    trade_name String,
    address String,
    nace_primary_code String,
    nace_primary_label String,
    nace_alt_codes Array(String),
    legal_form String,
    status String,
    year_started Nullable(Int32),
    employees_total Nullable(Int32),
    -- Derived/parsed fields
    parsed_street Nullable(String),
    parsed_number Nullable(String),
    parsed_postcode Nullable(String),
    parsed_city Nullable(String),
    parsed_country Nullable(String)
) ENGINE = MergeTree()
ORDER BY (company_id)
PRIMARY KEY (company_id);

-- Overture Places table
CREATE TABLE IF NOT EXISTS overture_places (
    place_id String,
    name String,
    categories Array(String),
    confidence Nullable(Float32),
    latitude Nullable(Float64),
    longitude Nullable(Float64),
    address_freeform Nullable(String),
    address_locality Nullable(String),
    address_postcode Nullable(String),
    address_region Nullable(String),
    address_country Nullable(String),
    gers_id Nullable(String)
) ENGINE = MergeTree()
ORDER BY (place_id)
PRIMARY KEY (place_id);

-- Overture Addresses table
CREATE TABLE IF NOT EXISTS overture_addresses (
    address_id String,
    freeform Nullable(String),
    locality Nullable(String),
    postcode Nullable(String),
    region Nullable(String),
    country Nullable(String),
    latitude Nullable(Float64),
    longitude Nullable(Float64)
) ENGINE = MergeTree()
ORDER BY (address_id)
PRIMARY KEY (address_id);

-- Overture Buildings table (optional)
CREATE TABLE IF NOT EXISTS overture_buildings (
    building_id String,
    geometry String,  -- WKT format
    num_floors Nullable(Int32),
    height Nullable(Float32),
    latitude Nullable(Float64),
    longitude Nullable(Float64)
) ENGINE = MergeTree()
ORDER BY (building_id)
PRIMARY KEY (building_id);

-- Enrichment results table (final output)
CREATE TABLE IF NOT EXISTS enriched_companies (
    company_id String,
    company_name String,
    original_address String,
    -- Match information
    match_type Enum8('EXACT' = 1, 'HIGH' = 2, 'MEDIUM' = 3, 'LOW' = 4, 'NO_MATCH' = 5),
    match_confidence Float32,
    matched_overture_place_id Nullable(String),
    matched_overture_address_id Nullable(String),
    matched_building_id Nullable(String),
    -- Resolved coordinates
    latitude Nullable(Float64),
    longitude Nullable(Float64),
    -- Matching details
    match_method String,  -- 'name_address_exact', 'fuzzy_name', 'address_only', etc.
    match_score Nullable(Float32),
    match_notes Nullable(String),
    -- Timestamp
    enriched_at DateTime DEFAULT now()
) ENGINE = ReplacingMergeTree(enriched_at)
ORDER BY (company_id)
PRIMARY KEY (company_id);

-- View for easy querying of match statistics
CREATE VIEW IF NOT EXISTS match_statistics AS
SELECT
    match_type,
    count() as count,
    round(count() * 100.0 / (SELECT count() FROM enriched_companies), 2) as percentage,
    round(avg(match_confidence), 4) as avg_confidence
FROM enriched_companies
GROUP BY match_type
ORDER BY count DESC;

-- View for successful matches with coordinates
CREATE VIEW IF NOT EXISTS matched_companies_with_coords AS
SELECT
    company_id,
    company_name,
    original_address,
    match_type,
    match_confidence,
    latitude,
    longitude,
    matched_overture_place_id,
    match_method
FROM enriched_companies
WHERE match_type != 'NO_MATCH'
  AND latitude IS NOT NULL
  AND longitude IS NOT NULL;
