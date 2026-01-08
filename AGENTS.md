# Repository Guidelines

## Project Structure & Module Organization
- `src/portugal_property_agent/` holds the application code, with feature areas split into `scrapers/`, `notifications/`, `storage/`, `reports/`, and `utils/`.
- `tests/` contains pytest tests. One-off scripts like `test_report.py` and `test_real_email.py` live at the repo root.
- `reports/` contains generated HTML reports (treat as outputs, not sources).
- `conductor/` holds project documentation and planning artifacts.

## Build, Test, and Development Commands
- `python -m venv .venv && source .venv/bin/activate`: create/activate a local virtualenv.
- `pip install -e .`: install runtime dependencies and the `property-agent` CLI.
- `pip install -e ".[dev]"`: install dev tools (pytest, ruff, mypy).
- `property-agent scan`: run a single property scan.
- `property-agent schedule`: run the scheduler (default every 6 hours).
- `pytest`: run the full test suite.
- `ruff check src/`: lint the source tree.
- `mypy src/`: run strict type checks.

## Coding Style & Naming Conventions
- Python 3.11, 4-space indentation, line length 100 (Ruff).
- Use `snake_case` for functions/variables, `PascalCase` for classes, and `UPPER_SNAKE_CASE` for constants.
- Prefer type hints; `mypy` runs in strict mode.

## Testing Guidelines
- Framework: `pytest` with `pytest-asyncio` where needed.
- Naming: files `tests/**/test_*.py`, tests as `test_*` functions.
- Add or update tests for scraper behavior, scoring logic, and notification flows.

## Commit & Pull Request Guidelines
- Commit messages follow Conventional Commits, e.g., `feat(agent): add LLM scoring` or `fix(scraper): handle empty results`.
- PRs should include a short description, test results (e.g., `pytest`), and any config or behavior changes.
- If the change affects generated HTML reports, attach a screenshot or a sample `reports/*.html` artifact.

## Configuration & Secrets
- Copy `.env.example` to `.env` and fill required values (Apify, Telegram, SMTP). Do not commit secrets.
- Use `property-agent config` to validate configuration locally.
