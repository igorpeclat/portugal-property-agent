# Plan: Optional LLM-based Property Scoring

This plan outlines the steps to implement an optional, LLM-based property scoring system.

## Phase 1: LLM Integration and Configuration

- [x] **Task:** Create a new module `src/portugal_property_agent/llm/ollama.py` to handle interactions with the Ollama API. db23077
...
- [x] **Task:** Add new configuration settings to `src/portugal_property_agent/config.py` and `.env.example`. db23077
...
- [x] **Task:** Create a new `LLMOpportunityScorer` class in `src/portugal_property_agent/utils/scoring.py`. db23077
...
- [x] **Task:** Write unit tests for the `LLMOpportunityScorer`. db23077
...
- [x] **Task:** Modify the `PropertyAgent` class in `src/portugal_property_agent/agent.py` to use the selected scorer. 5e3e41a
...
- [x] **Task:** Update the database and email report to include the LLM's justification. 5e3e41a
...
- [x] **Task:** Write integration tests to verify the end-to-end functionality. 5e3e41a

    - [x] Sub-task: Create a new test file `tests/test_agent_llm.py`.
    - [x] Sub-task: Write a test that runs the agent with `SCORING_METHOD=llm` and verifies that the correct scorer is used and the results are saved to the database.
- [ ] **Task:** Conductor - User Manual Verification 'Integration into the Agent' (Protocol in workflow.md)
