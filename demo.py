#!/usr/bin/env python3
"""
CPQ Agent Demo - Multi-Product Interactive and Automatic Modes

Usage:
    # List available products
    python demo.py --list-products
    
    # Interactive mode - you type the answers
    python demo.py --interactive --product pumps --customer "Acme Corp" --contact "John Doe"
    python demo.py -i --product computers --customer "Tech Co" --contact "Jane"
    
    # Automatic mode - AI-generated smart responses
    python demo.py --auto --product pumps --scenario 1 --customer "Demo Corp" --contact "Alice"
    python demo.py -a --product computers --scenario 2
"""

import sys
import os
import time
import json
import argparse
from pathlib import Path
from dotenv import load_dotenv
from typing import Dict, Any, List
from openai import OpenAI

# Load environment variables
load_dotenv()

# Add project to path
sys.path.insert(0, str(Path(__file__).parent))

from src.agent.cpq_agent import CPQAgent
from src.agent.product_catalog import ProductCatalog
from src.models.schemas import CustomerInfo


# Scenario data for automatic mode - PUMPS (SMART FORMAT)
PUMP_SCENARIOS = {
    1: {
        'name': 'Small, Budget Pump',
        'customer': 'Budget Industries',
        'contact': 'Alice Smith',
        'personality': 'cost-conscious small business owner',
        'communication_style': 'direct and practical',
        'scenario_context': {
            'gpm': 40,
            'head_ft': 60,
            'fluid': 'water',
            'power_available': '230V_1ph',
            'environment': 'non-ATEX',
            'maintenance_bias': 'budget'
        },
        'expected': 'P100, 3HP, 230V_1ph, Packing, CastIron - Net: $1,412'
    },
    2: {
        'name': 'Medium, Low Maintenance',
        'customer': 'Manufacturing Co',
        'contact': 'Bob Johnson',
        'personality': 'quality-focused operations manager',
        'communication_style': 'professional and detail-oriented',
        'scenario_context': {
            'gpm': 75,
            'head_ft': 100,
            'fluid': 'water',
            'power_available': '460V_3ph',
            'environment': 'non-ATEX',
            'material_pref': None,  # No material preference - let system default to CastIron
            'maintenance_bias': 'low maintenance'
        },
        'expected': 'P100, 5HP, 460V_3ph, Mechanical, CastIron - Net: $1,908'
    },
    3: {
        'name': 'ATEX Environment',
        'customer': 'Petrochemical Corp',
        'contact': 'Carol Davis',
        'personality': 'safety-conscious petrochemical engineer',
        'communication_style': 'technical and thorough',
        'scenario_context': {
            'gpm': 120,
            'head_ft': 150,
            'fluid': 'hydrocarbon',
            'power_available': '460V_3ph',
            'environment': 'ATEX',
            'maintenance_bias': 'low maintenance'
        },
        'expected': 'P200, 10HP, 460V_3ph, Mechanical, Stainless, ATEX - Net: $4,332'
    },
    4: {
        'name': 'Voltage Conflict Scenario',
        'customer': 'Limited Power Corp',
        'contact': 'David Wilson',
        'personality': 'constrained infrastructure manager',
        'communication_style': 'budget-focused and practical',
        'scenario_context': {
            'gpm': 75,
            'head_ft': 100,
            'fluid': 'water',
            'power_available': '230V_1ph',
            'environment': 'non-ATEX',
            'maintenance_bias': 'budget'
        },
        'expected': 'P100, 5HP, 460V_3ph (CONFLICT!), Packing - Net: $1,732 - Requires electrical upgrade'
    }
}

