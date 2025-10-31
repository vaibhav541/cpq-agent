#!/usr/bin/env python3
"""
CPQ Agent Demo - Temporal Workflow Execution

This script demonstrates running CPQ quotes through Temporal workflows
for durable execution with automatic retries and state management.

Prerequisites:
    1. Start Temporal server: temporal server start-dev
    2. Start worker: python src/workflows/worker.py
    3. Run this script with chosen mode

Usage:
    # Quick mode - pre-filled requirements (no conversation)
    python demo_temporal.py --quick --product pumps --scenario 1
    
    # Auto mode - AI-generated conversation
    python demo_temporal.py --auto --product pumps --scenario 1 [--no-wait]
    
    # Interactive mode - you type responses
    python demo_temporal.py --interactive --product pumps --customer "Acme" --contact "John"
    
    # List available scenarios
    python demo_temporal.py --list-scenarios --product pumps
"""

import sys
import os
import asyncio
import argparse
from pathlib import Path
from datetime import timedelta
from typing import Dict, Any, List
import time
import json
from dotenv import load_dotenv
from openai import OpenAI

# Load environment variables
load_dotenv()

# Add project to path
sys.path.insert(0, str(Path(__file__).parent))

from temporalio.client import Client
from src.workflows.quote_workflow import QuoteWorkflow


