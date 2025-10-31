"""
Comprehensive tests for all CPQ tools.
"""
import pytest
from src.tools.search_catalog import SearchCatalog
from src.tools.validate_constraints import ValidateConstraints, ValidationResult
from src.tools.bom_expander import BOMExpander
from src.tools.price_calculator import PriceCalculator
from src.tools.persist_canvas import PersistCanvas
from src.models.schemas import (
    CustomerInfo, RequirementsState, ConfigurationState,
    QuoteWorkflowState
)


class TestSearchCatalog:
    """Tests for SearchCatalog tool."""
    
    def test_initialization(self):
        """Test catalog initialization."""
        catalog = SearchCatalog()
        assert not catalog.catalog_df.empty
        assert len(catalog.catalog_df) == 4  # 4 mappings
    
    def test_scenario_1_search(self):
        """Test Scenario 1: 40 GPM @ 60 ft -> P100, 3HP."""
        catalog = SearchCatalog()
        result = catalog.search(40, 60)
        assert result is not None
        assert result['family'] == 'P100'
        assert result['motor_hp'] == 3
        assert result['impeller_code'] == 'IMP-100-S'
    
    def test_scenario_2_search(self):
        """Test Scenario 2: 75 GPM @ 100 ft -> P100, 5HP."""
        catalog = SearchCatalog()
        result = catalog.search(75, 100)
        assert result is not None
        assert result['family'] == 'P100'
        assert result['motor_hp'] == 5
        assert result['impeller_code'] == 'IMP-120-M'
    
    def test_scenario_3_search(self):
        """Test Scenario 3: 120 GPM @ 150 ft -> P200, 10HP."""
        catalog = SearchCatalog()
        result = catalog.search(120, 150)
        assert result is not None
        assert result['family'] == 'P200'
        assert result['motor_hp'] == 10
        assert result['impeller_code'] == 'IMP-180-XL'
    
    def test_out_of_range(self):
        """Test out of range returns None."""
        catalog = SearchCatalog()
        result = catalog.search(200, 200)
        assert result is None
    
    def test_all_matches(self):
        """Test finding all matches."""
        catalog = SearchCatalog()
        results = catalog.search_all_matches(75, 100)
        assert len(results) > 0
        # Should be sorted by HP
        assert results[0]['motor_hp'] <= results[-1]['motor_hp']


class TestValidateConstraints:
    """Tests for ValidateConstraints tool."""
    
    def test_initialization(self):
        """Test validator initialization."""
        validator = ValidateConstraints()
        assert not validator.options_df.empty
    
    def test_valid_230v_3hp(self):
        """Test valid 230V with 3HP."""
        validator = ValidateConstraints()
        config = {
            'motor_hp': 3,
            'voltage': '230V_1ph',
            'mount': 'CloseCoupled',
            'material': 'CastIron',
            'seal_type': 'Packing',
            'atex': False
        }
        result = validator.validate(config)
        assert result.valid
        assert len(result.violations) == 0
    
    def test_invalid_230v_5hp(self):
        """Test invalid 230V with 5HP."""
        validator = ValidateConstraints()
        config = {
            'motor_hp': 5,
            'voltage': '230V_1ph',
            'mount': 'CloseCoupled',
            'material': 'CastIron',
            'seal_type': 'Packing',
            'atex': False
        }
        result = validator.validate(config)
        assert not result.valid
        assert len(result.violations) > 0
        assert any('230V' in v.message for v in result.violations)
    
    def test_invalid_460v_3hp(self):
        """Test invalid 460V with 3HP."""
        validator = ValidateConstraints()
        config = {
            'motor_hp': 3,
            'voltage': '460V_3ph',
            'mount': 'CloseCoupled',
            'material': 'CastIron',
            'seal_type': 'Packing',
            'atex': False
        }
        result = validator.validate(config)
        assert not result.valid
        assert any('460V' in v.message for v in result.violations)
    
    def test_invalid_close_coupled_10hp(self):
        """Test invalid CloseCoupled with 10HP."""
        validator = ValidateConstraints()
        config = {
            'motor_hp': 10,
            'voltage': '460V_3ph',
            'mount': 'CloseCoupled',
            'material': 'CastIron',
            'seal_type': 'Packing',
            'atex': False
        }
        result = validator.validate(config)
        assert not result.valid
        assert any('Close-coupled' in v.message for v in result.violations)
    
    def test_valid_atex(self):
        """Test valid ATEX configuration."""
        validator = ValidateConstraints()
        config = {
            'motor_hp': 10,
            'voltage': '460V_3ph',
            'mount': 'Base',
            'material': 'Stainless',
            'seal_type': 'Mechanical',
            'atex': True
        }
        result = validator.validate(config)
        assert result.valid
    
    def test_invalid_atex(self):
        """Test invalid ATEX configuration."""
        validator = ValidateConstraints()
        config = {
            'motor_hp': 10,
            'voltage': '460V_3ph',
            'mount': 'CloseCoupled',  # Should be Base
            'material': 'CastIron',    # Should be Stainless
            'seal_type': 'Packing',    # Should be Mechanical
            'atex': True
        }
        result = validator.validate(config)
        assert not result.valid
        assert any('ATEX' in v.message for v in result.violations)


