# Spec: Implement a New Scraper for OLX

## 1. Overview

This track focuses on expanding the data sources of the Portugal Property Agent by adding a new scraper for OLX.pt, a popular online marketplace in Portugal.

## 2. Requirements

- The new scraper should be able to extract property listings from OLX.pt based on the existing search criteria (location, price, etc.).
- The extracted data should be normalized to match the existing `Property` model in `models.py`.
- The scraper should be integrated into the main agent's scanning process.
- The scraper should be robust and handle potential website structure changes gracefully.

## 3. Out of Scope

- This track does not include any changes to the notification system or the scoring algorithm.
- The scraper will only focus on the property section of OLX.pt.
