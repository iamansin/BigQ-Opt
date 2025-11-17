"""
AI Optimizer Service for GCP Cost Optimization Dashboard

This service provides AI-powered optimization suggestions for:
- SQL queries
- Storage buckets
- Scheduled queries
- ML training jobs
"""

import json
import time
import logging
from typing import Dict, List, Optional
import streamlit as st
from config import Config

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class AIErrorHandler:
    """Handles AI API errors with retry logic"""
    
    @staticmethod
    def handle_ai_error(error: Exception, retry_count: int = 3) -> Optional[Dict]:
        """
        Handles AI API errors with exponential backoff
        
        Args:
            error: The exception that occurred
            retry_count: Number of retries remaining
            
        Returns:
            Error information dictionary or None if retries exhausted
        """
        error_message = str(error)
        error_type = "unknown"
        user_message = error_message
        should_retry = False
        
        logger.error(f"AI Error Handler - Error Type Detection: {error_message}")
        
        # Identify error type
        if "rate limit" in error_message.lower() or "quota" in error_message.lower():
            error_type = "rate_limit"
            user_message = "API rate limit exceeded. Retrying with exponential backoff..."
            should_retry = retry_count > 0
            logger.warning(f"Rate limit error detected. Retries remaining: {retry_count}")
        elif "api key" in error_message.lower() or "authentication" in error_message.lower():
            error_type = "authentication"
            user_message = "Invalid API key or authentication failed"
            should_retry = False
            logger.error("Authentication error - check API key configuration")
        elif "timeout" in error_message.lower():
            error_type = "timeout"
            user_message = "Request timed out. Retrying..."
            should_retry = retry_count > 0
            logger.warning(f"Timeout error. Retries remaining: {retry_count}")
        elif "json" in error_message.lower() or "parse" in error_message.lower():
            error_type = "invalid_response"
            user_message = "Failed to parse AI response. The response format was invalid."
            should_retry = False
            logger.error(f"JSON parsing error: {error_message}")
        
        return {
            "error_type": error_type,
            "user_message": user_message,
            "should_retry": should_retry,
            "original_error": error_message
        }


