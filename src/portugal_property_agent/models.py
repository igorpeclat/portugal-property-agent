"""Data models for properties and alerts."""

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, computed_field


class ListingType(str, Enum):
    """Type of property listing."""

    RENT = "rent"
    BUY = "buy"


class PropertySource(str, Enum):
    """Source platform for property listing."""

    IDEALISTA = "idealista"
    IMOVIRTUAL = "imovirtual"
    CASA_SAPO = "casa_sapo"
    SUPERCASA = "supercasa"
    OLX = "olx"
    REMAX = "remax"
    CENTURY21 = "century21"


class Property(BaseModel):
    """Property listing model."""

    # Identifiers
    id: Optional[int] = None
    external_id: str = Field(description="ID from source platform")
    source: PropertySource
    url: str

    # Location
    title: str
    address: Optional[str] = None
    municipality: str
    district: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None

    # Property details
    listing_type: ListingType
    property_type: str = Field(description="apartment, house, villa, etc.")
    price: float
    price_per_m2: Optional[float] = None
    area_m2: Optional[float] = None
    bedrooms: Optional[int] = None
    bathrooms: Optional[int] = None
    floor: Optional[int] = None
    has_garage: bool = False
    has_garden: bool = False
    has_pool: bool = False
    has_terrace: bool = False
    energy_rating: Optional[str] = None

    # Description
    description: Optional[str] = None
    features: list[str] = Field(default_factory=list)
    images: list[str] = Field(default_factory=list)

    # Metadata
    first_seen: datetime = Field(default_factory=datetime.utcnow)
    last_seen: datetime = Field(default_factory=datetime.utcnow)
    last_price: Optional[float] = None
    price_change_pct: Optional[float] = None

    # Scoring
    opportunity_score: float = 0.0
    is_good_deal: bool = False
    justification: Optional[str] = None

    def compute_dedup_hash(self) -> str:
        """Compute hash for deduplication across sources."""
        # Normalize: same property listed on multiple sites
        normalized = f"{self.municipality.lower()}|{self.area_m2 or 0}|{self.bedrooms or 0}|{self.price}"
        import hashlib

        return hashlib.md5(normalized.encode()).hexdigest()[:16]


class PriceHistory(BaseModel):
    """Price history entry for a property."""

    id: Optional[int] = None
    property_id: int
    price: float
    recorded_at: datetime = Field(default_factory=datetime.utcnow)


class Alert(BaseModel):
    """Alert generated for a property opportunity."""

    id: Optional[int] = None
    property_id: int
    alert_type: str = Field(description="new_listing, price_drop, good_deal")
    message: str
    sent_telegram: bool = False
    sent_email: bool = False
    created_at: datetime = Field(default_factory=datetime.utcnow)


class SearchCriteria(BaseModel):
    """Search criteria for property queries."""

    locations: list[str] = Field(description="List of location keys from TARGET_LOCATIONS")
    listing_type: ListingType
    min_bedrooms: int = 2
    max_bedrooms: int = 5
    min_price: float = 0
    max_price: float = 500000
    min_area_m2: float = 60
    property_types: list[str] = Field(
        default_factory=lambda: ["apartment", "house", "villa", "townhouse"]
    )


class OpportunityReport(BaseModel):
    """Summary report of opportunities found."""

    generated_at: datetime = Field(default_factory=datetime.utcnow)
    total_properties_scanned: int = 0
    new_listings: list[Property] = Field(default_factory=list)
    price_drops: list[Property] = Field(default_factory=list)
    top_opportunities: list[Property] = Field(default_factory=list)
    by_location: dict[str, int] = Field(default_factory=dict)
    by_listing_type: dict[str, int] = Field(default_factory=dict)
    locations_searched: list[str] = Field(default_factory=list)
    providers_used: list[str] = Field(default_factory=list)
