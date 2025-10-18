from flask import Flask, render_template
from flask_sock import Sock
import json
import asyncio
from langgraph.graph import END, StateGraph
from src.article.common.env_setup import create_llm, create_llm_smolagent
from src.article.common.utils import *

from src.article.tools.clickhouse_ai_tools import ClickHouseAITools
from src.article.tools.web_search_tools import WebSearchTools
from src.article.tools.tools import DbTool, SearchTool
from clickhouse_connect import get_client
from clickhouse_connect.driver.client import Client as ClickHouseClient

from pydantic import BaseModel
from src.article.agents.basic import BaseStaticSqlAgents
from src.article.model import SqlImprovementState
from src.article.lgraph_workflow import StaticSqlWorkflow
from src.article.agents.langchain import LangchainSqlAgents
from src.article.agents.smolagent import SmolGeminiSqlAgent
from smolagents import CodeAgent, LiteLLMModel, Tool

app = Flask(__name__)
sock = Sock(app)

llm = create_llm()
client: ClickHouseClient = get_client(host="localhost", port=8123, username="user", password="user")
clickhouse_tool: DbTool = ClickHouseAITools(clickhouse_client=client)
webtool: SearchTool = WebSearchTools()
static_agent = BaseStaticSqlAgents(llm)

# agent = SmolGeminiSqlAgent(
#     clickhouse_tool=clickhouse_tool,
#     web_tool=webtool,
#     llm=create_llm_smolagent() 
# )

agent = LangchainSqlAgents(
    clickhouse_tool=clickhouse_tool,
    web_tool=webtool,
    llm=create_llm()
)

# --- Build static workflow ---
workflow = StaticSqlWorkflow()
workflow.add_node("run_metadata_exraction_agent", agent.run_metadata_exraction_agent, next_node="antipattern_detection_agent")
workflow.add_node("antipattern_detection_agent", static_agent.antipattern_detection_agent, next_node="run_web_research_agent")
workflow.add_node("run_web_research_agent", agent.run_web_research_agent, next_node="summarizer_agent")
workflow.add_node("summarizer_agent", static_agent.summarizer_agent, next_node=None)
workflow.set_entry_point("run_metadata_exraction_agent")

clients = []

if __name__ == "__main__":
    # --- Run workflow ---
    input_state = SqlImprovementState(
        sql="SELECT * "
            "FROM orders o JOIN customer c ON o.o_custkey = c.c_custkey "
            "ORDER BY o.o_orderdate LIMIT 100;"
    )

    result_state = workflow.run(input_state)

    print("\n--- Workflow Completed ---")
    print("Optimized SQL:\n", result_state.optimized_sql)
    print("Summary:\n", result_state.summary)
    print("Antipatterns detected:", result_state.antipatterns)
    print("Agent reasoning log:", result_state.agent_reasoning_log)
