"""
PersistCanvas tool for generating and saving CPQ Canvas quotes.
"""
from typing import Dict, List, Any, Optional
from pathlib import Path
from datetime import datetime
import json
from src.models.schemas import QuoteWorkflowState, BOMItem, PricingState


class PersistCanvas:
    """
    Tool to generate and persist CPQ Canvas quotes in markdown and JSON formats.
    
    Generates:
    - quote-<timestamp>.md - Human-readable markdown
    - quote-<timestamp>.json - Machine-readable JSON
    """
    
    def __init__(self, output_dir: Optional[str] = None):
        """
        Initialize PersistCanvas with output directory.
        
        Args:
            output_dir: Directory to save quotes. If None, uses ./runs/
        """
        if output_dir is None:
            output_dir = Path.cwd() / "runs"
        
        self.output_dir = Path(output_dir)
        
        # Create organized subdirectories
        self.quotes_dir = self.output_dir / "quotes"
        self.json_dir = self.quotes_dir / "json"
        self.md_dir = self.quotes_dir / "md"
        self.logs_dir = self.output_dir / "logs"
        
        # Create all directories
        self.json_dir.mkdir(exist_ok=True, parents=True)
        self.md_dir.mkdir(exist_ok=True, parents=True)
        self.logs_dir.mkdir(exist_ok=True, parents=True)
    
    def generate_markdown(self, state: QuoteWorkflowState) -> str:
        """
        Generate markdown-formatted quote.
        
        Args:
            state: Complete workflow state
            
        Returns:
            Markdown-formatted string
        """
        lines = []
        
        # Header
        lines.append(f"# CPQ Quote - {state.customer.company}")
        lines.append(f"**Generated:** {datetime.fromisoformat(state.timestamp).strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append(f"**Quote ID:** {state.workflow_id}")
        lines.append("")
        
        # Customer Information
        lines.append("## Customer Information")
        lines.append(f"- **Contact:** {state.customer.name}")
        lines.append(f"- **Company:** {state.customer.company}")
        lines.append("")
        
        # Requirements (product-agnostic)
        if state.requirements:
            lines.append("## Requirements")
            req_dict = state.requirements.model_dump(exclude={'product_type'})
            for key, value in req_dict.items():
                if value is not None:
                    # Format key as title case with spaces
                    display_key = key.replace('_', ' ').title()
                    lines.append(f"- **{display_key}:** {value}")
            lines.append("")
        
        # Configuration (product-agnostic)
        if state.configuration:
            lines.append("## Selected Configuration")
            config_dict = state.configuration.model_dump(exclude={'product_type'})
            for key, value in config_dict.items():
                if value is not None:
                    # Format key as title case with spaces
                    display_key = key.replace('_', ' ').title()
                    # Special formatting for boolean values
                    if isinstance(value, bool):
                        value = 'Yes' if value else 'No'
                    lines.append(f"- **{display_key}:** {value}")
            lines.append("")
        
        # Rationale
        if state.rationale:
            lines.append("## Selection Rationale")
            lines.append(state.rationale)
            lines.append("")
        
        # Bill of Materials
        if state.bom:
            lines.append("## Bill of Materials")
            lines.append("")
            lines.append("| SKU | Description | Qty | Unit Price | Ext. Price |")
            lines.append("|-----|-------------|-----|------------|------------|")
            for item in state.bom:
                lines.append(
                    f"| {item.sku} | {item.desc} | {item.qty} | "
                    f"${item.unit_price:,.2f} | ${item.ext_price:,.2f} |"
                )
            lines.append("")
        
        # Pricing
        if state.pricing:
            lines.append("## Pricing Summary")
            pricing = state.pricing
            lines.append(f"- **List Price:** ${pricing.list_total:,.2f}")
            lines.append(f"- **Discount:** {pricing.discount_pct}%")
            lines.append(f"- **Net Price:** ${pricing.net_total:,.2f}")
            lines.append(f"- **Savings:** ${pricing.list_total - pricing.net_total:,.2f}")
            lines.append("")
        
        # Open Questions
        if state.open_questions:
            lines.append("## Open Questions")
            for q in state.open_questions:
                lines.append(f"- {q}")
            lines.append("")
        
        # Next Steps
        if state.next_steps:
            lines.append("## Next Steps")
            for step in state.next_steps:
                lines.append(f"- {step}")
            lines.append("")
        
        return "\n".join(lines)
    
    def generate_json(self, state: QuoteWorkflowState) -> str:
        """
        Generate JSON-formatted quote.
        
        Args:
            state: Complete workflow state
            
        Returns:
            JSON-formatted string
        """
        # Convert Pydantic model to dict, then to JSON
        return state.model_dump_json(indent=2)
    
    def persist(self, state: QuoteWorkflowState, format: str = "both") -> Dict[str, str]:
        """
        Persist the CPQ Canvas to file(s).
        
        Args:
            state: Complete workflow state
            format: Output format - "markdown", "json", or "both"
            
        Returns:
            Dict with paths to created files
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base_name = f"quote-{timestamp}"
        
        paths = {}
        
        # Generate and save markdown to md subdirectory
        if format in ("markdown", "both"):
            md_path = self.md_dir / f"{base_name}.md"
            markdown = self.generate_markdown(state)
            md_path.write_text(markdown)
            paths["markdown"] = str(md_path)
        
        # Generate and save JSON to json subdirectory
        if format in ("json", "both"):
            json_path = self.json_dir / f"{base_name}.json"
            json_data = self.generate_json(state)
            json_path.write_text(json_data)
            paths["json"] = str(json_path)
        
        return paths
    
    def persist_conversation_log(
        self, 
        conversation_messages: List[Dict[str, Any]], 
        workflow_id: str,
        customer_name: str = "Customer"
    ) -> str:
        """
        Save conversation log with tool calls.
        
        Args:
            conversation_messages: Full message history from agent
            workflow_id: Quote workflow ID for linking
            customer_name: Customer name for context
            
        Returns:
            Path to saved log file
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        log_path = self.logs_dir / f"conversation-{timestamp}.log"
        
        lines = []
        lines.append(f"CONVERSATION LOG - {customer_name}")
        lines.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append(f"Quote ID: {workflow_id}")
        lines.append("=" * 80)
        lines.append("")
        
        for idx, msg in enumerate(conversation_messages, 1):
            role = msg.get('role', 'unknown').upper()
            content = msg.get('content', '')
            
            # Handle different message types
            if role == 'USER':
                lines.append(f"\n[{idx}] USER:")
                lines.append(f"    {content}")
                lines.append("")
                
            elif role == 'ASSISTANT':
                lines.append(f"\n[{idx}] ASSISTANT:")
                if content:
                    lines.append(f"    {content}")
                
                # Show tool calls if present
                if 'tool_calls' in msg and msg['tool_calls']:
                    lines.append("\n    🔧 TOOL CALLS:")
                    for tc in msg['tool_calls']:
                        func_name = tc['function']['name']
                        func_args = tc['function']['arguments']
                        lines.append(f"      • {func_name}")
                        # Pretty print arguments
                        try:
                            args_dict = json.loads(func_args)
                            for key, val in args_dict.items():
                                lines.append(f"         - {key}: {val}")
                        except:
                            lines.append(f"         - args: {func_args}")
                lines.append("")
                
            elif role == 'TOOL':
                lines.append(f"\n[{idx}] TOOL RESULT:")
                try:
                    result = json.loads(content) if isinstance(content, str) else content
                    lines.append(f"    Success: {result.get('success', 'N/A')}")
                    if 'configuration' in result:
                        lines.append(f"    Configuration:")
                        for key, val in result['configuration'].items():
                            lines.append(f"      • {key}: {val}")
                    if 'error' in result:
                        lines.append(f"    Error: {result['error']}")
                except:
                    lines.append(f"    {content[:200]}...")  # Truncate long results
                lines.append("")
            
            elif role == 'SYSTEM':
                # Don't log full system prompts, just note it exists
                lines.append(f"\n[{idx}] SYSTEM PROMPT")
                lines.append(f"    (System instructions loaded)")
                lines.append("")
        
        lines.append("")
        lines.append("=" * 80)
        lines.append("END OF CONVERSATION LOG")
        
        log_path.write_text("\n".join(lines))
        return str(log_path)


# Test function
if __name__ == "__main__":
    from src.models.schemas import (
        CustomerInfo, RequirementsState, ConfigurationState, 
        BOMItem, PricingState
    )
    
    canvas = PersistCanvas()
    
    # Create a sample quote
    state = QuoteWorkflowState(
        customer=CustomerInfo(name="Sam", company="Acme Co"),
        requirements=RequirementsState(
            gpm=75,
            head_ft=100,
            fluid="water",
            power_available="460V_3ph",
            environment="non-ATEX",
            maintenance_bias="low maintenance"
        ),
        configuration=ConfigurationState(
            family="P100",
            motor_hp=5,
            voltage="460V_3ph",
            seal_type="Mechanical",
            material="CastIron",
            mount="CloseCoupled",
            impeller="IMP-120-M",
            atex=False
        ),
        bom=[
            BOMItem(sku="PUMP-CASING-P100-CastIron", desc="Pump casing P100 CastIron", 
                   qty=1, unit_price=700, ext_price=700),
            BOMItem(sku="IMP-120-M", desc="Impeller 120 Medium", 
                   qty=1, unit_price=300, ext_price=300),
            BOMItem(sku="MTR-5HP-460-3", desc="Motor 5HP 460V 3ph", 
                   qty=1, unit_price=800, ext_price=800),
        ],
        pricing=PricingState(
            list_total=2385.0,
            discount_pct=20,
            net_total=1908.0
        ),
        workflow_id="test-workflow-001",
        rationale="Chosen for 75 GPM @ 100 ft; close-coupled acceptable at 5 HP; mechanical seal for low maintenance.",
        open_questions=[],
        next_steps=["Confirm fluid compatibility", "Confirm delivery timeline"]
    )
    
    # Generate and persist
    paths = canvas.persist(state, format="both")
    print("Generated files:")
    for format_type, path in paths.items():
        print(f"  {format_type}: {path}")
    
    # Display markdown preview
    print("\n" + "="*60)
    print("MARKDOWN PREVIEW:")
    print("="*60)
    print(canvas.generate_markdown(state))
