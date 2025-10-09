"""BigQuery tools for OpenAI Agents SQL optimizer."""

import re
import json
from typing import Annotated
from openai_agents import function_tool
from google.cloud import bigquery

from src.common.env_setup import setup_aiplatform, GCP_PROJECT
from src.common.constants import SQL_ANTIPATTERNS


class BigQueryTools:
    """BigQuery tool implementations for OpenAI Agents."""

    def __init__(self):
        """Initialize BigQuery client with credentials."""
        credentials = setup_aiplatform()
        self.client = bigquery.Client(project=GCP_PROJECT, credentials=credentials)

    def get_table_metadata(self, table_ref: str) -> dict:
        """Get metadata for a BigQuery table.

        Args:
            table_ref: Full table reference like 'project.dataset.table'

        Returns:
            Dictionary with schema and table statistics
        """
        try:
            table = self.client.get_table(table_ref)

            columns = []
            for field in table.schema:
                columns.append(
                    {
                        "column_name": field.name,
                        "column_type": field.field_type,
                        "mode": field.mode,
                        "description": field.description or "",
                    }
                )

            return {
                "table_name": table.table_id,
                "dataset_name": table.dataset_id,
                "project_name": table.project,
                "columns": columns,
                "row_count": table.num_rows,
                "size_bytes": table.num_bytes,
                "partitioning": str(table.time_partitioning) if table.time_partitioning else None,
                "clustering": table.clustering_fields if table.clustering_fields else None,
            }
        except Exception as e:
            return {"error": f"Failed to get metadata for {table_ref}: {str(e)}"}

    def extract_table_references(self, sql: str) -> list:
        """Extract all table references from SQL query.

        Args:
            sql: SQL query string

        Returns:
            List of table references found in query
        """
        # BigQuery table pattern: project.dataset.table or `project.dataset.table`
        pattern = r"`?([a-zA-Z0-9_\-]+\.[a-zA-Z0-9_\-]+\.[a-zA-Z0-9_\-]+)`?"
        matches = re.findall(pattern, sql)
        return list(set(matches))

    def execute_query(self, sql: str) -> dict:
        """Execute SQL query and return performance statistics.

        Args:
            sql: SQL query to execute

        Returns:
            Dictionary with execution stats (bytes processed, time, etc.)
        """
        import time

        try:
            job_config = bigquery.QueryJobConfig()
            job_config.use_query_cache = False
            job_config.dry_run = False

            start_time = time.time()
            query_job = self.client.query(sql, job_config=job_config)
            query_job.result()  # Wait for query to complete
            end_time = time.time()

            job = self.client.get_job(query_job.job_id)

            return {
                "total_bytes_processed": job.total_bytes_processed or 0,
                "total_bytes_billed": job.total_bytes_billed or 0,
                "billing_tier": job.billing_tier or 0,
                "execution_time_seconds": end_time - start_time,
                "cache_hit": getattr(job, "cache_hit", False),
                "num_dml_affected_rows": job.num_dml_affected_rows or 0,
                "slot_ms": job.slot_millis or 0,
                "success": True,
            }
        except Exception as e:
            return {"error": f"Query execution failed: {str(e)}", "success": False}


# Initialize shared BigQuery tools instance
_bq_tools = BigQueryTools()


@function_tool
def get_antipattern_catalog(query: Annotated[str, "SQL query to analyze"]) -> str:
    """Get the comprehensive SQL antipattern catalog for analysis.

    This tool provides the full taxonomy of SQL antipatterns organized by category.
    Use this to understand what antipatterns to look for when analyzing queries.

    Args:
        query: The SQL query being analyzed

    Returns:
        JSON string with complete antipattern catalog and the query
    """
    catalog = {"query_to_analyze": query, "antipattern_categories": {}}

    for category, patterns in SQL_ANTIPATTERNS.items():
        catalog["antipattern_categories"][category] = {
            code: {
                "name": info["name"],
                "description": info["description"],
                "impact": info["impact"],
                "detection_hints": info.get("detection", []),
            }
            for code, info in patterns.items()
        }

    return json.dumps(catalog, indent=2)


@function_tool
def extract_query_tables(sql_query: Annotated[str, "SQL query to analyze"]) -> str:
    """Extract and analyze table references from SQL query.

    This tool identifies all tables referenced in the query and provides
    basic structural analysis (JOINs, CTEs, subqueries, etc.).

    Args:
        sql_query: The SQL query to analyze

    Returns:
        JSON string with extracted tables and query structure info
    """
    tables = _bq_tools.extract_table_references(sql_query)

    # Analyze query structure
    query_upper = sql_query.upper()
    structure = {
        "has_joins": " JOIN " in query_upper,
        "has_subqueries": "(" in sql_query and "SELECT" in query_upper,
        "has_cte": " WITH " in query_upper,
        "has_union": " UNION " in query_upper,
        "has_group_by": " GROUP BY " in query_upper,
        "has_order_by": " ORDER BY " in query_upper,
        "has_limit": " LIMIT " in query_upper,
        "has_wildcard_select": "SELECT *" in query_upper or "SELECT  *" in query_upper,
    }

    return json.dumps({"tables": tables, "structure": structure}, indent=2)


