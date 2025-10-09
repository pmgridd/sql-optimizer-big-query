"""Minimalistic SQL analysis tools for Google ADK Agent matching CrewAI approach."""

import re
from typing import List, Optional
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from common.constants import SQL_ANTIPATTERNS
from ..models import QueryAnalysis, Antipattern, SchemaInfo, ColumnInfo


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
    """Provide the comprehensive antipattern catalog for agent analysis.

    Returns the complete list of available antipattern codes and descriptions
    so the agent can intelligently identify which ones apply to the given SQL query.
    """
    catalog = "SQL ANTIPATTERN CATALOG:\n\n"

    for category, patterns in SQL_ANTIPATTERNS.items():
        catalog += f"{category}:\n"
        for code, pattern_info in patterns.items():
            catalog += f"  {code}: {pattern_info['name']} - {pattern_info['description']} (Impact: {pattern_info['impact']})\n"
        catalog += "\n"

    catalog += f"\nSQL QUERY TO ANALYZE:\n{sql_query}\n\n"
    catalog += "Please analyze the query and identify which antipattern codes apply."

    return catalog


def parse_table_reference_tool(table_ref: str) -> SchemaInfo:
    """Parse a table reference string into components for metadata retrieval."""
    parts = table_ref.strip("`").split(".")
    if len(parts) == 3:
        project, dataset, table = parts
        return SchemaInfo(
            table_name=table,
            dataset_name=dataset,
            gcp_project_name=project,
            columns=[],  # Will be populated by BigQuery tools
            row_count=None,
            size_bytes=None,
        )
    else:
        raise ValueError(
            f"Invalid table reference format: {table_ref}. Expected: project.dataset.table"
        )