# Scenario data for automatic mode - COMPUTERS (SMART FORMAT)
COMPUTER_SCENARIOS = {
    1: {
        'name': 'Budget Office Computer',
        'customer': 'Small Business Inc',
        'contact': 'Emily White',
        'personality': 'practical small business owner',
        'communication_style': 'straightforward and budget-conscious',
        'scenario_context': {
            'usage_type': 'office',
            'performance_level': 'entry',
            'budget': 600,
            'form_factor': 'compact',
            'storage_size': 500,
            'rgb_lighting': 'no'
        },
        'expected': 'Intel i3, Integrated GPU, 8GB RAM - Net: ~$540'
    },
    2: {
        'name': 'Gaming Mid-Tier',
        'customer': 'Gaming Enthusiast',
        'contact': 'Mike Chen',
        'personality': 'enthusiastic gamer on budget',
        'communication_style': 'excited and detail-oriented about gaming',
        'scenario_context': {
            'usage_type': 'gaming',
            'performance_level': 'mid',
            'budget': 1500,
            'form_factor': 'tower',
            'storage_size': 500,
            'rgb_lighting': 'yes'
        },
        'expected': 'Ryzen 5 7600, RTX 4060, 16GB RAM - Net: ~$1,350'
    },
    3: {
        'name': 'Content Creation Workstation',
        'customer': 'Creative Studios',
        'contact': 'Sarah Martinez',
        'personality': 'professional creative demanding performance',
        'communication_style': 'technical and performance-focused',
        'scenario_context': {
            'usage_type': 'content',
            'performance_level': 'high',
            'budget': 3500,
            'form_factor': 'tower',
            'storage_size': 2000,
            'rgb_lighting': 'no'
        },
        'expected': 'Ryzen 9 7950X, RTX 4080, 64GB RAM - Net: ~$2,880'
    },
    4: {
        'name': 'Office Computer - Performance Overkill',
        'customer': 'Efficiency Corp',
        'contact': 'Tom Anderson',
        'personality': 'efficiency-focused office manager wanting best but cost-conscious',
        'communication_style': 'professional but open to cost-saving suggestions',
        'scenario_context': {
            'usage_type': 'office',
            'performance_level': 'high',
            'budget': 2500,
            'form_factor': 'tower',
            'storage_size': 500,
            'rgb_lighting': 'no'
        },
        'expected': 'Intel i5-13400 (Mid-tier recommended), Integrated GPU - Net: ~$742 (saves $2,138 vs high-end)'
    }
}


def generate_smart_response(
    ai_question: str,
    scenario_context: Dict[str, Any],
    requirements_provided: List[str],
    personality: str,
    communication_style: str
) -> str:
    """
    Generate natural, contextual response using GPT.
    
    Args:
        ai_question: What the AI assistant just asked
        scenario_context: Full scenario requirements (what user "knows")
        requirements_provided: List of requirement keys already mentioned
        personality: Customer personality description
        communication_style: How the customer communicates
        
    Returns:
        Natural human-like response
    """
    client = OpenAI(api_key=os.getenv('OPENAI_API_KEY'))
    
    # Build context about what's been provided
    provided_info = {k: scenario_context[k] for k in requirements_provided if k in scenario_context}
    remaining_info = {k: v for k, v in scenario_context.items() if k not in requirements_provided}
    
    # Create prompt for response generation
    prompt = f"""You are roleplaying as a {personality} with {communication_style} communication style.

The AI assistant just said: "{ai_question}"

Your full requirements (what you know you need):
{json.dumps(scenario_context, indent=2)}

Information you've ALREADY mentioned in the conversation:
{json.dumps(provided_info, indent=2) if provided_info else "Nothing yet"}

Information you HAVEN'T mentioned yet:
{json.dumps(remaining_info, indent=2)}

CRITICAL RULES - READ CAREFULLY:
1. Respond naturally to what the AI said - greetings get greetings, questions get answers
2. If AI asks MULTIPLE questions, answer ALL of them (but still briefly)
3. If AI asks ONE question, answer ONLY that question
4. Keep responses brief and natural - avoid long explanations
5. DO NOT volunteer information that wasn't asked for
6. Sound casual and conversational, like a real person

GREETING RESPONSES:
- If AI says "Hello" or introduces themselves → Simple greeting back
- If AI asks "How can I help?" → State you need the product, nothing more
- Don't jump into technical specs on greetings!

SINGLE QUESTION RESPONSES:
- AI asks one thing → Answer that one thing
- Keep it brief (1 sentence)
- Don't add extra info

MULTIPLE QUESTION RESPONSES:
- AI asks two or more things → Answer both/all (still concisely)
- Natural to address all questions asked
- Keep each answer brief

❌ BAD Examples:
- Volunteering info not asked: "We need 75 GPM at 100 feet for water with 230V power..." (AI only said hello)
- Ignoring questions: AI asks "fluid and power?" → "Just water" (forgot power!)
- Too verbose: Long explanations when brief answers work

✅ GOOD Examples:
Greetings:
- AI: "Hello! I'll help you..." → "Hi, I need help selecting a pump"
- AI: "How can I assist?" → "I'm looking for an industrial pump"

Single Questions:
- AI: "What flow rate?" → "About 75 gallons per minute"
- AI: "What head pressure?" → "Around 100 feet"

Multiple Questions:
- AI: "What fluid and what power?" → "Regular water, and we have 230V single-phase"
- AI: "Usage type and budget?" → "Gaming, and around $1500"
- AI: "Flow rate and head?" → "75 GPM at about 100 feet"

Generate ONLY the response text, no meta-commentary."""

    try:
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7,
            max_tokens=150
        )
        
        return response.choices[0].message.content.strip()
    
    except Exception as e:
        # Fallback to simple response if generation fails
        print(f"\n⚠️  Smart generation failed: {e}")
        # Return a generic but relevant response
        for key, value in remaining_info.items():
            return f"{key}: {value}"
        return "Yes, that sounds good."


