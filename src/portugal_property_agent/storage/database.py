"""SQLite database for property storage and tracking."""

import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

import aiosqlite

from portugal_property_agent.config import Settings, get_settings
from portugal_property_agent.models import Alert, PriceHistory, Property

logger = logging.getLogger(__name__)

# SQL schema for creating tables
SCHEMA = """
CREATE TABLE IF NOT EXISTS properties (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    external_id TEXT NOT NULL,
    source TEXT NOT NULL,
    url TEXT NOT NULL,
    title TEXT NOT NULL,
    address TEXT,
    municipality TEXT NOT NULL,
    district TEXT NOT NULL,
    latitude REAL,
    longitude REAL,
    listing_type TEXT NOT NULL,
    property_type TEXT NOT NULL,
    price REAL NOT NULL,
    price_per_m2 REAL,
    area_m2 REAL,
    bedrooms INTEGER,
    bathrooms INTEGER,
    floor INTEGER,
    has_garage BOOLEAN DEFAULT 0,
    has_garden BOOLEAN DEFAULT 0,
    has_pool BOOLEAN DEFAULT 0,
    has_terrace BOOLEAN DEFAULT 0,
    energy_rating TEXT,
    description TEXT,
    features TEXT,
    images TEXT,
    first_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_price REAL,
    price_change_pct REAL,
    opportunity_score REAL DEFAULT 0,
    justification TEXT,
    dedup_hash TEXT,
    UNIQUE(external_id, source)
);

CREATE INDEX IF NOT EXISTS idx_properties_municipality ON properties(municipality);
CREATE INDEX IF NOT EXISTS idx_properties_listing_type ON properties(listing_type);
CREATE INDEX IF NOT EXISTS idx_properties_price ON properties(price);
CREATE INDEX IF NOT EXISTS idx_properties_dedup_hash ON properties(dedup_hash);
CREATE INDEX IF NOT EXISTS idx_properties_opportunity_score ON properties(opportunity_score);

CREATE TABLE IF NOT EXISTS price_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    property_id INTEGER NOT NULL,
    price REAL NOT NULL,
    recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (property_id) REFERENCES properties(id)
);

CREATE INDEX IF NOT EXISTS idx_price_history_property_id ON price_history(property_id);

CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    property_id INTEGER NOT NULL,
    alert_type TEXT NOT NULL,
    message TEXT NOT NULL,
    sent_telegram BOOLEAN DEFAULT 0,
    sent_email BOOLEAN DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (property_id) REFERENCES properties(id)
);

CREATE INDEX IF NOT EXISTS idx_alerts_property_id ON alerts(property_id);
CREATE INDEX IF NOT EXISTS idx_alerts_sent ON alerts(sent_telegram, sent_email);
"""


