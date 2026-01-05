"""Imovirtual scraper using Apify."""

import logging
import re
from typing import Any

from portugal_property_agent.config import TARGET_LOCATIONS
from portugal_property_agent.models import ListingType, Property, PropertySource, SearchCriteria
from portugal_property_agent.scrapers.base import BaseScraper

logger = logging.getLogger(__name__)


class ImovirtualScraper(BaseScraper):
    """Scraper for Imovirtual using Apify actor or direct scraping."""

    @property
    def actor_id(self) -> str:
        """Return the Apify actor ID for Imovirtual."""
        # Note: There's no official Imovirtual actor on Apify
        # We'll use a generic web scraper or implement direct scraping
        # For now, using a placeholder - you may need to find/create an actor
        return "apify/web-scraper"

    @property
    def source_name(self) -> str:
        """Return source name."""
        return "Imovirtual"

    def _location_to_imovirtual_url(self, location_key: str, listing_type: ListingType) -> str:
        """Convert location key to Imovirtual search URL."""
        location = TARGET_LOCATIONS.get(location_key, {})
        name = location.get("name", location_key).lower().replace(" ", "-")

        # Imovirtual URL structure
        # /arrendar/apartamento/viana-do-castelo/ or /comprar/apartamento/viana-do-castelo/
        listing_prefix = "arrendar" if listing_type == ListingType.RENT else "comprar"

        return f"https://www.imovirtual.com/{listing_prefix}/apartamento/{name}/"

    def build_input(self, criteria: SearchCriteria) -> dict[str, Any]:
        """Build input for web scraper to scrape Imovirtual."""
        urls: list[str] = []

        for loc_key in criteria.locations:
            if criteria.listing_type in (ListingType.RENT, ListingType.BUY):
                urls.append(self._location_to_imovirtual_url(loc_key, criteria.listing_type))

        # Since we're using a generic web scraper, we need to provide scraping config
        return {
            "startUrls": [{"url": url} for url in urls],
            "pageFunction": self._get_page_function(),
            "proxyConfiguration": {"useApifyProxy": True},
            "maxRequestsPerCrawl": 500,
        }

    def _get_page_function(self) -> str:
        """Return the page function for scraping Imovirtual."""
        return """
        async function pageFunction(context) {
            const { $, request, log } = context;
            const results = [];
            
            // Find all property cards
            $('article[data-cy="listing-item"]').each((index, element) => {
                try {
                    const $el = $(element);
                    const link = $el.find('a[data-cy="listing-item-link"]').attr('href');
                    const title = $el.find('[data-cy="listing-item-title"]').text().trim();
                    const price = $el.find('[data-cy="listing-item-price"]').text().trim();
                    const location = $el.find('[data-cy="listing-item-location"]').text().trim();
                    const area = $el.find('[data-cy="listing-item-area"]').text().trim();
                    const rooms = $el.find('[data-cy="listing-item-rooms"]').text().trim();
                    
                    results.push({
                        url: link ? 'https://www.imovirtual.com' + link : null,
                        title,
                        price,
                        location,
                        area,
                        rooms,
                        sourceUrl: request.url
                    });
                } catch (e) {
                    log.warning('Error parsing item: ' + e.message);
                }
            });
            
            return results;
        }
        """

    def parse_result(self, item: dict[str, Any]) -> Property | None:
        """Parse Imovirtual result into Property model."""
        try:
            url = item.get("url", "")
            if not url:
                return None

            # Extract ID from URL
            external_id = self._extract_id_from_url(url)
            if not external_id:
                external_id = str(hash(url))[:12]

            # Determine listing type from URL
            listing_type = ListingType.RENT if "arrendar" in url.lower() else ListingType.BUY

            # Parse price (remove currency symbols and spaces)
            price_str = item.get("price", "0")
            price = self._parse_price(price_str)
            if price == 0:
                return None

            # Parse area
            area_str = item.get("area", "0")
            area = self._parse_area(area_str)
            price_per_m2 = price / area if area > 0 else None

            # Parse rooms
            rooms_str = item.get("rooms", "")
            bedrooms = self._parse_rooms(rooms_str)

            # Extract location
            location_str = item.get("location", "")
            municipality, district = self._parse_location(location_str)

            # Extract features from description/features
            has_garage, has_garden, has_pool, has_terrace = self._extract_features(item)

            return Property(
                external_id=external_id,
                source=PropertySource.IMOVIRTUAL,
                url=url,
                title=item.get("title", f"Property in {municipality}"),
                address=location_str,
                municipality=municipality,
                district=district,
                latitude=item.get("latitude"),
                longitude=item.get("longitude"),
                listing_type=listing_type,
                property_type=item.get("propertyType", "apartment"),
                price=price,
                price_per_m2=price_per_m2,
                area_m2=area if area > 0 else None,
                bedrooms=bedrooms,
                bathrooms=item.get("bathrooms"),
                floor=item.get("floor"),
                has_garage=has_garage,
                has_garden=has_garden,
                has_pool=has_pool,
                has_terrace=has_terrace,
                energy_rating=item.get("energyCertificate"),
                description=item.get("description"),
                features=item.get("features", []) or [],
                images=item.get("images", []) or [],
            )

        except Exception as e:
            logger.warning(f"Failed to parse Imovirtual item: {e}")
            return None

    def _extract_id_from_url(self, url: str) -> str:
        """Extract property ID from Imovirtual URL."""
        # URLs like: https://www.imovirtual.com/pt/anuncio/apartamento-t2-ID1234.html
        match = re.search(r"ID(\d+)", url)
        if match:
            return match.group(1)
        return ""

    def _parse_price(self, price_str: str) -> float:
        """Parse price string to float."""
        if not price_str:
            return 0.0
        # Remove currency symbols, spaces, and convert
        cleaned = re.sub(r"[^\d,.]", "", price_str)
        # Handle European number format (1.234,56 -> 1234.56)
        cleaned = cleaned.replace(".", "").replace(",", ".")
        try:
            return float(cleaned)
        except ValueError:
            return 0.0

    def _parse_area(self, area_str: str) -> float:
        """Parse area string to float."""
        if not area_str:
            return 0.0
        match = re.search(r"(\d+(?:[.,]\d+)?)", area_str)
        if match:
            return float(match.group(1).replace(",", "."))
        return 0.0

    def _parse_rooms(self, rooms_str: str) -> int | None:
        """Parse rooms string to int."""
        if not rooms_str:
            return None
        # Match T0, T1, T2, etc. or just numbers
        match = re.search(r"T?(\d+)", rooms_str, re.IGNORECASE)
        if match:
            return int(match.group(1))
        return None

    def _parse_location(self, location_str: str) -> tuple[str, str]:
        """Parse location string into municipality and district."""
        if not location_str:
            return "Unknown", "Unknown"

        parts = [p.strip() for p in location_str.split(",")]
        municipality = parts[0] if parts else "Unknown"
        district = parts[-1] if len(parts) > 1 else "Unknown"

        return municipality, district
