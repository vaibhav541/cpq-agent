"""
Selection logic helpers for CPQ Agent.
Contains business rules for selecting pump configuration options.
"""
from typing import Dict, Any, Optional


def select_material(fluid: str, environment: str, material_pref: Optional[str] = None) -> str:
    """
    Select material based on fluid type and environment.
    
    Rules:
    - User preference takes priority if provided
    - ATEX environment requires Stainless
    - Corrosive/caustic fluids require Stainless
    - Default to CastIron for budget applications
    
    Args:
        fluid: Type of fluid being pumped
        environment: Operating environment (ATEX or non-ATEX)
        material_pref: Optional user preference
        
    Returns:
        Material choice: 'CastIron' or 'Stainless'
    """
    if material_pref:
        return material_pref
    
    env_lower = environment.lower()
    # Check for ATEX but exclude "non-atex"
    if 'non-atex' not in env_lower and 'non atex' not in env_lower and 'atex' in env_lower:
        return 'Stainless'
    
    # Check for corrosive fluids
    corrosive_keywords = ['acid', 'caustic', 'corrosive', 'chemical', 'hydrocarbon']
    fluid_lower = fluid.lower()
    if any(keyword in fluid_lower for keyword in corrosive_keywords):
        return 'Stainless'
    
    # Default to CastIron for cost savings
    return 'CastIron'


def select_seal_type(maintenance_bias: Optional[str] = None) -> str:
    """
    Select seal type based on maintenance preference.
    
    Rules:
    - 'budget' or 'low cost' → Packing (cheaper, more maintenance)
    - 'low maintenance' or 'reliability' → Mechanical (more expensive, less maintenance)
    - Default to Packing
    
    Args:
        maintenance_bias: User's preference (budget vs low maintenance)
        
    Returns:
        Seal type: 'Mechanical' or 'Packing'
    """
    if not maintenance_bias:
        result = 'Packing'
        print(f"[DEBUG] select_seal_type: No bias provided → {result}")
        return result
    
    bias_lower = maintenance_bias.lower()
    
    # Check for low maintenance keywords (handle both 'low maintenance' and 'low_maintenance')
    if any(keyword in bias_lower for keyword in ['low maintenance', 'low_maintenance', 'reliable', 'reliability', 'mechanical']):
        result = 'Mechanical'
        print(f"[DEBUG] select_seal_type: bias='{maintenance_bias}' → {result} (low maintenance detected)")
        return result
    
    if any(keyword in bias_lower for keyword in ['budget', 'low cost', 'low_cost', 'cheap', 'economical']):
        result = 'Packing'
        print(f"[DEBUG] select_seal_type: bias='{maintenance_bias}' → {result} (budget detected)")
        return result
    
    # Default to Packing
    result = 'Packing'
    print(f"[DEBUG] select_seal_type: bias='{maintenance_bias}' → {result} (default)")
    return result


def select_mount(motor_hp: float) -> str:
    """
    Select mount type based on motor HP.
    
    Rules:
    - HP ≤ 7.5 → CloseCoupled (more compact, lower cost)
    - HP > 7.5 → Base (required for larger motors)
    
    Args:
        motor_hp: Motor horsepower
        
    Returns:
        Mount type: 'CloseCoupled' or 'Base'
    """
    if motor_hp <= 7.5:
        return 'CloseCoupled'
    return 'Base'


def select_voltage(motor_hp: float, power_available: str) -> str:
    """
    Select voltage based on available power and motor HP.
    
    Rules:
    - If user specifies 230V_1ph and HP ≤ 3, use it
    - If user specifies 460V_3ph and HP ≥ 5, use it
    - Otherwise, select based on HP:
      - HP ≤ 3 → can use 230V_1ph
      - HP ≥ 5 → must use 460V_3ph
    
    Args:
        motor_hp: Motor horsepower
        power_available: User's available power
        
    Returns:
        Voltage: '230V_1ph' or '460V_3ph'
    """
    # Validate user's power choice
    if '230v' in power_available.lower() or '230' in power_available:
        if motor_hp <= 3:
            return '230V_1ph'
        # Cannot use 230V with >3HP, must use 460V
        return '460V_3ph'
    
    if '460v' in power_available.lower() or '460' in power_available:
        if motor_hp >= 5:
            return '460V_3ph'
        # Cannot use 460V with <5HP, must use 230V
        return '230V_1ph'
    
    # Auto-select based on HP
    if motor_hp <= 3:
        return '230V_1ph'
    return '460V_3ph'


