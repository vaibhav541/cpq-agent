"""
CLI interface for CPQ Agent quote generation.

Supports multiple product types through the product catalog system.

Usage:
    # List available products
    python src/cli/start_quote.py --list-products
    
    # Interactive mode (will ask which product)
    python src/cli/start_quote.py --customer "Acme Co" --contact "John Doe" --interactive
    
    # Pumps - with scenario
    python src/cli/start_quote.py --customer "Acme Co" --contact "John" --product pumps --scenario 1
    
    # Computers - with custom requirements
    python src/cli/start_quote.py --customer "Tech Corp" --contact "Jane" --product computers \\
        --usage gaming --performance mid --budget 1500
"""
import argparse
import asyncio
import sys
import os
from pathlib import Path
from temporalio.client import Client
import time
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.workflows.quote_workflow import QuoteWorkflow
from src.agent.cpq_agent import CPQAgent
from src.agent.product_catalog import ProductCatalog
from src.models.schemas import CustomerInfo


# Predefined test scenarios per product
PUMP_SCENARIOS = {
    1: {
        'name': 'Small, budget pump',
        'requirements': {
            'gpm': 40,
            'head_ft': 60,
            'fluid': 'water',
            'power_available': '230V_1ph',
            'environment': 'non-ATEX',
            'maintenance_bias': 'budget'
        },
        'expected': 'P100, 3HP, 230V_1ph, Packing, CastIron'
    },
    2: {
        'name': 'Medium, low maintenance pump',
        'requirements': {
            'gpm': 75,
            'head_ft': 100,
            'fluid': 'water',
            'power_available': '460V_3ph',
            'environment': 'non-ATEX',
            'maintenance_bias': 'low maintenance'
        },
        'expected': 'P100, 5HP, 460V_3ph, Mechanical, CastIron'
    },
    3: {
        'name': 'ATEX pump',
        'requirements': {
            'gpm': 120,
            'head_ft': 150,
            'fluid': 'hydrocarbon',
            'power_available': '460V_3ph',
            'environment': 'ATEX',
            'maintenance_bias': 'low maintenance'
        },
        'expected': 'P200, 10HP, 460V_3ph, Mechanical, Stainless, Base, ATEX'
    }
}

COMPUTER_SCENARIOS = {
    1: {
        'name': 'Budget office computer',
        'requirements': {
            'usage_type': 'office',
            'performance_level': 'entry',
            'budget': 600,
            'form_factor': 'micro',
            'storage_size': 500,
            'rgb_lighting': 'no'
        },
        'expected': 'Intel i3, Integrated GPU, 8GB RAM'
    },
    2: {
        'name': 'Gaming mid-tier',
        'requirements': {
            'usage_type': 'gaming',
            'performance_level': 'mid',
            'budget': 1500,
            'form_factor': 'tower',
            'storage_size': 500,
            'rgb_lighting': 'yes'
        },
        'expected': 'Ryzen 5 7600, RTX 4060, 16GB RAM'
    },
    3: {
        'name': 'Content creation workstation',
        'requirements': {
            'usage_type': 'content_creation',
            'performance_level': 'high',
            'budget': 3500,
            'form_factor': 'tower',
            'storage_size': 2000,
            'rgb_lighting': 'no'
        },
        'expected': 'Ryzen 9 7950X, RTX 4080, 64GB RAM'
    }
}


