# Spec: Optional LLM-based Property Scoring

## 1. Overview

This feature will introduce an optional, advanced property scoring mechanism powered by a local Large Language Model (LLM). Users will be able to choose between the existing rule-based "Smart Property Scoring" system and the new LLM-based system. This provides a more flexible and context-aware property evaluation method while retaining the original, deterministic scoring logic as an option.

## 2. Functional Requirements

### 2.1. LLM Integration

- The agent will integrate with a local LLM via Ollama.
- A new Python module will be created to handle all interactions with the Ollama API.

### 2.2. LLM-based Scoring

- A new `LLMOpportunityScorer` class will be created, alongside the existing `OpportunityScorer`.
- When selected, the `LLMOpportunityScorer` will accept a `Property` object as input.
- It will construct a detailed prompt containing the following information:
    - **User Preferences:** Key preferences from the `config.py` file, such as `min_bedrooms`, `max_price_rent`, `max_price_buy`, and `min_area_m2`.
    - **Market Data:** Contextual market data for the property's location from the `TARGET_LOCATIONS` dictionary in `config.py`. This includes average prices, safety scores, and family-friendliness scores.
    - **Property Data:** The full details of the property being scored, including its price, location, size, features, and description.
- The prompt will instruct the LLM to act as a real estate expert and score the property based on its suitability for a family looking for a good deal in a safe, family-friendly area, taking into account the provided user preferences and market data.
- The LLM's response will be parsed to extract:
    - A single numerical score between 0 and 100.
    - A short, one-sentence justification for the score.
- This score and justification will be stored with the property data.

### 2.3. Configuration

- A new setting in the `.env` file will allow users to choose the scoring method: `rules` (default) or `llm`.
- The specific Ollama model to be used (e.g., `llama2`, `mistral`) will be configurable in the `.env` file.
- The Ollama API endpoint will also be configurable.

## 3. Non-Functional Requirements

- **Privacy:** When the `llm` scoring method is used, all LLM processing will happen locally to ensure user data and property details are not sent to third-party services.
- **Cost:** The `llm` scoring method will not rely on paid, cloud-based LLM APIs, avoiding quota limits and subscription fees.
- **Performance:** The local LLM should be able to score properties in a reasonable amount of time to not significantly slow down the property scanning process.

## 4. Acceptance Criteria

- A new `LLMOpportunityScorer` class is created.
- A new configuration option, `SCORING_METHOD`, is added to the settings to select between `rules` and `llm`.
- When `SCORING_METHOD` is set to `llm`, the agent connects to a local Ollama instance and uses the specified model to score properties.
- For each property, the agent generates a prompt containing user preferences, market data, and property data, sends it to the LLM, and receives a response.
- The agent correctly parses the LLM's response to extract a numerical score and a justification sentence.
- The new score and justification are saved to the database and displayed in the daily email report.
- When `SCORING_METHOD` is set to `rules`, the agent uses the existing `OpportunityScorer` and functions as before.

## 5. Out of Scope

- A user interface for configuring the LLM or the scoring prompt.
- A mechanism for fine-tuning the local LLM.
- The ability for users to ask ad-hoc natural language questions about properties (this will be considered for a future track).
