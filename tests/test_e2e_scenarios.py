"""
End-to-end scenario tests.

These tests validate the complete CPQ workflow for all 3 scenarios,
generating actual quote files and verifying configurations and pricing.
"""
import pytest
import os
import json
from pathlib import Path

from src.workflows.activities import (
    collect_requirements_activity,
    select_config_activity,
    validate_activity,
    price_and_bom_activity,
    generate_canvas_activity,
    persist_activity
)


@pytest.mark.asyncio
class TestEndToEndScenarios:
    """End-to-end tests for all 3 scenarios."""
    
    async def test_scenario_1_end_to_end(self):
        """
        Test Scenario 1: Small, budget pump
        Expected: P100, 3HP, 230V_1ph, Packing, CastIron
        Expected price: ~$1,412 net
        """
        print("\n" + "="*60)
        print("SCENARIO 1: Small, Budget Pump")
        print("="*60)
        
        # Initial state
        state = {
            'customer': {'name': 'John Doe', 'company': 'Acme Co'},
            'requirements': {
                'gpm': 40,
                'head_ft': 60,
                'fluid': 'water',
                'power_available': '230V_1ph',
                'environment': 'non-ATEX',
                'maintenance_bias': 'budget'
            },
            'workflow_id': 'test-scenario-1-e2e'
        }
        
        # Execute workflow activities in sequence
        state = await collect_requirements_activity(state)
        print("✓ Requirements collected")
        
        state = await select_config_activity(state)
        print("✓ Configuration selected")
        
        state = await validate_activity(state)
        print("✓ Configuration validated")
        
        state = await price_and_bom_activity(state)
        print("✓ BOM and pricing generated")
        
        state = await generate_canvas_activity(state)
        print("✓ Canvas generated")
        
        state = await persist_activity(state)
        print("✓ Files persisted")
        
        # Verify configuration
        config = state['configuration']
        assert config['family'] == 'P100', f"Expected P100, got {config['family']}"
        assert config['motor_hp'] == 3, f"Expected 3 HP, got {config['motor_hp']}"
        assert config['voltage'] == '230V_1ph', f"Expected 230V_1ph, got {config['voltage']}"
        assert config['seal_type'] == 'Packing', f"Expected Packing, got {config['seal_type']}"
        assert config['material'] == 'CastIron', f"Expected CastIron, got {config['material']}"
        
        # Verify pricing (±$1 tolerance)
        pricing = state['pricing']
        expected_net = 1412
        actual_net = pricing['net_total']
        assert abs(actual_net - expected_net) <= 1, \
            f"Expected net ~${expected_net}, got ${actual_net}"
        
        # Verify files exist
        canvas_paths = state['canvas_paths']
        assert os.path.exists(canvas_paths['json']), "JSON file not created"
        assert os.path.exists(canvas_paths['markdown']), "Markdown file not created"
        
        print(f"\n✓ All assertions passed")
        print(f"  Net price: ${actual_net:.2f} (expected ~${expected_net})")
        print(f"  Files: {canvas_paths['markdown']}")
        print("="*60 + "\n")
    
    async def test_scenario_2_end_to_end(self):
        """
        Test Scenario 2: Medium, low maintenance
        Expected: P100, 5HP, 460V_3ph, Mechanical, CastIron
        Expected price: ~$1,908 net
        """
        print("\n" + "="*60)
        print("SCENARIO 2: Medium, Low Maintenance")
        print("="*60)
        
        state = {
            'customer': {'name': 'Jane Smith', 'company': 'Test Corp'},
            'requirements': {
                'gpm': 75,
                'head_ft': 100,
                'fluid': 'water',
                'power_available': '460V_3ph',
                'environment': 'non-ATEX',
                'maintenance_bias': 'low maintenance'
            },
            'workflow_id': 'test-scenario-2-e2e'
        }
        
        # Execute workflow
        state = await collect_requirements_activity(state)
        state = await select_config_activity(state)
        state = await validate_activity(state)
        state = await price_and_bom_activity(state)
        state = await generate_canvas_activity(state)
        state = await persist_activity(state)
        
        print("✓ All activities completed")
        
        # Verify configuration
        config = state['configuration']
        assert config['family'] == 'P100'
        assert config['motor_hp'] == 5
        assert config['voltage'] == '460V_3ph'
        assert config['seal_type'] == 'Mechanical'
        assert config['material'] == 'CastIron'
        
        # Verify pricing
        pricing = state['pricing']
        expected_net = 1908
        actual_net = pricing['net_total']
        assert abs(actual_net - expected_net) <= 1
        
        # Verify files
        canvas_paths = state['canvas_paths']
        assert os.path.exists(canvas_paths['json'])
        assert os.path.exists(canvas_paths['markdown'])
        
        print(f"✓ All assertions passed")
        print(f"  Net price: ${actual_net:.2f} (expected ~${expected_net})")
        print("="*60 + "\n")
    
    async def test_scenario_3_end_to_end(self):
        """
        Test Scenario 3: ATEX environment
        Expected: P200, 10HP, 460V_3ph, Mechanical, Stainless, Base, ATEX
        Expected price: ~$4,332 net
        """
        print("\n" + "="*60)
        print("SCENARIO 3: ATEX Environment")
        print("="*60)
        
        state = {
            'customer': {'name': 'Bob Johnson', 'company': 'Industrial Co'},
            'requirements': {
                'gpm': 120,
                'head_ft': 150,
                'fluid': 'hydrocarbon',
                'power_available': '460V_3ph',
                'environment': 'ATEX',
                'maintenance_bias': 'low maintenance'
            },
            'workflow_id': 'test-scenario-3-e2e'
        }
        
        # Execute workflow
        state = await collect_requirements_activity(state)
        state = await select_config_activity(state)
        state = await validate_activity(state)
        state = await price_and_bom_activity(state)
        state = await generate_canvas_activity(state)
        state = await persist_activity(state)
        
        print("✓ All activities completed")
        
        # Verify ATEX configuration
        config = state['configuration']
        assert config['family'] == 'P200'
        assert config['motor_hp'] == 10
        assert config['voltage'] == '460V_3ph'
        assert config['seal_type'] == 'Mechanical'
        assert config['material'] == 'Stainless'
        assert config['mount'] == 'Base'
        assert config['atex'] is True
        
        # Verify pricing
        pricing = state['pricing']
        expected_net = 4332
        actual_net = pricing['net_total']
        assert abs(actual_net - expected_net) <= 1
        
        # Verify files
        canvas_paths = state['canvas_paths']
        assert os.path.exists(canvas_paths['json'])
        assert os.path.exists(canvas_paths['markdown'])
        
        # Verify JSON content
        with open(canvas_paths['json'], 'r') as f:
            quote_data = json.load(f)
            assert quote_data['configuration']['atex'] is True
            assert 'atex' in quote_data['rationale'].lower()
        
        print(f"✓ All assertions passed")
        print(f"  Net price: ${actual_net:.2f} (expected ~${expected_net})")
        print(f"  ATEX compliance verified")
        print("="*60 + "\n")


if __name__ == '__main__':
    pytest.main([__file__, '-v', '-s'])