def list_available_products():
    """List all available products from the catalog."""
    print(f"\n{'='*60}")
    print("Available Products")
    print(f"{'='*60}\n")
    
    catalog = ProductCatalog()
    products = catalog.list_products()
    
    if not products:
        print("No products found in catalog!")
        return
    
    for product_type in products:
        config = catalog.get_product(product_type)
        print(f"  • {product_type}")
        print(f"    Name: {config.display_name}")
        print(f"    Description: {config.description}")
        print(f"    Requirements: {len(config.requirements)} fields")
        print(f"    Constraints: {len(config.constraints)} rules")
        print()
    
    print(f"{'='*60}\n")


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description='Generate CPQ quotes for multiple product types',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__
    )
    
    # List products command
    parser.add_argument(
        '--list-products',
        action='store_true',
        help='List all available product types and exit'
    )
    
    # Product selection
    parser.add_argument(
        '--product',
        help='Product type (e.g., pumps, computers). Use --list-products to see options.'
    )
    
    # Customer info
    parser.add_argument(
        '--customer',
        help='Customer company name'
    )
    parser.add_argument(
        '--contact',
        help='Contact person name'
    )
    
    # Interactive mode
    parser.add_argument(
        '--interactive',
        action='store_true',
        help='Enable interactive conversation mode with AI agent'
    )
    
    # Scenario
    parser.add_argument(
        '--scenario',
        type=int,
        choices=[1, 2, 3],
        help='Use predefined scenario (1, 2, or 3 depending on product)'
    )
    
    # Common arguments for PUMPS
    parser.add_argument('--gpm', type=float, help='[Pumps] Required flow rate in GPM')
    parser.add_argument('--head', type=float, help='[Pumps] Required head in feet')
    parser.add_argument('--fluid', help='[Pumps] Fluid type')
    parser.add_argument('--power', help='[Pumps] Available power: 230V_1ph or 460V_3ph')
    parser.add_argument('--environment', help='[Pumps] Environment: ATEX or non-ATEX')
    parser.add_argument('--bias', help='[Pumps] Preference: budget or low maintenance')
    
    # Common arguments for COMPUTERS
    parser.add_argument('--usage', help='[Computers] Usage type: gaming, office, development, content_creation')
    parser.add_argument('--performance', help='[Computers] Performance level: entry, mid, high, extreme')
    parser.add_argument('--budget', type=float, help='[Computers] Maximum budget in USD')
    parser.add_argument('--form-factor', help='[Computers] Case size: tower, mini, micro')
    parser.add_argument('--storage', type=int, help='[Computers] Minimum storage in GB')
    parser.add_argument('--rgb', help='[Computers] RGB lighting: yes or no')
    
    return parser.parse_args()


def select_product_interactive(catalog: ProductCatalog) -> str:
    """Interactively select a product type."""
    products = catalog.list_products()
    
    if not products:
        print("❌ No products available in catalog!")
        sys.exit(1)
    
    if len(products) == 1:
        return products[0]
    
    print(f"\n{'='*60}")
    print("Select Product Type")
    print(f"{'='*60}\n")
    
    for i, product_type in enumerate(products, 1):
        config = catalog.get_product(product_type)
        print(f"  {i}. {config.display_name}")
        print(f"     {config.description}")
        print()
    
    while True:
        try:
            choice = input("Enter product number (or 'quit' to exit): ").strip()
            
            if choice.lower() in ['quit', 'exit', 'q']:
                print("Exiting...")
                sys.exit(0)
            
            idx = int(choice) - 1
            if 0 <= idx < len(products):
                selected = products[idx]
                print(f"\n✓ Selected: {catalog.get_product(selected).display_name}\n")
                return selected
            else:
                print("Invalid selection. Please try again.")
        except ValueError:
            print("Please enter a valid number.")
        except KeyboardInterrupt:
            print("\n\nExiting...")
            sys.exit(0)


def get_requirements_for_product(args, product_type: str) -> dict:
    """Extract requirements from args based on product type."""
    if product_type == 'pumps':
        scenarios = PUMP_SCENARIOS
        if args.scenario:
            return scenarios[args.scenario]['requirements']
        
        # Custom pump requirements
        if not all([args.gpm, args.head, args.fluid, args.power]):
            print("\n❌ For pumps, you must provide:")
            print("  --gpm, --head, --fluid, --power")
            print("\nOr use --scenario 1|2|3")
            sys.exit(1)
        
        return {
            'gpm': args.gpm,
            'head_ft': args.head,
            'fluid': args.fluid,
            'power_available': args.power,
            'environment': args.environment or 'non-ATEX',
            'maintenance_bias': args.bias or 'low maintenance'
        }
    
    elif product_type == 'computers':
        scenarios = COMPUTER_SCENARIOS
        if args.scenario:
            return scenarios[args.scenario]['requirements']
        
        # Custom computer requirements
        if not all([args.usage, args.performance, args.budget]):
            print("\n❌ For computers, you must provide:")
            print("  --usage, --performance, --budget")
            print("\nOr use --scenario 1|2|3")
            sys.exit(1)
        
        return {
            'usage_type': args.usage,
            'performance_level': args.performance,
            'budget': args.budget,
            'form_factor': args.form_factor or 'tower',
            'storage_size': args.storage or 500,
            'rgb_lighting': args.rgb or 'no'
        }
    
    else:
        print(f"\n❌ Unknown product type: {product_type}")
        print("Use --list-products to see available products")
        sys.exit(1)


