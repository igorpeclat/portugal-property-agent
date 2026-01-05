import pytest
from unittest.mock import MagicMock, patch
from portugal_property_agent.scrapers.olx import OlxScraper
from portugal_property_agent.models import Property, SearchCriteria, ListingType, PropertySource

@pytest.fixture
def mock_apify_client():
    with patch('portugal_property_agent.scrapers.base.ApifyClient') as mock_client:
        yield mock_client

@pytest.fixture
def mock_settings(monkeypatch):
    mock_settings = MagicMock()
    mock_settings.apify_token = "dummy_token"
    monkeypatch.setattr(
        "portugal_property_agent.scrapers.base.get_settings", lambda: mock_settings
    )
    return mock_settings

@pytest.fixture
def olx_scraper(mock_settings):
    return OlxScraper()

def test_build_input(olx_scraper):
    criteria = SearchCriteria(
        listing_type=ListingType.RENT,
        locations=["viana-do-castelo"],
        min_bedrooms=2,
        max_price=800,
    )
    expected_url = "https://www.olx.pt/imoveis/apartamentos-casas-a-venda/apartamentos-arrenda/viana-do-castelo/?search%5Bfilter_float_price%3Ato%5D=800&search%5Bfilter_enum_tipologia%5D%5B0%5D=t2"
    result = olx_scraper.build_input(criteria)
    assert result["urls"][0]["url"] == expected_url

def test_parse_result(olx_scraper):
    item = {
        "ID": "12345",
        "URL": "https://www.olx.pt/imoveis/apartamentos-casas-a-venda/apartamentos-arrenda/viana-do-castelo/anuncio/apartamento-t2-ID12345.html",
        "Name/Title": "Apartamento T2 para arrendar",
        "Price": {"price": "750 €"},
        "Location": "Viana do Castelo, Viana do Castelo",
        "Description": "Excelente apartamento T2...",
        "Image": ["http://example.com/img1.jpg"],
        "Parameters": [
            {"key": "tipologia", "value": "T2"},
            {"key": "area-util", "value": "100 m²"},
            {"key": "condicao", "value": "apartamento"},
            {"key": "casas-de-banho", "value": "2"},
            {"key": "certificado-energetico", "value": "A"},
        ],
    }
    result = olx_scraper.parse_result(item)
    assert isinstance(result, Property)
    assert result.external_id == "12345"
    assert result.price == 750.0
    assert result.bedrooms == 2
    assert result.area_m2 == 100.0
    assert result.bathrooms == 2
    assert result.energy_rating == "A"
    assert result.source == PropertySource.OLX

@pytest.mark.asyncio
async def test_scrape(olx_scraper, mock_apify_client):
    criteria = SearchCriteria(listing_type=ListingType.RENT, locations=["viana-do-castelo"])
    
    # Mock the Apify client call
    mock_run = {"defaultDatasetId": "test_dataset_id"}
    mock_apify_client.return_value.actor.return_value.call.return_value = mock_run

    # Mock the dataset items
    mock_items = [{
        "ID": "12345",
        "URL": "https://www.olx.pt/imoveis/apartamentos-casas-a-venda/apartamentos-arrenda/viana-do-castelo/anuncio/apartamento-t2-ID12345.html",
        "Name/Title": "Apartamento T2 para arrendar",
        "Price": {"price": "750 €"},
        "Location": "Viana do Castelo, Viana do Castelo",
        "Description": "Excelente apartamento T2...",
        "Image": ["http://example.com/img1.jpg"],
        "Parameters": [
            {"key": "tipologia", "value": "T2"},
            {"key": "area-util", "value": "100 m²"},
        ],
    }]
    mock_apify_client.return_value.dataset.return_value.iterate_items.return_value = mock_items

    results = await olx_scraper.scrape(criteria)
    assert len(results) == 1
    assert results[0].external_id == "12345"