def determine_atex(environment: str) -> bool:
    """
    Determine if ATEX certification is required.
    
    Args:
        environment: Operating environment description
        
    Returns:
        True if ATEX required, False otherwise
    """
    env_lower = environment.lower()
    # Check for ATEX but exclude "non-atex"
    if 'non-atex' in env_lower or 'non atex' in env_lower:
        return False
    return 'atex' in env_lower or 'explosive' in env_lower or 'hazardous' in env_lower


def detect_maintenance_conflict(maintenance_bias: Optional[str] = None) -> bool:
    """
    Detect if maintenance bias contains conflicting preferences.
    
    Args:
        maintenance_bias: User's preference string
        
    Returns:
        True if conflicting preferences detected
    """
    if not maintenance_bias:
        return False
    
    bias_lower = maintenance_bias.lower()
    
    has_budget = any(keyword in bias_lower for keyword in ['budget', 'low cost', 'cheap', 'economical'])
    has_reliability = any(keyword in bias_lower for keyword in ['low maintenance', 'reliable', 'reliability'])
    
    # Conflict if both mentioned
    return has_budget and has_reliability


def should_show_seal_alternatives(maintenance_bias: Optional[str] = None) -> bool:
    """
    Determine if seal type alternatives should be shown to the customer.
    
    Only show alternatives when:
    1. Customer didn't specify any preference (ambiguous)
    2. Customer has conflicting preferences (budget AND low maintenance)
    
    Don't show when customer has a clear, unambiguous preference.
    
    Args:
        maintenance_bias: User's preference (budget vs low maintenance)
        
    Returns:
        True if alternatives should be shown, False otherwise
    """
    # No preference specified = show options
    if not maintenance_bias:
        return True
    
    # Conflicting preferences = show options
    if detect_maintenance_conflict(maintenance_bias):
        return True
    
    # Clear preference = don't show alternatives
    return False


def select_seal_type_with_alternative(maintenance_bias: Optional[str] = None) -> Dict[str, Any]:
    """
    Select seal type with alternative option and trade-off information.
    
    Args:
        maintenance_bias: User's preference (budget vs low maintenance)
        
    Returns:
        Dictionary with selected, alternative, and trade-off info
    """
    # Get primary selection
    primary = select_seal_type(maintenance_bias)
    
    # Determine alternative
    alternative = 'Mechanical' if primary == 'Packing' else 'Packing'
    
    # Check for conflict
    has_conflict = detect_maintenance_conflict(maintenance_bias)
    
    # Check if we should show alternatives
    show_alternatives = should_show_seal_alternatives(maintenance_bias)
    
    # Build trade-off information
    trade_off = {
        'primary': primary,
        'alternative': alternative,
        'conflict_detected': has_conflict,
        'show_alternatives': show_alternatives,
        'cost_delta': 300,  # Mechanical seal costs $300 more
        'primary_benefit': 'Lower upfront cost' if primary == 'Packing' else 'Lower maintenance frequency',
        'alternative_benefit': 'Lower maintenance frequency' if alternative == 'Mechanical' else 'Lower upfront cost',
        'maintenance_impact': 'Packing needs replacement every 6 months; Mechanical lasts 3+ years'
    }
    
    return trade_off


def detect_voltage_conflict(motor_hp: float, power_available: str) -> bool:
    """
    Detect if motor HP is incompatible with available voltage.
    
    Args:
        motor_hp: Motor horsepower
        power_available: User's available power
        
    Returns:
        True if conflict detected (HP incompatible with voltage)
    """
    power_lower = power_available.lower()
    
    # 230V can only handle up to 3HP
    if '230v' in power_lower or '230' in power_lower:
        if motor_hp > 3:
            return True
    
    # 460V requires at least 5HP (not economical for smaller motors)
    if '460v' in power_lower or '460' in power_lower:
        if motor_hp < 5:
            return True
    
    return False