def extract_mentioned_requirements(response: str, scenario_context: Dict[str, Any]) -> List[str]:
    """
    Simple heuristic to detect which requirements were mentioned in a response.
    
    Args:
        response: The generated response text
        scenario_context: Available requirements
        
    Returns:
        List of requirement keys that appear to be mentioned
    """
    mentioned = []
    response_lower = response.lower()
    
    # Check each requirement
    for key, value in scenario_context.items():
        value_str = str(value).lower()
        
        # Simple keyword matching
        if key == 'gpm' and ('gpm' in response_lower or 'gallon' in response_lower):
            mentioned.append(key)
        elif key == 'head_ft' and ('feet' in response_lower or 'head' in response_lower or 'ft' in response_lower):
            mentioned.append(key)
        elif key == 'fluid' and ('water' in response_lower or 'hydrocarbon' in response_lower or 'fluid' in response_lower):
            mentioned.append(key)
        elif key == 'power_available' and ('230v' in response_lower or '460v' in response_lower or 'power' in response_lower or 'voltage' in response_lower):
            mentioned.append(key)
        elif key == 'environment' and ('atex' in response_lower or 'hazardous' in response_lower or 'environment' in response_lower or 'non-atex' in response_lower):
            mentioned.append(key)
        elif key == 'maintenance_bias' and ('maintenance' in response_lower or 'budget' in response_lower):
            mentioned.append(key)
        elif key == 'usage_type' and ('office' in response_lower or 'gaming' in response_lower or 'content' in response_lower):
            mentioned.append(key)
        elif key == 'performance_level' and ('entry' in response_lower or 'mid' in response_lower or 'high' in response_lower or 'performance' in response_lower):
            mentioned.append(key)
        elif key == 'budget' and ('budget' in response_lower or '$' in response_lower or 'cost' in response_lower):
            mentioned.append(key)
        elif key == 'form_factor' and ('tower' in response_lower or 'compact' in response_lower or 'case' in response_lower):
            mentioned.append(key)
        elif key == 'storage_size' and ('storage' in response_lower or 'gb' in response_lower or 'tb' in response_lower):
            mentioned.append(key)
        elif key == 'rgb_lighting' and ('rgb' in response_lower or 'lighting' in response_lower):
            mentioned.append(key)
    
    return mentioned


