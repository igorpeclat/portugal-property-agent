"""Main agent orchestrator - coordinates scraping, scoring, storage, and notifications."""

import asyncio
import logging
from datetime import datetime, timedelta

from portugal_property_agent.config import TARGET_LOCATIONS, Settings, get_settings
from portugal_property_agent.models import (
    Alert,
    ListingType,
    OpportunityReport,
    Property,
    SearchCriteria,
)
from portugal_property_agent.notifications import EmailNotifier, TelegramNotifier
from portugal_property_agent.scrapers import (
    PLAYWRIGHT_AVAILABLE,
    CasaSapoScraper,
    Century21Scraper,
    IdealistaScraper,
    ImovirtualDirectScraper,
    OlxDirectScraper,
    RemaxScraper,
)
from portugal_property_agent.storage import Database
from portugal_property_agent.utils import LLMOpportunityScorer, OpportunityScorer
from portugal_property_agent.utils.filters import PropertyFilter

logger = logging.getLogger(__name__)


class PropertyAgent:
    """
    Main orchestrator for the Portugal Property Monitoring Agent.

    Coordinates:
    - Scraping from multiple sources (Idealista, Casa Sapo)
    - Scoring properties for opportunities
    - Storing in database with price tracking
    - Sending notifications via Telegram and Email

    Supports two scraping modes:
    - "apify": Uses Apify actors (requires APIFY_TOKEN, costs ~$0.30/1000 results)
    - "direct": Uses Playwright for free scraping (requires playwright install chromium)
    """

    def __init__(
        self,
        settings: Settings | None = None,
        scrape_mode: str = "auto",
    ) -> None:
        """
        Initialize the property agent.

        Args:
            settings: Application settings
            scrape_mode: "apify", "direct", or "auto" (uses apify if token set, else direct)
        """
        self.settings = settings or get_settings()

        # Determine scrape mode
        if scrape_mode == "auto":
            self.scrape_mode = "apify" if self.settings.apify_token else "direct"
        else:
            self.scrape_mode = scrape_mode

        logger.info(f"Using scrape mode: {self.scrape_mode}")

        # Initialize components
        self.db = Database(self.settings)
        # Initialize scorer based on configuration
        if self.settings.scoring_method == "llm":
            self.scorer = LLMOpportunityScorer(self.settings)
            logger.info("Using LLM-based opportunity scorer.")
        else:
            self.scorer = OpportunityScorer()
            logger.info("Using rule-based opportunity scorer.")
        self.property_filter = PropertyFilter()  # Filters out bad properties

        # Notifiers
        self.telegram = TelegramNotifier(self.settings)
        self.email = EmailNotifier(self.settings)

    async def startup(self) -> None:
        """Initialize agent components."""
        await self.db.connect()
        logger.info("Property Agent started")

    async def shutdown(self) -> None:
        """Cleanup agent components."""
        await self.db.close()
        logger.info("Property Agent stopped")

    async def run_scan(
        self,
        listing_type: ListingType | None = None,
        locations: list[str] | None = None,
        send_notifications: bool = True,
    ) -> OpportunityReport:
        """
        Run a full scan of property listings.

        Args:
            listing_type: Filter by rent/buy, or None for both
            locations: List of location keys to search, or None for all
            send_notifications: Whether to send alerts for new opportunities

        Returns:
            OpportunityReport with scan results
        """
        logger.info("Starting property scan...")

        # Build search criteria
        if locations is None:
            locations = list(TARGET_LOCATIONS.keys())

        report = OpportunityReport()
        report.locations_searched = locations
        all_properties: list[Property] = []
        all_providers: set[str] = set()

        # Scan for rentals
        if listing_type is None or listing_type == ListingType.RENT:
            criteria = SearchCriteria(
                locations=locations,
                listing_type=ListingType.RENT,
                min_bedrooms=self.settings.min_bedrooms,
                max_bedrooms=self.settings.max_bedrooms,
                min_price=self.settings.min_price,
                max_price=self.settings.max_price_rent,
                min_area_m2=self.settings.min_area_m2,
            )
            properties, providers = await self._scrape_all_sources(criteria)
            all_properties.extend(properties)
            all_providers.update(providers)
            report.by_listing_type["rent"] = len(properties)

        # Scan for purchases
        if listing_type is None or listing_type == ListingType.BUY:
            criteria = SearchCriteria(
                locations=locations,
                listing_type=ListingType.BUY,
                min_bedrooms=3,
                max_bedrooms=3,
                min_price=self.settings.min_price,
                max_price=self.settings.max_price_buy,
                min_area_m2=self.settings.min_area_m2,
            )
            properties, providers = await self._scrape_all_sources(criteria)
            all_properties.extend(properties)
            all_providers.update(providers)
            report.by_listing_type["buy"] = len(properties)

        report.total_properties_scanned = len(all_properties)
        report.providers_used = sorted(all_providers)
        
        logger.info(f"Scraped {len(all_properties)} total properties")

        # Process each property
        for prop in all_properties:
            # Score the property
            score, justification = await self.scorer.score(prop)
            prop.opportunity_score = score
            prop.justification = justification

            # Save to database
            property_id, is_new, price_change = await self.db.upsert_property(prop)
            prop.id = property_id

            # Track by location
            report.by_location[prop.municipality] = (
                report.by_location.get(prop.municipality, 0) + 1
            )

            # Categorize for report
            if is_new:
                report.new_listings.append(prop)

                # Create alert for good new listings
                if prop.opportunity_score >= 50 and send_notifications:
                    alert = Alert(
                        property_id=property_id,
                        alert_type="new_listing",
                        message=f"New listing in {prop.municipality}: €{prop.price:,.0f}",
                    )
                    await self.db.create_alert(alert)

            elif price_change and price_change < -5:
                report.price_drops.append(prop)

                # Create alert for price drops
                if send_notifications:
                    alert = Alert(
                        property_id=property_id,
                        alert_type="price_drop",
                        message=f"Price drop in {prop.municipality}: {price_change:.1f}%",
                    )
                    await self.db.create_alert(alert)

            # Track top opportunities
            if prop.opportunity_score >= 50:
                report.top_opportunities.append(prop)

        # Sort opportunities by score
        report.top_opportunities.sort(key=lambda p: p.opportunity_score, reverse=True)
        report.top_opportunities = report.top_opportunities[:20]  # Keep top 20

        logger.info(
            f"Scan complete: {len(report.new_listings)} new, "
            f"{len(report.price_drops)} drops, "
            f"{len(report.top_opportunities)} opportunities"
        )

        # Send notifications
        if send_notifications:
            await self._send_notifications(report)

        return report

    async def _scrape_all_sources(self, criteria: SearchCriteria) -> tuple[list[Property], list[str]]:
        """Scrape properties from all configured sources and apply filters."""
        all_properties: list[Property] = []

        if self.scrape_mode == "apify":
            all_properties.extend(await self._scrape_apify(criteria))
        else:
            all_properties.extend(await self._scrape_direct(criteria))

        providers_used = sorted(set(
            prop.source.value.replace("_", " ").title() 
            for prop in all_properties
        ))

        filtered_properties = self.property_filter.filter_properties(
            all_properties, log_rejections=True
        )

        logger.info(
            f"After filtering: {len(all_properties)} -> {len(filtered_properties)} properties "
            f"({len(all_properties) - len(filtered_properties)} rejected)"
        )

        return filtered_properties, providers_used

    async def _scrape_apify(self, criteria: SearchCriteria) -> list[Property]:
        """Scrape using Apify actors (paid)."""
        properties: list[Property] = []

        # Scrape Idealista via Apify
        try:
            scraper = IdealistaScraper(self.settings)
            results = await scraper.scrape(criteria)
            properties.extend(results)
            logger.info(f"Idealista (Apify): {len(results)} properties")
        except Exception:
            logger.exception("Idealista Apify scrape failed")

        # Scrape OLX via Apify
        try:
            from portugal_property_agent.scrapers.olx import OlxScraper
            scraper = OlxScraper(self.settings)
            results = await scraper.scrape(criteria)
            properties.extend(results)
            logger.info(f"OLX (Apify): {len(results)} properties")
        except Exception:
            logger.exception("OLX Apify scrape failed")

        return properties

    async def _scrape_direct(self, criteria: SearchCriteria) -> list[Property]:
        """Scrape using direct Playwright scrapers (free)."""
        if not PLAYWRIGHT_AVAILABLE:
            logger.error(
                "Playwright not installed. "
                "Run: pip install playwright && playwright install chromium"
            )
            return []

        properties: list[Property] = []

        # Scrape Casa Sapo
        try:
            scraper = CasaSapoScraper()
            results = await scraper.scrape(criteria)
            properties.extend(results)
            logger.info(f"Casa Sapo: {len(results)} properties")
        except Exception:
            logger.exception("Casa Sapo scrape failed")

        # Scrape Remax
        try:
            scraper = RemaxScraper()
            results = await scraper.scrape(criteria)
            properties.extend(results)
            logger.info(f"Remax: {len(results)} properties")
        except Exception:
            logger.exception("Remax scrape failed")

        # Scrape Century21
        try:
            scraper = Century21Scraper()
            results = await scraper.scrape(criteria)
            properties.extend(results)
            logger.info(f"Century21: {len(results)} properties")
        except Exception:
            logger.exception("Century21 scrape failed")

        # Scrape OLX
        try:
            scraper = OlxDirectScraper()
            results = await scraper.scrape(criteria)
            properties.extend(results)
            logger.info(f"OLX: {len(results)} properties")
        except Exception:
            logger.exception("OLX scrape failed")

        # Scrape Imovirtual
        try:
            scraper = ImovirtualDirectScraper()
            results = await scraper.scrape(criteria)
            properties.extend(results)
            logger.info(f"Imovirtual: {len(results)} properties")
        except Exception:
            logger.exception("Imovirtual scrape failed")

        return properties

    async def _send_notifications(self, report: OpportunityReport) -> None:
        """Send notifications for report."""
        # Send Telegram alerts for hot deals
        hot_deals = [p for p in report.top_opportunities if p.opportunity_score >= 70]
        for prop in hot_deals[:5]:  # Limit to top 5 hot deals
            try:
                await self.telegram.send_property_alert(prop, "hot_deal")
            except Exception:
                logger.exception("Failed to send Telegram alert")

        # Send Telegram alerts for price drops
        for prop in report.price_drops[:3]:  # Limit to top 3 drops
            try:
                await self.telegram.send_property_alert(prop, "price_drop")
            except Exception:
                logger.exception("Failed to send Telegram price drop alert")

        # Send email report with current scan results (not full database)
        try:
            await self.email.send_daily_report(report)
        except Exception:
            logger.exception("Failed to send email report")

    async def send_daily_report(self) -> None:
        """Generate and send daily summary report."""
        logger.info("Generating daily report...")

        # Get recent data
        since = datetime.utcnow() - timedelta(days=1)
        new_listings = await self.db.get_new_listings_since(since)
        price_drops = await self.db.get_recent_price_drops()
        top_opportunities = await self.db.get_top_opportunities()
        stats = await self.db.get_statistics()

        report = OpportunityReport(
            total_properties_scanned=stats.get("total_properties", 0),
            new_listings=new_listings,
            price_drops=price_drops,
            top_opportunities=top_opportunities,
            by_location=stats.get("by_municipality", {}),
        )

        # Send via both channels
        try:
            await self.telegram.send_daily_report(report)
        except Exception:
            logger.exception("Failed to send Telegram report")

        try:
            await self.email.send_daily_report(report)
        except Exception:
            logger.exception("Failed to send email report")

        logger.info("Daily report sent")

    async def get_statistics(self) -> dict:
        """Get current database statistics."""
        return await self.db.get_statistics()


async def main() -> None:
    """Run a single scan."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    # Use direct mode for free testing
    agent = PropertyAgent(scrape_mode="direct")
    await agent.startup()

    try:
        report = await agent.run_scan()
        print("\n📊 Scan Complete!")
        print(f"   Total scanned: {report.total_properties_scanned}")
        print(f"   New listings: {len(report.new_listings)}")
        print(f"   Price drops: {len(report.price_drops)}")
        print(f"   Top opportunities: {len(report.top_opportunities)}")
    finally:
        await agent.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
