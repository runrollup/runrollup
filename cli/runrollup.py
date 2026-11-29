#!/usr/bin/env python3
"""
RunRollup CLI — Cross-Client GitHub Actions Cost Allocation
Local-only processing, zero network calls, stdlib only
"""

import sys
import csv
import argparse
import hashlib
from pathlib import Path
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime
from collections import defaultdict
from typing import Dict, List, Tuple, Optional


# GitHub Actions pricing (as of 2026, verify current rates)
PRICING = {
    'Linux': Decimal('0.008'),    # per minute
    'Windows': Decimal('0.016'),  # per minute
    'macOS': Decimal('0.08'),     # per minute
}

# Included minutes by plan (monthly)
INCLUDED_MINUTES = {
    'free': 2000,
    'team': 3000,
    'enterprise': 50000,
}


def parse_github_usage_csv(file_path: Path) -> List[Dict]:
    """Parse GitHub billing usage export CSV."""
    rows = []
    with open(file_path, 'r', encoding='utf-8') as f:
        # Handle potential extra quotes in GitHub exports (see known issue)
        reader = csv.DictReader(f)
        for row in reader:
            # Clean any extra quotes from field names and values
            clean_row = {k.strip('\'"'): v.strip('\'"') for k, v in row.items()}
            rows.append(clean_row)
    return rows


