from typing import Any
from urllib.parse import quote
import streamlit as st
import pandas as pd
import numpy as np
import json
import re
import plotly.express as px
import plotly.graph_objects as go
from collections import Counter

# ------------------------------
# Constants
# ------------------------------
UNIT_MAP: dict[str, str] = {
    'piees': 'piece', 'piee': 'piece', 'piece': 'piece', 'pieces': 'piece',
    'set': 'set', 'sets': 'set',
    'liters': 'liter', 'liter': 'liter', 'litres': 'liter', 'litre': 'liter',
    'kilograms': 'kilogram', 'kilogram': 'kilogram', 'kg': 'kilogram',
    'rolls': 'roll', 'roll': 'roll',
    'boxes': 'box', 'box': 'box',
    'artons': 'carton', 'arton': 'carton', 'cartons': 'carton', 'carton': 'carton',
    'bags': 'bag', 'bag': 'bag',
    'units': 'unit', 'unit': 'unit',
    'barrels': 'barrel', 'barrel': 'barrel',
    'packs': 'pack', 'pak': 'pack', 'pack': 'pack',
    'ase': 'case', 'case': 'case', 'cases': 'case',
    'pairs': 'pair', 'pair': 'pair',
    'sheets': 'sheet', 'sheet': 'sheet',
    'meters': 'meter', 'meter': 'meter',
}

MARKETPLACE_MAP: dict[str, str] = {
    'Alibaba.com': 'B2B International',
    'aliexpress.com': 'B2C International',
    '1688.com': 'B2B Domestic CN',
}

# ------------------------------
# Parsing functions
# ------------------------------
def normalize_unit(unit_str: str) -> str:
    """Normalize garbled/variant unit strings to a canonical form."""
    if not unit_str:
        return ''
    key = unit_str.strip().lower()
    return UNIT_MAP.get(key, key)


def parse_price(price_str: Any) -> tuple[float, float]:
    """Convert price string to min and max floats."""
    if pd.isna(price_str) or price_str == '':
        return np.nan, np.nan
    clean = re.sub(r'[^\d.-]', ' ', str(price_str))
    parts = re.split(r'[-\s]+', clean.strip())
    nums = [float(p) for p in parts if p]
    if len(nums) == 1:
        return nums[0], nums[0]
    elif len(nums) >= 2:
        return min(nums), max(nums)
    return np.nan, np.nan


def parse_moq(moq_str: Any) -> tuple[float, str]:
    """Extract numeric MOQ and normalized unit."""
    if pd.isna(moq_str) or moq_str == '':
        return np.nan, ''
    match = re.search(r'(\d+\.?\d*)', str(moq_str))
    value = float(match.group(1)) if match else np.nan
    unit = re.sub(r'[\d\s.,-]', '', str(moq_str)).strip()
    return value, normalize_unit(unit)


def parse_quantity_prices(qp_str: Any) -> list[dict[str, Any]]:
    """Parse quantity prices field into list of dicts with normalized units."""
    if pd.isna(qp_str) or qp_str == '':
        return []
    parts = str(qp_str).split('|')
    parsed = []
    for part in parts:
        part = part.strip()
        if part.startswith('{') and part.endswith('}'):
            try:
                fixed = part.replace("'", '"')
                d = json.loads(fixed)
                if 'unit' in d:
                    d['unit'] = normalize_unit(str(d['unit']))
                parsed.append(d)
            except (json.JSONDecodeError, ValueError):
                pass
    return parsed


def parse_recommendation_rationale(rr_str: Any) -> dict[str, Any]:
    """Parse recommendation rationale JSON."""
    if pd.isna(rr_str) or rr_str == '':
        return {}
    try:
        return json.loads(str(rr_str))
    except (json.JSONDecodeError, ValueError):
        return {}


def parse_order_count(oc_str: Any) -> int:
    """Convert order count string to integer."""
    if pd.isna(oc_str) or oc_str == '' or oc_str == '{}':
        return 0
    try:
        return int(str(oc_str))
    except (ValueError, TypeError):
        return 0


def parse_transactions(trans_str: Any) -> float:
    """Extract numeric value from transactions field (e.g., 'US $38,000+')."""
    if pd.isna(trans_str) or trans_str == '' or trans_str == '{}':
        return 0.0
    match = re.search(r'[\d,]+', str(trans_str))
    if match:
        num_str = match.group().replace(',', '')
        return float(num_str)
    return 0.0


# ------------------------------
# Scoring helpers
# ------------------------------
def compute_match_score(rationale_dict: Any) -> float:
    """Return 0.0-1.0 based on fraction of requirements matched."""
    if not isinstance(rationale_dict, dict) or not rationale_dict:
        return 0.0
    matched = rationale_dict.get('matchedRequirements', [])
    not_matched = rationale_dict.get('notMatchedRequirements', [])
    total = len(matched) + len(not_matched)
    if total == 0:
        return 0.0
    return len(matched) / total


def compute_bulk_discount(quantity_prices_list: list) -> float:
    """Return fractional discount from first tier to last tier.
    E.g., if price drops from $20 to $5, returns 0.75 (75% discount).
    """
    if not quantity_prices_list or len(quantity_prices_list) < 2:
        return 0.0
    prices = []
    for tier in quantity_prices_list:
        p = tier.get('price', '')
        nums = re.findall(r'[\d.]+', str(p).replace(',', ''))
        if nums:
            prices.append(float(nums[0]))
    if len(prices) < 2 or prices[0] == 0:
        return 0.0
    return max(0.0, (prices[0] - prices[-1]) / prices[0])


