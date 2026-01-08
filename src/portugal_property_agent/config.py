"""Configuration and settings for Portugal Property Agent."""

from pathlib import Path
from typing import Literal

from pydantic import EmailStr, Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).parent.parent.parent / ".env")


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=Path(__file__).parent.parent.parent / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Apify Configuration
    apify_token: str = Field(default="", description="Apify API token")

    # Telegram Configuration
    telegram_bot_token: str = Field(default="", description="Telegram bot token")
    telegram_chat_id: str = Field(default="", description="Telegram chat ID for notifications")

    # Resend API (recommended for email)
    resend_api_key: str = Field(default="", description="Resend API key")
    
    # Email Configuration (legacy SMTP)
    smtp_host: str = Field(default="smtp.gmail.com", description="SMTP server host")
    smtp_port: int = Field(default=587, description="SMTP server port")
    smtp_user: str = Field(default="", description="SMTP username")
    smtp_password: str = Field(default="", description="SMTP password (use app password for Gmail)")
    email_from: str = Field(
        default="Portugal Property Agent <noreply@example.com>",
        description="From address for emails",
    )
    email_recipients: str = Field(
        default="igor.peclat@gmail.com,vapeclat@gmail.com,igorptarasiuk@gmail.com",
        description="Comma-separated list of email recipients",
    )

    # Database Configuration
    database_path: Path = Field(
        default=Path("./data/properties.db"),
        description="Path to SQLite database",
    )

    # MongoDB Configuration (for multi-tenant production)
    mongodb_uri: str = Field(
        default="",
        description="MongoDB connection URI (e.g., mongodb+srv://...@cluster.mongodb.net/)",
    )
    mongodb_database: str = Field(
        default="portugal_property_agent",
        description="MongoDB database name",
    )

    # Scheduler Configuration
    schedule_cron: str = Field(
        default="0 */6 * * *",
        description="Cron expression for scheduled runs",
    )

    # Search Configuration
    listing_type: Literal["rent", "buy", "both"] = Field(
        default="both",
        description="Type of listings to search for",
    )
    min_bedrooms: int = Field(default=2, description="Minimum number of bedrooms")
    max_bedrooms: int = Field(default=5, description="Maximum number of bedrooms")
    min_price: int = Field(default=0, description="Minimum price (EUR)")
    max_price_rent: int = Field(default=1000, description="Maximum rent price (EUR/month)")
    max_price_buy: int = Field(default=300000, description="Maximum buy price (EUR)")
    min_area_m2: int = Field(default=70, description="Minimum area in m²")

    # Scoring Configuration
    scoring_method: Literal["rules", "llm"] = Field(
        default="rules",
        description="Scoring method to use: 'rules' or 'llm'",
    )
    ollama_model: str = Field(
        default="llama2",
        description="Ollama model to use for scoring",
    )
    ollama_api_url: str = Field(
        default="http://localhost:11434",
        description="Ollama API URL",
    )

    @property
    def email_recipients_list(self) -> list[str]:
        """Parse email recipients into a list."""
        return [email.strip() for email in self.email_recipients.split(",") if email.strip()]


