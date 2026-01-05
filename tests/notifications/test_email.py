import pytest
from portugal_property_agent.notifications.email import EmailNotifier
from portugal_property_agent.models import Property, ListingType, PropertySource, OpportunityReport
from datetime import datetime

@pytest.fixture
def email_notifier():
    return EmailNotifier()

def test_email_rendering_with_justification(email_notifier):
    prop = Property(
        external_id="test_email_1",
        source=PropertySource.IDEALISTA,
        url="http://example.com",
        title="Test Property",
        listing_type=ListingType.RENT,
        property_type="apartment",
        municipality="Test Municipality",
        district="Test District",
        price=1000,
        opportunity_score=85,
        justification="This is a test justification from LLM."
    )
    
    report = OpportunityReport(
        generated_at=datetime.utcnow(),
        total_properties_scanned=1,
        top_opportunities=[prop]
    )
    
    prop_dict = email_notifier._property_to_dict(prop)
    assert prop_dict["justification"] == "This is a test justification from LLM."
    
    html = email_notifier.template.render(
        report_date="Today",
        total_scanned=1,
        rent_count=1,
        buy_count=0,
        hot_deals_count=1,
        rent_properties=[prop_dict],
        buy_properties=[],
        price_drops=[]
    )
    
    assert "This is a test justification from LLM." in html
