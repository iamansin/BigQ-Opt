"""
Improved SQL Query Simulator - Creates realistic unoptimized queries based on actual table schema.
"""

import random
from typing import List, Dict, Optional
from datetime import datetime, timedelta


class SQLQuerySimulator:
    """
    Generates realistic unoptimized SQL queries based on actual table metadata.
    Uses schema information to create valid queries with optimization opportunities.
    """
    
    def __init__(self, bigquery_service):
        """
        Initialize the simulator with BigQuery service.
        
        Args:
            bigquery_service: BigQueryService instance to fetch schema info
        """
        self.bigquery_service = bigquery_service
    
    def generate_unoptimized_queries(
        self, 
        dataset: str, 
        table: str, 
        count: int = 5
    ) -> List[Dict]:
        """
        Generates realistic unoptimized queries with actual optimization potential.
        
        Args:
            dataset: BigQuery dataset name
            table: Table name
            count: Number of queries to generate
            
        Returns:
            List of dictionaries containing query info and metadata
        """
        # Step 1: Get comprehensive table metadata
        schema_info = self.bigquery_service.get_table_schema(dataset, table)
        
        if not schema_info or not schema_info.get('columns'):
            raise ValueError(f"Could not retrieve schema for {dataset}.{table}")
        
        # Extract schema details
        columns = schema_info['columns']
        partition_field = schema_info.get('partition_field')
        partition_type = schema_info.get('partition_type')
        clustering_fields = schema_info.get('clustering_fields', [])
        
        # Categorize columns by type for intelligent query generation
        numeric_cols = [c['name'] for c in columns if c['type'] in ['INTEGER', 'INT64', 'FLOAT', 'FLOAT64', 'NUMERIC']]
        string_cols = [c['name'] for c in columns if c['type'] in ['STRING', 'BYTES']]
        timestamp_cols = [c['name'] for c in columns if c['type'] in ['TIMESTAMP', 'DATETIME', 'DATE']]
        
        # Prepare table reference
        full_table = f"`{dataset}.{table}`"
        
        # Generate queries with different anti-patterns
        queries = []
        
        # Query 1: SELECT * without partition filter (if partitioned)
        if partition_field:
            queries.append(self._generate_full_scan_query(
                full_table, partition_field, partition_type, columns
            ))
        
        # Query 2: Wide scan with unnecessary columns
        queries.append(self._generate_wide_scan_query(
            full_table, columns, partition_field, partition_type
        ))
        
        # Query 3: Aggregation without partition filter
        if numeric_cols and partition_field:
            queries.append(self._generate_unfiltered_aggregation(
                full_table, numeric_cols, partition_field, partition_type, columns
            ))
        
        # Query 4: Complex join without filters
        if len(columns) > 2:
            queries.append(self._generate_inefficient_join(
                full_table, columns, partition_field, partition_type
            ))
        
        # Query 5: Subquery with SELECT *
        queries.append(self._generate_subquery_antipattern(
            full_table, columns, partition_field, partition_type
        ))
        
        # Query 6: DISTINCT on all columns
        queries.append(self._generate_distinct_antipattern(
            full_table, columns, partition_field, partition_type
        ))
        
        # Query 7: ORDER BY without LIMIT and filter
        if partition_field:
            queries.append(self._generate_unfiltered_sort(
                full_table, columns, partition_field, partition_type
            ))
        
        # Query 8: GROUP BY without partition filter
        if numeric_cols and string_cols:
            queries.append(self._generate_unfiltered_groupby(
                full_table, string_cols, numeric_cols, partition_field, partition_type, columns
            ))
        
        # Query 9: Cross join scenario (careful - very expensive)
        if len(columns) > 2:
            queries.append(self._generate_controlled_cross_join(
                full_table, columns, partition_field, partition_type
            ))
        
        # Query 10: Non-clustered column filter (if clustering exists)
        if clustering_fields and string_cols:
            non_clustered = [c for c in string_cols if c not in clustering_fields]
            if non_clustered:
                queries.append(self._generate_non_clustered_filter(
                    full_table, non_clustered, columns, partition_field, partition_type
                ))
        
        # If we need more queries than available, duplicate some with variations
        while len(queries) < count:
            # Add more variations of existing query types
            queries.append(self._generate_wide_scan_query(
                full_table, columns, partition_field, partition_type
            ))
            if len(queries) >= count:
                break
            queries.append(self._generate_distinct_antipattern(
                full_table, columns, partition_field, partition_type
            ))
            if len(queries) >= count:
                break
            queries.append(self._generate_subquery_antipattern(
                full_table, columns, partition_field, partition_type
            ))
        
        # Return requested number of queries (no random sampling - return in order)
        return queries[:count]
    
    def _generate_full_scan_query(self, table: str, partition_field: str, 
                                   partition_type: str, columns: List[Dict]) -> Dict:
        """SELECT * without partition filter - scans entire table."""
        column_list = ', '.join([c['name'] for c in columns[:5]])  # First 5 columns
        
        return {
            'query': f"SELECT {column_list} FROM {table} LIMIT 1000",
            'anti_pattern': 'Missing partition filter - scans entire table',
            'optimization_hint': f'Add WHERE clause on {partition_field} to scan only recent data',
            'expected_improvement': 'high'
        }
    
    def _generate_wide_scan_query(self, table: str, columns: List[Dict],
                                  partition_field: Optional[str], partition_type: Optional[str]) -> Dict:
        """SELECT * or too many columns."""
        return {
            'query': f"SELECT * FROM {table} LIMIT 500",
            'anti_pattern': 'SELECT * retrieves all columns unnecessarily',
            'optimization_hint': 'Select only required columns to reduce data processed',
            'expected_improvement': 'medium'
        }
    
    def _generate_unfiltered_aggregation(self, table: str, numeric_cols: List[str],
                                        partition_field: str, partition_type: str, 
                                        columns: List[Dict]) -> Dict:
        """Aggregation without time filter."""
        agg_col = random.choice(numeric_cols)
        
        return {
            'query': f"SELECT COUNT(*), AVG({agg_col}), MAX({agg_col}) FROM {table}",
            'anti_pattern': 'Aggregation without partition filter',
            'optimization_hint': f'Add WHERE {partition_field} filter to aggregate recent data only',
            'expected_improvement': 'high'
        }
    
    def _generate_inefficient_join(self, table: str, columns: List[Dict],
                                   partition_field: Optional[str], partition_type: Optional[str]) -> Dict:
        """Self-join without filters."""
        join_col = columns[0]['name']
        col1 = columns[1]['name'] if len(columns) > 1 else columns[0]['name']
        col2 = columns[2]['name'] if len(columns) > 2 else columns[0]['name']
        
        return {
            'query': f"""SELECT t1.{col1}, t2.{col2} 
                        FROM {table} t1 
                        JOIN {table} t2 ON t1.{join_col} = t2.{join_col} 
                        LIMIT 100""",
            'anti_pattern': 'JOIN without WHERE clause creates cartesian product potential',
            'optimization_hint': 'Add partition filters to both sides of JOIN',
            'expected_improvement': 'high'
        }
    
    def _generate_subquery_antipattern(self, table: str, columns: List[Dict],
                                      partition_field: Optional[str], partition_type: Optional[str]) -> Dict:
        """Unnecessary subquery with SELECT *."""
        return {
            'query': f"SELECT * FROM (SELECT * FROM {table}) AS subquery LIMIT 200",
            'anti_pattern': 'Unnecessary subquery with SELECT *',
            'optimization_hint': 'Remove subquery and select specific columns',
            'expected_improvement': 'medium'
        }
    
    def _generate_distinct_antipattern(self, table: str, columns: List[Dict],
                                      partition_field: Optional[str], partition_type: Optional[str]) -> Dict:
        """DISTINCT on all columns."""
        return {
            'query': f"SELECT DISTINCT * FROM {table} LIMIT 1000",
            'anti_pattern': 'DISTINCT * processes all columns unnecessarily',
            'optimization_hint': 'Select only columns needed for uniqueness',
            'expected_improvement': 'medium'
        }
    
    def _generate_unfiltered_sort(self, table: str, columns: List[Dict],
                                  partition_field: str, partition_type: str) -> Dict:
        """ORDER BY without LIMIT and filter."""
        sort_col = columns[0]['name']
        
        return {
            'query': f"SELECT * FROM {table} ORDER BY {sort_col} DESC LIMIT 100",
            'anti_pattern': 'ORDER BY on full table without partition filter',
            'optimization_hint': f'Add WHERE {partition_field} filter before sorting',
            'expected_improvement': 'high'
        }
    
    def _generate_unfiltered_groupby(self, table: str, string_cols: List[str], 
                                    numeric_cols: List[str], partition_field: Optional[str],
                                    partition_type: Optional[str], columns: List[Dict]) -> Dict:
        """GROUP BY without partition filter."""
        group_col = random.choice(string_cols)
        agg_col = random.choice(numeric_cols)
        
        return {
            'query': f"SELECT {group_col}, COUNT(*), SUM({agg_col}) FROM {table} GROUP BY {group_col}",
            'anti_pattern': 'GROUP BY without time-based filter',
            'optimization_hint': f'Add WHERE {partition_field} filter to group recent data only',
            'expected_improvement': 'high'
        }
    
    def _generate_controlled_cross_join(self, table: str, columns: List[Dict],
                                       partition_field: Optional[str], partition_type: Optional[str]) -> Dict:
        """Controlled cross join with LIMIT."""
        col1 = columns[0]['name']
        col2 = columns[1]['name'] if len(columns) > 1 else columns[0]['name']
        
        return {
            'query': f"""SELECT t1.{col1}, t2.{col2} 
                        FROM (SELECT {col1} FROM {table} LIMIT 10) t1 
                        CROSS JOIN (SELECT {col2} FROM {table} LIMIT 10) t2""",
            'anti_pattern': 'CROSS JOIN creates cartesian product',
            'optimization_hint': 'Replace CROSS JOIN with appropriate JOIN condition',
            'expected_improvement': 'medium'
        }
    
    def _generate_non_clustered_filter(self, table: str, non_clustered_cols: List[str],
                                       columns: List[Dict], partition_field: Optional[str],
                                       partition_type: Optional[str]) -> Dict:
        """Filter on non-clustered column without clustering benefit."""
        filter_col = random.choice(non_clustered_cols)
        
        return {
            'query': f"SELECT * FROM {table} WHERE {filter_col} IS NOT NULL LIMIT 500",
            'anti_pattern': 'Filter on non-clustered column',
            'optimization_hint': 'Add clustered column filter or partition filter for better performance',
            'expected_improvement': 'medium'
        }