class Database:
    """SQLite database manager for property data."""

    def __init__(self, settings: Settings | None = None) -> None:
        """Initialize database with settings."""
        self.settings = settings or get_settings()
        self.db_path = self.settings.database_path
        self._connection: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        """Connect to database and initialize schema."""
        # Ensure directory exists
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        self._connection = await aiosqlite.connect(self.db_path)
        self._connection.row_factory = aiosqlite.Row

        # Initialize schema
        await self._connection.executescript(SCHEMA)
        await self._connection.commit()

        await self._ensure_schema_migrations()
        logger.info(f"Connected to database: {self.db_path}")

    async def _ensure_schema_migrations(self) -> None:
        """Run any pending schema migrations."""
        # Check if justification column exists, add if missing
        cursor = await self.conn.execute("PRAGMA table_info(properties)")
        columns = {row[1] for row in await cursor.fetchall()}
        
        if "justification" not in columns:
            await self.conn.execute(
                "ALTER TABLE properties ADD COLUMN justification TEXT"
            )
            await self.conn.commit()
            logger.info("Added justification column to properties table")

    async def close(self) -> None:
        """Close database connection."""
        if self._connection:
            await self._connection.close()
            self._connection = None

    @property
    def conn(self) -> aiosqlite.Connection:
        """Get active connection."""
        if not self._connection:
            raise RuntimeError("Database not connected. Call connect() first.")
        return self._connection

    async def upsert_property(self, prop: Property) -> tuple[int, bool, float | None]:
        """
        Insert or update a property.

        Returns:
            Tuple of (property_id, is_new, price_change_pct)
        """
        dedup_hash = prop.compute_dedup_hash()

        # Check if property exists (by external_id + source or by dedup_hash)
        cursor = await self.conn.execute(
            """
            SELECT id, price, last_price FROM properties 
            WHERE (external_id = ? AND source = ?) OR dedup_hash = ?
            """,
            (prop.external_id, prop.source.value, dedup_hash),
        )
        existing = await cursor.fetchone()

        if existing:
            # Update existing property
            property_id = existing["id"]
            old_price = existing["price"]
            price_change_pct = None

            if old_price != prop.price:
                price_change_pct = ((prop.price - old_price) / old_price) * 100

                # Record price history
                await self.conn.execute(
                    "INSERT INTO price_history (property_id, price) VALUES (?, ?)",
                    (property_id, prop.price),
                )

            await self.conn.execute(
                """
                UPDATE properties SET
                    url = ?, title = ?, price = ?, price_per_m2 = ?,
                    last_seen = ?, last_price = ?, price_change_pct = ?,
                    opportunity_score = ?, justification = ?
                WHERE id = ?
                """,
                (
                    prop.url,
                    prop.title,
                    prop.price,
                    prop.price_per_m2,
                    datetime.utcnow(),
                    old_price,
                    price_change_pct,
                    prop.opportunity_score,
                    prop.justification,
                    property_id,
                ),
            )
            await self.conn.commit()
            return property_id, False, price_change_pct

        else:
            # Insert new property
            features_json = ",".join(prop.features) if prop.features else ""
            images_json = ",".join(prop.images[:5]) if prop.images else ""  # Store first 5 images

            cursor = await self.conn.execute(
                """
                INSERT INTO properties (
                    external_id, source, url, title, address,
                    municipality, district, latitude, longitude,
                    listing_type, property_type, price, price_per_m2,
                    area_m2, bedrooms, bathrooms, floor,
                    has_garage, has_garden, has_pool, has_terrace,
                    energy_rating, description, features, images,
                    opportunity_score, justification, dedup_hash
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    prop.external_id,
                    prop.source.value,
                    prop.url,
                    prop.title,
                    prop.address,
                    prop.municipality,
                    prop.district,
                    prop.latitude,
                    prop.longitude,
                    prop.listing_type.value,
                    prop.property_type,
                    prop.price,
                    prop.price_per_m2,
                    prop.area_m2,
                    prop.bedrooms,
                    prop.bathrooms,
                    prop.floor,
                    prop.has_garage,
                    prop.has_garden,
                    prop.has_pool,
                    prop.has_terrace,
                    prop.energy_rating,
                    prop.description,
                    features_json,
                    images_json,
                    prop.opportunity_score,
                    prop.justification,
                    dedup_hash,
                ),
            )
            await self.conn.commit()
            property_id = cursor.lastrowid or 0

            # Record initial price
            await self.conn.execute(
                "INSERT INTO price_history (property_id, price) VALUES (?, ?)",
                (property_id, prop.price),
            )
            await self.conn.commit()

            return property_id, True, None

    async def get_property(self, property_id: int) -> Property | None:
        """Get property by ID."""
        cursor = await self.conn.execute(
            "SELECT * FROM properties WHERE id = ?", (property_id,)
        )
        row = await cursor.fetchone()
        return self._row_to_property(row) if row else None

    async def get_properties_by_municipality(
        self, municipality: str, listing_type: str | None = None
    ) -> list[Property]:
        """Get all properties in a municipality."""
        if listing_type:
            cursor = await self.conn.execute(
                """
                SELECT * FROM properties 
                WHERE municipality = ? AND listing_type = ?
                ORDER BY opportunity_score DESC
                """,
                (municipality, listing_type),
            )
        else:
            cursor = await self.conn.execute(
                """
                SELECT * FROM properties 
                WHERE municipality = ?
                ORDER BY opportunity_score DESC
                """,
                (municipality,),
            )
        rows = await cursor.fetchall()
        return [self._row_to_property(row) for row in rows if row]

    async def get_top_opportunities(self, limit: int = 20) -> list[Property]:
        """Get top opportunity properties by score."""
        cursor = await self.conn.execute(
            """
            SELECT * FROM properties 
            WHERE opportunity_score > 30
            ORDER BY opportunity_score DESC
            LIMIT ?
            """,
            (limit,),
        )
        rows = await cursor.fetchall()
        return [self._row_to_property(row) for row in rows if row]

    async def get_recent_price_drops(self, min_drop_pct: float = -5.0) -> list[Property]:
        """Get properties with recent price drops."""
        cursor = await self.conn.execute(
            """
            SELECT * FROM properties 
            WHERE price_change_pct IS NOT NULL AND price_change_pct <= ?
            ORDER BY price_change_pct ASC
            """,
            (min_drop_pct,),
        )
        rows = await cursor.fetchall()
        return [self._row_to_property(row) for row in rows if row]

    async def get_new_listings_since(self, since: datetime) -> list[Property]:
        """Get new listings since a given datetime."""
        cursor = await self.conn.execute(
            """
            SELECT * FROM properties 
            WHERE first_seen >= ?
            ORDER BY first_seen DESC
            """,
            (since,),
        )
        rows = await cursor.fetchall()
        return [self._row_to_property(row) for row in rows if row]

    async def create_alert(self, alert: Alert) -> int:
        """Create a new alert."""
        cursor = await self.conn.execute(
            """
            INSERT INTO alerts (property_id, alert_type, message)
            VALUES (?, ?, ?)
            """,
            (alert.property_id, alert.alert_type, alert.message),
        )
        await self.conn.commit()
        return cursor.lastrowid or 0

    async def get_unsent_alerts(self) -> list[tuple[Alert, Property]]:
        """Get alerts that haven't been sent yet."""
        cursor = await self.conn.execute(
            """
            SELECT a.*, p.* FROM alerts a
            JOIN properties p ON a.property_id = p.id
            WHERE a.sent_telegram = 0 OR a.sent_email = 0
            ORDER BY a.created_at DESC
            """,
        )
        rows = await cursor.fetchall()
        results = []
        for row in rows:
            alert = Alert(
                id=row["id"],
                property_id=row["property_id"],
                alert_type=row["alert_type"],
                message=row["message"],
                sent_telegram=bool(row["sent_telegram"]),
                sent_email=bool(row["sent_email"]),
                created_at=row["created_at"],
            )
            prop = self._row_to_property(row)
            if prop:
                results.append((alert, prop))
        return results

    async def mark_alert_sent(
        self, alert_id: int, telegram: bool = False, email: bool = False
    ) -> None:
        """Mark alert as sent via telegram and/or email."""
        updates = []
        params = []
        if telegram:
            updates.append("sent_telegram = 1")
        if email:
            updates.append("sent_email = 1")
        if updates:
            params.append(alert_id)
            await self.conn.execute(
                f"UPDATE alerts SET {', '.join(updates)} WHERE id = ?",
                (alert_id,),
            )
            await self.conn.commit()

    async def get_statistics(self) -> dict:
        """Get database statistics."""
        stats = {}

        cursor = await self.conn.execute("SELECT COUNT(*) FROM properties")
        stats["total_properties"] = (await cursor.fetchone())[0]

        cursor = await self.conn.execute(
            "SELECT COUNT(*) FROM properties WHERE listing_type = 'rent'"
        )
        stats["rent_listings"] = (await cursor.fetchone())[0]

        cursor = await self.conn.execute(
            "SELECT COUNT(*) FROM properties WHERE listing_type = 'buy'"
        )
        stats["buy_listings"] = (await cursor.fetchone())[0]

        cursor = await self.conn.execute(
            "SELECT municipality, COUNT(*) as cnt FROM properties GROUP BY municipality ORDER BY cnt DESC LIMIT 10"
        )
        stats["by_municipality"] = {row[0]: row[1] for row in await cursor.fetchall()}

        cursor = await self.conn.execute(
            "SELECT AVG(price) FROM properties WHERE listing_type = 'rent'"
        )
        stats["avg_rent_price"] = (await cursor.fetchone())[0]

        cursor = await self.conn.execute(
            "SELECT AVG(price) FROM properties WHERE listing_type = 'buy'"
        )
        stats["avg_buy_price"] = (await cursor.fetchone())[0]

        return stats

    def _row_to_property(self, row: aiosqlite.Row | None) -> Property | None:
        """Convert database row to Property model."""
        if not row:
            return None

        from portugal_property_agent.models import ListingType, PropertySource

        features = row["features"].split(",") if row["features"] else []
        images = row["images"].split(",") if row["images"] else []

        return Property(
            id=row["id"],
            external_id=row["external_id"],
            source=PropertySource(row["source"]),
            url=row["url"],
            title=row["title"],
            address=row["address"],
            municipality=row["municipality"],
            district=row["district"],
            latitude=row["latitude"],
            longitude=row["longitude"],
            listing_type=ListingType(row["listing_type"]),
            property_type=row["property_type"],
            price=row["price"],
            price_per_m2=row["price_per_m2"],
            area_m2=row["area_m2"],
            bedrooms=row["bedrooms"],
            bathrooms=row["bathrooms"],
            floor=row["floor"],
            has_garage=bool(row["has_garage"]),
            has_garden=bool(row["has_garden"]),
            has_pool=bool(row["has_pool"]),
            has_terrace=bool(row["has_terrace"]),
            energy_rating=row["energy_rating"],
            description=row["description"],
            features=features,
            images=images,
            first_seen=row["first_seen"],
            last_seen=row["last_seen"],
            last_price=row["last_price"],
            price_change_pct=row["price_change_pct"],
            opportunity_score=row["opportunity_score"] or 0,
            justification=row["justification"],
        )
