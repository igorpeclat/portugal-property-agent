import pytest
from unittest.mock import MagicMock, AsyncMock
from portugal_property_agent.utils.scoring import LLMOpportunityScorer
from portugal_property_agent.models import Property, ListingType, PropertySource
from portugal_property_agent.config import Settings

@pytest.fixture
def mock_settings():
    settings = Settings()
    settings.ollama_api_url = "http://mock-ollama:11434"
    settings.ollama_model = "test-model"
    return settings

@pytest.fixture
def mock_ollama_client(monkeypatch):
    mock_client = MagicMock()
    mock_client.generate_score = AsyncMock(return_value=(85.0, "Great value!"))
    
    # Mock the OllamaClient constructor to return our mock_client
    monkeypatch.setattr(
        "portugal_property_agent.utils.scoring.OllamaClient",
        lambda settings: mock_client
    )
    return mock_client

@pytest.mark.asyncio
async def test_llm_opportunity_scorer(mock_settings, mock_ollama_client):
    """Test the LLMOpportunityScorer."""
    scorer = LLMOpportunityScorer(mock_settings)
    
    prop = Property(
        external_id="123",
        source=PropertySource.IDEALISTA,
        url="http://example.com",
        title="Test Property",
        listing_type=ListingType.RENT,
        property_type="apartment",
        municipality="Test Municipality",
        district="Test District",
        price=1000,
    )
    
    score, justification = await scorer.score(prop)
    
    assert score == 85.0
    assert justification == "Great value!"
    mock_ollama_client.generate_score.assert_called_once_with(prop)

@pytest.mark.asyncio
async def test_llm_opportunity_scorer_rejected(mock_settings, mock_ollama_client):
    """Test that the LLMOpportunityScorer rejects properties that fail mandatory filters."""
    scorer = LLMOpportunityScorer(mock_settings)
    
    # This property should be rejected by the default filters (no price)
    prop = Property(
        external_id="123",
        source=PropertySource.IDEALISTA,
        url="http://example.com",
        title="Test Property",
        listing_type=ListingType.RENT,
        property_type="apartment",
        municipality="Test Municipality",
        district="Test District",
        price=0,
    )
    
    score, justification = await scorer.score(prop)
    
    assert score == 0.0
    assert justification == "Rejected by mandatory filters."
    mock_ollama_client.generate_score.assert_not_called()
