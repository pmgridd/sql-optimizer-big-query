


from src.article.model import SqlImprovementState
from src.article.agents.basic import BaseDynamicSqlAgents
from src.article.tools.tools import DbTool, SearchTool
from typing import cast
import json
import re
from smolagents import CodeAgent, LiteLLMModel, Tool

# TODO: 
class SmolGeminiSqlAgent(BaseDynamicSqlAgents):

    def __init__(self, clickhouse_tool: DbTool, web_tool: SearchTool, llm):
        self.clickhouse_tool = clickhouse_tool
        self.web_tool = web_tool
        self.llm = llm
        self.tools = self._get_tools(clickhouse_tool, web_tool)
        self.agent = CodeAgent(model=llm, tools=list(self.tools.values()), max_steps=10, description=(
        "This agent optimizes SQL queries and gathers table metadata. "
        "It can use information about detected antipatterns and schema details."
    ))

    def _get_tools(self, db_tool: DbTool, web_tool: SearchTool) -> dict[str, Tool]:
        return {
            "get_available_databases": Tool(
                name="get_available_databases",
                func=lambda _: db_tool.get_available_databases(),
                description="Returns the list of schemas/databases in ClickHouse."
            ),
            "get_table_metadata": Tool(
                name="get_table_metadata",
                func=lambda t: db_tool.get_table_metadata(
                    t.split('.')[0] if '.' in t else '',
                    t.split('.')[1] if '.' in t else t
                ),
                description="Returns full metadata for a given table (columns, types, engine, rows, etc.)"
            ),
            "execute_sql_query_statistic": Tool(
                name="execute_sql_query_statistic",
                func=lambda query: db_tool.execute_sql_query_statistic(query),
                description="Executes a SQL query safely and returns statistics about its execution."
            ),
            "web_search": Tool(
                name="web_search",
                func=lambda query: web_tool.search(query, top_k=5),
                description="Searches the web and returns top results with title, link, and snippet."
            )
        }

    def run_metadata_extraction_agent(self, input: SqlImprovementState) -> SqlImprovementState:
        instruction = (
            "You are a SQL metadata extraction agent using ReAct reasoning.\n"
            "Use tools: get_available_databases, get_table_metadata.\n"
            "Produce final JSON output strictly in this format:\n"
            "{\n  \"tables_info\": {},\n  \"summary\": \"\"\n}\n"
        )
        agent_input = f"SQL: {input.sql}\nInstruction: {instruction}"

        try:
            raw_output = self.agent.run(agent_input)
            match = re.search(r'```json\\s*(\{.*\})\\s*```', raw_output, re.DOTALL)
            if match:
                raw_output = match.group(1)
            parsed_output = json.loads(raw_output)

            updated_state = input
            updated_state.tables = parsed_output.get('tables_info', {})
            updated_state.agent_reasoning_log.append(parsed_output.get('summary', ''))
            updated_state.error = parsed_output.get('error', '')

            return cast(SqlImprovementState, updated_state)

        except Exception as e:
            updated_state = input
            updated_state.error = str(e)
            updated_state.agent_reasoning_log.append(f"Agent failed: {str(e)}")
            return cast(SqlImprovementState, updated_state)

    def run_web_research_agent(self, input: SqlImprovementState) -> SqlImprovementState:
        instruction = (
            "You are a web research agent using ReAct reasoning.\n"
            "Use tools: web_search, execute_sql_query_statistic.\n"
            "Produce final JSON output strictly in this format:\n"
            "{\n  \"web_results\": [],\n  \"summary\": \"\",\n  \"optimized_sql\": \"\"\n}\n"
        )

        agent_input = (
            f"SQL: {input.sql}\n"
            f"Tables Info: {input.tables}\n"
            f"Detected Antipatterns: {json.dumps(input.antipatterns)}\n"
            f"Agent Reasoning Log: {json.dumps(input.agent_reasoning_log)}\n"
            f"Instruction: {instruction}"
        )

        try:
            raw_output = self.agent.run(agent_input)
            match = re.search(r'```json\\s*(\{.*\})\\s*```', raw_output, re.DOTALL)
            if match:
                raw_output = match.group(1)
            parsed_output = json.loads(raw_output)

            updated_state = input
            updated_state.improvements.extend([str(r) for r in parsed_output.get('web_results', [])])
            updated_state.agent_reasoning_log.append(parsed_output.get('summary', ''))
            updated_state.error = parsed_output.get('error', '')

            return cast(SqlImprovementState, updated_state)

        except Exception as e:
            updated_state = input
            updated_state.error = str(e)
            updated_state.agent_reasoning_log.append(f"Web agent failed: {str(e)}")
            return cast(SqlImprovementState, updated_state)
