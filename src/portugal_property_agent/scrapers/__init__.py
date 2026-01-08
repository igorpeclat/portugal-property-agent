"""Scrapers package - Apify and direct httpx scrapers."""

from portugal_property_agent.scrapers.base import BaseScraper
from portugal_property_agent.scrapers.idealista import IdealistaScraper
from portugal_property_agent.scrapers.imovirtual import ImovirtualScraper

from portugal_property_agent.scrapers.direct import DirectScraper, PLAYWRIGHT_AVAILABLE
from portugal_property_agent.scrapers.idealista_direct import IdealistaDirectScraper
from portugal_property_agent.scrapers.casa_sapo import CasaSapoScraper
from portugal_property_agent.scrapers.remax import RemaxScraper
from portugal_property_agent.scrapers.century21 import Century21Scraper
from portugal_property_agent.scrapers.olx_direct import OlxDirectScraper
from portugal_property_agent.scrapers.imovirtual_direct import ImovirtualDirectScraper

__all__ = [
    "BaseScraper",
    "IdealistaScraper",
    "ImovirtualScraper",
    "DirectScraper",
    "PLAYWRIGHT_AVAILABLE",
    "IdealistaDirectScraper",
    "CasaSapoScraper",
    "RemaxScraper",
    "Century21Scraper",
    "OlxDirectScraper",
    "ImovirtualDirectScraper",
]
