"""HTML Report Generator for property reports.

Generates beautiful HTML reports with separate RENT and BUY sections,
suitable for both local viewing and email delivery.
"""

import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from jinja2 import Template

from portugal_property_agent.models import ListingType, OpportunityReport, Property
from portugal_property_agent.utils.scoring import OpportunityScorer

logger = logging.getLogger(__name__)


# Beautiful HTML template with separate RENT/BUY sections
HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Portugal Property Report - {{ report_date }}</title>
    <style>
        :root {
            --primary: #667eea;
            --primary-dark: #5a67d8;
            --secondary: #764ba2;
            --success: #48bb78;
            --warning: #ecc94b;
            --danger: #f56565;
            --hot: #ff6b6b;
            --rent-color: #38b2ac;
            --buy-color: #9f7aea;
            --text: #2d3748;
            --text-light: #718096;
            --bg: #f7fafc;
            --card-bg: #ffffff;
            --border: #e2e8f0;
        }
        
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            line-height: 1.6;
            color: var(--text);
            background: var(--bg);
            padding: 0;
            margin: 0;
        }
        
        .container {
            max-width: 1200px;
            margin: 0 auto;
            padding: 20px;
        }
        
        /* Header */
        .header {
            background: linear-gradient(135deg, var(--primary) 0%, var(--secondary) 100%);
            color: white;
            padding: 40px 30px;
            border-radius: 16px;
            margin-bottom: 30px;
            box-shadow: 0 10px 30px rgba(102, 126, 234, 0.3);
        }
        
        .header h1 {
            font-size: 2.5em;
            font-weight: 700;
            margin-bottom: 10px;
        }
        
        .header .subtitle {
            font-size: 1.1em;
            opacity: 0.9;
        }
        
        .header .date {
            margin-top: 20px;
            padding: 10px 20px;
            background: rgba(255,255,255,0.15);
            border-radius: 8px;
            display: inline-block;
        }
        
        /* Stats Grid */
        .stats-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 20px;
            margin: 30px 0;
        }
        
        .stat-card {
            background: var(--card-bg);
            padding: 25px;
            border-radius: 12px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.05);
            text-align: center;
            border-top: 4px solid var(--primary);
            transition: transform 0.2s;
        }
        
        .stat-card:hover {
            transform: translateY(-5px);
        }
        
        .stat-card.rent {
            border-top-color: var(--rent-color);
        }
        
        .stat-card.buy {
            border-top-color: var(--buy-color);
        }
        
        .stat-number {
            font-size: 2.5em;
            font-weight: 700;
            color: var(--primary);
        }
        
        .stat-card.rent .stat-number { color: var(--rent-color); }
        .stat-card.buy .stat-number { color: var(--buy-color); }
        
        .stat-label {
            font-size: 0.9em;
            color: var(--text-light);
            margin-top: 5px;
        }
        
        /* Section Headers */
        .section {
            margin: 40px 0;
        }
        
        .section-header {
            display: flex;
            align-items: center;
            gap: 15px;
            margin-bottom: 25px;
            padding-bottom: 15px;
            border-bottom: 3px solid var(--border);
        }
        
        .section-header.rent {
            border-bottom-color: var(--rent-color);
        }
        
        .section-header.buy {
            border-bottom-color: var(--buy-color);
        }
        
        .section-header h2 {
            font-size: 1.8em;
            font-weight: 600;
        }
        
        .section-badge {
            padding: 6px 16px;
            border-radius: 20px;
            font-size: 0.85em;
            font-weight: 600;
        }
        
        .section-badge.rent {
            background: var(--rent-color);
            color: white;
        }
        
        .section-badge.buy {
            background: var(--buy-color);
            color: white;
        }
        
        /* Property Cards */
        .property-grid {
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(350px, 1fr));
            gap: 25px;
        }
        
        .property-card {
            background: var(--card-bg);
            border-radius: 16px;
            overflow: hidden;
            box-shadow: 0 4px 15px rgba(0,0,0,0.08);
            transition: all 0.3s;
            border: 1px solid var(--border);
        }
        
        .property-card:hover {
            transform: translateY(-5px);
            box-shadow: 0 8px 25px rgba(0,0,0,0.12);
        }
        
        .property-card.hot {
            border: 2px solid var(--hot);
            background: linear-gradient(to bottom, #fff5f5 0%, var(--card-bg) 100%);
        }
        
        .property-card.great {
            border: 2px solid var(--warning);
            background: linear-gradient(to bottom, #fffef5 0%, var(--card-bg) 100%);
        }
        
        .property-image {
            height: 200px;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 4em;
            color: rgba(255,255,255,0.5);
            position: relative;
        }
        
        .property-image img {
            width: 100%;
            height: 100%;
            object-fit: cover;
        }
        
        .listing-type-badge {
            position: absolute;
            top: 15px;
            right: 15px;
            padding: 6px 14px;
            border-radius: 20px;
            font-size: 0.8em;
            font-weight: 600;
            text-transform: uppercase;
        }
        
        .listing-type-badge.rent {
            background: var(--rent-color);
            color: white;
        }
        
        .listing-type-badge.buy {
            background: var(--buy-color);
            color: white;
        }
        
        .property-content {
            padding: 20px;
        }
        
        .property-title {
            font-size: 1.15em;
            font-weight: 600;
            margin-bottom: 8px;
            line-height: 1.4;
            color: var(--text);
            display: -webkit-box;
            -webkit-line-clamp: 2;
            -webkit-box-orient: vertical;
            overflow: hidden;
        }
        
        .property-location {
            color: var(--text-light);
            font-size: 0.9em;
            margin-bottom: 15px;
            display: flex;
            align-items: center;
            gap: 5px;
        }
        
        .property-price {
            font-size: 1.8em;
            font-weight: 700;
            color: var(--success);
            margin-bottom: 15px;
        }
        
        .property-price.rent::after {
            content: '/month';
            font-size: 0.5em;
            color: var(--text-light);
            font-weight: 400;
            margin-left: 5px;
        }
        
        .property-details {
            display: flex;
            flex-wrap: wrap;
            gap: 10px;
            margin-bottom: 15px;
        }
        
        .detail-item {
            background: var(--bg);
            padding: 8px 14px;
            border-radius: 8px;
            font-size: 0.85em;
            display: flex;
            align-items: center;
            gap: 6px;
        }
        
        .property-features {
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
            margin-bottom: 15px;
        }
        
        .feature-tag {
            background: #e8f5e9;
            color: #2e7d32;
            padding: 4px 10px;
            border-radius: 12px;
            font-size: 0.75em;
            font-weight: 500;
        }
        
        .bonus-tag {
            background: #fff3e0;
            color: #e65100;
        }
        
        /* Score Badge */
        .score-badge {
            display: inline-flex;
            align-items: center;
            gap: 8px;
            padding: 8px 16px;
            border-radius: 25px;
            font-weight: 600;
            font-size: 0.9em;
            margin-right: 10px;
        }
        
        .score-badge.hot {
            background: linear-gradient(135deg, #ff6b6b 0%, #ee5a5a 100%);
            color: white;
        }
        
        .score-badge.great {
            background: linear-gradient(135deg, #ffd93d 0%, #f0c800 100%);
            color: #333;
        }
        
        .score-badge.good {
            background: linear-gradient(135deg, #74b9ff 0%, #5dade2 100%);
            color: white;
        }
        
        .score-badge.listed {
            background: var(--bg);
            color: var(--text-light);
        }
        
        /* Price Drop */
        .price-drop-info {
            background: #fef5f5;
            border-left: 4px solid var(--danger);
            padding: 12px 15px;
            border-radius: 0 8px 8px 0;
            margin: 15px 0;
        }
        
        .price-drop-info .old-price {
            text-decoration: line-through;
            color: var(--text-light);
        }
        
        .price-drop-info .drop-pct {
            color: var(--danger);
            font-weight: 700;
        }
        
        /* View Button */
        .view-btn {
            display: inline-block;
            background: linear-gradient(135deg, var(--primary) 0%, var(--primary-dark) 100%);
            color: white;
            padding: 12px 25px;
            border-radius: 8px;
            text-decoration: none;
            font-weight: 600;
            transition: all 0.2s;
            margin-top: 10px;
        }
        
        .view-btn:hover {
            transform: translateY(-2px);
            box-shadow: 0 5px 15px rgba(102, 126, 234, 0.4);
        }
        
        /* Empty State */
        .empty-state {
            text-align: center;
            padding: 40px;
            color: var(--text-light);
        }
        
        .empty-state .emoji {
            font-size: 3em;
            margin-bottom: 15px;
        }
        
        /* Footer */
        .footer {
            text-align: center;
            padding: 30px;
            margin-top: 40px;
            color: var(--text-light);
            border-top: 1px solid var(--border);
        }
        
        .footer .regions {
            display: flex;
            flex-wrap: wrap;
            justify-content: center;
            gap: 15px;
            margin-top: 15px;
        }
        
        .footer .region-tag {
            background: var(--bg);
            padding: 6px 12px;
            border-radius: 15px;
            font-size: 0.85em;
        }
        
        /* Responsive */
        @media (max-width: 768px) {
            .header h1 {
                font-size: 1.8em;
            }
            
            .property-grid {
                grid-template-columns: 1fr;
            }
            
            .stats-grid {
                grid-template-columns: repeat(2, 1fr);
            }
        }
    </style>
</head>
<body>
    <div class="container">
        <!-- Header -->
        <div class="header">
            <h1>🏠 Portugal Property Report</h1>
            <p class="subtitle">Family-friendly opportunities across Portugal</p>
            <div class="date">📅 {{ report_date }}</div>
        </div>
        
        <!-- Stats -->
        <div class="stats-grid">
            <div class="stat-card">
                <div class="stat-number">{{ total_scanned }}</div>
                <div class="stat-label">Properties Analyzed</div>
            </div>
            <div class="stat-card rent">
                <div class="stat-number">{{ rent_count }}</div>
                <div class="stat-label">Rentals Found</div>
            </div>
            <div class="stat-card buy">
                <div class="stat-number">{{ buy_count }}</div>
                <div class="stat-label">For Sale</div>
            </div>
            <div class="stat-card">
                <div class="stat-number">{{ hot_deals_count }}</div>
                <div class="stat-label">🔥 Hot Deals</div>
            </div>
        </div>
        
        {% if price_drops %}
        <!-- Price Drops Section -->
        <div class="section">
            <div class="section-header">
                <h2>📉 Price Drops</h2>
                <span class="section-badge" style="background: var(--danger);">{{ price_drops|length }} properties</span>
            </div>
            <div class="property-grid">
                {% for prop in price_drops %}
                <div class="property-card">
                    <div class="property-image">
                        {% if prop.image %}
                        <img src="{{ prop.image }}" alt="{{ prop.title }}" onerror="this.style.display='none'">
                        {% endif %}
                        🏠
                        <span class="listing-type-badge {{ prop.listing_type }}">{{ prop.listing_type }}</span>
                    </div>
                    <div class="property-content">
                        <div class="property-title">{{ prop.title }}</div>
                        <div class="property-location">📍 {{ prop.municipality }}, {{ prop.district }}</div>
                        <div class="property-price {{ prop.listing_type }}">€{{ "{:,.0f}".format(prop.price) }}</div>
                        <div class="price-drop-info">
                            <span class="old-price">€{{ "{:,.0f}".format(prop.last_price) }}</span>
                            <span class="drop-pct">{{ "{:+.1f}".format(prop.price_change_pct) }}%</span>
                        </div>
                        <a href="{{ prop.url }}" class="view-btn" target="_blank">View Property →</a>
                    </div>
                </div>
                {% endfor %}
            </div>
        </div>
        {% endif %}
        
        {% if rent_properties %}
        <!-- RENT Section -->
        <div class="section">
            <div class="section-header rent">
                <h2>🏘️ For Rent</h2>
                <span class="section-badge rent">{{ rent_properties|length }} properties</span>
            </div>
            <div class="property-grid">
                {% for prop in rent_properties %}
                <div class="property-card {% if prop.score >= 70 %}hot{% elif prop.score >= 50 %}great{% endif %}">
                    <div class="property-image">
                        {% if prop.image %}
                        <img src="{{ prop.image }}" alt="{{ prop.title }}" onerror="this.style.display='none'">
                        {% endif %}
                        🏠
                        <span class="listing-type-badge rent">RENT</span>
                    </div>
                    <div class="property-content">
                        <div class="property-title">{{ prop.title }}</div>
                        <div class="property-location">📍 {{ prop.municipality }}, {{ prop.district }}</div>
                        <div class="property-price rent">€{{ "{:,.0f}".format(prop.price) }}</div>
                        <div class="property-details">
                            {% if prop.area_m2 %}<div class="detail-item">📐 {{ prop.area_m2 }} m²</div>{% endif %}
                            {% if prop.bedrooms %}<div class="detail-item">🛏️ T{{ prop.bedrooms }}</div>{% endif %}
                            {% if prop.bathrooms %}<div class="detail-item">🚿 {{ prop.bathrooms }}</div>{% endif %}
                        </div>
                        <div class="property-features">
                            {% if prop.has_garden %}<span class="feature-tag">🌳 Garden</span>{% endif %}
                            {% if prop.has_garage %}<span class="feature-tag">🚗 Garage</span>{% endif %}
                            {% if prop.has_terrace %}<span class="feature-tag">☀️ Terrace</span>{% endif %}
                            {% if prop.has_pool %}<span class="feature-tag">🏊 Pool</span>{% endif %}
                            {% for bonus in prop.bonuses %}<span class="feature-tag bonus-tag">✨ {{ bonus }}</span>{% endfor %}
                        </div>
                        <span class="score-badge {% if prop.score >= 70 %}hot{% elif prop.score >= 50 %}great{% elif prop.score >= 30 %}good{% else %}listed{% endif %}">
                            {{ prop.category }} ({{ prop.score }}/100)
                        </span>
                        <a href="{{ prop.url }}" class="view-btn" target="_blank">View →</a>
                    </div>
                </div>
                {% endfor %}
            </div>
        </div>
        {% endif %}
        
        {% if buy_properties %}
        <!-- BUY Section -->
        <div class="section">
            <div class="section-header buy">
                <h2>🏡 For Sale</h2>
                <span class="section-badge buy">{{ buy_properties|length }} properties</span>
            </div>
            <div class="property-grid">
                {% for prop in buy_properties %}
                <div class="property-card {% if prop.score >= 70 %}hot{% elif prop.score >= 50 %}great{% endif %}">
                    <div class="property-image">
                        {% if prop.image %}
                        <img src="{{ prop.image }}" alt="{{ prop.title }}" onerror="this.style.display='none'">
                        {% endif %}
                        🏠
                        <span class="listing-type-badge buy">BUY</span>
                    </div>
                    <div class="property-content">
                        <div class="property-title">{{ prop.title }}</div>
                        <div class="property-location">📍 {{ prop.municipality }}, {{ prop.district }}</div>
                        <div class="property-price">€{{ "{:,.0f}".format(prop.price) }}</div>
                        <div class="property-details">
                            {% if prop.area_m2 %}<div class="detail-item">📐 {{ prop.area_m2 }} m²</div>{% endif %}
                            {% if prop.bedrooms %}<div class="detail-item">🛏️ T{{ prop.bedrooms }}</div>{% endif %}
                            {% if prop.bathrooms %}<div class="detail-item">🚿 {{ prop.bathrooms }}</div>{% endif %}
                            {% if prop.price_per_m2 %}<div class="detail-item">💶 €{{ "{:,.0f}".format(prop.price_per_m2) }}/m²</div>{% endif %}
                        </div>
                        <div class="property-features">
                            {% if prop.has_garden %}<span class="feature-tag">🌳 Garden</span>{% endif %}
                            {% if prop.has_garage %}<span class="feature-tag">🚗 Garage</span>{% endif %}
                            {% if prop.has_terrace %}<span class="feature-tag">☀️ Terrace</span>{% endif %}
                            {% if prop.has_pool %}<span class="feature-tag">🏊 Pool</span>{% endif %}
                            {% for bonus in prop.bonuses %}<span class="feature-tag bonus-tag">✨ {{ bonus }}</span>{% endfor %}
                        </div>
                        <span class="score-badge {% if prop.score >= 70 %}hot{% elif prop.score >= 50 %}great{% elif prop.score >= 30 %}good{% else %}listed{% endif %}">
                            {{ prop.category }} ({{ prop.score }}/100)
                        </span>
                        <a href="{{ prop.url }}" class="view-btn" target="_blank">View →</a>
                    </div>
                </div>
                {% endfor %}
            </div>
        </div>
        {% endif %}
        
        {% if not rent_properties and not buy_properties and not price_drops %}
        <div class="empty-state">
            <div class="emoji">🔍</div>
            <h3>No properties found</h3>
            <p>Try adjusting your search criteria or check back later.</p>
        </div>
        {% endif %}
        
        <!-- Footer -->
        <div class="footer">
            <p><strong>Portugal Property Agent</strong> - Automated Real Estate Monitoring</p>
            <p>Family-friendly areas across Portugal</p>
            <div class="regions">
                <span class="region-tag">🏔️ North (Viana, Braga, Vila Real)</span>
                <span class="region-tag">🏖️ Silver Coast (Leiria, Coimbra)</span>
                <span class="region-tag">🌊 Lisbon Area (Setúbal)</span>
                <span class="region-tag">🌻 Alentejo (Évora, Beja)</span>
                <span class="region-tag">☀️ Algarve (Loulé, Silves, Tavira)</span>
                <span class="region-tag">🏝️ Madeira (Funchal)</span>
            </div>
            <p style="margin-top: 20px; font-size: 0.85em;">
                Max Rent: €800/month | Max Buy: €300,000 | Min: T2+ with elevator
            </p>
        </div>
    </div>
</body>
</html>
"""


class HTMLReportGenerator:
    """Generate beautiful HTML reports for property listings."""
    
    def __init__(self) -> None:
        """Initialize the HTML report generator."""
        self.template = Template(HTML_TEMPLATE)
        self.scorer = OpportunityScorer()
    
    def generate(
        self,
        report: OpportunityReport,
        max_properties_per_section: int = 20,
    ) -> str:
        """
        Generate HTML report from OpportunityReport.
        
        Args:
            report: The opportunity report with properties
            max_properties_per_section: Max properties to show per section
            
        Returns:
            HTML string
        """
        # Separate properties by listing type
        rent_properties = []
        buy_properties = []
        
        # Use top_opportunities which are already scored
        all_props = report.top_opportunities + report.new_listings
        
        # Deduplicate by external_id
        seen = set()
        unique_props = []
        for prop in all_props:
            if prop.external_id not in seen:
                seen.add(prop.external_id)
                unique_props.append(prop)
        
        for prop in unique_props:
            prop_dict = self._property_to_dict(prop)
            
            if prop.listing_type == ListingType.RENT:
                rent_properties.append(prop_dict)
            else:
                buy_properties.append(prop_dict)
        
        # Sort by score descending
        rent_properties.sort(key=lambda x: x["score"], reverse=True)
        buy_properties.sort(key=lambda x: x["score"], reverse=True)
        
        # Limit
        rent_properties = rent_properties[:max_properties_per_section]
        buy_properties = buy_properties[:max_properties_per_section]
        
        # Prepare price drops
        price_drops = []
        for prop in report.price_drops[:10]:
            price_drops.append({
                "title": prop.title,
                "municipality": prop.municipality,
                "district": prop.district,
                "price": prop.price,
                "last_price": prop.last_price or prop.price,
                "price_change_pct": prop.price_change_pct or 0,
                "listing_type": prop.listing_type.value,
                "url": prop.url,
                "image": prop.images[0] if prop.images else None,
            })
        
        # Count hot deals
        hot_deals_count = sum(
            1 for p in rent_properties + buy_properties 
            if p["score"] >= 70
        )
        
        # Render template
        html = self.template.render(
            report_date=report.generated_at.strftime("%B %d, %Y at %H:%M"),
            total_scanned=report.total_properties_scanned,
            rent_count=len(rent_properties),
            buy_count=len(buy_properties),
            hot_deals_count=hot_deals_count,
            rent_properties=rent_properties,
            buy_properties=buy_properties,
            price_drops=price_drops,
        )
        
        return html
    
    def generate_from_properties(
        self,
        properties: list[Property],
        title: str = "Property Report",
    ) -> str:
        """
        Generate HTML report directly from a list of properties.
        
        Args:
            properties: List of Property objects
            title: Report title
            
        Returns:
            HTML string
        """
        report = OpportunityReport(
            total_properties_scanned=len(properties),
            top_opportunities=properties,
        )
        return self.generate(report)
    
    def save_to_file(
        self,
        report: OpportunityReport,
        output_dir: Path | str = "./reports",
        filename: Optional[str] = None,
    ) -> Path:
        """
        Generate and save HTML report to file.
        
        Args:
            report: The opportunity report
            output_dir: Directory to save the report
            filename: Optional filename (default: report_YYYY-MM-DD.html)
            
        Returns:
            Path to the saved file
        """
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        if filename is None:
            date_str = report.generated_at.strftime("%Y-%m-%d")
            filename = f"report_{date_str}.html"
        
        filepath = output_dir / filename
        
        html = self.generate(report)
        filepath.write_text(html, encoding="utf-8")
        
        logger.info(f"Report saved to: {filepath}")
        return filepath
    
    def _property_to_dict(self, prop: Property) -> dict:
        """Convert Property to dict for template rendering."""
        # Get bonus reasons from filter
        bonuses = []
        if prop.has_garage:
            bonuses.append("Parking")
        
        return {
            "title": prop.title,
            "municipality": prop.municipality,
            "district": prop.district,
            "price": prop.price,
            "listing_type": prop.listing_type.value,
            "area_m2": prop.area_m2,
            "bedrooms": prop.bedrooms,
            "bathrooms": prop.bathrooms,
            "price_per_m2": prop.price_per_m2,
            "has_garden": prop.has_garden,
            "has_garage": prop.has_garage,
            "has_terrace": prop.has_terrace,
            "has_pool": prop.has_pool,
            "score": int(prop.opportunity_score),
            "category": self.scorer.categorize(prop.opportunity_score),
            "url": prop.url,
            "image": prop.images[0] if prop.images else None,
            "bonuses": bonuses,
        }
