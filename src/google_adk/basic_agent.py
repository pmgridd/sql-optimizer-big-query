import os
import json
import tempfile
import re
import time
from typing import List, Optional, Dict, Any
import vertexai
from vertexai import agent_engines
from google.oauth2 import service_account
from google.cloud import bigquery
from dotenv import load_dotenv
from google.adk import Agent
from google.adk.tools.bigquery import BigQueryCredentialsConfig
from google.adk.tools.bigquery import BigQueryToolset
from google.adk.tools.bigquery.config import BigQueryToolConfig
from google.adk.tools.bigquery.config import WriteMode
from pydantic import BaseModel
import google.auth

load_dotenv()

GCP_REGION = os.getenv("GCP_REGION", "us-central1")
GCP_PROJECT = os.getenv("GCP_PROJECT", "gd-gcp-rnd-analytical-platform")


# Inline AgentResponse model
class AgentResponse(BaseModel):
    """Response model for SQL optimization agents."""

    antipatterns: List[str]
    optimized_sql: Optional[str] = None
    explanation: Optional[str] = None


# Inline SQL antipatterns catalog
SQL_ANTIPATTERNS = {
    "PERFORMANCE": {
        "FTS001": {
            "name": "Full Table Scan",
            "description": "Query scans entire table without using indexes or partitioning",
            "impact": "HIGH",
        },
        "IJN001": {
            "name": "Inefficient Join",
            "description": "Join operation without proper indexing or filtering",
            "impact": "HIGH",
        },
        "LDT001": {
            "name": "Large Data Transfer",
            "description": "Query transfers excessive amounts of data",
            "impact": "HIGH",
        },
        "NIN001": {
            "name": "No Index Usage",
            "description": "Query doesn't utilize available indexes",
            "impact": "MEDIUM",
        },
        "ORC001": {
            "name": "Ordering Large Result Sets",
            "description": "ORDER BY on large datasets without LIMIT",
            "impact": "HIGH",
        },
        "IMP001": {
            "name": "Implicit Data Type Conversion",
            "description": "Automatic type conversion affecting performance",
            "impact": "MEDIUM",
        },
    },
    "DATA_QUALITY": {
        "NUL001": {
            "name": "Null Value Handling",
            "description": "Improper handling of NULL values",
            "impact": "MEDIUM",
        },
        "DTM001": {
            "name": "Data Type Mismatch",
            "description": "Incompatible data types in operations",
            "impact": "HIGH",
        },
        "DUP001": {
            "name": "Duplicate Records",
            "description": "Query may return duplicate records unintentionally",
            "impact": "MEDIUM",
        },
        "UDF001": {
            "name": "User Defined Function Overuse",
            "description": "Excessive use of UDFs affecting performance",
            "impact": "MEDIUM",
        },
    },
    "COMPLEXITY": {
        "NSQ001": {
            "name": "Nested Subqueries",
            "description": "Deeply nested subqueries reducing readability",
            "impact": "MEDIUM",
        },
        "CJN001": {
            "name": "Complex Join Chains",
            "description": "Multiple complex joins in single query",
            "impact": "MEDIUM",
        },
        "CTE001": {
            "name": "Common Table Expression Overuse",
            "description": "Excessive or unnecessary CTEs",
            "impact": "LOW",
        },
        "ISJ001": {
            "name": "Implicit Self Join",
            "description": "Self-joins that could be optimized",
            "impact": "MEDIUM",
        },
    },
    "BEST_PRACTICE": {
        "WCD001": {
            "name": "Wildcard in SELECT",
            "description": "Using SELECT * instead of specific columns",
            "impact": "HIGH",
        },
        "ALS001": {
            "name": "Ambiguous Column References",
            "description": "Column references without table aliases",
            "impact": "LOW",
        },
        "HNT001": {
            "name": "Hard-coded Values",
            "description": "Hard-coded values that should be parameterized",
            "impact": "LOW",
        },
        "DSD001": {
            "name": "Deprecated SQL Dialect",
            "description": "Using deprecated SQL syntax or functions",
            "impact": "MEDIUM",
        },
    },
    "SECURITY": {
        "INJ001": {
            "name": "SQL Injection Risk",
            "description": "Query vulnerable to SQL injection",
            "impact": "CRITICAL",
        },
        "PRM001": {
            "name": "Permission Escalation",
            "description": "Query might access unauthorized data",
            "impact": "HIGH",
        },
        "EXE001": {
            "name": "Excessive Permissions",
            "description": "Query requires more permissions than necessary",
            "impact": "MEDIUM",
        },
    },
    "MAINTAINABILITY": {
        "CMT001": {
            "name": "Missing Comments",
            "description": "Complex query lacks explanatory comments",
            "impact": "LOW",
        },
        "FMT001": {
            "name": "Poor Formatting",
            "description": "Query is poorly formatted and hard to read",
            "impact": "LOW",
        },
        "MAG001": {
            "name": "Magic Numbers",
            "description": "Unexplained numeric constants in query",
            "impact": "LOW",
        },
        "UNC001": {
            "name": "Unclear Naming",
            "description": "Poor naming conventions for aliases and variables",
            "impact": "LOW",
        },
    },
}