class TestBOMExpander:
    """Tests for BOMExpander tool."""
    
    def test_initialization(self):
        """Test BOM expander initialization."""
        expander = BOMExpander()
        assert expander.rules is not None
        assert 'impellers' in expander.rules
        assert 'motors' in expander.rules
    
    def test_scenario_1_bom(self):
        """Test Scenario 1 BOM generation."""
        expander = BOMExpander()
        config = {
            'family': 'P100',
            'motor_hp': 3,
            'voltage': '230V_1ph',
            'seal_type': 'Packing',
            'material': 'CastIron',
            'mount': 'CloseCoupled',
            'impeller': 'IMP-100-S',
            'atex': False
        }
        bom = expander.expand(config)
        assert len(bom) == 8  # No ATEX
        assert sum(item.ext_price for item in bom) == 1765
    
    def test_scenario_2_bom(self):
        """Test Scenario 2 BOM generation."""
        expander = BOMExpander()
        config = {
            'family': 'P100',
            'motor_hp': 5,
            'voltage': '460V_3ph',
            'seal_type': 'Mechanical',
            'material': 'CastIron',
            'mount': 'CloseCoupled',
            'impeller': 'IMP-120-M',
            'atex': False
        }
        bom = expander.expand(config)
        assert len(bom) == 8  # No ATEX
        assert sum(item.ext_price for item in bom) == 2385
    
    def test_scenario_3_bom(self):
        """Test Scenario 3 BOM generation with ATEX."""
        expander = BOMExpander()
        config = {
            'family': 'P200',
            'motor_hp': 10,
            'voltage': '460V_3ph',
            'seal_type': 'Mechanical',
            'material': 'Stainless',
            'mount': 'Base',
            'impeller': 'IMP-180-XL',
            'atex': True
        }
        bom = expander.expand(config)
        assert len(bom) == 9  # With ATEX
        assert sum(item.ext_price for item in bom) == 5415
        # Check ATEX package is included
        assert any(item.sku == 'ATEX-PKG' for item in bom)


class TestPriceCalculator:
    """Tests for PriceCalculator tool."""
    
    def test_initialization(self):
        """Test price calculator initialization."""
        calculator = PriceCalculator()
        assert calculator.default_discount_pct == 20
    
    def test_scenario_1_pricing(self):
        """Test Scenario 1 pricing."""
        calculator = PriceCalculator()
        expander = BOMExpander()
        config = {
            'family': 'P100',
            'motor_hp': 3,
            'voltage': '230V_1ph',
            'seal_type': 'Packing',
            'material': 'CastIron',
            'mount': 'CloseCoupled',
            'impeller': 'IMP-100-S',
            'atex': False
        }
        bom = expander.expand(config)
        pricing = calculator.calculate(bom)
        assert pricing.list_total == 1765
        assert pricing.discount_pct == 20
        assert pricing.net_total == 1412
    
    def test_scenario_2_pricing(self):
        """Test Scenario 2 pricing."""
        calculator = PriceCalculator()
        expander = BOMExpander()
        config = {
            'family': 'P100',
            'motor_hp': 5,
            'voltage': '460V_3ph',
            'seal_type': 'Mechanical',
            'material': 'CastIron',
            'mount': 'CloseCoupled',
            'impeller': 'IMP-120-M',
            'atex': False
        }
        bom = expander.expand(config)
        pricing = calculator.calculate(bom)
        assert pricing.list_total == 2385
        assert pricing.discount_pct == 20
        assert pricing.net_total == 1908
    
    def test_scenario_3_pricing(self):
        """Test Scenario 3 pricing."""
        calculator = PriceCalculator()
        expander = BOMExpander()
        config = {
            'family': 'P200',
            'motor_hp': 10,
            'voltage': '460V_3ph',
            'seal_type': 'Mechanical',
            'material': 'Stainless',
            'mount': 'Base',
            'impeller': 'IMP-180-XL',
            'atex': True
        }
        bom = expander.expand(config)
        pricing = calculator.calculate(bom)
        assert pricing.list_total == 5415
        assert pricing.discount_pct == 20
        assert pricing.net_total == 4332
    
    def test_custom_discount(self):
        """Test custom discount percentage."""
        calculator = PriceCalculator()
        expander = BOMExpander()
        config = {
            'family': 'P100',
            'motor_hp': 3,
            'voltage': '230V_1ph',
            'seal_type': 'Packing',
            'material': 'CastIron',
            'mount': 'CloseCoupled',
            'impeller': 'IMP-100-S',
            'atex': False
        }
        bom = expander.expand(config)
        pricing = calculator.calculate(bom, discount_pct=10)
        assert pricing.discount_pct == 10
        assert pricing.net_total == 1765 * 0.9


class TestPersistCanvas:
    """Tests for PersistCanvas tool."""
    
    def test_initialization(self):
        """Test canvas persistence initialization."""
        canvas = PersistCanvas()
        assert canvas.output_dir.exists()
    
    def test_markdown_generation(self):
        """Test markdown generation."""
        canvas = PersistCanvas()
        state = QuoteWorkflowState(
            customer=CustomerInfo(name="Test User", company="Test Co"),
            workflow_id="test-001"
        )
        markdown = canvas.generate_markdown(state)
        assert "# CPQ Quote - Test Co" in markdown
        assert "Test User" in markdown
    
    def test_json_generation(self):
        """Test JSON generation."""
        canvas = PersistCanvas()
        state = QuoteWorkflowState(
            customer=CustomerInfo(name="Test User", company="Test Co"),
            workflow_id="test-001"
        )
        json_str = canvas.generate_json(state)
        assert "Test Co" in json_str
        assert "Test User" in json_str
    
    def test_persist_files(self):
        """Test file persistence."""
        canvas = PersistCanvas()
        state = QuoteWorkflowState(
            customer=CustomerInfo(name="Test User", company="Test Co"),
            workflow_id="test-001"
        )
        paths = canvas.persist(state, format="both")
        assert "markdown" in paths
        assert "json" in paths
        # Clean up
        import os
        for path in paths.values():
            if os.path.exists(path):
                os.remove(path)


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
