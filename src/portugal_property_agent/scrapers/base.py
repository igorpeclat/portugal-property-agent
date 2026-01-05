"""Base scraper class for property data collection."""

import logging
from abc import ABC, abstractmethod
from typing import Any

from apify_client import ApifyClient

from portugal_property_agent.config import Settings, get_settings
from portugal_property_agent.models import ListingType, Property, SearchCriteria

logger = logging.getLogger(__name__)


class BaseScraper(ABC):
    """Abstract base class for property scrapers."""

    def __init__(self, settings: Settings | None = None) -> None:
        """Initialize scraper with settings."""
        self.settings = settings or get_settings()
        self._client: ApifyClient | None = None

    @property
    def client(self) -> ApifyClient:
        """Lazy-load Apify client."""
        if self._client is None:
            if not self.settings.apify_token:
                raise ValueError(
                    "APIFY_TOKEN not configured. Get your token from "
                    "https://console.apify.com/account/integrations"
                )
            self._client = ApifyClient(self.settings.apify_token)
        return self._client

    @property
    @abstractmethod
    def actor_id(self) -> str:
        """Return the Apify actor ID for this scraper."""
        ...

    @property
    @abstractmethod
    def source_name(self) -> str:
        """Return the source name for this scraper."""
        ...

    @abstractmethod
    def build_input(self, criteria: SearchCriteria) -> dict[str, Any]:
        """Build input parameters for the Apify actor."""
        ...

    @abstractmethod
    def parse_result(self, item: dict[str, Any]) -> Property | None:
        """Parse a single result item into a Property model."""
        ...

    async def scrape(self, criteria: SearchCriteria) -> list[Property]:
        """
        Run the scraper and return list of properties.

        Args:
            criteria: Search criteria for property queries

        Returns:
            List of Property objects
        """
        logger.info(f"Starting {self.source_name} scraper for {criteria.listing_type.value}")

        actor_input = self.build_input(criteria)
        logger.debug(f"Actor input: {actor_input}")

        try:
            # Run the actor synchronously (Apify handles the async internally)
            run = self.client.actor(self.actor_id).call(run_input=actor_input)

            if not run:
                logger.error(f"Actor run failed for {self.source_name}")
                return []

            # Get results from the dataset
            dataset_id = run.get("defaultDatasetId")
            if not dataset_id:
                logger.error("No dataset ID returned from actor run")
                return []

            items = list(self.client.dataset(dataset_id).iterate_items())
            logger.info(f"Retrieved {len(items)} items from {self.source_name}")

            # Parse items into Property models
            properties: list[Property] = []
            for item in items:
                try:
                    prop = self.parse_result(item)
                    if prop:
                        properties.append(prop)
                except Exception as e:
                    logger.warning(f"Failed to parse item: {e}")
                    continue

            logger.info(f"Parsed {len(properties)} valid properties from {self.source_name}")
            return properties

        except Exception as e:
            logger.error(f"Scraper error for {self.source_name}: {e}")
            raise

    def _extract_features(self, item: dict[str, Any]) -> tuple[bool, bool, bool, bool]:
        """
        Extract common features from item.

        Returns:
            Tuple of (has_garage, has_garden, has_pool, has_terrace)
        """
        features = item.get("features", []) or []
        description = (item.get("description", "") or "").lower()

        # Normalize features to lowercase for comparison
        features_lower = [f.lower() if isinstance(f, str) else "" for f in features]
        all_text = " ".join(features_lower) + " " + description

        has_garage = any(
            kw in all_text for kw in ["garage", "garagem", "parking", "estacionamento", "box"]
        )
        has_garden = any(kw in all_text for kw in ["garden", "jardim", "quintal", "yard"])
        has_pool = any(kw in all_text for kw in ["pool", "piscina", "swimming"])
        has_terrace = any(
            kw in all_text for kw in ["terrace", "terraço", "varanda", "balcony", "balcão"]
        )

        return has_garage, has_garden, has_pool, has_terrace
