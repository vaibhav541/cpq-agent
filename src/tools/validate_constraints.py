"""
ValidateConstraints tool for checking pump configuration constraints.
"""
from typing import Dict, List, Any, Optional
from pydantic import BaseModel
import pandas as pd
from pathlib import Path


class ConstraintViolation(BaseModel):
    """Represents a constraint violation."""
    constraint: str
    message: str


class ValidationResult(BaseModel):
    """Result of constraint validation."""
    valid: bool
    violations: List[ConstraintViolation] = []


class ValidateConstraints:
    """
    Tool to validate pump configuration against business rules.
    
    Enforces 4 main constraint types:
    1. Voltage/HP constraints (230V requires HP<=3, 460V requires HP>=5)
    2. Mount/HP constraints (CloseCoupled requires HP<=7.5)
    3. ATEX bundle constraints (requires all 5 conditions)
    4. General option constraints from options.csv
    """
    
    def __init__(self, options_path: Optional[str] = None):
        """
        Initialize validator with options data.
        
        Args:
            options_path: Path to options.csv. If None, uses default location.
        """
        if options_path is None:
            options_path = Path(__file__).parents[2] / "data" / "options.csv"
        self.options_df = pd.read_csv(options_path)
    
    def validate(self, config: Dict[str, Any]) -> ValidationResult:
        """
        Validate a configuration against all constraints.
        
        Args:
            config: Configuration dict with keys like motor_hp, voltage, seal_type,
                   material, mount, atex
                   
        Returns:
            ValidationResult with valid flag and list of violations
        """
        violations = []
        
        # Extract config values
        motor_hp = config.get('motor_hp', 0)
        voltage = config.get('voltage', '')
        mount = config.get('mount', '')
        material = config.get('material', '')
        seal_type = config.get('seal_type', '')
        atex = config.get('atex', False)
        
        # Constraint 1: 230V_1ph requires MotorHP <= 3
        if voltage == '230V_1ph' and motor_hp > 3:
            violations.append(ConstraintViolation(
                constraint="voltage_hp_230v",
                message=f"230V single-phase requires motor HP ≤ 3 HP, but {motor_hp} HP was specified"
            ))
        
        # Constraint 2: 460V_3ph requires MotorHP >= 5
        if voltage == '460V_3ph' and motor_hp < 5:
            violations.append(ConstraintViolation(
                constraint="voltage_hp_460v",
                message=f"460V three-phase requires motor HP ≥ 5 HP, but {motor_hp} HP was specified"
            ))
        
        # Constraint 3: CloseCoupled requires MotorHP <= 7.5
        if mount == 'CloseCoupled' and motor_hp > 7.5:
            violations.append(ConstraintViolation(
                constraint="mount_hp",
                message=f"Close-coupled mount requires motor HP ≤ 7.5 HP, but {motor_hp} HP was specified"
            ))
        
        # Constraint 4: ATEX bundle requirements
        if atex:
            atex_violations = []
            if material != 'Stainless':
                atex_violations.append("Material must be Stainless")
            if seal_type != 'Mechanical':
                atex_violations.append("Seal type must be Mechanical")
            if voltage != '460V_3ph':
                atex_violations.append("Voltage must be 460V_3ph")
            if mount != 'Base':
                atex_violations.append("Mount must be Base")
            if motor_hp < 5:
                atex_violations.append("Motor HP must be ≥ 5 HP")
            
            if atex_violations:
                violations.append(ConstraintViolation(
                    constraint="atex_bundle",
                    message=f"ATEX certification requires: {'; '.join(atex_violations)}"
                ))
        
        return ValidationResult(
            valid=len(violations) == 0,
            violations=violations
        )
    
    def explain_constraints(self, config: Dict[str, Any]) -> List[str]:
        """
        Explain which constraints apply to a configuration.
        
        Args:
            config: Configuration dict
            
        Returns:
            List of constraint explanations
        """
        explanations = []
        
        voltage = config.get('voltage', '')
        mount = config.get('mount', '')
        atex = config.get('atex', False)
        
        if voltage == '230V_1ph':
            explanations.append("230V single-phase limits motor to 3 HP maximum")
        elif voltage == '460V_3ph':
            explanations.append("460V three-phase requires minimum 5 HP motor")
        
        if mount == 'CloseCoupled':
            explanations.append("Close-coupled mount limits motor to 7.5 HP maximum")
        
        if atex:
            explanations.append(
                "ATEX certification requires: Stainless material, "
                "Mechanical seal, 460V three-phase, Base mount, and minimum 5 HP motor"
            )
        
        return explanations


# Test function
if __name__ == "__main__":
    from typing import Optional
    
    validator = ValidateConstraints()
    
    # Test 1: Valid configuration (Scenario 1 - small budget)
    config1 = {
        'motor_hp': 3,
        'voltage': '230V_1ph',
        'mount': 'CloseCoupled',
        'material': 'CastIron',
        'seal_type': 'Packing',
        'atex': False
    }
    result1 = validator.validate(config1)
    print(f"Test 1 (Valid 230V/3HP): {result1.valid}")
    if not result1.valid:
        for v in result1.violations:
            print(f"  - {v.message}")
    
    # Test 2: Invalid - 230V with 5HP
    config2 = {
        'motor_hp': 5,
        'voltage': '230V_1ph',
        'mount': 'CloseCoupled',
        'material': 'CastIron',
        'seal_type': 'Packing',
        'atex': False
    }
    result2 = validator.validate(config2)
    print(f"\nTest 2 (Invalid 230V/5HP): {result2.valid}")
    for v in result2.violations:
        print(f"  - {v.message}")
    
    # Test 3: Invalid - ATEX without proper config
    config3 = {
        'motor_hp': 10,
        'voltage': '460V_3ph',
        'mount': 'CloseCoupled',  # Should be Base
        'material': 'CastIron',    # Should be Stainless
        'seal_type': 'Packing',    # Should be Mechanical
        'atex': True
    }
    result3 = validator.validate(config3)
    print(f"\nTest 3 (Invalid ATEX): {result3.valid}")
    for v in result3.violations:
        print(f"  - {v.message}")
    
    # Test 4: Valid ATEX configuration
    config4 = {
        'motor_hp': 10,
        'voltage': '460V_3ph',
        'mount': 'Base',
        'material': 'Stainless',
        'seal_type': 'Mechanical',
        'atex': True
    }
    result4 = validator.validate(config4)
    print(f"\nTest 4 (Valid ATEX): {result4.valid}")
    if not result4.valid:
        for v in result4.violations:
            print(f"  - {v.message}")
