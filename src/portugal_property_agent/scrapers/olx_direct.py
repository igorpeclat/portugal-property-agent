"""OLX Portugal scraper using httpx + BeautifulSoup."""

import logging
import re

from portugal_property_agent.config import TARGET_LOCATIONS
from portugal_property_agent.models import ListingType, Property, PropertySource, SearchCriteria
from portugal_property_agent.scrapers.httpx_base import HttpxScraper

logger = logging.getLogger(__name__)


class OlxDirectScraper(HttpxScraper):
    """Scraper for OLX Portugal (direct, no Apify)."""

    @property
    def source_name(self) -> str:
        return "OLX"

    def _get_olx_district_slug(self, district: str) -> str:
        """Map district name to OLX URL slug."""
        slug_map = {
            "viana do castelo": "vianadocastelo",
            "vila real": "vilareal",
            "bragança": "braganca",
            "castelo branco": "castelobranco",
            "santarém": "santarem",
            "évora": "evora",
            "setúbal": "setubal",
            "lisboa": "lisboa",
        }
        return slug_map.get(district.lower(), district.lower().replace(" ", "-"))

    def _build_url(self, location_key: str, criteria: SearchCriteria) -> str:
        """Build OLX search URL."""
        location = TARGET_LOCATIONS.get(location_key, {})
        district = location.get("district", location_key).lower()
        olx_slug = self._get_olx_district_slug(district)

        search_type = "arrendar" if criteria.listing_type == ListingType.RENT else "comprar"
        base_url = f"https://www.olx.pt/imoveis/{olx_slug}/q-{search_type}/"

        params: list[str] = []
        if criteria.min_price > 0:
            params.append(f"search[filter_float_price:from]={int(criteria.min_price)}")
        if criteria.max_price > 0:
            params.append(f"search[filter_float_price:to]={int(criteria.max_price)}")

        if params:
            return f"{base_url}?{'&'.join(params)}"
        return base_url

    async def scrape(self, criteria: SearchCriteria) -> list[Property]:
        """Scrape properties from OLX."""
        properties: list[Property] = []

        try:
            for loc_key in criteria.locations:
                url = self._build_url(loc_key, criteria)
                logger.info(f"Scraping OLX: {url}")

                soup = await self._fetch(url)
                if not soup:
                    continue

                # OLX uses various selectors for listings
                listings = soup.select("[data-cy='l-card']")
                if not listings:
                    listings = soup.select(".css-1sw7q4x")
                if not listings:
                    listings = soup.select(".offer-wrapper")
                if not listings:
                    # Try more generic selectors
                    listings = soup.select("[data-testid='listing-grid'] > div")

                logger.info(f"Found {len(listings)} OLX listings in {loc_key}")

                for listing in listings[:30]:
                    try:
                        prop = self._parse_listing(listing, criteria, loc_key)
                        if prop:
                            properties.append(prop)
                    except Exception:
                        logger.debug("Failed to parse OLX listing", exc_info=True)

                await self._random_delay(2, 4)

        except Exception:
            logger.exception("OLX scraper error")
        finally:
            await self._close_client()

        return properties

    def _parse_listing(
        self, listing, criteria: SearchCriteria, location_key: str
    ) -> Property | None:
        """Parse an OLX listing."""
        # Get URL
        link_el = listing.select_one("a[href*='/anuncio/'], a[href*='/d/']")
        if not link_el:
            link_el = listing.select_one("a")
        if not link_el:
            return None

        url = self._get_attr(link_el, "href")
        if not url:
            return None
        if not url.startswith("http"):
            url = f"https://www.olx.pt{url}"

        # Extract ID from URL
        id_match = re.search(r"ID([a-zA-Z0-9]+)", url)
        if not id_match:
            id_match = re.search(r"/d/anuncio/([^/]+)", url)
        external_id = id_match.group(1) if id_match else str(hash(url))

        # Get title
        title_el = listing.select_one("h6, h4, [data-cy='ad-card-title'], .title")
        title = self._get_text(title_el) or "OLX Property"

        # Get price
        price_el = listing.select_one("[data-testid='ad-price'], .price, [class*='price']")
        price_text = self._get_text(price_el)
        price = self._parse_price(price_text)

        if price == 0:
            return None

        # Filter by price range
        if criteria.max_price > 0 and price > criteria.max_price:
            return None

        # Get location info
        location = TARGET_LOCATIONS.get(location_key, {})
        municipality = location.get("name", location_key.replace("-", " ").title())
        district = location.get("district", "")

        # Get address/location from listing
        addr_el = listing.select_one(
            "[data-testid='location-date'], .location, [class*='location']"
        )
        address = ""
        if addr_el:
            addr_text = self._get_text(addr_el)
            # OLX shows "Location - Date", we want just location
            address = addr_text.split(" - ")[0].strip() if " - " in addr_text else addr_text

        # Get property details from listing text
        listing_text = listing.get_text(separator=" ", strip=True)
        area = None
        bedrooms = None

        area_match = re.search(r"(\d+)\s*m[²2]", listing_text)
        if area_match:
            area = float(area_match.group(1))

        room_match = re.search(r"T(\d+)", listing_text, re.IGNORECASE)
        if not room_match:
            room_match = re.search(r"(\d+)\s*quarto", listing_text, re.IGNORECASE)
        if room_match:
            bedrooms = int(room_match.group(1))

        # Determine property type
        title_lower = title.lower()
        is_apartment = (
            "apartamento" in title_lower
            or "t1" in title_lower
            or "t2" in title_lower
            or "t3" in title_lower
        )
        if is_apartment:
            property_type = "apartment"
        elif "moradia" in title_lower or "vivenda" in title_lower or "casa" in title_lower:
            property_type = "house"
        elif "quinta" in title_lower:
            property_type = "villa"
        else:
            property_type = "house"

        # Get image
        img_el = listing.select_one("img")
        images: list[str] = []
        if img_el:
            img_src = self._get_attr(img_el, "src") or self._get_attr(img_el, "data-src")
            if img_src and not img_src.startswith("data:"):
                images.append(img_src)

        # Extract features
        full_text = title + " " + listing_text
        has_garage, has_garden, has_pool, has_terrace = self._extract_features(full_text)

        return Property(
            external_id=f"olx_{external_id}",
            source=PropertySource.OLX,
            url=url,
            title=title.strip(),
            address=address,
            municipality=municipality,
            district=district,
            latitude=None,
            longitude=None,
            listing_type=criteria.listing_type,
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
