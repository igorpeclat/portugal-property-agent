import logging
import re
from typing import TYPE_CHECKING

from portugal_property_agent.config import TARGET_LOCATIONS
from portugal_property_agent.models import ListingType, Property, PropertySource, SearchCriteria
from portugal_property_agent.scrapers.direct import DirectScraper, PLAYWRIGHT_AVAILABLE

if TYPE_CHECKING:
    from playwright.async_api import Page

logger = logging.getLogger(__name__)


class RemaxScraper(DirectScraper):
    @property
    def source_name(self) -> str:
        return "Remax"

    def _build_url(self, location_key: str, criteria: SearchCriteria) -> str:
        location = TARGET_LOCATIONS.get(location_key, {})
        name = location.get("name", location_key).lower().replace(" ", "-")

        listing_type = "arrendar" if criteria.listing_type == ListingType.RENT else "comprar"
        base_url = f"https://www.remax.pt/pt/{listing_type}/casas/{name}"

        params: list[str] = []
        if criteria.min_price > 0:
            params.append(f"precominimo={int(criteria.min_price)}")
        if criteria.max_price > 0:
            params.append(f"precomaximo={int(criteria.max_price)}")
        if criteria.min_bedrooms > 0:
            params.append(f"quartos={criteria.min_bedrooms}")
        if criteria.min_area_m2 > 0:
            params.append(f"areaminima={int(criteria.min_area_m2)}")

        if params:
            return f"{base_url}?{'&'.join(params)}"
        return base_url

    async def _scrape_page(self, page: "Page", criteria: SearchCriteria) -> list[Property]:
        properties: list[Property] = []

        for loc_key in criteria.locations:
            url = self._build_url(loc_key, criteria)
            logger.info(f"Scraping Remax: {url}")

            try:
                await page.goto(url, wait_until="networkidle", timeout=60000)
                await page.wait_for_selector('[data-id="listing-card-container"]', timeout=15000)
                await self._random_delay(1, 2)

                listings = await page.query_selector_all('[data-id="listing-card-container"]')
                logger.info(f"Found {len(listings)} Remax listings in {loc_key}")

                for listing in listings[:30]:
                    try:
                        prop = await self._parse_listing(listing, criteria, loc_key)
                        if prop:
                            properties.append(prop)
                    except Exception:
                        logger.debug("Failed to parse Remax listing", exc_info=True)

            except Exception as e:
                logger.warning(f"Remax page load failed for {loc_key}: {e}")

            await self._random_delay(2, 4)

        return properties

    async def _parse_listing(self, listing, criteria: SearchCriteria, location_key: str) -> Property | None:
        link_el = await listing.query_selector('a[href*="/imovel/"]')
        if not link_el:
            link_el = await listing.query_selector("a")
        if not link_el:
            return None

        url = await link_el.get_attribute("href")
        if not url:
            return None
        if not url.startswith("http"):
            url = f"https://www.remax.pt{url}"

        id_match = re.search(r"/imovel/([^/]+)", url)
        external_id = id_match.group(1) if id_match else str(hash(url))

        card_text = await listing.inner_text()
        lines = [line.strip() for line in card_text.split("\n") if line.strip()]

        price = 0.0
        title = "Remax Property"
        address = ""
        area = None
        bedrooms = None
        bathrooms = None
        property_type = "house"

        for line in lines:
            if "€" in line:
                price = self._parse_price(line)
            elif "," in line and any(
                loc in line.lower()
                for loc in ["braga", "porto", "lisboa", "viana", "vila real", "bragança"]
            ):
                address = line
            elif line.lower() in ["apartamento", "moradia", "vivenda", "quinta", "terreno"]:
                property_type = "apartment" if line.lower() == "apartamento" else "house"
                title = line
            elif "m²" in line:
                area_match = re.search(r"(\d+)\s*m[²2]", line)
                if area_match:
                    area = float(area_match.group(1))

        for line in lines:
            if line.isdigit() and int(line) <= 10:
                if bedrooms is None:
                    bedrooms = int(line)
                elif bathrooms is None:
                    bathrooms = int(line)

        if price == 0:
            return None

        location = TARGET_LOCATIONS.get(location_key, {})
        municipality = location.get("name", location_key.replace("-", " ").title())
        district = location.get("district", "")

        if address:
            parts = address.split(",")
            if len(parts) >= 1:
                municipality = parts[0].strip()

        room_match = re.search(r"[tT](\d+)", url)
        if room_match and bedrooms is None:
            bedrooms = int(room_match.group(1))

        if "apartamento" in url.lower():
            property_type = "apartment"
        elif "moradia" in url.lower():
            property_type = "house"

        img_el = await listing.query_selector("img")
        images: list[str] = []
        if img_el:
            img_src = await img_el.get_attribute("src")
            if img_src and not img_src.startswith("data:"):
                images.append(img_src)

        has_garage, has_garden, has_pool, has_terrace = self._extract_features(card_text + " " + url)

        if title != "Remax Property":
            display_title = title.strip()
        elif bedrooms:
            display_title = f"T{bedrooms} {property_type.title()}"
        else:
            display_title = property_type.title()

        return Property(
            external_id=f"remax_{external_id}",
            source=PropertySource.REMAX,
            url=url,
            title=display_title,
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
