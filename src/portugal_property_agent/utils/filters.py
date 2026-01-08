"""Property filters for mandatory and optional criteria."""

import logging
import re
from dataclasses import dataclass, field
from typing import Optional

from portugal_property_agent.models import ListingType, Property

logger = logging.getLogger(__name__)


@dataclass
class FilterCriteria:
    """Filter criteria for properties."""
    min_bedrooms: int = 2
    require_elevator: bool = True
    exclude_empty_land: bool = True
    exclude_auction: bool = True
    exclude_occupied: bool = True
    exclude_bad_condition: bool = True
    exclude_room_only_rentals: bool = True
    exclude_non_residential: bool = True
    max_price_rent: int = 1000
    max_price_buy: int = 300000
    
    prefer_parking: bool = True
    prefer_recent: bool = True
    max_age: int = 15


# Patterns to detect excluded properties
LAND_PATTERNS = [
    r"\bterreno\b",
    r"\blote\b",
    r"\bparcela\b",
    r"\brústico\b",
    r"\brussico\b",
    r"\búrbano\b",
    r"\burbano\b",
    r"\bvazio\b",
    r"\babandonado\b",
    r"\bruína\b",
    r"\bruina\b",
    r"\bpara construção\b",
    r"\bpara construcao\b",
]

# Non-residential property types to exclude
NON_RESIDENTIAL_PATTERNS = [
    r"\bgaragem\b",
    r"\bgarage\b",
    r"\bescritório\b",
    r"\bescritorio\b",
    r"\boffice\b",
    r"\bloja\b",
    r"\bshop\b",
    r"\barmazém\b",
    r"\barmazem\b",
    r"\bwarehouse\b",
    r"\barrecadação\b",
    r"\barrecadacao\b",
    r"\bstorage\b",
    r"\bmobília\b",
    r"\bmobilia\b",
    r"\bfurniture\b",
]

BAD_CONDITION_PATTERNS = [
    r"\bruína\b",
    r"\bruina\b",
    r"\bruínas\b",
    r"\bruinas\b",
    r"\bpara demolir\b",
    r"\bpara demolição\b",
    r"\bpara demolicao\b",
    r"\bdemoliçao\b",
    r"\bdemolicao\b",
    r"\ba demolir\b",
    r"\bpara reconstruir\b",
    r"\bpara reconstrução\b",
    r"\bpara reconstrucao\b",
    r"\breconstrução total\b",
    r"\breconstrucao total\b",
    r"\bnecessita reconstrução\b",
    r"\bnecessita reconstrucao\b",
    r"\ba reconstruir\b",
    r"\bpara recuperar\b",
    r"\bpara reabilitar\b",
    r"\breabilitação total\b",
    r"\breabilitacao total\b",
    r"\bobras totais\b",
    r"\bobras profundas\b",
    r"\bgrandes obras\b",
    r"\bprecisa de obras\b",
    r"\bnecessita obras\b",
    r"\bpara obras\b",
    r"\bpara restauro\b",
    r"\brestauro total\b",
    r"\brestaurar\b",
    r"\bcasa de pedra\b",
    r"\bcasa em pedra\b",
    r"\bpedra antiga\b",
    r"\bcasa antiga em pedra\b",
    r"\bmoradia em pedra\b",
    r"\bcasa rústica em pedra\b",
    r"\bcasa rustica em pedra\b",
    r"\bcasa tradicional em pedra\b",
    r"\bcasa típica em pedra\b",
    r"\bcasa tipica em pedra\b",
    r"\bem mau estado\b",
    r"\bestado degradado\b",
    r"\bdegradado\b",
    r"\bdegradada\b",
    r"\bhabitabilidade\b",
    r"\bsem habitabilidade\b",
    r"\bnão habitável\b",
    r"\bnao habitavel\b",
    r"\binabitável\b",
    r"\binabitavel\b",
    r"\bdevoluto\b",
    r"\bdevoluta\b",
    r"\bpara investidor\b",
    r"\bideal para investidor\b",
    r"\bprojeto de reabilitação\b",
    r"\bprojeto de reabilitacao\b",
    r"\bpotencial de reabilitação\b",
    r"\bpotencial de reabilitacao\b",
]

