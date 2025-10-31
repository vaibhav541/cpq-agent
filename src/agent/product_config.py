"""
Product configuration model.

Represents a single product's configuration loaded from config.yaml.
"""
from typing import Dict, List, Optional, Any
from pathlib import Path
from pydantic import BaseModel, Field


class RequirementConfig(BaseModel):
    """Configuration for a single requirement field."""
    description: str
    type: str  # 'string', 'float', 'int', 'choice', 'boolean'
    required: bool = True
    choices: Optional[List[str]] = None
    min: Optional[float] = None
    max: Optional[float] = None
    default: Optional[Any] = None


class ConstraintConfig(BaseModel):
    """Configuration for a business constraint."""
    id: str
    description: str
    rule: str  # Constraint expression (e.g., "voltage == '230V_1ph' -> motor_hp <= 3")
    severity: str = "error"  # 'error', 'warning', 'info'
    prompt_guidance: Optional[str] = None  # How to explain to user
    auto_fix: bool = False
    fix_strategy: Optional[str] = None


class DataFilesConfig(BaseModel):
    """Paths to product data files."""
    catalog: Optional[str] = None
    selection_map: Optional[str] = None
    options: Optional[str] = None
    bom_rules: str
    pricing: str


class ProductConfig(BaseModel):
    """
    Complete product configuration loaded from config.yaml.
    
    Represents everything needed to configure a specific product type.
    """
    product_type: str
    display_name: str
    description: Optional[str] = None
    version: str = "1.0"
    
    # What information to collect from customer
    requirements: Dict[str, RequirementConfig]
    
    # Business rules to enforce
    constraints: List[ConstraintConfig] = Field(default_factory=list)
    
    # Data file locations (relative to project root)
    data_files: DataFilesConfig
    
    # Selection strategy: 'custom' or 'declarative'
    selection_strategy: str = "custom"
    
    # Python module path for custom selection logic (if strategy='custom')
    # Example: "logic.selection" means products/{type}/logic/selection.py
    selection_logic: Optional[str] = None
    
    # For declarative selection (if strategy='declarative')
    selection_rules: Optional[List[Dict[str, Any]]] = None
    
    # Product plugin directory
    plugin_dir: Optional[Path] = None
    
    def get_data_file_path(self, file_key: str) -> Path:
        """
        Get absolute path to a data file.
        
        Args:
            file_key: Key from data_files config (e.g., 'catalog', 'bom_rules')
            
        Returns:
            Absolute path to the data file
        """
        file_path = getattr(self.data_files, file_key, None)
        if not file_path:
            raise ValueError(f"No data file configured for key: {file_key}")
        
        # Convert to absolute path relative to project root
        from pathlib import Path
        project_root = Path(__file__).parent.parent.parent
        return project_root / file_path
    
    def get_required_attributes(self) -> Dict[str, RequirementConfig]:
        """Get only required attributes."""
        return {
            key: req for key, req in self.requirements.items() 
            if req.required
        }
    
    def get_optional_attributes(self) -> Dict[str, RequirementConfig]:
        """Get only optional attributes."""
        return {
            key: req for key, req in self.requirements.items() 
            if not req.required
        }
    
    def format_requirements_for_prompt(self) -> str:
        """
        Format requirements section for system prompt.
        
        Returns:
            Formatted requirements text for inclusion in system prompt
        """
        lines = []
        
        for key, req in self.get_required_attributes().items():
            line = f"- {key}: {req.description}"
            if req.type == 'choice' and req.choices:
                line += f" (choices: {', '.join(req.choices)})"
            elif req.type in ['float', 'int'] and (req.min or req.max):
                range_str = f"range: {req.min or '?'}-{req.max or '?'}"
                line += f" ({range_str})"
            lines.append(line)
        
        if self.get_optional_attributes():
            lines.append("\nOptional:")
            for key, req in self.get_optional_attributes().items():
                line = f"- {key}: {req.description}"
                if req.default:
                    line += f" (default: {req.default})"
                lines.append(line)
        
        return "\n".join(lines)
    
    def format_constraints_for_prompt(self) -> str:
        """
        Format constraints section for system prompt.
        
        Returns:
            Formatted constraints text for inclusion in system prompt
        """
        lines = []
        
        for constraint in self.constraints:
            # Use prompt_guidance if available, otherwise description
            text = constraint.prompt_guidance or constraint.description
            
            if constraint.severity == "critical":
                lines.append(f"⚠️  CRITICAL: {text}")
            else:
                lines.append(f"- {text}")
        
        return "\n".join(lines)
    
    class Config:
        """Pydantic config."""
        arbitrary_types_allowed = True
