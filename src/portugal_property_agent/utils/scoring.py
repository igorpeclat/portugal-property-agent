"""Opportunity scoring for properties."""

import logging
from typing import Optional

from portugal_property_agent.config import TARGET_LOCATIONS, Settings
from portugal_property_agent.models import ListingType, Property
from portugal_property_agent.utils.filters import FilterCriteria, PropertyFilter
from portugal_property_agent.llm.ollama import OllamaClient


logger = logging.getLogger(__name__)


class OpportunityScorer:
    """
    Score properties based on various opportunity criteria.
    
    Scoring factors:
    - Price below market average for the area
    - Price drops
    - Family-friendly features (garden, bedrooms, safety)
    - Target location match
    - Size and value
    - Bonus points for: parking, recent construction
    
    Properties that fail mandatory filters get score = 0.
    """

    def __init__(self, filter_criteria: FilterCriteria | None = None) -> None:
        """Initialize scorer with market data and filter criteria."""
        self.locations = TARGET_LOCATIONS
        self.filter = PropertyFilter(filter_criteria or FilterCriteria())

    async def score(self, prop: Property) -> tuple[float, Optional[str]]:
        """
        Calculate opportunity score for a property.
        
        Properties that fail mandatory filters get score = 0.
        
        Returns:
            (Score from 0-100, justification)
        """
        # First check mandatory filters - if fails, score is 0
        passes, rejection_reason = self.filter.passes_mandatory(prop)
        if not passes:
            logger.debug(f"Property rejected: {rejection_reason} - {prop.title[:50]}")
            return 0.0, rejection_reason
        
        score = 0.0

        # 1. Location score (0-25 points)
        score += self._score_location(prop)

        # 2. Price vs market (0-30 points)
        score += self._score_price_vs_market(prop)

        # 3. Price change (0-15 points)
        score += self._score_price_change(prop)

        # 4. Family features (0-20 points)
        score += self._score_family_features(prop)

        # 5. Value per m2 (0-10 points)
        score += self._score_value(prop)
        
        # 6. Optional preference bonuses (up to +15 points)
        bonus, bonus_reasons = self.filter.get_optional_score_bonus(prop)
        score += bonus

        return min(100, max(0, score)), None
    
    def score_with_details(self, prop: Property) -> tuple[float, dict]:
        """
        Calculate score with detailed breakdown.
        
        Returns:
            (total_score, breakdown_dict)
        """
        # Check mandatory filters first
        passes, rejection_reason = self.filter.passes_mandatory(prop)
        if not passes:
            return 0.0, {"rejected": True, "reason": rejection_reason}
        
        breakdown = {
            "rejected": False,
            "location": self._score_location(prop),
            "price_vs_market": self._score_price_vs_market(prop),
            "price_change": self._score_price_change(prop),
            "family_features": self._score_family_features(prop),
            "value": self._score_value(prop),
        }
        
        # Optional bonuses
        bonus, bonus_reasons = self.filter.get_optional_score_bonus(prop)
        breakdown["bonus"] = bonus
        breakdown["bonus_reasons"] = bonus_reasons
        
        total = sum([
            breakdown["location"],
            breakdown["price_vs_market"],
            breakdown["price_change"],
            breakdown["family_features"],
            breakdown["value"],
            breakdown["bonus"],
        ])
        
        return min(100, max(0, total)), breakdown

    def _score_location(self, prop: Property) -> float:
        """Score based on target location match."""
        score = 0.0

        # Find matching location
        location_key = self._find_location_key(prop.municipality)
        if not location_key:
            return 5.0  # Base score for unknown locations

        location = self.locations.get(location_key, {})

        # Safety score (0-10)
        safety = location.get("safety_score", 3)
        score += safety * 2  # Max 10 points

        # Family score (0-10)
        family = location.get("family_score", 3)
        score += family * 2  # Max 10 points

        # Bonus for top target areas
        if location_key in ["viana-do-castelo", "ponte-de-lima", "barcelos"]:
            score += 5

        return min(25, score)

    def _score_price_vs_market(self, prop: Property) -> float:
        """Score based on price compared to market average."""
        score = 0.0

        location_key = self._find_location_key(prop.municipality)
        if not location_key:
            return 0.0

        location = self.locations.get(location_key, {})

        if prop.listing_type == ListingType.RENT:
            avg_rent = location.get("avg_rent_t3", 700)
            if prop.price < avg_rent * 0.7:
                score = 30  # Excellent deal
            elif prop.price < avg_rent * 0.85:
                score = 25  # Great deal
            elif prop.price < avg_rent * 1.0:
                score = 15  # Good deal
            elif prop.price < avg_rent * 1.15:
                score = 5   # Fair

        elif prop.listing_type == ListingType.BUY:
            avg_price_m2 = location.get("avg_price_m2_buy", 2000)
            if prop.price_per_m2 and prop.price_per_m2 > 0:
                if prop.price_per_m2 < avg_price_m2 * 0.7:
                    score = 30  # Excellent deal
                elif prop.price_per_m2 < avg_price_m2 * 0.85:
                    score = 25  # Great deal
                elif prop.price_per_m2 < avg_price_m2 * 1.0:
                    score = 15  # Good deal
                elif prop.price_per_m2 < avg_price_m2 * 1.15:
                    score = 5   # Fair

        return score

    def _score_price_change(self, prop: Property) -> float:
        """Score based on recent price changes."""
        if prop.price_change_pct is None:
            return 0.0

        if prop.price_change_pct <= -15:
            return 15  # Major price drop
        elif prop.price_change_pct <= -10:
            return 12
        elif prop.price_change_pct <= -5:
            return 8
        elif prop.price_change_pct <= -2:
            return 4

        return 0.0

    def _score_family_features(self, prop: Property) -> float:
        """Score based on family-friendly features."""
        score = 0.0

        # Bedrooms (families need space)
        if prop.bedrooms:
            if prop.bedrooms >= 4:
                score += 8
            elif prop.bedrooms >= 3:
                score += 6
            elif prop.bedrooms >= 2:
                score += 3

        # Garden (important for kids)
        if prop.has_garden:
            score += 5

        # Terrace/Balcony (outdoor space)
        if prop.has_terrace:
            score += 2

        # Garage (practical for families)
        if prop.has_garage:
            score += 3

        # Pool (nice to have)
        if prop.has_pool:
            score += 2

        return min(20, score)

    def _score_value(self, prop: Property) -> float:
        """Score based on overall value (size, price per m2)."""
        score = 0.0

        # Good size for family
        if prop.area_m2:
            if prop.area_m2 >= 150:
                score += 5
            elif prop.area_m2 >= 120:
                score += 4
            elif prop.area_m2 >= 100:
                score += 3
            elif prop.area_m2 >= 80:
                score += 2

        # Value per m2 for buy listings
        if prop.listing_type == ListingType.BUY and prop.price_per_m2:
            if prop.price_per_m2 < 1500:
                score += 5
            elif prop.price_per_m2 < 2000:
                score += 3
            elif prop.price_per_m2 < 2500:
                score += 1

        return min(10, score)

    def _find_location_key(self, municipality: str) -> Optional[str]:
        """Find location key from municipality name."""
        if not municipality:
            return None

        municipality_lower = municipality.lower().replace(" ", "-")

        # Direct match
        if municipality_lower in self.locations:
            return municipality_lower

        # Fuzzy match
        for key, data in self.locations.items():
            name = data.get("name", "").lower().replace(" ", "-")
            if name == municipality_lower or municipality_lower in name or name in municipality_lower:
                return key

        return None

    @staticmethod
    def categorize(score: float) -> str:
        """Categorize opportunity score."""
        if score >= 70:
            return "🔥 HOT DEAL"
        elif score >= 50:
            return "⭐ Great Opportunity"
        elif score >= 30:
            return "👍 Good Option"
        elif score >= 15:
            return "📋 Worth Checking"
        else:
            return "📝 Listed"

class LLMOpportunityScorer(OpportunityScorer):
    """
    Score properties using a local LLM.
    """

    def __init__(self, settings: Settings, filter_criteria: FilterCriteria | None = None) -> None:
        """Initialize scorer with market data and filter criteria."""
        super().__init__(filter_criteria)
        self.ollama_client = OllamaClient(settings)

    async def score(self, prop: Property) -> tuple[float, str]:
        """
        Calculate opportunity score for a property using an LLM.
        
        Properties that fail mandatory filters get score = 0.
        
        Returns:
            (Score from 0-100, justification)
        """
        # First check mandatory filters - if fails, score is 0
        passes, rejection_reason = self.filter.passes_mandatory(prop)
        if not passes:
            logger.debug(f"Property rejected: {rejection_reason} - {prop.title[:50]}")
            return 0.0, "Rejected by mandatory filters."
        
        score, justification = await self.ollama_client.generate_score(prop)
        
        return score, justification
