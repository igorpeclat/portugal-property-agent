"""MongoDB storage for multi-tenant property data."""

import logging
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo import ASCENDING, DESCENDING

from portugal_property_agent.config import Settings, get_settings
from portugal_property_agent.models import ListingType, Property, PropertySource

logger = logging.getLogger(__name__)


class SubscriptionPlan(str, Enum):
    """Subscription tiers for the SaaS."""

    FREE = "free"
    PRO = "pro"  # €5/month
    PREMIUM = "premium"  # €10/month


# Feature limits by plan
PLAN_LIMITS = {
    SubscriptionPlan.FREE: {
        "max_locations": 1,
        "custom_filters": False,
        "instant_alerts": False,
        "price_drop_alerts": False,
        "natural_language_queries": 3,  # per day
        "daily_summary": True,
        "scans_per_day": 2,
    },
    SubscriptionPlan.PRO: {
        "max_locations": 5,
        "custom_filters": True,
        "instant_alerts": True,
        "price_drop_alerts": True,
        "natural_language_queries": 50,  # per day
        "daily_summary": True,
        "scans_per_day": 20,
    },
    SubscriptionPlan.PREMIUM: {
        "max_locations": -1,  # unlimited
        "custom_filters": True,
        "instant_alerts": True,
        "price_drop_alerts": True,
        "natural_language_queries": -1,  # unlimited
        "daily_summary": True,
        "scans_per_day": -1,  # unlimited
    },
}


