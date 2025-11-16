"""SQL Query Simulator for generating unoptimized queries."""

import random
from typing import List, Optional


class SQLQuerySimulator:
    """Generates unoptimized SQL queries with common anti-patterns."""
    
    def __init__(self, bigquery_service=None):
        """
        Initialize the SQL Query Simulator.
        
        Args:
            bigquery_service: Optional BigQueryService instance to fetch real schema info
        """
        self.bigquery_service = bigquery_service
    
    def generate_unoptimized_queries(
        self, 
        dataset: str, 
        table: str, 
        count: int = 10
    ) -> List[str]:
        """
        Generates unoptimized SQL queries with common anti-patterns.
        Uses actual column names from the table schema when available.
        
        Args:
            dataset: BigQuery public dataset name
            table: Table name within the dataset
            count: Number of queries to generate (5-10)
            
        Returns:
            List of unoptimized SQL query strings
        """
        full_table = f"`{dataset}.{table}`"
        
        # Try to get actual schema information
        column_names = []
        if self.bigquery_service:
            schema_info = self.bigquery_service.get_table_schema(dataset, table)
            
            if schema_info and schema_info.get('columns'):
                column_names = [col['name'] for col in schema_info['columns']]
            
            if not column_names:
                print("Could not retrieve column names. Falling back to basic template queries.")
                return self._generate_template_queries(full_table, count, schema_info)
        
        # If no service or no columns, use basic templates
        if not column_names:
            return self._generate_template_queries(full_table, count, None)
        
        # Generate queries using actual column names
        return self._generate_queries_with_columns(full_table, column_names, count)
    
    def _generate_template_queries(self, full_table: str, count: int, schema_info: Optional[dict]) -> List[str]:
        """Generate basic template queries without specific column names."""
        templates = [
            f"SELECT * FROM {full_table}",
            f"SELECT * FROM {full_table} ORDER BY RAND() LIMIT 100",
            f"SELECT * FROM {full_table} LIMIT 1000",
            f"SELECT * FROM {full_table} t1 CROSS JOIN {full_table} t2 LIMIT 10",
            f"SELECT * FROM (SELECT * FROM {full_table}) AS subquery",
            f"SELECT * FROM {full_table} t1 JOIN {full_table} t2 ON t1.id = t2.id",
            f"SELECT COUNT(*) FROM {full_table}",
            f"SELECT DISTINCT * FROM {full_table}",
            f"SELECT * FROM (SELECT * FROM (SELECT * FROM {full_table}) t1) t2 LIMIT 50",
            f"SELECT * FROM {full_table} WHERE 1=1 ORDER BY RAND()",
        ]
        
        return random.sample(templates, min(count, len(templates)))
    
    def _generate_queries_with_columns(self, full_table: str, column_names: List[str], count: int) -> List[str]:
        """Generate queries using actual column names from schema."""
        queries = []
        
        # Anti-pattern templates using real columns
        templates = [
            # SELECT * without column specification
            f"SELECT * FROM {full_table}",
            
            # Missing WHERE clause - full table scan
            f"SELECT * FROM {full_table} ORDER BY RAND() LIMIT 100",
            
            # No partition filter
            f"SELECT * FROM {full_table} LIMIT 1000",
            
            # CROSS JOIN creating cartesian product
            f"SELECT * FROM {full_table} t1 CROSS JOIN {full_table} t2 LIMIT 10",
            
            # Unnecessary subquery
            f"SELECT * FROM (SELECT * FROM {full_table}) AS subquery",
            
            # SELECT * with DISTINCT (processes all columns)
            f"SELECT DISTINCT * FROM {full_table}",
            
            # Multiple unnecessary subqueries
            f"SELECT * FROM (SELECT * FROM (SELECT * FROM {full_table}) t1) t2 LIMIT 50",
            
            # Full table scan with complex expression
            f"SELECT * FROM {full_table} WHERE 1=1 ORDER BY RAND()",
        ]
        
        # Add queries with actual column names if available
        if len(column_names) >= 2:
            first_col = column_names[0]
            second_col = column_names[1] if len(column_names) > 1 else column_names[0]
            
            templates.extend([
                # SELECT * with unnecessary JOIN using real columns
                f"SELECT * FROM {full_table} t1 JOIN {full_table} t2 ON t1.{first_col} = t2.{first_col}",
                
                # Large aggregation without filters
                f"SELECT COUNT(*), COUNT(DISTINCT {first_col}) FROM {full_table}",
            ])
        
        # Select random queries up to count
        selected_queries = random.sample(templates, min(count, len(templates)))
        
        return selected_queries
