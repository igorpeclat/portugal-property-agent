import logging
import re
from typing import TYPE_CHECKING

from portugal_property_agent.config import TARGET_LOCATIONS
from portugal_property_agent.models import ListingType, Property, PropertySource, SearchCriteria
from portugal_property_agent.scrapers.direct import DirectScraper, PLAYWRIGHT_AVAILABLE

if TYPE_CHECKING:
    from playwright.async_api import Page

logger = logging.getLogger(__name__)

ADDRESS_CODES = {
    "Viana do Castelo": "16",
    "Braga": "03",
    "Vila Real": "17",
    "Bragança": "04",
    "Porto": "13",
    "Aveiro": "01",
    "Viseu": "18",
    "Guarda": "09",
    "Coimbra": "06",
    "Castelo Branco": "05",
    "Leiria": "10",
    "Santarém": "14",
    "Lisboa": "11",
    "Portalegre": "12",
    "Évora": "07",
    "Setúbal": "15",
    "Beja": "02",
    "Faro": "08",
    "Madeira": "31",
    "Açores": "41",
}


class Century21Scraper(DirectScraper):
    @property
    def source_name(self) -> str:
        return "Century21"

    def _build_url(self, location_key: str, criteria: SearchCriteria) -> str:
        location = TARGET_LOCATIONS.get(location_key, {})
        name = location.get("name", location_key)
        district = location.get("district", "")

        listing_type = "arrendar" if criteria.listing_type == ListingType.RENT else "comprar"
        address_code = ADDRESS_CODES.get(district, "00")
        encoded_name = name.replace(" ", "+")

        base_url = f"https://www.century21.pt/{listing_type}"

        params: list[str] = []
        params.append(f"addresses={address_code}")
        params.append(f"address_names={encoded_name}+-+Distrito")

        if criteria.min_price > 0:
            params.append(f"pricemin={int(criteria.min_price)}")
        if criteria.max_price > 0:
            params.append(f"pricemax={int(criteria.max_price)}")
        if criteria.min_bedrooms > 0:
            params.append(f"bedrooms={criteria.min_bedrooms}")
        if criteria.min_area_m2 > 0:
            params.append(f"areamin={int(criteria.min_area_m2)}")

        return f"{base_url}?{'&'.join(params)}"

    async def _scrape_page(self, page: "Page", criteria: SearchCriteria) -> list[Property]:
        properties: list[Property] = []
        listing_type_path = "arrendar" if criteria.listing_type == ListingType.RENT else "comprar"

        for loc_key in criteria.locations:
            url = self._build_url(loc_key, criteria)
            logger.info(f"Scraping Century21: {url}")

            try:
                await page.goto(url, wait_until="networkidle", timeout=60000)
                await page.wait_for_selector(".group", timeout=15000)
                await self._random_delay(1, 2)

                listings = await page.query_selector_all(".group")
                logger.info(f"Found {len(listings)} Century21 listings in {loc_key}")

                for listing in listings[:30]:
                    try:
                        prop = await self._parse_listing(listing, criteria, loc_key, listing_type_path)
                        if prop:
                            properties.append(prop)
                    except Exception:
                        logger.debug("Failed to parse Century21 listing", exc_info=True)

            except Exception as e:
                logger.warning(f"Century21 page load failed for {loc_key}: {e}")

            await self._random_delay(2, 4)

        return properties

    async def _parse_listing(
        self, listing, criteria: SearchCriteria, location_key: str, listing_type_path: str
    ) -> Property | None:
        link_el = await listing.query_selector("a.box-link")
        if not link_el:
            link_el = await listing.query_selector(f"a[href*='/{listing_type_path}/']")
        if not link_el:
            return None

        url = await link_el.get_attribute("href")
        if not url:
            return None

        if f"/{listing_type_path}/" not in url:
            return None

        if not url.startswith("http"):
            url = f"https://www.century21.pt{url}"

        id_match = re.search(r"/(C\d+-\d+)$", url)
        external_id = id_match.group(1) if id_match else str(hash(url))

        title = await link_el.inner_text() if link_el else "Century21 Property"
        title = title.strip() if title else "Century21 Property"

        price_el = await listing.query_selector(".tagline-1, [class*='price']")
        price_text = await price_el.inner_text() if price_el else "0"
        price = self._parse_price(price_text)

        if price == 0:
            return None

        location = TARGET_LOCATIONS.get(location_key, {})
        municipality = location.get("name", location_key.replace("-", " ").title())
        district = location.get("district", "")

        area = None
        bedrooms = None
        bathrooms = None

        details = await listing.query_selector_all("[class*='px-']")
        for detail in details:
            detail_text = (await detail.inner_text()).lower()
            if "m²" in detail_text or "m2" in detail_text:
                area_match = re.search(r"(\d+)", detail_text)
                if area_match:
                    area = float(area_match.group(1))
            elif "hab" in detail_text:
                bed_match = re.search(r"(\d+)", detail_text)
                if bed_match:
                    bedrooms = int(bed_match.group(1))
            elif "wc" in detail_text:
                bath_match = re.search(r"(\d+)", detail_text)
                if bath_match:
                    bathrooms = int(bath_match.group(1))

        if bedrooms is None:
            room_match = re.search(r"[tT](\d+)", title)
            if room_match:
                bedrooms = int(room_match.group(1))

        title_lower = title.lower()
        if "apartamento" in title_lower or re.search(r"\bt\d+\b", title_lower):
            property_type = "apartment"
        elif "moradia" in title_lower or "vivenda" in title_lower:
            property_type = "house"
        elif "loja" in title_lower or "escritório" in title_lower:
            property_type = "commercial"
        elif "terreno" in title_lower or "lote" in title_lower:
            property_type = "land"
        else:
            property_type = "house"

        img_el = await listing.query_selector("img")
        images: list[str] = []
        if img_el:
            img_src = await img_el.get_attribute("src")
            if img_src and not img_src.startswith("data:"):
                images.append(img_src)

        has_garage, has_garden, has_pool, has_terrace = self._extract_features(title)

        return Property(
            external_id=f"c21_{external_id}",
            source=PropertySource.CENTURY21,
            url=url,
            title=title,
            address="",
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
            bathrooms=bathrooms,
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

    def _parse_price(self, price_text: str) -> float:
        clean = re.sub(r"[€/mês\s]", "", price_text, flags=re.IGNORECASE)
        clean = clean.replace(".", "").replace(",", ".")
        match = re.search(r"(\d+(?:\.\d+)?)", clean)
        if match:
            try:
                return float(match.group(1))
            except ValueError:
                pass
        return 0.0