@function_tool
def get_table_schema(
    table_ref: Annotated[str, "Full table reference like 'project.dataset.table'"],
) -> str:
    """Get detailed schema and metadata for a BigQuery table.

    This tool fetches column names, types, row counts, size, partitioning,
    and clustering information for a specific table. Use this to understand
    table structure before optimizing queries.

    Args:
        table_ref: Full BigQuery table reference (project.dataset.table)

    Returns:
        JSON string with detailed table metadata
    """
    metadata = _bq_tools.get_table_metadata(table_ref)
    return json.dumps(metadata, indent=2)


@function_tool
def get_optimization_guidance(
    original_sql: Annotated[str, "Original SQL query"],
    detected_antipatterns: Annotated[
        str, 'JSON array of detected antipattern codes like ["WCD001", "CDT001"]'
    ],
    table_schemas: Annotated[
        str, "Optional JSON with table schema information from get_table_schema"
    ] = "{}",
) -> str:
    """Get optimization guidance based on detected antipatterns and BigQuery best practices.

    This tool provides context about the detected antipatterns and general BigQuery optimization
    principles to guide the creation of an optimized query. Use your expert knowledge along with
    this guidance to synthesize specific improvements.

    Args:
        original_sql: The original SQL query
        detected_antipatterns: JSON array of antipattern codes
        table_schemas: Optional JSON with table schema information

    Returns:
        JSON string with antipattern details and optimization guidance
    """
    try:
        antipattern_codes = json.loads(detected_antipatterns)
    except (json.JSONDecodeError, TypeError, ValueError):
        antipattern_codes = []

    # Get full antipattern details from catalog
    antipattern_details = []
    for code in antipattern_codes:
        for category, patterns in SQL_ANTIPATTERNS.items():
            if code in patterns:
                info = patterns[code]
                antipattern_details.append(
                    {
                        "code": code,
                        "category": category,
                        "name": info["name"],
                        "description": info["description"],
                        "impact": info["impact"],
                        "detection_hints": info.get("detection", []),
                    }
                )

    # General BigQuery optimization principles (guidance, not hardcoded mappings)
    guidance = {
        "original_sql": original_sql,
        "detected_antipatterns": antipattern_details,
        "bigquery_best_practices": {
            "performance": [
                "Use explicit column lists instead of SELECT * to reduce data scanned",
                "Use APPROX_COUNT_DISTINCT for approximate aggregations on large datasets",
                "Add LIMIT when using ORDER BY to prevent sorting large result sets",
                "Use UNION ALL instead of UNION when duplicate elimination is unnecessary",
                "Filter data early using WHERE clauses on partitioned/clustered columns",
                "Apply filters before JOINs to reduce data volume",
                "Avoid CAST/type conversion in JOIN keys - ensure type consistency at source",
            ],
            "readability": [
                "Use CTEs (WITH clauses) to break down complex queries",
                "Replace nested subqueries with JOINs or CTEs where possible",
                "Use meaningful table aliases",
                "Use explicit JOIN syntax instead of comma-separated tables",
            ],
            "data_quality": [
                "Handle NULL values explicitly with COALESCE or IS NULL/IS NOT NULL",
                "Ensure data type consistency across operations",
                "Use DISTINCT appropriately to handle duplicates",
            ],
        },
        "optimization_instructions": (
            "Based on the detected antipatterns and BigQuery best practices above, "
            "use your expert knowledge to create an optimized version of the query. "
            "Apply the relevant principles from the best practices that address the "
            "specific antipatterns detected. Maintain query semantics and result equivalence."
        ),
        "constraints": {
            "must_preserve": [
                "Result set columns (same columns in same order)",
                "Result ordering if ORDER BY is present",
                "Query semantics and business logic",
            ],
            "must_not": [
                "Assume additional filters not present in original query",
                "Change aggregation logic unless using approved approximations",
                "Require additional information beyond what's in the query",
            ],
        },
    }

    # Include table schema if provided
    try:
        schemas = json.loads(table_schemas)
        if schemas:
            guidance["table_schemas"] = schemas
    except (json.JSONDecodeError, TypeError, ValueError):
        pass

    return json.dumps(guidance, indent=2)


@function_tool
def execute_sql_query(sql_query: Annotated[str, "SQL query to execute"]) -> str:
    """Execute a SQL query in BigQuery and return performance statistics.

    This tool runs the query and collects execution metrics like bytes processed,
    execution time, and cost estimates. Use this to evaluate query performance
    before and after optimization.

    Args:
        sql_query: The SQL query to execute

    Returns:
        JSON string with execution statistics
    """
    stats = _bq_tools.execute_query(sql_query)
    return json.dumps(stats, indent=2)