class AIOptimizerService:
    """Service for AI-powered cost optimization suggestions"""
    
    def __init__(self, api_key: str, provider: str = "gemini"):
        """
        Initialize AI optimizer with API credentials
        
        Args:
            api_key: API key for AI service
            provider: "gemini" or "openai"
        """
        self.api_key = api_key
        self.provider = provider.lower()
        self.client = None
        
        logger.info(f"Initializing AIOptimizerService with provider: {self.provider}")
        
        try:
            if self.provider == "gemini":
                import google.generativeai as genai
                genai.configure(api_key=self.api_key)
                self.client = genai.GenerativeModel('models/gemini-2.5-flash')
                logger.info("Gemini client initialized successfully")
            elif self.provider == "openai":
                from openai import OpenAI
                self.client = OpenAI(api_key=self.api_key)
                logger.info("OpenAI client initialized successfully")
            else:
                logger.error(f"Unsupported AI provider: {provider}")
                raise ValueError(f"Unsupported AI provider: {provider}. Use 'gemini' or 'openai'")
        except Exception as e:
            logger.error(f"Failed to initialize AI client: {str(e)}", exc_info=True)
            raise

    
    def optimize_sql_query(self, query_data: Dict, schema_info: Dict) -> Dict:
        """
        Optimizes SQL query with comprehensive schema context.
        
        Args:
            query_data: Dictionary with 'query', 'anti_pattern', 'optimization_hint'
            schema_info: Complete schema information including:
                - columns: List of column dictionaries with name, type
                - partition_field: Partition column name
                - partition_type: Partition data type
                - clustering_fields: List of clustering column names
                - dataset: Dataset name
                - table: Table name
                - table_size_bytes: Approximate table size
                
        Returns:
            Dictionary with optimized query and analysis
        """
        original_query = query_data['query']
        anti_pattern = query_data.get('anti_pattern', '')
        optimization_hint = query_data.get('optimization_hint', '')
        
        # Build comprehensive context
        actual_columns = schema_info.get('column_names', [])
        partition_field = schema_info.get('partition_field')
        partition_type = schema_info.get('partition_type')
        clustering_fields = schema_info.get('clustering_fields', [])
        
        # # Get actual column names as a clear list (first 15 columns)
        # actual_columns = [col['name'] for col in columns[:15]]
        
        # # Ensure we have at least some columns
        # if not actual_columns:
        #     logger.error("No columns found in schema_info")
        #     raise ValueError("No columns found in table schema")
        
        column_list = "\n".join([f"  {i+1}. {col}" for i, col in enumerate(actual_columns)])
        column_list_inline = ", ".join(actual_columns)
        # Build partition filter example
        partition_filter = ""
        if partition_field and partition_type:
            if partition_type == 'TIMESTAMP':
                partition_filter = f"WHERE {partition_field} >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 30 DAY)"
            elif partition_type == 'DATE':
                partition_filter = f"WHERE {partition_field} >= DATE_SUB(CURRENT_DATE(), INTERVAL 30 DAY)"
            elif partition_type == 'DATETIME':
                partition_filter = f"WHERE {partition_field} >= DATETIME_SUB(CURRENT_DATETIME(), INTERVAL 30 DAY)"
            else:
                partition_filter = f"WHERE {partition_field} >= DATE_SUB(CURRENT_DATE(), INTERVAL 30 DAY)"
        
        # Build clustering info
        clustering_info = ""
        if clustering_fields:
            clustering_info = f"CLUSTERED BY: {', '.join(clustering_fields)}"
        
        # Build the prompt with MAXIMUM emphasis on using only provided columns
        prompt = f"""You are a BigQuery SQL optimizer. Your task is to optimize the query below.

    🚨 ABSOLUTE RULE - COLUMN NAMES:
    You are STRICTLY FORBIDDEN from using ANY column name that is not in the "ALLOWED COLUMNS" list below.
    DO NOT use common column names like: created_at, updated_at, user_id, product_id, customer_id, order_id, name, email, price, quantity, status, etc.
    DO NOT invent, assume, or guess ANY column names.
    ONLY use the EXACT column names from the list below.
    If you use ANY column not in this list, the query will FAIL.

    ========================================
    ALLOWED COLUMNS (USE ONLY THESE):
    ========================================
    {column_list}

    DO NOT USE ANY OTHER COLUMNS. PERIOD.
    ========================================

    ORIGINAL QUERY:
    {original_query}

    TABLE: {schema_info.get('dataset')}.{schema_info.get('table')}

    {f"PARTITION FIELD: {partition_field} (Type: {partition_type})" if partition_field else "⚠️ NOT PARTITIONED"}
    {f"REQUIRED FILTER: {partition_filter}" if partition_filter else ""}
    {clustering_info if clustering_info else ""}

    IDENTIFIED PROBLEM:
    {anti_pattern}

    SUGGESTED FIX:
    {optimization_hint}

    YOUR OPTIMIZATION TASK:
    1. If query has "SELECT *", replace it with 3-5 columns from the ALLOWED COLUMNS list above (choose the first few)
    2. {f"Add this EXACT partition filter: {partition_filter}" if partition_filter else "Add a WHERE clause to limit data scanned"}
    3. Add "LIMIT 500" if not present
    4. Remove unnecessary JOINs, subqueries, or DISTINCT operations
    5. VERIFY every single column name in your optimized query exists in the ALLOWED COLUMNS list

    EXAMPLE OPTIMIZATION:
    Original: SELECT * FROM `project.dataset.table`
    Optimized: SELECT {', '.join(actual_columns[:min(3, len(actual_columns))])} 
            FROM `project.dataset.table` 
            {partition_filter if partition_filter else ""}
            LIMIT 500

    🚨 REMINDER: Use ONLY columns from this exact list: {column_list_inline}

    Return your response as ONLY valid JSON (no markdown, no code blocks, no backticks):
    {{
        "optimized_query": "your optimized SQL query using ONLY the allowed columns",
        "optimizations_applied": ["specific change 1", "specific change 2", "specific change 3"],
        "explanation": "brief explanation of cost reduction achieved"
    }}"""
        
        try:
            logger.info(f"Starting SQL optimization for query with anti-pattern: {anti_pattern}")
            logger.debug(f"Original query: {original_query[:200]}...")
            logger.debug(f"Schema info - Table: {schema_info.get('dataset')}.{schema_info.get('table')}, Partition: {partition_field}")
            
            response_text = self._call_ai_with_retry(prompt, max_output_tokens=5000)
            logger.debug(f"AI response received: {response_text[:500]}...")
            
            result = self._parse_json_response(response_text)
            logger.info("Successfully parsed AI response to JSON")
            
            # Validate response
            required_keys = ["optimized_query", "optimizations_applied", "explanation"]
            for key in required_keys:
                if key not in result:
                    logger.error(f"Missing required key in AI response: {key}")
                    raise ValueError(f"Missing required key: {key}")
            
            # Validate that optimized query is different
            if result['optimized_query'].strip() == original_query.strip():
                logger.warning("Optimized query is identical to original")
                raise ValueError("Optimized query is identical to original")
            
            # Validate that SELECT * was removed if present
            if 'SELECT *' in original_query.upper() and 'SELECT *' in result['optimized_query'].upper():
                logger.warning("SELECT * was not optimized in the result")
                raise ValueError("SELECT * was not optimized")
            
            # Validate partition filter if required
            if partition_field and partition_field not in result['optimized_query']:
                logger.warning(f"Missing required partition filter on {partition_field}")
                raise ValueError(f"Missing required partition filter on {partition_field}")
            
            logger.info(f"SQL optimization successful. Applied {len(result['optimizations_applied'])} optimizations")
            return result
            
        except Exception as e:
            logger.error(f"SQL optimization failed: {str(e)}", exc_info=True)
            raise Exception(f"Optimization failed: {str(e)}")
    
    def _call_ai_with_retry(self, prompt: str, max_retries: int = 3, max_output_tokens: int = 2048) -> str:
        """Call AI API with retry logic."""
        logger.info(f"Calling AI API with {max_retries} max retries, max_output_tokens={max_output_tokens}")
        
        for attempt in range(max_retries):
            try:
                logger.debug(f"Attempt {attempt + 1}/{max_retries}")
                
                if self.provider == "gemini":
                    logger.debug("Sending request to Gemini API")
                    response = self.client.generate_content(
                        prompt,
                        generation_config={
                            'temperature': 0.1,
                            'top_p': 0.95,
                            'top_k': 40,
                            'max_output_tokens': max_output_tokens,
                        }
                    )
                    
                    # Check if response was blocked or has no candidates
                    if not response.candidates:
                        logger.error("Gemini response has no candidates - likely blocked by safety filters")
                        raise Exception("Response was blocked by safety filters or has no candidates")
                    
                    candidate = response.candidates[0]
                    logger.debug(f"Received candidate with finish_reason: {getattr(candidate, 'finish_reason', 'unknown')}")
                    
                    # Check finish reason
                    if hasattr(candidate, 'finish_reason'):
                        finish_reason = str(candidate.finish_reason)
                        # Map finish reason enum values
                        # 1 = STOP (normal completion)
                        # 2 = MAX_TOKENS (hit token limit)
                        # 3 = SAFETY (blocked by safety)
                        # 4 = RECITATION (blocked by recitation)
                        # 5 = OTHER
                        if 'SAFETY' in finish_reason or finish_reason == '3':
                            logger.error(f"Response blocked by safety filters: {finish_reason}")
                            raise Exception(f"Response blocked by safety filters: {finish_reason}")
                        elif finish_reason == '2' or 'MAX_TOKENS' in finish_reason:
                            logger.error("Response hit maximum token limit")
                            raise Exception(f"Response hit maximum token limit. Try reducing prompt size or increasing max_output_tokens.")
                        elif finish_reason not in ['STOP', '1', 'FinishReason.STOP']:
                            logger.warning(f"Response incomplete with finish reason: {finish_reason}")
                            raise Exception(f"Response incomplete with finish reason: {finish_reason}")
                    
                    # Extract text from parts directly (most reliable method)
                    if hasattr(candidate, 'content') and hasattr(candidate.content, 'parts'):
                        text_parts = [part.text for part in candidate.content.parts if hasattr(part, 'text')]
                        if text_parts:
                            response_text = ''.join(text_parts)
                            logger.info(f"Successfully extracted response text ({len(response_text)} chars)")
                            return response_text
                    
                    # Fallback: try response.text property
                    try:
                        if response.text:
                            logger.info(f"Successfully extracted response text via .text property ({len(response.text)} chars)")
                            return response.text
                    except (AttributeError, ValueError) as e:
                        logger.warning(f"Failed to extract text via .text property: {str(e)}")
                    
                    logger.error("Response has no extractable text content")
                    raise Exception("Response has no text content")
                    
                elif self.provider == "openai":
                    logger.debug("Sending request to OpenAI API")
                    response = self.client.chat.completions.create(
                        model="gpt-4o-mini",
                        messages=[
                            {"role": "system", "content": "You are a BigQuery optimization expert. Return only valid JSON."},
                            {"role": "user", "content": prompt}
                        ],
                        temperature=0.1
                    )
                    response_text = response.choices[0].message.content
                    logger.info(f"Successfully received OpenAI response ({len(response_text)} chars)")
                    return response_text
                    
            except Exception as e:
                logger.error(f"Attempt {attempt + 1} failed: {str(e)}", exc_info=True)
                if attempt == max_retries - 1:
                    logger.error(f"All {max_retries} attempts exhausted")
                    raise Exception(f"AI API error after {max_retries} attempts: {str(e)}")
                
                wait_time = 2 ** attempt
                logger.info(f"Waiting {wait_time}s before retry...")
                time.sleep(wait_time)
        
        logger.error("Failed after all retries (should not reach here)")
        raise Exception("Failed after all retries")
    
    def _parse_json_response(self, response_text: str) -> Dict:
        """Parse JSON from AI response."""
        logger.debug("Parsing JSON response")
        text = response_text.strip()
        
        # Remove markdown code blocks
        if text.startswith("```json"):
            logger.debug("Removing ```json markdown wrapper")
            text = text[7:]
        elif text.startswith("```"):
            logger.debug("Removing markdown wrapper")
            text = text[3:]
        
        if text.endswith("```"):
            text = text[:-3]
        
        text = text.strip()
        
        try:
            result = json.loads(text)
            logger.info("Successfully parsed JSON response")
            return result
        except json.JSONDecodeError as e:
            logger.warning(f"Initial JSON parse failed: {str(e)}")
            logger.debug(f"Failed text: {text[:500]}...")
            
            # Try to find JSON in the response
            start = text.find('{')
            end = text.rfind('}') + 1
            if start >= 0 and end > start:
                logger.debug(f"Attempting to extract JSON from position {start} to {end}")
                try:
                    extracted = text[start:end]
                    result = json.loads(extracted)
                    logger.info("Successfully parsed JSON after extraction")
                    return result
                except Exception as extract_error:
                    logger.error(f"JSON extraction also failed: {str(extract_error)}")
            
            logger.error(f"All JSON parsing attempts failed. Response: {text[:1000]}")
            raise ValueError(f"Failed to parse JSON: {e}. Full response: {text}")

    
    @st.cache_data(ttl=3600, show_spinner=False)
    def analyze_storage(_self, buckets: List[Dict]) -> List[Dict]:
        """
        Analyzes storage buckets and suggests optimizations.
        Cached for 1 hour to improve performance and reduce API calls.
        
        Args:
            buckets: List of bucket metadata dictionaries
            
        Returns:
            List of optimization suggestions with:
            - bucket_name: str
            - issue: str
            - suggestion: str
            - estimated_savings_percent: float
        """
        # Limit and summarize bucket data to avoid token limits
        limited_buckets = buckets[:10]  # Only analyze first 10 buckets
        summarized = []
        for b in limited_buckets:
            summarized.append({
                'name': b.get('name', 'unknown'),
                'storage_class': b.get('storage_class', 'STANDARD'),
                'size_gb': round(b.get('size_bytes', 0) / (1024**3), 2),
                'location': b.get('location', 'unknown')
            })
        
        buckets_json = json.dumps(summarized, indent=2)
        
        prompt = f"""You are a GCS storage optimization expert. Analyze these storage buckets and suggest cost optimizations.

Buckets (showing {len(summarized)} of {len(buckets)} total):
{buckets_json}

Storage class costs per GB/month:
- STANDARD: $0.020
- NEARLINE: $0.010
- COLDLINE: $0.004
- ARCHIVE: $0.0012

Identify top 3 optimization opportunities:
1. Storage class optimization
2. Lifecycle rules
3. Cross-region improvements

Return ONLY valid JSON (no markdown):
[
    {{
        "bucket_name": "bucket name",
        "issue": "brief issue description",
        "suggestion": "specific recommendation",
        "estimated_savings_percent": 25.5
    }}
]

Provide exactly 3 suggestions with realistic savings."""
        
        try:
            logger.info(f"Starting storage analysis for {len(buckets)} buckets")
            response_text = _self._call_ai_with_retry(prompt, max_output_tokens=5000)
            result = _self._parse_json_response(response_text)
            
            # Validate response is a list
            if not isinstance(result, list):
                logger.error(f"AI response is not a list: {type(result)}")
                raise Exception("AI response must be a list of optimization suggestions")
            
            # Validate each suggestion has required keys
            required_keys = ["bucket_name", "issue", "suggestion", "estimated_savings_percent"]
            for i, suggestion in enumerate(result):
                for key in required_keys:
                    if key not in suggestion:
                        logger.error(f"Suggestion {i} missing key '{key}': {suggestion}")
                        raise Exception(f"Missing required key in suggestion: {key}")
            
            logger.info(f"Storage analysis successful. Generated {len(result)} suggestions")
            return result
        except Exception as e:
            logger.error(f"Storage analysis failed: {str(e)}", exc_info=True)
            raise Exception(f"Failed to analyze storage: {str(e)}")

    
    @st.cache_data(ttl=3600, show_spinner=False)
    def optimize_schedule(_self, schedules: List[Dict]) -> Dict:
        """
        Analyzes scheduled queries and suggests optimizations.
        Cached for 1 hour to improve performance and reduce API calls.
        
        Args:
            schedules: List of scheduled query metadata
            
        Returns:
            {
                "redundant_queries": List[str],
                "frequency_adjustments": List[Dict],
                "merge_opportunities": List[Dict],
                "materialized_view_candidates": List[str],
                "estimated_savings": float
            }
        """
        # Limit and summarize schedule data
        limited_schedules = schedules[:8]  # Only analyze first 8 schedules
        summarized = []
        for s in limited_schedules:
            summarized.append({
                'name': s.get('name', 'unknown'),
                'schedule': s.get('schedule', 'unknown'),
                'destination_table': s.get('destination_table', 'unknown')
            })
        
        schedules_json = json.dumps(summarized, indent=2)
        
        prompt = f"""You are a BigQuery scheduled query optimization expert. Analyze these scheduled queries.

Scheduled Queries (showing {len(summarized)} of {len(schedules)} total):
{schedules_json}

Identify top optimization opportunities. Keep responses brief.

Return ONLY valid JSON (no markdown):
{{
    "redundant_queries": ["max 2 query names"],
    "frequency_adjustments": [
        {{
            "query_name": "name",
            "current_frequency": "hourly",
            "suggested_frequency": "daily",
            "reasoning": "brief reason"
        }}
    ],
    "merge_opportunities": [
        {{
            "queries": ["query1", "query2"],
            "reasoning": "brief reason"
        }}
    ],
    "materialized_view_candidates": ["max 2 query names"],
    "estimated_savings": 35.5
}}

Limit to 2 items per category."""
        
        try:
            logger.info(f"Starting schedule optimization for {len(schedules)} scheduled queries")
            response_text = _self._call_ai_with_retry(prompt, max_output_tokens=5000)
            result = _self._parse_json_response(response_text)
            
            # Validate response structure
            required_keys = [
                "redundant_queries",
                "frequency_adjustments",
                "merge_opportunities",
                "materialized_view_candidates",
                "estimated_savings"
            ]
            for key in required_keys:
                if key not in result:
                    logger.error(f"Missing required key in AI response: {key}")
                    raise Exception(f"Missing required key in AI response: {key}")
            
            logger.info(f"Schedule optimization successful. Found {len(result['redundant_queries'])} redundant queries, "
                       f"{len(result['frequency_adjustments'])} frequency adjustments")
            return result
        except Exception as e:
            logger.error(f"Schedule optimization failed: {str(e)}", exc_info=True)
            raise Exception(f"Failed to optimize schedules: {str(e)}")

    
    @st.cache_data(ttl=3600, show_spinner=False)
    def optimize_ml_jobs(_self, jobs: List[Dict]) -> List[Dict]:
        """
        Analyzes ML jobs and suggests compute optimizations.
        Cached for 1 hour to improve performance and reduce API calls.
        
        Args:
            jobs: List of ML training job metadata
            
        Returns:
            List of optimization suggestions with:
            - job_name: str
            - current_config: Dict
            - suggested_config: Dict
            - optimization_type: str
            - estimated_savings_percent: float
        """
        # Limit and summarize job data - take first 3 jobs for optimization
        limited_jobs = jobs[:3]  # Only analyze first 3 jobs to ensure we get valid matches
        summarized = []
        job_names_list = []
        
        for j in limited_jobs:
            job_name = j.get('job_name', 'unknown')
            job_names_list.append(job_name)
            summarized.append({
                'job_name': job_name,
                'accelerator_type': j.get('accelerator_type', 'unknown'),
                'gpu_hours': j.get('gpu_hours', 0),
                'spot_vm': j.get('spot_vm', False),
                'estimated_cost': j.get('estimated_cost', 0)
            })
        
        jobs_json = json.dumps(summarized, indent=2)
        
        # Create explicit list of valid job names
        valid_job_names = "\n".join([f"  - {name}" for name in job_names_list])
        
        prompt = f"""You are a GCP ML compute optimization expert. Analyze these ML training jobs.

ML Jobs:
{jobs_json}

GPU costs: T4=$0.35/hr, V100=$2.48/hr, A100=$3.67/hr
Spot VMs: ~70% discount

🚨 CRITICAL RULES:
1. You MUST use ONLY these EXACT job names (copy-paste them):
{valid_job_names}

2. Return exactly {len(limited_jobs)} suggestions, one for each job above
3. Do NOT modify, abbreviate, or create new job names

For each job, suggest ONE optimization:
- Enable spot VMs (70% savings)
- Downgrade accelerator (A100→V100 or V100→T4)
- Combine both for maximum savings

Return ONLY valid JSON (no markdown, no code blocks):
[
    {{
        "job_name": "copy exact job_name from above list",
        "current_config": {{
            "accelerator_type": "current accelerator from input",
            "gpu_hours": gpu_hours from input,
            "spot_vm": false
        }},
        "suggested_config": {{
            "accelerator_type": "suggested accelerator (T4, V100, or A100)",
            "gpu_hours": same as current,
            "spot_vm": true or false
        }},
        "optimization_type": "spot_vm_enabled" or "accelerator_downgrade" or "spot_vm_and_downgrade",
        "estimated_savings_percent": realistic number between 30-85
    }}
]

Return exactly {len(limited_jobs)} suggestions with EXACT job names from the list above."""
        
        try:
            logger.info(f"Starting ML job optimization for {len(jobs)} jobs")
            response_text = _self._call_ai_with_retry(prompt, max_output_tokens=5000)
            result = _self._parse_json_response(response_text)
            
            # Validate response is a list
            if not isinstance(result, list):
                logger.error(f"AI response is not a list: {type(result)}")
                raise Exception("AI response must be a list of optimization suggestions")
            
            # Validate each suggestion has required keys
            required_keys = [
                "job_name",
                "current_config",
                "suggested_config",
                "optimization_type",
                "estimated_savings_percent"
            ]
            for i, suggestion in enumerate(result):
                for key in required_keys:
                    if key not in suggestion:
                        logger.error(f"Suggestion {i} missing key '{key}': {suggestion}")
                        raise Exception(f"Missing required key in suggestion: {key}")
            
            logger.info(f"ML job optimization successful. Generated {len(result)} suggestions")
            return result
        except Exception as e:
            logger.error(f"ML job optimization failed: {str(e)}", exc_info=True)
            raise Exception(f"Failed to optimize ML jobs: {str(e)}")