def get_best_unit_price(row: pd.Series) -> float:
    """Return the lowest price available (deepest tier or price_min).
    Never returns NaN — falls back to 0.0.
    """
    tiers = row['quantity_prices_list']
    if tiers:
        last_tier_price_str = tiers[-1].get('price', '')
        nums = re.findall(r'[\d.]+', str(last_tier_price_str).replace(',', ''))
        if nums:
            return float(nums[0])
    price_min = row['price_min']
    if pd.notna(price_min):
        return float(price_min)
    return 0.0


def normalize_minmax(series: pd.Series) -> pd.Series:
    """Min-max normalize a series to 0-1, treating NaN as 0."""
    s = series.fillna(0)
    range_val = s.max() - s.min()
    if range_val == 0:
        return pd.Series(0.0, index=series.index)
    return (s - s.min()) / range_val


def compute_total_cost(row: pd.Series, quantity: float) -> float:
    """Compute total cost for a given order quantity using tiered pricing."""
    tiers = row['quantity_prices_list']
    if tiers:
        # Find the tier that matches the quantity
        for tier in reversed(tiers):
            q_min = tier.get('quantityMin', 0)
            try:
                q_min = float(q_min) if q_min else 0
            except (ValueError, TypeError):
                q_min = 0
            nums = re.findall(r'[\d.]+', str(tier.get('price', '')).replace(',', ''))
            if nums and quantity >= q_min:
                return quantity * float(nums[0])
    # Fallback to best_unit_price
    return quantity * row['best_unit_price']


def build_product_url(row: pd.Series) -> str:
    """Construct a marketplace URL from Product id, Data source, and Product title."""
    pid = str(row.get('Product id', ''))
    source = str(row.get('Data source', '')).lower()
    title = str(row.get('Product title', ''))
    if not pid or pid == 'nan':
        return ''
    if 'aliexpress' in source:
        return f"https://www.aliexpress.com/item/{pid}.html"
    if '1688' in source:
        # Real 1688 offer IDs are ~12 digits; scraped IDs (15-16 digits) aren't valid
        if len(pid) <= 13:
            return f"https://detail.1688.com/offer/{pid}.html"
        # Fallback: search 1688 by product title
        return f"https://s.1688.com/selloffer/offer_search.htm?keywords={quote(title[:80])}"
    if 'alibaba' in source:
        # Alibaba requires a slug before _ID.html
        slug = re.sub(r'[^a-zA-Z0-9]+', '-', title).strip('-')[:80]
        return f"https://www.alibaba.com/product-detail/{slug}_{pid}.html"
    return ''


def detect_price_outliers(df: pd.DataFrame) -> pd.Series:
    """Flag products with prices outside 1.5x IQR per category. Returns 'low'/'high'/''."""
    results = pd.Series('', index=df.index)
    for _, group in df.groupby('product_category'):
        prices = group['best_unit_price']
        if len(prices) < 4:
            continue
        q1 = prices.quantile(0.25)
        q3 = prices.quantile(0.75)
        iqr = q3 - q1
        if iqr == 0:
            continue
        low_bound = q1 - 1.5 * iqr
        high_bound = q3 + 1.5 * iqr
        results.loc[group.index] = np.where(
            prices < low_bound, 'low',
            np.where(prices > high_bound, 'high', '')
        )
    return results


# ------------------------------
# Load and clean data
# ------------------------------
def load_data(uploaded_files: Any) -> pd.DataFrame:
    dfs = []
    for file in uploaded_files:
        df = pd.read_csv(file)
        df['source_file'] = file.name
        dfs.append(df)
    if dfs:
        return pd.concat(dfs, ignore_index=True)
    return pd.DataFrame()