def select_voltage_with_alternative(motor_hp: float, power_available: str) -> Dict[str, Any]:
    """
    Select voltage with alternative option and trade-off information.
    
    Args:
        motor_hp: Motor horsepower
        power_available: User's available power
        
    Returns:
        Dictionary with selected voltage, alternative, and trade-off info
    """
    # Get primary selection
    primary = select_voltage(motor_hp, power_available)
    
    # Determine alternative based on conflict
    has_conflict = detect_voltage_conflict(motor_hp, power_available)
    
    # Determine alternative voltage and required motor HP change
    if has_conflict:
        if primary == '460V_3ph':
            # User has 230V but needs 460V - offer downgrade to 3HP @ 230V
            alternative_voltage = '230V_1ph'
            alternative_motor_hp = 3.0
            alternative_desc = f"{alternative_voltage} with 3HP motor"
            primary_desc = f"{primary} with {motor_hp}HP motor"
            
            trade_off = {
                'primary': primary,
                'alternative': alternative_voltage,
                'conflict_detected': True,
                'primary_motor_hp': motor_hp,
                'alternative_motor_hp': alternative_motor_hp,
                'cost_delta': 600,  # Electrical upgrade + motor difference
                'primary_benefit': 'Meets full performance requirements',
                'alternative_benefit': 'Uses existing electrical infrastructure',
                'performance_impact': f'Reducing from {motor_hp}HP to 3HP may limit flow/head capacity by ~15%',
                'installation_note': f'{primary_desc} requires electrical upgrade to 460V 3-phase power',
                'primary_desc': primary_desc,
                'alternative_desc': alternative_desc
            }
        else:
            # User has 460V but only needs 230V - no real conflict, just inform
            alternative_voltage = '460V_3ph'
            alternative_motor_hp = 5.0
            
            trade_off = {
                'primary': primary,
                'alternative': alternative_voltage,
                'conflict_detected': False,  # Not a real conflict, both work
                'primary_motor_hp': motor_hp,
                'alternative_motor_hp': alternative_motor_hp,
                'cost_delta': 400,
                'primary_benefit': 'Lower cost for smaller motor',
                'alternative_benefit': 'Better for future expansion',
                'performance_impact': 'No performance impact',
                'installation_note': f'Both {primary} and {alternative_voltage} are compatible',
                'primary_desc': f"{primary} with {motor_hp}HP motor",
                'alternative_desc': f"{alternative_voltage} with {alternative_motor_hp}HP motor"
            }
    else:
        # No conflict - voltage matches motor HP requirements
        alternative_voltage = '460V_3ph' if primary == '230V_1ph' else '230V_1ph'
        
        trade_off = {
            'primary': primary,
            'alternative': alternative_voltage,
            'conflict_detected': False,
            'primary_motor_hp': motor_hp,
            'alternative_motor_hp': 3.0 if alternative_voltage == '230V_1ph' else 5.0,
            'cost_delta': 0,
            'primary_benefit': 'Optimal voltage for motor size',
            'alternative_benefit': 'N/A - would require motor change',
            'performance_impact': 'No conflict - current selection is optimal',
            'installation_note': f'{primary} is compatible with {motor_hp}HP motor',
            'primary_desc': f"{primary} with {motor_hp}HP motor",
            'alternative_desc': f"{alternative_voltage} with different motor"
        }
    
    return trade_off


def build_rationale(requirements: Dict[str, Any], configuration: Dict[str, Any]) -> str:
    """
    Build a rationale explanation for the selected configuration.
    
    Args:
        requirements: User requirements
        configuration: Selected configuration
        
    Returns:
        Human-readable rationale string
    """
    parts = []
    
    # Flow and head selection
    parts.append(
        f"Chosen for {requirements['gpm']} GPM @ {requirements['head_ft']} ft"
    )
    
    # Mount selection
    mount = configuration.get('mount', 'CloseCoupled')
    if mount == 'CloseCoupled':
        parts.append(
            f"close-coupled mounting acceptable at {configuration.get('motor_hp', 'N/A')} HP"
        )
    else:
        parts.append(
            f"base mounting required for {configuration.get('motor_hp', 'N/A')} HP motor"
        )
    
    # Seal selection
    seal_type = configuration.get('seal_type', 'Packing')
    if seal_type == 'Mechanical':
        parts.append("mechanical seal for low maintenance")
    else:
        parts.append("packing seal for cost optimization")
    
    # Material selection
    material = configuration.get('material', 'CastIron')
    atex = configuration.get('atex', False)
    if material == 'Stainless':
        if atex:
            parts.append("stainless steel required for ATEX certification")
        else:
            parts.append("stainless steel for fluid compatibility")
    else:
        parts.append("cast iron for cost effectiveness")
    
    # Voltage/power
    voltage = configuration.get('voltage', '230V_1ph')
    if voltage == '230V_1ph':
        parts.append("single-phase power compatible with motor size")
    else:
        parts.append("three-phase power for higher horsepower motor")
    
    return "; ".join(parts).capitalize() + "."
