"""Telegram notification service."""

import html
import logging
from typing import Optional

from telegram import Bot
from telegram.constants import ParseMode

from portugal_property_agent.config import Settings, get_settings
from portugal_property_agent.models import OpportunityReport, Property
from portugal_property_agent.utils.scoring import OpportunityScorer

logger = logging.getLogger(__name__)


def _esc(text: str | None) -> str:
    """Escape HTML special characters in user-provided text."""
    if text is None:
        return ""
    return html.escape(str(text))


class TelegramNotifier:
    """Send property alerts via Telegram."""

    def __init__(self, settings: Settings | None = None) -> None:
        """Initialize Telegram notifier."""
        self.settings = settings or get_settings()
        self._bot: Bot | None = None
        self.scorer = OpportunityScorer()

    @property
    def bot(self) -> Bot:
        """Lazy-load Telegram bot."""
        if self._bot is None:
            if not self.settings.telegram_bot_token:
                raise ValueError(
                    "TELEGRAM_BOT_TOKEN not configured. "
                    "Create a bot via @BotFather on Telegram."
                )
            self._bot = Bot(token=self.settings.telegram_bot_token)
        return self._bot

    @property
    def chat_id(self) -> str:
        """Get chat ID for notifications."""
        if not self.settings.telegram_chat_id:
            raise ValueError(
                "TELEGRAM_CHAT_ID not configured. "
                "Get your chat ID by messaging @userinfobot on Telegram."
            )
        return self.settings.telegram_chat_id

    async def send_property_alert(self, prop: Property, alert_type: str = "new") -> bool:
        """Send alert for a single property."""
        try:
            message = self._format_property_message(prop, alert_type)
            await self.bot.send_message(
                chat_id=self.chat_id,
                text=message,
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=False,
            )
            logger.info(f"Sent Telegram alert for property {prop.external_id}")
            return True
        except Exception:
            logger.exception("Failed to send Telegram alert")
            return False

    async def send_daily_report(self, report: OpportunityReport) -> bool:
        """Send daily summary report."""
        try:
            message = self._format_report_message(report)
            await self.bot.send_message(
                chat_id=self.chat_id,
                text=message,
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True,
            )
            logger.info("Sent Telegram daily report")
            return True
        except Exception:
            logger.exception("Failed to send Telegram report")
            return False

    def _format_property_message(self, prop: Property, alert_type: str) -> str:
        """Format property into Telegram message."""
        category = self.scorer.categorize(prop.opportunity_score)

        if alert_type == "price_drop":
            header = "📉 <b>PRICE DROP!</b>"
            price_info = f"was €{prop.last_price:,.0f}" if prop.last_price else ""
            if prop.price_change_pct:
                price_info += f" ({prop.price_change_pct:+.1f}%)"
        elif alert_type == "hot_deal":
            header = "🔥 <b>HOT DEAL FOUND!</b>"
            price_info = ""
        else:
            header = "🏠 <b>New Listing</b>"
            price_info = ""

        lines = [
            header,
            "",
            f"<b>{_esc(prop.title)}</b>",
            f"📍 {_esc(prop.municipality)}, {_esc(prop.district)}",
            "",
            f"💰 <b>€{prop.price:,.0f}</b>{'/' + 'month' if prop.listing_type.value == 'rent' else ''} {price_info}",
        ]

        if prop.area_m2:
            lines.append(f"📐 {prop.area_m2:.0f} m²")
            if prop.price_per_m2:
                lines.append(f"    (€{prop.price_per_m2:,.0f}/m²)")

        if prop.bedrooms:
            beds = f"🛏️ {prop.bedrooms} bedrooms"
            if prop.bathrooms:
                beds += f" | 🚿 {prop.bathrooms} bathrooms"
            lines.append(beds)

        features = []
        if prop.has_garden:
            features.append("🌳 Garden")
        if prop.has_garage:
            features.append("🚗 Garage")
        if prop.has_terrace:
            features.append("☀️ Terrace")
        if prop.has_pool:
            features.append("🏊 Pool")

        if features:
            lines.append("")
            lines.append(" | ".join(features))

        lines.extend([
            "",
            f"📊 Score: {prop.opportunity_score:.0f}/100 - {_esc(category)}",
            "",
            f"🔗 <a href=\"{_esc(prop.url)}\">View on {_esc(prop.source.value.title())}</a>",
        ])

        return "\n".join(lines)

    def _format_report_message(self, report: OpportunityReport) -> str:
        """Format daily report into Telegram message."""
        lines = [
            "📊 <b>Daily Property Report</b>",
            f"🗓️ {report.generated_at.strftime('%Y-%m-%d %H:%M')}",
            "",
            f"🔍 Properties scanned: <b>{report.total_properties_scanned}</b>",
            f"🆕 New listings: <b>{len(report.new_listings)}</b>",
            f"📉 Price drops: <b>{len(report.price_drops)}</b>",
            f"⭐ Top opportunities: <b>{len(report.top_opportunities)}</b>",
            "",
        ]

        # By location breakdown
        if report.by_location:
            lines.append("📍 <b>By Location:</b>")
            for loc, count in sorted(report.by_location.items(), key=lambda x: -x[1])[:5]:
                lines.append(f"  • {loc}: {count}")
            lines.append("")

        # Top 3 opportunities
        if report.top_opportunities:
            lines.append("🏆 <b>Top Opportunities:</b>")
            for i, prop in enumerate(report.top_opportunities[:3], 1):
                category = self.scorer.categorize(prop.opportunity_score)
                price_str = f"€{prop.price:,.0f}"
                if prop.listing_type.value == "rent":
                    price_str += "/mo"
                lines.append(
                    f"{i}. {prop.municipality} - {price_str}"
                )
                lines.append(
                    f"   {prop.bedrooms or '?'} beds, {prop.area_m2 or '?'} m² - {category}"
                )
                lines.append(f"   🔗 <a href=\"{prop.url}\">View</a>")
            lines.append("")

        lines.append("Run <code>property-agent scan</code> for full details.")

        return "\n".join(lines)
