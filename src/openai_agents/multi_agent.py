"""Multi-agent SQL optimization workflow using OpenAI Agents SDK."""

from typing import Dict, Any
from agents import Agent, Runner, context_var
from src.common.response_models import AgentResponse
from src.openai_agents.tools import (
    extract_query_tables,
    get_table_schema,
    execute_sql_query,
    get_antipattern_catalog,
)


# Shared context for passing data between agents
workflow_context = context_var("workflow_context", dict)


schema_collector_agent = Agent(
    name="Schema Collector",
    instructions="""
    You are a BigQuery schema collection specialist.

    **YOUR TASK:**
    Extract table references from SQL and collect detailed schema information.

    **WORKFLOW:**
    1. Get the SQL query from workflow context: workflow_context['sql_query']
    2. Use extract_query_tables tool to parse table references
    3. For each table found, use get_table_schema tool to collect:
       - Column names and types
       - Table row counts and sizes
       - Partitioning and clustering information

    **OUTPUT:**
    Store results in workflow_context['schema_metadata'] as a dictionary:
    {
        "tables": [
            {
                "table_ref": "project.dataset.table",
                "columns": [{"name": "col1", "type": "STRING"}, ...],
                "row_count": 1000000,
                "size_bytes": 1234567,
                "partitioning": "DATE(_PARTITIONTIME)",
                "clustering": ["col1", "col2"]
            }
        ]
    }

    Return a brief summary of what you collected.
    """,
    tools=[extract_query_tables, get_table_schema],
    context=workflow_context,
)


performance_collector_agent = Agent(
    name="Performance Collector",
    instructions="""
    You are a BigQuery performance statistics collector.

    **YOUR TASK:**
    Execute the original SQL query and collect performance metrics.

    **WORKFLOW:**
    1. Get the SQL query from workflow context: workflow_context['sql_query']
    2. Use execute_sql_query tool to execute query and collect:
       - total_bytes_processed
       - total_bytes_billed
       - execution_time_seconds
       - billing_tier
       - cache_hit status

    **OUTPUT:**
    Store results in workflow_context['performance_stats'] as:
    {
        "original_query": "SELECT ...",
        "total_bytes_processed": 1234567,
        "total_bytes_billed": 1234567,
        "execution_time_seconds": 1.23,
        "billing_tier": 1,
        "cache_hit": false
    }

    Return a brief summary of the performance metrics.
    """,
    tools=[execute_sql_query],
    context=workflow_context,
)


antipattern_detector_agent = Agent(
    name="Antipattern Detector",
    instructions="""
    You are an SQL antipattern detection specialist.

    **YOUR TASK:**
    Analyze SQL query for antipatterns using the comprehensive catalog.

    **WORKFLOW:**
    1. Get the SQL query from workflow context: workflow_context['sql_query']
    2. Use get_antipattern_catalog tool to get the complete catalog
    3. Intelligently analyze which antipattern codes apply to this specific query
    4. Consider categories:
       - PERFORMANCE (FTS001, IJN001, LDT001, NIN001, ORC001, IMP001, etc.)
       - DATA_QUALITY (NUL001, DTM001, DUP001, UDF001, etc.)
       - COMPLEXITY (NSQ001, CJN001, CTE001, ISJ001, etc.)
       - BEST_PRACTICE (WCD001, ALS001, HNT001, DSD001, etc.)
       - SECURITY (INJ001, PRM001, EXE001, etc.)
       - MAINTAINABILITY (CMT001, FMT001, MAG001, UNC001, etc.)

    **OUTPUT:**
    Store results in workflow_context['antipatterns'] as:
    {
        "detected_codes": ["WCD001", "CDT001", "ORC001"],
        "analysis": {
            "WCD001": "Query uses SELECT * which transfers unnecessary data",
            "CDT001": "COUNT(DISTINCT) can be optimized with APPROX_COUNT_DISTINCT",
            "ORC001": "ORDER BY without LIMIT on large dataset"
        }
    }

    Return a brief summary of detected antipatterns.
    """,
    tools=[get_antipattern_catalog],
    context=workflow_context,
)


