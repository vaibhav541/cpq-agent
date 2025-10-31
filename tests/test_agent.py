"""
Tests for CPQ Agent and selection logic.
"""
import pytest
from src.agent.selection_logic import (
    select_material, select_seal_type, select_mount,
    select_voltage, determine_atex, build_rationale
)
from src.models.schemas import CustomerInfo


class TestSelectionLogic:
    """Tests for selection logic helpers."""
    
    def test_select_material_default(self):
        """Test default material selection (CastIron)."""
        material = select_material("water", "non-ATEX")
        assert material == "CastIron"
    
    def test_select_material_atex(self):
        """Test material selection for ATEX environment."""
        material = select_material("water", "ATEX")
        assert material == "Stainless"
    
    def test_select_material_corrosive(self):
        """Test material selection for corrosive fluid."""
        material = select_material("hydrochloric acid", "non-ATEX")
        assert material == "Stainless"
        
        material = select_material("hydrocarbon", "non-ATEX")
        assert material == "Stainless"
    
    def test_select_material_preference(self):
        """Test user preference overrides default."""
        material = select_material("water", "non-ATEX", material_pref="Stainless")
        assert material == "Stainless"
    
    def test_select_seal_budget(self):
        """Test seal selection for budget preference."""
        seal = select_seal_type("budget")
        assert seal == "Packing"
        
        seal = select_seal_type("low cost")
        assert seal == "Packing"
    
    def test_select_seal_low_maintenance(self):
        """Test seal selection for low maintenance preference."""
        seal = select_seal_type("low maintenance")
        assert seal == "Mechanical"
        
        seal = select_seal_type("reliability")
        assert seal == "Mechanical"
    
    def test_select_seal_default(self):
        """Test default seal selection."""
        seal = select_seal_type()
        assert seal == "Packing"
    
    def test_select_mount_small_motor(self):
        """Test mount selection for small motor."""
        mount = select_mount(3.0)
        assert mount == "CloseCoupled"
        
        mount = select_mount(7.5)
        assert mount == "CloseCoupled"
    
    def test_select_mount_large_motor(self):
        """Test mount selection for large motor."""
        mount = select_mount(10.0)
        assert mount == "Base"
    
    def test_select_voltage_230v_compatible(self):
        """Test voltage selection for 230V with compatible HP."""
        voltage = select_voltage(3.0, "230V_1ph")
        assert voltage == "230V_1ph"
    
    def test_select_voltage_230v_incompatible(self):
        """Test voltage selection for 230V with incompatible HP."""
        voltage = select_voltage(5.0, "230V_1ph")
        assert voltage == "460V_3ph"  # Forces 460V for 5HP
    
    def test_select_voltage_460v_compatible(self):
        """Test voltage selection for 460V with compatible HP."""
        voltage = select_voltage(5.0, "460V_3ph")
        assert voltage == "460V_3ph"
        
        voltage = select_voltage(10.0, "460V_3ph")
        assert voltage == "460V_3ph"
    
    def test_select_voltage_460v_incompatible(self):
        """Test voltage selection for 460V with incompatible HP."""
        voltage = select_voltage(3.0, "460V_3ph")
        assert voltage == "230V_1ph"  # Forces 230V for 3HP
    
    def test_determine_atex_true(self):
        """Test ATEX determination for explosive environment."""
        assert determine_atex("ATEX") is True
        assert determine_atex("explosive atmosphere") is True
        assert determine_atex("hazardous area") is True
    
    def test_determine_atex_false(self):
        """Test ATEX determination for normal environment."""
        assert determine_atex("non-ATEX") is False
        assert determine_atex("standard") is False
        assert determine_atex("indoor") is False
    
    def test_build_rationale(self):
        """Test rationale building."""
        requirements = {
            'gpm': 75,
            'head_ft': 100,
            'fluid': 'water',
            'power_available': '460V_3ph',
            'environment': 'non-ATEX'
        }
        configuration = {
            'family': 'P100',
            'motor_hp': 5,
            'voltage': '460V_3ph',
            'seal_type': 'Mechanical',
            'material': 'CastIron',
            'mount': 'CloseCoupled',
            'impeller': 'IMP-120-M',
            'atex': False
        }
        
        rationale = build_rationale(requirements, configuration)
        
        # Check case-insensitive for flow/head
        assert "75" in rationale and "100" in rationale and "gpm" in rationale.lower() and "ft" in rationale.lower()
        assert "close-coupled" in rationale.lower()
        assert "mechanical seal" in rationale.lower()
        assert "cast iron" in rationale.lower()


