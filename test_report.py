#!/usr/bin/env python3
"""Test script for generating and viewing reports.

Usage:
    # Generate mock HTML report and open in browser
    python test_report.py
    
    # Generate PDF (requires weasyprint)
    python test_report.py --pdf
    
    # Test email sending
    python test_report.py --email
"""

import argparse
import asyncio
import subprocess
import sys
from datetime import datetime
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))


def create_mock_properties():
    """Create realistic mock properties for testing."""
    from portugal_property_agent.models import (
        ListingType,
        Property,
        PropertySource,
    )
    
    return [
        # RENT - Hot Deal (Viana do Castelo)
        Property(
            external_id="rent_001",
            source=PropertySource.IDEALISTA,
            url="https://www.idealista.pt/arrendar-casas/viana-do-castelo/com-t3/",
            title="Apartamento T3 renovado com jardim privado",
            municipality="Viana do Castelo",
            district="Viana do Castelo",
            listing_type=ListingType.RENT,
            property_type="apartment",
            price=650,
            area_m2=110,
            bedrooms=3,
            bathrooms=2,
            has_garden=True,
            has_garage=True,
            opportunity_score=85,
        ),
        # RENT - Good Deal (Ponte de Lima)
        Property(
            external_id="rent_002",
            source=PropertySource.CASA_SAPO,
            url="https://casa.sapo.pt/arrendar-apartamentos/viana-do-castelo/?sa=11&or=10",
            title="Moradia T4 com vista para o rio Lima",
            municipality="Ponte de Lima",
            district="Viana do Castelo",
            listing_type=ListingType.RENT,
            property_type="house",
            price=800,
            area_m2=150,
            bedrooms=4,
            bathrooms=2,
            has_garden=True,
            has_terrace=True,
            opportunity_score=72,
        ),
        # RENT - Decent (Barcelos)
        Property(
            external_id="rent_003",
            source=PropertySource.IMOVIRTUAL,
            url="https://www.imovirtual.com/arrendar/apartamento/braga/barcelos/",
            title="Apartamento T2 centro histórico",
            municipality="Barcelos",
            district="Braga",
            listing_type=ListingType.RENT,
            property_type="apartment",
            price=550,
            area_m2=85,
            bedrooms=2,
            bathrooms=1,
            has_terrace=True,
            opportunity_score=58,
        ),
        # BUY - Hot Deal (Vila Real)
        Property(
            external_id="buy_001",
            source=PropertySource.IDEALISTA,
            url="https://www.idealista.pt/comprar-casas/vila-real/com-t4/",
            title="Moradia T4 com piscina e jardim amplo",
            municipality="Vila Real",
            district="Vila Real",
            listing_type=ListingType.BUY,
            property_type="villa",
            price=185000,
            price_per_m2=1156,
            area_m2=160,
            bedrooms=4,
            bathrooms=3,
            has_garden=True,
            has_pool=True,
            has_garage=True,
            opportunity_score=91,
        ),
        # BUY - Good Deal (Guimarães)
        Property(
            external_id="buy_002",
            source=PropertySource.CASA_SAPO,
            url="https://casa.sapo.pt/comprar-apartamentos/braga/?sa=11&or=10",
            title="Apartamento T3 novo com varanda panorâmica",
            municipality="Guimarães",
            district="Braga",
            listing_type=ListingType.BUY,
            property_type="apartment",
            price=165000,
            price_per_m2=1500,
            area_m2=110,
            bedrooms=3,
            bathrooms=2,
            has_terrace=True,
            has_garage=True,
            opportunity_score=68,
        ),
        # BUY - Price Drop (Bragança)
        Property(
            external_id="buy_003",
            source=PropertySource.IDEALISTA,
            url="https://www.idealista.pt/comprar-casas/braganca-distrito/com-t3/",
            title="Moradia geminada T3 zona residencial",
            municipality="Bragança",
            district="Bragança",
            listing_type=ListingType.BUY,
            property_type="house",
            price=125000,
            last_price=145000,
            price_change_pct=-13.8,
            price_per_m2=1042,
            area_m2=120,
            bedrooms=3,
            bathrooms=2,
            has_garden=True,
            opportunity_score=75,
        ),
        # BUY - Budget option (Chaves)
        Property(
            external_id="buy_004",
            source=PropertySource.IMOVIRTUAL,
            url="https://www.imovirtual.com/comprar/casa/vila-real/chaves/",
            title="Quinta rústica com terreno agrícola",
            municipality="Chaves",
            district="Vila Real",
            listing_type=ListingType.BUY,
            property_type="house",
            price=95000,
            price_per_m2=680,
            area_m2=140,
            bedrooms=3,
            bathrooms=1,
            has_garden=True,
            opportunity_score=62,
        ),
    ]