def clean_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df

    # Price
    df[['price_min', 'price_max']] = df['Price'].apply(
        lambda x: pd.Series(parse_price(x))
    )

    # MOQ (with normalized units)
    df[['moq_value', 'moq_unit']] = df['MOQ'].apply(
        lambda x: pd.Series(parse_moq(x))
    )

    # Quantity prices (with normalized units)
    df['quantity_prices_list'] = df['Quantity prices'].apply(parse_quantity_prices)

    # Recommendation rationale
    df['rationale_dict'] = df['Recommendation rationale'].apply(parse_recommendation_rationale)

    # Matched requirements (as list)
    df['matched_requirements'] = df['rationale_dict'].apply(
        lambda x: x.get('matchedRequirements', []) if isinstance(x, dict) else []
    )
    df['not_matched_list'] = df['rationale_dict'].apply(
        lambda x: x.get('notMatchedRequirements', []) if isinstance(x, dict) else []
    )
    df['all_matched'] = df['rationale_dict'].apply(
        lambda x: x.get('allMatched', False) if isinstance(x, dict) else False
    )

    # Match score (proportional)
    df['match_score'] = df['rationale_dict'].apply(compute_match_score)
    df['match_count'] = df['matched_requirements'].apply(len)

    # Order count numeric
    df['order_count_num'] = df['Order count'].apply(parse_order_count)

    # Transactions numeric
    df['transactions_value'] = df['Transactions'].apply(parse_transactions)

    # Bulk pricing
    df['bulk_discount'] = df['quantity_prices_list'].apply(compute_bulk_discount)
    df['best_unit_price'] = df.apply(get_best_unit_price, axis=1)

    # Product category from filename
    df['product_category'] = df['source_file'].apply(
        lambda x: x.replace('.csv', '').replace('-', ' ').replace('_', ' ')
    )

    # Fill missing raw fields with explicit placeholders instead of NaN
    df['Country'] = df['Country'].fillna('Unknown')
    df['City'] = df['City'].fillna('Unknown') if 'City' in df.columns else 'Unknown'
    df['Data source'] = df['Data source'].fillna('Unknown')
    df['Product image'] = df['Product image'].fillna('')
    df['Order count'] = df['Order count'].fillna('0')
    df['Transactions'] = df['Transactions'].fillna('0')

    # Marketplace type (after Data source is filled)
    df['marketplace_type'] = df['Data source'].map(MARKETPLACE_MAP).fillna('Unknown')

    # Product URL
    df['product_url'] = df.apply(build_product_url, axis=1)

    # Fill missing supplier names
    df['Supplier name'] = df.apply(
        lambda r: r['Supplier name'] if pd.notna(r['Supplier name']) and r['Supplier name'] != ''
        else f"Unknown ({r['Data source']})",
        axis=1
    )

    # Fill computed numeric NaN with category medians, then 0 as last resort
    for col in ['price_min', 'price_max', 'best_unit_price']:
        medians = df.groupby('product_category')[col].transform('median')
        df[col] = df[col].fillna(medians).fillna(0.0)

    for col in ['moq_value']:
        medians = df.groupby('product_category')[col].transform('median')
        df[col] = df[col].fillna(medians).fillna(1.0)

    # Price outlier detection per category
    df['price_outlier'] = detect_price_outliers(df)

    # Supplier reliability (computed per supplier, merged back)
    max_orders = max(df['order_count_num'].max(), 1)
    max_trans = max(df['transactions_value'].max(), 1)

    supplier_groups = df.groupby('Supplier name').agg(
        _total_orders=('order_count_num', 'sum'),
        _total_trans=('transactions_value', 'sum'),
        _avg_match=('match_score', 'mean'),
    ).reset_index()

    supplier_groups['supplier_reliability'] = (
        0.3 * np.log1p(supplier_groups['_total_orders']) / np.log1p(max_orders) +
        0.3 * np.log1p(supplier_groups['_total_trans']) / np.log1p(max_trans) +
        0.4 * supplier_groups['_avg_match']
    )
    df = df.merge(
        supplier_groups[['Supplier name', 'supplier_reliability']],
        on='Supplier name', how='left'
    )
    df['supplier_reliability'] = df['supplier_reliability'].fillna(0.1)

    return df


