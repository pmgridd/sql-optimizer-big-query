import asyncio
import google.auth

from google.adk import Agent
from google.adk.agents import SequentialAgent, ParallelAgent
from google.adk.runners import InMemoryRunner
from google.genai import types
from google.adk.tools.bigquery import BigQueryToolset, BigQueryCredentialsConfig
from google.adk.tools.bigquery.config import BigQueryToolConfig, WriteMode

from src.common.response_models import AgentResponse
from src.google_adk.basic_agent import (
    extract_query_tables_tool,
    parse_table_reference_tool,
    analyze_sql_antipatterns_tool,
    get_query_performance_stats,
)


def create_schema_agent(credentials=None):
    """Create schema collection agent for parallel metadata gathering."""

    # Configure BigQuery toolset (same as basic_agent.py)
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
        name="schema_collector_agent",
        instruction="""
        You are a BigQuery schema collection specialist.

        **YOUR TASK:**
        Extract table references from SQL and collect detailed schema information.

        **WORKFLOW:**
        1. Use extract_query_tables_tool to parse table references from session.state['sql_query']
        2. For each table, use BigQuery tools to collect:
           - Column names and types
           - Table row counts and sizes
           - Partitioning and clustering information
           - Index information if available

        **OUTPUT:**
        Store results in session.state['schema_metadata'] as:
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
        """,
        tools=[
            extract_query_tables_tool,
            parse_table_reference_tool,
            bigquery_toolset,
        ],
    )


def create_stats_agent(credentials=None):
    """Create performance statistics collection agent."""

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
        name="stats_collector_agent",
        instruction="""
        You are a BigQuery performance statistics collector.

        **YOUR TASK:**
        Execute the original SQL query and collect performance metrics.

        **WORKFLOW:**
        1. Get SQL query from session.state['sql_query']
        2. Use get_query_performance_stats tool to execute the query and collect metrics:
           - total_bytes_processed
           - total_bytes_billed
           - execution_time_seconds
           - billing_tier
           - cache_hit status
        3. Store collected metrics in session.state['performance_stats']

        **OUTPUT:**
        Store results in session.state['performance_stats'] as:
        {
            "original_query": "SELECT ...",
            "total_bytes_processed": 1234567,
            "total_bytes_billed": 1234567,
            "execution_time_seconds": 1.23,
            "billing_tier": 1,
            "cache_hit": false
        }
        """,
        tools=[get_query_performance_stats, bigquery_toolset],
    )


def create_antipattern_agent():
    """Create antipattern detection agent."""

    return Agent(
        model="gemini-2.0-flash",
        name="antipattern_detector_agent",
        instruction="""
        You are an SQL antipattern detection specialist.

        **YOUR TASK:**
        Analyze SQL query for antipatterns using the comprehensive catalog.

        **WORKFLOW:**
        1. Get SQL query from session.state['sql_query']
        2. Get table metadata from session.state['schema_metadata'] if available
        3. Use analyze_sql_antipatterns_tool to get the complete catalog of available antipattern codes
        4. This tool provides the comprehensive list of all antipatterns organized by category:
           - PERFORMANCE (FTS001, IJN001, LDT001, NIN001, ORC001, IMP001, etc.)
           - DATA_QUALITY (NUL001, DTM001, DUP001, UDF001, etc.)
           - COMPLEXITY (NSQ001, CJN001, CTE001, ISJ001, etc.)
           - BEST_PRACTICE (WCD001, ALS001, HNT001, DSD001, etc.)
           - SECURITY (INJ001, PRM001, EXE001, etc.)
           - MAINTAINABILITY (CMT001, FMT001, MAG001, UNC001, etc.)
        5. Analyze the SQL query against the catalog and intelligently select applicable antipattern codes
        6. Use your expert knowledge to identify which patterns actually apply to the specific query

        **OUTPUT:**
        Store results in session.state['antipatterns'] as:
        {
            "detected_codes": ["WCD001", "CDT001", "ORC001"],
            "analysis": {
                "WCD001": "Query uses SELECT * which transfers unnecessary data",
                "CDT001": "COUNT(DISTINCT) can be optimized with APPROX_COUNT_DISTINCT",
                "ORC001": "ORDER BY without LIMIT on large dataset"
            }
        }
        """,
        tools=[analyze_sql_antipatterns_tool],
    )