async def run_quote_workflow(customer: str, contact: str, product_type: str, requirements: dict) -> dict:
    """
    Execute the CPQ quote workflow for a specific product.
    
    Args:
        customer: Customer company name
        contact: Contact person name
        product_type: Product type identifier
        requirements: Product requirements dictionary
        
    Returns:
        Workflow result with canvas paths
    """
    print(f"\n{'='*60}")
    print(f"Starting CPQ Quote Generation")
    print(f"{'='*60}")
    print(f"Product: {product_type}")
    print(f"Customer: {customer}")
    print(f"Contact: {contact}")
    print(f"\nRequirements:")
    for key, value in requirements.items():
        print(f"  {key}: {value}")
    print(f"{'='*60}\n")
    
    try:
        # Connect to Temporal server
        print("Connecting to Temporal server...")
        client = await Client.connect("localhost:7233")
        print("✓ Connected to Temporal\n")
        
        # Generate unique workflow ID
        workflow_id = f"quote-{product_type}-{int(time.time())}"
        
        # Prepare initial state
        initial_state = {
            'product_type': product_type,
            'customer': {
                'name': contact,
                'company': customer
            },
            'requirements': requirements,
            'workflow_id': workflow_id
        }
        
        # Start workflow
        print(f"Starting workflow: {workflow_id}")
        print("Executing CPQ workflow...\n")
        
        result = await client.execute_workflow(
            QuoteWorkflow.run,
            initial_state,
            id=workflow_id,
            task_queue="cpq-agents"
        )
        
        print(f"\n{'='*60}")
        print("✓ Workflow completed successfully!")
        print(f"{'='*60}\n")
        
        return result
        
    except Exception as e:
        print(f"\n❌ Error executing workflow: {e}")
        print("\nMake sure:")
        print("1. Temporal server is running (temporal server start-dev)")
        print("2. Worker is running (python src/workflows/worker.py)")
        raise


def display_results(result: dict, product_type: str):
    """Display workflow results in a formatted way."""
    print("CONFIGURATION:")
    print("-" * 60)
    config = result.get('configuration', {})
    
    # Display config based on product type
    for key, value in config.items():
        if value is not None:
            print(f"  {key}: {value}")
    
    print("\nPRICING:")
    print("-" * 60)
    pricing = result.get('pricing', {})
    print(f"  List Total: ${pricing.get('list_total', 0):.2f}")
    print(f"  Discount: {pricing.get('discount_pct', 0)}%")
    print(f"  Net Total: ${pricing.get('net_total', 0):.2f}")
    
    print("\nRATIONALE:")
    print("-" * 60)
    rationale = result.get('rationale', '')
    print(f"  {rationale}")
    
    print("\nFILES GENERATED:")
    print("-" * 60)
    canvas_paths = result.get('canvas_paths', {})
    if 'json' in canvas_paths:
        print(f"  JSON: {canvas_paths['json']}")
    if 'markdown' in canvas_paths:
        print(f"  Markdown: {canvas_paths['markdown']}")
    
    print(f"\n{'='*60}")
    print("Quote generation complete!")
    print(f"{'='*60}\n")


async def main():
    """Main CLI entry point."""
    args = parse_args()
    
    # Handle --list-products command
    if args.list_products:
        list_available_products()
        return 0
    
    # Validate customer/contact required (except for --list-products)
    if not args.customer or not args.contact:
        print("\n❌ Error: --customer and --contact are required")
        print("\nUse --list-products to see available products first")
        sys.exit(1)
    
    # Initialize product catalog
    catalog = ProductCatalog()
    
    # Determine product type
    if args.product:
        product_type = args.product
        if not catalog.has_product(product_type):
            print(f"\n❌ Unknown product: {product_type}")
            print("\nAvailable products:")
            for p in catalog.list_products():
                print(f"  • {p}")
            sys.exit(1)
    elif args.interactive:
        # Interactive mode - let user select product
        product_type = select_product_interactive(catalog)
    else:
        # Try to infer from arguments
        if any([args.gpm, args.head, args.fluid]):
            product_type = 'pumps'
        elif any([args.usage, args.performance, args.budget]):
            product_type = 'computers'
        else:
            print("\n❌ Error: Cannot determine product type")
            print("\nPlease specify --product, or use --interactive mode")
            print("Or use --list-products to see options")
            sys.exit(1)
    
    # Get requirements
    requirements = get_requirements_for_product(args, product_type)
    
    print(f"\n✓ Using product: {catalog.get_product(product_type).display_name}")
    
    try:
        # Run workflow
        result = await run_quote_workflow(
            args.customer,
            args.contact,
            product_type,
            requirements
        )
        
        # Display results
        display_results(result, product_type)
        
        return 0
        
    except Exception as e:
        print(f"\n❌ Failed to generate quote: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