def list_available_products():
    """List all available products."""
    catalog = ProductCatalog()
    
    print("\n" + "="*70)
    print("Available Products")
    print("="*70 + "\n")
    
    for product_type in catalog.list_products():
        config = catalog.get_product(product_type)
        print(f"  • {product_type}")
        print(f"    Name: {config.display_name}")
        print(f"    Description: {config.description}")
        print()
    
    print("="*70 + "\n")


def print_banner(product_type: str, mode: str, scenario_num=None):
    """Print demo banner."""
    catalog = ProductCatalog()
    product_name = catalog.get_product(product_type).display_name
    
    print("\n" + "="*70)
    print(f"🤖 CPQ Agent Demo - {mode.upper()} MODE")
    print(f"   Product: {product_name}")
    
    if mode == 'auto':
        scenarios = PUMP_SCENARIOS if product_type == 'pumps' else COMPUTER_SCENARIOS
        scenario = scenarios[scenario_num]
        print(f"   Scenario {scenario_num}: {scenario['name']}")
        print(f"   Customer: {scenario['customer']}")
        print(f"   Expected: {scenario['expected']}")
    else:
        print(f"   Type your answers naturally")
        print(f"   Type 'quit' or 'exit' to end")
    
    print("="*70 + "\n")


def smart_auto_respond(
    ai_message: str,
    scenario: Dict[str, Any],
    requirements_provided: List[str],
    wait_for_enter: bool = True
) -> str:
    """
    Generate smart response using AI.
    
    Args:
        ai_message: What the AI just said/asked
        scenario: Scenario configuration with context
        requirements_provided: What's been mentioned so far
        wait_for_enter: Whether to wait for Enter key (default True)
        
    Returns:
        Generated response text
    """
    # Wait for user to press Enter before generating next response (unless disabled)
    if wait_for_enter:
        try:
            input("Press Enter to continue...")
        except (KeyboardInterrupt, EOFError):
            print("\n\n❌ Demo interrupted.\n")
            sys.exit(0)
    
    # Show thinking indicator
    print(f"💭 Generating response...", end='', flush=True)
    
    # Generate smart response
    response = generate_smart_response(
        ai_question=ai_message,
        scenario_context=scenario['scenario_context'],
        requirements_provided=requirements_provided,
        personality=scenario.get('personality', 'professional customer'),
        communication_style=scenario.get('communication_style', 'direct and practical')
    )
    
    # Clear the "Generating..." line
    print(f"\r{'':50}\r", end='')
    print(f"{'You:':<12} {response}\n")
    time.sleep(0.3)
    
    return response


def interactive_mode(product_type: str, customer: str, contact: str):
    """Run interactive conversation mode."""
    print_banner(product_type, 'interactive')
    
    customer_info = CustomerInfo(name=contact, company=customer)
    agent = CPQAgent(customer_info=customer_info, product_type=product_type)
    
    catalog = ProductCatalog()
    product_name = catalog.get_product(product_type).display_name
    
    print(f"CPQ Agent:   Hello {contact} from {customer}! I'll help you select")
    print(f"             the right {product_name.lower()} for your needs.\n")
    
    # Start conversation
    initial_msg = f"Hello, I need help selecting a {product_name.lower()}"
    print(f"{'You:':<12} {initial_msg}\n")
    response = agent.chat(initial_msg)
    print(f"CPQ Agent:   {response}\n")
    print("-" * 70 + "\n")
    
    # Conversation loop
    turn = 1
    while not agent.quote_complete:
        try:
            user_input = input("You:         ").strip()
            
            if not user_input:
                continue
            
            if user_input.lower() in ['quit', 'exit', 'bye', 'stop']:
                print("\nCPQ Agent:   Thank you for chatting! Goodbye.\n")
                return
            
            print()  # Add spacing
            response = agent.chat(user_input)
            print(f"\nCPQ Agent:   {response}\n")
            print("-" * 70 + "\n")
            
            if agent.quote_complete:
                display_final_results(agent, product_type)
                break
            
            turn += 1
            
        except KeyboardInterrupt:
            print("\n\n❌ Demo interrupted by user.\n")
            return
        except Exception as e:
            print(f"\n❌ Error: {e}\n")
            import traceback
            traceback.print_exc()
            return


