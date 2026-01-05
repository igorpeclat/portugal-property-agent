"""Scrapers package - Apify and direct Playwright scrapers."""

from portugal_property_agent.scrapers.base import BaseScraper
from portugal_property_agent.scrapers.idealista import IdealistaScraper
from portugal_property_agent.scrapers.imovirtual import ImovirtualScraper

# Direct scrapers (free, no API needed)
from portugal_property_agent.scrapers.direct import DirectScraper, PLAYWRIGHT_AVAILABLE
from portugal_property_agent.scrapers.idealista_direct import IdealistaDirectScraper
from portugal_property_agent.scrapers.casa_sapo import CasaSapoScraper

__all__ = [
    # Apify scrapers
    "BaseScraper",
    "IdealistaScraper",
    "ImovirtualScraper",
    # Direct scrapers (free)
    "DirectScraper",
    "PLAYWRIGHT_AVAILABLE",
    "IdealistaDirectScraper",
    "CasaSapoScraper",
]