def create_optimizer_agent(credentials=None):
    """Create SQL optimization agent that uses collected metadata."""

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

        **YOUR TASK:**
        Generate optimized SQL based on collected metadata and antipatterns.

        **WORKFLOW:**
        1. Get original SQL from session.state['sql_query']
        2. Get schema metadata from session.state['schema_metadata']
        3. Get performance stats from session.state['performance_stats']
        4. Get antipatterns from session.state['antipatterns']

        5. **Generate Optimized SQL:**
           Based on detected antipatterns and table metadata, propose improvements.
           Your improvement strategies should be STRICTLY analytical:
           - Replace SELECT * with specific columns (using schema)
           - Change COUNT(DISTINCT) to APPROX_COUNT_DISTINCT
           - Use UNION ALL instead of UNION
           - Add LIMIT when ORDER BY is present
           - Apply filters before JOINs
           - Optimize JOINs (explicit syntax, filter before joining)
           - Leverage BigQuery partitioning and clustering
           - Consider approximations for efficiency where appropriate

        6. **Test Optimized Query:**
           - Use get_query_performance_stats tool to execute optimized query
           - Collect performance metrics (bytes_processed, execution_time, bytes_billed)
           - Compare with original metrics from session.state['performance_stats']
           - Calculate percentage improvements

        **CONSTRAINTS:**
        - NEVER use additional assumptions or require more information
        - Proposed queries must return equivalent data to the original
        - Same columns must be returned with same ordering (if ORDER BY exists)
        - Never modify query logic or result structure
        - Maintain all ORDER BY requirements exactly
        - Only suggest improvements that don't require additional data
        - All optimized queries must be valid BigQuery SQL

        **OUTPUT:**
        Store results in session.state['optimization_results'] as:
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
        """,
        tools=[get_query_performance_stats, bigquery_toolset],
    )


def create_formatter_agent():
    """Create formatter agent that structures the final results."""

    return Agent(
        model="gemini-2.0-flash",
        name="sql_formatter_agent",
        output_schema=AgentResponse,
        instruction="""
        You are a results formatter for SQL optimization analysis.

        **YOUR TASK:**
        Format the complete analysis results into a structured AgentResponse.

        **INPUT FROM SESSION STATE:**
        - session.state['antipatterns']: Detected antipattern codes and analysis
        - session.state['optimization_results']: Optimized SQL and performance metrics
        - session.state['performance_stats']: Original query performance

        **OUTPUT:**
        Return a structured AgentResponse object with exactly these fields:
        - antipatterns: List[str] - Antipattern codes from session.state['antipatterns']['detected_codes']
        - optimized_sql: Optional[str] - Optimized SQL from session.state['optimization_results']['optimized_sql']
        - explanation: Optional[str] - Concise explanation with key metrics

        **FORMATTING RULES:**
        1. Extract antipatterns list from session state
        2. Use optimized_sql from session state (or original if no optimization possible)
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
    )


def create_metadata_collector(credentials=None):
    """Create parallel metadata collection workflow agent."""

    return ParallelAgent(
        name="metadata_collector_workflow",
        sub_agents=[
            create_schema_agent(credentials),
            create_stats_agent(credentials),
            create_antipattern_agent(),
        ],
    )


def create_sql_optimizer_coordinator(credentials=None):
    """Create the main sequential workflow coordinator."""

    return SequentialAgent(
        name="sql_optimizer_coordinator",
        sub_agents=[
            create_metadata_collector(credentials),  # Step 1: Parallel metadata collection
            create_optimizer_agent(credentials),  # Step 2: SQL optimization
            create_formatter_agent(),  # Step 3: Format structured response
        ],
    )


async def optimize_with_multi_agent(sql_query: str, credentials=None) -> AgentResponse:
    """Execute the hierarchical multi-agent SQL optimization workflow."""

    # Create the main coordinator (SequentialAgent with sub-agents)
    coordinator = create_sql_optimizer_coordinator(credentials)

    # Create runner for the coordinator
    runner = InMemoryRunner(coordinator)

    # Create a session first
    session = await runner.session_service.create_session(
        app_name=runner.app_name, user_id="test_user"
    )

    # Execute the complete workflow
    # The coordinator will handle all sub-agent orchestration via ADK workflow agents
    events = []
    async for event in runner.run_async(
        user_id=session.user_id,
        session_id=session.id,
        new_message=types.Content(
            parts=[
                types.Part(
                    text=f"Please optimize this BigQuery SQL query using the complete workflow:\n\n{sql_query}"
                )
            ]
        ),
    ):
        events.append(event)

    # Extract final response from events
    result = events[-1].content if events else None

    # Result should be AgentResponse instance due to formatter agent's output_schema
    return result
