"""
Basic functional evaluation tests for SQL optimization agents.

Tests antipattern detection and optimization quality across all agent implementations
via their REST endpoints.
"""

import asyncio
import logging
import re
import sys
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
import pytest
import vertexai
import yaml
from vertexai import agent_engines

from src.common.constants import SQL_ANTIPATTERNS

# Add project root to path for imports to work
project_root = Path(__file__).parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))


logger = logging.getLogger(__name__)


# Agent configurations
AGENTS = {
    # "lgraph": {"url": "http://localhost:8880", "endpoint": "/analyze"},
    # "crewai": {"url": "http://localhost:8880", "endpoint": "/analyze"},
    # "crewai_crew": {"url": "http://localhost:8880", "endpoint": "/analyze_crew"},
    # "openai_basic": {"url": "http://localhost:8882", "endpoint": "/analyze_basic"},
    # "adk_basic": {"url": "http://localhost:8881", "endpoint": "/analyze_basic"},
    "adk_multi": {"url": "http://localhost:8881", "endpoint": "/analyze_multi"},
    # "adk_deployed": {
    #     "url": "projects/117760548598/locations/us-central1/reasoningEngines/1111355567030403072",
    #     "endpoint": "",
    #     "type": "vertex_ai",
    #     "project_id": "gd-gcp-rnd-analytical-platform",
    #     "location": "us-central1"
    # },
}


@dataclass
class EvalResult:
    """Simple evaluation result for one test case."""

    test_id: str
    agent_name: str
    antipatterns_detected: List[str]
    antipatterns_expected: List[str]
    antipattern_precision: float
    antipattern_recall: float
    optimized_sql: Optional[str]
    sql_similarity: float
    syntax_valid: bool
    response_time_ms: float
    error: Optional[str] = None


def load_test_cases() -> Dict[str, Any]:
    """Load test cases from YAML file."""
    with open("tests/eval_suite/test_cases.yaml", "r") as f:
        return yaml.safe_load(f)


def extract_antipatterns(response: Any) -> List[str]:
    """Extract antipattern codes from agent response."""
    # Handle structured AgentResponse format
    if isinstance(response, dict) and "antipatterns" in response:
        return response["antipatterns"] if response["antipatterns"] else []

    # Fallback for text responses (e.g., from Vertex AI deployment)
    if isinstance(response, str):
        all_codes = []
        for category in SQL_ANTIPATTERNS.values():
            all_codes.extend(category.keys())
        pattern = r"\b(" + "|".join(all_codes) + r")\b"
        matches = re.findall(pattern, response)
        return list(set(matches))

    return []


def extract_optimized_sql(response: Any) -> Optional[str]:
    """Extract optimized SQL from agent response."""
    # Handle structured AgentResponse format
    if isinstance(response, dict) and "optimized_sql" in response:
        return response["optimized_sql"]

    # Fallback for text responses (e.g., from Vertex AI deployment)
    if isinstance(response, str):
        # Look for SQL blocks in markdown format
        sql_blocks = re.findall(r"```sql\s*(.*?)\s*```", response, re.DOTALL | re.IGNORECASE)
        if sql_blocks:
            return sql_blocks[-1].strip()

        # Look for SELECT statements
        lines = response.split("\n")
        for line in lines:
            line = line.strip()
            if line.upper().startswith("SELECT"):
                return line

    return None


def check_sql_syntax(sql: str) -> bool:
    """Basic SQL syntax validation."""
    if not sql or not sql.strip():
        return False

    sql_upper = sql.upper().strip()
    # Basic checks
    return (
        sql_upper.startswith("SELECT")
        and "FROM" in sql_upper
        and sql.count("(") == sql.count(")")
        and sql.count("'") % 2 == 0
    )


def calculate_sql_similarity(sql1: str, sql2: str) -> float:
    """Calculate similarity between two SQL queries (0-1 scale)."""
    if not sql1 or not sql2:
        return 0.0

    # Normalize queries (remove extra whitespace, lowercase)
    norm1 = " ".join(sql1.strip().lower().split())
    norm2 = " ".join(sql2.strip().lower().split())

    return SequenceMatcher(None, norm1, norm2).ratio()


# async def test_vertex_ai_agent(config: Dict[str, str], sql_query: str) -> str:
#     """Test Vertex AI Agent Engine deployment using the Vertex AI SDK."""
#     # Setup credentials using existing function
#     from src.common.env_setup import setup_aiplatform
#     credentials = setup_aiplatform()

#     # Initialize Vertex AI with proper credentials
#     vertexai.init(
#         project=config["project_id"],
#         location=config["location"],
#         credentials=credentials
#     )

#     # Connect to deployed agent using resource name
#     resource_name = config["url"]
#     remote_app = agent_engines.get(resource_name)

