# Technology Stack

This document outlines the technology stack used in the Portugal Property Agent project.

## Programming Language

- **Python:** The project is written in Python, requiring version 3.11 or higher.

## Frameworks and Libraries

### Core Functionality
- **Apify Client:** Used for web scraping and automation.
- **Playwright:** Used for browser automation to interact with dynamic websites.
- **httpx:** A modern, asynchronous HTTP client used for making web requests.
- **APScheduler:** Handles scheduling of automated tasks, such as running the property scan every 6 hours.
- **Pydantic:** Used for data validation and settings management.
- **aiosqlite:** Provides asynchronous access to the SQLite database for storing property data.
- **Jinja2:** Used for templating HTML email reports.

### Notifications
- **python-telegram-bot:** Powers the instant notifications sent to Telegram.
- **aiosmtplib:** An asynchronous SMTP client for sending email notifications.

### Command-Line Interface (CLI)
- **Typer:** Used to create the command-line interface.
- **Rich:** Provides rich text and beautiful formatting in the terminal.

### Apify Actors
- **Idealista Scraper:** `igolaizola/idealista-scraper`
- **OLX Scraper:** `ecomscrape/olx-product-search-scraper`

### Development and Tooling
- **pytest:** The framework used for running automated tests.
- **ruff:** A fast Python linter, used for code quality checks.
- **mypy:** A static type checker for Python.
- **hatchling:** The build backend used for packaging the project.
