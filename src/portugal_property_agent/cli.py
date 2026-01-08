"""Command-line interface for Portugal Property Agent."""

import asyncio
import logging
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

from portugal_property_agent.agent import PropertyAgent
from portugal_property_agent.config import TARGET_LOCATIONS, get_settings
from portugal_property_agent.models import ListingType
from portugal_property_agent.reports import HTMLReportGenerator
from portugal_property_agent.scheduler import PropertyScheduler

app = typer.Typer(
    name="property-agent",
    help="Portugal Property Monitoring Agent - Find your dream home in North Portugal",
    add_completion=False,
)
console = Console()


def setup_logging(verbose: bool = False) -> None:
    """Configure logging."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )


@app.command()
def scan(
    listing_type: Optional[str] = typer.Option(
        None, "--type", "-t", help="Listing type: rent, buy, or both"
    ),
    locations: Optional[str] = typer.Option(
        None, "--locations", "-l", help="Comma-separated location keys"
    ),
    scrape_mode: str = typer.Option(
        "auto", "--scrape-mode", "-m", help="Scrape mode: apify, direct, or auto"
    ),
    no_notify: bool = typer.Option(
        False, "--no-notify", help="Skip sending notifications"
    ),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Verbose output"),
) -> None:
    """Run a property scan and find opportunities."""
    setup_logging(verbose)

    console.print(Panel.fit(
        "[bold blue]🏠 Portugal Property Agent[/bold blue]\n"
        "Scanning for opportunities in North Portugal...",
        border_style="blue",
    ))

    # Parse listing type
    lt = None
    if listing_type:
        if listing_type.lower() == "rent":
            lt = ListingType.RENT
        elif listing_type.lower() == "buy":
            lt = ListingType.BUY

    # Parse locations
    locs = None
    if locations:
        locs = [loc.strip() for loc in locations.split(",")]

    async def run() -> None:
        agent = PropertyAgent(scrape_mode=scrape_mode)
        await agent.startup()

        try:
            with console.status("[bold green]Scanning properties..."):
                report = await agent.run_scan(
                    listing_type=lt,
                    locations=locs,
                    send_notifications=not no_notify,
                )

            # Display results
            console.print()
            console.print(f"[bold]📊 Scan Complete![/bold]")
            console.print(f"   Total scanned: [cyan]{report.total_properties_scanned}[/cyan]")
            console.print(f"   New listings: [green]{len(report.new_listings)}[/green]")
            console.print(f"   Price drops: [red]{len(report.price_drops)}[/red]")
            console.print(f"   Top opportunities: [yellow]{len(report.top_opportunities)}[/yellow]")

            # Show top opportunities table
            if report.top_opportunities:
                console.print()
                table = Table(title="🏆 Top Opportunities")
                table.add_column("Location", style="cyan")
                table.add_column("Type", style="magenta")
                table.add_column("Price", justify="right", style="green")
                table.add_column("Size", justify="right")
                table.add_column("Beds", justify="center")
                table.add_column("Score", justify="right", style="yellow")

                for prop in report.top_opportunities[:10]:
                    price_str = f"€{prop.price:,.0f}"
                    if prop.listing_type == ListingType.RENT:
                        price_str += "/mo"
                    table.add_row(
                        prop.municipality,
                        prop.listing_type.value.title(),
                        price_str,
                        f"{prop.area_m2:.0f} m²" if prop.area_m2 else "-",
                        str(prop.bedrooms) if prop.bedrooms else "-",
                        f"{prop.opportunity_score:.0f}",
                    )

                console.print(table)

            # Show price drops
            if report.price_drops:
                console.print()
                table = Table(title="📉 Price Drops")
                table.add_column("Location", style="cyan")
                table.add_column("New Price", justify="right", style="green")
                table.add_column("Old Price", justify="right", style="red")
                table.add_column("Change", justify="right")

                for prop in report.price_drops[:5]:
                    change_str = f"{prop.price_change_pct:+.1f}%" if prop.price_change_pct else "-"
                    table.add_row(
                        prop.municipality,
                        f"€{prop.price:,.0f}",
                        f"€{prop.last_price:,.0f}" if prop.last_price else "-",
                        change_str,
                    )

                console.print(table)

        finally:
            await agent.shutdown()

    asyncio.run(run())


@app.command()
def schedule(
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Verbose output"),
) -> None:
    """Start the scheduler for automated scanning."""
    setup_logging(verbose)

    settings = get_settings()
    console.print(Panel.fit(
        "[bold blue]🏠 Portugal Property Agent - Scheduler[/bold blue]\n"
        f"Running automated scans: [cyan]{settings.schedule_cron}[/cyan]\n"
        "Press Ctrl+C to stop",
        border_style="blue",
    ))

    async def run() -> None:
        scheduler = PropertyScheduler()
        await scheduler.run_forever()

    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        console.print("\n[yellow]Scheduler stopped[/yellow]")


@app.command()
def stats(
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Verbose output"),
) -> None:
    """Show database statistics."""
    setup_logging(verbose)

    async def run() -> None:
        agent = PropertyAgent()
        await agent.startup()

        try:
            stats = await agent.get_statistics()

            console.print(Panel.fit(
                "[bold blue]📊 Database Statistics[/bold blue]",
                border_style="blue",
            ))

            console.print(f"\n[bold]Total Properties:[/bold] {stats.get('total_properties', 0)}")
            console.print(f"  • Rentals: {stats.get('rent_listings', 0)}")
            console.print(f"  • For Sale: {stats.get('buy_listings', 0)}")

            if stats.get('avg_rent_price'):
                console.print(f"\n[bold]Average Rent:[/bold] €{stats['avg_rent_price']:,.0f}/month")
            if stats.get('avg_buy_price'):
                console.print(f"[bold]Average Buy:[/bold] €{stats['avg_buy_price']:,.0f}")

            if stats.get('by_municipality'):
                console.print("\n[bold]By Municipality:[/bold]")
                table = Table()
                table.add_column("Location", style="cyan")
                table.add_column("Count", justify="right")

                for loc, count in stats['by_municipality'].items():
                    table.add_row(loc, str(count))

                console.print(table)

        finally:
            await agent.shutdown()

    asyncio.run(run())


@app.command()
def locations() -> None:
    """Show all configured target locations."""
    console.print(Panel.fit(
        "[bold blue]📍 Target Locations[/bold blue]\n"
        "Family-friendly areas in North Portugal",
        border_style="blue",
    ))

    table = Table()
    table.add_column("Key", style="cyan")
    table.add_column("Name")
    table.add_column("District")
    table.add_column("Avg Buy €/m²", justify="right", style="green")
    table.add_column("Avg Rent T3", justify="right", style="yellow")
    table.add_column("Safety", justify="center")
    table.add_column("Family", justify="center")

    for key, loc in TARGET_LOCATIONS.items():
        safety_stars = "⭐" * loc.get("safety_score", 0)
        family_stars = "⭐" * loc.get("family_score", 0)
        table.add_row(
            key,
            loc.get("name", ""),
            loc.get("district", ""),
            f"€{loc.get('avg_price_m2_buy', 0):,}",
            f"€{loc.get('avg_rent_t3', 0):,}",
            safety_stars,
            family_stars,
        )

    console.print(table)


@app.command()
def report(
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Verbose output"),
) -> None:
    """Generate and send daily report."""
    setup_logging(verbose)

    console.print("[bold]Generating and sending daily report...[/bold]")

    async def run() -> None:
        agent = PropertyAgent()
        await agent.startup()

        try:
            await agent.send_daily_report()
            console.print("[green]✓ Daily report sent successfully![/green]")
        except Exception as e:
            console.print(f"[red]✗ Failed to send report: {e}[/red]")
        finally:
            await agent.shutdown()

    asyncio.run(run())


@app.command()
def config() -> None:
    """Show current configuration."""
    settings = get_settings()

    console.print(Panel.fit(
        "[bold blue]⚙️ Current Configuration[/bold blue]",
        border_style="blue",
    ))

    table = Table(show_header=False)
    table.add_column("Setting", style="cyan")
    table.add_column("Value")

    table.add_row("Apify Token", "✓ Configured" if settings.apify_token else "✗ Not set")
    table.add_row("Telegram Bot", "✓ Configured" if settings.telegram_bot_token else "✗ Not set")
    table.add_row("Telegram Chat ID", settings.telegram_chat_id or "Not set")
    table.add_row("SMTP Host", settings.smtp_host)
    table.add_row("SMTP User", settings.smtp_user or "Not set")
    table.add_row("Email Recipients", settings.email_recipients)
    table.add_row("Database Path", str(settings.database_path))
    table.add_row("Schedule", settings.schedule_cron)
    table.add_row("Listing Type", settings.listing_type)
    table.add_row("Min Bedrooms", str(settings.min_bedrooms))
    table.add_row("Max Rent Price", f"€{settings.max_price_rent:,}")
    table.add_row("Max Buy Price", f"€{settings.max_price_buy:,}")

    console.print(table)


@app.command("generate-report")
def generate_report(
    output: str = typer.Option(
        "./reports", "--output", "-o", help="Output directory for HTML report"
    ),
    filename: Optional[str] = typer.Option(
        None, "--filename", "-f", help="Custom filename (default: report_YYYY-MM-DD.html)"
    ),
    open_browser: bool = typer.Option(
        True, "--open/--no-open", help="Open report in browser after generation"
    ),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Verbose output"),
) -> None:
    """Generate a beautiful HTML report from database and save to file."""
    setup_logging(verbose)

    console.print(Panel.fit(
        "[bold blue]📊 Generating HTML Report[/bold blue]\n"
        f"Output directory: [cyan]{output}[/cyan]",
        border_style="blue",
    ))

    async def run() -> Path:
        agent = PropertyAgent()
        await agent.startup()

        try:
            # Get data from database
            from datetime import datetime, timedelta
            
            since = datetime.utcnow() - timedelta(days=7)  # Last week's listings
            new_listings = await agent.db.get_new_listings_since(since)
            price_drops = await agent.db.get_recent_price_drops()
            top_opportunities = await agent.db.get_top_opportunities()
            stats = await agent.db.get_statistics()

            from portugal_property_agent.models import OpportunityReport
            
            report = OpportunityReport(
                total_properties_scanned=stats.get("total_properties", 0),
                new_listings=new_listings,
                price_drops=price_drops,
                top_opportunities=top_opportunities,
                by_location=stats.get("by_municipality", {}),
            )

            # Generate HTML report
            generator = HTMLReportGenerator()
            output_path = generator.save_to_file(
                report,
                output_dir=output,
                filename=filename,
            )
            
            return output_path
        finally:
            await agent.shutdown()

    output_path = asyncio.run(run())
    
    console.print()
    console.print(f"[green]✓ Report generated successfully![/green]")
    console.print(f"  📄 File: [cyan]{output_path}[/cyan]")
    
    if open_browser:
        import webbrowser
        webbrowser.open(f"file://{output_path.absolute()}")
        console.print(f"  🌐 Opened in browser")


@app.command("quick-scan")
def quick_scan(
    location: str = typer.Argument(
        ..., help="Location key to scan (e.g., viana-do-castelo, braga)"
    ),
    listing_type: str = typer.Option(
        "both", "--type", "-t", help="Listing type: rent, buy, or both"
    ),
    save_report: bool = typer.Option(
        False, "--save", "-s", help="Save HTML report to ./reports/"
    ),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Verbose output"),
) -> None:
    """Quick scan a single location and show results."""
    setup_logging(verbose)

    if location not in TARGET_LOCATIONS:
        console.print(f"[red]✗ Unknown location: {location}[/red]")
        console.print("Run 'property-agent locations' to see available locations.")
        raise typer.Exit(1)
    
    loc_info = TARGET_LOCATIONS[location]
    console.print(Panel.fit(
        f"[bold blue]🔍 Quick Scan: {loc_info['name']}[/bold blue]\n"
        f"District: {loc_info['district']} | Region: {loc_info['region']}",
        border_style="blue",
    ))

    # Parse listing type
    lt = None
    if listing_type.lower() == "rent":
        lt = ListingType.RENT
    elif listing_type.lower() == "buy":
        lt = ListingType.BUY

    async def run() -> None:
        agent = PropertyAgent(scrape_mode="direct")  # Use free scraping
        await agent.startup()

        try:
            with console.status(f"[bold green]Scanning {loc_info['name']}..."):
                report = await agent.run_scan(
                    listing_type=lt,
                    locations=[location],
                    send_notifications=False,
                )

            # Display results
            console.print()
            console.print(f"[bold]📊 Scan Complete![/bold]")
            console.print(f"   Total found: [cyan]{report.total_properties_scanned}[/cyan]")
            console.print(f"   New listings: [green]{len(report.new_listings)}[/green]")
            console.print(f"   Top opportunities: [yellow]{len(report.top_opportunities)}[/yellow]")

            # Show top opportunities
            if report.top_opportunities:
                console.print()
                
                # Separate by type
                rent_props = [p for p in report.top_opportunities if p.listing_type == ListingType.RENT]
                buy_props = [p for p in report.top_opportunities if p.listing_type == ListingType.BUY]
                
                if rent_props:
                    table = Table(title="🏘️ Top Rentals")
                    table.add_column("Title", style="cyan", max_width=40)
                    table.add_column("Price", justify="right", style="green")
                    table.add_column("Size", justify="right")
                    table.add_column("Beds", justify="center")
                    table.add_column("Score", justify="right", style="yellow")
                    
                    for prop in rent_props[:5]:
                        table.add_row(
                            prop.title[:40] + "..." if len(prop.title) > 40 else prop.title,
                            f"€{prop.price:,.0f}/mo",
                            f"{prop.area_m2:.0f} m²" if prop.area_m2 else "-",
                            f"T{prop.bedrooms}" if prop.bedrooms else "-",
                            f"{prop.opportunity_score:.0f}",
                        )
                    console.print(table)
                
                if buy_props:
                    console.print()
                    table = Table(title="🏡 Top For Sale")
                    table.add_column("Title", style="cyan", max_width=40)
                    table.add_column("Price", justify="right", style="green")
                    table.add_column("€/m²", justify="right")
                    table.add_column("Beds", justify="center")
                    table.add_column("Score", justify="right", style="yellow")
                    
                    for prop in buy_props[:5]:
                        table.add_row(
                            prop.title[:40] + "..." if len(prop.title) > 40 else prop.title,
                            f"€{prop.price:,.0f}",
                            f"€{prop.price_per_m2:,.0f}" if prop.price_per_m2 else "-",
                            f"T{prop.bedrooms}" if prop.bedrooms else "-",
                            f"{prop.opportunity_score:.0f}",
                        )
                    console.print(table)

            # Save report if requested
            if save_report and report.total_properties_scanned > 0:
                generator = HTMLReportGenerator()
                output_path = generator.save_to_file(
                    report,
                    output_dir="./reports",
                    filename=f"quick_scan_{location}.html",
                )
                console.print()
                console.print(f"[green]✓ Report saved to: {output_path}[/green]")

        finally:
            await agent.shutdown()

    asyncio.run(run())


@app.command("bot")
def bot(
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Verbose output"),
) -> None:
    """Start the interactive Telegram bot."""
    setup_logging(verbose)

    console.print(Panel.fit(
        "[bold blue]🤖 Portugal Property Agent - Telegram Bot[/bold blue]\n"
        "Interactive bot with menus and natural language queries\n"
        "Press Ctrl+C to stop",
        border_style="blue",
    ))

    from portugal_property_agent.notifications.telegram_bot import run_telegram_bot

    try:
        asyncio.run(run_telegram_bot())
    except KeyboardInterrupt:
        console.print("\n[yellow]Bot stopped[/yellow]")


if __name__ == "__main__":
    app()