class TestAgentInitialization:
    """Tests for agent initialization."""
    
    def test_agent_initialization_no_api_key(self):
        """Test agent initialization without API key (should read from env)."""
        import os
        if not os.getenv('OPENAI_API_KEY'):
            pytest.skip("OPENAI_API_KEY not set in environment")
        
        from src.agent.cpq_agent import CPQAgent
        agent = CPQAgent()
        assert agent.client is not None
        assert agent.catalog is not None
        assert agent.validator is not None
        assert len(agent.tools_schema) == 5
    
    def test_agent_with_customer_info(self):
        """Test agent initialization with customer info."""
        import os
        if not os.getenv('OPENAI_API_KEY'):
            pytest.skip("OPENAI_API_KEY not set in environment")
        
        from src.agent.cpq_agent import CPQAgent
        customer = CustomerInfo(name="John Doe", company="Acme Corp")
        agent = CPQAgent(customer_info=customer)
        assert agent.customer_info == customer
        assert agent.customer_info.name == "John Doe"
        assert agent.customer_info.company == "Acme Corp"


class TestAgentConfiguration:
    """Tests for agent configuration selection."""
    
    def test_scenario_1_configuration(self):
        """Test configuration selection for Scenario 1."""
        from src.agent.cpq_agent import CPQAgent
        import os
        if not os.getenv('OPENAI_API_KEY'):
            pytest.skip("OPENAI_API_KEY not set in environment")
        
        agent = CPQAgent()
        
        # Simulate configuration selection
        result = agent._select_full_configuration({
            'gpm': 40,
            'head_ft': 60,
            'fluid': 'water',
            'power_available': '230V_1ph',
            'environment': 'non-ATEX',
            'maintenance_bias': 'budget'
        })
        
        assert result['success'] is True
        config = result['configuration']
        assert config['family'] == 'P100'
        assert config['motor_hp'] == 3
        assert config['voltage'] == '230V_1ph'
        assert config['seal_type'] == 'Packing'
        assert config['material'] == 'CastIron'
        assert config['mount'] == 'CloseCoupled'
        assert config['atex'] is False
    
    def test_scenario_2_configuration(self):
        """Test configuration selection for Scenario 2."""
        from src.agent.cpq_agent import CPQAgent
        import os
        if not os.getenv('OPENAI_API_KEY'):
            pytest.skip("OPENAI_API_KEY not set in environment")
        
        agent = CPQAgent()
        
        result = agent._select_full_configuration({
            'gpm': 75,
            'head_ft': 100,
            'fluid': 'water',
            'power_available': '460V_3ph',
            'environment': 'non-ATEX',
            'maintenance_bias': 'low maintenance'
        })
        
        assert result['success'] is True
        config = result['configuration']
        assert config['family'] == 'P100'
        assert config['motor_hp'] == 5
        assert config['voltage'] == '460V_3ph'
        assert config['seal_type'] == 'Mechanical'
        assert config['material'] == 'CastIron'
        assert config['mount'] == 'CloseCoupled'
        assert config['atex'] is False
    
    def test_scenario_3_configuration(self):
        """Test configuration selection for Scenario 3 (ATEX)."""
        from src.agent.cpq_agent import CPQAgent
        import os
        if not os.getenv('OPENAI_API_KEY'):
            pytest.skip("OPENAI_API_KEY not set in environment")
        
        agent = CPQAgent()
        
        result = agent._select_full_configuration({
            'gpm': 120,
            'head_ft': 150,
            'fluid': 'hydrocarbon',
            'power_available': '460V_3ph',
            'environment': 'ATEX',
            'maintenance_bias': 'low maintenance'
        })
        
        assert result['success'] is True
        config = result['configuration']
        assert config['family'] == 'P200'
        assert config['motor_hp'] == 10
        assert config['voltage'] == '460V_3ph'
        assert config['seal_type'] == 'Mechanical'
        assert config['material'] == 'Stainless'
        assert config['mount'] == 'Base'
        assert config['atex'] is True


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
