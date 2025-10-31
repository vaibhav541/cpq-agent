"""
Product catalog system.

Discovers and loads product configurations from the products/ directory.
"""
import yaml
from pathlib import Path
from typing import Dict, Optional, List
from .product_config import ProductConfig, RequirementConfig, ConstraintConfig, DataFilesConfig


class ProductCatalog:
    """
    Central registry of all available product types.
    
    Automatically discovers products by scanning the src/products/ directory
    and loading their config.yaml files.
    """
    
    def __init__(self, products_dir: Optional[Path] = None):
        """
        Initialize product catalog.
        
        Args:
            products_dir: Path to products directory. If None, uses default.
        """
        if products_dir is None:
            # Default: src/products/
            products_dir = Path(__file__).parent.parent / "products"
        
        self.products_dir = products_dir
        self.products: Dict[str, ProductConfig] = {}
        self._load_products()
    
    def _load_products(self):
        """
        Scan products directory and load all product configurations.
        
        Looks for config.yaml in each subdirectory of products/.
        """
        if not self.products_dir.exists():
            # No products directory yet - this is OK during initial setup
            return
        
        for product_dir in self.products_dir.iterdir():
            if not product_dir.is_dir():
                continue
            
            # Skip __pycache__ and other Python directories
            if product_dir.name.startswith('__'):
                continue
            
            config_file = product_dir / 'config.yaml'
            if config_file.exists():
                try:
                    product = self._load_product_config(product_dir, config_file)
                    self.products[product.product_type] = product
                except Exception as e:
                    print(f"Warning: Failed to load product from {product_dir}: {e}")
    
    def _load_product_config(self, product_dir: Path, config_file: Path) -> ProductConfig:
        """
        Load a single product configuration from YAML.
        
        Args:
            product_dir: Directory containing the product
            config_file: Path to config.yaml
            
        Returns:
            Loaded ProductConfig
        """
        with open(config_file, 'r') as f:
            data = yaml.safe_load(f)
        
        # Parse requirements
        requirements = {}
        for key, req_data in data.get('requirements', {}).items():
            requirements[key] = RequirementConfig(**req_data)
        
        # Parse constraints
        constraints = []
        for constraint_data in data.get('constraints', []):
            constraints.append(ConstraintConfig(**constraint_data))
        
        # Parse data files
        data_files = DataFilesConfig(**data.get('data_files', {}))
        
        # Create product config
        product = ProductConfig(
            product_type=data['product_type'],
            display_name=data['display_name'],
            description=data.get('description'),
            version=data.get('version', '1.0'),
            requirements=requirements,
            constraints=constraints,
            data_files=data_files,
            selection_strategy=data.get('selection_strategy', 'custom'),
            selection_logic=data.get('selection_logic'),
            selection_rules=data.get('selection_rules'),
            plugin_dir=product_dir
        )
        
        return product
    
    def get_product(self, product_type: str) -> ProductConfig:
        """
        Get a specific product configuration.
        
        Args:
            product_type: Product type identifier (e.g., 'pumps', 'computers')
            
        Returns:
            ProductConfig for the requested product
            
        Raises:
            ValueError: If product type not found
        """
        if product_type not in self.products:
            available = ', '.join(self.products.keys()) if self.products else 'none'
            raise ValueError(
                f"Unknown product type: '{product_type}'. "
                f"Available products: {available}"
            )
        return self.products[product_type]
    
    def list_products(self) -> List[str]:
        """
        List all available product types.
        
        Returns:
            List of product type identifiers
        """
        return list(self.products.keys())
    
    def get_product_info(self, product_type: str) -> Dict[str, str]:
        """
        Get basic info about a product.
        
        Args:
            product_type: Product type identifier
            
        Returns:
            Dictionary with product info (type, name, description, version)
        """
        product = self.get_product(product_type)
        return {
            'type': product.product_type,
            'name': product.display_name,
            'description': product.description or '',
            'version': product.version
        }
    
    def list_all_product_info(self) -> List[Dict[str, str]]:
        """
        Get info for all available products.
        
        Returns:
            List of product info dictionaries
        """
        return [
            self.get_product_info(product_type)
            for product_type in self.list_products()
        ]
    
    def has_product(self, product_type: str) -> bool:
        """
        Check if a product type is available.
        
        Args:
            product_type: Product type identifier
            
        Returns:
            True if product exists, False otherwise
        """
        return product_type in self.products
    
    def __len__(self) -> int:
        """Return number of registered products."""
        return len(self.products)
    
    def __contains__(self, product_type: str) -> bool:
        """Check if product type exists."""
        return product_type in self.products
    
    def __repr__(self) -> str:
        """String representation."""
        products_str = ', '.join(self.products.keys())
        return f"ProductCatalog({len(self.products)} products: {products_str})"
