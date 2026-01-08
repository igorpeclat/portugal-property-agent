"""Imovirtual Portugal scraper using httpx + __NEXT_DATA__ JSON parsing."""

import json
import logging
import re
from typing import Any

from portugal_property_agent.config import TARGET_LOCATIONS
from portugal_property_agent.models import ListingType, Property, PropertySource, SearchCriteria
from portugal_property_agent.scrapers.httpx_base import HttpxScraper

logger = logging.getLogger(__name__)


# Map roomsNumber values to integer
ROOMS_MAP = {
    "ONE": 1,
    "TWO": 2,
    "THREE": 3,
    "FOUR": 4,
    "FIVE": 5,
    "SIX": 6,
    "SEVEN": 7,
    "EIGHT": 8,
    "NINE": 9,
    "TEN": 10,
}


class ImovirtualDirectScraper(HttpxScraper):
    """Scraper for Imovirtual Portugal using __NEXT_DATA__ JSON extraction."""

    @property
    def source_name(self) -> str:
        return "Imovirtual"

    def _get_location_slug(self, location_key: str) -> str:
        """Map location key to Imovirtual URL slug."""
        # Imovirtual uses district names in URLs
        location = TARGET_LOCATIONS.get(location_key, {})
        district = location.get("district", location_key).lower()

        slug_map: dict[str, str] = {
            "viana do castelo": "viana-do-castelo",
            "vila real": "vila-real",
            "castelo branco": "castelo-branco",
        }
        return slug_map.get(district) or district.replace(" ", "-")

    def _build_url(
        self, location_key: str, criteria: SearchCriteria, property_type: str, page: int = 1
    ) -> str:
        location_slug = self._get_location_slug(location_key)
        listing_type = "arrendar" if criteria.listing_type == ListingType.RENT else "comprar"

        base_url = f"https://www.imovirtual.com/pt/resultados/{listing_type}/{property_type}/{location_slug}"

        params: list[str] = []

        if criteria.min_price > 0:
            params.append(f"priceMin={int(criteria.min_price)}")
        if criteria.max_price > 0:
            params.append(f"priceMax={int(criteria.max_price)}")

        params.append("limit=36")
        if page > 1:
            params.append(f"page={page}")

        if params:
            return f"{base_url}?{'&'.join(params)}"
        return base_url

    async def scrape(self, criteria: SearchCriteria) -> list[Property]:
        properties: list[Property] = []
        seen_ids: set[str] = set()

        property_types = ["apartamento", "moradia"]

        try:
            for loc_key in criteria.locations:
                for prop_type in property_types:
                    for page in range(1, 3):
                        url = self._build_url(loc_key, criteria, prop_type, page)
                        logger.info(f"Scraping Imovirtual: {url}")

                        soup = await self._fetch(url)
                        if not soup:
                            continue

                        script_tag = soup.select_one('script#__NEXT_DATA__')
                        if not script_tag:
                            logger.warning(f"No __NEXT_DATA__ found for {url}")
                            continue

                        try:
                            data = json.loads(script_tag.string or "{}")
                        except json.JSONDecodeError:
                            logger.warning(f"Failed to parse __NEXT_DATA__ JSON for {url}")
                            continue

                        items = (
                            data.get("props", {})
                            .get("pageProps", {})
                            .get("data", {})
                            .get("searchAds", {})
                            .get("items", [])
                        )

                        if not items:
                            logger.info(f"No items found on page {page} for {loc_key}/{prop_type}")
                            break

                        logger.info(f"Found {len(items)} Imovirtual {prop_type} on page {page}")

                        for item in items:
                            try:
                                prop = self._parse_item(item, criteria, loc_key)
                                if prop and prop.external_id not in seen_ids:
                                    seen_ids.add(prop.external_id)
                                    properties.append(prop)
                            except Exception:
                                logger.debug("Failed to parse Imovirtual item", exc_info=True)

                        if len(items) < 36:
                            break

                        await self._random_delay(2, 4)

        except Exception:
            logger.exception("Imovirtual scraper error")
        finally:
            await self._close_client()

        return properties

    def _parse_item(
        self, item: dict[str, Any], criteria: SearchCriteria, location_key: str
    ) -> Property | None:
        """Parse an Imovirtual listing from JSON data."""
        # Get basic info
        item_id = item.get("id")
        if not item_id:
            return None

        title = item.get("title", "").strip()
        slug = item.get("slug", "")

        # Build URL - format: /pt/ad/{slug}
        url = f"https://www.imovirtual.com/pt/ad/{slug}" if slug else ""
        if not url:
            return None

        # Get price
        total_price = item.get("totalPrice", {})
        price = total_price.get("value", 0) if isinstance(total_price, dict) else 0

        # Filter out invalid prices (some have 10000000 as placeholder)
        if price == 0 or price > 5_000_000:
            return None

        # Filter by price range
        if criteria.max_price > 0 and price > criteria.max_price:
            return None

        # Get area
        area = item.get("areaInSquareMeters")
        price_per_m2 = price / area if area and area > 0 else None

        # Get rooms - convert text to number
        rooms_text = item.get("roomsNumber", "")
        bedrooms = ROOMS_MAP.get(rooms_text) if rooms_text else None

        # Parse bedrooms from title as fallback (T1, T2, etc.)
        if bedrooms is None:
            bedrooms = self._parse_bedrooms(title)

        # Get location info
        location = item.get("location", {})
        address_info = location.get("address", {})
        reverse_geo = location.get("reverseGeocoding", {})
        geo_locations = reverse_geo.get("locations", [])

        # Extract municipality and district from reverseGeocoding
        municipality = ""
        district = ""
        for geo in geo_locations:
            level = geo.get("locationLevel", "")
            if level == "council":
                municipality = geo.get("name", "")
            elif level == "district":
                district = geo.get("name", "")

        # Fallback to address info
        if not municipality:
            city = address_info.get("city", {})
            municipality = city.get("name", "") if isinstance(city, dict) else ""
        if not district:
            province = address_info.get("province", {})
            district = province.get("name", "") if isinstance(province, dict) else ""

        # Build address from street info
        street = address_info.get("street", {})
        street_name = street.get("name", "") if isinstance(street, dict) else ""
        address = street_name if street_name else municipality

        # Determine property type from estate field
        estate = item.get("estate", "").upper()
        property_type = self._map_property_type(estate, title)

        # Determine listing type from transaction field
        transaction = item.get("transaction", "").upper()
        listing_type = ListingType.RENT if transaction == "RENT" else ListingType.BUY

        # Get images
        images: list[str] = []
        for img in item.get("images", [])[:5]:
            if isinstance(img, dict):
                img_url = img.get("large") or img.get("medium")
                if img_url:
                    images.append(img_url)

        # Get description if available
        description = item.get("shortDescription", "") or ""

        # Extract features from title and description
        full_text = f"{title} {description}"
        has_garage, has_garden, has_pool, has_terrace = self._extract_features(full_text)

        # Get floor number if available
        floor_text = item.get("floorNumber")
        floor = self._parse_floor(floor_text)

        return Property(
            external_id=f"imovirtual_{item_id}",
            source=PropertySource.IMOVIRTUAL,
            url=url,
            title=title,
            address=address,
            municipality=municipality,
            district=district,
            latitude=None,
            longitude=None,
            listing_type=listing_type,
            property_type=property_type,
            price=price,
            price_per_m2=price_per_m2,
            area_m2=area,
            bedrooms=bedrooms,
            bathrooms=None,
            floor=floor,
            has_garage=has_garage,
            has_garden=has_garden,
            has_pool=has_pool,
            has_terrace=has_terrace,
            energy_rating=None,
            description=description,
            features=[],
            images=images,
        )

    def _map_property_type(self, estate: str, title: str) -> str:
        """Map Imovirtual estate type to our property type."""
        estate_map = {
            "FLAT": "apartment",
            "APARTMENT": "apartment",
            "HOUSE": "house",
            "TERRAIN": "land",
            "LAND": "land",
            "COMMERCIAL": "commercial",
            "OFFICE": "commercial",
            "GARAGE": "garage",
            "ROOM": "room",
        }

        if estate in estate_map:
            return estate_map[estate]

        # Fallback to title parsing
        title_lower = title.lower()
        if any(w in title_lower for w in ["apartamento", "t1", "t2", "t3", "t4", "t5"]):
            return "apartment"
        if any(w in title_lower for w in ["moradia", "vivenda", "casa"]):
            return "house"
        if any(w in title_lower for w in ["quinta", "herdade"]):
            return "villa"
        if any(w in title_lower for w in ["terreno", "lote"]):
            return "land"

        return "apartment"

    def _parse_floor(self, floor_text: str | None) -> int | None:
        """Parse floor number from Imovirtual format."""
        if not floor_text:
            return None

        floor_map = {
            "BASEMENT": -1,
            "GROUND_FLOOR": 0,
            "FIRST": 1,
            "SECOND": 2,
            "THIRD": 3,
            "FOURTH": 4,
            "FIFTH": 5,
            "SIXTH": 6,
            "SEVENTH": 7,
            "EIGHTH": 8,
            "NINTH": 9,
            "TENTH": 10,
            "ABOVE_TENTH": 11,
        }

        return floor_map.get(floor_text.upper())
