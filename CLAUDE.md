# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Purpose

Streamlit app that normalizes scraped supplier CSV data and ranks offers to help choose the best suppliers for automotive painting supplies. Single-file app: `supply.py`.

## Commands

```bash
pip install -r requirements.txt    # Install dependencies
streamlit run supply.py            # Run app at http://localhost:8501
pytest                             # Run tests (if added)
ruff check .                       # Lint
mypy supply.py                     # Type check
```

## Architecture

`supply.py` has three sections:

1. **Parsing & normalization** (top): `parse_price`, `parse_moq`, `parse_quantity_prices`, `parse_recommendation_rationale`, `normalize_unit` (fuzzy unit mapping via `UNIT_MAP`), `compute_match_score`, `compute_bulk_discount`, `get_best_unit_price`, `normalize_minmax`
2. **Data pipeline** (`load_data` + `clean_dataframe`): loads CSVs, parses all fields, derives computed columns (`match_score`, `bulk_discount`, `best_unit_price`, `product_category`, `marketplace_type`, `supplier_reliability`). Supplier reliability is computed per-supplier then merged back.
3. **Streamlit UI** (`main`): sidebar filters (price, MOQ, country, city, supplier, marketplace, category, match status) + 6 tabs (Data Overview, Supplier Analysis, Product Analysis, Price Analysis, Recommendations, Compare Products)

### Scoring system (Recommendations tab)

5-factor weighted score: price (per-category normalized), requirement match (proportional 0-1), supplier reliability (log-scaled orders + transactions + avg match), bulk discount depth, low MOQ. **Price is normalized per product_category** to avoid comparing compressor prices to tape prices.

### CSV data columns

All 12 CSV files share: Product id, reference_id, Product title, Supplier name, Price, MOQ, Product image, City, Country, Data source, Order count, Quantity prices, Recommendation rationale, Site, Transactions.

`Recommendation rationale` is JSON with: `allMatched`, `matchedRequirements`, `matchedEvidence`, `notMatchedRequirements`, `notMatchedEvidence`.

## Code Style

- Type hints on all functions. `snake_case` functions, `UPPER_SNAKE_CASE` constants.
- f-strings for formatting. Lines under 100 chars.
- Specific exception types only (no bare `except:`).
- Use `@st.cache_data` for expensive computations.
- Import order: stdlib, third-party, local.
