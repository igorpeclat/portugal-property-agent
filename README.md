# 🏠 Portugal Property Agent

Automated real estate monitoring agent for finding opportunities in **North Portugal** - perfect for families looking for affordable, safe, and family-friendly areas away from major cities.

## 🎯 Features

- **Multi-Source Scraping**: Pulls listings from Idealista (Portugal's largest platform) and OLX
- **Smart Scoring**: Ranks properties based on price vs market, family features, safety, location
- **Price Tracking**: Detects price drops and alerts you immediately
- **Dual Notifications**: Telegram for instant alerts + Email for daily summaries
- **Automated Scheduling**: Runs every 6 hours (configurable) to catch new opportunities
- **Family Focus**: Prioritizes areas with good schools, healthcare, and safety

## 📍 Target Areas

| Area | Why It's Great | Avg. Rent (T3) | Safety |
|------|----------------|----------------|--------|
| **Viana do Castelo** | Coastal, beaches, parks | €500-700 | ⭐⭐⭐⭐⭐ |
| **Ponte de Lima** | Portugal's oldest town, "Garden Town" | €450-650 | ⭐⭐⭐⭐⭐ |
| **Barcelos** | Affordable, vibrant community | €750-950 | ⭐⭐⭐⭐⭐ |
| **Braga (Outskirts)** | Best schools (CLIB), modern | €900-1,200 | ⭐⭐⭐⭐ |
| **Vila Real** | Mountain life, affordable | €400-600 | ⭐⭐⭐⭐⭐ |
| **Bragança** | Most affordable in Portugal | €350-500 | ⭐⭐⭐⭐⭐ |

## 🚀 Quick Start

### 1. Installation

```bash
# Clone or navigate to the project
cd portugal-property-agent

# Create virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
pip install -e .
```

### 2. Configuration

Copy the example environment file and configure:

```bash
cp .env.example .env
```

Edit `.env` with your credentials:

```env
# Required: Apify API Token
# Get from: https://console.apify.com/account/integrations
APIFY_TOKEN=your_apify_token_here

# Required: Telegram Bot (create via @BotFather on Telegram)
TELEGRAM_BOT_TOKEN=your_telegram_bot_token
TELEGRAM_CHAT_ID=your_chat_id  # Get from @userinfobot

# Required: Email Configuration (Gmail App Password recommended)
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your_email@gmail.com
SMTP_PASSWORD=your_app_password  # Generate at https://myaccount.google.com/apppasswords
EMAIL_FROM=Portugal Property Agent <your_email@gmail.com>
EMAIL_RECIPIENTS=igor.peclat@gmail.com,vapeclat@gmail.com

# Optional: Customize search
MAX_PRICE_RENT=1500
MAX_PRICE_BUY=400000
MIN_BEDROOMS=2
```

### 3. Run

```bash
# Single scan
property-agent scan

# Start automated scheduler (runs every 6 hours)
property-agent schedule

# View statistics
property-agent stats

# See all target locations
property-agent locations

# Send a manual daily report
property-agent report

# Check your configuration
property-agent config
```

## 📊 How Scoring Works

Properties are scored 0-100 based on:

| Factor | Points | Description |
|--------|--------|-------------|
| **Location** | 0-25 | Safety rating + Family score + Target area bonus |
| **Price vs Market** | 0-30 | Below market average = more points |
| **Price Change** | 0-15 | Recent price drops get bonus |
| **Family Features** | 0-20 | Bedrooms, garden, garage, terrace |
| **Value** | 0-10 | Size and price per m² |

**Score Categories:**
- 🔥 **70-100**: HOT DEAL - Act fast!
- ⭐ **50-69**: Great Opportunity
- 👍 **30-49**: Good Option
- 📋 **15-29**: Worth Checking
- 📝 **0-14**: Listed

## 📱 Notifications

### Telegram
- **Hot deals** (score ≥ 70): Instant notification
- **Price drops** (> 5%): Instant notification
- **Daily summary**: Sent at 9 AM

### Email
- **Beautiful HTML reports** with property cards
- Sent to: `igor.peclat@gmail.com`, `vapeclat@gmail.com`
- Includes: Top opportunities, price drops, new listings

## 🛠️ Development

```bash
# Install dev dependencies
pip install -e ".[dev]"

# Run linter
ruff check src/

# Run type checker
mypy src/

# Run tests
pytest
```

## 📁 Project Structure

```
portugal-property-agent/
├── src/portugal_property_agent/
│   ├── __init__.py
│   ├── agent.py          # Main orchestrator
│   ├── cli.py            # Command-line interface
│   ├── config.py         # Settings & target locations
│   ├── models.py         # Data models (Property, Alert, etc.)
│   ├── scheduler.py      # APScheduler integration
│   ├── scrapers/
│   │   ├── base.py       # Base scraper class
│   │   ├── idealista.py  # Idealista scraper
│   │   ├── imovirtual.py # Imovirtual scraper
│   │   └── olx.py        # OLX scraper
│   ├── storage/
│   │   └── database.py   # SQLite persistence
│   ├── notifications/
│   │   ├── telegram.py   # Telegram bot
│   │   └── email.py      # Email with HTML templates
│   └── utils/
│       └── scoring.py    # Opportunity scoring
├── pyproject.toml
├── .env.example
└── README.md
```

## 💰 Costs

- **Apify**: ~$0.30 per 1,000 results (first $5/month free)
- **Telegram**: Free
- **Email (Gmail)**: Free (with App Password)

Typical monthly cost for daily scans: **< $5**

## 📝 License

MIT License - Use freely for your house hunting!

---

Built with ❤️ for families moving to Portugal 🇵🇹
