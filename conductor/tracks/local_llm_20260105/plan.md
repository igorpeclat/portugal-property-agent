# Plan: Optional LLM-based Property Scoring

This plan outlines the steps to implement an optional, LLM-based property scoring system.

## Phase 1: LLM Integration and Configuration [checkpoint: db23077]

- [x] **Task:** Create a new module `src/portugal_property_agent/llm/ollama.py` to handle interactions with the Ollama API. db23077
    - [x] Sub-task: Implement a function to connect to the Ollama server.
    - [x] Sub-task: Implement a function to generate a score and justification from a property's data using a given model.
- [x] **Task:** Add new configuration settings to `src/portugal_property_agent/config.py` and `.env.example`. db23077
    - [x] Sub-task: Add `SCORING_METHOD` to the settings, with allowed values `rules` and `llm`.
    - [x] Sub-task: Add `OLLAMA_MODEL` and `OLLAMA_API_URL` to the settings.
- [x] **Task:** Conductor - User Manual Verification 'LLM Integration and Configuration' (Protocol in workflow.md) e3a3073

## Phase 2: LLM Scorer Implementation [checkpoint: db23077]

- [x] **Task:** Create a new `LLMOpportunityScorer` class in `src/portugal_property_agent/utils/scoring.py`. db23077
    - [x] Sub-task: The scorer's `score` method should take a `Property` object as input.
    - [x] Sub-task: The `score` method should construct a detailed prompt including user preferences, market data, and property data.
    - [x] Sub-task: The `score` method should call the Ollama module to get a score and justification.
    - [x] Sub-task: The `score` method should parse the LLM's response and return the score and justification.
- [x] **Task:** Write unit tests for the `LLMOpportunityScorer`. db23077
    - [x] Sub-task: Create a new test file `tests/utils/test_scoring.py`.
    - [x] Sub-task: Mock the Ollama API client and write tests to verify that the `LLMOpportunityScorer` constructs the correct prompt and parses the response correctly.
- [x] **Task:** Conductor - User Manual Verification 'LLM Scorer Implementation' (Protocol in workflow.md) e3a3073

## Phase 3: Integration into the Agent [checkpoint: e3a3073]

- [x] **Task:** Modify the `PropertyAgent` class in `src/portugal_property_agent/agent.py` to use the selected scorer. 5e3e41a
    - [x] Sub-task: In the `__init__` method, instantiate the correct scorer based on the `SCORING_METHOD` setting.
    - [x] Sub-task: Ensure that the `run_scan` method uses the selected scorer.
- [x] **Task:** Update the database and email report to include the LLM's justification. 5e3e41a
    - [x] Sub-task: Modify the `Property` model to include an optional `justification` field.
    - [x] Sub-task: Update the database schema and `upsert_property` method to store the justification.
    - [x] Sub-task: Update the email template in `src/portugal_property_agent/notifications/email.py` to display the justification next to the score.
- [x] **Task:** Write integration tests to verify the end-to-end functionality. 5e3e41a
    - [x] Sub-task: Create a new test file `tests/test_agent_llm.py`.
    - [x] Sub-task: Write a test that runs the agent with `SCORING_METHOD=llm` and verifies that the correct scorer is used and the results are saved to the database.
- [x] **Task:** Conductor - User Manual Verification 'Integration into the Agent' (Protocol in workflow.md) e3a3073
