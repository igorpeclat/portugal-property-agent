"""Scraper for OLX.pt."""

import logging
from typing import Any

from portugal_property_agent.config import TARGET_LOCATIONS
from portugal_property_agent.models import ListingType, Property, SearchCriteria
from portugal_property_agent.scrapers.base import BaseScraper

logger = logging.getLogger(__name__)


class OlxScraper(BaseScraper):
    """Scraper for OLX.pt."""

    @property
    def actor_id(self) -> str:
        """Return the Apify actor ID for this scraper."""
        return "ecomscrape/olx-product-search-scraper"

    @property
    def source_name(self) -> str:
        """Return the source name for this scraper."""
        return "olx"

    def _location_to_olx_url(self, location_key: str, criteria: SearchCriteria) -> str:
        """Convert location key to OLX search URL."""
        location = TARGET_LOCATIONS.get(location_key, {})
        name = location.get("name", location_key).lower().replace(" ", "-")

        base_url = "https://www.olx.pt/imoveis/"
        if criteria.listing_type == ListingType.RENT:
            base_url += f"apartamentos-casas-a-venda/apartamentos-arrenda/{name}/"
        elif criteria.listing_type == ListingType.BUY:
            base_url += f"apartamentos-casas-a-venda/{name}/"
        else:
            # Fallback to a generic search if listing type is not specified
            return f"https://www.olx.pt/imoveis/{name}/"

        params = []
        if criteria.max_price:
            params.append(f"search%5Bfilter_float_price%3Ato%5D={int(criteria.max_price)}")
        if criteria.min_bedrooms:
            # OLX uses t0, t1, t2, etc. for number of bedrooms
            params.append(f"search%5Bfilter_enum_tipologia%5D%5B0%5D=t{criteria.min_bedrooms}")

        if params:
            return f"{base_url}?{'&'.join(params)}"
        else:
            return base_url

    def build_input(self, criteria: SearchCriteria) -> dict[str, Any]:
        """Build input parameters for the Apify actor."""
        urls: list[str] = []
        for loc_key in criteria.locations:
            if criteria.listing_type in (ListingType.RENT, ListingType.BUY):
                urls.append(self._location_to_olx_url(loc_key, criteria))

        return {
            "urls": [{"url": url} for url in urls],
            "max_items_per_url": 100,
            "proxy": {"useApifyProxy": True},
        }

    def parse_result(self, item: dict[str, Any]) -> Property | None:
        """Parse a single result item into a Property model."""
        try:
            external_id = str(item.get("ID", ""))
            if not external_id:
                return None

            url = item.get("URL", "")
            if not url:
                return None

            title = item.get("Name/Title", "")
            if not title:
                title = item.get("title", "Unknown Property")

            price = 0.0
            price_obj = item.get("Price", {})
            if price_obj and "price" in price_obj:
                price_str = str(price_obj["price"]).replace("€", "").replace(".", "").replace(",", ".").strip()
                price = float(price_str)

            if price == 0:
                return None

            location_str = item.get("Location", "")
            address = location_str
            municipality = ""
            district = ""
            if "," in location_str:
                parts = location_str.split(",")
                municipality = parts[0].strip()
                if len(parts) > 1:
                    district = parts[1].strip()

            description = item.get("Description", "")

            images = item.get("Image", [])

            # Extract details from parameters
            bedrooms = None
            area_m2 = None
            property_type = "apartment"
            bathrooms = None
            energy_rating = None

            parameters = item.get("Parameters", [])
            for param in parameters:
                if param.get("key") == "tipologia":
                    bedrooms_str = param.get("value", "").lower()
                    if "t" in bedrooms_str:
                        try:
                            bedrooms = int(bedrooms_str.replace("t", ""))
                        except ValueError:
                            pass
                elif param.get("key") == "area-util":
                    area_str = param.get("value", "").replace("m²", "").strip()
                    try:
                        area_m2 = float(area_str)
                    except ValueError:
                        pass
                elif param.get("key") == "condicao":
                    if "moradia" in param.get("value", "").lower():
                        property_type = "house"
                elif param.get("key") == "casas-de-banho":
                    bathrooms_str = param.get("value", "").lower()
                    if "uma" in bathrooms_str:
                        bathrooms = 1
                    elif "duas" in bathrooms_str:
                        bathrooms = 2
                    elif "tres" in bathrooms_str:
                        bathrooms = 3
                    else:
                        try:
                            bathrooms = int(bathrooms_str)
                        except ValueError:
                            pass
                elif param.get("key") == "certificado-energetico":
                    energy_rating = param.get("value", "").upper()


            price_per_m2 = price / area_m2 if area_m2 and area_m2 > 0 else None

            listing_type = ListingType.BUY
            if "arrenda" in url:
                listing_type = ListingType.RENT

            has_garage, has_garden, has_pool, has_terrace = self._extract_features(item)


            return Property(
                external_id=external_id,
                source=self.source_name,
                url=url,
                title=title,
                address=address,
                municipality=municipality,
                district=district,
                latitude=None, # Not provided by this actor
                longitude=None, # Not provided by this actor
                listing_type=listing_type,
                property_type=property_type,
                price=price,
                price_per_m2=price_per_m2,
                area_m2=area_m2,
                bedrooms=bedrooms,
                bathrooms=bathrooms,
                floor=None, # Not provided by this actor
                has_garage=has_garage,
                has_garden=has_garden,
                has_pool=has_pool,
                has_terrace=has_terrace,
                energy_rating=energy_rating,
                description=description,
                features=[], # Not provided directly
                images=images,
            )

        except Exception as e:
            logger.warning(f"Failed to parse OLX item: {e}")
            return None
