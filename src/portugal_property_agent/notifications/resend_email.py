"""Email notification service using Resend API."""

import logging
from datetime import datetime
from typing import Optional

import resend
from jinja2 import Template

from portugal_property_agent.config import Settings, get_settings
from portugal_property_agent.models import ListingType, OpportunityReport, Property
from portugal_property_agent.utils.scoring import OpportunityScorer

logger = logging.getLogger(__name__)

# HTML Email Template (same as before but optimized for email clients)
EMAIL_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Portugal Property Report</title>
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
                        </td>
                    </tr>
                    
                </table>
            </td>
        </tr>
    </table>
</body>
</html>
"""


class ResendEmailNotifier:
    """Send property alerts via Resend API."""

    def __init__(self, settings: Settings | None = None) -> None:
        """Initialize Resend email notifier."""
        self.settings = settings or get_settings()
        self.scorer = OpportunityScorer()
        self.template = Template(EMAIL_TEMPLATE)
        
        # Configure Resend
        if self.settings.resend_api_key:
            resend.api_key = self.settings.resend_api_key
        else:
            raise ValueError("RESEND_API_KEY not configured in .env")

    def send_daily_report(self, report: OpportunityReport) -> bool:
        """Send daily summary report via Resend."""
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
            )

            # Send via Resend
            recipients = self.settings.email_recipients_list
            
            params = {
                "from": self.settings.email_from,
                "to": recipients,
                "subject": subject,
                "html": html,
            }
            
            response = resend.Emails.send(params)
            
            logger.info(f"Email sent via Resend: {response}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to send email via Resend: {e}")
            raise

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
            "category": self.scorer.categorize(prop.opportunity_score),
            "url": prop.url,
        }
