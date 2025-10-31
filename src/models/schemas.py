"""
Pydantic schemas for CPQ Agent state management.

Generic schemas that work for any product type.
"""
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
from datetime import datetime


class RequirementsState(BaseModel):
    """
    Customer requirements collected during conversation.
    
    Generic model that uses a dictionary to store any product-specific attributes.
    """
    product_type: str = Field(..., description="Type of product (e.g., 'pumps', 'computers')")
    attributes: Dict[str, Any] = Field(default_factory=dict, description="Product-specific requirement attributes")
    
    def get(self, key: str, default: Any = None) -> Any:
        """Get a requirement attribute."""
        return self.attributes.get(key, default)
    
    def set(self, key: str, value: Any) -> None:
        """Set a requirement attribute."""
        self.attributes[key] = value
    
    def has(self, key: str) -> bool:
        """Check if attribute exists."""
        return key in self.attributes
    
    def is_complete(self, required_keys: List[str]) -> bool:
        """Check if all required attributes are present."""
        return all(key in self.attributes for key in required_keys)
    
    class Config:
        """Pydantic config."""
        json_schema_extra = {
            "example": {
                "product_type": "pumps",
                "attributes": {
                    "gpm": 75,
                    "head_ft": 100,
                    "fluid": "water",
                    "power_available": "460V_3ph",
                    "environment": "non-ATEX"
                }
            }
        }


class ConfigurationState(BaseModel):
    """
    Selected product configuration.
    
    Generic model that uses a dictionary to store any product-specific components.
    """
    product_type: str = Field(..., description="Type of product (e.g., 'pumps', 'computers')")
    components: Dict[str, Any] = Field(default_factory=dict, description="Product-specific configuration components")
    
    def get(self, key: str, default: Any = None) -> Any:
        """Get a configuration component."""
        return self.components.get(key, default)
    
    def set(self, key: str, value: Any) -> None:
        """Set a configuration component."""
        self.components[key] = value
    
    def has(self, key: str) -> bool:
        """Check if component exists."""
        return key in self.components
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to flat dictionary (for backwards compatibility)."""
        return {
            "product_type": self.product_type,
            **self.components
        }
    
    class Config:
        """Pydantic config."""
        json_schema_extra = {
            "example": {
                "product_type": "pumps",
                "components": {
                    "family": "P100",
                    "motor_hp": 5,
                    "voltage": "460V_3ph",
                    "seal_type": "Mechanical",
                    "material": "CastIron",
                    "mount": "CloseCoupled",
                    "impeller": "IMP-120-M",
                    "atex": False
                }
            }
        }


class BOMItem(BaseModel):
    """Single line item in Bill of Materials."""
    sku: str = Field(..., description="Stock keeping unit")
    desc: str = Field(..., description="Item description")
    qty: int = Field(..., description="Quantity")
    unit_price: float = Field(..., description="Price per unit")
    ext_price: float = Field(..., description="Extended price (qty × unit_price)")


class PricingState(BaseModel):
    """Pricing information for the quote."""
    list_total: float = Field(..., description="Total list price")
    discount_pct: float = Field(..., description="Discount percentage")
    net_total: float = Field(..., description="Net price after discount")


class CustomerInfo(BaseModel):
    """Customer information."""
    name: str = Field(..., description="Contact person name")
    company: str = Field(..., description="Company name")


class QuoteWorkflowState(BaseModel):
    """Complete state for quote workflow."""
    product_type: str = Field(..., description="Type of product being quoted")
    customer: CustomerInfo
    requirements: Optional[RequirementsState] = None
    configuration: Optional[ConfigurationState] = None
    bom: Optional[List[BOMItem]] = None
    pricing: Optional[PricingState] = None
    canvas_path: str = ""
    timestamp: str = Field(default_factory=lambda: datetime.now().isoformat())
    workflow_id: str = ""
    rationale: str = ""
    open_questions: List[str] = Field(default_factory=list)
    next_steps: List[str] = Field(default_factory=list)


# Backwards compatibility: Legacy pump-specific schemas
# These are kept for existing code that uses them, but new code should use the generic versions


class LegacyPumpRequirements(BaseModel):
    """Legacy pump-specific requirements (deprecated - use RequirementsState)."""
    gpm: Optional[float] = Field(None, description="Required flow rate in GPM")
    head_ft: Optional[float] = Field(None, description="Required head in feet")
    fluid: Optional[str] = Field(None, description="Fluid being pumped")
    power_available: Optional[str] = Field(None, description="Available power: 230V_1ph or 460V_3ph")
    environment: Optional[str] = Field(None, description="Operating environment (ATEX or non-ATEX)")
    material_pref: Optional[str] = Field(None, description="Material preference: CastIron or Stainless")
    maintenance_bias: Optional[str] = Field(None, description="Budget or low maintenance preference")
    
    def to_generic(self) -> RequirementsState:
        """Convert to generic RequirementsState."""
        attributes = {}
        for field_name, field_value in self.model_dump().items():
            if field_value is not None:
                attributes[field_name] = field_value
        return RequirementsState(product_type="pumps", attributes=attributes)


class LegacyPumpConfiguration(BaseModel):
    """Legacy pump-specific configuration (deprecated - use ConfigurationState)."""
    family: str = Field(..., description="Pump family (P100, P200)")
    motor_hp: float = Field(..., description="Motor horsepower")
    voltage: str = Field(..., description="Voltage specification")
    seal_type: str = Field(..., description="Seal type: Mechanical or Packing")
    material: str = Field(..., description="Material: CastIron or Stainless")
    mount: str = Field(..., description="Mount type: Base or CloseCoupled")
    impeller: str = Field(..., description="Impeller code")
    atex: bool = Field(False, description="ATEX certification required")
    
    def to_generic(self) -> ConfigurationState:
        """Convert to generic ConfigurationState."""
        return ConfigurationState(
            product_type="pumps",
            components=self.model_dump()
        )


# Helper functions for conversions

def requirements_from_dict(product_type: str, data: Dict[str, Any]) -> RequirementsState:
    """
    Create RequirementsState from a dictionary.
    
    Args:
        product_type: Product type identifier
        data: Dictionary of requirement attributes
        
    Returns:
        RequirementsState instance
    """
    return RequirementsState(product_type=product_type, attributes=data)


def configuration_from_dict(product_type: str, data: Dict[str, Any]) -> ConfigurationState:
    """
    Create ConfigurationState from a dictionary.
    
    Args:
        product_type: Product type identifier
        data: Dictionary of configuration components
        
    Returns:
        ConfigurationState instance
    """
    return ConfigurationState(product_type=product_type, components=data)
