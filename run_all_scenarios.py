#!/usr/bin/env python3
"""
Run all CPQ scenarios for all products in automated mode.

This script runs comprehensive tests across all products and scenarios,
generating a detailed summary report.

Usage:
    # Run all scenarios with no prompts (fully automated)
    python run_all_scenarios.py
    
    # Run specific product only
    python run_all_scenarios.py --product pumps
    
    # Run specific scenario only
    python run_all_scenarios.py --product pumps --scenario 2
    
    # Verbose mode (show AI conversation)
    python run_all_scenarios.py --verbose
"""

import sys
import subprocess
import time
import argparse
from pathlib import Path
from typing import Dict, List, Tuple
import json

# Product and scenario configuration
PRODUCTS = {
    'pumps': {
        'name': 'Industrial Pumps',
        'scenarios': [1, 2, 3, 4]
    },
    'computers': {
        'name': 'Computer Systems',
        'scenarios': [1, 2, 3, 4]
    }
}


class ScenarioResult:
    """Container for scenario execution results."""
    def __init__(self, product: str, scenario: int):
        self.product = product
        self.scenario = scenario
        self.success = False
        self.duration = 0.0
        self.net_price = None
        self.error = None
        self.output = ""
    
    def __str__(self):
        status = "✅ PASSED" if self.success else "❌ FAILED"
        price_str = f"${self.net_price:,.0f}" if self.net_price else "N/A"
        return f"{status} - Quote: {price_str} in {self.duration:.1f}s"


def run_scenario(
    product: str,
    scenario_num: int,
    verbose: bool = False
) -> ScenarioResult:
    """
    Run a single scenario with streaming output.
    
    Args:
        product: Product type (e.g., 'pumps', 'computers')
        scenario_num: Scenario number (1-4)
        verbose: Show detailed output (not used, always shows output now)
        
    Returns:
        ScenarioResult with execution details
    """
    result = ScenarioResult(product, scenario_num)
    
    # Build command
    cmd = [
        sys.executable,  # Use same Python interpreter
        'demo.py',
        '--auto',
        '--product', product,
        '--scenario', str(scenario_num),
        '--no-wait'  # Critical: no prompts
    ]
    
    try:
        start_time = time.time()
        
        # Run subprocess with streaming output (no capture)
        process = subprocess.run(
            cmd,
            timeout=120  # 2 minute timeout
        )
        
        result.duration = time.time() - start_time
        
        # Check if successful based on exit code
        if process.returncode == 0:
            result.success = True
            # Note: We can't extract price from output since we're not capturing it
            # But we can indicate success
        else:
            result.success = False
            result.error = f"Exit code: {process.returncode}"
        
    except subprocess.TimeoutExpired:
        result.success = False
        result.error = "Timeout (>120s)"
        result.duration = 120.0
    except Exception as e:
        result.success = False
        result.error = str(e)
    
    return result


def print_progress_bar(current: int, total: int, result: ScenarioResult = None):
    """Print progress bar with optional result."""
    percentage = (current / total) * 100
    filled = int(percentage / 2)  # 50 chars max
    bar = '█' * filled + '░' * (50 - filled)
    
    status = ""
    if result:
        status = f" - {result}"
    
    print(f"\r[{current}/{total}] {bar} {percentage:.0f}%{status}", end='', flush=True)
    if current == total:
        print()  # New line when complete


def print_summary(results: List[ScenarioResult]):
    """Print execution summary with statistics."""
    total = len(results)
    passed = sum(1 for r in results if r.success)
    failed = total - passed
    success_rate = (passed / total * 100) if total > 0 else 0
    avg_time = sum(r.duration for r in results) / total if total > 0 else 0
    total_time = sum(r.duration for r in results)
    
    print("\n" + "="*80)
    print("📊 EXECUTION SUMMARY")
    print("="*80 + "\n")
    
    print(f"Total Scenarios:  {total}")
    print(f"Passed:          {passed} ✅")
    print(f"Failed:          {failed} ❌")
    print(f"Success Rate:    {success_rate:.0f}%\n")
    
    print(f"Average Time:    {avg_time:.1f}s per scenario")
    print(f"Total Time:      {total_time:.1f}s ({total_time/60:.1f}m)\n")
    
    # Show failed scenarios if any
    failed_results = [r for r in results if not r.success]
    if failed_results:
        print("❌ FAILED SCENARIOS:")
        for r in failed_results:
            print(f"   • {r.product} - Scenario {r.scenario}: {r.error}")
        print()
    else:
        print("All scenarios passed successfully! 🎉\n")
    
    # Price statistics
    successful_prices = [r.net_price for r in results if r.success and r.net_price]
    if successful_prices:
        print(f"Price Range:     ${min(successful_prices):,.0f} - ${max(successful_prices):,.0f}")
        print(f"Average Price:   ${sum(successful_prices)/len(successful_prices):,.0f}\n")
    
    print("Quotes saved to: runs/quotes/")
    print("Logs saved to:   runs/logs/\n")
    
    print("="*80 + "\n")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='Run all CPQ scenarios in automated mode',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__
    )
    
    parser.add_argument(
        '--product',
        choices=['pumps', 'computers'],
        help='Run only specific product (default: all products)'
    )
    
    parser.add_argument(
        '--scenario',
        type=int,
        choices=[1, 2, 3, 4],
        help='Run only specific scenario (default: all scenarios)'
    )
    
    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='Show detailed output including AI conversations'
    )
    
    args = parser.parse_args()
    
    # Determine which products and scenarios to run
    products_to_run = [args.product] if args.product else list(PRODUCTS.keys())
    
    # Build test matrix
    test_matrix = []
    for product in products_to_run:
        scenarios = [args.scenario] if args.scenario else PRODUCTS[product]['scenarios']
        for scenario in scenarios:
            test_matrix.append((product, scenario))
    
    total_tests = len(test_matrix)
    
    # Print header
    print("\n" + "="*80)
    print("🤖 CPQ Agent - Automated Scenario Runner")
    print(f"   Mode: Fully Automated (--no-wait)")
    if args.product:
        print(f"   Product: {PRODUCTS[args.product]['name']}")
    else:
        print(f"   Products: All ({', '.join(products_to_run)})")
    if args.scenario:
        print(f"   Scenario: {args.scenario}")
    else:
        print(f"   Scenarios: All (1-4)")
    print(f"   Total Tests: {total_tests}")
    print("="*80 + "\n")
    
    # Run all scenarios
    results = []
    for i, (product, scenario) in enumerate(test_matrix, 1):
        product_name = PRODUCTS[product]['name']
        
        # Print scenario header
        print(f"\n{'='*80}")
        print(f"[{i}/{total_tests}] {product.upper()} - SCENARIO {scenario}")
        print(f"     {product_name}")
        print('='*80 + "\n")
        
        result = run_scenario(product, scenario, verbose=args.verbose)
        results.append(result)
        
        # Print scenario completion
        print(f"\n{'='*80}")
        print(f"SCENARIO {i}/{total_tests} COMPLETE: {result}")
        print(f"Duration: {result.duration:.1f}s")
        print('='*80 + "\n")
    
    # Print summary
    print_summary(results)
    
    # Exit with appropriate code
    failed_count = sum(1 for r in results if not r.success)
    return 0 if failed_count == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
