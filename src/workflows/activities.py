"""
Temporal activities for CPQ workflow orchestration.

Refactored to support multiple product types through product catalog.
"""
from temporalio import activity
from typing import Dict, Any
import os
from src.agent.cpq_agent import CPQAgent
from src.agent.product_catalog import ProductCatalog
from src.agent.generic_selector import load_selector_for_product
from src.agent.constraint_engine import ConstraintEngine
from src.tools.bom_expander import BOMExpander
from src.tools.price_calculator import PriceCalculator
from src.tools.persist_canvas import PersistCanvas
from src.models.schemas import (
    RequirementsState, ConfigurationState,
    CustomerInfo, QuoteWorkflowState, BOMItem, PricingState
)


@activity.defn
async def collect_requirements_activity(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Activity 1: Collect requirements through agent conversation.
    
    Works with any product type specified in state['product_type'].
    
    Args:
        state: Current workflow state with product_type
        
    Returns:
        Updated state with requirements
    """
    product_type = state.get('product_type', 'pumps')
    activity.logger.info(f"Collecting requirements for {product_type}...")
    
    # Get product configuration to know what requirements are needed
    catalog = ProductCatalog()
    product_config = catalog.get_product(product_type)
    
    # In production, this would use the CPQAgent to converse with the user
    # For testing/demo, we expect requirements to be pre-filled in state
    requirements = state.get('requirements', {})
    
    # Validate required fields based on product configuration
    required_fields = [
        field_name for field_name, field_config in product_config.requirements.items()
        if field_config.required
    ]
    
    missing_fields = [f for f in required_fields if not requirements.get(f)]
    
    if missing_fields:
        activity.logger.warning(f"Missing required fields: {missing_fields}")
        # In production, would prompt user for these
    
    state['requirements'] = requirements
    activity.logger.info(f"Requirements collected: {requirements}")
    
    return state


@activity.defn
async def select_config_activity(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Activity 2: Select configuration based on requirements.
    
    Uses product-specific selector loaded from catalog.
    
    Args:
        state: Current workflow state with product_type and requirements
        
    Returns:
        Updated state with configuration
    """
    product_type = state.get('product_type', 'pumps')
    activity.logger.info(f"Selecting {product_type} configuration...")
    
    requirements = state['requirements']
    
    # Load product configuration and selector
    catalog = ProductCatalog()
    product_config = catalog.get_product(product_type)
    selector = load_selector_for_product(product_config)
    
    # Use product-specific selector
    result = selector.select_configuration(requirements)
    
    if not result:
        raise ValueError(f"No matching {product_type} configuration found for requirements")
    
    # Extract configuration from result (may be dict with 'configuration' key or just the config)
    if isinstance(result, dict) and 'configuration' in result:
        configuration = result['configuration']
    else:
        configuration = result
    
    state['configuration'] = configuration
    activity.logger.info(f"Configuration selected: {configuration}")
    
    return state


@activity.defn
async def validate_activity(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Activity 3: Validate configuration against all constraints.
    
    Uses product-specific constraints from catalog.
    
    Args:
        state: Current workflow state with product_type and configuration
        
    Returns:
        Updated state (raises exception if validation fails)
    """
    product_type = state.get('product_type', 'pumps')
    activity.logger.info(f"Validating {product_type} configuration...")
    
    configuration = state['configuration']
    
    # Load product configuration and constraint engine
    catalog = ProductCatalog()
    product_config = catalog.get_product(product_type)
    constraint_engine = ConstraintEngine(product_config.constraints)
    
    # Validate constraints
    validation = constraint_engine.validate(configuration)
    
    if not validation.valid:
        violations = [v.description for v in validation.violations]
        error_msg = f"Configuration validation failed: {', '.join(violations)}"
        activity.logger.error(error_msg)
        raise ValueError(error_msg)
    
    activity.logger.info("Configuration validated successfully")
    return state


@activity.defn
async def price_and_bom_activity(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Activity 4: Generate BOM and calculate pricing.
    
    Uses product-specific BOM and pricing rules from catalog.
    
    Args:
        state: Current workflow state with product_type and configuration
        
    Returns:
        Updated state with BOM and pricing
    """
    product_type = state.get('product_type', 'pumps')
    activity.logger.info(f"Generating BOM and pricing for {product_type}...")
    
    configuration = state['configuration']
    
    # Generate BOM with product-specific rules
    bom_expander = BOMExpander(product_type=product_type)
    bom = bom_expander.expand(configuration)
    
    # Calculate pricing with product-specific rules
    price_calculator = PriceCalculator(product_type=product_type)
    pricing = price_calculator.calculate(bom)
    
    state['bom'] = [item.model_dump() for item in bom]
    state['pricing'] = pricing.model_dump()
    
    activity.logger.info(
        f"BOM generated with {len(bom)} items, "
        f"list price: ${pricing.list_total}, net price: ${pricing.net_total}"
    )
    
    return state


@activity.defn
async def generate_canvas_activity(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Activity 5: Generate CPQ canvas with all quote details.
    
    Creates a comprehensive quote canvas with product-specific rationale.
    
    Args:
        state: Current workflow state with product_type, BOM and pricing
        
    Returns:
        Updated state with canvas path
    """
    product_type = state.get('product_type', 'pumps')
    activity.logger.info(f"Generating canvas for {product_type}...")
    
    # Build rationale using product-specific selector if available
    catalog = ProductCatalog()
    product_config = catalog.get_product(product_type)
    selector = load_selector_for_product(product_config)
    
    if hasattr(selector, 'build_rationale'):
        rationale = selector.build_rationale(
            state['requirements'],
            state['configuration']
        )
    else:
        # Generic rationale
        rationale = f"Selected {product_config.display_name} configuration based on requirements."
    
    state['rationale'] = rationale
    state['next_steps'] = [
        "Review and approve quote",
        "Confirm delivery timeline",
        "Process order"
    ]
    
    activity.logger.info("Canvas generated with rationale and next steps")
    
    return state


@activity.defn
async def persist_activity(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Activity 6: Persist quote canvas to files.
    
    Saves the complete quote canvas to JSON and Markdown files
    in the runs directory.
    
    Args:
        state: Current workflow state with all quote information
        
    Returns:
        Updated state with file paths
    """
    product_type = state.get('product_type', 'pumps')
    activity.logger.info(f"Persisting canvas for {product_type}...")
    
    # Create QuoteWorkflowState from dict
    customer = CustomerInfo(**state.get('customer', {'name': 'Customer', 'company': 'Company'}))
    requirements = RequirementsState(product_type=product_type, **state['requirements'])
    configuration = ConfigurationState(product_type=product_type, **state['configuration'])
    
    bom = [BOMItem(**item) for item in state['bom']]
    pricing = PricingState(**state['pricing'])
    
    quote_state = QuoteWorkflowState(
        product_type=product_type,
        customer=customer,
        requirements=requirements,
        configuration=configuration,
        bom=bom,
        pricing=pricing,
        workflow_id=state['workflow_id'],
        rationale=state['rationale'],
        next_steps=state['next_steps']
    )
    
    # Persist canvas
    canvas = PersistCanvas()
    paths = canvas.persist(quote_state, format='both')
    
    state['canvas_paths'] = paths
    
    activity.logger.info(f"Canvas persisted to: {paths}")
    
    return state
