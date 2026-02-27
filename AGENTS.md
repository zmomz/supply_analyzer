# AGENTS.md - Agentic Coding Guidelines for This Project

## Project Overview

This is a Streamlit-based data analysis web application for product/supply CSV data analysis.
The main application is in `supply.py` (~450 lines). It provides product filtering, supplier
analysis, price analysis, and recommendation features.

## Dependencies

```
streamlit>=1.28.0
pandas>=2.0.0
numpy>=1.24.0
plotly>=5.18.0
```

---

## Build & Run Commands

### Install Dependencies
```bash
pip install -r requirements.txt
```

### Run the Application
```bash
streamlit run supply.py
```

The app will be available at `http://localhost:8501`

---

## Testing

**Note**: This project currently has no test suite. Tests should be added using pytest.

### Recommended Setup (add to requirements.txt)
```
pytest>=7.0.0
pytest-cov>=4.0.0
```

### Run All Tests
```bash
pytest
```

### Run Tests with Coverage
```bash
pytest --cov=. --cov-report=html
```

### Run a Single Test
```bash
pytest path/to/test_file.py::test_function_name
```

### Run Tests Matching a Pattern
```bash
pytest -k "test_parse"
```

---

## Linting & Code Formatting

**Note**: No linting/formatting tools are currently configured. Recommended: ruff.

### Recommended Setup (add to requirements.txt)
```
ruff>=0.1.0
```

### Lint All Files
```bash
ruff check .
```

### Fix Auto-Fixable Issues
```bash
ruff check --fix .
```

### Format Code
```bash
ruff format .
```

### Lint Specific File
```bash
ruff check supply.py
```

---

## Type Checking

**Note**: No type checking is currently configured. Recommended: mypy.

### Recommended Setup (add to requirements.txt)
```
mypy>=1.0.0
```

### Type Check the Application
```bash
mypy supply.py
```

### Strict Type Checking
```bash
mypy supply.py --strict
```

---

## Code Style Guidelines

### Import Ordering
Organize imports in the following order with blank lines between groups:
1. Standard library imports (`re`, `json`, `collections`)
2. Third-party imports (`streamlit`, `pandas`, `numpy`, `plotly`)
3. Local application imports

```python
# Correct
import re
import json
from collections import Counter

import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
```

### Type Hints
- Use type hints for all function parameters and return values
- Use `Optional[X]` instead of `X | None` for Python 3.9 compatibility
- Use generic types from `typing` module when needed

```python
# Correct
def parse_price(price_str: str) -> tuple[float, float]:
    """Convert price string to min and max floats."""
    ...

def clean_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Clean and transform the input dataframe."""
    ...

# Avoid
def parse_price(price_str):  # No type hints
    ...
```

### Naming Conventions
- Functions and variables: `snake_case` (e.g., `parse_price`, `filtered_df`)
- Classes: `PascalCase` (e.g., `DataProcessor`)
- Constants: `UPPER_SNAKE_CASE` (e.g., `MAX_ROWS`, `DEFAULT_TIMEOUT`)
- Private functions: prefix with underscore (e.g., `_internal_helper`)

### Line Length
- Keep lines under 100 characters
- Use line continuation with parentheses for long expressions

### String Formatting
- Use f-strings for string interpolation
- Use `.format()` only when necessary for complex formatting

```python
# Correct
st.write(f"Loaded {len(df)} products from {len(files)} file(s).")
filename = f"filtered_products_{timestamp}.csv"

# Avoid
st.write("Loaded " + str(len(df)) + " products...")
```

### Error Handling
- Use specific exception types, never bare `except:`
- Handle exceptions at the appropriate level
- Log or display errors to users appropriately

```python
# Correct
try:
    fixed = part.replace("'", '"')
    d = json.loads(fixed)
    parsed.append(d)
except json.JSONDecodeError:
    pass  # Skip invalid JSON

# Avoid
try:
    ...
except:  # Bare except - catches everything
    pass
```

### Docstrings
- Use Google-style or NumPy-style docstrings
- Include description, args, and return for all public functions
- Keep docstrings concise but informative

```python
def parse_moq(moq_str: str) -> tuple[float, str]:
    """Extract numeric MOQ and unit.

    Args:
        moq_str: String containing MOQ value and unit.

    Returns:
        Tuple of (numeric_value, unit_string).
    """
    ...
```

### DataFrame Operations
- Use vectorized operations over row-wise iteration when possible
- Use `.apply()` with lambdas sparingly; prefer vectorized alternatives
- Cache expensive computations with `@st.cache_data` decorator

### Streamlit Specific
- Use `st.set_page_config()` at the start of `main()`
- Use `st.cache_data` decorator for expensive data processing functions
- Keep UI interactions responsive by minimizing data processing in the main thread

---

## File Organization

- `supply.py` - Main Streamlit application entry point
- `requirements.txt` - Python dependencies
- CSV files - Data files loaded by the application
- `tests/` - Test files (create this directory for tests)

---

## Common Development Workflow

1. Make code changes
2. Run linting: `ruff check .`
3. Run type checking: `mypy supply.py`
4. Run tests: `pytest`
5. Test locally: `streamlit run supply.py`

---

## VS Code Recommended Extensions

- Python
- Ruff (linter/formatter)
- mypy (type checker)
- Streamlit (for .py files)
