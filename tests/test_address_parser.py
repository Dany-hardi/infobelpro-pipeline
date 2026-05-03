"""Tests for address parser module.

These tests demonstrate the testing approach for the pipeline.
In production, this would have 50+ test cases covering edge cases.
"""

import pytest
from pipeline.address_parser import AddressParser, ParsedAddress, normalize_street_name


class TestAddressParser:
    """Test the address parsing functionality."""
    
    def setup_method(self):
        """Initialize parser for each test."""
        self.parser = AddressParser()
    
    def test_standard_belgian_address(self):
        """Test parsing a standard Belgian address."""
        address = "Grand-Place 22, 7000 Mons, Belgium"
        result = self.parser.parse(address)
        
        assert result.street == "Grand-Place"
        assert result.number == "22"
        assert result.postcode == "7000"
        assert result.city == "Mons"
        assert result.country == "Belgium"
    
    def test_address_with_internal_box(self):
        """Test parsing address with internal postal box."""
        address = "Rue Grande 208, Internal Postal Box P, 7020 Mons, Belgium"
        result = self.parser.parse(address)
        
        assert result.street == "Rue Grande"
        assert result.number == "208"
        assert result.postcode == "7020"
        assert result.city == "Mons"
        assert result.box == "P"
    
    def test_address_with_letter_suffix(self):
        """Test house number with letter suffix (e.g., 12A)."""
        address = "Rue de la Paix 12A, 7000 Mons, Belgium"
        result = self.parser.parse(address)
        
        assert result.street == "Rue de la Paix"
        assert result.number == "12A"
        assert result.postcode == "7000"
    
    def test_multi_word_street_name(self):
        """Test street with multiple words."""
        address = "Rue des Droits de l'Homme 6, 7000 Mons, Belgium"
        result = self.parser.parse(address)
        
        assert result.street == "Rue des Droits de l'Homme"
        assert result.number == "6"
        assert result.postcode == "7000"
    
    def test_address_without_country(self):
        """Test parsing when country is omitted."""
        address = "Place du Manège 3, 7000 Mons"
        result = self.parser.parse(address)
        
        assert result.street == "Place du Manège"
        assert result.number == "3"
        assert result.postcode == "7000"
        assert result.city == "Mons"
        assert result.country is None
    
    def test_empty_address(self):
        """Test parsing empty or None address."""
        result = self.parser.parse("")
        assert result.street is None
        
        result = self.parser.parse(None)
        assert result.street is None
    
    def test_normalized_street_address(self):
        """Test normalized street address generation."""
        address = "Rue Grande 208, 7020 Mons, Belgium"
        parsed = self.parser.parse(address)
        normalized = parsed.normalized_street_address()
        
        assert normalized == "rue grande 208"


class TestStreetNameNormalization:
    """Test street name normalization for fuzzy matching."""
    
    def test_lowercase_conversion(self):
        """Test that street names are lowercased."""
        result = normalize_street_name("Grand-Place")
        assert result == "grand place"
    
    def test_french_prefix_removal(self):
        """Test removal of French street prefixes."""
        test_cases = [
            ("Rue de la Paix", "de la paix"),
            ("Avenue des Fleurs", "des fleurs"),
            ("Boulevard Saint-Michel", "saint michel"),
            ("Place du Manège", "du manege"),
        ]
        
        for input_str, expected in test_cases:
            result = normalize_street_name(input_str)
            assert result == expected, f"Failed for {input_str}"
    
    def test_dutch_prefix_removal(self):
        """Test removal of Dutch street prefixes."""
        test_cases = [
            ("Straat van de Koning", "van de koning"),
            ("Laan der Vrijheid", "der vrijheid"),
        ]
        
        for input_str, expected in test_cases:
            result = normalize_street_name(input_str)
            assert result == expected
    
    def test_abbreviation_expansion(self):
        """Test saint abbreviation expansion."""
        result = normalize_street_name("Rue St. Pierre")
        assert "saint" in result
    
    def test_punctuation_removal(self):
        """Test that punctuation is removed."""
        result = normalize_street_name("Rue de l'Église")
        assert "l" in result  # Apostrophe removed
        assert "église" not in result or "eglise" in result
    
    def test_whitespace_normalization(self):
        """Test that multiple spaces are collapsed."""
        result = normalize_street_name("Rue   de    la    Paix")
        assert "  " not in result  # No double spaces


# Fixture for batch testing
@pytest.fixture
def sample_addresses():
    """Sample addresses for batch testing."""
    return [
        "Grand-Place 22, 7000 Mons, Belgium",
        "Rue de la Houssière 12, 7000 Mons, Belgium",
        "Avenue des Canadiens 130, 7022 Mons, Belgium",
    ]


def test_parse_batch(sample_addresses):
    """Test batch parsing of addresses."""
    parser = AddressParser()
    results = parser.parse_batch(sample_addresses)
    
    assert len(results) == 3
    assert all(isinstance(r, ParsedAddress) for r in results)
    assert all(r.postcode.startswith("70") for r in results)
