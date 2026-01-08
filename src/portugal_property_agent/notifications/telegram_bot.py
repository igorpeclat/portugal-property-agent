"""Interactive Telegram bot with menus and natural language queries."""

import asyncio
import html
import logging
import re

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ContextTypes,
    filters,
)
from telegram.constants import ParseMode

from portugal_property_agent.config import Settings, get_settings, TARGET_LOCATIONS
from portugal_property_agent.models import ListingType, Property
from portugal_property_agent.storage.mongodb import MongoDatabase, SubscriptionPlan

logger = logging.getLogger(__name__)


def _esc(text: str | None) -> str:
    if text is None:
        return ""
    return html.escape(str(text))


class TelegramBotService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.db: MongoDatabase | None = None
        self._app: Application | None = None

    async def start(self) -> None:
        if not self.settings.telegram_bot_token:
            raise ValueError("TELEGRAM_BOT_TOKEN not configured")

        self.db = MongoDatabase(self.settings)
        await self.db.connect()

        self._app = (
            Application.builder()
            .token(self.settings.telegram_bot_token)
            .build()
        )

        self._app.add_handler(CommandHandler("start", self._cmd_start))
        self._app.add_handler(CommandHandler("menu", self._cmd_menu))
        self._app.add_handler(CommandHandler("help", self._cmd_help))
        self._app.add_handler(CommandHandler("top", self._cmd_top))
        self._app.add_handler(CommandHandler("stats", self._cmd_stats))
        self._app.add_handler(CommandHandler("search", self._cmd_search))
        self._app.add_handler(CommandHandler("account", self._cmd_account))
        self._app.add_handler(CommandHandler("locations", self._cmd_locations))
        self._app.add_handler(CommandHandler("addlocation", self._cmd_add_location))
        self._app.add_handler(CommandHandler("removelocation", self._cmd_remove_location))
        self._app.add_handler(CommandHandler("filters", self._cmd_filters))
        self._app.add_handler(CommandHandler("subscribe", self._cmd_subscribe))
        self._app.add_handler(CallbackQueryHandler(self._handle_callback))
        self._app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self._handle_message))

        await self._app.initialize()
        await self._app.start()
        await self._app.updater.start_polling()

        logger.info("Telegram bot started")

    async def stop(self) -> None:
        if self._app:
            await self._app.updater.stop()
            await self._app.stop()
            await self._app.shutdown()
        if self.db:
            await self.db.close()
        logger.info("Telegram bot stopped")

    async def run_forever(self) -> None:
        await self.start()
        try:
            while True:
                await asyncio.sleep(1)
        except asyncio.CancelledError:
            pass
        finally:
            await self.stop()

    async def _get_or_register_tenant(self, update: Update) -> dict:
        user = update.effective_user
        tenant = await self.db.get_or_create_tenant(
            telegram_id=user.id,
            name=user.full_name,
        )
        return tenant

    async def _cmd_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        tenant = await self._get_or_register_tenant(update)
        plan = tenant.get("subscription", {}).get("plan", "free")

        welcome = (
            "🏠 <b>Portugal Property Agent</b>\n\n"
            "I help you find properties in Portugal!\n\n"
            f"Your plan: <b>{plan.upper()}</b>\n\n"
            "Use /menu for options or ask in natural language:\n"
            "• <i>\"Show T3 apartments under €800\"</i>\n"
            "• <i>\"What's available in Torres Vedras?\"</i>\n\n"
            "Type /help for all commands."
        )
        await update.message.reply_text(welcome, parse_mode=ParseMode.HTML)
        await self._send_main_menu(update)

    async def _cmd_menu(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._get_or_register_tenant(update)
        await self._send_main_menu(update)

    async def _cmd_help(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._get_or_register_tenant(update)
        help_text = (
            "📚 <b>Commands</b>\n\n"
            "<b>Search</b>\n"
            "/menu - Main menu\n"
            "/top - Top 5 opportunities\n"
            "/search &lt;query&gt; - Search properties\n"
            "/stats - Database statistics\n\n"
            "<b>Account</b>\n"
            "/account - View your account & plan\n"
            "/subscribe - Upgrade your plan\n\n"
            "<b>Preferences</b>\n"
            "/locations - View watched locations\n"
            "/addlocation &lt;name&gt; - Add location\n"
            "/removelocation &lt;name&gt; - Remove location\n"
            "/filters - View/set filters (Pro+)\n\n"
            "📝 <b>Natural Language</b>\n"
            "Just type what you're looking for:\n"
            "• <i>T2 in Braga under €700</i>\n"
            "• <i>houses for sale in Mafra</i>\n"
        )
        await update.message.reply_text(help_text, parse_mode=ParseMode.HTML)

    async def _cmd_account(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        tenant = await self._get_or_register_tenant(update)
        plan = tenant.get("subscription", {}).get("plan", "free")
        locations = tenant.get("preferences", {}).get("locations", [])
        stats = tenant.get("stats", {})

        limits = self.db.get_plan_limits(plan)
        max_locs = limits["max_locations"]
        locs_display = f"{len(locations)}/{max_locs}" if max_locs > 0 else f"{len(locations)}/∞"

        text = (
            f"👤 <b>Your Account</b>\n\n"
            f"Plan: <b>{plan.upper()}</b>\n"
            f"Locations: {locs_display}\n"
            f"Scans today: {stats.get('scans_today', 0)}/{limits.get('scans_per_day', 0) if limits.get('scans_per_day', 0) > 0 else '∞'}\n"
            f"Queries today: {stats.get('queries_today', 0)}/{limits.get('natural_language_queries', 0) if limits.get('natural_language_queries', 0) > 0 else '∞'}\n\n"
        )

        if plan == SubscriptionPlan.FREE.value:
            text += (
                "🔓 <b>Upgrade to unlock:</b>\n"
                "• More locations (up to 5 with Pro)\n"
                "• Custom filters (bedrooms, price)\n"
                "• Instant alerts\n"
                "• Price drop notifications\n\n"
                "Use /subscribe to upgrade!"
            )

        await update.message.reply_text(text, parse_mode=ParseMode.HTML)

    async def _cmd_locations(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        tenant = await self._get_or_register_tenant(update)
        locations = tenant.get("preferences", {}).get("locations", [])
        plan = tenant.get("subscription", {}).get("plan", "free")
        limits = self.db.get_plan_limits(plan)
        max_locs = limits["max_locations"]

        if not locations:
            text = (
                "📍 <b>Your Watched Locations</b>\n\n"
                "No locations set yet.\n\n"
                "Add one with:\n"
                "<code>/addlocation torres-vedras</code>\n\n"
                "Available locations:\n"
            )
            sample_locs = list(TARGET_LOCATIONS.keys())[:6]
            for loc in sample_locs:
                name = TARGET_LOCATIONS[loc].get("name", loc)
                text += f"• {_esc(loc)} ({_esc(name)})\n"
        else:
            locs_display = f"{len(locations)}/{max_locs}" if max_locs > 0 else f"{len(locations)}/∞"
            text = f"📍 <b>Your Watched Locations</b> ({locs_display})\n\n"
            for loc in locations:
                loc_info = TARGET_LOCATIONS.get(loc, {})
                name = loc_info.get("name", loc)
                text += f"• {_esc(name)}\n"
            text += f"\nRemove with: <code>/removelocation {_esc(locations[0])}</code>"

        await update.message.reply_text(text, parse_mode=ParseMode.HTML)

    async def _cmd_add_location(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        tenant = await self._get_or_register_tenant(update)

        if not context.args:
            await update.message.reply_text(
                "Usage: <code>/addlocation location-name</code>\n\n"
                "Example: <code>/addlocation torres-vedras</code>",
                parse_mode=ParseMode.HTML,
            )
            return

        location = context.args[0].lower().strip()

        if location not in TARGET_LOCATIONS:
            similar = [k for k in TARGET_LOCATIONS.keys() if location in k or k in location][:3]
            text = f"❌ Location '{_esc(location)}' not found.\n\n"
            if similar:
                text += "Did you mean:\n"
                for s in similar:
                    text += f"• <code>{_esc(s)}</code>\n"
            await update.message.reply_text(text, parse_mode=ParseMode.HTML)
            return

        success, reason = await self.db.add_location(update.effective_user.id, location)
        if success:
            name = TARGET_LOCATIONS[location].get("name", location)
            await update.message.reply_text(
                f"✅ Added <b>{_esc(name)}</b> to your watched locations!",
                parse_mode=ParseMode.HTML,
            )
        else:
            await update.message.reply_text(f"❌ {_esc(reason)}", parse_mode=ParseMode.HTML)

    async def _cmd_remove_location(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._get_or_register_tenant(update)

        if not context.args:
            await update.message.reply_text(
                "Usage: <code>/removelocation location-name</code>",
                parse_mode=ParseMode.HTML,
            )
            return

        location = context.args[0].lower().strip()
        success = await self.db.remove_location(update.effective_user.id, location)
        if success:
            name = TARGET_LOCATIONS.get(location, {}).get("name", location)
            await update.message.reply_text(
                f"✅ Removed <b>{_esc(name)}</b> from your watched locations.",
                parse_mode=ParseMode.HTML,
            )
        else:
            await update.message.reply_text("❌ Location not in your list.", parse_mode=ParseMode.HTML)

    async def _cmd_filters(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        tenant = await self._get_or_register_tenant(update)

        if not self.db.can_use_feature(tenant, "custom_filters"):
            await update.message.reply_text(
                "🔒 <b>Custom Filters</b>\n\n"
                "This feature requires Pro or Premium plan.\n\n"
                "Use /subscribe to upgrade!",
                parse_mode=ParseMode.HTML,
            )
            return

        filters = tenant.get("preferences", {}).get("filters", {})
        text = (
            "⚙️ <b>Your Filters</b>\n\n"
            f"Min bedrooms: {filters.get('min_bedrooms') or 'Not set'}\n"
            f"Max bedrooms: {filters.get('max_bedrooms') or 'Not set'}\n"
            f"Max rent: €{filters.get('max_price_rent') or 'Not set'}/mo\n"
            f"Max buy: €{filters.get('max_price_buy') or 'Not set'}\n"
            f"Min area: {filters.get('min_area_m2') or 'Not set'}m²\n\n"
            "To set filters, use the menu or contact support."
        )
        await update.message.reply_text(text, parse_mode=ParseMode.HTML)

    async def _cmd_subscribe(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        tenant = await self._get_or_register_tenant(update)
        current_plan = tenant.get("subscription", {}).get("plan", "free")

        text = (
            "💎 <b>Subscription Plans</b>\n\n"
            f"Your current plan: <b>{current_plan.upper()}</b>\n\n"
            "<b>FREE</b> - €0/month\n"
            "• 1 watched location\n"
            "• Daily summary only\n"
            "• 3 queries/day\n\n"
            "<b>PRO</b> - €5/month\n"
            "• 5 watched locations\n"
            "• Custom filters\n"
            "• Instant alerts\n"
            "• Price drop alerts\n"
            "• 50 queries/day\n\n"
            "<b>PREMIUM</b> - €10/month\n"
            "• Unlimited locations\n"
            "• All Pro features\n"
            "• Unlimited queries\n"
            "• Priority support\n\n"
            "🔗 <i>Payment integration coming soon!</i>"
        )
        await update.message.reply_text(text, parse_mode=ParseMode.HTML)

    async def _cmd_top(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        tenant = await self._get_or_register_tenant(update)

        if not await self.db.increment_usage(update.effective_user.id, "natural_language_queries"):
            await update.message.reply_text(
                "❌ Daily query limit reached. Upgrade to Pro for more!",
                parse_mode=ParseMode.HTML,
            )
            return

        props = await self.db.get_top_opportunities(limit=5)
        if not props:
            await update.message.reply_text("No opportunities found yet. Run a scan first!")
            return
        await self._send_property_list(update, props, "🏆 Top Opportunities")

    async def _cmd_stats(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._get_or_register_tenant(update)
        stats = await self.db.get_statistics()
        text = (
            "📊 <b>Database Statistics</b>\n\n"
            f"Total properties: <b>{stats.get('total_properties', 0)}</b>\n"
            f"• Rentals: {stats.get('rent_listings', 0)}\n"
            f"• For Sale: {stats.get('buy_listings', 0)}\n"
            f"• Total tenants: {stats.get('total_tenants', 0)}\n\n"
        )
        if stats.get('avg_rent_price'):
            text += f"Avg Rent: €{stats['avg_rent_price']:,.0f}/mo\n"
        if stats.get('avg_buy_price'):
            text += f"Avg Buy: €{stats['avg_buy_price']:,.0f}\n"

        if stats.get('by_municipality'):
            text += "\n<b>By Location:</b>\n"
            for loc, count in list(stats['by_municipality'].items())[:5]:
                text += f"• {_esc(loc)}: {count}\n"

        await update.message.reply_text(text, parse_mode=ParseMode.HTML)

    async def _cmd_search(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._get_or_register_tenant(update)
        if not context.args:
            await update.message.reply_text(
                "Usage: /search <query>\n"
                "Example: /search T3 Braga under 800"
            )
            return
        query = " ".join(context.args)
        await self._process_natural_query(update, query)

    async def _send_main_menu(self, update: Update) -> None:
        keyboard = [
            [
                InlineKeyboardButton("🏆 Top Opportunities", callback_data="report:top"),
                InlineKeyboardButton("📉 Price Drops", callback_data="report:drops"),
            ],
            [
                InlineKeyboardButton("🏘️ Rentals", callback_data="filter:rent"),
                InlineKeyboardButton("🏡 For Sale", callback_data="filter:buy"),
            ],
            [
                InlineKeyboardButton("📍 By Location", callback_data="menu:locations"),
                InlineKeyboardButton("🛏️ By Bedrooms", callback_data="menu:bedrooms"),
            ],
            [
                InlineKeyboardButton("💰 By Price", callback_data="menu:price"),
                InlineKeyboardButton("📊 Stats", callback_data="report:stats"),
            ],
            [
                InlineKeyboardButton("👤 Account", callback_data="menu:account"),
                InlineKeyboardButton("💎 Subscribe", callback_data="menu:subscribe"),
            ],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        msg = update.message or update.callback_query.message
        await msg.reply_text(
            "🏠 <b>What would you like to see?</b>",
            reply_markup=reply_markup,
            parse_mode=ParseMode.HTML,
        )

    async def _handle_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        query = update.callback_query
        await query.answer()

        data = query.data
        if not data or not self.db:
            return

        if data.startswith("report:"):
            await self._handle_report_callback(update, data.split(":")[1])
        elif data.startswith("filter:"):
            await self._handle_filter_callback(update, data.split(":")[1])
        elif data.startswith("menu:"):
            await self._handle_menu_callback(update, data.split(":")[1])
        elif data.startswith("loc:"):
            await self._handle_location_callback(update, data.split(":")[1])
        elif data.startswith("beds:"):
            await self._handle_bedrooms_callback(update, data.split(":")[1])
        elif data.startswith("price:"):
            await self._handle_price_callback(update, data.split(":")[1])
        elif data == "back:main":
            await self._send_main_menu(update)

    async def _handle_report_callback(self, update: Update, report_type: str) -> None:
        query = update.callback_query

        if report_type == "top":
            props = await self.db.get_top_opportunities(limit=5)
            await self._send_property_list_callback(query, props, "🏆 Top Opportunities")

        elif report_type == "drops":
            props = await self.db.get_recent_price_drops()
            await self._send_property_list_callback(query, props[:5], "📉 Recent Price Drops")

        elif report_type == "stats":
            stats = await self.db.get_statistics()
            text = (
                "📊 <b>Statistics</b>\n\n"
                f"Total: <b>{stats.get('total_properties', 0)}</b>\n"
                f"Rent: {stats.get('rent_listings', 0)} | Buy: {stats.get('buy_listings', 0)}\n"
            )
            if stats.get('avg_rent_price'):
                text += f"\nAvg Rent: €{stats['avg_rent_price']:,.0f}/mo"
            if stats.get('avg_buy_price'):
                text += f"\nAvg Buy: €{stats['avg_buy_price']:,.0f}"
            await query.message.reply_text(text, parse_mode=ParseMode.HTML)

    async def _handle_filter_callback(self, update: Update, filter_type: str) -> None:
        query = update.callback_query
        listing_type = "rent" if filter_type == "rent" else "buy"

        props = await self.db.search_properties(listing_type=listing_type, limit=5)
        title = "🏘️ Top Rentals" if listing_type == "rent" else "🏡 Top For Sale"
        await self._send_property_list_callback(query, props, title)

    async def _handle_menu_callback(self, update: Update, menu_type: str) -> None:
        query = update.callback_query

        if menu_type == "locations":
            popular_locs = ["torres-vedras", "braga", "mafra", "loures", "coimbra", "aveiro"]
            keyboard = []
            row = []
            for loc in popular_locs:
                loc_info = TARGET_LOCATIONS.get(loc, {})
                name = loc_info.get("name", loc.replace("-", " ").title())
                row.append(InlineKeyboardButton(name, callback_data=f"loc:{loc}"))
                if len(row) == 2:
                    keyboard.append(row)
                    row = []
            if row:
                keyboard.append(row)
            keyboard.append([InlineKeyboardButton("« Back", callback_data="back:main")])

            await query.message.reply_text(
                "📍 <b>Select Location:</b>",
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode=ParseMode.HTML,
            )

        elif menu_type == "bedrooms":
            keyboard = [
                [
                    InlineKeyboardButton("T1", callback_data="beds:1"),
                    InlineKeyboardButton("T2", callback_data="beds:2"),
                    InlineKeyboardButton("T3", callback_data="beds:3"),
                ],
                [
                    InlineKeyboardButton("T4", callback_data="beds:4"),
                    InlineKeyboardButton("T5+", callback_data="beds:5"),
                ],
                [InlineKeyboardButton("« Back", callback_data="back:main")],
            ]
            await query.message.reply_text(
                "🛏️ <b>Select Bedrooms:</b>",
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode=ParseMode.HTML,
            )

        elif menu_type == "price":
            keyboard = [
                [
                    InlineKeyboardButton("< €500/mo", callback_data="price:rent_500"),
                    InlineKeyboardButton("< €800/mo", callback_data="price:rent_800"),
                ],
                [
                    InlineKeyboardButton("< €100k", callback_data="price:buy_100000"),
                    InlineKeyboardButton("< €200k", callback_data="price:buy_200000"),
                ],
                [InlineKeyboardButton("« Back", callback_data="back:main")],
            ]
            await query.message.reply_text(
                "💰 <b>Select Price Range:</b>",
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode=ParseMode.HTML,
            )

        elif menu_type == "account":
            user_id = update.effective_user.id
            tenant = await self.db.get_tenant(user_id)
            if not tenant:
                tenant = await self.db.get_or_create_tenant(user_id)
            plan = tenant.get("subscription", {}).get("plan", "free")
            locations = tenant.get("preferences", {}).get("locations", [])
            limits = self.db.get_plan_limits(plan)
            max_locs = limits["max_locations"]
            locs_display = f"{len(locations)}/{max_locs}" if max_locs > 0 else f"{len(locations)}/∞"

            text = (
                f"👤 <b>Your Account</b>\n\n"
                f"Plan: <b>{plan.upper()}</b>\n"
                f"Locations: {locs_display}\n\n"
                "Use /locations to manage your watched areas."
            )
            keyboard = [[InlineKeyboardButton("« Back", callback_data="back:main")]]
            await query.message.reply_text(
                text,
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode=ParseMode.HTML,
            )

        elif menu_type == "subscribe":
            text = (
                "💎 <b>Subscription Plans</b>\n\n"
                "<b>FREE</b> - €0/mo (1 location, daily digest)\n"
                "<b>PRO</b> - €5/mo (5 locations, filters, alerts)\n"
                "<b>PREMIUM</b> - €10/mo (unlimited everything)\n\n"
                "Use /subscribe for details."
            )
            keyboard = [[InlineKeyboardButton("« Back", callback_data="back:main")]]
            await query.message.reply_text(
                text,
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode=ParseMode.HTML,
            )

    async def _handle_location_callback(self, update: Update, location: str) -> None:
        query = update.callback_query
        loc_info = TARGET_LOCATIONS.get(location, {})
        municipality = loc_info.get("name", location.replace("-", " ").title())

        props = await self.db.search_properties(municipality=municipality, limit=5)
        await self._send_property_list_callback(query, props, f"📍 {_esc(municipality)}")

    async def _handle_bedrooms_callback(self, update: Update, bedrooms: str) -> None:
        query = update.callback_query
        beds = int(bedrooms)

        props = await self.db.search_properties(min_bedrooms=beds, limit=5)
        title = f"🛏️ T{beds}{'+'if beds >= 5 else ''} Properties"
        await self._send_property_list_callback(query, props, title)

    async def _handle_price_callback(self, update: Update, price_filter: str) -> None:
        query = update.callback_query
        parts = price_filter.split("_")
        listing_type = parts[0]
        max_price = int(parts[1])

        props = await self.db.search_properties(
            listing_type=listing_type,
            max_price=max_price,
            limit=5,
        )

        if listing_type == "rent":
            title = f"💰 Rent < €{max_price}/mo"
        else:
            title = f"💰 Buy < €{max_price:,}"
        await self._send_property_list_callback(query, props, title)

    async def _handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        text = update.message.text
        await self._process_natural_query(update, text)

    async def _process_natural_query(self, update: Update, query: str) -> None:
        if not self.db:
            return

        tenant = await self._get_or_register_tenant(update)

        if not await self.db.increment_usage(update.effective_user.id, "natural_language_queries"):
            await update.message.reply_text(
                "❌ Daily query limit reached.\n\n"
                "Upgrade to Pro for 50 queries/day or Premium for unlimited!",
                parse_mode=ParseMode.HTML,
            )
            return

        query_lower = query.lower()

        listing_type = None
        municipality = None
        min_bedrooms = None
        max_price = None

        if any(w in query_lower for w in ["rent", "arrendar", "aluguer", "rental"]):
            listing_type = "rent"
        elif any(w in query_lower for w in ["buy", "comprar", "sale", "venda", "sell"]):
            listing_type = "buy"

        bed_match = re.search(r"t(\d)", query_lower) or re.search(r"(\d)\s*(?:bed|quarto|bedroom)", query_lower)
        if bed_match:
            min_bedrooms = int(bed_match.group(1))

        price_match = re.search(r"(?:under|below|<|menos de|até)\s*€?\s*(\d+)k?", query_lower)
        if price_match:
            price = int(price_match.group(1))
            if price < 10000:
                price *= 1000
            max_price = price
        else:
            price_match = re.search(r"€?\s*(\d+)k?(?:\s*/\s*(?:mo|month|mês))?", query_lower)
            if price_match:
                price = int(price_match.group(1))
                if price < 10000:
                    price *= 1000
                max_price = price

        for loc_key, loc_info in TARGET_LOCATIONS.items():
            loc_name = loc_info.get("name", "").lower()
            if loc_name and loc_name in query_lower:
                municipality = loc_info['name']
                break
            if loc_key.replace("-", " ") in query_lower or loc_key.replace("-", "") in query_lower:
                municipality = loc_info['name']
                break

        props = await self.db.search_properties(
            listing_type=listing_type,
            municipality=municipality,
            min_bedrooms=min_bedrooms,
            max_price=max_price,
            limit=5,
        )

        if props:
            await self._send_property_list(update, props, f"🔍 Results for: {_esc(query[:30])}")
        else:
            await update.message.reply_text(
                f"No properties found for: <i>{_esc(query)}</i>\n\n"
                "Try:\n• <i>T2 under €800</i>\n• <i>houses in Braga</i>\n• <i>rent Torres Vedras</i>",
                parse_mode=ParseMode.HTML,
            )

    async def _send_property_list(self, update: Update, props: list[dict], title: str) -> None:
        if not props:
            await update.message.reply_text(f"{title}\n\nNo properties found.")
            return

        lines = [f"<b>{title}</b>\n"]
        for i, prop in enumerate(props[:5], 1):
            lines.append(self._format_property_short(prop, i))

        await update.message.reply_text(
            "\n".join(lines),
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )

    async def _send_property_list_callback(
        self, query, props: list[dict], title: str
    ) -> None:
        if not props:
            await query.message.reply_text(f"{title}\n\nNo properties found.")
            return

        lines = [f"<b>{title}</b>\n"]
        for i, prop in enumerate(props[:5], 1):
            lines.append(self._format_property_short(prop, i))

        keyboard = [[InlineKeyboardButton("« Back to Menu", callback_data="back:main")]]
        await query.message.reply_text(
            "\n".join(lines),
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )

    def _format_property_short(self, prop: dict, index: int) -> str:
        price = prop.get("price", 0)
        listing_type = prop.get("listing_type", "")
        price_str = f"€{price:,.0f}"
        if listing_type == "rent":
            price_str += "/mo"

        bedrooms = prop.get("bedrooms")
        area = prop.get("area_m2")
        beds = f"T{bedrooms}" if bedrooms else ""
        area_str = f"{area:.0f}m²" if area else ""
        details = " | ".join(filter(None, [beds, area_str]))

        score = prop.get("opportunity_score", 0)
        score_str = f"⭐{score:.0f}" if score else ""

        municipality = prop.get("municipality", "")
        url = prop.get("url", "")

        return (
            f"{index}. <b>{price_str}</b> {score_str}\n"
            f"   📍 {_esc(municipality)} | {details}\n"
            f"   🔗 <a href=\"{_esc(url)}\">View</a>\n"
        )


async def run_telegram_bot() -> None:
    bot = TelegramBotService()
    await bot.run_forever()
