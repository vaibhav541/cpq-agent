"""
Tests for Temporal workflow and activities.
"""
import pytest
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker
from temporalio.client import WorkflowFailureError

from src.workflows.quote_workflow import QuoteWorkflow
from src.workflows.activities import (
    collect_requirements_activity,
    select_config_activity,
    validate_activity,
    price_and_bom_activity,
    generate_canvas_activity,
    persist_activity
)


@pytest.mark.asyncio
class TestWorkflowActivities:
    """Tests for individual workflow activities."""
    
    async def test_collect_requirements_activity(self):
        """Test requirements collection activity."""
        state = {
            'requirements': {
                'gpm': 75,
                'head_ft': 100,
                'fluid': 'water',
                'power_available': '460V_3ph',
                'environment': 'non-ATEX'
            }
        }
        
        result = await collect_requirements_activity(state)
        
        assert 'requirements' in result
        assert result['requirements']['gpm'] == 75
        assert result['requirements']['head_ft'] == 100
    
    async def test_select_config_activity(self):
        """Test configuration selection activity."""
        state = {
            'requirements': {
                'gpm': 75,
                'head_ft': 100,
                'fluid': 'water',
                'power_available': '460V_3ph',
                'environment': 'non-ATEX',
                'maintenance_bias': 'low maintenance'
            }
        }
        
        result = await select_config_activity(state)
        
        assert 'configuration' in result
        config = result['configuration']
        assert config['family'] == 'P100'
        assert config['motor_hp'] == 5
        assert config['voltage'] == '460V_3ph'
        assert config['seal_type'] == 'Mechanical'
    
    async def test_validate_activity_success(self):
        """Test validation activity with valid configuration."""
        state = {
            'configuration': {
                'family': 'P100',
                'motor_hp': 5,
                'voltage': '460V_3ph',
                'seal_type': 'Mechanical',
                'material': 'CastIron',
                'mount': 'CloseCoupled',
                'impeller': 'IMP-120-M',
                'atex': False
            }
        }
        
        result = await validate_activity(state)
        assert result == state
    
    async def test_validate_activity_failure(self):
        """Test validation activity with invalid configuration."""
        state = {
            'configuration': {
                'family': 'P100',
                'motor_hp': 5,
                'voltage': '230V_1ph',  # Invalid: 230V requires HP <= 3
                'seal_type': 'Mechanical',
                'material': 'CastIron',
                'mount': 'CloseCoupled',
                'impeller': 'IMP-120-M',
                'atex': False
            }
        }
        
        with pytest.raises(ValueError, match="validation failed"):
            await validate_activity(state)
    
    async def test_price_and_bom_activity(self):
        """Test BOM and pricing activity."""
        state = {
            'configuration': {
                'family': 'P100',
                'motor_hp': 5,
                'voltage': '460V_3ph',
                'seal_type': 'Mechanical',
                'material': 'CastIron',
                'mount': 'CloseCoupled',
                'impeller': 'IMP-120-M',
                'atex': False
            }
        }
        
        result = await price_and_bom_activity(state)
        
        assert 'bom' in result
        assert 'pricing' in result
        assert len(result['bom']) > 0
        assert result['pricing']['list_total'] > 0
        assert result['pricing']['net_total'] > 0
    
    async def test_generate_canvas_activity(self):
        """Test canvas generation activity."""
        state = {
            'requirements': {
                'gpm': 75,
                'head_ft': 100
            },
            'configuration': {
                'family': 'P100',
                'motor_hp': 5,
                'voltage': '460V_3ph',
                'seal_type': 'Mechanical',
                'material': 'CastIron',
                'mount': 'CloseCoupled',
                'atex': False
            }
        }
        
        result = await generate_canvas_activity(state)
        
        assert 'rationale' in result
        assert 'next_steps' in result
        assert len(result['next_steps']) > 0
        assert '75' in result['rationale']
    
    async def test_persist_activity(self):
        """Test canvas persistence activity."""
        state = {
            'customer': {'name': 'Test Customer', 'company': 'Test Co'},
            'requirements': {
                'gpm': 75,
                'head_ft': 100,
                'fluid': 'water',
                'power_available': '460V_3ph',
                'environment': 'non-ATEX'
            },
            'configuration': {
                'family': 'P100',
                'motor_hp': 5,
                'voltage': '460V_3ph',
                'seal_type': 'Mechanical',
                'material': 'CastIron',
                'mount': 'CloseCoupled',
                'impeller': 'IMP-120-M',
                'atex': False
            },
            'bom': [
                {
                    'sku': 'TEST-SKU',
                    'desc': 'Test Item',
                    'qty': 1,
                    'unit_price': 100.0,
                    'ext_price': 100.0
                }
            ],
            'pricing': {
                'list_total': 100.0,
                'discount_pct': 20,
                'net_total': 80.0
            },
            'workflow_id': 'test-workflow',
            'rationale': 'Test rationale',
            'next_steps': ['Test step']
        }
        
        result = await persist_activity(state)
        
        assert 'canvas_paths' in result
        assert 'json' in result['canvas_paths']
        assert 'markdown' in result['canvas_paths']


