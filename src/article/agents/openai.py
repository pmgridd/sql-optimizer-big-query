from src.article.model import SqlImprovementState
from src.article.agents.basic import BaseDynamicSqlAgents
from src.article.tools.clickhouse_ai_tools import ClickHouseAITools
from src.article.tools.web_search_tools import WebSearchTools
from src.article.tools.tools import DbTool, SearchTool
from typing import cast
import json
import re

# Import OpenAI Agents SDK
from openai import OpenAI
from openai.agents import Tool, Agent


# TODO: 
class OpenAIAgentsSDKSqlAgents(BaseDynamicSqlAgents):

    def __init__(self, clickhouse_tool: DbTool, web_tool: SearchTool, llm_client: OpenAI):
        self.clickhouse_tool = clickhouse_tool
        self.web_tool = web_tool
        self.llm = llm_client
        self.tools = self._get_db_tools(clickhouse_tool, web_tool)
        self.agent = Agent(llm=self.llm, tools=list(self.tools.values()))

    def _get_db_tools(self, db_tool: DbTool, web_tool: SearchTool) -> dict[str, Tool]:
        return {
            "get_available_databases": Tool(
                name="get_available_databases",
                func=lambda _: db_tool.get_available_databases(),
                description="Get a full list of schemas/databases in ClickHouse."
            ),
            "get_table_metadata": Tool(
                name="get_table_metadata",
                func=lambda t: db_tool.get_table_metadata(
                    t.split(".")[0] if "." in t else "", 
                    t.split(".")[1] if "." in t else t
                ),
                description="Get full table metadata from ClickHouse."
            ),
            "execute_query_tool": Tool(
                name="execute_sql_query_statistic",
                func=lambda query: db_tool.execute_sql_query_statistic(query),
                description="Execute a SQL query safely and return runtime statistics."
            ),
            "search_tool": Tool(
                name="web_search",
                func=lambda query: web_tool.search(query, top_k=5),
                description="Search the web using DuckDuckGo."
            ),
            "fetch_page_tool": Tool(
                name="fetch_page_content",
                func=lambda url: web_tool.get_page_content(url),
                description="Fetch and clean content of a web page respecting robots.txt."
            )
        }

    def run_metadata_exraction_agent(self, input: SqlImprovementState) -> SqlImprovementState:
        instruction = (
            "Analyze this SQL query. Decide which tool to call:\n"
            "1) get_available_databases\n"
            "2) get_table_metadata\n"
            "Prepare a structured JSON with keys 'tables_info' and 'summary'.\n"
            "(Return only JSON wrapped in ```json ...``` if successful or with 'error' if failed)"
        )
        prompt = f"SQL: {input.sql}\nInstruction: {instruction}"

        try:
            raw_output = self.agent.run(prompt)
            # Extract JSON inside ```json ...``` wrapper
            match = re.search(r"```json\s*(\{.*\})\s*```", raw_output, re.DOTALL)
            if match:
                raw_output = match.group(1)
            if not raw_output:
                raise ValueError("Agent returned empty output")
            
            parsed_output = json.loads(raw_output)
            updated_state = input
            if "error" in parsed_output:
                updated_state.error = parsed_output["error"]
            if "tables_info" in parsed_output:
                updated_state.tables_info = parsed_output["tables_info"]
            if "summary" in parsed_output:
                updated_state.agent_reasoning_log.append(parsed_output["summary"])
            return cast(SqlImprovementState, updated_state)
        except Exception as e:
            updated_state = input
            updated_state.error = str(e)
            updated_state.agent_reasoning_log.append(f"Metadata agent failed: {str(e)}")
            return cast(SqlImprovementState, updated_state)

    def run_web_research_agent(self, input: SqlImprovementState) -> SqlImprovementState:
        instruction = (
            "You are a web research assistant.\n"
            "Use web_search, fetch_page_content, and execute_query_tool as needed.\n"
            "Return JSON only with keys 'web_results', 'summary', 'optimized_sql'.\n"
            "If an error occurs, return JSON with 'error'."
        )
        prompt = (
            f"SQL: {input.sql}\n"
            f"Tables info: {input.tables_info}\n"
            f"Antipatterns: {json.dumps(input.antipatterns)}\n"
            f"Agent log: {json.dumps(input.agent_reasoning_log)}\n"
            f"Instruction: {instruction}"
        )

        try:
            raw_output = self.agent.run(prompt)
            match = re.search(r"```json\s*(\{.*\})\s*```", raw_output, re.DOTALL)
            if match:
                raw_output = match.group(1)
            if not raw_output:
                raise ValueError("Web agent returned empty output")

            parsed_output = json.loads(raw_output)
            updated_state = input
            if "error" in parsed_output:
                updated_state.error = parsed_output["error"]
            if "web_results" in parsed_output:
                updated_state.improvements.extend([str(r) for r in parsed_output["web_results"]])
            if "summary" in parsed_output:
                updated_state.agent_reasoning_log.append(parsed_output["summary"])
            if "optimized_sql" in parsed_output:
                updated_state.optimized_sql = parsed_output["optimized_sql"]
            return cast(SqlImprovementState, updated_state)
        except Exception as e:
            updated_state = input
            updated_state.error = str(e)
            updated_state.agent_reasoning_log.append(f"Web agent failed: {str(e)}")
            return cast(SqlImprovementState, updated_state)
