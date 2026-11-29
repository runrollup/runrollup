#!/usr/bin/env python3
"""
Unit tests for runrollup.py CLI
"""

import unittest
import tempfile
import csv
from pathlib import Path
from decimal import Decimal
import sys
import os

# Add parent directory to path to import runrollup
sys.path.insert(0, str(Path(__file__).parent))
import runrollup


class TestRunRollup(unittest.TestCase):
    
    def setUp(self):
        """Create temporary directory for test files."""
        self.temp_dir = tempfile.mkdtemp()
        self.temp_path = Path(self.temp_dir)
    
    def tearDown(self):
        """Clean up temporary files."""
        import shutil
        shutil.rmtree(self.temp_dir)
    
    def create_usage_csv(self, filename: str, rows: list) -> Path:
        """Create a test GitHub usage CSV."""
        file_path = self.temp_path / filename
        with open(file_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=[
                'Date', 'Product', 'SKU', 'Unit Type', 'Quantity', 
                'Price Per Unit', 'Repository', 'Workflow', 'Job', 
                'Runner Type', 'OS'
            ])
            writer.writeheader()
            writer.writerows(rows)
        return file_path
    
    def create_runner_invoice_csv(self, filename: str, rows: list) -> Path:
        """Create a test runner invoice CSV."""
        file_path = self.temp_path / filename
        with open(file_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=[
                'Invoice Date', 'Service', 'Description', 'Client', 
                'Minutes', 'Rate per Minute', 'Total Cost'
            ])
            writer.writeheader()
            writer.writerows(rows)
        return file_path
    
    def test_parse_github_usage_csv(self):
        """Test parsing GitHub usage CSV."""
        usage_file = self.create_usage_csv('test.csv', [
            {
                'Date': '2026-11-01',
                'Product': 'Actions',
                'SKU': 'Compute - UBUNTU',
                'Unit Type': 'minute',
                'Quantity': '100',
                'Price Per Unit': '0.008',
                'Repository': 'test-org/test-repo',
                'Workflow': '.github/workflows/ci.yml',
                'Job': 'test',
                'Runner Type': 'hosted',
                'OS': 'Linux',
            }
        ])
        
        rows = runrollup.parse_github_usage_csv(usage_file)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['Repository'], 'test-org/test-repo')
        self.assertEqual(rows[0]['Quantity'], '100')
    
    def test_infer_client_from_usage(self):
        """Test client inference from repository field."""
        row = {'Repository': 'acme-corp/api'}
        client = runrollup.infer_client_from_usage(row)
        self.assertEqual(client, 'acme-corp')
        
        row_invalid = {'Repository': 'invalid'}
        client_invalid = runrollup.infer_client_from_usage(row_invalid)
        self.assertIsNone(client_invalid)
    
    def test_allocate_costs_single_client(self):
        """Test cost allocation for a single client."""
        usage_file = self.create_usage_csv('client-a.csv', [
            {
                'Date': '2026-11-01', 'Product': 'Actions', 'SKU': 'Compute - UBUNTU',
                'Unit Type': 'minute', 'Quantity': '1000', 'Price Per Unit': '0.008',
                'Repository': 'client-a/repo1', 'Workflow': '.github/workflows/ci.yml',
                'Job': 'test', 'Runner Type': 'hosted', 'OS': 'Linux',
            },
        ])
        
        output_file = self.temp_path / 'allocation.csv'
        
        allocation, warnings = runrollup.allocate_costs(
            [usage_file],
            None,
            'team',
            output_file
        )
        
        self.assertEqual(len(allocation), 1)
        self.assertIn('client-a', allocation)
        self.assertEqual(allocation['client-a']['total_minutes'], 1000)
        # Team plan has 3000 included minutes, single client gets all
        self.assertEqual(allocation['client-a']['included_minutes'], 3000)
        self.assertEqual(allocation['client-a']['billable_minutes'], 0)
        self.assertEqual(allocation['client-a']['github_cost'], Decimal('0'))
        
        # Verify CSV was written
        self.assertTrue(output_file.exists())
        
        # Verify markdown summary was written
        summary_file = output_file.with_suffix('.md')
        self.assertTrue(summary_file.exists())
    
    def test_allocate_costs_multiple_clients(self):
        """Test cost allocation across multiple clients."""
        usage_file_a = self.create_usage_csv('client-a.csv', [
            {
                'Date': '2026-11-01', 'Product': 'Actions', 'SKU': 'Compute - UBUNTU',
                'Unit Type': 'minute', 'Quantity': '2000', 'Price Per Unit': '0.008',
                'Repository': 'client-a/repo1', 'Workflow': '.github/workflows/ci.yml',
                'Job': 'test', 'Runner Type': 'hosted', 'OS': 'Linux',
            },
        ])
        
        usage_file_b = self.create_usage_csv('client-b.csv', [
            {
                'Date': '2026-11-01', 'Product': 'Actions', 'SKU': 'Compute - UBUNTU',
                'Unit Type': 'minute', 'Quantity': '4000', 'Price Per Unit': '0.008',
                'Repository': 'client-b/repo1', 'Workflow': '.github/workflows/ci.yml',
                'Job': 'test', 'Runner Type': 'hosted', 'OS': 'Linux',
            },
        ])
        
        output_file = self.temp_path / 'allocation.csv'
        
        allocation, warnings = runrollup.allocate_costs(
            [usage_file_a, usage_file_b],
            None,
            'team',
            output_file
        )
        
        self.assertEqual(len(allocation), 2)
        self.assertIn('client-a', allocation)
        self.assertIn('client-b', allocation)
        
        # Total minutes: 6000 (2000 + 4000)
        # Team plan: 3000 included minutes
        # client-a gets 2000/6000 = 1/3 of included ~= 999 included, ~1001 billable (int truncation)
        # client-b gets 4000/6000 = 2/3 of included ~= 1999 included, ~2001 billable
        
        self.assertEqual(allocation['client-a']['total_minutes'], 2000)
        # Allow for rounding due to integer truncation
        self.assertGreaterEqual(allocation['client-a']['included_minutes'], 999)
        self.assertLessEqual(allocation['client-a']['included_minutes'], 1000)
        self.assertGreaterEqual(allocation['client-a']['billable_minutes'], 1000)
        self.assertLessEqual(allocation['client-a']['billable_minutes'], 1001)
        # Cost calculation should be approximately 1000 * 0.008 = 8.00
        self.assertGreaterEqual(allocation['client-a']['github_cost'], Decimal('8.00'))
        self.assertLessEqual(allocation['client-a']['github_cost'], Decimal('8.08'))
        
        self.assertEqual(allocation['client-b']['total_minutes'], 4000)
        self.assertGreaterEqual(allocation['client-b']['included_minutes'], 1999)
        self.assertLessEqual(allocation['client-b']['included_minutes'], 2001)
        self.assertGreaterEqual(allocation['client-b']['billable_minutes'], 1999)
        self.assertLessEqual(allocation['client-b']['billable_minutes'], 2001)
        self.assertGreaterEqual(allocation['client-b']['github_cost'], Decimal('15.99'))
        self.assertLessEqual(allocation['client-b']['github_cost'], Decimal('16.01'))
    
    def test_allocate_costs_with_external_invoice(self):
        """Test cost allocation with external runner invoice."""
        usage_file = self.create_usage_csv('client-a.csv', [
            {
                'Date': '2026-11-01', 'Product': 'Actions', 'SKU': 'Compute - UBUNTU',
                'Unit Type': 'minute', 'Quantity': '1000', 'Price Per Unit': '0.008',
                'Repository': 'client-a/repo1', 'Workflow': '.github/workflows/ci.yml',
                'Job': 'test', 'Runner Type': 'hosted', 'OS': 'Linux',
            },
        ])
        
        invoice_file = self.create_runner_invoice_csv('invoice.csv', [
            {
                'Invoice Date': '2026-11-30',
                'Service': 'BuildJet Runners',
                'Description': 'Ubuntu runners',
                'Client': 'client-a',
                'Minutes': '500',
                'Rate per Minute': '0.012',
                'Total Cost': '6.00',
            }
        ])
        
        output_file = self.temp_path / 'allocation.csv'
        
        allocation, warnings = runrollup.allocate_costs(
            [usage_file],
            invoice_file,
            'team',
            output_file
        )
        
        self.assertEqual(len(allocation), 1)
        self.assertIn('client-a', allocation)
        self.assertEqual(allocation['client-a']['external_cost'], Decimal('6.00'))
        self.assertEqual(allocation['client-a']['total_cost'], Decimal('6.00'))  # 0 GitHub + 6 external
    
    def test_allocate_costs_macos_pricing(self):
        """Test cost allocation with macOS (higher pricing)."""
        usage_file = self.create_usage_csv('client-a.csv', [
            {
                'Date': '2026-11-01', 'Product': 'Actions', 'SKU': 'Compute - MACOS',
                'Unit Type': 'minute', 'Quantity': '100', 'Price Per Unit': '0.08',
                'Repository': 'client-a/mobile', 'Workflow': '.github/workflows/ios.yml',
                'Job': 'build', 'Runner Type': 'hosted', 'OS': 'macOS',
            },
        ])
        
        output_file = self.temp_path / 'allocation.csv'
        
        allocation, warnings = runrollup.allocate_costs(
            [usage_file],
            None,
            'free',  # 2000 included minutes
            output_file
        )
        
        self.assertEqual(len(allocation), 1)
        self.assertIn('client-a', allocation)
        self.assertEqual(allocation['client-a']['total_minutes'], 100)
        self.assertEqual(allocation['client-a']['billable_minutes'], 0)  # All within allowance
        self.assertEqual(allocation['client-a']['github_cost'], Decimal('0'))
    
    def test_allocate_costs_exceeds_allowance(self):
        """Test cost allocation when usage exceeds included minutes."""
        usage_file = self.create_usage_csv('client-a.csv', [
            {
                'Date': '2026-11-01', 'Product': 'Actions', 'SKU': 'Compute - UBUNTU',
                'Unit Type': 'minute', 'Quantity': '5000', 'Price Per Unit': '0.008',
                'Repository': 'client-a/repo1', 'Workflow': '.github/workflows/ci.yml',
                'Job': 'test', 'Runner Type': 'hosted', 'OS': 'Linux',
            },
        ])
        
        output_file = self.temp_path / 'allocation.csv'
        
        allocation, warnings = runrollup.allocate_costs(
            [usage_file],
            None,
            'team',  # 3000 included minutes
            output_file
        )
        
        self.assertEqual(allocation['client-a']['total_minutes'], 5000)
        self.assertEqual(allocation['client-a']['included_minutes'], 3000)
        self.assertEqual(allocation['client-a']['billable_minutes'], 2000)
        self.assertEqual(allocation['client-a']['github_cost'], Decimal('16.00'))  # 2000 * 0.008


def run_tests():
    """Run all tests and print results."""
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromTestCase(TestRunRollup)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    
    print("\n" + "="*70)
    if result.wasSuccessful():
        print("✓ ALL TESTS PASSED")
    else:
        print("✗ SOME TESTS FAILED")
    print(f"Tests run: {result.testsRun}")
    print(f"Failures: {len(result.failures)}")
    print(f"Errors: {len(result.errors)}")
    print("="*70)
    
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    sys.exit(run_tests())
