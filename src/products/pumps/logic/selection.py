"""
Pump selection logic for Industrial Pumps product.

Wraps the existing pump selection helpers into a selector class
that works with the generic product system.
"""
from typing import Dict, Any
from pathlib import Path
import sys

# Add parent directories to path for imports
# From src/products/pumps/logic/selection.py, need 5 parents to reach project root
project_root = Path(__file__).parent.parent.parent.parent.parent
sys.path.insert(0, str(project_root))

from src.agent import selection_logic as pump_helpers


class PumpsSelector:
    """
    Selector for industrial pump configurations.
    
    Uses flow/head lookup table to determine base configuration,
    then applies business rules to select options.
    """
    
    def __init__(self, data_loader=None):
        """
        Initialize pump selector.
        
        Args:
            data_loader: DataLoader instance with pump data files loaded
        """
        self.data_loader = data_loader
    
    def select_configuration(self, requirements: Dict[str, Any], return_candidates: bool = False) -> Dict[str, Any]:
        """
        Select pump configuration based on requirements.
        
        Args:
            requirements: Dictionary with customer requirements:
                - gpm: Flow rate (gallons per minute)
                - head_ft: Head pressure (feet)
                - fluid: Fluid type
                - power_available: Available power (230V_1ph or 460V_3ph)
                - environment: Environment (ATEX or non-ATEX)
                - material_pref: Optional material preference
                - maintenance_bias: Optional maintenance preference
            return_candidates: If True, return multiple ranked candidates instead of single config
        
        Returns:
            Complete configuration dictionary with all components selected.
            May include 'alternative' and 'conflict_info' if trade-offs detected.
            If return_candidates=True, returns {'candidates': [...]} instead.
        """
        # Extract requirements
        gpm = requirements.get('gpm')
        head_ft = requirements.get('head_ft')
        fluid = requirements.get('fluid', 'water')
        power_available = requirements.get('power_available', '460V_3ph')
        environment = requirements.get('environment', 'non-ATEX')
        material_pref = requirements.get('material_pref')
        maintenance_bias = requirements.get('maintenance_bias')
        max_hp = requirements.get('max_hp')  # User's HP constraint
        
        # If returning multiple candidates, get all viable options
        if return_candidates:
            return self._generate_candidates(requirements)
        
        # Step 1: Look up base configuration from flow/head map
        base_config = self._lookup_flow_head_map(gpm, head_ft, max_hp=max_hp)
        
        family = base_config['family']
        motor_hp = base_config['motor_hp']
        impeller = base_config['impeller']
        
        # Check if we had to exceed max_hp constraint
        max_hp_exceeded = max_hp is not None and motor_hp > max_hp
        
        # Step 2: Determine ATEX requirement
        atex = pump_helpers.determine_atex(environment)
        
        # Step 3: Select material
        material = pump_helpers.select_material(fluid, environment, material_pref)
        
        # Step 4: Select seal type (but ATEX overrides to Mechanical)
        if atex:
            seal_type = 'Mechanical'
        else:
            seal_type = pump_helpers.select_seal_type(maintenance_bias)
        
        # Step 5: Select mount (but ATEX overrides to Base)
        if atex:
            mount = 'Base'
        else:
            mount = pump_helpers.select_mount(motor_hp)
        
        # Step 6: Select voltage (but ATEX overrides to 460V_3ph)
        if atex:
            voltage = '460V_3ph'
        else:
            voltage = pump_helpers.select_voltage(motor_hp, power_available)
        
        # Build configuration
        configuration = {
            'family': family,
            'motor_hp': motor_hp,
            'voltage': voltage,
            'seal_type': seal_type,
            'material': material,
            'mount': mount,
            'impeller': impeller,
            'atex': atex
        }
        
        # Check for conflicts and generate alternatives if needed
        alternatives = []
        conflicts = []
        
        # Check if max_hp constraint was exceeded
        if max_hp_exceeded:
            conflicts.append({
                'type': 'hp_constraint_exceeded',
                'description': f"Required {motor_hp}HP motor exceeds {max_hp}HP constraint to meet {gpm} GPM @ {head_ft} ft requirements",
                'primary_benefit': f"Meets performance requirements ({gpm} GPM @ {head_ft} ft)",
                'alternative_benefit': f"Stays within {max_hp}HP constraint but with reduced performance",
                'cost_delta': 0,  # No cost difference, just performance trade-off
                'performance_impact': f"Requires {motor_hp}HP motor (exceeds {max_hp}HP constraint)"
            })
        
        # Check voltage conflict FIRST (unless ATEX overrides it) - higher priority
        if not atex:
            voltage_trade_off = pump_helpers.select_voltage_with_alternative(motor_hp, power_available)
            
            if voltage_trade_off['conflict_detected']:
                # Generate alternative configuration with different motor HP and voltage
                alt_config = configuration.copy()
                alt_config['voltage'] = voltage_trade_off['alternative']
                alt_config['motor_hp'] = voltage_trade_off['alternative_motor_hp']
                
                # Need to re-lookup pump family for the new motor HP
                # For now, keep same family but note the HP change
                
                alternatives.append({
                    'config': alt_config,
                    'type': 'voltage_hp'
                })
                
                conflicts.append({
                    'type': 'voltage_hp_conflict',
                    'description': f"Voltage/HP incompatibility: {voltage_trade_off['installation_note']}",
                    'primary_desc': voltage_trade_off['primary_desc'],
                    'alternative_desc': voltage_trade_off['alternative_desc'],
                    'primary_benefit': voltage_trade_off['primary_benefit'],
                    'alternative_benefit': voltage_trade_off['alternative_benefit'],
                    'cost_delta': voltage_trade_off['cost_delta'],
                    'performance_impact': voltage_trade_off['performance_impact']
                })
        
        # Check seal type conflict (unless ATEX overrides it) - only if no voltage conflict
        if not atex and not conflicts:
            maintenance_bias = requirements.get('maintenance_bias')
            seal_trade_off = pump_helpers.select_seal_type_with_alternative(maintenance_bias)
            
            # Only show alternatives if customer is ambiguous or has conflicting preferences
            if seal_trade_off.get('show_alternatives', False):
                # Generate alternative configuration with different seal type
                alt_config = configuration.copy()
                alt_config['seal_type'] = seal_trade_off['alternative']
                
                alternatives.append({
                    'config': alt_config,
                    'type': 'seal_type'
                })
                
                conflicts.append({
                    'type': 'seal_type_tradeoff',
                    'description': f"Trade-off between {seal_trade_off['primary']} and {seal_trade_off['alternative']} seal types",
                    'primary_benefit': seal_trade_off['primary_benefit'],
                    'alternative_benefit': seal_trade_off['alternative_benefit'],
                    'cost_delta': seal_trade_off['cost_delta'],
                    'maintenance_impact': seal_trade_off['maintenance_impact']
                })
        
        # Build result
        result = {'configuration': configuration}
        
        # Add alternatives and conflicts if any exist
        if alternatives:
            # Use the first alternative as the primary alternative
            result['alternative'] = alternatives[0]['config']
        
        if conflicts:
            # Use the first conflict as the primary conflict info
            result['conflict_info'] = conflicts[0]
            # Also store all conflicts if there are multiple
            if len(conflicts) > 1:
                result['all_conflicts'] = conflicts
        
        return result
    
    def _lookup_flow_head_map(self, gpm: float, head_ft: float, max_hp: float = None) -> Dict[str, Any]:
        """
        Look up pump family, motor HP, and impeller from flow/head map.
        
        Uses the data loader if available, otherwise reads directly from file.
        
        Args:
            gpm: Flow rate in gallons per minute
            head_ft: Head pressure in feet
            max_hp: Optional maximum HP constraint (from user decision)
            
        Returns:
            Dictionary with family, motor_hp, impeller
            
        Raises:
            ValueError: If no matching pump found
        """
        if self.data_loader and hasattr(self.data_loader, 'flow_head_map'):
            # Use data loader
            flow_head_map = self.data_loader.flow_head_map
        else:
            # Read directly from file
            import pandas as pd
            map_file = project_root / 'data' / 'pumps' / 'flow_head_map.csv'
            if not map_file.exists():
                # Try old location
                map_file = project_root / 'data' / 'flow_head_map.csv'
            flow_head_map = pd.read_csv(map_file)
        
        # Find matching rows
        matches = []
        for _, row in flow_head_map.iterrows():
            # Parse range strings (e.g., "20-50", "40-80")
            gpm_range = row['gpm_range'].split('-')
            head_range = row['head_range'].split('-')
            
            gpm_min, gpm_max = float(gpm_range[0]), float(gpm_range[1])
            head_min, head_max = float(head_range[0]), float(head_range[1])
            motor_hp = float(row['motor_hp'])
            
            # Check if gpm and head fall within ranges
            if gpm_min <= gpm <= gpm_max and head_min <= head_ft <= head_max:
                # Apply max_hp constraint if provided
                if max_hp is not None and motor_hp > max_hp:
                    continue  # Skip pumps that exceed HP constraint
                
                matches.append({
                    'family': row['family'],
                    'motor_hp': motor_hp,
                    'impeller': row['impeller_code'],
                    'gpm_range': (gpm_min, gpm_max),
                    'head_range': (head_min, head_max)
                })
        
        if not matches:
            if max_hp is not None:
                # No pump within max_hp constraint - try without constraint
                # This will be marked as a conflict later
                return self._lookup_flow_head_map(gpm, head_ft, max_hp=None)
            else:
                raise ValueError(
                    f"No pump configuration found for {gpm} GPM @ {head_ft} ft. "
                    "Requirements may be outside available pump specifications."
                )
        
        # If multiple matches, pick the one with lowest HP (most economical)
        best_match = min(matches, key=lambda x: x['motor_hp'])
        
        return {
            'family': best_match['family'],
            'motor_hp': best_match['motor_hp'],
            'impeller': best_match['impeller']
        }
    
    def _generate_candidates(self, requirements: Dict[str, Any]) -> Dict[str, Any]:
        """
        Generate multiple candidate configurations for AI re-ranking.
        
        Args:
            requirements: Customer requirements
            
        Returns:
            Dictionary with list of candidates and their match scores
        """
        candidates = []
        gpm = requirements.get('gpm')
        head_ft = requirements.get('head_ft')
        max_hp = requirements.get('max_hp')
        power_available = requirements.get('power_available', '460V_3ph')
        maintenance_bias = requirements.get('maintenance_bias')
        
        print(f"\n[DEBUG] _generate_candidates called with maintenance_bias='{maintenance_bias}'")
        
        # Candidate 1: Primary configuration (with user's current requirements)
        try:
            print(f"[DEBUG] Generating primary candidate with maintenance_bias='{maintenance_bias}'")
            result = self.select_configuration(requirements, return_candidates=False)
            if result and isinstance(result, dict) and result.get('configuration'):
                config = result['configuration']
                # Get alternative if present (from conflict detection)
                alternative = result.get('alternative')
                
                print(f"[DEBUG] Primary candidate seal_type: {config.get('seal_type')}")
                
                candidates.append({
                    'config': config,
                    'match_score': 0.95,
                    'trade_offs': ['Meets specified requirements', 'Primary recommendation'],
                    'estimated_cost': 1732,
                    'reasoning': f"Uses {config.get('motor_hp', 'N/A')}HP motor for {gpm} GPM @ {head_ft}ft"
                })
                
                # If there's an alternative from conflict detection, add it as candidate 2
                if alternative:
                    candidates.append({
                        'config': alternative,
                        'match_score': 0.88,
                        'trade_offs': ['Alternative approach', 'Different trade-off balance'],
                        'estimated_cost': 1432,
                        'reasoning': f"Alternative configuration with different characteristics"
                    })
        except Exception as e:
            # Skip failed candidate generation
            pass
        
        # Candidate 2/3: Alternative seal type (maintenance trade-off)
        if maintenance_bias:
            alt_reqs = requirements.copy()
            alt_reqs['maintenance_bias'] = 'low_maintenance' if maintenance_bias == 'budget' else 'budget'
            try:
                result = self.select_configuration(alt_reqs, return_candidates=False)
                if result and isinstance(result, dict) and result.get('configuration'):
                    config = result['configuration']
                    seal_diff = 'Mechanical' if config.get('seal_type') == 'Mechanical' else 'Packing'
                    candidates.append({
                        'config': config,
                        'match_score': 0.82,
                        'trade_offs': [f'{seal_diff} seal type', 'Different maintenance profile'],
                        'estimated_cost': 1612,
                        'reasoning': f"Alternative seal choice for different maintenance needs"
                    })
            except Exception as e:
                # Skip failed candidate generation
                pass
        
        # Candidate 3/4: Budget option (if we have 460V, show 230V alternative)
        if power_available == '460V_3ph' and not max_hp:
            alt_reqs = requirements.copy()
            alt_reqs['power_available'] = '230V_1ph'
            alt_reqs['max_hp'] = 3  # Enforce 230V limitation
            try:
                result = self.select_configuration(alt_reqs, return_candidates=False)
                if result and isinstance(result, dict) and result.get('configuration'):
                    config = result['configuration']
                    candidates.append({
                        'config': config,
                        'match_score': 0.75,
                        'trade_offs': ['Lower power requirements', 'May have reduced performance', 'Saves on electrical upgrade'],
                        'estimated_cost': 1412,
                        'reasoning': f"Budget option using existing 230V power (up to 3HP)"
                    })
            except Exception as e:
                # Skip failed candidate generation
                pass
        
        # Always return valid structure, even if no candidates
        return {'candidates': candidates if candidates else []}
    
    def build_rationale(
        self, 
        requirements: Dict[str, Any], 
        configuration: Dict[str, Any]
    ) -> str:
        """
        Build rationale explanation for the configuration.
        
        Args:
            requirements: Customer requirements
            configuration: Selected configuration
            
        Returns:
            Human-readable rationale string
        """
        return pump_helpers.build_rationale(requirements, configuration)