def extract_query_tables_tool(sql_query: str) -> str:
    """Extract table references from SQL query."""
    try:
        # Use regex to find table references in BigQuery format
        pattern = r"`([^`]+\.[^`]+\.[^`]+)`|FROM\s+([a-zA-Z0-9_-]+\.[a-zA-Z0-9_-]+\.[a-zA-Z0-9_-]+)"
        matches = re.findall(pattern, sql_query, re.IGNORECASE)

        tables = []
        for match in matches:
            table = match[0] if match[0] else match[1]
            if table and table not in tables:
                tables.append(table)

        if not tables:
            return "no_tables_found"

        return ", ".join(tables)

    except Exception as e:
        return f"Error extracting tables: {str(e)}"


def analyze_sql_antipatterns_tool(sql_query: str, table_metadata: Optional[str] = None) -> str:
    """Provide the comprehensive antipattern catalog for agent analysis."""
    catalog = "SQL ANTIPATTERN CATALOG:\n\n"

    for category, patterns in SQL_ANTIPATTERNS.items():
        catalog += f"{category}:\n"
        for code, pattern_info in patterns.items():
            catalog += f"  {code}: {pattern_info['name']} - {pattern_info['description']} (Impact: {pattern_info['impact']})\n"
        catalog += "\n"

    catalog += f"\nSQL QUERY TO ANALYZE:\n{sql_query}\n\n"
    catalog += "Please analyze the query and identify which antipattern codes apply."

    return catalog


def parse_table_reference_tool(table_ref: str) -> str:
    """Parse a table reference string into components."""
    parts = table_ref.strip("`").split(".")
    if len(parts) == 3:
        project, dataset, table = parts
        return f"Project: {project}, Dataset: {dataset}, Table: {table}"
    else:
        return f"Invalid table reference format: {table_ref}. Expected: project.dataset.table"


def get_query_performance_stats(sql: str) -> Dict[str, Any]:
    """
    Execute a SQL query and return performance statistics.

    Args:
        sql: The SQL query to execute

    Returns:
        Dictionary containing performance metrics like bytes processed, execution time, etc.
    """
    # Get credentials from environment/default
    try:
        credentials, _ = google.auth.default()
        client = bigquery.Client(credentials=credentials)
    except Exception:
        client = bigquery.Client()

    job_config = bigquery.QueryJobConfig()
    job_config.use_query_cache = False

    start_time = time.time()
    query_job = client.query(sql, job_config=job_config)
    query_job.result()  # Wait for completion
    end_time = time.time()

    job = client.get_job(query_job.job_id)

    return {
        "total_bytes_processed": job.estimated_bytes_processed or 0,
        "total_bytes_billed": job.total_bytes_billed or 0,
        "billing_tier": job.billing_tier or 0,
        "execution_time_seconds": end_time - start_time,
        "cache_hit": getattr(job, "cache_hit", False),
        "num_dml_affected_rows": job.num_dml_affected_rows or 0,
        "sql": sql,
    }