#     # Send query to agent
#     prompt = f"Please optimize this BigQuery SQL query: {sql_query}"

#     # Use correct stream_query parameters
#     response_stream = remote_app.stream_query(
#         message=prompt,
#         user_id="eval_test_user"
#     )

#     result_parts = []
#     for chunk in response_stream:
#         # Extract text from the nested structure
#         if isinstance(chunk, dict) and 'content' in chunk:
#             parts = chunk['content'].get('parts', [])
#             for part in parts:
#                 if 'text' in part:
#                     result_parts.append(part['text'])

#     return "".join(result_parts)


async def test_agent(
    agent_name: str, config: Dict[str, str], test_case: Dict[str, Any]
) -> EvalResult:
    """Test a single agent against one test case."""
    start_time = asyncio.get_event_loop().time()

    try:
        if config.get("type") == "vertex_ai":
            # Test Vertex AI Agent Engine deployment
            # result = await test_vertex_ai_agent(config, test_case["sql"])
            pass
        else:
            # Test REST API endpoint
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.get(
                    f"{config['url']}{config['endpoint']}", params={"sql": test_case["sql"]}
                )
                response.raise_for_status()
                result = response.json()

        response_time_ms = (asyncio.get_event_loop().time() - start_time) * 1000

        # Log the raw result first
        print(f"\n{'='*80}")
        print(f"TEST CASE: {test_case['id']}")
        print(f"{'='*80}")
        print(f"QUERY:")
        print(test_case["sql"])
        print(f"\nRAW AGENT RESPONSE:")
        print(result)
        print(f"{'='*80}\n")

        # Extract results
        detected_antipatterns = extract_antipatterns(result)
        optimized_sql = extract_optimized_sql(result)

        # Calculate metrics
        expected_antipatterns = test_case["expected_antipatterns"]
        detected_set = set(detected_antipatterns)
        expected_set = set(expected_antipatterns)

        if expected_set:
            precision = (
                len(detected_set & expected_set) / len(detected_set) if detected_set else 0.0
            )
            recall = len(detected_set & expected_set) / len(expected_set)
        else:
            precision = 1.0 if not detected_set else 0.0
            recall = 1.0

        # SQL similarity
        sql_similarity = 0.0
        syntax_valid = False
        if optimized_sql:
            syntax_valid = check_sql_syntax(optimized_sql)
            sql_similarity = calculate_sql_similarity(optimized_sql, test_case["optimal_sql"])

        return EvalResult(
            test_id=test_case["id"],
            agent_name=agent_name,
            antipatterns_detected=detected_antipatterns,
            antipatterns_expected=expected_antipatterns,
            antipattern_precision=precision,
            antipattern_recall=recall,
            optimized_sql=optimized_sql,
            sql_similarity=sql_similarity,
            syntax_valid=syntax_valid,
            response_time_ms=response_time_ms,
        )

    except Exception as e:
        response_time_ms = (asyncio.get_event_loop().time() - start_time) * 1000
        logger.error(f"Error testing {agent_name} on {test_case['id']}: {str(e)}")

        return EvalResult(
            test_id=test_case["id"],
            agent_name=agent_name,
            antipatterns_detected=[],
            antipatterns_expected=test_case["expected_antipatterns"],
            antipattern_precision=0.0,
            antipattern_recall=0.0,
            optimized_sql=None,
            sql_similarity=0.0,
            syntax_valid=False,
            response_time_ms=response_time_ms,
            error=str(e),
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("agent_name, config", AGENTS.items())
async def test_agent_functional(agent_name: str, config: Dict[str, str]):
    """Test each agent against all test cases."""
    test_data = load_test_cases()
    test_cases = test_data["test_cases"]

    results = []
    for test_case in test_cases:
        result = await test_agent(agent_name, config, test_case)
        results.append(result)

    # Calculate aggregate metrics
    avg_precision = sum(r.antipattern_precision for r in results) / len(results)
    avg_recall = sum(r.antipattern_recall for r in results) / len(results)
    avg_sql_similarity = sum(r.sql_similarity for r in results) / len(results)
    syntax_valid_count = sum(1 for r in results if r.syntax_valid)
    error_count = sum(1 for r in results if r.error)

    # Print basic results
    print(f"\n=== {agent_name.upper()} RESULTS ===")
    print(f"Antipattern Precision: {avg_precision:.2f}")
    print(f"Antipattern Recall: {avg_recall:.2f}")
    print(f"SQL Similarity: {avg_sql_similarity:.2f}")
    print(f"Valid SQL: {syntax_valid_count}/{len(results)}")
    print(f"Errors: {error_count}")
    print(f"Total Tests: {len(results)}")


if __name__ == "__main__":
    # Run tests directly
    pytest.main([__file__, "-v", "-s"])
