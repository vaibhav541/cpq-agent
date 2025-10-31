"""
Computer selection logic for Desktop Computers product.

Selects computer configurations based on usage type and performance level,
then expands with appropriate components (motherboard, PSU, cooling, etc.).
"""
from typing import Dict, Any
from pathlib import Path
import sys

# Add parent directories to path for imports
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))


class ComputersSelector:
    """
    Selector for desktop computer configurations.
    
    Looks up base configuration from catalog, then adds supporting
    components (motherboard, PSU, case, cooling, peripherals, OS).
    """
    
    def __init__(self, data_loader=None):
        """
        Initialize computer selector.
        
        Args:
            data_loader: DataLoader instance with computer data files loaded
        """
        self.data_loader = data_loader
    
    def select_configuration(self, requirements: Dict[str, Any], return_candidates: bool = False) -> Dict[str, Any]:
        """
        Select computer configuration based on requirements.
        
        Args:
            requirements: Dictionary with customer requirements:
                - usage_type: Primary use case
                - performance_level: Performance tier
                - budget: Maximum budget
                - form_factor: Case size (optional)
                - storage_size: Minimum storage GB (optional)
                - rgb_lighting: Include RGB (optional)
            return_candidates: If True, return multiple ranked candidates instead of single config
        
        Returns:
            Complete configuration dictionary with all components.
            May include 'alternative' and 'conflict_info' if trade-offs detected.
            If return_candidates=True, returns {'candidates': [...]} instead.
        """
        # If returning multiple candidates, get all viable options
        if return_candidates:
            return self._generate_candidates(requirements)
        # Extract requirements
        usage_type = requirements.get('usage_type')
        performance_level = requirements.get('performance_level')
        budget = requirements.get('budget')
        form_factor = requirements.get('form_factor', 'tower')
        storage_size = requirements.get('storage_size', 500)
        rgb_lighting = requirements.get('rgb_lighting', 'no')
        
        # Step 1: Look up base configuration from catalog
        base_config = self._lookup_catalog(usage_type, performance_level)
        
        # Extract base components
        cpu = base_config['cpu']
        gpu = base_config['gpu']
        ram_gb = base_config['ram_gb']
        storage_type = base_config['storage_type']
        storage_gb = base_config['storage_gb']
        
        # Ensure storage meets minimum requirement
        if storage_size > storage_gb:
            storage_gb = storage_size
            # Round up to next available size
            if storage_gb <= 500:
                storage_gb = 500
            elif storage_gb <= 1000:
                storage_gb = 1000
            elif storage_gb <= 2000:
                storage_gb = 2000
            else:
                storage_gb = 4000
        
        # Step 2: Determine socket type from CPU (for motherboard)
        socket_type = self._get_cpu_socket(cpu)
        
        # Step 3: Select PSU based on total TDP
        psu_wattage = self._select_psu(cpu, gpu, performance_level)
        
        # Step 4: Select cooling based on performance level
        cooling = self._select_cooling(performance_level)
        
        # Step 5: Select peripherals based on usage and RGB preference
        peripherals = 'gaming' if rgb_lighting == 'yes' or usage_type == 'gaming' else 'basic'
        
        # Build complete configuration
        configuration = {
            'usage_type': usage_type,
            'performance_level': performance_level,
            'cpu': cpu,
            'gpu': gpu,
            'ram_gb': ram_gb,
            'storage_type': storage_type,
            'storage_gb': storage_gb,
            'socket_type': socket_type,
            'psu_wattage': psu_wattage,
            'form_factor': form_factor,
            'cooling': cooling,
            'peripherals': peripherals,
            'os': 'windows',
            'rgb_lighting': rgb_lighting
        }
        
        # Check for conflicts
        conflict_info = self._detect_performance_mismatch(
            usage_type, performance_level, budget, base_config
        )
        
        result = {'configuration': configuration}
        
        # Add alternative if conflict detected
        if conflict_info:
            # Generate alternative with better performance tier
            alternative_perf = conflict_info['recommended_level']
            try:
                alt_base = self._lookup_catalog(usage_type, alternative_perf)
                
                alternative = {
                    'usage_type': usage_type,
                    'performance_level': alternative_perf,
                    'cpu': alt_base['cpu'],
                    'gpu': alt_base['gpu'],
                    'ram_gb': alt_base['ram_gb'],
                    'storage_type': storage_type,
                    'storage_gb': storage_gb,
                    'socket_type': self._get_cpu_socket(alt_base['cpu']),
                    'psu_wattage': self._select_psu(alt_base['cpu'], alt_base['gpu'], alternative_perf),
                    'form_factor': form_factor,
                    'cooling': self._select_cooling(alternative_perf),
                    'peripherals': peripherals,
                    'os': 'windows',
                    'rgb_lighting': rgb_lighting
                }
                
                result['alternative'] = alternative
                result['conflict_info'] = conflict_info
            except ValueError:
                # Alternative not available, just report conflict
                result['conflict_info'] = conflict_info
        
        return result
    
    def _detect_performance_mismatch(
        self, 
        usage_type: str, 
        performance_level: str,
        budget: float,
        base_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Detect if usage type and performance level are mismatched.
        
        Args:
            usage_type: Primary use case
            performance_level: Performance tier
            budget: User's budget
            base_config: Base configuration from catalog
            
        Returns:
            Conflict info dict if mismatch detected, None otherwise
        """
        # Gaming with entry-level is a common mismatch
        if usage_type == 'gaming' and performance_level == 'entry':
            estimated_current_price = base_config.get('base_price', 750)
            recommended_price = 1200  # Mid-tier gaming estimate
            
            return {
                'type': 'performance_mismatch',
                'description': 'Gaming usage requires higher performance tier for good experience',
                'primary_desc': f"{performance_level}-level for {usage_type}",
                'alternative_desc': "mid-level for gaming",
                'recommended_level': 'mid',
                'primary_benefit': 'Meets strict budget constraint',
                'alternative_benefit': 'Much better gaming performance (3x FPS improvement)',
                'cost_delta': recommended_price - estimated_current_price,
                'performance_impact': 'Entry-level gaming provides 30-45 FPS in modern games at low settings; mid-tier provides 90-120 FPS at high settings',
                'budget_note': f'Current config ~${estimated_current_price:.0f}, recommended ~${recommended_price:.0f}'
            }
        
        # Office work with high/extreme is overkill
        if usage_type == 'office' and performance_level in ['high', 'extreme']:
            return {
                'type': 'performance_overkill',
                'description': 'Office work does not require high-end components',
                'primary_desc': f"{performance_level}-level for {usage_type}",
                'alternative_desc': "entry or mid-level for office",
                'recommended_level': 'mid',
                'primary_benefit': 'Future-proof and handles any task',
                'alternative_benefit': 'Significant cost savings with adequate performance',
                'cost_delta': -800,  # Savings
                'performance_impact': 'Office tasks (email, documents, web) run equally well on entry/mid-tier systems',
                'budget_note': 'Consider saving $800+ by choosing appropriate performance tier'
            }
        
        return None
    
    def _lookup_catalog(self, usage_type: str, performance_level: str) -> Dict[str, Any]:
        """
        Look up computer configuration from catalog.
        
        Args:
            usage_type: Primary use case
            performance_level: Performance tier
            
        Returns:
            Dictionary with base configuration
            
        Raises:
            ValueError: If no matching configuration found
        """
        if self.data_loader and hasattr(self.data_loader, 'catalog'):
            catalog = self.data_loader.catalog
        else:
            # Read directly from file
            import pandas as pd
            # project_root is at src/products/computers/logic, need to go up 4 levels
            catalog_file = Path(__file__).parent.parent.parent.parent.parent / 'data' / 'computers' / 'catalog.csv'
            catalog = pd.read_csv(catalog_file)
        
        # Find exact match
        matches = catalog[
            (catalog['usage_type'] == usage_type) &
            (catalog['performance_level'] == performance_level)
        ]
        
        if matches.empty:
            raise ValueError(
                f"No computer configuration found for {usage_type} + {performance_level}. "
                "Please choose a different combination."
            )
        
        # Take first match
        row = matches.iloc[0]
        
        return {
            'cpu': row['cpu'],
            'gpu': row['gpu'],
            'ram_gb': int(row['ram_gb']),
            'storage_type': row['storage_type'],
            'storage_gb': int(row['storage_gb']),
            'base_price': float(row['base_price'])
        }
    
    def _get_cpu_socket(self, cpu: str) -> str:
        """
        Determine socket type from CPU name.
        
        Args:
            cpu: CPU name
            
        Returns:
            Socket type string
        """
        if 'Threadripper' in cpu:
            return 'sTR5'
        elif 'Intel' in cpu or 'i3' in cpu or 'i5' in cpu or 'i7' in cpu or 'i9' in cpu:
            return 'LGA1700'
        else:
            # AMD Ryzen
            return 'AM5'
    
    def _select_psu(self, cpu: str, gpu: str, performance_level: str) -> str:
        """
        Select appropriate PSU wattage based on components.
        
        Args:
            cpu: CPU name
            gpu: GPU name
            performance_level: Performance tier
            
        Returns:
            PSU wattage string (e.g., "650W")
        """
        # Estimate TDP
        # Entry: ~200W, Mid: ~350W, High: ~500W, Extreme: ~700W+
        
        if performance_level == 'entry':
            return '450W'
        elif performance_level == 'mid':
            if 'RTX' in gpu:
                return '650W'
            return '550W'
        elif performance_level == 'high':
            if '4080' in gpu or '4090' in gpu:
                return '850W'
            return '750W'
        else:  # extreme
            return '1000W'
    
    def _select_cooling(self, performance_level: str) -> str:
        """
        Select cooling solution based on performance level.
        
        Args:
            performance_level: Performance tier
            
        Returns:
            Cooling type string
        """
        if performance_level in ['entry', 'mid']:
            return 'air'
        elif performance_level == 'high':
            return 'aio'
        else:  # extreme
            return 'premium_aio'
    
    def _generate_candidates(self, requirements: Dict[str, Any]) -> Dict[str, Any]:
        """
        Generate multiple candidate configurations for AI re-ranking.
        
        Args:
            requirements: Customer requirements
            
        Returns:
            Dictionary with list of candidates and their match scores
        """
        candidates = []
        usage_type = requirements.get('usage_type')
        performance_level = requirements.get('performance_level')
        budget = requirements.get('budget')
        
        # Candidate 1: Primary configuration (with user's current requirements)
        try:
            result = self.select_configuration(requirements, return_candidates=False)
            if result and isinstance(result, dict) and result.get('configuration'):
                config = result['configuration']
                alternative = result.get('alternative')
                
                # Get actual base price from catalog
                try:
                    base_config = self._lookup_catalog(usage_type, performance_level)
                    primary_cost = int(base_config.get('base_price', 1000) * 1.1)  # Add 10% for components
                except:
                    primary_cost = 1000
                
                candidates.append({
                    'config': config,
                    'match_score': 0.95,
                    'trade_offs': ['Meets specified requirements', 'Primary recommendation'],
                    'estimated_cost': primary_cost,
                    'reasoning': f"Configured for {usage_type} at {performance_level} performance tier"
                })
                
                # If there's an alternative from conflict detection, add it as candidate 2
                if alternative:
                    alt_perf = alternative.get('performance_level')
                    try:
                        alt_base = self._lookup_catalog(usage_type, alt_perf)
                        alt_cost = int(alt_base.get('base_price', 1500) * 1.1)
                    except:
                        alt_cost = 1500
                    
                    candidates.append({
                        'config': alternative,
                        'match_score': 0.88,
                        'trade_offs': ['Better performance tier', 'Higher cost'],
                        'estimated_cost': alt_cost,
                        'reasoning': f"Upgraded to {alt_perf} tier for better {usage_type} experience"
                    })
        except Exception as e:
            # Skip failed candidate generation
            pass
        
        # Candidate 2/3: Alternative performance tier
        if performance_level == 'entry' and usage_type in ['gaming', 'content']:
            # Suggest mid-tier upgrade
            alt_reqs = requirements.copy()
            alt_reqs['performance_level'] = 'mid'
            try:
                result = self.select_configuration(alt_reqs, return_candidates=False)
                if result and isinstance(result, dict) and result.get('configuration'):
                    config = result['configuration']
                    # Get actual cost
                    try:
                        mid_base = self._lookup_catalog(usage_type, 'mid')
                        mid_cost = int(mid_base.get('base_price', 1350) * 1.1)
                    except:
                        mid_cost = 1350
                    
                    candidates.append({
                        'config': config,
                        'match_score': 0.85,
                        'trade_offs': ['Better performance', f'Increased cost (~${mid_cost - primary_cost})'],
                        'estimated_cost': mid_cost,
                        'reasoning': f"Mid-tier upgrade for better {usage_type} performance"
                    })
            except Exception as e:
                pass
        
        elif performance_level == 'high' and usage_type == 'office':
            # Suggest mid-tier downgrade (cost savings)
            alt_reqs = requirements.copy()
            alt_reqs['performance_level'] = 'mid'
            try:
                result = self.select_configuration(alt_reqs, return_candidates=False)
                if result and isinstance(result, dict) and result.get('configuration'):
                    config = result['configuration']
                    # Get actual cost
                    try:
                        mid_base = self._lookup_catalog(usage_type, 'mid')
                        mid_cost = int(mid_base.get('base_price', 800) * 1.1)
                    except:
                        mid_cost = 800
                    
                    candidates.append({
                        'config': config,
                        'match_score': 0.92,
                        'trade_offs': ['Appropriate for office', f'Significant savings (~${primary_cost - mid_cost})'],
                        'estimated_cost': mid_cost,
                        'reasoning': f"Right-sized for office work with cost savings"
                    })
            except Exception as e:
                pass
        
        # Candidate 3/4: Budget option (if high/extreme selected)
        if performance_level in ['high', 'extreme'] and budget and budget < 2000:
            alt_reqs = requirements.copy()
            alt_reqs['performance_level'] = 'mid'
            try:
                result = self.select_configuration(alt_reqs, return_candidates=False)
                if result and isinstance(result, dict) and result.get('configuration'):
                    config = result['configuration']
                    if not any(c.get('config', {}).get('performance_level') == 'mid' for c in candidates):
                        # Get actual cost
                        try:
                            mid_base = self._lookup_catalog(usage_type, 'mid')
                            mid_cost = int(mid_base.get('base_price', 1200) * 1.1)
                        except:
                            mid_cost = 1200
                        
                        candidates.append({
                            'config': config,
                            'match_score': 0.80,
                            'trade_offs': ['Budget-friendly', 'Good balance', 'Adequate performance'],
                            'estimated_cost': mid_cost,
                            'reasoning': f"Balanced mid-tier option within budget constraints"
                        })
            except Exception as e:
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
        parts = []
        
        # Base selection
        parts.append(
            f"Selected for {configuration['usage_type']} workload at "
            f"{configuration['performance_level']}-tier performance"
        )
        
        # CPU/GPU combination
        parts.append(
            f"paired {configuration['cpu']} with {configuration['gpu']} "
            f"for optimal price-to-performance ratio"
        )
        
        # Memory
        parts.append(f"{configuration['ram_gb']}GB RAM for smooth multitasking")
        
        # Storage
        parts.append(
            f"{configuration['storage_gb']}GB {configuration['storage_type']} "
            f"storage for fast load times"
        )
        
        # Form factor
        if configuration['form_factor'] != 'tower':
            parts.append(
                f"{configuration['form_factor']} form factor for compact footprint"
            )
        
        # Cooling
        cooling_desc = {
            'air': 'air cooling for quiet operation',
            'aio': '240mm AIO liquid cooling for thermal headroom',
            'premium_aio': '360mm AIO liquid cooling for maximum performance'
        }
        parts.append(cooling_desc.get(configuration['cooling'], 'appropriate cooling'))
        
        return "; ".join(parts).capitalize() + "."