@pytest.mark.asyncio
class TestQuoteWorkflow:
    """Tests for the complete QuoteWorkflow."""
    
    async def test_workflow_scenario_1(self):
        """Test workflow with Scenario 1 (Small, budget)."""
        async with await WorkflowEnvironment.start_time_skipping() as env:
            async with Worker(
                env.client,
                task_queue="test-queue",
                workflows=[QuoteWorkflow],
                activities=[
                    collect_requirements_activity,
                    select_config_activity,
                    validate_activity,
                    price_and_bom_activity,
                    generate_canvas_activity,
                    persist_activity
                ]
            ):
                initial_state = {
                    'customer': {
                        'name': 'Test Customer',
                        'company': 'Acme Co'
                    },
                    'requirements': {
                        'gpm': 40,
                        'head_ft': 60,
                        'fluid': 'water',
                        'power_available': '230V_1ph',
                        'environment': 'non-ATEX',
                        'maintenance_bias': 'budget'
                    },
                    'workflow_id': 'test-scenario-1'
                }
                
                result = await env.client.execute_workflow(
                    QuoteWorkflow.run,
                    initial_state,
                    id="test-workflow-1",
                    task_queue="test-queue"
                )
                
                # Verify workflow completed successfully
                assert 'configuration' in result
                assert 'bom' in result
                assert 'pricing' in result
                assert 'canvas_paths' in result
                
                # Verify correct configuration
                config = result['configuration']
                assert config['family'] == 'P100'
                assert config['motor_hp'] == 3
                assert config['voltage'] == '230V_1ph'
                assert config['seal_type'] == 'Packing'
                assert config['material'] == 'CastIron'
    
    async def test_workflow_scenario_2(self):
        """Test workflow with Scenario 2 (Medium, low maintenance)."""
        async with await WorkflowEnvironment.start_time_skipping() as env:
            async with Worker(
                env.client,
                task_queue="test-queue",
                workflows=[QuoteWorkflow],
                activities=[
                    collect_requirements_activity,
                    select_config_activity,
                    validate_activity,
                    price_and_bom_activity,
                    generate_canvas_activity,
                    persist_activity
                ]
            ):
                initial_state = {
                    'customer': {
                        'name': 'Test Customer',
                        'company': 'Acme Co'
                    },
                    'requirements': {
                        'gpm': 75,
                        'head_ft': 100,
                        'fluid': 'water',
                        'power_available': '460V_3ph',
                        'environment': 'non-ATEX',
                        'maintenance_bias': 'low maintenance'
                    },
                    'workflow_id': 'test-scenario-2'
                }
                
                result = await env.client.execute_workflow(
                    QuoteWorkflow.run,
                    initial_state,
                    id="test-workflow-2",
                    task_queue="test-queue"
                )
                
                # Verify correct configuration
                config = result['configuration']
                assert config['family'] == 'P100'
                assert config['motor_hp'] == 5
                assert config['voltage'] == '460V_3ph'
                assert config['seal_type'] == 'Mechanical'
                
                # Verify pricing is in expected range
                assert result['pricing']['net_total'] > 1800
                assert result['pricing']['net_total'] < 2000
    
    async def test_workflow_scenario_3(self):
        """Test workflow with Scenario 3 (ATEX)."""
        async with await WorkflowEnvironment.start_time_skipping() as env:
            async with Worker(
                env.client,
                task_queue="test-queue",
                workflows=[QuoteWorkflow],
                activities=[
                    collect_requirements_activity,
                    select_config_activity,
                    validate_activity,
                    price_and_bom_activity,
                    generate_canvas_activity,
                    persist_activity
                ]
            ):
                initial_state = {
                    'customer': {
                        'name': 'Test Customer',
                        'company': 'Acme Co'
                    },
                    'requirements': {
                        'gpm': 120,
                        'head_ft': 150,
                        'fluid': 'hydrocarbon',
                        'power_available': '460V_3ph',
                        'environment': 'ATEX',
                        'maintenance_bias': 'low maintenance'
                    },
                    'workflow_id': 'test-scenario-3'
                }
                
                result = await env.client.execute_workflow(
                    QuoteWorkflow.run,
                    initial_state,
                    id="test-workflow-3",
                    task_queue="test-queue"
                )
                
                # Verify ATEX configuration
                config = result['configuration']
                assert config['family'] == 'P200'
                assert config['motor_hp'] == 10
                assert config['voltage'] == '460V_3ph'
                assert config['seal_type'] == 'Mechanical'
                assert config['material'] == 'Stainless'
                assert config['mount'] == 'Base'
                assert config['atex'] is True
                
                # Verify pricing is in expected range
                assert result['pricing']['net_total'] > 4200
                assert result['pricing']['net_total'] < 4400


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
