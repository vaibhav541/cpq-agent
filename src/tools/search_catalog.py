"""
SearchCatalog tool for querying pump configurations from flow/head mapping.
"""
import pandas as pd
from typing import Dict, Optional, List
from pathlib import Path


class SearchCatalog:
    """
    Tool to search the catalog for matching pump configurations
    based on flow (GPM) and head (ft) requirements.
    """
    
    def __init__(self, catalog_path: Optional[str] = None):
        """
        Initialize SearchCatalog with flow_head_map data.
        
        Args:
            catalog_path: Path to flow_head_map.csv. If None, uses default location.
        """
        if catalog_path is None:
            catalog_path = Path(__file__).parents[2] / "data" / "flow_head_map.csv"
        self.catalog_df = pd.read_csv(catalog_path)
        
    def search(self, gpm: float, head_ft: float) -> Optional[Dict[str, any]]:
        """
        Search for a pump configuration matching the given flow and head requirements.
        
        Args:
            gpm: Required flow rate in gallons per minute
            head_ft: Required head pressure in feet
            
        Returns:
            Dict with keys: family, motor_hp, impeller_code
            Returns None if no match found
        """
        matches = []
        
        for _, row in self.catalog_df.iterrows():
            # Parse range format "20-50" -> (20, 50)
            gpm_min, gpm_max = self._parse_range(row['gpm_range'])
            head_min, head_max = self._parse_range(row['head_range'])
            
            # Check if input values fall within this range
            if (gpm_min <= gpm <= gpm_max) and (head_min <= head_ft <= head_max):
                matches.append({
                    'family': row['family'],
                    'motor_hp': float(row['motor_hp']),
                    'impeller_code': row['impeller_code'],
                    'gpm_range': row['gpm_range'],
                    'head_range': row['head_range']
                })
        
        if not matches:
            return None
        
        # If multiple matches, select the one with lowest HP (most efficient)
        matches.sort(key=lambda x: x['motor_hp'])
        return matches[0]
    
    def search_all_matches(self, gpm: float, head_ft: float) -> List[Dict[str, any]]:
        """
        Find all pump configurations that match the requirements.
        
        Args:
            gpm: Required flow rate in gallons per minute
            head_ft: Required head pressure in feet
            
        Returns:
            List of matching configurations, sorted by motor HP (lowest first)
        """
        matches = []
        
        for _, row in self.catalog_df.iterrows():
            gpm_min, gpm_max = self._parse_range(row['gpm_range'])
            head_min, head_max = self._parse_range(row['head_range'])
            
            if (gpm_min <= gpm <= gpm_max) and (head_min <= head_ft <= head_max):
                matches.append({
                    'family': row['family'],
                    'motor_hp': float(row['motor_hp']),
                    'impeller_code': row['impeller_code'],
                    'gpm_range': row['gpm_range'],
                    'head_range': row['head_range']
                })
        
        # Sort by motor HP (most efficient first)
        matches.sort(key=lambda x: x['motor_hp'])
        return matches
    
    @staticmethod
    def _parse_range(range_str: str) -> tuple:
        """
        Parse a range string like "20-50" into (min, max).
        
        Args:
            range_str: Range in format "min-max"
            
        Returns:
            Tuple of (min_value, max_value)
        """
        parts = range_str.split('-')
        return float(parts[0]), float(parts[1])


# Test function
if __name__ == "__main__":
    catalog = SearchCatalog()
    
    # Test case 1: 40 GPM @ 60 ft (should match P100, 3HP)
    result = catalog.search(40, 60)
    print(f"Test 1 - 40 GPM @ 60 ft: {result}")
    
    # Test case 2: 75 GPM @ 100 ft (should match P100, 5HP)
    result = catalog.search(75, 100)
    print(f"Test 2 - 75 GPM @ 100 ft: {result}")
    
    # Test case 3: 120 GPM @ 150 ft (should match P200, 10HP)
    result = catalog.search(120, 150)
    print(f"Test 3 - 120 GPM @ 150 ft: {result}")
    
    # Test case 4: Out of range
    result = catalog.search(200, 200)
    print(f"Test 4 - 200 GPM @ 200 ft: {result}")
