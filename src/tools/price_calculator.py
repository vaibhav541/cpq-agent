"""
PriceCalculator tool for computing list and net prices.

Refactored to support multiple product types through product catalog.
"""
from typing import Dict, List, Any, Optional
from pathlib import Path
import json
from src.models.schemas import BOMItem, PricingState
from src.agent.product_catalog import ProductCatalog


class PriceCalculator:
    """
    Generic tool to calculate pricing from Bill of Materials.
    
    Works with product-specific pricing rules loaded from the product catalog.
    
    Computes:
    - List price (sum of all BOM component prices)
    - Net price (list price with discount applied)
    """
    
    def __init__(self, product_type: str = 'pumps', rules_path: Optional[str] = None):
        """
        Initialize PriceCalculator with pricing rules for a specific product.
        
        Args:
            product_type: Product type identifier (e.g., 'pumps', 'computers')
            rules_path: Optional override path to pricing_rules.json
        """
        self.product_type = product_type
        
        if rules_path is None:
            # Load from product catalog
            catalog = ProductCatalog()
            product_config = catalog.get_product(product_type)
            rules_path = product_config.get_data_file_path('pricing')
        
        with open(rules_path, 'r') as f:
            self.rules = json.load(f)
        
        self.default_discount_pct = self.rules.get('default_discount_pct', 20)
    
    def calculate(self, bom: List[BOMItem], discount_pct: Optional[float] = None) -> PricingState:
        """
        Calculate pricing from BOM.
        
        Args:
            bom: List of BOM items
            discount_pct: Optional discount percentage (0-100). If None, uses default.
            
        Returns:
            PricingState with list_total, discount_pct, and net_total
        """
        if discount_pct is None:
            discount_pct = self.default_discount_pct
        
        # Calculate list total
        list_total = sum(item.ext_price for item in bom)
        
        # Calculate net total with discount
        discount_multiplier = (100 - discount_pct) / 100
        net_total = list_total * discount_multiplier
        
        return PricingState(
            list_total=round(list_total, 2),
            discount_pct=discount_pct,
            net_total=round(net_total, 2)
        )
    
    def calculate_list_price(self, bom: List[BOMItem]) -> float:
        """
        Calculate list price only (no discount).
        
        Args:
            bom: List of BOM items
            
        Returns:
            Total list price
        """
        return round(sum(item.ext_price for item in bom), 2)
    
    def calculate_net_price(self, list_price: float, discount_pct: Optional[float] = None) -> float:
        """
        Calculate net price from list price.
        
        Args:
            list_price: The list price
            discount_pct: Optional discount percentage. If None, uses default.
            
        Returns:
            Net price after discount
        """
        if discount_pct is None:
            discount_pct = self.default_discount_pct
        
        discount_multiplier = (100 - discount_pct) / 100
        return round(list_price * discount_multiplier, 2)
    
    def format_pricing_summary(self, pricing: PricingState) -> str:
        """
        Format pricing information as a readable string.
        
        Args:
            pricing: PricingState object
            
        Returns:
            Formatted string
        """
        lines = [
            f"List Price:  ${pricing.list_total:,.2f}",
            f"Discount:    {pricing.discount_pct}%",
            f"Net Price:   ${pricing.net_total:,.2f}",
            f"Savings:     ${pricing.list_total - pricing.net_total:,.2f}"
        ]
        return "\n".join(lines)


# Test function
if __name__ == "__main__":
    from src.tools.bom_expander import BOMExpander
    
    print("Testing PriceCalculator - Pumps")
    print("=" * 60)
    
    calculator = PriceCalculator(product_type='pumps')
    expander = BOMExpander(product_type='pumps')
    
    # Test Scenario 1: Small budget
    print("\nTest 1: Small Budget Configuration")
    config1 = {
        'family': 'P100',
        'motor_hp': 3,
        'voltage': '230V_1ph',
        'seal_type': 'Packing',
        'material': 'CastIron',
        'mount': 'CloseCoupled',
        'impeller': 'IMP-100-S',
        'atex': False
    }
    bom1 = expander.expand(config1)
    pricing1 = calculator.calculate(bom1)
    print(f"Expected list ≈ 1765, Actual: {pricing1.list_total}")
    print(f"Expected net ≈ 1412, Actual: {pricing1.net_total}")
    print(calculator.format_pricing_summary(pricing1))
    
    # Test Scenario 2: ATEX
    print("\n\nTest 2: ATEX Configuration")
    config2 = {
        'family': 'P200',
        'motor_hp': 10,
        'voltage': '460V_3ph',
        'seal_type': 'Mechanical',
        'material': 'Stainless',
        'mount': 'Base',
        'impeller': 'IMP-180-XL',
        'atex': True
    }
    bom2 = expander.expand(config2)
    pricing2 = calculator.calculate(bom2)
    print(f"Expected list ≈ 5415, Actual: {pricing2.list_total}")
    print(f"Expected net ≈ 4332, Actual: {pricing2.net_total}")
    print(calculator.format_pricing_summary(pricing2))
    
    print("\n" + "=" * 60)
    print("Testing PriceCalculator - Computers")
    print("=" * 60)
    
    calculator_computers = PriceCalculator(product_type='computers')
    expander_computers = BOMExpander(product_type='computers')
    
    # Test Scenario 3: Gaming computer
    print("\nTest 3: Gaming Computer Configuration")
    config3 = {
        'cpu': 'AMD Ryzen 5 7600',
        'gpu': 'RTX 4060',
        'socket_type': 'AM5',
        'ram_gb': 16,
        'storage_type': 'NVMe',
        'storage_gb': 500,
        'psu_wattage': '650W',
        'form_factor': 'tower',
        'cooling': 'air',
        'os': 'windows',
        'peripherals': 'gaming'
    }
    bom3 = expander_computers.expand(config3)
    pricing3 = calculator_computers.calculate(bom3)
    print(f"List Price: ${pricing3.list_total}")
    print(f"Net Price (10% discount): ${pricing3.net_total}")
    print(calculator_computers.format_pricing_summary(pricing3))
