# Adding New Products to CPQ Agent

This guide walks you through adding a new product type to the CPQ system. The plugin architecture makes this straightforward - no changes to core code required!

## Overview

The CPQ Agent uses a **product catalog system** where each product is a self-contained module:
- **Auto-discovered** - Just add files, system finds them automatically
- **Isolated** - Products don't affect each other
- **Standard interface** - All products work the same way

**What you need:**
1. Product directory with config file
2. Data files (catalog, BOM rules, pricing)
3. Selector logic (how to pick configurations)
4. Tests

**Time estimate:** ~2-4 hours for a new product type

---

## Quick Checklist

```
□ Create product directory: src/products/myproduct/
□ Add config.yaml (requirements, constraints, data file paths)
□ Create data files in data/myproduct/
□ Implement selector class in logic/selection.py
□ Add test scenarios
□ Run tests to validate
□ Done! System auto-discovers your product
```

---

## Step-by-Step Guide

### Step 1: Create Directory Structure

```bash
# Product module
mkdir -p src/products/myproduct/logic
touch src/products/myproduct/__init__.py
touch src/products/myproduct/config.yaml
touch src/products/myproduct/logic/__init__.py
touch src/products/myproduct/logic/selection.py

# Data files
mkdir -p data/myproduct
touch data/myproduct/catalog.csv
touch data/myproduct/bom_rules.json
touch data/myproduct/pricing_rules.json
```

**Result:**
```
src/products/myproduct/
├── __init__.py
├── config.yaml
└── logic/
    ├── __init__.py
    └── selection.py

data/myproduct/
├── catalog.csv
├── bom_rules.json
└── pricing_rules.json
```

---

### Step 2: Configure Your Product (config.yaml)

**Purpose:** This YAML file tells the system:
- What information to collect from customers
- What business rules to enforce
- Where to find your product data

Create `src/products/myproduct/config.yaml`:

```yaml
product_type: myproduct
display_name: "My Product Line"
description: "Description of what this product does"
version: "1.0"
selection_strategy: custom
selection_logic: "logic.selection"

# What to ask customers
requirements:
  capacity:
    description: "Capacity or throughput needed"
    type: float      # Can be: float, int, string, choice
    required: true
    min: 100
    max: 10000
  
  power_type:
    description: "Available power supply"
    type: choice
    required: true
    choices: ["120V", "240V", "480V"]

# Business rules (auto-enforced)
constraints:
  - id: power_capacity
    description: "120V limited to small capacity"
    rule: "power_type == '120V' -> capacity <= 500"
    severity: critical
    prompt_guidance: |
      120V power can only support up to 500 units.
      Larger capacities need 240V or 480V.

# Data file locations
data_files:
  catalog: "data/myproduct/catalog.csv"
  bom_rules: "data/myproduct/bom_rules.json"
  pricing: "data/myproduct/pricing_rules.json"
```

**Key concepts:**
- **requirements** - Agent will collect these from customer
- **constraints** - System enforces these rules automatically
- **prompt_guidance** - What agent tells customer when rule is violated

---

### Step 3: Create Data Files

**Purpose:** These files contain your product data. The system reads them to generate quotes.

#### catalog.csv
**What it does:** Maps customer requirements to product models.

```csv
model,capacity_min,capacity_max,power_rating,base_price
MP-100,100,500,120V,1200
MP-200,400,1500,240V,2800
MP-500,1200,5000,480V,6500
```

**Structure:** Each row = one product model. Columns = specs your selector will filter on.

#### bom_rules.json
**What it does:** Defines how to build a Bill of Materials from a configuration.

```json
{
  "base_components": [
    {
      "sku": "UNIT-{model}",
      "desc": "Base unit {model}",
      "qty": 1,
      "unit_price_map": {
        "MP-100": 1200,
        "MP-200": 2800,
        "MP-500": 6500
      }
    }
  ],
  "power_supplies": {
    "120V": {"sku": "PS-120V", "desc": "120V PSU", "price": 150},
    "240V": {"sku": "PS-240V", "desc": "240V PSU", "price": 280}
  }
}
```

**Structure:** Maps configuration fields to SKUs with prices. Use `{field}` for dynamic values.

#### pricing_rules.json
**What it does:** Discount rules applied to list price.

```json
{
  "default_discount_pct": 15
}
```

**Note:** Can add volume discounts, customer-specific rules, etc.

---

### Step 4: Implement Selector Logic

