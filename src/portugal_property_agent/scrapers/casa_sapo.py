"""Casa Sapo scraper using httpx + BeautifulSoup."""

import logging
import re

from portugal_property_agent.config import TARGET_LOCATIONS
from portugal_property_agent.models import ListingType, Property, PropertySource, SearchCriteria
from portugal_property_agent.scrapers.httpx_base import HttpxScraper

logger = logging.getLogger(__name__)


class CasaSapoScraper(HttpxScraper):
    @property
    def source_name(self) -> str:
        return "CasaSapo"

    def _build_url(self, location_key: str, criteria: SearchCriteria) -> str:
        location = TARGET_LOCATIONS.get(location_key, {})
        name = location.get("name", location_key).lower().replace(" ", "-")
        listing_prefix = "arrendar" if criteria.listing_type == ListingType.RENT else "comprar"

        base_url = f"https://casa.sapo.pt/{listing_prefix}-casas/{name}/"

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

    async def scrape(self, criteria: SearchCriteria) -> list[Property]:
        properties: list[Property] = []

        try:
            for loc_key in criteria.locations:
                url = self._build_url(loc_key, criteria)
                logger.info(f"Scraping Casa Sapo: {url}")

                soup = await self._fetch(url)
                if not soup:
                    continue

                listings = soup.select(".property")
                logger.info(f"Found {len(listings)} Casa Sapo listings in {loc_key}")

                for listing in listings[:50]:
                    try:
                        prop = self._parse_listing(listing, criteria, loc_key)
                        if prop:
                            properties.append(prop)
                    except Exception:
                        logger.debug("Failed to parse Casa Sapo listing", exc_info=True)

                await self._random_delay(2, 4)

        except Exception:
            logger.exception("Casa Sapo scraper error")
        finally:
            await self._close_client()

        return properties

    def _parse_listing(
        self, listing, criteria: SearchCriteria, location_key: str
    ) -> Property | None:
        prop_id = listing.get("id", "")
        external_id = prop_id.replace("property_", "") if prop_id else ""

        link_el = listing.select_one(".property-media a")
        if not link_el:
            return None

        url = self._get_attr(link_el, "href")
        if not url:
            return None

        if "counter.aspx" in url and "l=" in url:
            match = re.search(r"l=(https?://[^&]+)", url)
            if match:
                url = match.group(1)

        if not url.startswith("http"):
            url = f"https://casa.sapo.pt{url}"

        title_el = listing.select_one(".featured-property-header")
        title = self._get_text(title_el) or self._get_attr(link_el, "title") or "Property"

        actual_listing_type = self._detect_listing_type(url, title, criteria.listing_type)
        if actual_listing_type != criteria.listing_type:
            return None

        type_el = listing.select_one(".property-type")
        type_text = self._get_text(type_el).lower()
        property_type = self._detect_property_type(type_text)

        loc_el = listing.select_one(".property-location")
        address = self._get_text(loc_el)

        location = TARGET_LOCATIONS.get(location_key, {})
        municipality = location.get("name", location_key.replace("-", " ").title())
        district = location.get("district", "")

        price_el = listing.select_one(".property-price-value")
        price_text = self._get_text(price_el)
        price = self._extract_price_for_type(price_text, actual_listing_type)

        if price == 0:
            return None
        if criteria.max_price > 0 and price > criteria.max_price:
            return None
        if actual_listing_type == ListingType.RENT and price > 10000:
            return None
        if actual_listing_type == ListingType.BUY and price < 10000:
            return None

        features_el = listing.select_one(".property-features-text")
        features_text = self._get_text(features_el)
        area = self._parse_area(features_text)
        bedrooms = self._parse_bedrooms(title) or self._parse_bedrooms(type_text)

        if criteria.min_bedrooms > 0 and bedrooms is not None and bedrooms < criteria.min_bedrooms:
            return None

        img_el = listing.select_one(".property-photos img")
        images = [self._get_attr(img_el, "src")] if img_el else []

        full_text = title + " " + address
        has_garage, has_garden, has_pool, has_terrace = self._extract_features(full_text)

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

    def _detect_listing_type(self, url: str, title: str, default: ListingType) -> ListingType:
        url_lower = url.lower()
        title_lower = title.lower()

        if "/comprar-" in url_lower or "-comprar-" in url_lower:
            return ListingType.BUY
        if "/arrendar-" in url_lower or "-arrendar-" in url_lower or "/alugar-" in url_lower:
            return ListingType.RENT

        if "para comprar" in title_lower:
            return ListingType.BUY
        if "para arrendar" in title_lower or "para alugar" in title_lower:
            return ListingType.RENT

        return default

    def _detect_property_type(self, type_text: str) -> str:
        if "quarto" in type_text or "room" in type_text:
            return "room"
        if "quinta" in type_text:
            return "villa"
        if "moradia" in type_text or "vivenda" in type_text:
            return "house"
        if "apartamento" in type_text or re.search(r"\bt\d+\b", type_text, re.IGNORECASE):
            return "apartment"
        return "house"

    def _extract_price_for_type(self, price_text: str, listing_type: ListingType) -> float:
        if "/" in price_text:
            parts = price_text.split("/")
            price_text = parts[-1].strip() if listing_type == ListingType.RENT else parts[0].strip()
        return self._parse_price(price_text)