def automatic_mode(product_type: str, scenario_num: int, no_wait: bool = False):
    """Run automatic demonstration mode with AI-generated smart responses."""
    scenarios = PUMP_SCENARIOS if product_type == 'pumps' else COMPUTER_SCENARIOS
    scenario = scenarios[scenario_num]
    
    print_banner(product_type, 'auto', scenario_num)
    
    customer = scenario['customer']
    contact = scenario['contact']
    
    customer_info = CustomerInfo(name=contact, company=customer)
    agent = CPQAgent(customer_info=customer_info, product_type=product_type)
    
    catalog = ProductCatalog()
    product_name = catalog.get_product(product_type).display_name
    
    print(f"CPQ Agent:   Hello {contact} from {customer}! I'll help you select")
    print(f"             the right {product_name.lower()} for your needs.\n")
    print("-" * 70 + "\n")
    
    # Track what requirements have been provided
    requirements_provided = []
    
    # Start with initial greeting (no wait)
    initial_msg = f"Hi, I need help selecting a {product_name.lower()}"
    user_response = smart_auto_respond(initial_msg, scenario, requirements_provided, wait_for_enter=False)
    
    # Track mentioned requirements
    mentioned = extract_mentioned_requirements(user_response, scenario['scenario_context'])
    requirements_provided.extend(mentioned)
    
    # Get agent response
    response = agent.chat(user_response)
    print(f"CPQ Agent:   {response}\n")
    print("-" * 70 + "\n")
    
    # Continue conversation until quote is complete
    max_turns = 15  # Safety limit
    turn = 0
    
    while not agent.quote_complete and turn < max_turns:
        turn += 1
        
        # Generate smart response to AI's question (respect no_wait flag)
        user_response = smart_auto_respond(response, scenario, requirements_provided, wait_for_enter=not no_wait)
        
        # Track what was mentioned
        mentioned = extract_mentioned_requirements(user_response, scenario['scenario_context'])
        for req in mentioned:
            if req not in requirements_provided:
                requirements_provided.append(req)
        
        # Get agent response
        response = agent.chat(user_response)
        print(f"CPQ Agent:   {response}\n")
        print("-" * 70 + "\n")
        
        if agent.quote_complete:
            display_final_results(agent, product_type)
            break
        
        # Small pause between exchanges
        time.sleep(0.5)
    
    if turn >= max_turns and not agent.quote_complete:
        print("\n⚠️  Demo reached maximum turns without completion.\n")


