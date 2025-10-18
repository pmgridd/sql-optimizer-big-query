from src.article.model import SqlImprovementState
from src.article.agents.basic import BaseDynamicSqlAgents
from pydantic import BaseModel
from typing import Any, Optional
from abc import ABC, abstractmethod
import json
import time
from typing import cast
from src.article.tools.clickhouse_ai_tools import ClickHouseAITools
from src.article.tools.web_search_tools import WebSearchTools
from src.article.tools.tools import DbTool, SearchTool
from langchain.agents import Tool, initialize_agent
from langchain.agents import AgentType  # for agent type
import re


class LangchainSqlAgents(BaseDynamicSqlAgents):

    def __init__(self, clickhouse_tool: DbTool, web_tool: SearchTool, llm):
        self.clickhouse_tool = clickhouse_tool
        self.web_tool = web_tool
        self.llm = llm
        self.tools = self._get_db_tools(clickhouse_tool, web_tool)
        self.agent = initialize_agent(
            tools=list(self.tools.values()),
            llm=llm,
            agent=AgentType.ZERO_SHOT_REACT_DESCRIPTION,  # LLM decides which tool to call
            verbose=True,
            autonomous=True,
            handle_parsing_errors=True
        )

    def _get_db_tools(self, db_tool: DbTool, web_tool: SearchTool) -> dict[str,Tool]:
        return {
            "get_available_databases": Tool(
                name="get_available_databases",
                func=lambda _: db_tool.get_available_databases(),
                description=(
                    "Get a full list of schemas/databases in ClickHouse. "
                    "Useful if you don’t know the schema for a table explicitly."
                    "Use tool like this below:\n "
                    "Action: get_available_databases\n Action Input:  "
                ),
            ),
            "get_table_metadata": Tool(
                name="get_table_metadata",
                func=lambda t: db_tool.get_table_metadata(
                    t.split(".")[0] if "." in t else "",   # database
                    t.split(".")[1] if "." in t else t    # table_name
                ),
                description=(
                    "Get full table metadata from ClickHouse.\n"
                    "Provide a single string in the format 'database.table_name'.\n"
                    "Example: 'some_schema.some_table'"
                    "Use tool like this below:\n "
                    "Action: get_table_metadata\n Action Input: some_schema.some_table"
                ),
            ), 
            "execute_query_tool": Tool(
                name="execute_sql_query_statistic",
                func=lambda query: db_tool.execute_sql_query_statistic(query),
                description=(
                    "Execute a SQL query safely and return runtime statistics."
                    "Use tool like this below:\n "
                    "Action: execute_sql_query_statistic\n Action Input: target SQL query"
                )
            ),
            "search_tool": Tool(
                name="web_search",
                func=lambda query: web_tool.search(query, top_k=5),  # top_k can be adjusted
                description=(
                    "Search the web using DuckDuckGo and return top results with title, link, and snippet.\n"
                    "Use tool like this below:\n"
                    "Action: web_search\n"
                    "Action Input: search query string"
                )
            ),
            # "fetch_page_tool": Tool(
            #     name="fetch_page_content",
            #     func=lambda url: web_tool.get_page_content(url),
            #     description=(
            #         "Fetch and clean the content of a web page, respecting robots.txt.\n"
            #         "Use tool like this below:\n"
            #         "Action: fetch_page_content\n"
            #         "Action Input: URL string"
            #     )
            # )
        }

    def run_metadata_exraction_agent(self, input: SqlImprovementState) -> SqlImprovementState:
        instruction = (
            "You are a SQL metadata extraction agent using ReAct reasoning.\n"
            "You have access to the following tools:\n"
            "1) get_available_databases: returns the list of databases/schemas.\n"
            "2) get_table_metadata: returns metadata for a specific table (columns, types, comments, engine, total_rows, total_bytes, partitions_count, create_statement).\n"
            "\n"
            "Process:\n"
            "- Think about which tool to use next and why, and output it as `Thought:`\n"
            "- Specify the tool to call as `Action:`\n"
            "- Provide input for the tool as `Action Input:`\n"
            "- After the tool runs, include its results as `Observation:`\n"
            "- Repeat Thought/Action/Observation until you have gathered all necessary info.\n"
            "- When finished, produce a final JSON output in the Observation field of the last step, strictly in this format:\n"
            "```json\n"
            "{\n"
            '  "tables_info": {},\n'
            '  "summary": ""\n'
            "}\n"
            "```\n"
            "If something fails, produce JSON with 'error' and optional 'summary':\n"
            "```json\n"
            "{\n"
            '  "error": "",\n'
            '  "summary": ""\n'
            "}\n"
            "```\n"
            "Do not output any text outside of Thought/Action/Action Input/Observation steps except the final JSON."
        )
        agent_input = f"""
        SQL: {input.sql}, 
        Instruction: {instruction}"""
        try:
            raw_output = self.agent.run({"input": agent_input})
            match = re.search(r"```json\s*(\{.*\})\s*```", raw_output, re.DOTALL)
            if match:
                raw_output = match.group(1)
            if not raw_output:
                raise ValueError("Agent returned empty output")
            parsed_output = json.loads(raw_output)
            updated_state = input
            if "error" in parsed_output:
                updated_state.error = parsed_output.get("error")
            if "tables_info" in parsed_output:
                updated_state.tables = parsed_output.get("tables_info")
            if "summary" in parsed_output:
                updated_state.agent_reasoning_log.append(parsed_output.get("summary"))
            return cast(SqlImprovementState, updated_state)
        except Exception as e:
            updated_state = input
            updated_state.error = str(e)
            updated_state.agent_reasoning_log.append(f"Agent failed: {str(e)}")
            return cast(SqlImprovementState, updated_state)

    def run_web_research_agent(self, input: SqlImprovementState) -> SqlImprovementState:
        """
        Run the web research agent to gather additional context from the web.

        Args:
            input (SqlImprovementState): Current state including SQL query and context.
        Returns:
            SqlImprovementState: Updated state with web research findings.
        """
        instruction = (
            "You are a web research assistant agent using ReAct reasoning.\n"
            "You have access to the following tools:\n"
            "1) web_search: search the web and return top results with title, link, snippet.\n"
            "2) execute_query_tool: run old and new SQL (only raw SQL, no ```sql fences or extra Markdown). SQL comments using -- are allowed.\n"
            "\n"
            "Process:\n"
            "- Think about which tool to use next and why.\n"
            "- Output your reasoning as `Thought:`\n"
            "- Specify the tool to call as `Action:`\n"
            "- Provide input for the tool as `Action Input:` (only valid SQL for execute_query_tool)\n"
            "- After the tool runs, include its results as `Observation:`\n"
            "- Repeat Thought/Action/Observation until you have gathered all necessary info.\n"
            "- When finished, produce a final JSON output in the Observation field of the last step, strictly in this format and exit loop, no other actions and thoughts needs to be produced:\n"
            "```json\n"
            "{\n"
            '  "web_results": [],\n'
            '  "summary": "",\n'
            '  "optimized_sql": ""\n'
            "}\n"
            "```\n"
            "If anything fails or data cannot be retrieved, produce JSON with 'error' and optional 'summary', strictly in this format and exit loop, no other actions and thoughts needs to be produced:\n"
            "```json\n"
            "{\n"
            '  "error": "",\n'
            '  "summary": ""\n'
            "}\n"
            "```\n"
            "Do not output any text outside of Thought/Action/Action Input/Observation steps except the final JSON.\n"
            "Important: For execute_query_tool, do NOT include ```sql fences; only raw SQL. Normal SQL comments (--) are allowed."
        )

        agent_input = f"""
        SQL: {input.sql}
        Tables Info: {input.tables_info}
        Detected Antipatterns: {json.dumps(input.antipatterns, indent=2)}
        Agent Reasoning Log: {json.dumps(input.agent_reasoning_log, indent=2)}
        Instruction: {instruction}
        """


        try:
            raw_output = self.agent.run({"input": agent_input})
            match = re.search(r"```json\s*(\{.*\})\s*```", raw_output, re.DOTALL)
            if match:
                raw_output = match.group(1)
            if not raw_output:
                raise ValueError("Agent returned empty output")
            raw_output = raw_output.replace("'", '"')
            parsed_output = json.loads(raw_output)
            updated_state = input

            if "error" in parsed_output:
                updated_state.error = parsed_output.get("error")
            if "web_results" in parsed_output:
                # You could choose to store in improvements or another field if desired
                updated_state.improvements.extend([str(r) for r in parsed_output["web_results"]])
            if "summary" in parsed_output:
                updated_state.agent_reasoning_log.append(parsed_output.get("summary"))

            return cast(SqlImprovementState, updated_state)

        except Exception as e:
            updated_state = input
            updated_state.error = str(e)
            updated_state.agent_reasoning_log.append(f"Web agent failed: {str(e)}")
            return cast(SqlImprovementState, updated_state)

    