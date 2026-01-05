"""Casa Sapo scraper - free Portuguese real estate source using Playwright."""

import logging
import re
from typing import Any

from portugal_property_agent.config import TARGET_LOCATIONS
from portugal_property_agent.models import ListingType, Property, PropertySource, SearchCriteria
from portugal_property_agent.scrapers.direct import DirectScraper, PLAYWRIGHT_AVAILABLE

if PLAYWRIGHT_AVAILABLE:
    from playwright.async_api import Page

logger = logging.getLogger(__name__)


class CasaSapoScraper(DirectScraper):
    """Free scraper for Casa Sapo (Portuguese real estate portal)."""

    @property
    def source_name(self) -> str:
        return "CasaSapo"

    def _location_to_url(self, location_key: str, listing_type: ListingType) -> str:
        """Convert location key to Casa Sapo search URL."""
        location = TARGET_LOCATIONS.get(location_key, {})
        name = location.get("name", location_key).lower().replace(" ", "-")

        # Casa Sapo URL structure: /arrendar-casas/viana-do-castelo/
        # Note: uses location name directly, not district/name
        listing_prefix = "arrendar" if listing_type == ListingType.RENT else "comprar"
        return f"https://casa.sapo.pt/{listing_prefix}-casas/{name}/"

    def _build_search_url(self, base_url: str, criteria: SearchCriteria) -> str:
        """Build search URL with filters."""
        params: list[str] = []

        if criteria.min_price > 0:
            params.append(f"pi={int(criteria.min_price)}")
        if criteria.max_price > 0:
            params.append(f"pf={int(criteria.max_price)}")
        if criteria.min_bedrooms > 0:
            params.append(f"qi={criteria.min_bedrooms}")
        if criteria.min_area_m2 > 0:
            params.append(f"ai={int(criteria.min_area_m2)}")

        if params:
            return f"{base_url}?{'&'.join(params)}"
        return base_url

    async def _scrape_page(self, page: "Page", criteria: SearchCriteria) -> list[Property]:
        """Scrape properties from Casa Sapo."""
        properties: list[Property] = []

        for loc_key in criteria.locations:
            base_url = self._location_to_url(loc_key, criteria.listing_type)
            url = self._build_search_url(base_url, criteria)

            logger.info(f"Scraping Casa Sapo: {url}")

            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                await self._random_delay(2, 3)

                # Wait for property containers
                await page.wait_for_selector(".property", timeout=15000)

                # Extract listings - use .property container which has full info
                listings = await page.query_selector_all(".property")
                logger.info(f"Found {len(listings)} Casa Sapo listings in {loc_key}")

                for listing in listings[:50]:
                    try:
                        prop = await self._parse_listing(listing, criteria, loc_key)
                        if prop:
                            properties.append(prop)
                    except Exception as e:
                        logger.debug(f"Failed to parse Casa Sapo listing: {e}")
                        continue

                await self._random_delay(2, 4)

            except Exception as e:
                logger.error(f"Error scraping Casa Sapo {loc_key}: {e}")
                continue

        return properties

    async def _parse_listing(
        self, listing: Any, criteria: SearchCriteria, location_key: str
    ) -> Property | None:
        """Parse a Casa Sapo listing."""
        listing_type = criteria.listing_type
        try:
            # Get the property ID from container
            prop_id = await listing.get_attribute("id")
            external_id = prop_id.replace("property_", "") if prop_id else ""

            # Get URL from the first link in media section
            link_el = await listing.query_selector(".property-media a")
            if not link_el:
                return None

            url = await link_el.get_attribute("href")
            if not url:
                return None

            # Handle tracking URLs - extract actual destination
            if "counter.aspx" in url and "l=" in url:
                # Extract the actual URL from tracking parameter
                match = re.search(r"l=(https?://[^&]+)", url)
                if match:
                    url = match.group(1)

            if not url.startswith("http"):
                url = f"https://casa.sapo.pt{url}"

            # Get title from header or link title
            title_el = await listing.query_selector(".featured-property-header")
            if title_el:
                title = await title_el.inner_text()
            else:
                title = await link_el.get_attribute("title") or "Property"

            # IMPORTANT: Detect REAL listing type from URL or title
            # Casa Sapo shows mixed results, so we must detect from content
            actual_listing_type = self._detect_listing_type(url, title, listing_type)
            
            # Skip if listing type doesn't match what we're searching for
            if actual_listing_type != listing_type:
                logger.debug(f"Skipping {actual_listing_type.value} listing (searching for {listing_type.value}): {title[:50]}")
                return None

            type_text = ""

            type_el = await listing.query_selector(".property-type")
            property_type = "house"
            if type_el:
                type_text = (await type_el.inner_text()).lower().strip()

                if "quarto" in type_text or "room" in type_text:
                    property_type = "room"
                elif "quinta" in type_text:
                    property_type = "villa"
                elif "moradia" in type_text or "vivenda" in type_text:
                    property_type = "house"
                elif "apartamento" in type_text or re.search(r"\bt\d+\b", type_text, re.IGNORECASE):
                    property_type = "apartment"

            # Get location
            loc_el = await listing.query_selector(".property-location")
            address = ""
            if loc_el:
                address = await loc_el.inner_text()

            location = TARGET_LOCATIONS.get(location_key, {})
            municipality = location.get("name", location_key.replace("-", " ").title())
            district = location.get("district", "")

            # Get price - handle "comprar / alugar" format
            price_el = await listing.query_selector(".property-price-value")
            price = 0.0
            if price_el:
                price_text = await price_el.inner_text()
                # For rent listings, price might be "99.000 € / 550 €" - get the rent part
                if actual_listing_type == ListingType.RENT and "/" in price_text:
                    parts = price_text.split("/")
                    price_text = parts[-1].strip()  # Get the rent price (after /)
                elif actual_listing_type == ListingType.BUY and "/" in price_text:
                    parts = price_text.split("/")
                    price_text = parts[0].strip()  # Get the buy price (before /)
                price = self._parse_price(price_text)

            if price == 0:
                return None
            
            # Filter by max price from criteria
            if criteria.max_price > 0 and price > criteria.max_price:
                logger.debug(f"Skipping property over max price (€{price:,.0f} > €{criteria.max_price:,.0f}): {title[:50]}")
                return None
            
            # Sanity check: rent prices should be < 10000, buy prices should be > 10000
            if actual_listing_type == ListingType.RENT and price > 10000:
                logger.debug(f"Skipping likely misclassified BUY as RENT (price €{price:,.0f}): {title[:50]}")
                return None
            if actual_listing_type == ListingType.BUY and price < 10000:
                logger.debug(f"Skipping likely misclassified RENT as BUY (price €{price:,.0f}): {title[:50]}")
                return None

            # Get features (area, rooms)
            features_el = await listing.query_selector(".property-features-text")
            area = None
            bedrooms = None
            if features_el:
                features_text = await features_el.inner_text()
                
                # Extract area
                area_match = re.search(r"(\d+)\s*m[²2]", features_text)
                if area_match:
                    area = float(area_match.group(1))
                
                room_match = re.search(r"T(\d+)", title, re.IGNORECASE)
                if room_match:
                    bedrooms = int(room_match.group(1))
                elif type_text:
                    room_match = re.search(r"\bt(\d+)\b", type_text, re.IGNORECASE)
                    if room_match:
                        bedrooms = int(room_match.group(1))

            # Filter by min_bedrooms
            if criteria.min_bedrooms > 0 and bedrooms is not None and bedrooms < criteria.min_bedrooms:
                logger.debug(f"Skipping property with {bedrooms} bedrooms (min is {criteria.min_bedrooms}): {title[:50]}")
                return None

            # Get image
            img_el = await listing.query_selector(".property-photos img")
            images: list[str] = []
            if img_el:
                img_src = await img_el.get_attribute("src")
                if img_src:
                    images.append(img_src)

            # Extract features from title
            has_garage, has_garden, has_pool, has_terrace = self._extract_features(title + " " + address)

            return Property(
                external_id=f"sapo_{external_id}" if external_id else f"sapo_{hash(url)}",
                source=PropertySource.CASA_SAPO,
                url=url,
                title=title.strip(),
                address=address,
                municipality=municipality,
                district=district,
                latitude=None,
                longitude=None,
                listing_type=actual_listing_type,
                property_type=property_type,
                price=price,
                price_per_m2=price / area if area and area > 0 else None,
                area_m2=area,
                bedrooms=bedrooms,
                bathrooms=None,
                floor=None,
                has_garage=has_garage,
                has_garden=has_garden,
                has_pool=has_pool,
                has_terrace=has_terrace,
                energy_rating=None,
                description="",
                features=[],
                images=images,
            )

        except Exception as e:
            logger.debug(f"Casa Sapo parse error: {e}")
            return None

    def _detect_listing_type(self, url: str, title: str, default: ListingType) -> ListingType:
        """
        Detect the actual listing type from URL or title.
        Casa Sapo shows mixed results, so we need to detect from content.
        """
        url_lower = url.lower()
        title_lower = title.lower()
        
        # Check URL first (most reliable)
        if "/comprar-" in url_lower or "-comprar-" in url_lower:
            return ListingType.BUY
        if "/arrendar-" in url_lower or "-arrendar-" in url_lower or "/alugar-" in url_lower:
            return ListingType.RENT
        
        # Check title
        if "para comprar" in title_lower or "comprar" in title_lower and "arrendar" not in title_lower:
            return ListingType.BUY
        if "para arrendar" in title_lower or "para alugar" in title_lower or "arrendar" in title_lower:
            return ListingType.RENT
        
        # Default to what was searched
        return default

    def _parse_price(self, price_text: str) -> float:
        """Parse price from text.
        
        Handles formats like:
        - "245.000 €"
        - "245.000 € / 260.000 €" (takes first price for buy, second for rent)
        - "550 €/mês"
        """
        # If there's a "/" it might be buy/rent or price range - already handled before calling
        # But if we still get something like "245000260000", it's a parsing error
        
        # First, try to extract just the first number sequence
        clean = price_text.strip()
        
        # Remove currency symbols and unit markers
        clean = re.sub(r"[€]", "", clean)
        clean = re.sub(r"/mês", "", clean, flags=re.IGNORECASE)
        clean = clean.strip()
        
        # If there's still a "/" take just the first part
        if "/" in clean:
            clean = clean.split("/")[0].strip()
        
        # Portuguese number format: 245.000 (dot as thousand separator)
        # Remove thousand separators (dots) but keep decimal comma
        clean = clean.replace(".", "").replace(",", ".")
        clean = clean.strip()
        
        # Extract the number
        match = re.search(r"^(\d+(?:\.\d+)?)", clean)
        if match:
            try:
                price = float(match.group(1))
                # Sanity check - if price is absurdly high, it's likely a parsing error
                if price > 50000000:  # 50 million - definitely wrong
                    logger.debug(f"Price too high, likely parsing error: {price_text} -> {price}")
                    return 0.0
                return price
            except ValueError:
                pass
        return 0.0
