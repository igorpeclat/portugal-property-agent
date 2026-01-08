"""Email notification service with beautiful HTML templates."""

import logging
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

import aiosmtplib
from jinja2 import Template

from portugal_property_agent.config import Settings, get_settings
from portugal_property_agent.models import ListingType, OpportunityReport, Property
from portugal_property_agent.utils.scoring import OpportunityScorer, LLMOpportunityScorer

logger = logging.getLogger(__name__)

# Beautiful HTML Email Template with RENT/BUY sections
# Designed for email clients (inline styles, table-based layout for compatibility)
EMAIL_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Portugal Property Report</title>
    <!--[if mso]>
    <style type="text/css">
        table { border-collapse: collapse; }
        td { padding: 0; }
    </style>
    <![endif]-->
</head>
<body style="margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif; line-height: 1.6; color: #2d3748; background-color: #f7fafc;">
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background-color: #f7fafc;">
        <tr>
            <td align="center" style="padding: 20px;">
                <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width: 700px;">
                    
                    <!-- Header -->
                    <tr>
                        <td style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); padding: 35px 30px; border-radius: 12px 12px 0 0;">
                            <h1 style="margin: 0 0 8px 0; font-size: 28px; font-weight: 700; color: white;">🏠 Portugal Property Report</h1>
                            <p style="margin: 0 0 15px 0; font-size: 15px; color: rgba(255,255,255,0.9);">Family-friendly opportunities across Portugal</p>
                            <table role="presentation" cellspacing="0" cellpadding="0">
                                <tr>
                                    <td style="background: rgba(255,255,255,0.15); padding: 8px 16px; border-radius: 6px;">
                                        <span style="color: white; font-size: 14px;">📅 {{ report_date }}</span>
                                    </td>
                                </tr>
                            </table>
                        </td>
                    </tr>
                    
                    {% if locations_searched or providers_used %}
                    <!-- Search Filters Info -->
                    <tr>
                        <td style="background: #edf2f7; padding: 15px 20px; border-bottom: 1px solid #e2e8f0;">
                            <table role="presentation" width="100%" cellspacing="0" cellpadding="0">
                                {% if locations_searched %}
                                <tr>
                                    <td style="padding-bottom: {% if providers_used %}8px{% else %}0{% endif %};">
                                        <span style="font-size: 12px; color: #718096; font-weight: 600;">📍 LOCATIONS:</span>
                                        <span style="font-size: 13px; color: #4a5568; margin-left: 8px;">{{ locations_searched | join(', ') | title }}</span>
                                    </td>
                                </tr>
                                {% endif %}
                                {% if providers_used %}
                                <tr>
                                    <td>
                                        <span style="font-size: 12px; color: #718096; font-weight: 600;">🔍 SOURCES:</span>
                                        <span style="font-size: 13px; color: #4a5568; margin-left: 8px;">{{ providers_used | join(', ') }}</span>
                                    </td>
                                </tr>
                                {% endif %}
                            </table>
                        </td>
                    </tr>
                    {% endif %}
                    
                    <!-- Stats Bar -->
                    <tr>
                        <td style="background: white; padding: 25px 20px; border-bottom: 1px solid #e2e8f0;">
                            <table role="presentation" width="100%" cellspacing="0" cellpadding="0">
                                <tr>
                                    <td align="center" width="25%" style="padding: 10px;">
                                        <div style="font-size: 28px; font-weight: 700; color: #667eea;">{{ total_scanned }}</div>
                                        <div style="font-size: 12px; color: #718096;">Analyzed</div>
                                    </td>
                                    <td align="center" width="25%" style="padding: 10px;">
                                        <div style="font-size: 28px; font-weight: 700; color: #38b2ac;">{{ rent_count }}</div>
                                        <div style="font-size: 12px; color: #718096;">Rentals</div>
                                    </td>
                                    <td align="center" width="25%" style="padding: 10px;">
                                        <div style="font-size: 28px; font-weight: 700; color: #9f7aea;">{{ buy_count }}</div>
                                        <div style="font-size: 12px; color: #718096;">For Sale</div>
                                    </td>
                                    <td align="center" width="25%" style="padding: 10px;">
                                        <div style="font-size: 28px; font-weight: 700; color: #ff6b6b;">{{ hot_deals_count }}</div>
                                        <div style="font-size: 12px; color: #718096;">🔥 Hot Deals</div>
                                    </td>
                                </tr>
                            </table>
                        </td>
                    </tr>
                    
                    {% if price_drops %}
                    <!-- Price Drops Section -->
                    <tr>
                        <td style="background: white; padding: 25px 20px;">
                            <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin-bottom: 20px;">
                                <tr>
                                    <td style="border-bottom: 3px solid #f56565; padding-bottom: 12px;">
                                        <span style="font-size: 20px; font-weight: 600; color: #2d3748;">📉 Price Drops</span>
                                        <span style="background: #f56565; color: white; padding: 4px 12px; border-radius: 15px; font-size: 12px; font-weight: 600; margin-left: 10px;">{{ price_drops|length }}</span>
                                    </td>
                                </tr>
                            </table>
                            
                            {% for prop in price_drops %}
                            <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="border: 1px solid #fed7d7; border-radius: 10px; margin-bottom: 15px; background: #fff5f5;">
                                <tr>
                                    <td style="padding: 18px;">
                                        <div style="font-size: 16px; font-weight: 600; color: #2d3748; margin-bottom: 6px;">{{ prop.title[:60] }}{% if prop.title|length > 60 %}...{% endif %}</div>
                                        <div style="font-size: 13px; color: #718096; margin-bottom: 12px;">📍 {{ prop.municipality }}, {{ prop.district }}</div>
                                        <div style="margin-bottom: 10px;">
                                            <span style="font-size: 22px; font-weight: 700; color: #48bb78;">€{{ "{:,.0f}".format(prop.price) }}</span>
                                            {% if prop.listing_type == 'rent' %}<span style="font-size: 12px; color: #718096;">/month</span>{% endif %}
                                        </div>
                                        <div style="background: #fef5f5; border-left: 3px solid #f56565; padding: 8px 12px; border-radius: 0 6px 6px 0;">
                                            <span style="text-decoration: line-through; color: #a0aec0;">€{{ "{:,.0f}".format(prop.last_price) }}</span>
                                            <span style="color: #f56565; font-weight: 700; margin-left: 8px;">{{ "{:+.1f}".format(prop.price_change_pct) }}%</span>
                                        </div>
                                        <a href="{{ prop.url }}" style="display: inline-block; background: linear-gradient(135deg, #667eea 0%, #5a67d8 100%); color: white; padding: 10px 20px; border-radius: 6px; text-decoration: none; font-weight: 600; font-size: 13px; margin-top: 12px;">View Property →</a>
                                    </td>
                                </tr>
                            </table>
                            {% endfor %}
                        </td>
                    </tr>
                    {% endif %}
                    
                    {% if rent_properties %}
                    <!-- RENT Section -->
                    <tr>
                        <td style="background: white; padding: 25px 20px;">
                            <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin-bottom: 20px;">
                                <tr>
                                    <td style="border-bottom: 3px solid #38b2ac; padding-bottom: 12px;">
                                        <span style="font-size: 20px; font-weight: 600; color: #2d3748;">🏘️ For Rent</span>
                                        <span style="background: #38b2ac; color: white; padding: 4px 12px; border-radius: 15px; font-size: 12px; font-weight: 600; margin-left: 10px;">{{ rent_properties|length }}</span>
                                    </td>
                                </tr>
                            </table>
                            
                            {% for prop in rent_properties %}
                            <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="border: {% if prop.score >= 70 %}2px solid #ff6b6b{% elif prop.score >= 50 %}2px solid #ecc94b{% else %}1px solid #e2e8f0{% endif %}; border-radius: 10px; margin-bottom: 15px; {% if prop.score >= 70 %}background: linear-gradient(to bottom, #fff5f5 0%, white 100%){% elif prop.score >= 50 %}background: linear-gradient(to bottom, #fffef5 0%, white 100%){% else %}background: white{% endif %};">
                                <tr>
                                    <td style="padding: 18px;">
                                        <table role="presentation" width="100%" cellspacing="0" cellpadding="0">
                                            <tr>
                                                <td>
                                                    <span style="background: #38b2ac; color: white; padding: 3px 10px; border-radius: 12px; font-size: 11px; font-weight: 600; text-transform: uppercase;">RENT</span>
                                                </td>
                                                <td align="right">
                                                    <span style="background: {% if prop.score >= 70 %}linear-gradient(135deg, #ff6b6b 0%, #ee5a5a 100%){% elif prop.score >= 50 %}linear-gradient(135deg, #ffd93d 0%, #f0c800 100%){% elif prop.score >= 30 %}linear-gradient(135deg, #74b9ff 0%, #5dade2 100%){% else %}#f7fafc{% endif %}; color: {% if prop.score >= 70 %}white{% elif prop.score >= 50 %}#333{% elif prop.score >= 30 %}white{% else %}#718096{% endif %}; padding: 4px 12px; border-radius: 15px; font-size: 12px; font-weight: 600;">{{ prop.category }} ({{ prop.score }}/100)</span>
                                                </td>
                                            </tr>
                                        </table>
                                        {% if prop.justification %}
                                        <p style="font-size: 13px; color: #5a67d8; margin: 8px 0;">
                                            <em>"{{ prop.justification }}"</em>
                                        </p>
                                        {% endif %}
                                        <div style="font-size: 16px; font-weight: 600; color: #2d3748; margin: 10px 0 6px 0;">{{ prop.title[:60] }}{% if prop.title|length > 60 %}...{% endif %}</div>
                                        <div style="font-size: 13px; color: #718096; margin-bottom: 12px;">📍 {{ prop.municipality }}, {{ prop.district }}</div>
                                        <div style="margin-bottom: 12px;">
                                            <span style="font-size: 24px; font-weight: 700; color: #48bb78;">€{{ "{:,.0f}".format(prop.price) }}</span>
                                            <span style="font-size: 12px; color: #718096;">/month</span>
                                        </div>
                                        <table role="presentation" cellspacing="0" cellpadding="0" style="margin-bottom: 12px;">
                                            <tr>
                                                {% if prop.area_m2 %}<td style="background: #f7fafc; padding: 6px 12px; border-radius: 6px; font-size: 13px; margin-right: 8px;">📐 {{ prop.area_m2 }} m²</td><td width="8"></td>{% endif %}
                                                {% if prop.bedrooms %}<td style="background: #f7fafc; padding: 6px 12px; border-radius: 6px; font-size: 13px;">🛏️ T{{ prop.bedrooms }}</td><td width="8"></td>{% endif %}
                                                {% if prop.bathrooms %}<td style="background: #f7fafc; padding: 6px 12px; border-radius: 6px; font-size: 13px;">🚿 {{ prop.bathrooms }}</td>{% endif %}
                                            </tr>
                                        </table>
                                        <table role="presentation" cellspacing="0" cellpadding="0" style="margin-bottom: 12px;">
                                            <tr>
                                                {% if prop.has_garden %}<td style="background: #e8f5e9; color: #2e7d32; padding: 4px 10px; border-radius: 12px; font-size: 11px; font-weight: 500;">🌳 Garden</td><td width="6"></td>{% endif %}
                                                {% if prop.has_garage %}<td style="background: #e8f5e9; color: #2e7d32; padding: 4px 10px; border-radius: 12px; font-size: 11px; font-weight: 500;">🚗 Garage</td><td width="6"></td>{% endif %}
                                                {% if prop.has_terrace %}<td style="background: #e8f5e9; color: #2e7d32; padding: 4px 10px; border-radius: 12px; font-size: 11px; font-weight: 500;">☀️ Terrace</td><td width="6"></td>{% endif %}
                                                {% if prop.has_pool %}<td style="background: #e8f5e9; color: #2e7d32; padding: 4px 10px; border-radius: 12px; font-size: 11px; font-weight: 500;">🏊 Pool</td>{% endif %}
                                            </tr>
                                        </table>
                                        <a href="{{ prop.url }}" style="display: inline-block; background: linear-gradient(135deg, #667eea 0%, #5a67d8 100%); color: white; padding: 10px 20px; border-radius: 6px; text-decoration: none; font-weight: 600; font-size: 13px;">View Property →</a>
                                    </td>
                                </tr>
                            </table>
                            {% endfor %}
                        </td>
                    </tr>
                    {% endif %}
                    
                    {% if buy_properties %}
                    <!-- BUY Section -->
                    <tr>
                        <td style="background: white; padding: 25px 20px;">
                            <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin-bottom: 20px;">
                                <tr>
                                    <td style="border-bottom: 3px solid #9f7aea; padding-bottom: 12px;">
                                        <span style="font-size: 20px; font-weight: 600; color: #2d3748;">🏡 For Sale</span>
                                        <span style="background: #9f7aea; color: white; padding: 4px 12px; border-radius: 15px; font-size: 12px; font-weight: 600; margin-left: 10px;">{{ buy_properties|length }}</span>
                                    </td>
                                </tr>
                            </table>
                            
                            {% for prop in buy_properties %}
                            <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="border: {% if prop.score >= 70 %}2px solid #ff6b6b{% elif prop.score >= 50 %}2px solid #ecc94b{% else %}1px solid #e2e8f0{% endif %}; border-radius: 10px; margin-bottom: 15px; {% if prop.score >= 70 %}background: linear-gradient(to bottom, #fff5f5 0%, white 100%){% elif prop.score >= 50 %}background: linear-gradient(to bottom, #fffef5 0%, white 100%){% else %}background: white{% endif %};">
                                <tr>
                                    <td style="padding: 18px;">
                                        <table role="presentation" width="100%" cellspacing="0" cellpadding="0">
                                            <tr>
                                                <td>
                                                    <span style="background: #9f7aea; color: white; padding: 3px 10px; border-radius: 12px; font-size: 11px; font-weight: 600; text-transform: uppercase;">BUY</span>
                                                </td>
                                                <td align="right">
                                                    <span style="background: {% if prop.score >= 70 %}linear-gradient(135deg, #ff6b6b 0%, #ee5a5a 100%){% elif prop.score >= 50 %}linear-gradient(135deg, #ffd93d 0%, #f0c800 100%){% elif prop.score >= 30 %}linear-gradient(135deg, #74b9ff 0%, #5dade2 100%){% else %}#f7fafc{% endif %}; color: {% if prop.score >= 70 %}white{% elif prop.score >= 50 %}#333{% elif prop.score >= 30 %}white{% else %}#718096{% endif %}; padding: 4px 12px; border-radius: 15px; font-size: 12px; font-weight: 600;">{{ prop.category }} ({{ prop.score }}/100)</span>
                                                </td>
                                            </tr>
                                        </table>
                                        {% if prop.justification %}
                                        <p style="font-size: 13px; color: #5a67d8; margin: 8px 0;">
                                            <em>"{{ prop.justification }}"</em>
                                        </p>
                                        {% endif %}
                                        <div style="font-size: 16px; font-weight: 600; color: #2d3748; margin: 10px 0 6px 0;">{{ prop.title[:60] }}{% if prop.title|length > 60 %}...{% endif %}</div>
                                        <div style="font-size: 13px; color: #718096; margin-bottom: 12px;">📍 {{ prop.municipality }}, {{ prop.district }}</div>
                                        <div style="margin-bottom: 12px;">
                                            <span style="font-size: 24px; font-weight: 700; color: #48bb78;">€{{ "{:,.0f}".format(prop.price) }}</span>
                                        </div>
                                        <table role="presentation" cellspacing="0" cellpadding="0" style="margin-bottom: 12px;">
                                            <tr>
                                                {% if prop.area_m2 %}<td style="background: #f7fafc; padding: 6px 12px; border-radius: 6px; font-size: 13px; margin-right: 8px;">📐 {{ prop.area_m2 }} m²</td><td width="8"></td>{% endif %}
                                                {% if prop.bedrooms %}<td style="background: #f7fafc; padding: 6px 12px; border-radius: 6px; font-size: 13px;">🛏️ T{{ prop.bedrooms }}</td><td width="8"></td>{% endif %}
                                                {% if prop.bathrooms %}<td style="background: #f7fafc; padding: 6px 12px; border-radius: 6px; font-size: 13px;">🚿 {{ prop.bathrooms }}</td><td width="8"></td>{% endif %}
                                                {% if prop.price_per_m2 %}<td style="background: #f7fafc; padding: 6px 12px; border-radius: 6px; font-size: 13px;">💶 €{{ "{:,.0f}".format(prop.price_per_m2) }}/m²</td>{% endif %}
                                            </tr>
                                        </table>
                                        <table role="presentation" cellspacing="0" cellpadding="0" style="margin-bottom: 12px;">
                                            <tr>
                                                {% if prop.has_garden %}<td style="background: #e8f5e9; color: #2e7d32; padding: 4px 10px; border-radius: 12px; font-size: 11px; font-weight: 500;">🌳 Garden</td><td width="6"></td>{% endif %}
                                                {% if prop.has_garage %}<td style="background: #e8f5e9; color: #2e7d32; padding: 4px 10px; border-radius: 12px; font-size: 11px; font-weight: 500;">🚗 Garage</td><td width="6"></td>{% endif %}
                                                {% if prop.has_terrace %}<td style="background: #e8f5e9; color: #2e7d32; padding: 4px 10px; border-radius: 12px; font-size: 11px; font-weight: 500;">☀️ Terrace</td><td width="6"></td>{% endif %}
                                                {% if prop.has_pool %}<td style="background: #e8f5e9; color: #2e7d32; padding: 4px 10px; border-radius: 12px; font-size: 11px; font-weight: 500;">🏊 Pool</td>{% endif %}
                                            </tr>
                                        </table>
                                        <a href="{{ prop.url }}" style="display: inline-block; background: linear-gradient(135deg, #667eea 0%, #5a67d8 100%); color: white; padding: 10px 20px; border-radius: 6px; text-decoration: none; font-weight: 600; font-size: 13px;">View Property →</a>
                                    </td>
                                </tr>
                            </table>
                            {% endfor %}
                        </td>
                    </tr>
                    {% endif %}
                    
                    {% if not rent_properties and not buy_properties and not price_drops %}
                    <tr>
                        <td style="background: white; padding: 40px 20px; text-align: center;">
                            <div style="font-size: 48px; margin-bottom: 15px;">🔍</div>
                            <h3 style="margin: 0 0 10px 0; color: #2d3748;">No properties found</h3>
                            <p style="margin: 0; color: #718096;">Try adjusting your search criteria or check back later.</p>
                        </td>
                    </tr>
                    {% endif %}
                    
                    <!-- Footer -->
                    <tr>
                        <td style="background: white; padding: 25px 20px; text-align: center; border-radius: 0 0 12px 12px; border-top: 1px solid #e2e8f0;">
                            <p style="margin: 0 0 10px 0; font-weight: 600; color: #2d3748;">Portugal Property Agent</p>
                            <p style="margin: 0 0 15px 0; font-size: 13px; color: #718096;">Automated Real Estate Monitoring</p>
                            <table role="presentation" cellspacing="0" cellpadding="0" align="center" style="margin-bottom: 15px;">
                                <tr>
                                    <td style="background: #f7fafc; padding: 5px 10px; border-radius: 12px; font-size: 11px; color: #718096; margin: 3px;">🏔️ North</td>
                                    <td width="5"></td>
                                    <td style="background: #f7fafc; padding: 5px 10px; border-radius: 12px; font-size: 11px; color: #718096; margin: 3px;">🏖️ Silver Coast</td>
                                    <td width="5"></td>
                                    <td style="background: #f7fafc; padding: 5px 10px; border-radius: 12px; font-size: 11px; color: #718096; margin: 3px;">🌻 Alentejo</td>
                                    <td width="5"></td>
                                    <td style="background: #f7fafc; padding: 5px 10px; border-radius: 12px; font-size: 11px; color: #718096; margin: 3px;">☀️ Algarve</td>
                                </tr>
                            </table>
                            <p style="margin: 0; font-size: 12px; color: #a0aec0;">Max Rent: €800/month | Max Buy: €300,000 | Min: T2+ with elevator</p>
                        </td>
                    </tr>
                    
                </table>
            </td>
        </tr>
    </table>
