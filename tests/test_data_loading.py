"""
Tests for data loading utilities.
"""
import pytest
import pandas as pd
from src.utils.data_loader import (
    load_catalog,
    load_options,
    load_flow_head_map,
    load_bom_rules,
    load_pricing_rules
)


def test_load_catalog():
    """Test catalog loading."""
    df = load_catalog()
    assert isinstance(df, pd.DataFrame)
    assert not df.empty
    assert all(col in df.columns for col in ['family', 'min_gpm', 'max_gpm', 'max_head_ft', 'max_hp', 'base_note'])
    assert len(df) == 2  # P100 and P200
    assert 'P100' in df['family'].values
    assert 'P200' in df['family'].values


def test_load_options():
    """Test options loading."""
    df = load_options()
    assert isinstance(df, pd.DataFrame)
    assert not df.empty
    assert all(col in df.columns for col in ['option_type', 'option_value', 'constraints', 'price_adder'])
    # Should have options for MotorHP, Voltage, SealType, Material, Mount, ATEX
    option_types = df['option_type'].unique()
    assert 'MotorHP' in option_types
    assert 'Voltage' in option_types
    assert 'SealType' in option_types
    assert 'Material' in option_types
    assert 'Mount' in option_types
    assert 'ATEX' in option_types


def test_load_flow_head_map():
    """Test flow/head map loading."""
    df = load_flow_head_map()
    assert isinstance(df, pd.DataFrame)
    assert not df.empty
    assert all(col in df.columns for col in ['gpm_range', 'head_range', 'family', 'motor_hp', 'impeller_code'])
    assert len(df) == 4  # 4 mappings defined


def test_load_bom_rules():
    """Test BOM rules loading."""
    rules = load_bom_rules()
    assert isinstance(rules, dict)
    assert len(rules) > 0
    # Check for expected keys
    assert 'base_components' in rules
    assert 'impellers' in rules
    assert 'motors' in rules
    assert 'seal_kits' in rules
    assert 'mounts' in rules
    assert 'coupling' in rules
    assert 'atex' in rules
    assert 'fasteners' in rules
    assert 'finish' in rules


def test_load_pricing_rules():
    """Test pricing rules loading."""
    rules = load_pricing_rules()
    assert isinstance(rules, dict)
    assert 'default_discount_pct' in rules
    assert rules['default_discount_pct'] == 20


def test_bom_impellers():
    """Test that all expected impellers are defined."""
    rules = load_bom_rules()
    impellers = rules['impellers']
    assert 'IMP-100-S' in impellers
    assert 'IMP-120-M' in impellers
    assert 'IMP-140-L' in impellers
    assert 'IMP-180-XL' in impellers


def test_bom_motors():
    """Test that all motor configurations are defined."""
    rules = load_bom_rules()
    motors = rules['motors']
    assert '3|230V_1ph' in motors
    assert '5|460V_3ph' in motors
    assert '7.5|460V_3ph' in motors
    assert '10|460V_3ph' in motors


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
