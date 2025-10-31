"""
Data loader utilities for loading CSV and JSON configuration files.
"""
import pandas as pd
import json
from pathlib import Path
from typing import Dict, Any


# Get the data directory path
DATA_DIR = Path(__file__).parents[2] / "data"


def load_catalog() -> pd.DataFrame:
    """
    Load product catalog from CSV.
    
    Returns:
        DataFrame with columns: family, min_gpm, max_gpm, max_head_ft, max_hp, base_note
    """
    return pd.read_csv(DATA_DIR / "catalog.csv")


def load_options() -> pd.DataFrame:
    """
    Load configuration options from CSV.
    
    Returns:
        DataFrame with columns: option_type, option_value, constraints, price_adder
    """
    return pd.read_csv(DATA_DIR / "options.csv")


def load_flow_head_map() -> pd.DataFrame:
    """
    Load flow head mapping data from CSV.
    
    Returns:
        DataFrame with columns: gpm_range, head_range, family, motor_hp, impeller_code
    """
    return pd.read_csv(DATA_DIR / "flow_head_map.csv")


def load_bom_rules() -> Dict[str, Any]:
    """
    Load BOM rules from JSON.
    
    Returns:
        Dictionary containing base_components, impellers, motors, seal_kits, mounts, etc.
    """
    with open(DATA_DIR / "bom_rules.json", "r") as f:
        return json.load(f)


def load_pricing_rules() -> Dict[str, Any]:
    """
    Load pricing rules from JSON.
    
    Returns:
        Dictionary containing default_discount_pct and other pricing rules
    """
    with open(DATA_DIR / "pricing_rules.json", "r") as f:
        return json.load(f)


# Test function to verify all data loads correctly
def test_data_loading():
    """Test that all data files load without errors."""
    try:
        catalog = load_catalog()
        print(f"✓ Catalog loaded: {len(catalog)} families")
        
        options = load_options()
        print(f"✓ Options loaded: {len(options)} options")
        
        flow_head = load_flow_head_map()
        print(f"✓ Flow/head map loaded: {len(flow_head)} mappings")
        
        bom = load_bom_rules()
        print(f"✓ BOM rules loaded: {len(bom)} rule categories")
        
        pricing = load_pricing_rules()
        print(f"✓ Pricing rules loaded: discount = {pricing['default_discount_pct']}%")
        
        print("\n✅ All data files loaded successfully!")
        return True
    except Exception as e:
        print(f"\n❌ Error loading data: {e}")
        return False


if __name__ == "__main__":
    test_data_loading()