# ------------------------------
# Main app
# ------------------------------
def main():
    st.set_page_config(page_title="Product Analyzer", layout="wide")
    st.title("Multi-CSV Product Analyzer & Comparator")

    # Sidebar filters
    st.sidebar.header("Filter Products")

    uploaded_files = st.file_uploader(
        "Upload CSV files", type="csv", accept_multiple_files=True
    )

    if not uploaded_files:
        st.info("Please upload at least one CSV file.")
        return

    # Load and clean data (cache for performance)
    @st.cache_data
    def process_files(files):
        raw = load_data(files)
        cleaned = clean_dataframe(raw)
        return cleaned

    df = process_files(uploaded_files)

    # Initialize shortlist in session state
    if 'shortlist' not in st.session_state:
        st.session_state.shortlist = set()

    # --------------------------
    # KPI Dashboard
    # --------------------------
    st.success(f"Loaded {len(df)} products from {len(uploaded_files)} file(s).")
    kpi1, kpi2, kpi3, kpi4, kpi5 = st.columns(5)
    with kpi1:
        st.metric("Total Products", len(df))
    with kpi2:
        st.metric("Suppliers", df['Supplier name'].nunique())
    with kpi3:
        st.metric("Categories", df['product_category'].nunique())
    with kpi4:
        avg_match = df['match_score'].mean()
        st.metric("Avg Match", f"{avg_match:.0%}")
    with kpi5:
        n_outliers = (df['price_outlier'] != '').sum()
        st.metric("Price Outliers", n_outliers)

    # --------------------------
    # Sidebar filters
    # --------------------------
    # Text search
    search_query = st.sidebar.text_input("Search product titles", "")

    # Price filter
    min_price_global = float(df['price_min'].min())
    max_price_global = float(df['price_max'].max())
    if min_price_global < max_price_global:
        price_range = st.sidebar.slider(
            "Price range ($)",
            min_price_global,
            max_price_global,
            (min_price_global, max_price_global)
        )
    else:
        price_range = None

    # MOQ filter
    min_moq = float(df['moq_value'].min())
    max_moq = float(df['moq_value'].max())
    if min_moq < max_moq:
        moq_range = st.sidebar.slider(
            "MOQ range",
            min_moq,
            max_moq,
            (min_moq, max_moq)
        )
    else:
        moq_range = None

    # Country filter
    countries = sorted(df['Country'].dropna().unique())
    selected_countries = st.sidebar.multiselect("Country", countries)

    # City filter
    cities = sorted(df['City'].dropna().unique()) if 'City' in df.columns else []
    selected_cities = st.sidebar.multiselect("City", cities)

    # Supplier filter
    suppliers = df['Supplier name'].dropna().unique()
    selected_suppliers = st.sidebar.multiselect("Supplier", suppliers)

    # Marketplace filter
    marketplace_types = sorted(df['marketplace_type'].unique())
    selected_marketplaces = st.sidebar.multiselect("Marketplace type", marketplace_types)

    # Product category filter
    categories = sorted(df['product_category'].unique())
    selected_categories = st.sidebar.multiselect("Product category", categories)

    # Match status filter
    match_options = ['All', 'Fully matched', 'Partially matched']
    match_filter = st.sidebar.selectbox("Match status", match_options)

    # Apply filters (keep rows with missing data — never silently drop them)
    filtered_df = df.copy()
    if search_query:
        filtered_df = filtered_df[
            filtered_df['Product title'].str.contains(search_query, case=False, na=False)
        ]
    if price_range:
        has_price = filtered_df['price_min'].notna() & filtered_df['price_max'].notna()
        in_range = (
            (filtered_df['price_min'] >= price_range[0]) &
            (filtered_df['price_max'] <= price_range[1])
        )
        filtered_df = filtered_df[in_range | ~has_price]
    if moq_range:
        has_moq = filtered_df['moq_value'].notna()
        in_range = (
            (filtered_df['moq_value'] >= moq_range[0]) &
            (filtered_df['moq_value'] <= moq_range[1])
        )
        filtered_df = filtered_df[in_range | ~has_moq]
    if selected_countries:
        filtered_df = filtered_df[
            filtered_df['Country'].isin(selected_countries) | filtered_df['Country'].isna()
        ]
    if selected_cities:
        filtered_df = filtered_df[
            filtered_df['City'].isin(selected_cities) | filtered_df['City'].isna()
        ]
    if selected_suppliers:
        filtered_df = filtered_df[filtered_df['Supplier name'].isin(selected_suppliers)]
    if selected_marketplaces:
        filtered_df = filtered_df[filtered_df['marketplace_type'].isin(selected_marketplaces)]
    if selected_categories:
        filtered_df = filtered_df[filtered_df['product_category'].isin(selected_categories)]
    if match_filter == 'Fully matched':
        filtered_df = filtered_df[filtered_df['all_matched'] == True]
    elif match_filter == 'Partially matched':
        filtered_df = filtered_df[filtered_df['all_matched'] == False]

    st.sidebar.markdown(f"**Products after filter:** {len(filtered_df)}")

    # --------------------------
    # Tabs for different analyses
    # --------------------------
    tab1, tab2, tab3, tab4, tab5, tab6, tab7, tab8 = st.tabs([
        "Data Overview", "Supplier Analysis", "Product Analysis",
        "Price Analysis", "Recommendations", "Compare Products",
        "Shortlist", "Cost Calculator"
    ])

    # ---- Tab 1: Data Overview ----
    with tab1:
        st.subheader("Filtered Products")
        display_cols = [
            'Product title', 'Supplier name', 'Price', 'best_unit_price', 'MOQ',
            'Country', 'City', 'Data source', 'marketplace_type', 'Order count',
            'Transactions', 'match_score', 'all_matched', 'price_outlier',
            'product_category', 'product_url'
        ]
        display_cols = [col for col in display_cols if col in filtered_df.columns]
        st.dataframe(filtered_df[display_cols], use_container_width=True)

        # Show price outliers
        outlier_df = filtered_df[filtered_df['price_outlier'] != '']
        if not outlier_df.empty:
            st.subheader("Price Outliers")
            st.caption("Products with prices significantly outside the norm for their category (IQR method).")
            for _, row in outlier_df.iterrows():
                tag = "Suspiciously LOW" if row['price_outlier'] == 'low' else "Unusually HIGH"
                st.warning(f"**{tag}:** {row['Product title']} — ${row['best_unit_price']:.2f} "
                           f"({row['product_category']}, supplier: {row['Supplier name']})")

        # Cross-category summary
        if not filtered_df.empty:
            st.subheader("Cross-Category Summary")
            category_stats = filtered_df.groupby('product_category').agg(
                supplier_count=('Supplier name', 'nunique'),
                product_count=('Product id', 'count'),
                avg_price=('best_unit_price', 'mean'),
                avg_match=('match_score', 'mean'),
                pct_fully_matched=('all_matched', 'mean'),
            ).reset_index()
            category_stats['pct_fully_matched'] = (category_stats['pct_fully_matched'] * 100).round(1)
            category_stats = category_stats.rename(columns={
                'pct_fully_matched': '% Fully Matched',
                'avg_match': 'Avg Match Score',
                'avg_price': 'Avg Best Price ($)',
            })
            st.dataframe(category_stats.sort_values('Avg Match Score'), use_container_width=True)
            st.caption("Categories with low match scores need more sourcing effort.")

        # Download button
        csv = filtered_df.to_csv(index=False).encode('utf-8')
        st.download_button(
            label="Download filtered data as CSV",
            data=csv,
            file_name='filtered_products.csv',
            mime='text/csv'
        )

    # ---- Tab 2: Supplier Analysis ----
    with tab2:
        st.subheader("Supplier Summary")
        if filtered_df.empty:
            st.warning("No data after filtering.")
        else:
            supplier_stats = filtered_df.groupby('Supplier name').agg(
                product_count=('Product id', 'count'),
                total_orders=('order_count_num', 'sum'),
                total_transactions=('transactions_value', 'sum'),
                avg_price_min=('price_min', 'mean'),
                avg_match_score=('match_score', 'mean'),
                reliability=('supplier_reliability', 'first'),
                best_bulk_discount=('bulk_discount', 'max'),
                avg_moq=('moq_value', 'mean'),
                cities=('City', lambda x: ', '.join(x.dropna().unique())),
                countries=('Country', lambda x: ', '.join(x.dropna().unique())),
                categories=('product_category', lambda x: ', '.join(x.unique())),
            ).reset_index()
            supplier_stats = supplier_stats.sort_values('reliability', ascending=False)

            st.dataframe(supplier_stats, use_container_width=True)

            # Reliability vs Price scatter
            fig = px.scatter(
                supplier_stats, x='avg_price_min', y='reliability',
                size='product_count', hover_data=['Supplier name', 'cities', 'avg_match_score'],
                title='Supplier Reliability vs Average Price (size = product count)',
                labels={'avg_price_min': 'Avg Min Price ($)', 'reliability': 'Reliability Score'}
            )
            st.plotly_chart(fig, use_container_width=True)

            # Bar chart: top suppliers by reliability
            fig = px.bar(
                supplier_stats.head(15),
                x='Supplier name',
                y='reliability',
                title='Top 15 Suppliers by Reliability Score',
                labels={'reliability': 'Reliability Score'}
            )
            st.plotly_chart(fig, use_container_width=True)

    # ---- Tab 3: Product Analysis ----
    with tab3:
        st.subheader("Product Matching Analysis")
        if filtered_df.empty:
            st.warning("No data after filtering.")
        else:
            # Match status pie
            match_counts = filtered_df['all_matched'].value_counts().reset_index()
            match_counts.columns = ['Fully Matched', 'Count']
            match_counts['Fully Matched'] = match_counts['Fully Matched'].map({True: 'Yes', False: 'No'})
            fig = px.pie(match_counts, values='Count', names='Fully Matched',
                         title='Products Fully Meeting Requirements')
            st.plotly_chart(fig, use_container_width=True)

            # Match score distribution
            fig = px.histogram(
                filtered_df, x='match_score', nbins=20,
                title='Distribution of Match Scores (0 = no match, 1 = all matched)',
                labels={'match_score': 'Match Score'}
            )
            st.plotly_chart(fig, use_container_width=True)

            # Most common matched requirements
            all_reqs = []
            for reqs in filtered_df['matched_requirements']:
                all_reqs.extend(reqs)
            if all_reqs:
                req_counts = Counter(all_reqs).most_common()
                req_df = pd.DataFrame(req_counts, columns=['Requirement', 'Count'])
                fig = px.bar(req_df, x='Requirement', y='Count',
                             title='Frequency of Matched Requirements')
                st.plotly_chart(fig, use_container_width=True)

            # Most common UNMATCHED requirements
            all_not_matched = []
            for nm_list in filtered_df['not_matched_list']:
                all_not_matched.extend(nm_list)
            if all_not_matched:
                nm_counts = Counter(all_not_matched).most_common()
                nm_df = pd.DataFrame(nm_counts, columns=['Unmet Requirement', 'Count'])
                fig = px.bar(nm_df, x='Unmet Requirement', y='Count',
                             title='Most Frequently Unmet Requirements',
                             color_discrete_sequence=['#e74c3c'])
                st.plotly_chart(fig, use_container_width=True)
                st.caption("These requirements are hardest to find across all suppliers.")

            # Data source distribution
            source_counts = filtered_df['Data source'].value_counts().reset_index()
            source_counts.columns = ['Data source', 'Count']
            fig = px.pie(source_counts, values='Count', names='Data source',
                         title='Products by Data Source')
            st.plotly_chart(fig, use_container_width=True)

    # ---- Tab 4: Price Analysis ----
    with tab4:
        st.subheader("Price Analysis")
        if filtered_df.empty:
            st.warning("No data after filtering.")
        else:
            # Price distribution
            fig = px.histogram(
                filtered_df, x='price_min', nbins=30,
                title='Distribution of Minimum Prices',
                labels={'price_min': 'Price ($)'}
            )
            st.plotly_chart(fig, use_container_width=True)

            # Price vs MOQ scatter
            fig = px.scatter(
                filtered_df, x='moq_value', y='price_min',
                color='product_category', hover_data=['Product title', 'Supplier name'],
                title='Price vs MOQ (colored by category)',
                labels={'moq_value': 'MOQ', 'price_min': 'Min Price ($)'}
            )
            st.plotly_chart(fig, use_container_width=True)

            # Best unit price by category
            cat_price = filtered_df.groupby('product_category')['best_unit_price'].agg(['mean', 'min', 'max']).reset_index()
            cat_price.columns = ['Category', 'Avg', 'Min', 'Max']
            st.subheader("Price Range by Category")
            st.dataframe(cat_price.sort_values('Avg'), use_container_width=True)

            # Bulk pricing opportunities
            bulk_df = filtered_df[filtered_df['bulk_discount'] > 0].sort_values('bulk_discount', ascending=False)
            if not bulk_df.empty:
                st.subheader("Best Bulk Pricing Opportunities")
                fig = px.bar(
                    bulk_df.head(15),
                    x='Product title', y='bulk_discount',
                    color='Supplier name',
                    title='Top 15 Products by Bulk Discount Depth',
                    labels={'bulk_discount': 'Discount (first to last tier)'}
                )
                st.plotly_chart(fig, use_container_width=True)

            # Average price by supplier
            avg_price_supplier = filtered_df.groupby('Supplier name')['price_min'].mean().reset_index()
            avg_price_supplier = avg_price_supplier.sort_values('price_min', ascending=False).head(15)
            fig = px.bar(
                avg_price_supplier, x='Supplier name', y='price_min',
                title='Top 15 Suppliers by Average Min Price',
                labels={'price_min': 'Avg Min Price ($)'}
            )
            st.plotly_chart(fig, use_container_width=True)

    # ---- Tab 5: Recommendations ----
    with tab5:
        st.subheader("Product Recommendations")
        if filtered_df.empty:
            st.warning("No data after filtering.")
        else:
            st.markdown("Adjust weights for ranking criteria:")

            col1, col2, col3, col4, col5 = st.columns(5)
            with col1:
                w_price = st.slider("Price (lower=better)", 0.0, 1.0, 0.25, 0.05)
            with col2:
                w_match = st.slider("Requirement match", 0.0, 1.0, 0.30, 0.05)
            with col3:
                w_reliability = st.slider("Supplier reliability", 0.0, 1.0, 0.20, 0.05)
            with col4:
                w_bulk = st.slider("Bulk discount depth", 0.0, 1.0, 0.15, 0.05)
            with col5:
                w_moq = st.slider("Low MOQ (lower=better)", 0.0, 1.0, 0.10, 0.05)

            # Prepare scoring dataframe
            score_df = filtered_df.copy()

            # Normalize price PER CATEGORY (critical: don't compare compressor prices to tape prices)
            score_df['price_norm'] = score_df.groupby('product_category')['best_unit_price'].transform(
                lambda s: 1 - normalize_minmax(s)
            )
            score_df['match_norm'] = score_df['match_score']  # already 0-1
            score_df['reliability_norm'] = normalize_minmax(score_df['supplier_reliability'])
            score_df['bulk_norm'] = score_df['bulk_discount']  # already 0-1
            score_df['moq_norm'] = score_df.groupby('product_category')['moq_value'].transform(
                lambda s: 1 - normalize_minmax(np.log1p(s))
            )

            # Fill any NaN norms with 0
            for col in ['price_norm', 'match_norm', 'reliability_norm', 'bulk_norm', 'moq_norm']:
                score_df[col] = score_df[col].fillna(0)

            # Calculate composite score
            score_df['score'] = (
                w_price * score_df['price_norm'] +
                w_match * score_df['match_norm'] +
                w_reliability * score_df['reliability_norm'] +
                w_bulk * score_df['bulk_norm'] +
                w_moq * score_df['moq_norm']
            )

            # Sort and show top N
            top_n = st.slider("Number of top products to show", 5, 50, 10)
            top_products = score_df.sort_values('score', ascending=False).head(top_n)

            st.write("### Top Recommended Products")
            for i, (idx, row) in enumerate(top_products.iterrows()):
                with st.expander(f"{i+1}. {row['Product title']} (Score: {row['score']:.3f})"):
                    col_img, col_info = st.columns([1, 2])
                    with col_img:
                        img_val = row['Product image']
                        if img_val and not (isinstance(img_val, float) and pd.isna(img_val)):
                            st.image(img_val, width=150)
                    with col_info:
                        st.write(f"**Supplier:** {row['Supplier name']}")
                        if row.get('product_url'):
                            st.markdown(f"[View on {row['Data source']}]({row['product_url']})")
                        st.write(f"**Price:** {row['Price']}  |  **Best unit price:** ${row['best_unit_price']:.2f}")
                        st.write(f"**MOQ:** {row['MOQ']}")
                        st.write(f"**Country:** {row['Country']}  |  **City:** {row.get('City', 'N/A')}")
                        st.write(f"**Marketplace:** {row['marketplace_type']}")
                        st.write(f"**Order count:** {row['Order count']}  |  **Transactions:** {row['Transactions']}")
                        st.write(f"**Match score:** {row['match_score']:.0%}  ({row['match_count']} requirements matched)")
                        st.write(f"**Supplier reliability:** {row['supplier_reliability']:.2f}")
                        if row['bulk_discount'] > 0:
                            st.write(f"**Bulk discount:** {row['bulk_discount']:.0%} off at volume")

                        # Score breakdown
                        st.markdown("**Score breakdown:**")
                        breakdown = (
                            f"Price: {row['price_norm']:.2f} x {w_price:.2f} | "
                            f"Match: {row['match_norm']:.2f} x {w_match:.2f} | "
                            f"Reliability: {row['reliability_norm']:.2f} x {w_reliability:.2f} | "
                            f"Bulk: {row['bulk_norm']:.2f} x {w_bulk:.2f} | "
                            f"MOQ: {row['moq_norm']:.2f} x {w_moq:.2f}"
                        )
                        st.caption(breakdown)

                        # Show unmatched requirements as warning
                        not_matched = row.get('not_matched_list', [])
                        if not_matched:
                            st.warning(f"Unmet requirements: {', '.join(not_matched)}")

                        if row.get('rationale_dict'):
                            with st.expander("Full rationale"):
                                st.json(row['rationale_dict'])

                    # Shortlist toggle + note
                    col_sl, col_note = st.columns([1, 3])
                    with col_sl:
                        pid = str(row['Product id'])
                        is_shortlisted = pid in st.session_state.shortlist
                        if st.button(
                            "Remove from shortlist" if is_shortlisted else "Add to shortlist",
                            key=f"sl_{pid}"
                        ):
                            if is_shortlisted:
                                st.session_state.shortlist.discard(pid)
                            else:
                                st.session_state.shortlist.add(pid)
                            st.rerun()
                    with col_note:
                        note_key = f"note_{pid}"
                        note = st.text_input("Note", key=note_key, label_visibility="collapsed",
                                             placeholder="Add a note...")
                        if note:
                            st.session_state[note_key] = note

            # Per-category best pick
            st.write("### Best Pick Per Category")
            for cat in score_df['product_category'].unique():
                cat_best = score_df[score_df['product_category'] == cat].nlargest(1, 'score')
                if not cat_best.empty:
                    r = cat_best.iloc[0]
                    st.write(f"**{cat}:** {r['Product title']} — "
                             f"${r['best_unit_price']:.2f}, "
                             f"match {r['match_score']:.0%}, "
                             f"score {r['score']:.3f} "
                             f"({r['Supplier name']})")

            # Export recommendations
            if not top_products.empty:
                export_cols = [
                    'Product title', 'Supplier name', 'Price', 'best_unit_price',
                    'MOQ', 'Country', 'City', 'Data source', 'marketplace_type',
                    'match_score', 'supplier_reliability', 'bulk_discount',
                    'score', 'product_category', 'product_url'
                ]
                export_cols = [c for c in export_cols if c in top_products.columns]
                export_df = top_products[export_cols]
                csv_export = export_df.to_csv(index=False).encode('utf-8')
                st.download_button(
                    "Download Top Recommendations as CSV",
                    data=csv_export,
                    file_name='top_recommendations.csv',
                    mime='text/csv'
                )

    # ---- Tab 6: Compare Products ----
    with tab6:
        st.subheader("Compare Selected Products")
        if filtered_df.empty:
            st.warning("No data after filtering.")
        else:
            product_titles = filtered_df['Product title'].tolist()
            selected_titles = st.multiselect("Select products to compare", product_titles)

            if selected_titles:
                compare_df = filtered_df[filtered_df['Product title'].isin(selected_titles)]

                # Radar chart comparison
                if len(compare_df) >= 2:
                    radar_cats = ['Price', 'Match', 'Reliability', 'Bulk Discount', 'Low MOQ']
                    fig_radar = go.Figure()
                    for _, row in compare_df.iterrows():
                        # Compute normalized values for radar
                        p_norm = 1 - normalize_minmax(compare_df['best_unit_price']).loc[row.name]
                        m_norm = row['match_score']
                        r_norm = normalize_minmax(compare_df['supplier_reliability']).loc[row.name]
                        b_norm = row['bulk_discount']
                        moq_norm = 1 - normalize_minmax(np.log1p(compare_df['moq_value'])).loc[row.name]
                        values = [p_norm, m_norm, r_norm, b_norm, moq_norm]
                        label = row['Product title'][:40]
                        fig_radar.add_trace(go.Scatterpolar(
                            r=values + [values[0]],
                            theta=radar_cats + [radar_cats[0]],
                            fill='toself', name=label, opacity=0.6
                        ))
                    fig_radar.update_layout(
                        polar=dict(radialaxis=dict(visible=True, range=[0, 1])),
                        title='Product Comparison Radar',
                        showlegend=True
                    )
                    st.plotly_chart(fig_radar, use_container_width=True)

                # Side by side details
                detail_cols = st.columns(min(len(compare_df), 4))
                for i, (idx, row) in enumerate(compare_df.iterrows()):
                    with detail_cols[i % len(detail_cols)]:
                        st.markdown(f"**{row['Product title']}**")
                        img_val = row['Product image']
                        if img_val and not (isinstance(img_val, float) and pd.isna(img_val)):
                            st.image(img_val, width=150)
                        st.write(f"**Supplier:** {row['Supplier name']}")
                        if row.get('product_url'):
                            st.markdown(f"[View on {row['Data source']}]({row['product_url']})")
                        st.write(f"**Price:** {row['Price']}")
                        st.write(f"**Best unit price:** ${row['best_unit_price']:.2f}")
                        st.write(f"**MOQ:** {row['MOQ']}")
                        st.write(f"**Country:** {row['Country']}  |  **City:** {row.get('City', 'N/A')}")
                        st.write(f"**Marketplace:** {row['marketplace_type']}")
                        st.write(f"**Order count:** {row['Order count']}")
                        st.write(f"**Transactions:** {row['Transactions']}")
                        st.write(f"**Match score:** {row['match_score']:.0%}")
                        st.write(f"**Reliability:** {row['supplier_reliability']:.2f}")
                        if row['price_outlier']:
                            tag = "LOW" if row['price_outlier'] == 'low' else "HIGH"
                            st.error(f"Price outlier: {tag}")

                        if row['bulk_discount'] > 0:
                            st.write(f"**Bulk discount:** {row['bulk_discount']:.0%}")

                        not_matched = row.get('not_matched_list', [])
                        if not_matched:
                            st.warning(f"Unmet: {', '.join(not_matched)}")

                        if row.get('quantity_prices_list'):
                            with st.expander("Tiered pricing"):
                                for tier in row['quantity_prices_list']:
                                    st.write(f"- {tier.get('quantityMin')}-{tier.get('quantityMax')} "
                                             f"{tier.get('unit')}: {tier.get('price')}")

                        if row.get('rationale_dict'):
                            with st.expander("Match rationale"):
                                st.json(row['rationale_dict'])

    # ---- Tab 7: Shortlist ----
    with tab7:
        st.subheader("Your Shortlisted Products")
        if not st.session_state.shortlist:
            st.info("No products shortlisted yet. Use the 'Add to shortlist' button in the Recommendations tab.")
        else:
            shortlist_df = df[df['Product id'].astype(str).isin(st.session_state.shortlist)]
            if shortlist_df.empty:
                st.warning("Shortlisted product IDs not found in current data.")
            else:
                for i, (idx, row) in enumerate(shortlist_df.iterrows()):
                    pid = str(row['Product id'])
                    with st.expander(f"{i+1}. {row['Product title']} — ${row['best_unit_price']:.2f} "
                                     f"({row['Supplier name']})"):
                        col_img, col_info = st.columns([1, 2])
                        with col_img:
                            img_val = row['Product image']
                            if img_val and not (isinstance(img_val, float) and pd.isna(img_val)):
                                st.image(img_val, width=150)
                        with col_info:
                            st.write(f"**Category:** {row['product_category']}")
                            if row.get('product_url'):
                                st.markdown(f"[View on {row['Data source']}]({row['product_url']})")
                            st.write(f"**Price:** {row['Price']}  |  **Best unit price:** ${row['best_unit_price']:.2f}")
                            st.write(f"**MOQ:** {row['MOQ']}")
                            st.write(f"**Country:** {row['Country']}  |  **City:** {row.get('City', 'N/A')}")
                            st.write(f"**Match score:** {row['match_score']:.0%}")
                            st.write(f"**Reliability:** {row['supplier_reliability']:.2f}")
                            not_matched = row.get('not_matched_list', [])
                            if not_matched:
                                st.warning(f"Unmet: {', '.join(not_matched)}")
                            note_val = st.session_state.get(f"note_{pid}", '')
                            if note_val:
                                st.info(f"Your note: {note_val}")
                        if st.button("Remove from shortlist", key=f"sl_remove_{pid}"):
                            st.session_state.shortlist.discard(pid)
                            st.rerun()

                # Export shortlist
                export_cols = [
                    'Product title', 'Supplier name', 'Price', 'best_unit_price',
                    'MOQ', 'Country', 'City', 'Data source', 'match_score',
                    'supplier_reliability', 'bulk_discount', 'product_category',
                    'product_url'
                ]
                export_cols = [c for c in export_cols if c in shortlist_df.columns]
                csv_sl = shortlist_df[export_cols].to_csv(index=False).encode('utf-8')
                st.download_button(
                    "Download Shortlist as CSV",
                    data=csv_sl,
                    file_name='shortlist.csv',
                    mime='text/csv'
                )

    # ---- Tab 8: Cost Calculator ----
    with tab8:
        st.subheader("Total Order Cost Calculator")
        st.caption("Select a product and enter your desired quantity to see the total cost using tiered pricing.")

        if filtered_df.empty:
            st.warning("No data after filtering.")
        else:
            calc_product = st.selectbox(
                "Select product",
                filtered_df['Product title'].tolist(),
                key="calc_product"
            )
            if calc_product:
                prod_row = filtered_df[filtered_df['Product title'] == calc_product].iloc[0]

                # Show tiered pricing if available
                tiers = prod_row['quantity_prices_list']
                if tiers:
                    st.write("**Available pricing tiers:**")
                    for tier in tiers:
                        st.write(f"- {tier.get('quantityMin')}-{tier.get('quantityMax')} "
                                 f"{tier.get('unit')}: {tier.get('price')}")
                else:
                    st.write(f"**Unit price:** ${prod_row['best_unit_price']:.2f}")

                st.write(f"**MOQ:** {prod_row['MOQ']}")

                order_qty = st.number_input(
                    "Order quantity",
                    min_value=1,
                    value=max(1, int(prod_row['moq_value'])),
                    step=1,
                    key="calc_qty"
                )

                total_cost = compute_total_cost(prod_row, order_qty)
                effective_unit = total_cost / order_qty if order_qty > 0 else 0

                res1, res2 = st.columns(2)
                with res1:
                    st.metric("Total Cost", f"${total_cost:,.2f}")
                with res2:
                    st.metric("Effective Unit Price", f"${effective_unit:,.2f}")

                if order_qty < prod_row['moq_value']:
                    st.warning(f"Quantity is below MOQ ({prod_row['MOQ']}). "
                               "Supplier may not accept this order.")

                # Compare cost across suppliers for the same category
                same_cat = filtered_df[
                    filtered_df['product_category'] == prod_row['product_category']
                ].copy()
                if len(same_cat) > 1:
                    same_cat['total_cost'] = same_cat.apply(
                        lambda r: compute_total_cost(r, order_qty), axis=1
                    )
                    same_cat = same_cat.sort_values('total_cost')
                    st.write(f"### Cost Comparison (qty: {order_qty}) — {prod_row['product_category']}")
                    comparison_cols = ['Product title', 'Supplier name', 'total_cost',
                                       'best_unit_price', 'MOQ', 'match_score']
                    comparison_cols = [c for c in comparison_cols if c in same_cat.columns]
                    st.dataframe(same_cat[comparison_cols].head(15), use_container_width=True)


if __name__ == "__main__":
    main()