ROOM_ONLY_RENTAL_PATTERNS = [
    # Titles starting with quarto/quartos
    r"^quartos?\b",
    # "arrenda-se quarto", "arrenda se quarto"
    r"\barrenda-?\s*se\s+quartos?\b",
    r"\baluga-?\s*se\s+quartos?\b",
    # "arrendamento de quarto"
    r"\barrendamento\s+de\s+quartos?\b",
    r"\baluguer\s+de\s+quartos?\b",
    # "quarto para arrendar", "quartos para alugar"
    r"\bquartos?\s+para\s+(?:arrendar|alugar)\b",
    # "arrendar quarto", "alugar quartos"
    r"\b(?:arrendar|alugar|alugo|arrendo)\s+(?:o\s+)?quartos?\b",
    # "quarto em apartamento"
    r"\bquartos?\s+em\s+(?:apartamento|moradia|casa)\b",
    # "quarto individual", "quarto de casal"
    r"\bquartos?\s+(?:individual|solteiro|casal|duplo|de\s+casal)\b",
    # English patterns
    r"\broom\s+for\s+rent\b",
    r"\bbedroom\s+for\s+rent\b",
    r"\bshared\s+(?:room|bedroom)\b",
    # Shared accommodations
    r"\b(?:casa|quartos?)\s+partilh\w+\b",
    r"\bcozinha\s+partilh\w+\b",
    r"\bwc\s+partilh\w+\b",
    r"\bdespesas\s+inclu\w+\b",
    # Furniture containing "quarto" - often listed on OLX
    r"\bmobília\s+de\s+quarto\b",
    r"\bmobilia\s+de\s+quarto\b",
]

AUCTION_PATTERNS = [
    r"\bleilão\b",
    r"\bleilao\b",
    r"\bauction\b",
    r"\bvenda judicial\b",
    r"\bpenhora\b",
    r"\bexecução\b",
    r"\bexecucao\b",
    r"\binsolvência\b",
    r"\binsolvencia\b",
]

OCCUPIED_PATTERNS = [
    r"\barrendado\b",
    r"\balugado\b",
    r"\bocupado\b",
    r"\bcom inquilino\b",
    r"\bcom morador\b",
    r"\binquilino\b",
    r"\brentabilidade\b",
    r"\brenda garantida\b",
]

ELEVATOR_PATTERNS = [
    r"\belevador\b",
    r"\bascensor\b",
    r"\blift\b",
    r"\belevator\b",
]

PARKING_PATTERNS = [
    r"\bgaragem\b",
    r"\bgarage\b",
    r"\bestacionamento\b",
    r"\bparking\b",
    r"\bbox\b",
    r"\bparqueamento\b",
    r"\blugar de garagem\b",
]


def _text_matches_patterns(text: str, patterns: list[str]) -> bool:
    """Check if text matches any of the patterns."""
    text_lower = text.lower()
    for pattern in patterns:
        if re.search(pattern, text_lower, re.IGNORECASE):
            return True
    return False


def _get_searchable_text(prop: Property) -> str:
    """Get all searchable text from property."""
    parts = [
        prop.title or "",
        prop.description or "",
        prop.address or "",
        prop.property_type or "",
    ]
    if prop.features:
        parts.extend(prop.features)
    return " ".join(parts)


def has_elevator(prop: Property) -> bool:
    """Check if property has elevator."""
    text = _get_searchable_text(prop)
    
    # Check text patterns
    if _text_matches_patterns(text, ELEVATOR_PATTERNS):
        return True
    
    # Ground floor (rés-do-chão) or low floors usually don't need elevator
    if prop.floor is not None:
        if prop.floor <= 1:
            return True  # Ground/first floor - elevator not strictly needed
    
    # For houses/villas, elevator typically not relevant
    if prop.property_type in ["house", "villa", "moradia", "vivenda", "quinta"]:
        return True
    
    return False


def has_parking(prop: Property) -> bool:
    """Check if property has parking/garage."""
    if prop.has_garage:
        return True
    
    text = _get_searchable_text(prop)
    return _text_matches_patterns(text, PARKING_PATTERNS)


def is_empty_land(prop: Property) -> bool:
    """Check if property is empty land/plot."""
    text = _get_searchable_text(prop)
    
    # Check property type
    if prop.property_type and prop.property_type.lower() in ["terreno", "lote", "land"]:
        return True
    
    return _text_matches_patterns(text, LAND_PATTERNS)


def is_non_residential(prop: Property) -> bool:
    """Check if property is non-residential (garage, office, shop, etc.)."""
    text = _get_searchable_text(prop)
    return _text_matches_patterns(text, NON_RESIDENTIAL_PATTERNS)


def is_auction(prop: Property) -> bool:
    """Check if property is auction/judicial sale."""
    text = _get_searchable_text(prop)
    return _text_matches_patterns(text, AUCTION_PATTERNS)


def is_occupied(prop: Property) -> bool:
    """Check if property is occupied with tenants."""
    text = _get_searchable_text(prop)
    return _text_matches_patterns(text, OCCUPIED_PATTERNS)


def is_bad_condition(prop: Property) -> bool:
    text = _get_searchable_text(prop)
    return _text_matches_patterns(text, BAD_CONDITION_PATTERNS)



def is_room_only_rental(prop: Property) -> bool:
    text = _get_searchable_text(prop)
    property_type = (prop.property_type or "").lower()

    if property_type in {"room", "quarto"}:
        return True

    return _text_matches_patterns(text, ROOM_ONLY_RENTAL_PATTERNS)