</body>
</html>
"""


class EmailNotifier:
    """Send property alerts via email with beautiful HTML templates."""

    def __init__(self, settings: Settings | None = None) -> None:
        """Initialize email notifier."""
        self.settings = settings or get_settings()
        self.scorer = OpportunityScorer()
        self.template = Template(EMAIL_TEMPLATE)

    async def send_property_alert(self, prop: Property, alert_type: str = "new") -> bool:
        """Send alert for a single property."""
        try:
            subject = self._get_subject(prop, alert_type)
            html = self._render_single_property(prop, alert_type)

            await self._send_email(subject, html)
            logger.info(f"Sent email alert for property {prop.external_id}")
            return True
        except Exception:
            logger.exception("Failed to send email alert")
            return False

    async def send_daily_report(self, report: OpportunityReport) -> bool:
        """Send daily summary report via email with RENT/BUY sections."""
        try:
            subject = f"🏠 Portugal Property Report - {report.generated_at.strftime('%Y-%m-%d')}"
            
            # Separate properties by listing type
            rent_properties = []
            buy_properties = []
            
            # Combine and deduplicate
            all_props = report.top_opportunities + report.new_listings
            seen = set()
            
            for prop in all_props:
                if prop.external_id in seen:
                    continue
                seen.add(prop.external_id)
                
                prop_dict = self._property_to_dict(prop)
                
                if prop.listing_type == ListingType.RENT:
                    rent_properties.append(prop_dict)
                else:
                    buy_properties.append(prop_dict)
            
            # Sort by score
            rent_properties.sort(key=lambda x: x["score"], reverse=True)
            buy_properties.sort(key=lambda x: x["score"], reverse=True)
            
            # Limit to top 10 each
            rent_properties = rent_properties[:10]
            buy_properties = buy_properties[:10]
            
            # Prepare price drops
            price_drops = []
            for prop in report.price_drops[:5]:
                price_drops.append({
                    "title": prop.title,
                    "municipality": prop.municipality,
                    "district": prop.district,
                    "price": prop.price,
                    "last_price": prop.last_price or prop.price,
                    "price_change_pct": prop.price_change_pct or 0,
                    "listing_type": prop.listing_type.value,
                    "url": prop.url,
                })
            
            # Count hot deals
            hot_deals_count = sum(
                1 for p in rent_properties + buy_properties 
                if p["score"] >= 70
            )

            html = self.template.render(
                report_date=report.generated_at.strftime("%B %d, %Y at %H:%M"),
                total_scanned=report.total_properties_scanned,
                rent_count=len(rent_properties),
                buy_count=len(buy_properties),
                hot_deals_count=hot_deals_count,
                rent_properties=rent_properties,
                buy_properties=buy_properties,
                price_drops=price_drops,
                locations_searched=report.locations_searched,
                providers_used=report.providers_used,
            )

            await self._send_email(subject, html)
            logger.info("Sent email daily report")
            return True
        except Exception:
            logger.exception("Failed to send email report")
            return False

    async def _send_email(self, subject: str, html_content: str) -> None:
        """Send email via SMTP."""
        if not self.settings.smtp_user or not self.settings.smtp_password:
            raise ValueError(
                "SMTP credentials not configured. "
                "Set SMTP_USER and SMTP_PASSWORD in .env file."
            )

        recipients = self.settings.email_recipients_list
        if not recipients:
            raise ValueError("No email recipients configured.")

        # Create message
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = self.settings.email_from
        msg["To"] = ", ".join(recipients)

        # Attach HTML content
        html_part = MIMEText(html_content, "html")
        msg.attach(html_part)

        # Send via SMTP
        await aiosmtplib.send(
            msg,
            hostname=self.settings.smtp_host,
            port=self.settings.smtp_port,
            username=self.settings.smtp_user,
            password=self.settings.smtp_password,
            start_tls=True,
            timeout=30,
        )

        logger.info(f"Email sent to {recipients}")

    def _get_subject(self, prop: Property, alert_type: str) -> str:
        """Generate email subject line."""
        if alert_type == "price_drop":
            return f"📉 Price Drop: {prop.municipality} - €{prop.price:,.0f}"
        elif prop.opportunity_score >= 70:
            return f"🔥 HOT DEAL: {prop.municipality} - €{prop.price:,.0f}"
        elif prop.opportunity_score >= 50:
            return f"⭐ Great Property: {prop.municipality} - €{prop.price:,.0f}"
        else:
            return f"🏠 New: {prop.municipality} - €{prop.price:,.0f}"

    def _property_to_dict(self, prop: Property) -> dict:
        """Convert Property to dict for template rendering."""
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
            "category": OpportunityScorer.categorize(prop.opportunity_score),
            "justification": prop.justification,
            "url": prop.url,
        }

    def _render_single_property(self, prop: Property, alert_type: str) -> str:
        """Render single property email."""
        prop_dict = self._property_to_dict(prop)
        
        if prop.listing_type == ListingType.RENT:
            rent_properties = [prop_dict] if prop.opportunity_score > 0 else []
            buy_properties = []
        else:
            rent_properties = []
            buy_properties = [prop_dict] if prop.opportunity_score > 0 else []
        
        price_drops = []
        if alert_type == "price_drop":
            price_drops = [{
                "title": prop.title,
                "municipality": prop.municipality,
                "district": prop.district,
                "price": prop.price,
                "last_price": prop.last_price or prop.price,
                "price_change_pct": prop.price_change_pct or 0,
                "listing_type": prop.listing_type.value,
                "url": prop.url,
            }]
        
        return self.template.render(
            report_date=datetime.utcnow().strftime("%B %d, %Y at %H:%M"),
            total_scanned=1,
            rent_count=len(rent_properties),
            buy_count=len(buy_properties),
            hot_deals_count=1 if prop.opportunity_score >= 70 else 0,
            rent_properties=rent_properties,
            buy_properties=buy_properties,
            price_drops=price_drops,
            locations_searched=[],
            providers_used=[],
        )
