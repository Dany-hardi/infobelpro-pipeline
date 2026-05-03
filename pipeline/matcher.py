"""Company-to-Overture matching engine.

Implements a multi-stage matching approach:
1. EXACT: Perfect name + address match
2. HIGH: Fuzzy name match (>90%) + same postcode
3. MEDIUM: Fuzzy name match (>80%) + same city
4. LOW: Address-only match
5. NO_MATCH: No suitable match found
"""

from typing import Optional, List, Tuple
from dataclasses import dataclass
from enum import Enum
import polars as pl
from rapidfuzz import fuzz, process
from .address_parser import AddressParser, ParsedAddress, normalize_street_name


class MatchType(str, Enum):
    """Match confidence tiers."""
    EXACT = "EXACT"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    NO_MATCH = "NO_MATCH"


@dataclass
class MatchResult:
    """Result of a matching operation."""
    
    company_id: str
    match_type: MatchType
    match_confidence: float
    matched_place_id: Optional[str] = None
    matched_address_id: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    match_method: str = ""
    match_score: Optional[float] = None
    match_notes: Optional[str] = None


class CompanyMatcher:
    """Matches InfobelPro companies to Overture Maps data."""
    
    def __init__(
        self,
        overture_places: pl.DataFrame,
        overture_addresses: pl.DataFrame,
    ):
        self.places = overture_places
        self.addresses = overture_addresses
        self.parser = AddressParser()
        
        # Precompute normalized names for fuzzy matching
        self._prepare_places()
    
    def _prepare_places(self):
        """Prepare places data for efficient matching."""
        # Add normalized name column
        self.places = self.places.with_columns([
            pl.col("name").map_elements(
                lambda x: self._normalize_name(x) if x else "",
                return_dtype=pl.Utf8
            ).alias("name_normalized")
        ])
    
    @staticmethod
    def _normalize_name(name: str) -> str:
        """Normalize company name for matching."""
        if not name:
            return ""
        
        normalized = name.lower().strip()
        
        # Remove common legal form suffixes
        suffixes = [
            ' sa', ' sprl', ' bv', ' nv', ' asbl', ' vzw',
            ' srl', ' scrl', ' sc', ' scri', ' cvba',
            ' s.a.', ' s.p.r.l.', ' a.s.b.l.',
        ]
        
        for suffix in suffixes:
            if normalized.endswith(suffix):
                normalized = normalized[:-len(suffix)].strip()
        
        return normalized
    
    def match_company(
        self,
        company_id: str,
        company_name: str,
        address: str,
        trade_name: Optional[str] = None,
    ) -> MatchResult:
        """Match a single company to Overture data.
        
        Args:
            company_id: InfobelPro company ID
            company_name: Legal company name
            address: Full address string
            trade_name: Optional trade name
            
        Returns:
            MatchResult with match details
        """
        # Parse the address
        parsed = self.parser.parse(address)
        
        # Try matching stages in order of confidence
        result = None
        
        # Stage 1: Exact match (name + address)
        result = self._try_exact_match(company_id, company_name, parsed)
        if result and result.match_type != MatchType.NO_MATCH:
            return result
        
        # Stage 2: High confidence fuzzy match (name + postcode)
        result = self._try_fuzzy_name_match(
            company_id, company_name, parsed, threshold=90, match_type=MatchType.HIGH
        )
        if result and result.match_type != MatchType.NO_MATCH:
            return result
        
        # Try with trade name if available
        if trade_name:
            result = self._try_fuzzy_name_match(
                company_id, trade_name, parsed, threshold=90, match_type=MatchType.HIGH
            )
            if result and result.match_type != MatchType.NO_MATCH:
                return result
        
        # Stage 3: Medium confidence fuzzy match (name + city)
        result = self._try_fuzzy_name_match(
            company_id, company_name, parsed, threshold=80, match_type=MatchType.MEDIUM
        )
        if result and result.match_type != MatchType.NO_MATCH:
            return result
        
        # Stage 4: Low confidence - address-only match
        result = self._try_address_only_match(company_id, parsed)
        if result and result.match_type != MatchType.NO_MATCH:
            return result
        
        # No match found
        return MatchResult(
            company_id=company_id,
            match_type=MatchType.NO_MATCH,
            match_confidence=0.0,
            match_method="no_match",
            match_notes="No suitable Overture match found"
        )
    
    def _try_exact_match(
        self,
        company_id: str,
        company_name: str,
        parsed: ParsedAddress,
    ) -> Optional[MatchResult]:
        """Try exact name + postcode match."""
        if not parsed.postcode:
            return None
        
        normalized_name = self._normalize_name(company_name)
        
        # Filter places by postcode
        candidates = self.places.filter(
            pl.col("address_postcode") == parsed.postcode
        )
        
        if len(candidates) == 0:
            return None
        
        # Look for exact normalized name match
        exact_matches = candidates.filter(
            pl.col("name_normalized") == normalized_name
        )
        
        if len(exact_matches) > 0:
            match = exact_matches[0]
            return MatchResult(
                company_id=company_id,
                match_type=MatchType.EXACT,
                match_confidence=1.0,
                matched_place_id=match["place_id"][0],
                latitude=match["latitude"][0],
                longitude=match["longitude"][0],
                match_method="exact_name_postcode",
                match_score=100.0,
                match_notes="Exact normalized name + postcode match"
            )
        
        return None
    
    def _try_fuzzy_name_match(
        self,
        company_id: str,
        company_name: str,
        parsed: ParsedAddress,
        threshold: float,
        match_type: MatchType,
    ) -> Optional[MatchResult]:
        """Try fuzzy name matching with geographic constraint."""
        geo_field = "address_postcode" if match_type == MatchType.HIGH else "address_locality"
        geo_value = parsed.postcode if match_type == MatchType.HIGH else parsed.city
        
        if not geo_value:
            return None
        
        # Filter candidates by geography
        candidates = self.places.filter(
            pl.col(geo_field) == geo_value
        )
        
        if len(candidates) == 0:
            return None
        
        normalized_name = self._normalize_name(company_name)
        
        # Get candidate names
        candidate_names = candidates["name_normalized"].to_list()
        candidate_ids = candidates["place_id"].to_list()
        
        # Fuzzy match
        matches = process.extract(
            normalized_name,
            candidate_names,
            scorer=fuzz.ratio,
            limit=1
        )
        
        if len(matches) == 0:
            return None
        
        best_match, score, idx = matches[0]
        
        if score >= threshold:
            matched_row = candidates[idx]
            return MatchResult(
                company_id=company_id,
                match_type=match_type,
                match_confidence=score / 100.0,
                matched_place_id=matched_row["place_id"][0],
                latitude=matched_row["latitude"][0],
                longitude=matched_row["longitude"][0],
                match_method=f"fuzzy_name_{geo_field}",
                match_score=score,
                match_notes=f"Fuzzy name match (score: {score:.1f}) + {geo_field} match"
            )
        
        return None
    
    def _try_address_only_match(
        self,
        company_id: str,
        parsed: ParsedAddress,
    ) -> Optional[MatchResult]:
        """Fall back to address-only matching."""
        if not parsed.postcode:
            return None
        
        # Try to match against Overture addresses
        candidates = self.addresses.filter(
            pl.col("postcode") == parsed.postcode
        )
        
        if len(candidates) == 0:
            return None
        
        # If we have street info, try to match it
        if parsed.street:
            normalized_street = normalize_street_name(parsed.street)
            
            # Fuzzy match street names
            candidate_streets = candidates["freeform"].to_list()
            
            matches = process.extract(
                normalized_street,
                [normalize_street_name(s) if s else "" for s in candidate_streets],
                scorer=fuzz.ratio,
                limit=1
            )
            
            if len(matches) > 0:
                best_match, score, idx = matches[0]
                
                if score >= 70:  # Lower threshold for address-only
                    matched_row = candidates[idx]
                    return MatchResult(
                        company_id=company_id,
                        match_type=MatchType.LOW,
                        match_confidence=score / 100.0,
                        matched_address_id=matched_row["address_id"][0],
                        latitude=matched_row["latitude"][0],
                        longitude=matched_row["longitude"][0],
                        match_method="address_only_fuzzy",
                        match_score=score,
                        match_notes=f"Address-only match (score: {score:.1f})"
                    )
        
        # Last resort: just use first address in postcode
        if len(candidates) > 0:
            matched_row = candidates[0]
            return MatchResult(
                company_id=company_id,
                match_type=MatchType.LOW,
                match_confidence=0.3,
                matched_address_id=matched_row["address_id"][0],
                latitude=matched_row["latitude"][0],
                longitude=matched_row["longitude"][0],
                match_method="postcode_centroid",
                match_score=30.0,
                match_notes="Fallback to postcode centroid"
            )
        
        return None
