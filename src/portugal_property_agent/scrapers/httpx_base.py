"""Base class for httpx + BeautifulSoup scrapers."""

import asyncio
import logging
import random
import re
from abc import ABC, abstractmethod

import httpx
from bs4 import BeautifulSoup, Tag

from portugal_property_agent.models import Property, SearchCriteria

logger = logging.getLogger(__name__)

# fmt: off
DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,"
        "image/avif,image/webp,*/*;q=0.8"
    ),
    "Accept-Language": "en-US,en;q=0.9,pt;q=0.8",
    "Accept-Encoding": "gzip, deflate, br",
    "DNT": "1",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
}
# fmt: on


class HttpxScraper(ABC):
    """Base class for scrapers using httpx + BeautifulSoup."""

    def __init__(self) -> None:
        self._client: httpx.AsyncClient | None = None

    @property
    @abstractmethod
    def source_name(self) -> str:
        """Return scraper source name."""
        pass

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                headers=DEFAULT_HEADERS,
                follow_redirects=True,
                timeout=30.0,
            )
        return self._client

    async def _close_client(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    async def _fetch(self, url: str, extra_headers: dict | None = None) -> BeautifulSoup | None:
        """Fetch URL and return parsed BeautifulSoup."""
        client = await self._get_client()
        headers = {**DEFAULT_HEADERS, **(extra_headers or {})}

        try:
            response = await client.get(url, headers=headers)
            response.raise_for_status()
            return BeautifulSoup(response.text, "html.parser")
        except httpx.HTTPStatusError as e:
            logger.warning(f"HTTP {e.response.status_code} for {url}")
            return None
        except httpx.RequestError as e:
            logger.warning(f"Request failed for {url}: {e}")
            return None

    async def _random_delay(self, min_sec: float = 1, max_sec: float = 3) -> None:
        """Random delay to avoid rate limiting."""
        await asyncio.sleep(random.uniform(min_sec, max_sec))

    @abstractmethod
    async def scrape(self, criteria: SearchCriteria) -> list[Property]:
        """Scrape properties matching criteria."""
        pass

    def _extract_features(self, text: str) -> tuple[bool, bool, bool, bool]:
        """Extract features from text. Returns (has_garage, has_garden, has_pool, has_terrace)."""
        text_lower = text.lower()

        has_garage = any(w in text_lower for w in [
            "garage", "garagem", "parking", "estacionamento", "box"
        ])
        has_garden = any(w in text_lower for w in [
            "garden", "jardim", "quintal", "yard"
        ])
        has_pool = any(w in text_lower for w in [
            "pool", "piscina", "swimming"
        ])
        has_terrace = any(w in text_lower for w in [
            "terrace", "terraço", "varanda", "balcony", "balcão"
        ])

        return has_garage, has_garden, has_pool, has_terrace

    def _parse_price(self, price_text: str) -> float:
        """Parse price from Portuguese format (e.g., '245.000 €')."""
        clean = re.sub(r"[€/mês\s]", "", price_text, flags=re.IGNORECASE)
        clean = clean.replace(".", "").replace(",", ".")

        match = re.search(r"(\d+(?:\.\d+)?)", clean)
        if match:
            try:
                return float(match.group(1))
            except ValueError:
                pass
        return 0.0

    def _parse_area(self, text: str) -> float | None:
        """Extract area in m² from text."""
        match = re.search(r"(\d+(?:[.,]\d+)?)\s*m[²2]", text)
        if match:
            return float(match.group(1).replace(",", "."))
        return None

    def _parse_bedrooms(self, text: str) -> int | None:
        """Extract bedroom count from text (T1, T2, etc.)."""
        match = re.search(r"[Tt](\d+)", text)
        if match:
            return int(match.group(1))
        return None

    def _get_text(self, element: Tag | None) -> str:
        """Safely get text from BeautifulSoup element."""
        if element is None:
            return ""
        return element.get_text(strip=True)

    def _get_attr(self, element: Tag | None, attr: str) -> str:
        """Safely get attribute from BeautifulSoup element."""
        if element is None:
            return ""
        val = element.get(attr)
        if isinstance(val, list):
            return val[0] if val else ""
        return val or ""