# Reuse scenario data from demo.py
PUMP_SCENARIOS = {
    1: {
        'name': 'Small, Budget Pump',
        'customer': 'Budget Industries',
        'contact': 'Alice Smith',
        'requirements': {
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
        'requirements': {
            'gpm': 75,
            'head_ft': 100,
            'fluid': 'water',
            'power_available': '460V_3ph',
            'environment': 'non-ATEX',
            'material_pref': None,
            'maintenance_bias': 'low maintenance'
        },
        'expected': 'P100, 5HP, 460V_3ph, Mechanical, CastIron - Net: $1,908'
    },
    3: {
        'name': 'ATEX Environment',
        'customer': 'Petrochemical Corp',
        'contact': 'Carol Davis',
        'requirements': {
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
        'requirements': {
            'gpm': 75,
            'head_ft': 100,
            'fluid': 'water',
            'power_available': '230V_1ph',
            'environment': 'non-ATEX',
            'maintenance_bias': 'budget'
        },
        'expected': 'Conflict: 230V insufficient for 5HP'
    }
}


COMPUTER_SCENARIOS = {
    1: {
        'name': 'Budget Office Computer',
        'customer': 'Small Business Inc',
        'contact': 'Emily White',
        'requirements': {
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
        'requirements': {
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
        'requirements': {
            'usage_type': 'content',
            'performance_level': 'high',
            'budget': 3500,
            'form_factor': 'tower',
            'storage_size': 2000,
            'rgb_lighting': 'no'
        },
        'expected': 'Ryzen 9 7950X, RTX 4080, 64GB RAM - Net: ~$2,880'
    }
}


# Smart response generation for auto mode (from demo.py)
PUMP_SCENARIOS_AUTO = {
    1: {
        **PUMP_SCENARIOS[1],
        'personality': 'cost-conscious small business owner',
        'communication_style': 'direct and practical',
        'scenario_context': PUMP_SCENARIOS[1]['requirements']
    },
    2: {
        **PUMP_SCENARIOS[2],
        'personality': 'quality-focused operations manager',
        'communication_style': 'professional and detail-oriented',
        'scenario_context': PUMP_SCENARIOS[2]['requirements']
    },
    3: {
        **PUMP_SCENARIOS[3],
        'personality': 'safety-conscious petrochemical engineer',
        'communication_style': 'technical and thorough',
        'scenario_context': PUMP_SCENARIOS[3]['requirements']
    },
    4: {
        **PUMP_SCENARIOS[4],
        'personality': 'constrained infrastructure manager',
        'communication_style': 'budget-focused and practical',
        'scenario_context': PUMP_SCENARIOS[4]['requirements']
    }
}

COMPUTER_SCENARIOS_AUTO = {
    1: {
        **COMPUTER_SCENARIOS[1],
        'personality': 'practical small business owner',
        'communication_style': 'straightforward and budget-conscious',
        'scenario_context': COMPUTER_SCENARIOS[1]['requirements']
    },
    2: {
        **COMPUTER_SCENARIOS[2],
        'personality': 'enthusiastic gamer on budget',
        'communication_style': 'excited and detail-oriented about gaming',
        'scenario_context': COMPUTER_SCENARIOS[2]['requirements']
    },
    3: {
        **COMPUTER_SCENARIOS[3],
        'personality': 'professional creative demanding performance',
        'communication_style': 'technical and performance-focused',
        'scenario_context': COMPUTER_SCENARIOS[3]['requirements']
    }
}


def generate_smart_response(
    ai_question: str,
    scenario_context: Dict[str, Any],
    requirements_provided: List[str],
    personality: str,
    communication_style: str
) -> str:
    """Generate natural, contextual response using GPT."""
    client = OpenAI(api_key=os.getenv('OPENAI_API_KEY'))
    
    provided_info = {k: scenario_context[k] for k in requirements_provided if k in scenario_context}
    remaining_info = {k: v for k, v in scenario_context.items() if k not in requirements_provided}
    
    prompt = f"""You are roleplaying as a {personality} with {communication_style} communication style.

The AI assistant just said: "{ai_question}"

Your full requirements: {json.dumps(scenario_context, indent=2)}
Already mentioned: {json.dumps(provided_info, indent=2) if provided_info else "Nothing yet"}
Not mentioned yet: {json.dumps(remaining_info, indent=2)}

RULES:
1. Respond naturally - greetings get greetings, questions get answers
2. Answer ALL questions asked (but briefly)
3. Keep responses brief and conversational
4. DO NOT volunteer information not asked for

Generate ONLY the response text."""

    try:
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7,
            max_tokens=150
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        print(f"\n⚠️  Smart generation failed: {e}")
        for key, value in remaining_info.items():
            return f"{key}: {value}"
        return "Yes, that sounds good."


def extract_mentioned_requirements(response: str, scenario_context: Dict[str, Any]) -> List[str]:
    """Detect which requirements were mentioned in a response."""
    mentioned = []
    response_lower = response.lower()
    
    for key in scenario_context.keys():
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


def run_conversation_auto(product_type: str, scenario_num: int, no_wait: bool = False) -> Dict[str, Any]:
    """Run auto conversation and return requirements."""
    from src.agent.cpq_agent import CPQAgent
    from src.models.schemas import CustomerInfo
    
    scenarios = PUMP_SCENARIOS_AUTO if product_type == 'pumps' else COMPUTER_SCENARIOS_AUTO
    scenario = scenarios[scenario_num]
    
    print("🤖 Running AI-generated conversation...\n")
    
    customer_info = CustomerInfo(name=scenario['contact'], company=scenario['customer'])
    agent = CPQAgent(customer_info=customer_info, product_type=product_type)
    
    requirements_provided = []
    
    # Initial greeting
    initial_msg = f"Hi, I need help selecting a {product_type[:-1]}"
    print(f"You: {initial_msg}\n")
    response = agent.chat(initial_msg)
    print(f"Agent: {response}\n")
    print("-" * 70 + "\n")
    
    # Continue until complete
    max_turns = 15
    turn = 0
    
    while not agent.quote_complete and turn < max_turns:
        turn += 1
        
        if not no_wait:
            try:
                input("Press Enter to continue...")
            except (KeyboardInterrupt, EOFError):
                print("\n\n❌ Conversation interrupted.\n")
                sys.exit(0)
        
        print(f"💭 Generating response...", end='', flush=True)
        user_response = generate_smart_response(
            response, scenario['scenario_context'], requirements_provided,
            scenario['personality'], scenario['communication_style']
        )
        print(f"\r{'':50}\r", end='')
        print(f"You: {user_response}\n")
        time.sleep(0.3)
        
        mentioned = extract_mentioned_requirements(user_response, scenario['scenario_context'])
        requirements_provided.extend([r for r in mentioned if r not in requirements_provided])
        
        response = agent.chat(user_response)
        print(f"Agent: {response}\n")
        print("-" * 70 + "\n")
        
        if agent.quote_complete:
            break
        
        time.sleep(0.5)
    
    print("✅ Conversation complete! Requirements collected.\n")
    return agent.requirements_dict


def run_conversation_interactive(product_type: str, customer: str, contact: str) -> Dict[str, Any]:
    """Run interactive conversation and return requirements."""
    from src.agent.cpq_agent import CPQAgent
    from src.models.schemas import CustomerInfo
    
    print("🤖 Starting interactive conversation...\n")
    
    customer_info = CustomerInfo(name=contact, company=customer)
    agent = CPQAgent(customer_info=customer_info, product_type=product_type)
    
    print(f"Agent: Hello {contact}! I'll help you select the right {product_type[:-1]} for your needs.\n")
    print("-" * 70 + "\n")
    
    # Initial message
    initial_msg = f"Hi, I need help selecting a {product_type[:-1]}"
    print(f"You: {initial_msg}\n")
    response = agent.chat(initial_msg)
    print(f"Agent: {response}\n")
    print("-" * 70 + "\n")
    
    # Conversation loop
    turn = 1
    while not agent.quote_complete:
        try:
            user_input = input("You: ").strip()
            
            if not user_input:
                continue
            
            if user_input.lower() in ['quit', 'exit', 'bye', 'stop']:
                print("\nAgent: Thank you! Goodbye.\n")
                sys.exit(0)
            
            print()
            response = agent.chat(user_input)
            print(f"\nAgent: {response}\n")
            print("-" * 70 + "\n")
            
            if agent.quote_complete:
                break
            
            turn += 1
            
        except KeyboardInterrupt:
            print("\n\n❌ Conversation interrupted.\n")
            sys.exit(0)
    
    print("✅ Conversation complete! Requirements collected.\n")
    return agent.requirements_dict


def print_banner(product_type: str, mode: str, scenario_num: int = None, customer: str = None):
    """Print demo banner."""
    print("\n" + "="*70)
    print("🔄 CPQ Agent - TEMPORAL WORKFLOW MODE")
    print(f"   Product: {product_type.title()}")
    print(f"   Mode: {mode.upper()}")
    
    if mode == 'quick' and scenario_num:
        scenarios = PUMP_SCENARIOS if product_type == 'pumps' else COMPUTER_SCENARIOS
        scenario = scenarios[scenario_num]
        print(f"   Scenario {scenario_num}: {scenario['name']}")
        print(f"   Customer: {scenario['customer']}")
        print(f"   Expected: {scenario['expected']}")
    elif mode in ['auto', 'interactive']:
        if scenario_num:
            scenarios = PUMP_SCENARIOS if product_type == 'pumps' else COMPUTER_SCENARIOS
            scenario = scenarios[scenario_num]
            print(f"   Scenario {scenario_num}: {scenario['name']}")
            print(f"   Expected: {scenario['expected']}")
        elif customer:
            print(f"   Customer: {customer}")
    
    print("="*70 + "\n")


def list_scenarios(product_type: str):
    """List available scenarios for a product."""
    scenarios = PUMP_SCENARIOS if product_type == 'pumps' else COMPUTER_SCENARIOS
    
    print("\n" + "="*70)
    print(f"Available Scenarios - {product_type.title()}")
    print("="*70 + "\n")
    
    for num, scenario in scenarios.items():
        print(f"  {num}. {scenario['name']}")
        print(f"     Customer: {scenario['customer']}")
        print(f"     Expected: {scenario['expected']}")
        print()
    
    print("="*70 + "\n")


def display_results(result: Dict[str, Any], product_type: str):
    """Display workflow execution results."""
    print("WORKFLOW RESULTS:")
    print(f"  Workflow ID: {result.get('workflow_id', 'N/A')}\n")
    
    # Display configuration
    if result.get('configuration'):
        config = result['configuration']
        print("CONFIGURATION:")
        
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
            print(f"  • PSU: {config.get('psu_wattage', 'N/A')}W")
            print(f"  • Case: {config.get('form_factor', 'N/A')}")
        
        print()
    
    # Display pricing
    if result.get('pricing'):
        pricing = result['pricing']
        print("PRICING:")
        print(f"  • List Price: ${pricing.get('list_total', 0):,.2f}")
        print(f"  • Discount: {pricing.get('discount_pct', 0)}%")
        print(f"  • Net Price: ${pricing.get('net_total', 0):,.2f}\n")
    
    # Display file paths
    if result.get('canvas_paths'):
        paths = result['canvas_paths']
        print("QUOTE FILES:")
        print(f"  • JSON: {paths.get('json', 'N/A')}")
        print(f"  • Markdown: {paths.get('markdown', 'N/A')}\n")
    
    print("="*70 + "\n")


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description='CPQ Agent - Temporal Workflow Demo',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__
    )
    
    parser.add_argument(
        '--product',
        required=True,
        choices=['pumps', 'computers'],
        help='Product type'
    )
    
    # Mode selection (mutually exclusive)
    mode_group = parser.add_mutually_exclusive_group(required=True)
    mode_group.add_argument(
        '--quick',
        action='store_true',
        help='Quick mode - pre-filled requirements (no conversation)'
    )
    mode_group.add_argument(
        '--auto',
        action='store_true',
        help='Auto mode - AI-generated conversation before workflow'
    )
    mode_group.add_argument(
        '--interactive',
        action='store_true',
        help='Interactive mode - you type responses before workflow'
    )
    mode_group.add_argument(
        '--list-scenarios',
        action='store_true',
        help='List available scenarios and exit'
    )
    
    parser.add_argument(
        '--scenario',
        type=int,
        help='Scenario number (required for --quick and --auto)'
    )
    
    parser.add_argument(
        '--customer',
        help='Customer company name (required for --interactive)'
    )
    
    parser.add_argument(
        '--contact',
        help='Contact person name (required for --interactive)'
    )
    
    parser.add_argument(
        '--no-wait',
        action='store_true',
        help='Disable "Press Enter" prompts in auto mode (for CI/CD)'
    )
    
    return parser.parse_args()


async def run_workflow_with_requirements(
    product_type: str,
    customer_name: str,
    customer_company: str,
    requirements: Dict[str, Any],
    mode: str,
    scenario_num: int = None
):
    """Run Temporal workflow with provided requirements."""
    workflow_id = f"quote-{product_type}-{mode}-{int(time.time())}"
    
    initial_state = {
        'workflow_id': workflow_id,
        'product_type': product_type,
        'customer': {
            'name': customer_name,
            'company': customer_company
        },
        'requirements': requirements
    }
    
    print("📋 Starting Temporal Workflow:")
    print(f"   Workflow ID: {workflow_id}")
    print(f"   Customer: {customer_name} from {customer_company}")
    print(f"   Requirements: {len(requirements)} fields\n")
    
    try:
        print("🔌 Connecting to Temporal server at localhost:7233...")
        client = await Client.connect("localhost:7233")
        print("✅ Connected!\n")
        
        print("🚀 Starting QuoteWorkflow...")
        handle = await client.start_workflow(
            QuoteWorkflow.run,
            initial_state,
            id=workflow_id,
            task_queue="cpq-agents",
            execution_timeout=timedelta(minutes=10)
        )
        
        print(f"✅ Workflow started: {handle.id}\n")
        print("⏳ Executing workflow activities...")
        print("   → Step 1: Collecting requirements")
        print("   → Step 2: Selecting configuration")
        print("   → Step 3: Validating configuration")
        print("   → Step 4: Generating BOM and pricing")
        print("   → Step 5: Generating canvas")
        print("   → Step 6: Persisting quote files\n")
        
        result = await handle.result()
        
        print("\n" + "="*70)
        print("✅ WORKFLOW COMPLETED SUCCESSFULLY!")
        print("="*70 + "\n")
        
        display_results(result, product_type)
        
    except Exception as e:
        print("\n" + "="*70)
        print("❌ WORKFLOW FAILED")
        print("="*70)
        print(f"\nError: {e}\n")
        print("Troubleshooting:")
        print("  1. Is Temporal server running? → temporal server start-dev")
        print("  2. Is the worker running? → python src/workflows/worker.py")
        print()
        raise


def main():
    """Main entry point."""
    args = parse_args()
    
    # List scenarios
    if args.list_scenarios:
        list_scenarios(args.product)
        return 0
    
    # Determine mode
    if args.quick:
        mode = 'quick'
    elif args.auto:
        mode = 'auto'
    elif args.interactive:
        mode = 'interactive'
    else:
        print("❌ Error: Must specify --quick, --auto, or --interactive\n")
        return 1
    
    # Validate arguments for each mode
    if mode in ['quick', 'auto']:
        if not args.scenario:
            print(f"❌ Error: --{mode} mode requires --scenario\n")
            print(f"Example: python demo_temporal.py --{mode} --product {args.product} --scenario 1")
            return 1
        
        scenarios = PUMP_SCENARIOS if args.product == 'pumps' else COMPUTER_SCENARIOS
        if args.scenario not in scenarios:
            print(f"❌ Error: Invalid scenario {args.scenario} for {args.product}\n")
            print(f"Use --list-scenarios --product {args.product} to see available scenarios")
            return 1
    
    elif mode == 'interactive':
        if not (args.customer and args.contact):
            print("❌ Error: --interactive mode requires --customer and --contact\n")
            print(f"Example: python demo_temporal.py --interactive --product {args.product} --customer 'Acme Corp' --contact 'John Doe'")
            return 1
    
    try:
        print_banner(args.product, mode, args.scenario, args.customer)
        
        # Execute based on mode
        if mode == 'quick':
            # Quick mode - use pre-filled requirements
            scenarios = PUMP_SCENARIOS if args.product == 'pumps' else COMPUTER_SCENARIOS
            scenario = scenarios[args.scenario]
            requirements = scenario['requirements']
            customer_name = scenario['contact']
            customer_company = scenario['customer']
            
        elif mode == 'auto':
            # Auto mode - AI conversation then workflow
            requirements = run_conversation_auto(args.product, args.scenario, args.no_wait)
            scenarios = PUMP_SCENARIOS if args.product == 'pumps' else COMPUTER_SCENARIOS
            scenario = scenarios[args.scenario]
            customer_name = scenario['contact']
            customer_company = scenario['customer']
            
        elif mode == 'interactive':
            # Interactive mode - user conversation then workflow
            requirements = run_conversation_interactive(args.product, args.customer, args.contact)
            customer_name = args.contact
            customer_company = args.customer
        
        # Run workflow with collected requirements
        asyncio.run(run_workflow_with_requirements(
            args.product,
            customer_name,
            customer_company,
            requirements,
            mode,
            args.scenario if mode != 'interactive' else None
        ))
        
        print("🎉 Demo complete!\n")
        return 0
        
    except KeyboardInterrupt:
        print("\n\n❌ Demo interrupted by user.\n")
        return 1
    except Exception as e:
        print(f"\n❌ Demo failed: {e}\n")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