class MongoDatabase:
    """MongoDB database manager for multi-tenant property data."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._client: AsyncIOMotorClient | None = None
        self._db: AsyncIOMotorDatabase | None = None

    async def connect(self) -> None:
        if not self.settings.mongodb_uri:
            raise ValueError("MONGODB_URI not configured")

        self._client = AsyncIOMotorClient(self.settings.mongodb_uri)
        self._db = self._client[self.settings.mongodb_database]

        await self._ensure_indexes()
        logger.info(f"Connected to MongoDB: {self.settings.mongodb_database}")

    async def _ensure_indexes(self) -> None:
        await self._db.tenants.create_index("telegram_id", unique=True)
        await self._db.tenants.create_index("email", sparse=True)

        await self._db.properties.create_index([("dedup_hash", ASCENDING)])
        await self._db.properties.create_index([("municipality", ASCENDING)])
        await self._db.properties.create_index([("listing_type", ASCENDING)])
        await self._db.properties.create_index([("price", ASCENDING)])
        await self._db.properties.create_index([("opportunity_score", DESCENDING)])
        await self._db.properties.create_index([("first_seen", DESCENDING)])

        await self._db.tenant_alerts.create_index([("tenant_id", ASCENDING), ("property_id", ASCENDING)])
        await self._db.tenant_alerts.create_index([("tenant_id", ASCENDING), ("sent", ASCENDING)])

    async def close(self) -> None:
        if self._client:
            self._client.close()
            self._client = None
            self._db = None

    @property
    def db(self) -> AsyncIOMotorDatabase:
        if not self._db:
            raise RuntimeError("Database not connected")
        return self._db

    # === Tenant Management ===

    async def get_or_create_tenant(self, telegram_id: int, name: str | None = None) -> dict:
        tenant = await self.db.tenants.find_one({"telegram_id": telegram_id})
        if tenant:
            return tenant

        # Create new tenant with minimal defaults - filters are ONLY for paid plans
        tenant = {
            "telegram_id": telegram_id,
            "name": name,
            "email": None,
            "created_at": datetime.now(timezone.utc),
            "subscription": {
                "plan": SubscriptionPlan.FREE.value,
                "expires_at": None,
                "stripe_customer_id": None,
                "stripe_subscription_id": None,
            },
            # Preferences - only notification prefs for free tier
            # Custom filters (locations, price, bedrooms) require Pro/Premium
            "preferences": {
                "listing_type": "both",  # rent/buy/both - available to all
                "locations": [],  # Pro: up to 5, Premium: unlimited, Free: 1
                # Filter preferences - only applied for Pro/Premium plans
                "filters": {
                    "min_bedrooms": None,  # Not set by default
                    "max_bedrooms": None,
                    "max_price_rent": None,
                    "max_price_buy": None,
                    "min_area_m2": None,
                    "property_types": [],  # apartment, house, etc.
                    "must_have_features": [],  # garage, garden, pool, etc.
                },
                # Notification preferences - some restricted by plan
                "notify_hot_deals": True,  # Pro/Premium only for instant
                "notify_price_drops": False,  # Pro/Premium only
                "notify_daily_summary": True,  # Available to all
            },
            "stats": {
                "scans_today": 0,
                "queries_today": 0,
                "last_scan": None,
                "last_query": None,
                "properties_viewed": 0,
                "stats_reset_date": datetime.now(timezone.utc).date().isoformat(),
            },
        }
        await self.db.tenants.insert_one(tenant)
        logger.info(f"Created new tenant: {telegram_id}")
        return tenant

    def get_plan_limits(self, plan: str) -> dict:
        """Get feature limits for a subscription plan."""
        try:
            plan_enum = SubscriptionPlan(plan)
        except ValueError:
            plan_enum = SubscriptionPlan.FREE
        return PLAN_LIMITS[plan_enum]

    def can_use_feature(self, tenant: dict, feature: str) -> bool:
        """Check if tenant can use a specific feature based on their plan."""
        plan = tenant.get("subscription", {}).get("plan", SubscriptionPlan.FREE.value)
        limits = self.get_plan_limits(plan)

        # Check subscription expiry for paid plans
        if plan != SubscriptionPlan.FREE.value:
            expires_at = tenant.get("subscription", {}).get("expires_at")
            if expires_at and expires_at < datetime.now(timezone.utc):
                # Subscription expired, fall back to free limits
                limits = PLAN_LIMITS[SubscriptionPlan.FREE]

        feature_value = limits.get(feature)
        if isinstance(feature_value, bool):
            return feature_value
        if isinstance(feature_value, int):
            return feature_value != 0  # -1 means unlimited, 0 means disabled
        return False

    def get_remaining_quota(self, tenant: dict, quota_type: str) -> int:
        """Get remaining quota for a rate-limited feature. Returns -1 for unlimited."""
        plan = tenant.get("subscription", {}).get("plan", SubscriptionPlan.FREE.value)
        limits = self.get_plan_limits(plan)

        max_quota = limits.get(quota_type, 0)
        if max_quota == -1:
            return -1  # Unlimited

        # Check if stats need reset (new day)
        stats = tenant.get("stats", {})
        reset_date = stats.get("stats_reset_date", "")
        today = datetime.now(timezone.utc).date().isoformat()

        if reset_date != today:
            # Stats haven't been reset today yet - return full quota
            return max_quota

        # Get current usage
        if quota_type == "scans_per_day":
            used = stats.get("scans_today", 0)
        elif quota_type == "natural_language_queries":
            used = stats.get("queries_today", 0)
        else:
            used = 0

        return max(0, max_quota - used)

    async def increment_usage(self, telegram_id: int, usage_type: str) -> bool:
        """Increment usage counter for rate-limited features. Returns True if within quota."""
        tenant = await self.get_tenant(telegram_id)
        if not tenant:
            return False

        remaining = self.get_remaining_quota(tenant, usage_type)
        if remaining == 0:
            return False  # Quota exhausted

        # Check if we need to reset stats for new day
        stats = tenant.get("stats", {})
        today = datetime.now(timezone.utc).date().isoformat()
        reset_date = stats.get("stats_reset_date", "")

        update_ops: dict[str, Any] = {}

        if reset_date != today:
            # Reset daily counters
            update_ops["$set"] = {
                "stats.scans_today": 0,
                "stats.queries_today": 0,
                "stats.stats_reset_date": today,
            }

        # Increment the appropriate counter
        if usage_type == "scans_per_day":
            update_ops.setdefault("$inc", {})["stats.scans_today"] = 1
            update_ops.setdefault("$set", {})["stats.last_scan"] = datetime.now(timezone.utc)
        elif usage_type == "natural_language_queries":
            update_ops.setdefault("$inc", {})["stats.queries_today"] = 1
            update_ops.setdefault("$set", {})["stats.last_query"] = datetime.now(timezone.utc)

        if update_ops:
            await self.db.tenants.update_one({"telegram_id": telegram_id}, update_ops)

        return True

    async def can_add_location(self, tenant: dict, new_location: str) -> tuple[bool, str]:
        """Check if tenant can add a new location. Returns (can_add, reason)."""
        plan = tenant.get("subscription", {}).get("plan", SubscriptionPlan.FREE.value)
        limits = self.get_plan_limits(plan)
        max_locations = limits["max_locations"]

        current_locations = tenant.get("preferences", {}).get("locations", [])

        # Check if already has this location
        if new_location in current_locations:
            return False, "Location already in your list"

        # Check limit (-1 = unlimited)
        if max_locations != -1 and len(current_locations) >= max_locations:
            if plan == SubscriptionPlan.FREE.value:
                return False, f"Free plan limited to {max_locations} location. Upgrade to Pro for up to 5 locations!"
            elif plan == SubscriptionPlan.PRO.value:
                return False, f"Pro plan limited to {max_locations} locations. Upgrade to Premium for unlimited!"
            else:
                return False, f"Maximum {max_locations} locations reached"

        return True, ""

    async def add_location(self, telegram_id: int, location: str) -> tuple[bool, str]:
        """Add a location to tenant's watched list."""
        tenant = await self.get_tenant(telegram_id)
        if not tenant:
            return False, "Tenant not found"

        can_add, reason = await self.can_add_location(tenant, location)
        if not can_add:
            return False, reason

        result = await self.db.tenants.update_one(
            {"telegram_id": telegram_id},
            {"$addToSet": {"preferences.locations": location}},
        )
        return result.modified_count > 0, ""

    async def remove_location(self, telegram_id: int, location: str) -> bool:
        """Remove a location from tenant's watched list."""
        result = await self.db.tenants.update_one(
            {"telegram_id": telegram_id},
            {"$pull": {"preferences.locations": location}},
        )
        return result.modified_count > 0

    async def update_filters(self, telegram_id: int, filters: dict) -> tuple[bool, str]:
        """Update tenant's filter preferences. Requires Pro or Premium plan."""
        tenant = await self.get_tenant(telegram_id)
        if not tenant:
            return False, "Tenant not found"

        if not self.can_use_feature(tenant, "custom_filters"):
            return False, "Custom filters require Pro or Premium plan. Upgrade to unlock!"

        # Build update dict for only provided filter values
        update_dict = {}
        allowed_filters = [
            "min_bedrooms",
            "max_bedrooms",
            "max_price_rent",
            "max_price_buy",
            "min_area_m2",
            "property_types",
            "must_have_features",
        ]
        for key, value in filters.items():
            if key in allowed_filters:
                update_dict[f"preferences.filters.{key}"] = value

        if not update_dict:
            return False, "No valid filters provided"

        result = await self.db.tenants.update_one(
            {"telegram_id": telegram_id},
            {"$set": update_dict},
        )
        return result.modified_count > 0, ""

    async def get_tenant(self, telegram_id: int) -> dict | None:
        return await self.db.tenants.find_one({"telegram_id": telegram_id})

    async def update_tenant_preferences(self, telegram_id: int, preferences: dict) -> bool:
        result = await self.db.tenants.update_one(
            {"telegram_id": telegram_id},
            {"$set": {f"preferences.{k}": v for k, v in preferences.items()}}
        )
        return result.modified_count > 0

    async def update_tenant_subscription(self, telegram_id: int, plan: str, expires_at: datetime | None) -> bool:
        result = await self.db.tenants.update_one(
            {"telegram_id": telegram_id},
            {"$set": {"subscription.plan": plan, "subscription.expires_at": expires_at}}
        )
        return result.modified_count > 0

    async def get_all_tenants(self) -> list[dict]:
        cursor = self.db.tenants.find({})
        return await cursor.to_list(length=None)

    async def get_tenants_for_notification(self, notification_type: str) -> list[dict]:
        """Get tenants who have enabled a specific notification type."""
        pref_key = f"preferences.notify_{notification_type}"
        cursor = self.db.tenants.find({pref_key: True})
        return await cursor.to_list(length=None)

    # === Property Management ===

    async def upsert_property(self, prop: Property) -> tuple[str, bool, float | None]:
        """Insert or update property. Returns (property_id, is_new, price_change_pct)."""
        dedup_hash = prop.compute_dedup_hash()

        existing = await self.db.properties.find_one({"dedup_hash": dedup_hash})

        prop_doc = {
            "external_id": prop.external_id,
            "source": prop.source.value,
            "url": prop.url,
            "title": prop.title,
            "address": prop.address,
            "municipality": prop.municipality,
            "district": prop.district,
            "latitude": prop.latitude,
            "longitude": prop.longitude,
            "listing_type": prop.listing_type.value,
            "property_type": prop.property_type,
            "price": prop.price,
            "price_per_m2": prop.price_per_m2,
            "area_m2": prop.area_m2,
            "bedrooms": prop.bedrooms,
            "bathrooms": prop.bathrooms,
            "floor": prop.floor,
            "has_garage": prop.has_garage,
            "has_garden": prop.has_garden,
            "has_pool": prop.has_pool,
            "has_terrace": prop.has_terrace,
            "energy_rating": prop.energy_rating,
            "description": prop.description,
            "features": prop.features,
            "images": prop.images[:5] if prop.images else [],
            "opportunity_score": prop.opportunity_score,
            "justification": prop.justification,
            "dedup_hash": dedup_hash,
            "last_seen": datetime.now(timezone.utc),
        }

        if existing:
            old_price = existing.get("price", 0)
            price_change_pct = None

            if old_price and old_price != prop.price:
                price_change_pct = ((prop.price - old_price) / old_price) * 100
                prop_doc["last_price"] = old_price
                prop_doc["price_change_pct"] = price_change_pct

                await self.db.price_history.insert_one({
                    "property_id": existing["_id"],
                    "price": prop.price,
                    "recorded_at": datetime.now(timezone.utc),
                })

            await self.db.properties.update_one(
                {"_id": existing["_id"]},
                {"$set": prop_doc}
            )
            return str(existing["_id"]), False, price_change_pct
        else:
            prop_doc["first_seen"] = datetime.now(timezone.utc)
            result = await self.db.properties.insert_one(prop_doc)

            await self.db.price_history.insert_one({
                "property_id": result.inserted_id,
                "price": prop.price,
                "recorded_at": datetime.now(timezone.utc),
            })

            return str(result.inserted_id), True, None

    async def get_properties_for_tenant(
        self,
        tenant: dict,
        limit: int = 20,
    ) -> list[dict]:
        """Get properties matching tenant preferences.

        Free tier: Only location filter (1 location) + listing type
        Pro/Premium: Full filter customization
        """
        prefs = tenant.get("preferences", {})
        filters = prefs.get("filters", {})
        can_filter = self.can_use_feature(tenant, "custom_filters")

        query: dict[str, Any] = {}

        # Listing type - available to all
        listing_type = prefs.get("listing_type", "both")
        if listing_type != "both":
            query["listing_type"] = listing_type

        # Locations - all plans can use (but limited count for free/pro)
        locations = prefs.get("locations", [])
        if locations:
            query["municipality"] = {"$in": locations}

        # Custom filters - Pro/Premium only
        if can_filter:
            min_beds = filters.get("min_bedrooms")
            if min_beds:
                query["bedrooms"] = {"$gte": min_beds}

            max_beds = filters.get("max_bedrooms")
            if max_beds:
                query.setdefault("bedrooms", {})["$lte"] = max_beds

            min_area = filters.get("min_area_m2")
            if min_area:
                query["area_m2"] = {"$gte": min_area}

            # Price filters based on listing type
            if listing_type in ("rent", "both"):
                max_rent = filters.get("max_price_rent")
                if max_rent and listing_type == "rent":
                    query["price"] = {"$lte": max_rent}

            if listing_type in ("buy", "both"):
                max_buy = filters.get("max_price_buy")
                if max_buy and listing_type == "buy":
                    query["price"] = {"$lte": max_buy}

            # Property types filter
            prop_types = filters.get("property_types", [])
            if prop_types:
                query["property_type"] = {"$in": prop_types}

            # Feature filters
            must_have = filters.get("must_have_features", [])
            for feature in must_have:
                if feature == "garage":
                    query["has_garage"] = True
                elif feature == "garden":
                    query["has_garden"] = True
                elif feature == "pool":
                    query["has_pool"] = True
                elif feature == "terrace":
                    query["has_terrace"] = True

        cursor = self.db.properties.find(query).sort("opportunity_score", DESCENDING).limit(limit)
        return await cursor.to_list(length=limit)

    async def get_top_opportunities(self, limit: int = 20, min_score: float = 30) -> list[dict]:
        cursor = self.db.properties.find(
            {"opportunity_score": {"$gte": min_score}}
        ).sort("opportunity_score", DESCENDING).limit(limit)
        return await cursor.to_list(length=limit)

    async def get_recent_price_drops(self, min_drop_pct: float = -5.0, limit: int = 20) -> list[dict]:
        cursor = self.db.properties.find(
            {"price_change_pct": {"$lte": min_drop_pct}}
        ).sort("price_change_pct", ASCENDING).limit(limit)
        return await cursor.to_list(length=limit)

    async def get_new_listings_since(self, since: datetime, limit: int = 100) -> list[dict]:
        cursor = self.db.properties.find(
            {"first_seen": {"$gte": since}}
        ).sort("first_seen", DESCENDING).limit(limit)
        return await cursor.to_list(length=limit)

    async def search_properties(
        self,
        listing_type: str | None = None,
        municipality: str | None = None,
        min_bedrooms: int | None = None,
        max_price: float | None = None,
        limit: int = 10,
    ) -> list[dict]:
        """Search properties with filters."""
        query: dict[str, Any] = {}

        if listing_type:
            query["listing_type"] = listing_type
        if municipality:
            query["municipality"] = {"$regex": municipality, "$options": "i"}
        if min_bedrooms:
            query["bedrooms"] = {"$gte": min_bedrooms}
        if max_price:
            query["price"] = {"$lte": max_price}

        cursor = self.db.properties.find(query).sort("opportunity_score", DESCENDING).limit(limit)
        return await cursor.to_list(length=limit)

    # === Alerts ===

    async def create_tenant_alert(self, tenant_id: int, property_id: str, alert_type: str) -> str:
        result = await self.db.tenant_alerts.insert_one({
            "tenant_id": tenant_id,
            "property_id": property_id,
            "alert_type": alert_type,
            "sent": False,
            "created_at": datetime.now(timezone.utc),
        })
        return str(result.inserted_id)

    async def get_unsent_alerts_for_tenant(self, tenant_id: int) -> list[dict]:
        cursor = self.db.tenant_alerts.find({
            "tenant_id": tenant_id,
            "sent": False,
        })
        return await cursor.to_list(length=None)

    async def mark_alert_sent(self, alert_id: str) -> bool:
        from bson import ObjectId
        result = await self.db.tenant_alerts.update_one(
            {"_id": ObjectId(alert_id)},
            {"$set": {"sent": True, "sent_at": datetime.now(timezone.utc)}}
        )
        return result.modified_count > 0

    # === Statistics ===

    async def get_statistics(self) -> dict:
        total = await self.db.properties.count_documents({})
        rent = await self.db.properties.count_documents({"listing_type": "rent"})
        buy = await self.db.properties.count_documents({"listing_type": "buy"})
        tenants = await self.db.tenants.count_documents({})

        pipeline = [
            {"$group": {"_id": "$municipality", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}},
            {"$limit": 10},
        ]
        by_municipality = {}
        async for doc in self.db.properties.aggregate(pipeline):
            by_municipality[doc["_id"]] = doc["count"]

        avg_rent_pipeline = [
            {"$match": {"listing_type": "rent"}},
            {"$group": {"_id": None, "avg": {"$avg": "$price"}}},
        ]
        avg_rent = None
        async for doc in self.db.properties.aggregate(avg_rent_pipeline):
            avg_rent = doc["avg"]

        avg_buy_pipeline = [
            {"$match": {"listing_type": "buy"}},
            {"$group": {"_id": None, "avg": {"$avg": "$price"}}},
        ]
        avg_buy = None
        async for doc in self.db.properties.aggregate(avg_buy_pipeline):
            avg_buy = doc["avg"]

        return {
            "total_properties": total,
            "rent_listings": rent,
            "buy_listings": buy,
            "total_tenants": tenants,
            "by_municipality": by_municipality,
            "avg_rent_price": avg_rent,
            "avg_buy_price": avg_buy,
        }

    def doc_to_property(self, doc: dict) -> Property:
        """Convert MongoDB document to Property model."""
        return Property(
            id=None,
            external_id=doc["external_id"],
            source=PropertySource(doc["source"]),
            url=doc["url"],
            title=doc["title"],
            address=doc.get("address"),
            municipality=doc["municipality"],
            district=doc["district"],
            latitude=doc.get("latitude"),
            longitude=doc.get("longitude"),
            listing_type=ListingType(doc["listing_type"]),
            property_type=doc["property_type"],
            price=doc["price"],
            price_per_m2=doc.get("price_per_m2"),
            area_m2=doc.get("area_m2"),
            bedrooms=doc.get("bedrooms"),
            bathrooms=doc.get("bathrooms"),
            floor=doc.get("floor"),
            has_garage=doc.get("has_garage", False),
            has_garden=doc.get("has_garden", False),
            has_pool=doc.get("has_pool", False),
            has_terrace=doc.get("has_terrace", False),
            energy_rating=doc.get("energy_rating"),
            description=doc.get("description"),
            features=doc.get("features", []),
            images=doc.get("images", []),
            first_seen=doc.get("first_seen"),
            last_seen=doc.get("last_seen"),
            last_price=doc.get("last_price"),
            price_change_pct=doc.get("price_change_pct"),
            opportunity_score=doc.get("opportunity_score", 0),
            justification=doc.get("justification"),
        )
