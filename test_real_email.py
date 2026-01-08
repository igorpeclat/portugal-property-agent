#!/usr/bin/env python3
"""Test email with REAL properties from database.

Usage:
    python test_real_email.py          # Generate HTML report with real data
    python test_real_email.py --email  # Send email with real data
    python test_real_email.py --check  # Check URL validity
"""

import argparse
import asyncio
import sys
from datetime import datetime, timedelta
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))


async def load_real_properties():
    """Load properties from the real database."""
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).parent / ".env")
    
    from portugal_property_agent.config import get_settings
    from portugal_property_agent.storage.database import Database
    
    settings = get_settings()
    db = Database(settings)
    await db.connect()
    
    try:
        # Get top opportunities
        top_props = await db.get_top_opportunities(limit=30)
        print(f"Loaded {len(top_props)} top opportunities from database")
        
        # Get price drops
        price_drops = await db.get_recent_price_drops(min_drop_pct=-5.0)
        print(f"Loaded {len(price_drops)} price drops")
        
        # Get new listings (last 7 days)
        since = datetime.utcnow() - timedelta(days=7)
        new_listings = await db.get_new_listings_since(since)
        print(f"Loaded {len(new_listings)} new listings from last 7 days")
        
        # Get stats
        stats = await db.get_statistics()
        print(f"\nDatabase stats:")
        print(f"  Total properties: {stats['total_properties']}")
        print(f"  Rentals: {stats['rent_listings']}")
        print(f"  For sale: {stats['buy_listings']}")
        
        return top_props, price_drops, new_listings, stats
        
    finally:
        await db.close()


async def create_real_report():
    """Create report with real data."""
    from portugal_property_agent.models import OpportunityReport
    from portugal_property_agent.utils.filters import PropertyFilter
    
    top_props, price_drops, new_listings, stats = await load_real_properties()
    
    # Apply filters to remove garages, offices, rooms, etc.
    prop_filter = PropertyFilter()
    top_props = prop_filter.filter_properties(top_props)
    price_drops = prop_filter.filter_properties(price_drops)
    new_listings = prop_filter.filter_properties(new_listings)
    
    return OpportunityReport(
        generated_at=datetime.now(),
        total_properties_scanned=stats['total_properties'],
        new_listings=new_listings,
        price_drops=price_drops,
        top_opportunities=top_props,
        by_location=stats.get('by_municipality', {}),
        by_listing_type={
            "rent": stats['rent_listings'],
            "buy": stats['buy_listings'],
        },
    )


def generate_html_report() -> Path:
    """Generate HTML report with real data."""
    from portugal_property_agent.reports.html_generator import HTMLReportGenerator
    
    report = asyncio.run(create_real_report())
    generator = HTMLReportGenerator()
    html = generator.generate(report)
    
    # Save to reports directory
    reports_dir = Path(__file__).parent / "reports"
    reports_dir.mkdir(exist_ok=True)
    
    timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    report_path = reports_dir / f"real_report_{timestamp}.html"
    report_path.write_text(html, encoding="utf-8")
    
    print(f"\n✅ HTML report generated: {report_path}")
    return report_path


async def check_urls():
    """Check if URLs in database are valid."""
    import aiohttp
    
    top_props, _, _, _ = await load_real_properties()
    
    print(f"\n🔍 Checking URLs for top {min(10, len(top_props))} properties...")
    
    async with aiohttp.ClientSession() as session:
        for prop in top_props[:10]:
            try:
                # Just do a HEAD request to check if URL exists
                async with session.head(prop.url, timeout=aiohttp.ClientTimeout(total=10), allow_redirects=True) as resp:
                    status = "✅" if resp.status == 200 else f"⚠️ {resp.status}"
                    print(f"  {status} {prop.title[:50]}...")
                    print(f"      URL: {prop.url}")
            except Exception as e:
                print(f"  ❌ {prop.title[:50]}...")
                print(f"      URL: {prop.url}")
                print(f"      Error: {e}")


async def test_email():
    """Send test email with real data."""
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).parent / ".env")
    
    from portugal_property_agent.config import get_settings
    from portugal_property_agent.notifications.email import EmailNotifier
    
    settings = get_settings()
    
    print(f"\n📧 Sending email with REAL property data")
    print(f"   To: {settings.email_recipients_list}")
    print(f"   From: {settings.email_from}")
    
    notifier = EmailNotifier(settings)
    report = await create_real_report()
    
    print(f"\n📊 Report contains:")
    print(f"   - {len(report.top_opportunities)} top opportunities")
    print(f"   - {len(report.price_drops)} price drops")
    print(f"   - {len(report.new_listings)} new listings")
    
    # Show sample URLs
    print(f"\n🔗 Sample URLs in report:")
    for prop in report.top_opportunities[:3]:
        print(f"   - {prop.url}")
    
    print("\n📤 Sending...")
    
    try:
        success = await notifier.send_daily_report(report)
        if success:
            print("✅ Email sent successfully!")
            return True
        else:
            print("❌ Failed to send email")
            return False
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return False


def open_file(path: Path):
    """Open file with default application."""
    import platform
    import subprocess
    
    system = platform.system()
    try:
        if system == "Darwin":
            subprocess.run(["open", str(path)])
        elif system == "Windows":
            subprocess.run(["start", "", str(path)], shell=True)
        else:
            subprocess.run(["xdg-open", str(path)])
        print(f"📂 Opened: {path}")
    except Exception as e:
        print(f"⚠️  Could not open file automatically: {e}")


def main():
    parser = argparse.ArgumentParser(
        description="Test Portugal Property Agent with REAL database data"
    )
    parser.add_argument("--email", action="store_true", help="Send test email with real data")
    parser.add_argument("--check", action="store_true", help="Check URL validity")
    parser.add_argument("--no-open", action="store_true", help="Don't open file automatically")
    
    args = parser.parse_args()
    
    if args.check:
        asyncio.run(check_urls())
        return
    
    if args.email:
        asyncio.run(test_email())
        return
    
    # Generate HTML with real data
    html_path = generate_html_report()
    
    if not args.no_open:
        open_file(html_path)


if __name__ == "__main__":
    main()