def parse_runner_invoice_csv(file_path: Path) -> List[Dict]:
    """Parse external runner vendor invoice CSV."""
    rows = []
    with open(file_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append(row)
    return rows


def infer_client_from_usage(row: Dict) -> Optional[str]:
    """Infer client identifier from repository field."""
    repo = row.get('Repository', '')
    if '/' in repo:
        org = repo.split('/')[0]
        return org
    return None


def allocate_costs(
    usage_files: List[Path],
    runner_invoice_file: Optional[Path],
    plan: str,
    output_file: Path
) -> Tuple[Dict, List[str]]:
    """
    Allocate GitHub Actions costs across clients.
    
    Returns:
        (allocation_summary, warnings)
    """
    warnings = []
    
    # Validate plan
    if plan not in INCLUDED_MINUTES:
        raise ValueError(f"Unknown plan '{plan}'. Valid plans: {list(INCLUDED_MINUTES.keys())}")
    
    included_mins = INCLUDED_MINUTES[plan]
    
    # Aggregate usage by client and OS
    client_usage = defaultdict(lambda: defaultdict(int))
    all_usage_rows = []
    
    for usage_file in usage_files:
        rows = parse_github_usage_csv(usage_file)
        for row in rows:
            client = infer_client_from_usage(row)
            if not client:
                warnings.append(f"Could not infer client from repository '{row.get('Repository')}' — row skipped")
                continue
            
            os_type = row.get('OS', 'Linux')
            quantity = int(row.get('Quantity', 0))
            
            client_usage[client][os_type] += quantity
            all_usage_rows.append({
                'client': client,
                'os': os_type,
                'minutes': quantity,
                'repository': row.get('Repository', ''),
                'workflow': row.get('Workflow', ''),
                'date': row.get('Date', ''),
            })
    
    # Parse external runner invoice if provided
    external_costs = defaultdict(Decimal)
    if runner_invoice_file:
        invoice_rows = parse_runner_invoice_csv(runner_invoice_file)
        for row in invoice_rows:
            client = row.get('Client', '').strip()
            if not client:
                warnings.append(f"External invoice row missing 'Client' field — row skipped")
                continue
            cost = Decimal(row.get('Total Cost', '0'))
            external_costs[client] += cost
    
    # Allocate costs with included-minutes allowance
    allocation = {}
    total_minutes_all_clients = sum(
        sum(os_mins.values()) for os_mins in client_usage.values()
    )
    
    # Distribute included minutes proportionally across clients
    for client, os_minutes in client_usage.items():
        client_total_mins = sum(os_minutes.values())
        client_portion = Decimal(client_total_mins) / Decimal(total_minutes_all_clients) if total_minutes_all_clients > 0 else Decimal(0)
        client_included_mins = int(client_portion * Decimal(included_mins))
        
        # Calculate billable minutes per OS
        remaining_allowance = client_included_mins
        billable = {}
        
        for os_type, mins in os_minutes.items():
            if remaining_allowance > 0:
                free_mins = min(mins, remaining_allowance)
                billable_mins = mins - free_mins
                remaining_allowance -= free_mins
            else:
                billable_mins = mins
            
            billable[os_type] = billable_mins
        
        # Calculate GitHub Actions cost
        github_cost = Decimal(0)
        for os_type, mins in billable.items():
            rate = PRICING.get(os_type, PRICING['Linux'])
            github_cost += Decimal(mins) * rate
        
        # Add external runner costs
        external_cost = external_costs.get(client, Decimal(0))
        total_cost = github_cost + external_cost
        
        allocation[client] = {
            'total_minutes': client_total_mins,
            'included_minutes': client_included_mins,
            'billable_minutes': sum(billable.values()),
            'github_cost': github_cost,
            'external_cost': external_cost,
            'total_cost': total_cost,
            'os_breakdown': dict(os_minutes),
        }
    
    # Write allocation CSV
    write_allocation_csv(allocation, output_file)
    
    # Write markdown summary
    summary_file = output_file.with_suffix('.md')
    write_markdown_summary(allocation, plan, included_mins, summary_file)
    
    return allocation, warnings


def write_allocation_csv(allocation: Dict, output_file: Path):
    """Write per-client allocation to CSV."""
    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow([
            'Client',
            'Total Minutes',
            'Included Minutes',
            'Billable Minutes',
            'GitHub Actions Cost (USD)',
            'External Runner Cost (USD)',
            'Total Cost (USD)',
        ])
        
        for client, data in sorted(allocation.items()):
            writer.writerow([
                client,
                data['total_minutes'],
                data['included_minutes'],
                data['billable_minutes'],
                f"{data['github_cost']:.2f}",
                f"{data['external_cost']:.2f}",
                f"{data['total_cost']:.2f}",
            ])


def write_markdown_summary(allocation: Dict, plan: str, included_mins: int, output_file: Path):
    """Write human-readable markdown summary."""
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("# RunRollup Cost Allocation Report\n\n")
        f.write(f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S UTC')}\n\n")
        f.write(f"**Plan:** {plan.upper()} ({included_mins:,} included minutes/month)\n\n")
        f.write("---\n\n")
        
        f.write("## Per-Client Allocation\n\n")
        for client, data in sorted(allocation.items()):
            f.write(f"### {client}\n\n")
            f.write(f"- **Total Minutes:** {data['total_minutes']:,}\n")
            f.write(f"- **Included Minutes (allocated):** {data['included_minutes']:,}\n")
            f.write(f"- **Billable Minutes:** {data['billable_minutes']:,}\n")
            f.write(f"- **GitHub Actions Cost:** ${data['github_cost']:.2f}\n")
            if data['external_cost'] > 0:
                f.write(f"- **External Runner Cost:** ${data['external_cost']:.2f}\n")
            f.write(f"- **Total Cost:** ${data['total_cost']:.2f}\n\n")
            
            f.write("**OS Breakdown:**\n")
            for os_type, mins in sorted(data['os_breakdown'].items()):
                f.write(f"  - {os_type}: {mins:,} minutes\n")
            f.write("\n")
        
        f.write("---\n\n")
        total_cost = sum(d['total_cost'] for d in allocation.values())
        f.write(f"**Grand Total:** ${total_cost:.2f}\n")


def main():
    parser = argparse.ArgumentParser(
        description='RunRollup — Cross-client GitHub Actions cost allocation',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Basic allocation for two clients
  python3 runrollup.py --usage client-a.csv client-b.csv --plan team --output allocation.csv

  # With external runner invoice
  python3 runrollup.py --usage client-a.csv client-b.csv \\
    --runner-invoice external-invoice.csv --plan team --output allocation.csv
        """
    )
    
    parser.add_argument(
        '--usage',
        nargs='+',
        required=True,
        type=Path,
        help='GitHub usage export CSV files (one or more)',
    )
    
    parser.add_argument(
        '--runner-invoice',
        type=Path,
        help='External runner vendor invoice CSV (optional)',
    )
    
    parser.add_argument(
        '--plan',
        choices=['free', 'team', 'enterprise'],
        default='team',
        help='GitHub plan (determines included minutes)',
    )
    
    parser.add_argument(
        '--output',
        type=Path,
        required=True,
        help='Output CSV file path',
    )
    
    args = parser.parse_args()
    
    # Validate input files exist
    for f in args.usage:
        if not f.exists():
            print(f"ERROR: Usage file not found: {f}", file=sys.stderr)
            sys.exit(1)
    
    if args.runner_invoice and not args.runner_invoice.exists():
        print(f"ERROR: Runner invoice file not found: {args.runner_invoice}", file=sys.stderr)
        sys.exit(1)
    
    try:
        allocation, warnings = allocate_costs(
            args.usage,
            args.runner_invoice,
            args.plan,
            args.output,
        )
        
        if warnings:
            print("WARNINGS:", file=sys.stderr)
            for w in warnings:
                print(f"  - {w}", file=sys.stderr)
        
        print(f"✓ Allocation complete")
        print(f"  CSV: {args.output}")
        print(f"  Summary: {args.output.with_suffix('.md')}")
        print(f"  Clients: {len(allocation)}")
        
        total_cost = sum(d['total_cost'] for d in allocation.values())
        print(f"  Total cost: ${total_cost:.2f}")
        
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