def create_standalone_agent(credentials=None):
    """Create a standalone SQL optimization agent."""
    # Configure BigQuery toolset
    tool_config = BigQueryToolConfig(write_mode=WriteMode.BLOCKED)

    if credentials:
        credentials_config = BigQueryCredentialsConfig(credentials=credentials)
    else:
        application_default_credentials, _ = google.auth.default()
        credentials_config = BigQueryCredentialsConfig(credentials=application_default_credentials)

    bigquery_toolset = BigQueryToolset(
        credentials_config=credentials_config, bigquery_tool_config=tool_config
    )

    return Agent(
        model="gemini-2.0-flash",
        name="sql_optimizer_agent",
        instruction="""
        You are a Senior Data Engineer specializing in complex SQL transformations.

        **PRIMARY MISSION:**
        Analyze SQL queries and provide optimized versions that improve performance, reduce costs, and follow BigQuery best practices while maintaining functional equivalence.

        **CORE WORKFLOW - Execute in this exact order:**

        1. **SQL Query Analysis:**
        - Extract all table references from the query using extract_query_tables_tool
        - Parse BigQuery table references (format: project.dataset.table_id)
        - Gather schema information for each table using BigQuery tools (column names, types, row counts, table sizes)

        2. **Antipattern Detection:**
        - Use analyze_sql_antipatterns_tool to get the complete catalog of available antipattern codes
        - This tool provides the comprehensive list of all antipatterns organized by category:
            * PERFORMANCE (FTS001, IJN001, LDT001, NIN001, ORC001, IMP001, etc.)
            * DATA_QUALITY (NUL001, DTM001, DUP001, UDF001, etc.)
            * COMPLEXITY (NSQ001, CJN001, CTE001, ISJ001, etc.)
            * BEST_PRACTICE (WCD001, ALS001, HNT001, DSD001, etc.)
            * SECURITY (INJ001, PRM001, EXE001, etc.)
            * MAINTAINABILITY (CMT001, FMT001, MAG001, UNC001, etc.)
        - Analyze the SQL query against the catalog and intelligently select applicable antipattern codes
        - Use your expert knowledge to identify which patterns actually apply to the specific query

        3. **Optimization Strategy:**
        - Based on detected antipatterns and table metadata, propose improvements
        - Your improvement strategies should be STRICTLY analytical
        - NEVER use additional assumptions or require more information
        - Proposed queries must return equivalent data to the original
        - Same columns must be returned with same ordering (if ORDER BY exists)
        - Consider approximations for efficiency where appropriate (e.g., APPROX_COUNT_DISTINCT)

        4. **Query Optimization:**
        - Based on antipattern analysis and table metadata, reason about optimizations
        - Generate improved SQL query variants that address detected issues
        - Ensure all optimizations maintain query correctness and equivalence

        5. **Performance Evaluation:**
        - Use get_query_performance_stats tool to execute both original and optimized queries
        - Compare execution statistics: total_bytes_processed, total_bytes_billed, execution_time_seconds
        - Calculate cost savings and performance improvements
        - Provide clear recommendation with quantified improvements (e.g., "42% reduction in bytes processed")

        **OPTIMIZATION PRINCIPLES:**
        - Optimize JOINs (explicit syntax, filter before joining)
        - Use approximation functions when appropriate
        - Leverage BigQuery partitioning and clustering

        **RESPONSE FORMAT:**
        IMPORTANT: Your response must be a JSON object matching this exact schema:
        {
            "antipatterns": ["WCD001", "CDT001"],  // List of detected antipattern codes from the catalog
            "optimized_sql": "SELECT col1, col2 FROM...",  // Optimized SQL query or null
            "explanation": "Applied SELECT column specification to reduce data transfer..."  // Brief optimization explanation or null
        }

        The antipatterns field should contain only valid codes from the catalog provided by analyze_sql_antipatterns_tool.
        Use your intelligence to determine which antipattern codes actually apply to the specific SQL query being analyzed.

        **CONSTRAINTS:**
        - Never modify query logic or result structure
        - Maintain all ORDER BY requirements exactly
        - Only suggest improvements that don't require additional data
        - All optimized queries must be valid BigQuery SQL

        Execute this workflow systematically for every SQL optimization request.
        """,
        tools=[
            extract_query_tables_tool,
            parse_table_reference_tool,
            bigquery_toolset,
            analyze_sql_antipatterns_tool,
            get_query_performance_stats,
        ],
    )


def deploy():
    """Deploy ADK agent to Vertex AI Agent Engine."""

    # Setup credentials similar to env_setup.py
    GOOGLE_APPLICATION_CREDENTIALS = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")

    # Create temporary file for service account so all GCP services can access it
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        f.write(GOOGLE_APPLICATION_CREDENTIALS)
        temp_creds_path = f.name
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = temp_creds_path

    credentials = service_account.Credentials.from_service_account_info(
        json.loads(GOOGLE_APPLICATION_CREDENTIALS)
    )

    staging_bucket = os.getenv("ADK_STAGING_BUCKET")

    print(f"Deploying to project: {GCP_PROJECT}")

    vertexai.init(
        project=GCP_PROJECT,
        location=GCP_REGION,
        staging_bucket=staging_bucket,
        credentials=credentials,
    )

    # Create standalone agent without external dependencies
    standalone_agent = create_standalone_agent(credentials)

    # Deploy agent
    remote_app = agent_engines.create(
        display_name="sql-optimizer-adk-agent-standalone",
        agent_engine=standalone_agent,
        requirements=[
            "google-cloud-aiplatform[adk,agent_engines]>=1.95.1",
            "google-adk>=1.15.0",
            "python-dotenv>=1.0.1",
            "pydantic>=2.0.0",
        ],
    )

    print(f"Deployed: {remote_app.resource_name}")
    return remote_app.resource_name


if __name__ == "__main__":
    deploy()
