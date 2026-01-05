"""Free direct scraper using Playwright - no Apify required."""

import asyncio
import logging
import random
import re
from abc import ABC, abstractmethod
from typing import Any

from portugal_property_agent.models import ListingType, Property, SearchCriteria

logger = logging.getLogger(__name__)

# Check if playwright is available
try:
    from playwright.async_api import async_playwright, Page, Browser
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False
    logger.warning("Playwright not installed. Run: pip install playwright && playwright install chromium")


class DirectScraper(ABC):
    """Base class for direct Playwright scrapers (no Apify needed)."""

    def __init__(self) -> None:
        """Initialize the direct scraper."""
        self._browser: "Browser | None" = None
        self._playwright: Any = None

    @property
    @abstractmethod
    def source_name(self) -> str:
        """Return the source name for this scraper."""
        ...

    @abstractmethod
    async def _scrape_page(self, page: "Page", criteria: SearchCriteria) -> list[Property]:
        """Scrape properties from a single page."""
        ...

    async def _init_browser(self) -> "Browser":
        """Initialize Playwright browser."""
        if not PLAYWRIGHT_AVAILABLE:
            raise RuntimeError(
                "Playwright not installed. Run: pip install playwright && playwright install chromium"
            )

        if self._browser is None:
            self._playwright = await async_playwright().start()
            self._browser = await self._playwright.chromium.launch(
                headless=True,
                args=[
                    "--no-sandbox",
                    "--disable-setuid-sandbox",
                    "--disable-dev-shm-usage",
                    "--disable-accelerated-2d-canvas",
                    "--disable-gpu",
                ]
            )
        return self._browser

    async def _close_browser(self) -> None:
        """Close the browser."""
        if self._browser:
            await self._browser.close()
            self._browser = None
        if self._playwright:
            await self._playwright.stop()
            self._playwright = None

    async def scrape(self, criteria: SearchCriteria) -> list[Property]:
        """
        Scrape properties using Playwright.

        Args:
            criteria: Search criteria for property queries

        Returns:
            List of Property objects
        """
        logger.info(f"Starting {self.source_name} direct scraper for {criteria.listing_type.value}")

        try:
            browser = await self._init_browser()
            page = await browser.new_page()

            # Set realistic user agent
            await page.set_extra_http_headers({
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Accept-Language": "pt-PT,pt;q=0.9,en;q=0.8",
            })

            properties = await self._scrape_page(page, criteria)
            await page.close()

            logger.info(f"Direct scraper found {len(properties)} properties from {self.source_name}")
            return properties

        except Exception as e:
            logger.error(f"Direct scraper error for {self.source_name}: {e}")
            raise
        finally:
            await self._close_browser()

    def _extract_features(self, text: str) -> tuple[bool, bool, bool, bool]:
        """
        Extract common features from text.

        Returns:
            Tuple of (has_garage, has_garden, has_pool, has_terrace)
        """
        text_lower = text.lower()

        has_garage = any(
            kw in text_lower for kw in ["garage", "garagem", "parking", "estacionamento", "box"]
        )
        has_garden = any(kw in text_lower for kw in ["garden", "jardim", "quintal", "yard"])
        has_pool = any(kw in text_lower for kw in ["pool", "piscina", "swimming"])
        has_terrace = any(
            kw in text_lower for kw in ["terrace", "terraço", "varanda", "balcony", "balcão"]
        )

        return has_garage, has_garden, has_pool, has_terrace

    async def _random_delay(self, min_sec: float = 1.0, max_sec: float = 3.0) -> None:
        """Add random delay to avoid rate limiting."""
        await asyncio.sleep(random.uniform(min_sec, max_sec))
