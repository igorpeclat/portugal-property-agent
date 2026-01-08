"""Free Idealista Portugal scraper using Playwright - no Apify required."""

import logging
import re
from typing import Any

from portugal_property_agent.config import TARGET_LOCATIONS
from portugal_property_agent.models import ListingType, Property, PropertySource, SearchCriteria
from portugal_property_agent.scrapers.direct import DirectScraper, PLAYWRIGHT_AVAILABLE

if PLAYWRIGHT_AVAILABLE:
    from playwright.async_api import Page

logger = logging.getLogger(__name__)


class IdealistaDirectScraper(DirectScraper):
    """Free direct scraper for Idealista Portugal using Playwright."""

    @property
    def source_name(self) -> str:
        """Return source name."""
        return "Idealista"

    def _location_to_url(self, location_key: str, listing_type: ListingType) -> str:
        """Convert location key to Idealista search URL."""
        location = TARGET_LOCATIONS.get(location_key, {})
        name = location.get("name", location_key).lower().replace(" ", "-")

        # Idealista URL structure for Portugal
        listing_prefix = "arrendar" if listing_type == ListingType.RENT else "comprar"
        return f"https://www.idealista.pt/{listing_prefix}-casas/{name}/"

    def _build_search_url(self, base_url: str, criteria: SearchCriteria) -> str:
        """Build search URL with filters."""
        params: list[str] = []

        # Price filters
        if criteria.min_price > 0:
            params.append(f"minPrice={int(criteria.min_price)}")
        max_price = criteria.max_price if criteria.listing_type == ListingType.RENT else criteria.max_price
        if max_price > 0:
            params.append(f"maxPrice={int(max_price)}")

        # Bedroom filters (T2 = 2 bedrooms, etc.)
        if criteria.min_bedrooms > 0:
            params.append(f"minRooms={criteria.min_bedrooms}")
        if criteria.max_bedrooms > 0:
            params.append(f"maxRooms={criteria.max_bedrooms}")

        # Area filter
        if criteria.min_area_m2 > 0:
            params.append(f"minSize={int(criteria.min_area_m2)}")

        if params:
            return f"{base_url}?{'&'.join(params)}"
        return base_url

    async def _scrape_page(self, page: "Page", criteria: SearchCriteria) -> list[Property]:
        """Scrape properties from Idealista."""
        properties: list[Property] = []

        for loc_key in criteria.locations:
            base_url = self._location_to_url(loc_key, criteria.listing_type)
            url = self._build_search_url(base_url, criteria)

            logger.info(f"Scraping Idealista: {url}")

            try:
                # Navigate with retry
                for attempt in range(3):
                    try:
                        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                        break
                    except Exception as e:
                        if attempt == 2:
                            raise
                        logger.warning(f"Retry {attempt + 1} for {url}: {e}")
                        await self._random_delay(2, 5)

                # Wait for content
                await page.wait_for_selector(".item-info-container, .items-container", timeout=10000)

                # Check for captcha/block
                if await self._check_blocked(page):
                    logger.warning(f"Blocked by Idealista anti-bot. Skipping {loc_key}")
                    continue

                # Extract listings
                listings = await page.query_selector_all("article.item")
                logger.info(f"Found {len(listings)} listings in {loc_key}")

                for listing in listings[:50]:  # Limit per location
                    try:
                        prop = await self._parse_listing(listing, criteria.listing_type)
                        if prop:
                            properties.append(prop)
                    except Exception as e:
                        logger.debug("Failed to parse listing", exc_info=True)
                        continue

                await self._random_delay(2, 4)

            except Exception:
                logger.exception(f"Error scraping {loc_key}")
                continue

        return properties

    async def _check_blocked(self, page: "Page") -> bool:
        """Check if we've been blocked by anti-bot measures."""
        content = await page.content()
        blocked_indicators = [
            "captcha",
            "robot",
            "blocked",
            "access denied",
            "too many requests",
        ]
        return any(indicator in content.lower() for indicator in blocked_indicators)

    async def _parse_listing(self, listing: Any, listing_type: ListingType) -> Property | None:
        """Parse a single listing element into a Property."""
        try:
            # Get listing URL and ID
            link_el = await listing.query_selector("a.item-link")
            if not link_el:
                return None

            url = await link_el.get_attribute("href")
            if not url:
                return None

            if not url.startswith("http"):
                url = f"https://www.idealista.pt{url}"

            # Extract external ID from URL
            match = re.search(r"/imovel/(\d+)/", url)
            external_id = match.group(1) if match else url.split("/")[-2]

            # Get title
            title_el = await listing.query_selector(".item-link")
            title = await title_el.inner_text() if title_el else "Property"
            title = title.strip()

            # Get price
            price_el = await listing.query_selector(".item-price")
            price_text = await price_el.inner_text() if price_el else "0"
            price = self._parse_price(price_text)

            if price == 0:
                return None

            # Get location info
            location_el = await listing.query_selector(".item-detail-char .item-detail")
            location_text = await location_el.inner_text() if location_el else ""

            # Try to get more specific location
            municipality = self._extract_municipality(location_text, title, url)

            # Get details (rooms, area)
            details_els = await listing.query_selector_all(".item-detail-char span")
            bedrooms = None
            area = None

            for detail in details_els:
                text = await detail.inner_text()
                text_lower = text.lower()

                # Rooms: "3 quartos" or "T3"
                room_match = re.search(r"(\d+)\s*(?:quartos?|habs?)", text_lower)
                if room_match:
                    bedrooms = int(room_match.group(1))

                t_match = re.match(r"t(\d+)", text_lower)
                if t_match and bedrooms is None:
                    bedrooms = int(t_match.group(1))

                # Area: "120 m²"
                area_match = re.search(r"(\d+)\s*m[²2]", text_lower)
                if area_match:
                    area = float(area_match.group(1))

            # Get description for features
            desc_el = await listing.query_selector(".item-description, .ellipsis")
            description = await desc_el.inner_text() if desc_el else ""

            # Extract features
            all_text = f"{title} {description}".lower()
            has_garage, has_garden, has_pool, has_terrace = self._extract_features(all_text)

            # Calculate price per m2
            price_per_m2 = price / area if area and area > 0 else None

            # Get image
            img_el = await listing.query_selector("img.item-gallery")
            images: list[str] = []
            if img_el:
                img_src = await img_el.get_attribute("src")
                if img_src:
                    images.append(img_src)

            return Property(
                external_id=external_id,
                source=PropertySource.IDEALISTA,
                url=url,
                title=title,
                address="",
                municipality=municipality,
                district="",
                latitude=None,
                longitude=None,
                listing_type=listing_type,
                property_type="house",
                price=price,
                price_per_m2=price_per_m2,
                area_m2=area,
                bedrooms=bedrooms,
                bathrooms=None,
                floor=None,
                has_garage=has_garage,
                has_garden=has_garden,
                has_pool=has_pool,
                has_terrace=has_terrace,
                energy_rating=None,
                description=description,
                features=[],
                images=images,
            )

        except Exception as e:
            logger.debug(f"Error parsing listing: {e}")
            return None

    def _parse_price(self, price_text: str) -> float:
        """Parse price from text like '€850/mês' or '€125.000'."""
        # Remove currency symbols and clean
        clean = re.sub(r"[€\s/mês]", "", price_text)
        clean = clean.replace(".", "").replace(",", ".")

        # Extract number
        match = re.search(r"[\d.]+", clean)
        if match:
            try:
                return float(match.group())
            except ValueError:
                pass
        return 0.0

    def _extract_municipality(self, location_text: str, title: str, url: str) -> str:
        """Extract municipality from various sources."""
        # Try from URL first
        match = re.search(r"idealista\.pt/(?:arrendar|comprar)-\w+/([^/]+)", url)
        if match:
            return match.group(1).replace("-", " ").title()

        # Try from location text
        for loc_key, loc_data in TARGET_LOCATIONS.items():
            name = loc_data.get("name", "")
            if name.lower() in location_text.lower() or name.lower() in title.lower():
                return name

        return "Unknown"
