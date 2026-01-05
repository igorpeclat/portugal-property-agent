"""Idealista Portugal scraper using Apify."""

import logging
import re
from typing import Any

from portugal_property_agent.config import TARGET_LOCATIONS
from portugal_property_agent.models import ListingType, Property, PropertySource, SearchCriteria
from portugal_property_agent.scrapers.base import BaseScraper

logger = logging.getLogger(__name__)


class IdealistaScraper(BaseScraper):
    """Scraper for Idealista Portugal using Apify actor."""

    @property
    def actor_id(self) -> str:
        """Return the Apify actor ID."""
        # Using the general Idealista scraper that supports Portugal
        return "igolaizola/idealista-scraper"

    @property
    def source_name(self) -> str:
        """Return source name."""
        return "Idealista"

    def _location_to_idealista_url(self, location_key: str, listing_type: ListingType) -> str:
        """Convert location key to Idealista search URL."""
        location = TARGET_LOCATIONS.get(location_key, {})
        name = location.get("name", location_key).lower().replace(" ", "-")
        district = location.get("district", "").lower().replace(" ", "-")

        # Idealista URL structure for Portugal
        # /arrendar-casas/viana-do-castelo/ or /comprar-casas/viana-do-castelo/
        listing_prefix = "arrendar" if listing_type == ListingType.RENT else "comprar"

        return f"https://www.idealista.pt/{listing_prefix}-casas/{name}/"

    def build_input(self, criteria: SearchCriteria) -> dict[str, Any]:
        """Build input for Idealista Apify actor."""
        # Build list of search URLs based on locations and listing type
        urls: list[str] = []

        for loc_key in criteria.locations:
            if criteria.listing_type in (ListingType.RENT, ListingType.BUY):
                urls.append(self._location_to_idealista_url(loc_key, criteria.listing_type))

        # If no specific locations, use district-level searches
        if not urls:
            districts = ["viana-do-castelo", "braga", "vila-real", "braganca"]
            for district in districts:
                urls.append(
                    f"https://www.idealista.pt/"
                    f"{'arrendar' if criteria.listing_type == ListingType.RENT else 'comprar'}"
                    f"-casas/{district}-distrito/"
                )

        return {
            "startUrls": [{"url": url} for url in urls],
            "maxItems": 200,  # Limit results per run
            "proxyConfiguration": {"useApifyProxy": True},
            "minPrice": int(criteria.min_price),
            "maxPrice": int(criteria.max_price),
            "minRooms": criteria.min_bedrooms,
            "maxRooms": criteria.max_bedrooms,
            "minSize": int(criteria.min_area_m2),
        }

    def parse_result(self, item: dict[str, Any]) -> Property | None:
        """Parse Idealista result into Property model."""
        try:
            # Extract required fields
            external_id = str(item.get("propertyCode") or item.get("id", ""))
            if not external_id:
                return None

            url = item.get("url", "")
            if not url and external_id:
                url = f"https://www.idealista.pt/imovel/{external_id}/"

            # Determine listing type from URL or data
            listing_type = ListingType.RENT
            if "comprar" in url.lower() or item.get("operation") == "sale":
                listing_type = ListingType.BUY

            # Extract location
            location = item.get("location", {}) or {}
            address = item.get("address", "") or location.get("address", "")
            municipality = (
                item.get("municipality", "")
                or location.get("city", "")
                or self._extract_municipality_from_url(url)
            )
            district = item.get("district", "") or location.get("province", "")

            # Extract price
            price = float(item.get("price", 0) or item.get("priceInfo", {}).get("amount", 0) or 0)
            if price == 0:
                return None

            # Extract area and calculate price per m2
            area = float(item.get("size", 0) or item.get("area", 0) or 0)
            price_per_m2 = price / area if area > 0 else None

            # Extract rooms/bathrooms
            bedrooms = item.get("rooms") or item.get("bedrooms")
            bathrooms = item.get("bathrooms")

            # Extract features
            has_garage, has_garden, has_pool, has_terrace = self._extract_features(item)

            # Get coordinates
            latitude = None
            longitude = None
            if location:
                latitude = location.get("latitude")
                longitude = location.get("longitude")

            # Property type
            property_type = item.get("propertyType", "apartment").lower()
            if property_type in ["flat", "piso"]:
                property_type = "apartment"
            elif property_type in ["chalet", "casa", "moradia"]:
                property_type = "house"

            return Property(
                external_id=external_id,
                source=PropertySource.IDEALISTA,
                url=url,
                title=item.get("title", f"{property_type.title()} in {municipality}"),
                address=address,
                municipality=municipality,
                district=district,
                latitude=latitude,
                longitude=longitude,
                listing_type=listing_type,
                property_type=property_type,
                price=price,
                price_per_m2=price_per_m2,
                area_m2=area if area > 0 else None,
                bedrooms=bedrooms,
                bathrooms=bathrooms,
                floor=item.get("floor"),
                has_garage=has_garage,
                has_garden=has_garden,
                has_pool=has_pool,
                has_terrace=has_terrace,
                energy_rating=item.get("energyCertificate") or item.get("energyRating"),
                description=item.get("description"),
                features=item.get("features", []) or [],
                images=item.get("images", []) or item.get("photos", []) or [],
            )

        except Exception as e:
            logger.warning(f"Failed to parse Idealista item: {e}")
            return None

    def _extract_municipality_from_url(self, url: str) -> str:
        """Extract municipality name from Idealista URL."""
        # URLs like: https://www.idealista.pt/arrendar-casas/viana-do-castelo/
        match = re.search(r"idealista\.pt/(?:arrendar|comprar)-\w+/([^/]+)", url)
        if match:
            return match.group(1).replace("-", " ").title()
        return "Unknown"
