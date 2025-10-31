"""
BOMExpander tool for generating Bill of Materials from configuration.

Refactored to support multiple product types through product catalog.
"""
from typing import Dict, List, Any, Optional
from pathlib import Path
import json
from src.models.schemas import BOMItem
from src.agent.product_catalog import ProductCatalog


class BOMExpander:
    """
    Generic tool to expand any product configuration into a complete Bill of Materials.
    
    Works with product-specific BOM rules loaded from the product catalog.
    """
    
    def __init__(self, product_type: str = 'pumps', rules_path: Optional[str] = None):
        """
        Initialize BOMExpander with BOM rules for a specific product.
        
        Args:
            product_type: Product type identifier (e.g., 'pumps', 'computers')
            rules_path: Optional override path to bom_rules.json
        """
        self.product_type = product_type
        
        if rules_path is None:
            # Load from product catalog
            catalog = ProductCatalog()
            product_config = catalog.get_product(product_type)
            rules_path = product_config.get_data_file_path('bom_rules')
        
        with open(rules_path, 'r') as f:
            self.rules = json.load(f)
    
    def expand(self, config: Dict[str, Any]) -> List[BOMItem]:
        """
        Generate complete BOM from configuration.
        
        Automatically detects expansion strategy based on product type.
        
        Args:
            config: Configuration dictionary with product-specific keys
                   
        Returns:
            List of BOMItem objects
        """
        # Detect product type from config if not set
        if 'family' in config and 'impeller' in config:
            # Pumps-specific fields
            return self._expand_pumps(config)
        elif 'cpu' in config and 'gpu' in config:
            # Computers-specific fields
            return self._expand_computers(config)
        else:
            # Generic expansion
            return self._expand_generic(config)
    
    def _expand_pumps(self, config: Dict[str, Any]) -> List[BOMItem]:
        """
        Expand pump configuration into BOM.
        
        Generates 8-9 components:
        1. Pump casing, 2. Impeller, 3. Motor, 4. Seal kit,
        5. Mount, 6. Coupling, 7. Fasteners, 8. Finish, 9. ATEX (optional)
        """
        bom = []
        
        # 1. Pump casing (family + material dependent)
        base_component = self.rules['base_components'][0]
        casing_price = base_component['unit_price'][config['family']][config['material']]
        sku = base_component['sku'].format(family=config['family'], material=config['material'])
        desc = base_component['desc'].format(family=config['family'], material=config['material'])
        bom.append(BOMItem(sku=sku, desc=desc, qty=1, unit_price=casing_price, ext_price=casing_price))
        
        # 2. Impeller
        imp_data = self.rules['impellers'][config['impeller']]
        bom.append(BOMItem(
            sku=imp_data['sku'], desc=imp_data['desc'], qty=1,
            unit_price=imp_data['price'], ext_price=imp_data['price']
        ))
        
        # 3. Motor (HP + voltage dependent)
        motor_key = f"{int(config['motor_hp'])}|{config['voltage']}"
        motor_data = self.rules['motors'][motor_key]
        bom.append(BOMItem(
            sku=motor_data['sku'], desc=motor_data['desc'], qty=1,
            unit_price=motor_data['price'], ext_price=motor_data['price']
        ))
        
        # 4. Seal kit (seal type + material dependent)
        seal_key = f"{config['seal_type']}|{config['material']}"
        seal_data = self.rules['seal_kits'][seal_key]
        bom.append(BOMItem(
            sku=seal_data['sku'], desc=seal_data['desc'], qty=1,
            unit_price=seal_data['price'], ext_price=seal_data['price']
        ))
        
        # 5. Mount
        mount_data = self.rules['mounts'][config['mount']]
        bom.append(BOMItem(
            sku=mount_data['sku'], desc=mount_data['desc'], qty=1,
            unit_price=mount_data['price'], ext_price=mount_data['price']
        ))
        
        # 6. Coupling (standard)
        coupling_data = self.rules['coupling']
        bom.append(BOMItem(
            sku=coupling_data['sku'], desc=coupling_data['desc'], qty=1,
            unit_price=coupling_data['price'], ext_price=coupling_data['price']
        ))
        
        # 7. Fasteners (standard kit)
        fasteners_data = self.rules['fasteners']
        bom.append(BOMItem(
            sku=fasteners_data['sku'], desc=fasteners_data['desc'], qty=1,
            unit_price=fasteners_data['price'], ext_price=fasteners_data['price']
        ))
        
        # 8. Finish (industrial paint)
        finish_data = self.rules['finish']
        bom.append(BOMItem(
            sku=finish_data['sku'], desc=finish_data['desc'], qty=1,
            unit_price=finish_data['price'], ext_price=finish_data['price']
        ))
        
        # 9. ATEX package (if required)
        if config.get('atex', False):
            atex_data = self.rules['atex']
            bom.append(BOMItem(
                sku=atex_data['sku'], desc=atex_data['desc'], qty=1,
                unit_price=atex_data['price'], ext_price=atex_data['price']
            ))
        
        return bom
    
    def _expand_computers(self, config: Dict[str, Any]) -> List[BOMItem]:
        """
        Expand computer configuration into BOM.
        
        Generates 9-10 components:
        1. CPU, 2. GPU, 3. Motherboard, 4. RAM, 5. Storage,
        6. PSU, 7. Case, 8. Cooling, 9. OS, 10. Peripherals
        """
        bom = []
        
        # 1. CPU
        cpu_data = self.rules['cpus'][config['cpu']]
        bom.append(BOMItem(
            sku=cpu_data['sku'], desc=f"CPU: {config['cpu']}", qty=1,
            unit_price=cpu_data['price'], ext_price=cpu_data['price']
        ))
        
        # 2. GPU
        gpu_data = self.rules['gpus'][config['gpu']]
        bom.append(BOMItem(
            sku=gpu_data['sku'], desc=f"GPU: {config['gpu']}", qty=1,
            unit_price=gpu_data['price'], ext_price=gpu_data['price']
        ))
        
        # 3. Motherboard (based on socket type)
        socket_type = config['socket_type']
        mb_data = self.rules['motherboards'][socket_type]
        bom.append(BOMItem(
            sku=mb_data['sku'], desc=mb_data['desc'], qty=1,
            unit_price=mb_data['price'], ext_price=mb_data['price']
        ))
        
        # 4. RAM
        ram_key = f"{config['ram_gb']}GB"
        ram_data = self.rules['ram'][ram_key]
        bom.append(BOMItem(
            sku=ram_data['sku'], desc=ram_data['desc'], qty=1,
            unit_price=ram_data['price'], ext_price=ram_data['price']
        ))
        
        # 5. Storage
        storage_key = f"{config['storage_type']}|{config['storage_gb']}GB"
        storage_data = self.rules['storage'][storage_key]
        bom.append(BOMItem(
            sku=storage_data['sku'], desc=storage_data['desc'], qty=1,
            unit_price=storage_data['price'], ext_price=storage_data['price']
        ))
        
        # 6. PSU
        psu_data = self.rules['psu'][config['psu_wattage']]
        bom.append(BOMItem(
            sku=psu_data['sku'], desc=psu_data['desc'], qty=1,
            unit_price=psu_data['price'], ext_price=psu_data['price']
        ))
        
        # 7. Case
        case_data = self.rules['cases'][config['form_factor']]
        bom.append(BOMItem(
            sku=case_data['sku'], desc=case_data['desc'], qty=1,
            unit_price=case_data['price'], ext_price=case_data['price']
        ))
        
        # 8. Cooling
        cooling_data = self.rules['cooling'][config['cooling']]
        bom.append(BOMItem(
            sku=cooling_data['sku'], desc=cooling_data['desc'], qty=1,
            unit_price=cooling_data['price'], ext_price=cooling_data['price']
        ))
        
        # 9. OS
        os_data = self.rules['os'][config['os']]
        bom.append(BOMItem(
            sku=os_data['sku'], desc=os_data['desc'], qty=1,
            unit_price=os_data['price'], ext_price=os_data['price']
        ))
        
        # 10. Peripherals
        peripherals_data = self.rules['peripherals'][config['peripherals']]
        bom.append(BOMItem(
            sku=peripherals_data['sku'], desc=peripherals_data['desc'], qty=1,
            unit_price=peripherals_data['price'], ext_price=peripherals_data['price']
        ))
        
        return bom
    
    def _expand_generic(self, config: Dict[str, Any]) -> List[BOMItem]:
        """
        Generic expansion for products that don't have specific logic.
        
        Iterates through BOM rules and creates items based on config matches.
        """
        bom = []
        
        # This is a fallback for simple products
        # For now, just return empty - complex products should implement specific logic
        return bom


# Test function
if __name__ == "__main__":
    print("Testing BOMExpander - Pumps")
    print("=" * 60)
    
    expander_pumps = BOMExpander(product_type='pumps')
    
    # Test 1: Small budget configuration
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
    bom1 = expander_pumps.expand(config1)
    print(f"\nTest 1 - Small Budget Pump:")
    total = sum(item.ext_price for item in bom1)
    print(f"Components: {len(bom1)}, Total: ${total}")
    for item in bom1:
        print(f"  {item.sku}: ${item.ext_price}")
    
    print("\n" + "=" * 60)
    print("Testing BOMExpander - Computers")
    print("=" * 60)
    
    expander_computers = BOMExpander(product_type='computers')
    
    # Test 2: Gaming computer configuration
    config2 = {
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
    bom2 = expander_computers.expand(config2)
    print(f"\nTest 2 - Gaming Computer:")
    total = sum(item.ext_price for item in bom2)
    print(f"Components: {len(bom2)}, Total: ${total}")
    for item in bom2:
        print(f"  {item.sku}: ${item.ext_price}")