**Purpose:** The selector takes customer requirements and returns a product configuration. This is the "brains" that picks the right product.

**Core concept:** Filter your catalog by requirements → Pick best match → Return configuration dict

Create `src/products/myproduct/logic/selection.py`:

```python
"""Selection logic for My Product Line."""
from typing import Dict, Any
import pandas as pd
from pathlib import Path


class MyProductSelector:
    """Implements product selection logic."""
    
    def __init__(self, data_loader=None):
        """Load catalog from data_loader or file."""
        if data_loader and hasattr(data_loader, 'catalog'):
            self.catalog = data_loader.catalog
        else:
            path = Path(__file__).parent.parent.parent.parent.parent / 'data' / 'myproduct' / 'catalog.csv'
            self.catalog = pd.read_csv(path)
    
    def select_configuration(self, requirements: Dict[str, Any], return_candidates: bool = False) -> Dict[str, Any]:
        """
        REQUIRED METHOD - CPQ system calls this.
        
        Returns: {'configuration': {...}}
        Optional: {'alternative': {...}, 'conflict_info': {...}}
        """
        capacity = requirements.get('capacity')
        power = requirements.get('power_type', '240V')
        
        # Filter catalog by requirements
        matches = self.catalog[
            (self.catalog['capacity_min'] <= capacity) &
            (self.catalog['capacity_max'] >= capacity) &
            (self.catalog['power_rating'] == power)
        ]
        
        if len(matches) == 0:
            raise ValueError(f"No product for {capacity} capacity with {power}")
        
        # Pick best match (lowest price, mid-range, etc.)
        selected = matches.loc[matches['base_price'].idxmin()]
        
        # Return configuration
        return {
            'configuration': {
                'model': selected['model'],
                'power_rating': selected['power_rating'],
                'capacity': capacity
            }
        }
```

**That's the minimum required!** The system handles everything else.

**Optional enhancements:**
- `_generate_candidates()` - For AI re-ranking (returns multiple options)
- `build_rationale()` - Human explanation of selection
- Conflict detection - Return `alternative` and `conflict_info` when requirements conflict

**See existing products (pumps, computers) for full examples with conflict resolution.**

---

### Step 5: Add Tests

**Purpose:** Validate your selector works correctly before going live.

**Test strategy:** Cover happy path + edge cases + constraint violations.

Create `tests/test_myproduct.py`:

```python
"""Tests for My Product selector."""
import pytest
from src.products.myproduct.logic.selection import MyProductSelector


def test_basic_selection():
    """Happy path - normal requirements."""
    selector = MyProductSelector()
    result = selector.select_configuration({
        'capacity': 300,
        'power_type': '120V'
    })
    
    assert result['configuration']['model'] == 'MP-100'


def test_boundary_values():
    """Edge case - test min/max capacity."""
    selector = MyProductSelector()
    result = selector.select_configuration({
        'capacity': 100,  # Minimum
        'power_type': '120V'
    })
    assert 'configuration' in result


def test_constraint_violation():
    """Constraint - capacity too high for power."""
    selector = MyProductSelector()
    
    with pytest.raises(ValueError):
        selector.select_configuration({
            'capacity': 1000,  # Too high for 120V
            'power_type': '120V'
        })
```

**Run tests:**
```bash
pytest tests/test_myproduct.py -v
```

**Minimum: 3 tests** (happy path, edge case, constraint violation)

---

## What Happens Next?

Once your files are in place:

1. **Auto-discovery**: `ProductCatalog` finds your product automatically
2. **Agent integration**: CPQ agent can now quote your product
3. **Tool support**: All tools (BOM, pricing, validation) work automatically
4. **Workflow support**: Temporal workflows handle your product

## Validation Checklist

Before going live:

```
□ config.yaml has all required fields
□ Catalog data covers expected requirement ranges
□ BOM rules generate valid SKUs and prices
□ Selector returns correct configuration format
□ Constraints enforce correctly
□ Tests pass (at least 3 scenarios)
□ Agent can complete a full quote
□ No errors in workflow execution
```

---

## Next Steps

**After adding your product:**
1. Run the test suite: `pytest tests/test_myproduct.py -v`
2. Try a demo: `python demo.py --product myproduct --auto`
3. Test edge cases: boundary values, conflicts, invalid inputs
4. Add more test scenarios as you discover issues
5. Document any product-specific quirks in README


---

\

The plugin architecture handles everything else automatically. No core code changes needed!