# Target locations in Portugal (family-friendly, away from Porto/Lisbon city centers)
TARGET_LOCATIONS = {
    # ===========================================
    # NORTH PORTUGAL - Viana do Castelo District
    # ===========================================
    "viana-do-castelo": {
        "name": "Viana do Castelo",
        "district": "Viana do Castelo",
        "region": "north",
        "avg_price_m2_buy": 2760,
        "avg_rent_t3": 600,
        "safety_score": 5,  # 1-5, excellent
        "family_score": 5,
        "description": "Coastal city, excellent schools, safe",
    },
    "ponte-de-lima": {
        "name": "Ponte de Lima",
        "district": "Viana do Castelo",
        "region": "north",
        "avg_price_m2_buy": 1800,
        "avg_rent_t3": 550,
        "safety_score": 5,
        "family_score": 5,
        "description": "Historic town, very peaceful, Portugal's oldest",
    },
    "caminha": {
        "name": "Caminha",
        "district": "Viana do Castelo",
        "region": "north",
        "avg_price_m2_buy": 2200,
        "avg_rent_t3": 650,
        "safety_score": 5,
        "family_score": 4,
        "description": "Beach town near Spain border",
    },
    "arcos-de-valdevez": {
        "name": "Arcos de Valdevez",
        "district": "Viana do Castelo",
        "region": "north",
        "avg_price_m2_buy": 1500,
        "avg_rent_t3": 450,
        "safety_score": 5,
        "family_score": 4,
        "description": "Mountain town, very affordable",
    },
    # ===========================================
    # NORTH PORTUGAL - Braga District
    # ===========================================
    "barcelos": {
        "name": "Barcelos",
        "district": "Braga",
        "region": "north",
        "avg_price_m2_buy": 1500,
        "avg_rent_t3": 700,
        "safety_score": 5,
        "family_score": 5,
        "description": "Famous for handicrafts, good schools",
    },
    "guimaraes": {
        "name": "Guimarães",
        "district": "Braga",
        "region": "north",
        "avg_price_m2_buy": 1800,
        "avg_rent_t3": 750,
        "safety_score": 4,
        "family_score": 5,
        "description": "UNESCO Heritage, birthplace of Portugal",
    },
    "braga": {
        "name": "Braga",
        "district": "Braga",
        "region": "north",
        "avg_price_m2_buy": 2200,
        "avg_rent_t3": 800,
        "safety_score": 4,
        "family_score": 5,
        "description": "University city, excellent healthcare & schools",
    },
    "vila-verde": {
        "name": "Vila Verde",
        "district": "Braga",
        "region": "north",
        "avg_price_m2_buy": 1400,
        "avg_rent_t3": 550,
        "safety_score": 5,
        "family_score": 4,
        "description": "Rural, very affordable, close to Braga",
    },
    "esposende": {
        "name": "Esposende",
        "district": "Braga",
        "region": "north",
        "avg_price_m2_buy": 2000,
        "avg_rent_t3": 700,
        "safety_score": 5,
        "family_score": 4,
        "description": "Coastal, beaches, calm atmosphere",
    },
    # ===========================================
    # NORTH PORTUGAL - Vila Real & Bragança
    # ===========================================
    "vila-real": {
        "name": "Vila Real",
        "district": "Vila Real",
        "region": "north",
        "avg_price_m2_buy": 1200,
        "avg_rent_t3": 500,
        "safety_score": 5,
        "family_score": 4,
        "description": "Douro Valley gateway, university city",
    },
    "chaves": {
        "name": "Chaves",
        "district": "Vila Real",
        "region": "north",
        "avg_price_m2_buy": 1000,
        "avg_rent_t3": 400,
        "safety_score": 5,
        "family_score": 3,
        "description": "Thermal spa town, very affordable",
    },
    "braganca": {
        "name": "Bragança",
        "district": "Bragança",
        "region": "north",
        "avg_price_m2_buy": 900,
        "avg_rent_t3": 400,
        "safety_score": 5,
        "family_score": 3,
        "description": "Most affordable, nature paradise",
    },
    "mirandela": {
        "name": "Mirandela",
        "district": "Bragança",
        "region": "north",
        "avg_price_m2_buy": 800,
        "avg_rent_t3": 350,
        "safety_score": 5,
        "family_score": 3,
        "description": "Wine region, extremely affordable",
    },
    # ===========================================
    # CENTRAL PORTUGAL - Silver Coast & Leiria
    # ===========================================
    "leiria": {
        "name": "Leiria",
        "district": "Leiria",
        "region": "center",
        "avg_price_m2_buy": 1600,
        "avg_rent_t3": 650,
        "safety_score": 5,
        "family_score": 5,
        "description": "Top ranked schools, between Lisbon & Porto",
    },
    "caldas-da-rainha": {
        "name": "Caldas da Rainha",
        "district": "Leiria",
        "region": "center",
        "avg_price_m2_buy": 1800,
        "avg_rent_t3": 600,
        "safety_score": 5,
        "family_score": 4,
        "description": "Spa town, great healthcare, Silver Coast",
    },
    "marinha-grande": {
        "name": "Marinha Grande",
        "district": "Leiria",
        "region": "center",
        "avg_price_m2_buy": 1400,
        "avg_rent_t3": 550,
        "safety_score": 5,
        "family_score": 4,
        "description": "Industrial town, affordable, near beaches",
    },
    "pombal": {
        "name": "Pombal",
        "district": "Leiria",
        "region": "center",
        "avg_price_m2_buy": 1200,
        "avg_rent_t3": 500,
        "safety_score": 5,
        "family_score": 4,
        "description": "Strategic location, very affordable",
    },
    # ===========================================
    # CENTRAL PORTUGAL - Coimbra District
    # ===========================================
    "coimbra": {
        "name": "Coimbra",
        "district": "Coimbra",
        "region": "center",
        "avg_price_m2_buy": 1800,
        "avg_rent_t3": 600,
        "safety_score": 5,
        "family_score": 5,
        "description": "University city, excellent healthcare & schools",
    },
    "figueira-da-foz": {
        "name": "Figueira da Foz",
        "district": "Coimbra",
        "region": "center",
        "avg_price_m2_buy": 1600,
        "avg_rent_t3": 550,
        "safety_score": 5,
        "family_score": 4,
        "description": "Beach resort, family-friendly",
    },
    "cantanhede": {
        "name": "Cantanhede",
        "district": "Coimbra",
        "region": "center",
        "avg_price_m2_buy": 1100,
        "avg_rent_t3": 450,
        "safety_score": 5,
        "family_score": 4,
        "description": "Wine region, rural, affordable",
    },
    # ===========================================
    # CENTRAL PORTUGAL - Aveiro District
    # ===========================================
    "aveiro": {
        "name": "Aveiro",
        "district": "Aveiro",
        "region": "center",
        "avg_price_m2_buy": 2000,
        "avg_rent_t3": 700,
        "safety_score": 5,
        "family_score": 5,
        "description": "'Venice of Portugal', university city, beaches",
    },
    "ilhavo": {
        "name": "Ílhavo",
        "district": "Aveiro",
        "region": "center",
        "avg_price_m2_buy": 1800,
        "avg_rent_t3": 600,
        "safety_score": 5,
        "family_score": 4,
        "description": "Coastal, beaches, close to Aveiro",
    },
    "ovar": {
        "name": "Ovar",
        "district": "Aveiro",
        "region": "center",
        "avg_price_m2_buy": 1500,
        "avg_rent_t3": 550,
        "safety_score": 5,
        "family_score": 4,
        "description": "Lagoon area, nature, affordable",
    },
    # ===========================================
    # LISBON SURROUNDINGS (Not city center)
    # ===========================================
    "loures": {
        "name": "Loures",
        "district": "Lisboa",
        "region": "lisbon-area",
        "avg_price_m2_buy": 2500,
        "avg_rent_t3": 900,
        "safety_score": 4,
        "family_score": 4,
        "description": "Greater Lisbon, good transport, affordable vs city center",
    },
    "torres-vedras": {
        "name": "Torres Vedras",
        "district": "Lisboa",
        "region": "lisbon-area",
        "avg_price_m2_buy": 1800,
        "avg_rent_t3": 650,
        "safety_score": 5,
        "family_score": 5,
        "description": "1h from Lisbon, wine region, beaches, very affordable",
    },
    "mafra": {
        "name": "Mafra",
        "district": "Lisboa",
        "region": "lisbon-area",
        "avg_price_m2_buy": 2000,
        "avg_rent_t3": 700,
        "safety_score": 5,
        "family_score": 5,
        "description": "Near Ericeira beaches, historic palace, 45min to Lisbon",
    },
    "alenquer": {
        "name": "Alenquer",
        "district": "Lisboa",
        "region": "lisbon-area",
        "avg_price_m2_buy": 1500,
        "avg_rent_t3": 550,
        "safety_score": 5,
        "family_score": 4,
        "description": "Wine region, very affordable, 45min to Lisbon",
    },
    "sobral-de-monte-agraco": {
        "name": "Sobral de Monte Agraço",
        "district": "Lisboa",
        "region": "lisbon-area",
        "avg_price_m2_buy": 1400,
        "avg_rent_t3": 500,
        "safety_score": 5,
        "family_score": 4,
        "description": "Rural, very affordable, 50min to Lisbon",
    },
    "palmela": {
        "name": "Palmela",
        "district": "Setúbal",
        "region": "lisbon-area",
        "avg_price_m2_buy": 2200,
        "avg_rent_t3": 750,
        "safety_score": 5,
        "family_score": 5,
        "description": "Wine region, 3 international schools nearby",
    },
    "setubal": {
        "name": "Setúbal",
        "district": "Setúbal",
        "region": "lisbon-area",
        "avg_price_m2_buy": 2000,
        "avg_rent_t3": 700,
        "safety_score": 4,
        "family_score": 4,
        "description": "Port city, Arrábida nature park, beaches",
    },
    "sesimbra": {
        "name": "Sesimbra",
        "district": "Setúbal",
        "region": "lisbon-area",
        "avg_price_m2_buy": 2500,
        "avg_rent_t3": 800,
        "safety_score": 5,
        "family_score": 4,
        "description": "Beach town, fishing village charm",
    },
    "alcochete": {
        "name": "Alcochete",
        "district": "Setúbal",
        "region": "lisbon-area",
        "avg_price_m2_buy": 2300,
        "avg_rent_t3": 750,
        "safety_score": 5,
        "family_score": 4,
        "description": "Riverside, nature reserve, 30min to Lisbon",
    },
    "montijo": {
        "name": "Montijo",
        "district": "Setúbal",
        "region": "lisbon-area",
        "avg_price_m2_buy": 2000,
        "avg_rent_t3": 700,
        "safety_score": 4,
        "family_score": 4,
        "description": "Growing area, good transport to Lisbon",
    },
    # ===========================================
    # ALENTEJO (Very affordable, peaceful)
    # ===========================================
    "evora": {
        "name": "Évora",
        "district": "Évora",
        "region": "alentejo",
        "avg_price_m2_buy": 1500,
        "avg_rent_t3": 550,
        "safety_score": 5,
        "family_score": 4,
        "description": "UNESCO Heritage, university city, peaceful",
    },
    "beja": {
        "name": "Beja",
        "district": "Beja",
        "region": "alentejo",
        "avg_price_m2_buy": 1000,
        "avg_rent_t3": 400,
        "safety_score": 5,
        "family_score": 3,
        "description": "Very affordable, hot summers, rural",
    },
    "portalegre": {
        "name": "Portalegre",
        "district": "Portalegre",
        "region": "alentejo",
        "avg_price_m2_buy": 900,
        "avg_rent_t3": 350,
        "safety_score": 5,
        "family_score": 3,
        "description": "Mountain town, Serra de São Mamede, very affordable",
    },
    # ===========================================
    # ALGARVE (Family-friendly areas, not tourist hotspots)
    # ===========================================
    "loulé": {
        "name": "Loulé",
        "district": "Faro",
        "region": "algarve",
        "avg_price_m2_buy": 2800,
        "avg_rent_t3": 800,
        "safety_score": 5,
        "family_score": 4,
        "description": "Inland Algarve, traditional, good schools",
    },
    "silves": {
        "name": "Silves",
        "district": "Faro",
        "region": "algarve",
        "avg_price_m2_buy": 2200,
        "avg_rent_t3": 700,
        "safety_score": 5,
        "family_score": 4,
        "description": "Historic, inland, more affordable Algarve",
    },
    "tavira": {
        "name": "Tavira",
        "district": "Faro",
        "region": "algarve",
        "avg_price_m2_buy": 2500,
        "avg_rent_t3": 750,
        "safety_score": 5,
        "family_score": 4,
        "description": "Beautiful town, less touristy, eastern Algarve",
    },
    "sao-bras-de-alportel": {
        "name": "São Brás de Alportel",
        "district": "Faro",
        "region": "algarve",
        "avg_price_m2_buy": 2000,
        "avg_rent_t3": 650,
        "safety_score": 5,
        "family_score": 4,
        "description": "Inland, peaceful, great climate",
    },
    # ===========================================
    # MADEIRA (Island life)
    # ===========================================
    "funchal": {
        "name": "Funchal",
        "district": "Madeira",
        "region": "madeira",
        "avg_price_m2_buy": 2500,
        "avg_rent_t3": 750,
        "safety_score": 5,
        "family_score": 5,
        "description": "#1 in Europe for families (study), year-round mild weather",
    },
}

# Apify Actor IDs for Portuguese real estate scrapers
APIFY_ACTORS = {
    "idealista_portugal": "dadhalfdev/idealista-portugal-scraper",
    "idealista_general": "igolaizola/idealista-scraper",
    "imovirtual": "apify/imovirtual-scraper",  # May need to find exact actor ID
}


def get_settings() -> Settings:
    """Get application settings singleton."""
    settings = Settings()
    return settings
