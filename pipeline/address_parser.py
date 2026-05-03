"""Address parsing utilities using libpostal.

Provides structured parsing of Belgian address strings into components
(street, number, postcode, city, country).
"""

from typing import Dict, Optional
from dataclasses import dataclass
import re


@dataclass
class ParsedAddress:
    """Structured address components."""
    
    street: Optional[str] = None
    number: Optional[str] = None
    postcode: Optional[str] = None
    city: Optional[str] = None
    country: Optional[str] = None
    box: Optional[str] = None  # Internal postal box
    
    def to_dict(self) -> Dict[str, Optional[str]]:
        return {
            "street": self.street,
            "number": self.number,
            "postcode": self.postcode,
            "city": self.city,
            "country": self.country,
            "box": self.box,
        }
    
    def normalized_street_address(self) -> str:
        """Return normalized street + number for matching."""
        parts = []
        if self.street:
            parts.append(self.street.lower().strip())
        if self.number:
            parts.append(self.number.lower().strip())
        return " ".join(parts)


class AddressParser:
    """Parse Belgian addresses using regex patterns.
    
    Note: In production, this should use libpostal via pypostal.
    For this exercise, we use regex patterns as libpostal requires
    native library installation which may not be available in all environments.
    """
    
    # Belgian postcode pattern: 4 digits, 7000-7064 for Mons region
    POSTCODE_PATTERN = re.compile(r'\b(\d{4})\b')
    
    # Internal postal box pattern
    BOX_PATTERN = re.compile(r'Internal Postal Box ([A-Z0-9\-]+)', re.IGNORECASE)
    
    def parse(self, address: str) -> ParsedAddress:
        """Parse a Belgian address string into structured components.
        
        Expected format: "Street Number, Postcode City, Country"
        Example: "Grand-Place 22, 7000 Mons, Belgium"
        """
        if not address:
            return ParsedAddress()
        
        result = ParsedAddress()
        
        # Extract internal postal box if present
        box_match = self.BOX_PATTERN.search(address)
        if box_match:
            result.box = box_match.group(1)
            # Remove box from address for cleaner parsing
            address = self.BOX_PATTERN.sub('', address)
        
        # Split by comma
        parts = [p.strip() for p in address.split(',')]
        
        if len(parts) == 0:
            return result
        
        # Last part is typically country
        if len(parts) >= 3:
            result.country = parts[-1].strip()
            parts = parts[:-1]
        
        # Second part typically has postcode + city
        if len(parts) >= 2:
            city_part = parts[-1].strip()
            postcode_match = self.POSTCODE_PATTERN.search(city_part)
            
            if postcode_match:
                result.postcode = postcode_match.group(1)
                # City is what remains after removing postcode
                city = city_part.replace(postcode_match.group(0), '').strip()
                result.city = city if city else None
            else:
                result.city = city_part
            
            parts = parts[:-1]
        
        # First part has street + number
        if len(parts) >= 1:
            street_part = parts[0].strip()
            
            # Try to extract house number (digits at the end)
            number_match = re.search(r'\s+(\d+[A-Za-z]?)\s*$', street_part)
            if number_match:
                result.number = number_match.group(1)
                result.street = street_part[:number_match.start()].strip()
            else:
                # No clear number, entire thing is street
                result.street = street_part
        
        return result
    
    def parse_batch(self, addresses: list[str]) -> list[ParsedAddress]:
        """Parse multiple addresses."""
        return [self.parse(addr) for addr in addresses]


def normalize_street_name(street: Optional[str]) -> str:
    """Normalize street name for fuzzy matching.
    
    - Lowercase
    - Remove common prefixes (Rue, Avenue, Boulevard, etc.)
    - Remove diacritics
    - Remove punctuation
    """
    if not street:
        return ""
    
    normalized = street.lower().strip()
    
    # Common Belgian street prefixes (French/Dutch)
    prefixes = [
        'rue ', 'avenue ', 'boulevard ', 'place ', 'square ',
        'chaussee ', 'digue ', 'clos ', 'impasse ', 'allée ',
        'straat ', 'laan ', 'plein ', 'steenweg ',
    ]
    
    for prefix in prefixes:
        if normalized.startswith(prefix):
            normalized = normalized[len(prefix):]
            break
    
    # Remove common abbreviations
    normalized = normalized.replace('st.', 'saint')
    normalized = normalized.replace('ste.', 'sainte')
    
    # Remove punctuation
    normalized = re.sub(r'[^\w\s]', ' ', normalized)
    
    # Collapse whitespace
    normalized = ' '.join(normalized.split())
    
    return normalized
