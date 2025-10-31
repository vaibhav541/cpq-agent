"""
Dynamic constraint evaluation engine.

Evaluates constraint rules defined in product configuration.
"""
from typing import Dict, Any, List, Optional, Tuple
from .product_config import ConstraintConfig


class ConstraintViolation:
    """Represents a constraint violation."""
    
    def __init__(
        self, 
        constraint_id: str,
        description: str,
        rule: str,
        current_value: Any = None,
        expected_value: Any = None
    ):
        self.constraint_id = constraint_id
        self.description = description
        self.rule = rule
        self.current_value = current_value
        self.expected_value = expected_value
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            'constraint_id': self.constraint_id,
            'description': self.description,
            'rule': self.rule,
            'current_value': self.current_value,
            'expected_value': self.expected_value
        }
    
    def __str__(self) -> str:
        return f"{self.description} (Rule: {self.rule})"


class ValidationResult:
    """Result of constraint validation."""
    
    def __init__(self, valid: bool, violations: List[ConstraintViolation] = None):
        self.valid = valid
        self.violations = violations or []
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            'valid': self.valid,
            'violations': [v.to_dict() for v in self.violations]
        }


class ConstraintEngine:
    """
    Engine for evaluating constraint rules.
    
    Supports a simple DSL for expressing constraints:
    - Comparisons: ==, !=, <, >, <=, >=
    - Logical operators: AND, OR
    - Implication: ->  (if A then B)
    - Parentheses for grouping
    """
    
    def __init__(self, constraints: List[ConstraintConfig]):
        """
        Initialize constraint engine.
        
        Args:
            constraints: List of constraint configurations to evaluate
        """
        self.constraints = constraints
    
    def validate(self, configuration: Dict[str, Any]) -> ValidationResult:
        """
        Validate a configuration against all constraints.
        
        Args:
            configuration: Configuration to validate
            
        Returns:
            ValidationResult with valid flag and list of violations
        """
        violations = []
        
        for constraint in self.constraints:
            if not self.evaluate_constraint(constraint.rule, configuration):
                violation = ConstraintViolation(
                    constraint_id=constraint.id,
                    description=constraint.description,
                    rule=constraint.rule
                )
                violations.append(violation)
        
        return ValidationResult(
            valid=len(violations) == 0,
            violations=violations
        )
    
    def evaluate_constraint(self, rule: str, context: Dict[str, Any]) -> bool:
        """
        Evaluate a single constraint rule.
        
        Args:
            rule: Constraint rule expression
            context: Variable context (configuration)
            
        Returns:
            True if constraint is satisfied, False otherwise
        """
        # Handle implication (->)
        if '->' in rule:
            # A -> B means "if A then B" which is equivalent to "NOT A OR B"
            antecedent, consequent = rule.split('->', 1)
            antecedent = antecedent.strip()
            consequent = consequent.strip()
            
            # Evaluate antecedent
            ant_result = self._evaluate_expression(antecedent, context)
            
            # If antecedent is false, implication is vacuously true
            if not ant_result:
                return True
            
            # If antecedent is true, consequent must also be true
            return self._evaluate_expression(consequent, context)
        
        # No implication, just evaluate the expression
        return self._evaluate_expression(rule, context)
    
    def _evaluate_expression(self, expr: str, context: Dict[str, Any]) -> bool:
        """
        Evaluate a boolean expression.
        
        Supports: AND, OR, comparisons, parentheses
        
        Args:
            expr: Expression to evaluate
            context: Variable context
            
        Returns:
            Boolean result
        """
        expr = expr.strip()
        
        # Handle parentheses (simplified - doesn't handle nested properly)
        if '(' in expr and ')' in expr:
            # For now, strip outer parens
            if expr.startswith('(') and expr.endswith(')'):
                expr = expr[1:-1].strip()
        
        # Handle OR (lowest precedence)
        if ' OR ' in expr:
            parts = expr.split(' OR ')
            return any(self._evaluate_expression(part.strip(), context) for part in parts)
        
        # Handle AND
        if ' AND ' in expr:
            parts = expr.split(' AND ')
            return all(self._evaluate_expression(part.strip(), context) for part in parts)
        
        # Handle single comparison
        for op in ['<=', '>=', '==', '!=', '<', '>']:
            if op in expr:
                left, right = expr.split(op, 1)
                left = left.strip()
                right = right.strip()
                
                # Get left value
                left_val = self._get_value(left, context)
                if left_val is None:
                    # Variable doesn't exist - constraint not applicable
                    return True
                
                # Get right value
                right_val = self._parse_value(right, context)
                
                # Perform comparison
                try:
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
                except (TypeError, ValueError):
                    # Can't compare - constraint violated
                    return False
        
        # Couldn't parse - assume true (don't fail on parse errors)
        return True
    
    def _get_value(self, key: str, context: Dict[str, Any]) -> Any:
        """
        Get a value from context, supporting dot notation.
        
        Args:
            key: Key to look up (e.g., 'motor_hp' or 'cpu.tdp')
            context: Context dictionary
            
        Returns:
            Value or None if not found
        """
        # Support dot notation for nested access
        if '.' in key:
            parts = key.split('.')
            value = context
            for part in parts:
                if isinstance(value, dict):
                    value = value.get(part)
                else:
                    return None
            return value
        else:
            return context.get(key)
    
    def _parse_value(self, value_str: str, context: Dict[str, Any]) -> Any:
        """
        Parse a value from string.
        
        Can be:
        - String literal: 'value' or "value"
        - Number: 123 or 45.6
        - Boolean: true, false
        - Variable: variable_name
        
        Args:
            value_str: String to parse
            context: Context for variable lookup
            
        Returns:
            Parsed value
        """
        value_str = value_str.strip()
        
        # String literal
        if (value_str.startswith("'") and value_str.endswith("'")) or \
           (value_str.startswith('"') and value_str.endswith('"')):
            return value_str[1:-1]
        
        # Boolean
        if value_str.lower() == 'true':
            return True
        if value_str.lower() == 'false':
            return False
        
        # Number
        if value_str.replace('.', '').replace('-', '').isdigit():
            return float(value_str) if '.' in value_str else int(value_str)
        
        # Variable lookup
        return self._get_value(value_str, context)
    
    def get_applicable_constraints(
        self, 
        configuration: Dict[str, Any]
    ) -> List[ConstraintConfig]:
        """
        Get constraints that are applicable to the given configuration.
        
        A constraint is applicable if all variables it references exist
        in the configuration.
        
        Args:
            configuration: Configuration to check
            
        Returns:
            List of applicable constraints
        """
        applicable = []
        
        for constraint in self.constraints:
            # Extract variables from rule (simplified)
            # This is a heuristic - just check if variables exist
            variables = self._extract_variables(constraint.rule)
            
            if all(var in configuration for var in variables):
                applicable.append(constraint)
        
        return applicable
    
    def _extract_variables(self, rule: str) -> List[str]:
        """
        Extract variable names from a rule.
        
        Simple heuristic: words that aren't operators or literals.
        
        Args:
            rule: Rule string
            
        Returns:
            List of variable names
        """
        # Remove operators and common keywords
        for token in ['AND', 'OR', '->', '==', '!=', '<=', '>=', '<', '>', '(', ')', 'true', 'false']:
            rule = rule.replace(token, ' ')
        
        # Split on whitespace
        words = rule.split()
        
        # Filter out numbers and string literals
        variables = []
        for word in words:
            word = word.strip()
            if not word:
                continue
            # Skip numbers
            if word.replace('.', '').replace('-', '').isdigit():
                continue
            # Skip string literals
            if word.startswith(("'", '"')):
                continue
            variables.append(word)
        
        return variables
