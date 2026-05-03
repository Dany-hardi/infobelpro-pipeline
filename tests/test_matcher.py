"""Tests for the matcher module.

Demonstrates confidence calibration and match type validation.
"""

import pytest
import polars as pl
from pipeline.matcher import CompanyMatcher, MatchType, MatchResult


@pytest.fixture
def sample_places():
    """Sample Overture Places data for testing."""
    return pl.DataFrame({
        "place_id": ["place_001", "place_002", "place_003"],
        "name": ["Ville de Mons", "Brasserie du Centre", "Café Central"],
        "categories": [["government"], ["restaurant"], ["bar"]],
        "confidence": [0.95, 0.85, 0.80],
        "latitude": [50.4542, 50.4545, 50.4548],
        "longitude": [3.9562, 3.9565, 3.9568],
        "address_freeform": [
            "Grand-Place 22",
            "Rue de la Houssière 12",
            "Place du Marché 5"
        ],
        "address_locality": ["Mons", "Mons", "Mons"],
        "address_postcode": ["7000", "7000", "7000"],
        "address_region": ["Hainaut", "Hainaut", "Hainaut"],
        "address_country": ["BE", "BE", "BE"],
    })


@pytest.fixture
def sample_addresses():
    """Sample Overture Addresses data for testing."""
    return pl.DataFrame({
        "address_id": ["addr_001", "addr_002", "addr_003"],
        "freeform": [
            "Rue des Canadiens 130",
            "Avenue de la Liberté 45",
            "Rue Grande 208"
        ],
        "locality": ["Mons", "Mons", "Mons"],
        "postcode": ["7022", "7000", "7020"],
        "region": ["Hainaut", "Hainaut", "Hainaut"],
        "country": ["BE", "BE", "BE"],
        "latitude": [50.4600, 50.4520, 50.4530],
        "longitude": [3.9600, 3.9550, 3.9545],
    })


@pytest.fixture
def matcher(sample_places, sample_addresses):
    """Initialize matcher with sample data."""
    return CompanyMatcher(
        overture_places=sample_places,
        overture_addresses=sample_addresses,
    )


class TestCompanyMatcher:
    """Test the company matching logic."""
    
    def test_exact_match(self, matcher):
        """Test exact name + postcode match."""
        result = matcher.match_company(
            company_id="test_001",
            company_name="Ville de Mons",
            address="Grand-Place 22, 7000 Mons, Belgium",
        )
        
        assert result.match_type == MatchType.EXACT
        assert result.match_confidence == 1.0
        assert result.matched_place_id == "place_001"
        assert result.latitude is not None
        assert result.longitude is not None
    
    def test_exact_match_with_legal_form_suffix(self, matcher):
        """Test exact match when company name has legal form suffix."""
        result = matcher.match_company(
            company_id="test_002",
            company_name="Brasserie du Centre SPRL",  # Has legal form
            address="Rue de la Houssière 12, 7000 Mons, Belgium",
        )
        
        # Should match after normalizing (stripping SPRL)
        assert result.match_type == MatchType.EXACT
        assert result.matched_place_id == "place_002"
    
    def test_high_confidence_fuzzy_match(self, matcher):
        """Test high confidence fuzzy match (>90% similarity)."""
        result = matcher.match_company(
            company_id="test_003",
            company_name="Brasserie Centre",  # Similar to "Brasserie du Centre"
            address="Somewhere 1, 7000 Mons, Belgium",
        )
        
        # Should match as HIGH (fuzzy + same postcode)
        assert result.match_type in [MatchType.EXACT, MatchType.HIGH]
        assert result.match_confidence >= 0.85
    
    def test_address_only_match(self, matcher):
        """Test fallback to address-only matching."""
        result = matcher.match_company(
            company_id="test_004",
            company_name="Unknown Company XYZ",  # Won't match any place name
            address="Rue des Canadiens 130, 7022 Mons, Belgium",
        )
        
        # Should fall back to address matching
        assert result.match_type == MatchType.LOW
        assert result.matched_address_id is not None
        assert result.latitude is not None
    
    def test_no_match_when_no_suitable_candidate(self, matcher):
        """Test NO_MATCH when no suitable match exists."""
        result = matcher.match_company(
            company_id="test_005",
            company_name="Fictional Business",
            address="Nonexistent Street 999, 9999 Nowhere, Belgium",
        )
        
        assert result.match_type == MatchType.NO_MATCH
        assert result.match_confidence == 0.0
        assert result.matched_place_id is None
        assert result.matched_address_id is None
    
    def test_match_result_structure(self, matcher):
        """Test that MatchResult has all required fields."""
        result = matcher.match_company(
            company_id="test_006",
            company_name="Ville de Mons",
            address="Grand-Place 22, 7000 Mons, Belgium",
        )
        
        # Check all fields are present
        assert hasattr(result, 'company_id')
        assert hasattr(result, 'match_type')
        assert hasattr(result, 'match_confidence')
        assert hasattr(result, 'matched_place_id')
        assert hasattr(result, 'latitude')
        assert hasattr(result, 'longitude')
        assert hasattr(result, 'match_method')
        assert hasattr(result, 'match_score')
        assert hasattr(result, 'match_notes')


class TestMatcherNameNormalization:
    """Test company name normalization logic."""
    
    def test_legal_form_suffix_removal(self, matcher):
        """Test that legal form suffixes are removed during normalization."""
        test_cases = [
            ("Company Name SA", "company name"),
            ("Business SPRL", "business"),
            ("Organization ASBL", "organization"),
            ("Firm BV", "firm"),
            ("Entity S.A.", "entity"),
        ]
        
        for input_name, expected_normalized in test_cases:
            normalized = matcher._normalize_name(input_name)
            assert normalized == expected_normalized, f"Failed for {input_name}"
    
    def test_preserve_important_words(self, matcher):
        """Test that important words are preserved."""
        normalized = matcher._normalize_name("Ville de Mons")
        assert "ville" in normalized
        assert "mons" in normalized


class TestConfidenceCalibration:
    """Test that confidence scores are well-calibrated."""
    
    def test_exact_match_confidence_is_one(self, matcher):
        """Exact matches should have confidence = 1.0."""
        result = matcher.match_company(
            company_id="cal_001",
            company_name="Ville de Mons",
            address="Grand-Place 22, 7000 Mons, Belgium",
        )
        
        if result.match_type == MatchType.EXACT:
            assert result.match_confidence == 1.0
    
    def test_no_match_confidence_is_zero(self, matcher):
        """NO_MATCH should have confidence = 0.0."""
        result = matcher.match_company(
            company_id="cal_002",
            company_name="Fictional",
            address="Nowhere 1, 9999 Nowhere, Belgium",
        )
        
        if result.match_type == MatchType.NO_MATCH:
            assert result.match_confidence == 0.0
    
    def test_confidence_monotonic_with_match_type(self, matcher):
        """Higher match types should generally have higher confidence."""
        # This is a heuristic test - in practice, confidence should correlate
        # with match type (EXACT > HIGH > MEDIUM > LOW > NO_MATCH)
        
        # Exact match
        exact = matcher.match_company(
            "e1", "Ville de Mons", "Grand-Place 22, 7000 Mons, Belgium"
        )
        
        # Fuzzy match
        fuzzy = matcher.match_company(
            "e2", "Unknown Biz", "Rue des Canadiens 130, 7022 Mons, Belgium"
        )
        
        if exact.match_type == MatchType.EXACT and fuzzy.match_type == MatchType.LOW:
            assert exact.match_confidence > fuzzy.match_confidence
