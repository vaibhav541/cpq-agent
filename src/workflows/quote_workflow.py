"""
Temporal workflow for CPQ quote generation.
"""
from temporalio import workflow
from temporalio.common import RetryPolicy
from datetime import timedelta
from typing import Dict, Any
import time

# Import activities
with workflow.unsafe.imports_passed_through():
    from src.workflows.activities import (
        collect_requirements_activity,
        select_config_activity,
        validate_activity,
        price_and_bom_activity,
        generate_canvas_activity,
        persist_activity
    )


@workflow.defn
class QuoteWorkflow:
    """
    Main CPQ workflow that orchestrates the quote generation process.
    
    This workflow executes 6 sequential activities:
    1. Collect requirements
    2. Select configuration
    3. Validate configuration
    4. Generate BOM and pricing
    5. Generate canvas
    6. Persist quote files
    
    The workflow maintains state across activities and provides
    durable execution with automatic retry mechanisms.
    """
    
    @workflow.run
    async def run(self, initial_state: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute the complete CPQ workflow.
        
        Args:
            initial_state: Initial workflow state containing:
                - customer: Customer information (name, company)
                - requirements: Pump requirements (gpm, head_ft, etc.)
                - workflow_id: Unique identifier for this workflow
                
        Returns:
            Final state with canvas_paths and complete quote information
        """
        workflow.logger.info(f"Starting QuoteWorkflow: {initial_state.get('workflow_id', 'unknown')}")
        
        # Initialize state with workflow ID if not present
        if 'workflow_id' not in initial_state:
            initial_state['workflow_id'] = f"quote-{int(time.time())}"
        
        state = initial_state
        
        # Activity 1: Collect Requirements
        workflow.logger.info("Step 1: Collecting requirements...")
        state = await workflow.execute_activity(
            collect_requirements_activity,
            state,
            start_to_close_timeout=timedelta(minutes=10),
            retry_policy=RetryPolicy(
                initial_interval=timedelta(seconds=1),
                maximum_attempts=3
            )
        )
        
        # Activity 2: Select Configuration
        workflow.logger.info("Step 2: Selecting configuration...")
        state = await workflow.execute_activity(
            select_config_activity,
            state,
            start_to_close_timeout=timedelta(seconds=30),
            retry_policy=RetryPolicy(
                initial_interval=timedelta(seconds=1),
                maximum_attempts=3
            )
        )
        
        # Activity 3: Validate Configuration
        workflow.logger.info("Step 3: Validating configuration...")
        state = await workflow.execute_activity(
            validate_activity,
            state,
            start_to_close_timeout=timedelta(seconds=30),
            retry_policy=RetryPolicy(
                initial_interval=timedelta(seconds=1),
                maximum_attempts=3
            )
        )
        
        # Activity 4: Generate BOM and Pricing
        workflow.logger.info("Step 4: Generating BOM and pricing...")
        state = await workflow.execute_activity(
            price_and_bom_activity,
            state,
            start_to_close_timeout=timedelta(seconds=30),
            retry_policy=RetryPolicy(
                initial_interval=timedelta(seconds=1),
                maximum_attempts=3
            )
        )
        
        # Activity 5: Generate Canvas
        workflow.logger.info("Step 5: Generating canvas...")
        state = await workflow.execute_activity(
            generate_canvas_activity,
            state,
            start_to_close_timeout=timedelta(seconds=30),
            retry_policy=RetryPolicy(
                initial_interval=timedelta(seconds=1),
                maximum_attempts=3
            )
        )
        
        # Activity 6: Persist Quote Files
        workflow.logger.info("Step 6: Persisting quote files...")
        state = await workflow.execute_activity(
            persist_activity,
            state,
            start_to_close_timeout=timedelta(seconds=30),
            retry_policy=RetryPolicy(
                initial_interval=timedelta(seconds=1),
                maximum_attempts=3
            )
        )
        
        workflow.logger.info(
            f"QuoteWorkflow completed successfully. "
            f"Files saved: {state.get('canvas_paths', {})}"
        )
        
        return state
