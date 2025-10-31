"""
Data loader utilities for loading CSV and JSON configuration files.
"""
import pandas as pd
import json
from pathlib import Path
from typing import Dict, Any


# Get the base data directory path
BASE_DATA_DIR = Path(__file__).parents[2] / "data"


def load_catalog(product_type: str = "pumps") -> pd.DataFrame:
    """
    Load product catalog from CSV.
    
    Args:
        product_type: Product type (pumps, computers, etc.)
    
    Returns:
        DataFrame with columns: family, min_gpm, max_gpm, max_head_ft, max_hp, base_note
    """
    data_dir = BASE_DATA_DIR / product_type
    return pd.read_csv(data_dir / "catalog.csv")


def load_options(product_type: str = "pumps") -> pd.DataFrame:
    """
    Load configuration options from CSV.
    
    Args:
        product_type: Product type (pumps, computers, etc.)
    
    Returns:
        DataFrame with columns: option_type, option_value, constraints, price_adder
    """
    data_dir = BASE_DATA_DIR / product_type
    return pd.read_csv(data_dir / "options.csv")


def load_flow_head_map(product_type: str = "pumps") -> pd.DataFrame:
    """
    Load flow head mapping data from CSV.
    
    Args:
        product_type: Product type (pumps, computers, etc.)
    
    Returns:
        DataFrame with columns: gpm_range, head_range, family, motor_hp, impeller_code
    """
    data_dir = BASE_DATA_DIR / product_type
    return pd.read_csv(data_dir / "flow_head_map.csv")


def load_bom_rules(product_type: str = "pumps") -> Dict[str, Any]:
    """
    Load BOM rules from JSON.
    
    Args:
        product_type: Product type (pumps, computers, etc.)
    
    Returns:
        Dictionary containing base_components, impellers, motors, seal_kits, mounts, etc.
    """
    data_dir = BASE_DATA_DIR / product_type
    with open(data_dir / "bom_rules.json", "r") as f:
        return json.load(f)


def load_pricing_rules(product_type: str = "pumps") -> Dict[str, Any]:
    """
    Load pricing rules from JSON.
    
    Args:
        product_type: Product type (pumps, computers, etc.)
    
    Returns:
        Dictionary containing default_discount_pct and other pricing rules
    """
    data_dir = BASE_DATA_DIR / product_type
    with open(data_dir / "pricing_rules.json", "r") as f:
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