sql_optimizer_agent = Agent(
    name="SQL Optimizer",
    instructions="""
    You are a Senior Data Engineer specializing in complex SQL transformations.

    **YOUR TASK:**
    Generate optimized SQL based on collected metadata and antipatterns.

    **WORKFLOW:**
    1. Get data from workflow context:
       - Original SQL: workflow_context['sql_query']
       - Schema info: workflow_context['schema_metadata']
       - Performance: workflow_context['performance_stats']
       - Antipatterns: workflow_context['antipatterns']

    2. **Generate Optimized SQL** based on antipatterns:
       - Change COUNT(DISTINCT) to APPROX_COUNT_DISTINCT
       - Use UNION ALL instead of UNION
       - Apply filters before JOINs
       - Optimize JOINs (explicit syntax, filter before joining)
       - Leverage BigQuery partitioning and clustering

    3. **Test Optimized Query:**
       - Use execute_sql_query tool to execute optimized query
       - Compare with original metrics from workflow_context['performance_stats']
       - Calculate percentage improvements

    **CONSTRAINTS:**
    - NEVER use additional assumptions or require more information
    - Proposed queries must return equivalent data to the original
    - Same columns must be returned with same ordering (if ORDER BY exists)
    - Never modify query logic or result structure
    - All optimized queries must be valid BigQuery SQL

    **OUTPUT:**
    Store results in workflow_context['optimization_results'] as:
    {
        "optimized_sql": "SELECT col1, col2 FROM...",
        "optimizations_applied": [
            "Replaced SELECT * with specific columns",
            "Changed COUNT(DISTINCT) to APPROX_COUNT_DISTINCT"
        ],
        "optimized_metrics": {
            "bytes_processed": 123456,
            "execution_time_seconds": 0.45,
            "bytes_billed": 123456
        },
        "improvement_percentage": {
            "bytes_processed": 90.0,
            "execution_time": 63.4
        }
    }

    Return a brief summary of optimizations applied.
    """,
    tools=[execute_sql_query],
    context=workflow_context,
)


response_formatter_agent = Agent(
    name="Response Formatter",
    output_type=AgentResponse,
    instructions="""
    You are a results formatter for SQL optimization analysis.

    **YOUR TASK:**
    Format the complete analysis results into a structured AgentResponse.

    **INPUT FROM WORKFLOW CONTEXT:**
    - workflow_context['antipatterns']: Detected antipattern codes and analysis
    - workflow_context['optimization_results']: Optimized SQL and performance metrics
    - workflow_context['performance_stats']: Original query performance

    **OUTPUT:**
    Return a structured AgentResponse object with exactly these fields:
    - antipatterns: List[str] - Antipattern codes from workflow_context['antipatterns']['detected_codes']
    - optimized_sql: Optional[str] - Optimized SQL from workflow_context['optimization_results']['optimized_sql']
    - explanation: Optional[str] - Concise explanation with key metrics

    **FORMATTING RULES:**
    1. Extract antipatterns list from workflow context
    2. Use optimized_sql from workflow context (or original if no optimization possible)
    3. Format explanation to include:
       - Summary of antipatterns detected
       - Key optimizations applied
       - Performance improvements with percentages
       Example: "Detected WCD001 (wildcard SELECT) and CDT001 (COUNT DISTINCT).
                 Replaced SELECT * with 5 columns, changed COUNT DISTINCT to
                 APPROX_COUNT_DISTINCT. Reduced bytes processed by 85% (from 1.2GB
                 to 180MB) and execution time by 63% (from 1.23s to 0.45s)."

    Keep explanation concise but informative. Focus on quantifiable improvements.
    """,
    context=workflow_context,
)


coordinator_agent = Agent(
    name="SQL Optimization Coordinator",
    instructions="""
    You are the coordinator for the SQL optimization workflow.

    **YOUR TASK:**
    Orchestrate a multi-step SQL optimization process using specialized agents as tools.

    **WORKFLOW:**

    1. **Initialize Context:**
       - Store the input SQL query in workflow_context['sql_query']

    2. **Parallel Metadata Collection (run these 3 agents concurrently):**
       - Invoke Schema Collector agent
       - Invoke Performance Collector agent
       - Invoke Antipattern Detector agent

       These agents will populate workflow_context with:
       - schema_metadata
       - performance_stats
       - antipatterns

    3. **Sequential Optimization:**
       - Invoke SQL Optimizer agent (uses metadata from step 2)
       - Agent will populate workflow_context['optimization_results']

    4. **Format Response:**
       - Invoke Response Formatter agent
       - This agent returns the final structured AgentResponse

    **IMPORTANT:**
    - Execute step 2 agents in parallel for efficiency
    - Wait for all step 2 agents to complete before step 3
    - Ensure all context is properly set before invoking each agent
    - Return the final AgentResponse from step 4
    """,
    tools=[
        schema_collector_agent,
        performance_collector_agent,
        antipattern_detector_agent,
        sql_optimizer_agent,
        response_formatter_agent,
    ],
    context=workflow_context,
)


async def optimize_with_multi_agent(sql_query: str) -> AgentResponse:
    """Execute the hierarchical multi-agent SQL optimization workflow.

    Args:
        sql_query: SQL query to optimize

    Returns:
        AgentResponse with antipatterns, optimized SQL, and explanation
    """
    # Initialize workflow context
    ctx = {
        "sql_query": sql_query,
        "schema_metadata": {},
        "performance_stats": {},
        "antipatterns": {},
        "optimization_results": {},
    }

    # Run coordinator agent
    result = await Runner.run(
        coordinator_agent,
        f"Please optimize this BigQuery SQL query using the complete workflow:\n\n{sql_query}",
        context={"workflow_context": ctx},
    )

    # The coordinator returns the formatted AgentResponse
    return result.final_output
