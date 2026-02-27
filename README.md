# Multi-CSV Product Analyzer & Comparator

Streamlit app for analyzing scraped supplier data from Alibaba, AliExpress, and 1688 to find the best offers for automotive painting supplies.

## Setup

```bash
pip install -r requirements.txt
streamlit run supply.py
```

Opens at `http://localhost:8501`.

## How to Use

1. Upload one or more CSV files (all must share the same column structure)
2. Use sidebar filters to narrow down products (search, price, MOQ, country, city, marketplace, category, match status)
3. Navigate through the 8 tabs to analyze and compare

## Tabs

| Tab | Purpose |
|-----|---------|
| **Data Overview** | Browse all products, see price outliers, cross-category summary |
| **Supplier Analysis** | Supplier reliability vs price scatter, top suppliers by reliability |
| **Product Analysis** | Match score distribution, most matched/unmatched requirements, data source breakdown |
| **Price Analysis** | Price distribution, price vs MOQ, bulk discount opportunities, price by category |
| **Recommendations** | 5-factor weighted scoring with per-category normalization, best pick per category |
| **Compare Products** | Side-by-side comparison with radar chart overlay |
| **Shortlist** | Save and export your favorite products with notes |
| **Cost Calculator** | Total order cost using tiered pricing, cross-supplier cost comparison at any quantity |

## Scoring System

Products are ranked using 5 weighted factors (adjustable via sliders):

| Factor | Default Weight | Description |
|--------|---------------|-------------|
| Price | 0.25 | Lower is better, normalized **per category** |
| Requirement Match | 0.30 | Proportion of matched requirements (0-1) |
| Supplier Reliability | 0.20 | Composite of log-scaled orders + transactions + avg match score |
| Bulk Discount | 0.15 | % price drop from first to last quantity tier |
| Low MOQ | 0.10 | Lower MOQ is better, normalized per category |

Price and MOQ are normalized per product category to avoid comparing compressor prices to tape prices.

## CSV Format

All CSV files must have these columns:

```
Product id, reference_id, Product title, Supplier name, Price, MOQ,
Product image, City, Country, Data source, Order count, Quantity prices,
Recommendation rationale, Site, Transactions
```

- **Price**: Single value (`$3`) or range (`$170-188`)
- **MOQ**: Value with unit (`100 rolls`, `1 set`)
- **Quantity prices**: Pipe-separated JSON tiers (`{'unit': 'set', 'quantityMin': 1, 'quantityMax': 9, 'price': '$188'} | ...`)
- **Recommendation rationale**: JSON with `allMatched`, `matchedRequirements`, `notMatchedRequirements`, `matchedEvidence`, `notMatchedEvidence`
- **Transactions**: Formatted string (`US $150,000+`) or `{}` for missing

## Data Handling

- Missing numeric values (price, MOQ) are filled with **category median**, then 0 as fallback
- Missing text fields (country, city, supplier) are filled with `"Unknown"`
- Garbled units are normalized (`piees` -> `piece`, `artons` -> `carton`, `pak` -> `pack`)
- Price outliers are flagged per category using the IQR method
- Product URLs are constructed from Product ID + Data source (1688 falls back to search when IDs aren't real offer IDs)

## Dependencies

- streamlit >= 1.28.0
- pandas >= 2.0.0
- numpy >= 1.24.0
- plotly >= 5.18.0
