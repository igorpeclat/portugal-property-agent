"""Ollama client for property scoring."""

import httpx
from portugal_property_agent.config import Settings
from portugal_property_agent.models import Property

class OllamaClient:
    """Client for interacting with the Ollama API."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.client = httpx.AsyncClient(
            base_url=self.settings.ollama_api_url,
            timeout=120.0
        )

    async def generate_score(self, property: Property) -> tuple[float, str]:
        """
        Generate a score and justification for a property using the LLM.
        """
        prompt = self._build_prompt(property)
        payload = {
            "model": self.settings.ollama_model,
            "prompt": prompt,
            "stream": False,
        }
        response = await self.client.post("/api/generate", json=payload)
        response.raise_for_status()
        
        # Assuming the response is a JSON with a "response" field
        # containing the score and justification.
        # Example: "85 - Great value for the area with a large garden"
        llm_response = response.json().get("response", "")
        
        # Parse the response
        try:
            score_str, justification = llm_response.split(" - ", 1)
            score = float(score_str)
        except ValueError:
            score = 0.0
            justification = "Could not parse score from LLM response."
            
        return score, justification

    def _build_prompt(self, property: Property) -> str:
        """Build the prompt for the LLM."""
        # This is a simplified prompt. A more complex prompt would be needed for better results.
        return f"""
        As a real estate expert in Portugal, score this property for a family looking for a good deal.
        Score from 0 to 100, where 100 is a perfect match.
        Return the score and a one-sentence justification, separated by " - ".

        User Preferences:
        - Min Bedrooms: {self.settings.min_bedrooms}
        - Max Price (Rent): {self.settings.max_price_rent}
        - Max Price (Buy): {self.settings.max_price_buy}
        - Min Area (m2): {self.settings.min_area_m2}

        Property Details:
        - Title: {property.title}
        - Price: {property.price}
        - Location: {property.municipality}, {property.district}
        - Area: {property.area_m2} m2
        - Bedrooms: {property.bedrooms}
        - Description: {property.description}
        """
