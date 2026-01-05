import pytest
from pathlib import Path
from unittest.mock import AsyncMock, patch, MagicMock
from portugal_property_agent.agent import PropertyAgent
from portugal_property_agent.config import Settings
from portugal_property_agent.models import ListingType, Property, PropertySource
from portugal_property_agent.utils.scoring import LLMOpportunityScorer, OpportunityScorer

@pytest.fixture
def mock_settings_llm():
    settings = Settings()
    settings.scoring_method = "llm"
    settings.ollama_api_url = "http://mock-ollama:11434"
    settings.ollama_model = "test-model"
    settings.database_path = Path(":memory:") # Use in-memory database for testing
    return settings

@pytest.fixture
def mock_settings_rules():
    settings = Settings()
    settings.scoring_method = "rules"
    settings.database_path = Path(":memory:") # Use in-memory database for testing
    return settings

@pytest.fixture
def mock_llm_scorer(monkeypatch):
    mock_instance = AsyncMock()
    mock_instance.score.return_value = (90.0, "LLM says this is a great deal!")
    
    monkeypatch.setattr(
        "portugal_property_agent.agent.LLMOpportunityScorer",
        MagicMock(return_value=mock_instance)
    )
    monkeypatch.setattr(
        "portugal_property_agent.utils.LLMOpportunityScorer",
        MagicMock(return_value=mock_instance)
    )
    return mock_instance


@pytest.mark.asyncio
async def test_agent_uses_llm_scorer(mock_settings_llm, mock_llm_scorer):
    """Test that the agent uses the LLM scorer when configured."""
    agent = PropertyAgent(settings=mock_settings_llm, scrape_mode="direct")
    await agent.startup()

    try:
        # Mock the scraper to return a dummy property
        with patch("portugal_property_agent.scrapers.casa_sapo.CasaSapoScraper.scrape", AsyncMock()) as mock_scrape:
            prop = Property(
                external_id="test_llm_1",
                source=PropertySource.CASA_SAPO,
                url="http://test.com/llm1",
                title="LLM Test Property",
                listing_type=ListingType.BUY,
                property_type="apartment",
                municipality="Test Municipality",
                district="Test District",
                price=250000,
                area_m2=100,
                bedrooms=3,
            )
            mock_scrape.return_value = [prop]

            report = await agent.run_scan(listing_type=ListingType.BUY, send_notifications=False)

            assert len(report.new_listings) == 1
            assert report.new_listings[0].opportunity_score == 90.0
            assert report.new_listings[0].justification == "LLM says this is a great deal!"
            mock_llm_scorer.score.assert_called_once()

    finally:
        await agent.shutdown()

@pytest.mark.asyncio
async def test_agent_uses_rules_scorer(mock_settings_rules):
    """Test that the agent uses the rule-based scorer when configured."""
    agent = PropertyAgent(settings=mock_settings_rules, scrape_mode="direct")
    await agent.startup()

    try:
        # Mock the scraper to return a dummy property
        with patch("portugal_property_agent.scrapers.casa_sapo.CasaSapoScraper.scrape", AsyncMock()) as mock_scrape:
            prop = Property(
                external_id="test_rules_1",
                source=PropertySource.CASA_SAPO,
                url="http://test.com/rules1",
                title="Rules Test Property",
                listing_type=ListingType.BUY,
                property_type="apartment",
                municipality="Test Municipality",
                district="Test District",
                price=250000,
                area_m2=100,
                bedrooms=3,
            )
            mock_scrape.return_value = [prop]

            report = await agent.run_scan(send_notifications=False)

            assert isinstance(agent.scorer, OpportunityScorer)
            assert len(report.new_listings) == 1
            # The exact score will depend on the rule-based scorer's logic
            assert report.new_listings[0].opportunity_score > 0
            assert report.new_listings[0].justification is None

    finally:
        await agent.shutdown()