def create_mock_report():
    """Create a mock report with realistic data."""
    from portugal_property_agent.models import ListingType, OpportunityReport
    
    properties = create_mock_properties()
    
    rent_props = [p for p in properties if p.listing_type == ListingType.RENT]
    buy_props = [p for p in properties if p.listing_type == ListingType.BUY]
    price_drops = [p for p in properties if p.price_change_pct and p.price_change_pct < -5]
    hot_deals = [p for p in properties if p.opportunity_score >= 70]
    
    return OpportunityReport(
        generated_at=datetime.now(),
        total_properties_scanned=156,
        new_listings=properties,
        price_drops=price_drops,
        top_opportunities=hot_deals,
        by_location={
            "Viana do Castelo": 45,
            "Ponte de Lima": 23,
            "Barcelos": 31,
            "Vila Real": 28,
            "Guimarães": 18,
            "Bragança": 11,
        },
        by_listing_type={
            "rent": len(rent_props),
            "buy": len(buy_props),
        },
    )


def generate_html_report() -> Path:
    """Generate HTML report and return path."""
    from portugal_property_agent.reports.html_generator import HTMLReportGenerator
    
    report = create_mock_report()
    generator = HTMLReportGenerator()
    html = generator.generate(report)
    
    # Save to reports directory
    reports_dir = Path(__file__).parent / "reports"
    reports_dir.mkdir(exist_ok=True)
    
    timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    report_path = reports_dir / f"test_report_{timestamp}.html"
    report_path.write_text(html, encoding="utf-8")
    
    print(f"✅ HTML report generated: {report_path}")
    return report_path


def generate_pdf_report(html_path: Path) -> Path | None:
    """Convert HTML to PDF using weasyprint."""
    try:
        from weasyprint import HTML
        
        pdf_path = html_path.with_suffix(".pdf")
        HTML(filename=str(html_path)).write_pdf(str(pdf_path))
        print(f"✅ PDF report generated: {pdf_path}")
        return pdf_path
    except ImportError:
        print("❌ weasyprint not installed. Install with: pip install weasyprint")
        return None


def open_file(path: Path):
    """Open file with default application."""
    import platform
    
    system = platform.system()
    try:
        if system == "Darwin":  # macOS
            subprocess.run(["open", str(path)])
        elif system == "Windows":
            subprocess.run(["start", "", str(path)], shell=True)
        else:  # Linux
            subprocess.run(["xdg-open", str(path)])
        print(f"📂 Opened: {path}")
    except Exception as e:
        print(f"⚠️  Could not open file automatically: {e}")
        print(f"   Manual path: {path}")


async def test_email():
    """Test email sending with mock data via Gmail SMTP."""
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).parent / ".env")
    
    from portugal_property_agent.config import get_settings
    from portugal_property_agent.notifications.email import EmailNotifier
    
    settings = get_settings()
    
    print(f"\n📧 Testing email via Gmail SMTP")
    print(f"   To: {settings.email_recipients_list}")
    print(f"   From: {settings.email_from}")
    print(f"   SMTP: {settings.smtp_host}:{settings.smtp_port}")
    
    if not settings.smtp_user or not settings.smtp_password:
        print("\n❌ SMTP not configured! Edit .env file.")
        return False
    
    print(f"   User: {settings.smtp_user}")
    
    notifier = EmailNotifier(settings)
    report = create_mock_report()
    
    print("\n📤 Sending test email...")
    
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


def main():
    parser = argparse.ArgumentParser(
        description="Generate and test Portugal Property Agent reports"
    )
    parser.add_argument("--pdf", action="store_true", help="Also generate PDF")
    parser.add_argument("--email", action="store_true", help="Test email sending")
    parser.add_argument("--no-open", action="store_true", help="Don't open file automatically")
    
    args = parser.parse_args()
    
    if args.email:
        asyncio.run(test_email())
        return
    
    # Generate HTML
    html_path = generate_html_report()
    
    # Generate PDF if requested
    if args.pdf:
        pdf_path = generate_pdf_report(html_path)
        if pdf_path and not args.no_open:
            open_file(pdf_path)
            return
    
    # Open HTML
    if not args.no_open:
        open_file(html_path)


if __name__ == "__main__":
    main()