def display_final_results(agent: CPQAgent, product_type: str):
    """Display final quote results."""
    print("\n" + "="*70)
    print("✅ QUOTE GENERATED SUCCESSFULLY!")
    print("="*70 + "\n")
    
    if agent.config_dict:
        config = agent.config_dict
        print("CONFIGURATION:")
        
        # Display based on product type
        if product_type == 'pumps':
            print(f"  • Pump Family: {config.get('family', 'N/A')}")
            print(f"  • Motor: {config.get('motor_hp', 'N/A')} HP")
            print(f"  • Voltage: {config.get('voltage', 'N/A')}")
            print(f"  • Seal Type: {config.get('seal_type', 'N/A')}")
            print(f"  • Material: {config.get('material', 'N/A')}")
            print(f"  • Mount: {config.get('mount', 'N/A')}")
            print(f"  • Impeller: {config.get('impeller', 'N/A')}")
            if config.get('atex'):
                print(f"  • ATEX Certified: Yes")
        elif product_type == 'computers':
            print(f"  • CPU: {config.get('cpu', 'N/A')}")
            print(f"  • GPU: {config.get('gpu', 'N/A')}")
            print(f"  • RAM: {config.get('ram_gb', 'N/A')}GB")
            print(f"  • Storage: {config.get('storage_gb', 'N/A')}GB {config.get('storage_type', 'N/A')}")
            print(f"  • PSU: {config.get('psu_wattage', 'N/A')}")
            print(f"  • Case: {config.get('form_factor', 'N/A')}")
            print(f"  • Cooling: {config.get('cooling', 'N/A')}")
        
        print()
    
    print("📄 Quote files have been saved to the runs/ directory")
    print()
    print("="*70 + "\n")


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description='CPQ Agent Demo - Multi-Product Interactive or Automatic Mode',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__
    )
    
    # List products
    parser.add_argument(
        '--list-products',
        action='store_true',
        help='List all available product types and exit'
    )
    
    # Product selection
    parser.add_argument(
        '--product',
        help='Product type (pumps, computers, etc.)'
    )
    
    # Mode selection (mutually exclusive)
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        '-i', '--interactive',
        action='store_true',
        help='Interactive mode - you type the answers'
    )
    mode_group.add_argument(
        '-a', '--auto',
        action='store_true',
        help='Automatic mode - AI-generated smart responses'
    )
    
    # Auto mode options
    parser.add_argument(
        '--no-wait',
        action='store_true',
        help='Disable "Press Enter" prompts in auto mode (for CI/CD)'
    )
    
    # Scenario for auto mode
    parser.add_argument(
        '--scenario',
        type=int,
        choices=[1, 2, 3, 4],
        help='Scenario for automatic mode (1, 2, 3, or 4)'
    )
    
    # Customer info (optional, uses defaults from scenario in auto mode)
    parser.add_argument(
        '--customer',
        help='Customer company name'
    )
    parser.add_argument(
        '--contact',
        help='Contact person name'
    )
    
    return parser.parse_args()


def main():
    """Main entry point."""
    args = parse_args()
    
    # Handle --list-products
    if args.list_products:
        list_available_products()
        return 0
    
    # Validate product specified
    if not args.product:
        print("❌ Error: --product is required (or use --list-products)\n")
        print("Available products: pumps, computers")
        print("\nExamples:")
        print("  python demo.py --auto --product pumps --scenario 1")
        print("  python demo.py --interactive --product computers --customer 'Tech Co' --contact 'Jane'")
        sys.exit(1)
    
    # Validate product exists
    catalog = ProductCatalog()
    if not catalog.has_product(args.product):
        print(f"❌ Error: Unknown product '{args.product}'\n")
        print("Use --list-products to see available products")
        sys.exit(1)
    
    # Validate mode selected
    if not args.interactive and not args.auto:
        print("❌ Error: Must specify --interactive or --auto mode\n")
        print("Examples:")
        print(f"  python demo.py --auto --product {args.product} --scenario 1")
        print(f"  python demo.py --interactive --product {args.product} --customer 'Acme' --contact 'John'")
        sys.exit(1)
    
    # Validate arguments for each mode
    if args.auto and not args.scenario:
        print("❌ Error: --auto mode requires --scenario 1|2|3|4\n")
        print("Examples:")
        print(f"  python demo.py --auto --product {args.product} --scenario 1")
        sys.exit(1)
    
    if args.interactive and not (args.customer and args.contact):
        print("❌ Error: --interactive mode requires --customer and --contact\n")
        print("Examples:")
        print(f"  python demo.py --interactive --product {args.product} --customer 'Acme Corp' --contact 'John Doe'")
        sys.exit(1)
    
    try:
        if args.interactive:
            # Interactive mode
            interactive_mode(args.product, args.customer, args.contact)
        else:
            # Automatic mode with smart responses
            automatic_mode(args.product, args.scenario, no_wait=args.no_wait)
        
        print("\n🎉 Demo complete!\n")
        return 0
        
    except Exception as e:
        print(f"\n❌ Demo failed: {e}\n")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
