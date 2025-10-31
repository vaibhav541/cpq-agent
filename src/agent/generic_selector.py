"""
Generic selector for declarative product configuration.

Handles products that define selection rules in YAML rather than custom code.
"""
from typing import Dict, Any, List, Optional
from .product_config import ProductConfig


class GenericSelector:
    """
    Generic selector that executes declarative selection rules from YAML.
    
    For products with simple selection logic that can be expressed as
    if-then rules in configuration rather than custom Python code.
    """
    
    def __init__(self, product_config: ProductConfig, data_loader=None):
        """
        Initialize generic selector.
        
        Args:
            product_config: Product configuration with selection_rules
            data_loader: Optional data loader instance
        """
        self.product = product_config
        self.data_loader = data_loader
        
        if not product_config.selection_rules:
            raise ValueError(
                f"Product '{product_config.product_type}' has no selection_rules. "
                "Use selection_strategy='custom' for custom selection logic."
            )
    
    def select_configuration(self, requirements: Dict[str, Any]) -> Dict[str, Any]:
        """
        Select configuration using declarative rules.
        
        Args:
            requirements: Customer requirements as key-value pairs
            
        Returns:
            Selected configuration as key-value pairs
            
        Raises:
            ValueError: If no matching rule found
        """
        # Evaluate each rule in order
        for rule in self.product.selection_rules:
            if_clause = rule.get('if')
            then_clause = rule.get('then')
            
            if not if_clause or not then_clause:
                continue
            
            # Evaluate the if condition
            if self._evaluate_condition(if_clause, requirements):
                # Return the then configuration
                return self._expand_configuration(then_clause, requirements)
        
        # No matching rule found
        raise ValueError(
            f"No matching configuration found for requirements: {requirements}"
        )
    
    def _evaluate_condition(self, condition: str, context: Dict[str, Any]) -> bool:
        """
        Evaluate a condition expression.
        
        Supports:
        - Simple equality: key == 'value'
        - Comparisons: key <= value, key >= value, key < value, key > value
        - Logical AND: condition1 AND condition2
        - Logical OR: condition1 OR condition2
        
        Args:
            condition: Condition string (e.g., "usage == 'gaming' AND budget >= 1000")
            context: Variables available for evaluation
            
        Returns:
            True if condition is met, False otherwise
        """
        # Simple recursive descent parser for conditions
        
        # Handle OR first (lowest precedence)
        if ' OR ' in condition:
            parts = condition.split(' OR ')
            return any(self._evaluate_condition(part.strip(), context) for part in parts)
        
        # Handle AND
        if ' AND ' in condition:
            parts = condition.split(' AND ')
            return all(self._evaluate_condition(part.strip(), context) for part in parts)
        
        # Handle single comparison
        for op in ['<=', '>=', '==', '!=', '<', '>']:
            if op in condition:
                left, right = condition.split(op, 1)
                left = left.strip()
                right = right.strip()
                
                # Get left value from context
                left_val = context.get(left)
                if left_val is None:
                    return False
                
                # Parse right value (could be string literal, number, or variable)
                if right.startswith("'") and right.endswith("'"):
                    # String literal
                    right_val = right[1:-1]
                elif right.startswith('"') and right.endswith('"'):
                    # String literal
                    right_val = right[1:-1]
                elif right.replace('.', '').replace('-', '').isdigit():
                    # Number
                    right_val = float(right) if '.' in right else int(right)
                else:
                    # Variable from context
                    right_val = context.get(right)
                
                # Perform comparison
                if op == '==':
                    return left_val == right_val
                elif op == '!=':
                    return left_val != right_val
                elif op == '<':
                    return left_val < right_val
                elif op == '>':
                    return left_val > right_val
                elif op == '<=':
                    return left_val <= right_val
                elif op == '>=':
                    return left_val >= right_val
        
        # Couldn't parse condition
        return False
    
    def _expand_configuration(
        self, 
        config_template: Dict[str, Any], 
        requirements: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Expand configuration template, substituting variables.
        
        Args:
            config_template: Configuration with possible variable references
            requirements: Available variables
            
        Returns:
            Expanded configuration
        """
        result = {}
        
        for key, value in config_template.items():
            if isinstance(value, dict):
                # Nested dict - recursively expand
                result[key] = self._expand_configuration(value, requirements)
            elif isinstance(value, str) and value.startswith('{') and value.endswith('}'):
                # Variable reference like {seating_capacity}
                var_name = value[1:-1]
                result[key] = requirements.get(var_name, value)
            else:
                # Literal value
                result[key] = value
        
        return result


def load_selector_for_product(product_config: ProductConfig, data_loader=None):
    """
    Load appropriate selector for a product.
    
    Attempts to load custom selector if strategy='custom',
    falls back to GenericSelector if strategy='declarative'.
    
    Args:
        product_config: Product configuration
        data_loader: Optional data loader instance
        
    Returns:
        Selector instance (custom or generic)
    """
    if product_config.selection_strategy == 'declarative':
        return GenericSelector(product_config, data_loader)
    
    # Load custom selector
    if not product_config.selection_logic:
        raise ValueError(
            f"Product '{product_config.product_type}' uses custom strategy "
            "but has no selection_logic defined"
        )
    
    # Import custom selector module
    import importlib
    module_path = f"src.products.{product_config.product_type}.{product_config.selection_logic}"
    
    try:
        module = importlib.import_module(module_path)
    except ImportError as e:
        raise ImportError(
            f"Failed to import custom selector for '{product_config.product_type}': {e}"
        )
    
    # Look for Selector class or {ProductType}Selector class
    selector_class_name = f"{product_config.product_type.title()}Selector"
    
    if hasattr(module, selector_class_name):
        selector_class = getattr(module, selector_class_name)
    elif hasattr(module, 'Selector'):
        selector_class = getattr(module, 'Selector')
    else:
        raise ValueError(
            f"Custom selector module for '{product_config.product_type}' "
            f"must define either '{selector_class_name}' or 'Selector' class"
        )
    
    # Instantiate selector
    return selector_class(data_loader)