def estimate_building_age(prop: Property) -> Optional[int]:
    """
    Try to estimate building age from property info.
    Returns None if cannot determine.
    """
    text = _get_searchable_text(prop)
    
    # Look for construction year
    year_patterns = [
        r"construído em (\d{4})",
        r"construido em (\d{4})",
        r"ano de construção[:\s]*(\d{4})",
        r"ano de construcao[:\s]*(\d{4})",
        r"built in (\d{4})",
        r"(\d{4})\s*de construção",
    ]
    
    for pattern in year_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            year = int(match.group(1))
            if 1900 <= year <= 2026:
                return 2026 - year
    
    # Look for "novo" or "new" keywords
    new_patterns = [
        r"\bnovo\b",
        r"\bnova\b",
        r"\bnew\b",
        r"\bem construção\b",
        r"\bem construcao\b",
        r"\bacabado de construir\b",
        r"\brecente\b",
        r"\bmoderno\b",
    ]
    
    if _text_matches_patterns(text, new_patterns):
        return 0  # Assume new
    
    # Look for renovation info
    reno_patterns = [
        r"renovado em (\d{4})",
        r"remodelado em (\d{4})",
        r"reabilitado em (\d{4})",
        r"renovated (\d{4})",
    ]
    
    for pattern in reno_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            year = int(match.group(1))
            if 1900 <= year <= 2026:
                return 2026 - year  # Use renovation year
    
    return None


class PropertyFilter:
    """Filter properties based on criteria."""
    
    def __init__(self, criteria: FilterCriteria | None = None):
        """Initialize with filter criteria."""
        self.criteria = criteria or FilterCriteria()
    
    def passes_mandatory(self, prop: Property) -> tuple[bool, str]:
        """
        Check if property passes all mandatory filters.
        
        Returns:
            (passes, reason) - passes is True if OK, reason explains rejection
        """
        if prop.price is None or prop.price <= 100:
            return False, "Invalid price (<= 100)"

        if prop.listing_type == ListingType.RENT and prop.price > self.criteria.max_price_rent:
            return False, f"Price €{prop.price:.0f} > max rent €{self.criteria.max_price_rent}"
        
        if prop.listing_type == ListingType.BUY and prop.price > self.criteria.max_price_buy:
            return False, f"Price €{prop.price:.0f} > max buy €{self.criteria.max_price_buy}"

        if prop.bedrooms is not None and prop.bedrooms < self.criteria.min_bedrooms:
            return False, f"T{prop.bedrooms} < T{self.criteria.min_bedrooms} required"
        
        # 2. Elevator requirement (for apartments)
        if self.criteria.require_elevator:
            if prop.property_type in ["apartment", "apartamento", "flat", "piso"]:
                if prop.floor is not None and prop.floor > 1:
                    if not has_elevator(prop):
                        return False, "No elevator (floor > 1)"
        
        # 3. Exclude empty land
        if self.criteria.exclude_empty_land:
            if is_empty_land(prop):
                return False, "Empty land/plot"
        
        # 4. Exclude non-residential (garages, offices, shops)
        if self.criteria.exclude_non_residential:
            if is_non_residential(prop):
                return False, "Non-residential (garage/office/shop)"

        if self.criteria.exclude_bad_condition:
            if is_bad_condition(prop):
                return False, "Bad condition (ruins/reconstruction/old stone house)"

        if self.criteria.exclude_room_only_rentals:
            if is_room_only_rental(prop):
                return False, "Room-only rental"

        # For BUY properties only:
        if prop.listing_type == ListingType.BUY:
            # 5. Exclude auction
            if self.criteria.exclude_auction:
                if is_auction(prop):
                    return False, "Auction/judicial sale"
            
            # 6. Exclude occupied
            if self.criteria.exclude_occupied:
                if is_occupied(prop):
                    return False, "Occupied with tenants"
        
        return True, "OK"
    
    def get_optional_score_bonus(self, prop: Property) -> tuple[float, list[str]]:
        """
        Calculate bonus score for optional preferences.
        
        Returns:
            (bonus_score, reasons) - bonus points and list of matching reasons
        """
        bonus = 0.0
        reasons: list[str] = []
        
        # Parking bonus
        if self.criteria.prefer_parking:
            if has_parking(prop):
                bonus += 5.0
                reasons.append("Has parking/garage")
        
        # Recent building bonus
        if self.criteria.prefer_recent:
            age = estimate_building_age(prop)
            if age is not None:
                if age <= 5:
                    bonus += 10.0
                    reasons.append(f"Very recent ({age} years)")
                elif age <= self.criteria.max_age:
                    bonus += 5.0
                    reasons.append(f"Recent ({age} years)")
        
        return bonus, reasons
    
    def filter_properties(
        self,
        properties: list[Property],
        log_rejections: bool = False,
    ) -> list[Property]:
        """
        Filter list of properties.
        
        Returns only properties that pass mandatory filters.
        """
        filtered: list[Property] = []
        
        for prop in properties:
            passes, reason = self.passes_mandatory(prop)
            
            if passes:
                filtered.append(prop)
            elif log_rejections:
                logger.debug(f"Rejected: {prop.title[:50]} - {reason}")
        
        logger.info(f"Filtered {len(properties)} -> {len(filtered)} properties")
        return filtered
